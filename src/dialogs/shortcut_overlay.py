from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QFrame
from PySide6.QtCore import Qt
from PySide6.QtGui import QShortcut, QKeySequence
from ..ui_helpers import make_label, make_btn, sep

SHORTCUT_REFERENCE = [
    ("Navigation", [
        ("Ctrl+1 … 5",    "Switch between pages"),
        ("F5",            "Refresh current page"),
    ]),
    ("URL Input", [
        ("Ctrl+L",        "Focus URL bar (Start page)"),
        ("Enter",         "Add URL"),
    ]),
    ("Downloads", [
        ("Ctrl+D",        "Download all available links"),
        ("Ctrl+R",        "Retry all failed links/downloads"),
        ("Ctrl+Shift+C",  "Cancel all active downloads"),
    ]),
    ("Interface", [
        ("?",             "Show this shortcuts overlay"),
        ("Esc",           "Close this overlay"),
    ]),
]

class ShortcutOverlay(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)

        card = QFrame()
        card.setObjectName("shortcut_overlay")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        hdr = QHBoxLayout()
        hdr.addWidget(make_label("⌨  Keyboard Shortcuts", bold=True, size=14))
        hdr.addStretch()
        close = make_btn("✕", "btn_icon", callback=self.close)
        close.setFixedSize(28, 28)
        hdr.addWidget(close)
        layout.addLayout(hdr)
        layout.addWidget(sep())

        grid = QHBoxLayout()
        grid.setSpacing(32)

        from ..themes import T
        for section, items in SHORTCUT_REFERENCE:
            col = QVBoxLayout()
            col.setSpacing(8)
            col.addWidget(make_label(section.upper(), "section_label"))
            for key, desc in items:
                row = QHBoxLayout()
                key_lbl = QLabel(key)
                key_lbl.setObjectName("shortcut_key")
                key_lbl.setFixedWidth(130)
                row.addWidget(key_lbl)
                row.addWidget(make_label(desc, color=T("text1")))
                col.addLayout(row)
            col.addStretch()
            grid.addLayout(col)

        layout.addLayout(grid)

        close_btn = make_btn("Close  (Esc)", "btn_secondary", callback=self.close)
        close_btn.setFixedHeight(38)
        layout.addWidget(close_btn)

        outer.addWidget(card)

        QShortcut(QKeySequence("Escape"), self).activated.connect(self.close)