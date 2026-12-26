import os, sys, re, json, threading, time, uuid, subprocess
import shutil as _shutil, logging, traceback
from pathlib import Path
from datetime import datetime, timedelta
from collections import deque
from queue import Queue as _Queue
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Callable
from enum import Enum

# ═══════════════════════════════════════════════════════════════════════════════
#  STAGE 1 — Ensure PySide6 is importable (no UI available yet)
# ═══════════════════════════════════════════════════════════════════════════════

def _ensure_pyside6():
    try:
        import PySide6  # noqa
    except ImportError:
        print("Installing PySide6…")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-U", "PySide6"])
        except Exception as e:
            print(f"FATAL: could not install PySide6: {e}")
            sys.exit(1)

_ensure_pyside6()

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QComboBox, QCheckBox, QScrollArea,
    QFrame, QProgressBar, QFileDialog, QMessageBox, QSystemTrayIcon,
    QMenu, QStackedWidget, QTextEdit, QSplitter, QRadioButton,
    QButtonGroup, QGroupBox, QListWidget, QListWidgetItem, QDialog,
    QDialogButtonBox, QToolTip, QSizePolicy, QSpacerItem, QTabWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QProgressDialog,
)
from PySide6.QtCore import (
    Qt, QThread, Signal, QObject, QTimer, QSize, QPoint,
    QPropertyAnimation, QEasingCurve, QRect, QMimeData, QStandardPaths,
    QUrl, QLockFile,
)
from PySide6.QtGui import (
    QIcon, QPixmap, QColor, QPainter, QPen, QBrush,
    QLinearGradient, QPainterPath, QCursor, QClipboard, QAction,
    QFontDatabase, QPalette, QShortcut, QKeySequence, QDesktopServices,
    QDragEnterEvent, QDropEvent,
)

# ═══════════════════════════════════════════════════════════════════════════════
#  STAGE 2 — Ensure yt-dlp (with UI progress dialog)
# ═══════════════════════════════════════════════════════════════════════════════

def _ensure_ytdlp():
    try:
        import yt_dlp  # noqa
        return
    except ImportError:
        pass
    app = QApplication.instance() or QApplication(sys.argv)
    dlg = QProgressDialog("Installing yt-dlp (first-time setup)…", None, 0, 0)
    dlg.setWindowTitle("Setup")
    dlg.setCancelButton(None)
    dlg.setMinimumDuration(0)
    dlg.show()
    app.processEvents()
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"])
    except Exception as e:
        dlg.close()
        QMessageBox.critical(None, "Missing Dependency",
                             f"Failed to install yt-dlp.\n\nPlease install manually:\n"
                             f"pip install yt-dlp[default]\n\nError: {e}")
        sys.exit(1)
    dlg.close()

_ensure_ytdlp()
import yt_dlp

# ═══════════════════════════════════════════════════════════════════════════════
#  APP DATA, LOGGING, CRASH HANDLING, DEPENDENCY CHECKS
# ═══════════════════════════════════════════════════════════════════════════════

def get_app_data_dir() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    path = Path(base) if base else (Path.home() / ".yt_pro")
    path.mkdir(parents=True, exist_ok=True)
    return path

