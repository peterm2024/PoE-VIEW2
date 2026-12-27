"""Tests für ``ui/game_capture``: nur der gewünschte Ausschnitt, an der
richtigen Stelle. Ohne echtes Spielfenster, ohne echte Taste."""

import pytest
from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent, QPixmap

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


@pytest.mark.parametrize("faktor", [1.0, 1.25])
def test_a_place_on_the_picture_is_found_on_the_screen(qapp, monkeypatch, faktor) -> None:
    """Die Umkehrung von ``cursor_in_game``: Wo die Maus auf dem Bild steht,
    dort liegt sie auch auf dem Bildschirm."""
    schirm = _Bildschirm(QPoint(-2560, 0), faktor)
    monkeypatch.setattr(QGuiApplication, "screenAt", staticmethod(lambda punkt: schirm))
    monkeypatch.setattr(gc.kills_reminder, "game_window_rect",
                        lambda: QRect(-2560, 60, 2560, 1380))
    stelle = gc.game_to_screen(QRect(650, 200, 500, 100))
    assert (stelle.width(), stelle.height()) == (round(500 / faktor), round(100 / faktor))
    monkeypatch.setattr(gc.QCursor, "pos", staticmethod(lambda: stelle.topLeft()))
    assert gc.cursor_in_game() == QPoint(650, 200)


def test_two_keys_do_not_share_a_registration() -> None:
    from poe_view.extras.kingsmarch import recruit_panel
    assert gc.GlobalHotkey(lambda: None)._id != recruit_panel._HOTKEY_ID


@pytest.mark.parametrize("fenster", [None, QRect(-32000, -32000, 160, 28)])
def test_no_picture_without_a_visible_game(qapp, monkeypatch, fenster) -> None:
    monkeypatch.setattr(gc.kills_reminder, "game_window_rect", lambda: fenster)
    assert gc.grab_game_window() is None


def test_an_unknown_key_is_refused() -> None:
    taste = gc.GlobalHotkey(lambda: None)
    assert taste.register("Alt+F4") is False and taste.register("key:x:y:z") is False
    taste.unregister()                      # ohne Anmeldung ohne Wirkung


def test_any_key_can_be_named_and_old_names_still_work() -> None:
    """Peter, 2026-12-20: "den Hotkey frei belegen lassen … Die F-Tasten
    würde ich da auch rausnehmen"."""
    name = gc.custom_key(gc.modifiers_of(True, True, False), 0x75, "Ctrl+Shift+F6")
    assert gc.parse_key(name) == (0x0002 | 0x0004, 0x75)
    assert gc.key_label(name) == "Ctrl+Shift+F6"
    assert gc.parse_key("^") == (0, 0) and gc.key_label("^") == "^ (key left of 1)"
    assert gc.parse_key("F7") == (0, 0x76) and gc.parse_key("Ctrl+F12") == (0x0002, 0x7B)
    assert gc.key_label("F7") == "F7" and gc.parse_key("Alt+F4") is None
    assert gc.parse_key("key:x:y:z") is None and gc.parse_key("key:2") is None
    assert gc.modifiers_of(False, False, True) == 0x0001


def _taste(taste, umschalt=Qt.KeyboardModifier.NoModifier, vk=0x75):
    return QKeyEvent(QEvent.Type.KeyPress, taste, umschalt, 0, vk, 0)


def test_the_key_dialog_takes_the_next_real_key(qapp) -> None:
    dialog = gc.KeyDialog()
    dialog.keyPressEvent(_taste(Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier, 0x11))
    assert dialog.chosen == "" and dialog.result() == 0           # erst die eigentliche Taste
    for nein in (Qt.Key.Key_Return, Qt.Key.Key_Space, Qt.Key.Key_Tab):
        dialog.keyPressEvent(_taste(nein))
        assert dialog.chosen == "" and "cannot be used" in dialog.hint.text()
    dialog.keyPressEvent(_taste(Qt.Key.Key_F6, Qt.KeyboardModifier.ControlModifier
                                | Qt.KeyboardModifier.AltModifier))
    assert dialog.result() == gc.QDialog.DialogCode.Accepted
    assert gc.parse_key(dialog.chosen) == (0x0002 | 0x0001, 0x75)
    assert gc.key_label(dialog.chosen) == "Ctrl+Alt+F6"
    abbruch = gc.KeyDialog()
    abbruch.keyPressEvent(_taste(Qt.Key.Key_Escape, vk=0x1B))
    assert abbruch.result() == gc.QDialog.DialogCode.Rejected and abbruch.chosen == ""
