"""Qt health-check dialog ported from the reference application's startup checker.

The checks run in a worker thread.  All widget updates are performed by the
GUI thread while the worker only puts plain results on a queue.
"""

import importlib
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from queue import Empty, Queue

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QPushButton, QWidget,
)

from .app_utils import check_ffmpeg
from .settings_history import settings
from .theme import D
from .themes import T
from .components import make_btn, make_icon, make_label, sep, make_hbox, make_vbox, set_color, set_icon




class HealthCheckDialog(QDialog):
    """Check Internet, yt-dlp, FFmpeg and download-folder writability."""

    def __init__(self, parent=None, launch_callback=None, auto_launch=True):
        super().__init__(
            parent,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.launch_callback = launch_callback
        self.auto_launch = auto_launch
        self.launch_requested = False
        self._drag_pos = QPoint()
        self._dragging = False
        self._results = Queue()
        self._last_results = {}
        self._rows = {}
        self._action_buttons = []
        self._generation = 0
        self._worker = None
        self._install_worker = None
        self.setWindowTitle("YouTube Downloader Pro - Health Check")
        self.setObjectName("modal_dialog")
        self.setMinimumSize(D("health_dialog_min_width"), D("health_dialog_min_height"))
        self.resize(D("health_dialog_width"), D("health_dialog_height"))
        self._build()
        self._center()
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._drain_results)
        self._poll_timer.start(D("health_poll_interval"))
        self._start_timer = QTimer(self)
        self._start_timer.setSingleShot(True)
        self._start_timer.timeout.connect(self.start_checks)
        self._start_timer.start(D("health_start_delay"))
        self._auto_launch_timer = QTimer(self)
        self._auto_launch_timer.setSingleShot(True)
        self._auto_launch_timer.timeout.connect(self._launch)

    def _center(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        try:
            geometry = screen.availableGeometry()
            center = geometry.center()
            center_x, center_y = center.x(), center.y()
            width, height = self.width(), self.height()
            values = (center_x, center_y, width, height)
            if not all(isinstance(value, (int, float)) for value in values):
                return
            self.move(
                int(center_x - width // 2),
                int(center_y - height // 2),
            )
        except (AttributeError, TypeError, ValueError):
            # Headless Qt doubles may not implement geometry arithmetic.
            return

    def eventFilter(self, watched, event):
        if not watched.property("_health_drag_handle"):
            return False
        if (event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton):
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragging = True
            return True
        if event.type() == QEvent.Type.MouseMove and self._dragging:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            return True
        if event.type() == QEvent.Type.MouseButtonRelease:
            self._dragging = False
        return False

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragging = True
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and self._dragging:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._dragging = False
        event.accept()

    def _build(self):
        outer = make_vbox(self)
        outer.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin"))
        outer.setSpacing(D("space_8"))

        header = QFrame()
        header.setObjectName("quick_header")
        header_layout = make_hbox(header)
        header_layout.addWidget(make_label("YT DOWNLOADER PRO", bold=True, color=T("accent")))
        header_layout.addWidget(make_label(" - HEALTH CHECK", bold=True, color=T("text0")))
        header_layout.addStretch()
        close_btn = make_btn(
            "", "btn_icon", icon="x", callback=lambda _checked=False: self.reject())
        close_btn.setFixedSize(D("icon_button_size"), D("icon_button_size"))
        header_layout.addWidget(close_btn)
        children = header.findChildren(QWidget)
        if not isinstance(children, (list, tuple)):
            children = []
        for widget in [header, *children]:
            if isinstance(widget, QPushButton):
                continue
            widget.setProperty("_health_drag_handle", True)
            widget.installEventFilter(self)
        outer.addWidget(header)
        outer.addWidget(sep())

        rows = QWidget()
        rows_layout = make_vbox(rows)
        rows_layout.setContentsMargins(0, 0, 0, 0)
        rows_layout.setSpacing(D("space_8"))
        for key, text in (
            ("internet", "Internet Connection"),
            ("ytdlp", "yt-dlp Core Library"),
            ("ffmpeg", "FFmpeg Media Encoder"),
            ("folder", "Download Folder Permissions"),
        ):
            row = make_hbox()
            indicator = make_icon(
                "clock", D("icon_medium"), color=T("text3"), color_key="text3",
            )
            label = make_label(f"{text}: Pending...", color=T("text1"))
            row.addWidget(indicator)
            row.addWidget(label)
            rows_layout.addLayout(row)
            self._rows[key] = (indicator, label)
        outer.addWidget(rows)

        card = QFrame()
        card.setObjectName("card")
        card_layout = make_vbox(card)
        card_layout.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        self.card_label = make_label("Initializing checks...", color=T("text1"))
        self.card_label.setWordWrap(True)
        self.card_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.card_label)
        outer.addWidget(card, 1)

        actions = make_hbox()
        actions.addWidget(make_btn(
            "Exit", "btn_secondary", callback=lambda _checked=False: self.reject()))
        actions.addStretch()
        self.action_layout = make_hbox()
        actions.addLayout(self.action_layout)
        outer.addLayout(actions)

    def _set_status(self, key, status, text):
        if key not in self._rows:
            return
        indicator, label = self._rows[key]
        colors = {
            "checking": T("warning"), "pass": T("success"),
            "warn": T("warning"), "fail": T("error"), "pending": T("text3"),
        }
        icons = {
            "checking": "loader-circle", "pass": "circle-check", "warn": "triangle-alert",
            "fail": "circle-x", "pending": "clock",
        }
        color_keys = {
            "checking": "warning", "pass": "success", "warn": "warning",
            "fail": "error", "pending": "text3",
        }
        set_icon(
            indicator,
            icons.get(status, "clock"),
            D("icon_medium"),
            colors.get(status, T("text3")),
            color_keys.get(status, "text3"),
        )
        indicator.setProperty("status", status)
        label.setText(text)
        set_color(label, T('text0') if status == 'pass' else T('text1'))

    def _put(self, key, status, text):
        self._results.put((key, status, text))

    def start_checks(self):
        if self._worker is not None and self._worker.is_alive():
            return
        self._generation += 1
        generation = self._generation
        if hasattr(self, "_auto_launch_timer"):
            self._auto_launch_timer.stop()
        self._last_results = {}
        while True:
            try:
                self._results.get_nowait()
            except Empty:
                break
        for key in self._rows:
            self._set_status(key, "pending", "Waiting...")
        self.card_label.setText("Running checks...")
        set_color(self.card_label, T('text1'))
        self._clear_actions()
        self._worker = threading.Thread(
            target=self._run_checks, args=(generation,), daemon=True,
            name="yt-health-check",
        )
        self._worker.start()

    def _run_checks(self, generation):
        def emit(key, status, text):
            if generation == self._generation:
                self._put(key, status, text)

        emit("internet", "checking", "Connecting to YouTube...")
        try:
            with socket.create_connection(("www.youtube.com", 443), timeout=4):
                pass
            emit("internet", "pass", "YouTube: Connected")
        except Exception:
            emit("internet", "fail", "YouTube: Unreachable (Offline)")

        emit("ytdlp", "checking", "Verifying yt-dlp core...")
        try:
            module = importlib.import_module("yt_dlp")
            version = getattr(getattr(module, "version", None), "__version__", "Installed")
            emit("ytdlp", "pass", f"yt-dlp: Ready ({version})")
        except Exception as exc:
            emit("ytdlp", "fail", f"yt-dlp: Missing ({str(exc)[:50]})")

        emit("ffmpeg", "checking", "Locating FFmpeg...")
        if check_ffmpeg():
            emit("ffmpeg", "pass", "FFmpeg: Available")
        else:
            emit("ffmpeg", "warn", "FFmpeg: Missing (merging/MP3 disabled)")

        emit("folder", "checking", "Verifying download path...")
        try:
            path = Path(settings.get("download_path"))
            path.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=str(path), prefix=".health-check-", delete=True):
                pass
            emit("folder", "pass", f"Downloads: Writable ({path.name})")
        except Exception:
            emit("folder", "fail", "Downloads: Path not writable")
        emit("done", "pass", "Checks complete")

    def _drain_results(self):
        finished = False
        while True:
            try:
                key, status, text = self._results.get_nowait()
            except Empty:
                break
            if key == "done":
                finished = True
            elif key == "install_result":
                self._on_install_result(status, text)
            else:
                self._last_results[key] = status
                self._set_status(key, status, text)
        if finished:
            self._evaluate_results()

    def _clear_actions(self):
        for button in self._action_buttons:
            button.deleteLater()
        self._action_buttons.clear()
        while isinstance(self.action_layout.count(), int) and self.action_layout.count() > 0:
            self.action_layout.takeAt(0)

    def _add_action(self, text, callback, primary=False):
        button = make_btn(
            text, "btn_primary" if primary else "btn_secondary",
            callback=lambda _checked=False, cb=callback: cb(),
        )
        button.setMinimumHeight(D("control_height"))
        self.action_layout.addWidget(button)
        self._action_buttons.append(button)
        return button

    def _evaluate_results(self):
        results = self._last_results
        if any(key not in results for key in self._rows):
            return
        self._clear_actions()
        if hasattr(self, "_auto_launch_timer"):
            self._auto_launch_timer.stop()
        if results.get("ytdlp", "pass") == "fail":
            self.card_label.setText(
                "CRITICAL ERROR: yt-dlp is missing and could not be verified.\n\n"
                "Install it with: python -m pip install -U yt-dlp[default]"
            )
            set_color(self.card_label, T('error'))
            self._add_action("Retry Checks", self.start_checks)
            self._add_action(
                "Install yt-dlp", lambda: self._install_package("yt-dlp[default]"), True)
            return
        if results.get("folder", "pass") == "fail":
            self.card_label.setText(
                "CRITICAL ERROR: The download directory is not writable:\n"
                f"{settings.get('download_path')}\n\nChange the path in Settings."
            )
            set_color(self.card_label, T('error'))
            self._add_action("Retry Checks", self.start_checks)
            return
        if results.get("internet", "pass") == "fail":
            self.card_label.setText(
                "WARNING: YouTube is unreachable. Check your internet connection.\n"
                "Downloads will fail while offline."
            )
            set_color(self.card_label, T('warning'))
            self._add_action("Launch Anyway", self._launch, True)
            self._add_action("Retry Checks", self.start_checks)
            return
        if results.get("ffmpeg", "pass") == "warn":
            self.card_label.setText(
                "FFmpeg is missing! High-quality downloads and audio conversion "
                "may fail.\n\nInstall FFmpeg or continue without it."
            )
            set_color(self.card_label, T('warning'))
            if sys.platform == "win32":
                self._add_action("Install FFmpeg", self._install_ffmpeg, True)
            self._add_action("Ignore & Launch", self._launch)
            return
        self.card_label.setText("The app can run smoothly! Launching application...")
        set_color(self.card_label, T('success'))
        self._add_action("Launch App", self._launch, True)
        if self.auto_launch:
            self._auto_launch_timer.start(D("auto_launch_delay"))
        else:
            self._auto_launch_timer.stop()

    def _stop_timers(self):
        for timer in (
            getattr(self, "_poll_timer", None),
            getattr(self, "_start_timer", None),
            getattr(self, "_auto_launch_timer", None),
        ):
            if timer is not None:
                timer.stop()

    def accept(self):
        self._generation += 1
        self._stop_timers()
        super().accept()

    def reject(self):
        self._generation += 1
        self._stop_timers()
        super().reject()

    def closeEvent(self, event):
        self._generation += 1
        self._stop_timers()
        super().closeEvent(event)

    def done(self, result):
        self._generation += 1
        self._stop_timers()
        super().done(result)

    def _launch(self):
        # A queued timer must not launch after the dialog has been closed.
        if not self.isVisible():
            return
        self.launch_requested = True
        if self.launch_callback is not None:
            self.launch_callback()
        self.accept()

    def run(self):
        return self.exec()

    def _install_package(self, package):
        self.card_label.setText(f"Installing {package}...")
        set_color(self.card_label, T('warning'))
        self._clear_actions()

        def install():
            try:
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "-U", package],
                    check=True, timeout=300,
                )
                self._put("install_result", "pass", f"{package} installed")
            except Exception as exc:
                self._put("install_result", "fail", f"{package}: {str(exc)[:100]}")

        self._install_worker = threading.Thread(target=install, daemon=True)
        self._install_worker.start()

    def _install_ffmpeg(self):
        if sys.platform != "win32":
            self.card_label.setText("Install FFmpeg and add it to PATH, then retry.")
            return
        self.card_label.setText("Installing FFmpeg with winget...")
        set_color(self.card_label, T('warning'))
        self._clear_actions()

        def install():
            try:
                subprocess.run(
                    ["winget", "install", "--id", "Gyan.FFmpeg", "--silent",
                     "--accept-source-agreements", "--accept-package-agreements"],
                    check=True, timeout=300,
                )
                self._put("install_result", "pass" if check_ffmpeg() else "fail",
                          "FFmpeg installation finished")
            except Exception as exc:
                self._put("install_result", "fail", str(exc)[:100])

        self._install_worker = threading.Thread(target=install, daemon=True)
        self._install_worker.start()

    def _on_install_result(self, status, text):
        self.card_label.setText(text)
        set_color(self.card_label, T('success') if status == 'pass' else T('error'))
        if status == "pass":
            # Re-run the checks so all rows and the final action reflect the
            # newly installed dependency.
            self.start_checks()
        else:
            self._add_action("Retry Checks", self.start_checks)
            self._add_action("Ignore & Launch", self._launch)


# Name used by the reference implementation.
StartupChecker = HealthCheckDialog
