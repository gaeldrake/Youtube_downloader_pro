"""Download views: presentation only; queue behavior stays in the pages."""

from ..components import configure_layout
from ..pages.pending_page import PendingPage as _PendingPage
from ..pages.queue_page import QueuePage as _QueuePage


class PendingPage(_PendingPage):
    def _build(self):
        super()._build()
        configure_layout(
            self.layout(),
            margins=("page_margin", "page_margin", "page_margin", "page_margin"),
            spacing="card_gap",
        )


class QueuePage(_QueuePage):
    def _build(self):
        super()._build()
        configure_layout(
            self.layout(),
            margins=("page_margin", "page_margin", "page_margin", "page_margin"),
            spacing="card_gap",
        )
