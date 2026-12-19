"""Tests für die Tab-Herkunfts- und Mods-Spalte der ItemTableModel."""

import pytest
from PySide6.QtCore import Qt

from poe_view.api.models import Item
from poe_view.ui.item_table import _NAME_COL as NAME_COL, BASE_COL, MODS_COL, ItemFilterProxy, ItemTableModel


def make_item(name: str, mods: list[str] | None = None) -> Item:
    return Item.model_validate({"typeLine": name, "explicitMods": mods or []})


def test_base_column_shows_the_items_base_type(qapp) -> None:
    """Anders als Name (kann ein Unique-/Rare-Name sein) zeigt Base immer
    die reine Basis — Peters Wunsch: "Sun Plate" statt nur eines
    Fantasienamens."""
    model = ItemTableModel()
    item = Item.model_validate({"name": "Timeless Slayer", "typeLine": "Vaal Regalia",
                                "baseType": "Vaal Regalia", "frameType": 2})
    model.set_items([item])
    idx = model.index(0, BASE_COL)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == "Vaal Regalia"


def test_base_column_shows_dash_when_unknown(qapp) -> None:
    model = ItemTableModel()
    model.set_items([Item.model_validate({"typeLine": "Chaos Orb", "baseType": ""})])
    idx = model.index(0, BASE_COL)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == "–"


def test_tab_column_shows_given_source(qapp) -> None:
    model = ItemTableModel()
    model.set_items([make_item("Chaos Orb"), make_item("Divine Orb")],
                    ["Currency 1", "Currency 2"])
    assert model.source_at(0) == "Currency 1"
    assert model.source_at(1) == "Currency 2"
    idx = model.index(0, 1)  # Tab-Spalte
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == "Currency 1"


def test_missing_source_falls_back_to_dash(qapp) -> None:
    model = ItemTableModel()
    model.set_items([make_item("Chaos Orb")])  # sources=None
    idx = model.index(0, 1)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == "–"


def test_name_column_unaffected_by_tab_column_insertion(qapp) -> None:
    model = ItemTableModel()
    model.set_items([make_item("Chaos Orb")], ["Currency 1"])
    idx = model.index(0, 3)  # Name-Spalte (nach Icon, Tab, Position)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == "Chaos Orb"


def test_name_column_shows_the_tier_of_an_unidentified_drop(qapp) -> None:
    """Gestufte Drops (Covens of Umbra) tragen die Stufe in der Liste am
    Namen — vorher nur im Detailfeld (Peter, 2026-12-13). Ohne Stufe oder
    mit kaputtem Wert bleibt der Name unverändert; der Spaltenfilter
    findet die Stufe über den angezeigten Text."""
    model = ItemTableModel()
    model.set_items([
        Item.model_validate({"typeLine": "Karui Sceptre", "frameType": 1,
                             "identified": False, "unidentifiedTier": 2}),
        Item.model_validate({"typeLine": "Karui Sceptre", "frameType": 1,
                             "identified": False}),
        Item.model_validate({"typeLine": "Ruby Ring", "frameType": 2,
                             "unidentifiedTier": True}),
    ])
    assert model.display_text(0, NAME_COL) == "Karui Sceptre (T2)"
    assert model.display_text(1, NAME_COL) == "Karui Sceptre"
    assert model.display_text(2, NAME_COL) == "Ruby Ring"
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)
    proxy.set_column_filter(NAME_COL, "T2")
    assert proxy.rowCount() == 1


def test_mods_column_joins_explicit_mods(qapp) -> None:
    """gerade bei Maps sind die Modifikatoren interessant. Maps tragen nur
    explizite Mods — hier bleibt die Zelle also unverändert eine Kette mit
    " · ", ohne Blocktrenner."""
    model = ItemTableModel()
    map_item = make_item("Beach Map", mods=["Monsters deal 90% extra Damage as Fire",
                                            "Players are Cursed with Vulnerability"])
    model.set_items([map_item, make_item("Chaos Orb")], ["Maps", "Currency"])

    idx = model.index(0, MODS_COL)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == \
        "Monsters deal 90% extra Damage as Fire · Players are Cursed with Vulnerability"
    # Tooltip zeigt die Mods zeilenweise komplett (Spalte kann abschneiden)
    assert model.data(idx, Qt.ItemDataRole.ToolTipRole) == \
        "Monsters deal 90% extra Damage as Fire\nPlayers are Cursed with Vulnerability"
    assert model.data(model.index(1, MODS_COL), Qt.ItemDataRole.DisplayRole) == ""


