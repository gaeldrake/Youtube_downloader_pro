#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Application entry point.

CLI arguments are handled before importing PySide6 so metadata/history commands
also work on machines where the graphical dependencies are not installed.
"""

import subprocess
import sys
import os, ctypes

def _ensure_pyside6():
    try:
        __import__("PySide6")
    except ImportError:
        print("Installing PySide6…")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-U", "PySide6"])
        except Exception as exc:
            print(f"FATAL: could not install PySide6: {exc}")
            raise SystemExit(1) from exc


def _ensure_ytdlp():
    try:
        __import__("yt_dlp")
        return
    except ImportError:
        pass

    from PySide6.QtWidgets import QApplication, QProgressDialog, QMessageBox

    app = QApplication.instance() or QApplication(sys.argv)
    dlg = QProgressDialog("Installing yt-dlp (first-time setup)…", None, 0, 0)
    dlg.setWindowTitle("Setup")
    dlg.setCancelButton(None)
    dlg.setMinimumDuration(0)
    dlg.show()
    app.processEvents()
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"])
    except Exception as exc:
        dlg.close()
        QMessageBox.critical(
            None,
            "Missing Dependency",
            "Failed to install yt-dlp.\n\nPlease install manually:\n"
            f"pip install yt-dlp[default]\n\nError: {exc}",
        )
        raise SystemExit(1) from exc
    dlg.close()


def _run_gui() -> int:
    _ensure_pyside6()

    from PySide6.QtCore import QLockFile, Qt
    from PySide6.QtWidgets import QApplication, QMessageBox

    # Qt 6 enables high-DPI scaling by default on Windows.  Keep PassThrough
    # so 125% and 150% scaling are not forced to integer-only scaling.
    rounding_policy = getattr(Qt, "HighDpiScaleFactorRoundingPolicy", None)
    if rounding_policy is not None:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            rounding_policy.PassThrough
        )

    from src.app_utils import _excepthook, get_app_data_dir, setup_logging
    from src.theme import D, load_inter_font, load_stylesheet

    app = QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtGui import QIcon
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CodeurX.YouTubeDownloader")
    app.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")))
    font_family = load_inter_font()
    font = app.font()
    font.setFamily(font_family)
    font.setPixelSize(D("font_size_body"))
    app.setFont(font)
    app.setStyleSheet(load_stylesheet(font_family))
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
            return 0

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
        return 0

    win = MainWindow()
    if os.environ.get("APP_MINIMIZED") == "1":
        win.showMinimized()
    else:
        win.show()
    try:
        return app.exec()
    finally:
        lock.unlock()


def main() -> int:
    args = sys.argv[1:]
    # With no arguments the desktop application remains the default.  Any
    # explicit argument other than the two GUI switches is a CLI request.
    if args and "--gui" not in args and "--health-check" not in args:
        from src.cli import main as cli_main
        return cli_main(args)
    return _run_gui()


if __name__ == "__main__":
    sys.exit(main())
