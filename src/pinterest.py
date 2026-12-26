"""Public Pinterest pin/board resolution and direct media downloads.

The application uses this module only for Pinterest URLs.  YouTube links stay
on the yt-dlp path.  The implementation intentionally uses Python's standard
library so adding Pinterest support does not add another required package.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener, urlopen

from .utils import (
    clean_filename,
    extract_pinterest_id,
    is_pinterest_board_url,
    is_pinterest_url,
    pinterest_kind,
)


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
CHUNK_SIZE = 64 * 1024
MAX_JSON_DEPTH = 50
MAX_PAGE_BYTES = 25 * 1024 * 1024


class PinterestError(Exception):
    """A Pinterest page or media could not be retrieved."""


class PinterestCancelled(PinterestError):
    """The user cancelled the current transfer."""


class PinterestPaused(PinterestError):
    """The current transfer was paused; its partial file is retained."""


def _media_url(value) -> str:
    if not isinstance(value, str):
        return ""
    return (
        value.strip()
        .replace("\\/", "/")
        .replace("\\u002F", "/")
        .replace("&amp;", "&")
    )


def _is_pinimg_url(value: str) -> bool:
    try:
        host = (urlparse(value).hostname or "").lower()
    except ValueError:
        return False
    return host == "pinimg.com" or host.endswith(".pinimg.com")


def _is_video_url(value: str) -> bool:
    try:
        path = (urlparse(value).path or "").lower()
    except ValueError:
        return False
    return path.endswith((".mp4", ".webm", ".mov")) or "/videos/" in path


def _is_image_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    path = (parsed.path or "").lower()
    return path.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif"))


def _extension(url: str, default: str) -> str:
    try:
        suffix = Path(urlparse(url).path).suffix.lower().lstrip(".")
    except ValueError:
        suffix = ""
    if not suffix:
        suffix = mimetypes.guess_extension(default) or ""
        suffix = suffix.lstrip(".")
    return suffix or default.lstrip(".")


def _safe_name(value, fallback: str = "pinterest", max_len: int = 180) -> str:
    if value is None or not str(value).strip():
        return fallback
    # clean_filename also removes path separators and control characters.
    name = clean_filename(str(value))[:max_len].strip(" .")
    if not name or name == "video" and not str(value).strip():
        name = fallback
    reserved = {"CON", "PRN", "AUX", "NUL"}
    reserved.update(f"COM{i}" for i in range(1, 10))
    reserved.update(f"LPT{i}" for i in range(1, 10))
    if name.split(".")[0].upper() in reserved:
        name = "_" + name
    return name[:max_len] or fallback


def _quality_height(value) -> Optional[int]:
    match = re.search(r"(\d{3,4})\s*p?", str(value or "").lower())
    return int(match.group(1)) if match else None


class PinterestEngine:
    """Resolve public pins/boards and download their direct media files."""

    def __init__(self, config: Optional[dict] = None, opener=None):
        self.config = dict(config or {})
        # An opener can be injected by tests or callers with a custom transport.
        self._opener = opener
        self._partial_files = set()

    def _open(self, url: str, method: str = "GET", headers: Optional[dict] = None,
              session=None):
        request_headers = {
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "identity",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        request_headers.update(headers or {})
        request = Request(url, headers=request_headers, method=method)
        try:
            timeout_value = self.config.get(
                "timeout", self.config.get("pinterest_timeout", 30))
            timeout = max(1.0, float(timeout_value or 30))
        except (TypeError, ValueError):
            timeout = 30.0
        opener = session if hasattr(session, "open") else self._opener
        if opener is not None:
            if hasattr(opener, "open"):
                return opener.open(request, timeout=timeout)
            if callable(opener):
                return opener(request, timeout=timeout)
        proxy = self.config.get("proxy_url") or self.config.get("proxy") or ""
        if proxy:
            opener = build_opener(ProxyHandler({"http": proxy, "https": proxy}))
            return opener.open(request, timeout=timeout)
        return urlopen(request, timeout=timeout)

    @staticmethod
    def _status(response) -> int:
        try:
            return int(getattr(response, "status", getattr(response, "status_code", 200)) or 200)
        except (TypeError, ValueError):
            return 200

    @staticmethod
    def _header(response, name: str, default: str = "") -> str:
        headers = getattr(response, "headers", {}) or {}
        try:
            value = headers.get(name)
            if value is None:
                value = next(
                    (value for key, value in headers.items()
                     if str(key).lower() == name.lower()), None)
            return value or default
        except AttributeError:
            return default

    @staticmethod
    def _response_url(response, fallback: str) -> str:
        getter = getattr(response, "geturl", None)
        if callable(getter):
            try:
                return getter() or fallback
            except Exception:
                pass
        return getattr(response, "url", None) or fallback

    @staticmethod
    def _close(response):
        closer = getattr(response, "close", None)
        if callable(closer):
            try:
                closer()
            except Exception:
                pass

    def _fetch_page(self, url: str, session=None):
        try:
            response = self._open(url, session=session)
        except HTTPError as exc:
            raise PinterestError(f"Pinterest returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise PinterestError(f"Pinterest network error: {exc}") from exc
        try:
            status = self._status(response)
            if status >= 400:
                raise PinterestError(f"Pinterest returned HTTP {status}")
            try:
                raw = response.read(MAX_PAGE_BYTES + 1)
            except TypeError:
                raw = response.read()
            if len(raw) > MAX_PAGE_BYTES:
                raise PinterestError("Pinterest page is too large to process")
            final_url = self._response_url(response, url)
            content_type = self._header(response, "Content-Type", "text/html")
            charset_match = re.search(r"charset=([\w-]+)", content_type, re.I)
            charset = charset_match.group(1) if charset_match else "utf-8"
            if isinstance(raw, str):
                text = raw
            else:
                try:
                    text = raw.decode(charset, errors="replace")
                except LookupError:
                    text = raw.decode("utf-8", errors="replace")
            return text, final_url
        except PinterestError:
            raise
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise PinterestError(f"Pinterest network error: {exc}") from exc
        finally:
            self._close(response)

    def fetch_page(self, url: str, session=None) -> str:
        """Fetch a public page, following redirects such as pin.it links."""
        return self._fetch_page(url, session=session)[0]

    def resolve_url(self, url: str, session=None) -> str:
        url = url.strip()
        if is_pinterest_url(url) and not re.match(r"^https?://", url, re.I):
            url = "https://" + url
        if pinterest_kind(url) != "short":
            return url
        try:
            response = self._open(url, method="HEAD", session=session)
            try:
                final_url = self._response_url(response, url)
            finally:
                self._close(response)
            if final_url and final_url != url:
                return final_url
        except Exception:
            # Some servers do not implement HEAD.  A normal GET below follows
            # the same redirect and also gives us a useful error if it fails.
            pass
        return self._fetch_page(url, session=session)[1]

    def _json_documents(self, page: str):
        for match in re.finditer(
                r"<script\b([^>]*)>(.*?)</script>", page, re.I | re.S):
            attrs, body = match.group(1), match.group(2).strip()
            is_data = bool(re.search(
                r"id\s*=\s*[\"'](?:__PWS_DATA__|__NEXT_DATA__)[\"']", attrs, re.I))
            if not is_data and "application/json" not in attrs.lower():
                continue
            try:
                yield json.loads(html_lib.unescape(body))
            except (json.JSONDecodeError, TypeError, ValueError):
                continue

    @staticmethod
    def _dedupe(items: List[dict]) -> List[dict]:
        seen = set()
        result = []
        for item in items:
            url = item.get("url", "")
            if url and url not in seen:
                seen.add(url)
                result.append(item)
        return result

    def _add_video(self, result: dict, url, quality="", width=0, height=0,
                   duration=0, force: bool = False):
        url = _media_url(url)
        if not url.startswith(("http://", "https://")) or not _is_pinimg_url(url):
            return
        if not force and not _is_video_url(url):
            return
        result["videos"].append({
            "url": url,
            "quality": str(quality or self._guess_quality(url)),
            "width": int(width or 0),
            "height": int(height or 0),
            "duration": int(duration or 0),
        })

    def _add_image(self, result: dict, url, size="", width=0, height=0,
                   force: bool = False):
        url = _media_url(url)
        if not url.startswith(("http://", "https://")) or not _is_pinimg_url(url):
            return
        if not force and not _is_image_url(url):
            return
        result["images"].append({
            "url": url,
            "size": str(size or "original"),
            "width": int(width or 0),
            "height": int(height or 0),
        })

    def _recurse(self, obj, result: dict, depth: int = 0):
        if depth > MAX_JSON_DEPTH or obj is None:
            return
        if isinstance(obj, dict):
            video_list = obj.get("video_list")
            if isinstance(video_list, dict):
                for quality, info in video_list.items():
                    if isinstance(info, dict):
                        self._add_video(
                            result, info.get("url"), quality,
                            info.get("width", 0), info.get("height", 0),
                            info.get("duration", 0), force=True,
                        )
            video_info = obj.get("video_info")
            if isinstance(video_info, dict):
                self._add_video(
                    result, video_info.get("url"), video_info.get("quality", ""),
                    video_info.get("width", 0), video_info.get("height", 0),
                    video_info.get("duration", 0), force=True,
                )
            images = obj.get("images")
            if isinstance(images, dict):
                for size, info in images.items():
                    if isinstance(info, dict):
                        self._add_image(
                            result, info.get("url"), size,
                            info.get("width", 0), info.get("height", 0), force=True,
                        )
            if obj.get("url"):
                url = obj.get("url")
                if _is_video_url(_media_url(url)):
                    self._add_video(
                        result, url, obj.get("quality", ""), obj.get("width", 0),
                        obj.get("height", 0), obj.get("duration", 0),
                    )
                elif _is_image_url(_media_url(url)):
                    self._add_image(
                        result, url, obj.get("size", ""), obj.get("width", 0),
                        obj.get("height", 0),
                    )
            metadata = result["metadata"]
            for key in ("title", "grid_title", "seo_title"):
                value = obj.get(key)
                if isinstance(value, str) and value.strip() and not metadata.get("title"):
                    metadata["title"] = value.strip()
            if isinstance(obj.get("description"), str) and not metadata.get("description"):
                metadata["description"] = obj["description"].strip()
            pinner = obj.get("pinner")
            if isinstance(pinner, dict):
                if not metadata.get("author"):
                    metadata["author"] = pinner.get("full_name") or pinner.get("username") or ""
                if not metadata.get("author_username") and pinner.get("username"):
                    metadata["author_username"] = pinner["username"]
            board = obj.get("board")
            if isinstance(board, dict) and not metadata.get("board") and board.get("name"):
                metadata["board"] = board["name"]
            if obj.get("type") == "pin" and obj.get("id") and not metadata.get("pin_id"):
                metadata["pin_id"] = str(obj["id"])
            for value in obj.values():
                self._recurse(value, result, depth + 1)
        elif isinstance(obj, list):
            for value in obj:
                self._recurse(value, result, depth + 1)

    @staticmethod
    def _guess_quality(url: str) -> str:
        lower = url.lower()
        for quality in ("1080p", "720p", "480p", "360p"):
            if quality in lower:
                return quality
        return "unknown"

    def _regex_videos(self, page: str) -> List[dict]:
        result = {"videos": []}
        decoded = html_lib.unescape(page).replace("\\/", "/").replace("\\u002F", "/")
        for match in re.finditer(r"https?://[^\s\"'<>\\]+", decoded):
            url = match.group(0).rstrip("),;")
            if _is_pinimg_url(url) and _is_video_url(url):
                self._add_video(result, url, force=True)
        return result["videos"]

    def _regex_images(self, page: str) -> List[dict]:
        result = {"images": []}
        decoded = html_lib.unescape(page).replace("\\/", "/").replace("\\u002F", "/")
        for match in re.finditer(r"https?://[^\s\"'<>\\]+", decoded):
            url = match.group(0).rstrip("),;")
            if _is_pinimg_url(url) and _is_image_url(url):
                self._add_image(result, url, force=True)
        return result["images"]

    def _pin_candidates(self, obj, pin_id: str, result: List[dict], depth: int = 0):
        if depth > MAX_JSON_DEPTH or obj is None:
            return
        if isinstance(obj, dict):
            if str(obj.get("id", "")) == str(pin_id):
                result.append(obj)
            for value in obj.values():
                self._pin_candidates(value, pin_id, result, depth + 1)
        elif isinstance(obj, list):
            for value in obj:
                self._pin_candidates(value, pin_id, result, depth + 1)

    def extract_pin_data(self, page: str, pin_id: Optional[str] = None) -> dict:
        result = {"videos": [], "images": [], "metadata": {}}
        documents = list(self._json_documents(page))
        candidates: List[dict] = []
        if pin_id:
            for document in documents:
                self._pin_candidates(document, str(pin_id), candidates)
        target = None
        if candidates:
            # A board/page can contain a summary and a full representation of
            # the same pin.  Prefer the representation with actual media.
            def media_count(obj, key):
                value = obj.get(key)
                return len(value) if isinstance(value, (dict, list)) else 0
            target = max(candidates, key=lambda obj: (
                media_count(obj, "images") + media_count(obj, "video_list"),
                bool(obj.get("title") or obj.get("grid_title")),
            ))
        if target is not None:
            self._recurse(target, result)
            # Regex the selected object only, never unrelated recommended pins.
            target_text = json.dumps(target, ensure_ascii=False)
            for video in self._regex_videos(target_text):
                self._add_video(result, video["url"], video.get("quality", ""), force=True)
            for image in self._regex_images(target_text):
                self._add_image(result, image["url"], force=True)
        else:
            for document in documents:
                self._recurse(document, result)
            # Regex fallbacks also cover pages where Pinterest changes the JSON
            # envelope but leaves direct media URLs in the markup.
            for video in self._regex_videos(page):
                self._add_video(result, video["url"], video.get("quality", ""), force=True)
            for image in self._regex_images(page):
                self._add_image(result, image["url"], force=True)
        result["videos"] = self._dedupe(result["videos"])
        result["images"] = self._dedupe(result["images"])
        result["videos"].sort(
            key=lambda item: item.get("width", 0) * item.get("height", 0), reverse=True)
        result["images"].sort(
            key=lambda item: item.get("width", 0) * item.get("height", 0), reverse=True)
        return result

    def select_video(self, videos: List[dict], quality=None) -> Optional[dict]:
        if not videos:
            return None
        quality = quality or self.config.get("quality") or self.config.get(
            "pinterest_quality", "best")
        mp4s = [video for video in videos if ".mp4" in video.get("url", "").lower()]
        pool = list(mp4s or videos)
        pool.sort(
            key=lambda video: video.get("width", 0) * video.get("height", 0),
            reverse=True,
        )
        normalized = str(quality).lower()
        if normalized in ("worst", "lowest", "worst available"):
            return pool[-1]
        if normalized in ("best", "best available", "original", ""):
            return pool[0]
        target = _quality_height(quality)
        if target:
            with_height = [video for video in pool if video.get("height", 0)]
            if with_height:
                return min(with_height, key=lambda video: abs(video["height"] - target))
        normalized_quality = re.sub(r"[^a-z0-9]", "", normalized)
        for video in pool:
            if normalized_quality in re.sub(
                    r"[^a-z0-9]", "", str(video.get("quality", "")).lower()):
                return video
        return pool[0]

    @staticmethod
    def select_image(images: List[dict]) -> Optional[dict]:
        if not images:
            return None
        return max(
            images,
            key=lambda image: (
                image.get("width", 0) * image.get("height", 0),
                image.get("size") == "original",
            ),
        )

    def _find_pin_ids(self, obj, result: Dict[str, dict], depth: int = 0):
        if depth > MAX_JSON_DEPTH or obj is None:
            return
        if isinstance(obj, dict):
            if obj.get("type") == "pin" and obj.get("id"):
                pin_id = str(obj["id"])
                result.setdefault(pin_id, {
                    "id": pin_id,
                    "title": obj.get("title") or obj.get("grid_title") or f"Pinterest pin {pin_id}",
                    "url": f"https://www.pinterest.com/pin/{pin_id}/",
                })
            for value in obj.values():
                self._find_pin_ids(value, result, depth + 1)
        elif isinstance(obj, list):
            for value in obj:
                self._find_pin_ids(value, result, depth + 1)

    def extract_pins_from_board(self, board_url: str, max_pins: Optional[int] = None,
                                session=None) -> List[str]:
        board_url = board_url.strip()
        if is_pinterest_url(board_url) and not re.match(r"^https?://", board_url, re.I):
            board_url = "https://" + board_url
        page, _ = self._fetch_page(board_url, session=session)
        entries: Dict[str, dict] = {}
        decoded = html_lib.unescape(page).replace("\\/", "/").replace("\\u002F", "/")
        for match in re.finditer(r"/pin/[^/?#\"'<>\s]+", decoded):
            pin_path = match.group(0)
            pin_id = extract_pinterest_id("https://www.pinterest.com" + pin_path)
            if not pin_id:
                continue
            entries.setdefault(pin_id, {
                "id": pin_id,
                "title": f"Pinterest pin {pin_id}",
                "url": f"https://www.pinterest.com/pin/{pin_id}/",
            })
        for document in self._json_documents(page):
            self._find_pin_ids(document, entries)
        try:
            limit = int(max_pins or self.config.get("pinterest_board_limit", 100) or 100)
        except (TypeError, ValueError):
            limit = 100
        limit = max(1, min(500, limit))
        return [entry["url"] for entry in list(entries.values())[:limit]]

    def fetch_info(self, url: str) -> dict:
        url = url.strip()
        if is_pinterest_url(url) and not re.match(r"^https?://", url, re.I):
            url = "https://" + url
        if is_pinterest_board_url(url):
            urls = self.extract_pins_from_board(url)
            if not urls:
                raise PinterestError("No public pins were found in this Pinterest board")
            entries = []
            for pin_url in urls:
                pin_id = extract_pinterest_id(pin_url) or hashlib.sha1(
                    pin_url.encode("utf-8")).hexdigest()[:12]
                entries.append({
                    "id": pin_id,
                    "title": f"Pinterest pin {pin_id}",
                    "url": pin_url,
                })
            return {
                "id": hashlib.sha1(url.encode("utf-8")).hexdigest()[:16],
                "title": "Pinterest board",
                "uploader": "Pinterest",
                "channel": "Pinterest",
                "entries": entries,
                "is_playlist": True,
                "source": "pinterest",
                "media_type": "board",
                "webpage_url": url,
            }
        if not is_pinterest_url(url):
            raise PinterestError("Invalid Pinterest URL")
        page, final_url = self._fetch_page(url)
        pin_id = extract_pinterest_id(final_url) or extract_pinterest_id(url)
        data = self.extract_pin_data(page, pin_id=pin_id)
        if not data["videos"] and not data["images"]:
            raise PinterestError(
                "No public image or video was found. The pin may be private or unavailable.")
        if not pin_id:
            pin_id = data["metadata"].get("pin_id") or hashlib.sha1(
                final_url.encode("utf-8")).hexdigest()[:16]
        metadata = data["metadata"]
        metadata.setdefault("pin_id", str(pin_id))
        title = metadata.get("title") or f"Pinterest pin {pin_id}"
        author = metadata.get("author") or "Pinterest"
        videos = data["videos"]
        media_type = "video" if videos else "image"
        formats = []
        for video in videos:
            formats.append({
                "format_id": video.get("quality", "unknown"),
                "url": video["url"],
                "ext": _extension(video["url"], "mp4"),
                "height": video.get("height", 0),
                "width": video.get("width", 0),
                "filesize": 0,
            })
        return {
            "id": str(pin_id),
            "title": title,
            "uploader": author,
            "channel": author,
            "duration": max((video.get("duration", 0) for video in videos), default=0),
            "view_count": 0,
            "webpage_url": (
                f"https://www.pinterest.com/pin/{pin_id}/"
                if str(pin_id).isdigit() else final_url
            ),
            "source": "pinterest",
            "media_type": media_type,
            "pinterest": data,
            "formats": formats,
        }

    def generate_filename(self, pin_id, metadata: dict, ext: str = "mp4") -> str:
        pin_id = str(pin_id or "unknown")
        naming = self.config.get("pinterest_naming", self.config.get("naming", "id"))
        title = _safe_name(metadata.get("title", ""), f"pinterest_{pin_id}")
        if naming == "title":
            name = title
        elif naming == "date":
            name = f"{time.strftime('%Y%m%d_%H%M%S')}_{pin_id}"
        elif naming == "custom":
            template = self.config.get(
                "pinterest_naming_template", self.config.get("naming_template", "{id}_{title}"))
            try:
                name = template.format(
                    id=pin_id,
                    title=title,
                    author=_safe_name(metadata.get("author", ""), "unknown"),
                    board=_safe_name(metadata.get("board", ""), "noboard"),
                    date=time.strftime("%Y%m%d"),
                )
            except (KeyError, IndexError, ValueError):
                name = f"pinterest_{pin_id}"
        else:
            name = f"pinterest_{pin_id}"
        name = _safe_name(name, f"pinterest_{pin_id}")
        return f"{name}.{ext.lstrip('.')}"

    def get_output_dir(self, metadata: dict, base: Optional[str] = None) -> str:
        base_path = Path(base or self.config.get("output_dir", "./downloads"))
        organize = self.config.get("pinterest_organize_by", self.config.get("organize_by", "none"))
        if organize == "user":
            component = metadata.get("author_username") or metadata.get("author") or "unknown"
        elif organize == "board":
            component = metadata.get("board") or "unknown"
        elif organize == "date":
            component = time.strftime("%Y-%m-%d")
        else:
            return str(base_path)
        return str(base_path / _safe_name(component, "unknown", 60))

    def download_file(self, url: str, output_path: str,
                      progress_callback: Optional[Callable] = None,
                      cancel_flag: Optional[Callable[[], bool]] = None,
                      pause_flag: Optional[Callable[[], bool]] = None,
                      session=None) -> int:
        """Download with a .part file, HTTP range resume and progress callbacks."""
        if cancel_flag and cancel_flag():
            raise PinterestCancelled("Cancelled by user")
        if pause_flag and pause_flag():
            raise PinterestPaused("Paused by user")
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        partial = output.with_name(output.name + ".part")
        self._partial_files.add(partial)
        resume_pos = partial.stat().st_size if partial.exists() else 0
        headers = {"Range": f"bytes={resume_pos}-"} if resume_pos else {}
        try:
            response = self._open(url, headers=headers, session=session)
        except HTTPError as exc:
            raise PinterestError(f"Media returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise PinterestError(f"Media network error: {exc}") from exc
        try:
            status = self._status(response)
            if status >= 400:
                raise PinterestError(f"Media returned HTTP {status}")
            content_range = self._header(response, "Content-Range", "")
            range_match = re.match(r"bytes\s+(\d+)-(\d+)/(\d+|\*)", content_range, re.I)
            range_start = int(range_match.group(1)) if range_match else None
            range_total = int(range_match.group(3)) if range_match and range_match.group(3).isdigit() else 0
            content_length = int(self._header(response, "Content-Length", "0") or 0)
            append = bool(resume_pos and status == 206 and range_start == resume_pos)
            if append:
                downloaded = resume_pos
                total = range_total or (resume_pos + content_length)
                mode = "ab"
            else:
                downloaded = 0
                total = range_total or content_length
                mode = "wb"
            max_mb = float(self.config.get("pinterest_max_filesize",
                                           self.config.get("max_filesize", 0)) or 0)
            if max_mb > 0 and total > max_mb * 1024 * 1024:
                raise PinterestError(
                    f"File is too large ({total / 1048576:.1f} MB > {max_mb:g} MB)")
            started = time.monotonic()
            start_bytes = downloaded
            rate_kbps = float(self.config.get("rate_limit_kbps",
                                              self.config.get("rate_limit", 0)) or 0)
            with partial.open(mode) as handle:
                while True:
                    if cancel_flag and cancel_flag():
                        raise PinterestCancelled("Cancelled by user")
                    if pause_flag and pause_flag():
                        raise PinterestPaused("Paused by user")
                    chunk = response.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    if max_mb > 0 and downloaded + len(chunk) > max_mb * 1024 * 1024:
                        raise PinterestError("File exceeds the configured maximum size")
                    handle.write(chunk)
                    downloaded += len(chunk)
                    if rate_kbps > 0:
                        expected = downloaded / (rate_kbps * 1024)
                        delay = expected - (time.monotonic() - started)
                        if delay > 0:
                            time.sleep(min(delay, 0.2))
                    if progress_callback:
                        elapsed = max(time.monotonic() - started, 0.001)
                        speed = max(0, downloaded - start_bytes) / elapsed
                        eta = (total - downloaded) / speed if total and speed > 0 else 0
                        progress_callback(downloaded, total, speed, eta)
            if total and downloaded < total:
                # A short response is not a complete file; retain the part file
                # so a later retry can resume it.
                raise PinterestError("Media connection ended before the file was complete")
            os.replace(partial, output)
            self._partial_files.discard(partial)
            if progress_callback:
                progress_callback(downloaded, total or downloaded, 0, 0)
            return downloaded
        except (PinterestCancelled, PinterestPaused):
            raise
        except PinterestError:
            raise
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise PinterestError(f"Media network error: {exc}") from exc
        finally:
            self._close(response)

    def cleanup_partials(self):
        """Remove only partial files opened by this engine instance."""
        for partial in list(self._partial_files):
            try:
                partial.unlink(missing_ok=True)
            except OSError:
                pass
            self._partial_files.discard(partial)

    def convert_format(self, in_path: str, fmt: str) -> str:
        fmt = fmt.lower().lstrip(".")
        source = Path(in_path)
        if fmt == source.suffix.lstrip(".").lower():
            return in_path
        if not shutil.which("ffmpeg"):
            raise PinterestError("FFmpeg is required to convert this Pinterest video")
        output = source.with_suffix("." + fmt)
        command = ["ffmpeg", "-i", str(source), "-y"]
        if fmt == "gif":
            command += ["-vf", "fps=15,scale=480:-1:flags=lanczos", "-loop", "0"]
        elif fmt == "avi":
            command += ["-c:v", "libxvid", "-c:a", "mp3"]
        elif fmt == "mkv":
            command += ["-c", "copy"]
        elif fmt == "webm":
            command += ["-c:v", "libvpx-vp9", "-c:a", "libopus"]
        command.append(str(output))
        try:
            result = subprocess.run(command, capture_output=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise PinterestError(f"FFmpeg conversion failed: {exc}") from exc
        if result.returncode != 0:
            message = result.stderr.decode("utf-8", errors="replace")[-300:]
            raise PinterestError(f"FFmpeg conversion failed: {message}")
        source.unlink(missing_ok=True)
        return str(output)

    def extract_audio(self, in_path: str, fmt: str = "mp3") -> str:
        fmt = fmt.lower().lstrip(".")
        if fmt not in ("mp3", "m4a", "flac", "wav", "aac", "opus"):
            fmt = "mp3"
        if not shutil.which("ffmpeg"):
            raise PinterestError("FFmpeg is required to extract Pinterest audio")
        source = Path(in_path)
        output = source.with_suffix("." + fmt)
        codecs = {
            "mp3": ["-c:a", "libmp3lame", "-q:a", "2"],
            "m4a": ["-c:a", "aac"], "aac": ["-c:a", "aac"],
            "flac": ["-c:a", "flac"], "wav": ["-c:a", "pcm_s16le"],
            "opus": ["-c:a", "libopus"],
        }
        command = ["ffmpeg", "-i", str(source), "-y", "-vn", *codecs[fmt], str(output)]
        try:
            result = subprocess.run(command, capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise PinterestError(f"FFmpeg audio extraction failed: {exc}") from exc
        if result.returncode != 0:
            message = result.stderr.decode("utf-8", errors="replace")[-300:]
            raise PinterestError(f"FFmpeg audio extraction failed: {message}")
        source.unlink(missing_ok=True)
        return str(output)

    def save_metadata_file(self, metadata: dict, filepath: str) -> str:
        output = Path(filepath).with_name(Path(filepath).stem + "_info.json")
        output.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
        return str(output)

    def download_thumbnail(self, images: List[dict], filepath: str,
                           cancel_flag=None) -> Optional[str]:
        image = self.select_image(images)
        if not image:
            return None
        output = Path(filepath)
        thumb = output.with_name(output.stem + "_thumb." + _extension(image["url"], "jpg"))
        try:
            self.download_file(image["url"], str(thumb), cancel_flag=cancel_flag)
            return str(thumb)
        except (PinterestCancelled, PinterestPaused):
            raise
        except Exception:
            # A thumbnail is optional and must not discard a completed pin.
            return None

    def download_pin(self, url: str, output_dir: str,
                     progress_callback: Optional[Callable] = None,
                     cancel_flag: Optional[Callable[[], bool]] = None,
                     cached_info: Optional[dict] = None) -> dict:
        url = url.strip()
        if is_pinterest_url(url) and not re.match(r"^https?://", url, re.I):
            url = "https://" + url
        if cancel_flag and cancel_flag():
            raise PinterestCancelled("Cancelled by user")
        info = cached_info or self.fetch_info(url)
        if cancel_flag and cancel_flag():
            raise PinterestCancelled("Cancelled by user")
        if info.get("entries"):
            raise PinterestError("Select individual pins from the board before downloading")
        data = info.get("pinterest") or {}
        videos = data.get("videos") or []
        images = data.get("images") or []
        metadata = data.get("metadata") or {}
        requested_type = self.config.get("type", "video")
        requested_format = str(self.config.get("format", "mp4") or "mp4").lower()
        if requested_type == "audio" and requested_format not in (
                "mp3", "m4a", "flac", "wav", "aac", "opus"):
            requested_format = "mp3"
        if requested_type == "audio" and not videos:
            raise PinterestError("Audio downloads require a Pinterest video")
        if requested_type == "image" and not images:
            raise PinterestError("This Pinterest pin has no image")

        wants_image = (
            requested_type == "image"
            or (requested_type != "audio" and self.config.get("media_type") == "image")
            or (requested_type == "auto" and not videos)
        )
        if wants_image:
            image = self.select_image(images)
            if not image:
                raise PinterestError("No downloadable Pinterest image was found")
            media = image
            media_type = "image"
            ext = _extension(image["url"], "jpg")
        elif videos:
            video = self.select_video(videos, self.config.get("quality"))
            if not video:
                raise PinterestError("No downloadable Pinterest video was found")
            media = video
            media_type = "video"
            ext = _extension(video["url"], "mp4")
        else:
            raise PinterestError("No downloadable Pinterest media was found")

        candidates = (
            extract_pinterest_id(url), info.get("id"), metadata.get("pin_id"),
        )
        pin_id = next(
            (str(value) for value in candidates
             if value is not None and str(value).strip().lower() not in ("", "unknown", "none")),
            hashlib.sha1(url.encode("utf-8")).hexdigest()[:16],
        )
        metadata.setdefault("pin_id", pin_id)
        destination = Path(self.get_output_dir(metadata, base=output_dir))
        destination.mkdir(parents=True, exist_ok=True)
        source_output = destination / self.generate_filename(pin_id, metadata, ext)
        if media_type == "video":
            if requested_type == "audio":
                final_ext = requested_format
            elif requested_format not in ("", "best"):
                final_ext = requested_format
            else:
                final_ext = ext
        else:
            final_ext = ext
        final_output = source_output.with_suffix("." + final_ext.lstrip("."))
        skip_duplicates = self.config.get(
            "pinterest_skip_duplicates", self.config.get("skip_duplicates", True))
        if final_output.exists() and skip_duplicates:
            return {
                "filesize": final_output.stat().st_size,
                "final_path": str(final_output),
                "media_type": media_type,
                "format": final_output.suffix.lstrip("."),
                "pin_id": pin_id,
                "metadata": metadata,
                "skipped": True,
            }
        output = source_output
        if output.exists():
            # The source and final formats can differ.  Never treat a source
            # left by a failed conversion as a completed requested download.
            output = output.with_name(f"{output.stem}_{uuid.uuid4().hex[:8]}{output.suffix}")
        self.download_file(
            media["url"], str(output), progress_callback=progress_callback,
            cancel_flag=cancel_flag,
        )
        final_path = str(output)
        if cancel_flag and cancel_flag():
            raise PinterestCancelled("Cancelled by user")
        if media_type == "video":
            if requested_type == "audio":
                final_path = self.extract_audio(final_path, requested_format)
            elif requested_format not in ("", "best") and Path(final_path).suffix.lower().lstrip(".") != requested_format:
                final_path = self.convert_format(final_path, requested_format)
        if self.config.get("pinterest_save_metadata", self.config.get("save_metadata", False)):
            try:
                self.save_metadata_file({
                    "url": url, "pin_id": pin_id, "media_type": media_type,
                    **metadata,
                }, final_path)
            except OSError:
                pass
        if media_type == "video" and self.config.get(
                "pinterest_save_thumbnail", self.config.get("save_thumbnail", False)):
            self.download_thumbnail(images, final_path, cancel_flag=cancel_flag)
        return {
            "filesize": Path(final_path).stat().st_size,
            "final_path": final_path,
            "media_type": media_type,
            "format": Path(final_path).suffix.lstrip("."),
            "pin_id": pin_id,
            "metadata": metadata,
            "skipped": False,
        }


def fetch_pinterest_info(url: str, config: Optional[dict] = None) -> dict:
    """Convenience wrapper used by the link queue's background worker."""
    return PinterestEngine(config).fetch_info(url)
