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
- **Ab Werk aus**, einzuschalten in den Settings oder im Gong-Fenster. Bis
  2026-12-28 galt das nur je Sitzung (``MainWindow._load_go_on``).
- **Aussehen:** schwarzes Rechteck, hellgrün umrandet, fett und hellgrün
  "GO >>", so hoch wie der Delve-Ring.
- **Weg, sobald die Maus ihn verlässt** (2026-12-29: "Sobald sich die Maus
  außerhalb des Buttons befindet, verschwindet dieser"). Vorher genügten
  mehr als drei Pixel.

**In einer Karte gehört ein Bild dazu** (2026-12-28): Vor ``/kills`` liest
derselbe Klick die Karten-Mods (§map_mods, ``MainWindow._go_ready``). Sind
keine zu sehen, geht noch nichts hinaus: Der Knopf wird orange und fragt
"No mods visible, go anyway?" (Peters Wortlaut). Die Übersichtskarte lässt
sich dabei umschalten, Tasten gehen weiter ans Spiel. Der nächste Klick
macht ein neues Bild und schickt ``/kills`` auf jeden Fall. Orange VOR dem
ersten Klick ginge nicht: Dafür müsste PoE-VIEW2 ungefragt lesen.

**Warum das GGGs Regeln einhält:** Der Klick ist von Hand, er löst genau
eine Chat-Nachricht und höchstens ein Bild aus (§game_command, ggg-api.md). Der Knopf nimmt dem
Spiel nie den Fokus, deshalb kommt der Befehl dort an — und erscheint er
nur unter dem Zeiger, bewegt PoE-VIEW2 die Maus doch nie selbst.

**Wie beim Delve-Ring** geht ``/kills`` beim DRÜCKEN hinaus, verschwinden
tut der Knopf erst beim LOSLASSEN: Wäre er schon beim Drücken weg, bekäme
das Spiel das Loslassen — einen halben Klick.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from poe_view.services import zone_catalog
from poe_view.ui.game_command import HELD

# Tasten, die ans Spiel weitergehen (§game_command.pass_mouse).
_ANDERE = {Qt.MouseButton.RightButton: "right", Qt.MouseButton.MiddleButton: "middle",
           Qt.MouseButton.XButton1: "x1", Qt.MouseButton.XButton2: "x2"}
# Das Blood Aqueduct: immer (Peter: "schöne Farm-Gegend"). Kennungen aus
# Peters Client.txt (59 Besuche, Gebietsstufe 61).
BLOOD_AQUEDUCT = zone_catalog.AQUEDUCT_ID
# Die Karui Shores, Stadt des Epilogs — erst nach dem Ende der Kampagne
# erreichbar (196 Besuche, Gebietsstufe 69).
KARUI_SHORES = "2_11_endgame_town"

HOEHE = 76                  # wie der Ring des Delve-Moduls
BREITE = round(HOEHE * 2.2)
BREITE_FRAGE = round(HOEHE * 3.6)
RAHMEN_PX = 3
# Hellgrün auf Schwarz: 15,6:1 — gerechnet, nicht geschätzt.
FARBE = "#7cf27c"
# Orange auf Schwarz: 10,7:1.
FARBE_FRAGE = "#ffa630"
GRUND = "#000000"
# Sicherheitsnetz: Länger als das Gong-Fenster bleibt er nie.
MAX_MS = 30_000
_TAKT_MS = 20
# So lange nach dem Erscheinen folgt er der Maus, statt zu gehen: Er kommt
# noch im Ladebildschirm, eine Bewegung dort ist keine Absage. Der ist in
# neun von zehn Fällen nach 360 ms weg (gemessen, §zone_watcher).
FOLGT_S = 0.4
# So lange gilt ein zweiter Druck auf die Taste als Antwort auf die Frage,
# auch wenn die Maus den Knopf längst vertrieben hat: Man spielt ja.
FRAGE_S = 10.0
# Hält die gewählte Taste Ctrl, Shift oder Alt, hieße das Enter von
# ``/kills`` etwas anderes (§game_command): warten, bis sie los ist.
_LOS_MS = 40
_LOS_VERSUCHE = 50


def wanted(area_id: str, campaign_done: bool) -> bool:
    """Akt-Zonen ("Story", §zone_catalog.categorise) nur, solange der
    Charakter die Kampagne nicht beendet hat; das Blood Aqueduct und alles
    andere immer."""
    if area_id == BLOOD_AQUEDUCT:
        return True
    return not (campaign_done and zone_catalog.categorise(area_id) == zone_catalog.STORY)


class GoButton(QWidget):
    """Erscheint mittig unter dem Zeiger (``pop``). ``send()`` schickt
    ``/kills`` und nennt den Grund, falls nichts ging; ``still_wanted()``
    sagt, ob das Gong-Fenster noch da ist — geht es, geht der Knopf mit.
    ``ready()`` läuft bei jedem Klick zuerst; sagt es beim ersten Nein,
    fragt der Knopf nach, statt zu senden. Er nimmt nur die linke
    Maustaste; jede andere geht über ``pass_on(taste, gedrückt)`` ans Spiel."""

    def __init__(self, send: Callable[[], str], still_wanted: Callable[[], bool],
                 failed: Callable[[str], None] = lambda grund: None,
                 ready: Callable[[], bool] = lambda: True,
                 pass_on: Callable[[str, bool], object] = lambda taste, unten: None) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(BREITE, HOEHE)
        self._send, self._still_wanted, self._failed = send, still_wanted, failed
        self._ready = ready
        self._pass_on = pass_on
        self._beim_spiel: set[str] = set()      # weitergereicht, noch gedrückt
        self._fragt = False         # orange: "No mods visible"
        self._gesendet = False
        self._per_taste = False     # dann ohne Gong-Fenster (§key_pressed)
        self._gefragt_um = float("-inf")
        self._folgt_bis = float("-inf")
        self._start = QPoint()
        self._gedrueckt = False
        self._takt = QTimer(self)
        self._takt.setInterval(_TAKT_MS)
        self._takt.timeout.connect(self._pruefen)
        self._frist = QTimer(self)
        self._frist.setSingleShot(True)
        self._frist.setInterval(MAX_MS)
        self._frist.timeout.connect(self.vanish)
        self._schrift = QFont(self.font())
        self._schrift.setBold(True)

    def pop(self, zeiger: QPoint | None = None) -> None:
        self._start = QCursor.pos() if zeiger is None else zeiger
        self._gedrueckt = self._gesendet = self._per_taste = False
        self._gefragt_um = float("-inf")        # neue Karte, neue Frage
        self._folgt_bis = time.monotonic() + FOLGT_S
        self._place(fragt=False)
        self._erscheinen()

    def _erscheinen(self) -> None:
        self.show()
        self.raise_()
        self._takt.start()
        self._frist.start()

    def key_pressed(self) -> None:
        """Die Taste statt des Klicks (§map_key), auch lange nach dem Gong.
        Sind keine Mods zu sehen, fragt der Knopf unter der Maus nach; der
        nächste Druck oder Klick sendet."""
        gefragt = time.monotonic() - self._gefragt_um < FRAGE_S
        if not self._ready() and not gefragt:
            self._gefragt_um = time.monotonic()
            self._per_taste = True
            self._gedrueckt = self._gesendet = False
            self._start = QCursor.pos()
            self._place(fragt=True)
            self._erscheinen()
            return
        self._gefragt_um = float("-inf")
        self.vanish()
        self._send_released(_LOS_VERSUCHE)

    def _send_released(self, versuche: int) -> None:
        grund = self._send()
        if grund.endswith(HELD) and versuche:
            QTimer.singleShot(_LOS_MS, self, lambda: self._send_released(versuche - 1))
        elif grund:
            self._failed(grund)

    def _place(self, fragt: bool) -> None:
        """Mittig unter den Punkt ``_start``, als GO oder als Frage."""
        self._fragt = fragt
        breite = BREITE_FRAGE if fragt else BREITE
        self.setFixedSize(breite, HOEHE)
        ecke = self._start - QPoint(breite // 2, HOEHE // 2)
        bildschirm = QGuiApplication.screenAt(self._start)
        if bildschirm is not None:
            ecke = _inside(ecke, bildschirm.geometry(), breite)
        self.move(ecke)
        self.update()

    def vanish(self) -> None:
        self._takt.stop()
        self._frist.stop()
        self._gedrueckt = False
        # Das Loslassen käme hier nicht mehr an, und das Spiel hielte die
        # Taste für gedrückt.
        for taste in sorted(self._beim_spiel):
            self._pass_on(taste, False)
        self._beim_spiel.clear()
        self.hide()

    def _an_spiel(self, taste: str | None, unten: bool) -> None:
        if taste is None or not unten and taste not in self._beim_spiel:
            return
        (self._beim_spiel.add if unten else self._beim_spiel.discard)(taste)
        self._pass_on(taste, unten)

    def _pruefen(self, zeiger: QPoint | None = None) -> None:
        """Die Maus ist draußen oder das Gong-Fenster zu: weg. Während
        die Taste gedrückt ist, nicht — das Loslassen gehört noch dem Knopf."""
        if self._gedrueckt or self._beim_spiel:
            return
        zeiger = zeiger or QCursor.pos()
        if not (self._per_taste or self._still_wanted()):
            self.vanish()
        elif not self._fragt and time.monotonic() < self._folgt_bis:
            if zeiger != self._start:
                self._start = zeiger
                self._place(fragt=False)
        elif not self.geometry().contains(zeiger):
            self.vanish()

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        event.accept()
        if event.button() != Qt.MouseButton.LeftButton:
            self._an_spiel(_ANDERE.get(event.button()), True)
            return
        if self._gedrueckt:
            return
        self._gedrueckt = True
        bereit = self._ready()
        if not bereit and not self._fragt:
            # Der neue Mittelpunkt ist der Zeiger: gleich viel Platz nach
            # allen Seiten, auch nach einem Klick am Rand.
            self._start = event.globalPosition().toPoint()
            self._place(fragt=True)
            self._gefragt_um = time.monotonic()
            return
        self._gesendet = True
        self._gefragt_um = float("-inf")
        if grund := self._send():
            self._failed(grund)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        """Ein gewohnter Doppelklick beantwortet die Frage nicht, bevor sie
        jemand gelesen hat."""
        event.accept()
        self._an_spiel(_ANDERE.get(event.button()), True)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        event.accept()
        self._an_spiel(_ANDERE.get(event.button()), False)
        if event.button() != Qt.MouseButton.LeftButton or not self._gedrueckt:
            return
        self._gedrueckt = False
        if self._gesendet:
            self.vanish()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt-Name
        maler = QPainter(self)
        maler.fillRect(self.rect(), QColor(GRUND))
        maler.setPen(QPen(QColor(FARBE_FRAGE if self._fragt else FARBE), RAHMEN_PX))
        halb = RAHMEN_PX / 2
        maler.drawRect(self.rect().adjusted(round(halb), round(halb), -round(halb + 0.5),
                                            -round(halb + 0.5)))
        self._schrift.setPixelSize(round(HOEHE * (0.3 if self._fragt else 0.42)))
        maler.setFont(self._schrift)
        maler.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())

    def text(self) -> str:
        return "No mods visible,\ngo anyway?" if self._fragt else "GO >>"


def _inside(ecke: QPoint, flaeche: QRect, breite: int = BREITE) -> QPoint:
    return QPoint(max(flaeche.left(), min(ecke.x(), flaeche.left() + flaeche.width() - breite)),
                  max(flaeche.top(), min(ecke.y(), flaeche.top() + flaeche.height() - HOEHE)))
