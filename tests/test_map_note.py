"""„✓ 10 map mods“ (§map_note). Peter, 2026-12-28: "eine kurze dezente
Bestätigung dass die Mods gelesen wurden"."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QAbstractAnimation, QPoint, Qt
from PySide6.QtGui import QCursor, QGuiApplication

from poe_view.services import map_mods
from poe_view.ui import main_window
from poe_view.ui.map_note import BLENDET_MS, MapNote


@pytest.fixture
def hinweis(qapp):
    h = MapNote()
    yield h
    h.close()
    h.deleteLater()


def test_it_says_how_many_just_above_the_mouse(hinweis) -> None:
    """Peter, 2026-12-29: "oberhalb der Maus anzeigen, damit sie nicht verdeckt wird"."""
    hinweis.pop(10, QPoint(400, 300))
    assert hinweis.isVisible() and hinweis.text() == "✓ 10 map mods"
    assert abs(hinweis.geometry().center().x() - 400) <= 1 and hinweis.geometry().bottom() < 300
    hinweis.pop(1, QPoint(400, 300))
    assert hinweis.text() == "✓ 1 map mod"


def test_it_follows_the_mouse_until_it_is_gone(hinweis, monkeypatch) -> None:
    """Peter, 2026-12-29: "die habe ich nicht gesehen"."""
    hinweis.pop(10, QPoint(400, 300))
    monkeypatch.setattr(QCursor, "pos", lambda: QPoint(200, 500))
    assert hinweis._folgt.isActive()
    hinweis._folgt.timeout.emit()
    assert abs(hinweis.geometry().center().x() - 200) <= 1
    assert 400 < hinweis.geometry().bottom() < 500
    hinweis.hide()
    assert not hinweis._folgt.isActive()


def test_the_time_starts_when_it_can_be_seen(hinweis) -> None:
    """War das Programm gerade beschäftigt, liefe sie sonst vorher ab."""
    hinweis.pop(10, QPoint(400, 300))
    hinweis._steht.stop()
    hinweis.grab()
    assert hinweis._steht.isActive()
    hinweis._steht.stop()
    hinweis.grab()                          # nur beim ersten Mal
    assert not hinweis._steht.isActive()


def test_it_never_takes_clicks_or_the_focus(hinweis) -> None:
    for merkmal in (Qt.WindowType.WindowTransparentForInput,
                    Qt.WindowType.WindowDoesNotAcceptFocus):
        assert hinweis.windowFlags() & merkmal
    assert hinweis.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


def test_it_fades_and_comes_back_at_full_strength(hinweis) -> None:
    hinweis.pop(3, QPoint(400, 300))
    assert hinweis._steht.isActive()
    hinweis._steht.timeout.emit()
    hinweis._blende.setCurrentTime(BLENDET_MS // 2)
    assert 0 < hinweis.windowOpacity() < 1
    hinweis.pop(4, QPoint(400, 300))
    assert hinweis.windowOpacity() == 1
    assert hinweis._blende.state() == QAbstractAnimation.State.Stopped
    hinweis._steht.timeout.emit()
    hinweis._blende.setCurrentTime(BLENDET_MS)
    assert not hinweis.isVisible()


def test_it_stays_on_the_screen(hinweis) -> None:
    schirm = QGuiApplication.primaryScreen().geometry()
    for ecke in (schirm.topLeft(), schirm.topRight(), schirm.bottomLeft(), schirm.bottomRight()):
        hinweis.pop(10, ecke)
        assert schirm.contains(hinweis.geometry())
        assert not hinweis.geometry().contains(ecke)


@pytest.mark.parametrize("gespeichert, vorn", [(False, True), (True, False)])
def test_no_note_without_a_saved_reading_or_the_game(monkeypatch, gespeichert, vorn) -> None:
    monkeypatch.setattr(map_mods, "remember", lambda _datei, _karte: gespeichert)
    monkeypatch.setattr(main_window, "game_is_foreground", lambda: vorn)
    gezeigt: list[int] = []
    fenster = SimpleNamespace(_client_log_path=None, _account_name="", _on_status=lambda _t: None,
                              _map_note=SimpleNamespace(pop=gezeigt.append))
    main_window.MainWindow._keep_map_mods(fenster, map_mods.Reading(
        "2026-12-28T15:00:00", "MapWorldsPort", "Port", 83, "7", "", ["A"]))
    assert gezeigt == []


def test_the_window_makes_its_own_note(qapp, monkeypatch) -> None:
    monkeypatch.setattr(map_mods, "remember", lambda _datei, _karte: True)
    monkeypatch.setattr(main_window, "game_is_foreground", lambda: True)
    win = main_window.MainWindow()
    try:
        win._keep_map_mods(map_mods.Reading("2026-12-28T15:00:00", "MapWorldsPort", "Port", 83,
                                            "7", "Covens", ["A", "B"]))
        assert win._map_note.isVisible() and win._map_note.text() == "✓ 2 map mods"
        win.close()
        assert not win._map_note.isVisible()
    finally:
        win.worker.stop()
        win.worker.wait(5000)
