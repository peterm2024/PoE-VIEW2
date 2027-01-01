"""Eine Datei je Konto, darin je Liga ein Satz Einträge (ARCHITEKTUR §4.98).

Für die Module: In Kingsmarch liegen so Häfen, Lager und Karten, in der
Bucket list die Ziele.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from poe_view.services.account_files import path as account_file
from poe_view.services.atomic_json import write_json

log = logging.getLogger(__name__)


def path(name: str, konto: str) -> Path:
    """Als Funktion, damit die Testfixture greift."""
    return account_file(name, konto)


def _lesen(name: str, konto: str) -> dict | None:
    """``None`` = die Datei ist da, aber nicht lesbar: dann nie schreiben."""
    try:
        roh = json.loads(path(name, konto).read_text(encoding="utf-8"))
        return roh if isinstance(roh, dict) else None
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log.exception("%s nicht gelesen", name)
        return None


def leagues(name: str, konto: str) -> list[str] | None:
    """Die Ligen mit Einträgen, ``None``, wenn die Datei nicht lesbar ist."""
    roh = _lesen(name, konto)
    return None if roh is None else [liga for liga, e in roh.items() if isinstance(e, dict) and e]


def load(name: str, konto: str, liga: str) -> dict:
    eintraege = (_lesen(name, konto) or {}).get(liga)
    return eintraege if isinstance(eintraege, dict) else {}


def put(name: str, konto: str, liga: str, eintraege: dict) -> bool:
    """Ersetzt nur die genannten Einträge dieser Liga."""
    roh = _lesen(name, konto)
    if roh is None:
        return False
    roh[liga] = {**(roh[liga] if isinstance(roh.get(liga), dict) else {}), **eintraege}
    try:
        path(name, konto).parent.mkdir(parents=True, exist_ok=True)
        write_json(path(name, konto), roh)
    except OSError:
        log.exception("%s nicht gespeichert", name)
        return False
    return True