def test_mods_column_shows_implicit_before_explicit(qapp) -> None:
    """Die Spalte zeigte lange NUR ``explicitMods``. In Peters Bestand
    tragen 14.004 von 59.499 Items einen impliziten Mod — bei einem Ring
    ist das oft die Zeile, wegen der man ihn überhaupt trägt. Der
    Blocktrenner muss sichtbar sein, sonst liest sich der Implicit wie ein
    weiterer Affix."""
    model = ItemTableModel()
    ring = Item.model_validate({
        "typeLine": "Two-Stone Ring",
        "implicitMods": ["+15% to Fire and Lightning Resistances"],
        "explicitMods": ["Adds 1 to 5 Lightning Damage to Attacks", "+42 to maximum Life"],
    })
    model.set_items([ring], ["Rings"])

    idx = model.index(0, MODS_COL)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == (
        "+15% to Fire and Lightning Resistances"
        " | Adds 1 to 5 Lightning Damage to Attacks · +42 to maximum Life")
    # Tooltip: dieselben Blöcke, zeilenweise und durch eine Leerzeile getrennt
    assert model.data(idx, Qt.ItemDataRole.ToolTipRole) == (
        "+15% to Fire and Lightning Resistances\n"
        "\nAdds 1 to 5 Lightning Damage to Attacks\n+42 to maximum Life")


def test_mods_column_shows_enchant_first_and_utility_with_the_explicits(qapp) -> None:
    """Eine Flasche hat gar keine ``explicitMods``-only-Zelle verdient:
    Ihre Wirkung steht komplett in ``utilityMods``, ihre Mods-Spalte blieb
    deshalb LEER (2.131 Items in Peters Bestand). Die Verzauberung gehört
    im Spiel über die impliziten Mods, die übrigen Zusatzlisten zu den
    expliziten — dieselbe Aufteilung wie im Detail-Panel."""
    model = ItemTableModel()
    flask = Item.model_validate({
        "typeLine": "Amethyst Flask",
        "implicitMods": ["Used when Charges reach full"],
        "utilityMods": ["+35% to Chaos Resistance"],
        "enchantMods": ["Instilled"],
        "explicitMods": ["59% increased Armour during Effect"],
    })
    model.set_items([flask], ["Flasks"])

    assert model.data(model.index(0, MODS_COL), Qt.ItemDataRole.DisplayRole) == (
        "Instilled | Used when Charges reach full"
        " | 59% increased Armour during Effect · +35% to Chaos Resistance")


def test_mods_column_stays_empty_without_any_mod(qapp) -> None:
    """Kein Mod, leere Zelle, und der Tooltip zeigt den Fundort wie im Rest
    der Zeile statt eines leeren Kastens."""
    model = ItemTableModel()
    model.set_items([make_item("Chaos Orb")], ["Currency"])
    idx = model.index(0, MODS_COL)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == ""
    assert "Currency" in model.data(idx, Qt.ItemDataRole.ToolTipRole)


def test_filter_matches_utility_mods(qapp) -> None:
    """Was die Spalte zeigt, muss die Suche auch finden: Der Suchindex
    kannte bis hierher nur explizite und implizite Mods, die Zusatzlisten
    nicht."""
    model = ItemTableModel()
    flask = Item.model_validate({
        "typeLine": "Amethyst Flask",
        "utilityMods": ["+35% to Chaos Resistance"],
    })
    model.set_items([flask, make_item("Quicksilver Flask")], ["Flasks", "Flasks"])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    proxy.setFilterFixedString("chaos resistance")

    assert proxy.rowCount() == 1
    assert proxy.data(proxy.index(0, 3), Qt.ItemDataRole.DisplayRole) == "Amethyst Flask"


def test_filter_matches_explicit_mods(qapp) -> None:
    model = ItemTableModel()
    model.set_items([make_item("Beach Map", mods=["Area is Beyond-touched"]),
                     make_item("Dunes Map")], ["Maps", "Maps"])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    proxy.setFilterFixedString("beyond")

    assert proxy.rowCount() == 1
    assert proxy.data(proxy.index(0, 3), Qt.ItemDataRole.DisplayRole) == "Beach Map"


