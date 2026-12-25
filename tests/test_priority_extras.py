"""Prioritätenlisten für Flaschen, Juwelen und Maps sowie die beiden
Sammel-Einträge für Element-Resistenzen (Peter, 2026-12-21; ARCHITEKTUR
§4.69)."""

from __future__ import annotations

import json

import pytest

from poe_view.api.models import Item, get_property_value
from poe_view.services import mod_knowledge as mk
from poe_view.services import priority_score as ps
from poe_view.services import slot_priorities as sp
from poe_view.services.find_wishes import GuideItem, GuideSet
from poe_view.services.mod_knowledge import Knowledge, TierStep
from poe_view.services.slot_priorities import SlotPriorities, Wish
from tests.test_mod_knowledge import _write_fixture

RES = [TierStep(1, 10, 20), TierStep(60, 30, 48)]
WISSEN = Knowledge({(f"#% to {a} Resistance", k): RES
                    for a in ("Fire", "Cold", "Lightning") for k in ("Ring", "Jewel")}, {})


def _item(base: str, mods=(), properties=(), frame: int = 2) -> Item:
    return Item.model_validate({
        "id": f"{base}-{'|'.join(mods)}", "typeLine": base, "baseType": base, "frameType": frame,
        "ilvl": 84, "inventoryId": "Stash1", "explicitMods": list(mods),
        "properties": [{"name": n, "values": [[v, 1]], "displayMode": 0} for n, v in properties]})


# --- Welche Liste ------------------------------------------------------- #

@pytest.mark.parametrize(("base", "liste"), [
    ("Map (Tier 16)", "Map"), ("Cemetery Map", "Map"), ("Blighted Cemetery Map", "Map"),
    ("Divine Life Flask", "Flask"), ("Quicksilver Flask", "Flask"),
    ("Crimson Jewel", "Jewel"), ("Murderous Eye Jewel", "Jewel"),
    ("Large Cluster Jewel", None), ("Small Cluster Jewel", None),
    ("Iron Ring", "Ring"), ("Sacrifice at Midnight", None)])
def test_each_item_finds_its_list(base, liste) -> None:
    """Abyss-Juwelen gehören dazu, Cluster-Juwelen nicht: Die leben von
    Notables und Enchants, nicht von Zielwerten."""
    assert ps.slot_of(_item(base)) == liste


def test_the_new_lists_survive_saving() -> None:
    p = SlotPriorities({"Flask": [Wish("mod:#% increased Charge Recovery", 40)],
                        "Jewel": [Wish("total_ele_res", 30)],
                        "Map": [Wish("map_quantity", 80), Wish("pack_size")]})
    assert SlotPriorities.from_payload(p.to_payload()) == p


# --- Maps: eine reine Wunschliste ---------------------------------------- #

def test_a_map_is_measured_by_what_it_says_about_itself() -> None:
    """Covens schreibt "[AtlasDropScaling|Atlas Drops]" in den Namen der
    Eigenschaft — gefunden wird sie unter dem lesbaren Namen."""
    karte = _item("Map (Tier 16)", properties=[
        ("Item Quantity", "+82%"), ("Item Rarity", "+45%"), ("Monster Pack Size", "+20%"),
        ("[AtlasDropScaling|Atlas Drops]", "+30%")])
    assert get_property_value(karte, "Atlas Drops") == "+30%"
    liste = SlotPriorities({"Map": [Wish("map_quantity", 80), Wish("pack_size", 30),
                                    Wish("atlas_drops", 30), Wish("map_rarity")]})
    bewertung = ps.rate(karte, liste, 90, WISSEN)
    assert [round(t.value) for t in bewertung.parts] == [82, 20, 30, 45]
    assert [t.hit for t in bewertung.parts] == [True, False, True, True]
    assert Wish("map_quantity", 80).short_text == "≥ 80% Quantity"


def test_the_map_list_offers_only_map_values() -> None:
    katalog, _uebrige = sp.choices("Map", WISSEN)
    assert [s.key for s in katalog] == ["map_quantity", "map_rarity", "pack_size", "atlas_drops"]
    assert "map_quantity" not in [s.key for s in sp.choices("Ring", WISSEN)[0]]


# --- Element-Resistenzen --------------------------------------------------- #

RING = ["+40% to Fire Resistance", "+15% to Fire and Cold Resistances"]


def test_elemental_resistance_counts_the_strongest_mod() -> None:
    """Peter: "Ich kann nur einen Mod innerhalb des gleichen Tiers ändern,
    daher zählt hier der höchste Wert, im Beispiel also 40%"."""
    liste = SlotPriorities({"Ring": [Wish("ele_res", 40)]})
    assert ps.rate(_item("Iron Ring", RING), liste, 90, WISSEN).parts[0].value == 40


