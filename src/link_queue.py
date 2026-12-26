import hashlib
import re
import threading
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from queue import Queue as _Queue
from typing import Dict, List, Optional

import yt_dlp
from PySide6.QtCore import QObject, QTimer, Signal

from .pinterest import fetch_pinterest_info
from .settings_history import settings
from .utils import (
    DEFAULT_USER_AGENT, _flatten_entries, _friendly_error, extract_facebook_id,
    extract_pinterest_id,
    extract_video_id, is_facebook_url, is_pinterest_board_url, is_pinterest_url,
    is_playlist_url, parse_human_bytes, validate_url,
)


class LinkStatus(Enum):
    PENDING    = "pending"
    PROCESSING = "processing"
    AVAILABLE  = "available"
    FAILED     = "failed"

@dataclass
class LinkItem:
    url:        str
    video_id:   str
    status:     LinkStatus = LinkStatus.PENDING
    is_playlist: bool = False
    title:      str = ""
    duration:   int = 0
    views:      int = 0
    channel:    str = ""
    filesize:   int = 0
    playlist_count: int = 0
    playlist_entries: list = field(default_factory=list)
    video_info: dict = field(default_factory=dict)
    error:      str = ""
    added_at:   datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None

    def __hash__(self):
        return hash(self.video_id)

