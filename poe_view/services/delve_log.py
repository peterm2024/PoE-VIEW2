"""Delve beobachten: Ausflüge, XP und abgelesene Sulphite-Stände.

Peter, 2026-12-20: "Kannst du dir nochmal den Delve-Bereich anschauen …
Momentan fühlt sich das irgendwie leer an." Und dann: "Wir könnten
erstmal ein Fenster mit den Rohdaten bauen und Delve beobachten. … Meine
Idee geht eher Richtung Sulphite-Verbrauch und Delve-Geschwindigkeit mit
Graph, für die XP/Sulphite oder so."

**Drei Quellen, und jede kann nur ihren Teil:**

- **Client.txt** — Betreten, Verlassen, Monsterlevel, Tode, Verkäufe,
  ``/kills``. Auch rückwirkend.
- **Die API** — der XP-Zuwachs je Abschnitt. Nur, solange PoE-VIEW2
  läuft (``MainWindow._note_delve_xp``).
- **Der Spieler** — Sulphite und Tiefe, getippt oder auf Knopfdruck vom
  Bild gelesen (§delve_ocr). Beides steht weder in der
  Client.txt noch in der API (nachgesehen 2026-12-20: 715 Treffer für
  Azurite/Sulphite, alle davon Zonenname, Atlas-Knoten oder Nikos
  Sprüche). Eine Ablesung ist ein Zeitpunkt mit einer Zahl; wie bei
  ``/kills`` entsteht die Aussage erst aus zweien.

**Ein Ausflug** ist die Zeit vom Betreten der Mine bis zur ersten anderen
Zone. Händlergänge im Delve sind unsichtbar (poe-verhalten.md, "blind
spot") und gehören dazu. Wird das Spiel in der Mine beendet, endet der
Ausflug mit der letzten Logzeile davor — sonst dauerte er bis zum nächsten
Start. Dasselbe gilt nach mehr als einer Stunde AFK: In Peters Log stand
er einmal über Nacht in der Mine, der "Ausflug" war 1449 Minuten lang.

**Ein Abschnitt** ist ein Ladevorgang, kein Knoten: Benachbarte Knoten
laden nicht neu. Der Monsterlevel ist nicht die Tiefe.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from poe_view import config
from poe_view.services.atomic_json import write_json
from poe_view.services.kills_log import parse_kills
from poe_view.services.zone_watcher import (_AREA_LINE, _DEATH_LINE, _LOGIN_MARK, _ZONE_LINE,
                                            _line_time, is_rest_area)

log = logging.getLogger(__name__)

AREA_ID = "delve_main"
_VENDOR_LINE = re.compile(r": (Trade accepted|\d+ Items? identified)\.?\s*$")
_CLIENT_START = "LOG FILE OPENING"
_AFK_ON, _AFK_OFF = "AFK mode is now ON", "AFK mode is now OFF"
_AFK_LIMIT = timedelta(hours=1)
# Wie weit neben einem Ausflug eine Ablesung noch zu ihm zählt: Wer vor dem
# Einsteigen oder kurz nach dem Verlassen tippt, meint diesen Ausflug.
_READING_SLACK = timedelta(minutes=5)


def is_delve(area_id: str) -> bool:
    return (area_id or "").strip().lower() == AREA_ID


class Area(NamedTuple):
    """Ein geladener Abschnitt; ``left`` ist ``None``, solange man drin ist."""

    entered: datetime
    left: datetime | None
    level: int

    @property
    def base(self) -> bool:
        """Die Basis (Niko, Karte, Wegpunkt) — kein Delve."""
        return is_rest_area(AREA_ID, self.level)

    @property
    def seconds(self) -> float | None:
        return (self.left - self.entered).total_seconds() if self.left else None


@dataclass
class Trip:
    """Ein Ausflug in die Mine (siehe Modulkopf)."""

    started: datetime
    ended: datetime | None = None
    areas: list[Area] = field(default_factory=list)
    deaths: list[datetime] = field(default_factory=list)
    vendor: list[tuple[datetime, str]] = field(default_factory=list)
    kills: list[tuple[datetime, int]] = field(default_factory=list)

    @property
    def delved(self) -> list[Area]:
        """Die Abschnitte ohne die Basis."""
        return [a for a in self.areas if not a.base]


class XpGain(NamedTuple):
    """Ein veröffentlichter XP-Zuwachs, der nur Delve abdeckt. ``seconds``
    reicht von ``at`` zurück; ``gain`` ist negativ nach einem Tod."""

    at: datetime
    gain: float
    seconds: float
    level: int = 0              # Monsterlevel
    character_level: int = 0

    @property
    def per_hour(self) -> float:
        return self.gain * 3600 / self.seconds if self.seconds > 0 else 0.0


class Reading(NamedTuple):
    """Ein abgelesener Stand — getippt oder vom Bild (§delve_ocr),
    mindestens eine der Zahlen.

    Mit ``cost`` ist es ein Knoten auf der Karte: ``depth`` und ``level``
    sind dann SEINE, nicht der Standort, und ``note`` sein Name."""

    at: datetime
    sulphite: int | None = None
    depth: int | None = None
    level: int = 0
    cost: int | None = None
    note: str = ""

    @property
    def is_node(self) -> bool:
        return self.cost is not None


@dataclass
class DelveData:
    trips: list[Trip] = field(default_factory=list)
    xp: list[XpGain] = field(default_factory=list)
    readings: list[Reading] = field(default_factory=list)


# --- Client.txt ---------------------------------------------------------- #

def trips_from_lines(lines) -> list[Trip]:
    """Die Ausflüge aus Client.txt-Zeilen, nur die mit mindestens einem
    Abschnitt außerhalb der Basis."""
    trips: list[Trip] = []
    trip: Trip | None = None
    area, level = "", 0
    zuletzt: datetime | None = None   # die jüngste Logzeile mit Zeit
    afk: datetime | None = None

    def schliessen(wann: datetime | None) -> None:
        nonlocal trip, afk
        afk = None
        if trip is None:
            return
        wann = wann or trip.areas[-1].entered
        trip.areas[-1] = trip.areas[-1]._replace(left=wann)
        trip.ended = wann
        trips.append(trip)
        trip = None

    def zurueck_von_afk(wann: datetime | None) -> None:
        nonlocal afk
        if afk is not None and wann is not None and wann - afk > _AFK_LIMIT:
            schliessen(afk)
        afk = None

    for line in lines:
        if "Generating level " in line:
            treffer = _AREA_LINE.search(line)
            if treffer:
                level, area = int(treffer.group(1)), treffer.group(2)
        elif _CLIENT_START in line or (_LOGIN_MARK in line and "connecting to" in line):
            schliessen(zuletzt)
        elif " You have entered " in line:
            zeit = _line_time(line)
            if zeit is None or not _ZONE_LINE.search(line):
                continue
            zurueck_von_afk(zeit)
            if is_delve(area):
                if trip is None:
                    trip = Trip(started=zeit)
                else:
                    trip.areas[-1] = trip.areas[-1]._replace(left=zeit)
                trip.areas.append(Area(zeit, None, level))
            else:
                schliessen(zeit)
            area, level = "", 0
        elif trip is not None and _AFK_ON in line:
            afk = afk or _line_time(line)
        elif _AFK_OFF in line:
            zurueck_von_afk(_line_time(line))
        elif trip is not None:
            _ereignis_merken(trip, line)
        if trip is not None:
            zuletzt = _line_time(line) or zuletzt
    if trip is not None:
        trips.append(trip)            # läuft noch
    return [t for t in trips if t.delved]


def _ereignis_merken(trip: Trip, line: str) -> None:
    """Tod, Händler oder ``/kills`` — billige Teilstrings vor jeder Regex."""
    if " has been slain." in line:
        if _DEATH_LINE.search(line) and (zeit := _line_time(line)):
            trip.deaths.append(zeit)
    elif "Trade accepted" in line or "identified" in line:
        treffer = _VENDOR_LINE.search(line)
        if treffer and (zeit := _line_time(line)):
            trip.vendor.append((zeit, treffer.group(1)))
    elif "You have killed" in line:
        zahl = parse_kills(line)
        if zahl is not None and (zeit := _line_time(line)):
            trip.kills.append((zeit, zahl))


def trips(log_path: Path) -> list[Trip]:
    try:
        roh = log_path.read_bytes()
    except OSError:
        log.warning("Delve: Client.txt nicht lesbar: %s", log_path)
        return []
    return trips_from_lines(roh.decode("utf-8", errors="replace").splitlines())


# --- Auswertung ---------------------------------------------------------- #

def trip_of(data_trips: list[Trip], at: datetime, slack: timedelta = _READING_SLACK) -> Trip | None:
    """Der Ausflug, zu dem ein Zeitpunkt gehört. Passen zwei (kurz nach dem
    einen, kurz vor dem nächsten), gewinnt der, in dem er wirklich liegt,
    sonst der spätere."""
    passend = [t for t in data_trips
               if t.started - slack <= at and (t.ended is None or at <= t.ended + slack)]
    if not passend:
        return None
    drin = [t for t in passend if t.started <= at and (t.ended is None or at <= t.ended)]
    return (drin or passend)[-1]


def xp_between(xp: list[XpGain], start: datetime, end: datetime) -> float:
    """Die Erfahrung zwischen zwei Zeitpunkten. Ein Zuwachs, der über die
    Grenze reicht, zählt anteilig: GGG veröffentlicht erst beim nächsten
    Laden, wer vor dem Verlassen abliest, verlöre sonst den letzten
    Abschnitt."""
    summe = 0.0
    for x in xp:
        von = x.at - timedelta(seconds=x.seconds)
        gemeinsam = (min(end, x.at) - max(start, von)).total_seconds()
        if gemeinsam > 0 and x.seconds > 0:
            summe += x.gain * min(1.0, gemeinsam / x.seconds)
    return summe


class SulphiteSpan(NamedTuple):
    """Zwischen zwei Ablesungen verbrauchtes Sulphite und die XP dazu."""

    start: datetime
    end: datetime
    spent: int
    xp: float

    @property
    def xp_per_sulphite(self) -> float:
        return self.xp / self.spent


def sulphite_spans(data: DelveData) -> list[SulphiteSpan]:
    """Aufeinanderfolgende Ablesungen DESSELBEN Ausflugs. Steigt der Stand,
    wurde dazwischen aufgefüllt — der Verbrauch ist dann unbekannt, das Paar
    fällt weg. Über Ausflüge hinweg gar nicht: Dazwischen liegen Maps, und
    eine Auffüllung, die kleiner ist als der Verbrauch, sähe man nicht."""
    stand = [r for r in sorted(data.readings, key=lambda r: r.at) if r.sulphite is not None]
    spannen = []
    for a, b in zip(stand, stand[1:]):
        ausflug = trip_of(data.trips, a.at)
        if ausflug is None or ausflug is not trip_of(data.trips, b.at):
            continue
        if b.sulphite < a.sulphite:
            spannen.append(SulphiteSpan(a.at, b.at, a.sulphite - b.sulphite,
                                        xp_between(data.xp, a.at, b.at)))
    return spannen


def depth_speeds(data: DelveData) -> list[tuple[datetime, float]]:
    """(Zeitpunkt, Tiefe pro Stunde) zwischen zwei Tiefen-Ablesungen eines
    Ausflugs."""
    tiefen = [r for r in sorted(data.readings, key=lambda r: r.at)
              if r.depth and not r.is_node]      # 0 ist die Basis, kein Startpunkt
    werte = []
    for a, b in zip(tiefen, tiefen[1:]):
        ausflug = trip_of(data.trips, a.at)
        sekunden = (b.at - a.at).total_seconds()
        if ausflug is not None and ausflug is trip_of(data.trips, b.at) and sekunden > 0:
            werte.append((b.at, (b.depth - a.depth) * 3600 / sekunden))
    return werte


class Event(NamedTuple):
    """Eine Zeile der Rohdaten-Tabelle."""

    at: datetime
    kind: str
    level: int = 0
    seconds: float | None = None
    xp: float | None = None
    sulphite: int | None = None
    depth: int | None = None
    note: str = ""


# Die Ereignisarten, wie sie in der Tabelle stehen.
ENTERED, LOADED, LEFT = "Entered the mine", "Area loaded", "Left the mine"
XP, DEATH, VENDOR, KILLS, READING = "XP", "Death", "Vendor", "/kills", "Reading"
NODE = "Node on the chart"
# Bei gleicher Sekunde: erst das Laden, dann was darauf folgt.
_ORDER = (ENTERED, LOADED, READING, NODE, KILLS, VENDOR, DEATH, XP, LEFT)


def events(data: DelveData, trip: Trip | None = None) -> list[Event]:
    """Alle Ereignisse aufsteigend, auf Wunsch nur die eines Ausflugs."""
    liste: list[Event] = []
    for t in data.trips if trip is None else [trip]:
        for a in t.areas:
            liste.append(Event(a.entered, ENTERED if a.base else LOADED, a.level, a.seconds,
                               note="Base camp" if a.base else ""))
        liste += [Event(z, DEATH) for z in t.deaths]
        liste += [Event(z, VENDOR, note=was) for z, was in t.vendor]
        liste += [Event(z, KILLS, note=f"{zahl:,} monsters in total") for z, zahl in t.kills]
        if t.ended:
            liste.append(Event(t.ended, LEFT, seconds=(t.ended - t.started).total_seconds()))
    for x in data.xp:
        if trip is None or _xp_trip(data.trips, x) is trip:
            liste.append(Event(x.at, XP, x.level, x.seconds, x.gain))
    for r in data.readings:
        if trip is None or trip_of(data.trips, r.at) is trip:
            kosten = f"costs {r.cost:,} Sulphite" if r.is_node else ""
            liste.append(Event(r.at, NODE if r.is_node else READING, r.level,
                               sulphite=r.sulphite, depth=r.depth,
                               note=" · ".join(t for t in (r.note, kosten) if t)))
    return sorted(liste, key=lambda e: (e.at, _ORDER.index(e.kind)))


def _xp_trip(data_trips: list[Trip], x: XpGain) -> Trip | None:
    """Der Ausflug eines Zuwachses: der jüngste, der davor begann. Die XP
    des letzten Abschnitts erscheint erst nach dem Verlassen."""
    davor = [t for t in data_trips if t.started <= x.at]
    return davor[-1] if davor else None


def only_trip(data: DelveData, trip: Trip) -> DelveData:
    """Dieselben Daten, auf einen Ausflug beschränkt."""
    return DelveData(trips=[trip],
                     xp=[x for x in data.xp if _xp_trip(data.trips, x) is trip],
                     readings=[r for r in data.readings if trip_of(data.trips, r.at) is trip])


# --- Ablage -------------------------------------------------------------- #

def data_path(account_name: str) -> Path:
    """Funktion statt Konstante (CLAUDE.md, "Tests")."""
    sicher = re.sub(r"[^A-Za-z0-9#_-]", "_", account_name or "unknown")
    return config.APP_DATA_DIR / f"delve-{sicher}.json"


def _zeit(wert: datetime) -> str:
    return wert.isoformat(timespec="seconds")


def load(path: Path) -> DelveData:
    try:
        roh = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DelveData()
    if not isinstance(roh, dict):
        return DelveData()
    lesen = datetime.fromisoformat

    def alle(name: str, bauen) -> list:
        """Ein kaputter Eintrag kostet nur sich selbst."""
        gut = []
        for eintrag in roh.get(name) or []:
            try:
                gut.append(bauen(eintrag))
            except (KeyError, TypeError, ValueError, IndexError):
                continue
        return gut

    return DelveData(
        trips=alle("trips", lambda e: Trip(
            started=lesen(e["started"]), ended=lesen(e["ended"]),
            areas=[Area(lesen(a), lesen(b), int(lv)) for a, b, lv in e["areas"]],
            deaths=[lesen(z) for z in e.get("deaths") or []],
            vendor=[(lesen(z), str(was)) for z, was in e.get("vendor") or []],
            kills=[(lesen(z), int(n)) for z, n in e.get("kills") or []])),
        xp=alle("xp", lambda e: XpGain(lesen(e[0]), float(e[1]), float(e[2]), int(e[3]),
                                       int(e[4]))),
        # Die ersten drei Felder sind Pflicht, der Rest kam mit dem Lesen vom
        # Bild dazu.
        readings=alle("readings", lambda e: Reading(
            lesen(e[0]), _zahl(e[1]), _zahl(e[2]), int(e[3]) if len(e) > 3 else 0,
            _zahl(e[4]) if len(e) > 4 else None, str(e[5]) if len(e) > 5 else "")))


def _zahl(wert) -> int | None:
    return None if wert is None else int(wert)


def save(path: Path, data: DelveData) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, {
        "version": 1,
        "trips": [{"started": _zeit(t.started), "ended": _zeit(t.ended),
                   "areas": [[_zeit(a.entered), _zeit(a.left), a.level] for a in t.areas],
                   "deaths": [_zeit(z) for z in t.deaths],
                   "vendor": [[_zeit(z), was] for z, was in t.vendor],
                   "kills": [[_zeit(z), n] for z, n in t.kills]}
                  for t in data.trips if t.ended],
        "xp": [[_zeit(x.at), round(x.gain), round(x.seconds, 1), x.level, x.character_level]
               for x in data.xp],
        "readings": [[_zeit(r.at), r.sulphite, r.depth, r.level, r.cost, r.note]
                     for r in data.readings]})


def refresh(log_path: Path | None, account_name: str) -> DelveData:
    """Gespeichertes und die Client.txt zusammen. Beendete Ausflüge werden
    aufgehoben, damit eine geleerte Client.txt sie nicht mitnimmt; was der
    Log jetzt hat, gewinnt."""
    pfad = data_path(account_name)
    data = load(pfad)
    bekannt = {t.started: t for t in data.trips}
    frisch = trips(log_path) if log_path is not None else []
    neu = any(t.ended and (t.started not in bekannt or bekannt[t.started].ended != t.ended)
              for t in frisch)
    bekannt.update({t.started: t for t in frisch})
    data.trips = [bekannt[k] for k in sorted(bekannt)]
    if neu:
        _speichern(pfad, data)
    return data


def _speichern(pfad: Path, data: DelveData) -> None:
    try:
        save(pfad, data)
    except OSError as fehler:
        log.warning("Delve-Daten nicht speicherbar (%s): %s", pfad, fehler)


def add_xp(account_name: str, gain: XpGain) -> None:
    pfad = data_path(account_name)
    data = load(pfad)
    data.xp.append(gain)
    _speichern(pfad, data)


def add_reading(account_name: str, reading: Reading) -> None:
    pfad = data_path(account_name)
    data = load(pfad)
    data.readings.append(reading)
    _speichern(pfad, data)


def remove_reading(account_name: str, at: datetime, node: bool = False) -> None:
    """Eine falsche Ablesung zurücknehmen. Ein Bild kann zwei liefern (Stand
    und Knoten, §delve_window), deshalb ``node`` neben der Sekunde."""
    pfad = data_path(account_name)
    data = load(pfad)
    data.readings = [r for r in data.readings if (_zeit(r.at), r.is_node) != (_zeit(at), node)]
    _speichern(pfad, data)
