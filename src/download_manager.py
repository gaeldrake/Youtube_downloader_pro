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
from .instagram import (
    InstagramCancelled, apply_instagram_network_options,
    download_instagram_thumbnail,
)
from .media_processing import MediaProcessingError, apply_post_processing
from .pinterest import PinterestEngine, PinterestCancelled, PinterestPaused
from .settings_history import (
    history, instagram_settings, pinterest_settings, settings,
)
from .utils import (
    DEFAULT_USER_AGENT, _cleanup_partials, _is_retryable, _parse_timecode,
    _friendly_error, build_audio_format_selector, extract_facebook_id,
    extract_instagram_id, extract_pinterest_id, fmt_bytes, get_download_dir,
    instagram_kind, is_facebook_url, is_instagram_profile_url, is_instagram_url,
    is_pinterest_url,
    normalize_instagram_url, parse_human_bytes,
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
    if is_instagram_profile_url(d.get("url", "")):
        raise ValueError("Instagram profile URLs cannot be restored as media downloads")
    config = d.get("config") or {}
    if not isinstance(config, dict):
        config = {}
    if is_facebook_url(d.get("url", "")):
        config = dict(config)
        config.setdefault("source", "facebook")
    elif is_instagram_url(d.get("url", "")) or config.get("source") == "instagram":
        config = dict(config)
        config.setdefault("source", "instagram")
        config.setdefault(
            "instagram_kind", d.get("instagram_kind") or instagram_kind(d.get("url", "")) or "post",
        )
        instagram_id = config.get("instagram_id") or extract_instagram_id(d.get("url", ""))
        if instagram_id:
            config["instagram_id"] = str(instagram_id)
    return DLItem(
        id=d.get("id") or str(uuid.uuid4()),
        url=d["url"], title=d.get("title", "") or "",
        config=config, save_path=d.get("save_path") or get_download_dir(),
        is_playlist=d.get("is_playlist", False),
        playlist_index=d.get("playlist_index", 0) or 0,
        playlist_total=d.get("playlist_total", 0) or 0,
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
            cancel_requested = (
                self._cancelled or self.item.status == "cancelled"
                or "cancelled" in (err_msg or "").lower()
            )
            if cancel_requested:
                # Pausing keeps partial files so Resume can continue them.
                # A resumed item is also kept: its old worker is finishing,
                # not being cancelled permanently. A late success is allowed
                # to complete a paused/resumed item, but not a cancelled one.
                if self.item.status not in ("paused", "pending"):
                    ok = False
                    is_pinterest = (
                        is_pinterest_url(self.item.url)
                        or self.item.config.get("source") == "pinterest"
                    )
                    if not is_pinterest:
                        _cleanup_partials(self.item.save_path)
                if not ok:
                    err_msg = "Cancelled by user"
            self._push_done(ok, err_msg, filesize, final_path)

    def _do_download(self):
        item = self.item
        if self._cancelled:
            return False, "Cancelled by user", 0, ""
        if is_instagram_profile_url(item.url):
            return False, "Instagram profiles require the separate profile download action", 0, ""

        if is_pinterest_url(item.url) or item.config.get("source") == "pinterest":
            return self._do_pinterest_download()

        instagram = is_instagram_url(item.url) or item.config.get("source") == "instagram"
        if instagram:
            if is_instagram_profile_url(item.url):
                return False, "Instagram profiles require the separate profile download action", 0, ""
            item.url = normalize_instagram_url(item.url) or item.url
            item.config = dict(item.config)
            item.config["source"] = "instagram"
            item.config.setdefault(
                "instagram_kind", instagram_kind(item.url) or "post",
            )
            for key, value in instagram_settings().items():
                item.config.setdefault(key, value)
            instagram_id = item.config.get("instagram_id") or extract_instagram_id(item.url)
            if instagram_id:
                item.config["instagram_id"] = str(instagram_id)
            if item.config.get("thumbnail_only"):
                try:
                    result = download_instagram_thumbnail(
                        item.url, item.save_path, config=item.config,
                        cancel_flag=lambda: self._cancelled, yt_dlp_module=yt_dlp,
                    )
                except InstagramCancelled:
                    return False, "Cancelled by user", 0, ""
                except Exception as exc:
                    return False, _friendly_error(str(exc)), 0, ""
                info = result.get("info") or {}
                if not item.title and info.get("title"):
                    item.title = info["title"]
                item.config["duration"] = info.get("duration") or item.config.get("duration", 0)
                item.config["thumbnail"] = info.get("thumbnail") or item.config.get("thumbnail", "")
                if info.get("id"):
                    item.config["media_id"] = str(info["id"])
                    item.config["instagram_id"] = str(info["id"])
                item.config["instagram_username"] = (
                    item.config.get("instagram_username")
                    or info.get("uploader") or info.get("channel") or ""
                )
                return True, "", result.get("filesize", 0), result.get("final_path", "")

        # Facebook uses the same yt-dlp pipeline as YouTube.  Keep the source
        # explicit so persisted jobs and history redownloads remain recognizable.
        facebook = is_facebook_url(item.url) or item.config.get("source") == "facebook"
        if facebook:
            item.config = dict(item.config)
            item.config["source"] = "facebook"
            if not item.config.get("user_agent"):
                item.config["user_agent"] = DEFAULT_USER_AGENT
            facebook_id = item.config.get("facebook_id") or extract_facebook_id(item.url)
            if facebook_id:
                item.config["facebook_id"] = str(facebook_id)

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
        write_thumb     = cfg.get("write_thumbnail", False)
        embed_metadata  = cfg.get("embed_metadata", True)
        sponsorblock    = cfg.get("sponsorblock", False)
        sb_categories   = cfg.get("sponsorblock_categories") or ["sponsor", "selfpromo", "interaction"]
        pref_pl_folder  = cfg.get("prefer_playlist_folder", True)
        cookies_browser = cfg.get("cookies_browser", "")
        cookie_file     = cfg.get("cookie_file", "")
        user_agent      = cfg.get("user_agent", "")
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
            "noplaylist":                    not is_playlist or facebook,
            "windowsfilenames":              True,
            "overwrites":                    False,
        }

        if is_playlist:
            opts["playliststart"] = pl_start
            if pl_max > 0:
                opts["playlistend"] = pl_start + pl_max - 1

        if cookies_browser:
            opts["cookiesfrombrowser"] = (cookies_browser,)
        elif cookie_file:
            opts["cookiefile"] = cookie_file
        if user_agent:
            opts["http_headers"] = {
                "User-Agent": user_agent,
                "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.7",
            }

        if use_archive:
            opts["download_archive"] = str(Path(item.save_path) / ".downloaded_archive.txt")

        if rate_limit_kbps:
            parsed_rate = parse_human_bytes(rate_limit_kbps)
            if parsed_rate:
                if isinstance(rate_limit_kbps, str) and re.search(r"[A-Za-z]", rate_limit_kbps):
                    opts["ratelimit"] = parsed_rate
                else:
                    # Numeric settings values are KiB/s.
                    opts["ratelimit"] = parsed_rate * 1024

        if proxy_url:
            opts["proxy"] = proxy_url

        if instagram:
            # Instagram needs a browser-like Referer in addition to the
            # shared proxy/cookie/rate-limit settings.  Keep this on the same
            # yt-dlp options dictionary so audio and batch jobs are identical.
            opts = apply_instagram_network_options(opts, cfg)
            opts["noplaylist"] = not is_playlist
            if cfg.get("instagram_save_metadata"):
                opts["writeinfojson"] = True
            if cfg.get("instagram_save_thumbnail"):
                opts["writethumbnail"] = True

        if write_desc:
            opts["writedescription"] = True
        if write_thumb:
            opts["writethumbnail"] = True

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
                if embed_metadata or embed_chapters:
                    pp.append({"key": "FFmpegMetadata", "add_chapters": embed_chapters, "add_metadata": True})
                pp.append({"key": "EmbedThumbnail"})
                opts["writethumbnail"] = True
            elif embed_chapters:
                pp.append({"key": "FFmpegMetadata", "add_chapters": True, "add_metadata": True})

        if instagram and cfg.get("instagram_save_metadata"):
            metadata_pp = next((pp_item for pp_item in pp if pp_item.get("key") == "FFmpegMetadata"), None)
            if metadata_pp is not None:
                metadata_pp["add_metadata"] = True
            else:
                pp.append({"key": "FFmpegMetadata", "add_metadata": True})
        opts["postprocessors"] = pp

        filesize   = 0
        final_path = ""
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(item.url, download=True)
                if not info:
                    return False, "No video information returned", 0, ""
                filesize, final_path, post_error = self._finalize_yt_dlp_result(
                    info, ydl, cfg,
                )
                if post_error:
                    return False, post_error, filesize, final_path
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
                        if not info:
                            return False, "No video information returned", 0, ""
                        filesize, final_path, post_error = self._finalize_yt_dlp_result(
                            info, ydl2, cfg,
                        )
                        if post_error:
                            return False, post_error, filesize, final_path
                    return True, "", filesize, final_path
                except Exception as e2:
                    return False, _friendly_error(str(e2)), 0, ""
            return False, _friendly_error(msg), 0, ""

    def _finalize_yt_dlp_result(self, info: dict, ydl, cfg: dict):
        """Return ``(filesize, final_path, error)`` for a yt-dlp download."""
        item = self.item
        if not item.title:
            item.title = info.get("title") or item.title
        item.config["duration"] = info.get("duration") or item.config.get("duration", 0)
        item.config["thumbnail"] = info.get("thumbnail") or item.config.get("thumbnail", "")
        if info.get("id"):
            item.config["media_id"] = str(info["id"])
        if item.config.get("source") == "instagram":
            item.config["instagram_id"] = str(
                info.get("id") or item.config.get("instagram_id") or extract_instagram_id(item.url) or ""
            )
            item.config["instagram_kind"] = (
                item.config.get("instagram_kind") or instagram_kind(item.url) or "post"
            )
            item.config["instagram_username"] = (
                item.config.get("instagram_username")
                or info.get("uploader") or info.get("channel") or ""
            )

        requested_files = [
            download["filepath"] for download in info.get("requested_downloads") or []
            if download.get("filepath")
        ]
        prepared_files = []
        try:
            prepared = ydl.prepare_filename(info)
            if prepared:
                base = Path(prepared)
                extensions = (
                    [cfg.get("format", "mp3")] if cfg.get("type") == "audio"
                    else ["mp4", "mkv", "webm", "mov", "avi"]
                )
                prepared_files = [prepared] + [
                    str(base.with_suffix("." + ext.lstrip("."))) for ext in extensions
                ]
        except Exception:
            pass
        candidates = list(dict.fromkeys(prepared_files + requested_files))
        existing = [Path(path) for path in candidates if path and Path(path).is_file()]
        expected_extension = str(cfg.get("format", "")).lower().lstrip(".")
        matching = [
            path for path in existing
            if expected_extension and path.suffix.lower().lstrip(".") == expected_extension
        ]
        # Prefer the requested container, then the newest produced file.  This
        # handles yt-dlp versions that leave the source and extracted audio in
        # the same directory.
        pool = matching or existing
        final_path = str(max(pool, key=lambda path: path.stat().st_mtime)) if pool else ""
        if not final_path and requested_files:
            final_path = requested_files[0]
        elif not final_path and candidates:
            final_path = candidates[0]
        requested_processing = cfg.get("type") != "audio" and any(cfg.get(key) for key in (
            "trim_start", "trim_end", "compress", "watermark_text", "convert_to",
        ))
        if requested_processing and (not final_path or not Path(final_path).is_file()):
            return 0, "", "Downloaded file not found for FFmpeg post-processing"
        reported_size = info.get("filesize") or info.get("filesize_approx") or 0
        if final_path and Path(final_path).is_file():
            if requested_processing:
                try:
                    final_path = apply_post_processing(
                        final_path, cfg, cancel_flag=lambda: self._cancelled,
                    )
                except MediaProcessingError as exc:
                    return 0, final_path, str(exc)
                except Exception as exc:
                    return 0, final_path, _friendly_error(str(exc))
            try:
                actual_size = Path(final_path).stat().st_size
                filesize = actual_size if requested_processing else (reported_size or actual_size)
            except OSError:
                filesize = reported_size
        else:
            filesize = reported_size
        return filesize, final_path, ""

    def _pinterest_progress(self, downloaded, total, speed, eta):
        pct = (downloaded / total * 100) if total else 0
        speed_text = f"{fmt_bytes(speed)}/s" if speed else ""
        eta_text = f"{int(eta) // 60}:{int(eta) % 60:02d}" if eta else ""
        self._push_progress(pct, speed_text, eta_text, total or downloaded)

    def _do_pinterest_download(self):
        item = self.item
        if not check_disk_space(item.save_path):
            return False, "Insufficient disk space (less than 500 MB free)", 0, ""
        engine_config = dict(item.config)
        engine_config["output_dir"] = item.save_path
        engine_config["proxy"] = (
            engine_config.get("proxy_url") or engine_config.get("proxy")
            or settings.get("proxy_url", "")
        )
        engine_config["rate_limit"] = engine_config.get("rate_limit_kbps", 0)
        for key, value in pinterest_settings().items():
            engine_config.setdefault(key, value)
        engine = PinterestEngine(engine_config)
        cached_data = item.config.get("pinterest_data")
        cached_info = None
        if cached_data:
            cached_id = (
                item.config.get("pin_id") or extract_pinterest_id(item.url)
                or (cached_data.get("metadata") or {}).get("pin_id")
            )
            if cached_id:
                cached_info = {
                    "id": str(cached_id),
                    "title": item.title,
                    "pinterest": cached_data,
                    "media_type": item.config.get("media_type", "video"),
                }
            else:
                # A short pin.it URL must be resolved once so its canonical
                # numeric pin ID is used for naming and duplicate detection.
                cached_data = None
        try:
            result = engine.download_pin(
                item.url,
                item.save_path,
                progress_callback=self._pinterest_progress,
                cancel_flag=lambda: self._cancelled,
                cached_info=cached_info,
            )
        except PinterestCancelled:
            return False, "Cancelled by user", 0, ""
        except PinterestPaused:
            return False, "Paused by user", 0, ""
        except Exception as exc:
            return False, _friendly_error(str(exc)), 0, ""
        finally:
            if item.status == "cancelled":
                cleanup = getattr(engine, "cleanup_partials", None)
                if callable(cleanup):
                    cleanup()
        if result.get("pin_id"):
            item.config["pin_id"] = result["pin_id"]
        item.config["media_type"] = result.get(
            "media_type", item.config.get("media_type", "video"))
        if result.get("format"):
            item.config["format"] = result["format"]
        return True, "", result.get("filesize", 0), result.get("final_path", "")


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
        self._resume_requested = set()
        self._queue_loaded = False

    def start_watchdog(self):
        if self._poll_timer is not None:
            return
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
                # Active items are included as well: if the application crashes,
                # they must be queued again on the next start. Cancelled items
                # are deliberately excluded.
                candidates = [entry[0] for entry in self._active.values()]
                candidates.extend(self._pending)
                candidates.extend(self._paused)
                items = []
                seen = set()
                for item in candidates:
                    if item.id in seen or item.status == "cancelled":
                        continue
                    seen.add(item.id)
                    items.append(item)
                data = [_dlitem_to_dict(i) for i in items]
            atomic_write_json(self._queue_file, data)
        except Exception as e:
            logging.error(f"persist queue failed: {e}")

    def load_persisted_queue(self):
        if self._queue_loaded:
            return
        if not self._queue_file.exists():
            self._queue_loaded = True
            return
        try:
            with open(self._queue_file, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, list):
                raise ValueError("Invalid queue data")
            with self._lock:
                existing = {item.id for item in self._pending}
                existing.update(entry[0].id for entry in self._active.values())
                existing.update(item.id for item in self._paused)
                for entry in data:
                    if not isinstance(entry, dict):
                        logging.error("Skipping invalid queued item: expected an object")
                        continue
                    try:
                        item = _dict_to_dlitem(entry)
                    except (KeyError, TypeError, ValueError, AttributeError) as e:
                        logging.error(f"Skipping invalid queued item: {e}")
                        continue
                    if item.id not in existing:
                        self._pending.append(item)
                        existing.add(item.id)
            self._queue_loaded = True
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
                        # Events already queued by a worker can arrive after
                        # pause()/cancel(). They must not resurrect the item.
                        if item.status not in ("paused", "cancelled"):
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
        error = error or ""
        retry_scheduled = False
        defer = False
        with self._lock:
            entry = self._active.pop(id_, None)
            if not entry:
                return
            item = entry[0]

            if id_ in self._resume_requested and not ok:
                # The old worker has stopped. Requeue only now, so resume
                # cannot start a second worker alongside the old one.
                self._resume_requested.discard(id_)
                self._paused[:] = [i for i in self._paused if i.id != id_]
                item.status = "pending"
                item.error = ""
                item.processing_started_at = None
                item.next_retry_at = None
                self._pending.append(item)
                defer = True
            elif item.status == "paused" and not ok:
                # Keep the paused item visible until the user resumes or
                # cancels it, but do not write a failed history entry.
                if all(i.id != id_ for i in self._paused):
                    self._paused.append(item)
                defer = True
            else:
                if ok:
                    # A late successful result wins over a pending resume.
                    self._resume_requested.discard(id_)
                    self._paused[:] = [i for i in self._paused if i.id != id_]
                if item.status == "cancelled":
                    ok = False
                    error = error or "Cancelled by user"
                if ok:
                    item.status = "completed"
                    item.progress = 100
                    item.filesize = filesize
                    item.final_path = final_path
                    item.error = ""
                    item.next_retry_at = None
                    self._completed.append(item)
                    if len(self._completed) > 100:
                        self._completed.pop(0)
                else:
                    is_cancelled = item.status == "cancelled" or "cancelled" in error.lower()
                    if (not is_cancelled and _is_retryable(error)
                            and item.retry_count < len(self._RETRY_DELAYS)):
                        delay = self._RETRY_DELAYS[item.retry_count]
                        item.retry_count += 1
                        item.status = "retry_wait"
                        item.next_retry_at = datetime.now() + timedelta(seconds=delay)
                        item.error = f"{error} — retrying in {delay}s"
                        self._pending.append(item)
                        retry_scheduled = True
                    else:
                        item.status = "cancelled" if is_cancelled else "failed"
                        item.error = error
                        item.next_retry_at = None
                        self._failed.append(item)
                        if len(self._failed) > 50:
                            self._failed.pop(0)

        if defer or retry_scheduled:
            self._persist_queue()
            self.updated.emit()
            self._dispatch()
            return

        cfg = item.config
        thumbnail_only = bool(cfg.get("thumbnail_only"))
        history.add({
            "title":       item.title,
            "url":         item.url,
            "type":        "thumbnail" if thumbnail_only else cfg.get("type", "video"),
            "quality":     "thumbnail" if thumbnail_only else cfg.get("quality", ""),
            "format":      (
                Path(final_path).suffix.lstrip(".") if thumbnail_only and final_path
                else cfg.get("format", "")
            ),
            "status":      "completed" if ok else "failed",
            "filesize":    filesize,
            "is_playlist": item.is_playlist,
            "source":      cfg.get("source", "youtube"),
            "media_type":  "thumbnail" if thumbnail_only else cfg.get("media_type", cfg.get("type", "video")),
            "pin_id":      cfg.get("pin_id", ""),
            "facebook_id": cfg.get(
                "facebook_id",
                cfg.get("media_id", "") if cfg.get("source") == "facebook" else "",
            ),
            "instagram_id": cfg.get("instagram_id") or (
                cfg.get("media_id", "") if cfg.get("source") == "instagram" else ""
            ),
            "instagram_kind": cfg.get("instagram_kind", ""),
            "instagram_username": cfg.get("instagram_username", ""),
            "duration":    cfg.get("duration", ""),
            "final_path":  final_path,
            "error":       error if not ok else "",
        })

        if ok:
            notify_path = final_path or item.save_path
            self.download_completed.emit(item.title, notify_path)

        self._persist_queue()
        self.updated.emit()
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
        if is_instagram_profile_url(item.url):
            raise ValueError("Instagram profile URLs require the profile download action")
        if is_facebook_url(item.url) or item.config.get("source") == "facebook":
            if not re.match(r'^https?://', item.url, re.I):
                item.url = "https://" + item.url.strip()
            item.config = dict(item.config)
            item.config["source"] = "facebook"
            facebook_id = item.config.get("facebook_id") or extract_facebook_id(item.url)
            if facebook_id:
                item.config["facebook_id"] = str(facebook_id)
        elif is_instagram_url(item.url) or item.config.get("source") == "instagram":
            if is_instagram_profile_url(item.url):
                raise ValueError("Instagram profile URLs require the profile download action")
            if not re.match(r'^https?://', item.url, re.I):
                item.url = "https://" + item.url.strip()
            item.url = normalize_instagram_url(item.url) or item.url
            item.config = dict(item.config)
            item.config["source"] = "instagram"
            item.config.setdefault(
                "instagram_kind", instagram_kind(item.url) or "post",
            )
            for key, value in instagram_settings().items():
                item.config.setdefault(key, value)
            instagram_id = item.config.get("instagram_id") or extract_instagram_id(item.url)
            if instagram_id:
                item.config["instagram_id"] = str(instagram_id)
        elif is_pinterest_url(item.url):
            if not re.match(r'^https?://', item.url, re.I):
                item.url = "https://" + item.url.strip()
            item.config = dict(item.config)
            item.config["source"] = "pinterest"
            item.config.setdefault("media_type", item.config.get("type", "video"))
            for key, value in pinterest_settings().items():
                item.config.setdefault(key, value)
            pin_id = item.config.get("pin_id") or extract_pinterest_id(item.url)
            if pin_id:
                item.config["pin_id"] = str(pin_id)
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
            # Do not remove entries just because their thread has ended. The
            # done event may still be waiting in _event_queue; removing the
            # entry here would lose the result and its history entry.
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
                item.next_retry_at = None
                item.processing_started_at = None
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
                item = entry[0]
                entry[2].cancel()
                item.status = "cancelled"
                item.error = "Cancelled by user"
                self._resume_requested.discard(id_)
                self._paused[:] = [i for i in self._paused if i.id != id_]
            else:
                for it in list(self._pending):
                    if it.id == id_:
                        it.status = "cancelled"
                        it.error = "Cancelled by user"
                        self._pending.remove(it)
                        if all(i.id != it.id for i in self._failed):
                            self._failed.append(it)
                        break
                for it in list(self._paused):
                    if it.id == id_:
                        it.status = "cancelled"
                        it.error = "Cancelled by user"
                        self._paused.remove(it)
                        self._resume_requested.discard(id_)
                        if all(i.id != it.id for i in self._failed):
                            self._failed.append(it)
                        break
        self._persist_queue()
        self.updated.emit()
        self._dispatch()

    def pause(self, id_: str):
        with self._lock:
            entry = self._active.get(id_)
            if not entry:
                return
            item, thread, worker = entry
            if item.status in ("paused", "cancelled"):
                return
            worker.cancel()
            item.status = "paused"
            item.error = "Paused by user"
            self._resume_requested.discard(id_)
            if all(i.id != id_ for i in self._paused):
                self._paused.append(item)
        self._persist_queue()
        self.updated.emit()

    def resume(self, id_: str):
        waiting_for_worker = False
        with self._lock:
            item = next((i for i in self._paused if i.id == id_), None)
            if not item:
                return
            if item.id in self._active:
                # The previous worker is still finishing. Defer the requeue
                # until its done event has been consumed.
                self._resume_requested.add(item.id)
                item.error = ""
                waiting_for_worker = True
            else:
                self._paused.remove(item)
                item.status = "pending"
                item.error = ""
                item.processing_started_at = None
                item.next_retry_at = None
                self._pending.append(item)
        if not waiting_for_worker:
            self._dispatch()
        self._persist_queue()
        self.updated.emit()

    def cancel_all(self):
        workers = []
        threads = []
        with self._lock:
            active_entries = list(self._active.values())
            active_ids = {entry[0].id for entry in active_entries}
            for item, thread, worker in active_entries:
                item.status = "cancelled"
                item.error = "Cancelled by user"
                self._resume_requested.discard(item.id)
                workers.append(worker)
                threads.append(thread)

            pending_items = list(self._pending)
            paused_items = list(self._paused)
            self._pending.clear()
            self._paused.clear()
            for item in pending_items + paused_items:
                if item.id in active_ids:
                    continue
                item.status = "cancelled"
                item.error = "Cancelled by user"
                self._resume_requested.discard(item.id)
                if all(i.id != item.id for i in self._failed):
                    self._failed.append(item)

        for worker in workers:
            worker.cancel()
        for thread in threads:
            thread.join(timeout=3)
        self._persist_queue()
        self.updated.emit()
        self._dispatch()

    def shutdown(self):
        """Finalize finished work and leave unfinished work recoverable.

        The exit flow cannot rely on the Qt timer running after QApplication.quit.
        Drain events explicitly, then persist any worker that did not finish
        before the process exits so a later start can queue it again.
        """
        self._drain_events()
        self.cancel_all()
        self._drain_events()
        with self._lock:
            for item, _, __ in self._active.values():
                if item.status == "cancelled":
                    item.status = "pending"
                    item.error = "Interrupted — queued for next start"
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
            seen = set()
            groups = [
                [entry[0] for entry in self._active.values()],
                list(self._pending),
                list(self._paused),
                list(reversed(self._completed[-20:])),
                list(reversed(self._failed[-10:])),
            ]
            for group in groups:
                for item in group:
                    if item.id not in seen:
                        seen.add(item.id)
                        items.append(item)
            return items

    def get_active(self) -> List[DLItem]:
        with self._lock:
            return [
                item for item, _, __ in self._active.values()
                if item.status not in ("paused", "cancelled")
            ]

    def stats(self) -> dict:
        with self._lock:
            active_items = [entry[0] for entry in self._active.values()]
            paused_ids = {item.id for item in self._paused}
            paused_ids.update(item.id for item in active_items if item.status == "paused")
            active_count = sum(
                item.status not in ("paused", "cancelled") for item in active_items
            )
            # A cancelled active item is already presented as failed in the
            # UI, even while its worker is finishing.
            failed_count = len(self._failed) + sum(
                item.status == "cancelled" for item in active_items
            )
            return {
                "active":    active_count,
                "pending":   len(self._pending),
                "paused":    len(paused_ids),
                "completed": len(self._completed),
                "failed":    failed_count,
            }

download_manager = DownloadManager()