@pytest.mark.parametrize(("mods", "summe"), [
    (RING, 70),                                           # 40 + 15 + 15
    (["+12% to all Elemental Resistances"], 36),
    (["+20% to Fire and Chaos Resistances", "+30% to Chaos Resistance"], 20),
    (["+30% to Cold Resistance", "+25% to Lightning Resistance"], 55)])
def test_total_elemental_resistance_counts_every_element(mods, summe) -> None:
    """"Total Res": Zweier-Zeilen doppelt, "all" dreifach, Chaos nicht."""
    liste = SlotPriorities({"Ring": [Wish("total_ele_res")]})
    assert ps.rate(_item("Iron Ring", mods), liste, 90, WISSEN).parts[0].value == summe


def test_both_resistance_entries_are_offered_where_resistances_roll() -> None:
    for platz in ("Ring", "Jewel"):
        schluessel = [s.key for s in sp.choices(platz, WISSEN)[0]]
        assert {"ele_res", "total_ele_res"} <= set(schluessel)
    assert [s.key for s in sp.stats_for("#% to Fire Resistance", "Ring", WISSEN)] == [
        "fire_res", "ele_res", "total_ele_res"]


def test_a_guide_does_not_fill_the_combined_entries() -> None:
    """Sonst stünde jede Fire-Res-Zeile dreimal in der Liste. Juwelen und
    Flaschen aus dem Guide bekommen jetzt ihre eigenen Listen."""
    satz = GuideSet("Endgame", 1, 100, [
        GuideItem("Ring 1", "Iron Ring", "Ring", [("#% to Fire Resistance", [40])]),
        GuideItem("Jewel 1", "Crimson Jewel", "Jewel", [("#% to Cold Resistance", [15])]),
        GuideItem("Jewel 2", "Large Cluster Jewel", "Jewel",
                  [("#% to Lightning Resistance", [12])])])
    listen = sp.from_guide(satz, WISSEN)
    assert listen.slots == {"Ring": [Wish("fire_res", 40)], "Jewel": [Wish("cold_res", 15)]}


# --- Flaschen in der Mod-Datenbank ---------------------------------------- #

def test_flask_mods_get_their_own_category(tmp_path, monkeypatch) -> None:
    """Flaschen-Mods stehen in RePoE in der Domain "flask", die Basen in
    vier Klassen (LifeFlask, …, UtilityFlask). Bis 2026-12-21 kannte die
    Datenbank sie gar nicht; ``item_category`` sagt für alle "Flask"."""
    cache = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache)
    basen = json.loads((cache / "base_items.min.json").read_text(encoding="utf-8"))
    basen["Metadata/Items/Flasks/Quicksilver"] = {
        "name": "Quicksilver Flask", "item_class": "UtilityFlask",
        "release_state": "released", "tags": ["utility_flask", "flask", "default"]}
    (cache / "base_items.min.json").write_text(json.dumps(basen), encoding="utf-8")
    mods = json.loads((cache / "mods.min.json").read_text(encoding="utf-8"))
    mods["FlaskInt"] = {
        "domain": "flask", "generation_type": "suffix", "required_level": 1,
        "stats": [{"id": "additional_intelligence", "min": 77, "max": 77}],
        "spawn_weights": [{"tag": "default", "weight": 1000}]}
    (cache / "mods.min.json").write_text(json.dumps(mods), encoding="utf-8")

    knowledge = mk.build()

    assert [(s.low, s.high) for s in knowledge.ladder("# to Intelligence", "Flask")] == [(77, 77)]
    assert all(s.high != 77 for s in knowledge.ladder("# to Intelligence", "Amulet"))
    assert not knowledge.has("# to Intelligence", "UtilityFlask")


# --- Im Fenster ------------------------------------------------------------ #

def test_the_viewer_shows_the_three_lists_in_free_cells(qapp) -> None:
    """In die Felder, die die Puppe frei lässt — das Fenster wächst nicht."""
    from PySide6.QtWidgets import QGridLayout

    from poe_view.api.models import Character
    from poe_view.ui.paperdoll import DOLL_SLOTS, EXTRA_PRIORITY_SLOTS, PaperdollDialog
    belegt = {(r, c) for r, c, _, _ in DOLL_SLOTS} | {(0, 0), (0, 1)}      # (0, 0–1): Name
    assert not belegt & {(r, c) for r, c, _, _ in EXTRA_PRIORITY_SLOTS}
    dialog = PaperdollDialog(Character(name="WitchOfPeter", league="Standard", level=90), [],
                             pixmap_for=lambda item: None,
                             priorities=SlotPriorities({"Map": [Wish("map_quantity", 80)]}),
                             knowledge=lambda: WISSEN)
    try:
        grid = dialog.priority_grid
        assert {"Flask", "Jewel", "Map"} <= set(grid.lists)
        assert grid.lists["Map"].item(0).text() == "≥ 80% Quantity"
        raster = grid.layout().itemAt(0).layout()
        assert isinstance(raster, QGridLayout) and raster.rowCount() == 3
    finally:
        dialog.close()
