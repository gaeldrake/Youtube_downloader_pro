import hashlib
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import parse_qs, urlparse

def get_download_dir() -> str:
    if sys.platform == "win32":
        base = Path(os.environ.get("USERPROFILE", Path.home()))
    else:
        base = Path.home()
    d = base / "Desktop" / "YouTube Downloads"
    if not (base / "Desktop").exists():
        d = base / "YouTube Downloads"
    d.mkdir(parents=True, exist_ok=True)
    return str(d)

_YT_PATTERNS = [
    r'^(https?://)?(www\.)?youtube\.com/watch\?.*v=[\w-]{11}(?=[&#/?]|$)',
    r'^(https?://)?(www\.)?youtube\.com/shorts/[\w-]{11}(?=[&#/?]|$)',
    r'^(https?://)?(www\.)?youtu\.be/[\w-]{11}(?=[&#/?]|$)',
    r'^(https?://)?(m\.)?youtube\.com/watch\?.*v=[\w-]{11}(?=[&#/?]|$)',
    r'^(https?://)?(www\.)?youtube\.com/live/[\w-]{11}(?=[&#/?]|$)',
    r'^(https?://)?(www\.)?youtube\.com/embed/[\w-]{11}(?=[&#/?]|$)',
    r'^(https?://)?(www\.)?youtube-nocookie\.com/embed/[\w-]{11}(?=[&#/?]|$)',
    r'^(https?://)?(www\.)?youtube\.com/playlist\?list=[\w-]+(?=[&#]|$)',
    r'^(https?://)?(www\.)?youtube\.com/@[\w.-]+(/.*)?$',
    r'^(https?://)?(www\.)?youtube\.com/channel/[\w-]+',
    r'^(https?://)?(www\.)?youtube\.com/c/[\w-]+',
    r'^(https?://)?(www\.)?youtube\.com/user/[\w-]+',
]

_PINTEREST_HOST = re.compile(r'^(?:www\.)?pinterest\.[a-z]{2,3}(?:\.[a-z]{2})?$', re.I)
_PINTEREST_PIN_PATH = re.compile(r'^/pin/(?:[^/?#]*-)?\d+(?:[-/?#]|$)', re.I)
_PINTEREST_BOARD_PATH = re.compile(r'^/[^/]+/board/[^/]+', re.I)


def _pinterest_parts(url: str):
    """Return ``(parsed_url, kind)`` for a supported public Pinterest URL."""
    if not url or not isinstance(url, str):
        return None
    candidate = url.strip()
    if not candidate:
        return None
    if not re.match(r'^https?://', candidate, re.I):
        candidate = 'https://' + candidate
    try:
        parsed = urlparse(candidate)
        if parsed.scheme.lower() not in ('http', 'https') or not parsed.hostname:
            return None
        host = parsed.hostname.lower().rstrip('.')
        path = parsed.path or '/'
        if host in ('pin.it', 'www.pin.it'):
            # Short links contain exactly one path segment.  Reject nested
            # or malformed pin.it URLs instead of sending them to the network.
            return (parsed, 'short') if re.fullmatch(r'/[^/]+/?', path) else None
        if not _PINTEREST_HOST.match(host):
            return None
        if _PINTEREST_PIN_PATH.match(path):
            return parsed, 'pin'
        if _PINTEREST_BOARD_PATH.match(path):
            return parsed, 'board'
    except (TypeError, ValueError):
        return None
    return None


def pinterest_kind(url: str) -> Optional[str]:
    parts = _pinterest_parts(url)
    return parts[1] if parts else None


def is_pinterest_url(url: str) -> bool:
    return _pinterest_parts(url) is not None


def is_pinterest_board_url(url: str) -> bool:
    return pinterest_kind(url) == 'board'


def extract_pinterest_id(url: str) -> Optional[str]:
    """Extract a numeric pin ID, or return ``None`` for boards/short URLs."""
    parts = _pinterest_parts(url)
    if not parts or parts[1] != 'pin':
        return None
    path = parts[0].path or ''
    # Prefer the canonical numeric-first form when a slug also contains
    # digits; otherwise accept the localized ``slug-ID`` form.
    match = re.match(r'^/pin/(\d+)(?:[-/?#]|$)', path, re.I)
    if not match:
        match = re.match(r'^/pin/[^/?#]*-(\d+)(?:[-/?#]|$)', path, re.I)
    return match.group(1) if match else None


