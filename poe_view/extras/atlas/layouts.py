"""Die Atlanten aller Seasons, für die es eine Lage gibt (§4.80).

Eine Season kommt dazu, eine alte bleibt stehen: Frühere Ligen behalten so
ihren eigenen Atlas (Peter, 2026-12-25: "Ja, Seasons aufheben"). Jede Lage
erzeugt ``tools/make_atlas_layout.py`` aus der Atlas-Grafik von poedb.tw.
Ausdrücklich importiert, damit PyInstaller sie mitnimmt.
"""

from __future__ import annotations

from typing import NamedTuple

from poe_view.extras.atlas import layout_coven

MAP, UNIQUE, SPECIAL, ENCOUNTER, LEAGUE, SLOT = (
    "map", "unique", "special", "encounter", "league", "slot")

KIND_LABELS = {
    MAP: "Map", UNIQUE: "Unique map", SPECIAL: "Special map",
    ENCOUNTER: "Boss or encounter", LEAGUE: "League area", SLOT: "Watchstone slot",
}


class Node(NamedTuple):
    name: str
    x: int
    y: int
    kind: str


class Layout(NamedTuple):
    season: str             # wie in season_log ("Coven")
    version: str            # Spielstand ("3.30")
    nodes: tuple[Node, ...]
    edges: tuple[tuple[str, str], ...]


def _aus(modul) -> Layout:
    return Layout(modul.SEASON, modul.VERSION, tuple(Node(*n) for n in modul.NODES),
                  tuple(modul.EDGES))


LAYOUTS: dict[str, Layout] = {lage.season: lage for lage in (_aus(layout_coven),)}
