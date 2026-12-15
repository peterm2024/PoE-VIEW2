"""Was bei guten Funden zählt, wo keine Prioritätenliste angelegt ist
(ARCHITEKTUR §4.67) — aus dem Charakter abgeleitet —, und das Einlesen der
Ausrüstungs-Sets eines Build-Guides (§4.69.2)."""

from __future__ import annotations

import base64
import zlib
from xml.etree import ElementTree

import pytest

from poe_view.api.models import Character, Item, ItemProperty, Socket
from poe_view.services import pob_import, slot_priorities
from poe_view.services.find_wishes import (ESSENTIAL, IGNORE, NICE, GuideItem, GuideSet, choose_set,
                                           from_character, groups_of, guide_sets)
from poe_view.services.good_finds import GOOD
from poe_view.services.slot_priorities import Wish

# --- Gruppen --------------------------------------------------------------------


@pytest.mark.parametrize("identitaet, kategorie, erwartet", [
    ("# to maximum Life", "Ring", ["life"]),
    ("#% to Fire and Cold Resistances", "Ring", ["fire_res", "cold_res"]),
    ("#% to all Elemental Resistances", "Amulet", ["fire_res", "cold_res", "lightning_res"]),
    ("#% to Fire and Chaos Resistances", "Belt", ["fire_res", "chaos_res"]),
    ("#% increased Armour and Energy Shield", "Helmet", ["energy_shield", "armour"]),
    ("# to all Attributes", "Amulet", ["strength", "dexterity", "intelligence"]),
    ("#% increased Movement Speed", "Boots", ["movement"]),
    ("#% increased Movement Speed", "Ring", []),
    ("#% to Fire Damage over Time Multiplier", "Sceptre", ["dot"]),
    ("Adds # to # Fire Damage to Spells", "Wand", ["fire", "spell"]),
    ("#% increased Attack and Cast Speed", "Ring", ["attack_speed", "cast_speed"]),
    ("Regenerate # Life per second", "Belt", ["life_regen"]),
    ("# to Level of Socketed Fire Gems", "Helmet", ["gem_level"]),
    ("#% increased Rarity of Items found", "Ring", []),
])
def test_mods_fall_into_their_groups(identitaet, kategorie, erwartet) -> None:
    assert groups_of(identitaet, kategorie) == erwartet


# --- Aus dem Charakter ---------------------------------------------------------------


def _angelegt(slot: str, base: str, *verteidigung: str, klasse: str = "",
              gems: list[dict] | None = None, sockel: int = 0) -> Item:
    props = [ItemProperty(name=klasse, values=[])] if klasse else []
    props += [ItemProperty(name=v, values=[["100", 0]]) for v in verteidigung]
    return Item.model_validate({
        "id": f"{slot}-{base}", "typeLine": base, "baseType": base, "frameType": 2,
        "inventoryId": slot, "properties": [p.model_dump() for p in props],
        "sockets": [Socket(group=0).model_dump() for _ in range(sockel)],
        "socketedItems": gems or []})


def _gem(name: str, tags: str, socket: int, support: bool = False) -> dict:
    return {"typeLine": name, "support": support, "socket": socket,
            "properties": [{"name": tags, "values": []}]}


def test_defences_need_half_of_the_armour_pieces() -> None:
    """Ein Hybrid-Helm macht einen Armour-Charakter nicht zum ES-Charakter."""
    items = [_angelegt("Helm", "Reaver Helmet", "Armour", "Energy Shield"),
             _angelegt("BodyArmour", "Colosseum Plate", "Armour"),
             _angelegt("Gloves", "Antique Gauntlets", "Armour"),
             _angelegt("Boots", "Antique Greaves", "Armour")]
    wuensche = from_character("Chieftain", items)
    assert wuensche.defences == {"Armour"}
    assert wuensche.weight("life") == ESSENTIAL
    assert wuensche.weight("energy_shield") == IGNORE
    assert wuensche.weight("armour") == NICE
    assert wuensche.weight("fire_res") == ESSENTIAL and wuensche.weight("chaos_res") == NICE
    assert wuensche.weight("movement") == ESSENTIAL


def test_inventory_items_do_not_decide_the_defences() -> None:
    items = [_angelegt("MainInventory", "Steel Circlet", "Energy Shield"),
             _angelegt("BodyArmour", "Plate Vest", "Armour")]
    assert from_character("Marauder", items).defences == {"Armour"}


def test_without_armour_the_class_decides() -> None:
    assert from_character("Necromancer", []).defences == {"Energy Shield"}
    hexe = from_character("Witch", [])
    assert hexe.weight("energy_shield") == ESSENTIAL and hexe.weight("life") == NICE
    assert from_character("Slayer", []).defences == {"Armour", "Evasion"}
    assert from_character("", []).defences == set()


