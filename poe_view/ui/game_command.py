"""Der einzige Befehl, den PoE-VIEW2 ans Spiel schickt: ``/kills``.

Peter, 2026-12-20: "Dürfen wir nach Betätigen des Ring Buttons auch ein
/kills an PoE schicken?" GGGs Makro-Regeln erlauben es
(docs/api-notes/ggg-api.md): von Hand ausgelöst, eine Aktion je Auslösung,
und "sending a single chat message or command counts as one action".

Deshalb gibt es hier bewusst keine Funktion für beliebige Befehle. Die
Aufrufer sind Klicks und Tastendrücke: auf den Ring des Moduls Delve, auf
den GO-Knopf unter der Maus (§go_button, 2026-12-21) und die Taste für
Karten (§map_key, 2026-12-28) — nie ein Timer, nie das Log,
nie ein gelesenes Bild, und nur, wenn der Spieler es eingeschaltet hat.

Enter, Text und Enter gehen in EINEM Rutsch hinaus, damit sich kein echter
Tastendruck dazwischenschiebt. Im Spiel erprobt (2026-12-20): 9 von 9
beantwortet, nach rund 0,1 Sekunden, auch mit gehaltener Ring-Taste und
offener Karte.
"""

from __future__ import annotations

import ctypes
import logging
import sys

from poe_view.ui.game_capture import game_is_foreground

log = logging.getLogger(__name__)

_TEXT = "/kills"
_UP, _UNICODE = 0x0002, 0x0004
_VK_RETURN, _SCAN_RETURN = 0x0D, 0x1C
# Mit einer davon hieße das Enter etwas anderes: Alt+Enter schaltet das
# Vollbild um, Ctrl+Enter antwortet auf die letzte Nachricht.
_MODIFIERS = ((0x10, "Shift"), (0x11, "Ctrl"), (0x12, "Alt"), (0x5B, "Windows"),
              (0x5C, "Windows"))


class _KeyInput(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32),
                ("dwExtraInfo", ctypes.c_size_t)]


class _MouseInput(ctypes.Structure):
    """Ungenutzt, gibt der Union nur ihre richtige Größe."""

    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("mouseData", ctypes.c_uint32),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32),
                ("dwExtraInfo", ctypes.c_size_t)]


class _Union(ctypes.Union):
    _fields_ = [("ki", _KeyInput), ("mi", _MouseInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("u", _Union)]


def key_sequence() -> list[tuple[int, int, int]]:
    """(Taste, Scancode oder Zeichen, Merkmale) — jede gedrückt und wieder los."""
    enter = [(_VK_RETURN, _SCAN_RETURN, 0), (_VK_RETURN, _SCAN_RETURN, _UP)]
    text = [(0, ord(z), _UNICODE | los) for z in _TEXT for los in (0, _UP)]
    return enter + text + enter


def _send(folge: list[tuple[int, int, int]]) -> bool:
    felder = (_Input * len(folge))(*(
        _Input(1, _Union(ki=_KeyInput(taste, scan, merkmale, 0, 0)))
        for taste, scan, merkmale in folge))
    return ctypes.windll.user32.SendInput(len(folge), felder,
                                          ctypes.sizeof(_Input)) == len(folge)


def _held_modifier() -> str:
    zustand = ctypes.windll.user32.GetAsyncKeyState
    return next((name for taste, name in _MODIFIERS if zustand(taste) & 0x8000), "")


# So endet der Grund, wenn nur eine Umschalttaste im Weg war.
HELD = " is held down"


def send_kills() -> str:
    """EINMAL ``/kills``. Zurück kommt der Grund, falls nichts gesendet
    wurde — sonst landete der Text in einem fremden Fenster."""
    if sys.platform != "win32" or not game_is_foreground():
        return "Path of Exile is not in front"
    if taste := _held_modifier():
        return taste + HELD
    if not _send(key_sequence()):
        log.warning("/kills: Windows hat die Eingabe nicht angenommen")
        return "Windows refused the input"
    return ""
