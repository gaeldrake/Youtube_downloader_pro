"""Qt pages used by the floating quick-download window.

The original Tkinter reference exposes a compact, category-driven quick
window.  These widgets keep that workflow while using the application's
existing PySide managers and download configuration.
"""

from typing import Dict, List

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .link_queue import LinkItem, LinkStatus, link_queue
from .settings_history import build_config, settings
from .theme import D
from .themes import T
from .components import (
    WrappingCheckBox, apply_font, empty_state, make_btn, make_elided_label, make_label, sep,
    make_hbox, make_vbox, set_color, make_status_message, make_status_stripe,
    make_line_edit, make_combo, set_qicon, show_error_details,
)
from .text_utils import display_error


from .utils import (
    AUDIO_FORMATS, AUDIO_QUALITIES, VIDEO_FORMATS, VIDEO_QUALITIES,
    fmt_dur, fmt_views, get_available_audio_languages,
    get_available_video_qualities, is_facebook_url, is_instagram_profile_url,
    is_instagram_url, is_pinterest_url, validate_url,
)


def _clear_layout(layout: QVBoxLayout):
    while isinstance(layout.count(), int) and layout.count() > 0:
        entry = layout.takeAt(0)
        widget = entry.widget()
        if widget is not None:
            widget.deleteLater()


def _compact_count(count: int) -> str:
    """Keep very large queue counts readable in a 300 px counter."""
    count = int(count or 0)
    if count < 10_000:
        return str(count)
    if count < 100_000:
        value = f"{count / 1000:.0f}k"
    else:
        value = f"{count / 1_000_000:.1f}M"
    return value.replace(".0", "")


def _header(
    title: str,
    back_callback=None,
    main_callback=None,
    close_callback=None,
    downloads_callback=None,
    title_color=None,
    compact: bool = False,
) -> QFrame:
    header = QFrame()
    header.setObjectName("quick_header")
    layout = make_hbox(header)
    if compact:
        header.setFixedHeight(D("float_mini_header_height"))
        header.setProperty("compact_float", True)
        layout.setContentsMargins(0, 0, 0, 0)
    else:
        layout.setContentsMargins(D("space_16"), D("space_8"), D("space_8"), D("space_8"))
    layout.setSpacing(D("space_8"))
    title_label = make_label(
        title,
        "quick_header_title" if compact else None,
        bold=True,
        size=D("float_mini_title_size") if compact else None,
        color=title_color or T("text0"),
        word_wrap=not compact,
    )
    if compact:
        title_label.setFixedHeight(D("float_mini_header_height"))
        title_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        )
    layout.addWidget(title_label)
    layout.addStretch()
    for text, callback, icon in (
        ("", downloads_callback, "download"),
        ("", main_callback, "app-window"),
        ("", back_callback, "arrow-left"),
        ("", close_callback, "x"),
    ):
        if callback is None:
            continue
        button = make_btn(
            text, "btn_icon", icon=icon,
            callback=lambda _checked=False, cb=callback: cb(),
        )
        button.setToolTip(icon.replace("-", " "))
        if compact:
            button.setFixedSize(
                D("float_mini_icon_button_size"), D("float_mini_icon_button_size"),
            )
            set_qicon(button, icon, D("float_mini_icon_size"), T("text_secondary"))
        else:
            button.setMinimumHeight(D("control_height"))
        layout.addWidget(button)
    return header


