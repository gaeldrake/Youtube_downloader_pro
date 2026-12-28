"""Reusable, token-driven Qt widgets for the application shell.

This module contains presentation helpers only.  Download, queue, history and
Instagram behavior stays in the existing managers and page logic.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QTableWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QApplication,
    QGraphicsDropShadowEffect,
)

from ..theme import D, ICON_DIR, color_rule, load_inter_font
from ..themes import T
from ..text_utils import display_error, strip_ansi, technical_error


# ---------------------------------------------------------------------------
# Layout and typography helpers


def _dimension(value):
    """Accept either a numeric value or a canonical token name."""
    return D(value) if isinstance(value, str) else value


def configure_layout(layout, margins=0, spacing=None):
    """Apply the mandatory margins and spacing to every Qt layout.

    ``margins`` may be an integer or a four-item sequence.  Token names are
    accepted as well, which keeps screen code free of design constants.
    """
    if isinstance(margins, (int, str)):
        margins = (margins, margins, margins, margins)
    margins = tuple(_dimension(value) for value in margins)
    if len(margins) != 4:
        raise ValueError("margins must contain four values")
    layout.setContentsMargins(*margins)
    layout.setSpacing(D("space_8") if spacing is None else _dimension(spacing))
    return layout


# A descriptive alias used by newer views.
set_layout = configure_layout


def make_hbox(parent=None, margins=0, spacing="space_8") -> QHBoxLayout:
    layout = QHBoxLayout(parent)
    return configure_layout(layout, margins, spacing)


def make_vbox(parent=None, margins=0, spacing="space_8") -> QVBoxLayout:
    layout = QVBoxLayout(parent)
    return configure_layout(layout, margins, spacing)


def make_grid(parent=None, margins=0, spacing="space_8") -> QGridLayout:
    layout = QGridLayout(parent)
    return configure_layout(layout, margins, spacing)


class FlowLayout(QLayout):
    """A flow layout whose badges wrap instead of being clipped."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(D("space_8"))

    def addItem(self, item):
        self._items.append(item)
        try:
            self.invalidate()
        except AttributeError:
            pass

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            item = self._items.pop(index)
            try:
                self.invalidate()
            except AttributeError:
                pass
            return item
        return None

    def expandingDirections(self):
        orientation = getattr(Qt, "Orientation", None)
        if orientation is not None:
            return orientation(0)
        orientations = getattr(Qt, "Orientations", None)
        return orientations(0) if orientations is not None else 0

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        try:
            super().setGeometry(rect)
        except AttributeError:
            pass
        self._do_layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def _visible_items(self):
        visible = []
        for item in self._items:
            widget_getter = getattr(item, "widget", None)
            widget = widget_getter() if callable(widget_getter) else None
            is_hidden = getattr(widget, "isHidden", None)
            if widget is not None and callable(is_hidden) and is_hidden():
                continue
            visible.append(item)
        return visible

    def minimumSize(self):
        width = 0
        height = 0
        for item in self._visible_items():
            try:
                hint = item.minimumSize()
            except AttributeError:
                hint = item.sizeHint()
            width = max(width, hint.width())
            height = max(height, hint.height())
        margins = self.contentsMargins()
        return QSize(
            width + margins.left() + margins.right(),
            height + margins.top() + margins.bottom(),
        )

    def _do_layout(self, rect, test_only):
        x = rect.x()
        y = rect.y()
        line_height = 0
        space_x = self.spacing()
        space_y = self.spacing()
        for item in self._visible_items():
            hint = item.sizeHint()
            next_x = x + hint.width() + space_x
            if next_x - space_x > rect.right() and line_height > 0:
                x = rect.x()
                y = y + line_height + space_y
                next_x = x + hint.width() + space_x
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(x, y, hint.width(), hint.height()))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y()


