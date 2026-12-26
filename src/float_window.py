import uuid
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QEvent, Qt, QPoint, QRect, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QBrush, QColor, QDesktopServices, QDragEnterEvent, QDropEvent, QIcon,
    QKeySequence, QPainter, QPen, QPixmap, QShortcut,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar,
    QPushButton, QRadioButton, QScrollArea, QStackedWidget, QSystemTrayIcon,
    QVBoxLayout, QWidget,
)

from . import themes as _themes
from .app_utils import check_deno, check_ffmpeg, install_hint_deno
from .dialogs.playlist_dialog import PlaylistDialog
from .dialogs.shortcut_overlay import ShortcutOverlay
from .download_manager import DLItem, download_manager
from .link_queue import LinkItem, LinkStatus, link_queue
from .pages import HistoryPage, PendingPage, QueuePage, SettingsPage, StartPage
from .quick_window_pages import (
    PinterestOptionsContent, QuickBatchContent, QuickCategoryContent,
    QuickMainContent, QuickOptionsContent,
)
from .settings_history import build_config, config_for_link, settings
from .themes import T, build_stylesheet
from .ui_helpers import make_btn, make_label, sep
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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12); layout.setSpacing(8)

        header = QFrame()
        header.setObjectName("quick_header")
        hdr = QHBoxLayout(header)
        hdr.addWidget(make_label("📥 DOWNLOADER PRO", bold=True, color=T("text2")))
        hdr.addStretch()
        layout.addWidget(header)

        self._url_edit = QLineEdit()
        self._url_edit.setObjectName("url_bar")
        self._url_edit.setPlaceholderText("Paste a supported media URL and press Enter…")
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
        if is_instagram_profile_url(url):
            self._set_status("ℹ Use the Instagram profile action instead", T("info"))
        elif validate_url(url):
            self._url_edit.clear()
            self._set_status("✓ Added", T("success"))
            self.url_submitted.emit(url)
        else:
            self._set_status("⚠ Not a valid supported media URL", T("warning"))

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

        header = QFrame()
        header.setObjectName("quick_header")
        hdr = QHBoxLayout(header)
        status_color = T("playlist") if self._item.is_playlist else T("success")
        status_text  = "📋 PLAYLIST" if self._item.is_playlist else "▶ VIDEO READY"
        hdr.addWidget(make_label(status_text, bold=True, color=status_color))
        hdr.addStretch()
        close_btn = make_btn(
            "✕", "btn_icon",
            callback=lambda _checked=False: self.collapse_requested.emit(),
        )
        close_btn.setFixedSize(24, 24); hdr.addWidget(close_btn)
        layout.addWidget(header)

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

        header = QFrame()
        header.setObjectName("quick_header")
        hdr = QHBoxLayout(header)
        hdr.addWidget(make_label("⬇ DOWNLOADS IN PROGRESS", bold=True, size=11, color=T("accent")))
        hdr.addStretch()
        close_btn = make_btn(
            "✕", "btn_icon",
            callback=lambda _checked=False: self.parent()._switch_to_mini(),
        )
        close_btn.setFixedSize(24, 24)
        hdr.addWidget(close_btn)
        layout.addWidget(header)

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
        self._mode = "mini"
        self._current_category: Optional[str] = None
        self._batch_primary: Optional[LinkItem] = None
        self._batch_config: dict = {}
        self._pending_next = False
        self._toast_window = None
        self._toast_timer = None

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(4, 4, 4, 4)
        self._root_layout.setSpacing(0)

        self._show_video_signal.connect(self._do_show_video,
                                        Qt.ConnectionType.QueuedConnection)

        # Keep the signal-based detection and a polling fallback. The latter
        # also works on window systems where clipboard change signals are
        # not delivered while another application owns the clipboard.
        QApplication.clipboard().dataChanged.connect(self._on_clipboard_changed)
        self._clipboard_timer = QTimer(self)
        self._clipboard_timer.timeout.connect(self._on_clipboard_changed)
        self._clipboard_timer.start(800)

        link_queue.updated.connect(self._on_queue_update,
                                   Qt.ConnectionType.QueuedConnection)
        download_manager.updated.connect(self._on_dl_update,
                                         Qt.ConnectionType.QueuedConnection)

        self._switch_to_mini()

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(
            screen.center().x() - self.sizeHint().width() // 2,
            screen.top() + 60,
        )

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
            self._content_widget._set_status(f"⬇️ {active} téléchargement(s) en cours", T("info"))
        else:
            self._content_widget._set_status("", T("text2"))

    def _resize_to_content(self):
        self.adjustSize()
        hint = self.sizeHint()
        panel_width = {
            "mini": 420, "category": 420, "options": 450, "batch": 430,
        }.get(self._mode)
        if panel_width is None:
            self.setFixedSize(hint)
        else:
            self.setFixedSize(panel_width, hint.height())

    def _replace_content(self, new_widget: QWidget):
        if self._content_widget is not None:
            self._root_layout.removeWidget(self._content_widget)
            self._content_widget.hide()
            self._content_widget.deleteLater()
            self._content_widget = None
        self._content_widget = new_widget
        self._root_layout.addWidget(new_widget)
        for header in new_widget.findChildren(QFrame):
            if header.objectName() != "quick_header":
                continue
            for widget in [header, *header.findChildren(QWidget)]:
                if isinstance(widget, QPushButton):
                    continue
                widget.setProperty("_quick_drag_handle", True)
                widget.installEventFilter(self)
        new_widget.show()
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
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
        self._replace_content(panel)

    def _switch_to_downloads(self):
        self._mode = "downloads"
        self._current_link = None
        self._current_category = None
        self._batch_primary = None
        self._batch_config = {}
        panel = _DownloadsContent(self)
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

        QTimer.singleShot(50, show_next)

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
            self._toast(f"↓  {title[:32]}")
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
        self._toast(f"↓  {count} download(s) added")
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
            self._toast(f"↓  {count} Pinterest pin(s) added")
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
        self._toast(f"↓  {count} download(s) added")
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
        toast.setObjectName("float_win")
        toast.setFixedSize(260, 38)
        layout = QHBoxLayout(toast)
        layout.setContentsMargins(10, 6, 10, 6)
        label = make_label(text, bold=True, color="white")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
        toast.setStyleSheet(f"background:{color or T('success')}; border-radius:7px;")
        geometry = self.frameGeometry()
        toast.move(
            geometry.x() + (geometry.width() - toast.width()) // 2,
            geometry.y() + geometry.height() + 6,
        )
        self._toast_window = toast
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(
            lambda current=toast: self._dismiss_toast(current)
        )
        toast.show()
        self._toast_timer.start(1800)

    def showEvent(self, event):
        super().showEvent(event)
        timer = getattr(self, "_clipboard_timer", None)
        if timer is not None and not timer.isActive():
            timer.start(800)

    def closeEvent(self, event):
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

# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN WINDOW
# ═══════════════════════════════════════════════════════════════════════════════


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        _themes.CURRENT_THEME = settings.get("theme", "obsidian")
        self.setWindowTitle("YouTube Downloader Pro")
        self.setMinimumSize(880, 600)
        self.resize(1080, 700)
        self.setAcceptDrops(True)
        self._apply_theme(_themes.CURRENT_THEME)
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
        _themes.CURRENT_THEME = theme_key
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
        self._pages["start"].open_float_requested.connect(self._open_float_window)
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

        health_btn = make_btn(
            "✓  Health Check", "btn_secondary",
            callback=lambda _checked=False: self._show_health_check(),)
        health_btn.setFixedHeight(36)
        sb_layout.addWidget(health_btn)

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
                "⚠ Deno runtime not found — some YouTube downloads may fail. "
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
        total = st["active"] + st["pending"] + st["paused"]
        if total == 0:
            return
        if QMessageBox.question(
                self, "Cancel All Downloads",
                f"Cancel {total} queued, paused, or active downloads?",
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
            nav_text = "  ⏳  Pending Links" + (f" ({av})" if av else "")
            self._nav_btns["pending"].setText(nav_text)

            ds = download_manager.stats()
            if ds["active"] > 0:
                self.dl_status.setText(f"Downloads: {ds['active']} active")
                self.dl_status.setStyleSheet(f"color: {T('accent')};")
                nav_text = f"  ⬇️  Download Queue ({ds['active']})"
            elif ds["pending"] > 0 or ds["paused"] > 0:
                states = []
                if ds["pending"]:
                    states.append(f"{ds['pending']} queued")
                if ds["paused"]:
                    states.append(f"{ds['paused']} paused")
                self.dl_status.setText("Downloads: " + ", ".join(states))
                self.dl_status.setStyleSheet(f"color: {T('warning')};")
                nav_text = f"  ⬇️  Download Queue ({ds['pending'] + ds['paused']})"
            else:
                self.dl_status.setText("Downloads: Ready")
                self.dl_status.setStyleSheet(f"color: {T('success')};")
                nav_text = "  ⬇️  Download Queue"
            self._nav_btns["queue"].setText(nav_text)
        except Exception:
            pass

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
        float_win.show()
        float_win.raise_()
        float_win.activateWindow()

    def _toggle_float(self):
        float_win = getattr(self, "_float_win", None)
        if float_win is not None and float_win.isVisible():
            float_win.hide()
        else:
            self._open_float_window()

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
        e.ignore()
        self.hide()
        if hasattr(self, "_tray"):
            self._tray.showMessage(
                "YouTube Downloader Pro",
                "Running in the background — float window stays active.",
                QSystemTrayIcon.MessageIcon.Information, 3000)
