import threading
import uuid
import re
from datetime import datetime
from collections import deque
from queue import Queue as _Queue
from dataclasses import dataclass, field
from typing import Optional, Dict, List
from pathlib import Path
from PySide6.QtCore import QObject, Signal, QTimer
import yt_dlp
from .utils import fmt_bytes, _friendly_error
from .settings_history import settings

@dataclass
class DLItem:
    id:        str
    url:       str
    title:     str
    config:    dict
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

    def _push_done(self, ok, error, filesize):
        self._event_queue.put(("done", self.item.id, ok, error, filesize))

    def run(self):
        ok = False; err_msg = ""; filesize = 0
        try:
            ok, err_msg, filesize = self._do_download()
        except Exception as e:
            err_msg = _friendly_error(str(e))
        finally:
            self._push_done(ok, err_msg, filesize)

    def _do_download(self):
        item = self.item
        if self._cancelled:
            return False, "Cancelled by user", 0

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

        cfg         = item.config
        dl_type     = cfg.get("type", "video")
        quality     = cfg.get("quality", "1080p")
        fmt         = cfg.get("format", "mp4").lower()
        subs        = cfg.get("subs", False)
        sub_lang    = cfg.get("sub_lang", "en")
        embed_thumb = cfg.get("embed_thumb", True)
        sponsorblock= cfg.get("sponsorblock", True)
        pref_pl_folder = cfg.get("prefer_playlist_folder", True)
        is_playlist = item.is_playlist

        if is_playlist and pref_pl_folder:
            outtmpl = str(Path(item.save_path) / "%(playlist_title)s"
                          / "%(playlist_index)02d - %(title)s.%(ext)s")
        else:
            outtmpl = str(Path(item.save_path) / "%(title)s.%(ext)s")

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
        }

        if sponsorblock:
            opts["sponsorblock_remove"] = ["sponsor", "selfpromo", "interaction",
                                           "intro", "outro"]
        if subs:
            opts.update({
                "writesubtitles":    True,
                "writeautomaticsub": True,
                "subtitleslangs":    [sub_lang],
            })

        if dl_type == "audio":
            opts["format"] = "bestaudio/best"
            pp: list = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec":   fmt,
                "preferredquality": (quality.split()[0] if quality else "320"),
            }]
            if embed_thumb and fmt in ("mp3", "m4a"):
                pp.append({"key": "EmbedThumbnail"})
                opts["writethumbnail"] = True
            opts["postprocessors"] = pp
        else:
            if quality == "Best Available":
                fmt_str = "bestvideo+bestaudio/best"
            else:
                h_match = re.search(r"(\d+)", quality)
                h       = h_match.group(1) if h_match else "1080"
                fmt_str = (
                    f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/"
                    f"bestvideo[height<={h}]+bestaudio/best[height<={h}]/best"
                )
            opts["format"] = fmt_str
            opts["merge_output_format"] = fmt
            if embed_thumb:
                opts["postprocessors"] = [{"key": "FFmpegMetadata"},
                                          {"key": "EmbedThumbnail"}]
                opts["writethumbnail"] = True

        filesize = 0
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(item.url, download=True)
                if info:
                    filesize = info.get("filesize") or info.get("filesize_approx") or 0
            return True, "", filesize
        except yt_dlp.utils.DownloadError as e:
            msg = str(e)
            if "Cancelled" in msg:
                return False, "Cancelled by user", 0
            return False, _friendly_error(msg), 0

class DownloadManager(QObject):
    updated = Signal()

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
        self._pending:   deque[DLItem]                           = deque()
        self._active:    Dict[str, tuple]                        = {}
        self._completed: List[DLItem]                            = []
        self._failed:    List[DLItem]                            = []
        self._lock       = threading.Lock()
        self.max_workers = settings.get("max_concurrent")
        self._event_queue: _Queue = _Queue()
        self._poll_timer:     Optional[QTimer] = None
        self._watchdog_timer: Optional[QTimer] = None

    def start_watchdog(self):
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._drain_events)
        self._poll_timer.start(250)
        self._watchdog_timer = QTimer(self)
        self._watchdog_timer.timeout.connect(self._check_stalled)
        self._watchdog_timer.start(30_000)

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
                _, id_, ok, error, filesize = event
                self._handle_done(id_, ok, error, filesize)
                changed = True
        if changed:
            self.updated.emit()

    def _handle_done(self, id_: str, ok: bool, error: str, filesize: int):
        from .settings_history import history
        with self._lock:
            entry = self._active.pop(id_, None)
            if not entry:
                return
            item = entry[0]
            if ok:
                item.status   = "completed"
                item.progress = 100
                item.filesize = filesize
                self._completed.append(item)
                if len(self._completed) > 100:
                    self._completed.pop(0)
            else:
                item.status = "cancelled" if "Cancelled" in error else "failed"
                item.error  = error
                self._failed.append(item)
                if len(self._failed) > 50:
                    self._failed.pop(0)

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
        })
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
        self.updated.emit()

    def _dispatch(self):
        with self._lock:
            self._active = {
                k: v for k, v in self._active.items() if v[1].is_alive()
            }
            slots     = self.max_workers - len(self._active)
            to_start  = []
            for _ in range(slots):
                if not self._pending:
                    break
                item        = self._pending.popleft()
                item.status = "downloading"
                to_start.append(item)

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

    def cancel_all(self):
        with self._lock:
            workers = [v[2] for v in self._active.values()]
            self._pending.clear()
        for w in workers:
            w.cancel()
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
            with self._lock:
                self._pending.append(item)
        self._dispatch()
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
                "completed": len(self._completed),
                "failed":    len(self._failed),
            }

download_manager = DownloadManager()
