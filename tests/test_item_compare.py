"""Ein Teil gegen das angelegte (ARCHITEKTUR §4.68).

Peter, 2026-12-15: "In Abhängigkeit von der Stufe des Chars bzw. des
dropbaren Itemlevels die maximal erreichbaren Werte für die verschiedenen
möglichen Tiers. Dazu die aktuellen Boni der angelegten Items und dann in
Abhängigkeit der prozentualen Verbesserung berechnen." Geprüft an seinen
"Old"-Fächern — alles, was er gegen Besseres getauscht hat."""

from __future__ import annotations

import pytest

from poe_view.api.models import Character, Item, ItemProperty, Socket
from poe_view.services import item_compare
from poe_view.services.find_wishes import AVOID, BRICK, ESSENTIAL, NICE, Wishes
from poe_view.services.item_compare import (BRICKED, SIMILAR, UPGRADE, WORSE,
                                            attributes, compare, details, score, summary)
from poe_view.services.mod_knowledge import Knowledge, TierStep
from poe_view.ui.item_detail import ItemDetail

LIFE = [TierStep(1, 10, 19), TierStep(30, 40, 49), TierStep(60, 70, 79)]
FIRE = [TierStep(1, 6, 11), TierStep(36, 24, 29), TierStep(72, 42, 45)]
CHAOS = [TierStep(16, 5, 10), TierStep(68, 26, 30)]
LEITERN = {}
for _kat in ("Ring", "Gloves", "Body Armour", "Wand", "Sceptre"):
    LEITERN[("# to maximum Life", _kat)] = LIFE
    LEITERN[("#% to Fire Resistance", _kat)] = FIRE
    LEITERN[("#% to Chaos Resistance", _kat)] = CHAOS
# Die Chaos-Doppelresistenz gibt es nur von der Werkbank (§4.68).
EXTRA = {"#% to Fire and Chaos Resistances": [TierStep(1, 8, 9), TierStep(75, 13, 15)]}
WISSEN = Knowledge(LEITERN, EXTRA)
LISTE = Wishes(weights={"life": ESSENTIAL, "fire_res": ESSENTIAL, "chaos_res": ESSENTIAL})


def _item(mods: list[str], base: str = "Iron Ring", slot: str = "MainInventory",
          implicit: list[str] | None = None, links: int = 0, kennung: str = "",
          props: list[ItemProperty] | None = None, frame: int = 2,
          flags: list[list[str]] | None = None) -> Item:
    daten = dict(id=kennung or f"{base}-{slot}-{len(mods)}-{links}", typeLine=base,
                 baseType=base, frameType=frame, ilvl=80, inventoryId=slot,
                 explicitMods=mods, implicitMods=implicit or [],
                 properties=props or [],
                 sockets=[Socket(group=0, sColour="R") for _ in range(links)])
    if flags is not None:
        daten["explicitModsFlags"] = flags
    return Item(**daten)


def _ruestung(mods: list[str], slot: str = "MainInventory", links: int = 0,
              kennung: str = "") -> Item:
    return _item(mods, "Astral Plate", slot, links=links, kennung=kennung,
                 props=[ItemProperty(name="Armour", values=[["700", 0]])])


# --- Punkte ---------------------------------------------------------------------------

def test_a_roll_counts_by_its_share_of_the_best_reachable_value() -> None:
    """52 Life bei Level 90 (bestes erreichbares 79): 3 × 52/79. Kein
    Top/fast-Top-Raster mehr — 52 und 45 sind nicht gleich viel wert."""
    ergebnis = score(_item(["+52 to maximum Life"]), 90, WISSEN, LISTE)
    assert ergebnis.points == pytest.approx(3 * 52 / 79)
    assert score(_item(["+45 to maximum Life"]), 90, WISSEN, LISTE).points < ergebnis.points


def test_the_reference_follows_the_character_level() -> None:
    """Bei Level 40 ist 49 das Beste, was es gibt — 45 Life fast voll."""
    assert score(_item(["+45 to maximum Life"]), 40, WISSEN, LISTE).points \
        == pytest.approx(3 * 45 / 49)


