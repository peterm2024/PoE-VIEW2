"""Tests für ``item_location``: Suchtext fürs Spiel und Mini-Raster."""

import base64
import re

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from poe_view.api.models import FRAME_TYPE_NAMES, Item
from poe_view.services import priority_score, slot_priorities
from poe_view.ui import item_location
from poe_view.ui.item_location import (GRID_CELL, GRID_ITEM, GRID_PIXELS, MAX_SEARCH_LENGTH,
                                       grid_size, place_text, search_text,
                                       tooltip_html)
from poe_view.ui.item_table import COLUMNS, MODS_COL, PRIORITY_COL, ItemTableModel


def _item(**felder) -> Item:
    return Item.model_validate(felder)


# --- Suchtext ---------------------------------------------------------- #

@pytest.mark.parametrize("felder, erwartet", [
    # Unique und Rare über den Eigennamen.
    ({"name": "Atziri's Acuity", "typeLine": "Vaal Gauntlets", "frameType": 3,
      "ilvl": 84}, '"Atziri\'s Acuity"'),
    ({"name": "Vortex Bane", "typeLine": "Gutting Knife", "frameType": 2, "ilvl": 80},
     '"Vortex Bane"'),
    # Magic: der volle Name mit Präfix und Suffix.
    ({"typeLine": "Fleet Citrine Amulet of the Flatworm", "frameType": 1, "ilvl": 70},
     '"Fleet Citrine Amulet of the Flatworm"'),
    # Unidentifiziert: kein Eigenname, die Basis trifft viele — ilvl grenzt ein.
    ({"typeLine": "Gutting Knife", "frameType": 2, "identified": False, "ilvl": 83},
     '"Gutting Knife" ilvl:83'),
    ({"typeLine": "Vaal Regalia", "frameType": 0, "ilvl": 86}, '"Vaal Regalia" ilvl:86'),
    # Währung und Gems: der Name genügt, Gems tragen ilvl 0.
    ({"typeLine": "Chaos Orb", "frameType": 5}, '"Chaos Orb"'),
    ({"typeLine": "Molten Shell", "frameType": 4, "ilvl": 0}, '"Molten Shell"'),
])
def test_the_search_text_names_the_item_the_way_the_game_search_finds_it(felder, erwartet) -> None:
    assert search_text(_item(**felder)) == erwartet


def test_regex_characters_in_a_name_become_a_dot() -> None:
    """Die Spielsuche liest Begriffe als regulären Ausdruck — die Klammern
    in "Map (Tier 10)" wären eine Gruppe. Ein Punkt passt auf jedes
    Zeichen, also weiter auf genau diesen Namen."""
    text = search_text(_item(typeLine="Map (Tier 10)", frameType=0, ilvl=0))
    assert text == '"Map .Tier 10."'
    assert re.search(text.strip('"'), "Map (Tier 10)")


def test_a_long_name_is_cut_to_the_games_limit_and_keeps_its_ilvl() -> None:
    lang = "Thaumaturgist's Spiritshield of the Underground and the Phoenix"
    text = search_text(_item(typeLine=lang, frameType=1, identified=False, ilvl=84))
    assert len(text) <= MAX_SEARCH_LENGTH
    assert text.endswith('" ilvl:84')
    assert text.startswith('"Thaumaturgist')


# --- Raster und Ort ---------------------------------------------------- #

def test_only_free_grid_tabs_and_the_inventory_have_a_grid() -> None:
    lose = _item(typeLine="Chaos Orb", x=3, y=2)
    assert grid_size(lose, "PremiumStash") == (12, 12)
    assert grid_size(lose, "NormalStash") == (12, 12)
    assert grid_size(lose, "QuadStash") == (24, 24)
    # Spezialfächer zählen ihre Plätze nur durch (x bis 254 im echten Cache).
    assert grid_size(lose, "CurrencyStash") is None
    assert grid_size(lose, "MapStash") is None
    assert grid_size(_item(typeLine="Ring", x=0, y=0, inventoryId="MainInventory"),
                     None) == (12, 5)
    assert grid_size(_item(typeLine="Ring", x=0, y=0, inventoryId="Ring"), None) is None
    assert grid_size(_item(typeLine="Chaos Orb"), "PremiumStash") is None


@pytest.mark.parametrize("felder, tab_type, erwartet", [
    ({"inventoryId": "Stash3"}, "QuadStash", 'Stash tab #3 "Dump"'),
    ({"inventoryId": "MainInventory", "x": 1, "y": 1}, None, "Character inventory"),
    ({"inventoryId": "Flask", "x": 2, "y": 0}, None, "Flask slot 3"),
    ({"inventoryId": "Helm"}, None, "Worn: Helmet"),
    ({"inventoryId": "Offhand2"}, None, "Worn: Off Hand (swap)"),
    ({"inventoryId": "PassiveJewels"}, None, "Socketed in the passive tree"),
])
def test_the_place_text_says_where_to_look(felder, tab_type, erwartet) -> None:
    assert place_text(_item(typeLine="X", **felder), "Dump", 3, tab_type) == erwartet


def test_a_special_tab_gets_a_hint_instead_of_an_invented_grid() -> None:
    tip = tooltip_html(_item(typeLine="Chaos Orb", x=40, y=0), "Currency", 2, "CurrencyStash")
    assert "<img" not in tip
    assert "Ctrl+F" in tip
    assert 'Stash tab #2 "Currency"' in tip


