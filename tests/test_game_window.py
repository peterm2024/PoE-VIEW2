"""Das Fenster des Spiels: sein Bild, ohne Titelleiste und Rahmen (FALLSTRICKE #144)."""

from __future__ import annotations

import sys

import pytest

from poe_view.ui import kills_reminder


@pytest.mark.skipif(sys.platform != "win32", reason="fragt Windows nach einem Fenster")
@pytest.mark.parametrize("stil, rahmen", [(0x00CF0000, True), (0x80000000, False)])
def test_only_the_content_of_the_window_counts(stil, rahmen) -> None:
    """WS_OVERLAPPEDWINDOW gegen WS_POPUP, beide nie sichtbar."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.CreateWindowExW.restype = wintypes.HWND
    hwnd = user32.CreateWindowExW(0, "STATIC", "Probe", stil, 100, 100, 800, 600, None, None, None, None)
    assert hwnd
    try:
        inhalt = kills_reminder.content_rect(hwnd)
    finally:
        user32.DestroyWindow(wintypes.HWND(hwnd))
    if rahmen:
        assert inhalt.top() > 120 and inhalt.height() < 580 and 100 < inhalt.left() < 120
        assert 760 < inhalt.width() < 800
    else:
        assert inhalt.getRect() == (100, 100, 800, 600)