class ElidedLabel(QLabel):
    """A single-line label which ellipsizes to its actual available width."""

    def __init__(self, text="", parent=None):
        self._full_text = strip_ansi(text)
        super().__init__(self._full_text, parent)
        self.setWordWrap(False)
        policy = getattr(QSizePolicy, "Policy", QSizePolicy)
        self.setSizePolicy(
            getattr(policy, "Ignored", 0),
            getattr(policy, "Preferred", 0),
        )
        self.setToolTip(self._full_text)

    def setText(self, text):
        self._full_text = strip_ansi(text)
        super().setText(self._full_text)
        self.setToolTip(self._full_text)
        self._update_elided_text()

    def fullText(self):
        return self._full_text

    def minimumSizeHint(self):
        try:
            height = super().minimumSizeHint().height()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            height = D("font_size_body") + 2 * D("space_4")
        return QSize(0, height)

    def sizeHint(self):
        """Reserve the full text width, not the currently elided width.

        Otherwise a narrow initial layout can permanently shrink a label and
        make later, longer status values appear truncated even when space is
        available.  ``minimumSizeHint`` still allows genuine elision.
        """
        try:
            hint = super().sizeHint()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            hint = QSize(0, D("font_size_body"))
        full_width = self.fontMetrics().horizontalAdvance(self._full_text)
        return QSize(max(hint.width(), full_width), hint.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided_text()

    def _update_elided_text(self):
        if not hasattr(self, "_full_text"):
            return
        width = self.width()
        if not isinstance(width, int) or width <= 0:
            return
        try:
            if self.fontMetrics().horizontalAdvance(self._full_text) <= width:
                elided = self._full_text
            else:
                elided = self.fontMetrics().elidedText(
                    self._full_text,
                    Qt.TextElideMode.ElideRight,
                    width,
                )
        except (AttributeError, RuntimeError, TypeError, ValueError):
            # Lightweight Qt doubles may not implement font metrics.
            limit = max(1, width // 8 - 1)
            elided = self._full_text
            if len(elided) > limit:
                elided = elided[:limit].rstrip() + "…"
        if isinstance(elided, str) and elided != super().text():
            super().setText(elided)


def make_elided_label(
    text,
    obj_name=None,
    parent=None,
    bold=False,
    color=None,
):
    label = ElidedLabel(text, parent)
    if obj_name:
        label.setObjectName(obj_name)
    apply_font(
        label,
        _variant_for_object(obj_name) if obj_name else "body",
        bold=bold,
    )
    if color:
        set_color(label, color)
    return label


def fit_button_to_content(button):
    """Remove fixed width and leave a content-based minimum width.

    QSS supplies the 12 px horizontal padding; measuring the polished button
    includes that padding, the icon and its spacing in the minimum width.
    """
    button.setMinimumWidth(0)
    button.setMaximumWidth(16777215)  # QWIDGETSIZE_MAX
    try:
        button.ensurePolished()
    except (AttributeError, RuntimeError):
        pass
    try:
        hint = button.sizeHint()
        width = hint.width()
    except (AttributeError, RuntimeError, TypeError, ValueError):
        width = 0
    if not isinstance(width, int) or width <= 0:
        try:
            width = button.fontMetrics().horizontalAdvance(button.text())
            width += 2 * D("control_padding_x")
            if not button.icon().isNull():
                width += button.iconSize().width() + D("field_gap")
        except (AttributeError, RuntimeError, TypeError, ValueError):
            width = D("control_height") * 3
    button.setMinimumWidth(max(0, int(width)))
    return button


_FONT_VARIANTS = {
    "title": ("font_size_title", "font_weight_bold"),
    "section": ("font_size_section", "font_weight_semibold"),
    "card": ("font_size_card", "font_weight_semibold"),
    "body": ("font_size_body", "font_weight_regular"),
    "caption": ("font_size_caption", "font_weight_medium"),
    "metric": ("font_size_metric", "font_weight_bold"),
}

_OBJECT_VARIANTS = {
    "page_title": "title",
    "logo_title": "title",
    "section_label": "section",
    "section_title": "section",
    "card_title": "card",
    "page_subtitle": "body",
    "body_text": "body",
    "caption": "caption",
    "logo_sub": "caption",
    "eyebrow_label": "caption",
    "metric": "metric",
}


def _qt_weight(weight: int):
    from PySide6.QtGui import QFont

    return {
        400: QFont.Weight.Normal,
        500: QFont.Weight.Medium,
        600: QFont.Weight.DemiBold,
        700: QFont.Weight.Bold,
    }.get(weight, QFont.Weight.Normal)


def apply_font(widget, variant: str = "body", size: Optional[int] = None, bold: bool = False):
    """Apply the Segoe UI interface font using pixel-based Qt sizes."""
    size_key, weight_key = _FONT_VARIANTS.get(variant, _FONT_VARIANTS["body"])
    font = widget.font()
    font.setFamily(load_inter_font())
    font.setPixelSize(int(size if size is not None else D(size_key)))
    weight = D("font_weight_bold") if bold else D(weight_key)
    font.setWeight(_qt_weight(int(weight)))
    widget.setFont(font)
    return widget


def _variant_for_object(object_name: Optional[str]) -> str:
    return _OBJECT_VARIANTS.get(object_name or "", "body")


# ---------------------------------------------------------------------------
# Icons


def _device_pixel_ratio() -> float:
    try:
        screen = QApplication.primaryScreen()
        value = screen.devicePixelRatio() if screen is not None else 1.0
        return float(value) if isinstance(value, (int, float)) else 1.0
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return 1.0


# Raw aliases are tried first so an old ``text3`` color remains a disabled
# color on legacy palettes instead of becoming a secondary color.
_ICON_COLOR_KEYS = (
    "text0", "text1", "text2", "text3", "bg0", "bg1", "bg2", "bg3",
    "bg4", "bg5", "accent2", "accent_strong", "video", "audio", "playlist",
    "text", "text_secondary", "text_disabled", "background", "surface",
    "card", "hover", "border", "border_active", "accent", "accent_hover",
    "accent_pressed", "success", "warning", "error", "info", "on_accent",
    "on_accent_hover", "on_accent_pressed", "on_status",
)


def _color_key(color: Optional[str]) -> Optional[str]:
    """Remember the semantic/raw token behind a color at creation time."""
    if color is None:
        return "text"
    for key in _ICON_COLOR_KEYS:
        try:
            if T(key) == color:
                return key
        except (KeyError, TypeError, ValueError):
            continue
    return None


def _icon_color(color_key: Optional[str], literal: Optional[str]) -> str:
    if color_key:
        try:
            return T(color_key)
        except (KeyError, TypeError, ValueError):
            pass
    return literal or T("text")


def _remember_icon(widget, name: str, size: int, color_key: Optional[str], literal: Optional[str]):
    """Store rendering metadata without requiring widgets to be subclasses."""
    values = {
        "_lucide_name": name,
        "_lucide_size": size,
        "_lucide_color_key": color_key or "",
        "_lucide_color": literal or "",
    }
    for key, value in values.items():
        try:
            widget.setProperty(key, value)
        except (AttributeError, RuntimeError, TypeError):
            pass


def _icon_metadata(widget):
    try:
        name = widget.property("_lucide_name")
    except (AttributeError, RuntimeError, TypeError):
        return None
    if not isinstance(name, str) or not name:
        return None
    size = widget.property("_lucide_size")
    if not isinstance(size, (int, float)):
        size = D("icon_medium")
    color_key = widget.property("_lucide_color_key")
    literal = widget.property("_lucide_color")
    return (
        name,
        int(size),
        color_key if isinstance(color_key, str) and color_key else None,
        literal if isinstance(literal, str) and literal else None,
    )


def _icon_path(name: str) -> Path:
    """Resolve legacy Lucide names and explicitly namespaced Material Symbols.

    ``material:home`` keeps the two icon families unambiguous while allowing
    the existing themed icon pipeline to tint and refresh SVG assets.
    """
    if name.startswith("material:"):
        material_name = name.split(":", 1)[1]
        return Path(ICON_DIR) / "material" / f"{material_name}.svg"
    return Path(ICON_DIR) / f"{name}.svg"


def _icon_pixmap(name: str, size: int, color: Optional[str] = None):
    """Render and tint one SVG at the current device pixel ratio.

    PySide6 has exposed the composition enum under both ``SourceIn`` and
    ``CompositionMode_SourceIn`` across releases.  Resolving it explicitly is
    important: an enum lookup error while a painter is active can leave the
    paint device alive and crash the application during cleanup.
    """
    path = _icon_path(name)
    if not path.is_file():
        return None
    painter = None
    try:
        ratio = _device_pixel_ratio()
        pixels = max(1, round(size * ratio))
        pixmap = QIcon(str(path)).pixmap(QSize(pixels, pixels))
        if pixmap.isNull():
            return None
        pixmap.setDevicePixelRatio(ratio)
        if color:
            painter = QPainter(pixmap)
            composition_mode = getattr(QPainter.CompositionMode, "SourceIn", None)
            if composition_mode is None:
                composition_mode = QPainter.CompositionMode.CompositionMode_SourceIn
            painter.setCompositionMode(composition_mode)
            painter.fillRect(pixmap.rect(), QColor(color))
            painter.end()
            painter = None
        return pixmap
    except (AttributeError, RuntimeError, TypeError, ValueError, OSError):
        if painter is not None:
            try:
                painter.end()
            except (AttributeError, RuntimeError, TypeError, ValueError):
                pass
        return None


def make_qicon(
    name: str, size: Optional[int] = None, color: Optional[str] = None,
    color_key: Optional[str] = None,
) -> QIcon:
    """Return a themed QIcon, or a null icon when SVG rendering is unavailable."""
    size = int(D("icon_medium") if size is None else size)
    key = color_key or _color_key(color)
    pixmap = _icon_pixmap(
        name, size, _icon_color(key, color if color_key is None else None),
    )
    return QIcon(pixmap) if pixmap is not None else QIcon()


# Short, ASCII-first fallbacks keep icon-only controls readable when SVG
# rendering is unavailable.  The full Lucide name remains in the tooltip.
_FALLBACK_ICON_TEXT = {
    "download": "DL", "plus": "+", "list": "LI", "history": "HI",
    "settings": "SE", "app-window": "FW", "shield-check": "HC",
    "keyboard": "KB", "log-out": "EX", "more-horizontal": "…",
    "info": "i", "circle-check": "OK", "triangle-alert": "!",
    "circle-x": "X", "x": "X", "refresh-cw": "RC", "trash-2": "TR",
    "upload": "UP", "play": ">", "pause": "II", "folder-open": "FO",
    "arrow-left": "<", "loader-circle": "…", "check": "OK",
}


def _fallback_icon_text(name: str) -> str:
    if name.startswith("material:"):
        return name.split(":", 1)[1][:2].upper()
    return _FALLBACK_ICON_TEXT.get(name, name[:2].upper())


def _set_icon_with_key(
    label: QLabel, name: str, size: int,
    color_key: Optional[str], literal: Optional[str],
):
    size = int(size)
    label.setFixedSize(size, size)
    label.setToolTip(name)
    _remember_icon(label, name, size, color_key, literal)
    color = _icon_color(color_key, literal)
    pixmap = _icon_pixmap(name, size, color)
    if pixmap is not None:
        label.setPixmap(pixmap)
        label.setText("")
        return label
    label.clear()
    label.setText(_fallback_icon_text(name))
    apply_font(label, "caption")
    # The text fallback must retain the requested semantic color too.
    try:
        label.setStyleSheet(color_rule(color))
    except (AttributeError, RuntimeError, TypeError):
        pass
    return label


def set_icon(
    label: QLabel, name: str, size: Optional[int] = None, color: Optional[str] = None,
    color_key: Optional[str] = None,
):
    """Update an existing icon label without introducing another icon family."""
    size = int(D("icon_medium") if size is None else size)
    key = color_key or _color_key(color)
    return _set_icon_with_key(
        label, name, size, key, color if color_key is None else None,
    )


def _set_qicon_with_key(
    widget, name: str, size: int,
    color_key: Optional[str], literal: Optional[str], remember: bool = True,
):
    size = int(size)
    widget.setIcon(make_qicon(name, size, _icon_color(color_key, literal)))
    if hasattr(widget, "setIconSize"):
        widget.setIconSize(QSize(size, size))
    if remember:
        _remember_icon(widget, name, size, color_key, literal)
    return widget


def set_qicon(
    widget, name: str, size: Optional[int] = None, color: Optional[str] = None,
    color_key: Optional[str] = None,
):
    """Set an icon on a button/tray object and retain theme refresh metadata."""
    size = int(D("icon_medium") if size is None else size)
    key = color_key or _color_key(color)
    if color_key is not None:
        # An explicitly supplied role is a fixed foreground for this icon;
        # replace stale state roles when reusing an existing button.
        for state in ("normal", "hover", "pressed", "disabled"):
            try:
                widget.setProperty(f"_lucide_{state}_color_key", color_key)
            except (AttributeError, RuntimeError, TypeError):
                pass
    result = _set_qicon_with_key(
        widget, name, size, key, color if color_key is None else None,
    )
    sync = getattr(widget, "_sync_icon_color", None)
    if callable(sync):
        sync()
    return result


class ThemedPushButton(QPushButton):
    """Push button whose SVG foreground follows its visual state."""

    def _sync_icon_color(self):
        metadata = _icon_metadata(self)
        if metadata is None:
            return
        name, size, normal_key, literal = metadata
        state = "normal"
        try:
            if not self.isEnabled():
                state = "disabled"
            elif self.isDown():
                state = "pressed"
            elif self.underMouse():
                state = "hover"
        except (AttributeError, RuntimeError, TypeError, ValueError):
            state = "normal"
        try:
            state_key = self.property(f"_lucide_{state}_color_key")
        except (AttributeError, RuntimeError, TypeError):
            state_key = None
        if not isinstance(state_key, str) or not state_key:
            state_key = normal_key
        _set_qicon_with_key(
            self, name, size, state_key,
            literal if state == "normal" else None,
            remember=False,
        )

    def enterEvent(self, event):
        try:
            super().enterEvent(event)
        except AttributeError:
            pass  # lightweight Qt test doubles
        self._sync_icon_color()

    def leaveEvent(self, event):
        try:
            super().leaveEvent(event)
        except AttributeError:
            pass
        self._sync_icon_color()

    def mousePressEvent(self, event):
        try:
            super().mousePressEvent(event)
        except AttributeError:
            pass
        self._sync_icon_color()

    def mouseReleaseEvent(self, event):
        try:
            super().mouseReleaseEvent(event)
        except AttributeError:
            pass
        self._sync_icon_color()

    def setEnabled(self, enabled):
        try:
            super().setEnabled(enabled)
        except AttributeError:
            pass
        self._sync_icon_color()

    def setObjectName(self, name):
        try:
            super().setObjectName(name)
        except AttributeError:
            pass
        if _icon_metadata(self) is not None:
            _configure_button_icon_states(self, name)


def _configure_button_icon_states(button, object_name: str):
    """Attach foreground tokens for normal, hover, pressed and disabled states."""
    if object_name == "btn_primary":
        states = {
            "normal": "on_accent", "hover": "on_accent_hover",
            "pressed": "on_accent_pressed", "disabled": "text_disabled",
        }
    elif object_name == "btn_danger":
        states = {
            "normal": "error", "hover": "on_status",
            "pressed": "on_status", "disabled": "text_disabled",
        }
    elif object_name in {"btn_icon", "nav_btn"}:
        states = {
            "normal": "text_secondary", "hover": "text",
            "pressed": "text", "disabled": "text_disabled",
        }
    elif object_name == "nav_btn_active":
        states = {
            "normal": "text", "hover": "text",
            "pressed": "text", "disabled": "text_disabled",
        }
    elif object_name == "btn_ghost":
        states = {
            "normal": "text_secondary", "hover": "text",
            "pressed": "text", "disabled": "text_disabled",
        }
    else:
        states = {
            "normal": "text", "hover": "text",
            "pressed": "text", "disabled": "text_disabled",
        }
    for state, key in states.items():
        button.setProperty(f"_lucide_{state}_color_key", key)
    button._sync_icon_color()


def refresh_icon(widget):
    """Re-render one icon after a theme or DPI change, if it has metadata."""
    metadata = _icon_metadata(widget)
    if metadata is None:
        return widget
    name, size, color_key, literal = metadata
    try:
        if isinstance(widget, QLabel):
            return _set_icon_with_key(widget, name, size, color_key, literal)
        result = _set_qicon_with_key(widget, name, size, color_key, literal)
        sync = getattr(widget, "_sync_icon_color", None)
        if callable(sync):
            sync()
        return result
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return widget


def refresh_theme_icons():
    """Refresh all registered icons using the active theme and screen DPI."""
    try:
        app = QApplication.instance()
        widgets = app.allWidgets() if app is not None else []
        if not isinstance(widgets, (list, tuple)):
            widgets = list(widgets)
    except (AttributeError, RuntimeError, TypeError, ValueError):
        widgets = []
    for widget in widgets:
        refresh_icon(widget)


def make_icon(
    name: str, size: Optional[int] = None, parent=None,
    color: Optional[str] = None, color_key: Optional[str] = None,
) -> QLabel:
    """Return a high-DPI SVG icon with a text fallback."""
    label = QLabel(parent)
    label.setObjectName("icon")
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return set_icon(label, name, size, color, color_key)


# ---------------------------------------------------------------------------
# Basic controls


def semantic_color_key(color: str) -> Optional[str]:
    """Map a theme color to a QSS status property when one is known.

    Canonical keys are checked first because legacy aliases can have identical
    values (notably ``text3`` and ``text_disabled``) in some palettes.
    """
    canonical = {
        "text": "text", "text_secondary": "secondary", "text_disabled": "disabled",
        "success": "success", "warning": "warning", "error": "error", "info": "info",
        "accent": "accent", "accent_hover": "accent_hover",
    }
    aliases = {
        "text0": "text", "text1": "text", "text2": "secondary", "text3": "secondary",
        "accent_strong": "accent", "accent2": "accent_hover",
        "video": "accent", "audio": "accent_hover", "playlist": "accent",
    }
    for mapping in (canonical, aliases):
        for key, status in mapping.items():
            try:
                if color == T(key):
                    return status
            except (KeyError, TypeError, ValueError):
                continue
    return None


def set_color(widget, color: str):
    """Apply a semantic color without putting visual values in screens."""
    custom_color = getattr(widget, "set_status_color", None)
    if callable(custom_color):
        custom_color(color)
        return widget
    status = semantic_color_key(color)
    if status is not None and hasattr(widget, "setProperty") and hasattr(widget, "style"):
        widget.setProperty("status", status)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
    else:
        # Lightweight test doubles and unknown colors use the canonical helper.
        widget.setStyleSheet(color_rule(color))
    return widget


def make_status_dot(color: str, parent=None, large: bool = False):
    dot = QFrame(parent)
    dot.setObjectName("status_dot")
    dot.setProperty("status", semantic_color_key(color) or "info")
    dot.setFixedSize(D("status_dot_large" if large else "status_dot"), D("status_dot_large" if large else "status_dot"))
    return dot


def make_status_stripe(color: str, parent=None):
    stripe = QFrame(parent)
    stripe.setObjectName("status_stripe")
    stripe.setProperty("status", semantic_color_key(color) or "info")
    stripe.setFixedWidth(D("space_4"))
    return stripe


def make_label(
    text,
    obj_name=None,
    parent=None,
    bold=False,
    size=None,
    color=None,
    variant: Optional[str] = None,
    word_wrap: bool = True,
):
    label = QLabel(strip_ansi(text), parent)
    if obj_name:
        label.setObjectName(obj_name)
    apply_font(
        label,
        variant or _variant_for_object(obj_name),
        size=size,
        bold=bold,
    )
    # Labels may contain long URLs, paths, errors or media titles.  Wrapping
    # is the default; single-line callers can explicitly request elision.
    label.setWordWrap(word_wrap)
    if word_wrap:
        policy = label.sizePolicy()
        policy.setHeightForWidth(True)
        label.setSizePolicy(policy)
    if color:
        set_color(label, color)
    else:
        default_status = {
            "page_title": "text", "logo_title": "text",
            "section_title": "text", "section_label": "text",
            "card_title": "text", "metric": "text",
            "page_subtitle": "secondary", "body_text": "secondary",
            "caption": "secondary", "logo_sub": "secondary",
            "eyebrow_label": "secondary",
        }.get(obj_name or variant)
        if default_status:
            label.setProperty("status", default_status)
    return label


class WrappingCheckBox(QCheckBox):
    """A check box whose text wraps instead of being clipped.

    QCheckBox does not expose a word-wrap property.  Keep the native check
    box (and therefore its checked state and signals) with an empty internal
    text, and paint a wrapping label beside its indicator.  The left margin
    reserves exactly the indicator and spacing width.
    """

    def __init__(self, text="", parent=None):
        super().__init__("", parent)
        self._full_text = str(text)
        self.setObjectName("checkbox")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(D("control_height"))
        box_policy = QSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred,
        )
        box_policy.setHeightForWidth(True)
        self.setSizePolicy(box_policy)
        self.setAccessibleName(self._full_text)
        self.setToolTip(self._full_text)

        self._text_label = make_label(
            self._full_text, parent=self, word_wrap=True,
        )
        self._text_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self._text_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
        )
        label_policy = QSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred,
        )
        label_policy.setHeightForWidth(True)
        self._text_label.setSizePolicy(label_policy)
        self._text_label.installEventFilter(self)

        indicator_space = D("icon_medium") + D("field_gap")
        layout = QHBoxLayout(self)
        configure_layout(
            layout,
            margins=(indicator_space, 0, 0, 0),
            spacing="space_8",
        )
        layout.addWidget(self._text_label, 1)

    def text(self):
        # The native QCheckBox text stays empty so its style does not paint a
        # second, non-wrapping copy over the label.
        return getattr(self, "_full_text", "")

    def setText(self, text):
        self._full_text = str(text)
        super().setText("")
        if not hasattr(self, "_text_label"):
            return
        self._text_label.setText(self._full_text)
        self.setToolTip(self._full_text)
        self.setAccessibleName(self._full_text)
        self.updateGeometry()

    def sizeHint(self):
        hint = self.layout().sizeHint()
        return QSize(
            max(D("control_height"), min(hint.width(), D("settings_content_max_width"))),
            max(D("control_height"), hint.height()),
        )

    def minimumSizeHint(self):
        hint = self.layout().minimumSize()
        return QSize(
            max(D("control_height"), hint.width()),
            max(D("control_height"), hint.height()),
        )

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        height = self.layout().heightForWidth(max(0, width))
        return max(D("control_height"), height) if height >= 0 else self.sizeHint().height()

    def paintEvent(self, event):
        """Paint the native indicator on the first line of a wrapped label.

        QCheckBox normally centers its indicator in the whole widget.  That is
        correct for one line but visually detaches it from a multi-line label.
        Keep using the style's indicator primitive so checked, hover and focus
        colors remain theme-driven, while placing its rectangle at the top.
        """
        painter = QPainter(self)
        try:
            option = QStyleOptionButton()
            self.initStyleOption(option)
            indicator_size = D("icon_medium")
            option.rect = QRect(
                0, (D("control_height") - indicator_size) // 2,
                indicator_size, indicator_size,
            )
            primitive_enum = getattr(QStyle, "PrimitiveElement", QStyle)
            primitive = getattr(primitive_enum, "PE_IndicatorCheckBox", None)
            if primitive is None:
                primitive = QStyle.PE_IndicatorCheckBox
            self.style().drawPrimitive(primitive, option, painter, self)
        finally:
            painter.end()

    def eventFilter(self, watched, event):
        if watched is self._text_label and event.type() == QEvent.Type.MouseButtonRelease:
            self.toggle()
            return True
        return super().eventFilter(watched, event)


