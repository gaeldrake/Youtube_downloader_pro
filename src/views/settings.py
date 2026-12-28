"""Settings view presentation layer.

All settings fields, validation and persistence stay in the original page;
this view only harmonizes the outer layout.
"""

from ..components import configure_layout
from ..pages.settings_page import SettingsPage as _SettingsPage


class SettingsPage(_SettingsPage):
    def _build(self):
        super()._build()
        configure_layout(
            self.layout(),
            margins=("page_margin", "page_margin", "page_margin", "page_margin"),
            spacing=0,
        )
