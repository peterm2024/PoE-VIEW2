"""Häkchen "Selection only" neben dem Suchfeld (§4.11): Die Suche bleibt
in dem, was links ausgewählt ist — Fach, Ordner, mehrere Fächer, Charakter."""
import pytest
from PySide6.QtWidgets import QApplication

from poe_view.api.models import Character, Item, StashTab
from poe_view.ui.item_table import TAB_COL
from poe_view.ui.main_window import MainWindow

CHAR = "WitchOfPeter"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _items(*namen: str) -> list[Item]:
    return [Item.model_validate({"typeLine": n}) for n in namen]


@pytest.fixture
def win(qapp, monkeypatch):
    fenster = MainWindow()
    monkeypatch.setattr(fenster.worker, "submit", lambda job: None)
    fenster._current_league = "Standard"
    blaetter = [StashTab.model_validate({"id": i, "name": n, "type": "PremiumStash"})
                for i, n in (("t1", "Currency"), ("t2", "Maps"), ("t3", "Dump"))]
    fenster._stash_trees["Standard"] = blaetter
    fenster._activate_stash_tree(blaetter)
    fenster._items["Standard"] = {          # t3 ist nie geladen
        "t1": _items("Chaos Orb", "Exalted Orb", "Scroll"),
        "t2": _items("Chaos Map", "Atoll Map"),
    }
    fenster._all_characters = [Character.model_validate(
        {"id": "c1", "name": CHAR, "class": "Witch", "level": 90, "league": "Standard"})]
    fenster._character_items = {CHAR: _items("Chaos Ring", "Gold Ring")}
    yield fenster
    fenster.worker.stop()
    fenster.worker.wait(5000)


def _suche(win, text: str) -> set[str]:
    win._filter_edit.setText(text)
    win._apply_debounced_search_filter()
    return _sichtbar(win)


def _sichtbar(win) -> set[str]:
    return {item.display_name for _, item in win._visible_rows()}


def _char(win) -> None:
    win._on_character_selected(win._all_characters[0])


def test_off_by_default_and_remembered(win, qapp) -> None:
    assert not win._search_limit_toggle.isChecked()
    assert "all tabs" in win._filter_edit.placeholderText()
    win._search_limit_toggle.setChecked(True)
    assert "selection" in win._filter_edit.placeholderText()
    neu = MainWindow()
    try:
        assert neu._search_limit_toggle.isChecked()
        assert "selection" in neu._filter_edit.placeholderText()
    finally:
        neu.worker.stop()
        neu.worker.wait(5000)


def test_searches_only_the_selected_tab(win) -> None:
    win._search_limit_toggle.setChecked(True)
    win._on_stash_selected("t1", "Currency")
    assert _suche(win, "chaos") == {"Chaos Orb"}
    assert "Searching only Currency: 1 of 3 items match" in win._status_msg.text()
    assert win.table.isColumnHidden(TAB_COL)        # weiterhin die Ansicht des Fachs
    assert win.tree.selectedItems()                 # und es bleibt markiert
    assert _suche(win, "") == {"Chaos Orb", "Exalted Orb", "Scroll"}
    assert win._status_msg.text() == "Currency: 3 items"


def test_searches_only_the_selected_folder_and_names_missing_tabs(win) -> None:
    win._search_limit_toggle.setChecked(True)
    win._show_stash_selection(["t2", "t3"])
    assert _suche(win, "chaos") == {"Chaos Map"}
    text = win._status_msg.text()
    assert "Searching only 2 tabs: 1 of 2 items match, 1 tab never loaded" in text


def test_searches_only_the_selected_character(win) -> None:
    win._search_limit_toggle.setChecked(True)
    _char(win)
    assert _suche(win, "chaos") == {"Chaos Ring"}
    assert f"Searching only {CHAR}: 1 of 2" in win._status_msg.text()


def test_the_text_stays_when_something_else_is_selected(win) -> None:
    win._search_limit_toggle.setChecked(True)
    win._on_stash_selected("t1", "Currency")
    _suche(win, "chaos")
    win._on_stash_selected("t2", "Maps")
    assert win._filter_edit.text() == "chaos"
    assert _sichtbar(win) == {"Chaos Map"}
    assert "Searching only Maps: 1 of 2" in win._status_msg.text()
    _char(win)
    assert _sichtbar(win) == {"Chaos Ring"}
    win._show_stash_selection(["t1", "t2"])
    assert _sichtbar(win) == {"Chaos Orb", "Chaos Map"}