def atomic_write_json(path: Path, data):
    tmp = path.with_suffix(".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
    except Exception as e:
        logging.error(f"Failed to write {path}: {e}")

def setup_logging():
    log_file = get_app_data_dir() / "app.log"
    logging.basicConfig(
        filename=str(log_file),
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

def _excepthook(exc_type, exc_value, exc_tb):
    msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    logging.critical(msg)
    try:
        QMessageBox.critical(None, "Unexpected Error",
                             f"An unexpected error occurred:\n{exc_value}\n\n"
                             f"Details have been logged to app.log")
    except Exception:
        pass

setup_logging()
sys.excepthook = _excepthook

def check_ffmpeg() -> bool:
    return bool(_shutil.which("ffmpeg")) and bool(_shutil.which("ffprobe"))

def check_deno() -> bool:
    return bool(_shutil.which("deno"))

def install_hint_deno() -> str:
    if sys.platform == "win32":
        return "winget install DenoLand.Deno"
    elif sys.platform == "darwin":
        return "brew install deno"
    return "curl -fsSL https://deno.land/install.sh | sh"

def check_disk_space(path: str, min_bytes: int = 500 * 1024 * 1024) -> bool:
    try:
        return _shutil.disk_usage(path).free > min_bytes
    except Exception:
        return True

def set_start_with_windows(enable: bool):
    """Active/désactive le démarrage automatique avec Windows (no-op ailleurs)."""
    if sys.platform != "win32":
        return
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE)
        if enable:
            exe = sys.executable
            script = os.path.abspath(sys.argv[0])
            cmd = f'"{exe}" "{script}"'
            winreg.SetValueEx(key, "YouTubeDownloaderPro", 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, "YouTubeDownloaderPro")
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
    except Exception as e:
        logging.error(f"Failed to set startup registry: {e}")

# ═══════════════════════════════════════════════════════════════════════════════
#  THEMES
# ═══════════════════════════════════════════════════════════════════════════════

THEMES = {
    "midnight": {
        "name": "Midnight",
        "bg0": "#080b12", "bg1": "#0d1117", "bg2": "#161b22",
        "bg3": "#21262d", "bg4": "#30363d",
        "accent": "#ff4757", "accent2": "#ff6b81",
        "success": "#3fb950", "warning": "#d29922",
        "error": "#f85149", "info": "#58a6ff",
        "text0": "#f0f6fc", "text1": "#c9d1d9",
        "text2": "#8b949e", "text3": "#484f58",
        "border": "#30363d",
        "video": "#ff4757", "audio": "#58a6ff", "playlist": "#bc8cff",
    },
    "obsidian": {
        "name": "Obsidian",
        "bg0": "#0a0a0a", "bg1": "#111111", "bg2": "#1a1a1a",
        "bg3": "#242424", "bg4": "#2e2e2e",
        "accent": "#e63946", "accent2": "#ff6b6b",
        "success": "#00cc66", "warning": "#ffaa00",
        "error": "#ff3333", "info": "#4a90d9",
        "text0": "#ffffff", "text1": "#cccccc",
        "text2": "#888888", "text3": "#444444",
        "border": "#2a2a2a",
        "video": "#e63946", "audio": "#4a90d9", "playlist": "#a855f7",
    },
    "ocean": {
        "name": "Ocean",
        "bg0": "#0a0f1e", "bg1": "#0f1829", "bg2": "#162035",
        "bg3": "#1e2d47", "bg4": "#263a5a",
        "accent": "#00b4d8", "accent2": "#48cae4",
        "success": "#06d6a0", "warning": "#ffd166",
        "error": "#ef476f", "info": "#4cc9f0",
        "text0": "#e8f4fd", "text1": "#b8d4e8",
        "text2": "#7098ba", "text3": "#3d6080",
        "border": "#1e3a55",
        "video": "#00b4d8", "audio": "#06d6a0", "playlist": "#7b2d8b",
    },
    "dracula": {
        "name": "Dracula",
        "bg0": "#191a21", "bg1": "#1e1f29", "bg2": "#282a36",
        "bg3": "#343746", "bg4": "#44475a",
        "accent": "#ff79c6", "accent2": "#ff92d0",
        "success": "#50fa7b", "warning": "#f1fa8c",
        "error": "#ff5555", "info": "#8be9fd",
        "text0": "#f8f8f2", "text1": "#e2e2dc",
        "text2": "#bd93f9", "text3": "#6272a4",
        "border": "#44475a",
        "video": "#ff79c6", "audio": "#8be9fd", "playlist": "#bd93f9",
    },
    "ash": {
        "name": "Ash (Light)",
        "bg0": "#f8f9fa", "bg1": "#f1f3f4", "bg2": "#e8eaed",
        "bg3": "#dadce0", "bg4": "#bdc1c6",
        "accent": "#d93025", "accent2": "#ea4335",
        "success": "#188038", "warning": "#e37400",
        "error": "#c5221f", "info": "#1a73e8",
        "text0": "#202124", "text1": "#3c4043",
        "text2": "#5f6368", "text3": "#9aa0a6",
        "border": "#dadce0",
        "video": "#d93025", "audio": "#1a73e8", "playlist": "#7627bb",
    },
}

CURRENT_THEME = "midnight"

def T(key: str) -> str:
    return THEMES[CURRENT_THEME].get(key, "#ff0000")

def build_stylesheet(theme_key: str) -> str:
    t = THEMES[theme_key]
    return f"""
* {{ outline: none; }}
QWidget {{
    background-color: {t['bg1']};
    color: {t['text1']};
    font-family: 'Segoe UI', 'SF Pro Display', system-ui;
    font-size: 13px;
    selection-background-color: {t['accent']};
    selection-color: #ffffff;
}}
QMainWindow {{ background-color: {t['bg0']}; }}
QScrollBar:vertical {{
    background: {t['bg2']}; width: 6px; border-radius: 3px;
}}
QScrollBar::handle:vertical {{
    background: {t['bg4']}; border-radius: 3px; min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: {t['accent']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{
    background: {t['bg2']}; height: 6px; border-radius: 3px;
}}
QScrollBar::handle:horizontal {{
    background: {t['bg4']}; border-radius: 3px;
}}
QLineEdit {{
    background-color: {t['bg3']}; border: 1.5px solid {t['border']};
    border-radius: 8px; padding: 8px 14px; color: {t['text0']}; font-size: 13px;
}}
QLineEdit:focus {{ border-color: {t['accent']}; background-color: {t['bg2']}; }}
QLineEdit::placeholder {{ color: {t['text3']}; }}
QComboBox {{
    background-color: {t['bg3']}; border: 1.5px solid {t['border']};
    border-radius: 7px; padding: 6px 12px; color: {t['text1']}; min-width: 80px;
}}
QComboBox:hover {{ border-color: {t['accent']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: none; width: 0; }}
QComboBox QAbstractItemView {{
    background-color: {t['bg3']}; border: 1px solid {t['border']};
    border-radius: 6px; color: {t['text1']};
    selection-background-color: {t['accent']}; selection-color: #fff; padding: 4px;
}}
QCheckBox {{ color: {t['text1']}; spacing: 10px; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border: 1.5px solid {t['border']};
    border-radius: 4px; background: {t['bg3']};
}}
QCheckBox::indicator:checked {{
    background: {t['accent']}; border-color: {t['accent']};
}}
QProgressBar {{
    background-color: {t['bg3']}; border-radius: 4px;
    height: 6px; text-align: center; color: transparent;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {t['accent']}, stop:1 {t['accent2']});
    border-radius: 4px;
}}
QToolTip {{
    background-color: {t['bg3']}; border: 1px solid {t['border']};
    color: {t['text0']}; padding: 6px 10px; border-radius: 6px; font-size: 12px;
}}
QTabWidget::pane {{
    border: 1px solid {t['border']}; border-radius: 8px; background: {t['bg2']};
}}
QTabBar::tab {{
    background: {t['bg3']}; color: {t['text2']}; padding: 8px 18px;
    border-top-left-radius: 7px; border-top-right-radius: 7px;
    margin-right: 2px; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {t['accent']}; color: #ffffff; }}
QTabBar::tab:hover:!selected {{ background: {t['bg4']}; color: {t['text0']}; }}
QTableWidget {{
    background-color: {t['bg2']}; border: 1px solid {t['border']};
    border-radius: 8px; gridline-color: {t['bg3']};
}}
QHeaderView::section {{
    background-color: {t['bg3']}; color: {t['text2']}; padding: 8px;
    border: none; font-weight: 700; font-size: 11px;
    letter-spacing: 0.8px; text-transform: uppercase;
}}
QTableWidget::item {{ padding: 8px; border-bottom: 1px solid {t['bg3']}; }}
QTableWidget::item:selected {{ background: {t['bg4']}; color: {t['text0']}; }}
QListWidget {{
    background-color: {t['bg3']}; border: 1px solid {t['border']};
    border-radius: 8px; color: {t['text1']}; padding: 4px;
}}
QListWidget::item {{ padding: 4px 6px; border-radius: 4px; }}
QListWidget::item:selected {{ background: {t['accent']}22; color: {t['text0']}; }}
QMenu {{
    background: {t['bg3']}; border: 1px solid {t['border']};
    border-radius: 8px; padding: 4px;
}}
QMenu::item {{ padding: 7px 16px; border-radius: 5px; color: {t['text1']}; }}
QMenu::item:selected {{ background: {t['accent']}; color: #fff; }}
QMessageBox {{ background: {t['bg2']}; }}
#sidebar {{ background-color: {t['bg1']}; border-right: 1px solid {t['border']}; }}
#logo_title {{
    font-size: 20px; font-weight: 900; color: {t['text0']}; letter-spacing: -1px;
}}
#logo_sub {{
    font-size: 11px; font-weight: 700; color: {t['accent']};
    letter-spacing: 2px; text-transform: uppercase;
}}
#nav_btn {{
    background: transparent; border: none; border-radius: 8px;
    color: {t['text2']}; text-align: left; padding: 10px 16px;
    font-size: 13px; font-weight: 500;
}}
#nav_btn:hover {{ background: {t['bg3']}; color: {t['text0']}; }}
#nav_btn_active {{
    background: {t['bg3']}; border: none;
    border-left: 3px solid {t['accent']}; border-radius: 8px;
    color: {t['text0']}; text-align: left;
    padding: 10px 13px 10px 13px; font-size: 13px; font-weight: 700;
}}
#card {{
    background-color: {t['bg2']}; border: 1px solid {t['border']}; border-radius: 12px;
}}
#card_hover:hover {{ background-color: {t['bg3']}; border-color: {t['accent']}; }}
#btn_primary {{
    background: {t['accent']}; color: #ffffff; border: none;
    border-radius: 8px; padding: 9px 20px; font-weight: 700; font-size: 13px;
}}
#btn_primary:hover {{ background: {t['accent2']}; }}
#btn_primary:pressed {{ background: {t['accent']}; }}
#btn_primary:disabled {{ background: {t['bg4']}; color: {t['text3']}; }}
#btn_secondary {{
    background: {t['bg3']}; color: {t['text1']};
    border: 1px solid {t['border']}; border-radius: 8px;
    padding: 8px 18px; font-weight: 600;
}}
#btn_secondary:hover {{
    background: {t['bg4']}; border-color: {t['accent']}; color: {t['text0']};
}}
#btn_secondary:pressed {{ background: {t['bg3']}; }}
#btn_danger {{
    background: transparent; color: {t['error']};
    border: 1px solid {t['error']}; border-radius: 8px;
    padding: 8px 18px; font-weight: 600;
}}
#btn_danger:hover {{ background: {t['error']}; color: #fff; }}
#btn_icon {{
    background: transparent; border: none; color: {t['text2']};
    border-radius: 6px; padding: 5px; font-size: 14px;
}}
#btn_icon:hover {{ background: {t['bg3']}; color: {t['text0']}; }}
#page_title {{
    font-size: 24px; font-weight: 800; color: {t['text0']}; letter-spacing: -0.5px;
}}
#section_label {{
    font-size: 11px; font-weight: 700; color: {t['text3']};
    letter-spacing: 1.2px; text-transform: uppercase;
}}
#url_bar {{
    background-color: {t['bg2']}; border: 2px solid {t['border']};
    border-radius: 10px; padding: 10px 16px; color: {t['text0']}; font-size: 14px;
}}
#url_bar:focus {{ border-color: {t['accent']}; background-color: {t['bg1']}; }}
#pill_success {{
    background: {t['success']}22; color: {t['success']};
    border: 1px solid {t['success']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#pill_warning {{
    background: {t['warning']}22; color: {t['warning']};
    border: 1px solid {t['warning']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#pill_error {{
    background: {t['error']}22; color: {t['error']};
    border: 1px solid {t['error']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#pill_info {{
    background: {t['info']}22; color: {t['info']};
    border: 1px solid {t['info']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#pill_playlist {{
    background: {t['playlist']}22; color: {t['playlist']};
    border: 1px solid {t['playlist']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#download_card {{
    background: {t['bg2']}; border: 1px solid {t['border']};
    border-radius: 10px; padding: 12px;
}}
#float_win {{
    background-color: {t['bg1']}; border: 1.5px solid {t['border']}; border-radius: 14px;
}}
#shortcut_overlay {{
    background-color: {t['bg2']}; border: 1.5px solid {t['border']}; border-radius: 14px;
}}
#shortcut_key {{
    background: {t['bg4']}; color: {t['text0']};
    border: 1px solid {t['border']}; border-radius: 5px;
    padding: 2px 8px; font-family: monospace; font-size: 12px; font-weight: 700;
}}
"""

# ═══════════════════════════════════════════════════════════════════════════════
#  UTILITIES
# ═══════════════════════════════════════════════════════════════════════════════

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

# ═══════════════════════════════════════════════════════════════════════════════
#  SETTINGS & HISTORY
# ═══════════════════════════════════════════════════════════════════════════════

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
            "theme":          "midnight",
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
                with open(self._path) as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def save(self):
        with self._lock:
            atomic_write_json(self._path, self._data[-1000:])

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
    key = "video" if dl_type == "video" else "audio"
    cfg = {
        "type":          dl_type,
        "quality":       quality or settings.get(f"{key}_quality"),
        "format":        (fmt or settings.get(f"{key}_format")).lower(),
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

# ═══════════════════════════════════════════════════════════════════════════════
#  LINK QUEUE
# ═══════════════════════════════════════════════════════════════════════════════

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
        self._active_threads: Dict[str, threading.Thread] = {}
        self._result_queue: _Queue = _Queue()
        self._poll_timer:     Optional[QTimer] = None
        self._watchdog_timer: Optional[QTimer] = None

    def start_watchdog(self):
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
                vid_id, success, info, error = self._result_queue.get_nowait()
            except Exception:
                break
            self._apply_result(vid_id, success, info, error)
            changed = True
        if changed:
            self.updated.emit()

    def _apply_result(self, vid_id: str, success: bool, info: dict, error: str):
        with self._lock:
            self._active_threads.pop(vid_id, None)
            if vid_id not in self._links:
                self._dispatch_nolock()
                return
            item = self._links[vid_id]
            if success and info:
                item.status   = LinkStatus.AVAILABLE
                item.error    = ""
                item.title    = info.get("title", "Unknown")
                item.duration = info.get("duration", 0)
                item.views    = info.get("view_count", 0)
                item.channel  = info.get("uploader", info.get("channel", "Unknown"))
                item.video_info = info
                entries = _flatten_entries(info.get("entries", []))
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
                item.error  = error
            item.started_at = None
            self._dispatch_nolock()

    def _check_stalled(self):
        now = datetime.now()
        changed = False
        with self._lock:
            for vid_id, item in self._links.items():
                if item.status == LinkStatus.PROCESSING and item.started_at:
                    if (now - item.started_at).total_seconds() > 90:
                        item.status = LinkStatus.FAILED
                        item.error  = "Timeout — info fetch took more than 90 s"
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
        self._active_threads = {
            k: v for k, v in self._active_threads.items() if v.is_alive()
        }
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
            t = threading.Thread(
                target=self._fetch_worker,
                args=(vid_id, item.url),
                daemon=True,
                name=f"yt-fetch-{vid_id[:8]}",
            )
            self._active_threads[vid_id] = t
            t.start()

    def _fetch_worker(self, vid_id: str, url: str):
        success     = False
        info_result = {}
        error_msg   = ""
        try:
            pl_start = settings.get("playlist_start", 1)
            pl_max   = settings.get("playlist_max", 0)
            opts = {
                "quiet":          True,
                "no_warnings":    True,
                "socket_timeout": 20,
                "extract_flat":   "in_playlist",
                "noplaylist":     False,
                "playliststart":  pl_start,
            }
            if pl_max > 0:
                opts["playlistend"] = pl_start + pl_max - 1
            with yt_dlp.YoutubeDL(opts) as ydl:
                info_result = ydl.extract_info(url, download=False) or {}
            success = True
        except Exception as e:
            error_msg = _friendly_error(str(e))
        finally:
            self._result_queue.put((vid_id, success, info_result, error_msg))

    # Public API
    def add(self, url: str) -> Optional[str]:
        url = url.strip()
        if not validate_url(url):
            return None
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
# ═══════════════════════════════════════════════════════════════════════════════
#  PERSISTENT QUEUE — (de)serialisation
# ═══════════════════════════════════════════════════════════════════════════════

def _dlitem_to_dict(item: "DLItem") -> dict:
    return {
        "id": item.id, "url": item.url, "title": item.title,
        "config": item.config, "save_path": item.save_path,
        "is_playlist": item.is_playlist,
        "playlist_index": item.playlist_index,
        "playlist_total": item.playlist_total,
    }

def _dict_to_dlitem(d: dict) -> "DLItem":
    return DLItem(
        id=d.get("id") or str(uuid.uuid4()),
        url=d["url"], title=d.get("title", ""),
        config=d.get("config", {}), save_path=d.get("save_path", get_download_dir()),
        is_playlist=d.get("is_playlist", False),
        playlist_index=d.get("playlist_index", 0),
        playlist_total=d.get("playlist_total", 0),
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
            if (not ok and err_msg == "Cancelled by user"
                    and self.item.status != "paused"):
                _cleanup_partials(self.item.save_path)
            self._push_done(ok, err_msg, filesize, final_path)

    def _do_download(self):
        item = self.item
        if self._cancelled:
            return False, "Cancelled by user", 0, ""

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
        sponsorblock    = cfg.get("sponsorblock", False)
        sb_categories   = cfg.get("sponsorblock_categories") or ["sponsor", "selfpromo", "interaction"]
        pref_pl_folder  = cfg.get("prefer_playlist_folder", True)
        cookies_browser = cfg.get("cookies_browser", "")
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
            "noplaylist":                    not is_playlist,
            "windowsfilenames":              True,
            "overwrites":                    False,
        }

        if is_playlist:
            opts["playliststart"] = pl_start
            if pl_max > 0:
                opts["playlistend"] = pl_start + pl_max - 1

        if cookies_browser:
            opts["cookiesfrombrowser"] = (cookies_browser,)

        if use_archive:
            opts["download_archive"] = str(Path(item.save_path) / ".downloaded_archive.txt")

        if rate_limit_kbps and rate_limit_kbps > 0:
            opts["ratelimit"] = int(rate_limit_kbps) * 1024

        if proxy_url:
            opts["proxy"] = proxy_url

        if write_desc:
            opts["writedescription"] = True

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
                pp.append({"key": "FFmpegMetadata", "add_chapters": embed_chapters, "add_metadata": True})
                pp.append({"key": "EmbedThumbnail"})
                opts["writethumbnail"] = True
            elif embed_chapters:
                pp.append({"key": "FFmpegMetadata", "add_chapters": True, "add_metadata": True})

        opts["postprocessors"] = pp

        filesize   = 0
        final_path = ""
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(item.url, download=True)
                if info:
                    filesize = info.get("filesize") or info.get("filesize_approx") or 0
                    rd = info.get("requested_downloads") or []
                    if rd and rd[0].get("filepath"):
                        final_path = rd[0]["filepath"]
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
                        if info:
                            filesize = info.get("filesize") or info.get("filesize_approx") or 0
                            rd = info.get("requested_downloads") or []
                            if rd and rd[0].get("filepath"):
                                final_path = rd[0]["filepath"]
                    return True, "", filesize, final_path
                except Exception as e2:
                    return False, _friendly_error(str(e2)), 0, ""
            return False, _friendly_error(msg), 0, ""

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

    def start_watchdog(self):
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
                items = list(self._pending) + list(self._paused)
                data = [_dlitem_to_dict(i) for i in items]
            atomic_write_json(self._queue_file, data)
        except Exception as e:
            logging.error(f"persist queue failed: {e}")

    def load_persisted_queue(self):
        if not self._queue_file.exists():
            return
        try:
            with open(self._queue_file) as f:
                data = json.load(f)
            if not data:
                return
            with self._lock:
                for d in data:
                    self._pending.append(_dict_to_dlitem(d))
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
        retry_scheduled = False
        item = None
        with self._lock:
            entry = self._active.pop(id_, None)
            if not entry:
                return
            item = entry[0]
            if item.status == "paused":
                return  # déjà géré par pause(), rien à faire de plus
            if ok:
                item.status     = "completed"
                item.progress   = 100
                item.filesize   = filesize
                item.final_path = final_path
                self._completed.append(item)
                if len(self._completed) > 100:
                    self._completed.pop(0)
            else:
                is_cancelled = "Cancelled" in error
                if (not is_cancelled and _is_retryable(error)
                        and item.retry_count < len(self._RETRY_DELAYS)):
                    delay = self._RETRY_DELAYS[item.retry_count]
                    item.retry_count  += 1
                    item.status        = "retry_wait"
                    item.next_retry_at = datetime.now() + timedelta(seconds=delay)
                    item.error         = f"{error} — retrying in {delay}s"
                    self._pending.append(item)
                    retry_scheduled = True
                else:
                    item.status = "cancelled" if is_cancelled else "failed"
                    item.error  = error
                    self._failed.append(item)
                    if len(self._failed) > 50:
                        self._failed.pop(0)

        if retry_scheduled:
            self._dispatch()
            self._persist_queue()
            self.updated.emit()
            return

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
            "error":       error if not ok else "",
        })

        if ok:
            notify_path = final_path or item.save_path
            self.download_completed.emit(item.title, notify_path)

        self._persist_queue()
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
            self._active = {
                k: v for k, v in self._active.items() if v[1].is_alive()
            }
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
                entry[2].cancel()
                return
            for it in list(self._pending):
                if it.id == id_:
                    it.status = "cancelled"
                    it.error  = "Cancelled by user"
                    self._pending.remove(it)
                    self._failed.append(it)
                    break
            for it in list(self._paused):
                if it.id == id_:
                    it.status = "cancelled"
                    it.error  = "Cancelled by user"
                    self._paused.remove(it)
                    self._failed.append(it)
                    break
        self._persist_queue()
        self.updated.emit()

    def pause(self, id_: str):
        with self._lock:
            entry = self._active.get(id_)
            if not entry:
                return
            item, thread, worker = entry
            worker.cancel()
            item.status = "paused"
            item.error  = "Paused by user"
            self._paused.append(item)
        self._persist_queue()
        self.updated.emit()

    def resume(self, id_: str):
        with self._lock:
            item = next((i for i in self._paused if i.id == id_), None)
            if not item:
                return
            self._paused.remove(item)
            item.status = "pending"
            item.error  = ""
            self._pending.append(item)
        self._dispatch()
        self._persist_queue()
        self.updated.emit()

    def cancel_all(self):
        with self._lock:
            workers = [v[2] for v in self._active.values()]
            threads = [v[1] for v in self._active.values()]
            self._pending.clear()
        for w in workers:
            w.cancel()
        for t in threads:
            t.join(timeout=3)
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
            items.extend(item for item, _, __ in self._active.values())
            items.extend(list(self._pending))
            items.extend(list(self._paused))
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
                "paused":    len(self._paused),
                "completed": len(self._completed),
                "failed":    len(self._failed),
            }

