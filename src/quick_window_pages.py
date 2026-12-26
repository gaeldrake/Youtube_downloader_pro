"""Qt pages used by the floating quick-download window.

The original Tkinter reference exposes a compact, category-driven quick
window.  These widgets keep that workflow while using the application's
existing PySide managers and download configuration.
"""

from typing import Dict, List

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLineEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from .link_queue import LinkItem, LinkStatus, link_queue
from .settings_history import build_config, settings
from .themes import T
from .ui_helpers import empty_state, make_btn, make_label, sep
from .utils import (
    AUDIO_FORMATS, AUDIO_QUALITIES, VIDEO_FORMATS, VIDEO_QUALITIES,
    fmt_dur, fmt_views, get_available_audio_languages,
    get_available_video_qualities, is_facebook_url, is_instagram_profile_url,
    is_instagram_url, is_pinterest_url, validate_url,
)


def _clear_layout(layout: QVBoxLayout):
    while layout.count():
        entry = layout.takeAt(0)
        widget = entry.widget()
        if widget is not None:
            widget.deleteLater()


def _header(
    title: str,
    back_callback=None,
    main_callback=None,
    close_callback=None,
    downloads_callback=None,
    title_color=None,
) -> QFrame:
    header = QFrame()
    header.setObjectName("quick_header")
    layout = QHBoxLayout(header)
    layout.setContentsMargins(14, 10, 10, 6)
    layout.setSpacing(4)
    layout.addWidget(make_label(title, bold=True, color=title_color or T("text0")))
    layout.addStretch()
    for text, callback in (
        ("DOWNLOADS", downloads_callback),
        ("MAIN", main_callback),
        ("← BACK", back_callback),
        ("✕", close_callback),
    ):
        if callback is None:
            continue
        button = make_btn(
            text, "btn_icon",
            callback=lambda _checked=False, cb=callback: cb(),
        )
        button.setFixedHeight(26)
        layout.addWidget(button)
    return header


def _status_style(color: str, active: bool) -> str:
    if active:
        return (
            f"background:{color}; color:white; border:none; "
            "border-radius:6px; padding:8px; font-weight:700;"
        )
    return (
        f"background:{T('bg3')}; color:{T('text3')}; border:1px solid {T('border')}; "
        "border-radius:6px; padding:8px;"
    )


