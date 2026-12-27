"""Affixe eines Items erschließen und daraus der Dust (ARCHITEKTUR §4.83).

Peter, 2026-12-27: "Wir könnten den Dustwert ja dann eigentlich auch für alle
Items bestimmen und in der Itemliste aufnehmen"."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt

from poe_view.api.models import Item
from poe_view.extras.kingsmarch.dust import dust_cell, rare_dust
from poe_view.services import affixes as af
from poe_view.ui.item_table import DUST_COL, NUMERIC_SORT_ROLE, ItemFilterProxy, ItemTableModel


def _mod(art: str, stufe: int, text: str, gruppe: str, tags=("body_armour",), **mehr) -> dict:
    return {"domain": "item", "generation_type": art, "required_level": stufe, "text": text,
            "groups": [gruppe], "spawn_weights": [*({"tag": t, "weight": 100} for t in tags),
                                                  {"tag": "default", "weight": 0}], **mehr}


MODS = {
    "Life1": _mod("prefix", 1, "+(3-9) to maximum Life", "Life"),
    "Life8": _mod("prefix", 64, "+(80-89) to maximum Life", "Life"),
    "Cold6": _mod("suffix", 60, "+(36-41)% to [Resistances|Cold Resistance]", "Cold"),
    "Armour3": _mod("prefix", 30, "+(21-40) to Armour", "Armour"),
    "Hybrid2": _mod("prefix", 20, "+(5-20) to Armour\n+(10-14) to maximum Life", "Hybrid"),
    "RoyaleLife": _mod("prefix", 5, "+(80-89) to maximum Life", "Life"),
    "BootsOnly": _mod("prefix", 7, "+(80-89) to maximum Life", "Life", tags=("boots",)),
    "Essence": _mod("suffix", 50, "+(50-60)% to Cold Resistance", "Cold", is_essence_only=True),
    "Veiled": {**_mod("suffix", 60, "+(9-10)% to Fire and Chaos Resistances", "FireChaos", ()),
               "domain": "unveiled"},
    "CraftedCold": {**_mod("suffix", 20, "+(36-41)% to Cold Resistance", "Cold", ()),
                    "domain": "crafted"},
    "CraftedGone": {**_mod("suffix", 1, "+(36-41)% to Cold Resistance", "Cold", ()),
                    "domain": "crafted"},
    "Unique": {**_mod("unique", 1, "+(36-41)% to Cold Resistance", "Cold")},
}
BASEN = {"b": {"name": "Full Dragonscale", "tags": ["body_armour"], "item_class": "Body Armour"},
         "r": {"name": "Amethyst Ring", "tags": ["ring"], "item_class": "Ring"}}
WERKBANK = [{"actions": {"add_explicit_mod": "CraftedCold"}, "item_classes": ["Body Armour"]},
            {"actions": {"change_socket_count": 2}, "item_classes": ["Body Armour"]}]


@pytest.fixture(scope="module")
def affixe() -> af.Affixes:
    return af.Affixes(MODS, BASEN, WERKBANK)


def _teil(*mods: str, ilvl: int = 84, basis: str = "Full Dragonscale", **mehr) -> Item:
    return Item.model_validate({"name": "Plague Jack", "typeLine": basis, "baseType": basis,
                                "ilvl": ilvl, "frameType": 2, "identified": True,
                                "explicitMods": list(mods), **mehr})


def _summe(*stufen: int) -> int:
    return sum(af.score(s) for s in stufen)


def test_the_points_of_a_modifier() -> None:
    assert [af.score(s) for s in (1, 50, 60, 81)] == [6, 62, 101, 281]


def test_one_modifier_per_line_and_two_in_one_line(affixe) -> None:
    assert affixe.score_of(_teil("+85 to maximum Life", "+40% to Cold Resistance")) == _summe(64, 60)
    # 30 + 15 Armour: ein reiner und ein Hybrid-Mod, nur so geht die Rechnung auf.
    assert affixe.score_of(_teil("+45 to Armour", "+12 to maximum Life")) == _summe(30, 20)


def test_what_cannot_be_on_the_item_does_not_count(affixe) -> None:
    """Royale-Mods, Mods anderer Basen, zu hohe Stufen, Unique-Mods."""
    assert affixe.score_of(_teil("+85 to maximum Life")) == _summe(64)
    assert affixe.score_of(_teil("+85 to maximum Life", ilvl=63)) == _summe(7)     # nur BootsOnly
    assert affixe.score_of(_teil("+200 to maximum Life")) is None
    assert affixe.score_of(_teil("+85 to maximum Life", basis="Unknown Base")) is None
    assert affixe.score_of(_teil()) is None


def test_two_possible_results_give_none() -> None:
    zwei = af.Affixes({"A": _mod("prefix", 10, "+(10-20) to Armour", "A"),
                       "B": _mod("suffix", 40, "+(15-30) to Armour", "B")}, BASEN)
    assert zwei.score_of(_teil("+12 to Armour")) == _summe(10)
    assert zwei.score_of(_teil("+18 to Armour")) is None


def test_a_magic_item_has_one_prefix_and_one_suffix(affixe) -> None:
    zeilen = "+45 to Armour", "+12 to maximum Life"
    assert affixe.score_of(_teil(*zeilen, frameType=1)) is None


def test_crafted_modifiers_count_with_the_level_of_their_recipe(affixe) -> None:
    kalt = "+40% to Cold Resistance"
    assert affixe.score_of(_teil(kalt, explicitModsFlags=[["crafted"]])) == _summe(20)
    assert affixe.score_of(_teil(kalt, explicitModsFlags=[[]])) == _summe(60)
    # Auf einem Ring gibt es das Rezept nicht.
    assert affixe.score_of(_teil(kalt, basis="Amethyst Ring",
                                 explicitModsFlags=[["crafted"]])) is None


def test_essences_and_veiled_modifiers_come_second(affixe) -> None:
    assert affixe.score_of(_teil("+55% to Cold Resistance")) == _summe(50)
    assert affixe.score_of(_teil("+10% to Fire and Chaos Resistances")) == _summe(60)


def test_a_search_that_takes_too_long_gives_none(affixe, monkeypatch) -> None:
    monkeypatch.setattr(af, "_MAX_SCHRITTE", 1)
    frisch = af.Affixes(MODS, BASEN, WERKBANK)
    assert frisch.score_of(_teil("+85 to maximum Life", "+40% to Cold Resistance")) is None
    # Auch wenn bis dahin schon ein Ergebnis da ist: Es kann weitere geben.
    zwei = af.Affixes({"A": _mod("prefix", 10, "+(10-20) to Armour", "A"),
                       "B": _mod("suffix", 40, "+(15-30) to Armour", "B")}, BASEN)
    assert zwei.score_of(_teil("+18 to Armour")) is None


def test_old_and_new_wording_mean_the_same() -> None:
    neu = af.Affixes({"R": _mod("suffix", 30, "+(8-12)% to Item Rarity", "R")}, BASEN)
    assert (neu.score_of(_teil("11% increased Rarity of Items found"))
            == neu.score_of(_teil("+11% to Item Rarity")) == _summe(30))


# --- Dust ------------------------------------------------------------------- #

class _Punkte:
    def __init__(self, punkte: int | None) -> None:
        self._punkte = punkte

    def score_of(self, item: Item) -> int | None:
        return self._punkte


@pytest.mark.parametrize(("punkte", "ilvl", "qualitaet", "rog"), [
    (843, 81, 0, 10748),        # Plague Jack
    (583, 80, 0, 6996),         # Brood Clasp
    (260, 78, 0, 2730),         # Cheetah's Chimerascale Boots of the Ice
    (262, 61, 20, 924),         # Morbid Tower, mit Werkbank-Mod
])
def test_the_numbers_rog_showed_for_rare_items(punkte, ilvl, qualitaet, rog) -> None:
    """Peters Bilder vom 2026-12-27."""
    felder = {"properties": [{"name": "Quality", "values": [[f"+{qualitaet}%", 1]]}]}
    teil = _teil("x", ilvl=ilvl, **(felder if qualitaet else {}))
    assert rare_dust(teil, _Punkte(punkte)).total == rog


def test_quality_is_rounded_before_the_item_level_counts() -> None:
    teil = _teil("x", ilvl=81, properties=[{"name": "Quality", "values": [["+20%", 1]]}])
    assert rare_dust(teil, _Punkte(843)).total == 15045            # in einem Zug: 15047


@pytest.mark.parametrize(("ilvl", "prozent"), [
    (1, 50), (46, 50), (47, 52), (67, 97), (68, 100), (69, 125), (84, 500), (100, 500)])
def test_the_item_level_in_percent(ilvl, prozent) -> None:
    assert rare_dust(_teil("x", ilvl=ilvl), _Punkte(100)).level_percent == prozent


def test_unmeasured_items_have_no_dust() -> None:
    for mehr in ({"influences": {"shaper": True}}, {"searing": True}, {"tangled": True},
                 {"synthesised": True}, {"identified": False}, {"frameType": 0},
                 {"corrupted": True, "implicitMods": ["+1 to Level of Socketed Gems"]}):
        assert rare_dust(_teil("x", **mehr), _Punkte(100)) is None, mehr
    assert rare_dust(_teil("x"), None) is None is rare_dust(_teil("x"), _Punkte(None))
    assert rare_dust(_teil("x", corrupted=True), _Punkte(100)) is not None


def _unique() -> Item:
    return _teil("x", name="Soul Strike", basis="Spike-Point Arrow Quiver", ilvl=70, frameType=3)


def test_the_column_shows_uniques_and_rares(qapp) -> None:
    modell = ItemTableModel()
    modell.dust_source = lambda item: dust_cell(item, _Punkte(None if item.ilvl == 1 else 843))
    modell.set_items([_teil("x", ilvl=81), _unique(), _teil("x", ilvl=1)])
    assert [modell.display_text(z, DUST_COL) for z in range(3)] == ["10748", "6037", ""]
    tipp = modell.data(modell.index(0, DUST_COL), Qt.ItemDataRole.ToolTipRole)
    assert tipp == "Dust 10,748 (modifiers: 843 points, item level 81: 425%)"
    proxy = ItemFilterProxy()
    proxy.setSourceModel(modell)
    proxy.setSortRole(NUMERIC_SORT_ROLE)
    proxy.sort(DUST_COL, Qt.SortOrder.DescendingOrder)
    assert [proxy.index(z, DUST_COL).data() for z in range(3)] == ["10748", "6037", ""]
    proxy.set_column_filter(DUST_COL, ">=7000")
    assert proxy.rowCount() == 1


def test_the_column_fills_when_the_mod_data_arrives(qapp) -> None:
    modell = ItemTableModel()
    da: list = []
    modell.dust_source = lambda item: dust_cell(item, da[0] if da else None)
    modell.set_items([_teil("x", ilvl=81)])
    assert modell.display_text(0, DUST_COL) == ""
    da.append(_Punkte(843))
    gemeldet = []
    modell.dataChanged.connect(lambda a, b, *_: gemeldet.append((a.column(), b.column())))
    modell.refresh_dust()
    assert gemeldet == [(DUST_COL, DUST_COL)] and modell.display_text(0, DUST_COL) == "10748"
