"""Der Ring um den Mauszeiger und die kurze Rückmeldung daneben.

Peter, 2026-12-20: "Wenn ich die '^' Taste gedrückt halte bekommt der
Cursor von uns einen 'Ring' als transparenten Button sozusagen. Wenn ich
diesen Button einmal klicke wird der Ring ausgeblendet und ich kann den
dahinter liegenden Knoten anklicken." Der erste Klick macht das Bild, der
zweite startet die Delve: genau der Moment, in dem Stand, Tiefe und Kosten
zusammen auf dem Bildschirm stehen.

**Der Ring ist ein eigenes Fenster, kein abgefangener Klick.** Dafür müsste
jede Mausbewegung durch PoE-VIEW2 laufen, und hinge es, hinge die Maus im
Kampf. So trifft der Klick schlicht ein Fenster, das gerade oben liegt. Im
Spiel erprobt: Der Tooltip des Knotens bleibt stehen, das Spiel merkt vom
ersten Klick nichts.

Ein Tastendruck gibt höchstens ein Bild: Nach dem Klick kommt der Ring erst
wieder, wenn die Taste wirklich losgelassen war. Windows' eigene Sperre
gegen Wiederholungen (``MOD_NOREPEAT``) reicht dafür nicht: Seit nach dem
Klick ``/kills`` getippt wird, meldete es die noch gehaltene Taste als neuen
Druck, und der Ring fing auch den zweiten Klick ab (Peter, 2026-12-20: "Ja
der Ring war fast sofort wieder da").

**Der rote Ring** hält auf (Peter: "können wir den Button blockieren und
eine Meldung anzeigen, wenn man sich versucht in die Mine zu porten ohne
aufgefüllte Flares und Explosives"): Er bleibt nach dem ersten Klick
stehen und fängt auch den zweiten ab. Wer trotzdem will, klickt danach noch
einmal.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from poe_view.ui.theme import DASH_BAD, DASH_OK

log = logging.getLogger(__name__)

RING_PX = 76
_FARBE = "#5adcff"
NOTICE_MS = 5500
_WDA_EXCLUDEFROMCAPTURE = 0x11


def hide_from_capture(fenster: QWidget) -> bool:
    """Das Fenster ist zu sehen, fehlt aber auf jeder Aufnahme: Ring und
    Rückmeldung sollen keine Zahl verdecken. Ab Windows 10 2004; klappt es
    nicht, liegt der Ring eben mit im Bild."""
    if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
        return False
    import ctypes
    from ctypes import wintypes
    setzen = ctypes.windll.user32.SetWindowDisplayAffinity
    setzen.argtypes = [wintypes.HWND, wintypes.DWORD]
    return bool(setzen(int(fenster.winId()), _WDA_EXCLUDEFROMCAPTURE))


def paint_now(fenster: QWidget) -> None:
    """Ein eben gezeigtes Fenster sofort malen, nicht erst, wenn die
    Ereignisschleife dazu kommt. ``repaint`` allein tut nach ``show`` noch
    nichts: Für Qt ist das Fenster erst nach Windows' WM_PAINT zu sehen."""
    if sys.platform == "win32" and QGuiApplication.platformName() == "windows":
        import ctypes
        from ctypes import wintypes
        malen = ctypes.windll.user32.UpdateWindow
        malen.argtypes = [wintypes.HWND]
        malen(int(fenster.winId()))
    fenster.repaint()


_ART = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)