def test_the_main_skill_tags_and_weapons_come_from_the_equipment() -> None:
    """Die Haupt-Gem ist die aktive Gem in der größten Link-Gruppe — hier
    Righteous Fire im 4-Link, nicht die Aura im Helm."""
    # Reihenfolge mit Absicht: Helm und Support kommen zuerst — gewinnen
    # sie, ist die Wahl falsch (Gegenprobe).
    brust = _angelegt("BodyArmour", "Plate Vest", "Armour", sockel=4, gems=[
        _gem("Added Lightning Damage Support", "Support, Lightning", 0, support=True),
        _gem("Righteous Fire", "Spell, AoE, Fire", 1)])
    helm = _angelegt("Helm", "Iron Hat", "Armour", sockel=1, gems=[
        _gem("Herald of Ice", "Aura, Cold", 0)])
    zepter = _angelegt("Weapon", "Void Sceptre", klasse="Sceptre")
    schild = _angelegt("Offhand", "Pine Buckler", "Evasion")
    wuensche = from_character("Chieftain", [helm, brust, zepter, schild])
    assert wuensche.weight("fire") == NICE and wuensche.weight("spell") == NICE
    assert wuensche.weight("area") == NICE and wuensche.weight("cold") == IGNORE
    assert wuensche.weight("lightning") == IGNORE
    assert wuensche.weapons == {"Sceptre", "Shield"}


# --- Aus einem Build-Guide ------------------------------------------------------------


def _set(kennung: str, titel: str, slots: dict[str, str]) -> str:
    zeilen = "".join(f'<Slot name="{n}" itemId="{i}"/>' for n, i in slots.items())
    return f'<ItemSet id="{kennung}" title="{titel}">{zeilen}</ItemSet>'


ITEMS = {
    "1": """Rarity: RARE
New Item
Reaver Helmet
ArmourBasePercentile: 1
Implicits: 0
+54 to maximum Life
+29% to Fire Resistance
{tags:attribute}{crafted}{range:0.5}+(21-25) to Dexterity""",
    "2": """Rarity: RARE
New Item
Antique Greaves
ArmourBasePercentile: 1
Implicits: 0
+62 to maximum Life
+29% to Fire Resistance
{tags:speed}{crafted}{range:0.5}(15-19)% increased Movement Speed""",
    "3": """Rarity: MAGIC
Cauterising Jingling Spirit Shield
EnergyShieldBasePercentile: 1
Implicits: 1
+5% to all Elemental Resistances
{tags:caster_damage}{range:0.5}(10-15)% increased Spell Damage""",
    "4": """Rarity: RARE
New Item
Two-Stone Ring (Fire/Cold)
Implicits: 1
{tags:elemental}+(12-16)% to Fire and Cold Resistances
+45 to maximum Life
Regenerate 5.8 Life per second
{crafted}+(21-25) to Dexterity""",
    "5": """Rarity: UNIQUE
Kaom's Heart
Glorious Plate
EnergyShieldBasePercentile: 1
Implicits: 0
+500 to maximum Life
+20% to Chaos Resistance""",
    "6": """Rarity: MAGIC
Crystal Sceptre of Burning
Implicits: 1
22% increased Elemental Damage
^1Comment line from the guide author
30% increased Fire Damage""",
}
BASEN = {"Reaver Helmet": "Helmet", "Antique Greaves": "Boots", "Jingling Spirit Shield": "Shield",
         "Spirit Shield": "Shield", "Two-Stone Ring": "Ring", "Glorious Plate": "Body Armour",
         "Crystal Sceptre": "Sceptre"}


def _guide_xml() -> ElementTree.Element:
    items = "".join(f'<Item id="{k}">{v}</Item>' for k, v in ITEMS.items())
    saetze = (_set("1", "^4Level 41-60 {3}", {"Helmet": "1", "Boots": "2", "Weapon 2": "3",
                                             "Ring 1": "4", "Weapon 1": "6", "Flask 1": "1",
                                             "Gloves": "0"})
              + _set("2", "Lvl 90 endgame", {"Body Armour": "5", "Helmet": "1"})
              + _set("3", "Swap set", {"Ring 1": "4"}))
    return ElementTree.fromstring(f"<PathOfBuilding><Items>{items}{saetze}</Items></PathOfBuilding>")


def test_the_item_sets_of_a_guide_are_read() -> None:
    saetze = guide_sets(_guide_xml(), BASEN)
    assert [(s.title, s.low, s.high) for s in saetze] == [
        ("Level 41-60", 41, 60), ("Lvl 90 endgame", 90, 100), ("Swap set", 0, 0)]
    erstes = {t.slot: t for t in saetze[0].items}
    assert set(erstes) == {"Helmet", "Boots", "Weapon 2", "Ring 1", "Weapon 1"}  # ohne Flask/leer
    assert erstes["Helmet"].category == "Helmet"
    assert erstes["Weapon 2"].base == "Jingling Spirit Shield"      # Magic: Basis im Namen
    assert erstes["Weapon 1"].category == "Sceptre"
    assert erstes["Ring 1"].category == "Ring"                     # "(Fire/Cold)" abgeschnitten
    # Implizite zählen nicht, eine Spanne wird zu ihrem unteren Ende.
    assert erstes["Weapon 2"].lines == [("#% increased Spell Damage", [10])]
    assert ("# to Dexterity", [21]) in erstes["Helmet"].lines


