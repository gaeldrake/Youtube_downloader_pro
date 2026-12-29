import re
import uuid
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QEvent, QSettings, Qt, QPoint, QRect, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QDragEnterEvent, QDropEvent, QKeySequence,
    QPalette, QShortcut,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QFrame,
    QLayout, QMainWindow, QMenu, QMessageBox, QProgressBar,
    QPushButton, QRadioButton, QScrollArea, QSizePolicy, QStackedWidget,
    QSystemTrayIcon, QWidget,
)

from . import themes as _themes
from .app_utils import check_deno, check_ffmpeg, install_hint_deno
from .dialogs.playlist_dialog import PlaylistDialog
from .dialogs.shortcut_overlay import ShortcutOverlay
from .download_manager import DLItem, download_manager
from .link_queue import LinkItem, LinkStatus, link_queue
from .views import HistoryPage, PendingPage, QueuePage, SettingsPage, StartPage
from .pages.tools_page import ToolsPage
from .quick_window_pages import (
    PinterestOptionsContent, QuickBatchContent, QuickCategoryContent,
    QuickMainContent, QuickOptionsContent,
)
from .settings_history import build_config, config_for_link, settings
from .theme import D, load_inter_font, load_stylesheet
from .themes import T, build_stylesheet
from .main_ui import (
    APP_NAME, APP_VERSION, NAV_ITEMS, CompactBanner, MainHeader, MainStatusBar,
)
from .components import (
    make_btn, make_label, set_qicon,
    refresh_icon, refresh_theme_icons, sep, make_hbox, make_vbox, set_color,
    make_status_message, make_line_edit, make_combo,
)


from .utils import (
    AUDIO_FORMATS, AUDIO_QUALITIES, extract_facebook_id, extract_instagram_id,
    extract_pinterest_id, extract_video_id, fmt_dur, fmt_views,
    get_available_audio_languages, get_available_video_qualities,
    is_facebook_url, is_instagram_profile_url, is_instagram_url, is_pinterest_url,
    is_playlist_url,
    normalize_instagram_url, validate_url, VIDEO_FORMATS, VIDEO_QUALITIES,
)