class StatusMessage(QFrame):
    """A transparent status row with an icon and a clean text label."""

    def __init__(
        self, text="", color=None, parent=None, icon="info",
        object_name="status_message",
    ):
        super().__init__(parent)
        self.setObjectName(object_name)
        self._icon_name = icon
        self._status_color = color
        layout = make_hbox(self, margins=0, spacing="space_8")
        self.icon_label = make_icon(icon, D("icon_small"))
        self.text_label = make_label("", "body_text", word_wrap=True)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.text_label, 1)
        self.setText(text)
        if color is not None:
            self.set_status_color(color)

    def setText(self, text):
        cleaned = strip_ansi(text)
        self.text_label.setText(cleaned)
        self.icon_label.setVisible(bool(cleaned))

    def text(self):
        return self.text_label.text()

    def setAlignment(self, alignment):
        self.text_label.setAlignment(alignment)
        try:
            self.layout().setAlignment(alignment)
        except AttributeError:
            pass

    def setWordWrap(self, enabled):
        self.text_label.setWordWrap(enabled)

    def set_status_color(self, color):
        self._status_color = color
        set_color(self.text_label, color)
        status = semantic_color_key(color) or "info"
        self.setProperty("status", status)
        if self._icon_name.startswith("material:"):
            icon = {
                "success": "material:check_circle",
                "warning": "material:warning",
                "error": "material:error",
                "info": "material:info",
            }.get(status, self._icon_name)
        else:
            # The compact floating window shares this widget and retains its
            # original Lucide status icons.
            icon = {
                "success": "circle-check",
                "warning": "triangle-alert",
                "error": "circle-x",
                "info": "info",
            }.get(status, self._icon_name)
        set_icon(self.icon_label, icon, D("icon_small"), color=color)