download_manager = DownloadManager()

# ═══════════════════════════════════════════════════════════════════════════════
#  UI HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def make_label(text, obj_name=None, parent=None, bold=False, size=None, color=None):
    lbl = QLabel(text, parent)
    if obj_name:
        lbl.setObjectName(obj_name)
    if bold:
        f = lbl.font(); f.setBold(True); lbl.setFont(f)
    if size:
        f = lbl.font(); f.setPointSize(size); lbl.setFont(f)
    if color:
        lbl.setStyleSheet(f"color: {color};")
    return lbl

def make_btn(text, obj_name="btn_primary", parent=None, callback=None):
    btn = QPushButton(text, parent)
    btn.setObjectName(obj_name)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if callback:
        btn.clicked.connect(callback)
    return btn

def sep(parent=None, vertical=False):
    line = QFrame(parent)
    line.setFrameShape(QFrame.Shape.VLine if vertical else QFrame.Shape.HLine)
    line.setStyleSheet(f"color: {T('border')};")
    return line

def pill(text, style="info", parent=None):
    lbl = QLabel(text, parent)
    lbl.setObjectName(f"pill_{style}")
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return lbl

def scroll_area(widget, parent=None):
    sa = QScrollArea(parent)
    sa.setWidget(widget)
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return sa

def empty_state(icon: str, title: str, subtitle: str = "", parent=None) -> QWidget:
    container = QWidget(parent)
    layout = QVBoxLayout(container)
    layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.setSpacing(8)

    icon_lbl = QLabel(icon)
    icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    icon_lbl.setStyleSheet(f"font-size: 36px; color: {T('text3')};")
    layout.addWidget(icon_lbl)

    title_lbl = make_label(title, bold=True, color=T("text2"))
    title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(title_lbl)

    if subtitle:
        sub_lbl = make_label(subtitle, color=T("text3"))
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_lbl.setWordWrap(True)
        layout.addWidget(sub_lbl)

    return container

# ═══════════════════════════════════════════════════════════════════════════════
#  KEYBOARD SHORTCUTS OVERLAY
# ═══════════════════════════════════════════════════════════════════════════════

SHORTCUT_REFERENCE = [
    ("Navigation", [
        ("Ctrl+1 … 5",    "Switch between pages"),
        ("F5",            "Refresh current page"),
    ]),
    ("URL Input", [
        ("Ctrl+L",        "Focus URL bar (Start page)"),
        ("Enter",         "Add URL"),
    ]),
    ("Downloads", [
        ("Ctrl+D",        "Download all available links"),
        ("Ctrl+R",        "Retry all failed links/downloads"),
        ("Ctrl+Shift+C",  "Cancel all active downloads"),
    ]),
    ("Interface", [
        ("?",             "Show this shortcuts overlay"),
        ("Esc",           "Close this overlay"),
        ("Drag & Drop",   "Drop YouTube links anywhere on the window"),
    ]),
]

class ShortcutOverlay(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)

        card = QFrame()
        card.setObjectName("shortcut_overlay")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        hdr = QHBoxLayout()
        hdr.addWidget(make_label("⌨  Keyboard Shortcuts", bold=True, size=14))
        hdr.addStretch()
        close = make_btn("✕", "btn_icon", callback=self.close)
        close.setFixedSize(28, 28)
        hdr.addWidget(close)
        layout.addLayout(hdr)
        layout.addWidget(sep())

        grid = QHBoxLayout()
        grid.setSpacing(32)

        for section, items in SHORTCUT_REFERENCE:
            col = QVBoxLayout()
            col.setSpacing(8)
            col.addWidget(make_label(section.upper(), "section_label"))
            for key, desc in items:
                row = QHBoxLayout()
                key_lbl = QLabel(key)
                key_lbl.setObjectName("shortcut_key")
                key_lbl.setFixedWidth(130)
                row.addWidget(key_lbl)
                row.addWidget(make_label(desc, color=T("text1")))
                col.addLayout(row)
            col.addStretch()
            grid.addLayout(col)

        layout.addLayout(grid)

        close_btn = make_btn("Close  (Esc)", "btn_secondary", callback=self.close)
        close_btn.setFixedHeight(38)
        layout.addWidget(close_btn)

        outer.addWidget(card)

        QShortcut(QKeySequence("Escape"), self).activated.connect(self.close)

# ═══════════════════════════════════════════════════════════════════════════════
#  PLAYLIST SELECTOR DIALOG
# ═══════════════════════════════════════════════════════════════════════════════

