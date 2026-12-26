import json
import logging
import re
import threading
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from queue import Queue as _Queue
from typing import Dict, List, Optional

import yt_dlp
from PySide6.QtCore import QObject, QTimer, Signal

from .app_utils import atomic_write_json, check_disk_space, get_app_data_dir
from .settings_history import history, settings
from .utils import (
    _cleanup_partials, _is_retryable, _parse_timecode, _friendly_error,
    build_audio_format_selector, fmt_bytes, get_download_dir,
)


def _dlitem_to_dict(item: "DLItem") -> dict:
    return {
        "id": item.id, "url": item.url, "title": item.title,
        "config": item.config, "save_path": item.save_path,
        "is_playlist": item.is_playlist,
        "playlist_index": item.playlist_index,
        "playlist_total": item.playlist_total,
    }

def _dict_to_dlitem(d: dict) -> "DLItem":
    return DLItem(
        id=d.get("id") or str(uuid.uuid4()),
        url=d["url"], title=d.get("title", ""),
        config=d.get("config", {}), save_path=d.get("save_path", get_download_dir()),
        is_playlist=d.get("is_playlist", False),
        playlist_index=d.get("playlist_index", 0),
        playlist_total=d.get("playlist_total", 0),
        status="pending",
    )

# ═══════════════════════════════════════════════════════════════════════════════
#  DOWNLOAD MANAGER
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class DLItem:
    id:        str
    url:       str
    title:     str
    config:    dict          # frozen settings at enqueue time
    save_path: str
    status:    str = "pending"
    progress:  float = 0.0
    speed:     str = ""
    eta:       str = ""
    filesize:  int = 0
    error:     str = ""
    is_playlist: bool = False
    playlist_index: int = 0
    playlist_total: int = 0
    processing_started_at: Optional[datetime] = None
    retry_count: int = 0
    next_retry_at: Optional[datetime] = None
    final_path: str = ""

