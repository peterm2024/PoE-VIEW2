"""Dust-Werte der Uniques (ARCHITEKTUR §4.82). Peter, 2026-12-26:
"fang mit dem Dust-Wert an"."""

from __future__ import annotations

import pytest

from poe_view.api.models import Item
from poe_view.services.affixes import identity
from poe_view.services.dust import corrupted_implicits, dust_for, explain
from poe_view.services.dust_table import BASE_IMPLICITS, UNIQUES


def _u(name: str = "Tabula Rasa", basis: str = "Simple Robe", ilvl: int = 84, **mehr) -> Item:
    qualitaet = mehr.pop("quality", 0)
    felder = {"name": name, "typeLine": basis, "baseType": basis, "ilvl": ilvl, "frameType": 3,
              "identified": True, "w": 2, "h": 3, "x": 0, "y": 0, **mehr}
    if qualitaet:
        felder["properties"] = [{"name": "Quality", "values": [[f"+{qualitaet}%", 1]]}]
    return Item.model_validate(felder)


# --- Rechnung --------------------------------------------------------------- #

def test_the_examples_of_poedb() -> None:
    """Die beiden Spalten der Tabelle: Item-Level 84, ohne und mit 20 %."""
    assert dust_for(_u("Headhunter", "Leather Belt")).total == 2_227_900
    assert dust_for(_u("Headhunter", "Leather Belt", quality=20)).total == 3_119_060


@pytest.mark.parametrize(("ilvl", "faktor"), [(1, 1), (65, 1), (66, 2), (83, 19), (84, 20), (100, 20)])
def test_the_item_level_counts_from_65_to_84(ilvl, faktor) -> None:
    dust = dust_for(_u("Headhunter", "Leather Belt", ilvl))
    assert dust.level_factor == faktor and dust.total == 111_395 * faktor


@pytest.mark.parametrize(("name", "ilvl", "rog"), [
    ("Soul Strike", 69, 5031), ("Soul Strike", 70, 6037), ("Lochtonial Caress", 81, 2125),
    ("Demon Stitcher", 80, 8160), ("Doedre's Tongue", 83, 33131), ("The Stormheart", 83, 5272),
    ("Foulborn The Aylardex", 69, 1956)])
def test_the_numbers_rog_showed_in_the_game(name, ilvl, rog) -> None:
    """Peters Bilder vom 2026-12-27. Auf Fünfer gerundet wie bei poedb kämen
    5030, 6035, 33130 und 5270 heraus. Das Item-Level des Stormheart ist
    erschlossen, die übrigen standen im Item-Cache."""
    assert dust_for(_u(name, ilvl=ilvl)).total == rog


def test_a_value_the_computer_cannot_hold_exactly_is_not_cut_off() -> None:
    assert 500 * UNIQUES["Ashrend"] < 1005                  # 1004,9999…
    assert dust_for(_u("Ashrend")).total == 5025


def test_the_bonuses_are_rounded_before_the_item_level_counts() -> None:
    """Ebenfalls Rogs Anzeige. In einem Zug gerechnet kämen 36007 und 19558
    heraus."""
    assert dust_for(_u("Mon'tregul's Grasp", "Void Sceptre", 78, quality=21)).total == 36004
    doomsower = _u("Doomsower", "Lion Sword", 69, quality=18, corrupted=True, implicitMods=[
        "Socketed Gems are Supported by Level 17 Added Chaos Damage Support",
        "11% increased Physical Damage"])
    assert dust_for(doomsower).total == 19557


def test_influences_and_corrupted_implicits_add_half_each() -> None:
    schlicht = dust_for(_u("Headhunter", "Leather Belt")).total
    beides = _u("Headhunter", "Leather Belt", corrupted=True,
                influences={"shaper": True, "elder": False},
                implicitMods=["6% increased maximum Life"])
    assert dust_for(beides).total == schlicht * 2
    assert explain(dust_for(beides), 84) == (
        "Dust 4,455,800 (item level 84: 20 of 20, 1 influence: +50%, 1 corrupted implicit: +50%)")