def test_filter_matches_implicit_mods(qapp) -> None:
    """Implicits fehlten bisher im Suchindex — nur explicitMods wurden
    durchsucht, obwohl implicitMods im Datenmodell längst vorhanden ist."""
    model = ItemTableModel()
    ring_with_implicit = Item.model_validate({
        "typeLine": "Sapphire Ring",
        "implicitMods": ["+30% to Cold Resistance"],
    })
    model.set_items([ring_with_implicit, make_item("Topaz Ring")], ["Belt", "Belt"])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    proxy.setFilterFixedString("cold resistance")

    assert proxy.rowCount() == 1
    assert proxy.data(proxy.index(0, 3), Qt.ItemDataRole.DisplayRole) == "Sapphire Ring"


def test_filter_matches_property_text(qapp) -> None:
    """Suche nach "Quantity" fand nur die Chisel (Mod-Text),
    nicht die Maps selbst — deren Quantity/Rarity/Drop Chance stecken als
    PROPERTY (nicht als explicitMods), z. B. {"name": "Item Quantity",
    "values": [["+23%", 1]]}. Reale Struktur, Cache-Analyse 2026-07-10."""
    model = ItemTableModel()
    map_with_quantity = Item.model_validate({
        "typeLine": "Oppressive Map", "properties": [
            {"name": "Item Quantity", "values": [["+23%", 1]]},
        ]})
    model.set_items([map_with_quantity, make_item("Dunes Map")], ["Maps", "Maps"])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    proxy.setFilterFixedString("quantity")

    assert proxy.rowCount() == 1
    assert proxy.data(proxy.index(0, 3), Qt.ItemDataRole.DisplayRole) == "Oppressive Map"


def test_wildcard_asterisk_shows_everything(qapp) -> None:
    """"*" im Suchfeld zeigt bewusst alles — für den Komplett-Export einer
    ganzen Truhe. Ohne Sonderbehandlung würde "*" als
    escapter Regex-Text ("\\*") ankommen und NICHTS treffen."""
    model = ItemTableModel()
    model.set_items([make_item("Chaos Orb"), make_item("Beach Map")], ["A", "B"])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    proxy.setFilterFixedString("*")

    assert proxy.rowCount() == 2


def test_empty_filter_still_shows_everything(qapp) -> None:
    """Regression: das Umstellen auf ein eigenes _search_text-Feld darf das
    bisherige Verhalten bei leerem Suchfeld nicht verändern."""
    model = ItemTableModel()
    model.set_items([make_item("Chaos Orb")], ["A"])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    proxy.setFilterFixedString("")

    assert proxy.rowCount() == 1


# --- Anforderungs-Spalten (Req.Lvl/Str/Dex/Int) + numerische Sortierung ---- #

def make_weapon(name: str, level: str, dex: str) -> Item:
    return Item.model_validate({"typeLine": name, "requirements": [
        {"name": "Level", "values": [[level, 0]]},
        {"name": "Dex", "values": [[dex, 0]]},
    ]})


def test_requirement_columns_show_values(qapp) -> None:
    from poe_view.ui.item_table import COLUMNS, ItemTableModel
    model = ItemTableModel()
    model.set_items([make_weapon("Gutting Knife", "56", "113"), make_item("Chaos Orb")])
    req_col = COLUMNS.index("Req.Lvl")
    dex_col = COLUMNS.index("Dex")
    assert model.data(model.index(0, req_col), Qt.ItemDataRole.DisplayRole) == "56"
    assert model.data(model.index(0, dex_col), Qt.ItemDataRole.DisplayRole) == "113"
    assert model.data(model.index(1, req_col), Qt.ItemDataRole.DisplayRole) == "–"


def test_numeric_sort_role_orders_numbers_not_strings(qapp) -> None:
    """Regression: "113" sortierte als String vor "56" — der Proxy sortiert
    jetzt über NUMERIC_SORT_ROLE (echte Zahlen, "–" ganz nach unten)."""
    from poe_view.ui.item_table import COLUMNS, NUMERIC_SORT_ROLE, ItemTableModel
    model = ItemTableModel()
    model.set_items([make_weapon("A", "113", "1"), make_weapon("B", "56", "1"),
                     make_item("Chaos Orb")])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)
    req_col = COLUMNS.index("Req.Lvl")

    assert model.data(model.index(0, req_col), NUMERIC_SORT_ROLE) == 113.0
    assert model.data(model.index(2, req_col), NUMERIC_SORT_ROLE) == float("-inf")

    proxy.sort(req_col, Qt.SortOrder.AscendingOrder)
    shown = [proxy.data(proxy.index(r, req_col), Qt.ItemDataRole.DisplayRole)
             for r in range(proxy.rowCount())]
    assert shown == ["–", "56", "113"]


