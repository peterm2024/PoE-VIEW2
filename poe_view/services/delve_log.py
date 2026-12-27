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
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from poe_view import config
from poe_view.services.atomic_json import write_json
from poe_view.services.delve_bosses import boss_of
from poe_view.services.delve_depth import depth_range, monster_level
from poe_view.services.kills_log import parse_kills
from poe_view.services.duration_text import format_duration
from poe_view.services.league_log import EARLIER_SUFFIX, UNKNOWN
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
    # Die Liga, festgehalten beim ersten Sehen in ihrer Season (§refresh):
    # danach heißt sie nur noch "… (earlier)". Leer = noch nicht bekannt.
    league: str = ""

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
    # Wer: Die Mine teilen sich alle Charaktere einer Liga (poewiki.net,
    # Delve), XP und Tode nicht. Leer bei Einträgen vor dem 2026-12-20.
    character: str = ""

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
    # Zeitpunkt → Charakterlevel aus der Client.txt (``level_timeline``), 0
    # wo unbekannt; ``None``: nur aus den XP. Wird nicht gespeichert.
    level_at: Callable[[datetime], int] | None = field(default=None, compare=False)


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


class Node(NamedTuple):
    """Ein Knoten: die Strecke von einer Ablesung zur nächsten. ``kills`` und
    ``xp`` sind ``None``, wo es sie nicht oder noch nicht gibt."""

    start: datetime
    end: datetime
    spent: int
    kills: int | None = None
    xp: float | None = None
    name: str = ""
    depth: int | None = None
    level: int = 0              # Monsterlevel
    deaths: int = 0
    # Der Level des Charakters damals, aus den XP; 0, wo keine dabei waren.
    character_level: int = 0
    # Azurite, das der Knoten brachte: der Vorrat beim nächsten Klick minus
    # der beim eigenen. ``None`` ohne beide oder wenn er sank (aufgefüllt).
    azurite: int | None = None

    @property
    def depths(self) -> tuple[int, int] | None:
        """Die Tiefe als Spanne: genau, wenn sie gelesen wurde, sonst alle
        Tiefen mit dem Monsterlevel des Abschnitts."""
        return (self.depth, self.depth) if self.depth is not None else depth_range(self.level)

    @property
    def boss(self) -> str:
        return boss_of(self.name)

    @property
    def seconds(self) -> float:
        return (self.end - self.start).total_seconds()

    @property
    def xp_per_sulphite(self) -> float | None:
        return None if self.xp is None else self.xp / self.spent


# So lange nach einer Ablesung darf die Antwort auf das ``/kills`` desselben
# Klicks kommen, um als ihr Stand zu gelten.
_KILLS_LAG = 5.0


def nodes(data: DelveData) -> list[Node]:
    """Was jede Strecke zwischen zwei Ablesungen gekostet und gebracht hat.

    Peter, 2026-12-20: "Wir haben ja jetzt mit dem kills command auch den
    genauen Start des Delvens und beim rausporten auch das Ende." Der Klick
    auf den Ring beginnt einen Knoten, der nächste beendet ihn; ein Klick
    ohne Knoten unter der Maus ist nur ein Ende. Fehlt das letzte, endet der
    Knoten mit dem Ausflug. Zwei getippte Stände zählen genauso.

    Wurde zwischendurch aufgefüllt (der Stand steigt), gilt der Preis von der
    Karte; ohne ihn fällt die Strecke weg. Über Ausflüge hinweg wird nie
    gerechnet: Dazwischen liegen Maps, und eine Auffüllung, die kleiner ist
    als der Verbrauch, sähe man nicht."""
    strecken: list[tuple[Trip, Node]] = []
    azurite = {r.at: n for r in data.readings
               if (n := azurite_in(r.note)) is not None}
    for ausflug, marken in _marken(data):
        for a, b in zip(marken, [*marken[1:], None]):
            if b is not None:
                ende = b.at
                bekannt = a.sulphite is not None and b.sulphite is not None
                verbraucht = (a.sulphite - b.sulphite
                              if bekannt and b.sulphite <= a.sulphite else a.cost)
            else:
                ende, verbraucht = ausflug.ended, a.cost
            if not verbraucht or ende is None or ende <= a.at:
                continue        # nur angesehen, nicht losgegangen, oder noch unterwegs
            von, bis = _kills_bei(ausflug.kills, a.at), _kills_bei(ausflug.kills, ende)
            az_a, az_b = azurite.get(a.at), azurite.get(b.at) if b is not None else None
            strecken.append((ausflug, Node(
                a.at, ende, verbraucht, None if von is None or bis is None else bis - von,
                name=a.note if a.is_node else "", depth=(tiefe := a.depth if a.is_node else None),
                level=monster_level(tiefe) if tiefe is not None
                else _abschnitt_level(ausflug, a.at, ende),
                deaths=sum(a.at <= tod <= ende for tod in ausflug.deaths),
                azurite=az_b - az_a if az_a is not None and az_b is not None
                and az_b >= az_a else None)))
    xp = _xp_verteilen(data.xp, strecken)
    return [n._replace(xp=x, character_level=(data.level_at(n.start) if data.level_at else 0)
                       or _charakter(data.xp, n))
            for (_t, n), x in zip(strecken, xp)]


