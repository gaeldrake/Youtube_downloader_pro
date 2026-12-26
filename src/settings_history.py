import json
import threading
from datetime import datetime
from typing import List

from .app_utils import atomic_write_json, get_app_data_dir
from .utils import extract_pinterest_id, get_download_dir, is_pinterest_url


PINTEREST_SETTING_KEYS = (
    "pinterest_naming",
    "pinterest_naming_template",
    "pinterest_organize_by",
    "pinterest_save_metadata",
    "pinterest_save_thumbnail",
    "pinterest_skip_duplicates",
    "pinterest_board_limit",
    "pinterest_timeout",
    "pinterest_max_filesize",
)

class Settings:
    _inst = None
    def __new__(cls):
        if not cls._inst:
            cls._inst = super().__new__(cls)
            cls._inst._init()
        return cls._inst

    def _init(self):
        self._path = get_app_data_dir() / "settings.json"
        self._defaults = {
            "download_path": get_download_dir(),
            "video_quality": "1080p (Full HD)",
            "video_format":  "MP4",
            "audio_quality": "320 kbps",
            "audio_format":  "MP3",
            "max_concurrent": 3,
            "sponsorblock":   False,
            "sponsorblock_categories": ["sponsor", "selfpromo", "interaction"],
            "auto_paste":     True,
            "embed_thumbnail": True,
            "write_subs":     False,
            "sub_langs":      ["en"],
            "embed_subs":     False,
            "convert_subs_srt": True,
            "theme":          "obsidian",
            "playlist_max":   0,
            "playlist_start": 1,
            "prefer_playlist_folder": True,
            "cookies_browser": "",
            "use_download_archive": False,
            "preferred_audio_lang": "fr,en,original",
            "rate_limit_kbps": 0,
            "proxy_url":      "",
            "embed_chapters": False,
            "write_description": False,
            "custom_filename_template": "",
            "open_folder_after": False,
            "notify_on_complete": True,
            "start_with_windows": False,
            "scheduled_start": "",
            "pinterest_naming": "id",
            "pinterest_naming_template": "{id}_{title}",
            "pinterest_organize_by": "none",
            "pinterest_save_metadata": False,
            "pinterest_save_thumbnail": False,
            "pinterest_skip_duplicates": True,
            "pinterest_board_limit": 100,
            "pinterest_timeout": 30,
            "pinterest_max_filesize": 0,
        }
        self._lock = threading.Lock()
        self._data = self._load()

    def _load(self):
        if self._path.exists():
            try:
                with open(self._path) as f:
                    return {**self._defaults, **json.load(f)}
            except Exception:
                pass
        return self._defaults.copy()

    def save(self):
        with self._lock:
            atomic_write_json(self._path, self._data)

    def get(self, k, default=None):
        return self._data.get(k, self._defaults.get(k, default))

    def set(self, k, v):
        with self._lock:
            self._data[k] = v
        self.save()

class History:
    _inst = None
    def __new__(cls):
        if not cls._inst:
            cls._inst = super().__new__(cls)
            cls._inst._init()
        return cls._inst

    def _init(self):
        self._path = get_app_data_dir() / "history.json"
        self._lock = threading.Lock()
        self._data: List[dict] = self._load()

    def _load(self):
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return [entry for entry in data[-1000:] if isinstance(entry, dict)]
            except Exception:
                pass
        return []

    def save(self):
        with self._lock:
            # Keep the in-memory history bounded too; otherwise every save
            # silently discards older entries on disk while statistics and
            # memory continue to grow without limit.
            self._data = self._data[-1000:]
            atomic_write_json(self._path, self._data)

    def add(self, entry: dict):
        entry["timestamp"] = datetime.now().isoformat()
        with self._lock:
            self._data.append(entry)
        self.save()

    def get_all(self):
        with self._lock:
            return list(reversed(self._data))

    def clear(self):
        with self._lock:
            self._data = []
        self.save()

    def stats(self):
        with self._lock:
            total = len(self._data)
            completed = sum(1 for e in self._data if e.get("status") == "completed")
            failed = total - completed
            total_bytes = sum(e.get("filesize", 0) or 0 for e in self._data)
        return {"total": total, "completed": completed, "failed": failed, "bytes": total_bytes}

