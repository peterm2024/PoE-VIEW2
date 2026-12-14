"""Wunschliste der guten Funde (ARCHITEKTUR §4.67).

Peter, 2026-12-13: "wir brauchen einen Editor für die individuellen
Prioritäten" — vorbelegt aus dem Charakter oder aus einem Build-Guide
(pobb.in/Path of Building)."""

from __future__ import annotations

import base64
import zlib
from xml.etree import ElementTree

import pytest

from poe_view.api.models import Character, Item, ItemProperty, Socket
from poe_view.services import find_wishes, pob_import
from poe_view.services.find_wishes import (IGNORE, ESSENTIAL, NICE, Wishes, choose_set,
                                           from_character, from_guide, groups_of, guide_sets)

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


# --- Speichern -------------------------------------------------------------------------


def test_the_list_survives_saving_and_loading(tmp_path) -> None:
    pfad = tmp_path / "w.json"
    eine = Wishes(weights={"life": ESSENTIAL, "fire_res": NICE, "evasion": IGNORE},
                  defences={"Armour"}, weapons={"Sceptre"}, three_link_until=12,
                  four_link_until=33, source="guide", guide="https://pobb.in/x",
                  guide_set="Level 41-60")
    find_wishes.save({"WitchOfPeter": eine}, pfad)
    geladen = find_wishes.load(pfad)
    assert geladen["WitchOfPeter"] == Wishes(
        weights={"life": ESSENTIAL, "fire_res": NICE}, defences={"Armour"},
        weapons={"Sceptre"}, three_link_until=12, four_link_until=33, source="guide",
        guide="https://pobb.in/x", guide_set="Level 41-60")


def test_broken_or_foreign_entries_are_dropped(tmp_path) -> None:
    pfad = tmp_path / "w.json"
    pfad.write_text('{"characters": {"A": {"weights": {"life": 2, "nonsense": 2, '
                    '"fire_res": 7}, "defences": ["Armour", "Wood"], "three_link_until": '
                    'true, "four_link_until": 500}, "B": 3}}', encoding="utf-8")
    geladen = find_wishes.load(pfad)
    assert list(geladen) == ["A"]
    a = geladen["A"]
    assert a.weights == {"life": ESSENTIAL} and a.defences == {"Armour"}
    assert (a.three_link_until, a.four_link_until) == (20, 30)
    pfad.write_text("kaputt", encoding="utf-8")
    assert find_wishes.load(pfad) == {}
    assert find_wishes.load(tmp_path / "fehlt.json") == {}


def test_the_file_lives_in_the_app_data_dir() -> None:
    from poe_view import config
    pfad = find_wishes.path_for("TestAccount#1234")
    assert pfad.parent == config.APP_DATA_DIR
    assert pfad.name == "find-wishes-TestAccount#1234.json"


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
    assert erstes["Helmet"].category == "Helmet" and erstes["Helmet"].defences == {"Armour"}
    assert erstes["Weapon 2"].base == "Jingling Spirit Shield"      # Magic: Basis im Namen
    assert erstes["Weapon 1"].category == "Sceptre"
    assert erstes["Ring 1"].category == "Ring"                     # "(Fire/Cold)" abgeschnitten
    # Implizite zählen nicht, gecraftete sind markiert, Spannen werden zur Zahl.
    assert erstes["Weapon 2"].lines == [("#% increased Spell Damage", False)]
    assert ("# to Dexterity", True) in erstes["Helmet"].lines


def test_a_guide_set_becomes_a_wish_list() -> None:
    """Auf zwei Teilen gewürfelt: wichtig. Auf einem oder nur gecraftet:
    nett. Movement Speed auf Boots immer wichtig, auch gecraftet.
    Rüstungsarten nur von Helm/Brust/Handschuhen/Stiefeln — der Spirit
    Shield bringt kein Energy Shield hinein."""
    w = from_guide(guide_sets(_guide_xml(), BASEN)[0], "https://pobb.in/x")
    assert w.weight("life") == ESSENTIAL and w.weight("fire_res") == ESSENTIAL
    # "Fire and Cold Resistances" ist beim Two-Stone Ring der Implizit.
    assert w.weight("cold_res") == IGNORE and w.weight("spell") == NICE
    assert w.weight("dexterity") == NICE              # auf zwei Teilen, aber nur gecraftet
    assert w.weight("movement") == ESSENTIAL
    assert w.weight("life_regen") == NICE and w.weight("fire") == NICE
    assert w.weight("elemental") == IGNORE                         # nur implizit
    assert w.defences == {"Armour"}
    assert w.weapons == {"Sceptre", "Shield"}
    assert (w.source, w.guide, w.guide_set) == ("guide", "https://pobb.in/x", "Level 41-60")


