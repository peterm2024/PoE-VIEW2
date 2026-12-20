"""Die Wege der Subterranean Chart aus dem Bild des Ring-Klicks, und die
Karte, die sich daraus von Bild zu Bild zusammensetzt (§delve_window, die
Leiste am rechten Rand).

Peter, 2026-12-20: "Die seitliche Lage der Knoten bekommen wir doch aus der
Minenkarte". Gemessen an elf seiner Bilder (2560×1440):

- Die Karte ist ein Raster. Auf dem Schacht liegen die Knoten immer exakt
  gleich weit auseinander (130 Pixel, herausgezoomt 65), und eine Reihe ist
  genau EINE Tiefe. Die Knoten daneben weichen ein wenig ab.
- Gegangene Wege sind gelbe Linien in einer Farbe, die sonst auf der Karte
  kaum vorkommt (``_GELB``): Truhen, Lava und Tooltip fallen von selbst weg.

Deshalb wird kein Verlauf "erkannt", sondern das Gelb in ein Raster mit
``STEP`` Punkten je Tiefe übertragen, von der Schachtmitte aus gezählt. Zwei
Bilder passen dann auf einen Punkt genau übereinander, egal wie weit die
Karte gezogen oder gezoomt war, und Zusammensetzen heißt nur: vereinigen.

Wie tief ein Bild liegt, sagt der Tooltip des Knotens unter der Maus. Fehlt
er (Klick am Ende eines Ausflugs), entscheiden die Seitenwege, die schon
bekannt sind. Ist beides nicht eindeutig, wird das Bild verworfen: Eine
Lücke füllt der nächste Klick, ein falsch angesetztes Stück bliebe."""

from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from typing import NamedTuple

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage

from poe_view import config
from poe_view.services.atomic_json import write_json

log = logging.getLogger(__name__)

STEP = 10                       # Rasterpunkte je Tiefe
Cell = tuple[int, int]          # (quer ab Schachtmitte, abwärts)

# Alles Weitere bei 1440 Pixeln Fensterhöhe (§delve_ocr).
_HOEHE = 1440
# Die Karte, quer von der Fenstermitte aus. Das Fenster hängt in der Mitte.
_KARTE = (-685, 92, 1370, 1073)
_GELB = (225, 200, 110)         # Rot und Grün mindestens, Blau darunter
_RING = (190, 130, 105)         # der Ring ist dunkler und geht ins Orange
_ABSTAND = 130                  # zwei Schachtknoten, nicht gezoomt
_RING_A, _RING_B = 21.0, 10.5   # Halbachsen des Rings um einen Knoten
_LUECKE = 52 / _ABSTAND         # so lange fehlt die Linie an einem Knoten
_LINIE_BIS_KNOTEN = 33          # vom Ende der Linie darüber bis zur Ringmitte
# So viele helle Pixel hat die goldene Spirale eines besuchten Knotens
# mindestens. Gemessen 76 bis 120, der eigene Standort 70, alles andere bis 41.
_BESUCHT = 55
# Vom Wort "Depth" im Tooltip zu seiner Mitte, und von seiner letzten Zeile
# zum Ring des Knotens darunter: ein fester Teil und einer, der mitzoomt.
_TOOLTIP_MITTE = 199
_BIS_RING, _BIS_RING_Z = 30, 51
# Was auf der Karte liegt, quer ab Fenstermitte: Info-Knopf, "Visit: …" mit
# der Kerze, Vorrat, Sulphite-Säule, Biom und Überschrift. Das Gelb darauf
# ist kein Weg, und ein Weg darunter fehlt zu Recht.
_BEDIENUNG = ((-690, 85, -620, 150), (-690, 150, -365, 240), (510, 105, 690, 255),
              (500, 255, 690, 600), (-690, 1110, -440, 1170), (-215, 85, 215, 120))


class Section(NamedTuple):
    """Was ein Bild von der Karte zeigt. Zeilen zählen ab ``shaft``-Knoten 0
    des Bildes, erst ``anchor`` macht daraus Tiefen."""

    cells: frozenset[Cell]
    nodes: frozenset[Cell]
    window: tuple[int, int, int, int]       # links, oben, rechts, unten (Raster)
    target: Cell | None = None              # der Knoten unter der Maus …
    depth: int | None = None                # … und seine Tiefe laut Tooltip
    # Verdeckt: vom Tooltip und von der Bedienung (wie ``window``).
    hidden: tuple[tuple[int, int, int, int], ...] = ()


