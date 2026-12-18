"""Rote Leiste über der Item-Liste, solange GGG nicht erreichbar ist.

Peter, 2026-12-18, nach einem 502-Ausfall, bei dem elf Items fehlten:
"Wir könnten die Schrift der Itemliste auf kursiv stellen oder irgendwas
anderes machen wenn GGG offline ist, so dass man sofort sieht, dass was
falsch läuft." Entschieden für eine Leiste in der Form der Filterleiste
(§column_filter.FilterBar), die er nicht mehr übersieht — kursive Schrift
fiele in einer dichten Liste kaum auf und sagte nicht, wie alt die Daten
sind; eine blasse Liste sähe unbrauchbar aus, obwohl der Stand stimmt.

**Zwei Zustände:**

- *offline*: seit wann GGG nicht antwortet und von wann die angezeigten
  Daten sind.
- *zurück*: GGG antwortet wieder, aber der erste Abruf danach kann noch
  einen älteren Stand tragen (FALLSTRICKE #114: um 16:08:52 kam ein
  Abruf durch, der echte Stand erst 16:10:03). Die Leiste bleibt deshalb
  bis zum NÄCHSTEN Abruf mit Daten stehen.
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from poe_view.ui.theme import OFFLINE_BAR_COLORS

OFFLINE, RECOVERING = "offline", "recovering"


class OfflineBar(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("offlineBar")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        layout.addWidget(self.label, stretch=1)
        self.state: str | None = None
        self.hide()

    def _faerben(self) -> None:
        dunkel = self.palette().color(QPalette.ColorRole.Window).lightnessF() < 0.5
        grund, schrift = OFFLINE_BAR_COLORS[dunkel]
        self.setStyleSheet(
            f"QFrame#offlineBar {{ background: {grund}; border-radius: 3px; }}"
            f"QFrame#offlineBar QLabel {{ color: {schrift}; font-weight: bold; }}")

    def show_offline(self, since: datetime, data_from: datetime | None) -> None:
        stand = (f"the list shows the state of {data_from:%H:%M:%S}" if data_from
                 else "the list shows saved data")
        self.label.setText(
            f"\u26a0 GGG is not reachable since {since:%H:%M:%S} \u2014 {stand}")
        self.state = OFFLINE
        self._faerben()
        self.show()

    def show_recovering(self) -> None:
        self.label.setText("\u26a0 GGG is back \u2014 the next update may still be "
                           "behind; this bar goes once it has arrived")
        self.state = RECOVERING
        self._faerben()
        self.show()

    def clear(self) -> None:
        self.state = None
        self.hide()
