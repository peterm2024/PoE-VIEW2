"""Das Delve-Fenster: Rohdaten, Ablesungen und ein Graph dazu.

Peter, 2026-12-20: "Wir könnten erstmal ein Fenster mit den Rohdaten bauen
und Delve beobachten. Also nicht über dem Spiel als Hud sondern ein ganz
normales Fenster. Meine Idee geht eher Richtung Sulphite-Verbrauch und
Delve-Geschwindigkeit mit Graph."

Ein Werkzeug zum Beobachten, keine fertige Auswertung: Die Tabelle zeigt
jedes Ereignis, wie es kam, der Graph rechnet genau das, was sein Name
sagt. Woher die Daten kommen und was sie nicht wissen: §delve_log.

Das Fenster kennt weder die Client.txt noch das Konto noch das Spiel. Es
bekommt Funktionen (laden, Ablesung eintragen, Ablesung löschen, auf Wunsch
ein Bild aufnehmen und lesen) und ist damit ohne Hauptfenster prüfbar.
"""

from __future__ import annotations

import csv
import logging
from html import escape as html_escape
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetrics, QImage, QKeySequence, QPainter,
                           QPalette, QPen, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
                               QSplitter, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
                               QTableWidget, QTableWidgetItem, QToolButton, QToolTip, QVBoxLayout,
                               QWidget)

from poe_view.services import delve_log as dl
from poe_view.services.delve_bosses import AZURITE, BOSS, CITY, FOSSILS, boss_of, node_kinds
from poe_view.services.delve_depth import (base_cost, best_range, depth_range, monster_level,
                                           shares)
from poe_view.services.delve_map import MapStore
from poe_view.services.delve_ocr import ScreenReading, Supplies
from poe_view.services.duration_text import format_duration
from poe_view.services.league_log import UNKNOWN
from poe_view.ui.delve_minimap import MineMapView
from poe_view.ui.delve_ring import NOTICE_MS, CursorRing, Notice
from poe_view.ui.delve_tiles import TileRow, supply_tiles, trip_tiles
from poe_view.ui.image_export import file_name, save_widget_image
from poe_view.ui.game_capture import (LEFT_OF_ONE, GlobalHotkey, KeyDialog, game_is_foreground,
                                      key_label)
from poe_view.ui.taskbar import show_in_taskbar
from poe_view.ui.theme import DASH_BAD, DASH_OK, blend
from poe_view.ui.xp_graph import axis_label

log = logging.getLogger(__name__)

COLUMNS = ("Time", "Event", "Monster Level", "Duration", "XP", "XP/h", "Sulphite", "Depth",
           "Details")
_NUMBERS = range(2, 8)
# Eine Zeile je Knoten (Peter, 2026-12-20: "fang mit einer Zeile je Knoten
# an"); die Rohdaten oben gibt es weiter unter "All events".
NODE_COLUMNS = ("Time", "Node", "Depth", "Level", "Duration", "Kills", "Azurite", "XP", "XP/h",
                "Sulphite")
_NODE_NUMBERS = range(2, 10)
_LATEST, _ALL = "latest", "all"
_PLAYING = "playing"               # Liga-Auswahl: die, in der gespielt wird
# Die Antwort steht nach 0,1 s im Log, das im Takt von zwei Sekunden gelesen wird.
KILLS_ANSWER_MS = 5000
# Rahmen um Taste, "?" und /kills, je (dunkles Windows?). Peter, 2026-12-20:
# "Umrande den Key-Bereich mit rot. Das ist wichtig sonst kapiert das
# niemand." Gegen den Fenstergrund mindestens 3 : 1 (Bedienelement).
KEY_FRAME_COLORS = {True: "#e05a4a", False: "#c62828"}
# In der Tastenauswahl: frei wählen (§KeyDialog).
_WAEHLEN = "?"
# Peter, 2026-12-20: "einen expliziten Hilfetext für die Tastenprozedur".
RING_HELP = """How to use the ring

1. Keep the Delve window open; minimised is fine. The ring key works only
   while Path of Exile is in front.
2. In the mine, open the Subterranean Chart.
3. Move the mouse onto the next node and wait until the game shows
   its tooltip (depth, monster level, cost). Without the tooltip on the
   picture, the node's depth and cost are missing.
4. Only then hold the ring key. A ring appears around the mouse, and the
   key takes one picture: your Sulphite, Azurite, flares and dynamite,
   the node from its tooltip and the paths on the chart. Right of the
   ring, a tick or a cross shows whether your flares and dynamite are
   enough for this node ("…" while its cost is still being read).
5. Double-click the node. The first click goes to the ring, not to the
   game, and records the node. With "Also send /kills" it also sends
   /kills once. The second click goes to the game and starts the delve.
   Letting go of the key without a click records nothing.
6. Let go of the key.
7. Going back to the camp works the same way: point at "Visit: Mine
   Encampment", hold the ring key and double-click. A node lasts from one
   click on the ring to the next, so this click ends or pauses the delve;
   without it the last node has no end.

If the ring turns red, your flares or dynamite are short for this trip
and the second click is held back. How much may be missing depends on
how long the trip is, read from the node's cost against its depth: on a
short trip two flares and one dynamite, on a medium one a flare and a
dynamite, on a long one nothing. If something is missing, the ring
waits a moment for the cost to be read before it decides. Click once
more to go anyway, or let go and restock first. On "Visit: Mine
Encampment" it never turns red.

The picture never leaves this PC. Only if something on it could not be
read is it kept, in the log folder (the last 20)."""
WARNING_MS = 6000

# Farben im Hinweis unter dem Ring, gerechnet gegen seinen Grund #14181d
# (``Notice``): Rot 7,0:1, Gelb 12,4:1, Grün 10,1:1, Grau 8,4:1 — DASH_BAD
# selbst käme als Schrift nur auf 4,1:1. Peter, 2026-12-24: das
# Restock-Fenster sei "nicht schnell erfassbar ... bring evtl etwas Farbe
# da rein". Stufen wie bei den Vorratskacheln (``delve_tiles``): voll grün,
# fehlt etwas gelb, unter der Hälfte rot.
_ROT, _GELB, _GRUEN, _GRAU = "#ff7b6b", "#ffd166", "#86d67a", "#aab3bd"
_VORRAT_ZEILEN = (("🔥", "Flares", "flares"), ("🧨", "Dynamite", "dynamite"))

# Wie viel fehlen darf, nach der Länge der Fahrt (Peter, 2026-12-24: "je
# mehr Sulphite verbraucht wird, desto mehr Abzweigungen sind unterwegs,
# desto mehr Flares benötigen wir. Bei kleinen Strecken ist es ja OK wenn
# ich 10/11 Flares habe"). Zuerst nach festen Sulphite-Grenzen (250/400);
# Peter dann: "Wir müssen die Sulphitegrenze dynamisch in Abhängigkeit der
# Tiefe machen". Gemessen an seinen 44 Knoten: Kosten = Grundpreis der
# Tiefe (``delve_depth.base_cost``) × 1,0, 1,9 oder 2,7 — die Länge der
# gestrichelten Linie vom Startpunkt, den das Spiel wählt, zum Ziel. Das
# Verhältnis misst also genau die Fahrt, auf der die Flares gebraucht
# werden. Stufen von Peter bestätigt, Dynamit eine Stufe sparsamer ("Danymite
# wird in der Regel nur bei Mauern benötigt"): (Flares, Dynamit).
_FAHRTEN = ((1.45, "short", (2, 1)), (2.3, "medium", (1, 1)))
_LANG = ("long", (0, 0))
_MAX_FEHLEND = (2, 1)


def trip_length(cost: int | None, depth: int | None) -> float | None:
    """Kosten ÷ Grundpreis der Tiefe; None, wenn eins fehlt."""
    grund = base_cost(depth) if depth else 0
    if cost is None or not grund:
        return None
    return cost / grund


def trip_kind(cost: int | None, depth: int | None) -> tuple[str, tuple[int, int]] | None:
    """("short", (2, 1)) usw.; None ohne Kosten oder Tiefe."""
    laenge = trip_length(cost, depth)
    if laenge is None:
        return None
    return next(((name, frei) for grenze, name, frei in _FAHRTEN if laenge < grenze), _LANG)


def allowed_missing(cost: int | None, depth: int | None) -> tuple[int, int]:
    """Wie viele (Flares, Dynamit) fehlen dürfen; ohne Kosten oder Tiefe
    keine."""
    art = trip_kind(cost, depth)
    return art[1] if art else (0, 0)


def too_short(vorrat: Supplies, erlaubt: tuple[int, int]) -> str:
    """Was mehr fehlt, als erlaubt ist: "flares 7/11"."""
    return ", ".join(f"{name} {wert[0]}/{wert[1]}" for name, wert, frei in
                     (("flares", vorrat.flares, erlaubt[0]),
                      ("dynamite", vorrat.dynamite, erlaubt[1]))
                     if wert is not None and wert[1] - wert[0] > frei)


def _farbige_zeile(zeile: str) -> str:
    """Eine Zeile des Gelesenen; ✓ grün, ✗ rot, der Rest weiß."""
    zeile = html_escape(zeile)
    for zeichen, farbe in (("✓", _GRUEN), ("✗", _ROT)):
        if zeile.startswith(zeichen):
            return f'<span style="color:{farbe}; font-weight:700">{zeichen}</span>{zeile[1:]}'
    return zeile


def supply_badge_html(vorrat: Supplies, cost: int | None, offen: bool,
                      depth: int | None = None) -> str:
    """Das Schild neben dem Ring (Peter, 2026-12-24: "rechts neben dem Ring
    das Ergebnis anzeigen: Haken/Kreuz bei Flare/Dynamite"). ✓ reicht, ✗
    reicht nicht für diese Strecke, … wartet noch auf ihre Kosten."""
    erlaubt = dict(zip(("flares", "dynamite"), allowed_missing(cost, depth), strict=True))
    hoechstens = dict(zip(("flares", "dynamite"), _MAX_FEHLEND, strict=True))
    teile = []
    for symbol, _name, feld in _VORRAT_ZEILEN:
        wert = getattr(vorrat, feld)
        if wert is None:
            # Nicht gelesen — sichtbar machen statt die Zeile wegzulassen.
            teile.append(f'{symbol}&nbsp;<span style="color:{_GELB}; font-weight:700">?</span>')
            continue
        fehlt = wert[1] - wert[0]
        if fehlt <= 0 or fehlt <= erlaubt[feld]:
            zeichen, farbe = "✓", _GRUEN
        elif offen and fehlt <= hoechstens[feld]:
            zeichen, farbe = "…", _GELB
        else:
            zeichen, farbe = "✗", _ROT
        teile.append(f'{symbol}&nbsp;<span style="color:{farbe}; font-weight:700">{zeichen}</span>')
    # Untereinander (Peter, 2026-12-24: "Bitte Flares und Dynamite
    # untereinander").
    return "<br>".join(teile)


