"""Items an den Prioritätenlisten gemessen (ARCHITEKTUR §4.69): Treffer,
Stärke, die Spalte "Prio", eingefärbte Balken, gute Funde, Vergleich und
der Rechtsklick."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QTableView

from poe_view.api.models import Character, Item
from poe_view.services import good_finds, item_compare, mod_collection
from poe_view.services import priority_score as ps
from poe_view.services import slot_priorities as sp
from poe_view.services.find_wishes import Wishes
from poe_view.services.mod_knowledge import Knowledge, TierStep
from poe_view.services.slot_priorities import SlotPriorities, Wish
from poe_view.ui import mod_bar
from poe_view.ui import priority_column as pc
from poe_view.ui.item_table import (COLUMNS, NUMERIC_SORT_ROLE, PRIORITY_COL, ItemFilterProxy,
                                    ItemTableModel)
from poe_view.ui.main_window import MainWindow
from poe_view.ui.slot_priorities import WishDialog

LIFE = [TierStep(1, 10, 20), TierStep(40, 50, 60), TierStep(60, 70, 80), TierStep(80, 90, 100)]
RES = [TierStep(1, 10, 20), TierStep(60, 30, 45)]
WISSEN = Knowledge(
    {(i, k): l for k in ("Ring", "Helmet", "Body Armour", "Sceptre")
     for i, l in (("# to maximum Life", LIFE), ("#% to Fire Resistance", RES),
                  ("#% to Chaos Resistance", RES), ("#% to Cold Resistance", RES),
                  ("# to Dexterity", RES))},
    {"# to Level of Socketed AoE Gems": [TierStep(1, 2, 2)]})
RING = [Wish("life", 80), Wish("chaos_res", 20), Wish("fire_res"), Wish("dexterity", 40)]
LISTEN = SlotPriorities({"Ring": RING, "Helm": [Wish("aoe_gems", 1), Wish("life", 70)]})


def _item(mods, base="Iron Ring", slot="MainInventory", kennung="", frame=2, **mehr) -> Item:
    return Item.model_validate({
        "id": kennung or f"{base}-{slot}-{'|'.join(mods)}", "typeLine": base, "baseType": base,
        "frameType": frame, "ilvl": 85, "inventoryId": slot, "explicitMods": list(mods), **mehr})


def _rate(mods, level=90, **mehr) -> ps.Rating:
    return ps.rate(_item(mods, **mehr), LISTEN, level, WISSEN)


# --- Treffer --------------------------------------------------------------------------

def test_a_goal_is_a_goal_not_a_limit() -> None:
    """"≥ 80 Life": ab 70 % zählt es, 55 Life nicht mehr."""
    assert [p.hit for p in _rate(["+57 to maximum Life"]).parts] == [True, False, False, False]
    assert _rate(["+55 to maximum Life"]).hits == 0


def test_without_a_goal_a_third_of_the_possible_counts() -> None:
    """Ohne Schwelle wurde ein Schild mit 8 % der möglichen Fire Res grün."""
    assert _rate(["+15% to Fire Resistance"]).hits == 1        # ein Drittel von 45
    assert _rate(["+14% to Fire Resistance"]).hits == 0


def test_the_goal_sinks_to_what_the_level_can_roll() -> None:
    """Auf Level 45 gibt es höchstens 60 Life: 42 sind 70 % davon."""
    teil = _rate(["+42 to maximum Life"], level=45).parts[0]
    assert (teil.goal, teil.hit) == (60, True)
    assert not _rate(["+42 to maximum Life"], level=90).parts[0].hit


def test_a_tier_goal_uses_the_ladder() -> None:
    listen = SlotPriorities({"Ring": [Wish("life", None, 2)]})
    teil = ps.rate(_item(["+63 to maximum Life"]), listen, 90, WISSEN).parts[0]
    assert (teil.goal, teil.hit) == (70, True)
    tief = SlotPriorities({"Ring": [Wish("life", None, 9)]})       # so viele gibt es nicht
    assert ps.rate(_item(["+63 to maximum Life"]), tief, 90, WISSEN).parts[0].goal == 10


def test_double_resistances_implicits_and_negative_values_add_up() -> None:
    r = _rate(["+10% to Fire and Chaos Resistances", "+8% to Chaos Resistance",
               "-5% to Fire Resistance"], implicitMods=["+12% to Fire Resistance"])
    assert [p.value for p in r.parts] == [0, 18, 17, 0]


def test_added_damage_counts_with_its_average() -> None:
    """"Adds 46 to 80 Fire Damage" ließ sich auf die Liste setzen, konnte
    aber nie ein Treffer sein."""
    wish = Wish("mod:Adds # to # Fire Damage to Attacks", 60)
    assert wish.text == "≥ 60 average added Fire Damage to Attacks"
    teil = ps.rate(_item(["Adds 46 to 80 Fire Damage to Attacks"]),
                   SlotPriorities({"Ring": [wish]}), 90, WISSEN).parts[0]
    assert (teil.value, teil.hit) == (63, True)


def test_properties_count_as_values() -> None:
    listen = SlotPriorities({"BodyArmour": [Wish("armour", 1000)]})
    plate = _item([], base="Astral Plate",
                  properties=[{"name": "Armour", "values": [["1,043", 0]]}])
    assert ps.rate(plate, listen, 90, WISSEN).parts[0].value == 1043


def test_strength_weighs_the_top_of_the_list_more() -> None:
    oben = _rate(["+80 to maximum Life", "+28 to Dexterity"]).strength
    unten = _rate(["+56 to maximum Life", "+40 to Dexterity"]).strength
    assert oben > unten
    assert _rate(["+99 to maximum Life", "+20% to Chaos Resistance"]).strength == 1.0
    assert _rate([]).strength == 0.0


def test_beyond_the_goal_counts_a_quarter() -> None:
    assert _rate(["+80 to maximum Life"]).points == pytest.approx(1)
    assert _rate(["+100 to maximum Life"]).points == pytest.approx(1 + 0.25 * 0.25)


def test_only_items_of_a_listed_slot_are_rated() -> None:
    assert ps.rate(_item([], base="Leather Belt"), LISTEN, 90, WISSEN) is None
    assert ps.rate(_item([], base="Chaos Orb"), LISTEN, 90, WISSEN) is None
    stab = _item([], base="Void Sceptre", properties=[{"name": "Sceptre", "values": []}])
    assert ps.slot_of(stab) == "Weapon"


def test_the_tooltip_lists_what_is_there_and_what_is_missing() -> None:
    text = ps.explain(_rate(["+75 to maximum Life", "+5% to Chaos Resistance"]))
    assert text.splitlines() == ["1 of 4 priorities — Ring", "✓  75 Life (goal 80)",
                                 "·  5% Chaos Resistance (goal 20%)", "–  Fire Resistance",
                                 "–  Dexterity (goal 40)"]


# --- Die Spalte -------------------------------------------------------------------------

ZWEI = ["+80 to maximum Life", "+20% to Chaos Resistance"]
DREI = [*ZWEI, "+45% to Fire Resistance"]
VIER = [*DREI, "+40 to Dexterity"]


def _modell(*items: Item) -> ItemTableModel:
    modell = ItemTableModel()
    modell.rater_source = lambda: lambda i: ps.rate(i, LISTEN, 90, WISSEN)
    modell.set_items(list(items))
    return modell


def test_the_column_sorts_by_hits_then_strength(qapp) -> None:
    schwach = ["+57 to maximum Life", "+14% to Chaos Resistance"]
    modell = _modell(_item(schwach, kennung="s"), _item(DREI, kennung="3"),
                     _item([], base="Chaos Orb", kennung="x"), _item(ZWEI, kennung="2"))
    proxy = ItemFilterProxy()
    proxy.setSourceModel(modell)
    proxy.setSortRole(NUMERIC_SORT_ROLE)
    proxy.sort(PRIORITY_COL, Qt.SortOrder.DescendingOrder)
    reihe = [modell.item_at(proxy.mapToSource(proxy.index(z, 0)).row()).id for z in range(4)]
    assert reihe == ["3", "2", "s", "x"]
    proxy.set_column_filter(PRIORITY_COL, ">=3")
    assert proxy.rowCount() == 1


def test_the_column_is_measured_lazily_and_again_after_a_change(qapp) -> None:
    gemessen = []
    modell = ItemTableModel()
    modell.rater_source = lambda: lambda i: gemessen.append(i.id) or _rate(ZWEI)
    modell.set_items([_item(ZWEI, kennung="a"), _item(ZWEI, kennung="b")])
    assert gemessen == []
    assert modell.display_text(0, PRIORITY_COL) == modell.display_text(0, PRIORITY_COL) == "2/4"
    assert gemessen == ["a"]
    modell.rater_source = lambda: None
    modell.refresh_ratings()
    assert modell.display_text(0, PRIORITY_COL) == "" and not modell.has_priorities


def _feld(qapp, mods, grund: str) -> QColor:
    """Das gemalte Pixel am linken Rand des Farbfelds (neben der Zahl)."""
    view = QTableView()
    palette = view.palette()
    palette.setColor(QPalette.ColorRole.Base, QColor(grund))
    view.setPalette(palette)
    modell = _modell(_item(mods))
    view.setModel(modell)
    view.setItemDelegateForColumn(PRIORITY_COL, pc.PriorityDelegate(view))
    view.setColumnWidth(PRIORITY_COL, 60)
    view.resize(2400, 120)
    rechteck = view.visualRect(modell.index(0, PRIORITY_COL))
    bild = view.viewport().grab().toImage()
    farbe = bild.pixelColor(rechteck.left() + 8, rechteck.center().y())
    view.close()
    return farbe


@pytest.mark.parametrize("grund", ["#2d2d2d", "#ffffff"])
def test_colour_says_how_many_and_intensity_how_good(qapp, grund) -> None:
    dunkel = QColor(grund).lightnessF() < 0.5
    gemalt = [_feld(qapp, mods, grund) for mods in (ZWEI, DREI, VIER)]
    # Grün, Blau, dann Weiß (auf hellem Grund fast Schwarz).
    assert 90 < gemalt[0].hue() < 150 and 200 < gemalt[1].hue() < 230
    assert gemalt[2].name() == ("#ffffff" if dunkel else "#202020")
    assert [f.name() for f in gemalt] == [pc.hit_colour(h, dunkel) for h in (2, 3, 4)]
    schwach = _feld(qapp, ["+57 to maximum Life", "+14% to Chaos Resistance"], grund)
    assert schwach.name() not in (grund, pc.hit_colour(2, dunkel))
    assert _feld(qapp, ["+80 to maximum Life"], grund).name() == grund       # ein Treffer


def test_the_number_stays_readable_on_every_shade() -> None:
    for dunkel, grund in ((True, "#2d2d2d"), (False, "#ffffff")):
        for hits in (2, 3, 4):
            for staerke in (0, .4, .6, .8, 1):
                feld = pc.blend(QColor(pc.hit_colour(hits, dunkel)), QColor(grund),
                                1 - pc.ink(staerke))
                a, b = sorted((pc.luminance(feld), pc.luminance(pc.text_colour(feld))))
                assert (b + .05) / (a + .05) >= 4.5, (hits, staerke, feld.name())


# --- Balken im Item-Feld ------------------------------------------------------------------

def test_bars_take_the_colour_of_the_item_and_the_rest_steps_back() -> None:
    item = _item([*DREI, "+20 to Dexterity", "+30 to maximum Mana"])
    sammlung = mod_collection.ModCollection()
    sammlung.observe_item(item)
    sammlung.clear_new()
    marke = mod_bar.mark_for(sammlung, item, WISSEN, ps.rate(item, LISTEN, 90, WISSEN))
    blau = pc.hit_colour(3)
    assert f"background-color:{blau}" in marke("explicitMods", "+80 to maximum Life")
    dex = marke("explicitMods", "+20 to Dexterity")                # auf der Liste, zu wenig
    assert "background-color" in dex
    assert blau not in dex and mod_bar.COLOR_UNWANTED not in dex and mod_bar.COLOR_FILL not in dex
    ohne = mod_bar.mark_for(sammlung, item, WISSEN)
    assert f"background-color:{mod_bar.COLOR_FILL}" in ohne("explicitMods", "+80 to maximum Life")


def test_a_listed_mod_without_a_ladder_shows_the_way_to_its_goal() -> None:
    """"+2 to Level of Socketed AoE Gems" hatte nie einen Balken."""
    hut = _item(["+2 to Level of Socketed AoE Gems", "+30 to maximum Mana"], base="Iron Hat",
                properties=[{"name": "Armour", "values": [["40", 0]]}])
    leer = mod_collection.ModCollection()
    marke = mod_bar.mark_for(leer, hut, WISSEN, ps.rate(hut, LISTEN, 90, WISSEN))
    assert marke("explicitMods", "+2 to Level of Socketed AoE Gems") == mod_bar.bar_html(
        1.0, colour=pc.hit_colour(2))
    assert marke("explicitMods", "+30 to maximum Mana") == mod_bar.blank_html()


# --- Gute Funde und Vergleich -------------------------------------------------------------

@pytest.mark.parametrize("mods, erwartet", [
    (ZWEI[:1], good_finds.NOTHING), (ZWEI, good_finds.GOOD),
    (["+57 to maximum Life", "+14% to Chaos Resistance"], good_finds.NOTHING),
    (["+57 to maximum Life", "+14% to Chaos Resistance", "+16% to Fire Resistance"],
     good_finds.GOOD),
    (DREI, good_finds.GREAT), (VIER, good_finds.GREAT)])
def test_good_finds_follow_the_list_of_the_slot(mods, erwartet) -> None:
    nur_mana = Wishes(weights={"mana": 4})          # gälte ohne Liste und ließe nichts durch
    urteil = good_finds.evaluate(_item(mods), 90, WISSEN, nur_mana, LISTEN)
    assert urteil.worth == erwartet
    if mods is DREI:
        assert urteil.reasons == ["3/4 priorities: Life, Chaos Res, Fire Res · 100%"]


def test_slots_without_a_list_keep_the_old_wishes() -> None:
    guertel = _item(["+80 to maximum Life"], base="Leather Belt")
    ohne = good_finds.evaluate(guertel, 90, WISSEN, Wishes(), None)
    assert good_finds.evaluate(guertel, 90, WISSEN, Wishes(), LISTEN) == ohne


def test_links_only_count_on_armour_the_build_wears() -> None:
    """Peters 6-Link mit Evasion und ES: "nicht wirklich für meinen Char
    geeignet"."""
    listen = SlotPriorities({"BodyArmour": [Wish("life", 80)]})
    robe = _item([], base="Sage's Robe", sockets=[{"group": 0, "sColour": "B"}] * 6,
                 properties=[{"name": "Energy Shield", "values": [["90", 0]]}])
    assert good_finds.evaluate(robe, 90, WISSEN, Wishes(defences={"Armour"}),
                               listen).worth == good_finds.NOTHING
    assert good_finds.evaluate(robe, 90, WISSEN, Wishes(), listen).worth == good_finds.GREAT


