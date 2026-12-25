"""Der Atlas der laufenden Season: welche Karten fertig sind, welche fehlen.

Peter, 2026-12-22: "Mich würden die Karten interessieren, welche noch
fehlen." GGGs Schnittstelle liefert keinen Atlas-Fortschritt, und die
Karten-Items heißen seit dem Umbau nur noch "Map (Tier 6)". Zwei Dinge
lassen sich trotzdem sicher sagen (ARCHITEKTUR §4.75):

- **Fertig** ist eine Karte, in der ein Atlas-Punkt kam
  (``zone_watcher.atlas_points``). Gemessen 2026-12-22: 64 Karten mit
  Punkt, der Atlas im Spiel zeigte "64/100".
- **Welche Karten es gibt**, steht in ``MAPS`` — fest im Programm, weil
  es keine abrufbare Quelle gibt (poewiki.net sperrt Abrufe mit einer
  Bot-Prüfung, poe.ninja führt keine einzelnen Karten mehr, RePoE hat
  keine Atlas-Tabelle).

Quelle von ``MAPS``: die Atlas-Grafik auf poedb.tw ("Atlas of Worlds",
Spielstand 3.30, abgerufen 2026-12-23). Von ihren 116 Kartenknoten
fallen 16 Sonderknoten weg — vier Watchstone-Plätze, die vier
Shaper-Wächter, Vaal Temple, Valdo's Oubliette, Abomination, Blighted
Lands, Citadel, Fortress, Sanctuary, Ziggurat. Übrig bleiben genau die
100, die der Atlas im Spiel zählt, und alle 64 Karten mit Punkt sind
darunter. **Bei einem großen Patch prüfen:** Zeigt der Atlas im Spiel
eine andere Gesamtzahl als ``len(MAPS)``, ist die Liste veraltet.

``TIERS`` hat die Kartenstufe je Karte, von derselben Seite (Peter,
2026-12-23: "Der Tier sollte bei den offenen Karten auch schon drin
stehen"). Gegengeprüft: Bei allen 68 Karten, die Peter in Covens betrat,
ist die gemessene Stufe (Monsterlevel − 67) genau die von poedb. Ruthless
hat eigene Stufen (``poe-verhalten.md``: Colonnade dort 6 statt 5) — für
Ruthless-Ligen nennt ``tier_of`` deshalb keine.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from poe_view import config
from poe_view.services.atomic_json import write_json
from poe_view.services.league_log import UNKNOWN
from poe_view.services.passive_tree import is_ruthless
from poe_view.services.zone_catalog import MAP, LeagueStats, ZoneRecord

log = logging.getLogger(__name__)

TIERS = {
    "Malformation": 1, "Marshes": 1, "Pit": 1, "Silo": 1,
    "Colosseum": 2, "Crater": 2, "Geode": 2, "Jungle Valley": 2,
    "Lava Lake": 2, "Mud Geyser": 2, "Overgrown Ruin": 2, "Shrine": 2,
    "Crimson Temple": 3, "Defiled Cathedral": 3, "Iceberg": 3, "Mausoleum": 3,
    "Peninsula": 3, "Strand": 3,
    "Arcade": 4, "Dig": 4, "Mesa": 4, "Residence": 4, "Spider Lair": 4,
    "Underground Sea": 4,
    "Academy": 5, "Barrows": 5, "Cage": 5, "Fields": 5, "Infested Valley": 5,
    "Lookout": 5, "Overgrown Shrine": 5, "Volcano": 5,
    "Belfry": 6, "Burial Chambers": 6, "Core": 6, "Crystal Ore": 6,
    "Grotto": 6, "Shore": 6,
    "Basilica": 7, "City Square": 7, "Palace": 7, "Ramparts": 7,
    "Relic Chambers": 7, "Tower": 7,
    "Cemetery": 8, "Coves": 8, "Fungal Hollow": 8, "Graveyard": 8,
    "Terrace": 8, "Waste Pool": 8,
    "Ancient City": 9, "Bone Crypt": 9, "Caldera": 9, "Channel": 9,
    "Mineral Pools": 9, "Villa": 9,
    "Carcass": 10, "Dunes": 10, "Promenade": 10, "Racecourse": 10,
    "Scriptorium": 10, "Siege": 10, "Spider Forest": 10,
    "Underground River": 10,
    "Armoury": 11, "Cold River": 11, "Colonnade": 11, "Desert Spring": 11,
    "Maze": 11, "Pen": 11,
    "Arachnid Nest": 12, "Excavation": 12, "Factory": 12, "Sepulchre": 12,
    "Temple": 12, "Tropical Island": 12,
    "Conservatory": 13, "Moon Temple": 13, "Necropolis": 13, "Park": 13,
    "Plateau": 13, "Summit": 13,
    "Castle Ruins": 14, "Cursed Crypt": 14, "Desert": 14, "Museum": 14,
    "Primordial Pool": 14, "Reef": 14, "Sulphur Vents": 14, "Sunken City": 14,
    "Arid Lake": 15, "Coral Ruins": 15, "Dungeon": 15, "Grave Trough": 15,
    "Vaal Pyramid": 15, "Wasteland": 15,
    "Haunted Mansion": 16, "Phantasmagoria": 16, "Port": 16, "Thicket": 16,
}
MAPS = frozenset(TIERS)

DONE = "done"
OPEN = "open"

# Kennung der Platzhalter-Zeilen. Eine echte Gebiets-Kennung beginnt nie
# so, und die Tabelle braucht eine eindeutige (Auswahl, Aufklappen).
PLACEHOLDER_PREFIX = "atlas:"


def tier_of(name: str, league: str | None) -> int | None:
    """Die Stufe einer Atlas-Karte laut ``TIERS`` — ``None`` für Karten
    außerhalb der Liste und in Ruthless-Ligen, deren Stufen abweichen."""
    if league is None or is_ruthless({}, league):
        return None
    return TIERS.get(name)


def annotate(records: list[ZoneRecord], points: list[tuple[datetime, str]],
             league_of: Callable[[datetime], str] | None = None) -> list[ZoneRecord]:
    """Die Atlas-Spalte füllen und fehlende Karten als Platzhalter anhängen.

    Nur Ligen mit mindestens einem Atlas-Punkt bekommen eine Atlas-
    Spalte: Ohne Punkt ist nicht zu unterscheiden, ob dort gar nicht
    gemappt wurde oder ob die Zeilen nur noch fehlen. In diesen Ligen
    trägt jede Karte aus ``MAPS`` "done" oder "open"; eine, die dort nie
    betreten wurde, kommt als Platzhalter dazu (``ZoneRecord.placeholder``,
    nur in der Anzeige, nie im gespeicherten Katalog).

    ``points`` sollen ab dem Beginn der laufenden Season reichen
    (§zone_watcher.atlas_points): ``MAPS`` ist der Atlas DIESER Season."""
    fertig: dict[str, dict[str, str]] = {}
    fremd = 0
    for zeit, zone in points:
        if zone not in MAPS:
            fremd += 1
            continue
        liga = (league_of(zeit) if league_of else UNKNOWN) or UNKNOWN
        fertig.setdefault(liga, {}).setdefault(zone, zeit.isoformat(timespec="seconds"))
    if fremd:
        # Maven's Crucible gibt auch Punkte. Viele fremde Zonen hießen
        # dagegen: Die Liste ist veraltet.
        log.info("Atlas: %d Punkt(e) außerhalb der Kartenliste", fremd)
    if not fertig:
        return records
    karten: dict[str, ZoneRecord] = {}
    for record in records:
        record.atlas = {}
        if record.category == MAP and record.name in MAPS:
            karten[record.name] = record
    ergebnis = list(records)
    platzhalter: dict[str, ZoneRecord] = {}
    for liga, namen in fertig.items():
        for name in sorted(MAPS):
            stand = DONE if name in namen else OPEN
            record = karten.get(name)
            if record is None or liga not in record.leagues:
                record = platzhalter.get(name)
                if record is None:
                    record = ZoneRecord(area_id=PLACEHOLDER_PREFIX + name, name=name,
                                        category=MAP, placeholder=True)
                    platzhalter[name] = record
                    ergebnis.append(record)
                record.leagues[liga] = LeagueStats()
            record.atlas[liga] = stand
    return ergebnis


def progress(records: list[ZoneRecord], league: str | None) -> tuple[int, int] | None:
    """(fertig, gesamt) einer Liga — ``None``, wenn sie keine Atlas-Spalte
    hat (§annotate) oder alle Ligen zusammen gezeigt werden."""
    if league is None:
        return None
    staende = [r.atlas[league] for r in records if league in r.atlas]
    if not staende:
        return None
    return sum(1 for s in staende if s == DONE), len(staende)


# --- Aufheben (§4.80): Atlas-Punkte je Liga ------------------------------- #
#
# Peter, 2026-12-25: "Merken wir uns eigentlich die ganzen
# seasons-spezifischen Sachen, so dass man sie sich von früher auch
# anschauen kann?" — "Ja, Seasons aufheben". Bis dahin kamen die Punkte bei
# jedem Öffnen frisch aus der Client.txt; kürzt das Spiel sie, waren sie
# weg. Und die Liga eines Punkts lässt sich nur während seiner Season
# bestimmen (§MainWindow._league_lookup: davor sind die Charaktere längst
# in die permanente Liga gewandert). Deshalb wird jeder Punkt beim ersten
# Sehen mit seiner Liga festgehalten.


class AtlasPoint(NamedTuple):
    at: datetime
    zone: str
    league: str


def store_path(account_name: str) -> Path:
    """Funktion statt Konstante (CLAUDE.md, "Tests")."""
    sicher = re.sub(r"[^A-Za-z0-9#_-]", "_", account_name or "unknown")
    return config.APP_DATA_DIR / f"atlas-{sicher}.json"


def load_points(path: Path) -> dict[tuple[str, str], str]:
    """(Zeit, Zone) → Liga. Ein kaputter Eintrag kostet nur sich selbst."""
    try:
        roh = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    punkte: dict[tuple[str, str], str] = {}
    liste = roh.get("points") if isinstance(roh, dict) else None
    for eintrag in liste if isinstance(liste, list) else []:
        try:
            zeit, zone, liga = eintrag
            datetime.fromisoformat(zeit)
            punkte[(str(zeit), str(zone))] = str(liga)
        except (TypeError, ValueError):
            continue
    return punkte


def remembered_points(fresh: list[tuple[datetime, str]], account_name: str,
                      league_of: Callable[[datetime], str] | None) -> list[AtlasPoint]:
    """Gespeicherte und frische Punkte zusammen, nach Zeit. Ein neuer Punkt
    bekommt seine Liga von ``league_of``; ein gespeicherter mit unbekannter
    Liga, sobald sie bekannt ist. Gespeichert wird nur, wenn sich etwas
    geändert hat."""
    pfad = store_path(account_name)
    punkte = load_points(pfad)
    geaendert = False
    for zeit, zone in fresh:
        schluessel = (zeit.isoformat(timespec="seconds"), zone)
        alt = punkte.get(schluessel)
        if alt is not None and alt != UNKNOWN:
            continue
        liga = (league_of(zeit) if league_of else UNKNOWN) or UNKNOWN
        if alt is None or liga != UNKNOWN:
            geaendert = geaendert or liga != alt
            punkte[schluessel] = liga
    if geaendert:
        try:
            pfad.parent.mkdir(parents=True, exist_ok=True)
            write_json(pfad, {"version": 1, "points": [[z, n, l] for (z, n), l
                                                       in sorted(punkte.items())]})
        except OSError as fehler:
            log.warning("Atlas-Punkte nicht speicherbar (%s): %s", pfad, fehler)
    return [AtlasPoint(datetime.fromisoformat(z), n, l) for (z, n), l in sorted(punkte.items())]