class QuickMainContent(QFrame):
    url_submitted = Signal(str)
    category_requested = Signal(str)
    main_requested = Signal()
    close_requested = Signal()
    downloads_requested = Signal()
    auto_download_toggled = Signal(bool)

    def __init__(self, parent=None, queue=None):
        super().__init__(parent)
        self.setObjectName("float_win")
        self._queue = queue if queue is not None else link_queue
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 8)
        layout.setSpacing(8)
        layout.addWidget(_header(
            "DOWNLOADER PRO",
            main_callback=self.main_requested.emit,
            close_callback=self.close_requested.emit,
            downloads_callback=self.downloads_requested.emit,
        ))

        self._url_edit = QLineEdit()
        self._url_edit.setObjectName("url_bar")
        self._url_edit.setPlaceholderText("Paste a YouTube, Pinterest, Facebook or Instagram media URL…")
        self._url_edit.setFixedHeight(38)
        self._url_edit.returnPressed.connect(self._submit)
        layout.addWidget(self._url_edit)

        self._auto_download_button = QPushButton("⚡ Auto-download: OFF")
        self._auto_download_button.setObjectName("auto_download_button")
        self._auto_download_button.setCheckable(True)
        self._auto_download_button.setFixedHeight(32)
        self._auto_download_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._auto_download_button.setToolTip(
            "Automatically download a supported single-media URL when it is copied. "
            "Playlists remain manual."
        )
        self._auto_download_button.toggled.connect(self._on_auto_download_toggled)
        layout.addWidget(self._auto_download_button)
        self._update_auto_download_button(False)

        self._status = make_label("", color=T("text2"))
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._status)
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(lambda: self._status.setText(""))

        row = QHBoxLayout()
        row.setSpacing(5)
        self._category_buttons: Dict[str, QPushButton] = {}
        for key, label, color in (
            ("available", "Available", T("success")),
            ("pending", "Pending", T("warning")),
            ("failed", "Failed", T("error")),
        ):
            button = QPushButton(f"{label}  0")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _, view=key: self.category_requested.emit(view))
            self._category_buttons[key] = button
            row.addWidget(button)
        layout.addLayout(row)
        self.refresh()

    def _update_auto_download_button(self, enabled: bool):
        enabled = bool(enabled)
        self._auto_download_button.setText(
            f"⚡ Auto-download: {'ON' if enabled else 'OFF'}"
        )
        self._auto_download_button.setStyleSheet(
            f"background:{T('success') if enabled else T('bg3')}; "
            f"color:{'#ffffff' if enabled else T('text1')}; "
            f"border:1px solid {T('border')}; border-radius:8px; "
            "padding:6px; font-weight:700;"
        )

    def _on_auto_download_toggled(self, enabled: bool):
        enabled = bool(enabled)
        self._update_auto_download_button(enabled)
        self.auto_download_toggled.emit(enabled)

    def set_auto_download(self, enabled: bool):
        """Synchronize the button without emitting a second toggle signal."""
        enabled = bool(enabled)
        self._auto_download_button.blockSignals(True)
        self._auto_download_button.setChecked(enabled)
        self._auto_download_button.blockSignals(False)
        self._update_auto_download_button(enabled)

    def _submit(self):
        url = self._url_edit.text().strip()
        if not url:
            return
        if is_instagram_profile_url(url):
            self._set_status("ℹ Profile URLs are not media; use the profile action", T("info"))
            return
        if not validate_url(url):
            self._set_status("⚠ Not a valid supported media URL", T("warning"))
            return
        self._url_edit.clear()
        self._set_status("✓ Added to the queue", T("success"))
        self.url_submitted.emit(url)

    def _set_status(self, message: str, color: str):
        self._status_timer.stop()
        self._status.setText(message)
        self._status.setStyleSheet(f"color:{color};")
        if message:
            self._status_timer.start(2500)

    def set_url(self, url: str):
        self._url_edit.setText(url)

    def refresh(self):
        counts = self._queue.counts()
        for key, button in self._category_buttons.items():
            count = counts.get(key, 0)
            label = key.capitalize()
            button.setText(f"{label}  {count}")
            color = {
                "available": T("success"),
                "pending": T("warning"),
                "failed": T("error"),
            }[key]
            button.setStyleSheet(_status_style(color, count > 0))