def test_the_comparison_uses_the_list_for_both_items() -> None:
    alt = _item(["+60 to maximum Life", "+40 to Dexterity"], slot="Ring", kennung="r1")
    neu = _item(DREI)
    v = item_compare.compare(neu, [alt], 90, WISSEN, Wishes(), LISTEN)
    assert v.verdict == item_compare.UPGRADE and v.by_priorities
    voll = sum(ps.rank_weight(i) for i in range(4))
    assert v.scale == pytest.approx(voll)
    assert v.delta == pytest.approx(
        (ps.rank_weight(0) * .25 + ps.rank_weight(1) + ps.rank_weight(2) - ps.rank_weight(3))
        / voll)
    zeile = item_compare.summary(v)
    assert "Life +20, Chaos Res +20, Fire Res +45, Dexterity −40" in zeile
    assert "Dex −40" not in zeile                                # nicht doppelt
    tipp = item_compare.details(v, "WitchOfPeter", 90)
    assert "value ÷ goal × weight" in tipp and "For WitchOfPeter (level 90)" in tipp


# --- Hauptfenster ---------------------------------------------------------------------------

@pytest.fixture
def win(qapp, monkeypatch):
    fenster = MainWindow()
    monkeypatch.setattr(fenster.worker, "submit", lambda job: None)
    fenster._mod_knowledge = WISSEN
    fenster._account_name = "TestAccount#1234"
    fenster._current_league = "Standard"
    fenster._all_characters = [Character.model_validate(
        {"name": n, "class": "Witch", "level": 90, "league": liga})
        for n, liga in (("WitchOfPeter", "Standard"), ("Demo Ranger", "Covens"))]
    for name in ("WitchOfPeter", "Demo Ranger"):
        fenster._priorities_for(name).slots = {"Ring": list(RING)}
    yield fenster
    fenster.worker.stop()
    fenster.worker.wait(5000)
    for w in QApplication.topLevelWidgets():
        w.close()