def restock_html(vorrat: Supplies, rest: str, cost: int | None = None,
                 depth: int | None = None) -> str:
    """Der Hinweis "nicht aufgefüllt", gegliedert: groß und rot die
    Überschrift, je Vorrat eine Zeile mit Zahl (rot, was fehlt, grün, was
    voll ist), klein und grau, wie es trotzdem weitergeht, darunter das
    Gelesene."""
    zeilen = []
    for symbol, name, feld in _VORRAT_ZEILEN:
        wert = getattr(vorrat, feld)
        if wert is None:
            continue
        voll = wert[0] >= wert[1]
        farbe = _GRUEN if voll else _ROT if wert[0] * 2 < wert[1] else _GELB
        zeichen = "✓" if voll else "✗"
        zeilen.append(
            f'<tr><td style="padding-right:6px">{symbol}</td>'
            f'<td style="padding-right:12px">{name}</td>'
            f'<td style="color:{farbe}; font-weight:700; font-size:14pt" align="right">'
            f'{wert[0]} / {wert[1]}</td>'
            f'<td style="color:{farbe}; font-weight:700; padding-left:6px">{zeichen}</td></tr>')
    gelesen = "<br>".join(_farbige_zeile(z) for z in rest.splitlines() if z.strip())
    art = trip_kind(cost, depth)
    if too_short(vorrat, _MAX_FEHLEND):
        regel = "More missing than any trip allows"
    elif art is None:
        regel = "Trip length not read — needs full supplies"
    else:
        name, (flares, dynamit) = art
        erlaubt = " and ".join(f"{n} {was}" for n, was in
                               ((flares, "flare" if flares == 1 else "flares"),
                                (dynamit, "dynamite")) if n)
        regel = (f"{name.capitalize()} trip ({trip_length(cost, depth):.1f}× the depth's "
                 f"base cost) — " + (f"up to {erlaubt} may be missing" if erlaubt
                                     else "needs full supplies"))
    return (f'<div style="color:{_ROT}; font-size:15pt; font-weight:700">⚠ NOT RESTOCKED</div>'
            f'<div style="color:{_GRAU}; font-size:10pt">{regel}</div>'
            f'<table cellspacing="0" cellpadding="1">{"".join(zeilen)}</table>'
            f'<div style="color:{_GRAU}; font-size:10pt">Click the node again to go anyway</div>'
            + (f'<hr style="border:0">{gelesen}' if gelesen else ""))


# --- Graph --------------------------------------------------------------- #

class Bar(NamedTuple):
    value: float
    tooltip: str
    label: str = ""                             # unter dem Balken
    depths: tuple[int, int] | None = None       # von, bis — für den guten Bereich
    best: tuple[int, int] | None = None         # der gute Bereich DIESES Balkens
    level: int = 0                              # Charakterlevel damals
    # Ohne eigenen Level den heutigen nehmen? Beim Vergleich nach Tiefe ja
    # ("wohin jetzt"), bei einem einzelnen Knoten nein: Ein geratenes Band
    # verwirrte (Peter, 2026-12-20: "Was hat es mit diesem Bereich am Anfang
    # auf sich?" — 101–145 für Level 88 an einem Knoten auf Level 85).
    fallback: bool = True


def _wann(at: datetime) -> str:
    return at.strftime("%Y-%m-%d %H:%M")


def _node_name(n: dl.Node) -> str:
    """"Frigid Recess, Frozen Hollow, depth 65 (boss: …)" — was davon bekannt ist."""
    teile = [n.name or "node not read"] + ([f"depth {n.depth}"] if n.depth is not None else [])
    return ", ".join(teile) + (f" (boss: {n.boss})" if n.boss else "")


def xp_per_hour_bars(data: dl.DelveData) -> list[Bar]:
    """Ein Balken je Veröffentlichung, im Tooltip die Knoten darin."""
    knoten = dl.nodes(data)
    balken = []
    for x in sorted(data.xp):
        if x.seconds <= 0:
            continue
        von = x.at - timedelta(seconds=x.seconds)
        darin = [f"• {_node_name(n)}" for n in knoten if n.start < x.at and n.end > von]
        balken.append(Bar(x.per_hour, "\n".join(
            [_wann(x.at), f"{axis_label(x.per_hour)} XP/h: {x.gain:,.0f} XP in "
                          f"{format_duration(x.seconds)}", f"Monster level {x.level}", *darin])))
    return balken


# Kürzere Ausflüge bekommen keinen Tempo-Balken: 29 Sekunden mit einem
# Abschnitt ergaben 124 je Stunde und drückten alle echten Balken platt.
MIN_TRIP_S = 120


def areas_per_hour_bars(data: dl.DelveData) -> list[Bar]:
    """Ein Balken je beendetem Ausflug ab ``MIN_TRIP_S``."""
    balken = []
    for t in data.trips:
        sekunden = (t.ended - t.started).total_seconds() if t.ended else 0
        if sekunden < MIN_TRIP_S:
            continue
        tempo = len(t.delved) * 3600 / sekunden
        balken.append(Bar(tempo, f"{_wann(t.started)}\n{tempo:.0f} areas per hour: "
                                 f"{len(t.delved)} in {format_duration(sekunden)}"))
    return balken


def minutes_per_area_bars(data: dl.DelveData) -> list[Bar]:
    return [Bar(a.seconds / 60, f"{_wann(a.entered)}\n{format_duration(a.seconds)} in this area\n"
                                f"Monster level {a.level}")
            for t in data.trips for a in t.delved if a.seconds]


def depth_per_hour_bars(data: dl.DelveData) -> list[Bar]:
    return [Bar(tempo, f"until {_wann(at)}\n{tempo:+.0f} depth per hour")
            for at, tempo in dl.depth_speeds(data)]


def _node_tip(n: dl.Node) -> str:
    zeilen = [_node_name(n), f"{_wann(n.start)} – {n.end:%H:%M}",
              f"{n.spent:,} Sulphite, {format_duration(n.seconds)}",
              "" if n.kills is None else f"{n.kills:,} kills",
              "" if n.xp is None else f"≈ {n.xp:,.0f} XP, {axis_label(n.xp_per_sulphite)} "
                                      "per Sulphite"]
    return "\n".join(z for z in zeilen if z)


def xp_per_sulphite_bars(data: dl.DelveData) -> list[Bar]:
    return [Bar(n.xp_per_sulphite, _node_tip(n)) for n in dl.nodes(data) if n.xp is not None]


def kills_per_node_bars(data: dl.DelveData) -> list[Bar]:
    return [Bar(n.kills, _node_tip(n)) for n in dl.nodes(data) if n.kills is not None]


def minutes_per_node_bars(data: dl.DelveData) -> list[Bar]:
    return [Bar(n.seconds / 60, _node_tip(n)) for n in dl.nodes(data)]


def _spanne(depths: tuple[int, int]) -> str:
    return str(depths[0]) if depths[0] == depths[1] else f"{depths[0]}–{depths[1]}"


def _tode(zahl: int) -> str:
    return "1 death" if zahl == 1 else f"{zahl} deaths"


def depth_bars(data: dl.DelveData) -> list[Bar]:
    """Die Tiefe jedes Knotens; nicht gelesen: die Mitte der Tiefen mit
    seinem Monsterlevel."""
    balken = []
    for n in dl.nodes(data):
        if n.depths is None:
            continue
        text = _node_tip(n)
        if n.depth is None:
            text += f"\nDepth not read, about {_spanne(n.depths)} (monster level {n.level})"
        # Der Bereich für den Level von damals, nicht den heutigen (Peter,
        # 2026-12-20: "da ich heute Nacht um 2:00 noch keine 87 war").
        bereich = best_range(n.character_level)
        text += (f"\nBest for level {n.character_level}: depth {_spanne(bereich)}" if bereich
                 else "\nCharacter level back then unknown")
        balken.append(Bar(sum(n.depths) / 2, text, depths=n.depths, best=bereich,
                          level=n.character_level, fallback=False))
    return balken


def xp_by_depth_bars(data: dl.DelveData) -> list[Bar]:
    """Ein Balken je Monsterlevel: die XP pro Stunde IN den Knoten. Wege,
    Händler und Herumstehen zwischen zwei Knoten zählen nicht."""
    je_level: dict[int, list[dl.Node]] = {}
    for n in dl.nodes(data):
        if n.xp is not None and n.level and n.depths is not None:
            je_level.setdefault(n.level, []).append(n)
    balken = []
    for level, knoten in sorted(je_level.items()):
        tiefen = depth_range(level)
        sekunden, xp = sum(n.seconds for n in knoten), sum(n.xp for n in knoten)
        kills = [n.kills for n in knoten if n.kills is not None]
        zeilen = [f"Depth {_spanne(tiefen)}, monster level {level}",
                  f"{len(knoten)} {'node' if len(knoten) == 1 else 'nodes'}, "
                  f"{format_duration(sekunden / len(knoten))} each",
                  f"≈ {axis_label(xp * 3600 / sekunden)} XP per hour inside the nodes",
                  f"≈ {axis_label(xp / sum(n.spent for n in knoten))} XP per Sulphite",
                  f"{sum(kills) / len(kills):.0f} kills each" if kills else "",
                  _tode(sum(n.deaths for n in knoten))]
        balken.append(Bar(xp * 3600 / sekunden, "\n".join(z for z in zeilen if z),
                          _spanne(tiefen), tiefen))
    return balken


class Metric(NamedTuple):
    name: str
    build: Callable[[dl.DelveData], list[Bar]]
    fmt: Callable[[float], str]
    empty: str
    all_trips: bool = False     # ein Vergleich braucht alle, nicht nur die Auswahl
    is_depth: bool = False      # die Höhe IST die Tiefe: guten Bereich einzeichnen


METRICS: tuple[Metric, ...] = tuple(Metric(*m) for m in (
    ("Depth, with the best range", depth_bars, lambda w: f"{w:.0f}",
     "Click the ring on every node you start to see its depth here.", False, True),
    ("XP per hour, by depth (all trips)", xp_by_depth_bars, axis_label,
     "No node with XP yet. The XP arrives with the next loaded area.", True),
    ("XP per hour", xp_per_hour_bars, axis_label,
     "No XP yet. It arrives with each newly loaded area while PoE-VIEW2 is running."),
    ("XP per Sulphite", xp_per_sulphite_bars, axis_label,
     "Needs your Sulphite at least twice during one trip. The XP arrives with the next "
     "loaded area."),
    ("Kills per node", kills_per_node_bars, lambda w: f"{w:.0f}",
     "Needs /kills at the start of every node and once before you leave."),
    ("Minutes per node", minutes_per_node_bars, lambda w: f"{w:.1f}",
     "Needs your Sulphite at the start of every node and once before you leave."),
    ("Areas per hour, by trip", areas_per_hour_bars, lambda w: f"{w:.0f}", "No finished trip yet."),
    ("Minutes per area", minutes_per_area_bars, lambda w: f"{w:.1f}", "No finished area yet."),
    ("Depth per hour", depth_per_hour_bars, lambda w: f"{w:.0f}",
     "Enter your depth at least twice during one trip to see this."),
))



