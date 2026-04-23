from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLineEdit, QMessageBox
from PySide6.QtCore import Qt

from ..ui_helpers import make_label, make_btn, scroll_area, empty_state, sep
from ..settings_history import history
from ..utils import fmt_bytes
from ..themes import T

class HistoryPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 25, 30, 20)
        layout.setSpacing(16)

        hdr = QHBoxLayout()
        hdr.addWidget(make_label("Download History", "page_title"))
        hdr.addStretch()
        self.total_lbl = make_label("", color=T("text2"))
        hdr.addWidget(self.total_lbl)
        clear_btn = make_btn("Clear All", "btn_danger", callback=self._clear)
        clear_btn.setFixedHeight(36)
        hdr.addWidget(clear_btn)
        layout.addLayout(hdr)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search history… (title or URL)")
        self.search.setFixedHeight(40)
        self.search.textChanged.connect(self.refresh)
        layout.addWidget(self.search)

        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setSpacing(5)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll_area(self.list_container))
        self.refresh()

    def refresh(self):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        entries = history.get_all()
        q = self.search.text().lower()
        if q:
            entries = [e for e in entries
                       if q in e.get("title", "").lower() or q in e.get("url", "").lower()]

        self.total_lbl.setText(f"{len(entries)} entries")
        if not entries:
            self.list_layout.addWidget(
                empty_state("☰", "No history found",
                            "Your completed and failed downloads will appear here"))
            return

        for entry in entries[:200]:
            self.list_layout.addWidget(self._make_row(entry))

    def _make_row(self, entry: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 10, 14, 10)

        ok = entry.get("status") == "completed"
        dot = QFrame()
        dot.setStyleSheet(f"""
            background: {T('success') if ok else T('error')};
            border-radius: 4px;
            min-width:8px; max-width:8px; min-height:8px; max-height:8px;
        """)
        row.addWidget(dot)

        info = QVBoxLayout()
        info.setSpacing(2)
        title = entry.get("title", "Unknown")[:65]
        info.addWidget(make_label(title, bold=True))
        meta = f"{entry.get('type','').upper()}  ·  {entry.get('quality','')}  ·  {entry.get('format','').upper()}"
        if entry.get("filesize"):
            meta += f"  ·  {fmt_bytes(entry['filesize'])}"
        if entry.get("is_playlist"):
            meta += "  ·  PLAYLIST"
        if not ok and entry.get("error"):
            meta += f"  ·  {entry.get('error','')[:60]}"
        info.addWidget(make_label(meta, color=T("text2" if ok else "error")))
        row.addLayout(info)
        row.addStretch()

        ts = entry.get("timestamp", "")[:16].replace("T", "  ")
        row.addWidget(make_label(ts, color=T("text3")))
        return card

    def _clear(self):
        if QMessageBox.question(
                self, "Clear History", "Delete all download history?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            history.clear()
            self.refresh()
