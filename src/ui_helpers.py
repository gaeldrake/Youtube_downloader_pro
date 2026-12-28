"""Backward-compatible imports for the reusable component layer.

New views should import from :mod:`src.components`; existing callers keep
working through this module during the UI migration.
"""

from .components.widgets import (
    CircularProgress, GlassCard, empty_state, make_btn, make_label,
    make_page_header, pill, sep, scroll_area,
)

__all__ = [
    "CircularProgress", "GlassCard", "empty_state", "make_btn", "make_label",
    "make_page_header", "pill", "sep", "scroll_area",
]
