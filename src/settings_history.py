import json
import threading
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional
from .utils import get_download_dir

class Settings:
    _inst = None
    def __new__(cls):
        if not cls._inst:
            cls._inst = super().__new__(cls)
            cls._inst._init()
        return cls._inst

    def _init(self):
        self._path = Path("yt_pro_settings.json")
        self._defaults = {
            "download_path": get_download_dir(),
            "video_quality": "1080p (Full HD)",
            "video_format":  "MP4",
            "audio_quality": "320 kbps",
            "audio_format":  "MP3",
            "max_concurrent": 3,
            "sponsorblock":   True,
            "auto_paste":     True,
            "embed_thumbnail": True,
            "write_subs":     False,
            "sub_lang":       "en",
            "theme":          "midnight",
            "playlist_max":   0,
            "playlist_start": 1,
            "prefer_playlist_folder": True,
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
        try:
            with self._lock:
                with open(self._path, 'w') as f:
                    json.dump(self._data, f, indent=2)
        except Exception:
            pass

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
        self._path = Path("yt_pro_history.json")
        self._lock = threading.Lock()
        self._data: List[dict] = self._load()

    def _load(self):
        if self._path.exists():
            try:
                with open(self._path) as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def save(self):
        try:
            with self._lock:
                with open(self._path, 'w') as f:
                    json.dump(self._data[-1000:], f, indent=2)
        except Exception:
            pass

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
history = History()