def make_status_message(
    text="", color=None, parent=None, icon="info", object_name="status_message",
):
    return StatusMessage(text, color, parent, icon, object_name)


def make_btn(
    text,
    obj_name="btn_primary",
    parent=None,
    callback=None,
    icon: Optional[str] = None,
):
    button = ThemedPushButton(text, parent)
    button.setObjectName(obj_name)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    button.setMinimumHeight(D("control_height"))
    button.setFixedHeight(D("control_height"))
    if obj_name == "btn_icon":
        button.setFixedWidth(D("control_height"))
    if icon:
        if obj_name == "btn_primary":
            icon_color = T("on_accent")
        elif obj_name == "btn_danger":
            icon_color = T("error")
        elif obj_name in {"btn_icon", "nav_btn"}:
            icon_color = T("text_secondary")
        else:
            icon_color = T("text")
        set_qicon(button, icon, D("icon_medium"), icon_color)
        if button.icon().isNull() and not text:
            button.setText(_fallback_icon_text(icon))
        _configure_button_icon_states(button, obj_name)
    if callback:
        button.clicked.connect(callback)
    if obj_name != "btn_icon":
        fit_button_to_content(button)
    return button


def make_icon_button(name: str, callback=None, parent=None, tooltip: Optional[str] = None):
    button = make_btn("", "btn_icon", parent, callback=callback, icon=name)
    button.setToolTip(tooltip or name)
    return button