class QuickCategoryContent(QFrame):
    select_requested = Signal(object)
    retry_requested = Signal(str)
    remove_requested = Signal(str)
    back_requested = Signal()
    main_requested = Signal()
    close_requested = Signal()

    def __init__(self, category: str, items: List[LinkItem], parent=None):
        super().__init__(parent)
        self.setObjectName("float_win")
        self.category = category
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 8)
        layout.setSpacing(6)
        category_color = {
            "available": T("success"), "pending": T("warning"),
            "failed": T("error"),
        }.get(category, T("text2"))
        layout.addWidget(_header(
            category.upper(),
            back_callback=self.back_requested.emit,
            main_callback=self.main_requested.emit,
            close_callback=self.close_requested.emit,
            title_color=category_color,
        ))
        layout.addWidget(sep())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setMinimumHeight(150)
        self.scroll.setMaximumHeight(500)
        self.content = QWidget()
        self.list_layout = QVBoxLayout(self.content)
        self.list_layout.setContentsMargins(4, 4, 4, 4)
        self.list_layout.setSpacing(5)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll)
        self.set_items(items)

    def set_items(self, items: List[LinkItem]):
        _clear_layout(self.list_layout)
        if not items:
            messages = {
                "available": ("✓", "No available media", "Copy a supported media URL to add one"),
                "pending": ("⟳", "No links being processed", ""),
                "failed": ("✕", "No failed links", ""),
            }
            icon, title, subtitle = messages.get(
                self.category, ("○", "Empty", "")
            )
            self.list_layout.addWidget(empty_state(icon, title, subtitle))
            return
        for item in items:
            self.list_layout.addWidget(self._make_card(item))

    def _make_card(self, item: LinkItem) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        row = QHBoxLayout(card)
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(8)

        color = {
            LinkStatus.PENDING: T("text3"),
            LinkStatus.PROCESSING: T("warning"),
            LinkStatus.AVAILABLE: T("success"),
            LinkStatus.FAILED: T("error"),
        }.get(item.status, T("text3"))
        stripe = QFrame()
        stripe.setFixedWidth(4)
        stripe.setStyleSheet(f"background:{color}; border-radius:2px;")
        row.addWidget(stripe)

        info = QVBoxLayout()
        info.setSpacing(2)
        title = item.title or f"Loading… ({item.video_id[:8]})"
        title_label = make_label(title, bold=True, color=T("text0"))
        title_label.setToolTip(item.title or title)
        if len(title) > 34:
            title_label.setText(title[:31] + "…")
        info.addWidget(title_label)
        if item.status == LinkStatus.AVAILABLE:
            if item.is_playlist and is_pinterest_url(item.url):
                meta = f"📋 Board  |  {item.playlist_count} pins"
            elif (item.video_info or {}).get("media_type") == "image":
                meta = "🖼 Image"
            elif is_pinterest_url(item.url):
                meta = "📌 Pinterest video"
            elif is_facebook_url(item.url):
                meta = f"🎬 Facebook  |  {fmt_dur(item.duration)}  |  {fmt_views(item.views)} views"
            elif is_instagram_url(item.url):
                kind = (item.video_info or {}).get("kind") or "post"
                meta = f"📸 Instagram {kind}  |  {fmt_dur(item.duration)}  |  {fmt_views(item.views)} views"
            else:
                meta = f"{fmt_dur(item.duration)}  |  {fmt_views(item.views)} views"
            if item.channel and not (item.is_playlist and is_pinterest_url(item.url)):
                meta += f"  |  {item.channel[:24]}"
            info.addWidget(make_label(meta, color=T("text3")))
        elif item.status == LinkStatus.FAILED:
            error = item.error or "Unknown error"
            if len(error) > 45:
                error = error[:42] + "…"
            error_label = make_label(f"Error: {error}", color=T("error"))
            error_label.setWordWrap(True)
            info.addWidget(error_label)
        elif item.status == LinkStatus.PROCESSING:
            info.addWidget(make_label("Checking media information…", color=T("warning")))
        else:
            info.addWidget(make_label("Waiting in queue…", color=T("text3")))
        row.addLayout(info, 1)

        actions = QHBoxLayout()
        actions.setSpacing(4)
        if item.status == LinkStatus.AVAILABLE:
            select = make_btn("SELECT", "btn_primary", callback=lambda _, i=item: self.select_requested.emit(i))
            select.setFixedHeight(28)
            actions.addWidget(select)
        if item.status == LinkStatus.FAILED:
            retry = make_btn("RETRY", "btn_secondary", callback=lambda _, i=item: self.retry_requested.emit(i.video_id))
            retry.setFixedHeight(28)
            actions.addWidget(retry)
        remove = make_btn("✕", "btn_icon", callback=lambda _, i=item: self.remove_requested.emit(i.video_id))
        remove.setFixedSize(26, 26)
        actions.addWidget(remove)
        row.addLayout(actions)
        return card


