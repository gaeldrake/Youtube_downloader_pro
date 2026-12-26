import json
import logging
import os
import shutil as _shutil
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QMessageBox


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