def test_a_background_refresh_keeps_search_and_status(win) -> None:
    win._search_limit_toggle.setChecked(True)
    win._on_stash_selected("t1", "Currency")
    _suche(win, "chaos")
    win._on_stash_items("Standard", "t1", "Currency", _items("Chaos Orb", "Chaos Shard"), True)
    assert _sichtbar(win) == {"Chaos Orb", "Chaos Shard"}
    assert "Searching only Currency: 2 of 2" in win._status_msg.text()


def test_nothing_selected_searches_the_league(win) -> None:
    win._search_limit_toggle.setChecked(True)
    win._show_aggregate()
    assert _suche(win, "chaos") == {"Chaos Orb", "Chaos Map", "Chaos Ring"}
    assert "Searching only" not in win._status_msg.text()


@pytest.mark.parametrize("limit", [50_000, 3])      # 3: Suche auf Anforderung (große Liga)
@pytest.mark.parametrize("auswahl, treffer", [
    (lambda w: w._on_stash_selected("t1", "Currency"), {"Chaos Orb"}),
    (lambda w: w._show_stash_selection(["t2", "t3"]), {"Chaos Map"}),
    (_char, {"Chaos Ring"}),
])
def test_the_box_moves_a_running_search_both_ways(win, monkeypatch, limit, auswahl,
                                                  treffer) -> None:
    monkeypatch.setattr(MainWindow, "LIVE_SEARCH_ITEM_LIMIT", limit)
    auswahl(win)
    alle = {"Chaos Orb", "Chaos Map", "Chaos Ring"}
    assert _suche(win, "chaos") == alle
    win._search_limit_toggle.setChecked(True)
    assert win._filter_edit.text() == "chaos"
    assert _sichtbar(win) == treffer
    win._search_limit_toggle.setChecked(False)
    assert _sichtbar(win) == alle


def test_selecting_a_tab_out_of_a_large_league_search_filters_it(win, monkeypatch) -> None:
    """Nach der Suche auf Anforderung ist der Proxy-Filter leer — das
    angeklickte Fach stünde ungefiltert da, obwohl oben ein Text steht."""
    monkeypatch.setattr(MainWindow, "LIVE_SEARCH_ITEM_LIMIT", 3)
    win._search_limit_toggle.setChecked(True)
    win._show_aggregate()
    _suche(win, "chaos")
    win._on_stash_selected("t1", "Currency")
    assert _sichtbar(win) == {"Chaos Orb"}


def test_another_league_continues_the_search_there(win) -> None:
    win._search_limit_toggle.setChecked(True)
    win._on_stash_selected("t1", "Currency")
    _suche(win, "chaos")
    win._stash_trees["Covens"] = []
    win._on_league_changed("Covens")
    assert win._search_all_active


def test_clearing_a_league_search_returns_to_the_character(win) -> None:
    win._on_stash_selected("t1", "Currency")
    _char(win)
    _suche(win, "orb")
    win._on_stash_list(win._stash_trees["Standard"], True)    # frische Liste mittendrin
    _suche(win, "")
    assert _sichtbar(win) == {"Chaos Ring", "Gold Ring"}
    assert win._current_character_name == CHAR


def test_a_fresh_tab_list_fills_a_large_search_again(win, monkeypatch) -> None:
    """Sonst bliebe die Trefferliste leer, bis jemand weitertippt."""
    monkeypatch.setattr(MainWindow, "LIVE_SEARCH_ITEM_LIMIT", 3)
    _suche(win, "chaos")
    win._search_debounce.stop()
    win._on_stash_list(win._stash_trees["Standard"], True)
    assert win._search_debounce.isActive()


def test_the_search_field_gives_way_before_the_box_disappears(win, qapp) -> None:
    """Ins "»"-Menü gerutscht, begrenzte das Häkchen die Suche unsichtbar.
    Schriftunabhängig: 60 px weniger, als die Zeile gern hätte (nativ
    gemessen passt sie bis zur Mindestbreite des Fensters von 800 px)."""
    win.show()
    zeile = win._filter_edit.parentWidget()
    win.resize(zeile.sizeHint().width() - 60, 700)
    qapp.processEvents()
    assert zeile.width() < zeile.sizeHint().width()
    assert win._search_limit_toggle.isVisible()
    assert win._filter_edit.width() < 260
