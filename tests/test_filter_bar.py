"""Leiste "Spaltenfilter aktiv" über der Item-Liste (ARCHITEKTUR §4.62).

Peter, 2026-12-11: Gemerkte Filter können nach einem Neustart Items
ausblenden, ohne dass man es merkt. Gewählt: Filter behalten, aber eine
auffällige Leiste zeigen."""

from __future__ import annotations

from poe_view.api.models import Item
from poe_view.ui.item_table import COLUMNS
from poe_view.ui.main_window import MainWindow

NAME_COL = COLUMNS.index("Name")


def _items() -> list[Item]:
    return [Item.model_validate({"typeLine": name, "baseType": name})
            for name in ("Chaos Orb", "Exalted Orb", "Divine Orb")]


def _schliessen(win) -> None:
    win.worker.stop()
    win.worker.wait(5000)


def test_no_bar_without_a_column_filter(qapp) -> None:
    win = MainWindow()
    try:
        win.table_model.set_items(_items())
        assert win._filter_bar.isHidden()
    finally:
        _schliessen(win)


def test_a_filter_kept_from_the_last_session_is_announced(qapp) -> None:
    win = MainWindow()
    win._apply_column_filter(NAME_COL, "=Chaos Orb")
    _schliessen(win)

    neu = MainWindow()
    try:
        neu.table_model.set_items(_items())    # der Cache bzw. ein Abruf
        assert not neu._filter_bar.isHidden()
        text = neu._filter_bar.label.text()
        assert "from your last session" in text
        assert "Name “=Chaos Orb”" in text
        assert "1 of 3 items shown" in text
    finally:
        _schliessen(neu)


def test_a_filter_set_now_is_not_called_last_session(qapp) -> None:
    win = MainWindow()
    try:
        win.table_model.set_items(_items())
        win._apply_column_filter(NAME_COL, "Orb")
        text = win._filter_bar.label.text()
        assert not win._filter_bar.isHidden()
        assert text.startswith("Column filters active:")
        assert "3 of 3 items shown" in text
    finally:
        _schliessen(win)


def test_touching_a_kept_filter_ends_the_last_session_wording(qapp) -> None:
    win = MainWindow()
    win._apply_column_filter(NAME_COL, "=Chaos Orb")
    _schliessen(win)

    neu = MainWindow()
    try:
        neu.table_model.set_items(_items())
        neu._apply_column_filter(NAME_COL, "Exalted")
        assert neu._filter_bar.label.text().startswith("Column filters active:")
        assert "1 of 3 items shown" in neu._filter_bar.label.text()
    finally:
        _schliessen(neu)


def test_the_button_clears_every_filter_and_hides_the_bar(qapp) -> None:
    from PySide6.QtWidgets import QPushButton
    win = MainWindow()
    try:
        win.table_model.set_items(_items())
        win._apply_column_filter(NAME_COL, "=Chaos Orb")
        assert win.proxy.rowCount() == 1
        knopf = win._filter_bar.findChild(QPushButton)
        knopf.click()
        assert win.proxy.filtered_columns() == set()
        assert win.proxy.rowCount() == 3
        assert win._filter_bar.isHidden()
        assert win._filter_header.filter_text(NAME_COL) == ""
    finally:
        _schliessen(win)


def test_the_counts_follow_a_new_fetch(qapp) -> None:
    """Die Zahl in der Leiste stimmt auch nach einem Abruf mit mehr Items."""
    win = MainWindow()
    try:
        win.table_model.set_items(_items())
        win._apply_column_filter(NAME_COL, "=Chaos Orb")
        win.table_model.set_items(_items() + [Item.model_validate(
            {"typeLine": "Chaos Orb", "baseType": "Chaos Orb"})])
        assert "2 of 4 items shown" in win._filter_bar.label.text()
    finally:
        _schliessen(win)


def test_a_pinned_tab_filter_restored_with_the_view_stays_last_session(qapp) -> None:
    """Beim Start setzt ``_restore_view`` den Tab-Pin nach dem Anwählen
    wieder ein — das ist keine neue Wahl. Gefunden in der nativen Probe
    mit Peters Einstellungen: Die Leiste sagte dort "Column filters
    active" statt "from your last session"."""
    import json

    from poe_view.api.models import Character
    _vorab_einstellen(
        view__last=json.dumps({"league": "Standard", "kind": "character",
                               "key": "WitchOfPeter"}),
        item_table__column_filters=json.dumps({"Tab": "=MainInventory"}))
    win = MainWindow()
    win._current_league = "Standard"
    win._character_items["WitchOfPeter"] = [Item.model_validate({"typeLine": "Chaos Orb"})]
    try:
        win._on_characters([Character.model_validate(
            {"name": n, "class": "Witch", "level": 50, "league": "Standard"})
            for n in ("PeterM", "WitchOfPeter")])
        assert win._current_character_name == "WitchOfPeter"
        assert not win._filter_bar.isHidden()
        assert "from your last session" in win._filter_bar.label.text()
        assert "Tab \u201c=MainInventory\u201d" in win._filter_bar.label.text()
    finally:
        _schliessen(win)


def test_the_bar_is_really_painted_in_its_colour(qapp) -> None:
    """Das gemalte Pixel — ohne Farbe wäre die Leiste so leicht zu
    übersehen wie das Filterfeld selbst."""
    from PySide6.QtGui import QPalette

    from poe_view.ui.column_filter import FilterBar
    from poe_view.ui.theme import FILTER_BAR_COLORS
    bar = FilterBar("zones")
    bar.resize(600, 30)
    bar.update_filters([("Tier", "1")], 4, 206)
    try:
        dunkel = bar.palette().color(QPalette.ColorRole.Window).lightnessF() < 0.5
        bild = bar.grab().toImage()
        assert bild.pixelColor(3, bild.height() // 2).name() == FILTER_BAR_COLORS[dunkel][0]
    finally:
        bar.close()


def _vorab_einstellen(**werte) -> None:
    """Einstellungen setzen, BEVOR ein Fenster entsteht — wie nach dem
    Beenden einer früheren Sitzung."""
    settings = MainWindow._settings(None)
    for key, value in werte.items():
        settings.setValue(key.replace("__", "/"), value)
    settings.sync()
