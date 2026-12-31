"""Jeder gelaufene Durchgang einer Karte für sich (ARCHITEKTUR §4.97).

Peter, 2026-12-31, zu den Karten-Mods im Tooltip der Zonen-Tabelle: "die
sind ja für jede gelaufene Map unterschiedlich". An eine Zone gehören sie
also nicht, sondern an den Lauf.

Beginn, Dauer, Tode und ``/kills`` stehen in der Client.txt und werden bei
jedem Auffrischen neu daraus gerechnet. Nur die Erfahrung kommt live
(§zone_catalog.add_experience). Gespeichert wird trotzdem alles: Wird die
Client.txt gekürzt, sind die alten Läufe sonst fort.

Ein Lauf ist Gebiet, Level und Seed; an Peters Log sind es 521 Läufe auf
1449 Eintritte, keiner ohne Seed. Ohne Seed ließe sich die Rückkehr nicht
von einer neuen Karte unterscheiden, solche Aufenthalte fehlen hier.
"""

from __future__ import annotations

import json
import logging
from bisect import bisect_left
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from poe_view.services import account_files, zone_catalog
from poe_view.services.atomic_json import write_json
from poe_view.services.league_log import UNKNOWN

log = logging.getLogger(__name__)

Key = tuple[str, int, str]


@dataclass
class MapRun:
    at: str                    # erstes Betreten, ISO
    area_id: str
    zone: str
    level: int
    seed: str
    league: str = UNKNOWN
    entries: int = 0
    seconds: float = 0.0       # beendete Aufenthalte bis zu einer Stunde
    deaths: int = 0
    kills: int = 0             # samt der Zeit, über die sie gezählt sind
    kill_seconds: float = 0.0
    xp_base: float = 0.0       # vor der Level-Strafe
    xp_seconds: float = 0.0

    @property
    def key(self) -> Key:
        return self.area_id, self.level, self.seed


def path(account_name: str) -> Path:
    """Funktion statt Konstante (CLAUDE.md, "Tests")."""
    return account_files.path("map-runs", account_name)


def load(datei: Path) -> list[MapRun] | None:
    """``None``, wenn die Datei da, aber nicht zu lesen ist — dann darf sie
    auch niemand überschreiben. Ein kaputter Eintrag kostet nur sich selbst."""
    try:
        eintraege = json.loads(datei.read_text(encoding="utf-8"))["runs"]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        log.warning("Karten-Läufe: %s nicht lesbar", datei.name)
        return None
    gelesen = []
    for e in eintraege if isinstance(eintraege, list) else []:
        try:
            datetime.fromisoformat(e["at"])
            gelesen.append(MapRun(
                e["at"], str(e["area_id"]), str(e["zone"]), int(e["level"]), str(e["seed"]),
                str(e["league"]), int(e["entries"]), float(e["seconds"]),
                int(e["deaths"]), int(e["kills"]), float(e["kill_seconds"]),
                float(e["xp_base"]), float(e["xp_seconds"])))
        except (TypeError, ValueError, KeyError):
            continue
    return gelesen


def _save(datei: Path, laeufe: list[MapRun]) -> None:
    datei.parent.mkdir(parents=True, exist_ok=True)
    write_json(datei, {"version": 1, "runs": [asdict(r) for r in laeufe]})


def from_log(stays, readings, deaths=(),
             league_of: Callable[[datetime], str] | None = None,
             same_player: Callable[[datetime, datetime], bool] | None = None
             ) -> dict[Key, MapRun]:
    """Die Läufe, die in der Client.txt stehen — ohne Erfahrung."""
    tode = sorted(deaths)
    laeufe: dict[Key, MapRun] = {}
    for stay in stays:
        if (zone_catalog.categorise(stay.area_id) != zone_catalog.MAP
                or stay.seed in zone_catalog.FIXED_SEEDS):
            continue
        lauf = laeufe.get((stay.area_id, stay.level, stay.seed))
        if lauf is None:
            liga = league_of(stay.entered) if league_of else UNKNOWN
            lauf = MapRun(stay.entered.isoformat(timespec="seconds"), stay.area_id, stay.name,
                          stay.level, stay.seed, liga or UNKNOWN)
            laeufe[lauf.key] = lauf
        lauf.entries += 1
        if 0 < stay.seconds <= zone_catalog.MAX_DWELL_S:
            lauf.seconds += stay.seconds
        # Anders als im Katalog zählen die Tode des laufenden Aufenthalts
        # mit: Hier wird jedes Mal neu gerechnet, nichts doppelt gebucht.
        bis = bisect_left(tode, stay.left) if stay.left else len(tode)
        lauf.deaths += max(0, bis - bisect_left(tode, stay.entered))
    for schluessel, (kills, sekunden) in zone_catalog.kills_by_map(
            stays, readings, same_player).items():
        if schluessel in laeufe:
            laeufe[schluessel].kills = kills
            laeufe[schluessel].kill_seconds = round(sekunden, 1)
    return laeufe


def refresh(account_name: str, stays, readings, deaths=(),
            league_of: Callable[[datetime], str] | None = None,
            same_player: Callable[[datetime, datetime], bool] | None = None) -> list[MapRun]:
    """Alle Läufe, älteste zuerst: die aus der Client.txt samt der
    gespeicherten Erfahrung, dazu die, die nur noch gespeichert sind."""
    datei = path(account_name)
    gespeichert = load(datei)
    alle = {r.key: r for r in gespeichert or []}
    for schluessel, neu in from_log(
            stays, readings, deaths, league_of, same_player).items():
        alt = alle.get(schluessel)
        if alt is None:
            alle[schluessel] = neu
        elif alt.entries <= neu.entries:
            # Weniger Eintritte als gespeichert heißt: Die Client.txt beginnt
            # inzwischen mitten in diesem Lauf.
            alle[schluessel] = replace(neu, xp_base=alt.xp_base, xp_seconds=alt.xp_seconds)
    laeufe = sorted(alle.values(), key=lambda r: r.at)
    if gespeichert is not None and laeufe != gespeichert:
        try:
            _save(datei, laeufe)
        except OSError as fehler:
            log.warning("Karten-Läufe nicht speicherbar (%s): %s", datei, fehler)
    return laeufe


def add_experience(account_name: str, league: str, area_id: str, zone: str, level: int,
                   seed: str, base_xp: float, seconds: float) -> None:
    """Einen XP-Abschnitt dem laufenden Durchgang gutschreiben. Kennt ihn
    noch niemand, entsteht er hier; Beginn und Dauer trägt ``refresh`` nach."""
    datei = path(account_name)
    laeufe = load(datei)
    if laeufe is None or seed in zone_catalog.FIXED_SEEDS:
        return
    lauf = next((r for r in reversed(laeufe) if r.key == (area_id, level, seed)), None)
    if lauf is None:
        lauf = MapRun(datetime.now().isoformat(timespec="seconds"), area_id, zone, level, seed,
                      league or UNKNOWN)
        laeufe.append(lauf)
    lauf.xp_base = round(lauf.xp_base + base_xp)
    lauf.xp_seconds = round(lauf.xp_seconds + seconds, 1)
    _save(datei, laeufe)