class QuickOptionsContent(QFrame):
    download_requested = Signal(dict)
    batch_requested = Signal(dict)
    playlist_requested = Signal(object)
    back_requested = Signal()
    main_requested = Signal()
    close_requested = Signal()

    def __init__(self, item: LinkItem, other_count: int = 0, parent=None):
        super().__init__(parent)
        self.setObjectName("float_win")
        self.item = item
        self.other_count = max(0, int(other_count or 0))
        self._lang_combo = None
        self._clip_start_edit = None
        self._clip_end_edit = None
        self._other_label = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 10)
        layout.setSpacing(8)
        layout.addWidget(_header(
            "DOWNLOAD OPTIONS",
            back_callback=self.back_requested.emit,
            main_callback=self.main_requested.emit,
            close_callback=self.close_requested.emit,
        ))

        info = QFrame()
        info.setObjectName("card")
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(12, 10, 12, 10)
        title = item.title or "Unknown"
        if len(title) > 58:
            title = title[:55] + "…"
        title_label = make_label(title, bold=True, color=T("text0"))
        title_label.setWordWrap(True)
        title_label.setToolTip(item.title or title)
        info_layout.addWidget(title_label)
        if item.is_playlist:
            meta = f"Playlist  |  {item.playlist_count} videos"
        else:
            source = "Facebook  |  " if is_facebook_url(item.url) else ""
            if is_instagram_url(item.url):
                source = f"Instagram {(item.video_info or {}).get('kind', 'post')}  |  "
            meta = f"{source}{fmt_dur(item.duration)}  |  {fmt_views(item.views)} views"
            if item.channel:
                meta += f"  |  {item.channel[:28]}"
        info_layout.addWidget(make_label(meta, color=T("text3")))
        layout.addWidget(info)

        if item.is_playlist:
            playlist_button = make_btn(
                "Select & Download", "btn_primary",
                callback=lambda _checked=False: self.playlist_requested.emit(self.item),
            )
            playlist_button.setFixedHeight(40)
            layout.addWidget(playlist_button)
            return

        layout.addWidget(make_label("QUICK DOWNLOAD", "section_label"))
        quick_row = QHBoxLayout()
        video_button = make_btn(
            "VIDEO", "btn_primary", callback=lambda _checked=False: self._quick("video"))
        audio_button = make_btn(
            "AUDIO", "btn_secondary", callback=lambda _checked=False: self._quick("audio"))
        video_button.setStyleSheet(f"background:{T('video')}; color:white; border:none;")
        audio_button.setStyleSheet(f"background:{T('audio')}; color:white; border:none;")
        video_button.setFixedHeight(40)
        audio_button.setFixedHeight(40)
        quick_row.addWidget(video_button)
        quick_row.addWidget(audio_button)
        layout.addLayout(quick_row)
        if is_instagram_url(item.url):
            thumbnail_button = make_btn(
                "THUMBNAIL ONLY", "btn_secondary",
                callback=lambda _checked=False: self.download_requested.emit(
                    build_config("video", thumbnail_only=True)),
            )
            thumbnail_button.setFixedHeight(32)
            layout.addWidget(thumbnail_button)
        layout.addWidget(sep())

        self.video_quality = QComboBox()
        dynamic = get_available_video_qualities(item.video_info)
        if dynamic:
            for height, label in dynamic:
                self.video_quality.addItem(label, height)
            self.video_quality.addItem("Best Available", -1)
        else:
            self.video_quality.addItems(VIDEO_QUALITIES)
        self.video_quality.setCurrentText(settings.get("video_quality"))
        self.video_format = QComboBox()
        self.video_format.addItems(VIDEO_FORMATS)
        self.video_format.setCurrentText(settings.get("video_format"))
        video_download = make_btn(
            "Download Video", "btn_primary", callback=lambda _checked=False: self._custom("video"))
        video_download.setFixedHeight(34)
        layout.addWidget(make_label("Video Quality", color=T("video")))
        video_row = QHBoxLayout()
        video_row.addWidget(self.video_quality, 1)
        video_row.addWidget(make_label("Format:", color=T("text2")))
        video_row.addWidget(self.video_format)
        video_row.addWidget(video_download)
        layout.addLayout(video_row)

        layout.addWidget(sep())
        self.audio_quality = QComboBox()
        self.audio_quality.addItems(AUDIO_QUALITIES)
        self.audio_quality.setCurrentText(settings.get("audio_quality"))
        self.audio_format = QComboBox()
        self.audio_format.addItems(AUDIO_FORMATS)
        self.audio_format.setCurrentText(settings.get("audio_format"))
        audio_download = make_btn(
            "Download Audio", "btn_secondary", callback=lambda _checked=False: self._custom("audio"))
        audio_download.setFixedHeight(34)
        layout.addWidget(make_label("Audio Quality", color=T("audio")))
        audio_row = QHBoxLayout()
        audio_row.addWidget(self.audio_quality, 1)
        audio_row.addWidget(make_label("Format:", color=T("text2")))
        audio_row.addWidget(self.audio_format)
        audio_row.addWidget(audio_download)
        layout.addLayout(audio_row)

        languages = get_available_audio_languages(item.video_info)
        if languages:
            self._lang_combo = QComboBox()
            self._lang_combo.addItem("Auto (Settings priority)", "")
            for code in languages:
                self._lang_combo.addItem(code, code)
            lang_row = QHBoxLayout()
            lang_row.addWidget(make_label("Audio language", color=T("text2")))
            lang_row.addWidget(self._lang_combo, 1)
            layout.addLayout(lang_row)

        clip_row = QHBoxLayout()
        self._clip_start_edit = QLineEdit()
        self._clip_start_edit.setPlaceholderText("Clip start (0:00)")
        self._clip_end_edit = QLineEdit()
        self._clip_end_edit.setPlaceholderText("Clip end (end)")
        clip_row.addWidget(self._clip_start_edit)
        clip_row.addWidget(self._clip_end_edit)
        layout.addLayout(clip_row)

        other_label = make_label(
            f"{self.other_count} other available video(s) can be selected in the next step.",
            color=T("text3"),
        )
        other_label.setWordWrap(True)
        other_label.setVisible(self.other_count > 0)
        self._other_label = other_label
        layout.addWidget(other_label)

    def set_other_count(self, count: int):
        self.other_count = max(0, int(count or 0))
        if self._other_label is not None:
            self._other_label.setVisible(count > 0)
            self._other_label.setText(
                f"{count} other available video(s) can be selected in the next step."
            )

    def _request(self, config: dict):
        if self.other_count:
            self.batch_requested.emit(config)
        else:
            self.download_requested.emit(config)

    def _quick(self, dl_type: str):
        self._request(build_config(dl_type))

    def _custom(self, dl_type: str):
        if dl_type == "audio":
            quality = self.audio_quality.currentText()
            fmt = self.audio_format.currentText()
        else:
            quality = self.video_quality.currentText()
            fmt = self.video_format.currentText()
        overrides = {}
        if self._lang_combo is not None:
            overrides["audio_lang"] = self._lang_combo.currentData() or ""
        if self._clip_start_edit is not None:
            overrides["clip_start"] = self._clip_start_edit.text().strip()
            overrides["clip_end"] = self._clip_end_edit.text().strip()
        self._request(build_config(dl_type, quality=quality, fmt=fmt, **overrides))