def test_uniques_in_a_guide_set_say_nothing() -> None:
    """Pohx trägt ab 90 Uniques auf Energy-Shield-Basen — deren feste Mods
    und Basis sind kein Wunsch an einen Rare-Drop."""
    w = from_guide(guide_sets(_guide_xml(), BASEN)[1])
    assert w.weight("chaos_res") == IGNORE
    assert w.defences == {"Armour"}
    assert w.weight("life") == NICE                                 # nur der Helm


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
    from poe_view.services.find_wishes import GuideSet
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


# --- Editor ------------------------------------------------------------------------------

from poe_view.ui.find_wishes_dialog import FindWishesDialog  # noqa: E402


def _dialog(qapp, wishes: Wishes | None = None, level: int = 50, loader=None):
    return FindWishesDialog(
        "WitchOfPeter", level, wishes or Wishes(weights={"life": ESSENTIAL}),
        from_character=lambda: Wishes(weights={"energy_shield": ESSENTIAL},
                                      defences={"Energy Shield"}),
        load_guide=loader or (lambda text: guide_sets(_guide_xml(), BASEN)))


def test_the_section_titles_keep_their_ampersand(qapp) -> None:
    """ "Life & defence" — ein einzelnes & wäre für Qt ein Tastenkürzel und
    verschwände (nativ gesehen: "Life  defence")."""
    from PySide6.QtWidgets import QGroupBox
    d = _dialog(qapp)
    titel = {b.title() for b in d.findChildren(QGroupBox)}
    assert "Life && defence" in titel and "Damage && other" in titel
    d.close()


def test_the_editor_shows_and_returns_the_list(qapp) -> None:
    eine = Wishes(weights={"life": ESSENTIAL, "fire_res": NICE}, defences={"Armour"},
                  weapons={"Sceptre"}, three_link_until=15, four_link_until=40)
    d = _dialog(qapp, eine)
    assert d.weight_combos["life"].currentText() == "+3 Essential"
    assert d.weight_combos["fire_res"].currentText() == "+2 Nice to have"
    assert d.weight_combos["mana"].currentText() == "0 Not relevant"
    assert [d.weight_combos["mana"].itemText(i) for i in range(7)] == [
        "+4 Must have", "+3 Essential", "+2 Nice to have", "+1 OK", "0 Not relevant",
        "-1 Rather not", "-2 Brick"]
    assert d.defence_boxes["Armour"].isChecked() and not d.defence_boxes["Evasion"].isChecked()
    d.weight_combos["mana"].setCurrentIndex(d.weight_combos["mana"].findData(NICE))
    d.weapon_boxes["Wand"].setChecked(True)
    d._save()
    assert d.result_wishes == Wishes(
        weights={"life": ESSENTIAL, "fire_res": NICE, "mana": NICE}, defences={"Armour"},
        weapons={"Sceptre", "Wand"}, three_link_until=15, four_link_until=40)
    d.close()


def test_filling_from_the_character_keeps_the_link_levels(qapp) -> None:
    d = _dialog(qapp, Wishes(weights={"life": ESSENTIAL}, three_link_until=9))
    d._fill_from_character()
    w = d.current_wishes()
    assert w.weights == {"energy_shield": ESSENTIAL} and w.defences == {"Energy Shield"}
    assert w.three_link_until == 9
    assert d.source_label.text() == "Filled from the character's equipment"
    d.close()


def test_filling_from_a_guide_picks_the_set_for_the_level(qapp) -> None:
    d = _dialog(qapp, level=95)
    assert d.fill_from_guide("https://pobb.in/x")
    assert d.set_combo.currentText() == "Lvl 90 endgame"            # Spanne steht schon drin
    assert d.set_combo.itemText(2) == "Swap set"
    assert d.current_wishes().guide_set == "Lvl 90 endgame"
    d._on_set_chosen(0)                                       # anderes Set gewählt
    w = d.current_wishes()
    assert w.guide_set == "Level 41-60" and w.guide == "https://pobb.in/x"
    assert w.weight("movement") == ESSENTIAL and w.source == "guide"
    d.close()


def test_an_unreadable_guide_is_reported(qapp, monkeypatch) -> None:
    meldungen: list[str] = []
    monkeypatch.setattr("poe_view.ui.find_wishes_dialog.QMessageBox.warning",
                        lambda parent, titel, text: meldungen.append(text))

    def kaputt(text):
        raise pob_import.PobImportError("pobb.in answered 404")
    d = _dialog(qapp, loader=kaputt)
    assert not d.fill_from_guide("https://pobb.in/nix")
    assert meldungen == ["Could not read the build: pobb.in answered 404."]
    assert d.current_wishes().weights == {"life": ESSENTIAL}      # nichts überschrieben
    d.close()