class LinkQueue(QObject):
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
        self._links:       Dict[str, LinkItem] = {}
        self._lock         = threading.Lock()
        self._max_parallel = 3
        self._pending_ids: deque = deque()
        self._active_threads: Dict[str, tuple] = {}
        self._attempts: Dict[str, int] = {}
        self._result_queue: _Queue = _Queue()
        self._poll_timer:     Optional[QTimer] = None
        self._watchdog_timer: Optional[QTimer] = None

    def start_watchdog(self):
        if self._poll_timer is not None:
            return
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._drain_results)
        self._poll_timer.start(250)
        self._watchdog_timer = QTimer(self)
        self._watchdog_timer.timeout.connect(self._check_stalled)
        self._watchdog_timer.start(20_000)

    def _drain_results(self):
        changed = False
        while not self._result_queue.empty():
            try:
                vid_id, success, info, error, attempt = self._result_queue.get_nowait()
            except Exception:
                break
            self._apply_result(vid_id, success, info, error, attempt)
            changed = True
        if changed:
            self.updated.emit()

    def _apply_result(self, vid_id: str, success: bool, info: dict, error: str,
                      attempt: Optional[int] = None):
        with self._lock:
            active = self._active_threads.get(vid_id)
            if attempt is not None and attempt != self._attempts.get(vid_id):
                # A timeout, removal, or retry started a newer attempt. Do not
                # let its late result overwrite the current state.
                if active and active[1] == attempt:
                    self._active_threads.pop(vid_id, None)
                self._dispatch_nolock()
                return
            if active and (attempt is None or active[1] == attempt):
                self._active_threads.pop(vid_id, None)
            if vid_id not in self._links:
                self._dispatch_nolock()
                return
            item = self._links[vid_id]
            if item.status != LinkStatus.PROCESSING:
                self._dispatch_nolock()
                return
            if success and info:
                item.status   = LinkStatus.AVAILABLE
                item.error    = ""
                item.title    = info.get("title", "Unknown")
                item.duration = info.get("duration", 0)
                item.views    = info.get("view_count", 0)
                item.channel  = info.get("uploader", info.get("channel", "Unknown"))
                item.video_info = info
                entries = ([] if is_facebook_url(item.url)
                           else _flatten_entries(info.get("entries", [])))
                if entries:
                    item.is_playlist    = True
                    item.playlist_count = len(entries)
                    item.playlist_entries = [
                        {"id": e.get("id", ""), "title": e.get("title", ""),
                         "url": e.get("url", e.get("webpage_url", ""))}
                        for e in entries if e
                    ]
            else:
                item.status = LinkStatus.FAILED
                item.error  = error or (
                    "Unable to fetch media information" if is_pinterest_url(item.url)
                    else "Unable to fetch video information"
                )
            item.started_at = None
            self._dispatch_nolock()

    def _check_stalled(self):
        now = datetime.now()
        changed = False
        with self._lock:
            for vid_id, item in self._links.items():
                if item.status == LinkStatus.PROCESSING and item.started_at:
                    if (now - item.started_at).total_seconds() > 90:
                        # A timeout cancels only the current attempt. Its late
                        # result must not revive or overwrite the item.
                        self._attempts[vid_id] = self._attempts.get(vid_id, 0) + 1
                        item.status = LinkStatus.FAILED
                        item.error = "Timeout — info fetch took more than 90 s"
                        self._active_threads.pop(vid_id, None)
                        changed = True
            if changed:
                self._dispatch_nolock()
        if changed:
            self.updated.emit()

    def _dispatch(self):
        with self._lock:
            self._dispatch_nolock()

    def _dispatch_nolock(self):
        # Keep completed entries until _apply_result consumes their result.
        # Otherwise a fast worker can be dropped before its result is handled.
        while (len(self._active_threads) < self._max_parallel
               and self._pending_ids):
            vid_id = self._pending_ids.popleft()
            if vid_id not in self._links:
                continue
            item = self._links[vid_id]
            if item.status != LinkStatus.PENDING:
                continue
            item.status     = LinkStatus.PROCESSING
            item.started_at = datetime.now()
            attempt = self._attempts.get(vid_id, 0) + 1
            self._attempts[vid_id] = attempt
            t = threading.Thread(
                target=self._fetch_worker,
                args=(vid_id, item.url, attempt),
                daemon=True,
                name=f"yt-fetch-{vid_id[:8]}",
            )
            self._active_threads[vid_id] = (t, attempt)
            t.start()

    def _fetch_worker(self, vid_id: str, url: str, attempt: int):
        success     = False
        info_result = {}
        error_msg   = ""
        try:
            if is_pinterest_url(url):
                info_result = fetch_pinterest_info(url, {
                    "proxy": settings.get("proxy_url", ""),
                    "timeout": settings.get("pinterest_timeout", 30),
                    "pinterest_board_limit": settings.get("pinterest_board_limit", 100),
                }) or {}
            else:
                facebook = is_facebook_url(url)
                pl_start = settings.get("playlist_start", 1)
                pl_max   = settings.get("playlist_max", 0)
                opts = {
                    "quiet":          True,
                    "no_warnings":    True,
                    "socket_timeout": 20,
                    "extract_flat":   False if facebook else "in_playlist",
                    "noplaylist":     facebook,
                }
                if facebook:
                    opts["skip_download"] = True
                    opts["http_headers"] = {
                        "User-Agent": settings.get("user_agent", "") or DEFAULT_USER_AGENT,
                        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.7",
                    }
                if not facebook:
                    opts["playliststart"] = pl_start
                if pl_max > 0 and not facebook:
                    opts["playlistend"] = pl_start + pl_max - 1
                if facebook:
                    proxy_url = settings.get("proxy_url", "")
                    cookies_browser = settings.get("cookies_browser", "")
                    cookie_file = settings.get("cookie_file", "")
                    raw_rate_limit = settings.get("rate_limit_kbps", 0)
                    rate_limit = parse_human_bytes(raw_rate_limit)
                    if rate_limit and not (
                            isinstance(raw_rate_limit, str)
                            and re.search(r"[A-Za-z]", raw_rate_limit)):
                        # Numeric GUI values are KiB/s, not bytes/s.
                        rate_limit *= 1024
                    if proxy_url:
                        opts["proxy"] = proxy_url
                    if cookies_browser:
                        opts["cookiesfrombrowser"] = (cookies_browser,)
                    elif cookie_file:
                        opts["cookiefile"] = cookie_file
                    if rate_limit:
                        opts["ratelimit"] = rate_limit
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info_result = ydl.extract_info(url, download=False) or {}
                if facebook and info_result:
                    info_result.setdefault("source", "facebook")
                    info_result.setdefault("media_type", "video")
            if not info_result:
                error_msg = ("No media information returned" if is_pinterest_url(url)
                             else "No video information returned")
            else:
                success = True
        except Exception as e:
            error_msg = _friendly_error(str(e))
        finally:
            self._result_queue.put((vid_id, success, info_result, error_msg, attempt))

    # Public API
    def add(self, url: str) -> Optional[str]:
        url = url.strip()
        if not validate_url(url):
            return None
        if ((is_pinterest_url(url) or is_facebook_url(url))
                and not re.match(r'^https?://', url, re.I)):
            url = "https://" + url
        if is_pinterest_url(url):
            pin_id = extract_pinterest_id(url)
            prefix = "pinterest_board" if is_pinterest_board_url(url) else "pinterest"
            identity = pin_id or hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
            vid_id = f"{prefix}_{identity}"
        elif is_facebook_url(url):
            identity = extract_facebook_id(url) or hashlib.sha1(
                url.encode("utf-8")).hexdigest()[:16]
            identity = re.sub(r'[^\w-]', '_', identity)
            vid_id = f"facebook_{identity}"
        else:
            vid_id = extract_video_id(url) or re.sub(r'[^\w-]', '_', url)[-40:]
            if not vid_id:
                vid_id = str(uuid.uuid4())[:12]
        with self._lock:
            if vid_id in self._links:
                existing = self._links[vid_id]
                if existing.status == LinkStatus.FAILED:
                    existing.status     = LinkStatus.PENDING
                    existing.error      = ""
                    existing.started_at = None
                    self._pending_ids.append(vid_id)
                    self._dispatch_nolock()
                    self.updated.emit()
                return None
            item = LinkItem(url=url, video_id=vid_id, is_playlist=is_playlist_url(url))
            self._links[vid_id] = item
            self._pending_ids.append(vid_id)
        self._dispatch()
        self.updated.emit()
        return vid_id

    def remove(self, vid_id: str):
        with self._lock:
            self._links.pop(vid_id, None)
            if vid_id in self._pending_ids:
                self._pending_ids.remove(vid_id)
            self._attempts[vid_id] = self._attempts.get(vid_id, 0) + 1
            self._active_threads.pop(vid_id, None)
            self._dispatch_nolock()
        self.updated.emit()

    def retry(self, vid_id: str):
        with self._lock:
            item = self._links.get(vid_id)
            if item and item.status == LinkStatus.FAILED:
                item.status     = LinkStatus.PENDING
                item.error      = ""
                item.started_at = None
                self._pending_ids.append(vid_id)
            self._dispatch_nolock()
        self.updated.emit()

    def retry_all_failed(self):
        with self._lock:
            for vid_id, item in self._links.items():
                if item.status == LinkStatus.FAILED:
                    item.status     = LinkStatus.PENDING
                    item.error      = ""
                    item.started_at = None
                    self._pending_ids.append(vid_id)
            self._dispatch_nolock()
        self.updated.emit()

    def clear_by_status(self, status: LinkStatus):
        with self._lock:
            to_del = [k for k, v in self._links.items() if v.status == status]
            for k in to_del:
                del self._links[k]
                if k in self._pending_ids:
                    self._pending_ids.remove(k)
                # Invalidate any in-flight result for this id as well.
                self._attempts[k] = self._attempts.get(k, 0) + 1
                self._active_threads.pop(k, None)
            self._dispatch_nolock()
        self.updated.emit()

    def get_all(self) -> List[LinkItem]:
        with self._lock:
            return list(self._links.values())

    def get_available(self) -> List[LinkItem]:
        with self._lock:
            return [v for v in self._links.values() if v.status == LinkStatus.AVAILABLE]

    def get_failed(self) -> List[LinkItem]:
        with self._lock:
            return [v for v in self._links.values() if v.status == LinkStatus.FAILED]

    def counts(self) -> dict:
        with self._lock:
            pending   = sum(1 for v in self._links.values()
                            if v.status in (LinkStatus.PENDING, LinkStatus.PROCESSING))
            available = sum(1 for v in self._links.values() if v.status == LinkStatus.AVAILABLE)
            failed    = sum(1 for v in self._links.values() if v.status == LinkStatus.FAILED)
        return {"pending": pending, "available": available, "failed": failed}

link_queue = LinkQueue()
