import csv
import json
import logging
import threading
from datetime import datetime
from typing import List

from .app_utils import atomic_write_json, get_app_data_dir
from .text_utils import sanitize_history_data
from .utils import (
    extract_facebook_id, extract_instagram_id, extract_pinterest_id, fmt_dur,
    get_download_dir, instagram_kind, is_facebook_url, is_instagram_url,
    is_pinterest_url,
)


INSTAGRAM_SETTING_KEYS = (
    "instagram_profile_limit",
    "instagram_retries",
    "instagram_max_filesize_mb",
    "instagram_save_metadata",
    "instagram_save_thumbnail",
)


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
            # Opt-in clipboard auto-download in the floating window.  The
            # existing auto_paste setting only adds links to the media queue.
            "auto_download":  False,
            "embed_thumbnail": True,
            "write_subs":     False,
            "sub_langs":      ["en"],
            "embed_subs":     False,
            "convert_subs_srt": True,
            "theme":          "glass",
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
            "write_thumbnail": False,
            "embed_metadata": True,
            "trim_start": "",
            "trim_end": "",
            "compress": False,
            "compress_crf": 28,
            "watermark_text": "",
            "convert_to": "",
            "cookie_file": "",
            "user_agent": "",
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
            "instagram_profile_limit": 0,
            "instagram_retries": 3,
            "instagram_max_filesize_mb": 0,
            "instagram_save_metadata": False,
            "instagram_save_thumbnail": False,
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
                    # Older history files may contain terminal colour codes.
                    # Clean them at the persistence boundary as well as on add.
                    return [
                        sanitize_history_data(entry)
                        for entry in data[-1000:]
                        if isinstance(entry, dict)
                    ]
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
        # History is a display/persistence boundary, not a download worker.
        # Keep the technical error, but never persist terminal ANSI sequences.
        clean_entry = sanitize_history_data(dict(entry))
        clean_entry["timestamp"] = datetime.now().isoformat()
        with self._lock:
            self._data.append(clean_entry)
        self.save()

    def get_all(self):
        with self._lock:
            return list(reversed(self._data))

    def remove(self, index: int) -> bool:
        """Remove one entry using the same reversed order as ``get_all``."""
        with self._lock:
            if index < 0 or index >= len(self._data):
                return False
            real_index = len(self._data) - 1 - index
            del self._data[real_index]
        self.save()
        return True

    def is_duplicate(self, url: str) -> bool:
        """Return whether a successful download already exists for ``url``."""
        with self._lock:
            return any(
                entry.get("url") == url and entry.get("status") == "completed"
                for entry in self._data
            )

    def export_csv(self, filepath: str) -> bool:
        """Export the persistent history using the reference application's CSV schema."""
        try:
            with self._lock:
                entries = list(self._data)
            with open(filepath, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow([
                    "Date", "Titre", "URL", "Fichier", "Taille (MB)",
                    "Durée", "Qualité", "Audio", "Succès",
                ])
                for entry in reversed(entries):
                    size = entry.get("filesize", 0) or 0
                    duration = entry.get("duration", "") or ""
                    if isinstance(duration, (int, float)) and duration:
                        duration = fmt_dur(duration)
                    writer.writerow([
                        entry.get("timestamp", ""),
                        entry.get("title", ""),
                        entry.get("url", ""),
                        entry.get("final_path", "") or "",
                        round(size / (1024 * 1024), 1) if size else 0,
                        duration,
                        entry.get("quality", "") or "",
                        "Oui" if entry.get("type") == "audio" else "Non",
                        "Oui" if entry.get("status") == "completed" else "Non",
                    ])
            return True
        except (OSError, TypeError, ValueError) as exc:
            logging.error("CSV history export failed: %s", exc)
            return False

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
            audio_count = sum(
                1 for entry in self._data
                if entry.get("status") == "completed" and entry.get("type") == "audio"
            )
        video_count = completed - audio_count
        return {
            "total": total,
            "completed": completed,
            "failed": failed,
            "bytes": total_bytes,
            "success": completed,
            "total_size_mb": round(total_bytes / (1024 * 1024), 1),
            "audio_count": audio_count,
            "video_count": video_count,
            "success_rate": round(completed / total * 100, 1) if total else 0,
        }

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
        "write_thumbnail": settings.get("write_thumbnail", False),
        "embed_metadata": settings.get("embed_metadata", True),
        "trim_start": settings.get("trim_start", ""),
        "trim_end": settings.get("trim_end", ""),
        "compress": settings.get("compress", False),
        "compress_crf": settings.get("compress_crf", 28),
        "watermark_text": settings.get("watermark_text", ""),
        "convert_to": settings.get("convert_to", ""),
        "cookie_file": settings.get("cookie_file", ""),
        "user_agent": settings.get("user_agent", ""),
        "open_folder_after": settings.get("open_folder_after", False),
        "clip_start":     "",
        "clip_end":       "",
    }
    cfg.update(overrides)
    return cfg


def pinterest_settings() -> dict:
    """Return the frozen Pinterest options shared by all entry points."""
    return {key: settings.get(key) for key in PINTEREST_SETTING_KEYS}


def instagram_settings() -> dict:
    """Return frozen Instagram options shared by all entry points."""
    return {key: settings.get(key) for key in INSTAGRAM_SETTING_KEYS}


def config_for_link(item, config: dict = None) -> dict:
    """Build a download config without losing Pinterest/Instagram metadata.

    ``item`` is normally a LinkItem.  The function deliberately accepts any
    object with ``url`` and ``video_info`` so history redownloads can use it too.
    YouTube configurations keep their existing shape and behavior.
    """
    if config is None:
        media_type = (getattr(item, "video_info", {}) or {}).get("media_type")
        config = build_config("image" if media_type == "image" else "video")
    else:
        config = dict(config)
    if is_facebook_url(item.url) or (getattr(item, "video_info", {}) or {}).get("source") == "facebook":
        config["source"] = "facebook"
        video_info = getattr(item, "video_info", {}) or {}
        facebook_id = video_info.get("id") or extract_facebook_id(item.url)
        if facebook_id:
            config["facebook_id"] = str(facebook_id)
        return config
    video_info = getattr(item, "video_info", {}) or {}
    if is_instagram_url(item.url) or video_info.get("source") == "instagram":
        config["source"] = "instagram"
        config["instagram_kind"] = (
            video_info.get("kind") or instagram_kind(item.url) or "post"
        )
        config["instagram_username"] = video_info.get("username", "")
        config["instagram_data"] = video_info.get("instagram")
        for key, value in instagram_settings().items():
            config.setdefault(key, value)
        instagram_id = video_info.get("id") or extract_instagram_id(item.url)
        if instagram_id:
            config["instagram_id"] = str(instagram_id)
        return config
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
