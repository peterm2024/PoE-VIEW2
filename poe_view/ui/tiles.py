"""Eine Reihe Kacheln: große Zahl, darunter was sie bedeutet.

Aus dem Delve-Fenster (Peter, 2026-12-20: "ja, mach die Kopfzeile mit
Kacheln"), seit 2026-12-27 hier, weil Kingsmarch dieselben benutzt und ein
Modul nichts aus einem anderen holen darf.
"""

from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from poe_view.ui.theme import blend

TILE_OK, TILE_GOOD, TILE_WARN, TILE_BAD = "", "good", "warn", "bad"
# Schrift der Stufen, je (dunkles Windows?). Gerechnet gegen den Grund der
# Kachel und der Tabelle (palette(base)), mindestens 4,5 : 1.
TONE_COLORS = {True: {TILE_GOOD: "#8fcf7c", TILE_WARN: "#e6c35c", TILE_BAD: "#ff8a7a"},
               False: {TILE_GOOD: "#2f6b1f", TILE_WARN: "#7a5a00", TILE_BAD: "#b3261e"}}


class Tile(NamedTuple):
    value: str
    caption: str
    tone: str = TILE_OK
    tip: str = ""


def tone_color(widget: QWidget, tone: str) -> str:
    """Die Schriftfarbe einer Stufe auf dem Grund dieses Widgets."""
    dunkel = widget.palette().color(QPalette.ColorRole.Window).lightnessF() < 0.5
    return TONE_COLORS[dunkel][tone]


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
        if k.tone:
            wert.setStyleSheet(f"color: {tone_color(self, k.tone)};")
        grau = blend(palette.color(QPalette.ColorRole.Text),
                     palette.color(QPalette.ColorRole.Base), 0.35)
        unter.setStyleSheet(f"color: {grau.name()};")
        for label in (wert, unter):
            label.setAlignment(Qt.AlignmentFlag.AlignLeft)
            innen.addWidget(label)
        return rahmen
