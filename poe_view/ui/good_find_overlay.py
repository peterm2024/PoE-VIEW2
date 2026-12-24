"""Gute Funde auf einen Blick: ein Fenster über dem Spiel (ARCHITEKTUR §4.66.1).

Peter, 2026-12-21: "Wenn unser Item-Filter anspringt (2 oder mehr gute
Stats) könnten wir ein Fenster öffnen lassen, wo die entsprechenden Items
nebeneinander mit den Stats darunter wie im Detailbereich vergrößert
angezeigt werden. Somit reicht ein kurzer Blick um zu wissen welche Items
man sich im Inventar näher anschauen sollte." Und zur Lage: "links unten,
rechts neben der Lebenskugel und oberhalb der Flaschen".

**Wie die /kills-Erinnerung (§kills_reminder) nimmt das Fenster dem
Spiel nie den Fokus:** Werkzeugfenster ohne Rahmen, immer oben, gezeigt
ohne Aktivierung, und auch ein Klick darauf aktiviert es nicht. Es geht
per Klick zu oder beim nächsten Zonenwechsel — bei Peters Ablauf
(identifizieren im Hideout, verkaufen in der Stadt) also, sobald er die
Stadt wieder verlässt.

**Die Lage hängt an der Höhe des Spielfensters,** nicht an seiner Breite:
PoE skaliert seine Oberfläche mit der Höhe und setzt Lebenskugel und
Flaschen an den linken Rand. Gemessen an einem Bild von Peters Spiel
(2560×1440): Die Lebenskugel endet bei x≈305, der Rahmen über den Flaschen
beginnt bei y≈1240. Das Fenster wächst von dort nach oben und rechts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QFont, QPalette, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from poe_view.api.models import Item
from poe_view.services import good_finds
from poe_view.ui import mod_bar
from poe_view.ui.item_detail import full_html
from poe_view.ui.theme import RARITY_COLORS, ROW_FIND_COLOR, blend

# Lage im Spielfenster als Anteil seiner HÖHE (siehe Modulkopf).
LINKS_ANTEIL = 305 / 1440
UNTEN_ANTEIL = 1240 / 1440
# Etwas Luft zu Kugel und Flaschenrahmen, als Anteil der Höhe.
ABSTAND_ANTEIL = 8 / 1440

# Schrift größer als im Programm (Peter: "vergrößert"), aber nicht so
# groß wie die /kills-Aufforderung: Hier stehen ganze Mod-Listen.
GROESSE = 1.25
# Mehr Karten nebeneinander werden zu breit für den Platz rechts der
# Kugel; was nicht passt, nennt eine Zeile ("+2 more").
MAX_KARTEN = 5
# So viele Zeichen einer Mod-Zeile passen ohne Umbruch in eine Karte.
# 40 waren zu knapp: Peters erster Fund brach "37% increased Critical
# Strike Chance with Bows T2" (49 Zeichen mit Etikett) um.
KARTEN_ZEICHEN = 50
ICON_PX = 64
RAHMEN_PX = 3
# Hinweis- und Begründungszeile zum Fenstergrund hin gedämpft.
_HINWEIS_DIM = 0.3


@dataclass(frozen=True)
class Find:
    """Ein Fund, wie das Fenster ihn zeigt — Bild und Balken liefert das
    Hauptfenster, das Mod-Sammlung und Mod-Wissen kennt."""

    item: Item
    verdict: good_finds.Verdict
    pixmap: QPixmap | None = None
    mark: Callable[[str, str], str] | None = None
    tail: Callable[[str, str], str] | None = None


def position_in(spiel: QRect, groesse: QSize, flaeche: QRect) -> QPoint:
    """Linke untere Ecke rechts neben der Lebenskugel, über den Flaschen;
    nie über den Rand der Bildschirmfläche hinaus."""
    abstand = round(spiel.height() * ABSTAND_ANTEIL)
    x = spiel.left() + round(spiel.height() * LINKS_ANTEIL) + abstand
    unten = spiel.top() + round(spiel.height() * UNTEN_ANTEIL) - abstand
    x = max(flaeche.left(), min(x, flaeche.left() + flaeche.width() - groesse.width()))
    y = max(flaeche.top(), unten - groesse.height())
    return QPoint(x, y)


def ordered(finds: list[Find]) -> list[Find]:
    """Die stärksten zuerst (Orgelbass vor hervorgehoben), sonst in der
    Reihenfolge, in der sie ankamen."""
    return sorted(finds, key=lambda f: -f.verdict.worth)


class FindCard(QFrame):
    """Ein Item: Bild, Name in Rarity-Farbe, warum es anschlägt, darunter
    alles, was der Detailbereich zeigt — ohne dessen Kürzung."""

    def __init__(self, find: Find, schrift, hinweis_farbe: str, dunkel: bool) -> None:
        super().__init__()
        self.setObjectName("findCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet("#findCard { border: 1px solid palette(mid); border-radius: 6px; }")
        item = find.item
        self.icon_url = item.icon
        self.icon = QLabel()
        self.icon.setFixedSize(ICON_PX, ICON_PX)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if not self.set_icon(find.pixmap):
            # Noch kein Bild geladen: keine leere Fläche vor dem Namen. Es
            # kommt meist kurz danach (``GoodFindOverlay.set_icon``).
            self.icon.hide()
        fett = QFont(schrift)
        fett.setBold(True)
        stern = "★★ " if find.verdict.worth >= good_finds.GREAT else "★ "
        self.name = QLabel(stern + item.display_name)
        self.name.setFont(fett)
        self.name.setWordWrap(True)
        self.name.setStyleSheet(f"color: {RARITY_COLORS.get(item.frameType, '#e8e6e3')};")
        self.reasons = QLabel("; ".join(find.verdict.reasons))
        self.reasons.setFont(schrift)
        self.reasons.setWordWrap(True)
        self.reasons.setStyleSheet(f"color: {hinweis_farbe};")
        self.text = QLabel()
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setFont(schrift)
        self.text.setWordWrap(True)
        self.text.setText(full_html(item, find.mark or _keine, find.tail or _keine, dark=dunkel))
        metriken = self.text.fontMetrics()
        self.text.setFixedWidth(
            KARTEN_ZEICHEN * metriken.averageCharWidth()
            + metriken.horizontalAdvance(mod_bar.CELL * (mod_bar.BAR_CELLS + 2)))

        kopf = QHBoxLayout()
        kopf.addWidget(self.icon, alignment=Qt.AlignmentFlag.AlignTop)
        titel = QVBoxLayout()
        titel.addWidget(self.name)
        titel.addWidget(self.reasons)
        titel.addStretch(1)
        kopf.addLayout(titel, stretch=1)
        aufbau = QVBoxLayout(self)
        aufbau.addLayout(kopf)
        aufbau.addWidget(self.text)
        aufbau.addStretch(1)

    def set_icon(self, pixmap: QPixmap | None) -> bool:
        """Das Bild einsetzen, sobald es da ist; False ohne Bild."""
        if pixmap is None or pixmap.isNull():
            return False
        self.icon.setPixmap(pixmap.scaled(
            ICON_PX, ICON_PX, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))
        self.icon.show()
        return True


def _keine(kind: str, line: str) -> str:
    return ""


class GoodFindOverlay(QWidget):
    """Das Fenster selbst; ``show_finds`` füllt und zeigt es."""

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setObjectName("goodFindOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(
            f"#goodFindOverlay {{ background: palette(window); "
            f"border: {RAHMEN_PX}px solid {ROW_FIND_COLOR}; border-radius: 10px; }}")
        self._schrift = self.font()
        self._schrift.setPointSizeF(self._schrift.pointSizeF() * GROESSE)
        self._titel = QLabel()
        fett = QFont(self._schrift)
        fett.setBold(True)
        self._titel.setFont(fett)
        self._hinweis = QLabel("Click to close · closes by itself on the next zone change")
        self._hinweis.setFont(self.font())
        self._mehr = QLabel()
        self._mehr.setFont(self._schrift)
        self._karten_zeile = QHBoxLayout()
        self._karten_zeile.setSpacing(10)
        # Der Hinweis UNTER dem Titel, nicht daneben: In einer Zeile war der
        # Kopf breiter als eine einzelne Karte, und rechts blieb eine leere
        # Fläche stehen (Peter, 2026-12-21: "im rechten Bereich ist viel
        # freier Platz. Absicht?").
        aufbau = QVBoxLayout(self)
        aufbau.setContentsMargins(14, 10, 14, 12)
        aufbau.setSpacing(4)
        aufbau.addWidget(self._titel)
        aufbau.addWidget(self._hinweis)
        aufbau.addLayout(self._karten_zeile)
        aufbau.addWidget(self._mehr)
        self.cards: list[FindCard] = []

    def _hinweis_farbe(self) -> str:
        palette = self.palette()
        return blend(palette.color(QPalette.ColorRole.WindowText),
                     palette.color(QPalette.ColorRole.Window), _HINWEIS_DIM).name()

    def _dunkel(self) -> bool:
        return self.palette().color(QPalette.ColorRole.Window).lightnessF() < 0.5

    def show_finds(self, character: str, finds: list[Find], spiel: QRect | None,
                   flaeche: QRect | None) -> None:
        """Die Funde zeigen — so viele nebeneinander, wie rechts der Kugel
        Platz haben (höchstens ``MAX_KARTEN``), der Rest als Zeile."""
        for karte in self.cards:
            self._karten_zeile.removeWidget(karte)
            karte.deleteLater()
        self.cards = []
        reihe = ordered(finds)
        farbe, dunkel = self._hinweis_farbe(), self._dunkel()
        self._hinweis.setStyleSheet(f"color: {farbe};")
        platz = None
        if spiel is not None:
            platz = (spiel.width() - round(spiel.height() * (LINKS_ANTEIL + 2 * ABSTAND_ANTEIL)))
        breite = self.contentsMargins().left() + 28
        for fund in reihe[:MAX_KARTEN]:
            karte = FindCard(fund, self._schrift, farbe, dunkel)
            noetig = karte.sizeHint().width() + self._karten_zeile.spacing()
            if self.cards and platz is not None and breite + noetig > platz:
                karte.deleteLater()
                break
            breite += noetig
            self.cards.append(karte)
            self._karten_zeile.addWidget(karte, alignment=Qt.AlignmentFlag.AlignTop)
        rest = len(reihe) - len(self.cards)
        self._mehr.setText(f"+{rest} more — see the highlighted rows in the item list"
                           if rest else "")
        self._mehr.setVisible(bool(rest))
        anzahl = len(reihe)
        self._titel.setText(f"★ {anzahl} good find{'s' if anzahl != 1 else ''} — {character}")
        self._ort = (spiel, flaeche)
        self._platzieren()
        self.show()
        self.raise_()

    def _platzieren(self) -> None:
        self.adjustSize()
        spiel, flaeche = getattr(self, "_ort", (None, None))
        if spiel is not None:
            self.move(position_in(spiel, self.size(), flaeche or spiel))

    def missing_icons(self) -> set[str]:
        """Bild-Adressen der Karten, deren Bild noch fehlt."""
        return {k.icon_url for k in self.cards if k.icon_url and k.icon.isHidden()}

    def set_icon(self, url: str, pixmap: QPixmap) -> None:
        """Ein nachgeladenes Bild in die Karten setzen, die es brauchen.
        Peter, 2026-12-24: "Hatten wir hier nicht mal ein Item-Bild drin?" —
        für frische Funde war das Bild beim Öffnen fast nie geladen, die
        Tabelle lädt Bilder erst für sichtbare Zeilen."""
        geaendert = False
        for karte in self.cards:
            if karte.icon_url == url and karte.icon.isHidden():
                geaendert |= karte.set_icon(pixmap)
        if geaendert:
            self._platzieren()

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt-API)
        self.hide()
        super().mousePressEvent(event)