# --- Spalten-Filter-Ausdrücke (Excel-artig) --------------- #

def test_expression_matches_variants() -> None:
    from poe_view.ui.column_filter import expression_matches as _expression_matches
    assert _expression_matches(">=20", "+20%")          # "20% Quality"
    assert not _expression_matches(">20", "+20%")
    assert _expression_matches("<45", "44")             # "iLvl <45"
    assert not _expression_matches("<45", "–")          # ohne Zahl fällt raus
    assert _expression_matches("=beach map", "Beach Map")
    assert _expression_matches("!=20", "13")
    assert _expression_matches("beyond", "Area is Beyond-touched")  # Teilstring


def test_column_filter_reduces_rows_and_marks_header(qapp) -> None:
    from poe_view.ui.item_table import COLUMNS, ItemTableModel
    model = ItemTableModel()
    model.set_items([make_weapon("A", "56", "1"), make_weapon("B", "70", "1")])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)
    req_col = COLUMNS.index("Req.Lvl")

    proxy.set_column_filter(req_col, "<60")
    assert proxy.rowCount() == 1
    assert proxy.data(proxy.index(0, 3), Qt.ItemDataRole.DisplayRole) == "A"
    assert proxy.headerData(req_col, Qt.Orientation.Horizontal,
                            Qt.ItemDataRole.DisplayRole) == "Req.Lvl 🔍"

    proxy.clear_column_filters()
    assert proxy.rowCount() == 2
    assert proxy.headerData(req_col, Qt.Orientation.Horizontal,
                            Qt.ItemDataRole.DisplayRole) == "Req.Lvl"


def test_column_filter_and_global_filter_combine(qapp) -> None:
    from poe_view.ui.item_table import COLUMNS, ItemTableModel
    model = ItemTableModel()
    model.set_items([make_weapon("Gutting Knife", "56", "1"),
                     make_weapon("Skinning Knife", "5", "1")])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)
    proxy.setFilterFixedString("knife")
    proxy.set_column_filter(COLUMNS.index("Req.Lvl"), ">=50")
    assert proxy.rowCount() == 1


# --- Lazy-Icon-Loading (Aggregate fluten die Worker-Queue nicht) ----------- #

def test_lazy_icons_requested_on_paint_not_on_set(qapp) -> None:
    from poe_view.ui.item_table import ICON_COL, ItemTableModel
    requested: list[str] = []
    model = ItemTableModel(icon_requester=requested.append)
    item = Item.model_validate({"typeLine": "Chaos Orb", "icon": "https://cdn/x.png"})

    model.set_items([item], request_icons=False)
    assert requested == []  # kein eifriges Anfordern im Aggregat

    model.data(model.index(0, ICON_COL), Qt.ItemDataRole.DecorationRole)
    assert requested == ["https://cdn/x.png"]  # lazy beim ersten Painten

    model.data(model.index(0, ICON_COL), Qt.ItemDataRole.DecorationRole)
    assert requested == ["https://cdn/x.png"]  # und nur genau einmal


# --- Typ-Filter-Checkboxen ------------------------------- #

def test_type_filter_hides_unchecked_frame_types(qapp) -> None:
    model = ItemTableModel()
    model.set_items([
        Item.model_validate({"typeLine": "Chaos Orb", "frameType": 0}),
        Item.model_validate({"typeLine": "Vaal Regalia", "frameType": 3}),
    ])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    proxy.set_type_visible(3, False)  # Unique abwählen

    assert proxy.rowCount() == 1
    assert proxy.data(proxy.index(0, 3), Qt.ItemDataRole.DisplayRole) == "Chaos Orb"

    proxy.set_type_visible(3, True)
    assert proxy.rowCount() == 2


def test_type_filter_covers_gem_currency_divination_card(qapp) -> None:
    """Currency, Gems und Div Cards haben jetzt eigene
    Checkboxen (frameType 5/4/6) statt immer sichtbar zu bleiben."""
    model = ItemTableModel()
    model.set_items([
        Item.model_validate({"typeLine": "Chaos Orb", "frameType": 5}),
        Item.model_validate({"typeLine": "Awakened Gem", "frameType": 4}),
        Item.model_validate({"typeLine": "The Fiend", "frameType": 6}),
    ])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    proxy.set_type_visible(5, False)  # Currency abwählen
    assert proxy.rowCount() == 2

    proxy.set_type_visible(4, False)  # Gem abwählen
    assert proxy.rowCount() == 1
    assert proxy.data(proxy.index(0, 3), Qt.ItemDataRole.DisplayRole) == "The Fiend"


