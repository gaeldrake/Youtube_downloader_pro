import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

import yt_dlp
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QScrollArea,
    QVBoxLayout, QWidget,
)

from ..app_utils import check_deno, check_ffmpeg, set_start_with_windows
from ..download_manager import download_manager
from ..settings_history import settings
from ..themes import THEMES, T
from ..ui_helpers import make_btn, make_label, pill
from ..utils import (
    AUDIO_FORMATS, AUDIO_QUALITIES, COMMON_SUBTITLE_LANGS, VIDEO_FORMATS,
    VIDEO_QUALITIES, get_download_dir,
)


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
        outer = QVBoxLayout(self)
        outer.setContentsMargins(30, 25, 30, 20); outer.setSpacing(0)
        outer.addWidget(make_label("Settings", "page_title"))
        outer.addSpacing(20)

        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        layout    = QVBoxLayout(container)
        layout.setSpacing(20); layout.setContentsMargins(0, 0, 16, 20)
        scroll.setWidget(container); outer.addWidget(scroll)

        # Download path
        layout.addWidget(make_label("DOWNLOAD LOCATION", "section_label"))
        path_card = QFrame(); path_card.setObjectName("card")
        pl = QHBoxLayout(path_card); pl.setContentsMargins(16, 12, 16, 12)
        self.path_lbl = make_label(settings.get("download_path"), color=T("text1"))
        self.path_lbl.setWordWrap(True)
        pl.addWidget(self.path_lbl)
        browse_btn = make_btn("Browse…", "btn_secondary", callback=self._browse)
        browse_btn.setFixedWidth(90); pl.addWidget(browse_btn)
        layout.addWidget(path_card)

        # Theme
        layout.addWidget(make_label("THEME", "section_label"))
        theme_card = QFrame(); theme_card.setObjectName("card")
        tl = QHBoxLayout(theme_card); tl.setContentsMargins(16, 12, 16, 12)
        tl.addWidget(make_label("Color Theme:"))
        self.theme_combo = QComboBox()
        for key, t in THEMES.items():
            self.theme_combo.addItem(t["name"], key)
        cur = settings.get("theme", "obsidian")
        idx = list(THEMES.keys()).index(cur) if cur in THEMES else 0
        self.theme_combo.setCurrentIndex(idx)
        tl.addWidget(self.theme_combo); tl.addStretch()
        layout.addWidget(theme_card)

        # Video
        layout.addWidget(make_label("VIDEO DEFAULTS", "section_label"))
        vid_card = QFrame(); vid_card.setObjectName("card")
        vl = QHBoxLayout(vid_card); vl.setContentsMargins(16, 12, 16, 12); vl.setSpacing(16)
        vl.addWidget(make_label("Quality:"))
        self.vq_combo = QComboBox(); self.vq_combo.addItems(VIDEO_QUALITIES)
        self.vq_combo.setCurrentText(settings.get("video_quality")); vl.addWidget(self.vq_combo)
        vl.addWidget(make_label("Format:"))
        self.vf_combo = QComboBox(); self.vf_combo.addItems(VIDEO_FORMATS)
        self.vf_combo.setCurrentText(settings.get("video_format")); vl.addWidget(self.vf_combo)
        vl.addStretch(); layout.addWidget(vid_card)

        # Audio
        layout.addWidget(make_label("AUDIO DEFAULTS", "section_label"))
        aud_card = QFrame(); aud_card.setObjectName("card")
        al_outer = QVBoxLayout(aud_card); al_outer.setContentsMargins(16, 12, 16, 12); al_outer.setSpacing(10)
        al = QHBoxLayout()
        al.addWidget(make_label("Quality:"))
        self.aq_combo = QComboBox(); self.aq_combo.addItems(AUDIO_QUALITIES)
        self.aq_combo.setCurrentText(settings.get("audio_quality")); al.addWidget(self.aq_combo)
        al.addWidget(make_label("Format:"))
        self.af_combo = QComboBox(); self.af_combo.addItems(AUDIO_FORMATS)
        self.af_combo.setCurrentText(settings.get("audio_format")); al.addWidget(self.af_combo)
        al.addStretch(); al_outer.addLayout(al)

        lang_row = QHBoxLayout()
        lang_row.addWidget(make_label("Preferred audio language priority:"))
        self.audio_lang_edit = QLineEdit(settings.get("preferred_audio_lang", "fr,en,original"))
        self.audio_lang_edit.setPlaceholderText("fr,en,original")
        lang_row.addWidget(self.audio_lang_edit)
        al_outer.addLayout(lang_row)
        hint = make_label(
            "Comma-separated codes (e.g. fr, en). 'original' falls back to the default track. "
            "Matches fr-FR, fr-CA, etc.", color=T("text3"))
        hint.setWordWrap(True)
        al_outer.addWidget(hint)
        layout.addWidget(aud_card)

        # Subtitles
        layout.addWidget(make_label("SUBTITLES", "section_label"))
        sub_card = QFrame(); sub_card.setObjectName("card")
        sl = QVBoxLayout(sub_card); sl.setContentsMargins(16, 12, 16, 12); sl.setSpacing(8)
        self.subs_cb = QCheckBox("Download Subtitles")
        self.subs_cb.setChecked(settings.get("write_subs"))
        sl.addWidget(self.subs_cb)

        sl.addWidget(make_label("Languages (select one or more):", color=T("text2")))
        self.sub_lang_list = QListWidget()
        self.sub_lang_list.setFixedHeight(120)
        self.sub_lang_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        current_langs = set(settings.get("sub_langs", ["en"]))
        for code, label in COMMON_SUBTITLE_LANGS:
            it = QListWidgetItem(f"{label} ({code})")
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if code in current_langs else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, code)
            self.sub_lang_list.addItem(it)
        sl.addWidget(self.sub_lang_list)

        sub_opts_row = QHBoxLayout()
        self.embed_subs_cb = QCheckBox("Embed as soft subtitle track")
        self.embed_subs_cb.setChecked(settings.get("embed_subs"))
        self.srt_cb = QCheckBox("Convert to SRT")
        self.srt_cb.setChecked(settings.get("convert_subs_srt"))
        sub_opts_row.addWidget(self.embed_subs_cb)
        sub_opts_row.addWidget(self.srt_cb)
        sub_opts_row.addStretch()
        sl.addLayout(sub_opts_row)
        layout.addWidget(sub_card)

        # Advanced
        layout.addWidget(make_label("ADVANCED", "section_label"))
        adv_card = QFrame(); adv_card.setObjectName("card")
        av = QVBoxLayout(adv_card); av.setContentsMargins(16, 12, 16, 12); av.setSpacing(10)
        conc_row = QHBoxLayout()
        conc_row.addWidget(make_label("Concurrent Downloads:"))
        self.conc_combo = QComboBox(); self.conc_combo.addItems(["1","2","3","4","5","6"])
        self.conc_combo.setCurrentText(str(settings.get("max_concurrent")))
        conc_row.addWidget(self.conc_combo); conc_row.addStretch(); av.addLayout(conc_row)

        self.autopaste_cb     = QCheckBox("Auto-detect clipboard URLs")
        self.autopaste_cb.setChecked(settings.get("auto_paste"))
        self.sponsorblock_cb  = QCheckBox("Remove sponsor segments (SponsorBlock) — slower, re-encodes")
        self.sponsorblock_cb.setChecked(settings.get("sponsorblock"))
        self.embed_thumb_cb   = QCheckBox("Embed thumbnail in file (requires FFmpeg)")
        self.embed_thumb_cb.setChecked(settings.get("embed_thumbnail"))
        self.playlist_folder_cb = QCheckBox("Save playlist videos in a subfolder")
        self.playlist_folder_cb.setChecked(settings.get("prefer_playlist_folder"))
        self.archive_cb = QCheckBox("Skip already-downloaded videos (archive)")
        self.archive_cb.setChecked(settings.get("use_download_archive"))
        self.chapters_cb = QCheckBox("Embed chapters")
        self.chapters_cb.setChecked(settings.get("embed_chapters"))
        self.description_cb = QCheckBox("Save video description (.description file)")
        self.description_cb.setChecked(settings.get("write_description"))
        self.write_thumbnail_cb = QCheckBox("Save a separate thumbnail file")
        self.write_thumbnail_cb.setChecked(settings.get("write_thumbnail", False))
        self.embed_metadata_cb = QCheckBox("Embed video metadata when thumbnails/chapters are embedded")
        self.embed_metadata_cb.setChecked(settings.get("embed_metadata", True))
        self.open_folder_cb = QCheckBox("Open containing folder automatically after download")
        self.open_folder_cb.setChecked(settings.get("open_folder_after"))
        self.notify_cb = QCheckBox("Show a notification when a download finishes")
        self.notify_cb.setChecked(settings.get("notify_on_complete"))

        for cb in [self.autopaste_cb, self.sponsorblock_cb, self.embed_thumb_cb,
                   self.playlist_folder_cb, self.archive_cb, self.chapters_cb,
                   self.description_cb, self.write_thumbnail_cb, self.embed_metadata_cb,
                   self.open_folder_cb, self.notify_cb]:
            av.addWidget(cb)

        if sys.platform == "win32":
            self.startup_cb = QCheckBox("Start automatically with Windows (minimized to tray)")
            self.startup_cb.setChecked(settings.get("start_with_windows"))
            av.addWidget(self.startup_cb)
        else:
            self.startup_cb = None

        cook_row = QHBoxLayout()
        cook_row.addWidget(make_label("Use cookies from browser:"))
        self.cookies_combo = QComboBox()
        self.cookies_combo.addItems(["None", "chrome", "firefox", "edge", "brave", "opera", "safari"])
        cur_cb = settings.get("cookies_browser", "")
        self.cookies_combo.setCurrentText(cur_cb if cur_cb else "None")
        cook_row.addWidget(self.cookies_combo)
        cook_row.addWidget(make_label("(needed for age-restricted/members-only videos)", color=T("text3")))
        cook_row.addStretch()
        av.addLayout(cook_row)

        cookie_file_row = QHBoxLayout()
        cookie_file_row.addWidget(make_label("Cookie file (Netscape, optional):"))
        self.cookie_file_edit = QLineEdit(settings.get("cookie_file", ""))
        self.cookie_file_edit.setPlaceholderText("Empty = use browser cookies or none")
        cookie_file_row.addWidget(self.cookie_file_edit, 1)
        cookie_browse = make_btn("Browse…", "btn_secondary", callback=self._browse_cookie_file)
        cookie_file_row.addWidget(cookie_browse)
        av.addLayout(cookie_file_row)

        net_row = QHBoxLayout()
        net_row.addWidget(make_label("Rate limit (KB/s, 0 = unlimited):"))
        self.rate_limit_edit = QLineEdit(str(settings.get("rate_limit_kbps", 0)))
        self.rate_limit_edit.setFixedWidth(80)
        net_row.addWidget(self.rate_limit_edit)
        net_row.addWidget(make_label("Proxy URL:"))
        self.proxy_edit = QLineEdit(settings.get("proxy_url", ""))
        self.proxy_edit.setPlaceholderText("socks5://127.0.0.1:1080")
        net_row.addWidget(self.proxy_edit)
        av.addLayout(net_row)

        sched_row = QHBoxLayout()
        sched_row.addWidget(make_label("Scheduled start time (HH:MM, empty = immediate):"))
        self.sched_edit = QLineEdit(settings.get("scheduled_start", ""))
        self.sched_edit.setPlaceholderText("23:30")
        self.sched_edit.setFixedWidth(80)
        sched_row.addWidget(self.sched_edit)
        sched_row.addStretch()
        av.addLayout(sched_row)

        tmpl_row = QHBoxLayout()
        tmpl_row.addWidget(make_label("Custom filename template (empty = default):"))
        self.tmpl_edit = QLineEdit(settings.get("custom_filename_template", ""))
        self.tmpl_edit.setPlaceholderText("%(uploader)s/%(title)s.%(ext)s")
        tmpl_row.addWidget(self.tmpl_edit)
        av.addLayout(tmpl_row)

        av.addWidget(make_label("FFmpeg post-processing (optional):", color=T("text2")))
        trim_row = QHBoxLayout()
        trim_row.addWidget(make_label("Trim start:"))
        self.trim_start_edit = QLineEdit(settings.get("trim_start", ""))
        self.trim_start_edit.setPlaceholderText("00:00:30")
        trim_row.addWidget(self.trim_start_edit)
        trim_row.addWidget(make_label("Trim end:"))
        self.trim_end_edit = QLineEdit(settings.get("trim_end", ""))
        self.trim_end_edit.setPlaceholderText("00:02:00")
        trim_row.addWidget(self.trim_end_edit)
        av.addLayout(trim_row)

        compress_row = QHBoxLayout()
        self.compress_cb = QCheckBox("Compress video")
        self.compress_cb.setChecked(settings.get("compress", False))
        compress_row.addWidget(self.compress_cb)
        compress_row.addWidget(make_label("CRF (0–51):"))
        self.crf_edit = QLineEdit(str(settings.get("compress_crf", 28)))
        self.crf_edit.setFixedWidth(60)
        compress_row.addWidget(self.crf_edit)
        compress_row.addWidget(make_label("Watermark:"))
        self.watermark_edit = QLineEdit(settings.get("watermark_text", ""))
        self.watermark_edit.setPlaceholderText("Optional text")
        compress_row.addWidget(self.watermark_edit, 1)
        av.addLayout(compress_row)

        convert_row = QHBoxLayout()
        convert_row.addWidget(make_label("Convert video to:"))
        self.convert_combo = QComboBox()
        self.convert_combo.addItems([
            "None", "MP4", "MKV", "MOV", "WEBM", "AVI", "GIF", "FLV", "WMV", "TS",
        ])
        current_convert = str(settings.get("convert_to", "")).upper()
        self.convert_combo.setCurrentText(current_convert or "None")
        convert_row.addWidget(self.convert_combo)
        convert_row.addWidget(make_label("(original file is retained)", color=T("text3")))
        convert_row.addStretch()
        av.addLayout(convert_row)

        update_row = QHBoxLayout()
        self._update_btn = make_btn("Update yt-dlp", "btn_secondary", callback=self._update_yt_dlp)
        self._update_btn.setFixedHeight(34)
        update_row.addWidget(self._update_btn)
        ver = getattr(yt_dlp, "version", None)
        ver_str = getattr(ver, "__version__", "unknown") if ver else "unknown"
        self._ytdlp_version_lbl = make_label(f"Current: yt-dlp {ver_str}", color=T("text3"))
        update_row.addWidget(self._ytdlp_version_lbl)
        update_row.addStretch()
        av.addLayout(update_row)

        dep_row = QHBoxLayout()
        ffmpeg_ok = check_ffmpeg()
        deno_ok   = check_deno()
        dep_row.addWidget(pill("FFmpeg ✓" if ffmpeg_ok else "FFmpeg ✕",
                               "success" if ffmpeg_ok else "error"))
        dep_row.addWidget(pill("Deno ✓" if deno_ok else "Deno ✕",
                               "success" if deno_ok else "warning"))
        dep_row.addStretch()
        av.addLayout(dep_row)

        layout.addWidget(adv_card)

        # Playlist
        layout.addWidget(make_label("PLAYLIST OPTIONS", "section_label"))
        pl_card = QFrame(); pl_card.setObjectName("card")
        pll = QHBoxLayout(pl_card); pll.setContentsMargins(16, 12, 16, 12); pll.setSpacing(16)
        pll.addWidget(make_label("Start at index:"))
        self.pl_start = QLineEdit(str(settings.get("playlist_start"))); self.pl_start.setFixedWidth(60)
        pll.addWidget(self.pl_start)
        pll.addWidget(make_label("Max items (0 = all):"))
        self.pl_max = QLineEdit(str(settings.get("playlist_max"))); self.pl_max.setFixedWidth(60)
        pll.addWidget(self.pl_max); pll.addStretch()
        layout.addWidget(pl_card)

        # Pinterest-specific options are kept separate from YouTube defaults.
        layout.addWidget(make_label("PINTEREST", "section_label"))
        pin_card = QFrame(); pin_card.setObjectName("card")
        pin_layout = QVBoxLayout(pin_card)
        pin_layout.setContentsMargins(16, 12, 16, 12); pin_layout.setSpacing(10)

        def pin_row(label, widget):
            row = QHBoxLayout()
            row.addWidget(make_label(label))
            row.addWidget(widget, 1)
            pin_layout.addLayout(row)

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

        self.pinterest_metadata_cb = QCheckBox("Save pin metadata (.json)")
        self.pinterest_metadata_cb.setChecked(settings.get("pinterest_save_metadata", False))
        self.pinterest_thumbnail_cb = QCheckBox("Save a separate thumbnail for videos")
        self.pinterest_thumbnail_cb.setChecked(settings.get("pinterest_save_thumbnail", False))
        self.pinterest_duplicates_cb = QCheckBox("Skip pins whose output file already exists")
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
        insta_layout = QVBoxLayout(insta_card)
        insta_layout.setContentsMargins(16, 12, 16, 12); insta_layout.setSpacing(10)

        def insta_row(label, widget):
            row = QHBoxLayout()
            row.addWidget(make_label(label))
            row.addWidget(widget, 1)
            insta_layout.addLayout(row)

        self.instagram_profile_limit_edit = QLineEdit(str(settings.get("instagram_profile_limit", 0)))
        self.instagram_profile_limit_edit.setPlaceholderText("0 = all public videos")
        insta_row("Profile video limit:", self.instagram_profile_limit_edit)
        self.instagram_retries_edit = QLineEdit(str(settings.get("instagram_retries", 3)))
        self.instagram_retries_edit.setPlaceholderText("3 attempts")
        insta_row("Network retries:", self.instagram_retries_edit)
        self.instagram_max_size_edit = QLineEdit(str(settings.get("instagram_max_filesize_mb", 0)))
        self.instagram_max_size_edit.setPlaceholderText("0 = unlimited (MB)")
        insta_row("Max file size (MB):", self.instagram_max_size_edit)
        self.instagram_metadata_cb = QCheckBox("Save Instagram metadata (.json)")
        self.instagram_metadata_cb.setChecked(settings.get("instagram_save_metadata", False))
        self.instagram_thumbnail_cb = QCheckBox("Save a separate Instagram thumbnail")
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
        save_btn.setFixedHeight(44); save_btn.setFixedWidth(160)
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