class DownloadWorker:
    def __init__(self, item: DLItem, event_queue):
        self.item         = item
        self._event_queue = event_queue
        self._cancelled   = False

    def cancel(self):
        self._cancelled = True

    def _push_progress(self, pct, spd, eta, fsize):
        self._event_queue.put(("progress", self.item.id, pct, spd, eta, fsize))

    def _push_status(self, status):
        self._event_queue.put(("status", self.item.id, status))

    def _push_done(self, ok, error, filesize, final_path=""):
        self._event_queue.put(("done", self.item.id, ok, error, filesize, final_path))

    def run(self):
        ok = False; err_msg = ""; filesize = 0; final_path = ""
        try:
            ok, err_msg, filesize, final_path = self._do_download()
        except Exception as e:
            err_msg = _friendly_error(str(e))
        finally:
            if (not ok and err_msg == "Cancelled by user"
                    and self.item.status != "paused"):
                _cleanup_partials(self.item.save_path)
            self._push_done(ok, err_msg, filesize, final_path)

    def _do_download(self):
        item = self.item
        if self._cancelled:
            return False, "Cancelled by user", 0, ""

        if not check_disk_space(item.save_path):
            return False, "Insufficient disk space (less than 500 MB free)", 0, ""

        def hook(d):
            if self._cancelled:
                raise yt_dlp.utils.DownloadError("Cancelled by user")
            if d["status"] == "downloading":
                downloaded = d.get("downloaded_bytes", 0) or 0
                total      = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                pct        = (downloaded / total * 100) if total else 0
                spd        = fmt_bytes(d.get("speed", 0) or 0) + "/s"
                eta_s      = d.get("eta", 0) or 0
                eta        = f"{eta_s // 60}:{eta_s % 60:02d}" if eta_s else ""
                self._push_progress(pct, spd, eta, total)
            elif d["status"] == "finished":
                self._push_status("processing")

        cfg             = item.config
        dl_type         = cfg.get("type", "video")
        quality         = cfg.get("quality", "1080p")
        fmt             = cfg.get("format", "mp4").lower()
        subs            = cfg.get("subs", False)
        sub_langs       = cfg.get("sub_langs") or ["en"]
        embed_subs      = cfg.get("embed_subs", False)
        convert_srt     = cfg.get("convert_subs_srt", True)
        embed_thumb     = cfg.get("embed_thumb", True)
        sponsorblock    = cfg.get("sponsorblock", False)
        sb_categories   = cfg.get("sponsorblock_categories") or ["sponsor", "selfpromo", "interaction"]
        pref_pl_folder  = cfg.get("prefer_playlist_folder", True)
        cookies_browser = cfg.get("cookies_browser", "")
        use_archive     = cfg.get("use_archive", False)
        pl_start        = cfg.get("playlist_start", 1)
        pl_max          = cfg.get("playlist_max", 0)
        is_playlist     = item.is_playlist
        rate_limit_kbps = cfg.get("rate_limit_kbps", 0)
        proxy_url       = cfg.get("proxy_url", "")
        embed_chapters  = cfg.get("embed_chapters", False)
        write_desc      = cfg.get("write_description", False)
        custom_tmpl     = cfg.get("custom_filename_template", "")
        clip_start      = cfg.get("clip_start", "")
        clip_end        = cfg.get("clip_end", "")

        audio_override  = cfg.get("audio_lang", "")
        if audio_override:
            preferred_list = [audio_override]
        else:
            priority_str = cfg.get("preferred_audio_lang", "")
            preferred_list = [p.strip() for p in priority_str.split(",") if p.strip()]

        if custom_tmpl:
            outtmpl = str(Path(item.save_path) / custom_tmpl)
        elif is_playlist and pref_pl_folder:
            outtmpl = str(Path(item.save_path) / "%(playlist_title).80B"
                          / "%(playlist_index)02d - %(title).120B.%(ext)s")
        else:
            outtmpl = str(Path(item.save_path) / "%(title).150B.%(ext)s")

        opts: dict = {
            "outtmpl":                       outtmpl,
            "progress_hooks":                [hook],
            "quiet":                         True,
            "no_warnings":                   True,
            "retries":                       10,
            "fragment_retries":              10,
            "concurrent_fragment_downloads": 4,
            "writethumbnail":                False,
            "noplaylist":                    not is_playlist,
            "windowsfilenames":              True,
            "overwrites":                    False,
        }

        if is_playlist:
            opts["playliststart"] = pl_start
            if pl_max > 0:
                opts["playlistend"] = pl_start + pl_max - 1

        if cookies_browser:
            opts["cookiesfrombrowser"] = (cookies_browser,)

        if use_archive:
            opts["download_archive"] = str(Path(item.save_path) / ".downloaded_archive.txt")

        if rate_limit_kbps and rate_limit_kbps > 0:
            opts["ratelimit"] = int(rate_limit_kbps) * 1024

        if proxy_url:
            opts["proxy"] = proxy_url

        if write_desc:
            opts["writedescription"] = True

        if clip_start or clip_end:
            start_s = _parse_timecode(clip_start) or 0
            end_s   = _parse_timecode(clip_end)
            opts["download_ranges"] = yt_dlp.utils.download_range_func(None, [(start_s, end_s)])
            opts["force_keyframes_at_cuts"] = True

        if subs:
            opts.update({
                "writesubtitles":    True,
                "writeautomaticsub": True,
                "subtitleslangs":    sub_langs,
            })

        pp: list = []

        if sponsorblock:
            pp.append({
                "key": "SponsorBlock",
                "categories": sb_categories,
                "when": "after_filter",
            })
            pp.append({
                "key": "ModifyChapters",
                "remove_sponsor_segments": sb_categories,
            })

        if subs:
            if convert_srt:
                pp.append({"key": "FFmpegSubtitlesConvertor", "format": "srt"})
            if embed_subs and fmt in ("mp4", "mkv", "mov", "webm"):
                pp.append({"key": "FFmpegEmbedSubtitle"})

        if dl_type == "audio":
            audio_sel = build_audio_format_selector(preferred_list, base="bestaudio")
            opts["format"] = audio_sel
            pp.append({
                "key": "FFmpegExtractAudio",
                "preferredcodec":   fmt,
                "preferredquality": (quality.split()[0] if quality else "320"),
            })
            if embed_thumb and fmt in ("mp3", "m4a", "opus", "flac"):
                pp.append({"key": "EmbedThumbnail"})
                opts["writethumbnail"] = True
            if embed_chapters:
                pp.append({"key": "FFmpegMetadata", "add_chapters": True, "add_metadata": True})
        else:
            if quality == "Best Available":
                fmt_str = "bestvideo+bestaudio/best"
            else:
                h_match = re.search(r"(\d+)", quality)
                h       = h_match.group(1) if h_match else "1080"
                audio_sel = build_audio_format_selector(preferred_list, base="bestaudio")
                fmt_str = f"bestvideo[height<={h}]+({audio_sel})/best[height<={h}]/best"
            opts["format"]              = fmt_str
            opts["format_sort"]         = ["res", "vcodec:h264", "acodec:m4a"]
            opts["merge_output_format"] = fmt
            if embed_thumb and fmt in ("mp4", "mkv", "mov"):
                pp.append({"key": "FFmpegMetadata", "add_chapters": embed_chapters, "add_metadata": True})
                pp.append({"key": "EmbedThumbnail"})
                opts["writethumbnail"] = True
            elif embed_chapters:
                pp.append({"key": "FFmpegMetadata", "add_chapters": True, "add_metadata": True})

        opts["postprocessors"] = pp

        filesize   = 0
        final_path = ""
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(item.url, download=True)
                if info:
                    filesize = info.get("filesize") or info.get("filesize_approx") or 0
                    rd = info.get("requested_downloads") or []
                    if rd and rd[0].get("filepath"):
                        final_path = rd[0]["filepath"]
            return True, "", filesize, final_path
        except yt_dlp.utils.DownloadError as e:
            msg = str(e)
            if "Cancelled" in msg:
                return False, "Cancelled by user", 0, ""
            if "Requested format is not available" in msg and opts.get("format") != "best":
                try:
                    opts["format"] = "best"
                    opts.pop("format_sort", None)
                    with yt_dlp.YoutubeDL(opts) as ydl2:
                        info = ydl2.extract_info(item.url, download=True)
                        if info:
                            filesize = info.get("filesize") or info.get("filesize_approx") or 0
                            rd = info.get("requested_downloads") or []
                            if rd and rd[0].get("filepath"):
                                final_path = rd[0]["filepath"]
                    return True, "", filesize, final_path
                except Exception as e2:
                    return False, _friendly_error(str(e2)), 0, ""
            return False, _friendly_error(msg), 0, ""

