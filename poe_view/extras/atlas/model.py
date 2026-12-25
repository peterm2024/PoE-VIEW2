"""Was das Atlas-Bild zeigt: je Knoten sein Stand in einer Liga (§4.80).

Ohne Qt, damit es sich ohne Fenster prüfen lässt.

- **Karten** (die 100, die der Atlas im Spiel zählt): ``done`` mit
  Atlas-Punkt, ``entered`` betreten ohne Punkt, sonst ``open``.
- **Sonderknoten** (Unique-Karten, Guardians, Begegnungen, Liga-Gebiete;
  Peter, 2026-12-25: "auch mitnehmen"): ``entered`` oder ``open``. Einen
  Atlas-Punkt geben sie nicht. Erkannt wird der Besuch am Namen der Zone —
  an Peters Log am 2026-12-25 nicht nachprüfbar, er hatte noch keinen
  betreten.
- **Watchstone-Plätze**: kein Stand, nur Wegpunkte der Linien.

"Betreten" heißt: in DIESER Season. Die permanenten Ligen laufen über
Seasons hinweg, und eine Zone der Vorsaison ist im neuen Atlas eine andere.
"""

from __future__ import annotations

from datetime import datetime
from typing import NamedTuple

from poe_view.extras.atlas.layouts import LAYOUTS, MAP, SLOT, Layout, Node
from poe_view.services import atlas
from poe_view.services.league_log import UNKNOWN
from poe_view.services.season_log import Season, season_at
from poe_view.services.zone_catalog import MAP as MAP_CATEGORY
from poe_view.services.zone_catalog import LeagueStats, ZoneRecord

DONE, ENTERED, OPEN, NONE = "done", "entered", "open", ""


class NodeState(NamedTuple):
    node: Node
    status: str
    tier: int | None
    stats: LeagueStats | None       # die Zahlen der Liga, ``None`` = nie betreten
    point_at: datetime | None       # wann der Atlas-Punkt kam


class Choice(NamedTuple):
    season: str
    league: str
    label: str


def choices(points: list[atlas.AtlasPoint], seasons: list[Season],
            current_league: str, now: datetime | None = None) -> list[Choice]:
    """Was die Liga-Auswahl anbietet: oben die laufende Liga, dann jede
    andere mit Atlas-Punkten, jüngste zuerst — nur Seasons, für die es eine
    Lage gibt."""
    jetzt = season_at(now or datetime.now(), seasons)
    gesehen: dict[tuple[str, str], datetime] = {}
    for p in points:
        if p.league == UNKNOWN:
            continue
        schluessel = (season_at(p.at, seasons), p.league)
        gesehen[schluessel] = max(gesehen.get(schluessel, p.at), p.at)
    paare = sorted(gesehen, key=gesehen.get, reverse=True)
    if current_league and jetzt in LAYOUTS:
        paare = [(jetzt, current_league)] + [p for p in paare if p != (jetzt, current_league)]
    return [Choice(s, liga, f"{liga} — {LAYOUTS[s].version}") for s, liga in paare
            if s in LAYOUTS]


def _grenzen(season: str, seasons: list[Season]) -> tuple[str, str]:
    """Beginn der Season und der nächsten, als ISO-Text wie ``last_seen``."""
    starts = sorted(s.start for s in seasons)
    beginn = next((s.start for s in seasons if s.id == season), None)
    if beginn is None:
        return "", "9999"
    danach = next((s for s in starts if s > beginn), None)
    return beginn.isoformat(), danach.isoformat() if danach else "9999"


def states(layout: Layout, league: str, points: list[atlas.AtlasPoint],
           records: list[ZoneRecord] | None, seasons: list[Season]) -> list[NodeState]:
    von, bis = _grenzen(layout.season, seasons)
    punkte: dict[str, datetime] = {}
    for p in points:
        if p.league == league and season_at(p.at, seasons) == layout.season:
            punkte.setdefault(p.zone, p.at)
    # Je Name die Zahlen dieser Liga; für Karten die Karten-Zeile (ein
    # Name kann auch eine Akt-Zone sein).
    zahlen: dict[str, LeagueStats] = {}
    for record in records or []:
        if record.placeholder or league not in record.leagues:
            continue
        if record.name in zahlen and record.category != MAP_CATEGORY:
            continue
        zahlen[record.name] = record.leagues[league]
    ergebnis = []
    for node in layout.nodes:
        werte = zahlen.get(node.name)
        betreten = werte is not None and werte.visits > 0 and von <= werte.last_seen < bis
        if node.kind == SLOT:
            stand = NONE
        elif node.kind == MAP:
            stand = DONE if node.name in punkte else ENTERED if betreten else OPEN
        else:
            stand = ENTERED if betreten else OPEN
        ergebnis.append(NodeState(node, stand,
                                  atlas.tier_of(node.name, league) if node.kind == MAP else None,
                                  werte if betreten else None, punkte.get(node.name)))
    return ergebnis


def progress(staende: list[NodeState]) -> tuple[int, int, int]:
    """(fertig, betreten ohne Punkt, alle) der Karten."""
    karten = [s for s in staende if s.node.kind == MAP]
    return (sum(1 for s in karten if s.status == DONE),
            sum(1 for s in karten if s.status == ENTERED), len(karten))