def _spalte_da(win) -> bool:
    return not win.table.isColumnHidden(PRIORITY_COL)


def test_the_column_appears_with_the_lists_of_the_measured_character(win) -> None:
    win.table_model.set_items([_item(DREI)])
    assert not _spalte_da(win)                                   # niemand gezeigt, niemand angepinnt
    win._set_pinned_character("WitchOfPeter")
    assert _spalte_da(win)
    assert win.table_model.display_text(0, PRIORITY_COL) == "3/4"
    win._set_pinned_character("Demo Ranger")                     # andere Liga
    assert not _spalte_da(win)
    win._current_character_name = "WitchOfPeter"
    win.table_model.set_items([_item(DREI), _item(DREI, frame=3), _item(DREI, identified=False)])
    assert _spalte_da(win)
    assert [win.table_model.display_text(z, PRIORITY_COL) for z in range(3)] == ["3/4", "", ""]


def test_the_column_stands_behind_the_name_even_in_a_saved_order(win) -> None:
    kopf = win.table.horizontalHeader()
    name, prio = COLUMNS.index("Name"), PRIORITY_COL
    assert kopf.visualIndex(prio) == kopf.visualIndex(name) + 1
    alt = [(n, True) for n in reversed(COLUMNS) if n not in ("Tab", "Prio")]
    win._save_column_config(alt)
    win._apply_column_config(win._load_column_config())
    assert kopf.visualIndex(prio) == kopf.visualIndex(name) + 1
    win._save_column_config([*alt, ("Prio", False)])             # bewusst abgewählt
    win._set_pinned_character("WitchOfPeter")
    assert not _spalte_da(win)