settings = Settings()
history  = History()

def build_config(dl_type: str, quality: str = None, fmt: str = None, **overrides) -> dict:
    """Construit un dict de config cohérent et complet — utilisé par TOUS
    les points d'entrée de téléchargement pour éviter les oublis de réglages."""
    dl_type = dl_type or "video"
    key = "audio" if dl_type == "audio" else "video"
    default_quality = "original" if dl_type == "image" else settings.get(f"{key}_quality")
    default_format = "jpg" if dl_type == "image" else settings.get(f"{key}_format")
    cfg = {
        "type":          dl_type,
        "quality":       quality or default_quality,
        "format":        str(fmt or default_format).lower(),
        "subs":          settings.get("write_subs"),
        "sub_langs":     settings.get("sub_langs", ["en"]),
        "embed_subs":    settings.get("embed_subs"),
        "convert_subs_srt": settings.get("convert_subs_srt"),
        "embed_thumb":   settings.get("embed_thumbnail"),
        "sponsorblock":  settings.get("sponsorblock"),
        "sponsorblock_categories": settings.get("sponsorblock_categories"),
        "prefer_playlist_folder": settings.get("prefer_playlist_folder"),
        "playlist_start": settings.get("playlist_start", 1),
        "playlist_max":   settings.get("playlist_max", 0),
        "cookies_browser": settings.get("cookies_browser", ""),
        "use_archive":    settings.get("use_download_archive", False),
        "preferred_audio_lang": settings.get("preferred_audio_lang", ""),
        "audio_lang":     "",   # override ponctuel choisi dans le panneau vidéo
        "rate_limit_kbps": settings.get("rate_limit_kbps", 0),
        "proxy_url":      settings.get("proxy_url", ""),
        "embed_chapters": settings.get("embed_chapters", False),
        "write_description": settings.get("write_description", False),
        "custom_filename_template": settings.get("custom_filename_template", ""),
        "open_folder_after": settings.get("open_folder_after", False),
        "clip_start":     "",
        "clip_end":       "",
    }
    cfg.update(overrides)
    return cfg


def pinterest_settings() -> dict:
    """Return the frozen Pinterest options shared by all entry points."""
    return {key: settings.get(key) for key in PINTEREST_SETTING_KEYS}


def config_for_link(item, config: dict = None) -> dict:
    """Build a download config without losing Pinterest media metadata.

    ``item`` is normally a LinkItem.  The function deliberately accepts any
    object with ``url`` and ``video_info`` so history redownloads can use it too.
    YouTube configurations keep their existing shape and behavior.
    """
    if config is None:
        media_type = (getattr(item, "video_info", {}) or {}).get("media_type")
        config = build_config("image" if media_type == "image" else "video")
    else:
        config = dict(config)
    if not is_pinterest_url(item.url):
        return config

    config["source"] = "pinterest"
    video_info = getattr(item, "video_info", {}) or {}
    requested_type = config.get("type", "video")
    detected_type = video_info.get("media_type")
    if detected_type == "board":
        detected_type = None
    config["media_type"] = (
        config.get("media_type") or detected_type
        or ("auto" if requested_type == "auto" else requested_type)
    )
    pinterest_data = video_info.get("pinterest")
    if pinterest_data:
        config["pinterest_data"] = pinterest_data
    for key, value in pinterest_settings().items():
        config.setdefault(key, value)
    pin_id = video_info.get("id") or extract_pinterest_id(item.url)
    if pin_id:
        config["pin_id"] = str(pin_id)
    return config
