"""Datei-Cache für Item-Icons (docs/ARCHITEKTUR.md §4.6).

Dateiname = SHA-1 der URL (URLs enthalten Query-Parameter und Sonderzeichen).
Vor jedem Download wird der Cache geprüft.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from poe_view import config

log = logging.getLogger(__name__)


def _path_for(url: str) -> Path:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
    return config.cache_dir() / "icon-cache" / f"{digest}.png"


def load(url: str) -> bytes | None:
    path = _path_for(url)
    if path.is_file():
        return path.read_bytes()
    return None


def save(url: str, data: bytes) -> None:
    pfad = _path_for(url)
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(data)
    except OSError:
        log.exception("Icon-Cache: Schreiben fehlgeschlagen")