class _FloatContent(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("float_win")


class _MiniContent(_FloatContent):
    url_submitted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin")); layout.setSpacing(D("space_8"))

        header = QFrame()
        header.setObjectName("quick_header")
        hdr = make_hbox(header)
        hdr.addWidget(make_label("DOWNLOADER PRO", bold=True, color=T("text2")))
        hdr.addStretch()
        layout.addWidget(header)

        self._url_edit = make_line_edit()
        self._url_edit.setObjectName("url_bar")
        self._url_edit.setPlaceholderText("Paste a supported media URL and press Enter…")
        self._url_edit.setMinimumHeight(D("control_height"))
        self._url_edit.returnPressed.connect(self._submit)
        layout.addWidget(self._url_edit)

        self._status = make_status_message(color=T("text2"))
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._status)

    def _submit(self):
        url = self._url_edit.text().strip()
        if not url:
            return
        if is_instagram_profile_url(url):
            self._set_status("Use the Instagram profile action instead", T("info"))
        elif validate_url(url):
            self._url_edit.clear()
            self._set_status("Added", T("success"))
            self.url_submitted.emit(url)
        else:
            self._set_status(
                "Not a valid supported media URL — check the link and try again",
                T("warning"),
            )

    def _set_status(self, msg: str, color: str):
        self._status.setText(msg); set_color(self._status, color)
        QTimer.singleShot(D("status_message_duration"), lambda: self._status.setText(""))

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
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin")); layout.setSpacing(D("space_8"))

        header = QFrame()
        header.setObjectName("quick_header")
        hdr = make_hbox(header)
        status_color = T("playlist") if self._item.is_playlist else T("success")
        status_text  = "PLAYLIST" if self._item.is_playlist else "VIDEO READY"
        hdr.addWidget(make_label(status_text, bold=True, color=status_color))
        hdr.addStretch()
        close_btn = make_btn(
            "", "btn_icon", icon="x",
            callback=lambda _checked=False: self.collapse_requested.emit(),
        )
        close_btn.setFixedSize(D("icon_button_size"), D("icon_button_size")); hdr.addWidget(close_btn)
        layout.addWidget(header)

        info_card = QFrame(); info_card.setObjectName("card")
        info_layout = make_vbox(info_card)
        info_layout.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding")); info_layout.setSpacing(D("space_4"))
        title = self._item.title
        title_lbl = make_label(title, bold=True); title_lbl.setWordWrap(True)
        info_layout.addWidget(title_lbl)

        meta_parts: List[str] = []
        if self._item.is_playlist:
            meta_parts.append(f"{self._item.playlist_count} videos")
        else:
            if self._item.duration: meta_parts.append(fmt_dur(self._item.duration))
            if self._item.views:    meta_parts.append(f"{fmt_views(self._item.views)} views")
        if self._item.channel: meta_parts.append(self._item.channel)
        if meta_parts:
            info_layout.addWidget(make_label("  ·  ".join(meta_parts), color=T("text2")))
        layout.addWidget(info_card)

        layout.addWidget(make_label("QUICK DOWNLOAD", "section_label"))
        if self._item.is_playlist:
            pl_btn = make_btn("Select & Download", "btn_primary",
                              callback=self._playlist_dialog)
            pl_btn.setMinimumHeight(D("control_height")); layout.addWidget(pl_btn)
        else:
            q_row = make_hbox()
            vid_btn = make_btn("Video", "btn_primary", icon="play",
                               callback=lambda: self._quick_dl("video"))
            vid_btn.setMinimumHeight(D("control_height"))
            aud_btn = QPushButton("Audio"); aud_btn.setObjectName("btn_secondary")
            aud_btn.setFixedHeight(D("control_height")); aud_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            aud_btn.clicked.connect(lambda: self._quick_dl("audio"))
            q_row.addWidget(vid_btn); q_row.addWidget(aud_btn)
            layout.addLayout(q_row)

            layout.addWidget(sep())
            layout.addWidget(make_label("CUSTOM OPTIONS", "section_label"))

            opt_row = make_vbox(spacing="space_8")
            opt_row.addWidget(make_label("Quality:"))
            self._q_combo = make_combo()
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
            self._fmt_combo = make_combo(); self._fmt_combo.addItems(VIDEO_FORMATS)
            self._fmt_combo.setCurrentText(settings.get("video_format"))
            opt_row.addWidget(self._fmt_combo)
            layout.addLayout(opt_row)

            audio_langs = get_available_audio_languages(self._item.video_info)
            if audio_langs:
                lang_row = make_hbox()
                lang_row.addWidget(make_label("Audio language:"))
                self._lang_combo = make_combo()
                self._lang_combo.addItem("Auto (Settings priority)", "")
                for code in audio_langs:
                    self._lang_combo.addItem(code, code)
                lang_row.addWidget(self._lang_combo)
                lang_row.addStretch()
                layout.addLayout(lang_row)

            clip_row = make_hbox()
            clip_row.addWidget(make_label("Clip start:"))
            self._clip_start_edit = make_line_edit(); self._clip_start_edit.setPlaceholderText("0:00")
            self._clip_start_edit.setFixedWidth(D("compact_field_width"))
            clip_row.addWidget(self._clip_start_edit)
            clip_row.addWidget(make_label("end:"))
            self._clip_end_edit = make_line_edit(); self._clip_end_edit.setPlaceholderText("(end)")
            self._clip_end_edit.setFixedWidth(D("compact_field_width"))
            clip_row.addWidget(self._clip_end_edit)
            clip_row.addStretch()
            layout.addLayout(clip_row)

            type_row = make_hbox(); type_row.addWidget(make_label("Type:"))
            self._type_bg = QButtonGroup(self)
            for i, label in enumerate(["Video", "Audio"]):
                rb = QRadioButton(label); rb.setChecked(i == 0)
                rb.setFixedHeight(D("control_height"))
                self._type_bg.addButton(rb, i); type_row.addWidget(rb)
            type_row.addStretch(); layout.addLayout(type_row)
            self._type_bg.idToggled.connect(self._on_type_toggle)

            custom_dl_btn = make_btn("Download with these options", "btn_primary",
                                     callback=self._dl_custom)
            custom_dl_btn.setMinimumHeight(D("control_height")); layout.addWidget(custom_dl_btn)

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
    close_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()
        download_manager.updated.connect(self.refresh)

    def _build(self):
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin"))
        layout.setSpacing(D("space_8"))

        header = QFrame()
        header.setObjectName("quick_header")
        hdr = make_hbox(header)
        hdr.addWidget(make_label("DOWNLOADS IN PROGRESS", "caption", bold=True, color=T("accent")))
        hdr.addStretch()
        close_btn = make_btn(
            "", "btn_icon", icon="x",
            callback=lambda _checked=False: self.close_requested.emit(),
        )
        close_btn.setFixedSize(D("icon_button_size"), D("icon_button_size"))
        hdr.addWidget(close_btn)
        layout.addWidget(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.content_layout = make_vbox(self.content)
        self.content_layout.setSpacing(D("card_gap"))
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll)

        self.refresh()

    def refresh(self):
        while isinstance(self.content_layout.count(), int) and self.content_layout.count() > 0:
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
        layout = make_vbox(card)
        layout.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        layout.setSpacing(D("space_4"))

        title_lbl = make_label(dl.title, bold=True)
        layout.addWidget(title_lbl)

        if dl.status == "downloading":
            pb = QProgressBar()
            pb.setValue(int(dl.progress))
            pb.setFixedHeight(D("space_8"))
            layout.addWidget(pb)
            info = make_hbox()
            info.addWidget(make_label(f"{dl.progress:.1f}%", color=T("text1")))
            if dl.speed:
                info.addWidget(make_label(dl.speed, color=T("info")))
            if dl.eta:
                info.addWidget(make_label(f"ETA {dl.eta}", color=T("text2")))
            info.addStretch()
            pause_btn = make_btn("", "btn_icon", icon="pause", callback=lambda: download_manager.pause(dl.id))
            pause_btn.setFixedSize(D("icon_button_size"), D("icon_button_size"))
            info.addWidget(pause_btn)
            cancel_btn = make_btn("", "btn_icon", icon="x", callback=lambda: download_manager.cancel(dl.id))
            cancel_btn.setFixedSize(D("icon_button_size"), D("icon_button_size"))
            info.addWidget(cancel_btn)
            layout.addLayout(info)
        elif dl.status == "processing":
            layout.addWidget(make_label("Post-processing...", color=T("warning")))
            cancel_btn = make_btn("Cancel", "btn_secondary", callback=lambda: download_manager.cancel(dl.id))
            cancel_btn.setMinimumHeight(D("control_height"))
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
        self.setObjectName("float_win")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self._main_ref       = parent
        self._window_settings = QSettings("YTDLPro", "YouTube Downloader Pro")
        app = QApplication.instance()
        if app is not None:
            for signal_name in ("screenAdded", "screenRemoved"):
                signal = getattr(app, signal_name, None)
                if signal is not None:
                    try:
                        signal.connect(self._on_screens_changed)
                    except (AttributeError, RuntimeError, TypeError):
                        pass
        self._position_restore_complete = False
        self._float_position_shown = False
        self._drag_pos       = QPoint()
        self._dragging       = False
        self._last_clip      = ""
        self._auto_download_enabled = bool(settings.get("auto_download", False))
        # Pending metadata lookups are keyed by the stable LinkQueue ID.  The
        # requested set also prevents a removed queue item from being downloaded
        # again every time the same clipboard text is polled.
        self._auto_download_pending: dict[str, LinkItem] = {}
        self._auto_download_requested: set[str] = set()
        self._current_link: Optional[LinkItem] = None
        self._content_widget: Optional[QWidget] = None
        self._content_scroll: Optional[QScrollArea] = None
        self._mode = "mini"
        self._current_category: Optional[str] = None
        self._batch_primary: Optional[LinkItem] = None
        self._batch_config: dict = {}
        self._pending_next = False
        self._toast_window = None
        self._toast_timer = None

        self._root_layout = make_vbox(self)
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(0)

        self._show_video_signal.connect(self._do_show_video,
                                        Qt.ConnectionType.QueuedConnection)

        # Keep the signal-based detection and a polling fallback. The latter
        # also works on window systems where clipboard change signals are
        # not delivered while another application owns the clipboard.
        QApplication.clipboard().dataChanged.connect(self._on_clipboard_changed)
        self._clipboard_timer = QTimer(self)
        self._clipboard_timer.timeout.connect(self._on_clipboard_changed)
        self._clipboard_timer.start(D("clipboard_poll_interval"))

        link_queue.updated.connect(self._on_queue_update,
                                   Qt.ConnectionType.QueuedConnection)
        download_manager.updated.connect(self._on_dl_update,
                                         Qt.ConnectionType.QueuedConnection)

        self._switch_to_mini()

        self._restore_float_position()
        self._position_restore_complete = True

    @staticmethod
    def _settings_point(value):
        """Convert the point representations used by QSettings to a QPoint.

        QSettings can return a QPoint, a list, a dictionary, or a string,
        depending on the platform and on how the value was written by an
        older version.  Accept all of them instead of silently losing the
        saved position.
        """
        if isinstance(value, QPoint):
            return QPoint(value)
        to_point = getattr(value, "toPoint", None)
        if callable(to_point):
            try:
                point = to_point()
                if point is not value:
                    return FloatWindow._settings_point(point)
            except (AttributeError, RuntimeError, TypeError, ValueError):
                pass
        if isinstance(value, dict):
            x = value.get("x", value.get("0"))
            y = value.get("y", value.get("1"))
            if x is not None and y is not None:
                return FloatWindow._settings_point([x, y])
        if isinstance(value, (list, tuple)) and len(value) == 2:
            try:
                return QPoint(int(value[0]), int(value[1]))
            except (TypeError, ValueError):
                pass
        if isinstance(value, str):
            # Handles "20, 30", "(20, 30)", "QPoint(20, 30)" and
            # QSettings' "@Point(20 30)" representation.
            coordinates = re.findall(r"[-+]?\d+", value)
            if len(coordinates) == 2:
                try:
                    return QPoint(int(coordinates[0]), int(coordinates[1]))
                except (TypeError, ValueError):
                    pass
        to_string = getattr(value, "toString", None)
        if callable(to_string):
            try:
                text = to_string()
                if isinstance(text, str) and text != value:
                    return FloatWindow._settings_point(text)
            except (AttributeError, RuntimeError, TypeError, ValueError):
                pass
        return None

    def _float_screen_at(self, position):
        """Return a screen where the float window is meaningfully visible.

        A one-pixel intersection is not enough: it usually means that the
        window is still effectively off-screen.  Keep positions shared between
        monitors, but recover when the window is only a sliver on a screen.
        """
        if position is None:
            return None
        try:
            rect = QRect(
                position.x(), position.y(), max(1, self.width()), max(1, self.height()),
            )
            for screen in QApplication.screens():
                if screen is None:
                    continue
                try:
                    geometry = screen.availableGeometry()
                except (AttributeError, RuntimeError, TypeError, ValueError):
                    # Small test doubles and older Qt wrappers may only expose
                    # geometry().
                    geometry = screen.geometry()
                if geometry.contains(rect.center()):
                    return screen
                visible = geometry.intersected(rect)
                if (
                    visible.width() * 2 >= rect.width()
                    and visible.height() * 2 >= rect.height()
                ):
                    return screen
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass
        return None

    def _default_float_screen(self):
        """Prefer the screen containing the main window."""
        if self._main_ref is not None:
            try:
                screen = QApplication.screenAt(
                    self._main_ref.frameGeometry().center()
                )
                if screen is not None:
                    return screen
            except (AttributeError, RuntimeError, TypeError, ValueError):
                pass
        try:
            return QApplication.primaryScreen()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def _float_point_in_screen(self, screen, position):
        """Return *position* clamped to the usable screen geometry."""
        available = screen.availableGeometry()
        width = max(1, self.width())
        height = max(1, self.height())
        x = position.x()
        y = position.y()
        if width <= available.width():
            x = max(available.x(), min(x, available.x() + available.width() - width))
        else:
            x = available.x()
        if height <= available.height():
            y = max(available.y(), min(y, available.y() + available.height() - height))
        else:
            y = available.y()
        return QPoint(x, y)

    def _move_float_to_screen(self, screen):
        """Place the window inside a screen, including negative coordinates."""
        if screen is None:
            return
        try:
            available = screen.availableGeometry()
            width = max(1, self.width())
            position = QPoint(
                available.x() + (available.width() - width) // 2,
                available.y() + D("space_48"),
            )
            self.move(self._float_point_in_screen(screen, position))
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

    def _constrain_float_position(self, screen):
        """Keep an already visible window inside the usable screen area."""
        if screen is None:
            return
        try:
            position = self._float_point_in_screen(screen, self.pos())
            if position != self.pos():
                self.move(position)
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

    def _ensure_float_position(self):
        """Recover when a saved position belongs to a disconnected screen."""
        screen = self._float_screen_at(self.pos())
        if screen is None:
            self._move_float_to_screen(self._default_float_screen())
        else:
            self._constrain_float_position(screen)

    def _on_screens_changed(self, *_args):
        """Recover a visible window after a monitor is removed or added."""
        if self.isVisible():
            # Let Qt finish updating its screen list before checking geometry.
            QTimer.singleShot(0, self._ensure_float_position)

    def _restore_float_position(self):
        position = self._settings_point(self._window_settings.value("float/position"))
        if position is not None:
            screen = self._float_screen_at(position)
            if screen is not None:
                try:
                    self.move(self._float_point_in_screen(screen, position))
                except (AttributeError, RuntimeError, TypeError, ValueError):
                    pass
                return
        self._move_float_to_screen(self._default_float_screen())

    def _save_float_position(self):
        try:
            # A plain pair is understood by both old and new versions and by
            # different QSettings backends.
            self._window_settings.setValue(
                "float/position", [int(self.x()), int(self.y())],
            )
            self._window_settings.sync()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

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
            self._resize_to_content()
        elif self._mode == "mini":
            if isinstance(self._content_widget, QuickMainContent):
                self._content_widget.refresh()
            self._update_mini_status()

    def _update_mini_status(self):
        # The status label exists on both mini implementations, but not on
        # the options, category, batch, or downloads panels.
        if not hasattr(self._content_widget, "_set_status"):
            return
        active = download_manager.stats()["active"]
        if active > 0:
            self._content_widget._set_status(
                f"{active} téléchargement(s) en cours…", T("info")
            )
        else:
            self._content_widget._set_status("", T("text2"))
        self._resize_to_content()

    def _resize_to_content(self):
        """Size the mini window to its content, or adapt the detailed panels."""
        if self._mode == "mini":
            # The mini panel has no overflow to scroll.  Fixed width and an
            # unconstrained height let adjustSize() remove the old blank area.
            self.setFixedWidth(D("float_mini_width"))
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            self._root_layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
            if self._content_widget is not None and self._content_widget.layout() is not None:
                self._content_widget.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
                self._content_widget.layout().activate()
            self._root_layout.activate()
            self.adjustSize()
            # adjustSize() can adopt the layout's current minimum height on
            # some Qt versions.  Keep only the width fixed; height remains
            # content-driven and can grow or shrink with the status message.
            self.setMinimumHeight(0)
            return

        self.adjustSize()
        content = self._content_widget
        hint = content.sizeHint() if content is not None else self.sizeHint()
        panel_width = {
            "mini": D("float_width"),
            "category": D("float_width"),
            "options": D("float_options_width"),
            "batch": D("float_batch_width"),
        }.get(self._mode, hint.width())
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else None
        available_width = available.width() if available is not None else 0
        available_height = available.height() if available is not None else 0
        if not isinstance(available_width, int):
            available_width = 0
        if not isinstance(available_height, int):
            available_height = 0
        max_width = (
            min(D("float_max_width"), available_width - D("space_48"))
            if available_width else D("float_max_width")
        )
        max_height = (
            min(D("float_max_height"), available_height - D("space_48"))
            if available_height else D("float_max_height")
        )
        max_width = max(D("float_min_width"), max_width)
        max_height = max(D("float_min_height"), max_height)
        if not isinstance(panel_width, (int, float)):
            panel_width = D("float_width")
        hint_height = hint.height()
        if not isinstance(hint_height, (int, float)):
            hint_height = D("float_min_height")
        self.setMinimumSize(
            min(D("float_min_width"), max_width),
            min(D("float_min_height"), max_height),
        )
        self.setMaximumSize(max_width, max_height)
        width = min(max(D("float_min_width"), panel_width), max_width)
        height = min(max(D("float_min_height"), hint_height), max_height)
        self.resize(width, height)

    def _replace_content(self, new_widget: QWidget):
        previous_scroll = getattr(self, "_content_scroll", None)
        if previous_scroll is not None:
            self._root_layout.removeWidget(previous_scroll)
            previous_scroll.hide()
            previous_scroll.deleteLater()
        elif self._content_widget is not None:
            self._root_layout.removeWidget(self._content_widget)
            self._content_widget.hide()
            self._content_widget.deleteLater()
        self._content_scroll = None
        self._content_widget = new_widget

        if self._mode == "mini":
            # The compact mini panel fits its content directly; a scroll area
            # here would impose an unnecessary viewport and vertical stretch.
            self._root_layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
            if new_widget.layout() is not None:
                new_widget.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
            self._root_layout.addWidget(new_widget)
        else:
            # Detailed panels can be taller than a small screen.  Keep their
            # scrolling behavior without changing the mini-window layout.
            self._root_layout.setSizeConstraint(QLayout.SizeConstraint.SetDefaultConstraint)
            scroll = QScrollArea()
            scroll.setObjectName("float_content_scroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(new_widget)
            self._content_scroll = scroll
            self._root_layout.addWidget(scroll)
        headers = new_widget.findChildren(QFrame)
        if not isinstance(headers, (list, tuple)):
            headers = []
        for header in headers:
            if header.objectName() != "quick_header":
                continue
            children = header.findChildren(QWidget)
            if not isinstance(children, (list, tuple)):
                children = []
            for widget in [header, *children]:
                if isinstance(widget, QPushButton):
                    continue
                widget.setProperty("_quick_drag_handle", True)
                widget.installEventFilter(self)
        new_widget.show()
        self._resize_to_content()

    def _switch_to_mini(self):
        self._mode = "mini"
        self._current_link = None
        self._current_category = None
        self._batch_primary = None
        self._batch_config = {}
        panel = QuickMainContent(queue=link_queue)
        panel.url_submitted.connect(self._on_url_submitted)
        panel.auto_download_toggled.connect(self._on_auto_download_toggled)
        panel.set_auto_download(getattr(self, "_auto_download_enabled", False))
        panel.category_requested.connect(self._show_category)
        panel.main_requested.connect(self._show_main_app)
        panel.close_requested.connect(self.hide)
        panel.downloads_requested.connect(self._switch_to_downloads)
        panel.layout_changed.connect(self._resize_to_content)
        self._replace_content(panel)

    def _switch_to_downloads(self):
        self._mode = "downloads"
        self._current_link = None
        self._current_category = None
        self._batch_primary = None
        self._batch_config = {}
        panel = _DownloadsContent(self)
        panel.close_requested.connect(self._switch_to_mini)
        self._replace_content(panel)

    def _do_show_video(self, item: LinkItem):
        # Delayed clipboard/queue callbacks must not override another view.
        if self._current_link is not None or self._mode != "mini":
            return
        self._show_options(item)

    def _show_options(self, item: LinkItem):
        self._current_link = item
        others = [link for link in link_queue.get_available()
                  if link.video_id != item.video_id]
        panel_class = PinterestOptionsContent if is_pinterest_url(item.url) else QuickOptionsContent
        panel = panel_class(item, other_count=len(others))
        panel.download_requested.connect(self._on_download_requested)
        panel.batch_requested.connect(self._on_batch_requested)
        panel.playlist_requested.connect(self._open_playlist_dialog)
        panel.back_requested.connect(lambda: self._show_category("available"))
        panel.main_requested.connect(self._show_main_app)
        panel.close_requested.connect(self.hide)
        self._mode = "options"
        self._replace_content(panel)
        if not self.isVisible():
            self.show()

    def _on_url_submitted(self, url: str):
        link_queue.add(url)

    @staticmethod
    def _auto_download_key(url: str) -> str:
        """Return a stable key for duplicate suppression within this window."""
        if is_instagram_url(url):
            identity = (
                extract_instagram_id(url) or normalize_instagram_url(url) or url.strip()
            )
            return f"instagram:{identity}"
        if is_facebook_url(url):
            return f"facebook:{extract_facebook_id(url) or url.strip()}"
        if is_pinterest_url(url):
            return f"pinterest:{extract_pinterest_id(url) or url.strip()}"
        video_id = extract_video_id(url)
        if video_id:
            return f"youtube:{video_id}"
        return url.strip()

    def _find_auto_download_link(self, url: str, vid: Optional[str] = None):
        """Find the queue item created for *url*, including duplicate adds."""
        try:
            items = link_queue.get_all()
        except (AttributeError, TypeError):
            return None
        if vid:
            for item in items:
                if item.video_id == vid:
                    return item
        candidates = {url.strip()}
        normalized = normalize_instagram_url(url)
        if normalized:
            candidates.add(normalized)
        if not url.lower().startswith(("http://", "https://")):
            candidates.add("https://" + url.strip())
        key = self._auto_download_key(url)
        for item in items:
            if item.is_playlist:
                continue
            if item.url in candidates or self._auto_download_key(item.url) == key:
                return item
        return None

    def _request_auto_download(self, url: str, vid: Optional[str] = None):
        if not getattr(self, "_auto_download_enabled", False):
            return
        if is_playlist_url(url):
            self._toast("Auto-download: select playlist items manually", T("warning"))
            return
        key = self._auto_download_key(url)
        requested = getattr(self, "_auto_download_requested", None)
        if requested is None:
            requested = set()
            self._auto_download_requested = requested
        item = self._find_auto_download_link(url, vid)
        if item is None or key in requested or item.video_id in requested:
            return
        requested.add(key)
        requested.add(item.video_id)
        pending = getattr(self, "_auto_download_pending", None)
        if pending is None:
            pending = {}
            self._auto_download_pending = pending
        pending[item.video_id] = item
        self._process_auto_downloads()

    def _process_auto_downloads(self):
        """Launch requested links once their metadata is available."""
        if not getattr(self, "_auto_download_enabled", False):
            pending = getattr(self, "_auto_download_pending", None)
            if pending is not None:
                pending.clear()
            return
        pending = getattr(self, "_auto_download_pending", None)
        if not pending:
            return
        try:
            items = link_queue.get_all()
        except (AttributeError, TypeError):
            return
        by_id = {item.video_id: item for item in items}
        for vid, _original in list(pending.items()):
            item = by_id.get(vid)
            if item is None:
                pending.pop(vid, None)
                continue
            if item.status in (LinkStatus.PENDING, LinkStatus.PROCESSING):
                continue
            pending.pop(vid, None)
            if item.status == LinkStatus.FAILED:
                self._toast("Auto-download failed — see Failed", T("error"))
                continue
            if item.status != LinkStatus.AVAILABLE:
                continue
            if item.is_playlist:
                # A copied playlist must never turn into an unattended bulk
                # download; leave it available for the existing selector.
                self._toast("Auto-download: select playlist items manually", T("warning"))
                continue
            get_all = getattr(download_manager, "get_all", None)
            if callable(get_all) and any(dl.url == item.url for dl in get_all()):
                link_queue.remove(item.video_id)
                continue
            media_type = (item.video_info or {}).get("media_type")
            config = build_config("image" if media_type == "image" else "video")
            self._enqueue_link(item, config)

    def _on_auto_download_toggled(self, enabled: bool):
        enabled = bool(enabled)
        self._auto_download_enabled = enabled
        settings.set("auto_download", enabled)
        if not enabled:
            pending = getattr(self, "_auto_download_pending", None)
            if pending is not None:
                pending.clear()
        self._toast(
            "Auto-download enabled — copy a media URL" if enabled
            else "Auto-download disabled",
            T("success") if enabled else T("text2"),
        )

    def _on_queue_update(self):
        if self._mode == "mini":
            if isinstance(self._content_widget, QuickMainContent):
                self._content_widget.refresh()
            self._update_mini_status()
        elif self._mode == "category":
            self._refresh_category()
        elif self._mode == "options" and hasattr(self._content_widget, "set_other_count"):
            self._content_widget.set_other_count(len([
                link for link in link_queue.get_available()
                if self._current_link is None
                or link.video_id != self._current_link.video_id
            ]))
        self._process_auto_downloads()

    def _show_next_available(self):
        # Kept for callers of the former automatic-open behavior. The
        # reference-style mini window instead exposes category buttons.
        if self._pending_next:
            return
        available = link_queue.get_available()
        if not available or self._current_link is not None or self._mode != "mini":
            return
        self._pending_next = True

        def show_next():
            self._pending_next = False
            if self._mode == "mini" and self._current_link is None:
                self._show_video_signal.emit(available[0])

        QTimer.singleShot(D("next_item_delay"), show_next)

    @staticmethod
    def _freeze_config(config: dict) -> dict:
        overrides = {
            key: value for key, value in config.items()
            if key not in {"type", "quality", "format"}
        }
        return build_config(
            config.get("type", "video"), quality=config.get("quality"),
            fmt=config.get("format"), **overrides,
        )

    def _enqueue_link(self, item: LinkItem, config: dict, notify: bool = True,
                      remove_from_queue: bool = True):
        if is_instagram_profile_url(item.url):
            self._toast("Instagram profiles use the separate profile action", T("warning"))
            return None
        title = item.title or item.video_id or item.url
        frozen_config = config_for_link(item, self._freeze_config(config))
        dl = DLItem(
            id=str(uuid.uuid4()), url=item.url, title=title,
            config=frozen_config, save_path=settings.get("download_path"),
            is_playlist=item.is_playlist,
        )
        download_manager.enqueue(dl)
        if remove_from_queue:
            link_queue.remove(item.video_id)
        if notify:
            self._toast(title)
        return dl

    def _on_download_requested(self, config: dict):
        item = self._current_link
        if not item:
            return
        self._enqueue_link(item, config)
        self._current_link = None
        self._switch_to_mini()

    def _on_batch_requested(self, config: dict):
        primary = self._current_link
        if not primary:
            return
        others = [link for link in link_queue.get_available()
                  if link.video_id != primary.video_id]
        requested_type = config.get("type", "video")
        if is_pinterest_url(primary.url) and requested_type in ("image", "auto"):
            # YouTube has no Pinterest image/auto mode.  Keep this batch on
            # Pinterest instead of silently downloading an unexpected video.
            others = [
                link for link in others
                if is_pinterest_url(link.url) and not getattr(link, "is_playlist", False)
            ]
        elif requested_type in ("video", "audio"):
            others = [
                link for link in others
                if not (is_instagram_url(link.url) and getattr(link, "is_playlist", False))
                and not (is_pinterest_url(link.url)
                         and (getattr(link, "is_playlist", False)
                              or ((getattr(link, "video_info", {}) or {}).get("media_type") == "image")))
            ]
        if not others:
            self._on_download_requested(config)
            return
        self._batch_primary = primary
        self._batch_config = dict(config)
        panel = QuickBatchContent(primary, others, config)
        panel.apply_requested.connect(self._on_batch_apply)
        panel.only_requested.connect(self._on_batch_only)
        panel.back_requested.connect(self._on_batch_back)
        panel.main_requested.connect(self._show_main_app)
        panel.close_requested.connect(self.hide)
        self._mode = "batch"
        self._replace_content(panel)

    def _clear_batch(self):
        self._batch_primary = None
        self._batch_config = {}
        self._current_link = None

    def _on_batch_apply(self, selected: list):
        primary = self._batch_primary
        config = self._batch_config
        if not primary:
            return
        items = [primary] + list(selected)
        seen = set()
        count = 0
        for item in items:
            if item.video_id in seen:
                continue
            seen.add(item.video_id)
            self._enqueue_link(item, config, notify=False)
            count += 1
        self._clear_batch()
        self._toast(f"{count} download(s) added")
        if link_queue.get_available():
            self._show_category("available")
        else:
            self._switch_to_mini()

    def _on_batch_only(self):
        primary = self._batch_primary
        config = self._batch_config
        if not primary:
            return
        self._enqueue_link(primary, config)
        self._clear_batch()
        if link_queue.get_available():
            self._show_category("available")
        else:
            self._switch_to_mini()

    def _on_batch_back(self):
        primary = self._batch_primary
        self._batch_primary = None
        self._batch_config = {}
        self._current_link = None
        if primary is not None:
            self._show_options(primary)
        else:
            self._switch_to_mini()

    def _category_items(self, category: str) -> list:
        if category == "available":
            return link_queue.get_available()
        if category == "pending":
            return [item for item in link_queue.get_all()
                    if item.status in (LinkStatus.PENDING, LinkStatus.PROCESSING)]
        return link_queue.get_failed()

    def _show_category(self, category: str):
        if category not in ("available", "pending", "failed"):
            return
        self._mode = "category"
        self._current_category = category
        self._current_link = None
        self._batch_primary = None
        self._batch_config = {}
        panel = QuickCategoryContent(category, self._category_items(category))
        panel.select_requested.connect(self._select_category_item)
        panel.retry_requested.connect(link_queue.retry)
        panel.remove_requested.connect(link_queue.remove)
        panel.back_requested.connect(self._switch_to_mini)
        panel.main_requested.connect(self._show_main_app)
        panel.close_requested.connect(self.hide)
        self._replace_content(panel)

    def _refresh_category(self):
        if self._mode != "category" or not isinstance(self._content_widget, QuickCategoryContent):
            return
        self._content_widget.set_items(self._category_items(self._current_category))
        self._resize_to_content()

    def _select_category_item(self, item: LinkItem):
        self._current_link = None
        self._show_options(item)

    def _open_playlist_dialog(self, item: LinkItem):
        dialog = PlaylistDialog(item, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        config = dialog.get_config()
        selected = config.pop("selected_indices", [])
        entries = item.playlist_entries
        if not selected:
            return
        if is_pinterest_url(item.url):
            count = 0
            for index in selected:
                if index < 0 or index >= len(entries):
                    continue
                entry = entries[index]
                url = entry.get("url", "")
                if not url:
                    continue
                sub_item = LinkItem(
                    url=url,
                    video_id=entry.get("id") or str(uuid.uuid4()),
                    title=entry.get("title") or "Unknown",
                    video_info=entry,
                )
                self._enqueue_link(
                    sub_item, config, notify=False, remove_from_queue=False,
                )
                count += 1
            if count == 0:
                self._toast("No valid Pinterest pins selected", T("error"))
                return
            link_queue.remove(item.video_id)
            self._current_link = None
            self._toast(f"{count} Pinterest pin(s) added")
            self._switch_to_mini()
            return
        if len(selected) == len(entries) and not is_instagram_url(item.url):
            self._enqueue_link(item, config, notify=False)
            count = 1
        else:
            count = 0
            for index in selected:
                if index < 0 or index >= len(entries):
                    continue
                entry = entries[index]
                entry_id = entry.get("id") or ""
                url = entry.get("url") or (
                    f"https://youtube.com/watch?v={entry_id}" if entry_id else ""
                )
                if url.startswith("/"):
                    url = "https://www.youtube.com" + url
                if not validate_url(url):
                    continue
                sub_item = LinkItem(
                    url=url, video_id=entry_id or str(uuid.uuid4()),
                    title=entry.get("title") or "Unknown",
                    video_info=entry if is_instagram_url(url) else {},
                )
                self._enqueue_link(
                    sub_item, config, notify=False, remove_from_queue=False,
                )
                count += 1
            if count == 0:
                self._toast("No valid playlist entries selected", T("error"))
                return
            link_queue.remove(item.video_id)
        self._current_link = None
        self._toast(f"{count} download(s) added")
        self._switch_to_mini()

    def _show_main_app(self):
        if self._main_ref is not None:
            self._main_ref.show()
            self._main_ref.raise_()
            self._main_ref.activateWindow()

    def _dismiss_toast(self, toast):
        # An old timer callback must not cancel the timer of a newer toast.
        if toast is None or self._toast_window is not toast:
            return
        if self._toast_timer is not None:
            self._toast_timer.stop()
            self._toast_timer = None
        self._toast_window = None
        toast.close()
        toast.deleteLater()

    def _toast(self, text: str, color: Optional[str] = None):
        if self._toast_timer is not None:
            self._toast_timer.stop()
        if self._toast_window is not None:
            self._dismiss_toast(self._toast_window)
        toast = QFrame(
            None,
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        toast.setObjectName("toast")
        toast.setFixedWidth(D("toast_width"))
        toast.setMinimumHeight(D("toast_height"))
        layout = make_hbox(toast)
        layout.setContentsMargins(D("space_12"), D("label_field_gap"), D("space_12"), D("label_field_gap"))
        toast_color = color or T("success")
        message = make_status_message(text, toast_color)
        layout.addWidget(message, 1)
        set_color(toast, toast_color)
        toast.adjustSize()
        geometry = self.frameGeometry()
        toast.move(
            geometry.x() + (geometry.width() - toast.width()) // 2,
            geometry.y() + geometry.height() + D("space_4"),
        )
        self._toast_window = toast
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(
            lambda current=toast: self._dismiss_toast(current)
        )
        toast.show()
        self._toast_timer.start(D("toast_duration"))

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_float_position_shown", False):
            # On Windows, a move issued before the native window exists can be
            # deferred.  Reapply the saved position now that the window exists.
            self._restore_float_position()
            self._float_position_shown = True
        self._ensure_float_position()
        if self._mode == "mini":
            # Some Qt versions adopt the layout minimum during the first show.
            # Keep the mini window height content-driven after that transition.
            self.setMinimumHeight(0)
        timer = getattr(self, "_clipboard_timer", None)
        if timer is not None and not timer.isActive():
            timer.start(D("clipboard_poll_interval"))

    def hideEvent(self, event):
        # Hiding through the tray/toggle must preserve the latest position too.
        self._save_float_position()
        super().hideEvent(event)

    def closeEvent(self, event):
        self._save_float_position()
        if self._toast_window is not None:
            self._dismiss_toast(self._toast_window)
        if hasattr(self, "_clipboard_timer"):
            self._clipboard_timer.stop()
        super().closeEvent(event)

    def _collapse(self):
        self._current_link = None
        self._switch_to_mini()

    def _on_clipboard_changed(self):
        auto_download = bool(getattr(self, "_auto_download_enabled", False))
        if not (settings.get("auto_paste") or auto_download):
            return
        try:
            clip = QApplication.clipboard().text()
        except Exception:
            return
        if not clip or clip == self._last_clip:
            return
        self._last_clip = clip
        url = clip.strip()
        if not validate_url(url) or is_instagram_profile_url(url):
            return
        if auto_download and not is_playlist_url(url):
            requested = getattr(self, "_auto_download_requested", set())
            if self._auto_download_key(url) in requested:
                return
        # Keep the existing auto-paste behavior, but use the same queue item
        # as the source for automatic downloads.  This avoids a second
        # metadata request and preserves all source-specific configuration.
        vid = link_queue.add(url)
        if auto_download:
            self._request_auto_download(url, vid)
        if vid and not self.isVisible():
            self.show()

    def eventFilter(self, watched, event):
        is_drag_handle = (
            watched.objectName() == "quick_header"
            or bool(watched.property("_quick_drag_handle"))
        )
        if is_drag_handle:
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
                self._save_float_position()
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
        self._save_float_position()
        event.accept()

    def moveEvent(self, event):
        try:
            super().moveEvent(event)
        except AttributeError:
            pass
        # Save programmatic moves immediately; during a drag, the release
        # handler saves once instead of writing QSettings for every pixel.
        if (
            getattr(self, "_position_restore_complete", False)
            and getattr(self, "_float_position_shown", True)
            and not self._dragging
        ):
            self._save_float_position()

# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN WINDOW
# ═══════════════════════════════════════════════════════════════════════════════


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        _themes.CURRENT_THEME = settings.get("theme", "glass")
        self.setWindowTitle(APP_NAME)
        self._window_settings = QSettings("YTDLPro", "YouTube Downloader Pro")
        saved_language = self._window_settings.value("ui/language", "fr")
        self._ui_language = (
            "en" if str(saved_language).lower().startswith("en") else "fr"
        )
        app = QApplication.instance()
        if app is not None:
            app.setApplicationVersion(APP_VERSION)
        self.setMinimumSize(D("window_min_width"), D("window_min_height"))
        self.resize(D("window_width"), D("window_height"))
        self.setAcceptDrops(True)
        self._apply_theme(_themes.CURRENT_THEME)
        self._build()
        self._restore_window_geometry()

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

    def _restore_window_geometry(self):
        """Restore the last window geometry, or center the compact default."""
        restored = False
        geometry = self._window_settings.value("window/geometry")
        size = self._window_settings.value("window/size")
        position = self._window_settings.value("window/position")
        if geometry:
            try:
                restored = bool(self.restoreGeometry(geometry))
            except (AttributeError, RuntimeError, TypeError, ValueError):
                restored = False

        if restored:
            # saveGeometry()/restoreGeometry() include the native frame on
            # some platforms.  Reapply the explicit logical values so the
            # saved QPoint is not shifted by the frame width (notably at 125%
            # DPI).  Never overwrite a maximized or full-screen state.
            if not self.isMaximized() and not self.isFullScreen():
                try:
                    if size is not None:
                        self.resize(size)
                except (AttributeError, RuntimeError, TypeError, ValueError):
                    pass
                try:
                    if position is not None:
                        self.move(position)
                except (AttributeError, RuntimeError, TypeError, ValueError):
                    pass
        else:
            size_restored = False
            position_restored = False
            try:
                if size is not None:
                    self.resize(size)
                    size_restored = True
            except (AttributeError, RuntimeError, TypeError, ValueError):
                pass
            try:
                if position is not None:
                    self.move(position)
                    position_restored = True
            except (AttributeError, RuntimeError, TypeError, ValueError):
                pass
            if not size_restored and not position_restored:
                self.resize(D("window_width"), D("window_height"))
            if not position_restored:
                self._center_window()
        self._constrain_window_to_screen()

    def _window_screen(self):
        """Return the screen containing the window, with a safe fallback."""
        try:
            screen = QApplication.screenAt(self.frameGeometry().center())
            if screen is not None:
                return screen
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass
        try:
            return QApplication.primaryScreen()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def _center_window(self):
        screen = self._window_screen()
        available = screen.availableGeometry() if screen is not None else None
        if available is None:
            return
        x = available.x() + (available.width() - self.width()) // 2
        y = available.y() + (available.height() - self.height()) // 2
        self.move(x, y)

    def _constrain_window_to_screen(self):
        try:
            screen = self._window_screen()
            available = screen.availableGeometry() if screen is not None else None
            if available is None:
                return
            x = self.x()
            y = self.y()
            # Do not destroy a user's saved position merely because a small
            # screen cannot contain the whole window.  Clamp axes that fit;
            # leave an oversized window's coordinate untouched instead.
            if self.width() <= available.width():
                max_x = available.x() + available.width() - self.width()
                x = max(available.x(), min(x, max_x))
            if self.height() <= available.height():
                max_y = available.y() + available.height() - self.height()
                y = max(available.y(), min(y, max_y))
            if x != self.x() or y != self.y():
                self.move(x, y)
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

    def _save_window_geometry(self):
        try:
            self._window_settings.setValue("window/geometry", self.saveGeometry())
            self._window_settings.setValue("window/size", self.size())
            self._window_settings.setValue("window/position", self.pos())
            self._window_settings.sync()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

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
                                   QSystemTrayIcon.MessageIcon.Information, D("tray_notification_duration"))
        if settings.get("open_folder_after") and path:
            folder = Path(path).parent if Path(path).is_file() else Path(path)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _apply_theme(self, theme_key: str):
        _themes.CURRENT_THEME = theme_key
        family = load_inter_font()
        app = QApplication.instance()
        font = app.font()
        font.setFamily(family)
        font.setPixelSize(D("font_size_body"))
        app.setFont(font)
        # Qt widgets that are intentionally transparent still need a dark
        # native palette.  This avoids a white scroll viewport without adding
        # the forbidden global ``QWidget { background: ... }`` QSS rule.
        palette = app.palette()
        for role, key in (
            (QPalette.ColorRole.Window, "background"),
            (QPalette.ColorRole.WindowText, "text"),
            (QPalette.ColorRole.Base, "background"),
            (QPalette.ColorRole.AlternateBase, "card"),
            (QPalette.ColorRole.Text, "text"),
            (QPalette.ColorRole.Button, "surface"),
            (QPalette.ColorRole.ButtonText, "text"),
            (QPalette.ColorRole.Highlight, "accent"),
            (QPalette.ColorRole.HighlightedText, "on_accent"),
            (QPalette.ColorRole.ToolTipBase, "card"),
            (QPalette.ColorRole.ToolTipText, "text"),
        ):
            palette.setColor(role, QColor(T(key)))
        app.setPalette(palette)
        if theme_key == "glass":
            # Use the checked-in design artifact at runtime.  Legacy palettes
            # still use their compatibility generator.
            app.setStyleSheet(load_stylesheet(family))
        else:
            app.setStyleSheet(build_stylesheet(theme_key, family))
        refresh_theme_icons()
        tray = getattr(self, "_tray", None)
        if tray is not None:
            refresh_icon(tray)

    def _build(self):
        central = QWidget()
        central.setObjectName("main_central")
        self.setCentralWidget(central)
        outer_v = make_vbox(central, margins=0, spacing=0)

        # The header is the only navigation chrome in the redesigned main
        # window.  The floating window and all page managers remain intact.
        self._header = MainHeader(
            navigate=self._navigate,
            show_tools=self._show_tools,
            show_settings=lambda: self._navigate("settings"),
            language=self._ui_language,
        )
        self._header.language_selected.connect(self._change_ui_language)
        outer_v.addWidget(self._header)
        self._nav_btns = self._header.nav_buttons
        self._nav_icons = self._header.nav_icons
        self._nav_labels = self._header.nav_labels
        self._nav_shortcuts = self._header.nav_shortcuts
        self._nav_items = [
            (pid, icon, label, shortcut)
            for pid, label, icon, shortcut in NAV_ITEMS
        ]
        self._plus_button = None
        self._sidebar_collapse_button = None

        self._banner_container = make_vbox()
        self._banner_container.setContentsMargins(0, 0, 0, 0)
        self._banner_container.setSpacing(0)
        outer_v.addLayout(self._banner_container)
        self._build_dependency_banners()

        self._stack = QStackedWidget()
        self._stack.setObjectName("main_stack")
        # Let each existing page's scrolling area handle overflow instead of
        # letting the largest page force the main window to grow.
        self._stack.setMinimumSize(0, 0)
        self._stack.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored,
        )

        settings_page = SettingsPage(on_theme_change=self._on_theme_change)
        self._pages = {
            "start":    StartPage(),
            "pending":  PendingPage(),
            "queue":    QueuePage(),
            "tools":    ToolsPage(
                actions={
                    "batch": self._open_batch_import,
                    "profile": self._open_profile,
                    "history": lambda: self._navigate("history"),
                    "float_window": self._toggle_float,
                    "health": self._show_health_check,
                    "shortcuts": self._show_shortcuts,
                    "settings": lambda: self._navigate("settings"),
                    "exit": self._on_exit,
                },
                language=self._ui_language,
            ),
            "history":  HistoryPage(),
            "settings": settings_page,
        }
        self._pages["start"].open_float_requested.connect(self._open_float_window)
        self._pages["start"].history_requested.connect(
            lambda: self._navigate("history")
        )
        for page in self._pages.values():
            page.setMinimumSize(0, 0)
            page.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored,
            )
            self._stack.addWidget(page)
        outer_v.addWidget(self._stack, 1)

        self._status_bar = MainStatusBar(language=self._ui_language)
        self.dl_status = self._status_bar.downloads_label
        self.speed_status = self._status_bar.speed_label
        self.link_status = self._status_bar.tasks_label
        outer_v.addWidget(self._status_bar)
        self._navigate("start")

    def _build_dependency_banners(self):
        # Keep dependency feedback visible without letting two long, wrapped
        # notices consume the small-window home layout.  The complete text,
        # including installation guidance, remains available in the tooltip.
        messages = []
        color = T("warning")
        if not check_ffmpeg():
            messages.append(
                "FFmpeg manquant — la fusion, la conversion MP3 et les miniatures "
                "peuvent échouer. Installez-le et ajoutez-le au PATH."
            )
            color = T("error")
        if not check_deno():
            messages.append(
                "Deno manquant — certains téléchargements YouTube peuvent échouer. "
                f"Installation : {install_hint_deno()}"
            )
        if messages:
            self._banner_container.addWidget(
                self._make_banner(" · ".join(messages), color)
            )

    def _make_banner(self, text: str, color: str) -> QWidget:
        return CompactBanner(text, color, self)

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
        QShortcut(QKeySequence("Ctrl+6"), self).activated.connect(self._show_tools)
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
        total = st["active"] + st["pending"] + st["paused"]
        if total == 0:
            return
        if QMessageBox.question(
                self, "Cancel All Downloads",
                f"Cancel {total} queued, paused, or active downloads?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            download_manager.cancel_all()

    def _show_tools(self):
        """Open the real Outils page (also used by Ctrl+6)."""
        self._navigate("tools")

    def _open_batch_import(self):
        self._navigate("start")
        self._pages["start"].show_batch_import_dialog()

    def _open_profile(self):
        self._navigate("start")
        self._pages["start"]._download_profile()

    def _change_ui_language(self, language: str):
        """Persist and apply the shell language without touching media settings."""
        self._ui_language = "en" if str(language).lower().startswith("en") else "fr"
        self._window_settings.setValue("ui/language", self._ui_language)
        self._window_settings.sync()
        self._header.set_language(self._ui_language)
        self._status_bar.set_language(self._ui_language)
        self._pages["tools"].set_language(self._ui_language)
        self._update_sidebar_status()

    def _show_more_menu(self, button):
        menu = QMenu(self)
        start_page = self._pages["start"]
        batch_action = menu.addAction("Import par lot")
        batch_action.triggered.connect(
            lambda: start_page.show_batch_import_dialog()
        )
        profile_action = menu.addAction("Profil Instagram…")
        profile_action.triggered.connect(
            lambda: start_page._download_profile()
        )
        menu.addSeparator()
        menu.addAction("Fenêtre flottante", self._toggle_float)
        menu.addAction("Contrôle de santé", self._show_health_check)
        menu.addAction("Raccourcis clavier", self._show_shortcuts)
        menu.addSeparator()
        menu.addAction("Quitter", self._on_exit)
        menu.exec(button.mapToGlobal(QPoint(0, button.height())))

    def _show_plus_menu(self, button):
        menu = QMenu(self)
        start_page = self._pages["start"]
        batch_action = menu.addAction("Batch import")
        batch_action.triggered.connect(
            lambda: start_page.show_batch_import_dialog()
        )
        profile_action = menu.addAction("Instagram profile")
        profile_action.triggered.connect(
            lambda: start_page._download_profile()
        )
        menu.exec(button.mapToGlobal(QPoint(0, button.height())))

    def _show_shortcuts(self):
        overlay = ShortcutOverlay(self)
        overlay.exec()

    def _navigate(self, page_id: str):
        page = self._pages[page_id]
        self._stack.setCurrentWidget(page)
        if page_id in {"start", "history", "pending", "queue", "tools"}:
            page.refresh()
        self._header.set_active(page_id if page_id in self._nav_btns else "")
        self._header.set_settings_active(page_id == "settings")

    def _on_theme_change(self, theme_key: str):
        self._apply_theme(theme_key)

    def _update_sidebar_status(self):
        """Refresh real queue/download values in the 30 px status strip.

        The historical method name is retained for existing signal callers,
        but there is no sidebar anymore.  Status updates must never replace
        the active navigation label with a count or truncate its text.
        """
        try:
            lc = link_queue.counts()
            ds = download_manager.stats()
            items = download_manager.get_all()
        except Exception:
            return

        active_items = [
            item for item in items
            if item.status in ("downloading", "processing")
        ]
        speeds = list(dict.fromkeys(
            str(item.speed) for item in active_items if item.speed
        ))
        speed = " · ".join(speeds) if speeds else "—"
        language = getattr(self._status_bar, "_language", "fr")
        download_tasks = ds["active"] + ds["pending"] + ds["paused"]
        # Failed links are a review category, not an active task.  Keep the
        # status strip focused on work that still needs attention.
        link_tasks = lc["pending"] + lc["available"]
        if language == "en":
            downloads_full = (
                f"Downloads: {ds['active']} active · {ds['pending']} queued · "
                f"{ds['paused']} paused"
            )
            downloads = f"Downloads: {ds['active']} active · {ds['pending']} queued"
            speed_text = f"Speed: {speed}"
            tasks = f"Tasks: {download_tasks} DL / {link_tasks} links"
        else:
            downloads_full = (
                f"Téléchargements : {ds['active']} actifs · {ds['pending']} en file · "
                f"{ds['paused']} en pause"
            )
            downloads = f"Téléchargements : {ds['active']} actifs · {ds['pending']} en file"
            speed_text = f"Vitesse : {speed}"
            tasks = f"Tâches : {download_tasks} DL / {link_tasks} liens"
        self._status_bar.set_values(downloads, speed_text, tasks)
        # The complete paused count and any elided text remain available on
        # hover without sacrificing the one-line 30 px status strip.
        self.dl_status.setToolTip(downloads_full)

        available = lc["available"]
        pending_links = lc["pending"]
        if language == "en":
            pending_tooltip = (
                f"{self._nav_labels['pending']} — {available} ready, "
                f"{pending_links} processing"
            )
        else:
            pending_tooltip = (
                f"{self._nav_labels['pending']} — {available} prêt(s), "
                f"{pending_links} en analyse"
            )
        self._header.set_nav_tooltip("pending", pending_tooltip)
        queue_count = ds["active"] + ds["pending"] + ds["paused"]
        self._header.set_nav_tooltip(
            "queue", f"{self._nav_labels['queue']} — {queue_count} tâche(s)"
            if language != "en"
            else f"{self._nav_labels['queue']} — {queue_count} task(s)"
        )

    def _show_health_check(self):
        from .startup_check import HealthCheckDialog

        dialog = HealthCheckDialog(
            self, launch_callback=self._focus_main_window, auto_launch=False)
        self._health_check_dialog = dialog
        dialog.exec()
        self._health_check_dialog = None

    def _focus_main_window(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def _open_float_window(self):
        float_win = getattr(self, "_float_win", None)
        if float_win is None:
            return
        float_win._ensure_float_position()
        float_win.show()
        float_win.raise_()
        float_win.activateWindow()

    def _toggle_float(self):
        float_win = getattr(self, "_float_win", None)
        if float_win is None:
            return
        # A window can be visible in Qt while its saved position is on a
        # disconnected screen.  In that case, reveal it instead of hiding it.
        if (
            float_win.isVisible()
            and float_win._float_screen_at(float_win.pos()) is not None
        ):
            float_win.hide()
        else:
            self._open_float_window()

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self._tray = QSystemTrayIcon(self)
        set_qicon(self._tray, "download", D("icon_medium"), T("accent"))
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
        self._save_window_geometry()
        st = download_manager.stats()
        total = st["active"] + st["pending"] + st["paused"]
        if total > 0:
            ans = QMessageBox.question(
                self, "Exit",
                f"{total} download(s) queued, paused, or in progress. Exit anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                return
        download_manager.shutdown()
        if hasattr(self, "_float_win"):
            self._float_win.close()
            self._float_win.deleteLater()
        if hasattr(self, "_tray"):
            self._tray.hide()
        QApplication.quit()

    def closeEvent(self, e):
        self._save_window_geometry()
        e.ignore()
        self.hide()
        if hasattr(self, "_tray"):
            self._tray.showMessage(
                "YouTube Downloader Pro",
                "Running in the background — float window stays active.",
                QSystemTrayIcon.MessageIcon.Information, D("tray_close_notification_duration"))
