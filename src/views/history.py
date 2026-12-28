"""History view presentation layer; history logic remains unchanged."""

from ..components import configure_layout
from ..pages.history_page import HistoryPage as _HistoryPage


class HistoryPage(_HistoryPage):
    def _build(self):
        super()._build()
        configure_layout(
            self.layout(),
            margins=("page_margin", "page_margin", "page_margin", "page_margin"),
            spacing="card_gap",
        )
