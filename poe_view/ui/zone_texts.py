"""Was die beiden Reiter des Zonen-Fensters gleich schreiben und sortieren
(§zone_table, §map_runs_tab)."""

from __future__ import annotations

import textwrap

from PySide6.QtCore import Qt

# Zeichen je Tooltip-Zeile: Reinen Text bricht Qt nicht selbst um, und die
# Einzellevel der Azurite Mine ergäben eine Zeile von rund 140 Zeichen.
_TOOLTIP_BREITE = 90

# Sortierrolle wie in der Item-Tabelle: "70–77" ist als Text sinnlos
# sortierbar, als Zahl (höchster gesehener Level) nicht.
NUMERIC_SORT_ROLE = Qt.ItemDataRole.UserRole + 1

# Unter diesem Anteil gemessener Zeit bleibt XP/h leer (Peter, 2026-12-23,
# "ja bitte"). Anlass Caldera in Covens: 60 von 465 Sekunden gemessen —
# ausgerechnet das Einsammeln nach dem Boss —, angezeigt 3,2 M statt rund
# 90. Am 2026-12-23 lagen 7 von 57 Covens-Karten mit Messung darunter.
MIN_COVERAGE = 0.5


def duration_text(sekunden: float) -> str:
    """"7:12" oder "42 s" — Minuten:Sekunden, solange es Minuten gibt.
    Leer bei 0: Eine Zone, die nur einmal betreten und nie verlassen
    wurde, hat keine gemessene Dauer, und "0:00" wäre eine Behauptung."""
    if sekunden <= 0:
        return ""
    ganze = round(sekunden)         # erst runden, sonst wird aus 119,6 "1:60"
    return f"{ganze} s" if ganze < 60 else f"{ganze // 60}:{ganze % 60:02d}"


def xp_text(rate: float, sekunden: float) -> str:
    if not sekunden:
        return ""
    return f"{rate / 1e6:.1f} M" if rate >= 1e5 else f"{rate / 1e3:.0f} k"


def tooltip_text(absaetze) -> str | None:
    """Die nicht leeren Absätze, umgebrochen und durch Leerzeilen getrennt."""
    zeilen = "\n\n".join(t for t in absaetze if t).split("\n")
    return "\n".join(textwrap.fill(z, _TOOLTIP_BREITE, subsequent_indent="    ")
                     for z in zeilen) or None