# Balken außerhalb des guten Tiefenbereichs: weder gut (grün) noch
# Verlust (rot).
OUTSIDE = "#8c8c8c"

# Wie schnell das Grün nachlässt, wie auf der Mini-Karte (§delve_minimap).
_ABFALL = 3

# So viele Balken passen noch lesbar nebeneinander; gezeigt werden die jüngsten.
MAX_BARS = 60


class BarChart(QWidget):
    """Balken in zeitlicher Reihenfolge, jeder mit Tooltip. Bewusst ohne
    Zeitachse: Zwischen zwei Ausflügen liegen Tage, auf einer echten Achse
    wäre jeder Ausflug ein Strich."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(120)
        self.setMouseTracking(True)
        self._bars: list[Bar] = []
        self._format: Callable[[float], str] = str
        self._empty = ""
        self._best: tuple[int, int] | None = None
        self._zeichnen = self._tiefe = False
        self._level = 0
        self.image_parts: tuple[str, ...] = ("delve-graph",)   # Dateiname beim Speichern

    def contextMenuEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        """Peter, 2026-12-25: "die Delve-Grafik/Mine per Rechtsklick als
        Grafik speicherbar machen"."""
        if not self._bars:
            return
        menue = QMenu(self)
        menue.addAction("🖼 Save as image…").triggered.connect(
            lambda: save_widget_image(self, file_name(*self.image_parts)))
        menue.exec(event.globalPos())

    def set_bars(self, bars: list[Bar], fmt: Callable[[float], str], empty: str,
                 best: tuple[int, int] | None = None, is_depth: bool = False,
                 level: int = 0) -> None:
        """``best`` ist der gute Tiefenbereich, ``level`` der Charakterlevel,
        wo ein Balken keine eigenen hat. ``is_depth``: Die Höhe der Balken ist
        selbst eine Tiefe, dann liegt hinter jedem sein Bereich als Band, und
        die Achse beginnt knapp unter dem flachsten Balken."""
        self._bars, self._format, self._empty = bars[-MAX_BARS:], fmt, empty
        self._best, self._level, self._tiefe = best, level, is_depth
        self._zeichnen = is_depth and any(self.range_of(b) for b in self._bars)
        self.update()

    def colour_of(self, bar: Bar) -> QColor:
        """Grau bis Grün, je mehr XP die Tiefe für den Level von damals
        verspricht, wie der Grund der Mini-Karte (Peter, 2026-12-20: "mach die
        Balkenfarbe als Verlauf"). Grau statt Schwarz: Ein schwarzer Balken
        verschwände auf dem dunklen Grund. Ohne Tiefe grün, Verlust rot."""
        if bar.value < 0:
            return QColor(DASH_BAD)
        level = bar.level or (self._level if bar.fallback else 0)
        if bar.depths is not None and not level and not bar.fallback:
            return QColor(OUTSIDE)                  # Level damals unbekannt
        anteil = (shares(level).get(monster_level(round(sum(bar.depths) / 2)))
                  if bar.depths is not None else None)
        if anteil is None:
            return QColor(DASH_OK if self.is_good(bar) else OUTSIDE)
        return blend(QColor(OUTSIDE), QColor(DASH_OK), anteil ** _ABFALL)

    def range_of(self, bar: Bar) -> tuple[int, int] | None:
        return bar.best or (self._best if bar.fallback else None)

    def is_good(self, bar: Bar) -> bool:
        bereich = self.range_of(bar)
        return (bereich is None or bar.depths is None
                or (bar.depths[0] <= bereich[1] and bar.depths[1] >= bereich[0]))

    def _grenzen(self) -> tuple[float, float]:
        """Höchster und niedrigster Wert der Achse. Tiefen beginnen knapp
        unter dem flachsten Balken oder Band, auf Zehn abgerundet (Peter:
        "die Achse ab 60") — ab 0 sahen 70 und 80 gleich aus."""
        werte = [b.value for b in self._bars]
        if self._zeichnen:
            bereiche = [r for r in map(self.range_of, self._bars) if r]
            werte += [r[1] for r in bereiche] + [r[0] for r in bereiche]
        if self._tiefe and werte and min(werte) > 0:
            return max(werte), max(0, (min(werte) - 5) // 10 * 10)
        werte.append(0.0)
        return max(werte), min(werte)

    def bands(self) -> list[QRectF | None]:
        """Je Balken das Band seines guten Bereichs, über die ganze Spalte."""
        if not self._zeichnen:
            return [None] * len(self._bars)
        flaeche, (oben, unten) = self._plot(), self._grenzen()
        je = flaeche.height() / ((oben - unten) or 1.0)
        baender = []
        for b, r in zip(self._bars, self._rects()):
            bereich = self.range_of(b)
            baender.append(None if bereich is None else QRectF(
                r.left() - 1, flaeche.top() + (oben - bereich[1]) * je, r.width() + 2,
                (bereich[1] - bereich[0]) * je))
        return baender

    def bars(self) -> list[Bar]:
        return self._bars

    def _plot(self) -> QRectF:
        links = self.fontMetrics().horizontalAdvance("-888.8M") + 8
        unten = self.fontMetrics().height() if any(b.label for b in self._bars) else 0
        return QRectF(links, 10, max(1, self.width() - links - 8),
                      max(1, self.height() - 20 - unten))

    def _rects(self) -> list[QRectF]:
        """Die Balken, nach oben ab der Nulllinie, negative nach unten."""
        if not self._bars:
            return []
        flaeche = self._plot()
        oben, unten = self._grenzen()
        spanne = (oben - unten) or 1.0
        basis = max(unten, 0.0)         # die Linie, auf der die Balken stehen
        null = flaeche.top() + (oben - basis) / spanne * flaeche.height()
        # Höchstens 40 px breit, sonst füllt ein einzelner Balken alles.
        breit = max(40.0, *(self.fontMetrics().horizontalAdvance(b.label) + 12.0
                            for b in self._bars))
        schritt = min(breit, flaeche.width() / len(self._bars))
        rects = []
        for i, b in enumerate(self._bars):
            hoehe = max(1.0, abs(b.value - basis) / spanne * flaeche.height())
            rects.append(QRectF(flaeche.left() + i * schritt, null - hoehe if b.value >= 0 else null,
                                max(1.0, schritt - 2), hoehe))
        return rects

    def bar_at(self, x: float) -> int | None:
        """Die ganze Spalte zählt, nicht nur der gemalte Balken."""
        for i, r in enumerate(self._rects()):
            if r.left() <= x < r.right() + 2:
                return i
        return None

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt-Name
        maler = QPainter(self)
        text = self.palette().windowText().color()
        if not self._bars:
            maler.setPen(text)
            maler.drawText(self.rect().adjusted(12, 8, -12, -8),
                           Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._empty)
            return
        flaeche = self._plot()
        rects = self._rects()
        baender = self.bands()
        grund = QColor(DASH_OK)
        grund.setAlphaF(0.22)
        for band in baender:
            if band is not None:
                maler.fillRect(band, grund)
        for b, r in zip(self._bars, rects):
            maler.fillRect(r, self.colour_of(b))
            if b.label:
                maler.setPen(text)
                maler.drawText(QRectF(r.left() - 6, flaeche.bottom() + 2, r.width() + 12,
                                      self.fontMetrics().height()),
                               Qt.AlignmentFlag.AlignCenter, b.label)
        # Die Grenzen über den Balken, sonst verdeckt sie jeder tiefere.
        maler.setPen(QPen(text, 1, Qt.PenStyle.DashLine))
        for band in baender:
            if band is not None:
                for y in (band.top(), band.bottom()):
                    maler.drawLine(QPointF(band.left(), y), QPointF(band.right(), y))
        # Die Zahlen an der Achse: der Bereich des jüngsten Balkens.
        jetzt = next((self.range_of(b) for b, band in zip(reversed(self._bars), reversed(baender))
                      if band is not None), None)
        if jetzt is not None:
            band = next(band for band in reversed(baender) if band is not None)
            maler.setPen(text)
            for wert, y in ((jetzt[1], band.top()), (jetzt[0], band.bottom())):
                maler.drawText(QRectF(0, y - 10, flaeche.left() - 6, 20),
                               Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                               str(wert))
        oben, unten = self._grenzen()
        linie = QColor(text)
        linie.setAlphaF(0.35)
        for wert, y in ((oben, flaeche.top()), (unten, flaeche.bottom())):
            if jetzt is not None and wert in jetzt:
                continue                        # steht schon als Grenze da
            maler.setPen(QPen(linie))
            maler.drawLine(QPointF(flaeche.left(), y), QPointF(flaeche.right(), y))
            maler.setPen(text)
            maler.drawText(QRectF(0, y - 10, flaeche.left() - 6, 20),
                           Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                           self._format(wert))

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            i = self.bar_at(event.pos().x())
            if i is None:
                QToolTip.hideText()
            else:
                QToolTip.showText(event.globalPos(), self._bars[i].tooltip, self)
            return True
        return super().event(event)


# --- Texte --------------------------------------------------------------- #

def trip_label(trip: dl.Trip) -> str:
    """"2026-12-18 15:40 · 11:00 · 7 areas · level 67–71"."""
    stufen = [a.level for a in trip.delved]
    level = f"{min(stufen)}–{max(stufen)}" if min(stufen) != max(stufen) else str(stufen[0])
    dauer = (format_duration((trip.ended - trip.started).total_seconds()) if trip.ended
             else "running")
    return f"{_wann(trip.started)} · {dauer} · {len(stufen)} areas · level {level}"


def row_texts(e: dl.Event) -> tuple[str, ...]:
    """Eine Tabellenzeile als Text."""
    return (e.at.strftime("%Y-%m-%d %H:%M:%S"), e.kind, str(e.level) if e.level else "",
            format_duration(e.seconds) if e.seconds is not None else "",
            f"{e.xp:,.0f}" if e.xp is not None else "",
            axis_label(e.xp * 3600 / e.seconds) if e.xp is not None and e.seconds else "",
            f"{e.sulphite:,}" if e.sulphite is not None else "",
            str(e.depth) if e.depth is not None else "", e.note)


class Row(NamedTuple):
    """Eine Zeile der Tabelle. ``remove``: die Ablesungen (Zeitpunkt, Knoten?),
    die mit ihr verschwinden; leer, wo nichts zu löschen ist."""

    at: datetime
    texts: tuple[str, ...]
    remove: tuple[tuple[datetime, bool], ...] = ()
    tip: str = ""                   # Tooltip der Knotenspalte: die Symbole erklärt


def _uhr(at: datetime, datum: bool) -> str:
    """Ohne Datum, wo ein Ausflug gewählt ist: Er steht ja oben."""
    return at.strftime("%Y-%m-%d %H:%M" if datum else "%H:%M:%S")


def _menge(wert: float) -> str:
    """"6.1M", "820K" — eine Stelle mehr als an der Achse, sonst wären
    6,0 und 6,4 Mio. dieselbe Zahl."""
    if abs(wert) >= 1e6:
        return f"{wert / 1e6:.1f}M"
    return f"{wert / 1e3:.0f}K" if abs(wert) >= 1e3 else f"{wert:.0f}"


# Ein Zeichen je Art, die der Name verrät (§delve_bosses.node_kinds). Peter,
# 2026-12-21: "mach die Kleinigkeiten: … Symbole".
NODE_SYMBOLS = {CITY: ("♛", "city boss"), BOSS: ("⚔", "boss"), AZURITE: ("◆", "Azurite node"),
                FOSSILS: ("✦", "fossil node")}
NODE_LEGEND = ("  ·  ".join(f"{z} {was}" for z, was in NODE_SYMBOLS.values())
               + "  ·  ☠ deaths\nWhat any other node holds shows only on the map icon,"
               " not in its name.")
# Ohne sie nimmt Qt unter Windows für ⚔ das bunte Emoji, das auf hellem
# Grund verblasst, und ♛ aus "MS UI Gothic", bei 9 pt ein Klecks
# (nativ gemessen 2026-12-21). Fehlt sie, sucht Qt wie bisher selbst.
SYMBOL_FONT = "Segoe UI Symbol"
# Peter, 2026-12-21: "Kannst du Symbole farbig machen?" Azurite blau wie im
# Spiel, Boss rot, Stadtboss gold, Fossilien orange. Gegen die nativ
# gemalten Zeilen (dunkel #2d2d2d/#393939, hell #ffffff/#f6f6f6) mindestens
# 4,8 bzw. 4,4 : 1. Gold, Rot und Blau trennt CIEDE2000 30–58; Orange liegt
# mit 15–18 näher an Gold und Rot, dort unterscheidet die Form ✦.
SYMBOL_COLORS = {True: {CITY: "#e6c35c", BOSS: "#ff8a7a", AZURITE: "#5fb0ff", FOSSILS: "#e0975a"},
                 False: {CITY: "#7a5a00", BOSS: "#b3261e", AZURITE: "#1f6fe0", FOSSILS: "#9a4a00"}}
_ART_JE_ZEICHEN = {zeichen: art for art, (zeichen, _was) in NODE_SYMBOLS.items()}


def node_symbols(name: str) -> str:
    return "".join(NODE_SYMBOLS[a][0] for a in node_kinds(name))


class SymbolDelegate(QStyledItemDelegate):
    """Malt die Zeichen vor dem Knotennamen je in ihrer Farbe, den Rest wie
    jede Zelle. Eine Zelle kennt nur eine Schriftfarbe. Eine gewählte Zeile
    malt der Stil selbst: Blau auf dem blauen Balken verschwände, und welche
    Schriftfarbe er dort nimmt, ist je Stil verschieden (Windows 11 hell:
    schwarz, nicht HighlightedText; nativ gesehen 2026-12-21)."""

    def paint(self, painter: QPainter, option, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        zeichen, _, rest = opt.text.partition(" ")
        if (not rest or any(z not in _ART_JE_ZEICHEN for z in zeichen)
                or opt.state & QStyle.StateFlag.State_Selected):
            super().paint(painter, option, index)
            return
        stil = opt.widget.style() if opt.widget else QStyle()
        opt.text = ""
        stil.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        rand = stil.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin, None, opt.widget) + 1
        feld = stil.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt,
                                   opt.widget).adjusted(rand, 0, -rand, 0)
        dunkel = opt.palette.color(QPalette.ColorRole.Base).lightnessF() < 0.5
        schrift = opt.palette.color(QPalette.ColorRole.Text)
        masse = QFontMetrics(opt.font)
        painter.save()
        painter.setFont(opt.font)
        links = feld.left()
        ausrichtung = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for z in zeichen:
            painter.setPen(QColor(SYMBOL_COLORS[dunkel][_ART_JE_ZEICHEN[z]]))
            painter.drawText(feld.adjusted(links - feld.left(), 0, 0, 0), ausrichtung, z)
            links += masse.horizontalAdvance(z)
        painter.setPen(schrift)
        text = masse.elidedText(" " + rest, Qt.TextElideMode.ElideRight, feld.right() - links)
        painter.drawText(feld.adjusted(links - feld.left(), 0, 0, 0), ausrichtung, text)
        painter.restore()


