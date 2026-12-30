"""Ein Bild des Spielfensters und eine Taste, die es auslöst.

Für die Module (§extras/api): Lese-Knopf und Ring von Delve und Raulfs
Arbeiterliste in Kingsmarch. Die Taste gehört, solange
sie angemeldet ist, PoE-VIEW2: Windows gibt sie NICHT ans Spiel weiter.
Gesendet wird von hier aus nichts (dafür §game_command).
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QPoint, QRect, Qt
from PySide6.QtGui import QCursor, QGuiApplication, QImage, QKeySequence
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout, QWidget

from poe_view.ui import kills_reminder

log = logging.getLogger(__name__)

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


def game_to_screen(stelle: QRect) -> QRect:
    """Ein Rechteck auf dem Bild von ``grab_game_window()`` in den
    Koordinaten, in denen Qt Fenster setzt: die Umkehrung von
    ``cursor_in_game``."""
    spiel = kills_reminder.game_window_rect()
    bildschirm = QGuiApplication.screenAt(spiel.center()) if spiel is not None else None
    if bildschirm is None:
        return QRect(stelle)
    ecke, faktor = bildschirm.geometry().topLeft(), bildschirm.devicePixelRatio()
    echt = stelle.translated(spiel.topLeft() - ecke)
    return QRect(ecke.x() + round(echt.x() / faktor), ecke.y() + round(echt.y() / faktor),
                 round(echt.width() / faktor), round(echt.height() / faktor))


_MOD_ALT, _MOD_CONTROL, _MOD_SHIFT, _MOD_NOREPEAT, _VK_F1 = 0x0001, 0x0002, 0x0004, 0x4000, 0x70
_WM_HOTKEY = 0x0312
_HOTKEY_ID = 0xD31
# Die Taste links neben der 1: "^" auf deutschen Tastaturen, "`" auf
# englischen. Benannt nach ihrer Lage (Scancode), der Tastencode folgt aus
# dem Layout.
LEFT_OF_ONE = "^"
_SCANCODE_LINKS_DER_1 = 0x29

# Früher zur Auswahl, jetzt frei wählbar (Peter, 2026-12-20: "Die F-Tasten
# würde ich da auch rausnehmen"). Gespeicherte Namen gelten weiter.
_FRUEHER: dict[str, tuple[int, int]] = {
    **{f"F{n}": (0, _VK_F1 + n - 1) for n in range(5, 13)},
    **{f"Ctrl+F{n}": (_MOD_CONTROL, _VK_F1 + n - 1) for n in range(5, 13)},
}
# Eine frei gewählte Taste: "key:<Umschalttasten>:<Tastencode>:<Name>".
_FREI = "key:"


def custom_key(mods: int, vk: int, label: str) -> str:
    """Der gespeicherte Name einer frei gewählten Taste."""
    return f"{_FREI}{mods}:{vk}:{label}"


def parse_key(name: str) -> tuple[int, int] | None:
    """(Umschalttasten, Tastencode) — beim "^" ist der Code 0, er folgt aus
    dem Tastaturlayout. ``None`` bei Unbekanntem."""
    if name == LEFT_OF_ONE:
        return 0, 0
    if name in _FRUEHER:
        return _FRUEHER[name]
    if name.startswith(_FREI):
        try:
            mods, vk, _label = name[len(_FREI):].split(":", 2)
            return int(mods), int(vk)
        except ValueError:
            return None
    return None


def virtual_key(name: str) -> tuple[int, int] | None:
    """Wie ``parse_key``, das "^" schon in den Code dieser Tastatur übersetzt."""
    taste_von = parse_key(name)
    if sys.platform != "win32" or taste_von is None:
        return None
    import ctypes
    umschalt, taste = taste_von
    return umschalt, taste or ctypes.windll.user32.MapVirtualKeyW(_SCANCODE_LINKS_DER_1, 1)


def key_label(name: str) -> str:
    """Wie die Taste im Fenster heißt."""
    if name == LEFT_OF_ONE:
        return "^ (key left of 1)"
    if name.startswith(_FREI):
        return name[len(_FREI):].split(":", 2)[-1]
    return name


def modifiers_of(ctrl: bool, shift: bool, alt: bool) -> int:
    return (_MOD_CONTROL if ctrl else 0) | (_MOD_SHIFT if shift else 0) | (_MOD_ALT if alt else 0)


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

    def __init__(self, callback: Callable[[], None], hotkey_id: int = _HOTKEY_ID) -> None:
        """``hotkey_id``: je Taste eine eigene, sonst nähme die zweite der
        ersten die Anmeldung weg."""
        super().__init__()
        self._callback = callback
        self._id = hotkey_id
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
        taste_von = virtual_key(name)
        if taste_von is None:
            return False
        import ctypes
        umschalt, taste = taste_von
        if not ctypes.windll.user32.RegisterHotKey(None, self._id,
                                                   umschalt | _MOD_NOREPEAT, taste):
            return False
        QCoreApplication.instance().installNativeEventFilter(self)
        self._aktiv, self._taste = True, taste
        return True

    def unregister(self) -> None:
        if not self._aktiv:
            return
        import ctypes
        ctypes.windll.user32.UnregisterHotKey(None, self._id)
        QCoreApplication.instance().removeNativeEventFilter(self)
        self._aktiv = False

    def nativeEventFilter(self, event_type, message):  # noqa: N802 — Qt-Name
        if bytes(event_type) == b"windows_generic_MSG":
            from ctypes import wintypes
            nachricht = wintypes.MSG.from_address(int(message))
            if nachricht.message == _WM_HOTKEY and nachricht.wParam == self._id:
                self._callback()
                return True, 0
        return False, 0


class KeyDialog(QDialog):
    """Fragt nach einer Taste: Die nächste, die gedrückt wird, samt Ctrl,
    Shift oder Alt. ``chosen`` ist danach ihr Name (§custom_key)."""

    # Ohne die geht im Spiel nichts mehr: Chat, Bestätigen, Ausweichen.
    _NICHT = {Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab, Qt.Key.Key_Backtab,
              Qt.Key.Key_Space, Qt.Key.Key_Backspace}
    _UMSCHALT = {Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta,
                 Qt.Key.Key_AltGr, Qt.Key.Key_CapsLock}

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Choose a key")
        self.chosen = ""
        self.hint = QLabel(
            "Press the key you want to use,\n"
            "with Ctrl, Shift or Alt if you like.\n\n"
            "While Path of Exile is in front, the game may no longer\n"
            "see this key. Esc cancels.")
        aufbau = QVBoxLayout(self)
        aufbau.addWidget(self.hint)

    def keyPressEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        taste = Qt.Key(event.key())
        if taste in self._UMSCHALT:
            return                      # erst mit der eigentlichen Taste
        if taste == Qt.Key.Key_Escape:
            self.reject()
            return
        umschalt = event.modifiers()
        if (taste in self._NICHT or umschalt & Qt.KeyboardModifier.MetaModifier
                or not event.nativeVirtualKey()):
            self.hint.setText("That key cannot be used, the game or Windows needs it.\n"
                              "Press another one, or Esc to cancel.")
            return
        name = QKeySequence(event.keyCombination()).toString(
            QKeySequence.SequenceFormat.NativeText)
        self.chosen = custom_key(modifiers_of(
            bool(umschalt & Qt.KeyboardModifier.ControlModifier),
            bool(umschalt & Qt.KeyboardModifier.ShiftModifier),
            bool(umschalt & Qt.KeyboardModifier.AltModifier)), event.nativeVirtualKey(), name)
        self.accept()