class QuickMainContent(QFrame):
    url_submitted = Signal(str)
    category_requested = Signal(str)
    main_requested = Signal()
    close_requested = Signal()
    downloads_requested = Signal()
    auto_download_toggled = Signal(bool)
    layout_changed = Signal()

    def __init__(self, parent=None, queue=None):
        super().__init__(parent)
        self.setObjectName("float_win")
        self.setFixedWidth(D("float_mini_width"))
        self._queue = queue if queue is not None else link_queue
        layout = make_vbox(self)
        margin = D("float_mini_margin")
        layout.setContentsMargins(margin, margin, margin, margin)
        # Four 30 px rows plus 10 px margins fit the compact reference
        # window without sacrificing the Auto-download control.
        layout.setSpacing(D("float_mini_spacing"))
        layout.addWidget(_header(
            "DOWNLOADER PRO",
            main_callback=self.main_requested.emit,
            close_callback=self.close_requested.emit,
            downloads_callback=self.downloads_requested.emit,
            compact=True,
        ))

        self._url_edit = make_line_edit()
        self._url_edit.setObjectName("url_bar")
        self._url_edit.setProperty("compact_float", True)
        self._url_edit.setPlaceholderText("Coller un lien")
        self._url_edit.setFixedHeight(D("float_mini_control_height"))
        apply_font(self._url_edit, "body", size=D("float_mini_text_size"))
        self._url_edit.returnPressed.connect(self._submit)
        layout.addWidget(self._url_edit)

        self._auto_download_button = QPushButton("Auto-download: OFF")
        self._auto_download_button.setObjectName("auto_download_button")
        self._auto_download_button.setProperty("compact_float", True)
        self._auto_download_button.setCheckable(True)
        self._auto_download_button.setFixedHeight(D("float_mini_control_height"))
        apply_font(self._auto_download_button, "body", size=D("float_mini_text_size"))
        self._auto_download_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._auto_download_button.setToolTip(
            "Automatically download a supported single-media URL when it is copied. "
            "Playlists remain manual."
        )
        self._auto_download_button.toggled.connect(self._on_auto_download_toggled)
        layout.addWidget(self._auto_download_button)
        self._update_auto_download_button(False)

        # A single-line elided label keeps feedback compact and stable.  The
        # complete message remains available in the tooltip; the regular
        # wrapping StatusMessage is used by the larger pages.
        self._status = make_elided_label("", "status_message", color=T("text2"))
        self._status.setFixedHeight(D("float_mini_status_height"))
        self._status.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed,
        )
        self._status.setProperty("compact_float", True)
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # An empty status must not reserve a row and create empty space.
        self._status.hide()
        layout.addWidget(self._status)
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(
            lambda: self._set_status("", T("text2"))
        )

        # Three equal columns keep the counters on one row at 300 px.  The
        # border, margins and the two compact gaps are included in the calc.
        row = make_hbox(spacing=D("float_mini_spacing"))
        counter_width = (
            D("float_mini_width")
            - 2 * D("float_mini_margin")
            - 2 * D("border_width")
            - 2 * D("float_mini_spacing")
        ) // 3
        self._category_buttons: Dict[str, QPushButton] = {}
        for key, label, status in (
            ("available", "Available", "success"),
            ("pending", "Pending", "warning"),
            ("failed", "Failed", "error"),
        ):
            button = QPushButton(f"{label}  0")
            button.setObjectName("status_tab")
            button.setProperty("compact_float", True)
            button.setProperty("status", status)
            button.setFixedSize(
                counter_width, D("float_mini_counter_height"),
            )
            button.setSizePolicy(
                QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed,
            )
            apply_font(button, "body", size=D("float_mini_counter_text_size"))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _, view=key: self.category_requested.emit(view))
            self._category_buttons[key] = button
            row.addWidget(button)
        layout.addLayout(row)
        self.refresh()
        self.adjustSize()

    def _update_auto_download_button(self, enabled: bool):
        enabled = bool(enabled)
        self._auto_download_button.setText(
            f"Auto-download: {'ON' if enabled else 'OFF'}"
        )
        button = self._auto_download_button
        button.setProperty("active", enabled)
        button.style().unpolish(button)
        button.style().polish(button)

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
            self._set_status("Utilisez l’action Profil.", T("info"))
            return
        if not validate_url(url):
            self._set_status("URL non prise en charge.", T("warning"))
            return
        self._url_edit.clear()
        self._set_status("Ajouté à la file.", T("success"))
        self.url_submitted.emit(url)

    def _set_status(self, message: str, color: str):
        self._status_timer.stop()
        self._status.setText(message)
        self._status.setToolTip(message)
        self._status.setVisible(bool(message))
        set_color(self._status, color)
        if message:
            self._status_timer.start(D("status_message_duration"))
        self.layout_changed.emit()

    def set_url(self, url: str):
        self._url_edit.setText(url)

    def refresh(self):
        counts = self._queue.counts()
        for key, button in self._category_buttons.items():
            count = counts.get(key, 0)
            label = key.capitalize()
            full_text = f"{label}  {count}"
            button.setText(f"{label}  {_compact_count(count)}")
            button.setToolTip(full_text)
            button.setAccessibleName(full_text)
            button.setProperty("active", count > 0)
            button.style().unpolish(button)
            button.style().polish(button)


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
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin"))
        layout.setSpacing(D("space_8"))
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
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setMinimumHeight(D("scroll_min_height"))
        self.scroll.setMaximumHeight(D("scroll_max_height"))
        self.content = QWidget()
        self.list_layout = make_vbox(self.content)
        self.list_layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin"))
        self.list_layout.setSpacing(D("card_gap"))
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll)
        self.set_items(items)

    def set_items(self, items: List[LinkItem]):
        _clear_layout(self.list_layout)
        if not items:
            messages = {
                "available": ("circle-check", "No available media", "Copy a supported media URL to add one"),
                "pending": ("loader-circle", "No links being processed", ""),
                "failed": ("circle-x", "No failed links", ""),
            }
            icon, title, subtitle = messages.get(
                self.category, ("list", "Empty", "")
            )
            self.list_layout.addWidget(empty_state(icon, title, subtitle))
            return
        for item in items:
            self.list_layout.addWidget(self._make_card(item))

    def _make_card(self, item: LinkItem) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setProperty("status", {
            LinkStatus.AVAILABLE: "success",
            LinkStatus.FAILED: "error",
            LinkStatus.PROCESSING: "loading",
            LinkStatus.PENDING: "empty",
        }.get(item.status, "empty"))
        row = make_hbox(card)
        row.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        row.setSpacing(D("space_8"))

        color = {
            LinkStatus.PENDING: T("text3"),
            LinkStatus.PROCESSING: T("warning"),
            LinkStatus.AVAILABLE: T("success"),
            LinkStatus.FAILED: T("error"),
        }.get(item.status, T("text3"))
        stripe = make_status_stripe(color)
        row.addWidget(stripe)

        info = make_vbox()
        info.setSpacing(D("space_4"))
        title = item.title or f"Loading… ({item.video_id[:8]})"
        title_label = make_elided_label(title, bold=True, color=T("text0"))
        info.addWidget(title_label)
        if item.status == LinkStatus.AVAILABLE:
            if item.is_playlist and is_pinterest_url(item.url):
                meta = f"Board  |  {item.playlist_count} pins"
            elif (item.video_info or {}).get("media_type") == "image":
                meta = "Image"
            elif is_pinterest_url(item.url):
                meta = "Pinterest video"
            elif is_facebook_url(item.url):
                meta = f"Facebook  |  {fmt_dur(item.duration)}  |  {fmt_views(item.views)} views"
            elif is_instagram_url(item.url):
                kind = (item.video_info or {}).get("kind") or "post"
                meta = f"Instagram {kind}  |  {fmt_dur(item.duration)}  |  {fmt_views(item.views)} views"
            else:
                meta = f"{fmt_dur(item.duration)}  |  {fmt_views(item.views)} views"
            if item.channel and not (item.is_playlist and is_pinterest_url(item.url)):
                meta += f"  |  {item.channel}"
            info.addWidget(make_label(meta, color=T("text3")))
        elif item.status == LinkStatus.FAILED:
            error = item.error or "Unknown error"
            info.addWidget(make_status_message(
                display_error(error), T("error"),
            ))
        elif item.status == LinkStatus.PROCESSING:
            info.addWidget(make_label("Checking media information…", color=T("warning")))
        else:
            info.addWidget(make_label("Waiting in queue…", color=T("text3")))
        row.addLayout(info, 1)

        actions = make_hbox()
        actions.setSpacing(D("space_4"))
        if item.status == LinkStatus.AVAILABLE:
            select = make_btn("SELECT", "btn_primary", callback=lambda _, i=item: self.select_requested.emit(i))
            select.setMinimumHeight(D("control_height"))
            actions.addWidget(select)
        if item.status == LinkStatus.FAILED:
            retry = make_btn("Réessayer", "btn_secondary", callback=lambda _, i=item: self.retry_requested.emit(i.video_id))
            retry.setMinimumHeight(D("control_height"))
            actions.addWidget(retry)
            details = make_btn(
                "", "btn_icon", icon="info",
                callback=lambda _, i=item: show_error_details(
                    i.title or i.url,
                    i.error or "Erreur inconnue.",
                    self,
                    retry_callback=lambda: self.retry_requested.emit(i.video_id),
                ),
            )
            details.setFixedSize(D("icon_button_size"), D("icon_button_size"))
            details.setToolTip("Détails de l’erreur")
            actions.addWidget(details)
        remove = make_btn("", "btn_icon", icon="x", callback=lambda _, i=item: self.remove_requested.emit(i.video_id))
        remove.setFixedSize(D("icon_button_size"), D("icon_button_size"))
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
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin"))
        layout.setSpacing(D("space_8"))
        layout.addWidget(_header(
            "DOWNLOAD OPTIONS",
            back_callback=self.back_requested.emit,
            main_callback=self.main_requested.emit,
            close_callback=self.close_requested.emit,
        ))

        info = QFrame()
        info.setObjectName("card")
        info_layout = make_vbox(info)
        info_layout.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        title = item.title or "Unknown"
        title_label = make_elided_label(title, bold=True, color=T("text0"))
        info_layout.addWidget(title_label)
        if item.is_playlist:
            meta = f"Playlist  |  {item.playlist_count} videos"
        else:
            source = "Facebook  |  " if is_facebook_url(item.url) else ""
            if is_instagram_url(item.url):
                source = f"Instagram {(item.video_info or {}).get('kind', 'post')}  |  "
            meta = f"{source}{fmt_dur(item.duration)}  |  {fmt_views(item.views)} views"
            if item.channel:
                meta += f"  |  {item.channel}"
        info_layout.addWidget(make_label(meta, color=T("text3")))
        layout.addWidget(info)

        if item.is_playlist:
            playlist_button = make_btn(
                "Select & Download", "btn_primary",
                callback=lambda _checked=False: self.playlist_requested.emit(self.item),
            )
            playlist_button.setMinimumHeight(D("control_height"))
            layout.addWidget(playlist_button)
            return

        layout.addWidget(make_label("QUICK DOWNLOAD", "section_label"))
        quick_row = make_hbox()
        video_button = make_btn(
            "VIDEO", "btn_primary", callback=lambda _checked=False: self._quick("video"))
        audio_button = make_btn(
            "AUDIO", "btn_secondary", callback=lambda _checked=False: self._quick("audio"))
        video_button.setMinimumHeight(D("control_height"))
        audio_button.setMinimumHeight(D("control_height"))
        quick_row.addWidget(video_button)
        quick_row.addWidget(audio_button)
        layout.addLayout(quick_row)
        if is_instagram_url(item.url):
            thumbnail_button = make_btn(
                "THUMBNAIL ONLY", "btn_secondary",
                callback=lambda _checked=False: self.download_requested.emit(
                    build_config("video", thumbnail_only=True)),
            )
            thumbnail_button.setMinimumHeight(D("control_height"))
            layout.addWidget(thumbnail_button)
        layout.addWidget(sep())

        self.video_quality = make_combo()
        dynamic = get_available_video_qualities(item.video_info)
        if dynamic:
            for height, label in dynamic:
                self.video_quality.addItem(label, height)
            self.video_quality.addItem("Best Available", -1)
        else:
            self.video_quality.addItems(VIDEO_QUALITIES)
        self.video_quality.setCurrentText(settings.get("video_quality"))
        self.video_format = make_combo()
        self.video_format.addItems(VIDEO_FORMATS)
        self.video_format.setCurrentText(settings.get("video_format"))
        video_download = make_btn(
            "Download Video", "btn_primary", callback=lambda _checked=False: self._custom("video"))
        video_download.setMinimumHeight(D("control_height"))
        layout.addWidget(make_label("Video Quality", color=T("video")))
        video_row = make_vbox(spacing="space_8")
        video_row.addWidget(self.video_quality)
        format_row = make_hbox()
        format_row.addWidget(make_label("Format:", color=T("text2")))
        format_row.addWidget(self.video_format, 1)
        video_row.addLayout(format_row)
        video_row.addWidget(video_download)
        layout.addLayout(video_row)

        layout.addWidget(sep())
        self.audio_quality = make_combo()
        self.audio_quality.addItems(AUDIO_QUALITIES)
        self.audio_quality.setCurrentText(settings.get("audio_quality"))
        self.audio_format = make_combo()
        self.audio_format.addItems(AUDIO_FORMATS)
        self.audio_format.setCurrentText(settings.get("audio_format"))
        audio_download = make_btn(
            "Download Audio", "btn_secondary", callback=lambda _checked=False: self._custom("audio"))
        audio_download.setMinimumHeight(D("control_height"))
        layout.addWidget(make_label("Audio Quality", color=T("audio")))
        audio_row = make_vbox(spacing="space_8")
        audio_row.addWidget(self.audio_quality)
        audio_format_row = make_hbox()
        audio_format_row.addWidget(make_label("Format:", color=T("text2")))
        audio_format_row.addWidget(self.audio_format, 1)
        audio_row.addLayout(audio_format_row)
        audio_row.addWidget(audio_download)
        layout.addLayout(audio_row)

        languages = get_available_audio_languages(item.video_info)
        if languages:
            self._lang_combo = make_combo()
            self._lang_combo.addItem("Auto (Settings priority)", "")
            for code in languages:
                self._lang_combo.addItem(code, code)
            lang_row = make_hbox()
            lang_row.addWidget(make_label("Audio language", color=T("text2")))
            lang_row.addWidget(self._lang_combo, 1)
            layout.addLayout(lang_row)

        clip_row = make_hbox()
        self._clip_start_edit = make_line_edit()
        self._clip_start_edit.setPlaceholderText("Clip start (0:00)")
        self._clip_end_edit = make_line_edit()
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
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin"))
        layout.setSpacing(D("space_8"))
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
        info_layout = make_vbox(info)
        info_layout.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        title = self.item.title or "Pinterest pin"
        title_label = make_elided_label(title, bold=True)
        info_layout.addWidget(title_label)
        meta = "Pinterest"
        if self.item.is_playlist or video_info.get("entries"):
            meta += f"  ·  Board ({self.item.playlist_count} pins)"
        elif media_type == "image" or (not videos and images):
            meta += "  ·  Image"
        elif videos:
            meta += f"  ·  Video ({len(videos)} quality option(s))"
        if self.item.channel:
            meta += f"  ·  {self.item.channel}"
        info_layout.addWidget(make_label(meta, color=T("text3")))
        layout.addWidget(info)

        if self.item.is_playlist or video_info.get("entries"):
            layout.addWidget(make_label(
                f"{self.item.playlist_count} public pins found. Select the pins to download.",
                color=T("text3")))
            board_button = make_btn(
                "Select & Download Pins", "btn_primary",
                callback=lambda _checked=False: self.playlist_requested.emit(self.item))
            board_button.setMinimumHeight(D("control_height"))
            layout.addWidget(board_button)
            return

        if videos:
            layout.addWidget(make_label("VIDEO", "section_label"))
            self.video_quality = make_combo()
            self.video_quality.addItems([*VIDEO_QUALITIES, "Worst Available"])
            self.video_quality.setCurrentText(settings.get("video_quality"))
            self.video_format = make_combo()
            self.video_format.addItems([*VIDEO_FORMATS, "GIF"])
            self.video_format.setCurrentText(settings.get("video_format"))
            video_row = make_vbox(spacing="space_8")
            video_row.addWidget(self.video_quality)
            video_row.addWidget(self.video_format)
            video_button = make_btn(
                "Download Video", "btn_primary", callback=lambda _checked=False: self._video())
            video_button.setMinimumHeight(D("control_height"))
            video_row.addWidget(video_button)
            layout.addLayout(video_row)

            layout.addWidget(make_label("AUDIO", "section_label"))
            self.audio_quality = make_combo()
            self.audio_quality.addItems(AUDIO_QUALITIES)
            self.audio_quality.setCurrentText(settings.get("audio_quality"))
            self.audio_format = make_combo()
            self.audio_format.addItems(AUDIO_FORMATS)
            self.audio_format.setCurrentText(settings.get("audio_format"))
            audio_row = make_vbox(spacing="space_8")
            audio_row.addWidget(self.audio_quality)
            audio_row.addWidget(self.audio_format)
            audio_button = make_btn(
                "Audio Only", "btn_secondary", callback=lambda _checked=False: self._audio())
            audio_button.setMinimumHeight(D("control_height"))
            audio_row.addWidget(audio_button)
            layout.addLayout(audio_row)

        if images:
            image_button = make_btn(
                "Download Image", "btn_secondary", callback=lambda _checked=False: self._image())
            image_button.setMinimumHeight(D("control_height"))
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
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin"))
        layout.setSpacing(D("space_8"))
        pinterest_batch = is_pinterest_url(primary.url)
        layout.addWidget(_header(
            "APPLY TO MORE MEDIA?" if pinterest_batch else "APPLY TO MORE VIDEOS?",
            back_callback=self.back_requested.emit,
            main_callback=self.main_requested.emit,
            close_callback=self.close_requested.emit,
        ))

        summary = QFrame()
        summary.setObjectName("card")
        summary_layout = make_vbox(summary)
        summary_layout.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        title = primary.title or "Unknown"
        summary_title = make_elided_label(f"Downloading: {title}", bold=True)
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

        self.select_all = WrappingCheckBox("Select all")
        self.select_all.toggled.connect(self._toggle_all)
        layout.addWidget(self.select_all)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setMinimumHeight(D("modal_details_height"))
        self.scroll.setMaximumHeight(D("scroll_max_height"))
        content = QWidget()
        self.list_layout = make_vbox(content)
        self.list_layout.setSpacing(D("card_gap"))
        self.scroll.setWidget(content)
        layout.addWidget(self.scroll)
        for item in self.others:
            title = item.title or item.video_id
            checkbox = WrappingCheckBox(title)
            checkbox.setToolTip(title)
            self.list_layout.addWidget(checkbox)
            self._checks.append((item, checkbox))

        buttons = make_hbox()
        apply_button = make_btn(
            "Apply & Download", "btn_primary",
            callback=lambda _checked=False: self._apply(),
        )
        only_button = make_btn(
            "Only This One", "btn_secondary",
            callback=lambda _checked=False: self.only_requested.emit(),
        )
        apply_button.setMinimumHeight(D("control_height"))
        only_button.setMinimumHeight(D("control_height"))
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