@dataclass
class MineMap:
    cells: set[Cell] = field(default_factory=set)
    nodes: set[Cell] = field(default_factory=set)
    here: Cell | None = None

    @property
    def empty(self) -> bool:
        return not self.cells


# --- Vom Bild zum Raster -------------------------------------------------- #

def _maske(bild: QImage, farbe: tuple[int, int, int] = _GELB) -> tuple[bytes, int, int]:
    """Ein Byte je Pixel, 1 für Gelb. Über drei große Zahlen statt über eine
    Schleife: 12 ms statt gut einer Sekunde."""
    bild = bild.convertToFormat(QImage.Format.Format_RGB32)     # im Speicher BGRX
    roh = bytes(bild.constBits())
    rot, gruen, blau = farbe
    b = roh[0::4].translate(bytes(i < blau for i in range(256)))
    g = roh[1::4].translate(bytes(i >= gruen for i in range(256)))
    r = roh[2::4].translate(bytes(i >= rot for i in range(256)))
    alle = (int.from_bytes(b, "big") & int.from_bytes(g, "big") & int.from_bytes(r, "big"))
    return alle.to_bytes(len(b), "big"), bild.width(), bild.height()


def _gruppen(zeilen: list[int], luecke: int) -> list[tuple[int, int]]:
    """Aufeinanderfolgende Zeilen als (erste, letzte)."""
    gruppen: list[tuple[int, int]] = []
    for y in zeilen:
        if gruppen and y - gruppen[-1][1] <= luecke:
            gruppen[-1] = (gruppen[-1][0], y)
        else:
            gruppen.append((y, y))
    return gruppen


def _lattice(enden: list[tuple[int, int | None]], mindest: float,
             hoechst: float) -> tuple[int, float, float] | None:
    """(Treffer, Abstand, Anfang) des Rasters, auf dem die meisten Linienenden
    liegen; jedes mit der Länge der Lücke danach. Sie gehört zum Abstand wie
    der Knoten zum Raster und hält damit fremde Enden heraus. Bei Gleichstand
    der größte Abstand: Auf jedem Teiler davon lägen dieselben Punkte auch."""
    bestes = None
    for i, (a, _) in enumerate(enden):
        for b, _ in enden[i + 1:]:
            for teile in range(1, 9):
                p = (b - a) / teile
                if not mindest <= p <= hoechst:
                    continue
                drauf = [y for y, luecke in enden
                         if abs((y - a) - round((y - a) / p) * p) <= 2.0
                         and (luecke is None or abs(luecke / p - _LUECKE) < 0.08)]
                wert = (len(drauf), p, float(a))
                if bestes is None or wert[:2] > bestes[:2]:
                    bestes = wert
    return bestes


def _shaft(m: bytes, w: int, h: int, f: float) -> tuple[float, float, float] | None:
    """(x, Höhe eines Knotens, Abstand) des Hauptschachts: die senkrechte
    Linie, die in genau gleichen Abständen von Knoten unterbrochen ist."""
    spalten = [sum(m[x::w]) for x in range(w)]
    beste = None
    for links, rechts in _gruppen([x for x in range(w) if spalten[x] >= 60 * f], 2):
        x = max(range(links, rechts + 1), key=lambda i: spalten[i])
        # Wo die Linie nach unten aufhört, beginnt ein Knoten (oder der
        # Tooltip, der fällt dann aus dem Raster).
        stuecke = [s for s in _gruppen([y for y in range(h) if m[y * w + x]], 3)
                   if s[1] - s[0] >= 12 * f]
        enden = [(b, None if nach is None else nach[0] - b)
                 for (_a, b), nach in zip(stuecke, [*stuecke[1:], None])]
        gitter = _lattice(enden, 40 * f, 220 * f)
        if gitter is not None and gitter[0] >= 3 and (beste is None or gitter[0] > beste[0]):
            z = gitter[1] / _ABSTAND
            beste = (gitter[0], (links + rechts) / 2, gitter[2] + _LINIE_BIS_KNOTEN * z, gitter[1])
    return beste and beste[1:]