def test_only_implicits_the_base_does_not_have_come_from_corruption() -> None:
    eigenes, fremdes = "+28 to maximum Life", "+1 to Level of Socketed Gems"
    guertel = lambda implicits, **mehr: _u("Headhunter", "Leather Belt",  # noqa: E731
                                           implicitMods=implicits, **mehr)
    assert corrupted_implicits(guertel([eigenes], corrupted=True)) == 0
    assert corrupted_implicits(guertel([fremdes], corrupted=True)) == 1
    assert corrupted_implicits(guertel([fremdes, fremdes], corrupted=True)) == 2
    # Unverdorben mit altem Basis-Implicit (Standard): zählt nicht.
    assert corrupted_implicits(guertel([fremdes])) == 0
    assert corrupted_implicits(guertel([fremdes], corrupted=True, synthesised=True)) == 0
    eigene = _u("Eyes of the Greatwolf", "Greatwolf Talisman", corrupted=True,
                implicitMods=["40% increased Cold Damage"])
    assert corrupted_implicits(eigene) == 0


@pytest.mark.parametrize(("basis", "zeile", "anzahl"), [
    # Die Basis selbst, in der heutigen und der früheren Schreibweise.
    ("Gold Ring", "+10% to Item Rarity", 0),
    ("Gold Ring", "10% increased Rarity of Items found", 0),
    # Früher hatte der Moonstone Ring Energy Shield; eine Vaal Orb gibt das nicht.
    ("Moonstone Ring", "+20 to maximum Energy Shield", 0),
    # Schreibt das Spiel anders als RePoE, ist aber eindeutig fremd.
    ("Gold Ring", "Grants Level 23 Flammability Skill", 1),
])
def test_a_base_implicit_is_never_taken_for_corruption(basis, zeile, anzahl) -> None:
    ring = _u("Andvarius", basis, corrupted=True, implicitMods=[zeile])
    assert corrupted_implicits(ring) == anzahl


def test_a_mod_line_reads_the_same_from_both_sources() -> None:
    assert identity("+28 to maximum Life") == identity("+(20-30) to maximum Life")
    assert identity("(8-12)% increased Spell Damage") == identity("9% increased Spell Damage")
    assert identity("Regenerate 1.6 Life per second") == identity("Regenerate (1.2-1.6) Life per second")
    assert identity("+(-25-50)% to Fire Resistance") == identity("-7% to Fire Resistance")


def test_what_has_no_value() -> None:
    assert dust_for(_u("Bloodboil")) is None                       # nicht in der Tabelle
    assert dust_for(_u("", identified=False)) is None
    assert dust_for(_u("Headhunter", frameType=2)) is None
    # Rog nimmt weder Maps noch Flaschen an, auch wenn poedb ihnen einen Wert gibt.
    assert "Rotgut" in UNIQUES and dust_for(_u("Rotgut", "Quicksilver Flask")) is None
    assert "Mao Kun" in UNIQUES and dust_for(_u("Mao Kun", "Map (Tier 11)")) is None
    # Foulborn steht nur unter dem gewöhnlichen Namen in der Tabelle.
    assert dust_for(_u("Foulborn Tulborn")).total == dust_for(_u("Tulborn")).total


def test_the_table_is_complete() -> None:
    assert len(UNIQUES) > 1500 and "Mjölner" in UNIQUES
    assert BASE_IMPLICITS["Leather Belt"] == ("# to maximum Life",)


def test_the_table_tool_notices_a_changed_page(monkeypatch) -> None:
    import tools.make_dust_table as werkzeug
    zeile = '<tr><td><a href="x">{}</a></td><td>{}</td><td>{}</td><td>1</td></tr>'
    monkeypatch.setattr(werkzeug, "MINDESTENS", 1)
    assert werkzeug.read_values(zeile.format("Mj&ouml;lner", 34.32, 85800)) == {"Mjölner": 34.32}
    with pytest.raises(SystemExit, match="Formel"):
        werkzeug.read_values(zeile.format("A", 1, 9999))
    with pytest.raises(SystemExit, match="Zwei Werte"):
        werkzeug.read_values(zeile.format("A", 1, 2500) + zeile.format("A", 2, 5000))
    monkeypatch.setattr(werkzeug, "MINDESTENS", 2)
    with pytest.raises(SystemExit, match="umgebaut"):
        werkzeug.read_values(zeile.format("A", 1, 2500))
    assert werkzeug.read_implicits({"b": {"name": "B", "implicits": ["m"]}},
                                   {"m": {"text": "+(1-2) to X\n5% Y"}}) == {"B": ("# to X", "#% Y")}
