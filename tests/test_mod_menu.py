"""Der Rechtsklick auf eine Mod-Zeile (ARCHITEKTUR §4.67.1, §4.69.1): welche
Zeile unter der Maus liegt, für welchen Charakter das Menü gilt, und dass
alle drei Item-Ansichten es öffnen.

Peter, 2026-12-13: "entweder im Item-Feld unten oder im Character-Viewer-
Item-Feld oder direkt im Doppelclick-Item-View"."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QMenu

from poe_view.api.models import Character, Item
from poe_view.ui.item_detail import ItemDetail, _blocks_to_html, _item_blocks
from poe_view.ui.item_zoom import ItemZoomDialog
from tests.test_good_finds import WISSEN

# --- Mod-Zeilen als Verweise -----------------------------------------------------------

RING = Item.model_validate({"id": "r1", "typeLine": "Gold Ring", "baseType": "Gold Ring",
                            "frameType": 2, "identified": True,
                            "implicitMods": ["+20 to Strength"],
                            "explicitMods": ["+45 to maximum Life", "+32% to Fire Resistance"]})


def _rechtsklick(label, global_pos: QPoint) -> None:
    label.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse,
                                             QPoint(3, 3), global_pos))


def test_only_explicit_mod_lines_are_links() -> None:
    html = _blocks_to_html(_item_blocks(RING))
    assert html.count("<a ") == 2
    assert 'href="mod:0" style="text-decoration:none">+45 to maximum Life</a>' in html
    assert 'href="mod:1"' in html and "+20 to Strength</a>" not in html


def test_a_right_click_on_a_mod_line_names_that_line(qapp) -> None:
    detail = ItemDetail()
    detail.show_item(RING, None)
    gemeldet = []
    detail.mod_menu_requested.connect(lambda it, zeile, pos: gemeldet.append((it, zeile, pos)))
    detail._props._on_hovered("mod:1")
    _rechtsklick(detail._props, QPoint(105, 205))
    assert gemeldet == [(RING, "+32% to Fire Resistance", QPoint(105, 205))]
    # Neuer Text: die alte Zeile unter der Maus gilt nicht mehr.
    detail.show_item(RING, None)
    _rechtsklick(detail._props, QPoint(1, 1))
    assert len(gemeldet) == 1


def test_the_zoom_view_links_explicit_mods_and_stays_selectable(qapp) -> None:
    dialog = ItemZoomDialog(RING, None)
    html = dialog._build_html(RING)
    assert html.count("<a ") == 2 and 'href="mod:1"' in html
    flags = dialog._text.textInteractionFlags()
    assert flags & Qt.TextInteractionFlag.TextSelectableByMouse
    assert flags & Qt.TextInteractionFlag.LinksAccessibleByMouse
    gemeldet = []
    dialog.mod_menu_requested.connect(lambda it, zeile, pos: gemeldet.append(zeile))
    dialog._text._on_hovered("mod:0")
    _rechtsklick(dialog._text, QPoint(1, 1))
    assert gemeldet == ["+45 to maximum Life"]
    dialog.close()


def test_a_multi_line_mod_links_every_line_and_the_rest_keeps_its_place() -> None:
    karte = Item.model_validate({"typeLine": "Some Card", "frameType": 2,
                                 "explicitMods": ["Line one\nLine two", "+5 to Dexterity"]})
    links: dict[int, str] = {}
    zeilen = ItemZoomDialog._text_lines(karte, links)
    texte = {nr: "".join(t for _, t in zeilen[nr]) for nr in links}
    assert sorted((t, links[nr]) for nr, t in texte.items()) == [
        ("+5 to Dexterity", "mod:1"), ("Line one", "mod:0"), ("Line two", "mod:0")]


# --- Menü im Hauptfenster -------------------------------------------------------------

from poe_view.ui.main_window import MainWindow  # noqa: E402


def _fenster(monkeypatch, *namen: tuple[str, str]):
    win = MainWindow()
    win._mod_knowledge = WISSEN
    win._account_name = "TestAccount#1234"
    win._current_league = "Standard"
    win._all_characters = [Character.model_validate(
        {"name": n, "class": "Marauder", "level": 50, "league": liga})
        for n, liga in (namen or (("WitchOfPeter", "Standard"),))]
    monkeypatch.setattr(win.worker, "submit", lambda job: None)
    monkeypatch.setattr("poe_view.ui.good_find_sound.play", lambda: None)
    return win


def _zu(win) -> None:
    win.worker.stop()
    win.worker.wait(5000)


def _texte(menu: QMenu) -> list[str]:
    return [a.text() for a in menu.actions() if not a.isSeparator()]


# PySide-Eigenheit: Das Untermenü, das ``QAction.menu()`` liefert, ist als
# Python-Objekt nur gültig, solange die Aktion es auch ist — über eine
# Wegwerf-Aktion geholt meldet es "already deleted", obwohl das Menü in Qt
# weiterlebt (im Programm selbst holt niemand es so). Die Tests halten die
# Aktionen deshalb fest.
_FESTHALTEN: list = []


def _unter(menu: QMenu, text: str) -> QMenu:
    aktion = next(a for a in menu.actions() if a.text() == text)
    _FESTHALTEN.append(aktion)
    return aktion.menu()


def test_the_menu_goes_to_the_owner_the_shown_or_the_pinned_character(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch, ("WitchOfPeter", "Standard"), ("Demo Ranger", "Standard"),
                   ("PeterM", "Hardcore"))
    try:
        win._current_character_name = None
        win._pinned_character = None
        assert win._menu_targets("PeterM") == ["PeterM"]
        assert win._menu_targets(None) == ["WitchOfPeter", "Demo Ranger"]   # Liga zur Wahl
        menu = win._show_mod_menu(RING, RING.explicit_mods[0], None)
        assert _texte(menu) == ["Priorities for", "WitchOfPeter", "Demo Ranger"]
        assert _texte(_unter(menu, "Demo Ranger")) == ["Add Life to Ring priorities…"]
        win._pinned_character = "Demo Ranger"
        assert win._menu_targets(None) == ["Demo Ranger"]
        win._current_character_name = "WitchOfPeter"
        assert win._menu_targets(None) == ["WitchOfPeter"]
        assert win._menu_targets("PeterM") == ["PeterM"]
    finally:
        _zu(win)


def test_all_three_item_views_open_the_menu(qapp, monkeypatch) -> None:
    """Item-Feld unten, Character-Viewer, Doppelklick-Ansicht (Peters drei
    Orte). Im Character-Viewer gilt das Menü dessen Charakter, auch wenn
    gerade ein Fach angezeigt wird."""
    gezeigt: list[QMenu] = []

    class _Mitschrift(QMenu):
        """QMenu.exec() öffnet eine modale Schleife — hier nur notieren."""
        def exec(self, *args, **kwargs):  # noqa: A003 (Qt-API)
            gezeigt.append(self)

    monkeypatch.setattr("poe_view.ui.main_window.QMenu", _Mitschrift)
    win = _fenster(monkeypatch, ("WitchOfPeter", "Standard"), ("Demo Ranger", "Standard"))
    try:
        win._current_character_name = None
        win._pinned_character = None
        win.detail.mod_menu_requested.emit(RING, RING.explicit_mods[0], QPoint(1, 1))
        assert _texte(gezeigt[-1])[0] == "Priorities for"

        angelegt = Item.model_validate({**RING.model_dump(), "inventoryId": "Ring"})
        win._open_paperdoll("Demo Ranger", [angelegt])
        win._paperdoll_dialog.detail.mod_menu_requested.emit(
            angelegt, angelegt.explicit_mods[0], QPoint(1, 1))
        assert _texte(gezeigt[-1])[0] == "Priorities — Demo Ranger"
        win._paperdoll_dialog.close()

        win.table_model.set_items([RING], request_icons=False)
        win._on_table_row_double_clicked(win.proxy.index(0, 0))
        win._item_zoom_dialog.mod_menu_requested.emit(RING, RING.explicit_mods[1], QPoint(1, 1))
        assert len(gezeigt) == 3
        win._item_zoom_dialog.close()
    finally:
        _zu(win)


def test_an_ampersand_in_a_mod_is_no_shortcut(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch)
    try:
        win._current_character_name = "WitchOfPeter"
        menu = win._show_mod_menu(RING, "Fire & Ice", None)
        assert _texte(menu)[-1] == "Add Fire && Ice to Ring priorities…"
        # Juwelen haben seit 2026-12-21 eine Liste, Cluster-Juwelen nicht.
        cluster = Item.model_validate({"typeLine": "Large Cluster Jewel",
                                       "baseType": "Large Cluster Jewel", "frameType": 2,
                                       "explicitMods": ["5% increased Mana"]})
        assert _texte(win._show_mod_menu(cluster, "5% increased Mana", None)) == [
            "No priorities for this kind of item"]
    finally:
        _zu(win)


def test_mod_links_take_the_text_colour(qapp) -> None:
    """Über die Palette (Rolle Link) zeichnete Qt die Zeilen unter Windows
    11 hellblau; die Farbe steht deshalb im Verweis selbst."""
    from PySide6.QtGui import QPalette

    from poe_view.ui.item_detail import ModLabel, link_html
    label = ModLabel()
    label.setText(link_html("mod:0", "+45 to maximum Life"))
    farbe = label.palette().color(QPalette.ColorRole.WindowText).name()
    assert f'style="color:{farbe}; text-decoration:none"' in label.text()
