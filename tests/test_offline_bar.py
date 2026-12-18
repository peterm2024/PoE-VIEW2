"""Rote Leiste "GGG nicht erreichbar" (§ui/offline_bar, FALLSTRICKE #114)."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtGui import QColor

from poe_view.ui import theme
from poe_view.ui.offline_bar import OfflineBar
from poe_view.ui.main_window import MainWindow


def test_the_bar_says_since_when_and_how_old_the_data_is(qapp) -> None:
    leiste = OfflineBar()
    try:
        assert leiste.isHidden()
        leiste.show_offline(datetime(2026, 12, 18, 16, 6, 14), datetime(2026, 12, 18, 16, 6, 0))
        assert not leiste.isHidden()
        assert leiste.label.text() == ("\u26a0 GGG is not reachable since 16:06:14 \u2014 "
                                       "the list shows the state of 16:06:00")
        leiste.show_offline(datetime(2026, 12, 18, 16, 6, 14), None)
        assert "saved data" in leiste.label.text()
        leiste.show_recovering()
        assert "GGG is back" in leiste.label.text()
        leiste.clear()
        assert leiste.isHidden()
    finally:
        leiste.close()


def test_the_bar_colours_are_readable_and_stand_apart_from_the_filter_bar() -> None:
    for dunkel in (True, False):
        grund, schrift = theme.OFFLINE_BAR_COLORS[dunkel]
        assert theme.contrast(QColor(grund), QColor(schrift)) >= 7.0
        assert grund != theme.FILTER_BAR_COLORS[dunkel][0]


def _fenster(qapp):
    win = MainWindow()
    win._last_api_data_at = datetime(2026, 12, 18, 16, 4, 56)
    return win


def test_the_bar_follows_peters_outage_of_2026_12_18(qapp) -> None:
    """16:06:14 502 → Leiste; 16:08:52 Abruf mit altem Stand (kommt VOR
    "online") → Leiste bleibt, jetzt "GGG is back"; der nächste Abruf mit
    Daten → Leiste weg."""
    win = _fenster(qapp)
    try:
        leiste = win._offline_bar
        assert leiste.isHidden()
        win._on_offline_changed(True)
        assert leiste.state == "offline" and not leiste.isHidden()
        assert "16:04:56" in leiste.label.text()
        win._note_api_data()                       # Abruf, der GGG wieder erreicht
        assert leiste.state == "offline"
        win._on_offline_changed(False)
        assert leiste.state == "recovering" and not leiste.isHidden()
        win._note_api_data()                       # der nächste Abruf
        assert leiste.isHidden()
    finally:
        win.worker.stop()
        win.worker.wait(5000)
        win.close()


def test_the_worker_signals_reach_the_bar(qapp) -> None:
    """Die Verdrahtung: Daten aus dem Worker beenden den Nachlauf."""
    win = _fenster(qapp)
    try:
        win._on_offline_changed(True)
        win._on_offline_changed(False)
        win.worker.character_items_loaded.emit("WitchOfPeter", [], True)
        qapp.processEvents()
        assert win._offline_bar.isHidden()
        win._on_offline_changed(True)
        win._on_offline_changed(False)
        win.worker.stash_items_loaded.emit("Covens", "abc", "Tab", [], True)
        qapp.processEvents()
        assert win._offline_bar.isHidden()
    finally:
        win.worker.stop()
        win.worker.wait(5000)
        win.close()


def test_online_without_an_outage_shows_nothing(qapp) -> None:
    win = _fenster(qapp)
    try:
        win._on_offline_changed(False)
        assert win._offline_bar.isHidden()
    finally:
        win.worker.stop()
        win.worker.wait(5000)
        win.close()


def test_the_bar_is_really_painted_red(qapp) -> None:
    """Das gemalte Pixel, nicht der gesetzte Wert (CLAUDE.md)."""
    from PySide6.QtGui import QPalette
    leiste = OfflineBar()
    leiste.resize(600, 30)
    leiste.show_offline(datetime(2026, 12, 18, 16, 6, 14), None)
    try:
        dunkel = leiste.palette().color(QPalette.ColorRole.Window).lightnessF() < 0.5
        bild = leiste.grab().toImage()
        assert bild.pixelColor(3, bild.height() // 2).name() == theme.OFFLINE_BAR_COLORS[dunkel][0]
    finally:
        leiste.close()
