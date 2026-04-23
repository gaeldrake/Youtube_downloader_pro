from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
                               QCheckBox, QWidget, QComboBox, QDialogButtonBox)
from PySide6.QtCore import Qt
from ..ui_helpers import make_label, make_btn, pill, sep
from ..utils import VIDEO_QUALITIES, AUDIO_QUALITIES, VIDEO_FORMATS, AUDIO_FORMATS
from ..settings_history import settings
from ..link_queue import LinkItem

class PlaylistDialog(QDialog):
    def __init__(self, link_item: LinkItem, parent=None):
        super().__init__(parent)
        self.link_item = link_item
        self.setWindowTitle("Playlist — Select Videos")
        self.setMinimumSize(600, 500)
        self.setStyleSheet(parent.styleSheet() if parent else "")
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        hdr = QHBoxLayout()
        title = make_label(self.link_item.title[:60] or "Playlist", bold=True, size=14)
        count = pill(f"{self.link_item.playlist_count} videos", "playlist")
        hdr.addWidget(title); hdr.addStretch(); hdr.addWidget(count)
        layout.addLayout(hdr)
        layout.addWidget(make_label(f"Channel: {self.link_item.channel}", color="#8b949e"))
        layout.addWidget(sep())

        sel_row = QHBoxLayout()
        sel_all  = make_btn("Select All",  "btn_secondary", callback=self._select_all)
        sel_none = make_btn("Select None", "btn_secondary", callback=self._select_none)
        self._count_lbl = make_label("All selected")
        sel_row.addWidget(sel_all); sel_row.addWidget(sel_none)
        sel_row.addStretch(); sel_row.addWidget(self._count_lbl)
        layout.addLayout(sel_row)

        entries = self.link_item.playlist_entries
        self.table = QTableWidget(len(entries), 3)
        self.table.setHorizontalHeaderLabels(["", "#", "Title"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 40); self.table.setColumnWidth(1, 50)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.verticalHeader().setVisible(False)

        self._checks: list = []
        for i, entry in enumerate(entries):
            cb = QCheckBox(); cb.setChecked(True)
            cb.stateChanged.connect(self._update_count)
            self._checks.append(cb)
            cb_widget = QWidget()
            cb_layout = QHBoxLayout(cb_widget)
            cb_layout.addWidget(cb); cb_layout.setContentsMargins(8, 0, 0, 0)
            self.table.setCellWidget(i, 0, cb_widget)
            self.table.setItem(i, 1, QTableWidgetItem(str(i+1)))
            self.table.setItem(i, 2, QTableWidgetItem(entry.get("title","Unknown")))
            self.table.setRowHeight(i, 36)
        layout.addWidget(self.table)

        layout.addWidget(sep())
        cfg_row = QHBoxLayout()
        cfg_row.addWidget(make_label("Type:"))
        self.type_combo = QComboBox(); self.type_combo.addItems(["Video", "Audio Only"])
        cfg_row.addWidget(self.type_combo)
        cfg_row.addWidget(make_label("Quality:"))
        self.quality_combo = QComboBox(); self.quality_combo.addItems(VIDEO_QUALITIES)
        self.quality_combo.setCurrentText(settings.get("video_quality"))
        cfg_row.addWidget(self.quality_combo)
        cfg_row.addWidget(make_label("Format:"))
        self.format_combo = QComboBox(); self.format_combo.addItems(VIDEO_FORMATS)
        self.format_combo.setCurrentText(settings.get("video_format"))
        cfg_row.addWidget(self.format_combo)
        cfg_row.addStretch()
        layout.addLayout(cfg_row)
        self.type_combo.currentIndexChanged.connect(self._on_type_change)

        btns = QDialogButtonBox()
        dl_btn = make_btn("Download Selected", "btn_primary"); dl_btn.clicked.connect(self.accept)
        cancel_btn = make_btn("Cancel", "btn_secondary"); cancel_btn.clicked.connect(self.reject)
        btns.addButton(dl_btn, QDialogButtonBox.ButtonRole.AcceptRole)
        btns.addButton(cancel_btn, QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(btns)
        self._update_count()

    def _select_all(self):
        for cb in self._checks: cb.setChecked(True)
    def _select_none(self):
        for cb in self._checks: cb.setChecked(False)
    def _update_count(self):
        n = sum(1 for cb in self._checks if cb.isChecked())
        self._count_lbl.setText(f"{n} selected")

    def _on_type_change(self, idx):
        is_audio = idx == 1
        self.quality_combo.clear(); self.format_combo.clear()
        from ..utils import AUDIO_QUALITIES, AUDIO_FORMATS, VIDEO_QUALITIES, VIDEO_FORMATS
        if is_audio:
            self.quality_combo.addItems(AUDIO_QUALITIES)
            self.format_combo.addItems(AUDIO_FORMATS)
        else:
            self.quality_combo.addItems(VIDEO_QUALITIES)
            self.format_combo.addItems(VIDEO_FORMATS)

    def get_config(self):
        is_audio = self.type_combo.currentIndex() == 1
        selected_indices = [i for i, cb in enumerate(self._checks) if cb.isChecked()]
        return {
            "type":             "audio" if is_audio else "video",
            "quality":          self.quality_combo.currentText(),
            "format":           self.format_combo.currentText().lower(),
            "selected_indices": selected_indices,
            "subs":             settings.get("write_subs"),
            "sub_lang":         settings.get("sub_lang"),
            "embed_thumb":      settings.get("embed_thumbnail"),
        }