def test_editing_a_list_updates_table_finds_and_details_at_once(win, monkeypatch) -> None:
    ring = _item(ZWEI, kennung="fund")
    win._current_character_name = "WitchOfPeter"
    win._character_items["WitchOfPeter"] = [ring]
    win._good_finds["WitchOfPeter"] = {"fund": good_finds.Verdict(good_finds.GOOD, ["x"])}
    win.table_model.set_items([ring])
    win.detail.show_item(ring, None)
    assert win.table_model.display_text(0, PRIORITY_COL) == "2/4"
    win._open_paperdoll("WitchOfPeter", [ring])
    grid = win._paperdoll_dialog.priority_grid
    grid.lists["Ring"].setCurrentRow(0)
    grid.remove_current("Ring")
    assert win.table_model.display_text(0, PRIORITY_COL) == "1/3"
    assert win._good_finds["WitchOfPeter"] == {}
    assert sp.load(sp.path_for("TestAccount#1234"))["WitchOfPeter"].slots["Ring"] == RING[1:]


def test_the_menu_adds_changes_and_removes_priorities(win, monkeypatch) -> None:
    win._current_character_name = "WitchOfPeter"
    zeile = "+30% to Cold and Chaos Resistances"
    texte = lambda: [a.text() for a in win._show_mod_menu(  # noqa: E731
        _item([zeile]), zeile, None).actions()]
    # Der Platz hat eine Liste: Nur sie gilt, die alten Stufen fehlen. Die
    # Zeile zählt auch zu den beiden Sammel-Einträgen (seit 2026-12-21).
    assert texte() == ["Priorities — WitchOfPeter", "Add Cold Resistance to Ring priorities…",
                       "Change “≥ 20% Chaos Resistance” in Ring priorities…",
                       "Remove Chaos Resistance from Ring priorities",
                       "Add Elemental Resistance to Ring priorities…",
                       "Add Total Elemental Resistance to Ring priorities…"]
    gesehen = []

    def exec_(dialog):
        gesehen.append((dialog.windowTitle(), dialog.stats.currentItem().text(),
                        dialog.goal.text()))
        dialog.goal.setText("25")
        dialog._accept()
        return dialog.DialogCode.Accepted
    monkeypatch.setattr(WishDialog, "exec", exec_)
    win._edit_priority("WitchOfPeter", "Ring", "cold_res", "Ring")
    win._edit_priority("WitchOfPeter", "Ring", "chaos_res", "Ring")
    win._remove_priority("WitchOfPeter", "Ring", "life")
    assert gesehen == [("Ring — add priority", "Cold Resistance", ""),
                       ("Ring — change priority", "Chaos Resistance", "20")]
    assert win._priorities_for("WitchOfPeter").slots["Ring"] == [
        Wish("chaos_res", 25), Wish("fire_res"), Wish("dexterity", 40), Wish("cold_res", 25)]


def test_the_viewer_colours_for_its_own_character(win) -> None:
    """Auch wenn gerade ein anderer Charakter gezeigt wird."""
    win._current_character_name = "Demo Ranger"
    win._priorities_for("Demo Ranger").slots = {}
    ring = _item(DREI, slot="Ring")
    win._mod_collection.observe_item(ring)
    win._mod_collection.clear_new()
    assert pc.hit_colour(3) in win._mod_mark_for(ring, "WitchOfPeter")(
        "explicitMods", "+80 to maximum Life")
    assert pc.hit_colour(3) not in win._mod_mark_for(ring)("explicitMods", "+80 to maximum Life")
