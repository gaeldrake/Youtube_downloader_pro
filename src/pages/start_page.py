from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMessageBox, QTextEdit,
    QVBoxLayout, QWidget,
)

from ..link_queue import link_queue
from ..settings_history import history
from ..themes import T
from ..ui_helpers import make_btn, make_label, pill
from ..utils import validate_url


class StartPage(QWidget):
    open_float_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._url_entry: Optional[QLineEdit] = None
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.setContentsMargins(60, 40, 60, 40)

        card = QFrame(); card.setObjectName("card"); card.setFixedWidth(520)
        c_layout = QVBoxLayout(card)
        c_layout.setSpacing(16); c_layout.setContentsMargins(32, 32, 32, 32)

        icon_lbl = make_label("▶", size=38, color=T("accent"))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(icon_lbl)

        title = make_label("Quick Download", obj_name="page_title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(title)

        sub = make_label(
            "Open the floating download window to quickly paste and download media.\n"
            "YouTube, Pinterest and Facebook URLs copied to the clipboard are detected automatically.\n"
            "You can also paste a link here, drag-and-drop links, or use batch import.",
            color=T("text2"))
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter); sub.setWordWrap(True)
        c_layout.addWidget(sub)
        open_float_btn = make_btn(
            "Open Download Window", "btn_primary",
            callback=lambda _checked=False: self.open_float_requested.emit(),
        )
        open_float_btn.setFixedHeight(44)
        c_layout.addWidget(open_float_btn)
        c_layout.addSpacing(8)

        url_row = QHBoxLayout()
        self._url_entry = QLineEdit()
        self._url_entry.setObjectName("url_bar")
        self._url_entry.setPlaceholderText("YouTube, Pinterest or Facebook URL  (Ctrl+L to focus)")
        self._url_entry.setFixedHeight(46)
        self._url_entry.returnPressed.connect(self._on_submit)
        url_row.addWidget(self._url_entry)

        add_btn = make_btn("Add", "btn_primary", callback=self._on_submit)
        add_btn.setFixedHeight(46); add_btn.setFixedWidth(80)
        url_row.addWidget(add_btn)
        c_layout.addLayout(url_row)

        self.status_lbl = make_label("", color=T("success"))
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(self.status_lbl)
        c_layout.addSpacing(8)

        shortcut_hint = make_label("Tip: press ? anywhere for keyboard shortcuts", color=T("text3"))
        shortcut_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(shortcut_hint)

        tips_row = QHBoxLayout()
        for tip in ["Video", "Playlist", "Pinterest", "Facebook", "Boards / Images"]:
            tips_row.addWidget(pill("✓ " + tip, "success"))
        c_layout.addLayout(tips_row)

        c_layout.addSpacing(12)
        batch_title = make_label("BATCH IMPORT", "section_label")
        c_layout.addWidget(batch_title)

        self.batch_entry = QTextEdit()
        self.batch_entry.setPlaceholderText("Paste multiple URLs here, one per line…")
        self.batch_entry.setMaximumHeight(100)
        self.batch_entry.setStyleSheet(f"""
            QTextEdit {{
                background: {T('bg3')}; border: 1.5px solid {T('border')};
                border-radius: 8px; padding: 8px; color: {T('text0')};
            }}
            QTextEdit:focus {{ border-color: {T('accent')}; }}
        """)
        c_layout.addWidget(self.batch_entry)
        batch_row = QHBoxLayout()
        batch_btn = make_btn("Add All URLs", "btn_secondary", callback=self._batch_add)
        import_btn = make_btn("Import .txt…", "btn_secondary", callback=self._import_batch_file)
        clear_btn = make_btn("Clear", "btn_icon", callback=lambda _checked=False: self.batch_entry.clear())
        batch_row.addWidget(batch_btn)
        batch_row.addWidget(import_btn)
        batch_row.addWidget(clear_btn)
        batch_row.addStretch()
        c_layout.addLayout(batch_row)

        outer.addWidget(card)

        self.stats_row = QHBoxLayout()
        self.stats_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addLayout(self.stats_row)
        self._refresh_stats()

    def focus_url(self):
        if self._url_entry:
            self._url_entry.setFocus()
            self._url_entry.selectAll()

    def _on_submit(self):
        url = self._url_entry.text().strip()
        if not url:
            return
        if not validate_url(url):
            self._set_status("⚠ Not a valid YouTube, Pinterest or Facebook URL", T("warning"))
            return
        result = link_queue.add(url)
        if result:
            self._set_status("✓ Link added to queue — switch to Pending Links", T("success"))
            self._url_entry.clear()
        else:
            self._set_status("ℹ Already in queue", T("info"))

    def _batch_add(self):
        text = self.batch_entry.toPlainText()
        urls = [
            line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        added = sum(1 for u in urls if validate_url(u) and link_queue.add(u))
        self.batch_entry.clear()
        self._set_status(f"✓ Added {added} of {len(urls)} URLs", T("success"))

    def _import_batch_file(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Import URLs", "", "Text files (*.txt);;All files (*)",
        )
        if not filepath:
            return
        try:
            with open(filepath, encoding="utf-8-sig") as handle:
                content = handle.read()
        except (OSError, UnicodeError) as exc:
            QMessageBox.warning(self, "Import URLs", f"Could not read the file:\n{exc}")
            return
        self.batch_entry.setPlainText(content)
        count = sum(
            1 for line in content.splitlines()
            if line.strip() and not line.strip().startswith("#")
        )
        self._set_status(f"Imported {count} URL(s) — click Add All URLs", T("info"))

    def _set_status(self, msg: str, color: str):
        self.status_lbl.setText(msg)
        self.status_lbl.setStyleSheet(f"color: {color};")
        QTimer.singleShot(3000, lambda: self.status_lbl.setText(""))

    def _refresh_stats(self):
        while self.stats_row.count():
            item = self.stats_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        st = history.stats()
        for label, value, color_key in [
            ("Downloads", str(st["total"]),     "info"),
            ("Completed", str(st["completed"]), "success"),
            ("Failed",    str(st["failed"]),    "error"),
        ]:
            card = QFrame(); card.setObjectName("card")
            cl   = QVBoxLayout(card); cl.setContentsMargins(20, 12, 20, 12); cl.setSpacing(4)
            v = make_label(value, bold=True, size=20, color=T(color_key))
            v.setAlignment(Qt.AlignmentFlag.AlignCenter)
            k = make_label(label, color=T("text2"))
            k.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cl.addWidget(v); cl.addWidget(k)
            self.stats_row.addWidget(card)
