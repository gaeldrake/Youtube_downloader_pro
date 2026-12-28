"""Text cleanup helpers shared by the Qt presentation layer.

This module deliberately has no Qt dependency.  Download managers can keep their
original technical errors while history and widgets receive clean display text.
"""

from __future__ import annotations

import re
from typing import Any


CONNECTION_ERROR_MESSAGE = "Connexion au serveur impossible. Réessayez."
GENERIC_ERROR_MESSAGE = "Une erreur est survenue. Consultez les détails."
DISPLAY_ERROR_MAX_LENGTH = 160

# CSI (including SGR colour codes), OSC, and the remaining two-byte escape
# sequences.  The second expression also handles logs which have already lost
# the ESC byte but retained text such as ``[0;31m``.
_ANSI_SEQUENCE_RE = re.compile(
    r"(?:\x1b\][^\x07]*(?:\x07|\x1b\\)"
    r"|\x1b\[[0-?]*[ -/]*[@-~]"
    r"|\x9b[0-?]*[ -/]*[@-~]"
    r"|\x1b[@-_])"
)
_BARE_SGR_RE = re.compile(r"\[(?:\d{1,3}(?:;\d{1,3})*)?m")

_CONNECTION_RE = re.compile(
    r"(?:urlopen error|connection (?:refused|reset|timed out|error)|"
    r"unable to connect|network (?:error|unreachable)|timed? ?out|"
    r"name or service not known|temporary failure in name resolution|"
    r"bad gateway|service unavailable|gateway timeout|"
    r"ssl|certificate verify failed|proxy error|"
    r"connexion au serveur|serveur impossible|remote end closed)",
    re.IGNORECASE,
)


def strip_ansi(value: Any) -> str:
    """Return *value* as text without terminal escape sequences.

    ``None`` becomes an empty string, matching the behaviour needed by labels
    and history entries.  Other values are converted with ``str`` so a numeric
    history field never causes a display error.
    """

    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    # Repeat because a malformed sequence can expose another sequence when
    # removed.  The bound prevents pathological input from looping forever.
    for _ in range(4):
        cleaned = _BARE_SGR_RE.sub("", _ANSI_SEQUENCE_RE.sub("", text))
        if cleaned == text:
            break
        text = cleaned
    return text


def technical_error(value: Any) -> str:
    """Return the complete, ANSI-free detail intended for a Details dialog."""

    cleaned = strip_ansi(value).strip()
    return cleaned or "Erreur inconnue"


def is_connection_error(value: Any) -> bool:
    """Whether an error describes a server/network connection failure."""

    return bool(_CONNECTION_RE.search(technical_error(value)))


def display_error(value: Any) -> str:
    """Return a short French summary without terminal escape sequences.

    The complete cleaned technical text is deliberately kept in
    :func:`technical_error` for the details dialog.  Unknown technical errors
    therefore never leak an English traceback into a compact status label.
    """

    cleaned = technical_error(value)
    lower = cleaned.lower()
    if is_connection_error(cleaned) or "timeout" in lower:
        return CONNECTION_ERROR_MESSAGE
    if "cancel" in lower or "annul" in lower:
        return "Opération annulée."
    if "ffmpeg" in lower:
        return "FFmpeg est requis pour cette opération."
    if "permission" in lower or "access denied" in lower:
        return "Accès refusé. Vérifiez les droits du dossier."
    if "disk space" in lower or "no space left" in lower:
        return "Espace disque insuffisant."
    if "url" in lower and any(
        word in lower for word in ("invalid", "unsupported", "not supported")
    ):
        return "URL non prise en charge. Vérifiez le lien."
    return GENERIC_ERROR_MESSAGE


def sanitize_history_data(value: Any) -> Any:
    """Recursively remove ANSI sequences from history string values."""

    if isinstance(value, str):
        return strip_ansi(value)
    if isinstance(value, dict):
        return {key: sanitize_history_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [sanitize_history_data(item) for item in value]
    if isinstance(value, tuple):
        return tuple(sanitize_history_data(item) for item in value)
    return value


__all__ = [
    "CONNECTION_ERROR_MESSAGE",
    "GENERIC_ERROR_MESSAGE",
    "DISPLAY_ERROR_MAX_LENGTH",
    "display_error",
    "is_connection_error",
    "sanitize_history_data",
    "strip_ansi",
    "technical_error",
]
