"""Was einmal fest in PoE-VIEW2 steckte und seit v0.36.0 ein Extra ist.

Wer es benutzt hat, soll nach der Aktualisierung nicht suchen müssen: Statt
des Fensters steht im Extras-Menü, wo es jetzt zu haben ist. Benutzt hat es,
wer Daten davon hat; ein neuer Nutzer sieht nichts. Kann in ein paar
Versionen wieder weg.
"""

from __future__ import annotations

from typing import NamedTuple

from poe_view import config, extras

PAGE = "https://github.com/peterm2024/PoE-VIEW2-extras/releases"


class Moved(NamedTuple):
    key: str
    title: str
    data: str               # Muster der Dateien, die es angelegt hat


_ALLE = (Moved("lab", "🏆 Lab", "lab-runs-*.json"), Moved("delve", "⛏ Delve", "delve-*.json"))


def _versteckt(key: str) -> str:
    return f"extras/{key}/moved_hint_hidden"


def missing(da: set[str]) -> list[Moved]:
    """Was fehlt, obwohl Daten davon da sind; ``da`` sind die Schlüssel der
    Dateien im Extras-Ordner, geladen oder nicht."""
    return [m for m in _ALLE if m.key not in da
            and not extras.settings().value(_versteckt(m.key), False, type=bool)
            and any(config.APP_DATA_DIR.glob(m.data))]


def hide(key: str) -> None:
    extras.settings().setValue(_versteckt(key), True)