def test_reset_hands_back_none(qapp) -> None:
    d = _dialog(qapp)
    d._reset()
    assert d.result_wishes is None
    d.close()


# --- Im Hauptfenster -------------------------------------------------------------------------

from poe_view.services.good_finds import GOOD, GREAT  # noqa: E402
from poe_view.ui.main_window import MainWindow  # noqa: E402

from tests.test_good_finds import TOLL, WISSEN, _ring  # noqa: E402


def _fenster(monkeypatch):
    win = MainWindow()
    win._mod_knowledge = WISSEN
    win._account_name = "TestAccount#1234"
    win._all_characters = [Character.model_validate(
        {"name": "WitchOfPeter", "class": "Marauder", "level": 50, "league": "Standard"})]
    monkeypatch.setattr(win.worker, "submit", lambda job: None)
    monkeypatch.setattr("poe_view.ui.good_find_sound.play", lambda: None)
    return win


def _zu(win) -> None:
    win.worker.stop()
    win.worker.wait(5000)


def test_a_stored_list_decides_and_saving_rejudges_the_marked_finds(qapp, monkeypatch) -> None:
    """Gespeichert → Datei im App-Ordner; die schon markierten Funde werden
    neu bewertet und verlieren die Farbe, wenn sie nicht mehr zählen."""
    win = _fenster(monkeypatch)
    try:
        win._current_character_name = "WitchOfPeter"
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        assert win._good_finds["WitchOfPeter"]["r1"].worth == GREAT
        assert win.table_model._find_worth == {"r1": GREAT}

        ohne_life = Wishes(weights={"fire_res": ESSENTIAL})
        monkeypatch.setattr(FindWishesDialog, "exec", lambda self: (
            setattr(self, "result_wishes", ohne_life), self.DialogCode.Accepted)[1])
        win._open_find_wishes(win._all_characters[0])
        assert "r1" not in win._good_finds["WitchOfPeter"]
        assert win.table_model._find_worth == {}
        assert find_wishes.load(find_wishes.path_for("TestAccount#1234")) == {
            "WitchOfPeter": ohne_life}

        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r2", TOLL)], False)
        assert "r2" not in win._good_finds["WitchOfPeter"]          # zählt nur noch Fire

        monkeypatch.setattr(FindWishesDialog, "exec", lambda self: (
            setattr(self, "result_wishes", None), self.DialogCode.Accepted)[1])
        win._open_find_wishes(win._all_characters[0])               # Reset
        assert find_wishes.load(find_wishes.path_for("TestAccount#1234")) == {}
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r3", TOLL)], False)
        assert win._good_finds["WitchOfPeter"]["r3"].worth == GREAT
    finally:
        _zu(win)


def test_a_cancelled_editor_changes_nothing(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch)
    try:
        monkeypatch.setattr(FindWishesDialog, "exec", lambda self: self.DialogCode.Rejected)
        win._open_find_wishes(win._all_characters[0])
        assert not find_wishes.path_for("TestAccount#1234").exists()
    finally:
        _zu(win)


def test_stored_lists_follow_the_account(qapp, monkeypatch, tmp_path) -> None:
    find_wishes.save({"WitchOfPeter": Wishes(weights={"mana": ESSENTIAL})},
                     find_wishes.path_for("PeterM"))
    win = _fenster(monkeypatch)
    try:
        assert win._wishes_for("WitchOfPeter").weight("mana") == IGNORE    # anderes Konto
        win._account_name = "PeterM"
        assert win._wishes_for("WitchOfPeter").weight("mana") == ESSENTIAL
    finally:
        _zu(win)


def test_the_character_menu_offers_the_editor(qapp, monkeypatch) -> None:
    from poe_view.ui import character_list as character_list_module
    from tests.test_character_list import _FakeMenu, make_char
    liste = character_list_module.CharacterList()
    char = make_char("WitchOfPeter", 5)
    liste.set_characters([char])
    monkeypatch.setattr(character_list_module, "QMenu", _FakeMenu)
    angefragt = []
    liste.character_wishes_requested.connect(angefragt.append)
    liste._on_context_menu(liste.visualItemRect(liste.item(0)).center())
    assert angefragt == [char]
    liste.close()


def test_the_table_takes_new_find_colours_without_a_rebuild(qapp) -> None:
    from poe_view.ui.item_table import ItemTableModel
    model = ItemTableModel()
    model.set_items([_ring("r1", TOLL)], ["MainInventory"], changed_ids={"r1"},
                    find_worth={"r1": GOOD})
    signale = []
    model.dataChanged.connect(lambda *a: signale.append(a))
    model.set_find_worth({})
    assert model._find_worth == {} and signale
    assert model._changed_ids == {"r1"}                             # Türkis bleibt
