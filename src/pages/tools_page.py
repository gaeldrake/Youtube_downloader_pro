"""Presentation for the main window's Outils stacked page.

The callbacks are supplied by MainWindow.  This page does not own or modify any
queue, download, history, or settings data; it only exposes the existing actions.
"""

from __future__ import annotations

from typing import Callable, Dict

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QScrollArea, QSizePolicy, QWidget

from ..components import (
    configure_layout,
    make_btn,
    make_hbox,
    make_icon,
    make_label,
    make_vbox,
)
from ..theme import D
from ..themes import T


_ACTION_ORDER = (
    "batch", "profile", "history", "float_window",
    "health", "shortcuts", "settings", "exit",
)

_STRINGS = {
    "fr": {
        "title": "Outils",
        "subtitle": "Accédez aux actions existantes sans changer vos téléchargements.",
        "batch": "Import par lot",
        "batch_action": "Importer des URL",
        "profile": "Profil Instagram",
        "profile_action": "Ouvrir le profil…",
        "history": "Historique",
        "history_action": "Voir l’historique",
        "float_window": "Fenêtre flottante",
        "float_window_action": "Afficher / masquer",
        "health": "Contrôle de santé",
        "health_action": "Vérifier les dépendances",
        "shortcuts": "Raccourcis clavier",
        "shortcuts_action": "Afficher l’aide",
        "settings": "Paramètres",
        "settings_action": "Ouvrir les réglages",
        "exit": "Quitter",
        "exit_action": "Quitter l’application",
    },
    "en": {
        "title": "Tools",
        "subtitle": "Open the existing actions without changing your downloads.",
        "batch": "Batch import",
        "batch_action": "Import URLs",
        "profile": "Instagram profile",
        "profile_action": "Open profile…",
        "history": "History",
        "history_action": "View history",
        "float_window": "Floating window",
        "float_window_action": "Show / hide",
        "health": "Health check",
        "health_action": "Check dependencies",
        "shortcuts": "Keyboard shortcuts",
        "shortcuts_action": "Show help",
        "settings": "Settings",
        "settings_action": "Open settings",
        "exit": "Exit",
        "exit_action": "Exit application",
    },
}

_ICONS = {
    "batch": "playlist_add",
    "profile": "account_circle",
    "history": "history",
    "float_window": "smart_display",
    "health": "info",
    "shortcuts": "keyboard",
    "settings": "settings",
    "exit": "logout",
}


class ToolsPage(QWidget):
    """A scrollable, two-column page of real application actions."""

    def __init__(
        self, actions: Dict[str, Callable[[], object]], language: str = "fr",
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("tools_page")
        self._actions = actions
        missing = [key for key in _ACTION_ORDER if key not in actions]
        if missing:
            raise ValueError(f"Missing Tools actions: {', '.join(missing)}")
        self._language = "en" if str(language).lower().startswith("en") else "fr"
        self._cards = {}
        self._build()

    def _build(self):
        outer = make_vbox(self, margins=0, spacing=0)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("tools_scroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroll.setMinimumSize(0, 0)
        self.scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding,
        )

        self.content = QWidget()
        self.content.setObjectName("tools_content")
        content_layout = make_vbox(
            self.content,
            margins=("page_margin", "page_margin", "page_margin", "page_margin"),
            spacing="card_gap",
        )
        self.title_label = make_label("", "page_title", word_wrap=False)
        self.subtitle_label = make_label("", "page_subtitle", word_wrap=True)
        content_layout.addWidget(self.title_label)
        content_layout.addWidget(self.subtitle_label)

        self.grid = QGridLayout()
        configure_layout(self.grid, margins=0, spacing="card_gap")
        content_layout.addLayout(self.grid)
        content_layout.addStretch(1)
        self.scroll.setWidget(self.content)
        outer.addWidget(self.scroll, 1)

        for index, key in enumerate(_ACTION_ORDER):
            card = QFrame()
            card.setObjectName("tool_card")
            card.setProperty("tool_action", key)
            card.setMinimumHeight(D("tool_card_height"))
            card_layout = make_vbox(
                card,
                margins=("card_padding", "card_padding", "card_padding", "card_padding"),
                spacing="space_8",
            )
            heading = make_hbox(spacing="space_8")
            heading.addWidget(make_icon(
                f"material:{_ICONS[key]}", D("icon_medium"), color=T("accent"),
                color_key="accent",
            ))
            title = make_label("", "section_title", word_wrap=True)
            heading.addWidget(title, 1)
            card_layout.addLayout(heading)
            button = make_btn(
                "", "btn_secondary",
                callback=lambda _checked=False, action=key: self._actions[action](),
                icon=f"material:{_ICONS[key]}",
            )
            button.setObjectName(f"tool_{key}")
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed,
            )
            card_layout.addWidget(button)
            card_layout.addStretch(1)
            self.grid.addWidget(card, index // 2, index % 2)
            self._cards[key] = (card, title, button)
        self.set_language(self._language)

    def set_language(self, language: str):
        self._language = "en" if str(language).lower().startswith("en") else "fr"
        strings = _STRINGS[self._language]
        self.title_label.setText(strings["title"])
        self.subtitle_label.setText(strings["subtitle"])
        for key, (_card, title, button) in self._cards.items():
            title.setText(strings[key])
            button.setText(strings[f"{key}_action"])
            button.setToolTip(strings[f"{key}_action"])
            button.setAccessibleName(strings[f"{key}_action"])

    def refresh(self):
        """Tools actions are stateless; keep the navigation API symmetric."""
        return None


__all__ = ["ToolsPage"]
