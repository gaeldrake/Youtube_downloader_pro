import sys, subprocess, os, re, json, threading, time, uuid
from pathlib import Path
from datetime import datetime
from collections import deque
from queue import Queue as _Queue
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Callable
from enum import Enum

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QComboBox, QCheckBox, QScrollArea,
    QFrame, QProgressBar, QFileDialog, QMessageBox, QSystemTrayIcon,
    QMenu, QStackedWidget, QTextEdit, QSplitter, QRadioButton,
    QButtonGroup, QGroupBox, QListWidget, QListWidgetItem, QDialog,
    QDialogButtonBox, QToolTip, QSizePolicy, QSpacerItem, QTabWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)
from PySide6.QtCore import (
    Qt, QThread, Signal, QObject, QTimer, QSize, QPoint,
    QPropertyAnimation, QEasingCurve, QRect, QMimeData,
)
from PySide6.QtGui import (
    QIcon, QPixmap, QColor, QPainter, QPen, QBrush,
    QLinearGradient, QPainterPath, QCursor, QClipboard, QAction,
    QFontDatabase, QPalette, QShortcut, QKeySequence,
)

# Import local modules
from .themes import T, build_stylesheet, CURRENT_THEME
from .utils import (
    get_download_dir, validate_url, is_playlist_url, extract_video_id,
    fmt_dur, fmt_views, fmt_bytes, fmt_elapsed, _friendly_error,
    VIDEO_QUALITIES, AUDIO_QUALITIES, VIDEO_FORMATS, AUDIO_FORMATS
)
from .settings_history import settings, history
from .link_queue import link_queue, LinkItem, LinkStatus
from .download_manager import download_manager, DLItem
from .ui_helpers import make_label, make_btn, sep, pill, scroll_area, empty_state
from .dialogs.playlist_dialog import PlaylistDialog
from .dialogs.shortcut_overlay import ShortcutOverlay
from .pages import StartPage, PendingPage, QueuePage, HistoryPage, SettingsPage

# ----------------------------------------------------------------------
# FLOATING WINDOW CLASSES
# ----------------------------------------------------------------------

