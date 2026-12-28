"""Application views.

The view layer owns presentation while the existing queue, history and
download managers remain the business-logic boundary.
"""

from .downloads import PendingPage, QueuePage
from .history import HistoryPage
from .settings import SettingsPage
from .start import StartPage

__all__ = ["StartPage", "PendingPage", "QueuePage", "HistoryPage", "SettingsPage"]
