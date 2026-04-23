from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLineEdit, QComboBox, QCheckBox, QScrollArea, QFileDialog, QMessageBox
from PySide6.QtCore import Qt
from pathlib import Path
from typing import Callable

from ..ui_helpers import make_label, make_btn
from ..settings_history import settings
from ..download_manager import download_manager
from ..utils import get_download_dir, VIDEO_QUALITIES, AUDIO_QUALITIES, VIDEO_FORMATS, AUDIO_FORMATS
from ..themes import THEMES, T

class SettingsPage(QWidget):
    def __init__(self, on_theme_change: Callable = None, parent=None):
        super().__init__(parent)
        self._on_theme_change = on_theme_change
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(30, 25, 30, 20)
        outer.setSpacing(0)
        outer.addWidget(make_label("Settings", "page_title"))
        outer.addSpacing(20)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(20)
        layout.setContentsMargins(0, 0, 16, 20)
        scroll.setWidget(container)
        outer.addWidget(scroll)

        # Download path
        layout.addWidget(make_label("DOWNLOAD LOCATION", "section_label"))
        path_card = QFrame()
        path_card.setObjectName("card")
        pl = QHBoxLayout(path_card)
        pl.setContentsMargins(16, 12, 16, 12)
        self.path_lbl = make_label(settings.get("download_path"), color=T("text1"))
        self.path_lbl.setWordWrap(True)
        pl.addWidget(self.path_lbl)
        browse_btn = make_btn("Browse…", "btn_secondary", callback=self._browse)
        browse_btn.setFixedWidth(90)
        pl.addWidget(browse_btn)
        layout.addWidget(path_card)

        # Theme
        layout.addWidget(make_label("THEME", "section_label"))
        theme_card = QFrame()
        theme_card.setObjectName("card")
        tl = QHBoxLayout(theme_card)
        tl.setContentsMargins(16, 12, 16, 12)
        tl.addWidget(make_label("Color Theme:"))
        self.theme_combo = QComboBox()
        for key, t in THEMES.items():
            self.theme_combo.addItem(t["name"], key)
        cur = settings.get("theme", "midnight")
        idx = list(THEMES.keys()).index(cur) if cur in THEMES else 0
        self.theme_combo.setCurrentIndex(idx)
        tl.addWidget(self.theme_combo)
        tl.addStretch()
        layout.addWidget(theme_card)

        # Video
        layout.addWidget(make_label("VIDEO DEFAULTS", "section_label"))
        vid_card = QFrame()
        vid_card.setObjectName("card")
        vl = QHBoxLayout(vid_card)
        vl.setContentsMargins(16, 12, 16, 12)
        vl.setSpacing(16)
        vl.addWidget(make_label("Quality:"))
        self.vq_combo = QComboBox()
        self.vq_combo.addItems(VIDEO_QUALITIES)
        self.vq_combo.setCurrentText(settings.get("video_quality"))
        vl.addWidget(self.vq_combo)
        vl.addWidget(make_label("Format:"))
        self.vf_combo = QComboBox()
        self.vf_combo.addItems(VIDEO_FORMATS)
        self.vf_combo.setCurrentText(settings.get("video_format"))
        vl.addWidget(self.vf_combo)
        vl.addStretch()
        layout.addWidget(vid_card)

        # Audio
        layout.addWidget(make_label("AUDIO DEFAULTS", "section_label"))
        aud_card = QFrame()
        aud_card.setObjectName("card")
        al = QHBoxLayout(aud_card)
        al.setContentsMargins(16, 12, 16, 12)
        al.setSpacing(16)
        al.addWidget(make_label("Quality:"))
        self.aq_combo = QComboBox()
        self.aq_combo.addItems(AUDIO_QUALITIES)
        self.aq_combo.setCurrentText(settings.get("audio_quality"))
        al.addWidget(self.aq_combo)
        al.addWidget(make_label("Format:"))
        self.af_combo = QComboBox()
        self.af_combo.addItems(AUDIO_FORMATS)
        self.af_combo.setCurrentText(settings.get("audio_format"))
        al.addWidget(self.af_combo)
        al.addStretch()
        layout.addWidget(aud_card)

        # Subtitles
        layout.addWidget(make_label("SUBTITLES", "section_label"))
        sub_card = QFrame()
        sub_card.setObjectName("card")
        sl = QHBoxLayout(sub_card)
        sl.setContentsMargins(16, 12, 16, 12)
        sl.setSpacing(16)
        self.subs_cb = QCheckBox("Download Subtitles")
        self.subs_cb.setChecked(settings.get("write_subs"))
        sl.addWidget(self.subs_cb)
        sl.addWidget(make_label("Language Code:"))
        self.sub_lang_edit = QLineEdit(settings.get("sub_lang"))
        self.sub_lang_edit.setFixedWidth(60)
        sl.addWidget(self.sub_lang_edit)
        sl.addStretch()
        layout.addWidget(sub_card)

        # Advanced
        layout.addWidget(make_label("ADVANCED", "section_label"))
        adv_card = QFrame()
        adv_card.setObjectName("card")
        av = QVBoxLayout(adv_card)
        av.setContentsMargins(16, 12, 16, 12)
        av.setSpacing(10)
        conc_row = QHBoxLayout()
        conc_row.addWidget(make_label("Concurrent Downloads:"))
        self.conc_combo = QComboBox()
        self.conc_combo.addItems(["1","2","3","4","5","6"])
        self.conc_combo.setCurrentText(str(settings.get("max_concurrent")))
        conc_row.addWidget(self.conc_combo)
        conc_row.addStretch()
        av.addLayout(conc_row)

        self.autopaste_cb = QCheckBox("Auto-detect clipboard URLs")
        self.autopaste_cb.setChecked(settings.get("auto_paste"))
        self.sponsorblock_cb = QCheckBox("Remove sponsor segments (SponsorBlock)")
        self.sponsorblock_cb.setChecked(settings.get("sponsorblock"))
        self.embed_thumb_cb = QCheckBox("Embed thumbnail in file (requires FFmpeg)")
        self.embed_thumb_cb.setChecked(settings.get("embed_thumbnail"))
        self.playlist_folder_cb = QCheckBox("Save playlist videos in a subfolder")
        self.playlist_folder_cb.setChecked(settings.get("prefer_playlist_folder"))

        for cb in [self.autopaste_cb, self.sponsorblock_cb,
                   self.embed_thumb_cb, self.playlist_folder_cb]:
            av.addWidget(cb)
        layout.addWidget(adv_card)

        # Playlist
        layout.addWidget(make_label("PLAYLIST OPTIONS", "section_label"))
        pl_card = QFrame()
        pl_card.setObjectName("card")
        pll = QHBoxLayout(pl_card)
        pll.setContentsMargins(16, 12, 16, 12)
        pll.setSpacing(16)
        pll.addWidget(make_label("Start at index:"))
        self.pl_start = QLineEdit(str(settings.get("playlist_start")))
        self.pl_start.setFixedWidth(60)
        pll.addWidget(self.pl_start)
        pll.addWidget(make_label("Max items (0 = all):"))
        self.pl_max = QLineEdit(str(settings.get("playlist_max")))
        self.pl_max.setFixedWidth(60)
        pll.addWidget(self.pl_max)
        pll.addStretch()
        layout.addWidget(pl_card)

        save_btn = make_btn("Save Settings", "btn_primary", callback=self._save)
        save_btn.setFixedHeight(44)
        save_btn.setFixedWidth(160)
        layout.addWidget(save_btn)
        layout.addStretch()

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, "Select Download Folder",
                                                self.path_lbl.text())
        if path:
            self.path_lbl.setText(path)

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

        settings.set("download_path", dl_path)
        settings.set("video_quality", self.vq_combo.currentText())
        settings.set("video_format", self.vf_combo.currentText())
        settings.set("audio_quality", self.aq_combo.currentText())
        settings.set("audio_format", self.af_combo.currentText())
        settings.set("auto_paste", self.autopaste_cb.isChecked())
        settings.set("sponsorblock", self.sponsorblock_cb.isChecked())
        settings.set("embed_thumbnail", self.embed_thumb_cb.isChecked())
        settings.set("prefer_playlist_folder", self.playlist_folder_cb.isChecked())
        settings.set("write_subs", self.subs_cb.isChecked())
        settings.set("sub_lang", (self.sub_lang_edit.text().strip() or "en"))

        def _int_field(widget, default: int, min_val: int = 0) -> int:
            try:
                v = int(widget.text())
                return max(min_val, v)
            except (ValueError, AttributeError):
                return default

        settings.set("max_concurrent", _int_field(self.conc_combo, 3, 1))
        settings.set("playlist_start", _int_field(self.pl_start, 1, 1))
        settings.set("playlist_max", _int_field(self.pl_max, 0, 0))

        new_theme = self.theme_combo.currentData()
        if new_theme != settings.get("theme"):
            settings.set("theme", new_theme)
            if self._on_theme_change:
                self._on_theme_change(new_theme)

        download_manager.max_workers = settings.get("max_concurrent")
        QMessageBox.information(self, "Settings", "Settings saved successfully!")