class CursorRing(QWidget):
    """Folgt dem Mauszeiger, solange ``held()`` wahr ist. Der Linksklick ruft
    ``clicked`` sofort beim Drücken, weg ist der Ring beim Loslassen — sonst
    bekäme das Spiel einen halben Klick. Danach kommt ``released``.

    Liefert ``clicked`` wahr, bleibt der Ring rot stehen, bis noch einmal auf
    ihn geklickt oder die Taste losgelassen wird.

    ``started`` läuft, sobald der Ring erscheint — also beim Druck der
    Taste: Dort entsteht das eine Bild (Peter, 2026-12-24: "ein Bild beim
    Hotkey"). Rechts neben dem Ring steht dann, was der Vorrat hergibt
    (``set_badge``)."""

    def __init__(self, held: Callable[[], bool], clicked: Callable[[], bool | None],
                 released: Callable[[], None] = lambda: None,
                 started: Callable[[], None] = lambda: None) -> None:
        super().__init__(None, _ART)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(RING_PX, RING_PX)
        self._held, self._clicked, self._released = held, clicked, released
        self._started = started
        self._badge = SupplyBadge()
        self._gesperrt = False           # schon vor dem Klick klar: reicht nicht
        self._gedrueckt = False
        self._verbraucht = False
        self._haelt_auf = False
        self._wartet = False             # hält, aber die Entscheidung steht noch aus
        self._takt = QTimer(self)
        self._takt.setTimerType(Qt.TimerType.PreciseTimer)
        self._takt.setInterval(8)
        self._takt.timeout.connect(self._folgen)

    def start(self) -> None:
        if self.isVisible() or self._verbraucht:
            return
        self._gedrueckt = self._haelt_auf = self._wartet = self._gesperrt = False
        self._badge.hide()
        self._an_den_zeiger()
        self.show()
        hide_from_capture(self)
        self._takt.start()
        self._started()

    def stop(self) -> None:
        self._takt.stop()
        self._verbraucht = self._gedrueckt = self._haelt_auf = self._wartet = False
        self.hide()

    def hideEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        self._badge.hide()
        super().hideEvent(event)

    def set_badge(self, html: str | None) -> None:
        """Rechts neben dem Ring: ✓/✗ je Vorrat; None blendet es aus."""
        if not html or not self.isVisible():
            self._badge.hide()
            return
        self._badge.label.setText(html)
        self._badge.adjustSize()
        self._badge_an_den_ring()
        self._badge.show()
        hide_from_capture(self._badge)

    def set_blocked(self, gesperrt: bool) -> None:
        """Rot schon vor dem Klick: Für diese Strecke reicht der Vorrat nicht."""
        self._gesperrt = gesperrt
        self.update()

    def _badge_an_den_ring(self) -> None:
        self._badge.move(self.pos() + QPoint(RING_PX + 2, (RING_PX - self._badge.height()) // 2))

    def wait(self) -> None:
        """Hält fest, ohne rot zu werden: Die Entscheidung kommt gleich
        (``confirm_hold`` oder ``release``)."""
        self._wartet = True
        self.update()

    def confirm_hold(self) -> None:
        self._wartet = False
        self.update()

    def release(self) -> None:
        """Doch nicht aufhalten: weg, als wäre der Klick durchgegangen."""
        if self._haelt_auf and not self._gedrueckt:
            self._haelt_auf = self._wartet = False
            self._verbraucht = True
            self.hide()

    def holding(self) -> bool:
        return self.isVisible() and self._haelt_auf

    def _an_den_zeiger(self) -> None:
        self.move(QCursor.pos() - QPoint(RING_PX // 2, RING_PX // 2))
        if self._badge.isVisible():
            self._badge_an_den_ring()

    def _folgen(self) -> None:
        if self._verbraucht:             # unsichtbar, wartet auf das Loslassen
            if not self._held():
                self.stop()
            return
        if not self._gedrueckt and not self._held():
            self.stop()
            return
        self._an_den_zeiger()

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        event.accept()
        # Ein Klick kann noch ankommen, wenn der Ring schon weg ist: Er lag
        # in der Warteschlange, während das Fenster sich neu aufbaute. Ohne
        # laufenden Takt setzte niemand ``_verbraucht`` zurück, und die
        # Taste tat nichts mehr (Peter, 2026-12-26, FALLSTRICKE #135).
        if event.button() == Qt.MouseButton.LeftButton and self._takt.isActive():
            self._gedrueckt = True
            if self._haelt_auf:
                self._haelt_auf = self._wartet = False
                self._gemeldet = True
            else:
                self._gemeldet = False
                self._haelt_auf = bool(self._clicked())

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        event.accept()
        if event.button() == Qt.MouseButton.LeftButton and self._gedrueckt:
            self._gedrueckt = False
            if self._haelt_auf:
                self.update()
            else:
                self._verbraucht = True
                self.hide()
            if not self._gemeldet:
                self._released()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt-Name
        maler = QPainter(self)
        maler.setRenderHint(QPainter.RenderHint.Antialiasing)
        mitte, radius = QPointF(RING_PX / 2, RING_PX / 2), RING_PX / 2 - 5
        # Durch ganz durchsichtige Pixel klickt Windows hindurch, deshalb
        # ist die Fläche mit Deckkraft 3 von 255 gefüllt.
        maler.setBrush(QColor(255, 255, 255, 3))
        maler.setPen(QPen(QColor(0, 0, 0, 170), 7))
        maler.drawEllipse(mitte, radius, radius)
        maler.setBrush(Qt.BrushStyle.NoBrush)
        rot = (self._haelt_auf and not self._wartet) or self._gesperrt
        maler.setPen(QPen(QColor(DASH_BAD if rot else _FARBE), 3))
        maler.drawEllipse(mitte, radius, radius)


class SupplyBadge(QWidget):
    """Das kleine Schild rechts neben dem Ring. Lässt jeden Klick durch."""

    def __init__(self) -> None:
        super().__init__(None, _ART | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setStyleSheet("background: #14181d; color: #ffffff; padding: 3px 7px;"
                                 " font-size: 12pt; border-radius: 4px;")
        aufbau = QVBoxLayout(self)
        aufbau.setContentsMargins(0, 0, 0, 0)
        aufbau.addWidget(self.label)


class Notice(QWidget):
    """Was gelesen wurde, kurz unter dem Zeiger: Der Tooltip eines Knotens
    steht darüber. Lässt jeden Klick durch."""

    def __init__(self) -> None:
        super().__init__(None, _ART | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.text = ""
        aufbau = QVBoxLayout(self)
        aufbau.setContentsMargins(0, 0, 0, 0)
        aufbau.addWidget(self.label)
        self._ende = QTimer(self)
        self._ende.setSingleShot(True)
        self._ende.setInterval(NOTICE_MS)
        self._ende.timeout.connect(self.hide)

    def pop(self, text: str, ok: bool, stelle: QPoint, ms: int = NOTICE_MS,
            html: str | None = None) -> None:
        """``text`` ist die schlichte Fassung (Tests, Log); ``html`` zeigt
        dasselbe gegliedert und farbig, wenn es eine gibt.

        Zu sehen ist das Fenster erst, wenn der neue Text darauf steht: Nach
        dem Hinweis baut sich das Delve-Fenster neu auf, und so lange stand
        an der neuen Stelle noch der alte (Peter, 2026-12-26: "zuerst noch
        der alte dargestellt und dann sichtbar durch den neuen ersetzt")."""
        self.setWindowOpacity(0)
        self.text = text
        self.label.setTextFormat(Qt.TextFormat.RichText if html else Qt.TextFormat.PlainText)
        self.label.setText(html or text)
        self.label.setStyleSheet(
            "background: #14181d; color: #ffffff; padding: 6px 10px; font-size: 11pt;"
            f"border: 2px solid {DASH_OK if ok else DASH_BAD};")
        self.adjustSize()
        ziel = stelle + QPoint(-self.width() // 2, RING_PX // 2 + 10)
        bildschirm = QGuiApplication.screenAt(stelle)
        if bildschirm is not None:
            rand = bildschirm.geometry()
            ziel.setX(max(rand.left(), min(ziel.x(), rand.right() - self.width())))
            ziel.setY(min(ziel.y(), rand.bottom() - self.height()))
        self.move(ziel)
        self.show()
        hide_from_capture(self)
        paint_now(self)
        self.setWindowOpacity(1)
        self._ende.start(ms)
