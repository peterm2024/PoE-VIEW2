"""Tests für ``ui/game_capture``: nur der gewünschte Ausschnitt, an der
richtigen Stelle. Ohne echtes Spielfenster, ohne echte Taste."""

import pytest
from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QGuiApplication, QPixmap

from poe_view.services import delve_ocr
from poe_view.ui import game_capture as gc


class _Bildschirm:
    def __init__(self, ecke: QPoint, faktor: float) -> None:
        self._ecke, self._faktor, self.aufnahmen = ecke, faktor, []

    def devicePixelRatio(self) -> float:  # noqa: N802
        return self._faktor

    def geometry(self) -> QRect:
        return QRect(self._ecke.x(), self._ecke.y(), 2560, 1440)

    def grabWindow(self, fenster, x, y, b, h) -> QPixmap:  # noqa: N802
        self.aufnahmen.append((fenster, x, y, b, h))
        return QPixmap(round(b * self._faktor), round(h * self._faktor))


@pytest.mark.parametrize(("faktor", "erwartet"), [
    (1.0, (0, 1980, 0, 580, 360)), (1.25, (0, 1584, 0, 464, 288))])
def test_only_the_corner_is_taken(qapp, monkeypatch, faktor, erwartet) -> None:
    """Spiel auf dem linken Monitor (x = -2560), auch bei skaliertem Windows."""
    schirm = _Bildschirm(QPoint(-2560, 0), faktor)
    monkeypatch.setattr(gc.kills_reminder, "game_window_rect",
                        lambda: QRect(-2560, 0, 2560, 1440))
    monkeypatch.setattr(QGuiApplication, "screenAt", staticmethod(lambda punkt: schirm))
    bild = gc.grab_game_window(delve_ocr.corner_rect)
    assert schirm.aufnahmen == [erwartet]
    assert (bild.width(), bild.height()) == (580, 360)


@pytest.mark.parametrize(("faktor", "maus"), [(1.0, QPoint(-1910, 260)),
                                              (1.25, QPoint(-2040, 208))])
def test_the_cursor_is_found_on_the_picture(qapp, monkeypatch, faktor, maus) -> None:
    schirm = _Bildschirm(QPoint(-2560, 0), faktor)
    monkeypatch.setattr(QGuiApplication, "screenAt", staticmethod(lambda punkt: schirm))
    monkeypatch.setattr(gc.QCursor, "pos", staticmethod(lambda: maus))
    monkeypatch.setattr(gc.kills_reminder, "game_window_rect",
                        lambda: QRect(-2560, 60, 2560, 1380))
    assert gc.cursor_in_game() == QPoint(650, 200)
    monkeypatch.setattr(gc.kills_reminder, "game_window_rect", lambda: None)
    assert gc.cursor_in_game() is None


@pytest.mark.parametrize("fenster", [None, QRect(-32000, -32000, 160, 28)])
def test_no_picture_without_a_visible_game(qapp, monkeypatch, fenster) -> None:
    monkeypatch.setattr(gc.kills_reminder, "game_window_rect", lambda: fenster)
    assert gc.grab_game_window() is None


def test_an_unknown_key_is_refused() -> None:
    taste = gc.GlobalHotkey(lambda: None)
    assert taste.register("Alt+F4") is False
    taste.unregister()                      # ohne Anmeldung ohne Wirkung