def make_line_edit(parent=None, placeholder: str = "", object_name: Optional[str] = None):
    edit = QLineEdit(parent)
    if object_name:
        edit.setObjectName(object_name)
    edit.setPlaceholderText(placeholder)
    edit.setMinimumHeight(D("control_height"))
    edit.setFixedHeight(D("control_height"))
    edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    apply_font(edit, "body")
    return edit


def make_text_edit(parent=None, placeholder: str = "", object_name: Optional[str] = None):
    edit = QTextEdit(parent)
    if object_name:
        edit.setObjectName(object_name)
    edit.setPlaceholderText(placeholder)
    edit.setMinimumHeight(D("space_48"))
    edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    apply_font(edit, "body")
    return edit


def make_combo(parent=None, object_name: Optional[str] = None):
    combo = QComboBox(parent)
    if object_name:
        combo.setObjectName(object_name)
    combo.setMinimumHeight(D("control_height"))
    combo.setFixedHeight(D("control_height"))
    combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    apply_font(combo, "body")
    return combo


def make_checkbox(text: str = "", parent=None, switch: bool = False):
    checkbox = QCheckBox(text, parent)
    checkbox.setObjectName("switch" if switch else "checkbox")
    checkbox.setMinimumHeight(D("control_height"))
    checkbox.setFixedHeight(D("control_height"))
    checkbox.setCursor(Qt.CursorShape.PointingHandCursor)
    checkbox.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    apply_font(checkbox, "body")
    return checkbox