class PlaylistDialog(QDialog):
    def __init__(self, link_item: LinkItem, parent=None):
        super().__init__(parent)
        self.link_item = link_item
        self.setWindowTitle("Playlist — Select Videos")
        self.setMinimumSize(600, 520)
        self.setStyleSheet(QApplication.instance().styleSheet())
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        hdr = QHBoxLayout()
        title = make_label(self.link_item.title[:60] or "Playlist", bold=True, size=14)
        count = pill(f"{self.link_item.playlist_count} videos", "playlist")
        hdr.addWidget(title); hdr.addStretch(); hdr.addWidget(count)
        layout.addLayout(hdr)
        layout.addWidget(make_label(f"Channel: {self.link_item.channel}", color=T("text2")))
        layout.addWidget(sep())

        sel_row = QHBoxLayout()
        sel_all  = make_btn("Select All",  "btn_secondary", callback=self._select_all)
        sel_none = make_btn("Select None", "btn_secondary", callback=self._select_none)
        self._count_lbl = make_label("All selected")
        sel_row.addWidget(sel_all); sel_row.addWidget(sel_none)
        sel_row.addStretch(); sel_row.addWidget(self._count_lbl)
        layout.addLayout(sel_row)

        entries = self.link_item.playlist_entries
        self.table = QTableWidget(len(entries), 3)
        self.table.setHorizontalHeaderLabels(["", "#", "Title"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 40); self.table.setColumnWidth(1, 50)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.verticalHeader().setVisible(False)

        self._checks: List[QCheckBox] = []
        for i, entry in enumerate(entries):
            cb = QCheckBox(); cb.setChecked(True)
            cb.stateChanged.connect(self._update_count)
            self._checks.append(cb)
            cb_widget = QWidget()
            cb_layout = QHBoxLayout(cb_widget)
            cb_layout.addWidget(cb); cb_layout.setContentsMargins(8, 0, 0, 0)
            self.table.setCellWidget(i, 0, cb_widget)
            self.table.setItem(i, 1, QTableWidgetItem(str(i+1)))
            self.table.setItem(i, 2, QTableWidgetItem(entry.get("title","Unknown")))
            self.table.setRowHeight(i, 36)
        layout.addWidget(self.table)

        layout.addWidget(sep())
        cfg_row = QHBoxLayout()
        cfg_row.addWidget(make_label("Type:"))
        self.type_combo = QComboBox(); self.type_combo.addItems(["Video", "Audio Only"])
        cfg_row.addWidget(self.type_combo)
        cfg_row.addWidget(make_label("Quality:"))
        self.quality_combo = QComboBox(); self.quality_combo.addItems(VIDEO_QUALITIES)
        self.quality_combo.setCurrentText(settings.get("video_quality"))
        cfg_row.addWidget(self.quality_combo)
        cfg_row.addWidget(make_label("Format:"))
        self.format_combo = QComboBox(); self.format_combo.addItems(VIDEO_FORMATS)
        self.format_combo.setCurrentText(settings.get("video_format"))
        cfg_row.addWidget(self.format_combo)
        cfg_row.addStretch()
        layout.addLayout(cfg_row)
        self.type_combo.currentIndexChanged.connect(self._on_type_change)

        note = make_label(
            "Note: per-item audio language and clipping aren't available for bulk "
            "playlist downloads — use the global preferred language in Settings.",
            color=T("text3"))
        note.setWordWrap(True)
        layout.addWidget(note)

        btns = QDialogButtonBox()
        dl_btn = make_btn("Download Selected", "btn_primary"); dl_btn.clicked.connect(self.accept)
        cancel_btn = make_btn("Cancel", "btn_secondary"); cancel_btn.clicked.connect(self.reject)
        btns.addButton(dl_btn, QDialogButtonBox.ButtonRole.AcceptRole)
        btns.addButton(cancel_btn, QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(btns)
        self._update_count()

    def _select_all(self):
        for cb in self._checks: cb.setChecked(True)
    def _select_none(self):
        for cb in self._checks: cb.setChecked(False)
    def _update_count(self):
        n = sum(1 for cb in self._checks if cb.isChecked())
        self._count_lbl.setText(f"{n} selected")

    def _on_type_change(self, idx):
        is_audio = idx == 1
        self.quality_combo.clear(); self.format_combo.clear()
        if is_audio:
            self.quality_combo.addItems(AUDIO_QUALITIES)
            self.format_combo.addItems(AUDIO_FORMATS)
        else:
            self.quality_combo.addItems(VIDEO_QUALITIES)
            self.format_combo.addItems(VIDEO_FORMATS)

    def get_config(self):
        is_audio = self.type_combo.currentIndex() == 1
        selected_indices = [i for i, cb in enumerate(self._checks) if cb.isChecked()]
        cfg = build_config(
            "audio" if is_audio else "video",
            quality=self.quality_combo.currentText(),
            fmt=self.format_combo.currentText().lower(),
        )
        cfg["selected_indices"] = selected_indices
        return cfg
# ═══════════════════════════════════════════════════════════════════════════════
#  PAGES
# ═══════════════════════════════════════════════════════════════════════════════

class StartPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._url_entry: Optional[QLineEdit] = None
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.setContentsMargins(60, 40, 60, 40)

        card = QFrame(); card.setObjectName("card"); card.setFixedWidth(520)
        c_layout = QVBoxLayout(card)
        c_layout.setSpacing(16); c_layout.setContentsMargins(32, 32, 32, 32)

        icon_lbl = make_label("▶", size=38, color=T("accent"))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(icon_lbl)

        title = make_label("Paste a YouTube Link", obj_name="page_title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(title)

        sub = make_label(
            "Supports single videos, Shorts, Live streams, and full Playlists.\n"
            "Paste a URL and hit Enter, drag-and-drop links on this window, "
            "or use auto-clipboard detection.",
            color=T("text2"))
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter); sub.setWordWrap(True)
        c_layout.addWidget(sub)
        c_layout.addSpacing(8)

        url_row = QHBoxLayout()
        self._url_entry = QLineEdit()
        self._url_entry.setObjectName("url_bar")
        self._url_entry.setPlaceholderText("https://youtube.com/watch?v=…  (Ctrl+L to focus)")
        self._url_entry.setFixedHeight(46)
        self._url_entry.returnPressed.connect(self._on_submit)
        url_row.addWidget(self._url_entry)

        add_btn = make_btn("Add", "btn_primary", callback=self._on_submit)
        add_btn.setFixedHeight(46); add_btn.setFixedWidth(80)
        url_row.addWidget(add_btn)
        c_layout.addLayout(url_row)

        self.status_lbl = make_label("", color=T("success"))
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(self.status_lbl)
        c_layout.addSpacing(8)

        shortcut_hint = make_label("Tip: press ? anywhere for keyboard shortcuts", color=T("text3"))
        shortcut_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(shortcut_hint)

        tips_row = QHBoxLayout()
        for tip in ["Single Video", "Playlist", "Shorts", "Live Stream"]:
            tips_row.addWidget(pill("✓ " + tip, "success"))
        c_layout.addLayout(tips_row)

        c_layout.addSpacing(12)
        batch_title = make_label("BATCH IMPORT", "section_label")
        c_layout.addWidget(batch_title)

        self.batch_entry = QTextEdit()
        self.batch_entry.setPlaceholderText("Paste multiple URLs here, one per line…")
        self.batch_entry.setMaximumHeight(100)
        self.batch_entry.setStyleSheet(f"""
            QTextEdit {{
                background: {T('bg3')}; border: 1.5px solid {T('border')};
                border-radius: 8px; padding: 8px; color: {T('text0')};
            }}
            QTextEdit:focus {{ border-color: {T('accent')}; }}
        """)
        c_layout.addWidget(self.batch_entry)
        batch_btn = make_btn("Add All URLs", "btn_secondary", callback=self._batch_add)
        c_layout.addWidget(batch_btn)

        outer.addWidget(card)

        self.stats_row = QHBoxLayout()
        self.stats_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addLayout(self.stats_row)
        self._refresh_stats()

    def focus_url(self):
        if self._url_entry:
            self._url_entry.setFocus()
            self._url_entry.selectAll()

    def _on_submit(self):
        url = self._url_entry.text().strip()
        if not url:
            return
        if not validate_url(url):
            self._set_status("⚠ Not a valid YouTube URL", T("warning"))
            return
        result = link_queue.add(url)
        if result:
            self._set_status("✓ Link added to queue — switch to Pending Links", T("success"))
            self._url_entry.clear()
        else:
            self._set_status("ℹ Already in queue", T("info"))

    def _batch_add(self):
        text = self.batch_entry.toPlainText()
        urls = [l.strip() for l in text.splitlines() if l.strip()]
        added = sum(1 for u in urls if validate_url(u) and link_queue.add(u))
        self.batch_entry.clear()
        self._set_status(f"✓ Added {added} of {len(urls)} URLs", T("success"))

    def _set_status(self, msg: str, color: str):
        self.status_lbl.setText(msg)
        self.status_lbl.setStyleSheet(f"color: {color};")
        QTimer.singleShot(3000, lambda: self.status_lbl.setText(""))

    def _refresh_stats(self):
        while self.stats_row.count():
            item = self.stats_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        st = history.stats()
        for label, value, color_key in [
            ("Downloads", str(st["total"]),     "info"),
            ("Completed", str(st["completed"]), "success"),
            ("Failed",    str(st["failed"]),    "error"),
        ]:
            card = QFrame(); card.setObjectName("card")
            cl   = QVBoxLayout(card); cl.setContentsMargins(20, 12, 20, 12); cl.setSpacing(4)
            v = make_label(value, bold=True, size=20, color=T(color_key))
            v.setAlignment(Qt.AlignmentFlag.AlignCenter)
            k = make_label(label, color=T("text2"))
            k.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cl.addWidget(v); cl.addWidget(k)
            self.stats_row.addWidget(card)


class PendingPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()
        link_queue.updated.connect(self.refresh)

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 25, 30, 20); layout.setSpacing(16)

        hdr = QHBoxLayout()
        hdr.addWidget(make_label("Pending Links", "page_title"))
        hdr.addStretch()
        self.counts_lbl = make_label("", color=T("text2"))
        hdr.addWidget(self.counts_lbl)
        layout.addLayout(hdr)

        tab_row = QHBoxLayout()
        self._current_tab = "available"
        self.tab_btns: Dict[str, QPushButton] = {}
        for tab_id, text in [("available","Available"),("processing","Processing"),("failed","Failed")]:
            btn = make_btn(text, "btn_secondary"); btn.setCheckable(True); btn.setFixedHeight(36)
            btn.clicked.connect(lambda _, t=tab_id: self._switch_tab(t))
            tab_row.addWidget(btn); self.tab_btns[tab_id] = btn
        tab_row.addStretch()

        self.dl_all_btn = make_btn("⬇  Download All  (Ctrl+D)", "btn_primary",
                                   callback=self._download_all)
        self.dl_all_btn.setFixedHeight(36); tab_row.addWidget(self.dl_all_btn)

        retry_btn = make_btn("↺  Retry All  (Ctrl+R)", "btn_secondary",
                             callback=link_queue.retry_all_failed)
        retry_btn.setFixedHeight(36); tab_row.addWidget(retry_btn)

        clear_btn = make_btn("✕  Clear Tab", "btn_secondary", callback=self._clear_tab)
        clear_btn.setFixedHeight(36); tab_row.addWidget(clear_btn)
        layout.addLayout(tab_row)

        self.list_container = QWidget()
        self.list_layout    = QVBoxLayout(self.list_container)
        self.list_layout.setSpacing(6)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll_area(self.list_container))

        self._switch_tab("available")

    def _switch_tab(self, tab_id: str):
        self._current_tab = tab_id
        for tid, btn in self.tab_btns.items():
            btn.setChecked(tid == tab_id)
            btn.setObjectName("btn_primary" if tid == tab_id else "btn_secondary")
            btn.style().unpolish(btn); btn.style().polish(btn)
        self.dl_all_btn.setVisible(tab_id == "available")
        self.refresh()

    def refresh(self):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()

        counts = link_queue.counts()
        self.counts_lbl.setText(
            f"Available: {counts['available']}   Processing: {counts['pending']}   Failed: {counts['failed']}")
        for tid, btn in self.tab_btns.items():
            n = {"available": counts["available"],
                 "processing": counts["pending"],
                 "failed":     counts["failed"]}[tid]
            btn.setText(f"{'Available' if tid=='available' else tid.capitalize()} ({n})")

        tab = self._current_tab
        if tab == "available":
            items = link_queue.get_available()
        elif tab == "processing":
            items = [i for i in link_queue.get_all()
                     if i.status in (LinkStatus.PENDING, LinkStatus.PROCESSING)]
        else:
            items = link_queue.get_failed()

        if not items:
            msgs = {
                "available":  ("🔗", "No videos ready",
                               "Paste a URL on the Start page to begin"),
                "processing": ("⟳", "No links are being processed",
                               "Add a URL on the Start page"),
                "failed":     ("✕", "No failed links",
                               "All links processed successfully"),
            }
            icon, title, sub = msgs[tab]
            self.list_layout.addWidget(empty_state(icon, title, sub))
            return

        for item in items:
            self.list_layout.addWidget(self._make_card(item))

    def _make_card(self, item: LinkItem) -> QFrame:
        card = QFrame(); card.setObjectName("card")
        row  = QHBoxLayout(card)
        row.setContentsMargins(16, 12, 16, 12); row.setSpacing(12)

        dot_colors = {
            LinkStatus.PENDING:    T("text3"),
            LinkStatus.PROCESSING: T("warning"),
            LinkStatus.AVAILABLE:  T("success"),
            LinkStatus.FAILED:     T("error"),
        }
        dot = QFrame()
        dot.setStyleSheet(f"""
            background: {dot_colors.get(item.status, T('text3'))};
            border-radius: 5px;
            min-width: 10px; max-width: 10px;
            min-height: 10px; max-height: 10px;
        """)
        row.addWidget(dot)

        info = QVBoxLayout(); info.setSpacing(3)
        title = item.title or f"Fetching… ({item.video_id})"
        if len(title) > 65: title = title[:62] + "…"
        info.addWidget(make_label(title, bold=True))

        meta_parts = []
        if item.is_playlist:
            meta_parts.append(f"📋 Playlist — {item.playlist_count} videos")
        if item.status == LinkStatus.AVAILABLE:
            if item.duration: meta_parts.append(fmt_dur(item.duration))
            if item.views:    meta_parts.append(f"{fmt_views(item.views)} views")
            if item.channel:  meta_parts.append(item.channel[:30])
            langs = get_available_audio_languages(item.video_info)
            if langs:
                meta_parts.append(f"🔊 {', '.join(langs[:4])}")
        elif item.status == LinkStatus.FAILED:
            meta_parts.append(f"⚠ {item.error[:80]}")
        elif item.status == LinkStatus.PROCESSING:
            elapsed = ""
            if item.started_at:
                secs    = (datetime.now() - item.started_at).total_seconds()
                elapsed = f" — {fmt_elapsed(secs)}"
            meta_parts.append(f"⟳ Fetching video info{elapsed}…")
        else:
            meta_parts.append("Waiting in queue…")

        meta_color = T("error") if item.status == LinkStatus.FAILED else T("text2")
        info.addWidget(make_label(" · ".join(meta_parts), color=meta_color))
        row.addLayout(info); row.addStretch()

        if item.is_playlist:        row.addWidget(pill("PLAYLIST", "playlist"))
        elif item.status == LinkStatus.AVAILABLE: row.addWidget(pill("READY", "success"))

        if item.status == LinkStatus.AVAILABLE:
            if item.is_playlist:
                dl_btn = make_btn("Select & Download", "btn_primary",
                                  callback=lambda _, i=item: self._open_playlist_dialog(i))
            else:
                dl_btn = make_btn("Download", "btn_primary",
                                  callback=lambda _, i=item: self._download_item(i))
            dl_btn.setFixedHeight(34); row.addWidget(dl_btn)

        if item.status == LinkStatus.FAILED:
            retry_btn = make_btn("Retry", "btn_secondary",
                                 callback=lambda _, i=item: link_queue.retry(i.video_id))
            retry_btn.setFixedHeight(34); row.addWidget(retry_btn)

            detail_btn = make_btn("Details", "btn_secondary",
                                  callback=lambda _, i=item: self._show_error_detail(i))
            detail_btn.setFixedHeight(34); row.addWidget(detail_btn)

        rm_btn = make_btn("✕", "btn_icon",
                          callback=lambda _, i=item: link_queue.remove(i.video_id))
        rm_btn.setFixedSize(30, 30); rm_btn.setToolTip("Remove")
        row.addWidget(rm_btn)
        return card

    def _show_error_detail(self, item: LinkItem):
        dlg = QDialog(self)
        dlg.setWindowTitle("Error Details")
        dlg.setMinimumWidth(480)
        lay = QVBoxLayout(dlg)
        lay.addWidget(make_label(item.title or item.url, bold=True))
        lay.addWidget(sep())
        txt = QTextEdit(); txt.setPlainText(item.error or "No details available.")
        txt.setReadOnly(True); txt.setFixedHeight(140)
        lay.addWidget(txt)
        close = make_btn("Close", "btn_secondary", callback=dlg.accept)
        close.setFixedHeight(36); lay.addWidget(close)
        dlg.exec()

    def _download_item(self, item: LinkItem, config: dict = None):
        if config is None:
            config = build_config("video")
        dl_item = DLItem(
            id=str(uuid.uuid4()), url=item.url, title=item.title,
            config=config, save_path=settings.get("download_path"),
            is_playlist=item.is_playlist,
        )
        download_manager.enqueue(dl_item)
        link_queue.remove(item.video_id)

    def _open_playlist_dialog(self, item: LinkItem):
        dlg = PlaylistDialog(item, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        cfg      = dlg.get_config()
        selected = cfg.pop("selected_indices", [])
        entries  = item.playlist_entries
        if not selected:
            return
        if len(selected) == len(entries):
            self._download_item(item, cfg)
        else:
            for idx in selected:
                if idx < len(entries):
                    entry = entries[idx]
                    url   = entry.get("url") or f"https://youtube.com/watch?v={entry.get('id','')}"
                    sub   = LinkItem(url=url,
                                     video_id=entry.get("id") or str(uuid.uuid4()),
                                     status=LinkStatus.AVAILABLE,
                                     title=entry.get("title","Unknown"))
                    self._download_item(sub, cfg)
            link_queue.remove(item.video_id)

    def _download_all(self):
        for item in link_queue.get_available():
            if item.is_playlist:
                self._open_playlist_dialog(item)
            else:
                self._download_item(item)

    def _clear_tab(self):
        mapping = {
            "available":  LinkStatus.AVAILABLE,
            "processing": LinkStatus.PENDING,
            "failed":     LinkStatus.FAILED,
        }
        link_queue.clear_by_status(mapping[self._current_tab])


class QueuePage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()
        download_manager.updated.connect(self._mark_dirty)
        self._dirty = False
        self._last_snapshot = ""
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._maybe_refresh)
        self._timer.start(900)

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 25, 30, 20); layout.setSpacing(16)

        hdr = QHBoxLayout()
        hdr.addWidget(make_label("Download Queue", "page_title"))
        hdr.addStretch()
        self.stats_lbl = make_label("", color=T("text2"))
        hdr.addWidget(self.stats_lbl)
        layout.addLayout(hdr)

        btn_row = QHBoxLayout()
        for txt, obj, cb in [
            ("Clear Completed", "btn_secondary", download_manager.clear_completed),
            ("Retry Failed  (Ctrl+R)", "btn_secondary", download_manager.retry_failed),
            ("Cancel All  (Ctrl+Shift+C)", "btn_danger", self._confirm_cancel),
        ]:
            b = make_btn(txt, obj, callback=cb); b.setFixedHeight(36); btn_row.addWidget(b)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.list_container = QWidget()
        self.list_layout    = QVBoxLayout(self.list_container)
        self.list_layout.setSpacing(8)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll_area(self.list_container))

    def _confirm_cancel(self):
        st = download_manager.stats()
        if st["active"] == 0 and st["pending"] == 0:
            return
        if QMessageBox.question(
                self, "Cancel All",
                f"Cancel {st['active']} active and {st['pending']} pending downloads?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            download_manager.cancel_all()

    def _mark_dirty(self):
        self._dirty = True

    def _maybe_refresh(self):
        items = download_manager.get_all()
        snapshot = "|".join(
            f"{i.id}:{i.status}:{int(i.progress)}:{i.speed}"
            for i in items
        )
        if snapshot == self._last_snapshot and not self._dirty:
            return
        self._last_snapshot = snapshot
        self._dirty = False
        self._rebuild(items)

    def refresh(self):
        self._dirty = True
        items = download_manager.get_all()
        self._last_snapshot = ""
        self._rebuild(items)

    def _rebuild(self, items: List[DLItem]):
        while self.list_layout.count():
            it = self.list_layout.takeAt(0)
            if it.widget(): it.widget().deleteLater()

        st = download_manager.stats()
        self.stats_lbl.setText(
            f"Active: {st['active']}  ·  Pending: {st['pending']}  ·  Paused: {st['paused']}  ·  "
            f"Done: {st['completed']}  ·  Failed: {st['failed']}")

        if not items:
            self.list_layout.addWidget(
                empty_state("↓", "Queue is empty",
                            "Downloaded files appear here once you start a download"))
            return

        for item in items:
            self.list_layout.addWidget(self._make_card(item))

    def _make_card(self, item: DLItem) -> QFrame:
        card = QFrame(); card.setObjectName("card")
        main = QVBoxLayout(card)
        main.setContentsMargins(16, 12, 16, 12); main.setSpacing(8)

        top = QHBoxLayout()
        title = item.title[:60] + ("…" if len(item.title) > 60 else "")
        top.addWidget(make_label(title, bold=True)); top.addStretch()

        status_styles = {
            "pending":     ("QUEUED",      "info"),
            "retry_wait":  ("RETRYING",    "warning"),
            "paused":      ("PAUSED",      "warning"),
            "downloading": ("DOWNLOADING", "warning"),
            "processing":  ("POST-PROCESSING", "warning"),
            "completed":   ("COMPLETED",   "success"),
            "failed":      ("FAILED",      "error"),
            "cancelled":   ("CANCELLED",   "error"),
        }
        status_text, pill_style = status_styles.get(item.status, (item.status.upper(), "info"))
        top.addWidget(pill(status_text, pill_style))

        if item.is_playlist:
            top.addWidget(pill(
                f"PLAYLIST {item.playlist_index}/{item.playlist_total}"
                if item.playlist_total else "PLAYLIST", "playlist"))

        if item.status == "downloading":
            pause_btn = make_btn("⏸", "btn_icon",
                                 callback=lambda _, i=item: download_manager.pause(i.id))
            pause_btn.setFixedSize(28, 28); pause_btn.setToolTip("Pause")
            top.addWidget(pause_btn)

        if item.status in ("downloading", "pending", "retry_wait"):
            cancel_btn = make_btn("✕", "btn_icon",
                                  callback=lambda _, i=item: download_manager.cancel(i.id))
            cancel_btn.setFixedSize(28, 28); top.addWidget(cancel_btn)

        main.addLayout(top)

        if item.status in ("downloading", "processing"):
            pb = QProgressBar(); pb.setValue(int(item.progress)); pb.setFixedHeight(6)
            main.addWidget(pb)

            info_row = QHBoxLayout()
            info_row.addWidget(make_label(f"{item.progress:.1f}%", color=T("text1")))

            if item.status == "processing":
                elapsed_str = ""
                if item.processing_started_at:
                    secs = (datetime.now() - item.processing_started_at).total_seconds()
                    elapsed_str = f"  ({fmt_elapsed(secs)})"
                info_row.addWidget(make_label(
                    f"⟳ Post-processing{elapsed_str}…", color=T("warning")))
            else:
                if item.speed:   info_row.addWidget(make_label(item.speed, color=T("info")))
                if item.eta:     info_row.addWidget(make_label(f"ETA {item.eta}", color=T("text2")))
            if item.filesize:    info_row.addWidget(make_label(fmt_bytes(item.filesize), color=T("text2")))
            info_row.addStretch()
            main.addLayout(info_row)

        elif item.status == "paused":
            info_row = QHBoxLayout()
            info_row.addWidget(make_label(f"⏸ Paused at {item.progress:.1f}%", color=T("warning")))
            resume_btn = make_btn("▶ Resume", "btn_secondary",
                                  callback=lambda _, i=item: download_manager.resume(i.id))
            resume_btn.setFixedHeight(28)
            info_row.addWidget(resume_btn)
            cancel_btn = make_btn("✕ Cancel", "btn_secondary",
                                  callback=lambda _, i=item: download_manager.cancel(i.id))
            cancel_btn.setFixedHeight(28)
            info_row.addWidget(cancel_btn)
            info_row.addStretch()
            main.addLayout(info_row)

        elif item.status == "retry_wait":
            info_row = QHBoxLayout()
            remain = ""
            if item.next_retry_at:
                secs = max(0, (item.next_retry_at - datetime.now()).total_seconds())
                remain = f" ({int(secs)}s)"
            info_row.addWidget(make_label(f"⏳ Waiting to retry{remain}…", color=T("warning")))
            if item.error:
                err_lbl = make_label(item.error[:80], color=T("text2"))
                info_row.addWidget(err_lbl)
            info_row.addStretch()
            main.addLayout(info_row)

        elif item.status == "completed":
            info_row = QHBoxLayout()
            if item.filesize:
                info_row.addWidget(make_label(f"✓ Saved  {fmt_bytes(item.filesize)}", color=T("success")))
            cfg = item.config
            info_row.addWidget(make_label(
                f"{cfg.get('type','').upper()}  {cfg.get('quality','')}  {cfg.get('format','').upper()}",
                color=T("text2")))
            info_row.addStretch()
            open_btn = make_btn("📂 Folder", "btn_secondary",
                                callback=lambda _, i=item: self._open_folder(i))
            open_btn.setFixedHeight(28)
            info_row.addWidget(open_btn)
            if item.final_path:
                play_btn = make_btn("▶ Play", "btn_secondary",
                                    callback=lambda _, i=item: self._play_file(i))
                play_btn.setFixedHeight(28)
                info_row.addWidget(play_btn)
            main.addLayout(info_row)

        elif item.status in ("failed", "cancelled"):
            err_row = QHBoxLayout()
            err_lbl = make_label(item.error[:100], color=T("error"))
            err_lbl.setWordWrap(True)
            err_row.addWidget(err_lbl); err_row.addStretch()
            if item.error:
                detail_btn = make_btn("Details", "btn_secondary",
                                      callback=lambda _, i=item: self._show_error_detail(i))
                detail_btn.setFixedHeight(28); detail_btn.setFixedWidth(70)
                err_row.addWidget(detail_btn)
            main.addLayout(err_row)

        return card

    def _open_folder(self, item: DLItem):
        path = Path(item.final_path).parent if item.final_path else Path(item.save_path)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _play_file(self, item: DLItem):
        if item.final_path and Path(item.final_path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(item.final_path))

    def _show_error_detail(self, item: DLItem):
        dlg = QDialog(self); dlg.setWindowTitle("Download Error"); dlg.setMinimumWidth(480)
        lay = QVBoxLayout(dlg)
        lay.addWidget(make_label(item.title or item.url, bold=True))
        lay.addWidget(sep())
        txt = QTextEdit(); txt.setPlainText(item.error or "No details."); txt.setReadOnly(True)
        txt.setFixedHeight(160); lay.addWidget(txt)
        hint = make_label(
            "Hint: make sure FFmpeg is installed and in your PATH for "
            "merging and thumbnail embedding.", color=T("text3"))
        hint.setWordWrap(True); lay.addWidget(hint)
        close = make_btn("Close", "btn_secondary", callback=dlg.accept)
        close.setFixedHeight(36); lay.addWidget(close)
        dlg.exec()


class HistoryPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 25, 30, 20); layout.setSpacing(16)

        hdr = QHBoxLayout()
        hdr.addWidget(make_label("Download History", "page_title"))
        hdr.addStretch()
        self.total_lbl = make_label("", color=T("text2"))
        hdr.addWidget(self.total_lbl)
        clear_btn = make_btn("Clear All", "btn_danger", callback=self._clear)
        clear_btn.setFixedHeight(36); hdr.addWidget(clear_btn)
        layout.addLayout(hdr)

        filt_row = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("Search history… (title or URL)")
        self.search.setFixedHeight(40); self.search.textChanged.connect(self.refresh)
        filt_row.addWidget(self.search, stretch=2)

        self.type_filter = QComboBox()
        self.type_filter.addItems(["All Types", "Video", "Audio"])
        self.type_filter.currentIndexChanged.connect(self.refresh)
        filt_row.addWidget(self.type_filter)

        self.status_filter = QComboBox()
        self.status_filter.addItems(["All Status", "Completed", "Failed"])
        self.status_filter.currentIndexChanged.connect(self.refresh)
        filt_row.addWidget(self.status_filter)
        layout.addLayout(filt_row)

        self.list_container = QWidget()
        self.list_layout    = QVBoxLayout(self.list_container)
        self.list_layout.setSpacing(5)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll_area(self.list_container))
        self.refresh()

    def refresh(self):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()

        entries = history.get_all()
        q       = self.search.text().lower()
        if q:
            entries = [e for e in entries
                       if q in e.get("title","").lower() or q in e.get("url","").lower()]

        type_f = self.type_filter.currentText()
        if type_f != "All Types":
            entries = [e for e in entries if e.get("type","").lower() == type_f.lower()]

        status_f = self.status_filter.currentText()
        if status_f != "All Status":
            entries = [e for e in entries if e.get("status","").lower() == status_f.lower()]

        self.total_lbl.setText(f"{len(entries)} entries")
        if not entries:
            self.list_layout.addWidget(
                empty_state("☰", "No history found",
                            "Your completed and failed downloads will appear here"))
            return

        for entry in entries[:200]:
            self.list_layout.addWidget(self._make_row(entry))

    def _make_row(self, entry: dict) -> QFrame:
        card = QFrame(); card.setObjectName("card")
        row  = QHBoxLayout(card); row.setContentsMargins(14, 10, 14, 10)

        ok  = entry.get("status") == "completed"
        dot = QFrame()
        dot.setStyleSheet(f"""
            background: {T('success') if ok else T('error')};
            border-radius: 4px;
            min-width:8px; max-width:8px; min-height:8px; max-height:8px;
        """)
        row.addWidget(dot)

        info = QVBoxLayout(); info.setSpacing(2)
        title = entry.get("title","Unknown")[:65]
        info.addWidget(make_label(title, bold=True))
        meta = f"{entry.get('type','').upper()}  ·  {entry.get('quality','')}  ·  {entry.get('format','').upper()}"
        if entry.get("filesize"):
            meta += f"  ·  {fmt_bytes(entry['filesize'])}"
        if entry.get("is_playlist"):
            meta += "  ·  PLAYLIST"
        if not ok and entry.get("error"):
            meta += f"  ·  {entry.get('error','')[:60]}"
        info.addWidget(make_label(meta, color=T("text2" if ok else "error")))
        row.addLayout(info); row.addStretch()

        ts = entry.get("timestamp","")[:16].replace("T","  ")
        row.addWidget(make_label(ts, color=T("text3")))

        redl_btn = make_btn("⟳ Redownload", "btn_secondary",
                            callback=lambda _, e=entry: self._redownload(e))
        redl_btn.setFixedHeight(30)
        row.addWidget(redl_btn)
        return card

    def _redownload(self, entry: dict):
        url = entry.get("url", "")
        if not url or not validate_url(url):
            QMessageBox.warning(self, "Cannot Redownload", "Original URL is missing or invalid.")
            return
        cfg = build_config(
            entry.get("type", "video") or "video",
            quality=entry.get("quality") or None,
            fmt=entry.get("format") or None,
        )
        dl_item = DLItem(
            id=str(uuid.uuid4()), url=url, title=entry.get("title", "Unknown"),
            config=cfg, save_path=settings.get("download_path"),
            is_playlist=entry.get("is_playlist", False),
        )
        download_manager.enqueue(dl_item)
        QMessageBox.information(self, "Queued", "Added back to the download queue.")

    def _clear(self):
        if QMessageBox.question(
                self, "Clear History", "Delete all download history?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            history.clear(); self.refresh()


class SettingsPage(QWidget):
    def __init__(self, on_theme_change: Callable = None, parent=None):
        super().__init__(parent)
        self._on_theme_change = on_theme_change
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(30, 25, 30, 20); outer.setSpacing(0)
        outer.addWidget(make_label("Settings", "page_title"))
        outer.addSpacing(20)

        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        layout    = QVBoxLayout(container)
        layout.setSpacing(20); layout.setContentsMargins(0, 0, 16, 20)
        scroll.setWidget(container); outer.addWidget(scroll)

        # Download path
        layout.addWidget(make_label("DOWNLOAD LOCATION", "section_label"))
        path_card = QFrame(); path_card.setObjectName("card")
        pl = QHBoxLayout(path_card); pl.setContentsMargins(16, 12, 16, 12)
        self.path_lbl = make_label(settings.get("download_path"), color=T("text1"))
        self.path_lbl.setWordWrap(True)
        pl.addWidget(self.path_lbl)
        browse_btn = make_btn("Browse…", "btn_secondary", callback=self._browse)
        browse_btn.setFixedWidth(90); pl.addWidget(browse_btn)
        layout.addWidget(path_card)

        # Theme
        layout.addWidget(make_label("THEME", "section_label"))
        theme_card = QFrame(); theme_card.setObjectName("card")
        tl = QHBoxLayout(theme_card); tl.setContentsMargins(16, 12, 16, 12)
        tl.addWidget(make_label("Color Theme:"))
        self.theme_combo = QComboBox()
        for key, t in THEMES.items():
            self.theme_combo.addItem(t["name"], key)
        cur = settings.get("theme", "midnight")
        idx = list(THEMES.keys()).index(cur) if cur in THEMES else 0
        self.theme_combo.setCurrentIndex(idx)
        tl.addWidget(self.theme_combo); tl.addStretch()
        layout.addWidget(theme_card)

        # Video
        layout.addWidget(make_label("VIDEO DEFAULTS", "section_label"))
        vid_card = QFrame(); vid_card.setObjectName("card")
        vl = QHBoxLayout(vid_card); vl.setContentsMargins(16, 12, 16, 12); vl.setSpacing(16)
        vl.addWidget(make_label("Quality:"))
        self.vq_combo = QComboBox(); self.vq_combo.addItems(VIDEO_QUALITIES)
        self.vq_combo.setCurrentText(settings.get("video_quality")); vl.addWidget(self.vq_combo)
        vl.addWidget(make_label("Format:"))
        self.vf_combo = QComboBox(); self.vf_combo.addItems(VIDEO_FORMATS)
        self.vf_combo.setCurrentText(settings.get("video_format")); vl.addWidget(self.vf_combo)
        vl.addStretch(); layout.addWidget(vid_card)

        # Audio
        layout.addWidget(make_label("AUDIO DEFAULTS", "section_label"))
        aud_card = QFrame(); aud_card.setObjectName("card")
        al_outer = QVBoxLayout(aud_card); al_outer.setContentsMargins(16, 12, 16, 12); al_outer.setSpacing(10)
        al = QHBoxLayout()
        al.addWidget(make_label("Quality:"))
        self.aq_combo = QComboBox(); self.aq_combo.addItems(AUDIO_QUALITIES)
        self.aq_combo.setCurrentText(settings.get("audio_quality")); al.addWidget(self.aq_combo)
        al.addWidget(make_label("Format:"))
        self.af_combo = QComboBox(); self.af_combo.addItems(AUDIO_FORMATS)
        self.af_combo.setCurrentText(settings.get("audio_format")); al.addWidget(self.af_combo)
        al.addStretch(); al_outer.addLayout(al)

        lang_row = QHBoxLayout()
        lang_row.addWidget(make_label("Preferred audio language priority:"))
        self.audio_lang_edit = QLineEdit(settings.get("preferred_audio_lang", "fr,en,original"))
        self.audio_lang_edit.setPlaceholderText("fr,en,original")
        lang_row.addWidget(self.audio_lang_edit)
        al_outer.addLayout(lang_row)
        hint = make_label(
            "Comma-separated codes (e.g. fr, en). 'original' falls back to the default track. "
            "Matches fr-FR, fr-CA, etc.", color=T("text3"))
        hint.setWordWrap(True)
        al_outer.addWidget(hint)
        layout.addWidget(aud_card)

        # Subtitles
        layout.addWidget(make_label("SUBTITLES", "section_label"))
        sub_card = QFrame(); sub_card.setObjectName("card")
        sl = QVBoxLayout(sub_card); sl.setContentsMargins(16, 12, 16, 12); sl.setSpacing(8)
        self.subs_cb = QCheckBox("Download Subtitles")
        self.subs_cb.setChecked(settings.get("write_subs"))
        sl.addWidget(self.subs_cb)

        sl.addWidget(make_label("Languages (select one or more):", color=T("text2")))
        self.sub_lang_list = QListWidget()
        self.sub_lang_list.setFixedHeight(120)
        self.sub_lang_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        current_langs = set(settings.get("sub_langs", ["en"]))
        for code, label in COMMON_SUBTITLE_LANGS:
            it = QListWidgetItem(f"{label} ({code})")
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if code in current_langs else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, code)
            self.sub_lang_list.addItem(it)
        sl.addWidget(self.sub_lang_list)

        sub_opts_row = QHBoxLayout()
        self.embed_subs_cb = QCheckBox("Embed as soft subtitle track")
        self.embed_subs_cb.setChecked(settings.get("embed_subs"))
        self.srt_cb = QCheckBox("Convert to SRT")
        self.srt_cb.setChecked(settings.get("convert_subs_srt"))
        sub_opts_row.addWidget(self.embed_subs_cb)
        sub_opts_row.addWidget(self.srt_cb)
        sub_opts_row.addStretch()
        sl.addLayout(sub_opts_row)
        layout.addWidget(sub_card)

        # Advanced
        layout.addWidget(make_label("ADVANCED", "section_label"))
        adv_card = QFrame(); adv_card.setObjectName("card")
        av = QVBoxLayout(adv_card); av.setContentsMargins(16, 12, 16, 12); av.setSpacing(10)
        conc_row = QHBoxLayout()
        conc_row.addWidget(make_label("Concurrent Downloads:"))
        self.conc_combo = QComboBox(); self.conc_combo.addItems(["1","2","3","4","5","6"])
        self.conc_combo.setCurrentText(str(settings.get("max_concurrent")))
        conc_row.addWidget(self.conc_combo); conc_row.addStretch(); av.addLayout(conc_row)

        self.autopaste_cb     = QCheckBox("Auto-detect clipboard URLs")
        self.autopaste_cb.setChecked(settings.get("auto_paste"))
        self.sponsorblock_cb  = QCheckBox("Remove sponsor segments (SponsorBlock) — slower, re-encodes")
        self.sponsorblock_cb.setChecked(settings.get("sponsorblock"))
        self.embed_thumb_cb   = QCheckBox("Embed thumbnail in file (requires FFmpeg)")
        self.embed_thumb_cb.setChecked(settings.get("embed_thumbnail"))
        self.playlist_folder_cb = QCheckBox("Save playlist videos in a subfolder")
        self.playlist_folder_cb.setChecked(settings.get("prefer_playlist_folder"))
        self.archive_cb = QCheckBox("Skip already-downloaded videos (archive)")
        self.archive_cb.setChecked(settings.get("use_download_archive"))
        self.chapters_cb = QCheckBox("Embed chapters")
        self.chapters_cb.setChecked(settings.get("embed_chapters"))
        self.description_cb = QCheckBox("Save video description (.description file)")
        self.description_cb.setChecked(settings.get("write_description"))
        self.open_folder_cb = QCheckBox("Open containing folder automatically after download")
        self.open_folder_cb.setChecked(settings.get("open_folder_after"))
        self.notify_cb = QCheckBox("Show a notification when a download finishes")
        self.notify_cb.setChecked(settings.get("notify_on_complete"))

        for cb in [self.autopaste_cb, self.sponsorblock_cb, self.embed_thumb_cb,
                   self.playlist_folder_cb, self.archive_cb, self.chapters_cb,
                   self.description_cb, self.open_folder_cb, self.notify_cb]:
            av.addWidget(cb)

        if sys.platform == "win32":
            self.startup_cb = QCheckBox("Start automatically with Windows (minimized to tray)")
            self.startup_cb.setChecked(settings.get("start_with_windows"))
            av.addWidget(self.startup_cb)
        else:
            self.startup_cb = None

        cook_row = QHBoxLayout()
        cook_row.addWidget(make_label("Use cookies from browser:"))
        self.cookies_combo = QComboBox()
        self.cookies_combo.addItems(["None", "chrome", "firefox", "edge", "brave", "opera", "safari"])
        cur_cb = settings.get("cookies_browser", "")
        self.cookies_combo.setCurrentText(cur_cb if cur_cb else "None")
        cook_row.addWidget(self.cookies_combo)
        cook_row.addWidget(make_label("(needed for age-restricted/members-only videos)", color=T("text3")))
        cook_row.addStretch()
        av.addLayout(cook_row)

        net_row = QHBoxLayout()
        net_row.addWidget(make_label("Rate limit (KB/s, 0 = unlimited):"))
        self.rate_limit_edit = QLineEdit(str(settings.get("rate_limit_kbps", 0)))
        self.rate_limit_edit.setFixedWidth(80)
        net_row.addWidget(self.rate_limit_edit)
        net_row.addWidget(make_label("Proxy URL:"))
        self.proxy_edit = QLineEdit(settings.get("proxy_url", ""))
        self.proxy_edit.setPlaceholderText("socks5://127.0.0.1:1080")
        net_row.addWidget(self.proxy_edit)
        av.addLayout(net_row)

        sched_row = QHBoxLayout()
        sched_row.addWidget(make_label("Scheduled start time (HH:MM, empty = immediate):"))
        self.sched_edit = QLineEdit(settings.get("scheduled_start", ""))
        self.sched_edit.setPlaceholderText("23:30")
        self.sched_edit.setFixedWidth(80)
        sched_row.addWidget(self.sched_edit)
        sched_row.addStretch()
        av.addLayout(sched_row)

        tmpl_row = QHBoxLayout()
        tmpl_row.addWidget(make_label("Custom filename template (empty = default):"))
        self.tmpl_edit = QLineEdit(settings.get("custom_filename_template", ""))
        self.tmpl_edit.setPlaceholderText("%(uploader)s/%(title)s.%(ext)s")
        tmpl_row.addWidget(self.tmpl_edit)
        av.addLayout(tmpl_row)

        update_row = QHBoxLayout()
        self._update_btn = make_btn("Update yt-dlp", "btn_secondary", callback=self._update_yt_dlp)
        self._update_btn.setFixedHeight(34)
        update_row.addWidget(self._update_btn)
        ver = getattr(yt_dlp, "version", None)
        ver_str = getattr(ver, "__version__", "unknown") if ver else "unknown"
        self._ytdlp_version_lbl = make_label(f"Current: yt-dlp {ver_str}", color=T("text3"))
        update_row.addWidget(self._ytdlp_version_lbl)
        update_row.addStretch()
        av.addLayout(update_row)

        dep_row = QHBoxLayout()
        ffmpeg_ok = check_ffmpeg()
        deno_ok   = check_deno()
        dep_row.addWidget(pill("FFmpeg ✓" if ffmpeg_ok else "FFmpeg ✕",
                               "success" if ffmpeg_ok else "error"))
        dep_row.addWidget(pill("Deno ✓" if deno_ok else "Deno ✕",
                               "success" if deno_ok else "warning"))
        dep_row.addStretch()
        av.addLayout(dep_row)

        layout.addWidget(adv_card)

        # Playlist
        layout.addWidget(make_label("PLAYLIST OPTIONS", "section_label"))
        pl_card = QFrame(); pl_card.setObjectName("card")
        pll = QHBoxLayout(pl_card); pll.setContentsMargins(16, 12, 16, 12); pll.setSpacing(16)
        pll.addWidget(make_label("Start at index:"))
        self.pl_start = QLineEdit(str(settings.get("playlist_start"))); self.pl_start.setFixedWidth(60)
        pll.addWidget(self.pl_start)
        pll.addWidget(make_label("Max items (0 = all):"))
        self.pl_max = QLineEdit(str(settings.get("playlist_max"))); self.pl_max.setFixedWidth(60)
        pll.addWidget(self.pl_max); pll.addStretch()
        layout.addWidget(pl_card)

        save_btn = make_btn("Save Settings", "btn_primary", callback=self._save)
        save_btn.setFixedHeight(44); save_btn.setFixedWidth(160)
        layout.addWidget(save_btn); layout.addStretch()

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, "Select Download Folder",
                                                self.path_lbl.text())
        if path:
            self.path_lbl.setText(path)

    def _update_yt_dlp(self):
        self._update_btn.setEnabled(False)
        self._update_btn.setText("Updating…")

        def worker():
            try:
                subprocess.check_call([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"])
                ok, msg = True, "yt-dlp updated successfully. Please restart the app."
            except Exception as e:
                ok, msg = False, str(e)
            QTimer.singleShot(0, lambda: self._on_update_done(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_done(self, ok: bool, msg: str):
        self._update_btn.setEnabled(True)
        self._update_btn.setText("Update yt-dlp")
        if ok:
            QMessageBox.information(self, "Update", msg)
        else:
            QMessageBox.warning(self, "Update failed", msg)

    def _save(self):
        dl_path = self.path_lbl.text().strip()
        if dl_path:
            try:
                Path(dl_path).mkdir(parents=True, exist_ok=True)
            except Exception as e:
                QMessageBox.warning(self, "Invalid Path",
                                    f"Could not create download path:\n{e}")
                return
        else:
            dl_path = get_download_dir()
            self.path_lbl.setText(dl_path)

        settings.set("download_path",  dl_path)
        settings.set("video_quality",  self.vq_combo.currentText())
        settings.set("video_format",   self.vf_combo.currentText())
        settings.set("audio_quality",  self.aq_combo.currentText())
        settings.set("audio_format",   self.af_combo.currentText())
        settings.set("preferred_audio_lang", self.audio_lang_edit.text().strip() or "original")
        settings.set("auto_paste",     self.autopaste_cb.isChecked())
        settings.set("sponsorblock",   self.sponsorblock_cb.isChecked())
        settings.set("embed_thumbnail", self.embed_thumb_cb.isChecked())
        settings.set("prefer_playlist_folder", self.playlist_folder_cb.isChecked())
        settings.set("use_download_archive", self.archive_cb.isChecked())
        settings.set("embed_chapters", self.chapters_cb.isChecked())
        settings.set("write_description", self.description_cb.isChecked())
        settings.set("open_folder_after", self.open_folder_cb.isChecked())
        settings.set("notify_on_complete", self.notify_cb.isChecked())
        settings.set("write_subs",     self.subs_cb.isChecked())
        settings.set("embed_subs",     self.embed_subs_cb.isChecked())
        settings.set("convert_subs_srt", self.srt_cb.isChecked())

        selected_langs = []
        for i in range(self.sub_lang_list.count()):
            it = self.sub_lang_list.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                selected_langs.append(it.data(Qt.ItemDataRole.UserRole))
        settings.set("sub_langs", selected_langs or ["en"])

        cb = self.cookies_combo.currentText()
        settings.set("cookies_browser", "" if cb == "None" else cb)

        settings.set("proxy_url", self.proxy_edit.text().strip())
        settings.set("scheduled_start", self.sched_edit.text().strip())
        settings.set("custom_filename_template", self.tmpl_edit.text().strip())

        if self.startup_cb is not None:
            enable = self.startup_cb.isChecked()
            settings.set("start_with_windows", enable)
            set_start_with_windows(enable)

        def _int_field(widget, default: int, min_val: int = 0) -> int:
            try:
                v = int(widget.text())
                return max(min_val, v)
            except (ValueError, AttributeError):
                return default

        settings.set("max_concurrent",   _int_field(self.conc_combo, 3, 1))
        settings.set("playlist_start",   _int_field(self.pl_start, 1, 1))
        settings.set("playlist_max",     _int_field(self.pl_max,   0, 0))
        settings.set("rate_limit_kbps",  _int_field(self.rate_limit_edit, 0, 0))

        new_theme = self.theme_combo.currentData()
        if new_theme != settings.get("theme"):
            settings.set("theme", new_theme)
            if self._on_theme_change:
                self._on_theme_change(new_theme)

        download_manager.max_workers = settings.get("max_concurrent")
        QMessageBox.information(self, "Settings", "Settings saved successfully!")
# ═══════════════════════════════════════════════════════════════════════════════
#  FLOATING QUICK-ADD WINDOW WITH DOWNLOAD PROGRESS
# ═══════════════════════════════════════════════════════════════════════════════

class _FloatContent(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("float_win")


class _MiniContent(_FloatContent):
    url_submitted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12); layout.setSpacing(8)

        hdr = QHBoxLayout()
        hdr.addWidget(make_label("📥 YT DOWNLOADER PRO", bold=True, color=T("text2")))
        hdr.addStretch()
        layout.addLayout(hdr)

        self._url_edit = QLineEdit()
        self._url_edit.setObjectName("url_bar")
        self._url_edit.setPlaceholderText("Paste YouTube URL and press Enter…")
        self._url_edit.setFixedHeight(40)
        self._url_edit.returnPressed.connect(self._submit)
        layout.addWidget(self._url_edit)

        self._status = make_label("", color=T("text2"))
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._status)

    def _submit(self):
        url = self._url_edit.text().strip()
        if not url:
            return
        if validate_url(url):
            self._url_edit.clear()
            self._set_status("✓ Added", T("success"))
            self.url_submitted.emit(url)
        else:
            self._set_status("⚠ Not a valid YouTube URL", T("warning"))

    def _set_status(self, msg: str, color: str):
        self._status.setText(msg); self._status.setStyleSheet(f"color: {color};")
        QTimer.singleShot(2500, lambda: self._status.setText(""))

    def set_url(self, url: str):
        self._url_edit.setText(url)


class _VideoContent(_FloatContent):
    download_requested = Signal(dict)
    collapse_requested = Signal()

    def __init__(self, item: LinkItem, parent=None):
        super().__init__(parent)
        self._item      = item
        self._q_combo   = None
        self._fmt_combo = None
        self._lang_combo = None
        self._clip_start_edit = None
        self._clip_end_edit   = None
        self._type_bg   = None
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14); layout.setSpacing(10)

        hdr = QHBoxLayout()
        status_color = T("playlist") if self._item.is_playlist else T("success")
        status_text  = "📋 PLAYLIST" if self._item.is_playlist else "▶ VIDEO READY"
        hdr.addWidget(make_label(status_text, bold=True, color=status_color))
        hdr.addStretch()
        close_btn = make_btn("✕", "btn_icon", callback=self.collapse_requested.emit)
        close_btn.setFixedSize(24, 24); hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        info_card = QFrame(); info_card.setObjectName("card")
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(12, 10, 12, 10); info_layout.setSpacing(4)
        title = self._item.title[:52] + ("…" if len(self._item.title) > 52 else "")
        title_lbl = make_label(title, bold=True); title_lbl.setWordWrap(True)
        info_layout.addWidget(title_lbl)

        meta_parts: List[str] = []
        if self._item.is_playlist:
            meta_parts.append(f"{self._item.playlist_count} videos")
        else:
            if self._item.duration: meta_parts.append(fmt_dur(self._item.duration))
            if self._item.views:    meta_parts.append(f"{fmt_views(self._item.views)} views")
        if self._item.channel: meta_parts.append(self._item.channel[:28])
        if meta_parts:
            info_layout.addWidget(make_label("  ·  ".join(meta_parts), color=T("text2")))
        layout.addWidget(info_card)

        layout.addWidget(make_label("QUICK DOWNLOAD", "section_label"))
        if self._item.is_playlist:
            pl_btn = make_btn("📋  Select & Download", "btn_primary",
                              callback=self._playlist_dialog)
            pl_btn.setFixedHeight(42); layout.addWidget(pl_btn)
        else:
            q_row = QHBoxLayout()
            vid_btn = make_btn("▶  Video", "btn_primary",
                               callback=lambda: self._quick_dl("video"))
            vid_btn.setFixedHeight(42)
            aud_btn = QPushButton("♪  Audio"); aud_btn.setObjectName("btn_secondary")
            aud_btn.setFixedHeight(42); aud_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            aud_btn.clicked.connect(lambda: self._quick_dl("audio"))
            q_row.addWidget(vid_btn); q_row.addWidget(aud_btn)
            layout.addLayout(q_row)

            layout.addWidget(sep())
            layout.addWidget(make_label("CUSTOM OPTIONS", "section_label"))

            opt_row = QHBoxLayout()
            opt_row.addWidget(make_label("Quality:"))
            self._q_combo = QComboBox()
            dynamic_q = get_available_video_qualities(self._item.video_info)
            if dynamic_q:
                for h, label in dynamic_q:
                    self._q_combo.addItem(label, h)
                self._q_combo.addItem("Best Available", -1)
            else:
                self._q_combo.addItems(VIDEO_QUALITIES)
                self._q_combo.setCurrentText(settings.get("video_quality"))
            opt_row.addWidget(self._q_combo)

            opt_row.addWidget(make_label("Format:"))
            self._fmt_combo = QComboBox(); self._fmt_combo.addItems(VIDEO_FORMATS)
            self._fmt_combo.setCurrentText(settings.get("video_format"))
            opt_row.addWidget(self._fmt_combo)
            layout.addLayout(opt_row)

            audio_langs = get_available_audio_languages(self._item.video_info)
            if audio_langs:
                lang_row = QHBoxLayout()
                lang_row.addWidget(make_label("Audio language:"))
                self._lang_combo = QComboBox()
                self._lang_combo.addItem("Auto (Settings priority)", "")
                for code in audio_langs:
                    self._lang_combo.addItem(code, code)
                lang_row.addWidget(self._lang_combo)
                lang_row.addStretch()
                layout.addLayout(lang_row)

            clip_row = QHBoxLayout()
            clip_row.addWidget(make_label("Clip start:"))
            self._clip_start_edit = QLineEdit(); self._clip_start_edit.setPlaceholderText("0:00")
            self._clip_start_edit.setFixedWidth(70)
            clip_row.addWidget(self._clip_start_edit)
            clip_row.addWidget(make_label("end:"))
            self._clip_end_edit = QLineEdit(); self._clip_end_edit.setPlaceholderText("(end)")
            self._clip_end_edit.setFixedWidth(70)
            clip_row.addWidget(self._clip_end_edit)
            clip_row.addStretch()
            layout.addLayout(clip_row)

            type_row = QHBoxLayout(); type_row.addWidget(make_label("Type:"))
            self._type_bg = QButtonGroup(self)
            for i, label in enumerate(["Video", "Audio"]):
                rb = QRadioButton(label); rb.setChecked(i == 0)
                self._type_bg.addButton(rb, i); type_row.addWidget(rb)
            type_row.addStretch(); layout.addLayout(type_row)
            self._type_bg.idToggled.connect(self._on_type_toggle)

            custom_dl_btn = make_btn("Download with these options", "btn_primary",
                                     callback=self._dl_custom)
            custom_dl_btn.setFixedHeight(38); layout.addWidget(custom_dl_btn)

    def _on_type_toggle(self, id_: int, checked: bool):
        if not checked or self._q_combo is None: return
        is_audio = (id_ == 1)
        self._q_combo.blockSignals(True); self._fmt_combo.blockSignals(True)
        self._q_combo.clear(); self._fmt_combo.clear()
        if is_audio:
            self._q_combo.addItems(AUDIO_QUALITIES); self._fmt_combo.addItems(AUDIO_FORMATS)
            self._q_combo.setCurrentText(settings.get("audio_quality"))
            self._fmt_combo.setCurrentText(settings.get("audio_format"))
        else:
            dynamic_q = get_available_video_qualities(self._item.video_info)
            if dynamic_q:
                for h, label in dynamic_q:
                    self._q_combo.addItem(label, h)
                self._q_combo.addItem("Best Available", -1)
            else:
                self._q_combo.addItems(VIDEO_QUALITIES)
                self._q_combo.setCurrentText(settings.get("video_quality"))
            self._fmt_combo.addItems(VIDEO_FORMATS)
            self._fmt_combo.setCurrentText(settings.get("video_format"))
        self._q_combo.blockSignals(False); self._fmt_combo.blockSignals(False)

    def _quick_dl(self, dl_type: str):
        cfg = build_config(dl_type)
        self.download_requested.emit(cfg)

    def _dl_custom(self):
        if self._q_combo is None: return
        is_audio = (self._type_bg.checkedId() == 1)
        cfg = build_config(
            "audio" if is_audio else "video",
            quality=self._q_combo.currentText(),
            fmt=self._fmt_combo.currentText().lower(),
        )
        if self._lang_combo is not None:
            chosen = self._lang_combo.currentData()
            if chosen:
                cfg["audio_lang"] = chosen
        if self._clip_start_edit is not None:
            cfg["clip_start"] = self._clip_start_edit.text().strip()
            cfg["clip_end"]   = self._clip_end_edit.text().strip()
        self.download_requested.emit(cfg)

    def _playlist_dialog(self):
        dlg = PlaylistDialog(self._item, self)
        if dlg.exec() != QDialog.DialogCode.Accepted: return
        cfg      = dlg.get_config()
        selected = cfg.pop("selected_indices", [])
        entries  = self._item.playlist_entries
        if not selected: return
        if len(selected) == len(entries):
            self.download_requested.emit(cfg)
        else:
            for idx in selected:
                if idx >= len(entries): continue
                entry = entries[idx]
                url   = entry.get("url") or f"https://youtube.com/watch?v={entry.get('id','')}"
                sub_dl = DLItem(
                    id=str(uuid.uuid4()), url=url,
                    title=entry.get("title","Unknown"),
                    config=cfg.copy(), save_path=settings.get("download_path"),
                )
                download_manager.enqueue(sub_dl)
            link_queue.remove(self._item.video_id)
            self.collapse_requested.emit()


class _DownloadsContent(_FloatContent):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()
        download_manager.updated.connect(self.refresh)

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        hdr = QHBoxLayout()
        hdr.addWidget(make_label("⬇ DOWNLOADS IN PROGRESS", bold=True, size=11, color=T("accent")))
        hdr.addStretch()
        close_btn = make_btn("✕", "btn_icon", callback=lambda: self.parent()._switch_to_mini())
        close_btn.setFixedSize(24, 24)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setSpacing(6)
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll)

        self.refresh()

    def refresh(self):
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        active = download_manager.get_active()
        if not active:
            lbl = make_label("No active downloads", color=T("text2"))
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.content_layout.addWidget(lbl)
            return
        for dl in active:
            card = self._make_card(dl)
            self.content_layout.addWidget(card)

    def _make_card(self, dl: DLItem) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        title_lbl = make_label(dl.title[:40] + ("…" if len(dl.title) > 40 else ""), bold=True)
        layout.addWidget(title_lbl)

        if dl.status == "downloading":
            pb = QProgressBar()
            pb.setValue(int(dl.progress))
            pb.setFixedHeight(4)
            layout.addWidget(pb)
            info = QHBoxLayout()
            info.addWidget(make_label(f"{dl.progress:.1f}%", color=T("text1")))
            if dl.speed:
                info.addWidget(make_label(dl.speed, color=T("info")))
            if dl.eta:
                info.addWidget(make_label(f"ETA {dl.eta}", color=T("text2")))
            info.addStretch()
            pause_btn = make_btn("⏸", "btn_icon", callback=lambda: download_manager.pause(dl.id))
            pause_btn.setFixedSize(22, 22)
            info.addWidget(pause_btn)
            cancel_btn = make_btn("✕", "btn_icon", callback=lambda: download_manager.cancel(dl.id))
            cancel_btn.setFixedSize(22, 22)
            info.addWidget(cancel_btn)
            layout.addLayout(info)
        elif dl.status == "processing":
            layout.addWidget(make_label("⟳ Post-processing...", color=T("warning")))
            cancel_btn = make_btn("Cancel", "btn_secondary", callback=lambda: download_manager.cancel(dl.id))
            cancel_btn.setFixedHeight(28)
            layout.addWidget(cancel_btn)
        else:
            layout.addWidget(make_label(dl.status.replace("_", " ").upper(), color=T("text2")))
        return card


class FloatWindow(QWidget):
    _show_video_signal = Signal(object)

    def __init__(self, parent=None):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self._main_ref       = parent
        self._drag_pos       = QPoint()
        self._last_clip      = ""
        self._current_link: Optional[LinkItem] = None
        self._content_widget: Optional[QWidget] = None
        self._mode = "mini"
        self._pending_next = False

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(4, 4, 4, 4)
        self._root_layout.setSpacing(0)

        self._show_video_signal.connect(self._do_show_video,
                                        Qt.ConnectionType.QueuedConnection)

        # Détection presse-papiers par signal (plus de polling)
        QApplication.clipboard().dataChanged.connect(self._on_clipboard_changed)

        link_queue.updated.connect(self._on_queue_update,
                                   Qt.ConnectionType.QueuedConnection)
        download_manager.updated.connect(self._on_dl_update,
                                         Qt.ConnectionType.QueuedConnection)

        self._switch_to_mini()

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.sizeHint().width() - 20, screen.top() + 60)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasText() or event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        text = ""
        if event.mimeData().hasUrls():
            text = "\n".join(u.toString() for u in event.mimeData().urls())
        elif event.mimeData().hasText():
            text = event.mimeData().text()
        for line in text.splitlines():
            line = line.strip()
            if validate_url(line):
                link_queue.add(line)
        event.acceptProposedAction()

    def _on_dl_update(self):
        if self._mode == "downloads" and isinstance(self._content_widget, _DownloadsContent):
            self._content_widget.refresh()
            self.adjustSize()
            self.setFixedSize(self.sizeHint())
        elif self._mode == "mini" and isinstance(self._content_widget, _MiniContent):
            self._update_mini_status()

    def _update_mini_status(self):
        active = download_manager.stats()["active"]
        if active > 0:
            self._content_widget._set_status(f"⬇️ {active} téléchargement(s) en cours", T("info"))
        else:
            self._content_widget._set_status("", T("text2"))

    def _replace_content(self, new_widget: QWidget):
        if self._content_widget is not None:
            self._root_layout.removeWidget(self._content_widget)
            self._content_widget.hide()
            self._content_widget.deleteLater()
            self._content_widget = None
        self._content_widget = new_widget
        self._root_layout.addWidget(new_widget)
        new_widget.show()
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
        self.adjustSize()
        self.setFixedSize(self.sizeHint())

    def _switch_to_mini(self):
        self._mode = "mini"
        self._current_link = None
        panel = _MiniContent()
        panel.url_submitted.connect(self._on_url_submitted)
        self._replace_content(panel)
        self._show_next_available()

    def _switch_to_downloads(self):
        self._mode = "downloads"
        panel = _DownloadsContent(self)
        self._replace_content(panel)

    def _do_show_video(self, item: LinkItem):
        if self._current_link is not None or self._mode != "mini":
            return
        self._current_link = item
        panel = _VideoContent(item)
        panel.download_requested.connect(self._on_download_requested)
        panel.collapse_requested.connect(self._collapse)
        self._replace_content(panel)
        if not self.isVisible():
            self.show()

    def _on_url_submitted(self, url: str):
        link_queue.add(url)

    def _on_queue_update(self):
        if self._mode == "mini" and self._current_link is None and not self._pending_next:
            self._show_next_available()

    def _show_next_available(self):
        if self._pending_next:
            return
        self._pending_next = True
        available = link_queue.get_available()
        if available and self._current_link is None and self._mode == "mini":
            QTimer.singleShot(50, lambda: self._show_video_signal.emit(available[0]))
        self._pending_next = False

    def _on_download_requested(self, config: dict):
        item = self._current_link
        if not item:
            return
        frozen_config = build_config(
            config["type"], quality=config.get("quality"), fmt=config.get("format"),
            audio_lang=config.get("audio_lang", ""),
            clip_start=config.get("clip_start", ""),
            clip_end=config.get("clip_end", ""),
        )
        dl = DLItem(
            id=str(uuid.uuid4()), url=item.url, title=item.title,
            config=frozen_config, save_path=settings.get("download_path"),
            is_playlist=item.is_playlist,
        )
        download_manager.enqueue(dl)
        link_queue.remove(item.video_id)
        self._current_link = None
        QTimer.singleShot(100, self._on_queue_update)
        self._update_mini_status()

    def _collapse(self):
        self._current_link = None
        self._switch_to_mini()

    def _on_clipboard_changed(self):
        if not settings.get("auto_paste"):
            return
        try:
            clip = QApplication.clipboard().text()
        except Exception:
            return
        if not clip or clip == self._last_clip:
            return
        self._last_clip = clip
        url = clip.strip()
        if validate_url(url):
            vid = link_queue.add(url)
            if vid and not self.isVisible():
                self.show()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and not self._drag_pos.isNull():
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN WINDOW
# ═══════════════════════════════════════════════════════════════════════════════

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        global CURRENT_THEME
        CURRENT_THEME = settings.get("theme", "midnight")
        self.setWindowTitle("YouTube Downloader Pro")
        self.setMinimumSize(880, 600)
        self.resize(1080, 700)
        self.setAcceptDrops(True)
        self._apply_theme(CURRENT_THEME)
        self._build()

        self._float_win = FloatWindow(self)
        self._float_win.show()

        self._setup_tray()
        self._setup_shortcuts()

        link_queue.start_watchdog()
        download_manager.start_watchdog()
        download_manager.load_persisted_queue()
        download_manager.download_completed.connect(self._on_download_completed)

        link_queue.updated.connect(self._update_sidebar_status)
        download_manager.updated.connect(self._update_sidebar_status)
        self._update_sidebar_status()

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasText() or event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        text = ""
        if event.mimeData().hasUrls():
            text = "\n".join(u.toString() for u in event.mimeData().urls())
        elif event.mimeData().hasText():
            text = event.mimeData().text()
        added = 0
        for line in text.splitlines():
            line = line.strip()
            if validate_url(line) and link_queue.add(line):
                added += 1
        if added:
            self._navigate("pending")
        event.acceptProposedAction()

    def _on_download_completed(self, title: str, path: str):
        if settings.get("notify_on_complete") and hasattr(self, "_tray"):
            self._tray.showMessage("Download Complete", title[:80],
                                   QSystemTrayIcon.MessageIcon.Information, 4000)
        if settings.get("open_folder_after") and path:
            folder = Path(path).parent if Path(path).is_file() else Path(path)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _apply_theme(self, theme_key: str):
        global CURRENT_THEME
        CURRENT_THEME = theme_key
        QApplication.instance().setStyleSheet(build_stylesheet(theme_key))

    def _build(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer_v = QVBoxLayout(central)
        outer_v.setContentsMargins(0, 0, 0, 0)
        outer_v.setSpacing(0)

        self._banner_container = QVBoxLayout()
        self._banner_container.setContentsMargins(0, 0, 0, 0)
        self._banner_container.setSpacing(0)
        outer_v.addLayout(self._banner_container)
        self._build_dependency_banners()

        root = QHBoxLayout()
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        outer_v.addLayout(root)

        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(12, 24, 12, 16)
        sb_layout.setSpacing(4)

        logo_frame = QFrame()
        ll = QVBoxLayout(logo_frame)
        ll.setContentsMargins(8, 0, 0, 0)
        ll.setSpacing(2)
        ll.addWidget(make_label("📺 YouTube", "logo_title"))
        ll.addWidget(make_label("DOWNLOADER PRO", "logo_sub"))
        sb_layout.addWidget(logo_frame)
        sb_layout.addSpacing(20)

        nav_items = [
            ("start",    "➕", "Start Download",   "Ctrl+1"),
            ("pending",  "⏳", "Pending Links",     "Ctrl+2"),
            ("queue",    "⬇️", "Download Queue",    "Ctrl+3"),
            ("history",  "📜", "History",           "Ctrl+4"),
            ("settings", "⚙️", "Settings",          "Ctrl+5"),
        ]

        self._nav_btns = {}
        self._stack = QStackedWidget()

        settings_page = SettingsPage(on_theme_change=self._on_theme_change)
        self._pages = {
            "start":    StartPage(),
            "pending":  PendingPage(),
            "queue":    QueuePage(),
            "history":  HistoryPage(),
            "settings": settings_page,
        }
        for page in self._pages.values():
            self._stack.addWidget(page)

        for pid, icon, label, shortcut in nav_items:
            btn = QPushButton(f"  {icon}  {label}")
            btn.setObjectName("nav_btn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(42)
            btn.setToolTip(f"Navigate ({shortcut})")
            btn.clicked.connect(lambda _, p=pid: self._navigate(p))
            sb_layout.addWidget(btn)
            self._nav_btns[pid] = btn

        sb_layout.addStretch()
        sb_layout.addWidget(sep())

        self.link_status = make_label("Links: –", color=T("text3"))
        self.link_status.setWordWrap(True)
        self.dl_status = make_label("Downloads: Ready", color=T("text3"))
        self.dl_status.setWordWrap(True)
        sb_layout.addWidget(self.link_status)
        sb_layout.addSpacing(4)
        sb_layout.addWidget(self.dl_status)
        sb_layout.addSpacing(10)

        float_btn = make_btn("🪟  Float Window", "btn_secondary", callback=self._toggle_float)
        float_btn.setFixedHeight(36)
        sb_layout.addWidget(float_btn)

        help_btn = make_btn("❓  Keyboard Shortcuts", "btn_secondary",
                            callback=self._show_shortcuts)
        help_btn.setFixedHeight(36)
        sb_layout.addWidget(help_btn)

        sb_layout.addSpacing(6)
        exit_btn = make_btn("🚪  Exit", "btn_danger", callback=self._on_exit)
        exit_btn.setFixedHeight(36)
        sb_layout.addWidget(exit_btn)

        root.addWidget(sidebar)
        root.addWidget(self._stack)
        self._navigate("start")

    def _build_dependency_banners(self):
        if not check_ffmpeg():
            self._banner_container.addWidget(self._make_banner(
                "⚠ FFmpeg not found — merging, MP3 conversion and thumbnail embedding will fail. "
                "Install it and add it to your PATH.", T("error")))
        if not check_deno():
            self._banner_container.addWidget(self._make_banner(
                f"⚠ Deno runtime not found — some YouTube downloads may fail. "
                f"Install with: {install_hint_deno()}", T("warning")))

    def _make_banner(self, text: str, color: str) -> QWidget:
        banner = QLabel(text)
        banner.setWordWrap(True)
        banner.setStyleSheet(
            f"background:{color}22; color:{color}; padding:8px 14px; "
            f"border-bottom: 1px solid {color}55; font-weight:600;"
        )
        return banner

    def _setup_shortcuts(self):
        page_ids = ["start", "pending", "queue", "history", "settings"]
        for i, pid in enumerate(page_ids, 1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self).activated.connect(
                lambda p=pid: self._navigate(p))

        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(self._focus_url_bar)
        QShortcut(QKeySequence("F5"), self).activated.connect(self._refresh_current_page)
        QShortcut(QKeySequence("Ctrl+D"), self).activated.connect(self._dl_all_available)
        QShortcut(QKeySequence("Ctrl+R"), self).activated.connect(self._retry_all)
        QShortcut(QKeySequence("Ctrl+Shift+C"), self).activated.connect(self._confirm_cancel_all)
        QShortcut(QKeySequence("?"), self).activated.connect(self._show_shortcuts)

    def _focus_url_bar(self):
        self._navigate("start")
        self._pages["start"].focus_url()

    def _refresh_current_page(self):
        page = self._stack.currentWidget()
        if hasattr(page, "refresh"):
            page.refresh()

    def _dl_all_available(self):
        self._navigate("pending")
        self._pages["pending"]._download_all()

    def _retry_all(self):
        link_queue.retry_all_failed()
        download_manager.retry_failed()

    def _confirm_cancel_all(self):
        st = download_manager.stats()
        if st["active"] == 0 and st["pending"] == 0:
            return
        if QMessageBox.question(
                self, "Cancel All Downloads",
                f"Cancel {st['active']} active and {st['pending']} pending downloads?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            download_manager.cancel_all()

    def _show_shortcuts(self):
        overlay = ShortcutOverlay(self)
        overlay.exec()

    def _navigate(self, page_id: str):
        page = self._pages[page_id]
        self._stack.setCurrentWidget(page)
        if page_id == "history":
            page.refresh()
        elif page_id == "pending":
            page.refresh()
        elif page_id == "queue":
            page.refresh()
        for pid, btn in self._nav_btns.items():
            btn.setObjectName("nav_btn_active" if pid == page_id else "nav_btn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _on_theme_change(self, theme_key: str):
        self._apply_theme(theme_key)

    def _update_sidebar_status(self):
        try:
            lc = link_queue.counts()
            if lc["pending"] > 0:
                self.link_status.setText(f"Links: {lc['pending']} fetching, {lc['available']} ready")
                self.link_status.setStyleSheet(f"color: {T('warning')};")
            elif lc["available"] > 0:
                self.link_status.setText(f"Links: {lc['available']} ready")
                self.link_status.setStyleSheet(f"color: {T('success')};")
            else:
                self.link_status.setText("Links: None")
                self.link_status.setStyleSheet(f"color: {T('text3')};")

            av = lc["available"]
            nav_text = f"  ⏳  Pending Links" + (f" ({av})" if av else "")
            self._nav_btns["pending"].setText(nav_text)

            ds = download_manager.stats()
            if ds["active"] > 0:
                self.dl_status.setText(f"Downloads: {ds['active']} active")
                self.dl_status.setStyleSheet(f"color: {T('accent')};")
                nav_text = f"  ⬇️  Download Queue ({ds['active']})"
            elif ds["pending"] > 0:
                self.dl_status.setText(f"Downloads: {ds['pending']} queued")
                self.dl_status.setStyleSheet(f"color: {T('warning')};")
                nav_text = f"  ⬇️  Download Queue ({ds['pending']})"
            else:
                self.dl_status.setText("Downloads: Ready")
                self.dl_status.setStyleSheet(f"color: {T('success')};")
                nav_text = "  ⬇️  Download Queue"
            self._nav_btns["queue"].setText(nav_text)
        except Exception:
            pass

    def _toggle_float(self):
        if self._float_win.isVisible():
            self._float_win.hide()
        else:
            self._float_win.show()

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self._tray = QSystemTrayIcon(self)
        pix = QPixmap(32, 32); pix.fill(Qt.GlobalColor.transparent)
        p   = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QBrush(QColor(T("accent")))); p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(2, 2, 28, 28)
        p.setPen(QPen(QColor("white"), 2))
        p.drawText(QRect(0, 0, 32, 32), Qt.AlignmentFlag.AlignCenter, "▶")
        p.end()
        self._tray.setIcon(QIcon(pix))
        menu = QMenu()
        menu.addAction("Show", self.show)
        menu.addAction("Float Window", self._toggle_float)
        menu.addAction("Shortcuts", self._show_shortcuts)
        menu.addSeparator()
        menu.addAction("Exit", self._on_exit)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(
            lambda r: self.show() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self._tray.show()

    def _on_exit(self):
        st = download_manager.stats()
        if st["active"] > 0:
            ans = QMessageBox.question(
                self, "Exit",
                f"{st['active']} download(s) in progress. Exit anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                return
        download_manager.cancel_all()
        if hasattr(self, "_float_win"):
            self._float_win.close()
            self._float_win.deleteLater()
        if hasattr(self, "_tray"):
            self._tray.hide()
        QApplication.quit()

    def closeEvent(self, e):
        e.ignore()
        self.hide()
        if hasattr(self, "_tray"):
            self._tray.showMessage(
                "YouTube Downloader Pro",
                "Running in the background — float window stays active.",
                QSystemTrayIcon.MessageIcon.Information, 3000)


# ═══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("YouTube Downloader Pro")
    app.setOrganizationName("YTDLPro")

    # Un seul exemplaire de l'application
    lock = QLockFile(str(get_app_data_dir() / "instance.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.warning(None, "Already Running",
                            "YouTube Downloader Pro is already running.\n"
                            "Check your system tray.")
        sys.exit(0)

    win = MainWindow()
    win.show()
    exit_code = app.exec()
    lock.unlock()
    sys.exit(exit_code)

if __name__ == "__main__":
    main()
