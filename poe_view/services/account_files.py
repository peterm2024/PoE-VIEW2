"""Wo die Dateien eines Kontos liegen — nur hier (ARCHITEKTUR §4.90).

Peter, 2026-12-27: "Wir könnten auch pro Konto einen eigenen Ordner
machen." Bis dahin baute jede Stelle ihren Pfad selbst, zehn insgesamt,
drei davon in den Extras. Damit der Umzug in Ordner eine Änderung an einer
Datei bleibt und kein schon verteiltes Modul bricht, fragen jetzt alle hier.
Umgezogen ist noch nichts: Jeder Name ist derselbe wie vorher.
"""

from __future__ import annotations

import re
from pathlib import Path

from poe_view import config
from poe_view.services.csv_export import sanitize_filename

# Diese Dateien ersetzten schon immer alles außer ASCII durch "_", die
# übrigen nur, was Windows verbietet. Für die meisten Konten ist das
# dasselbe, für "Jäger#1234" nicht — vereinheitlicht, fände so jemand seine
# Daten nicht wieder. Neue Arten gehören NICHT hierher: Zwei Konten mit
# koreanischem Namen gleicher Länge und Nummer teilten sich eine Datei.
_ASCII_ONLY = frozenset({"atlas", "slot-priorities", "zone-catalog",
                         "delve", "delve-map", "lab-runs"})


def _sicher(kind: str, text: str) -> str:
    if kind in _ASCII_ONLY:
        return re.sub(r"[^A-Za-z0-9#_-]", "_", text or "unknown")
    return sanitize_filename(text, fallback="account")


def path(kind: str, account_name: str, part: str | None = None) -> Path:
    """Die Datei der Art ``kind`` für ein Konto; ``part`` unterteilt weiter,
    etwa nach Liga. Als Funktion, damit ein umgebogenes ``APP_DATA_DIR``
    greift (CLAUDE.md, "Tests")."""
    teile = [kind, _sicher(kind, account_name)]
    if part is not None:
        teile.append(_sicher(kind, part))
    return config.APP_DATA_DIR / f"{'-'.join(teile)}.json"


def exists(kind: str) -> bool:
    """Ob irgendein Konto Daten dieser Art hat."""
    return any(config.APP_DATA_DIR.glob(f"{kind}-*.json"))