def test_crafts_and_implicits_count_unlike_for_good_finds() -> None:
    """Ein angelegtes Teil hat fast immer einen Craft — ließe man ihn weg,
    verlöre es gegen jeden Drop."""
    teil = _item(["+30% to Fire Resistance"], implicit=["+20% to Chaos Resistance"],
                 flags=[["crafted"]])
    ergebnis = score(teil, 90, WISSEN, LISTE)
    assert ergebnis.points == pytest.approx(3 * 30 / 45 + 3 * 20 / 30)


def test_a_bench_only_mod_is_measured_against_the_bench() -> None:
    """"+15% to Fire and Chaos Resistances" hat keine natürliche Leiter —
    vorher zählte er gar nicht (Peter: Chaos Res "so hoch wie möglich")."""
    ergebnis = score(_item(["+15% to Fire and Chaos Resistances"]), 90, WISSEN, LISTE)
    assert ergebnis.points == pytest.approx(3 * 15 / 15)


def test_a_negative_value_is_a_minus() -> None:
    ergebnis = score(_item(["-23% to Fire Resistance"]), 90, WISSEN, LISTE)
    assert ergebnis.points == pytest.approx(3 * -23 / 45)


def test_rather_not_costs_a_point_and_brick_is_marked() -> None:
    liste = Wishes(weights={"life": ESSENTIAL}, custom={"#% reduced Mana Cost": AVOID,
                                                       "#% increased Mana Cost": BRICK})
    ergebnis = score(_item(["+79 to maximum Life", "5% reduced Mana Cost"]), 90, WISSEN, liste)
    assert ergebnis.points == pytest.approx(3 - 1)
    assert not ergebnis.brick
    assert score(_item(["5% increased Mana Cost"]), 90, WISSEN, liste).brick


def test_attributes_are_summed_all_attributes_on_each() -> None:
    teil = _item(["+30 to Dexterity", "+10 to all Attributes",
                  "+12 to Strength and Intelligence"])
    assert attributes(teil) == {"Strength": 22, "Dexterity": 40, "Intelligence": 22}


# --- Vergleich ----------------------------------------------------------------------

def _angelegt(*items: Item) -> list[Item]:
    return list(items)


def test_a_clearly_better_ring_is_an_upgrade() -> None:
    alt = _item(["+45 to maximum Life"], slot="Ring", kennung="r1")
    neu = _item(["+75 to maximum Life", "+40% to Fire Resistance"])
    vergleich = compare(neu, _angelegt(alt), 90, WISSEN, LISTE)
    assert vergleich.verdict == UPGRADE
    assert vergleich.equipped is alt
    assert ("Life", 30) in vergleich.changes
    assert ("Fire Resistance", 40) in vergleich.changes


def test_a_close_call_is_similar_and_a_weaker_one_worse() -> None:
    alt = _item(["+75 to maximum Life"], slot="Ring", kennung="r1")
    assert compare(_item(["+72 to maximum Life"]), [alt], 90, WISSEN, LISTE).verdict == SIMILAR
    assert compare(_item(["+40 to maximum Life"]), [alt], 90, WISSEN, LISTE).verdict == WORSE


def test_the_margin_is_a_share_of_what_the_kind_can_carry() -> None:
    """Der Maßstab ist derselbe wie bei den guten Funden: hier 9 (drei
    Essential). Ein Plus von 0,9 Punkten ist genau die Grenze."""
    alt = _item(["+45 to maximum Life"], slot="Ring", kennung="r1")
    knapp = _item([f"+{45 + 0.3 * 79 * 1.001:.2f} to maximum Life"])
    vergleich = compare(knapp, [alt], 90, WISSEN, LISTE)
    assert vergleich.scale == 9
    assert vergleich.delta == pytest.approx(0.1, abs=0.001)
    assert vergleich.verdict == UPGRADE


def test_a_ring_is_compared_with_the_weaker_of_both() -> None:
    stark = _item(["+79 to maximum Life", "+45% to Fire Resistance"], slot="Ring", kennung="r1")
    schwach = _item(["+20 to maximum Life"], slot="Ring2", kennung="r2")
    vergleich = compare(_item(["+60 to maximum Life"]), [stark, schwach], 90, WISSEN, LISTE)
    assert vergleich.equipped is schwach
    assert vergleich.verdict == UPGRADE