def test_the_set_for_the_level_is_chosen() -> None:
    saetze = guide_sets(_guide_xml(), BASEN)
    assert choose_set(saetze, 50).title == "Level 41-60"
    assert choose_set(saetze, 75).title == "Level 41-60"        # höchste Untergrenze darunter
    assert choose_set(saetze, 95).title == "Lvl 90 endgame"
    assert choose_set(saetze, 10).title == "Level 41-60"        # nichts passt: das erste
    assert choose_set([], 50) is None


def test_a_containing_set_wins_over_one_that_ended_below() -> None:
    """Level 70: "Level 1-90" enthält es, "Level 50-60" ist darunter
    vorbei — obwohl dessen Untergrenze höher liegt."""
    lang, kurz = GuideSet("Level 1-90", 1, 90, []), GuideSet("Level 50-60", 50, 60, [])
    assert choose_set([lang, kurz], 70) is lang
    assert choose_set([lang, kurz], 55) is kurz                      # die engere Spanne
    spaet = GuideSet("Lvl 90", 90, 100, [])
    assert choose_set([spaet, kurz], 75) is kurz                     # nicht einfach das erste


def test_a_real_pob_code_round_trips_through_the_import() -> None:
    code = base64.urlsafe_b64encode(zlib.compress(ElementTree.tostring(_guide_xml()))).decode()
    wurzel = pob_import.read_xml(code)
    assert len(guide_sets(wurzel, BASEN)) == 3
    fremd = base64.urlsafe_b64encode(zlib.compress(b"<Other/>")).decode()
    with pytest.raises(pob_import.PobImportError, match="not a Path of Building build"):
        pob_import.read_xml(fremd)


def test_the_slot_lists_of_a_guide_carry_its_values_as_goals() -> None:
    """Je Platz, was der Guide dort auf dem Rare hat. Oben steht, was auf
    den meisten Teilen vorkommt (Life und Fire Res auf Helm, Stiefeln;
    Life dazu auf dem Ring)."""
    listen = slot_priorities.from_guide(guide_sets(_guide_xml(), BASEN)[0], None)
    assert listen.slots == {
        "Helm": [Wish("life", 54), Wish("fire_res", 29), Wish("dexterity", 21)],
        "Boots": [Wish("life", 62), Wish("fire_res", 29), Wish("movement", 15)],
        "Offhand": [Wish("spell_damage", 10)],
        "Ring": [Wish("life", 45), Wish("dexterity", 21), Wish("regen", 5.8)],
        "Weapon": [Wish("fire_damage", 30)]}


def test_uniques_in_a_guide_set_say_nothing() -> None:
    """Kaom's Heart ist kein Wunsch an eine Rare-Rüstung."""
    listen = slot_priorities.from_guide(guide_sets(_guide_xml(), BASEN)[1], None)
    assert set(listen.slots) == {"Helm"}


def test_two_rings_share_the_lower_goal_and_filler_is_left_out() -> None:
    teil = lambda kat, *zeilen: GuideItem(  # noqa: E731
        "x", "x", kat, [(i, w if isinstance(w, list) else [w]) for i, w in zeilen])
    satz = GuideSet("x", 0, 0, [
        teil("Ring", ("# to maximum Life", 90.0), ("#% to Fire and Chaos Resistances", 15.0)),
        teil("Ring", ("# to maximum Life", 70.0), ("#% to Chaos Resistance", 30.0)),
        teil("Helmet", ("# to maximum Life", 80.0), ("#% increased Armour", 60.0),
             ("#% increased Stun and Block Recovery", 20.0), ("#% to Cold Resistance", -20.0),
             ("Adds # to # Fire Damage", [10.0, 30.0]),
             ("Cannot be Frozen", [])),
        teil("Flask", ("#% increased Charges", 10.0))])
    listen = slot_priorities.from_guide(satz, None)
    assert listen.slots["Ring"] == [Wish("life", 70), Wish("chaos_res", 15), Wish("fire_res", 15)]
    # Keine Rüstungs-Prozente, kein Füller, kein Nachteil.
    assert listen.slots["Helm"] == [Wish("life", 80), Wish("mod:Adds # to # Fire Damage", 20)]
    assert set(listen.slots) == {"Ring", "Helm"}


def test_the_table_takes_new_find_colours_without_a_rebuild(qapp) -> None:
    from poe_view.ui.item_table import ItemTableModel
    from tests.test_good_finds import TOLL, _ring
    model = ItemTableModel()
    model.set_items([_ring("r1", TOLL)], ["MainInventory"], changed_ids={"r1"},
                    find_worth={"r1": GOOD})
    signale = []
    model.dataChanged.connect(lambda *a: signale.append(a))
    model.set_find_worth({})
    assert model._find_worth == {} and signale
    assert model._changed_ids == {"r1"}                             # Türkis bleibt
