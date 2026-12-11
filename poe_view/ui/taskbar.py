"""Eigener Taskleisten-Knopf für Nebenfenster, die man minimieren kann.

Peter, 2026-12-12: "Wenn ich mein 'Passive tree' Fenster minimiere, kann
ich es nicht mehr wiederherstellen, da es in der Taskleiste nicht
auftaucht und auch nicht mit ALT+Tab erreichbar ist."

**Warum:** Baum, Zonen-Tabelle und Mod-Album sind Dialoge MIT Eltern
(dem Hauptfenster). Unter Windows sind das "owned windows": Sie stehen
immer über dem Hauptfenster und schließen mit ihm. Dafür bekommen sie
keinen Taskleisten-Knopf und keinen Platz in Alt+Tab. Minimiert
schrumpfen sie zu einer kleinen Titelleiste unten links auf dem Desktop,
meist unter anderen Fenstern verborgen. Mit dem erweiterten Stil
``WS_EX_APPWINDOW`` bekommt ein owned window trotzdem einen eigenen Knopf
(und Alt+Tab), und die Eigentümer-Beziehung bleibt.

**Wann gesetzt:** Bei jedem ``Show``-Ereignis. Qt schickt es, bevor
Windows das Fenster zeigt. Die Taskleiste wertet den Stil beim Zeigen
aus, ein später gesetzter Stil griffe erst beim nächsten Zeigen. Und Qt
baut das native Fenster bei manchen Änderungen (``setWindowFlag``) neu,
mit frischem Stil — deshalb jedes Mal, nicht nur einmal
(FALLSTRICKE #104).

Außerhalb von Windows (und offscreen in den Tests) tut das nichts.
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

GWL_EXSTYLE = -20
WS_EX_APPWINDOW = 0x00040000


def _native() -> bool:
    return sys.platform == "win32" and QGuiApplication.platformName() == "windows"


def ex_style(widget: QWidget) -> int | None:
    """Der erweiterte Fensterstil, ``None`` ohne natives Windows-Fenster."""
    if not _native():
        return None
    import ctypes
    user32 = ctypes.windll.user32
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    return int(user32.GetWindowLongPtrW(int(widget.winId()), GWL_EXSTYLE))


def _set_app_window(widget: QWidget) -> None:
    stil = ex_style(widget)
    if stil is None or stil & WS_EX_APPWINDOW:
        return
    import ctypes
    user32 = ctypes.windll.user32
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowLongPtrW(int(widget.winId()), GWL_EXSTYLE, stil | WS_EX_APPWINDOW)


class _ShowFilter(QObject):
    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt-API)
        if event.type() == QEvent.Type.Show and isinstance(watched, QWidget):
            _set_app_window(watched)
        return False


def show_in_taskbar(widget: QWidget) -> None:
    """``widget`` bekommt beim Zeigen einen eigenen Taskleisten-Knopf."""
    filt = _ShowFilter(widget)   # gehört dem Fenster, lebt und stirbt mit ihm
    widget.installEventFilter(filt)