DEFAULT_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/125.0.0.0 Safari/537.36'
)


_FACEBOOK_HOSTS = {
    'facebook.com', 'www.facebook.com', 'm.facebook.com', 'web.facebook.com',
    'business.facebook.com', 'fb.com', 'www.fb.com', 'fb.watch', 'www.fb.watch',
}


def _facebook_parts(url: str):
    """Return the parsed URL for a supported Facebook video/share link."""
    if not url or not isinstance(url, str):
        return None
    candidate = url.strip()
    if not candidate:
        return None
    if not re.match(r'^https?://', candidate, re.I):
        candidate = 'https://' + candidate
    try:
        parsed = urlparse(candidate)
        if parsed.scheme.lower() not in ('http', 'https') or not parsed.hostname:
            return None
        host = parsed.hostname.lower().rstrip('.')
        if host not in _FACEBOOK_HOSTS or not (parsed.path or '/').strip('/'):
            return None
        return parsed
    except (TypeError, ValueError):
        return None


def is_facebook_url(url: str) -> bool:
    return _facebook_parts(url) is not None


def validate_facebook_url(url: str) -> bool:
    """Reference-compatible name for Facebook URL validation."""
    return is_facebook_url(url)


def extract_facebook_id(url: str) -> Optional[str]:
    """Extract a Facebook video/reel ID when the URL exposes one."""
    parts = _facebook_parts(url)
    if not parts:
        return None
    host = (parts.hostname or '').lower().rstrip('.')
    if host in ('fb.watch', 'www.fb.watch'):
        code = (parts.path or '').strip('/').split('/')[0]
        return code or None
    query = parse_qs(parts.query)
    for key in ('v', 'video_id', 'id', 'story_fbid'):
        values = query.get(key) or []
        if values and values[0]:
            return values[0]
    path = parts.path or ''
    match = re.search(r'/(?:reel|videos?)/([A-Za-z0-9_-]+)(?:/|$)', path, re.I)
    if match:
        return match.group(1)
    match = re.search(r'/share/v/([A-Za-z0-9_-]+)(?:/|$)', path, re.I)
    return match.group(1) if match else None


_INSTAGRAM_HOSTS = {'instagram.com', 'www.instagram.com', 'm.instagram.com'}
_INSTAGRAM_SHORT_HOSTS = {'instagr.am', 'www.instagr.am'}
_INSTAGRAM_MEDIA_PATH = re.compile(
    r'^/(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)(?:/|$)', re.I,
)
_INSTAGRAM_STORY_PATH = re.compile(
    r'^/stories/([A-Za-z0-9._]+)/(\d+)(?:/|$)', re.I,
)


def _instagram_parts(url: str):
    """Return ``(parsed_url, kind)`` for an Instagram media URL."""
    if not url or not isinstance(url, str):
        return None
    candidate = url.strip()
    if not candidate:
        return None
    if not re.match(r'^https?://', candidate, re.I):
        candidate = 'https://' + candidate
    try:
        parsed = urlparse(candidate)
        if parsed.scheme.lower() not in ('http', 'https') or not parsed.hostname:
            return None
        host = parsed.hostname.lower().rstrip('.')
        path = parsed.path or '/'
        if host in _INSTAGRAM_SHORT_HOSTS:
            if re.fullmatch(r'/[^/]+/?', path):
                return parsed, 'short'
            return None
        if host not in _INSTAGRAM_HOSTS:
            return None
        media_match = _INSTAGRAM_MEDIA_PATH.match(path)
        if media_match:
            path_kind = path.lstrip('/').split('/', 1)[0].lower()
            kind = {
                'p': 'post', 'reel': 'reel', 'reels': 'reel', 'tv': 'tv',
            }.get(path_kind, 'post')
            return parsed, kind
        if _INSTAGRAM_STORY_PATH.match(path):
            return parsed, 'story'
    except (TypeError, ValueError):
        return None
    return None


