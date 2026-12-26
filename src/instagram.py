"""Instagram-specific helpers built on top of the application's yt-dlp queue.

The interactive reference application is intentionally not copied.  These
helpers provide its Instagram-specific network options, thumbnail-only mode,
and optional profile download while the existing PySide6 managers keep queue,
history, cancellation and persistence behavior.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Optional

from .utils import (
    DEFAULT_USER_AGENT, instagram_profile_username, normalize_instagram_url,
    parse_human_bytes,
)


INSTAGRAM_REFERER = "https://www.instagram.com/"
CancelFlag = Optional[Callable[[], bool]]


class InstagramCancelled(RuntimeError):
    """Raised when an Instagram profile/thumbnail operation is cancelled."""


def instagram_headers(user_agent: str = "") -> dict:
    return {
        "User-Agent": user_agent or DEFAULT_USER_AGENT,
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.7",
        "Referer": INSTAGRAM_REFERER,
    }


def _rate_limit_bytes(value) -> int:
    if value in (None, "", 0):
        return 0
    parsed = parse_human_bytes(value)
    if not parsed:
        return 0
    # GUI/reference numeric values are KiB/s.  Human-readable strings such as
    # ``500K`` already represent bytes and must not be multiplied again.
    if isinstance(value, str) and re.search(r"[A-Za-z]", value):
        return parsed
    return parsed * 1024


def apply_instagram_network_options(opts: dict, config=None) -> dict:
    """Apply Instagram headers and the reference's optional network limits."""
    config = config or {}
    headers = dict(opts.get("http_headers") or {})
    user_agent = config.get("user_agent") or headers.get("User-Agent", "")
    headers.update(instagram_headers(user_agent))
    opts["http_headers"] = headers

    proxy = config.get("proxy_url") or config.get("proxy")
    if proxy:
        opts["proxy"] = proxy
    browser = config.get("cookies_browser") or config.get("browser_cookies")
    cookie_file = config.get("cookie_file") or config.get("cookies_file")
    if browser:
        opts["cookiesfrombrowser"] = (browser,)
    elif cookie_file:
        opts["cookiefile"] = cookie_file

    rate_limit = config.get("rate_limit_kbps", config.get("vitesse_limite", 0))
    rate_bytes = _rate_limit_bytes(rate_limit)
    if rate_bytes:
        opts["ratelimit"] = rate_bytes

    max_size_mb = config.get(
        "instagram_max_filesize_mb",
        config.get("max_filesize_mb", config.get("limite_taille", 0)),
    )
    if max_size_mb not in (None, "", 0):
        try:
            opts["max_filesize"] = max(0, int(float(max_size_mb) * 1024 * 1024))
        except (TypeError, ValueError):
            pass

    retries = config.get("instagram_retries", config.get("tentatives"))
    if retries not in (None, ""):
        try:
            retries = max(0, int(retries))
            opts["retries"] = retries
            opts["fragment_retries"] = retries
        except (TypeError, ValueError):
            pass
    return opts


def instagram_ydl_options(config=None, info_only: bool = False) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 30,
        "noplaylist": True,
        "extract_flat": False,
    }
    if info_only:
        opts["skip_download"] = True
    return apply_instagram_network_options(opts, config)


def _load_yt_dlp():
    try:
        import yt_dlp
    except ImportError as exc:
        raise RuntimeError(
            "yt-dlp is required for Instagram downloads. Install it with: "
            "python -m pip install yt-dlp"
        ) from exc
    return yt_dlp


def _image_files(directory: Path) -> list[Path]:
    extensions = {".jpg", ".jpeg", ".png", ".webp"}
    try:
        return [
            path for path in directory.rglob("*")
            if path.is_file() and path.suffix.lower() in extensions
        ]
    except OSError:
        return []


