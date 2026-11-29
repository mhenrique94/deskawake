"""Traduções do DeskAwake (gettext, domínio ``deskawake``)."""

from __future__ import annotations

import gettext
import os
from pathlib import Path

DOMAIN = "deskawake"

_ROOT = Path(__file__).resolve().parent.parent


def _localedir() -> str:
    candidates = (
        os.environ.get("DESKAWAKE_LOCALEDIR", ""),
        str(_ROOT / "locale"),
        "/app/share/locale",
        "/usr/share/locale",
    )
    for candidate in candidates:
        if candidate and Path(candidate).is_dir():
            return candidate
    return "/usr/share/locale"


gettext.bindtextdomain(DOMAIN, _localedir())
gettext.textdomain(DOMAIN)

_ = gettext.gettext
