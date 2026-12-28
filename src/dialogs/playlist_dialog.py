from typing import List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QDialog,
    QDialogButtonBox, QFrame, QHeaderView, QScrollArea, QTableWidget,
    QTableWidgetItem, QWidget,
)

from ..link_queue import LinkItem
from ..settings_history import build_config, settings
from ..theme import D
from ..themes import T
from ..components import (
    FlowLayout, make_btn, make_label, pill, sep, make_hbox, make_vbox, make_combo,
)

from ..utils import (
    AUDIO_FORMATS, AUDIO_QUALITIES, VIDEO_FORMATS, VIDEO_QUALITIES, is_pinterest_url,
)


class PlaylistDialog(QDialog):
    def __init__(self, link_item: LinkItem, parent=None):
        super().__init__(parent)
        self.link_item = link_item
        self._pinterest = is_pinterest_url(link_item.url) or (
            (link_item.video_info or {}).get("source") == "pinterest")
        self.setWindowTitle("Board — Select Pins" if self._pinterest else "Playlist — Select Videos")
        self.setObjectName("modal_dialog")
        self.setMinimumSize(D("dialog_min_width"), D("dialog_min_height"))
        self.resize(D("dialog_width"), D("dialog_height"))
        app = QApplication.instance()
        if app is not None:
            self.setStyleSheet(app.styleSheet())
        self._build()

    def _build(self):
        # Keep the dialog compact even when a playlist has a long title or
        # many entries.  The content scrolls vertically; the horizontal
        # scrollbar stays disabled so controls cannot be clipped off-screen.
        dialog_layout = make_vbox(self, margins=0, spacing=0)
        scroll = QScrollArea()
        scroll.setObjectName("playlist_scroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumSize(0, 0)
        content = QWidget()
        content.setMinimumSize(0, 0)
        layout = make_vbox(content)
        layout.setSpacing(D("space_16"))
        layout.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding"))
        scroll.setWidget(content)
        dialog_layout.addWidget(scroll, 1)

        hdr = make_hbox()
        title = make_label(self.link_item.title or "Playlist", "card_title", bold=True)
        count = pill(
            f"{self.link_item.playlist_count} pins" if self._pinterest
            else f"{self.link_item.playlist_count} videos", "playlist")
        hdr.addWidget(title, 1); hdr.addWidget(count)
        layout.addLayout(hdr)
        layout.addWidget(make_label(
            "Pinterest board" if self._pinterest else f"Channel: {self.link_item.channel}",
            color=T("text2")))
        layout.addWidget(sep())

        sel_row = make_hbox()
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
        self.table.setColumnWidth(0, D("table_check_column_width")); self.table.setColumnWidth(1, D("table_index_column_width"))
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.verticalHeader().setVisible(False)

        self._checks: List[QCheckBox] = []
        for i, entry in enumerate(entries):
            cb = QCheckBox(); cb.setFixedHeight(D("control_height")); cb.setChecked(True)
            cb.stateChanged.connect(self._update_count)
            self._checks.append(cb)
            cb_widget = QWidget()
            cb_layout = make_hbox(cb_widget)
            cb_layout.addWidget(cb); cb_layout.setContentsMargins(D("space_8"), 0, 0, 0)
            self.table.setCellWidget(i, 0, cb_widget)
            self.table.setItem(i, 1, QTableWidgetItem(str(i+1)))
            self.table.setItem(i, 2, QTableWidgetItem(entry.get("title","Unknown")))
            self.table.setRowHeight(i, D("table_row_height"))
        layout.addWidget(self.table)

        layout.addWidget(sep())
        cfg_row = FlowLayout()
        cfg_row.setSpacing(D("space_8"))

        def add_config_pair(label_text, combo):
            pair = QWidget()
            pair_layout = make_hbox(pair, spacing="space_8")
            pair_layout.addWidget(make_label(label_text))
            pair_layout.addWidget(combo)
            cfg_row.addWidget(pair)

        self.type_combo = make_combo()
        self.type_combo.addItems(
            ["Media (Auto)", "Video", "Audio Only"] if self._pinterest
            else ["Video", "Audio Only"])
        add_config_pair("Type:", self.type_combo)
        self.quality_combo = make_combo(); self.quality_combo.addItems(VIDEO_QUALITIES)
        self.quality_combo.setCurrentText(settings.get("video_quality"))
        add_config_pair("Quality:", self.quality_combo)
        self.format_combo = make_combo(); self.format_combo.addItems(VIDEO_FORMATS)
        self.format_combo.setCurrentText(settings.get("video_format"))
        add_config_pair("Format:", self.format_combo)
        layout.addLayout(cfg_row)
        self.type_combo.currentIndexChanged.connect(self._on_type_change)

        note = make_label(
            "Note: per-item audio language and clipping aren't available for bulk "
            "playlist downloads — use the global preferred language in Settings.",
            color=T("text3"))
        note.setWordWrap(True)
        layout.addWidget(note)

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
        is_audio = idx == (2 if self._pinterest else 1)
        self.quality_combo.clear(); self.format_combo.clear()
        if is_audio:
            self.quality_combo.addItems(AUDIO_QUALITIES)
            self.format_combo.addItems(AUDIO_FORMATS)
        else:
            self.quality_combo.addItems(VIDEO_QUALITIES)
            self.format_combo.addItems(VIDEO_FORMATS)
            if self._pinterest:
                self.quality_combo.setCurrentText(settings.get("video_quality"))
                self.format_combo.setCurrentText(settings.get("video_format"))

    def get_config(self):
        index = self.type_combo.currentIndex()
        if self._pinterest and index == 0:
            dl_type = "auto"
        else:
            is_audio = index == (2 if self._pinterest else 1)
            dl_type = "audio" if is_audio else "video"
        selected_indices = [i for i, cb in enumerate(self._checks) if cb.isChecked()]
        cfg = build_config(
            dl_type,
            quality=self.quality_combo.currentText(),
            fmt=self.format_combo.currentText().lower(),
        )
        cfg["selected_indices"] = selected_indices
        return cfg
