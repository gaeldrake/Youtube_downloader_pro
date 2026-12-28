import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

import yt_dlp
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QFrame,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QScrollArea,
    QSizePolicy, QWidget,
)

from ..app_utils import check_deno, check_ffmpeg, set_start_with_windows
from ..download_manager import download_manager
from ..settings_history import settings
from ..theme import D
from ..themes import THEMES, T
from ..components import (
    WrappingCheckBox, make_btn, make_label, make_vbox, pill,
)

from ..utils import (
    AUDIO_FORMATS, AUDIO_QUALITIES, COMMON_SUBTITLE_LANGS, VIDEO_FORMATS,
    VIDEO_QUALITIES, get_download_dir,
)


def _settings_label(text: str):
    label = make_label(text, color=T("text_secondary"))
    label.setWordWrap(True)
    return label


def _settings_field(widget):
    widget.setProperty("settings_field", True)
    widget.setMinimumHeight(D("settings_field_height"))
    widget.setFixedHeight(D("settings_field_height"))
    return widget


def _settings_row(label: str, widget, stretch: int = 1):
    row = make_vbox(spacing="label_field_gap")
    row.addWidget(_settings_label(label))
    row.addWidget(_settings_field(widget), stretch)
    return row


class SettingsPage(QWidget):
    update_finished = Signal(bool, str)

    def __init__(self, on_theme_change: Callable = None, parent=None):
        super().__init__(parent)
        self._on_theme_change = on_theme_change
        # The pip worker runs in a Python thread without a Qt event loop.
        # A queued signal delivers the result back to the UI thread.
        self.update_finished.connect(
            self._on_update_done, Qt.ConnectionType.QueuedConnection
        )
        self._build()

    def _build(self):
        outer = make_vbox(self)
        outer.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin")); outer.setSpacing(0)
        outer.addWidget(make_label("Settings", "page_title"))
        outer.addSpacing(D("space_8"))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        scroll.setMinimumSize(0, 0)
        scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding,
        )
        container = QWidget()
        container.setMaximumWidth(D("settings_content_max_width"))
        container.setMinimumWidth(0)
        container.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred,
        )
        layout = make_vbox(container)
        layout.setSpacing(D("card_gap"))
        scroll.setWidget(container); outer.addWidget(scroll)

        # Download path
        layout.addWidget(make_label("DOWNLOAD LOCATION", "section_label"))
        path_card = QFrame(); path_card.setObjectName("card")
        pl = make_vbox(path_card, spacing="card_gap")
        pl.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        self.path_lbl = make_label(settings.get("download_path"), color=T("text1"))
        self.path_lbl.setWordWrap(True)
        pl.addWidget(self.path_lbl)
        browse_btn = make_btn("Browse…", "btn_secondary", callback=self._browse)
        browse_btn.setMinimumWidth(D("browse_button_width"))
        pl.addWidget(browse_btn)
        layout.addWidget(path_card)

        # Theme
        layout.addWidget(make_label("THEME", "section_label"))
        theme_card = QFrame(); theme_card.setObjectName("card")
        tl = make_vbox(theme_card)
        tl.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        self.theme_combo = QComboBox()
        for key, t in THEMES.items():
            self.theme_combo.addItem(t["name"], key)
        cur = settings.get("theme", "glass")
        idx = list(THEMES.keys()).index(cur) if cur in THEMES else 0
        self.theme_combo.setCurrentIndex(idx)
        tl.addLayout(_settings_row("Color Theme:", self.theme_combo))
        layout.addWidget(theme_card)

        # Video
        layout.addWidget(make_label("VIDEO DEFAULTS", "section_label"))
        vid_card = QFrame(); vid_card.setObjectName("card")
        vl = make_vbox(vid_card)
        vl.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        vl.setSpacing(D("space_12"))
        self.vq_combo = QComboBox(); self.vq_combo.addItems(VIDEO_QUALITIES)
        self.vq_combo.setCurrentText(settings.get("video_quality"))
        vl.addLayout(_settings_row("Quality:", self.vq_combo))
        self.vf_combo = QComboBox(); self.vf_combo.addItems(VIDEO_FORMATS)
        self.vf_combo.setCurrentText(settings.get("video_format"))
        vl.addLayout(_settings_row("Format:", self.vf_combo))
        layout.addWidget(vid_card)

        # Audio
        layout.addWidget(make_label("AUDIO DEFAULTS", "section_label"))
        aud_card = QFrame(); aud_card.setObjectName("card")
        al_outer = make_vbox(aud_card); al_outer.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding")); al_outer.setSpacing(D("space_12"))
        self.aq_combo = QComboBox(); self.aq_combo.addItems(AUDIO_QUALITIES)
        self.aq_combo.setCurrentText(settings.get("audio_quality"))
        al_outer.addLayout(_settings_row("Quality:", self.aq_combo))
        self.af_combo = QComboBox(); self.af_combo.addItems(AUDIO_FORMATS)
        self.af_combo.setCurrentText(settings.get("audio_format"))
        al_outer.addLayout(_settings_row("Format:", self.af_combo))

        self.audio_lang_edit = QLineEdit(settings.get("preferred_audio_lang", "fr,en,original"))
        self.audio_lang_edit.setPlaceholderText("fr,en,original")
        al_outer.addLayout(_settings_row(
            "Preferred audio language priority:", self.audio_lang_edit,
        ))
        hint = make_label(
            "Comma-separated codes (e.g. fr, en). 'original' falls back to the default track. "
            "Matches fr-FR, fr-CA, etc.", color=T("text3"))
        hint.setWordWrap(True)
        al_outer.addWidget(hint)
        layout.addWidget(aud_card)

        # Subtitles
        layout.addWidget(make_label("SUBTITLES", "section_label"))
        sub_card = QFrame(); sub_card.setObjectName("card")
        sl = make_vbox(sub_card); sl.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding")); sl.setSpacing(D("space_8"))
        self.subs_cb = WrappingCheckBox("Download Subtitles")
        self.subs_cb.setChecked(settings.get("write_subs"))
        sl.addWidget(self.subs_cb)

        sl.addWidget(make_label("Languages (select one or more):", color=T("text2")))
        self.sub_lang_list = QListWidget()
        self.sub_lang_list.setFixedHeight(D("subtitle_list_height"))
        self.sub_lang_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        current_langs = set(settings.get("sub_langs", ["en"]))
        for code, label in COMMON_SUBTITLE_LANGS:
            it = QListWidgetItem(f"{label} ({code})")
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if code in current_langs else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, code)
            self.sub_lang_list.addItem(it)
        sl.addWidget(self.sub_lang_list)

        self.embed_subs_cb = WrappingCheckBox("Embed as soft subtitle track")
        self.embed_subs_cb.setChecked(settings.get("embed_subs"))
        self.srt_cb = WrappingCheckBox("Convert to SRT")
        self.srt_cb.setChecked(settings.get("convert_subs_srt"))
        sl.addWidget(self.embed_subs_cb)
        sl.addWidget(self.srt_cb)
        layout.addWidget(sub_card)

        # Advanced
        layout.addWidget(make_label("ADVANCED", "section_label"))
        adv_card = QFrame(); adv_card.setObjectName("card")
        av = make_vbox(adv_card); av.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding")); av.setSpacing(D("space_12"))
        self.conc_combo = QComboBox(); self.conc_combo.addItems(["1","2","3","4","5","6"])
        self.conc_combo.setCurrentText(str(settings.get("max_concurrent")))
        av.addLayout(_settings_row("Concurrent Downloads:", self.conc_combo))

        self.autopaste_cb     = WrappingCheckBox("Auto-detect clipboard URLs")
        self.autopaste_cb.setChecked(settings.get("auto_paste"))
        self.sponsorblock_cb  = WrappingCheckBox("Remove sponsor segments (SponsorBlock) — slower, re-encodes")
        self.sponsorblock_cb.setChecked(settings.get("sponsorblock"))
        self.embed_thumb_cb   = WrappingCheckBox("Embed thumbnail in file (requires FFmpeg)")
        self.embed_thumb_cb.setChecked(settings.get("embed_thumbnail"))
        self.playlist_folder_cb = WrappingCheckBox("Save playlist videos in a subfolder")
        self.playlist_folder_cb.setChecked(settings.get("prefer_playlist_folder"))
        self.archive_cb = WrappingCheckBox("Skip already-downloaded videos (archive)")
        self.archive_cb.setChecked(settings.get("use_download_archive"))
        self.chapters_cb = WrappingCheckBox("Embed chapters")
        self.chapters_cb.setChecked(settings.get("embed_chapters"))
        self.description_cb = WrappingCheckBox("Save video description (.description file)")
        self.description_cb.setChecked(settings.get("write_description"))
        self.write_thumbnail_cb = WrappingCheckBox("Save a separate thumbnail file")
        self.write_thumbnail_cb.setChecked(settings.get("write_thumbnail", False))
        self.embed_metadata_cb = WrappingCheckBox("Embed video metadata when thumbnails/chapters are embedded")
        self.embed_metadata_cb.setChecked(settings.get("embed_metadata", True))
        self.open_folder_cb = WrappingCheckBox("Open containing folder automatically after download")
        self.open_folder_cb.setChecked(settings.get("open_folder_after"))
        self.notify_cb = WrappingCheckBox("Show a notification when a download finishes")
        self.notify_cb.setChecked(settings.get("notify_on_complete"))

        for cb in [self.autopaste_cb, self.sponsorblock_cb, self.embed_thumb_cb,
                   self.playlist_folder_cb, self.archive_cb, self.chapters_cb,
                   self.description_cb, self.write_thumbnail_cb, self.embed_metadata_cb,
                   self.open_folder_cb, self.notify_cb]:
            av.addWidget(cb)

        if sys.platform == "win32":
            self.startup_cb = WrappingCheckBox("Start automatically with Windows (minimized to tray)")
            self.startup_cb.setChecked(settings.get("start_with_windows"))
            av.addWidget(self.startup_cb)
        else:
            self.startup_cb = None

        self.cookies_combo = QComboBox()
        self.cookies_combo.addItems(["None", "chrome", "firefox", "edge", "brave", "opera", "safari"])
        cur_cb = settings.get("cookies_browser", "")
        self.cookies_combo.setCurrentText(cur_cb if cur_cb else "None")
        av.addLayout(_settings_row("Use cookies from browser:", self.cookies_combo))
        cookie_hint = make_label(
            "Needed for age-restricted and members-only videos.",
            color=T("text_secondary"),
        )
        av.addWidget(cookie_hint)

        self.cookie_file_edit = QLineEdit(settings.get("cookie_file", ""))
        self.cookie_file_edit.setPlaceholderText("Empty = use browser cookies or none")
        av.addLayout(_settings_row("Cookie file (Netscape, optional):", self.cookie_file_edit))
        cookie_browse = make_btn("Browse…", "btn_secondary", callback=self._browse_cookie_file)
        av.addWidget(cookie_browse)

        self.rate_limit_edit = QLineEdit(str(settings.get("rate_limit_kbps", 0)))
        av.addLayout(_settings_row(
            "Rate limit (KB/s, 0 = unlimited):", self.rate_limit_edit,
        ))
        self.proxy_edit = QLineEdit(settings.get("proxy_url", ""))
        self.proxy_edit.setPlaceholderText("socks5://127.0.0.1:1080")
        av.addLayout(_settings_row("Proxy URL:", self.proxy_edit))

        self.sched_edit = QLineEdit(settings.get("scheduled_start", ""))
        self.sched_edit.setPlaceholderText("23:30")
        av.addLayout(_settings_row(
            "Scheduled start time (HH:MM, empty = immediate):", self.sched_edit,
        ))

        self.tmpl_edit = QLineEdit(settings.get("custom_filename_template", ""))
        self.tmpl_edit.setPlaceholderText("%(uploader)s/%(title)s.%(ext)s")
        av.addLayout(_settings_row(
            "Custom filename template (empty = default):", self.tmpl_edit,
        ))

        av.addWidget(make_label("FFmpeg post-processing (optional):", color=T("text2")))
        self.trim_start_edit = QLineEdit(settings.get("trim_start", ""))
        self.trim_start_edit.setPlaceholderText("00:00:30")
        av.addLayout(_settings_row("Trim start:", self.trim_start_edit))
        self.trim_end_edit = QLineEdit(settings.get("trim_end", ""))
        self.trim_end_edit.setPlaceholderText("00:02:00")
        av.addLayout(_settings_row("Trim end:", self.trim_end_edit))

        compress_box = make_vbox()
        self.compress_cb = WrappingCheckBox("Compress video")
        self.compress_cb.setChecked(settings.get("compress", False))
        compress_box.addWidget(self.compress_cb)
        self.crf_edit = QLineEdit(str(settings.get("compress_crf", 28)))
        compress_box.addLayout(_settings_row("CRF (0–51):", self.crf_edit))
        self.watermark_edit = QLineEdit(settings.get("watermark_text", ""))
        self.watermark_edit.setPlaceholderText("Optional text")
        compress_box.addLayout(_settings_row("Watermark:", self.watermark_edit))
        av.addLayout(compress_box)

        self.convert_combo = QComboBox()
        self.convert_combo.addItems([
            "None", "MP4", "MKV", "MOV", "WEBM", "AVI", "GIF", "FLV", "WMV", "TS",
        ])
        current_convert = str(settings.get("convert_to", "")).upper()
        self.convert_combo.setCurrentText(current_convert or "None")
        av.addLayout(_settings_row("Convert video to:", self.convert_combo))
        av.addWidget(make_label(
            "The original file is retained.", color=T("text_secondary"),
        ))

        update_row = make_vbox(spacing="card_gap")
        self._update_btn = make_btn("Update yt-dlp", "btn_secondary", callback=self._update_yt_dlp)
        self._update_btn.setFixedHeight(D("control_height"))
        update_row.addWidget(self._update_btn)
        ver = getattr(yt_dlp, "version", None)
        ver_str = getattr(ver, "__version__", "unknown") if ver else "unknown"
        self._ytdlp_version_lbl = make_label(f"Current: yt-dlp {ver_str}", color=T("text3"))
        update_row.addWidget(self._ytdlp_version_lbl)
        av.addLayout(update_row)

        dep_row = make_vbox(spacing="card_gap")
        ffmpeg_ok = check_ffmpeg()
        deno_ok = check_deno()
        dep_row.addWidget(pill(
            "FFmpeg: installed" if ffmpeg_ok else "FFmpeg: missing",
            "success" if ffmpeg_ok else "error",
        ))
        dep_row.addWidget(pill(
            "Deno: installed" if deno_ok else "Deno: missing",
            "success" if deno_ok else "warning",
        ))
        av.addLayout(dep_row)

        layout.addWidget(adv_card)

        # Playlist
        layout.addWidget(make_label("PLAYLIST OPTIONS", "section_label"))
        pl_card = QFrame(); pl_card.setObjectName("card")
        pll = make_vbox(pl_card)
        pll.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        pll.setSpacing(D("space_12"))
        self.pl_start = QLineEdit(str(settings.get("playlist_start")))
        pll.addLayout(_settings_row("Start at index:", self.pl_start))
        self.pl_max = QLineEdit(str(settings.get("playlist_max")))
        pll.addLayout(_settings_row("Max items (0 = all):", self.pl_max))
        layout.addWidget(pl_card)

        # Pinterest-specific options are kept separate from YouTube defaults.
        layout.addWidget(make_label("PINTEREST", "section_label"))
        pin_card = QFrame(); pin_card.setObjectName("card")
        pin_layout = make_vbox(pin_card)
        pin_layout.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding")); pin_layout.setSpacing(D("space_12"))

        def pin_row(label, widget):
            pin_layout.addLayout(_settings_row(label, widget))

        self.pinterest_naming_combo = QComboBox()
        self.pinterest_naming_combo.addItems(["id", "title", "date", "custom"])
        self.pinterest_naming_combo.setCurrentText(settings.get("pinterest_naming", "id"))
        pin_row("Filename naming:", self.pinterest_naming_combo)

        self.pinterest_template_edit = QLineEdit(settings.get("pinterest_naming_template", "{id}_{title}"))
        self.pinterest_template_edit.setPlaceholderText("{id}_{title}")
        pin_row("Custom template:", self.pinterest_template_edit)

        self.pinterest_organize_combo = QComboBox()
        self.pinterest_organize_combo.addItems(["none", "user", "board", "date"])
        self.pinterest_organize_combo.setCurrentText(settings.get("pinterest_organize_by", "none"))
        pin_row("Organize by:", self.pinterest_organize_combo)

        self.pinterest_metadata_cb = WrappingCheckBox("Save pin metadata (.json)")
        self.pinterest_metadata_cb.setChecked(settings.get("pinterest_save_metadata", False))
        self.pinterest_thumbnail_cb = WrappingCheckBox("Save a separate thumbnail for videos")
        self.pinterest_thumbnail_cb.setChecked(settings.get("pinterest_save_thumbnail", False))
        self.pinterest_duplicates_cb = WrappingCheckBox("Skip pins whose output file already exists")
        self.pinterest_duplicates_cb.setChecked(settings.get("pinterest_skip_duplicates", True))
        for checkbox in (self.pinterest_metadata_cb, self.pinterest_thumbnail_cb,
                         self.pinterest_duplicates_cb):
            pin_layout.addWidget(checkbox)

        self.pinterest_board_limit_edit = QLineEdit(str(settings.get("pinterest_board_limit", 100)))
        self.pinterest_board_limit_edit.setPlaceholderText("100 (1–500)")
        pin_row("Board max pins:", self.pinterest_board_limit_edit)
        self.pinterest_max_size_edit = QLineEdit(str(settings.get("pinterest_max_filesize", 0)))
        self.pinterest_max_size_edit.setPlaceholderText("0 = unlimited (MB)")
        pin_row("Max file size (MB):", self.pinterest_max_size_edit)
        self.pinterest_timeout_edit = QLineEdit(str(settings.get("pinterest_timeout", 30)))
        self.pinterest_timeout_edit.setPlaceholderText("30 seconds")
        pin_row("Network timeout (s):", self.pinterest_timeout_edit)
        layout.addWidget(pin_card)

        # Instagram media uses yt-dlp; profile downloads are a separate,
        # optional instaloader action exposed on the start page.
        layout.addWidget(make_label("INSTAGRAM", "section_label"))
        insta_card = QFrame(); insta_card.setObjectName("card")
        insta_layout = make_vbox(insta_card)
        insta_layout.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding")); insta_layout.setSpacing(D("space_12"))

        def insta_row(label, widget):
            insta_layout.addLayout(_settings_row(label, widget))

        self.instagram_profile_limit_edit = QLineEdit(str(settings.get("instagram_profile_limit", 0)))
        self.instagram_profile_limit_edit.setPlaceholderText("0 = all public videos")
        insta_row("Profile video limit:", self.instagram_profile_limit_edit)
        self.instagram_retries_edit = QLineEdit(str(settings.get("instagram_retries", 3)))
        self.instagram_retries_edit.setPlaceholderText("3 attempts")
        insta_row("Network retries:", self.instagram_retries_edit)
        self.instagram_max_size_edit = QLineEdit(str(settings.get("instagram_max_filesize_mb", 0)))
        self.instagram_max_size_edit.setPlaceholderText("0 = unlimited (MB)")
        insta_row("Max file size (MB):", self.instagram_max_size_edit)
        self.instagram_metadata_cb = WrappingCheckBox("Save Instagram metadata (.json)")
        self.instagram_metadata_cb.setChecked(settings.get("instagram_save_metadata", False))
        self.instagram_thumbnail_cb = WrappingCheckBox("Save a separate Instagram thumbnail")
        self.instagram_thumbnail_cb.setChecked(settings.get("instagram_save_thumbnail", False))
        insta_layout.addWidget(self.instagram_metadata_cb)
        insta_layout.addWidget(self.instagram_thumbnail_cb)
        insta_hint = make_label(
            "Posts, Reels, TV and Stories use yt-dlp. Profile URLs are not queued as media; "
            "use the profile action on the Start page (instaloader required).",
            color=T("text3"),
        )
        insta_hint.setWordWrap(True)
        insta_layout.addWidget(insta_hint)
        layout.addWidget(insta_card)

        save_btn = make_btn("Save Settings", "btn_primary", callback=self._save)
        save_btn.setMinimumHeight(D("control_height")); save_btn.setMinimumWidth(D("save_button_width"))
        layout.addWidget(save_btn); layout.addStretch()

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, "Select Download Folder",
                                                self.path_lbl.text())
        if path:
            self.path_lbl.setText(path)

    def _browse_cookie_file(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Select Cookie File", self.cookie_file_edit.text(),
            "Cookie files (*.txt *.cookies);;All files (*)",
        )
        if filepath:
            self.cookie_file_edit.setText(filepath)

    def _update_yt_dlp(self):
        self._update_btn.setEnabled(False)
        self._update_btn.setText("Updating…")
        self._update_btn.setProperty("status", "loading")
        self._update_btn.style().unpolish(self._update_btn)
        self._update_btn.style().polish(self._update_btn)

        def worker():
            try:
                subprocess.check_call([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"])
                ok, msg = True, "yt-dlp updated successfully. Please restart the app."
            except Exception as e:
                ok, msg = False, str(e)
            self.update_finished.emit(ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_done(self, ok: bool, msg: str):
        self._update_btn.setEnabled(True)
        self._update_btn.setText("Update yt-dlp")
        self._update_btn.setProperty("status", "success" if ok else "error")
        self._update_btn.style().unpolish(self._update_btn)
        self._update_btn.style().polish(self._update_btn)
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
        settings.set("write_thumbnail", self.write_thumbnail_cb.isChecked())
        settings.set("embed_metadata", self.embed_metadata_cb.isChecked())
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
        settings.set("cookie_file", self.cookie_file_edit.text().strip())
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
        settings.set("trim_start", self.trim_start_edit.text().strip())
        settings.set("trim_end", self.trim_end_edit.text().strip())
        settings.set("compress", self.compress_cb.isChecked())
        settings.set("compress_crf", min(51, _int_field(self.crf_edit, 28, 0)))
        settings.set("watermark_text", self.watermark_edit.text().strip())
        convert = self.convert_combo.currentText()
        settings.set("convert_to", "" if convert == "None" else convert.lower())
        settings.set("pinterest_naming", self.pinterest_naming_combo.currentText())
        settings.set("pinterest_naming_template", self.pinterest_template_edit.text().strip() or "{id}_{title}")
        settings.set("pinterest_organize_by", self.pinterest_organize_combo.currentText())
        settings.set("pinterest_save_metadata", self.pinterest_metadata_cb.isChecked())
        settings.set("pinterest_save_thumbnail", self.pinterest_thumbnail_cb.isChecked())
        settings.set("pinterest_skip_duplicates", self.pinterest_duplicates_cb.isChecked())
        settings.set("pinterest_board_limit", min(500, _int_field(self.pinterest_board_limit_edit, 100, 1)))
        settings.set("pinterest_max_filesize", _int_field(self.pinterest_max_size_edit, 0, 0))
        settings.set("pinterest_timeout", min(300, _int_field(self.pinterest_timeout_edit, 30, 1)))
        settings.set("instagram_profile_limit", _int_field(self.instagram_profile_limit_edit, 0, 0))
        settings.set("instagram_retries", min(20, _int_field(self.instagram_retries_edit, 3, 0)))
        settings.set("instagram_max_filesize_mb", _int_field(self.instagram_max_size_edit, 0, 0))
        settings.set("instagram_save_metadata", self.instagram_metadata_cb.isChecked())
        settings.set("instagram_save_thumbnail", self.instagram_thumbnail_cb.isChecked())

        new_theme = self.theme_combo.currentData()
        if new_theme != settings.get("theme"):
            settings.set("theme", new_theme)
            if self._on_theme_change:
                self._on_theme_change(new_theme)

        download_manager.max_workers = settings.get("max_concurrent")
        QMessageBox.information(self, "Settings", "Settings saved successfully!")
