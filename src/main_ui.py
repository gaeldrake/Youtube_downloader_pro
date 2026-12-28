"""Main-window chrome for the redesigned desktop interface.

This module contains presentation only. Navigation callbacks and the download
status models are supplied by :class:`src.float_window.MainWindow`; the compact
floating window remains independent of this shell.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QMenu, QSizePolicy, QWidget

from .components import (
    apply_font,
    make_btn,
    make_elided_label,
    make_hbox,
    make_icon,
    make_label,
    make_vbox,
    semantic_color_key,
    set_icon,
    set_qicon,
)
from .theme import D, ROOT_DIR
from .themes import T


APP_NAME = "YouTube Downloader Pro"
# The repository's existing application generation is 9.1.  Keep the version
# in one place so a release only needs to update this value.
APP_VERSION = "9.1"

# The four primary destinations are deliberately French, as requested by the
# design review.  History and Settings remain available from Home/Tools and
# the header/settings shortcut respectively.
NAV_ITEMS = (
    ("start", "Accueil", "home", "Ctrl+1"),
    ("pending", "En attente", "list", "Ctrl+2"),
    ("queue", "Téléchargements", "download", "Ctrl+3"),
    ("tools", "Outils", "apps", "Ctrl+6"),
)

_NAV_TRANSLATIONS = {
    "fr": {
        "start": "Accueil",
        "pending": "En attente",
        "queue": "Téléchargements",
        "tools": "Outils",
    },
    "en": {
        "start": "Home",
        "pending": "Pending",
        "queue": "Downloads",
        "tools": "Tools",
    },
}

_STATUS_TRANSLATIONS = {
    "fr": {
        "downloads": "Téléchargements",
        "speed": "Vitesse",
        "tasks": "Tâches",
        "active": "actifs",
        "queued": "en file",
        "links": "liens",
    },
    "en": {
        "downloads": "Downloads",
        "speed": "Speed",
        "tasks": "Tasks",
        "active": "active",
        "queued": "queued",
        "links": "links",
    },
}


def _normalise_language(language: str) -> str:
    return "en" if str(language).lower().startswith("en") else "fr"


def _status_text(language: str, key: str) -> str:
    return _STATUS_TRANSLATIONS[_normalise_language(language)][key]


def _find_logo() -> Path | None:
    """Return an explicitly supplied brand asset, if one exists.

    No generic application icon is mistaken for a personal logo.  The Material
    application mark is used only as a fallback until a real logo is supplied.
    """
    for relative in (
        "logo.svg", "logo.png", "logo.jpg", "logo.jpeg",
        "icons/logo.svg", "icons/logo.png", "icons/logo.jpg",
    ):
        candidate = ROOT_DIR / "assets" / relative
        if candidate.is_file():
            return candidate
    return None


class MainHeader(QFrame):
    """A 52 px header with a genuinely centered navigation group.

    The two side containers have equal stretch factors.  Consequently the
    navigation stays centered when the active label changes width.  Inactive
    buttons contain only their Material SVG icon and retain a tooltip.
    """

    language_selected = Signal(str)

    def __init__(
        self, navigate, show_tools, show_settings, parent=None, language="fr",
    ):
        super().__init__(parent)
        self.setObjectName("main_header")
        self.setFixedHeight(D("topbar_height"))
        self._language = _normalise_language(language)
        self._navigate = navigate
        self._show_tools = show_tools
        self._nav_tooltips = {}

        layout = make_hbox(
            self,
            margins=("page_margin", 0, "page_margin", 0),
            spacing="space_8",
        )

        brand_side = QWidget()
        brand_side.setObjectName("header_brand_side")
        brand_side.setMinimumWidth(0)
        brand_side.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed,
        )
        brand_layout = make_hbox(brand_side, margins=0, spacing="space_8")
        self.logo_label = QLabel()
        self.logo_label.setObjectName("brand_logo")
        self.logo_label.setFixedSize(24, 24)
        self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_path = _find_logo()
        if logo_path is not None:
            pixmap = QPixmap(str(logo_path))
            if not pixmap.isNull():
                self.logo_label.setPixmap(
                    pixmap.scaled(
                        24, 24, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            else:
                set_icon(
                    self.logo_label, "material:smart_display", 24,
                    color=T("accent"), color_key="accent",
                )
        else:
            # This is an application mark, not a claim about a personal logo.
            set_icon(
                self.logo_label, "material:smart_display", 24,
                color=T("accent"), color_key="accent",
            )
        self.logo_label.setToolTip(APP_NAME)
        brand_layout.addWidget(self.logo_label)

        brand_text = QWidget()
        brand_text.setObjectName("header_brand_text")
        brand_text.setMinimumWidth(0)
        brand_text_layout = make_vbox(brand_text, margins=0, spacing=0)
        self.brand_label = make_elided_label(APP_NAME, "brand_name")
        apply_font(self.brand_label, "section")
        self.brand_label.setToolTip(APP_NAME)
        self.version_label = make_label(
            f"v{APP_VERSION}", "logo_sub", word_wrap=False,
        )
        self.version_label.setToolTip(f"{APP_NAME} {APP_VERSION}")
        brand_text_layout.addWidget(self.brand_label)
        brand_text_layout.addWidget(self.version_label)
        brand_layout.addWidget(brand_text, 1)
        layout.addWidget(brand_side, 1)

        self.navigation = QWidget()
        self.navigation.setObjectName("main_navigation")
        self.navigation.setMinimumWidth(0)
        self.navigation.setFixedHeight(D("nav_button_size"))
        self.navigation.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed,
        )
        nav_layout = make_hbox(self.navigation, margins=0, spacing="space_4")
        nav_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nav_buttons = {}
        self.nav_icons = {}
        self.nav_labels = {}
        self.nav_shortcuts = {}

        for page_id, label, icon, shortcut in NAV_ITEMS:
            button = make_btn(
                "",
                "nav_btn",
                callback=None,
                icon=f"material:{icon}",
            )
            button.setFixedSize(D("nav_button_size"), D("nav_button_size"))
            button.setToolTip(f"{label} ({shortcut})")
            button.setAccessibleName(label)
            button.setProperty("nav_label", label)
            button.setProperty("nav_page", page_id)
            if page_id == "tools" and show_tools is not None:
                button.clicked.connect(
                    lambda _checked=False: show_tools()
                )
            else:
                button.clicked.connect(
                    lambda _checked=False, p=page_id: navigate(p)
                )
            nav_layout.addWidget(button)
            self.nav_buttons[page_id] = button
            self.nav_icons[page_id] = icon
            self.nav_labels[page_id] = label
            self.nav_shortcuts[page_id] = shortcut
            self._nav_tooltips[page_id] = f"{label} ({shortcut})"

        layout.addWidget(
            self.navigation, 0, Qt.AlignmentFlag.AlignCenter,
        )

        actions_side = QWidget()
        actions_side.setObjectName("header_actions_side")
        actions_side.setMinimumWidth(0)
        actions_side.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed,
        )
        actions_layout = make_hbox(actions_side, margins=0, spacing="space_8")
        actions_layout.addStretch()
        self.language_button = make_btn(
            "",
            "header_language",
            callback=self._show_language_menu,
            icon="material:language",
        )
        self.language_button.setFixedSize(
            D("nav_button_size"), D("nav_button_size")
        )
        self.language_button.setAccessibleName("Langue de l’interface")
        actions_layout.addWidget(self.language_button)
        self.settings_button = make_btn(
            "",
            "header_settings",
            callback=lambda _checked=False: show_settings(),
            icon="material:settings",
        )
        self.settings_button.setFixedSize(
            D("nav_button_size"), D("nav_button_size")
        )
        self.settings_button.setToolTip("Paramètres (Ctrl+5)")
        self.settings_button.setAccessibleName("Paramètres")
        actions_layout.addWidget(self.settings_button)
        layout.addWidget(actions_side, 1)

        self.set_language(self._language)
        self.set_active("start")

    @staticmethod
    def _active_width(button, label: str) -> int:
        """Return a width that includes the complete label and its icon."""
        metrics = button.fontMetrics()
        text_width = metrics.horizontalAdvance(label)
        icon_width = (
            button.iconSize().width() if not button.icon().isNull()
            else D("icon_medium")
        )
        # The header QSS uses the shared control padding and icon gap.  Keep a
        # small safety margin for font fallback and high-DPI text metrics.
        return max(
            D("nav_button_size"),
            int(
                text_width + icon_width + D("nav_icon_gap")
                + 2 * D("control_padding_x") + D("nav_safety")
            ),
        )

    def _refresh_tooltip(self, page_id: str):
        button = self.nav_buttons[page_id]
        label = _NAV_TRANSLATIONS[self._language][page_id]
        base = self._nav_tooltips.get(
            page_id, f"{label} ({self.nav_shortcuts[page_id]})"
        )
        button.setToolTip(base)
        button.setAccessibleName(label)
        button.setProperty("nav_label", label)

    def set_nav_tooltip(self, page_id: str, text: str):
        """Update a count-aware tooltip without changing the visible label."""
        if page_id not in self.nav_buttons:
            return
        label = _NAV_TRANSLATIONS[self._language][page_id]
        shortcut = self.nav_shortcuts[page_id]
        self._nav_tooltips[page_id] = f"{text} ({shortcut})" if text else (
            f"{label} ({shortcut})"
        )
        self._refresh_tooltip(page_id)

    def set_language(self, language: str):
        self._language = _normalise_language(language)
        for page_id, button in self.nav_buttons.items():
            label = _NAV_TRANSLATIONS[self._language][page_id]
            self.nav_labels[page_id] = label
            self._nav_tooltips[page_id] = (
                f"{label} ({self.nav_shortcuts[page_id]})"
            )
            self._refresh_tooltip(page_id)
        self.language_button.setToolTip(
            "Langue de l’interface : français" if self._language == "fr"
            else "Interface language: English"
        )
        self.language_button.setAccessibleName(
            "Langue de l’interface" if self._language == "fr"
            else "Interface language"
        )
        self.set_active(
            next(
                (pid for pid, button in self.nav_buttons.items()
                 if button.property("active")),
                "",
            )
        )

    def _show_language_menu(self):
        menu = QMenu(self.language_button)
        for code, label in (("fr", "Français"), ("en", "English")):
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(code == self._language)
            action.triggered.connect(
                lambda _checked=False, selected=code:
                self.language_selected.emit(selected)
            )
        menu.exec(self.language_button.mapToGlobal(
            QPoint(0, self.language_button.height())
        ))

    def set_active(self, page_id: str):
        for pid, button in self.nav_buttons.items():
            active = pid == page_id
            label = _NAV_TRANSLATIONS[self._language][pid]
            button.setObjectName("nav_btn_active" if active else "nav_btn")
            button.setText(label if active else "")
            button.setProperty("active", active)
            button.setProperty("nav_label", label)
            button.setFixedHeight(D("nav_button_size"))
            button.setMinimumWidth(0)
            button.setMaximumWidth(16777215)
            button.style().unpolish(button)
            button.style().polish(button)
            button.ensurePolished()
            required_width = (
                max(
                    self._active_width(button, label),
                    button.sizeHint().width() + D("nav_safety"),
                )
                if active else D("nav_button_size")
            )
            button.setFixedWidth(required_width)
            # Some Qt styles include a different icon/text gap in sizeHint than
            # in the formula above.  Grow once more if the polished hint is
            # still wider; never elide the active label.
            if active and button.sizeHint().width() > button.width():
                button.setFixedWidth(button.sizeHint().width() + D("nav_safety"))
            color_key = "text" if active else "text_secondary"
            set_qicon(
                button,
                f"material:{self.nav_icons[pid]}",
                D("icon_medium"),
                color=T(color_key),
                color_key=color_key,
            )
            button.style().unpolish(button)
            button.style().polish(button)
            self._refresh_tooltip(pid)

        # Changing a fixed-width button does not reliably invalidate the
        # parent's cached geometry in Qt.  Activate explicitly so the next
        # inactive icon cannot remain at its old coordinate.
        nav_layout = self.navigation.layout()
        if nav_layout is not None:
            nav_layout.activate()
        self.navigation.updateGeometry()

    def set_settings_active(self, active: bool):
        self.settings_button.setProperty("active", bool(active))
        self.settings_button.style().unpolish(self.settings_button)
        self.settings_button.style().polish(self.settings_button)


class CompactBanner(QFrame):
    """A single-line dependency notice with the full text in its tooltip."""

    def __init__(self, text: str, color: str, parent=None):
        super().__init__(parent)
        self.setObjectName("banner")
        self.setProperty("compact", True)
        self.setFixedHeight(D("banner_height"))
        self.setToolTip(text)
        status = semantic_color_key(color) or "info"
        self.setProperty("status", status)
        icon_name = {
            "success": "check_circle",
            "warning": "warning",
            "error": "error",
            "info": "info",
        }.get(status, "info")
        layout = make_hbox(
            self, margins=("space_12", 0, "space_12", 0), spacing="space_8"
        )
        layout.addWidget(make_icon(f"material:{icon_name}", 16, color=color))
        label = make_elided_label(text, "banner_text", color=color)
        label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        layout.addWidget(label, 1)


class MainStatusBar(QFrame):
    """The 30 px downloads, speed and tasks status strip."""

    def __init__(self, parent=None, language="fr"):
        super().__init__(parent)
        self.setObjectName("main_status_bar")
        self.setFixedHeight(D("status_bar_height"))
        self._language = _normalise_language(language)
        layout = make_hbox(
            self,
            margins=("page_margin", 0, "page_margin", 0),
            spacing="space_16",
        )

        self.downloads_label = make_elided_label("", "status_downloads")
        self.downloads_label.setObjectName("status_downloads")
        self.downloads_label.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        layout.addWidget(self.downloads_label)

        self.speed_label = make_elided_label("", "status_speed")
        self.speed_label.setObjectName("status_speed")
        self.speed_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        layout.addWidget(self.speed_label, 1)

        self.tasks_label = make_elided_label("", "status_tasks")
        self.tasks_label.setObjectName("status_tasks")
        self.tasks_label.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        layout.addWidget(self.tasks_label)
        self.set_language(self._language)

    def set_language(self, language: str):
        self._language = _normalise_language(language)

    def set_values(self, downloads: str, speed: str, tasks: str):
        for label, value in (
            (self.downloads_label, downloads),
            (self.speed_label, speed),
            (self.tasks_label, tasks),
        ):
            label.setText(value)
            label.setToolTip(value)


__all__ = [
    "APP_NAME", "APP_VERSION", "NAV_ITEMS", "CompactBanner", "MainHeader",
    "MainStatusBar",
]
