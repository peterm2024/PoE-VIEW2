"""Markierung des angezeigten Eintrags (ARCHITEKTUR §4.70): immer nur in
EINER der beiden Listen, und immer dort, wessen Items die Tabelle zeigt."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem

from poe_view.api.models import Character, Item, StashTab
from poe_view.ui import shown_marker
from poe_view.ui.main_window import MainWindow
from poe_view.ui.theme import SHOWN_COLORS, contrast

CHAR = "WitchOfPeter"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _char(name: str) -> Character:
    return Character.model_validate({"id": name, "name": name, "class": "Witch",
                                     "league": "Standard", "level": 90})


def _items(*names: str) -> list[Item]:
    return [Item.model_validate({"id": n, "typeLine": n, "inventoryId": "MainInventory"})
            for n in names]


@pytest.fixture
def win(qapp, monkeypatch):
    w = MainWindow()
    w._current_league = "Standard"
    w.jobs = []
    monkeypatch.setattr(w.worker, "submit", w.jobs.append)
    tabs = [StashTab.model_validate({"id": i, "name": n, "type": "PremiumStash"})
            for i, n in (("t1", "Currency"), ("t2", "Maps"), ("t3", "Neu"))]
    w._stash_trees["Standard"] = tabs
    w._items["Standard"] = {"t1": _items("Chaos Orb"), "t2": _items("Atoll Map")}
    w._activate_stash_tree(tabs)
    w._character_items[CHAR] = _items("Gold Ring")
    w._character_items["PeterM"] = _items("Iron Ring")
    w._on_characters([_char(CHAR), _char("PeterM")])
    yield w
    w.worker.stop()
    w.worker.wait(5000)


def _click_tab(w, *ids: str) -> None:
    w.tree.clearSelection()
    for i in ids:
        w.tree._stash_nodes[i].setSelected(True)
    w.tree.itemClicked.emit(w.tree._stash_nodes[ids[-1]], 0)


def _click_char(w, name: str) -> None:
    char = w.character_list.select_name(name)
    w.character_list.character_selected.emit(char)


def _marked(w) -> tuple[set[str], str | None]:
    return set(w.tree._shown), w.character_list._shown


def _grey(w) -> tuple[list[str], list[str]]:
    return ([n.text(0) for n in w.tree.selectedItems()],
            [i.text().split(" ")[0] for i in w.character_list.selectedItems()])


def test_the_marker_is_only_ever_in_one_of_the_two_lists(win) -> None:
    """Peters Fall: Der Charakter blieb markiert, obwohl rechts das
    Truhenfach stand — beide Listen sahen gleich aktiv aus."""
    _click_char(win, CHAR)
    assert _marked(win) == (set(), CHAR)
    assert _grey(win) == ([], [CHAR])

    _click_tab(win, "t1")
    assert _marked(win) == ({"t1"}, None)
    assert _grey(win) == (["Currency"], [])

    _click_char(win, "PeterM")
    assert _marked(win) == (set(), "PeterM")
    assert _grey(win) == ([], ["PeterM"])


def test_the_marker_follows_the_table_not_the_click(win) -> None:
    """Ein noch nie geladenes Fach: Bis die Items da sind, zeigt die
    Tabelle weiter den Charakter."""
    _click_char(win, CHAR)
    _click_tab(win, "t3")
    assert _marked(win) == (set(), CHAR)
    assert _grey(win) == (["Neu"], [])

    # Ein stilles Aktualisieren dazwischen nimmt dem Klick nicht sein Grau.
    win._on_character_items(CHAR, _items("Gold Ring"), True)
    assert _grey(win) == (["Neu"], [])

    win._on_stash_items("Standard", "t3", "Neu", _items("Exalted Orb"), False)
    assert _marked(win) == ({"t3"}, None)


def test_several_tabs_are_all_marked(win) -> None:
    _click_char(win, CHAR)
    _click_tab(win, "t1", "t2")
    assert _marked(win) == ({"t1", "t2"}, None)
    assert _grey(win) == (["Currency", "Maps"], [])


def test_a_background_refresh_does_not_replace_several_tabs(win) -> None:
    """Der Charakter wird bei einer Mehrfachauswahl weiter aktualisiert;
    die Tabelle sprang dabei zu ihm zurück."""
    _click_char(win, CHAR)
    _click_tab(win, "t1", "t2")
    win._on_character_items(CHAR, _items("Gold Ring"), True)
    assert _marked(win) == ({"t1", "t2"}, None)
    assert win.table_model.rowCount() == 2

    _click_char(win, CHAR)
    assert _marked(win) == (set(), CHAR)


def test_search_and_all_tabs_mark_nothing(win) -> None:
    _click_char(win, CHAR)
    win._filter_edit.setText("orb")
    assert _marked(win) == (set(), None)
    assert _grey(win) == ([], [])

    _click_tab(win, "t2")
    assert _marked(win) == ({"t2"}, None)
    win._show_aggregate()
    assert _marked(win) == (set(), None)


def test_leaving_the_search_returns_to_the_marked_tab(win) -> None:
    _click_tab(win, "t2")
    win._filter_edit.setText("orb")
    win.tree.highlight_stash("t1")           # Herkunft einer Trefferzeile
    assert _marked(win) == (set(), None)
    win._filter_edit.clear()
    assert _marked(win) == ({"t2"}, None)
    assert _grey(win) == (["Maps"], [])


def test_the_refresh_button_of_another_tab_moves_the_marker(win) -> None:
    _click_tab(win, "t1")
    win._on_stash_refresh("t2", "Maps")
    win._on_stash_items("Standard", "t2", "Maps", _items("Atoll Map"), False)
    assert _marked(win) == ({"t2"}, None)
    assert _grey(win) == (["Maps"], [])


def test_the_lists_can_be_rebuilt_without_bringing_a_stale_marker_back(win) -> None:
    """Die Charakterliste baut sich bei jedem Levelaufstieg neu auf."""
    _click_char(win, CHAR)
    _click_tab(win, "t1")
    win.character_list.set_characters([_char(CHAR), _char("PeterM")])
    assert _grey(win) == (["Currency"], [])


def test_changing_the_league_clears_the_marker(win) -> None:
    _click_tab(win, "t1")
    win._on_league_changed("Hardcore")
    assert _marked(win) == (set(), None)


def test_the_status_line_names_what_is_kept_up_to_date(win) -> None:
    win._refresh_mode = "single"
    _click_char(win, CHAR)
    assert f"— {CHAR} — next update in" in win._refresh_state_text()
    _click_tab(win, "t1")
    assert '— tab "Currency" — next update in' in win._refresh_state_text()
    win._refresh_mode = "stash"              # reihum, kein festes Ziel
    assert win._refresh_target_text() == ""
    win._refresh_mode = "auto"
    assert win._refresh_target_text() == 'tab "Currency" + other tabs — '
    win._current_tab_name = "x" * 80
    assert len(win._refresh_target_text()) < 55


# --- Farben ------------------------------------------------------------- #

@pytest.mark.parametrize("dunkel, text", [(True, "#ffffff"), (False, "#000000")])
def test_text_and_bar_stand_out_on_the_ground(dunkel, text) -> None:
    grund, balken = map(QColor, SHOWN_COLORS[dunkel])
    assert contrast(QColor(text), grund) >= 7
    assert contrast(balken, grund) >= 3


def _option(win, node, ausgewaehlt: bool = True) -> QStyleOptionViewItem:
    option = QStyleOptionViewItem()
    option.palette = QPalette(QColor("#ffffff"), QColor("#202020"))
    option.palette.setColor(QPalette.ColorRole.Base, QColor("#1e1e1e"))
    option.state = QStyle.StateFlag.State_Enabled
    if ausgewaehlt:
        option.state |= QStyle.StateFlag.State_Selected
    win.tree.itemDelegate().initStyleOption(option, win.tree.indexFromItem(node, 0))
    return option


def test_a_faded_name_becomes_readable_on_the_marker(win) -> None:
    from PySide6.QtGui import QBrush
    node = win.tree._stash_nodes["t1"]
    node.setForeground(0, QBrush(QColor("#787878")))       # altes Fach, abgeblendet
    _click_tab(win, "t2")
    assert _option(win, node).palette.color(QPalette.ColorRole.Text).name() == "#787878"
    _click_tab(win, "t1")
    node.setForeground(0, QBrush(QColor("#787878")))
    option = _option(win, node)
    assert option.palette.color(QPalette.ColorRole.Text).name() == "#ffffff"
    assert not option.state & QStyle.StateFlag.State_Selected
    node.setForeground(0, QBrush(QColor("turquoise")))     # gerade geladen: bleibt
    assert _option(win, node).palette.color(
        QPalette.ColorRole.Text) == QColor("turquoise")


def _pixel(view, x: int, y: int) -> QColor:
    bild = view.viewport().grab().toImage()
    f = bild.devicePixelRatio()
    return bild.pixelColor(int(x * f), int(y * f))


def test_ground_and_bar_are_really_painted(win) -> None:
    """Das gemalte Pixel, nicht der gesetzte Wert."""
    for view, klick, zeile in (
            (win.tree, lambda: _click_tab(win, "t1"),
             lambda: win.tree.visualItemRect(win.tree._stash_nodes["t1"])),
            (win.character_list, lambda: _click_char(win, CHAR),
             lambda: win.character_list.visualItemRect(win.character_list.selectedItems()[0]))):
        klick()
        grund, balken = shown_marker.shown_colours(view.palette())
        r = zeile()
        assert _pixel(view, 1, r.center().y()) == balken
        assert _pixel(view, shown_marker.BAR_WIDTH + 2, r.top() + 2) == grund
