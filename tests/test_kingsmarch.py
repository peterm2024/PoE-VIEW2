"""Kingsmarch (ARCHITEKTUR §4.82): Dust-Werte der Uniques. Peter,
2026-12-26: "fang mit dem Dust-Wert an"."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QWidget

from poe_view import extras
from poe_view.api.models import Item
from poe_view.extras import ItemPlace, kingsmarch
from poe_view.extras.kingsmarch import window as w
from poe_view.extras.kingsmarch.dust import corrupted_implicits, dust_for, explain, identity
from poe_view.extras.kingsmarch.dust_table import BASE_IMPLICITS, UNIQUES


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


# --- Fenster ---------------------------------------------------------------- #

class _Preise:
    divine_rate = 200.0

    def __init__(self, preise: dict[str, float]) -> None:
        self._preise = preise

    def price_for(self, item: Item) -> float | None:
        return self._preise.get(item.name)


def _orte() -> list[ItemPlace]:
    return [ItemPlace(_u("Headhunter", "Leather Belt", w=2, h=1), "Belts", 3, "PremiumStash"),
            ItemPlace(_u("The Scourge", "Terror Claw", 81, w=2, h=2), "Dump", 4, "QuadStash"),
            ItemPlace(_u("The Scourge", "Terror Claw", 70, w=2, h=2), "Dump", 4, "QuadStash"),
            ItemPlace(_u("Tulborn", "Spiraled Wand", w=1, h=3), "PeterM: MainInventory", None, None)
            ._replace(item=_u("Tulborn", "Spiraled Wand", w=1, h=3, inventoryId="MainInventory")),
            ItemPlace(_u("Kaom's Heart", "Glorious Plate", inventoryId="BodyArmour"),
                      "PeterM: BodyArmour", None, None),
            ItemPlace(_u("Vortex Bane", frameType=2), "Dump", 4, "")]


@pytest.fixture
def fenster(qapp):
    orte = _orte()
    f = w.DustWindow(lambda liga: orte,
                     lambda liga: _Preise({"Headhunter": 20000.0, "The Scourge": 3.0}),
                     lambda: "Covens", is_legacy=lambda item: item.ilvl == 70)
    f.orte = orte
    yield f
    f.close()


def _spalte(f, col: int) -> list[str]:
    return [f.proxy.index(z, col).data() for z in range(f.proxy.rowCount())]


def test_the_cheapest_dust_comes_first_and_worn_gear_is_left_out(fenster) -> None:
    assert _spalte(fenster, w.NAME_COL) == ["The Scourge", "The Scourge (legacy)", "Headhunter",
                                           "Tulborn"]
    assert _spalte(fenster, w.COPIES_COL) == ["2", "2", "1", "1"]
    assert _spalte(fenster, w.VALUE_COL)[2] == "100div"
    assert _spalte(fenster, w.VALUE_COL)[-1] == "" == _spalte(fenster, w.PER_CHAOS_COL)[-1]
    assert _spalte(fenster, w.PLACE_COL)[0] == 'Stash tab #4 "Dump"'
    assert _spalte(fenster, w.PLACE_COL)[-1] == "Character inventory"
    assert _spalte(fenster, w.PER_SLOT_COL)[2] == "1,113,950"
    assert "Covens" in fenster.windowTitle()


def test_without_prices_the_most_dust_comes_first(qapp) -> None:
    f = w.DustWindow(lambda liga: _orte(), lambda liga: None, lambda: "SSF")
    assert _spalte(f, w.NAME_COL)[0] == "Headhunter"
    f.close()


def test_filters_compare_the_number_not_its_display(fenster) -> None:
    fenster.header.set_filter_text(w.DUST_COL, ">=100,000")
    assert "Headhunter" in _spalte(fenster, w.NAME_COL)
    assert "The Scourge (legacy)" not in _spalte(fenster, w.NAME_COL)
    assert "filtered" in fenster.summary.text()
    fenster.header.set_filter_text(w.DUST_COL, "")
    fenster.header.set_filter_text(w.VALUE_COL, "<=5")
    assert set(_spalte(fenster, w.NAME_COL)) == {"The Scourge", "The Scourge (legacy)"}


def test_the_selection_adds_up_dust_slots_and_worth(fenster) -> None:
    for zeile in (0, 1, 3):
        fenster.view.selectionModel().select(
            fenster.proxy.index(zeile, 0),
            QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
    dust = sum(z.dust.total for z in fenster.selected_rows())
    assert fenster.selection.text() == (
        f"Selected: 3 uniques, {dust:,} dust, 11 of 120 slots, 1 legacy!, worth 6.0c "
        "(1 without a price)")


def test_one_row_is_one_unique(fenster) -> None:
    fenster.header.set_filter_text(w.NAME_COL, "Headhunter")
    fenster.view.selectRow(0)
    assert fenster.summary.text().startswith("1 unique, 2,227,900 dust")
    assert fenster.selection.text().startswith("Selected: 1 unique, ")


def test_refresh_shows_what_was_loaded_since(fenster) -> None:
    fenster.orte[:] = []
    fenster.refresh()
    assert fenster.model.rowCount() == 0 and "load its stash tabs" in fenster.summary.text()


def test_the_window_follows_the_league_and_late_prices(qapp) -> None:
    stand = {"liga": "Covens", "preise": None, "orte": _orte()}
    gelesen = []
    f = w.DustWindow(lambda liga: gelesen.append(liga) or stand["orte"],
                     lambda liga: stand["preise"], lambda: stand["liga"])
    assert _spalte(f, w.NAME_COL)[0] == "Headhunter"
    f.follow()
    assert len(gelesen) == 1                        # nichts Neues, nichts gelesen
    stand["preise"] = _Preise({"Headhunter": 20000.0, "The Scourge": 3.0})
    f.follow()
    assert "100div" in _spalte(f, w.VALUE_COL)
    assert _spalte(f, w.NAME_COL)[0] == "The Scourge"       # jetzt nach Dust je Chaos
    stand.update(liga="Standard", orte=[])
    f.follow()
    assert f.windowTitle().endswith("Standard") and f.model.rowCount() == 0
    f.follow()
    assert gelesen == ["Covens", "Covens", "Standard"]
    f.show()
    f.close()
    assert not f._timer.isActive()


def test_another_league_can_be_chosen_and_stays(qapp) -> None:
    """Peter, 2026-12-27: "Bei den anderen Extra-Fenstern haben wir jeweils
    einen Auswahl-Dropdown für die Liga mit der aktuellen voreingestellt"."""
    spielt = ["Covens"]
    gelesen = []
    f = w.DustWindow(lambda liga: gelesen.append(liga) or _orte(), lambda liga: None,
                     lambda: spielt[0], lambda: ["Covens", "Standard", "Allflame"])
    box = f.league_combo
    assert [box.itemText(i) for i in range(box.count())] == ["Covens", "Standard", "Allflame"]
    assert not box.isHidden() and f.shown_league() == "Covens"
    box.setCurrentIndex(1)
    assert gelesen[-1] == "Standard" and f.windowTitle().endswith("Standard")
    f.view.sortByColumn(w.NAME_COL, Qt.SortOrder.AscendingOrder)
    spielt[0] = "Allflame"
    f.follow()                                      # gewählt bleibt gewählt, samt Sortierung
    assert f.shown_league() == "Standard" and box.itemText(0) == "Allflame"
    assert f.header.sortIndicatorSection() == w.NAME_COL
    box.setCurrentIndex(0)
    spielt[0] = "Covens"
    f.follow()                                      # der oberste Eintrag geht mit
    assert f.shown_league() == "Covens" == gelesen[-1]
    f.close()


def test_a_single_league_needs_no_choice(fenster) -> None:
    assert fenster.league_combo.isHidden() and fenster.league_label.isHidden()


def test_the_tooltip_explains_the_number(fenster) -> None:
    text = fenster.proxy.index(0, w.DUST_COL).data(Qt.ItemDataRole.ToolTipRole)
    assert "item level 81: 17 of 20" in text and "Dump" in text


def test_the_module_opens_once_and_closes(qapp) -> None:
    eltern = QWidget()
    kontext = extras.ExtraContext(parent=eltern, client_log_path=lambda: None,
                                  league_items=lambda liga: _orte(),
                                  current_league=lambda: "Covens")
    try:
        kingsmarch.open_window(kontext)
        erstes = kingsmarch.current_window()
        kingsmarch.open_window(kontext)
        assert kingsmarch.current_window() is erstes and erstes.model.rowCount() == 4
    finally:
        kingsmarch.close_window()
    assert kingsmarch.current_window() is None