def test_links_do_not_count_either_way() -> None:
    """Peter: "für den Vergleich nicht aussagekräftig, da du ja im Game
    selbst sofort mitbekommst, wenn ein Six-Link dropt. Und die Links
    holst du dir per Crafting." Ein 6-Link mit schwachen Mods ist kein
    Upgrade, ein guter 4-Link gegen den angelegten 6-Link schon."""
    sechs = _ruestung(["+20 to maximum Life"], slot="BodyArmour", links=6, kennung="b")
    gut = _ruestung(["+79 to maximum Life", "+45% to Fire Resistance"], links=4)
    vergleich = compare(gut, [sechs], 90, WISSEN, LISTE)
    assert vergleich.verdict == UPGRADE
    assert "link" not in summary(vergleich)
    assert "link" not in details(vergleich, "WitchOfPeter", 90)
    vier = _ruestung(["+79 to maximum Life"], slot="BodyArmour", links=4, kennung="b")
    schwach = _ruestung(["+20 to maximum Life"], links=6)
    assert compare(schwach, [vier], 90, WISSEN, LISTE).verdict == WORSE


def test_a_unique_is_never_compared() -> None:
    """Peter: "da ändern sich die Stats nicht und in der Regel kaufst du das
    Item oder du weißt wonach du suchst"."""
    alt = _item(["+20 to maximum Life"], slot="Ring", kennung="r1")
    assert compare(_item(["+79 to maximum Life"], frame=3), [alt], 90, WISSEN, LISTE) is None


def test_an_equipped_unique_is_no_rival() -> None:
    """Gegen einen angelegten Unique-Ring zählt nur der Rare-Ring daneben;
    ist nur ein Unique angelegt, gibt es keinen Vergleich (an den
    Old-Fächern 4 von 6 Fehlern: Rares gegen angelegte Uniques)."""
    unique = _item(["-23% to Fire Resistance"], slot="Ring", kennung="u", frame=3)
    rare = _item(["+70 to maximum Life"], slot="Ring2", kennung="r2")
    vergleich = compare(_item(["+60 to maximum Life"]), [unique, rare], 90, WISSEN, LISTE)
    assert vergleich.equipped is rare
    assert compare(_item(["+60 to maximum Life"]), [unique], 90, WISSEN, LISTE) is None


def test_a_brick_mod_is_never_an_upgrade() -> None:
    liste = Wishes(weights={"life": ESSENTIAL}, custom={"#% increased Mana Cost": BRICK})
    alt = _item(["+20 to maximum Life"], slot="Ring", kennung="r1")
    neu = _item(["+79 to maximum Life", "5% increased Mana Cost"])
    assert compare(neu, [alt], 90, WISSEN, liste).verdict == BRICKED


def test_nothing_to_compare_without_an_equipped_item_of_the_kind() -> None:
    handschuhe = _item(["+20 to maximum Life"], base="Iron Gauntlets", slot="Gloves")
    assert compare(_item(["+79 to maximum Life"]), [handschuhe], 90, WISSEN, LISTE) is None


def test_an_equipped_item_is_not_compared_with_itself() -> None:
    ring = _item(["+20 to maximum Life"], slot="Ring", kennung="r1")
    assert compare(ring, [ring], 90, WISSEN, LISTE) is None


def test_inventory_items_are_no_rivals() -> None:
    """Nur angelegte Plätze zählen — ein Ring im Inventar ist kein Gegner."""
    im_inventar = _item(["+20 to maximum Life"], slot="MainInventory", kennung="x")
    assert compare(_item(["+79 to maximum Life"]), [im_inventar], 90, WISSEN, LISTE) is None


def test_another_weapon_class_is_compared_with_the_main_hand() -> None:
    zepter = _item(["+20 to maximum Life"], base="Void Sceptre", slot="Weapon", kennung="w",
                   props=[ItemProperty(name="Sceptre")])
    zauberstab = _item(["+79 to maximum Life"], base="Imbued Wand",
                       props=[ItemProperty(name="Wand")])
    vergleich = compare(zauberstab, [zepter], 90, WISSEN, LISTE)
    assert vergleich.equipped is zepter