# So weit darf eine Veröffentlichung von einem Knoten entfernt sein, um noch
# seinen Charakterlevel zu verraten.
_LEVEL_NAH = timedelta(minutes=30)


def _charakter(xp: list[XpGain], n: Node) -> int:
    """Der Charakterlevel während eines Knotens: aus der Veröffentlichung, die
    ihn abdeckt, sonst aus der nächsten. Peter, 2026-12-20: Um 2:00 war er
    noch keine 87, der beste Bereich von damals ist ein anderer."""
    mit = [x for x in xp if x.character_level]
    deckt = [x for x in mit if x.at - timedelta(seconds=x.seconds) < n.end and x.at > n.start]
    if deckt:
        return min(deckt, key=lambda x: x.at).character_level
    nah = min(mit, key=lambda x: min(abs(x.at - n.start), abs(x.at - n.end)), default=None)
    if nah is None or min(abs(nah.at - n.start), abs(nah.at - n.end)) > _LEVEL_NAH:
        return 0
    return nah.character_level


def running_node(data: DelveData) -> Reading | None:
    """Der Knoten, in dem man gerade steckt: der letzte Klick des laufenden
    Ausflugs, wenn er einen Knoten zeigte. ``nodes`` kennt ihn erst, wenn
    er endet."""
    laufend = [(t, m) for t, m in _marken(data) if t.ended is None and m]
    if not laufend:
        return None
    letzter = laufend[-1][1][-1]
    return letzter if letzter.is_node else None


_AZURITE = re.compile(r"Azurite ([\d,]+)")


def azurite_in(note: str) -> int | None:
    """Der Azurite-Vorrat aus dem Text einer Ablesung ("Azurite 1,827 · …")."""
    treffer = _AZURITE.search(note)
    return int(treffer.group(1).replace(",", "")) if treffer else None


def _marken(data: DelveData) -> list[tuple[Trip, list[Reading]]]:
    """Je Ausflug die Ablesungen mit Stand oder Knoten; was aus demselben
    Bild stammt, zusammengelegt."""
    je_zeit: dict[datetime, Reading] = {}
    for r in data.readings:
        if r.sulphite is None and not r.is_node:
            continue
        alt = je_zeit.get(r.at)
        if alt is not None:
            knoten = r if r.is_node else alt
            r = knoten._replace(sulphite=r.sulphite if alt.sulphite is None else alt.sulphite)
        je_zeit[r.at] = r
    je_ausflug: dict[int, tuple[Trip, list[Reading]]] = {}
    for at in sorted(je_zeit):
        ausflug = trip_of(data.trips, at)
        if ausflug is not None:
            je_ausflug.setdefault(id(ausflug), (ausflug, []))[1].append(je_zeit[at])
    return list(je_ausflug.values())


def _abschnitt_level(ausflug: Trip, von: datetime, bis: datetime) -> int:
    """Der Monsterlevel, in dem ein Knoten überwiegend lag. Näherung: Der
    Level gilt für die Tiefe beim Laden, Nachbarknoten laden nicht neu."""
    def dauer(a: Area) -> float:
        return (min(bis, a.left or bis) - max(von, a.entered)).total_seconds()
    laengster = max(ausflug.delved, key=dauer, default=None)
    return laengster.level if laengster is not None and dauer(laengster) > 0 else 0


def _kills_bei(kills: list[tuple[datetime, int]], at: datetime) -> int | None:
    """Der Stand, den derselbe Klick abgefragt hat."""
    return next((zahl for zeit, zahl in kills
                 if -1 <= (zeit - at).total_seconds() <= _KILLS_LAG), None)


def _kills_uhr(kills: list[tuple[datetime, int]], at: datetime) -> float | None:
    """Der Kill-Stand zu einem beliebigen Zeitpunkt, zwischen zwei Ablesungen
    gleichmäßig verteilt; ``None`` außerhalb der Ablesungen."""
    genau = _kills_bei(kills, at)
    if genau is not None:
        return genau
    for (a, vor), (b, nach) in zip(kills, kills[1:]):
        if a <= at <= b:
            return vor + (nach - vor) * ((at - a) / (b - a) if b > a else 1.0)
    return None