def make_table(parent=None):
    table = QTableWidget(parent)
    table.setObjectName("table")
    table.setAlternatingRowColors(True)
    table.verticalHeader().setDefaultSectionSize(D("table_row_height"))
    table.verticalHeader().setMinimumSectionSize(D("table_row_height"))
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    return table


def make_progress(parent=None):
    progress = QProgressBar(parent)
    progress.setObjectName("progress")
    progress.setFixedHeight(D("space_8"))
    return progress


# ---------------------------------------------------------------------------
# Surfaces, layout containers and feedback


class GlassCard(QFrame):
    """A card with optional, moderate Qt shadow and hover animation."""

    def __init__(self, parent=None, object_name: str = "card", shadow: bool = False):
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._shadow_effect = None
        self._hover_animation = None
        if shadow:
            self._install_shadow()

    def _install_shadow(self):
        effect = QGraphicsDropShadowEffect(self)
        effect.setBlurRadius(D("shadow_blur"))
        effect.setOffset(D("shadow_offset"), D("shadow_offset"))
        color = QColor(T("background"))
        color.setAlpha(D("shadow_alpha"))
        effect.setColor(color)
        self._shadow_effect = effect
        self.setGraphicsEffect(effect)

    def _animate_shadow(self, hovered: bool):
        if self._shadow_effect is None:
            return
        if self._hover_animation is not None:
            self._hover_animation.stop()
        start_color = self._shadow_effect.color()
        end_color = QColor(start_color)
        end_color.setAlpha(
            D("shadow_hover_alpha") if hovered else D("shadow_alpha")
        )
        animation = QPropertyAnimation(self._shadow_effect, b"color", self)
        animation.setDuration(D("animation_duration"))
        animation.setStartValue(start_color)
        animation.setEndValue(end_color)
        animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._hover_animation = animation
        animation.start()

    def enterEvent(self, event):
        self._animate_shadow(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_shadow(False)
        super().leaveEvent(event)


class ResponsiveCardGrid(QWidget):
    """A QGridLayout card grid that switches from three to two columns."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._grid = QGridLayout(self)
        configure_layout(self._grid, margins=0, spacing="card_gap")
        self._items = []
        self._columns = D("grid_columns_wide")
        self._last_width = -1

    def setAlignment(self, alignment):
        """Compatibility helper for code shared with QHBoxLayout stats rows."""
        self._grid.setAlignment(alignment)

    def set_items(self, items: Iterable[QWidget]):
        self.clear()
        self._items = list(items)
        self._relayout()

    def clear(self):
        count = self._grid.count()
        while isinstance(count, int) and count > 0:
            item = self._grid.takeAt(0)
            count = self._grid.count()
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._items = []

    def _column_count(self) -> int:
        width = self.width()
        if not isinstance(width, int):
            width = D("window_min_width")
        if width < D("grid_breakpoint"):
            return D("grid_columns_narrow")
        return D("grid_columns_wide")

    def _relayout(self):
        count = self._grid.count()
        while isinstance(count, int) and count > 0:
            self._grid.takeAt(0)
            count = self._grid.count()
        columns = self._column_count()
        self._columns = columns
        for index, widget in enumerate(self._items):
            self._grid.addWidget(widget, index // columns, index % columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = self.width()
        if isinstance(width, int) and width != self._last_width:
            self._last_width = width
            columns = self._column_count()
            if columns != self._columns:
                self._relayout()


class CenteredContainer(QWidget):
    """Center content and cap its width at the design-system maximum."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMaximumWidth(D("content_max_width"))
        self._layout = QVBoxLayout(self)
        configure_layout(self._layout, margins=0, spacing="card_gap")
        self._layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

    def set_content(self, widget: QWidget):
        self._layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
        return widget


def animate_appearance(widget):
    """Run the shared 180 ms fade-in without changing layout metrics."""
    animation = QPropertyAnimation(widget, b"windowOpacity", widget)
    animation.setDuration(D("animation_duration"))
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    widget._appearance_animation = animation
    widget.setWindowOpacity(0.0)
    animation.start()
    return animation


class ModalDialog(QDialog):
    """Base modal with the shared radius, margins and shadow treatment."""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("modal_dialog")
        self.setWindowTitle(title)
        self.setMinimumSize(D("dialog_min_width"), D("dialog_min_height"))
        self.resize(D("dialog_width"), D("dialog_height"))
        self._layout = QVBoxLayout(self)
        configure_layout(self._layout, margins="page_margin", spacing="card_gap")
        effect = QGraphicsDropShadowEffect(self)
        effect.setBlurRadius(D("shadow_blur"))
        effect.setOffset(D("shadow_offset"), D("shadow_offset"))
        color = QColor(T("background"))
        color.setAlpha(D("shadow_alpha"))
        effect.setColor(color)
        self.setGraphicsEffect(effect)

    def showEvent(self, event):
        super().showEvent(event)
        animate_appearance(self)


class ErrorDetailsDialog(ModalDialog):
    """Show a French summary, full ANSI-free details and an optional retry."""

    def __init__(
        self, title: str, error, parent=None, hint: str = "",
        retry_callback=None,
    ):
        super().__init__("Détails de l’erreur", parent)
        self.retry_callback = retry_callback
        # A fixed 720×520 dialog is clipped on scaled logical screens.  Keep
        # the normal desktop size, but cap it to the available work area.
        self.setMinimumSize(360, 280)
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else None
        if available is not None:
            width = min(720, max(360, available.width() - 2 * D("space_16")))
            height = min(520, max(280, available.height() - 2 * D("space_16")))
        else:
            width, height = 720, 520
        self.resize(width, height)
        layout = self._layout
        layout.setContentsMargins(
            D("space_12"), D("space_12"), D("space_12"), D("space_12"),
        )
        layout.setSpacing(D("space_4"))

        title_label = make_label(title or "Élément inconnu", "card_title")
        layout.addWidget(title_label)
        summary = make_label(
            display_error(error), "error_summary", color=T("error"),
        )
        summary.setObjectName("error_summary")
        layout.addWidget(summary)
        layout.addWidget(sep())
        layout.addWidget(make_label("Détails techniques", "caption"))

        details = QTextEdit()
        details.setObjectName("error_details")
        details.setProperty("status", "error")
        details.setPlainText(technical_error(error))
        details.setReadOnly(True)
        try:
            details.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        except (AttributeError, TypeError):
            pass
        details.setMinimumHeight(
            min(D("modal_details_height"), max(80, self.height() - 220))
        )
        layout.addWidget(details, 1)

        if hint:
            hint_label = make_label(hint, "caption", color=T("text_secondary"))
            layout.addWidget(hint_label)

        buttons = make_hbox()
        buttons.addStretch()
        if retry_callback is not None:
            retry = make_btn(
                "Réessayer", "btn_primary", callback=self._retry,
            )
            retry.setObjectName("error_retry")
            buttons.addWidget(retry)
        close = make_btn(
            "Fermer", "btn_secondary", callback=self.accept,
        )
        close.setObjectName("error_close")
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def _retry(self):
        try:
            if self.retry_callback is not None:
                self.retry_callback()
        finally:
            self.accept()


def show_error_details(
    title: str, error, parent=None, hint: str = "", retry_callback=None,
):
    dialog = ErrorDetailsDialog(
        title, error, parent, hint, retry_callback=retry_callback,
    )
    dialog.exec()
    return dialog


class Notification(QFrame):
    """A token-styled notification/toast surface."""

    def __init__(self, text: str, status: str = "info", parent=None):
        super().__init__(parent)
        self.setObjectName("notification")
        self.setProperty("status", status)
        self.setFixedWidth(D("toast_width"))
        self.setMinimumHeight(D("toast_height"))
        layout = QHBoxLayout(self)
        configure_layout(layout, margins="card_padding", spacing="field_gap")
        status_key = status if status in {"success", "warning", "error", "info"} else "info"
        icon_name = {
            "success": "circle-check",
            "warning": "triangle-alert",
            "error": "circle-x",
            "info": "info",
        }[status_key]
        status_color = {
            "success": T("success"), "warning": T("warning"),
            "error": T("error"), "info": T("info"),
        }[status_key]
        layout.addWidget(make_icon(
            icon_name, D("icon_small"), color=status_color, color_key=status_key,
        ))
        label = make_label(text, "body_text", word_wrap=True)
        layout.addWidget(label, 1)

    def showEvent(self, event):
        super().showEvent(event)
        self.adjustSize()
        animate_appearance(self)


Toast = Notification


def make_page_header(title: str, subtitle: str = "", parent=None) -> QFrame:
    header = QFrame(parent)
    layout = QVBoxLayout(header)
    configure_layout(layout, margins=0, spacing="label_field_gap")
    layout.addWidget(make_label(title, "page_title"))
    if subtitle:
        layout.addWidget(make_label(subtitle, "page_subtitle", word_wrap=True))
    return header


def sep(parent=None, vertical: bool = False):
    line = QFrame(parent)
    line.setObjectName("separator")
    line.setFrameShape(QFrame.Shape.VLine if vertical else QFrame.Shape.HLine)
    if vertical:
        line.setFixedWidth(D("border_width"))
    else:
        line.setFixedHeight(D("border_width"))
    return line


def pill(text, style="info", parent=None):
    label = make_label(
        text, f"pill_{style}", parent, variant="caption", word_wrap=False,
    )
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    policy = getattr(QSizePolicy, "Policy", QSizePolicy)
    label.setSizePolicy(
        getattr(policy, "Minimum", 0),
        getattr(policy, "Fixed", 0),
    )
    return label


def scroll_area(widget, parent=None):
    area = QScrollArea(parent)
    area.setWidget(widget)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return area


class CircularProgress(QWidget):
    """Small circular progress indicator using only design-system metrics."""

    def __init__(self, size: Optional[int] = None, thickness: Optional[int] = None, parent=None):
        super().__init__(parent)
        self._size = int(D("progress_size") if size is None else size)
        self._thickness = int(D("progress_thickness") if thickness is None else thickness)
        self._progress = 0.0
        self._color = T("accent")
        self.setFixedSize(self._size, self._size)

    def set_progress(self, value):
        self._progress = max(0.0, min(100.0, float(value or 0)))
        self.update()

    def set_color(self, color: str):
        self._color = color
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        margin = D("space_4")
        rect = QRectF(
            margin,
            margin,
            max(1, self.width() - margin * 2),
            max(1, self.height() - margin * 2),
        )
        background = QPen(QColor(T("border")), self._thickness)
        background.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(background)
        painter.drawArc(rect, 0, 360 * 16)
        progress = QPen(QColor(self._color), self._thickness)
        progress.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(progress)
        painter.drawArc(rect, 90 * 16, -int(self._progress * 360 * 16 / 100))
        font = QFont(painter.font())
        font.setFamily(load_inter_font())
        font.setPixelSize(D("font_size_caption"))
        font.setWeight(_qt_weight(D("font_weight_bold")))
        painter.setFont(font)
        painter.setPen(QColor(T("text")))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{int(self._progress)}%")
        painter.end()


def empty_state(icon: str, title: str, subtitle: str = "", parent=None) -> QWidget:
    container = QWidget(parent)
    container.setObjectName("empty_state")
    container.setProperty("status", "empty")
    layout = QVBoxLayout(container)
    configure_layout(layout, margins=0, spacing="card_gap")

    # Existing callers use short symbols; new callers can use Lucide names or
    # explicitly namespaced Material Symbols (for example ``material:home``).
    if _icon_path(icon).is_file():
        icon_widget = make_icon(icon, D("icon_medium"))
    else:
        icon_widget = make_label(icon, "metric", variant="section")
    icon_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(icon_widget, 0, Qt.AlignmentFlag.AlignHCenter)

    title_label = make_label(title, "card_title")
    title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(title_label)
    if subtitle:
        subtitle_label = make_label(subtitle, "page_subtitle", word_wrap=True)
        subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle_label)
    return container


__all__ = [
    "CenteredContainer", "CircularProgress", "ElidedLabel", "ErrorDetailsDialog",
    "FlowLayout", "GlassCard", "ModalDialog", "Notification", "ResponsiveCardGrid",
    "StatusMessage", "ThemedPushButton", "Toast", "WrappingCheckBox",
    "apply_font", "configure_layout",
    "empty_state", "fit_button_to_content", "make_btn", "make_checkbox", "make_combo",
    "make_elided_label", "make_icon", "make_icon_button", "make_qicon", "set_icon",
    "set_qicon", "refresh_icon", "refresh_theme_icons", "make_label", "make_line_edit",
    "make_page_header", "make_status_dot", "make_status_message", "make_status_stripe",
    "set_color", "semantic_color_key", "show_error_details", "make_progress",
    "make_table", "make_text_edit", "pill", "sep", "set_layout", "scroll_area",
    "make_hbox", "make_vbox", "make_grid",
]