def _knoten(ringe: bytes, w: int, h: int, z: float) -> list[tuple[float, float, bool]]:
    """(x, y, besucht) jedes hellen Rings; ``z`` ist die Vergrößerung. Geprüft
    wird der untere Bogen, oben steht das Zeichen des Knotens davor."""
    zahl = int.from_bytes(ringe, "big")
    dick = zahl | zahl << 8 | zahl >> 8 | zahl << 8 * w | zahl >> 8 * w
    d = (dick & ((1 << 8 * len(ringe)) - 1)).to_bytes(len(ringe), "big")
    a, b = _RING_A * z, _RING_B * z
    bogen = [(round(a * math.cos(t)), round(b * math.sin(t)))
             for t in (math.radians(g) for g in range(0, 181, 15))]
    treffer: list[tuple[float, float, int]] = []
    stelle = ringe.find(1)
    rand = round(a) + 2
    while stelle >= 0:
        y, x = divmod(stelle, w)
        my = y - round(b)
        if rand <= x < w - rand and my > 0 and y + 2 < h:
            n = sum(d[(my + dy) * w + x + dx] for dx, dy in bogen)
            if n >= len(bogen) - 2:
                treffer.append((x, my, n))
        stelle = ringe.find(1, stelle + 1)
    knoten: list[tuple[float, float, bool]] = []
    treffer.sort(key=lambda t: -t[2])
    belegt: list[tuple[float, float]] = []
    for x, y, _n in treffer:
        if any(abs(x - bx) < a and abs(y - by) < a for bx, by in belegt):
            continue
        nah = [t for t in treffer if abs(t[0] - x) < a / 2 and abs(t[1] - y) < b and t[2] == _n]
        mx, my = median(t[0] for t in nah), median(t[1] for t in nah)
        belegt.append((mx, my))
        oben, unten = max(0, round(my - 28 * z)), max(0, round(my - 12 * z))
        zeichen = sum(sum(ringe[r * w + round(mx - 10 * z):r * w + round(mx + 10 * z)])
                      for r in range(oben, unten))
        knoten.append((mx, my, zeichen >= _BESUCHT * z * z))
    return knoten


def _ohne_krumen(cells: set[Cell]) -> frozenset[Cell]:
    """Ohne einzelne Punkte fernab jeder Linie: das Gold-Symbol neben der
    Sulphite-Zahl und der Info-Knopf haben stellenweise dasselbe Gelb."""
    offen, bleibt = set(cells), set()
    while offen:
        haufen = rand = {offen.pop()}
        while rand:
            rand = {(x + dx, y + dy) for x, y in rand
                    for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2)} & offen
            offen -= rand
            haufen = haufen | rand
        if len(haufen) >= 6:
            bleibt |= haufen
    return frozenset(bleibt)


