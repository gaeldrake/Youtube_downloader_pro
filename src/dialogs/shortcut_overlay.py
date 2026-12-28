from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QDialog, QFrame

from ..theme import D
from ..themes import T
from ..components import make_btn, make_label, sep, make_hbox, make_vbox, make_grid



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
        ("Drag & Drop",   "Drop YouTube links anywhere on the window"),
    ]),
]

class ShortcutOverlay(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self._build()

    def _build(self):
        outer = make_vbox(self)
        outer.setContentsMargins(D("space_24"), D("space_24"), D("space_24"), D("space_24"))

        card = QFrame()
        card.setObjectName("modal_dialog")
        layout = make_vbox(card)
        layout.setContentsMargins(D("card_padding_large"), D("card_padding_large"), D("card_padding_large"), D("card_padding_large"))
        layout.setSpacing(D("space_16"))

        hdr = make_hbox()
        hdr.addWidget(make_label("Keyboard Shortcuts", "card_title", bold=True))
        hdr.addStretch()
        close = make_btn("", "btn_icon", icon="material:close", callback=self.close)
        close.setFixedSize(D("icon_button_size"), D("icon_button_size"))
        hdr.addWidget(close)
        layout.addLayout(hdr)
        layout.addWidget(sep())

        grid = make_grid()
        grid.setHorizontalSpacing(D("space_24"))
        grid.setVerticalSpacing(D("space_16"))

        for index, (section, items) in enumerate(SHORTCUT_REFERENCE):
            col = make_vbox()
            col.setSpacing(D("space_8"))
            col.addWidget(make_label(section.upper(), "section_label"))
            for key, desc in items:
                row = make_hbox()
                key_lbl = make_label(key, "shortcut_key")
                key_lbl.setFixedWidth(D("shortcut_key_width"))
                row.addWidget(key_lbl)
                desc_lbl = make_label(desc, color=T("text1"))
                desc_lbl.setWordWrap(True)
                row.addWidget(desc_lbl, 1)
                col.addLayout(row)
            col.addStretch()
            grid.addLayout(col, index // 2, index % 2)

        layout.addLayout(grid)

        close_btn = make_btn("Close  (Esc)", "btn_secondary", callback=self.close)
        close_btn.setMinimumHeight(D("control_height"))
        layout.addWidget(close_btn)

        outer.addWidget(card)

        QShortcut(QKeySequence("Escape"), self).activated.connect(self.close)
