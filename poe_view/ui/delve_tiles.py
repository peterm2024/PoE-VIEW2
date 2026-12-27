"""Die Kacheln oben im Delve-Fenster: was der Ausflug ergab, und der
zuletzt gelesene Vorrat.

Peter, 2026-12-20: "ja, mach die Kopfzeile mit Kacheln". Vorher standen
beide als Textzeilen da ("3 areas · 22:29 in the mine · 0 deaths · …"), und
ein leerer Flare-Vorrat ging darin unter. Inhalt und Stufe kommen aus
reinen Funktionen (``trip_tiles``, ``supply_tiles``), das Widget zeigt
nur an."""

from __future__ import annotations

import re
from datetime import datetime
from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from poe_view.services import delve_log as dl
from poe_view.services.delve_depth import best_range
from poe_view.services.duration_text import format_duration
from poe_view.ui.theme import blend
from poe_view.ui.xp_graph import axis_label

OK, WARN, BAD = "", "warn", "bad"
# Schrift der Warnstufen, je (dunkles Windows?). Gerechnet gegen den Grund
# der Kachel (palette(base)), mindestens 4,5 : 1 (§4.73).
TONE_COLORS = {True: {WARN: "#e6c35c", BAD: "#ff8a7a"},
               False: {WARN: "#7a5a00", BAD: "#b3261e"}}


class Tile(NamedTuple):
    value: str
    caption: str
    tone: str = OK
    tip: str = ""


def _spanne(von: int, bis: int) -> str:
    return str(von) if von == bis else f"{von}–{bis}"


def trip_tiles(data: dl.DelveData, character_level: int = 0) -> list[Tile]:
    """Was die Auswahl zusammen ergibt; der Schnitt je Sulphite nur über
    Knoten, deren XP schon da sind."""
    if not data.trips:
        return [Tile("–", "no Delve trips in the game log yet")]
    abschnitte = sum(len(t.delved) for t in data.trips)
    sekunden = sum((t.ended - t.started).total_seconds() for t in data.trips if t.ended)
    kacheln = [Tile(format_duration(sekunden) if sekunden else "–",
                    f"in the mine · {abschnitte} {'area' if abschnitte == 1 else 'areas'}",
                    tip="From entering the mine to leaving it, finished trips only.\n"
                        "An area is a loading screen, not a node.")]
    if data.xp:
        xp, zeit = sum(x.gain for x in data.xp), sum(x.seconds for x in data.xp)
        kacheln.append(Tile(f"{axis_label(xp * 3600 / zeit)}/h" if zeit else "–",
                            f"XP · {axis_label(xp)} in total",
                            tip="Recorded while PoE-VIEW2 was running."))
    knoten = dl.nodes(data)
    if knoten:
        mit_xp = [n for n in knoten if n.xp is not None]
        je = (f" · {axis_label(sum(n.xp for n in mit_xp) / sum(n.spent for n in mit_xp))} "
              "XP each" if mit_xp else "")
        kacheln.append(Tile(f"{sum(n.spent for n in knoten):,}", f"Sulphite spent{je}"))
    tode = sum(len(t.deaths) for t in data.trips)
    kacheln.append(Tile(str(tode), "death" if tode == 1 else "deaths", BAD if tode else OK))
    bereich = best_range(character_level)
    if bereich is not None:
        kacheln.append(Tile(_spanne(*bereich), f"best depth for level {character_level}",
                            tip="XP per monster after the level penalty, against its life.\n"
                                "It does not know your build."))
    return kacheln


_VORRAT = re.compile(r"(flares|dynamite) (\d+)/(\d+)")


def _stufe(da: int, voll: int) -> str:
    """Unter der Hälfte rot, sonst bis voll gelb (Peter, 2026-12-20: "Ich bin
    mit fast leeren Flares losgerannt")."""
    return OK if da >= voll else BAD if da * 2 < voll else WARN


def supply_tiles(readings: list[dl.Reading], now: datetime) -> list[Tile]:
    """Der jüngste gelesene Vorrat, immer aus EINER Ablesung: Gemischt stünde
    eine alte Zahl neben neuen, ohne dass man es sieht."""
    r = next((r for r in sorted(readings, key=lambda r: r.at, reverse=True)
              if r.note and not r.is_node), None)
    if r is None:
        return []
    wann = f"{r.at:%H:%M}" if r.at.date() == now.date() else f"{r.at:%Y-%m-%d %H:%M}"
    tip = (f"Read from the game at your click on the ring, {wann}. Path of Exile\n"
           "tells no program when these numbers change in between.")
    kacheln = []
    if r.sulphite is not None:
        kacheln.append(Tile(f"{r.sulphite:,}", f"Sulphite · {wann}", tip=tip))
    azurite = re.search(r"Azurite ([\d,]+)", r.note)
    if azurite:
        kacheln.append(Tile(azurite.group(1), "Azurite", tip=tip))
    for name, da, voll in _VORRAT.findall(r.note):
        kacheln.append(Tile(f"{da}/{voll}", name, _stufe(int(da), int(voll)), tip))
    return kacheln


class TileRow(QWidget):
    """Eine Reihe Kacheln, die ``show`` jedes Mal neu füllt."""

    def __init__(self) -> None:
        super().__init__()
        self._aufbau = QHBoxLayout(self)
        self._aufbau.setContentsMargins(0, 0, 0, 0)
        self._aufbau.setSpacing(6)
        self.tiles: list[Tile] = []
        self.hide()                     # bis es etwas zu zeigen gibt

    def show_tiles(self, kacheln: list[Tile]) -> None:
        if kacheln == self.tiles:
            return
        self.tiles = kacheln
        while self._aufbau.count():
            alt = self._aufbau.takeAt(0).widget()
            alt.hide()                  # sofort weg, gelöscht wird später
            alt.deleteLater()
        for k in kacheln:
            self._aufbau.addWidget(self._kachel(k))
        self.setVisible(bool(kacheln))

    def _kachel(self, k: Tile) -> QFrame:
        rahmen = QFrame()
        rahmen.setObjectName("tile")
        rahmen.setStyleSheet("#tile { background: palette(base); border-radius: 6px; }")
        rahmen.setToolTip(k.tip)
        innen = QVBoxLayout(rahmen)
        innen.setContentsMargins(10, 4, 10, 5)
        innen.setSpacing(0)
        wert, unter = QLabel(k.value), QLabel(k.caption)
        wert.setObjectName("value")
        schrift = wert.font()
        schrift.setPointSizeF(schrift.pointSizeF() * 1.45)
        schrift.setBold(True)
        wert.setFont(schrift)
        palette = self.palette()
        dunkel = palette.color(QPalette.ColorRole.Window).lightnessF() < 0.5
        if k.tone:
            wert.setStyleSheet(f"color: {TONE_COLORS[dunkel][k.tone]};")
        grau = blend(palette.color(QPalette.ColorRole.Text),
                     palette.color(QPalette.ColorRole.Base), 0.35)
        unter.setStyleSheet(f"color: {grau.name()};")
        for label in (wert, unter):
            label.setAlignment(Qt.AlignmentFlag.AlignLeft)
            innen.addWidget(label)
        return rahmen
