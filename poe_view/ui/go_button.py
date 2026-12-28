"""Der "GO >>"-Knopf: ``/kills`` mit einem Klick, direkt unter dem Mauszeiger.

Peter, 2026-12-21: "...beim Auftauchen des Kills-Gong Fenster einen grünen
Button 'Go' unter dem Mauscursor platzieren, welcher das kills an PoE
sendet." Und dazu:

- **Akt-Zonen nur während der Kampagne**, das Blood Aqueduct immer ("das
  ist ne schöne Farm-Gegend"); alles andere (Maps, Side Areas, Delve,
  Labyrinth) immer. Erst war es eine XP-Grenze ("Solange es XP gibt") —
  50 % ließen ihn in Peters erster Map weg (Level 88 in Gebietsstufe 76:
  45,8 %). Peter dann: "nach Abschluss der Kampagne werden die Akt-Zonen
  bis auf Blood Aqueduct ignoriert", und woran man das erkennt: "ob der
  Char jemals in den Karui Shores war, die sind erst nach dem Ende der
  Kampagne erreichbar". Gemerkt vom Hauptfenster
  (``MainWindow._note_campaign_done``).
- **Je Sitzung bewusst einzuschalten** ("Ich will dass das eine bewusste
  Entscheidung der jeweiligen Session bleibt"): in den Settings oder im
  Gong-Fenster. Gespeichert wird nichts.
- **Aussehen:** schwarzes Rechteck, hellgrün umrandet, fett und hellgrün
  "GO >>", so hoch wie der Delve-Ring.
- **Weg, sobald die Maus sich bewusst bewegt:** mehr als ``WACKEL_PX`` vom
  Punkt, an dem er erschien. "Leichtes Zittern beim Klicken ist OK."

**In einer Karte gehört ein Bild dazu** (2026-12-28): Vor ``/kills`` nimmt
derselbe Klick die Karten-Mods auf (§map_mods, ``MainWindow._go_pressed``).

**Warum das GGGs Regeln einhält:** Der Klick ist von Hand, er löst genau
eine Chat-Nachricht und höchstens ein Bild aus (§game_command, ggg-api.md). Der Knopf nimmt dem
Spiel nie den Fokus, deshalb kommt der Befehl dort an — und erscheint er
nur unter dem Zeiger, bewegt PoE-VIEW2 die Maus doch nie selbst.

**Wie beim Delve-Ring** geht ``/kills`` beim DRÜCKEN hinaus, verschwinden
tut der Knopf erst beim LOSLASSEN: Wäre er schon beim Drücken weg, bekäme
das Spiel das Loslassen — einen halben Klick.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from poe_view.services import zone_catalog

# Das Blood Aqueduct: immer (Peter: "schöne Farm-Gegend"). Kennungen aus
# Peters Client.txt (59 Besuche, Gebietsstufe 61).
BLOOD_AQUEDUCT = zone_catalog.AQUEDUCT_ID
# Die Karui Shores, Stadt des Epilogs — erst nach dem Ende der Kampagne
# erreichbar (196 Besuche, Gebietsstufe 69).
KARUI_SHORES = "2_11_endgame_town"
# So weit darf die Maus zittern, bevor der Knopf geht.
WACKEL_PX = 3

HOEHE = 76                  # wie der Ring des Delve-Moduls
BREITE = round(HOEHE * 2.2)
RAHMEN_PX = 3
# Hellgrün auf Schwarz: 15,6:1 — gerechnet, nicht geschätzt.
FARBE = "#7cf27c"
GRUND = "#000000"
# Sicherheitsnetz: Länger als das Gong-Fenster bleibt er nie.
MAX_MS = 30_000
_TAKT_MS = 20


def wanted(area_id: str, campaign_done: bool) -> bool:
    """Akt-Zonen ("Story", §zone_catalog.categorise) nur, solange der
    Charakter die Kampagne nicht beendet hat; das Blood Aqueduct und alles
    andere immer."""
    if area_id == BLOOD_AQUEDUCT:
        return True
    return not (campaign_done and zone_catalog.categorise(area_id) == zone_catalog.STORY)


def moved_away(start: QPoint, jetzt: QPoint) -> bool:
    return max(abs(jetzt.x() - start.x()), abs(jetzt.y() - start.y())) > WACKEL_PX


class GoButton(QWidget):
    """Erscheint mittig unter dem Zeiger (``pop``). ``send()`` schickt
    ``/kills`` und nennt den Grund, falls nichts ging; ``still_wanted()``
    sagt, ob das Gong-Fenster noch da ist — geht es, geht der Knopf mit."""

    def __init__(self, send: Callable[[], str], still_wanted: Callable[[], bool],
                 failed: Callable[[str], None] = lambda grund: None) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(BREITE, HOEHE)
        self._send, self._still_wanted, self._failed = send, still_wanted, failed
        self._start = QPoint()
        self._gedrueckt = False
        self._takt = QTimer(self)
        self._takt.setInterval(_TAKT_MS)
        self._takt.timeout.connect(self._pruefen)
        self._frist = QTimer(self)
        self._frist.setSingleShot(True)
        self._frist.setInterval(MAX_MS)
        self._frist.timeout.connect(self.vanish)
        schrift = QFont(self.font())
        schrift.setBold(True)
        schrift.setPixelSize(round(HOEHE * 0.42))
        self._schrift = schrift

    def pop(self, zeiger: QPoint | None = None) -> None:
        self._start = QCursor.pos() if zeiger is None else zeiger
        self._gedrueckt = False
        ecke = self._start - QPoint(BREITE // 2, HOEHE // 2)
        bildschirm = QGuiApplication.screenAt(self._start)
        if bildschirm is not None:
            ecke = _inside(ecke, bildschirm.geometry())
        self.move(ecke)
        self.show()
        self.raise_()
        self._takt.start()
        self._frist.start()

    def vanish(self) -> None:
        self._takt.stop()
        self._frist.stop()
        self._gedrueckt = False
        self.hide()

    def _pruefen(self, zeiger: QPoint | None = None) -> None:
        """Bewusst weggezogen oder das Gong-Fenster ist zu: weg. Während
        die Taste gedrückt ist, nicht — das Loslassen gehört noch dem Knopf."""
        if self._gedrueckt:
            return
        if not self._still_wanted() or moved_away(self._start, zeiger or QCursor.pos()):
            self.vanish()

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        event.accept()
        if event.button() != Qt.MouseButton.LeftButton or self._gedrueckt:
            return
        self._gedrueckt = True
        if grund := self._send():
            self._failed(grund)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        event.accept()
        if event.button() == Qt.MouseButton.LeftButton and self._gedrueckt:
            self.vanish()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt-Name
        maler = QPainter(self)
        maler.fillRect(self.rect(), QColor(GRUND))
        maler.setPen(QPen(QColor(FARBE), RAHMEN_PX))
        halb = RAHMEN_PX / 2
        maler.drawRect(self.rect().adjusted(round(halb), round(halb), -round(halb + 0.5),
                                            -round(halb + 0.5)))
        maler.setFont(self._schrift)
        maler.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "GO >>")


def _inside(ecke: QPoint, flaeche: QRect) -> QPoint:
    return QPoint(max(flaeche.left(), min(ecke.x(), flaeche.left() + flaeche.width() - BREITE)),
                  max(flaeche.top(), min(ecke.y(), flaeche.top() + flaeche.height() - HOEHE)))