def test_dexterity_is_shown_but_not_counted() -> None:
    """Peter: "Dexterity brauchst du auf irgendeinem Gegenstand" — ob das
    Minus weh tut, entscheidet der ganze Charakter."""
    alt = _item(["+60 to maximum Life", "+40 to Dexterity"], slot="Ring", kennung="r1")
    neu = _item(["+60 to maximum Life"])
    vergleich = compare(neu, [alt], 90, WISSEN, LISTE)
    assert vergleich.verdict == SIMILAR
    assert vergleich.attribute_changes == {"Dexterity": -40}
    assert "Dex −40" in summary(vergleich)


def test_summary_and_details_name_everything() -> None:
    alt = _item(["+45 to maximum Life"], slot="Ring", kennung="r1")
    neu = _item(["+75 to maximum Life", "+40% to Fire Resistance"])
    vergleich = compare(neu, [alt], 90, WISSEN, LISTE)
    zeile = summary(vergleich)
    assert zeile.startswith("★ Upgrade +")
    assert "vs equipped Iron Ring" in zeile
    assert "Life +30" in zeile and "Fire Resistance +40" in zeile
    tipp = details(vergleich, "WitchOfPeter", 90)
    assert "For WitchOfPeter (level 90)" in tipp
    assert "75 Life: 95% × 3 = 2.8" in tipp
    assert "Equipped Iron Ring: 1.7 points" in tipp
    assert "of the 9 this kind of item can carry" in tipp


def test_a_worse_item_reads_with_a_real_minus_sign() -> None:
    alt = _item(["+75 to maximum Life"], slot="Ring", kennung="r1")
    zeile = summary(compare(_item(["+40 to maximum Life"]), [alt], 90, WISSEN, LISTE))
    assert zeile.startswith("▼ Worse −")
    assert "Life −35" in zeile


# --- Anzeige -----------------------------------------------------------------------

def test_the_detail_panel_shows_the_line_and_clears_it_for_the_next_item(qapp) -> None:
    panel = ItemDetail()
    panel.show_item(_item(["+75 to maximum Life"]), None)
    panel.set_comparison("★ Upgrade +33% vs equipped Iron Ring", "tooltip text")
    assert panel.comparison_text() == "★ Upgrade +33% vs equipped Iron Ring"
    assert panel._compare.toolTip() == "tooltip text"
    panel.show_item(_item(["+40 to maximum Life"]), None)
    assert panel.comparison_text() == ""
    assert panel._compare.toolTip() == ""


def test_a_long_comparison_is_elided_not_wrapped_and_keeps_the_panel_height(qapp) -> None:
    """Ein Umbruch schöbe das Panel über seine feste Höhe (§_blocks_to_html)."""
    panel = ItemDetail()
    panel.resize(500, panel.height())
    panel.show()
    hoehe = panel.height()
    lang = "★ Upgrade +33% vs equipped Iron Ring · " + ", ".join(
        f"Value {i} +{i}" for i in range(40))
    panel.show_item(_item(["+75 to maximum Life"]), None)
    panel.set_comparison(lang, "")
    qapp.processEvents()
    gezeigt = panel._compare.text()
    assert gezeigt.endswith("…")
    assert len(gezeigt) < len(lang)
    assert panel.height() == hoehe
    assert panel.width() == 500
    # Und wieder schmaler: Die Zeile darf ihre Breite nicht als
    # Mindestbreite festhalten (sonst ließe sich der Splitter nicht ziehen).
    panel.resize(350, panel.height())
    qapp.processEvents()
    assert panel.width() == 350
    assert len(panel._compare.text()) < len(gezeigt)


# --- Hauptfenster -------------------------------------------------------------------

from poe_view.ui.main_window import MainWindow  # noqa: E402


