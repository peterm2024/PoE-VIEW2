"""„✓ 10 map mods“ — die Bestätigung nach GO oder der Taste für Karten.

Peter, 2026-12-28: "wir brauchen eine kurze dezente Bestätigung dass die
Mods gelesen wurden." Die Statusleiste sieht im Spiel niemand. Der Hinweis
steht knapp über der Maus, wo eben noch GO war, ohne Rahmen und Ton, und
blendet von selbst aus. Klicks gehen hindurch, den Fokus nimmt er nie.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QLabel

from poe_view.ui.go_button import FARBE, GRUND

STEHT_MS = 1_000
BLENDET_MS = 400
# Über dem Zeiger (Peter, 2026-12-29: "oberhalb der Maus anzeigen, damit sie
# nicht verdeckt wird"). Am oberen Rand darunter, dort braucht es mehr
# Abstand: Der Zeiger reicht von seiner Spitze nach unten.
ABSTAND_PX, ABSTAND_UNTEN_PX = 14, 34


class MapNote(QLabel):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setTextFormat(Qt.TextFormat.PlainText)
        # Dieselben Farben wie der Knopf, 14,9:1.
        self.setStyleSheet(f"background: {GRUND}; color: {FARBE};"
                           " padding: 4px 10px; font-size: 12pt;")
        self._blende = QPropertyAnimation(self, b"windowOpacity", self)
        self._blende.setDuration(BLENDET_MS)
        self._blende.setStartValue(1.0)
        self._blende.setEndValue(0.0)
        self._blende.finished.connect(self.hide)
        self._steht = QTimer(self)
        self._steht.setSingleShot(True)
        self._steht.setInterval(STEHT_MS)
        self._steht.timeout.connect(self._blende.start)

    def pop(self, zahl: int, zeiger: QPoint | None = None) -> None:
        self._blende.stop()
        zeiger = QCursor.pos() if zeiger is None else zeiger
        self.setText(f"✓ {zahl} map mod{'' if zahl == 1 else 's'}")
        self.adjustSize()
        ecke = zeiger + QPoint(-self.width() // 2, -ABSTAND_PX - self.height())
        bildschirm = QGuiApplication.screenAt(zeiger)
        if bildschirm is not None:
            rand = bildschirm.geometry()
            if ecke.y() < rand.top():
                ecke.setY(zeiger.y() + ABSTAND_UNTEN_PX)
            ecke.setX(max(rand.left(), min(ecke.x(), rand.right() + 1 - self.width())))
        self.move(ecke)
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        self._steht.start()
