from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .themes import T


def make_label(text, obj_name=None, parent=None, bold=False, size=None, color=None):
    lbl = QLabel(text, parent)
    if obj_name:
        lbl.setObjectName(obj_name)
    if bold:
        f = lbl.font(); f.setBold(True); lbl.setFont(f)
    if size:
        f = lbl.font(); f.setPointSize(size); lbl.setFont(f)
    if color:
        lbl.setStyleSheet(f"color: {color};")
    return lbl

def make_btn(text, obj_name="btn_primary", parent=None, callback=None):
    btn = QPushButton(text, parent)
    btn.setObjectName(obj_name)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if callback:
        btn.clicked.connect(callback)
    return btn

def sep(parent=None, vertical=False):
    line = QFrame(parent)
    line.setFrameShape(QFrame.Shape.VLine if vertical else QFrame.Shape.HLine)
    line.setStyleSheet(f"color: {T('border')};")
    return line

def pill(text, style="info", parent=None):
    lbl = QLabel(text, parent)
    lbl.setObjectName(f"pill_{style}")
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return lbl

def scroll_area(widget, parent=None):
    sa = QScrollArea(parent)
    sa.setWidget(widget)
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return sa

def empty_state(icon: str, title: str, subtitle: str = "", parent=None) -> QWidget:
    container = QWidget(parent)
    layout = QVBoxLayout(container)
    layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.setSpacing(8)

    icon_lbl = QLabel(icon)
    icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    icon_lbl.setStyleSheet(f"font-size: 36px; color: {T('text3')};")
    layout.addWidget(icon_lbl)

    title_lbl = make_label(title, bold=True, color=T("text2"))
    title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(title_lbl)

    if subtitle:
        sub_lbl = make_label(subtitle, color=T("text3"))
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_lbl.setWordWrap(True)
        layout.addWidget(sub_lbl)

    return container

# ═══════════════════════════════════════════════════════════════════════════════
#  KEYBOARD SHORTCUTS OVERLAY
# ═══════════════════════════════════════════════════════════════════════════════