def download_instagram_thumbnail(
    url: str,
    output_dir: str,
    config=None,
    cancel_flag: CancelFlag = None,
    yt_dlp_module=None,
) -> dict:
    """Download only the thumbnail and return its info/path/size."""
    normalized = normalize_instagram_url(url)
    if not normalized:
        raise ValueError("Invalid Instagram media URL")
    if cancel_flag and cancel_flag():
        raise InstagramCancelled("Cancelled by user")
    yt_dlp = yt_dlp_module or _load_yt_dlp()
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    before = {}
    for path in _image_files(directory):
        try:
            before[path] = path.stat().st_mtime
        except OSError:
            pass
    opts = instagram_ydl_options(config)
    opts.update({
        "skip_download": True,
        "writethumbnail": True,
        "outtmpl": str(directory / "%(uploader)s_%(id)s_thumb.%(ext)s"),
    })

    def hook(status):
        if cancel_flag and cancel_flag():
            raise yt_dlp.utils.DownloadError("Cancelled by user")

    opts["progress_hooks"] = [hook]
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(normalized, download=True) or {}
    if cancel_flag and cancel_flag():
        raise InstagramCancelled("Cancelled by user")
    current_images = _image_files(directory)
    candidates = []
    for path in current_images:
        try:
            if path not in before or path.stat().st_mtime > before[path]:
                candidates.append(path)
        except OSError:
            continue
    if not candidates:
        # Some yt-dlp versions replace an existing thumbnail without changing
        # its directory entry.  Prefer the exact path prepared by yt-dlp, but
        # never mistake an unrelated old image for a successful download.
        try:
            prepared = ydl.prepare_filename(info, "thumbnail")
        except Exception:
            prepared = ""
        if prepared and Path(prepared).is_file() and Path(prepared).suffix.lower() in {
            ".jpg", ".jpeg", ".png", ".webp",
        }:
            candidates = [Path(prepared)]
    if not candidates:
        raise RuntimeError("No Instagram thumbnail was downloaded")
    newest = max(candidates, key=lambda path: path.stat().st_mtime)
    final_path = str(newest)
    return {
        "info": info,
        "final_path": final_path,
        "filesize": Path(final_path).stat().st_size,
    }


def _profile_username(value: str) -> str:
    value = (value or "").strip()
    parsed_username = instagram_profile_username(value)
    username = parsed_username if parsed_username is not None else value.lstrip("@")
    username = (username or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._]+", username):
        raise ValueError("Invalid Instagram username")
    return username


def download_instagram_profile(
    username: str,
    output_dir: str,
    config=None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_flag: CancelFlag = None,
) -> dict:
    """Download public videos from a profile using optional ``instaloader``."""
    username = _profile_username(username)
    config = config or {}
    try:
        import instaloader
    except ImportError as exc:
        raise RuntimeError(
            "instaloader is required for Instagram profile downloads. "
            "Install it with: python -m pip install instaloader"
        ) from exc
    if cancel_flag and cancel_flag():
        raise InstagramCancelled("Cancelled by user")

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    profile_directory = directory / username
    save_thumbnail = bool(config.get("instagram_save_thumbnail", False))
    try:
        connection_attempts = max(1, int(config.get("instagram_retries", 3) or 3))
    except (TypeError, ValueError):
        connection_attempts = 3
    try:
        request_timeout = max(1, float(config.get("socket_timeout", 30) or 30))
    except (TypeError, ValueError):
        request_timeout = 30
    loader = instaloader.Instaloader(
        dirname_pattern=str(directory / "{target}"),
        user_agent=config.get("user_agent") or None,
        max_connection_attempts=connection_attempts,
        request_timeout=request_timeout,
        download_videos=True,
        # instaloader only writes GraphVideo thumbnails when pictures are
        # enabled.  Non-video posts are skipped below, so this does not turn
        # a profile download into an image download.
        download_pictures=save_thumbnail,
        download_video_thumbnails=save_thumbnail,
        download_comments=False,
        save_metadata=bool(config.get("instagram_save_metadata", False)),
        compress_json=False,
    )
    profile = instaloader.Profile.from_username(loader.context, username)
    try:
        limit = max(0, int(config.get("instagram_profile_limit", 0) or 0))
    except (TypeError, ValueError):
        limit = 0
    count = 0
    for post in profile.get_posts():
        if cancel_flag and cancel_flag():
            raise InstagramCancelled("Cancelled by user")
        if limit and count >= limit:
            break
        if not getattr(post, "is_video", False):
            continue
        count += 1
        if progress_callback:
            total = getattr(profile, "mediacount", 0) or 0
            if limit:
                total = min(total, limit) if total else limit
            progress_callback(count, total)
        loader.download_post(post, target=username)
    if cancel_flag and cancel_flag():
        raise InstagramCancelled("Cancelled by user")
    return {
        "username": username,
        "count": count,
        "output_dir": str(profile_directory),
        "profile": {
            "full_name": getattr(profile, "full_name", ""),
            "mediacount": getattr(profile, "mediacount", 0),
            "followers": getattr(profile, "followers", 0),
            "followees": getattr(profile, "followees", 0),
        },
    }
