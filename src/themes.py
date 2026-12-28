"""Theme compatibility layer.

The strict Glass theme is generated from :mod:`src.theme`.  Legacy palette
names remain available to existing settings files, but their QSS uses the same
canonical metrics instead of a second, divergent stylesheet implementation.
"""

from .theme import (
    GLASS_THEME,
    LEGACY_PALETTES,
    build_glass_stylesheet,
    build_legacy_stylesheet,
    legacy_theme_values,
)


THEMES = {
    "glass": GLASS_THEME,
    **LEGACY_PALETTES,
}

CURRENT_THEME = "glass"


def T(key: str) -> str:
    """Return a semantic or legacy color from the active theme.

    Unknown theme names retain the historical Midnight fallback.  Missing
    keys fall back to Glass only when the active palette does not define them.
    """
    theme_key = CURRENT_THEME if CURRENT_THEME in THEMES else "midnight"
    if theme_key == "glass":
        values = GLASS_THEME
    else:
        values = legacy_theme_values(THEMES[theme_key])
    return values.get(key, GLASS_THEME.get(key, GLASS_THEME["error"]))


def build_stylesheet(theme_key: str, font_family: str | None = None) -> str:
    """Build QSS without maintaining a separate legacy visual system."""
    if theme_key == "glass":
        return build_glass_stylesheet(font_family)
    theme = THEMES.get(theme_key, THEMES["midnight"])
    return build_legacy_stylesheet(theme, font_family)


__all__ = ["THEMES", "CURRENT_THEME", "T", "build_stylesheet"]