class _FloatContent(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("float_win")

class _MiniContent(_FloatContent):
    url_submitted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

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
        self._status.setText(msg)
        self._status.setStyleSheet(f"color: {color};")
        QTimer.singleShot(2500, lambda: self._status.setText(""))

    def set_url(self, url: str):
        self._url_edit.setText(url)


class _VideoContent(_FloatContent):
    download_requested = Signal(dict)
    collapse_requested = Signal()

    def __init__(self, item: LinkItem, parent=None):
        super().__init__(parent)
        self._item = item
        self._q_combo = None
        self._fmt_combo = None
        self._type_bg = None
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        hdr = QHBoxLayout()
        status_color = T("playlist") if self._item.is_playlist else T("success")
        status_text = "📋 PLAYLIST" if self._item.is_playlist else "▶ VIDEO READY"
        hdr.addWidget(make_label(status_text, bold=True, color=status_color))
        hdr.addStretch()
        close_btn = make_btn("✕", "btn_icon", callback=self.collapse_requested.emit)
        close_btn.setFixedSize(24, 24)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        info_card = QFrame()
        info_card.setObjectName("card")
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(12, 10, 12, 10)
        info_layout.setSpacing(4)
        title = self._item.title[:52] + ("…" if len(self._item.title) > 52 else "")
        title_lbl = make_label(title, bold=True)
        title_lbl.setWordWrap(True)
        info_layout.addWidget(title_lbl)

        meta_parts: List[str] = []
        if self._item.is_playlist:
            meta_parts.append(f"{self._item.playlist_count} videos")
        else:
            if self._item.duration:
                meta_parts.append(fmt_dur(self._item.duration))
            if self._item.views:
                meta_parts.append(f"{fmt_views(self._item.views)} views")
        if self._item.channel:
            meta_parts.append(self._item.channel[:28])
        if meta_parts:
            info_layout.addWidget(make_label("  ·  ".join(meta_parts), color=T("text2")))
        layout.addWidget(info_card)

        layout.addWidget(make_label("QUICK DOWNLOAD", "section_label"))
        if self._item.is_playlist:
            pl_btn = make_btn("📋  Select & Download", "btn_primary",
                              callback=self._playlist_dialog)
            pl_btn.setFixedHeight(42)
            layout.addWidget(pl_btn)
        else:
            q_row = QHBoxLayout()
            vid_btn = make_btn("▶  Video", "btn_primary",
                               callback=lambda: self._quick_dl("video"))
            vid_btn.setFixedHeight(42)
            aud_btn = QPushButton("♪  Audio")
            aud_btn.setObjectName("btn_secondary")
            aud_btn.setFixedHeight(42)
            aud_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            aud_btn.clicked.connect(lambda: self._quick_dl("audio"))
            q_row.addWidget(vid_btn)
            q_row.addWidget(aud_btn)
            layout.addLayout(q_row)

            layout.addWidget(sep())
            layout.addWidget(make_label("CUSTOM OPTIONS", "section_label"))
            opt_row = QHBoxLayout()
            opt_row.addWidget(make_label("Quality:"))
            self._q_combo = QComboBox()
            self._q_combo.addItems(VIDEO_QUALITIES)
            self._q_combo.setCurrentText(settings.get("video_quality"))
            opt_row.addWidget(self._q_combo)
            opt_row.addWidget(make_label("Format:"))
            self._fmt_combo = QComboBox()
            self._fmt_combo.addItems(VIDEO_FORMATS)
            self._fmt_combo.setCurrentText(settings.get("video_format"))
            opt_row.addWidget(self._fmt_combo)
            layout.addLayout(opt_row)

            type_row = QHBoxLayout()
            type_row.addWidget(make_label("Type:"))
            self._type_bg = QButtonGroup(self)
            for i, label in enumerate(["Video", "Audio"]):
                rb = QRadioButton(label)
                rb.setChecked(i == 0)
                self._type_bg.addButton(rb, i)
                type_row.addWidget(rb)
            type_row.addStretch()
            layout.addLayout(type_row)
            self._type_bg.idToggled.connect(self._on_type_toggle)

            custom_dl_btn = make_btn("Download with these options", "btn_primary",
                                     callback=self._dl_custom)
            custom_dl_btn.setFixedHeight(38)
            layout.addWidget(custom_dl_btn)

    def _on_type_toggle(self, id_: int, checked: bool):
        if not checked or self._q_combo is None:
            return
        is_audio = (id_ == 1)
        self._q_combo.blockSignals(True)
        self._fmt_combo.blockSignals(True)
        self._q_combo.clear()
        self._fmt_combo.clear()
        if is_audio:
            self._q_combo.addItems(AUDIO_QUALITIES)
            self._fmt_combo.addItems(AUDIO_FORMATS)
            self._q_combo.setCurrentText(settings.get("audio_quality"))
            self._fmt_combo.setCurrentText(settings.get("audio_format"))
        else:
            self._q_combo.addItems(VIDEO_QUALITIES)
            self._fmt_combo.addItems(VIDEO_FORMATS)
            self._q_combo.setCurrentText(settings.get("video_quality"))
            self._fmt_combo.setCurrentText(settings.get("video_format"))
        self._q_combo.blockSignals(False)
        self._fmt_combo.blockSignals(False)

    def _quick_dl(self, dl_type: str):
        key = "video" if dl_type == "video" else "audio"
        cfg = {
            "type": dl_type,
            "quality": settings.get(f"{key}_quality"),
            "format": settings.get(f"{key}_format").lower(),
            "subs": settings.get("write_subs"),
            "sub_lang": settings.get("sub_lang"),
            "embed_thumb": settings.get("embed_thumbnail"),
            "sponsorblock": settings.get("sponsorblock"),
            "prefer_playlist_folder": settings.get("prefer_playlist_folder"),
        }
        self.download_requested.emit(cfg)

    def _dl_custom(self):
        if self._q_combo is None:
            return
        is_audio = (self._type_bg.checkedId() == 1)
        cfg = {
            "type": "audio" if is_audio else "video",
            "quality": self._q_combo.currentText(),
            "format": self._fmt_combo.currentText().lower(),
            "subs": settings.get("write_subs"),
            "sub_lang": settings.get("sub_lang"),
            "embed_thumb": settings.get("embed_thumbnail"),
            "sponsorblock": settings.get("sponsorblock"),
            "prefer_playlist_folder": settings.get("prefer_playlist_folder"),
        }
        self.download_requested.emit(cfg)

    def _playlist_dialog(self):
        dlg = PlaylistDialog(self._item, self)
        if dlg.exec() != 1:
            return
        cfg = dlg.get_config()
        selected = cfg.pop("selected_indices", [])
        entries = self._item.playlist_entries
        if not selected:
            return
        if len(selected) == len(entries):
            self.download_requested.emit(cfg)
        else:
            for idx in selected:
                if idx >= len(entries):
                    continue
                entry = entries[idx]
                url = entry.get("url") or f"https://youtube.com/watch?v={entry.get('id','')}"
                sub_dl = DLItem(
                    id=str(uuid.uuid4()), url=url,
                    title=entry.get("title", "Unknown"),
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
            layout.addWidget(make_label(dl.status.upper(), color=T("text2")))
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
        self._main_ref = parent
        self._drag_pos = QPoint()
        self._last_clip = ""
        self._current_link: Optional[LinkItem] = None
        self._content_widget: Optional[QWidget] = None
        self._mode = "mini"
        self._pending_next = False

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(4, 4, 4, 4)
        self._root_layout.setSpacing(0)

        self._show_video_signal.connect(self._do_show_video,
                                        Qt.ConnectionType.QueuedConnection)

        self._clip_timer = QTimer(self)
        self._clip_timer.timeout.connect(self._poll_clipboard)
        self._clip_timer.start(800)

        link_queue.updated.connect(self._on_queue_update,
                                   Qt.ConnectionType.QueuedConnection)
        download_manager.updated.connect(self._on_dl_update,
                                         Qt.ConnectionType.QueuedConnection)

        self._switch_to_mini()

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.sizeHint().width() - 20, screen.top() + 60)

    def _on_dl_update(self):
        if self._mode == "downloads" and isinstance(self._content_widget, _DownloadsContent):
            self._content_widget.refresh()
            self.adjustSize()
            self.setFixedSize(self.sizeHint())
        elif self._mode == "mini" and isinstance(self._content_widget, _MiniContent):
            self._update_mini_status()

    def _update_mini_status(self):
        # Ne s'applique qu'au panneau _MiniContent
        if not isinstance(self._content_widget, _MiniContent):
            return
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
        frozen_config = {
            "type": config["type"],
            "quality": config["quality"],
            "format": config["format"],
            "subs": config.get("subs", False),
            "sub_lang": config.get("sub_lang", "en"),
            "embed_thumb": config.get("embed_thumb", True),
            "sponsorblock": config.get("sponsorblock", True),
            "prefer_playlist_folder": config.get("prefer_playlist_folder", True),
        }
        dl = DLItem(
            id=str(uuid.uuid4()), url=item.url, title=item.title,
            config=frozen_config, save_path=settings.get("download_path"),
            is_playlist=item.is_playlist,
        )
        download_manager.enqueue(dl)
        link_queue.remove(item.video_id)
        self._current_link = None
        QTimer.singleShot(100, self._on_queue_update)

    def _collapse(self):
        self._current_link = None
        self._switch_to_mini()

    def _poll_clipboard(self):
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


# ----------------------------------------------------------------------
# MAIN WINDOW
# ----------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        global CURRENT_THEME
        CURRENT_THEME = settings.get("theme", "midnight")
        self.setWindowTitle("YouTube Downloader Pro")
        self.setMinimumSize(880, 600)
        self.resize(1080, 700)
        self._apply_theme(CURRENT_THEME)
        self._build()

        self._float_win = FloatWindow(self)
        self._float_win.show()

        self._setup_tray()
        self._setup_shortcuts()

        link_queue.start_watchdog()
        download_manager.start_watchdog()

        link_queue.updated.connect(self._update_sidebar_status)
        download_manager.updated.connect(self._update_sidebar_status)
        self._update_sidebar_status()

    def _apply_theme(self, theme_key: str):
        global CURRENT_THEME
        CURRENT_THEME = theme_key
        QApplication.instance().setStyleSheet(build_stylesheet(theme_key))

    def _build(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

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
        pix = QPixmap(32, 32)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QBrush(QColor(T("accent"))))
        p.setPen(Qt.PenStyle.NoPen)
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