def _ohne(m: bytes, w: int, kaesten) -> bytes:
    """Die Maske, leer in diesen Kästen (Pixel des Ausschnitts)."""
    leer = bytearray(m)
    for links, oben, rechts, unten in kaesten:
        a, b = max(0, links), min(w, rechts)
        for y in range(max(0, oben), min(len(m) // w, unten)):
            leer[y * w + a:y * w + b] = bytes(max(0, b - a))
    return bytes(leer)


def read_chart(bild: QImage, depth_word: tuple[float, float] | None = None,
               last_line: float = 0.0, depth: int | None = None) -> Section | None:
    """Die gelben Wege auf einem Bild des ganzen Spielfensters, ``None`` ohne
    Karte oder ohne sichtbaren Schacht. ``depth_word`` ist die Stelle von
    "Depth" im Tooltip, ``last_line`` seine letzte Zeile, ``depth`` die
    gelesene Tiefe (§delve_ocr)."""
    if bild.isNull():
        return None
    f = bild.height() / _HOEHE
    x0, y0 = bild.width() / 2 + _KARTE[0] * f, _KARTE[1] * f
    teil = bild.copy(QRect(round(x0), round(y0), round(_KARTE[2] * f), round(_KARTE[3] * f)))
    m, w, h = _maske(teil)
    fest = [(round(bild.width() / 2 + a * f) - round(x0), round(b * f) - round(y0),
             round(bild.width() / 2 + c * f) - round(x0), round(d * f) - round(y0))
            for a, b, c, d in _BEDIENUNG]
    m = _ohne(m, w, fest)
    schacht = _shaft(m, w, h, f)
    if schacht is None:
        return None
    sx, sy, abstand = schacht
    z, punkt = abstand / _ABSTAND, abstand / STEP

    def raster(x: float, y: float) -> Cell:
        return round((x - sx) / punkt), round((y - sy) / punkt)

    zahl: dict[Cell, int] = {}
    stelle = m.find(1)
    while stelle >= 0:
        y, x = divmod(stelle, w)
        c = raster(x, y)
        zahl[c] = zahl.get(c, 0) + 1
        stelle = m.find(1, stelle + 1)
    genug = max(3.0, 8 * z * z)
    alle = _knoten(_ohne(_maske(teil, _RING)[0], w, fest), w, h, z)
    ziel = None
    if depth_word is not None:
        tx, ty = depth_word[0] - round(x0), depth_word[1] - round(y0)
        mitte, kante = tx + _TOOLTIP_MITTE * f, last_line - round(y0)
        # Genau dort, sonst wäre es bei einem Tooltip am Rand der Karte, den
        # das Spiel verschiebt, irgendein anderer Knoten.
        soll = kante + _BIS_RING * f + _BIS_RING_Z * z       # z enthält f schon
        nah = [(abs(x - mitte) + abs(y - soll), x, y) for x, y, _besucht in alle
               if abs(x - mitte) < 10 * f and abs(y - soll) < 25 * f]
        if nah:
            ziel = raster(*min(nah)[1:])
        fest.append((round(tx - 14 * f), round(ty - 125 * f),
                     round(tx + 415 * f), round(kante + 35 * f)))
    return Section(
        cells=_ohne_krumen({c for c, n in zahl.items() if n >= genug}),
        nodes=frozenset(raster(x, y) for x, y, besucht in alle if besucht),
        window=(*raster(0, 0), *raster(w - 1, h - 1)), target=ziel,
        depth=depth if ziel is not None else None,
        hidden=tuple((*raster(a, b), *raster(c, d)) for a, b, c, d in fest))


# --- Vom Raster zur Karte ------------------------------------------------- #

# Näher am Schacht sieht jede Tiefe gleich aus, das taugt nicht zum Erkennen.
_SEITLICH = 4
_MIN_TREFFER = 12


def _nah(cells) -> set[Cell]:
    """Mit einem Punkt Spiel ringsum: Eine Linie genau zwischen zwei Punkten
    fällt einmal in den einen, einmal in den anderen."""
    return {(x + dx, y + dy) for x, y in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)}


def _darin(c: Cell, kasten: tuple[int, int, int, int]) -> bool:
    return kasten[0] <= c[0] <= kasten[2] and kasten[1] <= c[1] <= kasten[3]


def known_depth(section: Section, mine: MineMap) -> int | None:
    """Die Tiefe der Zeile 0, wiedererkannt an den Seitenwegen. ``None``, wenn
    es keine oder mehr als eine gute Stelle gibt. Ein bekannter Weg, der auf
    dem Bild fehlt, spricht dagegen: Gegangene Wege verschwinden nie."""
    neu = {c for c in section.cells if abs(c[0]) >= _SEITLICH}
    alt = {c for c in mine.cells if abs(c[0]) >= _SEITLICH}
    if not neu or not alt:
        return None
    alt_nah, neu_nah = _nah(alt), _nah(neu)
    innen = (section.window[0] + 1, section.window[1] + 1,
             section.window[2] - 1, section.window[3] - 1)
    zeilen: dict[int, list[int]] = {}       # nur die im Bild vergleichen
    for x, y in alt:
        zeilen.setdefault(y, []).append(x)
    werte = []
    for tiefe in range(min(zeilen) // STEP - innen[3] // STEP,
                       max(zeilen) // STEP - innen[1] // STEP + 1):
        k = tiefe * STEP
        treffer = sum((x, y + k) in alt_nah for x, y in neu)
        fehlt = sum(1 for y in range(innen[1], innen[3] + 1) for x in zeilen.get(y + k, ())
                    if innen[0] <= x <= innen[2] and (x, y) not in neu_nah
                    and not any(_darin((x, y), kasten) for kasten in section.hidden))
        werte.append((treffer - 2 * fehlt, treffer, tiefe))
    werte.sort(reverse=True)
    wert, treffer, tiefe = werte[0]
    zweiter = werte[1][0] if len(werte) > 1 else 0
    # Der größere Teil muss bekannt sein: Auf einer fast leeren Karte paßte
    # sonst ein kurzer Ast irgendwohin (Tiefe 24 statt 58, 2026-12-20).
    if treffer < max(_MIN_TREFFER, 0.6 * len(neu)) or wert < 0.6 * treffer or zweiter > 0.6 * wert:
        return None
    return tiefe


def merge(mine: MineMap, section: Section) -> bool:
    """Ein Bild in die Karte aufnehmen; falsch, wenn unklar ist, wohin."""
    tiefe = known_depth(section, mine)
    if section.target is not None and section.depth:
        laut_tooltip = section.depth - round(section.target[1] / STEP)
        if tiefe is not None and tiefe != laut_tooltip:
            log.warning("Delve-Karte: Tooltip sagt Tiefe %d, die Wege passen zu %d; "
                        "Bild verworfen", laut_tooltip, tiefe)
            return False
        tiefe = laut_tooltip
    if tiefe is None:
        return False
    k = tiefe * STEP
    # Auch die ganze Karte: Krümel früherer Bilder fallen so mit weg.
    mine.cells = set(_ohne_krumen(
        mine.cells | {(x, y + k) for x, y in section.cells if y + k >= 0}))
    mine.nodes |= {(x, y + k) for x, y in section.nodes if y + k >= 0}
    if section.target is not None:
        mine.here = (section.target[0], section.target[1] + k)
    return True


# --- Ablage --------------------------------------------------------------- #

def map_path(account_name: str) -> Path:
    """Funktion statt Konstante (CLAUDE.md, "Tests"). Eigene Datei neben den
    Ablesungen: Die werden bei jedem XP-Zuwachs neu geschrieben."""
    sicher = re.sub(r"[^A-Za-z0-9#_-]", "_", account_name or "unknown")
    return config.APP_DATA_DIR / f"delve-map-{sicher}.json"


class MapStore:
    """Die Karten eines Kontos, eine je Liga: Jede Liga hat ihre eigene Mine,
    und alle Charaktere darin graben an derselben."""

    def __init__(self, account: Callable[[], str], league: Callable[[], str]) -> None:
        self._account, self._league = account, league

    def _alle(self) -> dict:
        try:
            roh = json.loads(map_path(self._account()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        karten = roh.get("leagues") if isinstance(roh, dict) else None
        return karten if isinstance(karten, dict) else {}

    def load(self) -> MineMap:
        try:
            roh = self._alle().get(self._league()) or {}
            hier = roh.get("here")
            return MineMap({(int(x), int(y)) for y, *xs in roh.get("rows") or [] for x in xs},
                           {(int(x), int(y)) for x, y in roh.get("nodes") or []},
                           (int(hier[0]), int(hier[1])) if hier else None)
        except (AttributeError, TypeError, ValueError, IndexError):
            log.warning("Delve-Karte unlesbar, beginnt von vorn")
            return MineMap()

    def _save(self, mine: MineMap) -> None:
        zeilen: dict[int, list[int]] = {}
        for x, y in sorted(mine.cells):
            zeilen.setdefault(y, []).append(x)
        karten = self._alle()
        karten[self._league()] = {"rows": [[y, *xs] for y, xs in sorted(zeilen.items())],
                                  "nodes": sorted(mine.nodes), "here": mine.here}
        pfad = map_path(self._account())
        try:
            pfad.parent.mkdir(parents=True, exist_ok=True)
            write_json(pfad, {"version": 1, "leagues": karten})
        except OSError as fehler:
            log.warning("Delve-Karte nicht speicherbar (%s): %s", pfad, fehler)

    def add(self, section: Section) -> bool:
        mine = self.load()
        if not merge(mine, section):
            return False
        self._save(mine)
        return True

    def clear(self) -> None:
        self._save(MineMap())