class PinterestOptionsContent(QFrame):
    """Options for a resolved Pinterest pin, including image-only pins."""

    download_requested = Signal(dict)
    batch_requested = Signal(dict)
    playlist_requested = Signal(object)
    back_requested = Signal()
    main_requested = Signal()
    close_requested = Signal()

    def __init__(self, item: LinkItem, other_count: int = 0, parent=None):
        super().__init__(parent)
        self.item = item
        self.other_count = max(0, int(other_count or 0))
        self.setObjectName("float_win")
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 10)
        layout.setSpacing(8)
        layout.addWidget(_header(
            "PINTEREST OPTIONS",
            back_callback=self.back_requested.emit,
            main_callback=self.main_requested.emit,
            close_callback=self.close_requested.emit,
        ))

        video_info = self.item.video_info or {}
        data = video_info.get("pinterest", {}) or {}
        videos = data.get("videos", []) or []
        images = data.get("images", []) or []
        media_type = video_info.get("media_type", "")
        info = QFrame()
        info.setObjectName("card")
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(12, 10, 12, 10)
        title = self.item.title or "Pinterest pin"
        title_label = make_label(title[:70] + ("…" if len(title) > 70 else ""), bold=True)
        title_label.setWordWrap(True)
        info_layout.addWidget(title_label)
        meta = "📌 Pinterest"
        if self.item.is_playlist or video_info.get("entries"):
            meta += f"  ·  Board ({self.item.playlist_count} pins)"
        elif media_type == "image" or (not videos and images):
            meta += "  ·  Image"
        elif videos:
            meta += f"  ·  Video ({len(videos)} quality option(s))"
        if self.item.channel:
            meta += f"  ·  {self.item.channel[:28]}"
        info_layout.addWidget(make_label(meta, color=T("text3")))
        layout.addWidget(info)

        if self.item.is_playlist or video_info.get("entries"):
            layout.addWidget(make_label(
                f"{self.item.playlist_count} public pins found. Select the pins to download.",
                color=T("text3")))
            board_button = make_btn(
                "Select & Download Pins", "btn_primary",
                callback=lambda _checked=False: self.playlist_requested.emit(self.item))
            board_button.setFixedHeight(40)
            layout.addWidget(board_button)
            return

        if videos:
            layout.addWidget(make_label("VIDEO", "section_label"))
            self.video_quality = QComboBox()
            self.video_quality.addItems([*VIDEO_QUALITIES, "Worst Available"])
            self.video_quality.setCurrentText(settings.get("video_quality"))
            self.video_format = QComboBox()
            self.video_format.addItems([*VIDEO_FORMATS, "GIF"])
            self.video_format.setCurrentText(settings.get("video_format"))
            video_row = QHBoxLayout()
            video_row.addWidget(self.video_quality, 1)
            video_row.addWidget(self.video_format)
            video_button = make_btn(
                "Download Video", "btn_primary", callback=lambda _checked=False: self._video())
            video_button.setFixedHeight(34)
            video_row.addWidget(video_button)
            layout.addLayout(video_row)

            layout.addWidget(make_label("AUDIO", "section_label"))
            self.audio_quality = QComboBox()
            self.audio_quality.addItems(AUDIO_QUALITIES)
            self.audio_quality.setCurrentText(settings.get("audio_quality"))
            self.audio_format = QComboBox()
            self.audio_format.addItems(AUDIO_FORMATS)
            self.audio_format.setCurrentText(settings.get("audio_format"))
            audio_row = QHBoxLayout()
            audio_row.addWidget(self.audio_quality, 1)
            audio_row.addWidget(self.audio_format)
            audio_button = make_btn(
                "Audio Only", "btn_secondary", callback=lambda _checked=False: self._audio())
            audio_button.setFixedHeight(34)
            audio_row.addWidget(audio_button)
            layout.addLayout(audio_row)

        if images:
            image_button = make_btn(
                "Download Image", "btn_secondary", callback=lambda _checked=False: self._image())
            image_button.setFixedHeight(38)
            layout.addWidget(image_button)
        if not videos and not images:
            layout.addWidget(make_label("No public media was found for this pin.", color=T("error")))

        self._other_label = make_label("", color=T("text3"))
        self._other_label.setWordWrap(True)
        layout.addWidget(self._other_label)
        self.set_other_count(self.other_count)

    def set_other_count(self, count: int):
        self.other_count = max(0, int(count or 0))
        if hasattr(self, "_other_label"):
            self._other_label.setVisible(self.other_count > 0)
            self._other_label.setText(
                f"{self.other_count} other available item(s) can be selected in the next step.")

    def _request(self, config: dict):
        if self.other_count:
            self.batch_requested.emit(config)
        else:
            self.download_requested.emit(config)

    def _video(self):
        self._request(build_config(
            "video", quality=self.video_quality.currentText(),
            fmt=self.video_format.currentText().lower()))

    def _audio(self):
        self._request(build_config(
            "audio", quality=self.audio_quality.currentText(),
            fmt=self.audio_format.currentText().lower()))

    def _image(self):
        self._request(build_config("image"))