def _knoten_tip(name: str, boss: str) -> str:
    zeilen = []
    for art in node_kinds(name):
        zeichen, was = NODE_SYMBOLS[art]
        zeilen.append(f"{zeichen} {was[0].upper()}{was[1:]}"
                      + (f": {boss}" if art in (CITY, BOSS) and boss else ""))
    return "\n".join(zeilen)


def _knoten_text(name: str, boss: str, tode: int = 0) -> str:
    zeichen = node_symbols(name)
    teile = [f"{zeichen} {name}" if zeichen else name or "node not read",
             f"boss: {boss}" if boss else "", f"☠ {_tode(tode)}" if tode else ""]
    return " · ".join(t for t in teile if t)


# Bei gleicher Sekunde: hinein, Knoten, was dazwischen geschah, hinaus.
_RANG = {dl.ENTERED: 0, dl.LEFT: 3}


def node_rows(data: dl.DelveData, datum: bool = False) -> list[Row]:
    """Eine Zeile je Knoten, aufsteigend, dazwischen Einstieg, Tod, Händler
    und Ausstieg. Ein Klick, auf den nichts verbraucht wurde, ist kein
    Knoten: Am 2026-12-20 hielt der Ring wegen 2/3 Dynamit auf, nach dem
    Auffüllen kam derselbe Knoten ein zweites Mal (``dl.nodes``)."""
    zeilen = []
    for n in dl.nodes(data):
        zeilen.append((1, Row(n.start, (
            _uhr(n.start, datum), _knoten_text(n.name, n.boss, n.deaths),
            "" if n.depth is None else str(n.depth), str(n.level) if n.level else "",
            format_duration(n.seconds), "" if n.kills is None else f"{n.kills:,}",
            "" if n.azurite is None else f"{n.azurite:,}",
            "" if n.xp is None else _menge(n.xp),
            "" if n.xp is None or not n.seconds else _menge(n.xp * 3600 / n.seconds),
            f"{n.spent:,}"), ((n.start, True), (n.start, False)), _knoten_tip(n.name, n.boss))))
    laufend = dl.running_node(data)
    if laufend is not None:
        level = monster_level(laufend.depth) if laufend.depth is not None else laufend.level
        zeilen.append((1, Row(laufend.at, (
            _uhr(laufend.at, datum), _knoten_text(laufend.note, boss_of(laufend.note)),
            "" if laufend.depth is None else str(laufend.depth), str(level) if level else "",
            "running", "", "", "", "", f"{laufend.cost:,}"),
            ((laufend.at, True), (laufend.at, False)),
            _knoten_tip(laufend.note, boss_of(laufend.note)))))
    for e in dl.events(data):
        if e.kind in (dl.ENTERED, dl.LEFT, dl.DEATH, dl.VENDOR):
            text = {dl.DEATH: "☠ Death", dl.VENDOR: f"Vendor · {e.note}"}.get(e.kind, e.kind)
            dauer = format_duration(e.seconds) if e.kind == dl.LEFT and e.seconds else ""
            zeilen.append((_RANG.get(e.kind, 2), Row(e.at, (
                _uhr(e.at, datum), text, "", "", dauer, "", "", "", "", ""))))
    return [z for _rang, z in sorted(zeilen, key=lambda rz: (rz[1].at, rz[0]))]


def export_events(path: str, events: list[dl.Event]) -> None:
    """CSV wie die übrigen Exporte (Semikolon, UTF-8-BOM), Zahlen roh."""
    with open(path, "w", encoding="utf-8-sig", newline="") as datei:
        schreiber = csv.writer(datei, delimiter=";")
        schreiber.writerow(["Time", "Event", "Monster level", "Seconds", "XP", "Sulphite",
                            "Depth", "Details"])
        for e in events:
            schreiber.writerow([e.at.strftime("%Y-%m-%d %H:%M:%S"), e.kind, e.level or "",
                                "" if e.seconds is None else round(e.seconds),
                                "" if e.xp is None else round(e.xp),
                                "" if e.sulphite is None else e.sulphite,
                                "" if e.depth is None else e.depth, e.note])


def parse_number(text: str) -> int | None:
    """"12,345", "12.345" oder "12345 " — leer und Unsinn sind ``None``."""
    ziffern = "".join(z for z in text if z not in " .,\u00a0'")
    return int(ziffern) if ziffern.isascii() and ziffern.isdigit() else None


def readings_from_screen(r: ScreenReading, at: datetime,
                         vorrat: Supplies = Supplies()) -> list[dl.Reading]:
    """Ein Bild kann zweierlei hergeben: den Stand und den Knoten unter der
    Maus. Getrennt, weil die Tiefe des Knotens nicht der Standort ist."""
    liste = []
    if r.sulphite is not None or r.depth is not None:
        liste.append(dl.Reading(at, r.sulphite, r.depth, r.level or 0, note=vorrat.text))
    if r.node_cost is not None:
        liste.append(dl.Reading(at, None, r.node_depth, r.node_level or 0, r.node_cost,
                                r.node_name))
    return liste


def describe_screen(r: ScreenReading) -> str:
    teile = []
    if r.sulphite is not None:
        teile.append(f"{r.sulphite:,} Sulphite")
    if r.depth is not None:
        teile.append(f"depth {r.depth}")
    if r.node_cost is not None:
        tiefe = f" at depth {r.node_depth}" if r.node_depth is not None else ""
        teile.append(f"{r.node_name or 'node'}{tiefe} for {r.node_cost:,} Sulphite")
    return ", ".join(teile)


# Je nachdem, ob ein gelber Weg zum Knoten führt; None: nicht zu erkennen.
_OHNE_KOSTEN = {True: "already visited", False: "no path to this node yet",
                None: "no cost shown: already visited, or no path to it yet"}


def notice_text(r: ScreenReading) -> tuple[str, bool]:
    """(Rückmeldung im Spiel, alles in Ordnung?). Sagt auch, was FEHLT: Nur so
    merkt man vor dem zweiten Klick, dass sich ein neuer Versuch lohnt."""
    zeilen = [f"✓ {r.sulphite:,} Sulphite" if r.sulphite is not None
              else "✗ your Sulphite was not read"]
    if r.node_cost is not None:
        if r.node_name:
            zeilen.append(r.node_name)
        tiefe = f"depth {r.node_depth} · " if r.node_depth is not None else ""
        zeilen.append(f"✓ {tiefe}costs {r.node_cost:,}")
        knoten = True
    else:
        # Tiefe ohne Kosten: ein Tooltip war da, nur nicht ganz lesbar.
        knoten = r.node_depth is None and r.node_level is None
        zeilen.append(_OHNE_KOSTEN[r.visited] if r.no_cost else
                      "no node under the mouse" if knoten else "✗ the cost was not read")
    return "\n".join(zeilen), r.sulphite is not None and knoten