def _bild_aus(tip: str) -> QImage:
    daten = re.search(r'data:image/png;base64,([^"]+)', tip).group(1)
    bild = QImage()
    assert bild.loadFromData(base64.b64decode(daten), "PNG")
    return bild


def _zelle(bild: QImage, spalte: int, zeile: int, groesse: int) -> QColor:
    return bild.pixelColor(spalte * groesse + groesse // 2, zeile * groesse + groesse // 2)


def test_the_grid_marks_exactly_the_cells_the_item_covers(qapp) -> None:
    """Ein 2×3-Item an (4, 7) im Premium-Fach: genau diese sechs Zellen
    gefärbt, die Nachbarn leer. Gemessen am gemalten Pixel, nicht an
    den übergebenen Zahlen."""
    item_location._grid_png.cache_clear()
    item = _item(typeLine="Vaal Regalia", x=4, y=7, w=2, h=3)
    bild = _bild_aus(tooltip_html(item, "Dump", 1, "PremiumStash"))
    groesse = GRID_PIXELS // 12
    assert (bild.width(), bild.height()) == (12 * groesse + 1, 12 * groesse + 1)
    belegt = {(s, z) for s in range(12) for z in range(12)
              if _zelle(bild, s, z, groesse) == QColor(GRID_ITEM)}
    assert belegt == {(s, z) for s in (4, 5) for z in (7, 8, 9)}
    assert _zelle(bild, 0, 0, groesse) == QColor(GRID_CELL)


def test_the_inventory_grid_is_twelve_by_five(qapp) -> None:
    item = _item(typeLine="Ring", x=11, y=4, w=1, h=1, inventoryId="MainInventory")
    bild = _bild_aus(tooltip_html(item, "MainInventory", None, None))
    groesse = GRID_PIXELS // 12
    assert (bild.width(), bild.height()) == (12 * groesse + 1, 5 * groesse + 1)
    assert _zelle(bild, 11, 4, groesse) == QColor(GRID_ITEM)
    assert _zelle(bild, 10, 4, groesse) == QColor(GRID_CELL)


def test_a_quad_tab_draws_the_same_size_as_a_normal_tab(qapp) -> None:
    quad = _bild_aus(tooltip_html(_item(typeLine="X", x=23, y=23, w=1, h=1), "Q", 1, "QuadStash"))
    normal = _bild_aus(tooltip_html(_item(typeLine="X", x=0, y=0, w=1, h=1), "N", 1,
                                    "PremiumStash"))
    assert quad.width() == normal.width()
    assert _zelle(quad, 23, 23, GRID_PIXELS // 24) == QColor(GRID_ITEM)


# --- Item-Tabelle ------------------------------------------------------ #

def test_the_table_shows_the_place_anywhere_on_the_row(qapp) -> None:
    """Auch über Mods und Prio, solange die nichts Eigenes zu zeigen haben."""
    model = ItemTableModel()
    model.tab_type_source = lambda stash_id: {"q1": "QuadStash"}.get(stash_id)
    item = _item(typeLine="Chaos Orb", frameType=5, x=5, y=6, w=1, h=1)
    model.set_items([item], ["Dump"], [4], ["q1"])
    for spalte in range(len(COLUMNS)):
        tip = model.data(model.index(0, spalte), Qt.ItemDataRole.ToolTipRole)
        assert 'Stash tab #4 "Dump"' in tip and "<img" in tip
    assert model.place_text_at(0) == 'Stash tab #4 "Dump"'


def test_mods_and_prio_keep_their_own_tooltip(qapp) -> None:
    """Haben sie etwas Eigenes zu sagen, geht das vor dem Fundort."""
    model = ItemTableModel()
    item = _item(typeLine="Ring", id="r1", explicitMods=["+75 to maximum Life"], x=0, y=0)
    wertung = priority_score.Rating(next(iter(slot_priorities.SLOTS)))
    model.rater_source = lambda: lambda i: wertung
    model.set_items([item], ["Dump"], [4], ["q1"])
    assert model.data(model.index(0, MODS_COL),
                      Qt.ItemDataRole.ToolTipRole) == "+75 to maximum Life"
    assert model.data(model.index(0, PRIORITY_COL),
                      Qt.ItemDataRole.ToolTipRole) == priority_score.explain(wertung)


@pytest.mark.parametrize(("slot", "text"), [
    ("VisceraHead", "Wickerman: Head"), ("VisceraBody", "Wickerman: Torso"),
    ("VisceraArm", "Wickerman: Upper Limb"), ("VisceraLeg", "Wickerman: Lower Limb"),
])
def test_wickerman_parts_name_their_place(slot, text) -> None:
    teil = _item(typeLine="Armoured Leg", frameType=15, x=0, y=0, w=2, h=2, inventoryId=slot)
    assert item_location.slot_text(teil) == text
    assert FRAME_TYPE_NAMES[teil.frameType] == "Viscera"
    assert place_text(teil, slot, None, None) == text
    assert grid_size(teil, None) is None      # 0/0 ist hier kein Rasterplatz


def test_other_slots_keep_the_api_name() -> None:
    assert item_location.slot_text(_item(typeLine="X", inventoryId="BodyArmour")) == "BodyArmour"
    assert item_location.slot_text(_item(typeLine="X")) == "?"
