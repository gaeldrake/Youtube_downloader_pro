"""Application Start view.

The compact presentation and all existing submit/batch/profile behavior live
in :mod:`src.pages.start_page`.  Keeping this alias preserves the view-layer
imports used by the main window and by older callers.
"""

from ..pages.start_page import StartPage as _StartPage


class StartPage(_StartPage):
    """Compact Start page; behavior is inherited unchanged."""

    pass
