"""Fenster eines Moduls von selbst öffnen, wenn man sein Gebiet betritt
(ARCHITEKTUR §4.95). Peter, 2026-12-27: "entsprechende Fenster automatisch
öffnen, falls gewünscht, wenn man in ein 'Fenstergebiet' portet."
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from poe_view.extras import (Extra, ExtraContext, ExtraSwitch, ZoneChange, all_extras, is_enabled,
                             switch_on)
from poe_view.services.zone_watcher import is_rest_area
from poe_view.ui.kills_reminder import game_window_rect

log = logging.getLogger(__name__)

# So weit darf ein Fenster in das Spiel ragen: Rahmen und Schatten zweier
# Nachbarn überlappen sich um ein paar Pixel, ohne dass man es sieht.
_RAND = 16


def switch_of(extra: Extra) -> ExtraSwitch | None:
    """Das Häkchen dafür, ab Werk aus. ``None``: Das Modul hat kein Gebiet."""
    if extra.area is None:
        return None
    return ExtraSwitch(f"extras/{extra.key}/open_on_enter",
                       f"Open its window when I enter {extra.area.name}", False)


class AutoOpen:
    """Merkt sich je Modul, dass man schon da war: Wer das Fenster selbst
    schließt, will es beim Pendeln ins Hideout nicht jedes Mal wieder. Erst
    wer dazwischen woanders gekämpft hat, kommt neu an."""

    def __init__(self) -> None:
        self._da: set[str] = set()

    def entered(self, context: ExtraContext, zone: ZoneChange) -> None:
        kennung = zone.area_id.strip().lower()
        if not kennung:                         # die Client.txt sagt es nicht
            return
        for extra in all_extras():
            gebiet, schalter = extra.area, switch_of(extra)
            if gebiet is None or schalter is None:
                continue
            try:
                if kennung != gebiet.area_id.lower():
                    if not (is_rest_area(kennung, zone.level) or gebiet.includes(kennung)):
                        self._da.discard(extra.key)
                elif extra.key not in self._da and is_enabled(extra.key) and switch_on(schalter):
                    self._da.add(extra.key)
                    fenster = extra.window()
                    if fenster is None or not fenster.isVisible():
                        extra.open(replace(context, quiet=True))
            except Exception:  # noqa: BLE001 — ein Modul hält das Programm nie auf
                log.exception("Extra %s: von selbst öffnen", extra.key)


def show_window(window: QWidget, context: ExtraContext) -> None:
    """Das Fenster eines Moduls zeigen: nach vorn, wenn man es aus dem Menü
    ruft. Von selbst geöffnet (``context.quiet``) nimmt es dem Spiel weder
    Tastatur noch Maus, und läge es darüber, kommt es nur in die Taskleiste."""
    if not context.quiet:
        # Nur aus dem Minimieren holen: ``showNormal`` nähme auch das Vollbild.
        window.setWindowState(window.windowState() & ~Qt.WindowState.WindowMinimized)
        window.show()
        window.raise_()
        window.activateWindow()
        return
    if covers_game(window):
        window.setWindowState(window.windowState() | Qt.WindowState.WindowMinimized)
    else:       # beides zusammen zeigt Qt nicht minimiert, sondern offen
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    with _no_activation():
        window.show()


@contextmanager
def _no_activation() -> Iterator[None]:
    """Windows aktiviert ein Fenster, das maximiert erscheint, immer; einen
    Befehl "maximiert ohne Fokus" gibt es nicht (nativ gemessen, FALLSTRICKE
    #141). Deshalb lehnt ein Hook, nur für diesen Thread und nur solange, jedes
    Aktivieren ab."""
    if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
        yield
        return
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    art = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user32.SetWindowsHookExW.argtypes = (ctypes.c_int, art, wintypes.HINSTANCE, wintypes.DWORD)
    user32.SetWindowsHookExW.restype = wintypes.HANDLE
    user32.UnhookWindowsHookEx.argtypes = (wintypes.HANDLE,)
    user32.CallNextHookEx.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM,
                                      wintypes.LPARAM)
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    wh_cbt, hcbt_activate = 5, 5

    def pruefen(code: int, wparam: int, lparam: int) -> int:
        return 1 if code == hcbt_activate else user32.CallNextHookEx(None, code, wparam, lparam)
    ruf = art(pruefen)          # muss leben, solange der Hook hängt
    haken = user32.SetWindowsHookExW(wh_cbt, ruf, None, kernel32.GetCurrentThreadId())
    try:
        yield
    finally:
        if haken:
            user32.UnhookWindowsHookEx(haken)


def covers_game(window: QWidget) -> bool:
    """Ob das noch nicht gezeigte Fenster gleich über dem Spiel läge."""
    spiel = game_window_rect()
    if spiel is None:
        return False
    platz = window.geometry()
    eltern = window.parentWidget()
    if not window.testAttribute(Qt.WidgetAttribute.WA_Moved) and eltern is not None:
        # Ohne gemerkten Platz setzt Qt es mitten auf das Hauptfenster.
        platz.moveCenter(eltern.window().frameGeometry().center())
    if window.isMaximized() or window.isFullScreen():
        schirm = QGuiApplication.screenAt(platz.center()) or window.screen()
        platz = QRect(schirm.geometry())
    return platz.intersects(spiel.adjusted(_RAND, _RAND, -_RAND, -_RAND))