def test_type_filter_other_bucket_covers_quest_prophecy_relic(qapp) -> None:
    """frameTypes ohne eigene Checkbox (Quest=7, Prophecy=8, Relic=9,
    unbekannt=99) laufen gemeinsam unter der "Sonstige"-Checkbox (OTHER_TYPE)."""
    from poe_view.ui.theme import OTHER_TYPE
    model = ItemTableModel()
    model.set_items([
        Item.model_validate({"typeLine": "Quest Item", "frameType": 7}),
        Item.model_validate({"typeLine": "Prophecy", "frameType": 8}),
        Item.model_validate({"typeLine": "Relic", "frameType": 9}),
        Item.model_validate({"typeLine": "Unbekannt", "frameType": 99}),
        Item.model_validate({"typeLine": "Chaos Orb", "frameType": 5}),
    ])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    proxy.set_type_visible(OTHER_TYPE, False)

    assert proxy.rowCount() == 1
    assert proxy.data(proxy.index(0, 3), Qt.ItemDataRole.DisplayRole) == "Chaos Orb"


@pytest.mark.parametrize(("base", "type_line", "map_"), [
    ("Map (Tier 16)", "Map (Tier 16)", True),
    ("Map (Tier 5)", "Ceremonial Map (Tier 5) of Venom", True),
    ("Blighted Map (Tier 12)", "Blighted Map (Tier 12)", True),
    ("Shaper Guardian Map", "Shaper Guardian Map", True),
    ("Nightmare Map", "Nightmare Map", True),
    ("Valdo Map", "Valdo Map", True),
    ("Expedition Logbook", "Expedition Logbook", False),
    ("Fragment of the Hydra", "Fragment of the Hydra", False),
    ("Sun Plate", "Sun Plate", False),
])
def test_is_map_recognises_every_kind_of_map(base, type_line, map_) -> None:
    from poe_view.api.models import is_map
    assert is_map(Item.model_validate({"baseType": base, "typeLine": type_line})) is map_


def test_maps_run_under_their_own_type_and_not_under_their_rarity(qapp) -> None:
    from poe_view.ui.theme import MAP_TYPE, OTHER_TYPE
    model = ItemTableModel()
    model.set_items([
        Item.model_validate({"typeLine": "Map (Tier 16)", "baseType": "Map (Tier 16)",
                             "frameType": 2}),
        Item.model_validate({"typeLine": "Valdo Map", "baseType": "Valdo Map", "frameType": 10}),
        Item.model_validate({"typeLine": "Sun Plate", "baseType": "Sun Plate", "frameType": 2}),
    ])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)

    def sichtbar() -> list[str]:
        return [proxy.data(proxy.index(r, 3)) for r in range(proxy.rowCount())]

    proxy.set_type_visible(MAP_TYPE, False)
    assert sichtbar() == ["Sun Plate"]
    proxy.set_type_visible(MAP_TYPE, True)
    proxy.set_type_visible(2, False)
    proxy.set_type_visible(OTHER_TYPE, False)
    assert sichtbar() == ["Map (Tier 16)", "Valdo Map"]


def test_type_filter_combines_with_text_search(qapp) -> None:
    model = ItemTableModel()
    model.set_items([
        Item.model_validate({"typeLine": "Sun Plate", "frameType": 0}),
        Item.model_validate({"typeLine": "Sun Plate", "frameType": 2}),
    ])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)
    proxy.setFilterFixedString("sun")
    proxy.set_type_visible(0, False)

    assert proxy.rowCount() == 1


# --- Stabile Sortierung bei Filter-Toggle ---------------- #

