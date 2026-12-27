"""Leveling-Panel rechts neben dem Item-Detail.

Peter, 2026-08-12: "Ich hätte den rechten (freien) Bereich hier gerne
für unsere Leveling-Infos (XP/h-Graph) benutzt." Anlass war eigentlich
die Breite: Seit das Detail-Panel seine Blöcke durch Linien trennt
(§4.39), zogen sich die über die ganze Fensterbreite. Ein Splitter
begrenzt sie — und die Fläche daneben bekommt eine Aufgabe.

Der Graph darunter kam am 2026-08-13 dazu (`ui/xp_graph.py`), nachdem
Peter die offene Frage beantwortet hatte, was auf die x-Achse gehört:
drei Stunden Zeit, ein Balken je abgeschlossenem Abschnitt.

Bewusst ein eigenes Widget mit einer stumpfen ``show``-Methode: Es
rechnet nichts selbst, sondern bekommt fertige Werte. Damit lässt es
sich ohne Charakterdaten und ohne laufende Uhr prüfen.
"""

from __future__ import annotations

import html

from typing import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout

from poe_view.ui.favourites import FavouriteRow, FavouritesTable
from poe_view.ui.gem_progress import GemProgress, GemProgressBar
from poe_view.ui.theme import blend
from poe_view.ui.xp_graph import XpGraph, XpPoint


# Liganame über der Watchlist: Text zu einem Viertel Richtung Grund, wie
# die Zählzeile im Startfenster (#c7c7c7 auf #1e1e1e, 9,9:1).
_LEAGUE_DIM = 0.25