def instagram_kind(url: str) -> Optional[str]:
    parts = _instagram_parts(url)
    return parts[1] if parts else None


def is_instagram_url(url: str) -> bool:
    return _instagram_parts(url) is not None


def validate_instagram_url(url: str) -> bool:
    """Reference-compatible name for Instagram media URL validation."""
    return is_instagram_url(url)


def normalize_instagram_url(url: str) -> Optional[str]:
    """Return a canonical HTTPS media URL without tracking parameters."""
    parts = _instagram_parts(url)
    if not parts:
        return None
    parsed, _kind = parts
    host = (parsed.hostname or '').lower().rstrip('.')
    if host in _INSTAGRAM_HOSTS:
        parsed = parsed._replace(scheme='https', netloc='www.instagram.com')
    elif host in _INSTAGRAM_SHORT_HOSTS:
        parsed = parsed._replace(scheme='https', netloc='instagr.am')
    normalized = parsed._replace(query='', fragment='').geturl()
    return normalized.rstrip('/')


def extract_instagram_id(url: str) -> Optional[str]:
    """Extract the public code or numeric story ID from an Instagram URL."""
    parts = _instagram_parts(url)
    if not parts:
        return None
    parsed, kind = parts
    path = parsed.path or ''
    if kind == 'short':
        return path.strip('/').split('/')[0] or None
    match = _INSTAGRAM_MEDIA_PATH.match(path)
    if match:
        return match.group(1)
    match = _INSTAGRAM_STORY_PATH.match(path)
    return match.group(2) if match else None


def instagram_profile_username(url: str) -> Optional[str]:
    """Return a username for an explicit Instagram profile URL, if present."""
    if not url or not isinstance(url, str):
        return None
    candidate = url.strip()
    if not candidate:
        return None
    if not re.match(r'^https?://', candidate, re.I):
        candidate = 'https://' + candidate
    try:
        parsed = urlparse(candidate)
        host = (parsed.hostname or '').lower().rstrip('.')
        if parsed.scheme.lower() not in ('http', 'https') or host not in _INSTAGRAM_HOSTS:
            return None
        path = (parsed.path or '').strip('/')
        if not path or '/' in path or path.lower() in {
            'p', 'reel', 'reels', 'tv', 'stories', 'explore', 'accounts',
            'admin', 'api', 'share', 'direct',
        }:
            return None
        if re.fullmatch(r'@?[A-Za-z0-9._]+', path):
            return path.lstrip('@')
    except (TypeError, ValueError):
        return None
    return None


def is_instagram_profile_url(url: str) -> bool:
    """Whether *url* explicitly identifies an Instagram profile."""
    return instagram_profile_username(url) is not None


def validate_url(url: str) -> bool:
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    return (any(re.match(p, url) for p in _YT_PATTERNS)
            or is_pinterest_url(url) or is_facebook_url(url)
            or is_instagram_url(url))

def is_playlist_url(url: str) -> bool:
    if is_pinterest_url(url):
        return is_pinterest_board_url(url)
    if is_facebook_url(url) or is_instagram_url(url):
        return False
    return bool(re.search(r'[?&]list=', url) or
                re.search(r'youtube\.com/(playlist|channel|c/|user/|@)', url))

def extract_video_id(url: str) -> Optional[str]:
    for p in [r'(?:v=|/)([a-zA-Z0-9_-]{11})(?=[&#/?]|$)',
               r'(?:youtu\.be/)([a-zA-Z0-9_-]{11})(?=[&#/?]|$)',
               r'(?:shorts/)([a-zA-Z0-9_-]{11})(?=[&#/?]|$)']:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None

def clean_filename(name: str) -> str:
    if not name:
        return "video"
    for c in r'<>:"/\|?*':
        name = name.replace(c, '')
    return re.sub(r'\s+', ' ', name).strip('. ')[:180] or "video"

