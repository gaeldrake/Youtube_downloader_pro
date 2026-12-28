import uuid

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QMessageBox, QWidget,
)

from ..download_manager import DLItem, download_manager
from ..link_queue import LinkItem
from ..settings_history import build_config, config_for_link, history, settings
from ..theme import D
from ..themes import T
from ..components import (
    FlowLayout, empty_state, make_btn, make_elided_label, make_label, scroll_area,
    make_hbox, make_vbox, make_status_dot, make_line_edit, make_combo,
)
from ..text_utils import display_error

from ..utils import fmt_bytes, is_instagram_profile_url, validate_url


class HistoryPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()

    def _build(self):
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin")); layout.setSpacing(D("card_gap"))

        hdr = FlowLayout()
        hdr.setSpacing(D("space_8"))
        hdr.addWidget(make_label("Download History", "page_title", word_wrap=False))
        self.total_lbl = make_label("", color=T("text2"), word_wrap=False)
        hdr.addWidget(self.total_lbl)
        export_btn = make_btn("Export CSV", "btn_secondary", callback=self._export_csv, icon="material:upload")
        export_btn.setMinimumHeight(D("control_height")); hdr.addWidget(export_btn)
        clear_btn = make_btn("Clear All", "btn_danger", callback=self._clear, icon="material:delete")
        clear_btn.setMinimumHeight(D("control_height")); hdr.addWidget(clear_btn)
        layout.addLayout(hdr)

        filt_row = make_hbox()
        self.search = make_line_edit(); self.search.setPlaceholderText("Search history… (title or URL)")
        self.search.setMinimumHeight(D("control_height")); self.search.textChanged.connect(self.refresh)
        filt_row.addWidget(self.search, stretch=2)

        self.type_filter = make_combo()
        self.type_filter.addItems(["All Types", "Video", "Audio", "Image", "Thumbnail", "Profile"])
        self.type_filter.currentIndexChanged.connect(self.refresh)
        filt_row.addWidget(self.type_filter)

        self.status_filter = make_combo()
        self.status_filter.addItems(["All Status", "Completed", "Failed"])
        self.status_filter.currentIndexChanged.connect(self.refresh)
        filt_row.addWidget(self.status_filter)
        layout.addLayout(filt_row)

        self.list_container = QWidget()
        self.list_layout    = make_vbox(self.list_container)
        self.list_layout.setSpacing(D("card_gap"))
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll_area(self.list_container))
        self.refresh()

    def refresh(self):
        while isinstance(self.list_layout.count(), int) and self.list_layout.count() > 0:
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                try:
                    widget.setParent(None)
                except (AttributeError, RuntimeError, TypeError):
                    pass
                widget.deleteLater()

        entries = history.get_all()
        query = self.search.text()
        q = query.lower() if isinstance(query, str) else ""
        if q:
            entries = [e for e in entries
                       if q in e.get("title","").lower() or q in e.get("url","").lower()]

        type_value = self.type_filter.currentText()
        type_f = type_value.lower() if isinstance(type_value, str) else "all types"
        if type_f != "all types":
            def entry_type(entry):
                requested = (entry.get("type") or "").lower()
                media_type = (entry.get("media_type") or "").lower()
                if media_type in ("thumbnail", "profile"):
                    return media_type
                if requested in ("video", "audio", "image"):
                    return requested
                return media_type or requested or "video"
            entries = [e for e in entries if entry_type(e) == type_f]

        status_value = self.status_filter.currentText()
        status_f = status_value if isinstance(status_value, str) else "All Status"
        if status_f != "All Status":
            entries = [e for e in entries if e.get("status","").lower() == status_f.lower()]

        self.total_lbl.setText(f"{len(entries)} entries")
        if not entries:
            self.list_layout.addWidget(
                empty_state("material:list", "No history found",
                            "Your completed and failed downloads will appear here"))
            return

        for entry in entries[:200]:
            self.list_layout.addWidget(self._make_row(entry))

    def _make_row(self, entry: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setProperty("history_row", True)
        card.setFixedHeight(D("history_row_height"))
        row = make_hbox(card, spacing="space_8")
        # Six pixels vertically leaves room for a 32 px action inside the
        # exact 48 px row while retaining the 12 px horizontal rhythm.
        row.setContentsMargins(
            D("card_padding"), D("history_row_vertical_padding"),
            D("card_padding"), D("history_row_vertical_padding"),
        )

        ok = entry.get("status") == "completed"
        dot = make_status_dot(T("success" if ok else "error"))
        row.addWidget(dot)

        info = make_vbox(spacing=0)
        title = entry.get("title", "Unknown")
        title_label = make_elided_label(title, bold=True)
        title_label.setFixedHeight(D("history_title_height"))
        info.addWidget(title_label)
        requested_type = entry.get("type", "video") or "video"
        display_type = requested_type
        if requested_type == "auto":
            display_type = entry.get("media_type", "auto")
        meta = f"{str(display_type).upper()}  ·  {entry.get('quality','')}  ·  {entry.get('format','').upper()}"
        if entry.get("source") == "pinterest":
            meta += "  ·  PINTEREST"
        elif entry.get("source") == "facebook":
            meta += "  ·  FACEBOOK"
        elif entry.get("source") == "instagram":
            meta += "  ·  INSTAGRAM"
        if (entry.get("media_type") == "image"
                and str(display_type).lower() != "image"):
            meta += "  ·  IMAGE"
        if entry.get("filesize"):
            meta += f"  ·  {fmt_bytes(entry['filesize'])}"
        if entry.get("is_playlist"):
            meta += "  ·  PLAYLIST"
        if not ok and entry.get("error"):
            meta += f"  ·  {display_error(entry.get('error', ''))}"
        meta_label = make_elided_label(
            meta, "caption", color=T("text2" if ok else "error"),
        )
        meta_label.setFixedHeight(D("history_meta_height"))
        info.addWidget(meta_label)
        info_widget = QWidget()
        info_widget.setLayout(info)
        row.addWidget(info_widget, 1)

        ts = entry.get("timestamp", "")[:16].replace("T", "  ")
        timestamp_label = make_label(
            ts, "caption", color=T("text3"), word_wrap=False,
        )
        row.addWidget(timestamp_label)

        redl_btn = make_btn("Redownload", "btn_secondary", icon="material:refresh",
                            callback=lambda _, e=entry: self._redownload(e))
        redl_btn.setFixedHeight(D("control_height"))
        row.addWidget(redl_btn)
        return card

    def _redownload(self, entry: dict):
        url = entry.get("url", "")
        if is_instagram_profile_url(url) or entry.get("media_type") == "profile":
            QMessageBox.information(
                self, "Instagram profile",
                "Use “Instagram profile…” on the Start page for profile downloads.",
            )
            return
        if not url or not validate_url(url):
            QMessageBox.warning(self, "Cannot Redownload", "Original URL is missing or invalid.")
            return
        is_thumbnail = entry.get("type") == "thumbnail" or entry.get("media_type") == "thumbnail"
        cfg = build_config(
            "video" if is_thumbnail else (entry.get("type", "video") or "video"),
            quality=entry.get("quality") or None,
            fmt=entry.get("format") or None,
        )
        link = LinkItem(
            url=url,
            video_id=str(uuid.uuid4()),
            title=entry.get("title", "Unknown"),
            video_info={
                "source": entry.get("source", "youtube"),
                "media_type": entry.get("media_type", entry.get("type", "video")),
            },
        )
        cfg = config_for_link(link, cfg)
        if is_thumbnail:
            cfg["thumbnail_only"] = True
        if entry.get("media_type"):
            cfg["media_type"] = entry["media_type"]
        if entry.get("pin_id"):
            cfg["pin_id"] = entry["pin_id"]
        if entry.get("facebook_id"):
            cfg["facebook_id"] = entry["facebook_id"]
        if entry.get("instagram_id"):
            cfg["instagram_id"] = entry["instagram_id"]
        if entry.get("instagram_kind"):
            cfg["instagram_kind"] = entry["instagram_kind"]
        if entry.get("instagram_username"):
            cfg["instagram_username"] = entry["instagram_username"]
        if entry.get("duration"):
            cfg["duration"] = entry["duration"]
        dl_item = DLItem(
            id=str(uuid.uuid4()), url=url, title=entry.get("title", "Unknown"),
            config=cfg, save_path=settings.get("download_path"),
            is_playlist=entry.get("is_playlist", False),
        )
        download_manager.enqueue(dl_item)
        QMessageBox.information(self, "Queued", "Added back to the download queue.")

    def _export_csv(self):
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Export Download History", "download_history.csv", "CSV (*.csv)",
        )
        if not filepath:
            return
        if history.export_csv(filepath):
            QMessageBox.information(self, "Export CSV", f"History exported to:\n{filepath}")
        else:
            QMessageBox.warning(self, "Export CSV", "The history could not be exported.")

    def _clear(self):
        if QMessageBox.question(
                self, "Clear History", "Delete all download history?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            history.clear(); self.refresh()