def test_reactivating_filter_restores_original_order_on_ties(qapp) -> None:
    """Regression: "Nach dem Deaktivieren und Reaktivieren der Suchfilter
    sollte wieder die ursprüngliche Sortierreihenfolge auftauchen" — bei
    gleichem Sortierwert (hier: alle ohne iLvl, also "-inf") landeten
    reaktivierte Items sonst am Ende statt an ihrer alten Position."""
    from PySide6.QtWidgets import QTableView
    from poe_view.ui.item_table import COLUMNS, ItemTableModel
    model = ItemTableModel()
    items = [
        Item.model_validate({"typeLine": "Echo", "frameType": 0}),
        Item.model_validate({"typeLine": "Foxtrot", "frameType": 3}),
        Item.model_validate({"typeLine": "Golf", "frameType": 0}),
        Item.model_validate({"typeLine": "Hotel", "frameType": 3}),
        Item.model_validate({"typeLine": "India", "frameType": 0}),
    ]
    model.set_items(items)
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)
    table = QTableView()
    table.setModel(proxy)
    table.setSortingEnabled(True)
    table.sortByColumn(COLUMNS.index("iLvl"), Qt.SortOrder.AscendingOrder)  # alle "-inf": Ties
    names = lambda: [proxy.data(proxy.index(r, 3), Qt.ItemDataRole.DisplayRole)
                     for r in range(proxy.rowCount())]
    original = names()

    proxy.set_type_visible(3, False)  # Unique ausblenden ("deaktivieren")
    proxy.set_type_visible(3, True)   # wieder einblenden ("reaktivieren")

    assert names() == original


def test_duplicate_names_keep_source_order_after_filter_toggle(qapp) -> None:
    """Gleicher Bug, andere Ursache: mehrere Items mit identischem Namen
    (z. B. Currency-Stacks) sind beim Sortieren nach Name ebenfalls Ties."""
    model = ItemTableModel()
    items = [make_item("Chaos Orb") for _ in range(3)]
    model.set_items(items)
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)
    proxy.sort(2, Qt.SortOrder.AscendingOrder)

    proxy.set_column_filter(2, "chaos")
    proxy.set_column_filter(2, "")

    order = [proxy.mapToSource(proxy.index(r, 0)).row() for r in range(proxy.rowCount())]
    assert order == [0, 1, 2]


# --- Position-Spalte: Tab-Index + Koordinaten ------------ #

def test_position_column_shows_tab_index_and_coordinates(qapp) -> None:
    """mehrere gleichnamige Fächer (z. B. "Heist") lassen
    sich über den Namen allein nicht unterscheiden — Tab-Position (bereits
    1-basiert von MainWindow._tab_positions übergeben, nicht StashTab.index,
    siehe FALLSTRICKE #21) + Item-Koordinate innerhalb des Fachs schon."""
    from poe_view.ui.item_table import POSITION_COL, ItemTableModel
    model = ItemTableModel()
    item = Item.model_validate({"typeLine": "Chaos Orb", "x": 4, "y": 7})
    model.set_items([item], ["Heist"], tab_indices=[3])  # Position 3 in der API-Antwort

    idx = model.index(0, POSITION_COL)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == "#3 (4, 7)"


def test_position_column_dash_without_tab_index(qapp) -> None:
    from poe_view.ui.item_table import POSITION_COL, ItemTableModel
    model = ItemTableModel()
    model.set_items([make_item("Chaos Orb")])  # kein tab_indices, keine Koordinate

    idx = model.index(0, POSITION_COL)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == "–"


def test_position_column_shows_tab_index_without_coordinates(qapp) -> None:
    """Items ohne x/y (z. B. manche Substash-Antworten) zeigen nur die
    Tab-Nr., statt eine unvollständige Koordinate vorzutäuschen."""
    from poe_view.ui.item_table import POSITION_COL, ItemTableModel
    model = ItemTableModel()
    model.set_items([make_item("Chaos Orb")], ["Heist"], tab_indices=[1])

    idx = model.index(0, POSITION_COL)
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == "#1"


def test_position_column_sorts_numerically_not_alphabetically(qapp) -> None:
    """"#10" landete alphabetisch vor "#2" — die Spalte
    muss numerisch nach Tab-Nr. (dann x, y) sortieren."""
    from PySide6.QtWidgets import QTableView
    from poe_view.ui.item_table import POSITION_COL, ItemTableModel
    model = ItemTableModel()
    items = [make_item("A"), make_item("B"), make_item("C")]
    model.set_items(items, ["Tab", "Tab", "Tab"], tab_indices=[10, 2, 1])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)
    table = QTableView()
    table.setModel(proxy)
    table.setSortingEnabled(True)
    table.sortByColumn(POSITION_COL, Qt.SortOrder.AscendingOrder)

    order = [proxy.data(proxy.index(r, POSITION_COL), Qt.ItemDataRole.DisplayRole)
             for r in range(proxy.rowCount())]
    assert order == ["#1", "#2", "#10"]