def parse_human_bytes(value) -> Optional[int]:
    """Parse ``500M``, ``1.5 GB`` or a plain byte count into bytes."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return max(0, int(value)) if value >= 0 else None
    text = str(value).strip().upper().replace(",", "")
    if not text:
        return None
    match = re.fullmatch(
        r"([0-9]+(?:\.[0-9]+)?)\s*(B|KB|K|MB|M|GB|G|TB|T)?",
        text,
    )
    if not match:
        return None
    number = float(match.group(1))
    unit = match.group(2) or "B"
    multiplier = {
        "B": 1, "K": 1024, "KB": 1024,
        "M": 1024 ** 2, "MB": 1024 ** 2,
        "G": 1024 ** 3, "GB": 1024 ** 3,
        "T": 1024 ** 4, "TB": 1024 ** 4,
    }[unit]
    return max(0, int(number * multiplier))


def get_url_hash(url: str) -> str:
    """Return a stable short identifier suitable for a download task."""
    return hashlib.md5((url or "").encode("utf-8")).hexdigest()[:12]


def sanitize_filename(name: str) -> str:
    """Sanitize a user-supplied filename without path traversal."""
    name = re.sub(r"[\x00-\x1f<>:\"/\\|?*]", "_", str(name or ""))
    return name.strip(". ")[:200] or "video"


def fmt_bytes(b) -> str:
    if not b or b < 0:
        return "–"
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} PB"

def fmt_dur(secs) -> str:
    if not secs:
        return "–"
    h, r = divmod(int(secs), 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def fmt_views(v) -> str:
    if not v:
        return "0"
    if v >= 1_000_000_000: return f"{v/1_000_000_000:.1f}B"
    if v >= 1_000_000:     return f"{v/1_000_000:.1f}M"
    if v >= 1_000:         return f"{v/1_000:.1f}K"
    return str(v)

def fmt_elapsed(secs: float) -> str:
    if secs < 60:
        return f"{int(secs)} s"
    return f"{int(secs)//60} m {int(secs)%60} s"

def _flatten_entries(entries: list) -> list:
    """Aplatit les onglets imbriqués (Vidéos/Shorts/Live) des pages @chaîne."""
    flat = []
    for e in (entries or []):
        if not e:
            continue
        if e.get("_type") == "playlist" or e.get("entries") is not None:
            flat.extend(_flatten_entries(e.get("entries", []) or []))
        else:
            flat.append(e)
    return flat

def _cleanup_partials(save_path: str):
    try:
        for pattern in ("*.part", "*.ytdl", "*.temp"):
            for f in Path(save_path).rglob(pattern):
                try:
                    f.unlink()
                except Exception:
                    pass
    except Exception:
        pass

def _parse_timecode(tc: str) -> Optional[int]:
    """Convertit 'H:MM:SS', 'MM:SS' ou 'SS' en secondes."""
    tc = (tc or "").strip()
    if not tc:
        return None
    parts = tc.split(":")
    try:
        parts = [int(p) for p in parts]
    except ValueError:
        return None
    while len(parts) < 3:
        parts.insert(0, 0)
    h, m, s = parts[-3:]
    return h * 3600 + m * 60 + s

_RETRYABLE_PATTERNS = [
    r'HTTP Error 429', r'HTTP Error 403', r'urlopen error',
    r'Connection refused', r'Timeout', r'Network',
    r'Connection reset', r'Remote end closed',
    r'(?:Pinterest|Media) returned HTTP (?:429|500|502|503|504)',
]

def _is_retryable(error: str) -> bool:
    return any(re.search(p, error, re.IGNORECASE) for p in _RETRYABLE_PATTERNS)

_ERROR_PATTERNS = [
    (r'Sign in to confirm your age',   "Age-restricted video — try enabling browser cookies in Settings"),
    (r'Private video',                  "Private video — not publicly accessible"),
    (r'Video unavailable',              "Video unavailable or has been removed"),
    (r'This video is not available',    "Video not available in your region"),
    (r'has been removed',               "Video has been removed by the uploader"),
    (r'copyright',                      "Blocked due to copyright claim"),
    (r'HTTP Error 429',                 "Rate-limited by YouTube — try again in a few minutes"),
    (r'HTTP Error 403',                 "Access denied (403) — possibly geo-blocked"),
    (r'HTTP Error 404',                 "Video not found (404) — URL may be wrong"),
    (r'urlopen error',                  "Network error — check your internet connection"),
    (r'Connection refused',             "Connection refused — check your network"),
    (r'Timeout',                        "Connection timed out — try again"),
    (r'ffmpeg',                         "FFmpeg error — ensure FFmpeg is installed and in PATH"),
    (r'Cancelled by user',              "Cancelled by user"),
    (r'Watchdog timeout',               "Timed out — the operation took too long"),
    (r'no formats',                     "No downloadable formats found for this video"),
    (r'is not a valid URL',             "Invalid URL — not a recognised YouTube link"),
    (r'Requested format is not available', "Requested quality unavailable — retried with best available"),
]

def _friendly_error(raw: str) -> str:
    if not raw:
        return "Unknown error"
    for pattern, friendly in _ERROR_PATTERNS:
        if re.search(pattern, raw, re.IGNORECASE):
            return friendly
    cleaned = re.sub(r'^ERROR:\s*', '', raw, flags=re.IGNORECASE).strip()
    return cleaned[:140] if cleaned else "Download failed"

VIDEO_QUALITIES = ['4320p (8K)', '2160p (4K)', '1440p (2K)', '1080p (Full HD)',
                   '720p (HD)', '480p', '360p', '240p', '144p', 'Best Available']
AUDIO_QUALITIES = ['320 kbps', '256 kbps', '192 kbps', '128 kbps', '96 kbps', '64 kbps']
VIDEO_FORMATS   = ['MP4', 'MKV', 'WEBM', 'AVI', 'MOV']
AUDIO_FORMATS   = ['MP3', 'M4A', 'FLAC', 'WAV', 'AAC', 'OPUS']

COMMON_SUBTITLE_LANGS = [
    ("en", "English"), ("fr", "Français"), ("es", "Español"), ("de", "Deutsch"),
    ("it", "Italiano"), ("pt", "Português"), ("ru", "Русский"), ("ja", "日本語"),
    ("ko", "한국어"), ("zh-Hans", "中文 (简体)"), ("ar", "العربية"), ("hi", "हिन्दी"),
    ("nl", "Nederlands"), ("tr", "Türkçe"), ("pl", "Polski"),
]

def get_available_video_qualities(video_info: dict) -> List[tuple]:
    """Retourne [(height, label)] pour les résolutions réellement disponibles,
    avec taille estimée. Liste vide si pas de 'formats' (ex: entrées de playlist à plat)."""
    if not video_info:
        return []
    formats = video_info.get("formats", []) or []
    heights: Dict[int, int] = {}
    for f in formats:
        h = f.get("height")
        if not h:
            continue
        size = f.get("filesize") or f.get("filesize_approx") or 0
        if h not in heights or size > heights[h]:
            heights[h] = size
    result = []
    for h in sorted(heights.keys(), reverse=True):
        label = f"{h}p"
        if heights[h]:
            label += f" (~{fmt_bytes(heights[h])})"
        result.append((h, label))
    return result

def get_available_audio_languages(video_info: dict) -> List[str]:
    """Retourne les codes de langue audio disponibles à partir des formats
    (seulement pour les vidéos simples — les playlists à plat n'ont pas 'formats')."""
    if not video_info:
        return []
    formats = video_info.get("formats", []) or []
    langs = set()
    for f in formats:
        if f.get("vcodec") not in (None, "none"):
            continue
        lang = f.get("language")
        if lang:
            langs.add(lang)
    return sorted(langs)

def build_audio_format_selector(preferred_langs: List[str], base: str = "bestaudio") -> str:
    """Construit un sélecteur yt-dlp avec priorité de langue + repli automatique."""
    parts = []
    for lang in preferred_langs:
        lang = (lang or "").strip()
        if not lang or lang.lower() == "original":
            continue
        parts.append(f"{base}[language^={lang}]")
    parts.append(base)
    return "/".join(parts)
