from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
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


class CircularProgress(QWidget):
    """Small circular progress indicator used by queue cards."""

    def __init__(self, size: int = 42, thickness: int = 4, parent=None):
        super().__init__(parent)
        self._thickness = thickness
        self._progress = 0.0
        self._color = T("accent")
        self.setFixedSize(size, size)

    def set_progress(self, value):
        self._progress = max(0.0, min(100.0, float(value or 0)))
        self.update()

    def set_color(self, color: str):
        self._color = color
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(3, 3, max(1, self.width() - 6), max(1, self.height() - 6))
        background = QPen(QColor(T("bg4")), self._thickness)
        background.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(background)
        painter.drawArc(rect, 0, 360 * 16)
        progress = QPen(QColor(self._color), self._thickness)
        progress.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(progress)
        painter.drawArc(rect, 90 * 16, -int(self._progress * 360 * 16 / 100))
        font = QFont(painter.font())
        font.setBold(True)
        font.setPointSize(max(7, self.height() // 7))
        painter.setFont(font)
        painter.setPen(QColor(T("text0")))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{int(self._progress)}%")
        painter.end()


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
