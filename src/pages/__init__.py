"""Legacy page exports; new code should prefer :mod:`src.views`."""

from .start_page import StartPage
from .pending_page import PendingPage
from .queue_page import QueuePage
from .history_page import HistoryPage
from .settings_page import SettingsPage

__all__ = ["StartPage", "PendingPage", "QueuePage", "HistoryPage", "SettingsPage"]
