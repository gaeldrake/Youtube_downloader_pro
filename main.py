#!/usr/bin/env python
# -*- coding: utf-8 -*-
import subprocess
import sys


def _ensure_pyside6():
    try:
        import PySide6  # noqa: F401
    except ImportError:
        print("Installing PySide6…")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-U", "PySide6"])
        except Exception as e:
            print(f"FATAL: could not install PySide6: {e}")
            sys.exit(1)


_ensure_pyside6()

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from src.app_utils import _excepthook, get_app_data_dir, setup_logging


def _ensure_ytdlp():
    try:
        import yt_dlp  # noqa: F401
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
        QMessageBox.critical(
            None,
            "Missing Dependency",
            "Failed to install yt-dlp.\n\nPlease install manually:\n"
            f"pip install yt-dlp[default]\n\nError: {e}",
        )
        sys.exit(1)
    dlg.close()


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("YouTube Downloader Pro")
    app.setOrganizationName("YTDLPro")
    setup_logging()
    sys.excepthook = _excepthook

    if "--health-check" in sys.argv:
        # Optional standalone startup checker.  A successful launch continues
        # through the normal dependency, single-instance and MainWindow setup.
        from src.startup_check import HealthCheckDialog
        checker = HealthCheckDialog(auto_launch=True)
        checker.exec()
        if not checker.launch_requested:
            return

    _ensure_ytdlp()

    # Import the UI only after Qt and the application metadata are initialized.
    from src.float_window import MainWindow

    # Prevent multiple instances from sharing the same queue and tray icon.
    lock = QLockFile(str(get_app_data_dir() / "instance.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.warning(
            None,
            "Already Running",
            "YouTube Downloader Pro is already running.\nCheck your system tray.",
        )
        sys.exit(0)

    win = MainWindow()
    win.show()
    exit_code = app.exec()
    lock.unlock()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
