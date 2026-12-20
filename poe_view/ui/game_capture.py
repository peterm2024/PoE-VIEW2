"""Ein Bild des Spielfensters und eine Taste, die es auslöst (§delve_ocr).

Beides nur für Lese-Knopf und Ring (§delve_ring) des Delve-Fensters. Die Taste gehört, solange
sie angemeldet ist, PoE-VIEW2: Windows gibt sie NICHT ans Spiel weiter.
Gesendet wird von hier aus nichts (dafür §game_command).
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QPoint, QRect
from PySide6.QtGui import QCursor, QGuiApplication, QImage

from poe_view.ui import kills_reminder

log = logging.getLogger(__name__)


def grab_game_window(bereich: Callable[[int, int], QRect] | None = None) -> QImage | None:
    """Das Spielfenster, wie es auf dem Bildschirm steht — ``None``, wenn
    keins offen ist. Liegt etwas darüber, ist das mit im Bild. ``bereich``
    bekommt Breite und Höhe und nennt den Ausschnitt; nur der wird
    aufgenommen."""
    spiel = kills_reminder.game_window_rect()
    if spiel is None or spiel.width() < 200 or spiel.height() < 200:
        return None        # minimiert
    bildschirm = QGuiApplication.screenAt(spiel.center())
    if bildschirm is None:
        return None
    # Windows nennt echte Pixel, Qt rechnet in skalierten; die linke obere
    # Ecke eines Bildschirms ist in beiden dieselbe.
    faktor = bildschirm.devicePixelRatio()
    teil = (bereich(spiel.width(), spiel.height()) if bereich is not None
            else QRect(0, 0, spiel.width(), spiel.height()))
    ecke = spiel.topLeft() + teil.topLeft() - bildschirm.geometry().topLeft()
    bild = bildschirm.grabWindow(0, round(ecke.x() / faktor), round(ecke.y() / faktor),
                                 round(teil.width() / faktor),
                                 round(teil.height() / faktor)).toImage()
    bild.setDevicePixelRatio(1.0)
    return None if bild.isNull() else bild


def cursor_in_game() -> QPoint | None:
    """Wo die Maus auf dem Bild von ``grab_game_window()`` steht, in dessen
    Pixeln. Umrechnung wie dort, nur rückwärts."""
    spiel = kills_reminder.game_window_rect()
    maus = QCursor.pos()
    bildschirm = QGuiApplication.screenAt(maus)
    if spiel is None or bildschirm is None:
        return None
    ecke = bildschirm.geometry().topLeft()
    return (maus - ecke) * bildschirm.devicePixelRatio() + ecke - spiel.topLeft()


_MOD_CONTROL, _MOD_NOREPEAT, _VK_F1 = 0x0002, 0x4000, 0x70
_WM_HOTKEY = 0x0312
_HOTKEY_ID = 0xD31
# Die Taste links neben der 1: "^" auf deutschen Tastaturen, "`" auf
# englischen. Benannt nach ihrer Lage (Scancode), der Tastencode folgt aus
# dem Layout.
LEFT_OF_ONE = "^"
_SCANCODE_LINKS_DER_1 = 0x29

# Zur Auswahl: Name -> (Umschalttaste, Taste). F1–F4 bleiben dem Spiel.
HOTKEYS: dict[str, tuple[int, int]] = {
    LEFT_OF_ONE: (0, 0),
    **{f"F{n}": (0, _VK_F1 + n - 1) for n in range(5, 13)},
    **{f"Ctrl+F{n}": (_MOD_CONTROL, _VK_F1 + n - 1) for n in range(5, 13)},
}


def game_is_foreground() -> bool:
    """Ob gerade gespielt wird — nur dann gehört die Taste uns, sonst ließe
    sich in keinem Programm mehr ein "^" tippen."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    vorn = user32.GetForegroundWindow()
    name = ctypes.create_unicode_buffer(64)
    return bool(vorn and user32.GetClassNameW(wintypes.HWND(vorn), name, 64)
                and name.value == "POEWindowClass")


class GlobalHotkey(QAbstractNativeEventFilter):
    """Eine Taste, die auch wirkt, während das Spiel den Fokus hat. Gehalten
    löst sie nur einmal aus (``MOD_NOREPEAT``): ein Druck, ein Bild."""

    def __init__(self, callback: Callable[[], None]) -> None:
        super().__init__()
        self._callback = callback
        self._aktiv = False
        self._taste = 0

    @property
    def active(self) -> bool:
        return self._aktiv

    def held(self) -> bool:
        """Ob die zuletzt angemeldete Taste noch unten ist."""
        import ctypes
        return bool(self._taste and ctypes.windll.user32.GetAsyncKeyState(self._taste) & 0x8000)

    def register(self, name: str) -> bool:
        """``False``, wenn die Taste schon jemand anderem gehört."""
        self.unregister()
        if sys.platform != "win32" or name not in HOTKEYS:
            return False
        import ctypes
        umschalt, taste = HOTKEYS[name]
        taste = taste or ctypes.windll.user32.MapVirtualKeyW(_SCANCODE_LINKS_DER_1, 1)
        if not ctypes.windll.user32.RegisterHotKey(None, _HOTKEY_ID,
                                                   umschalt | _MOD_NOREPEAT, taste):
            return False
        QCoreApplication.instance().installNativeEventFilter(self)
        self._aktiv, self._taste = True, taste
        return True

    def unregister(self) -> None:
        if not self._aktiv:
            return
        import ctypes
        ctypes.windll.user32.UnregisterHotKey(None, _HOTKEY_ID)
        QCoreApplication.instance().removeNativeEventFilter(self)
        self._aktiv = False

    def nativeEventFilter(self, event_type, message):  # noqa: N802 — Qt-Name
        if bytes(event_type) == b"windows_generic_MSG":
            from ctypes import wintypes
            nachricht = wintypes.MSG.from_address(int(message))
            if nachricht.message == _WM_HOTKEY and nachricht.wParam == _HOTKEY_ID:
                self._callback()
                return True, 0
        return False, 0