def test_position_column_sorts_by_coordinates_within_same_tab(qapp) -> None:
    from PySide6.QtWidgets import QTableView
    from poe_view.ui.item_table import POSITION_COL, ItemTableModel
    model = ItemTableModel()
    items = [
        Item.model_validate({"typeLine": "A", "x": 9, "y": 0}),
        Item.model_validate({"typeLine": "B", "x": 1, "y": 5}),
    ]
    model.set_items(items, ["Tab", "Tab"], tab_indices=[1, 1])
    proxy = ItemFilterProxy()
    proxy.setSourceModel(model)
    table = QTableView()
    table.setModel(proxy)
    table.setSortingEnabled(True)
    table.sortByColumn(POSITION_COL, Qt.SortOrder.AscendingOrder)

    order = [proxy.data(proxy.index(r, POSITION_COL), Qt.ItemDataRole.DisplayRole)
             for r in range(proxy.rowCount())]
    assert order == ["#1 (1, 5)", "#1 (9, 0)"]


# --- distinct_values (Autovervollständigen im Spalten-Filter, Peter 2026-08-02) --- #

def test_distinct_values_returns_sorted_unique_texts(qapp) -> None:
    model = ItemTableModel()
    items = [
        Item.model_validate({"typeLine": "Chaos Orb", "baseType": "Chaos Orb"}),
        Item.model_validate({"typeLine": "Exalted Orb", "baseType": "Exalted Orb"}),
        Item.model_validate({"typeLine": "Chaos Orb", "baseType": "Chaos Orb"}),  # Duplikat
    ]
    model.set_items(items)
    assert model.distinct_values(BASE_COL) == ["Chaos Orb", "Exalted Orb"]


def test_distinct_values_excludes_the_dash_placeholder(qapp) -> None:
    model = ItemTableModel()
    model.set_items([Item.model_validate({"typeLine": "Chaos Orb", "baseType": ""})])
    assert model.distinct_values(BASE_COL) == []


def test_distinct_values_is_empty_for_an_empty_table(qapp) -> None:
    model = ItemTableModel()
    assert model.distinct_values(BASE_COL) == []


# --- Preis je Stück (Peter, 2026-12-19) ---------------------------------- #

def _preise(**preise: float):
    from poe_view.api.ninja import PriceIndex
    index = PriceIndex()
    index._simple.update({"Divine Orb": 240.0, **preise})
    return index


@pytest.mark.parametrize(("preis", "stapel", "text"), [
    (3.21, 48, "Price: 3.21c each × 48 = 154c"),
    (0.01923, 40, "Price: 0.019c each × 40 = 0.77c"),
    (0.141, 1000, "Price: 0.14c each × 1,000 = 141c"),
    (2.0, 3, "Price: 2c each × 3 = 6c"),
    (100.0, 5, "Price: 100c each × 5 = 2.1div (500c)"),
    (120.0, None, "Price: 120c"),
    (480.0, 1, "Price: 2.0div (480c)"),
    (2880.0, 2, "Price: 12div (2,880c) each × 2 = 24div (5,760c)"),
    (240.0, 1, "Price: 1.0div (240c)"),
])
def test_price_text_names_the_price_per_item(preis, stapel, text) -> None:
    from poe_view.ui.item_table import price_text
    item = Item.model_validate({"typeLine": "Ding", "stackSize": stapel})
    assert price_text(item, _preise(Ding=preis)) == text


def test_without_a_price_there_is_no_price_text() -> None:
    from poe_view.ui.item_table import price_text
    item = Item.model_validate({"typeLine": "Ding"})
    assert price_text(item, _preise()) == "" == price_text(item, None)


def test_the_row_tooltip_carries_the_price(qapp) -> None:
    model = ItemTableModel()
    model.set_items([Item.model_validate({"typeLine": "Ding", "stackSize": 10})], ["Currency"])
    idx = model.index(0, NAME_COL)
    assert "Price" not in model.data(idx, Qt.ItemDataRole.ToolTipRole)
    model.set_price_index(_preise(Ding=1.5))
    assert model.data(idx, Qt.ItemDataRole.ToolTipRole).endswith(
        "<br>Price: 1.5c each × 10 = 15c")