class QuickBatchContent(QFrame):
    apply_requested = Signal(list)
    only_requested = Signal()
    back_requested = Signal()
    main_requested = Signal()
    close_requested = Signal()

    def __init__(self, primary: LinkItem, others: List[LinkItem], config: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("float_win")
        self.primary = primary
        self.others = list(others)
        self.config = dict(config)
        self._checks: List[tuple] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 10)
        layout.setSpacing(8)
        pinterest_batch = is_pinterest_url(primary.url)
        layout.addWidget(_header(
            "APPLY TO MORE MEDIA?" if pinterest_batch else "APPLY TO MORE VIDEOS?",
            back_callback=self.back_requested.emit,
            main_callback=self.main_requested.emit,
            close_callback=self.close_requested.emit,
        ))

        summary = QFrame()
        summary.setObjectName("card")
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(12, 10, 12, 10)
        title = primary.title or "Unknown"
        summary_title = make_label(f"Downloading: {title[:48]}", bold=True)
        summary_title.setWordWrap(True)
        summary_title.setToolTip(title)
        summary_layout.addWidget(summary_title)
        summary_layout.addWidget(make_label(
            f"{(config.get('type') or 'video').upper()}  ·  {config.get('quality') or ''}  ·  "
            f"{(config.get('format') or '').upper()}",
            color=(T("video") if (config.get("type") or "video") == "video"
                   else T("audio") if config.get("type") == "audio" else T("info")),
        ))
        layout.addWidget(summary)
        layout.addWidget(make_label(
            "Select other compatible media to download with these same settings:"
            if pinterest_batch else
            "Select other available videos to download with these same settings:",
            color=T("text2"),
        ))

        self.select_all = QCheckBox("Select all")
        self.select_all.toggled.connect(self._toggle_all)
        layout.addWidget(self.select_all)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setMinimumHeight(140)
        self.scroll.setMaximumHeight(300)
        content = QWidget()
        self.list_layout = QVBoxLayout(content)
        self.list_layout.setSpacing(4)
        self.scroll.setWidget(content)
        layout.addWidget(self.scroll)
        for item in self.others:
            title = item.title or item.video_id
            checkbox = QCheckBox(title if len(title) <= 36 else title[:33] + "…")
            checkbox.setToolTip(title)
            self.list_layout.addWidget(checkbox)
            self._checks.append((item, checkbox))

        buttons = QHBoxLayout()
        apply_button = make_btn(
            "Apply & Download", "btn_primary",
            callback=lambda _checked=False: self._apply(),
        )
        only_button = make_btn(
            "Only This One", "btn_secondary",
            callback=lambda _checked=False: self.only_requested.emit(),
        )
        apply_button.setFixedHeight(38)
        only_button.setFixedHeight(38)
        buttons.addWidget(apply_button)
        buttons.addWidget(only_button)
        layout.addLayout(buttons)

    def _toggle_all(self, checked: bool):
        for _, checkbox in self._checks:
            checkbox.setChecked(checked)

    def _apply(self):
        self.apply_requested.emit(self.selected_items())

    def selected_items(self) -> List[LinkItem]:
        return [item for item, checkbox in self._checks if checkbox.isChecked()]