class DownloadManager(QObject):
    updated = Signal()
    download_completed = Signal(str, str)   # (title, final_path_or_folder)
    _RETRY_DELAYS = [5, 15, 45]

    _inst = None
    def __new__(cls, parent=None):
        if not cls._inst:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __init__(self, parent=None):
        if hasattr(self, "_initialized"):
            return
        self._initialized = True
        super().__init__(parent)
        self._pending:   deque               = deque()
        self._active:    Dict[str, tuple]    = {}
        self._paused:    List[DLItem]        = []
        self._completed: List[DLItem]        = []
        self._failed:    List[DLItem]        = []
        self._lock       = threading.Lock()
        self.max_workers = settings.get("max_concurrent")
        self._event_queue: _Queue = _Queue()
        self._poll_timer:     Optional[QTimer] = None
        self._watchdog_timer: Optional[QTimer] = None
        self._queue_file = get_app_data_dir() / "queue.json"

    def start_watchdog(self):
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._drain_events)
        self._poll_timer.start(250)
        self._watchdog_timer = QTimer(self)
        self._watchdog_timer.timeout.connect(self._check_stalled)
        self._watchdog_timer.start(30_000)

    # ---- Persistance de la file ----
    def _persist_queue(self):
        try:
            with self._lock:
                items = list(self._pending) + list(self._paused)
                data = [_dlitem_to_dict(i) for i in items]
            atomic_write_json(self._queue_file, data)
        except Exception as e:
            logging.error(f"persist queue failed: {e}")

    def load_persisted_queue(self):
        if not self._queue_file.exists():
            return
        try:
            with open(self._queue_file) as f:
                data = json.load(f)
            if not data:
                return
            with self._lock:
                for d in data:
                    self._pending.append(_dict_to_dlitem(d))
            self._dispatch()
            self.updated.emit()
        except Exception as e:
            logging.error(f"load queue failed: {e}")

    def _drain_events(self):
        changed = False
        while not self._event_queue.empty():
            try:
                event = self._event_queue.get_nowait()
            except Exception:
                break
            kind = event[0]
            if kind == "progress":
                _, id_, pct, spd, eta, fsize = event
                with self._lock:
                    if id_ in self._active:
                        item = self._active[id_][0]
                        item.progress = pct
                        item.speed    = spd
                        item.eta      = eta
                        item.filesize = fsize
                changed = True
            elif kind == "status":
                _, id_, status = event
                with self._lock:
                    if id_ in self._active:
                        item = self._active[id_][0]
                        item.status = status
                        if status == "processing" and item.processing_started_at is None:
                            item.processing_started_at = datetime.now()
                changed = True
            elif kind == "done":
                _, id_, ok, error, filesize, final_path = event
                self._handle_done(id_, ok, error, filesize, final_path)
                changed = True
        if changed:
            self.updated.emit()
        self._dispatch()

    def _handle_done(self, id_: str, ok: bool, error: str, filesize: int, final_path: str):
        retry_scheduled = False
        item = None
        with self._lock:
            entry = self._active.pop(id_, None)
            if not entry:
                return
            item = entry[0]
            if item.status == "paused":
                return  # déjà géré par pause(), rien à faire de plus
            if ok:
                item.status     = "completed"
                item.progress   = 100
                item.filesize   = filesize
                item.final_path = final_path
                self._completed.append(item)
                if len(self._completed) > 100:
                    self._completed.pop(0)
            else:
                is_cancelled = "Cancelled" in error
                if (not is_cancelled and _is_retryable(error)
                        and item.retry_count < len(self._RETRY_DELAYS)):
                    delay = self._RETRY_DELAYS[item.retry_count]
                    item.retry_count  += 1
                    item.status        = "retry_wait"
                    item.next_retry_at = datetime.now() + timedelta(seconds=delay)
                    item.error         = f"{error} — retrying in {delay}s"
                    self._pending.append(item)
                    retry_scheduled = True
                else:
                    item.status = "cancelled" if is_cancelled else "failed"
                    item.error  = error
                    self._failed.append(item)
                    if len(self._failed) > 50:
                        self._failed.pop(0)

        if retry_scheduled:
            self._dispatch()
            self._persist_queue()
            self.updated.emit()
            return

        cfg = item.config
        history.add({
            "title":       item.title,
            "url":         item.url,
            "type":        cfg.get("type", "video"),
            "quality":     cfg.get("quality", ""),
            "format":      cfg.get("format", ""),
            "status":      "completed" if ok else "failed",
            "filesize":    filesize,
            "is_playlist": item.is_playlist,
            "error":       error if not ok else "",
        })

        if ok:
            notify_path = final_path or item.save_path
            self.download_completed.emit(item.title, notify_path)

        self._persist_queue()
        self._dispatch()

    def _check_stalled(self):
        now = datetime.now()
        with self._lock:
            for id_, (item, thread, worker) in list(self._active.items()):
                if (item.status == "processing"
                        and item.processing_started_at
                        and (now - item.processing_started_at).total_seconds() > 600):
                    worker.cancel()

    def enqueue(self, item: DLItem):
        with self._lock:
            self._pending.append(item)
        self._dispatch()
        self._persist_queue()
        self.updated.emit()

    def _dispatch(self):
        sched = settings.get("scheduled_start", "")
        if sched:
            try:
                hh, mm = [int(x) for x in sched.split(":")]
                now = datetime.now()
                target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if now < target:
                    return  # pas encore l'heure programmée
            except Exception:
                pass

        with self._lock:
            self._active = {
                k: v for k, v in self._active.items() if v[1].is_alive()
            }
            slots    = self.max_workers - len(self._active)
            to_start = []
            skipped  = deque()
            now      = datetime.now()
            while slots > 0 and self._pending:
                item = self._pending.popleft()
                if item.next_retry_at and item.next_retry_at > now:
                    skipped.append(item)
                    continue
                item.status = "downloading"
                to_start.append(item)
                slots -= 1
            self._pending.extendleft(reversed(skipped))

        for item in to_start:
            worker = DownloadWorker(item, self._event_queue)
            t = threading.Thread(
                target=worker.run,
                daemon=True,
                name=f"yt-dl-{item.id[:8]}",
            )
            with self._lock:
                self._active[item.id] = (item, t, worker)
            t.start()
            self.updated.emit()

    def cancel(self, id_: str):
        with self._lock:
            entry = self._active.get(id_)
            if entry:
                entry[2].cancel()
                return
            for it in list(self._pending):
                if it.id == id_:
                    it.status = "cancelled"
                    it.error  = "Cancelled by user"
                    self._pending.remove(it)
                    self._failed.append(it)
                    break
            for it in list(self._paused):
                if it.id == id_:
                    it.status = "cancelled"
                    it.error  = "Cancelled by user"
                    self._paused.remove(it)
                    self._failed.append(it)
                    break
        self._persist_queue()
        self.updated.emit()

    def pause(self, id_: str):
        with self._lock:
            entry = self._active.get(id_)
            if not entry:
                return
            item, thread, worker = entry
            worker.cancel()
            item.status = "paused"
            item.error  = "Paused by user"
            self._paused.append(item)
        self._persist_queue()
        self.updated.emit()

    def resume(self, id_: str):
        with self._lock:
            item = next((i for i in self._paused if i.id == id_), None)
            if not item:
                return
            self._paused.remove(item)
            item.status = "pending"
            item.error  = ""
            self._pending.append(item)
        self._dispatch()
        self._persist_queue()
        self.updated.emit()

    def cancel_all(self):
        with self._lock:
            workers = [v[2] for v in self._active.values()]
            threads = [v[1] for v in self._active.values()]
            self._pending.clear()
        for w in workers:
            w.cancel()
        for t in threads:
            t.join(timeout=3)
        self._persist_queue()
        self.updated.emit()

    def retry_failed(self):
        with self._lock:
            items = list(self._failed)
            self._failed.clear()
        for item in items:
            item.status                = "pending"
            item.progress              = 0
            item.error                 = ""
            item.processing_started_at = None
            item.retry_count           = 0
            item.next_retry_at         = None
            with self._lock:
                self._pending.append(item)
        self._dispatch()
        self._persist_queue()
        self.updated.emit()

    def clear_completed(self):
        with self._lock:
            self._completed.clear()
        self.updated.emit()

    def get_all(self) -> List[DLItem]:
        with self._lock:
            items = []
            items.extend(item for item, _, __ in self._active.values())
            items.extend(list(self._pending))
            items.extend(list(self._paused))
            items.extend(reversed(self._completed[-20:]))
            items.extend(reversed(self._failed[-10:]))
            return items

    def get_active(self) -> List[DLItem]:
        with self._lock:
            return [item for item, _, __ in self._active.values()]

    def stats(self) -> dict:
        with self._lock:
            return {
                "active":    len(self._active),
                "pending":   len(self._pending),
                "paused":    len(self._paused),
                "completed": len(self._completed),
                "failed":    len(self._failed),
            }

download_manager = DownloadManager()