class LevelingPanel(QFrame):
    # Klick auf das 📌 neben dem Namen (§4.65).
    unpin_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._title = QLabel("Leveling")
        self._title.setStyleSheet("font-weight: 600; font-size: 13px;")
        # Sichtbar nur, solange ein Charakter angepinnt ist: Das Feld
        # zeigt dann ihn, egal was links ausgewählt ist — das Zeichen
        # sagt, warum, und ein Klick löst die Fixierung.
        self.pin_button = QToolButton()
        self.pin_button.setText("📌")
        self.pin_button.setAutoRaise(True)
        self.pin_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pin_button.clicked.connect(self.unpin_requested.emit)
        self.pin_button.hide()
        self._body = QLabel("No character selected")
        self._body.setWordWrap(True)
        self._body.setTextFormat(Qt.TextFormat.RichText)
        self._body.setAlignment(Qt.AlignmentFlag.AlignTop)
        # Untergrenze für die linke Spalte, aus der Schrift abgeleitet
        # statt in Pixeln geraten. Ohne sie zieht die Favoriten-Tabelle
        # daneben so viel Breite an sich, dass die Zahlenzeile umbricht —
        # und jede zusätzliche Textzeile geht direkt vom Graphen ab. Die
        # Zahl ist die breiteste Zeile mit festem Aufbau; der Satz
        # "Rate follows after the next zone change" darf dagegen
        # umbrechen, er ist Fließtext.
        self._body.setMinimumWidth(QFontMetrics(self._body.font())
                                   .horizontalAdvance("2 000 000 000 XP total"))
        # Die Gem-Balken ÜBER dem Graphen (Peters Vorgabe): Sie zeigen
        # einen Zustand, der Graph einen Verlauf — und der Zustand ist
        # das, wonach man beim Hinschauen zuerst sucht.
        self._gems = GemProgressBar()
        # Die Favoriten neben den Gem-Balken, nicht darunter (Peters
        # Vorgabe): Beide zeigen einen Zustand und teilen sich denselben
        # Streifen über dem Verlauf. Die Tabelle hängt bewusst NICHT am
        # gewählten Charakter — Stapelgrößen will man auch beim Stöbern
        # in den Fächern sehen, und ``clear()`` lässt sie deshalb stehen.
        self.favourites = FavouritesTable()
        # Über der Watchlist, nur wenn sie in einer anderen Liga zählt als
        # der oben gewählten — beim angepinnten Charakter (§4.65). Sonst
        # stünden 3 461 Alchemy (Standard) neben einem Covens-Charakter,
        # ohne dass zu sehen wäre, woher die Zahl kommt.
        self.favourites_league = QLabel()
        pal = self.favourites_league.palette()
        pal.setColor(QPalette.ColorRole.WindowText,
                     blend(pal.color(QPalette.ColorRole.WindowText),
                           pal.color(QPalette.ColorRole.Window), _LEAGUE_DIM))
        self.favourites_league.setPalette(pal)
        self.favourites_league.hide()
        self._graph = XpGraph()

        # Oberer Bereich: links Name, Zahlen und Gem-Balken untereinander,
        # rechts daneben die Favoriten über die ganze Höhe (Peter,
        # 2026-08-16, in zwei Schritten — erst neben den Textblock, dann
        # "können wir den Platz neben den Gem-Balken nicht auch noch
        # nutzen?"). Rechts vom Balkenstreifen bleibt selbst im Extremfall
        # Platz: 38 Sockel-Gems sind das Maximum, das ein Charakter
        # tragen kann (6 Rüstung + 6 Waffe + 6 Zweitwaffe + 4 Helm +
        # 4 Handschuhe + 4 Stiefel + 3 + 3 Schildhand + je 1 Abyss-Sockel
        # in Ring und Gürtel), und das sind 264 px.
        links = QVBoxLayout()
        links.setContentsMargins(0, 0, 0, 0)
        kopf = QHBoxLayout()
        kopf.setContentsMargins(0, 0, 0, 0)
        kopf.setSpacing(2)
        kopf.addWidget(self.pin_button)
        kopf.addWidget(self._title)
        kopf.addStretch(1)
        links.addLayout(kopf)
        links.addWidget(self._body)
        links.addStretch(1)
        links.addWidget(self._gems)

        oben = QHBoxLayout()
        oben.setContentsMargins(0, 0, 0, 0)
        oben.addLayout(links, stretch=1)
        rechts = QVBoxLayout()
        rechts.setContentsMargins(0, 0, 0, 0)
        rechts.setSpacing(2)
        rechts.addWidget(self.favourites_league)
        rechts.addWidget(self.favourites, stretch=1)
        oben.addLayout(rechts, stretch=1)

        layout = QVBoxLayout(self)
        layout.addLayout(oben)
        layout.addWidget(self._graph, stretch=1)

    def clear(self) -> None:
        """Ohne Charakter verschwindet auch die Achse. Eine leere Achse
        neben "No character selected" behauptete, es gäbe hier einen
        Verlauf zu sehen — bei einem Charakter OHNE Abschnitte ist genau
        das dagegen die richtige Aussage, deshalb bleibt sie dort."""
        self._title.setText("Leveling")
        self._body.setText("No character selected")
        self.set_pinned(False)
        self._graph.clear()
        self._graph.hide()
        self._gems.clear()

    def set_pinned(self, pinned: bool, name: str = "") -> None:
        """Das 📌 neben dem Namen zeigen oder verstecken (§4.65)."""
        self.pin_button.setVisible(pinned)
        self.pin_button.setToolTip(
            f"Pinned: this panel follows {name} while you look at other tabs "
            "or characters, and PoE-VIEW2 refreshes it on every zone change.\n"
            "Click to unpin." if pinned else "")

    def set_gem_character_level(self, level: int | None) -> None:
        """Das Charakter-Level für "Needs character level" (§4.63)."""
        self._gems.set_character_level(level)

    def set_gem_knowledge(self, knowledge) -> None:
        """RePoEs Gem-Daten für den Block "nächste Stufe" (§4.63)."""
        self._gems.set_knowledge(knowledge)

    def set_favourites(self, rows: Sequence[FavouriteRow], league: str = "") -> None:
        """Beobachtete Stapelgrößen (§4.45). Eigener Weg herein, weil sie
        von der Liga abhängen und nicht vom gewählten Charakter.

        ``league`` nur, wenn sie von der oben gewählten abweicht (§4.65):
        Dann steht ihr Name über der Tabelle."""
        self.favourites.set_rows(rows)
        self.favourites_league.setText(f"League: {league}")
        self.favourites_league.setVisible(bool(league and rows))

    def show_character(self, name: str, level: int | None, experience: int | None,
                       rate_text: str | None, age_note: str,
                       points: Sequence[XpPoint] = (), now: float = 0.0,
                       gems: Sequence[GemProgress] = (),
                       recent_deaths: int | None = None,
                       death_marks: Sequence[float] = (),
                       next_level: tuple[str, str] | None = None,
                       outages: Sequence[tuple[float, float | None]] = (),
                       measuring: bool = True) -> None:
        """``rate_text`` ist die fertig formatierte Rate ("119.2M XP/h")
        oder ``None``, solange erst eine Veröffentlichung beobachtet wurde
        — dann steht dort, WARUM noch nichts da ist. Das ist keine
        Höflichkeit: GGG veröffentlicht Erfahrung erst beim Verlassen
        einer Zone, ein leeres Feld sähe nach einem Fehler aus.

        ``points``/``now`` speisen den Graphen darunter; ohne sie zeigt er
        dort, dass es keinen Verlauf gibt. ``measuring``: ob überhaupt
        gemessen wird, also jemand angemeldet ist.

        ``recent_deaths`` ist die Zahl der Tode der letzten 24 h aus der
        Client.txt — rollierendes Fenster, kein Kalendertag (wer über
        Mitternacht spielt, will keinen Reset mittendrin). ``None``, wenn
        keine Client.txt beobachtet wird: Dann fehlt die Zeile ganz, denn
        "0" wäre eine Behauptung ohne Beleg.
        ``death_marks`` sind dieselben Tode als Zeitpunkte für den Graphen
        (auf dessen Uhr, §XpGraph.set_points)."""
        self._title.setText(name)
        lines = []
        if level:
            lines.append(f"Level {level}")
        if experience:
            lines.append(f"{experience:,} XP total".replace(",", " "))
        if rate_text:
            lines.append(f"<b>{rate_text}</b>{age_note}")
        else:
            lines.append("<i>Rate follows after the next zone change</i>" if measuring
                         else "<i>Log in to measure XP/h</i>")
        # Zeit bis zur nächsten Stufe (Peter, 2026-10-02) — fertig
        # formatiert vom MainWindow, das weiß, welche Rate dafür zählt.
        # Die Zeile kurz, die Herkunft der Rate im Tooltip.
        if next_level:
            lines.append(html.escape(next_level[0]))
        self._body.setToolTip(next_level[1] if next_level else "")
        if recent_deaths is not None:
            wort = "death" if recent_deaths == 1 else "deaths"
            lines.append(f"☠ {recent_deaths} {wort} (24 h)")
        self._body.setText("<br>".join(lines))
        self._graph.set_points(points, now, death_marks, outages=outages)
        self._graph.show()
        self._gems.set_gems(gems)