# --- Fenster ------------------------------------------------------------- #

READING_HINT = ("The game tells no program how much Sulphite you have or how deep you are.\n"
                "The ring reads both from the screen; type them here when it can't.\n"
                "Two readings in the same trip give the Sulphite spent in between.")


class ReadingDialog(QDialog):
    """Sulphite und Tiefe von Hand, hinter "Add reading…" statt im Kopf des
    Fensters (Peter, 2026-12-21: "Eingabefelder ins Menü"): Seit der Ring
    beides liest, braucht es sie selten. Nicht modal, damit der Blick ins
    Spiel frei bleibt; bleibt bei Unsinn offen, das Feld markiert."""

    def __init__(self, parent: QWidget, eintragen: Callable[[], bool]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add reading")
        self._eintragen = eintragen
        self.sulphite_edit = QLineEdit()
        self.sulphite_edit.setPlaceholderText("e.g. 5,000")
        self.depth_edit = QLineEdit()
        self.depth_edit.setPlaceholderText("optional")
        felder = QFormLayout()
        felder.addRow("Sulphite:", self.sulphite_edit)
        felder.addRow("Depth:", self.depth_edit)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        self.ok_button = knoepfe.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_button.setText("Add")
        self.ok_button.clicked.connect(self._ok)
        knoepfe.rejected.connect(self.reject)
        for feld in (self.sulphite_edit, self.depth_edit):
            feld.returnPressed.connect(self._ok)
        hinweis = QLabel(READING_HINT)
        aufbau = QVBoxLayout(self)
        aufbau.addWidget(hinweis)
        aufbau.addLayout(felder)
        aufbau.addWidget(knoepfe)

    def open_here(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self.sulphite_edit.setFocus()
        self.sulphite_edit.selectAll()

    def _ok(self) -> None:
        if self._eintragen():
            self.accept()


class _Druck:
    """Ein Druck der Ring-Taste: sein Bild, was davon gelesen ist, und ob
    schon geklickt wurde. Eingetragen wird erst mit dem Klick — wer die
    Taste ohne Klick loslässt, hat keinen Knoten gewählt."""

    def __init__(self, stelle: QPoint) -> None:
        self.stelle = stelle
        self.klick: _Klick | None = None
        self.ergebnis: ScreenReading | Exception | None = None
        self.geklickt: datetime | None = None
        self.vorrat = Supplies()
        self.losgelassen = False        # der erste Klick ist vorbei


class _Klick(NamedTuple):
    """Was zum Bild eines Drucks gehört, bis es gelesen ist."""

    image: object                   # QImage, in Tests auch ein Platzhalter
    whole: bool                     # vom Ring: das ganze Fenster mit Knoten
    home: bool = False              # der Klick führte zurück ins Lager
    druck: object = None            # der Tastendruck, zu dem das Bild gehört


class DelveWindow(QDialog):
    _fertig = Signal(object, object, object, object)  # Zeitpunkt, Mausstelle, Ergebnis, _Klick

    def __init__(self, load: Callable[[], dl.DelveData],
                 add_reading: Callable[[dl.Reading], None],
                 remove_reading: Callable[[datetime, bool], None],
                 parent: QWidget | None = None,
                 grab: Callable[[bool], QImage | None] | None = None,
                 read: Callable[[QImage, bool], ScreenReading] | None = None,
                 hotkey: str = LEFT_OF_ONE,
                 save_hotkey: Callable[[str], None] | None = None,
                 send_kills: Callable[[], str] | None = None, kills_on: bool = False,
                 save_kills_on: Callable[[bool], None] | None = None,
                 character_level: Callable[[], int] = lambda: 0,
                 read_supplies: Callable[[QImage], Supplies] | None = None,
                 leads_home: Callable[[QImage], bool] = lambda bild: False,
                 keep: Callable[[QImage, list[str]], object] = lambda bild, fehlt: None,
                 league: Callable[[], str] = lambda: "",
                 league_lookup: Callable[[], Callable[[datetime], str]] | None = None,
                 level_lookup: Callable[[], Callable[[datetime], int]] | None = None,
                 maps: MapStore | None = None,
                 key_free: Callable[[], bool] = lambda: True) -> None:
        """``grab(ganz)`` nimmt ein Bild auf, die Ecke oder das ganze
        Spielfenster, ``None`` ohne Spiel; ``read(bild, ganz)`` liest es und
        läuft im Hintergrund. Fehlt ``grab``, gibt es weder Knopf noch
        Ring. ``send_kills()`` schickt einmal ``/kills`` und nennt den Grund,
        wenn nicht (§game_command). ``read_supplies(bild)`` liest Flares und
        Dynamit sofort beim Klick, ``leads_home(bild)`` sagt, ob er zurück ins
        Lager führt. ``keep(bild, fehlt)`` hebt ein Bild auf, auf dem etwas
        fehlte (§delve_ocr.keep_image), im Hintergrund. ``league()`` ist die Liga, in der gespielt wird, und
        ``league_lookup()`` liefert "Zeitpunkt → Liga": Gezeigt werden nur die
        Ausflüge dieser Liga, denn jede hat ihre eigene Mine.
        ``level_lookup()`` liefert "Zeitpunkt → Charakterlevel" aus der
        Client.txt (§dl.level_timeline). ``maps`` hält die Mini-Karte am rechten Rand, die aus den
        Bildern des Rings wächst (§delve_map); ohne ``grab`` bliebe sie leer und fehlt.
        ``key_free()`` ist falsch, solange die Taste woanders gebraucht wird
        (in Kingsmarch für Raulfs Liste, §4.84)."""
        super().__init__(parent)
        self.setWindowTitle("Delve")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMaximizeButtonHint
                            | Qt.WindowType.WindowMinimizeButtonHint)
        show_in_taskbar(self)
        # Liegt neben dem Spiel und ist dann nie aktiv (FALLSTRICKE #117).
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self._load, self._add, self._remove = load, add_reading, remove_reading
        self._grab, self._read, self._save_hotkey = grab, read, save_hotkey
        self._key_free = key_free
        self._send_kills, self._save_kills_on = send_kills, save_kills_on
        if grab is not None:
            self._in_arbeit = 0
            self._hinweis = ""              # wartet auf die Rückmeldung zum Bild
            self._warnung = ""
            self._warnung_vorrat = Supplies()
            self._warnung_strecke: tuple[int | None, int | None] = (None, None)
            self._kosten_offen = False       # wartet auf die Kosten der Strecke
            self._leser = ThreadPoolExecutor(1, thread_name_prefix="delve-read")
            self._fertig.connect(self._bild_fertig)
            self._notice = Notice()
            self._druck: _Druck | None = None
            self._ring = CursorRing(lambda: self._hotkey.held(),
                                    self._ring_geklickt,
                                    self._nach_dem_klick,
                                    self._taste_gedrueckt)
            self._antwort_fehlt = QTimer(self)
            self._antwort_fehlt.setSingleShot(True)
            self._antwort_fehlt.setInterval(KILLS_ANSWER_MS)
            self._antwort_fehlt.timeout.connect(self._keine_antwort)
            self._hotkey = GlobalHotkey(self._ring.start)
            self._wache = QTimer(self)
            self._wache.setInterval(300)
            self._wache.timeout.connect(self._taste_abgleichen)
        self._character_level = character_level
        self._read_supplies, self._leads_home, self._keep = read_supplies, leads_home, keep
        self._league, self._league_lookup = league, league_lookup
        self._level_lookup = level_lookup
        self._heimweg = False
        self._vorrat = Supplies()
        self._maps = maps if grab is not None else None
        self._data = dl.DelveData()
        self._events: list[dl.Event] = []

        self.trip_combo = QComboBox()
        self.trip_combo.currentIndexChanged.connect(self._zeigen)
        # Frühere Ligen bleiben ansehbar (Peter, 2026-12-25: "Bitte auch die
        # Delve-Daten aufheben"). Gespeichert war schon alles, nur zeigte
        # das Fenster allein die laufende Liga.
        self.league_combo = QComboBox()
        self.league_combo.setToolTip("Every league has its own mine. Earlier leagues stay here.")
        self.league_combo.currentIndexChanged.connect(lambda _i: self.refresh())
        self.reading_dialog = ReadingDialog(self, self._ablesung_eintragen)
        self.sulphite_edit = self.reading_dialog.sulphite_edit
        self.depth_edit = self.reading_dialog.depth_edit
        self.add_button = QPushButton("Add reading…")
        self.add_button.setToolTip("Type your Sulphite and depth by hand.\n\n" + READING_HINT)
        self.add_button.clicked.connect(self.reading_dialog.open_here)
        export = QPushButton("Export CSV…")
        export.clicked.connect(self._export)
        for knopf in (self.add_button, export):
            knopf.setAutoDefault(False)     # Enter in der Tabelle soll nichts öffnen

        self.all_events_check = QCheckBox("All events")
        self.all_events_check.setToolTip(
            "Every line the game log and the ring gave, one by one: loaded areas,\n"
            "XP, /kills, readings. Off: one line per node.")
        self.all_events_check.toggled.connect(lambda _an: self._zeigen())
        kopf = QHBoxLayout()
        self.league_label = QLabel("League:")
        kopf.addWidget(self.league_label)
        kopf.addWidget(self.league_combo)
        kopf.addWidget(QLabel("Show:"))
        kopf.addWidget(self.trip_combo, stretch=1)
        kopf.addWidget(self.all_events_check)
        kopf.addSpacing(16)
        kopf.addWidget(self.add_button)
        kopf.addWidget(export)

        self.trip_tiles, self.supply_tiles = TileRow(), TileRow()
        self.metric_combo = QComboBox()
        self.metric_combo.addItems([m.name for m in METRICS])
        self.metric_combo.currentIndexChanged.connect(self._graph_zeigen)
        kacheln = QHBoxLayout()
        kacheln.addWidget(self.trip_tiles)
        kacheln.addStretch(1)
        kacheln.addWidget(self.supply_tiles)
        zeile = QHBoxLayout()
        zeile.addStretch(1)
        zeile.addWidget(QLabel("Graph:"))
        zeile.addWidget(self.metric_combo)

        self.chart = BarChart()
        self.table = QTableWidget(0, 0)
        self._symbolschrift = QFont(self.table.font())
        self._symbolschrift.setFamilies([self._symbolschrift.family(), SYMBOL_FONT])
        # Unter "All events" beginnt die Spalte nie mit einem der Zeichen.
        self.table.setItemDelegateForColumn(1, SymbolDelegate(self.table))
        self._ansicht: tuple = ()
        self._rows: list[Row] = []
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._zeilen_menue)
        entf = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.table)
        entf.setContext(Qt.ShortcutContext.WidgetShortcut)
        entf.activated.connect(lambda: self._loeschen(self.table.currentRow()))

        teiler = QSplitter(Qt.Orientation.Vertical)
        teiler.addWidget(self.chart)
        teiler.addWidget(self.table)
        teiler.setStretchFactor(1, 1)
        teiler.setSizes([170, 330])
        ganz = QHBoxLayout(self)
        aufbau = QVBoxLayout()
        ganz.addLayout(aufbau, stretch=1)
        self.minimap = None
        if self._maps is not None:
            self.minimap = MineMapView()
            ganz.addWidget(self.minimap)
        self._inhalt = aufbau
        aufbau.addLayout(kopf)
        if grab is not None:
            aufbau.addLayout(self._lese_zeile(hotkey, kills_on))
        aufbau.addLayout(kacheln)
        aufbau.addLayout(zeile)
        aufbau.addWidget(teiler, stretch=1)
        self.refresh()
        self.resize(900, 600)
        if self.minimap is not None:
            self.resize(max(900, self._ohne_karte()) + self._karte_breite(), 600)

    # --- Vom Bildschirm lesen (§delve_ocr) ------------------------------- #

    def _lese_zeile(self, hotkey: str, kills_on: bool) -> QHBoxLayout:
        self.read_button = QPushButton("📷 Read from game")
        self.read_button.setAutoDefault(False)
        self.read_button.setToolTip(
            "Takes one picture of the top right corner of the game and reads your\n"
            "Sulphite, with the overlay map open (Tab) also your depth.\n"
            "The picture is never sent anywhere. Only if a number on it could not be\n"
            "read is it kept on this PC, in the log folder (the last 20).")
        self.read_button.clicked.connect(lambda: self.read_from_game())
        self.hotkey_combo = QComboBox()
        self.hotkey_combo.addItem("No key", "")
        self.hotkey_combo.addItem(key_label(LEFT_OF_ONE), LEFT_OF_ONE)
        if hotkey not in ("", LEFT_OF_ONE):
            self.hotkey_combo.addItem(key_label(hotkey), hotkey)
        self.hotkey_combo.addItem("Choose a key…", _WAEHLEN)
        self.hotkey_combo.setCurrentIndex(max(0, self.hotkey_combo.findData(hotkey)))
        self._vorige_taste = self.hotkey_combo.currentIndex()
        self.hotkey_combo.setToolTip(
            "Point at a node until the game shows its tooltip, then hold this key\n"
            "(it takes one picture) and double-click the node: the first click records\n"
            "the node, the second starts the delve. ? explains it step by step. Any key can be chosen;\n"
            "the game does not see it while the Delve window is open and Path of Exile\n"
            "is in front.")
        self.hotkey_combo.currentIndexChanged.connect(self._taste_gewaehlt)
        self.ring_help = QToolButton()
        self.ring_help.setText("?")
        self.ring_help.setToolTip("How to use the ring")
        self.ring_help.clicked.connect(self._ring_hilfe_zeigen)
        self._ring_hilfe: QMessageBox | None = None
        self.kills_check = QCheckBox("Also send /kills")
        self.kills_check.setToolTip(
            "The first click on the ring also types /kills into the game's chat, once\n"
            "per click. The table then shows the monsters killed since the last time.\n\n"
            "This is the only thing PoE-VIEW2 ever sends to the game. Do not use it\n"
            "while you are writing a message: the Enter would send it.")
        self.kills_check.setChecked(kills_on)
        self.kills_check.setVisible(self._send_kills is not None)
        self.kills_check.toggled.connect(
            lambda an: self._save_kills_on(an) if self._save_kills_on is not None else None)
        self.read_status = QLabel()
        self.key_frame = QFrame()
        self.key_frame.setObjectName("ringkey")
        dunkel = self.palette().color(QPalette.ColorRole.Window).lightnessF() < 0.5
        self.key_frame.setStyleSheet(f"#ringkey {{ border: 2px solid {KEY_FRAME_COLORS[dunkel]}; "
                                     "border-radius: 6px; }")
        rahmen = QHBoxLayout(self.key_frame)
        rahmen.setContentsMargins(8, 3, 8, 3)
        rahmen.addWidget(QLabel("Ring key:"))
        rahmen.addWidget(self.hotkey_combo)
        rahmen.addWidget(self.ring_help)
        rahmen.addSpacing(8)
        rahmen.addWidget(self.kills_check)
        zeile = QHBoxLayout()
        zeile.addWidget(self.read_button)
        zeile.addSpacing(12)
        zeile.addWidget(self.key_frame)
        zeile.addSpacing(12)
        zeile.addWidget(self.read_status, stretch=1)
        return zeile

    def _ring_hilfe_zeigen(self) -> None:
        """Nicht modal: Wer die Schritte beim Lesen ausprobiert, hat sie offen,
        und ein modales Fenster sperrte den Ring (Peter, 2026-12-20: "Da das
        aber modal ist funktioniert der Doppelklick nicht"). Bleibt über dem
        Spiel, damit sie beim Lesen zu sehen ist."""
        if self._ring_hilfe is None:
            self._ring_hilfe = QMessageBox(QMessageBox.Icon.Information, "The ring", RING_HELP,
                                           QMessageBox.StandardButton.Close, self)
            self._ring_hilfe.setWindowModality(Qt.WindowModality.NonModal)
            self._ring_hilfe.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self._ring_hilfe.show()
        self._ring_hilfe.raise_()

    def _taste_gedrueckt(self) -> None:
        """Die Ring-Taste ist unten: das EINE Bild dieses Drucks (Peter,
        2026-12-24: "ein Bild beim Hotkey"; GGG: "only once per manual key
        press"). Der Tooltip des Knotens steht schon, gedrückt erscheint
        keiner mehr — die Maus wandert also nicht. Den Vorrat gibt es
        sofort, die Kosten der Strecke nach 0,7–0,9 s, meist vor dem Klick."""
        self._warnung, self._kosten_offen = "", False
        self._vorrat, self._heimweg = Supplies(), False
        self._druck = _Druck(QCursor.pos())
        self.read_from_game(whole=True)
        v = self._druck.vorrat = self._vorrat
        if self._heimweg or (v.flares is None and v.dynamite is None):
            self._ring.set_badge(None)
            return
        if v.short and too_short(v, _MAX_FEHLEND):
            self._warnen(v, None, None)
            self._ring.set_blocked(True)
        elif v.short:
            # Fehlt nur wenig: Ob das reicht, entscheiden die Kosten.
            self._kosten_offen = True
        self._ring.set_badge(supply_badge_html(v, None, self._kosten_offen))

    def _ring_geklickt(self) -> bool:
        """Der erste Klick nimmt kein Bild mehr, er entscheidet mit dem vom
        Druck. Wahr hält auf: Der Vorrat reicht nicht für diese Strecke.
        Auch unterwegs (Peter, 2026-12-20: "Ich bin mit fast leeren Flares
        losgerannt") — auffüllen geht nur in der Basis, aber umkehren eben
        auch noch. Genau dieser Klick, "Visit: Mine Encampment", ist frei."""
        druck = self._druck
        if druck is None or druck.klick is None:
            return False
        druck.geklickt = datetime.now().replace(microsecond=0)
        halten = False
        if self._vorrat.short and not self._heimweg:
            if self._kosten_offen:
                # Die Kosten sind noch nicht gelesen: halten, ohne rot zu
                # werden, bis ``_kosten_entscheiden`` loslässt oder warnt.
                self._ring.wait()
                halten = True
            elif self._warnung:
                halten = True
        if halten and self._warnung and druck.ergebnis is None:
            self._melden("", False, druck.stelle)
        # Eingetragen wird erst nach dem Loslassen (``_nach_dem_klick``): Das
        # baut das ganze Fenster neu, und mitten im Klick dauerte das so
        # lange, dass der Ring zu spät verschwand und der zweite Klick auf
        # ihm statt im Spiel landete (Peter, 2026-12-24: "Der Doppelklick
        # funktioniert nicht mehr").
        return halten

    def _nach_dem_klick(self) -> None:
        """Der erste Klick ist losgelassen, der Ring weg (oder rot stehen
        geblieben): /kills schicken, dann eintragen — außerhalb des
        Maus-Ereignisses, damit nichts den zweiten Klick aufhält."""
        self._kills_schicken()
        druck = self._druck
        if druck is None or druck.geklickt is None:
            return
        druck.losgelassen = True
        if druck.ergebnis is not None:
            QTimer.singleShot(0, self, lambda d=druck: self._druck_eintragen(d))

    def _druck_eintragen(self, druck: "_Druck") -> None:
        if druck is self._druck:
            self._druck = None
        self._bild_gelesen(druck.geklickt, druck.stelle, druck.ergebnis, druck.klick, druck.vorrat)

    def _warnen(self, vorrat: Supplies, kosten: int | None, tiefe: int | None) -> None:
        fehlt = too_short(vorrat, allowed_missing(kosten, tiefe))
        art = trip_kind(kosten, tiefe)
        strecke = f" for a {art[0]} trip ({kosten} Sulphite)" if art else ""
        self._warnung = f"✗ Not restocked: {fehlt}{strecke}\nClick the node again to go anyway"
        self._warnung_vorrat, self._warnung_strecke = vorrat, (kosten, tiefe)

    def _kosten_entscheiden(self, kosten: int | None, tiefe: int | None = None) -> None:
        """Die Kosten sind gelesen (oder nicht): vor dem Klick das Schild und
        die Farbe des Rings setzen, nach dem Klick durchlassen oder warnen.
        Hat der Nutzer schon ein zweites Mal geklickt, ist es entschieden."""
        if self._vorrat.short and not self._heimweg:
            self._ring.set_badge(supply_badge_html(self._vorrat, kosten, False, tiefe))
        if not self._kosten_offen:
            return
        self._kosten_offen = False
        zu_wenig = bool(too_short(self._vorrat, allowed_missing(kosten, tiefe)))
        if zu_wenig:
            self._warnen(self._vorrat, kosten, tiefe)
        geklickt = self._druck is not None and self._druck.geklickt is not None
        if not geklickt:
            self._ring.set_blocked(zu_wenig)
            return
        if not self._ring.holding():
            # Schon ein zweites Mal geklickt, solange der Ring noch las: Er
            # hat beide Klicks genommen, das Spiel keinen. Der Hinweis muss
            # das zeigen, rot (Peter, 2026-12-24: "Die Delve-Info wurde
            # gerade mit grünem Rahmen angezeigt, obwohl der Start durch
            # fehlen von Explosives verhindert wurde").
            if not zu_wenig:
                self._hinweis = "The ring was still reading — click the node again to start."
            return
        if zu_wenig:
            self._ring.confirm_hold()
        else:
            self._ring.release()

    def _vorrat_lesen(self, bild: QImage) -> None:
        """Ein Fehler hier darf die Ablesung nicht kosten. Ob der Klick heim
        führt, bei jedem Klick: Dann fehlt auf dem Bild zu Recht der Knoten,
        und es muss nicht aufgehoben werden (2026-12-21, ein Bild von 5 MB je
        Heimweg). Kostet nichts, solange die Maus nicht auf der Kachel steht."""
        try:
            self._heimweg = self._leads_home(bild)
        except Exception:  # noqa: BLE001 — siehe Docstring
            log.exception("Delve: Heimweg nicht erkannt")
        if self._read_supplies is None:
            return
        try:
            self._vorrat = self._read_supplies(bild)
        except Exception:  # noqa: BLE001 — siehe Docstring
            log.exception("Delve: Vorrat nicht gelesen")

    def read_from_game(self, whole: bool = False) -> None:
        """EIN Bild, ausgelöst vom Knopf (nur die Ecke) oder vom Klick auf den
        Ring (``whole``, mit dem Knoten) — nie von selbst. Aufgenommen wird
        sofort, gelesen im Hintergrund: Der zweite Klick folgt gleich, und
        bis dahin darf nichts stocken."""
        if self._grab is None:
            return
        stelle = QCursor.pos() if whole else None
        jetzt = datetime.now().replace(microsecond=0)
        try:
            bild = self._grab(whole)
        except Exception as fehler:  # noqa: BLE001 — die Eingabefelder bleiben ja
            self._bild_gelesen(jetzt, stelle, fehler)
            return
        if bild is None:
            self._melden("The game window is not open.", False, stelle)
            return
        if whole:
            self._vorrat_lesen(bild)
        druck = self._druck if whole else None
        klick = _Klick(bild, whole, whole and self._heimweg, druck)
        if druck is not None:
            druck.klick = klick
        self._in_arbeit += 1
        self._leser.submit(self._im_hintergrund, jetzt, stelle, klick)

    def _im_hintergrund(self, jetzt: datetime, stelle: QPoint | None, klick: "_Klick") -> None:
        try:
            ergebnis = self._read(klick.image, klick.whole)
        except Exception as fehler:  # noqa: BLE001 — gemeldet wird im Qt-Thread
            ergebnis = fehler
        self._fertig.emit(jetzt, stelle, ergebnis, klick)

    def _bild_fertig(self, jetzt: datetime, stelle: QPoint | None, ergebnis,
                     klick: "_Klick") -> None:
        self._in_arbeit -= 1
        druck = klick.druck
        if druck is None:
            self._bild_gelesen(jetzt, stelle, ergebnis, klick)
            return
        if druck is not self._druck:
            # Ein älterer Druck. Angeklickt: eintragen, ohne den laufenden
            # anzufassen; sonst war es keiner — verworfen.
            druck.ergebnis = ergebnis
            if druck.losgelassen:
                self._druck_eintragen(druck)
            return
        druck.ergebnis = ergebnis
        if isinstance(ergebnis, Exception):
            self._kosten_entscheiden(None)
        else:
            self._kosten_entscheiden(ergebnis.node_cost, ergebnis.node_depth)
        # Erst nach dem Loslassen des Klicks — kommt das Bild dazwischen,
        # trägt ``_nach_dem_klick`` es ein.
        if druck.losgelassen:
            self._druck_eintragen(druck)

    def _bild_gelesen(self, jetzt: datetime, stelle: QPoint | None,
                      ergebnis: ScreenReading | Exception, klick: "_Klick | None" = None,
                      vorrat: Supplies | None = None) -> None:
        if isinstance(ergebnis, Exception):
            log.error("Delve: Lesen vom Bildschirm fehlgeschlagen", exc_info=ergebnis)
            self._melden("Text recognition failed, please type the numbers in.", False, stelle)
            return
        karte_fehlt = False
        if self._maps is not None and ergebnis.chart is not None:
            if self._maps.add(ergebnis.chart):
                self._karte_zeigen()
            else:
                karte_fehlt = True
        if klick is not None:
            self._aufheben(ergebnis, klick, karte_fehlt)
        if vorrat is None:
            vorrat = self._vorrat if stelle is not None else Supplies()
        ablesungen = readings_from_screen(ergebnis, jetzt, vorrat)
        if not ablesungen:
            self._melden(f"{jetzt:%H:%M:%S}: no numbers found. Are you in the mine, "
                         "with nothing covering the top right?", False, stelle,
                         "Nothing read — press the key again")
            return
        for ablesung in ablesungen:
            self._add(ablesung)
        text, gut = notice_text(ergebnis)
        lang = f"{jetzt:%H:%M:%S}: {describe_screen(ergebnis)}"
        if vorrat.text:
            text, lang = f"{text}\n{vorrat.text}", f"{lang} · {vorrat.text}"
        self._melden(lang, gut, stelle, text)
        self.refresh()

    def _aufheben(self, ergebnis: ScreenReading, klick: "_Klick", karte_fehlt: bool) -> None:
        """Das Bild aufheben, wenn etwas fehlte, damit sich der Grund finden
        lässt. Beim Heimweg fehlt der Knoten zu Recht. Die Karte zählt nur bei
        einem Knoten: Am 2026-12-21 kam ein Klick auf Tiefe 2 nicht hinein,
        und das Bild war weg, weil alle Zahlen gelesen waren."""
        fehlt = ergebnis.missing(klick.whole)
        if klick.home:
            fehlt = [f for f in fehlt if not f.startswith("node_")]
        elif (klick.whole and self._maps is not None and ergebnis.node_depth is not None
              and (karte_fehlt or ergebnis.chart is None)):
            fehlt.append("map")
        # Nur eins von Flares und Dynamit gelesen: Die Karte war offen, das
        # andere ging verloren (Peter, 2026-12-24, nach dem Kauf eines
        # vierten Dynamit-Platzes: "eine Anzeige neben dem Ring gibt es nicht
        # mehr für Dynamite"). Mit dem Bild lässt sich der Grund finden.
        vorrat = klick.druck.vorrat if isinstance(klick.druck, _Druck) else None
        if vorrat is not None and (vorrat.flares is None) != (vorrat.dynamite is None):
            fehlt.append("flares" if vorrat.flares is None else "dynamite")
        if fehlt:
            self._leser.submit(self._keep, klick.image, fehlt)

    def _melden(self, text: str, gut: bool, stelle: QPoint | None, kurz: str = "") -> None:
        """In die Statuszeile, nach einem Klick auf den Ring auch ins Spiel."""
        if self._hinweis:
            text, kurz = (f"{t}\n{self._hinweis}".strip() for t in (text, kurz or text))
            self._hinweis, gut = "", False
        html = None
        if self._warnung:
            # Bleibt oben stehen, auch wenn gleich das Gelesene dazukommt.
            rest = (kurz or text).strip()
            html = restock_html(self._warnung_vorrat, rest, *self._warnung_strecke)
            kurz, gut = f"{self._warnung}\n{rest}".strip(), False
        self.read_status.setText(text)
        if stelle is not None:
            self._notice.pop(kurz or text, gut, stelle,
                             WARNING_MS if self._warnung else NOTICE_MS, html)

    def _kills_schicken(self) -> None:
        """Nach dem ersten Klick auf den Ring, nie von selbst: Die Aufnahme
        ist dann schon gemacht, der Chat kommt nicht mehr mit aufs Bild."""
        if self._send_kills is None or not self.kills_check.isChecked():
            return
        if grund := self._send_kills():
            self._hinweis = f"/kills was not sent: {grund}."
            if not self._in_arbeit:         # sonst steht es gleich mit dabei
                self._melden("", False, QCursor.pos())
            return
        self._antwort_fehlt.start()

    def counts_kills(self) -> bool:
        """Ob der Klick auf den Ring gerade ``/kills`` schicken würde."""
        return bool(self._grab is not None and self._send_kills is not None and self.isVisible()
                    and self.kills_check.isChecked() and self.hotkey_combo.currentData())

    def kills_answered(self) -> None:
        """Das Spiel hat einen Stand ins Log geschrieben (§MainWindow)."""
        if self._grab is not None:
            self._antwort_fehlt.stop()

    def _keine_antwort(self) -> None:
        self._melden("No answer to /kills. Was the chat already open?", False, QCursor.pos())

    # Die Taste gehört uns nur, während gespielt wird (§game_is_foreground).

    def _taste_fragen(self) -> str:
        """Eigene Methode, damit Tests nicht auf einen Tastendruck warten."""
        dialog = KeyDialog(self)
        return dialog.chosen if dialog.exec() else ""

    def _taste_gewaehlt(self) -> None:
        if self.hotkey_combo.currentData() == _WAEHLEN:
            neu = self._taste_fragen()
            self.hotkey_combo.blockSignals(True)
            if not neu:
                self.hotkey_combo.setCurrentIndex(self._vorige_taste)
                self.hotkey_combo.blockSignals(False)
                return
            # Höchstens eine frei gewählte steht in der Liste, vor "Choose".
            waehlen = self.hotkey_combo.findData(_WAEHLEN)
            if waehlen > 2:
                self.hotkey_combo.removeItem(2)
                waehlen -= 1
            self.hotkey_combo.insertItem(waehlen, key_label(neu), neu)
            self.hotkey_combo.setCurrentIndex(waehlen)
            self.hotkey_combo.blockSignals(False)
        self._vorige_taste = self.hotkey_combo.currentIndex()
        name = self.hotkey_combo.currentData()
        if self._save_hotkey is not None:
            self._save_hotkey(name)
        self._hotkey.unregister()
        self.read_status.clear()
        if name and not self._hotkey.register(name):      # gleich sagen, nicht erst im Spiel
            self.read_status.setText(f"{key_label(name)} is already used by another program.")
        self._taste_abgleichen()

    def _taste_abgleichen(self) -> None:
        name = self.hotkey_combo.currentData()
        soll = bool(name) and self.isVisible() and game_is_foreground() and self._key_free()
        if soll and not self._hotkey.active:
            self._hotkey.register(name)
        elif not soll and self._hotkey.active:
            self._hotkey.unregister()

    def showEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        super().showEvent(event)
        if self._grab is not None:
            self._taste_abgleichen()
            self._wache.start()

    def hideEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        """Schließen UND Minimieren über den Kopf: ``spontaneous`` ist nur das
        Minimieren — dann bleibt die Taste, man spielt ja gerade."""
        if not event.spontaneous() and self._grab is not None:
            self._wache.stop()
            self._hotkey.unregister()
            self._ring.stop()
            self._druck = None
            self._antwort_fehlt.stop()
            self._notice.hide()
        super().hideEvent(event)

    def _spaltenbreiten(self, muster: tuple[str, ...]) -> None:
        """Nach Inhalt, mindestens aber für einen typischen Wert: Beim ersten
        Öffnen gibt es weder XP noch Ablesungen, und die Spalten blieben
        danach zu schmal. Nur beim Wechsel der Ansicht — wer sie zieht,
        behält seine Breite."""
        self.table.resizeColumnsToContents()
        rand = self.table.fontMetrics().horizontalAdvance("000")
        for spalte, text in enumerate(muster):
            self.table.setColumnWidth(spalte, max(
                self.table.columnWidth(spalte),
                self.table.fontMetrics().horizontalAdvance(text) + rand))

    # --- Daten ----------------------------------------------------------- #

    def refresh(self) -> None:
        """Frisch laden; Auswahl, Markierung und Scrollposition bleiben."""
        self._data = self._load()
        if self._level_lookup is not None:
            self._data.level_at = self._level_lookup()
        liga = self._ligen_fuellen()
        if liga and self._league_lookup is not None:
            self._data = dl.of_league(self._data, liga, self._league_lookup())
        gewaehlt = self.trip_combo.currentData() or _LATEST
        self.trip_combo.blockSignals(True)
        self.trip_combo.clear()
        # "Latest trip" folgt dem jüngsten Ausflug — beim Spielen soll
        # niemand umschalten müssen.
        self.trip_combo.addItem("Latest trip", _LATEST)
        anzahl = len(self._data.trips)
        self.trip_combo.addItem(f"All {anzahl} {'trip' if anzahl == 1 else 'trips'}"
                                + (f" in {liga}" if liga else ""), _ALL)
        for trip in reversed(self._data.trips):
            self.trip_combo.addItem(trip_label(trip), trip.started.isoformat())
        self.trip_combo.setCurrentIndex(max(0, self.trip_combo.findData(gewaehlt)))
        self.trip_combo.blockSignals(False)
        # Nur mit Lese-Knopf: Ohne ihn liest niemand den Vorrat.
        self.supply_tiles.show_tiles(supply_tiles(self._data.readings, datetime.now())
                                     if self._grab is not None else [])
        self._zeigen()

    def _ligen_fuellen(self) -> str:
        """Die Liga-Auswahl neu füllen: oben die, in der gespielt wird
        (folgt ihr), darunter jede frühere mit Ausflügen, jüngste zuerst.
        Gibt die gezeigte Liga zurück."""
        jetzt = self._league()
        frueher: list[str] = []
        if self._league_lookup is not None:
            liga_von = self._league_lookup()
            for trip in sorted(self._data.trips, key=lambda t: t.started, reverse=True):
                name = dl.league_of_trip(trip, liga_von) if trip.ended else ""
                if name and name != jetzt and name not in frueher:
                    frueher.append(name)
        gewaehlt = self.league_combo.currentData() or _PLAYING
        self.league_combo.blockSignals(True)
        self.league_combo.clear()
        self.league_combo.addItem(jetzt or "All leagues", _PLAYING)
        for name in frueher:
            self.league_combo.addItem("Unknown league" if name == UNKNOWN else name, name)
        self.league_combo.setCurrentIndex(max(0, self.league_combo.findData(gewaehlt)))
        self.league_combo.blockSignals(False)
        mehrere = self.league_combo.count() > 1
        self.league_combo.setVisible(mehrere)
        self.league_label.setVisible(mehrere)
        return self.shown_league()

    def shown_league(self) -> str:
        """Die gezeigte Liga; leer, wenn alle gezeigt werden."""
        wahl = self.league_combo.currentData()
        return self._league() if wahl in (None, _PLAYING) else wahl

    def _auswahl(self) -> dl.DelveData:
        """Die Daten der Auswahl — alle oder ein Ausflug."""
        wahl = self.trip_combo.currentData()
        if wahl == _ALL or not self._data.trips:
            return self._data
        trip = (self._data.trips[-1] if wahl in (None, _LATEST) else
                next((t for t in self._data.trips if t.started.isoformat() == wahl),
                     self._data.trips[-1]))
        return dl.only_trip(self._data, trip)

    def _zeigen(self) -> None:
        data = self._auswahl()
        self.trip_tiles.show_tiles(trip_tiles(data, self._stufe()))
        self._graph_zeigen()
        self._karte_zeigen()
        # Jüngstes oben: Beim Beobachten interessiert, was gerade passiert.
        self._events = list(reversed(dl.events(data)))
        if self.all_events_check.isChecked():
            spalten, zahlen = COLUMNS, _NUMBERS
            muster = ("2026-12-18 15:51:00", dl.ENTERED, "", "1:02:05", "-88,888,888",
                      "-888.8M", "88,888", "888")
            self._rows = [Row(e.at, row_texts(e), ((e.at, e.kind == dl.NODE),)
                              if e.kind in (dl.READING, dl.NODE) else ())
                          for e in self._events]
        else:
            spalten, zahlen = NODE_COLUMNS, _NODE_NUMBERS
            alle = self.trip_combo.currentData() == _ALL
            muster = ("2026-12-18 15:51" if alle else "88:88:88",
                      "⚔◆ Azurite Fissure, Fungal Caverns · boss: Rogue Exiles", "888", "88",
                      "1:02:05", "8,888", "8,888", "-888.8M", "-888.8M", "8,888")
            self._rows = list(reversed(node_rows(data, alle)))
        neu = (spalten, muster) != self._ansicht
        if neu:
            self._ansicht = (spalten, muster)
            self.table.setRowCount(0)
            self.table.setColumnCount(len(spalten))
            self.table.setHorizontalHeaderLabels(spalten)
            # Den Platz bekommt der Name des Knotens, in den Rohdaten die
            # Details am Ende.
            kopf = self.table.horizontalHeader()
            kopf.setStretchLastSection(spalten is COLUMNS)
            if spalten is NODE_COLUMNS:
                kopf.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            # Qt behält die Kopfzellen beim Umbenennen, also auch ihr Tooltip.
            self.table.horizontalHeaderItem(1).setToolTip(
                NODE_LEGEND if spalten is NODE_COLUMNS else "")
        balken = self.table.verticalScrollBar()
        scroll = balken.value()
        self.table.setRowCount(len(self._rows))
        for zeile, row in enumerate(self._rows):
            for spalte, text in enumerate(row.texts):
                zelle = QTableWidgetItem(text)
                if spalte in zahlen:
                    zelle.setTextAlignment(Qt.AlignmentFlag.AlignRight
                                           | Qt.AlignmentFlag.AlignVCenter)
                elif spalte == 1 and spalten is NODE_COLUMNS:
                    zelle.setFont(self._symbolschrift)
                    zelle.setToolTip(row.tip)
                self.table.setItem(zeile, spalte, zelle)
        if neu:
            self._spaltenbreiten(muster)
        balken.setValue(scroll)

    def _stufe(self) -> int:
        """Der Charakterlevel. Nach dem Programmstart kennt ihn das Hauptfenster
        erst, wenn GGG Erfahrung liefert (Peter, 2026-12-20: "Der grüne
        Bereich in der Minimap fehlt gerade"); bis dahin der aus den
        jüngsten Delve-XP: Das ist der Charakter, der zuletzt in der Mine war."""
        return self._character_level() or next(
            (x.character_level for x in sorted(self._data.xp, key=lambda x: x.at, reverse=True)
             if x.character_level), 0)

    def _karte_zeigen(self) -> None:
        if self.minimap is not None:
            liga = self.shown_league()
            self.minimap.image_league = liga
            self.minimap.set_map(self._maps.load(liga), self._stufe())

    def resizeEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        """Im schmalen Fenster geht die Tabelle vor."""
        super().resizeEvent(event)
        self._karte_passt()

    def _karte_passt(self) -> None:
        if self.minimap is None:
            return
        # Von Hand: Das Layout rechnete die Leiste mit, und das Fenster würde
        # nie schmal genug, um sie auszublenden.
        rand = self.layout().contentsMargins()
        self.setMinimumSize(self._ohne_karte(),
                            self._inhalt.minimumSize().height() + rand.top() + rand.bottom())
        self.minimap.setVisible(self.width() >= self._ohne_karte() + self._karte_breite())

    def _ohne_karte(self) -> int:
        """So breit muss das Fenster ohne die Mini-Karte mindestens sein."""
        rand = self.layout().contentsMargins()
        return self._inhalt.minimumSize().width() + rand.left() + rand.right()

    def _karte_breite(self) -> int:
        return self.layout().spacing() + self.minimap.width()

    def _graph_zeigen(self) -> None:
        m = METRICS[max(0, self.metric_combo.currentIndex())]
        self.chart.image_parts = ("delve", m.name, self.shown_league())
        self.chart.set_bars(m.build(self._data if m.all_trips else self._auswahl()), m.fmt,
                            m.empty, best_range(self._stufe()), m.is_depth, self._stufe())

    # --- Ablesungen ------------------------------------------------------ #

    def _ablesung_eintragen(self) -> bool:
        """Wahr, wenn eingetragen; dann schließt der Dialog."""
        sulphite = parse_number(self.sulphite_edit.text())
        tiefe = parse_number(self.depth_edit.text())
        for feld, wert in ((self.sulphite_edit, sulphite), (self.depth_edit, tiefe)):
            if feld.text().strip() and wert is None:
                feld.setFocus()
                feld.selectAll()
                return False                # nichts halb eintragen
        if sulphite is None and tiefe is None:
            self.sulphite_edit.setFocus()
            return False
        self._add(dl.Reading(datetime.now().replace(microsecond=0), sulphite, tiefe))
        self.sulphite_edit.clear()
        self.depth_edit.clear()
        self.refresh()
        return True

    def _loeschen(self, zeile: int) -> None:
        if self._ist_ablesung(zeile):
            for at, knoten in self._rows[zeile].remove:
                self._remove(at, knoten)
            self.refresh()

    def _ist_ablesung(self, zeile: int) -> bool:
        return 0 <= zeile < len(self._rows) and bool(self._rows[zeile].remove)

    def _zeilen_menue(self, pos) -> None:
        zeile = self.table.rowAt(pos.y())
        if not self._ist_ablesung(zeile):
            return
        menue = QMenu(self.table)
        menue.addAction("✕ Remove this node" if self._ansicht[0] is NODE_COLUMNS
                        else "✕ Remove this reading").triggered.connect(lambda: self._loeschen(zeile))
        menue.exec(self.table.viewport().mapToGlobal(pos))

    def _export(self) -> None:
        pfad, _ = QFileDialog.getSaveFileName(self, "Export Delve data as CSV",
                                              str(Path.home() / "delve.csv"), "CSV files (*.csv)")
        if not pfad:
            return
        try:
            export_events(pfad, list(reversed(self._events)))
        except OSError as fehler:
            QMessageBox.warning(self, "Export failed", str(fehler))
