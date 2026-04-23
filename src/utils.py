import os, re, sys
from pathlib import Path
from typing import Optional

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
    r'^(https?://)?(www\.)?youtube\.com/watch\?.*v=[\w-]{11}',
    r'^(https?://)?(www\.)?youtube\.com/shorts/[\w-]{11}',
    r'^(https?://)?(www\.)?youtu\.be/[\w-]{11}',
    r'^(https?://)?(m\.)?youtube\.com/watch\?.*v=[\w-]{11}',
    r'^(https?://)?(www\.)?youtube\.com/live/[\w-]{11}',
    r'^(https?://)?(www\.)?youtube\.com/playlist\?list=[\w-]+',
    r'^(https?://)?(www\.)?youtube\.com/@[\w.-]+(/.*)?$',
    r'^(https?://)?(www\.)?youtube\.com/channel/[\w-]+',
    r'^(https?://)?(www\.)?youtube\.com/c/[\w-]+',
    r'^(https?://)?(www\.)?youtube\.com/user/[\w-]+',
]

def validate_url(url: str) -> bool:
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    return any(re.match(p, url) for p in _YT_PATTERNS)

def is_playlist_url(url: str) -> bool:
    return bool(re.search(r'[?&]list=', url) or
                re.search(r'youtube\.com/(playlist|channel|c/|user/|@)', url))

def extract_video_id(url: str) -> Optional[str]:
    for p in [r'(?:v=|/)([a-zA-Z0-9_-]{11})(?:[&?/]|$)',
               r'(?:youtu\.be/)([a-zA-Z0-9_-]{11})',
               r'(?:shorts/)([a-zA-Z0-9_-]{11})']:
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

_ERROR_PATTERNS = [
    (r'Sign in to confirm your age',   "Age-restricted video — login required"),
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