def _xp_verteilen(xp: list[XpGain], strecken: list[tuple[Trip, Node]]) -> list[float | None]:
    """Die XP je Knoten.

    GGG veröffentlicht sie erst beim nächsten Laden, ein Zuwachs deckt also
    oft mehrere Knoten. Verteilt wird nach Kills: Nach Zeit bekam auch das
    Herumstehen seinen Anteil, ein Knoten mit mehr als der Hälfte der Kills
    nur ein Fünftel (2026-12-20: 1,5 statt 3,7 von 6,75 Mio.). Fehlt auch nur
    an einer Grenze der Kill-Stand, wird dieser Zuwachs nach Zeit verteilt —
    beides zu mischen zählte XP doppelt.

    ``None``, solange ein Knoten nicht abgedeckt ist: Seine XP sind noch
    nicht da, oder PoE-VIEW2 lief nicht. Null wäre eine falsche Auskunft."""
    summe = [0.0] * len(strecken)
    gedeckt = [0.0] * len(strecken)
    for x in xp:
        if x.seconds <= 0:
            continue
        von = x.at - timedelta(seconds=x.seconds)
        teile = [(i, t, max(n.start, von), min(n.end, x.at))
                 for i, (t, n) in enumerate(strecken) if max(n.start, von) < min(n.end, x.at)]
        gewichte = _nach_kills(teile, von, x.at) or [
            min(1.0, (bis - ab).total_seconds() / x.seconds) for _i, _t, ab, bis in teile]
        for (i, _t, ab, bis), gewicht in zip(teile, gewichte):
            summe[i] += x.gain * gewicht
            gedeckt[i] += (bis - ab).total_seconds()
    return [s if n.seconds - g <= max(15.0, n.seconds * 0.1) else None
            for s, g, (_t, n) in zip(summe, gedeckt, strecken)]


def _nach_kills(teile: list[tuple[int, Trip, datetime, datetime]], von: datetime,
                bis: datetime) -> list[float] | None:
    """Der Anteil jedes Teils an den Kills des Zuwachses, ``None`` ohne
    Kill-Stand an jeder Grenze."""
    if not teile or any(t is not teile[0][1] for _i, t, _a, _b in teile):
        return None
    kills = teile[0][1].kills
    grenzen = [(_kills_uhr(kills, a), _kills_uhr(kills, b)) for _i, _t, a, b in teile]
    if any(a is None or b is None for a, b in grenzen):
        return None
    anfang = _kills_uhr(kills, max(von, kills[0][0]))
    ende = _kills_uhr(kills, min(bis, kills[-1][0]))
    if anfang is None or ende is None or ende <= anfang:
        return None
    return [(b - a) / (ende - anfang) for a, b in grenzen]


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
        vorher = None
        for z, zahl in t.kills:
            seit = f"+{zahl - vorher:,} since the last one · " if vorher is not None else ""
            liste.append(Event(z, KILLS, note=f"{seit}{zahl:,} monsters in total"))
            vorher = zahl
        if t.ended:
            liste.append(Event(t.ended, LEFT, seconds=(t.ended - t.started).total_seconds()))
    for x in data.xp:
        if trip is None or _xp_trip(data.trips, x) is trip:
            liste.append(Event(x.at, XP, x.level, x.seconds, x.gain))
    strecken = {n.start: n for n in nodes(data)}
    karten = {r.at for r in data.readings if r.is_node}
    for r in data.readings:
        if trip is None or trip_of(data.trips, r.at) is trip:
            boss = boss_of(r.note) if r.is_node else ""
            teile = [r.note, f"boss: {boss}" if boss else "",
                     f"costs {r.cost:,} Sulphite" if r.is_node else ""]
            # Das Ergebnis steht am Anfang des Knotens, an der Zeile von der
            # Karte, wenn es sie gibt.
            if r.at in strecken and (r.is_node or r.at not in karten):
                teile += _ergebnis(strecken[r.at], r.cost)
            liste.append(Event(r.at, NODE if r.is_node else READING, r.level,
                               sulphite=r.sulphite, depth=r.depth,
                               note=" · ".join(t for t in teile if t)))
    return sorted(liste, key=lambda e: (e.at, _ORDER.index(e.kind)))


def _ergebnis(n: Node, cost: int | None) -> list[str]:
    return ["" if n.spent == cost else f"{n.spent:,} Sulphite spent",
            f"took {format_duration(n.seconds)}",
            "" if n.kills is None else f"{n.kills:,} kills",
            "" if n.xp is None else f"≈ {n.xp:,.0f} XP"]


def _xp_trip(data_trips: list[Trip], x: XpGain) -> Trip | None:
    """Der Ausflug eines Zuwachses: der jüngste, der davor begann. Die XP
    des letzten Abschnitts erscheint erst nach dem Verlassen."""
    davor = [t for t in data_trips if t.started <= x.at]
    return davor[-1] if davor else None


def only_trip(data: DelveData, trip: Trip) -> DelveData:
    """Dieselben Daten, auf einen Ausflug beschränkt."""
    return only_trips(data, [trip])


