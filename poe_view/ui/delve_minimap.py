"""Die Mini-Karte am rechten Rand des Delve-Fensters: der Hauptschacht und
die gegangenen Wege, maßstabsgetreu von Tiefe 0 an.

Peter, 2026-12-20: "eine Art Mini-Map von unserer Mine […] mit dem aktuellen
Hauptstrang und der Tiefe. Reines Eye-Candy, momentan ohne Funktion." Links
steht zu jeder Tiefe der Skala der Monsterlevel (ebenfalls sein Wunsch).

Quer gilt derselbe Maßstab wie abwärts, sonst stimmten die Winkel nicht.
Woher die Wege kommen: §delve_map. Der Grund ist immer dunkel, auch unter
einem hellen Windows: Das Gelb der Wege wäre auf Weiß nicht zu sehen."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QMenu, QMessageBox, QToolTip, QWidget

from poe_view.services.delve_depth import best_range, depth_range, monster_level, shares
from poe_view.services.delve_map import STEP, MineMap
from poe_view.ui.image_export import file_name, save_widget_image

GROUND = "#15130f"
PATH = "#e0b93a"
# Die beiden Skalen (Peter: Tiefe "eher blau-grau-grün", Monsterlevel
# "rot-braun"). Kontrast zum Grund 8,1 und 6,7, auf dem vollen Grün 5,6 und
# 4,5.
DEPTH_TEXT, LEVEL_TEXT = "#8db3ae", "#d08a6c"
SHAFT = "#4a443a"
HERE = "#ff6a45"
WIDTH = 164
# Das Grün der besten Tiefe, und wie schnell es daneben nachlässt: Auf 70 %
# der XP wären 70 % davon kaum vom vollen zu unterscheiden, mit der dritten
# Potenz bleibt ein Drittel. Satt statt hell, sonst litte die Schrift.
GREEN, _ABFALL = "#0f3b12", 3
LEVEL_TITLE, DEPTH_TITLE = "Level", "Depth"
# So viele Tiefen unter dem Tiefsten bleiben zu sehen.
_LUFT = 6
_STUFEN = (5, 10, 25, 50, 100, 250, 500, 1000, 2500)


class MineMapView(QWidget):
    """``clear`` verwirft die Karte dieser Liga (Rechtsklick)."""

    def __init__(self, clear: Callable[[], None]) -> None:
        super().__init__()
        self.setFixedWidth(WIDTH)
        self.setMouseTracking(True)
        self._clear = clear
        self._mine = MineMap()
        self.image_league = ""              # für den Dateinamen beim Speichern
        self._level = 0
        self._links = self._rechts = self._unten = 0

    def set_map(self, mine: MineMap, character_level: int) -> None:
        """``character_level`` 0 = unbekannt, dann bleibt der Grund schwarz."""
        self._mine, self._level = mine, character_level
        # Alles, was zu sehen sein soll — der angeklickte Knoten gehört zu
        # keinem gegangenen Weg und liegt oft tiefer als jeder.
        alle = [(0, 0), *mine.cells, *mine.nodes, *([mine.here] if mine.here else [])]
        self._links, self._rechts = min(x for x, _y in alle), max(x for x, _y in alle)
        self._unten = max(y for _x, y in alle)
        self.update()

    # --- Maßstab ---------------------------------------------------------- #

    def deepest(self) -> float:
        bester = best_range(self._level)
        return max(self._unten / STEP, bester[1] if bester else 0, 20) + _LUFT

    def _flaeche(self) -> QRectF:
        """Links und rechts bleibt Platz für die Zahlen, oben für die
        Überschriften."""
        m = self.fontMetrics()
        links = m.horizontalAdvance(LEVEL_TITLE) + 8
        rechts = max(m.horizontalAdvance(DEPTH_TITLE),
                     m.horizontalAdvance(str(round(self.deepest())))) + 8
        oben = m.height() * 1.5 + 6
        return QRectF(links, oben, max(1, self.width() - links - rechts),
                      max(1, self.height() - oben - 8))

    def scale(self) -> float:
        """Pixel je Tiefe — so groß, wie Höhe UND Breite es erlauben."""
        flaeche = self._flaeche()
        breit = (self._rechts - self._links) / STEP + 2
        return min(flaeche.height() / self.deepest(), flaeche.width() / breit)

    def _x0(self) -> float:
        """Der Schacht steht in der Mitte, solange zu beiden Seiten Platz ist."""
        flaeche, je = self._flaeche(), self.scale()
        links = flaeche.left() + je - self._links / STEP * je
        rechts = flaeche.right() - je - self._rechts / STEP * je
        return min(max(flaeche.center().x(), links), rechts)

    def point(self, x: float, y: float) -> QPointF:
        """Wo ein Rasterpunkt der Karte auf dem Bildschirm liegt."""
        je = self.scale() / STEP
        return QPointF(self._x0() + x * je, self._flaeche().top() + y * je)

    def depth_at(self, y: float) -> int:
        return max(0, round((y - self._flaeche().top()) / self.scale()))

    # --- Malen ------------------------------------------------------------ #

    def _gruen(self, oben: float, je: float) -> QLinearGradient | None:
        """Von Schwarz nach Grün, je mehr XP eine Tiefe verspricht (Peter,
        2026-12-20: "nicht so hart markieren sondern einen Farbverlauf").
        Jeder Monsterlevel setzt seinen Wert in die Mitte seiner Tiefen."""
        anteile = shares(self._level)
        if not anteile:
            return None
        tiefste = self.deepest()
        verlauf = QLinearGradient(0, oben, 0, oben + tiefste * je)
        for level, anteil in anteile.items():
            von, bis = depth_range(level)
            stelle = (von + bis) / 2 / tiefste
            if stelle <= 1:
                farbe = QColor(GREEN)
                farbe.setAlphaF(anteil ** _ABFALL)
                verlauf.setColorAt(stelle, farbe)
        return verlauf

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt-Name
        maler = QPainter(self)
        maler.setRenderHint(QPainter.RenderHint.Antialiasing)
        maler.fillRect(self.rect(), QColor(GROUND))
        flaeche, je = self._flaeche(), self.scale()
        x0, oben = self._x0(), flaeche.top()
        gruen = self._gruen(oben, je)
        if gruen is not None:
            maler.fillRect(QRectF(0, oben, self.width(), self.height() - oben), gruen)
        # Der Schacht reicht bis zum tiefsten bekannten Knoten auf ihm. Was
        # darüber nie auf einem Bild war, zeigt nur er.
        unten = max((y for x, y in self._mine.cells if abs(x) <= 1), default=0) / STEP * je
        maler.setPen(QPen(QColor(SHAFT), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        maler.drawLine(QPointF(x0, oben), QPointF(x0, oben + unten))
        self._skala(maler, flaeche, oben, je)
        punkt = je / STEP
        breit = max(punkt, 1.2)
        maler.setPen(Qt.PenStyle.NoPen)
        maler.setBrush(QColor(PATH))
        for x, y in self._mine.cells:
            maler.drawRect(QRectF(x0 + x * punkt - breit / 2, oben + y * punkt - breit / 2,
                                  breit, breit))
        radius = min(4.0, max(1.5, je * 0.28))
        for x, y in self._mine.nodes:
            maler.drawEllipse(QPointF(x0 + x * punkt, oben + y * punkt), radius, radius)
        if self._mine.here is not None:
            m = QPointF(x0 + self._mine.here[0] * punkt, oben + self._mine.here[1] * punkt)
            r = radius + 2.5
            maler.setPen(QPen(QColor(GROUND), 1))
            maler.setBrush(QColor(HERE))
            maler.drawPolygon(QPolygonF([m + QPointF(0, -r), m + QPointF(r, 0),
                                         m + QPointF(0, r), m + QPointF(-r, 0)]))

    def _skala(self, maler: QPainter, flaeche: QRectF, oben: float, je: float) -> None:
        stufe = next((s for s in _STUFEN if s * je >= 36), _STUFEN[-1])
        hoch = self.fontMetrics().height()
        rechts, links = flaeche.right(), flaeche.left()
        mitte = Qt.AlignmentFlag.AlignVCenter
        for x, farbe, seite, titel, wert in (
                (links - 1, LEVEL_TEXT, Qt.AlignmentFlag.AlignLeft, LEVEL_TITLE, monster_level),
                (rechts - 3, DEPTH_TEXT, Qt.AlignmentFlag.AlignRight, DEPTH_TITLE, int)):
            maler.setPen(QColor(farbe))
            spalte = QRectF(4, 3, self.width() - 8, hoch)
            maler.drawText(spalte, seite | mitte, titel)
            for tiefe in range(0, int(self.deepest()) + 1, stufe):
                y = oben + tiefe * je
                maler.drawLine(QPointF(x, y), QPointF(x + 4, y))
                spalte.moveTop(y - hoch / 2)
                maler.drawText(spalte, seite | mitte, str(wert(tiefe)))

    # --- Maus ------------------------------------------------------------- #

    def event(self, event) -> bool:  # noqa: N802 — Qt-Name
        if event.type() == QEvent.Type.ToolTip:
            QToolTip.showText(event.globalPos(), self.tooltip_at(event.pos().y()), self)
            return True
        return super().event(event)

    def tooltip_at(self, y: float) -> str:
        tiefe = self.depth_at(y)
        text = f"Depth {tiefe} · monster level {monster_level(tiefe)}\n"
        anteil = shares(self._level).get(monster_level(tiefe))
        if anteil is not None:
            text += f"About {anteil:.0%} of the best XP for level {self._level}\n"
        text += "\n"
        if self._mine.empty:
            return text + ("Your mine appears here. Click the ring on a node of the\n"
                           "Subterranean Chart: the paths you have walked are read\n"
                           "from that picture.")
        return text + ("The paths you have walked, to scale, put together from the\n"
                       "pictures of the Subterranean Chart the ring takes. Every click\n"
                       "adds what is visible; zoom the chart out to add more at once.\n"
                       "Red: the node you last clicked.\n"
                       "Green: where the XP is, the greener the better (calculated\n"
                       "from monster XP, level penalty and monster life).\n"
                       "Left: the monster level at that depth.")

    def contextMenuEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        if self._mine.empty:
            return
        menue = QMenu(self)
        # Peter, 2026-12-25: "die Delve-Grafik/Mine per Rechtsklick als
        # Grafik speicherbar machen".
        menue.addAction("🖼 Save as image…").triggered.connect(
            lambda: save_widget_image(self, file_name("delve-mine", self.image_league)))
        menue.addSeparator()
        menue.addAction("✕ Clear this map").triggered.connect(self._fragen)
        menue.exec(event.globalPos())

    def _fragen(self) -> None:
        if QMessageBox.question(
                self, "Clear this map",
                "Clear the map of this league's mine?\n\nIt fills again with your next "
                "clicks on the ring. Your readings stay.") == QMessageBox.StandardButton.Yes:
            self._clear()