def _fenster(monkeypatch, liga_der_truhe: str = "Standard", pinned: str | None = "WitchOfPeter",
             current: str | None = None):
    win = MainWindow()
    monkeypatch.setattr(win.worker, "submit", lambda job: None)
    win._mod_knowledge = WISSEN
    win._account_name = "TestAccount#1234"
    win._current_league = liga_der_truhe
    win._all_characters = [Character.model_validate(
        {"name": "WitchOfPeter", "class": "Witch", "level": 90, "league": "Standard"})]
    win._pinned_character = pinned
    win._current_character_name = current
    win._character_items["WitchOfPeter"] = [
        _item(["+45 to maximum Life"], slot="Ring", kennung="r1")]
    win._find_wishes = {"WitchOfPeter": LISTE}
    win._find_wishes_account = "TestAccount#1234"
    return win


def _zu(win) -> None:
    win.worker.stop()
    win.worker.wait(5000)


def test_a_stash_item_is_compared_with_the_pinned_character(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch)
    try:
        zeile, tipp = win._comparison_texts(_item(["+75 to maximum Life"]))
        assert zeile.startswith("★ Upgrade")
        assert "For WitchOfPeter (level 90)" in tipp
    finally:
        _zu(win)


def test_no_comparison_across_leagues_or_without_a_character(qapp, monkeypatch) -> None:
    """Ein Teil aus einer Covens-Truhe kommt nicht zum Standard-Charakter."""
    win = _fenster(monkeypatch, liga_der_truhe="Covens")
    try:
        assert win._comparison_texts(_item(["+75 to maximum Life"])) == ("", "")
        win._current_league = "Standard"
        win._pinned_character = None
        assert win._comparison_texts(_item(["+75 to maximum Life"])) == ("", "")
    finally:
        _zu(win)


def test_uniques_and_unidentified_items_are_not_compared(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch)
    try:
        assert win._comparison_texts(_item(["+75 to maximum Life"], frame=3)) == ("", "")
        verdeckt = _item(["+75 to maximum Life"]).model_copy(update={"identified": False})
        assert win._comparison_texts(verdeckt) == ("", "")
    finally:
        _zu(win)


def test_a_changed_wish_list_recalculates_the_shown_comparison(qapp, monkeypatch) -> None:
    """Rechtsklick → Fire Resistance auf "Not relevant": Die Zeile des
    gezeigten Teils rechnet sofort neu."""
    win = _fenster(monkeypatch)
    monkeypatch.setattr(win, "_save_find_wishes", lambda: True)
    try:
        neu = _item(["+45 to maximum Life", "+40% to Fire Resistance"])
        win.detail.show_item(neu, None)
        win.detail.set_comparison(*win._comparison_texts(neu))
        assert win.detail.comparison_text().startswith("★ Upgrade")
        win._apply_mod_wish("WitchOfPeter", "group", "fire_res", 0)
        assert win.detail.comparison_text().startswith("≈ Similar")
    finally:
        _zu(win)


def test_selecting_a_row_fills_the_comparison(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch)
    try:
        neu = _item(["+75 to maximum Life"], kennung="neu")
        win.table_model.set_items([neu], ["Tab"], [None], [None])
        win.table.selectRow(0)
        assert win.detail.comparison_text().startswith("★ Upgrade")
    finally:
        _zu(win)


def test_a_custom_entry_reads_like_its_mod() -> None:
    """Eigene Einträge heißen wie ihr Mod — die Zahl steht anstelle des
    "#", nicht davor ("8 #% increased …")."""
    regen = "#% increased Life Regeneration rate"
    liste = Wishes(weights={"life": ESSENTIAL}, custom={regen: NICE})
    wissen = Knowledge({**LEITERN, (regen, "Ring"): [TierStep(1, 10, 20)]})
    alt = _item(["+60 to maximum Life", "8% increased Life Regeneration rate"],
                slot="Ring", kennung="r1")
    neu = _item(["+60 to maximum Life", "17% increased Life Regeneration rate"])
    vergleich = compare(neu, [alt], 90, wissen, liste)
    assert "+9% increased Life Regeneration rate" in summary(vergleich)
    tipp = details(vergleich, "WitchOfPeter", 90)
    assert "  17% increased Life Regeneration rate: 85% × 2 = 1.7" in tipp
    assert "#" not in tipp