def only_trips(data: DelveData, trips: list[Trip]) -> DelveData:
    """Dieselben Daten, auf diese Ausflüge beschränkt."""
    def drin(t: Trip | None) -> bool:
        return any(t is x for x in trips)
    return DelveData(trips=list(trips),
                     xp=[x for x in data.xp if drin(_xp_trip(data.trips, x))],
                     readings=[r for r in data.readings if drin(trip_of(data.trips, r.at))],
                     level_at=data.level_at)


def level_timeline(level_ups: list[tuple[datetime, str, int]],
                   character_at: Callable[[datetime], str]) -> Callable[[datetime], int]:
    """Zeitpunkt → Level des Charakters, der da spielte: sein letzter
    Aufstieg davor laut Client.txt ("… is now level 88"). Genau auch für
    Knoten ohne XP und Ausflüge ohne laufendes PoE-VIEW2 (Peter,
    2026-12-20: "nimm das Level aus der Client.txt"). 0 vor dem ersten
    Aufstieg im Log oder ohne Charakter."""
    je_name: dict[str, list[tuple[datetime, int]]] = {}
    for at, name, level in sorted(level_ups):
        je_name.setdefault(name, []).append((at, level))

    def level(moment: datetime) -> int:
        aufstiege = je_name.get(character_at(moment), [])
        i = bisect_right(aufstiege, (moment, 10**6)) - 1
        return aufstiege[i][1] if i >= 0 else 0
    return level


def of_league(data: DelveData, league: str, league_at: Callable[[datetime], str]) -> DelveData:
    """Nur die Ausflüge dieser Liga: Jede Liga hat ihre eigene Mine
    (poewiki.net, Delve). Peter, 2026-12-20: "Ich bin mir nicht sicher, ob
    die Mine Characterübergreifend in der aktuellen Liga ist" — sie ist es,
    aber nicht über Ligen hinweg, und "All 59 trips" mischte seit April alle.
    Ein laufender Ausflug gehört immer dazu; leer ``league`` heißt: alle."""
    if not league:
        return data
    return only_trips(data, [t for t in data.trips
                             if t.ended is None or league_of_trip(t, league_at) == league])


def league_of_trip(trip: Trip, league_at: Callable[[datetime], str]) -> str:
    """Die festgehaltene Liga, sonst die aus ``league_at``."""
    return trip.league or league_at(trip.started)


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
            kills=[(lesen(z), int(n)) for z, n in e.get("kills") or []],
            league=str(e.get("league") or ""))),
        xp=alle("xp", lambda e: XpGain(lesen(e[0]), float(e[1]), float(e[2]), int(e[3]),
                                       int(e[4]), str(e[5]) if len(e) > 5 else "")),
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
                   "kills": [[_zeit(z), n] for z, n in t.kills],
                   **({"league": t.league} if t.league else {})}
                  for t in data.trips if t.ended],
        "xp": [[_zeit(x.at), round(x.gain), round(x.seconds, 1), x.level, x.character_level,
                x.character] for x in data.xp],
        "readings": [[_zeit(r.at), r.sulphite, r.depth, r.level, r.cost, r.note]
                     for r in data.readings]})


def refresh(log_path: Path | None, account_name: str,
            league_at: Callable[[datetime], str] | None = None) -> DelveData:
    """Gespeichertes und die Client.txt zusammen. Beendete Ausflüge werden
    aufgehoben, damit eine geleerte Client.txt sie nicht mitnimmt; was der
    Log jetzt hat, gewinnt — bis auf die festgehaltene Liga.

    Mit ``league_at`` bekommt jeder beendete Ausflug ohne Liga die, die
    jetzt bekannt ist (Peter, 2026-12-25: "Bitte auch die Delve-Daten
    aufheben"): Nach dem Ende der Season hieße sie nur noch "… (earlier)",
    und die Mini-Karte, gespeichert unter dem echten Namen, wäre nicht mehr
    zu finden. Unbekannte und "(earlier)"-Namen werden nicht festgehalten."""
    pfad = data_path(account_name)
    data = load(pfad)
    bekannt = {t.started: t for t in data.trips}
    frisch = trips(log_path) if log_path is not None else []
    neu = any(t.ended and (t.started not in bekannt or bekannt[t.started].ended != t.ended)
              for t in frisch)
    for t in frisch:
        alt = bekannt.get(t.started)
        if alt is not None and alt.league and not t.league:
            t.league = alt.league
        bekannt[t.started] = t
    data.trips = [bekannt[k] for k in sorted(bekannt)]
    if league_at is not None:
        for t in data.trips:
            if t.ended and not t.league:
                liga = league_at(t.started)
                if liga and liga != UNKNOWN and not liga.endswith(EARLIER_SUFFIX):
                    t.league, neu = liga, True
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
