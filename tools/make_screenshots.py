"""Erzeugt die README-Screenshots aus erfundenen Daten.

Aufruf: python tools/make_screenshots.py

**Warum ein Generator und keine Handarbeit.** Für die README gilt eine
harte Regel (sie steht auch über den Bildern): Es dürfen keine echten
Konto-, Charakter- oder Item-Namen zu sehen sein. Von Hand aufgenommene
Bilder halten diese Regel nur so lange, wie beim Aufnehmen jemand daran
denkt — und sie müssen bei jeder Oberflächenänderung neu aufgenommen
werden, sonst zeigt die README eine Version, die es nicht mehr gibt. Die
alten drei Bilder vom 2026-08-02 zeigten deshalb noch die Statuszeile von
vor dem Aufräumen, ohne Hilfe-Knopf, ohne Uhr, ohne Zonenanzeige.

Dieses Skript nimmt beides ab: Die Daten sind erfunden und stehen unten
im Klartext, und der nächste Lauf bringt die Bilder auf den aktuellen
Stand der Oberfläche.

**Kein Zugriff auf echte lokale Daten.** ``config.APP_DATA_DIR`` wird auf
ein temporäres Verzeichnis umgebogen, bevor das Fenster entsteht — sonst
läse der Generator Peters Cache und schriebe ihm womöglich seine
Spalteneinstellungen um. Dieselbe Vorsichtsmaßnahme wie in
``tests/conftest.py``, und aus demselben Grund: In diesem Projekt sind
schon zweimal Daten verlorengegangen, weil etwas in die echte Datei
geschrieben hat, das es nicht sollte (FALLSTRICKE #62).

**Läuft NICHT headless**, anders als die Testsuite. Mit
``QT_QPA_PLATFORM=offscreen`` fehlen Qt sowohl die Systemschriften als
auch die Systempalette: Der erste Versuch lieferte Bilder, in denen jedes
Zeichen ein leeres Kästchen war und die Oberfläche hell statt dunkel
erschien — das dunkle Aussehen kommt unter Windows 11 aus der
Systemeinstellung, die Anwendung setzt selbst keine Palette. Das Fenster
erscheint während des Laufs also kurz auf dem Bildschirm. Das ist der
Preis dafür, dass die Bilder so aussehen wie das Programm.
"""

from __future__ import annotations

import random
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QAbstractItemView, QApplication, QSplitter  # noqa: E402

from poe_view import config  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="poe-view2-screenshots-"))
config.APP_DATA_DIR = _TMP  # VOR jedem Import, der das Fenster baut
# LOG_DIR MUSS eigens umgebogen werden: Es ist eine Modul-KONSTANTE, beim
# Import aus dem noch ungepatchten APP_DATA_DIR berechnet — die Zeile
# darueber erreicht sie nicht mehr. Ohne sie schreiben die Mitschriften
# (gem_xp_log, zone_loot_log) ihre Demo-Zeilen in Peters ECHTEN
# Log-Ordner; in seiner gem-xp-log.csv standen dadurch 32 Zeilen des
# erfundenen "Demo Ranger" mitten in den Messdaten (gefunden 2026-09-27).
# Dieselbe Falle wie in tests/conftest.py, nur an einer Stelle, an der
# keine Fixture greift.
config.LOG_DIR = _TMP / "logs"

from poe_view.api.models import Character, Item, StashTab  # noqa: E402
from poe_view.api.ninja import PriceIndex  # noqa: E402
from poe_view.services import data_cache, token_store  # noqa: E402

data_cache._CACHE_FILE = _TMP / "unused.json"
token_store.load_token = lambda: None  # kein echtes Konto, kein echter Login

from poe_view.services.mod_knowledge import Knowledge, TierStep  # noqa: E402
from poe_view.services.slot_priorities import Wish  # noqa: E402
from poe_view.services.zone_catalog import (  # noqa: E402
    DELVE, LAB_RUNS_ID, LAB_RUNS_NAME, LABYRINTH, LeagueStats, LevelStats, MAP,
    REST, SIDE_AREA, STORY, ZoneRecord)
from poe_view.ui.zone_table import ZoneTableDialog  # noqa: E402
from poe_view.ui.lab_board import LabBoard  # noqa: E402
from poe_view.services.lab_runs import MERCILESS, LabRun  # noqa: E402
from poe_view.ui.favourites import FavouriteRow  # noqa: E402
from poe_view.ui.item_history import HistoryEntry  # noqa: E402
from poe_view.ui.main_window import MainWindow, _XpWatch  # noqa: E402
from poe_view.ui.xp_graph import XpPoint  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
LEAGUE = "Demo League"
ACCOUNT = "Demo#1234"  # kurz genug, dass der Toolbar-Knopf ihn nicht kürzt

# --------------------------------------------------------------------- #
# Erfundene Daten. Namen bewusst als solche erkennbar ("Demo …") — ein
# Screenshot soll niemanden glauben machen, hier stünde ein echtes Konto.

_RARES = [
    ("Doom Grip", "Titan Gauntlets", 84,
     ["+78 to maximum Life", "+34% to Fire Resistance", "+29% to Cold Resistance"]),
    ("Vaal Regalia", "Vaal Regalia", 81,
     ["+112 to maximum Energy Shield", "+18% to all Elemental Resistances"]),
    ("Hubris Circlet", "Hubris Circlet", 79,
     ["+91 to maximum Mana", "+22% to Lightning Resistance"]),
    ("Two-Toned Boots", "Two-Toned Boots", 83,
     ["30% increased Movement Speed", "+40 to maximum Life"]),
    ("Stygian Vise", "Stygian Vise", 86,
     ["+45 to Strength and Intelligence", "+12% to Chaos Resistance"],
     ["Has 1 Abyssal Socket"]),
    ("Hate Song", "Opal Sceptre", 85,
     ["+118 to maximum Life", "18% increased Cast Speed", "+1 to Level of all Fire Skills"]),
    ("Dread Veil", "Lion Pelt", 84,
     ["+96 to maximum Life", "+31% to Cold Resistance"]),
    ("Beast Coil", "Amethyst Ring", 86,
     ["+38 to maximum Life", "+15% to Chaos Resistance", "Adds 12 to 19 Chaos Damage"],
     ["+17% to Chaos Resistance"]),
    ("Rift Clasp", "Onyx Amulet", 83,
     ["+21 to all Attributes", "+27% to Fire Resistance", "9% increased Attack Speed"],
     ["+16 to all Attributes"]),
    ("Storm Bite", "Vaal Axe", 82,
     ["Adds 18 to 340 Lightning Damage", "24% increased Attack Speed"]),
]

_CURRENCY = [("Chaos Orb", 42), ("Divine Orb", 3), ("Orb of Alchemy", 88),
             ("Orb of Scouring", 24), ("Orb of Chance", 61), ("Vaal Orb", 12)]

_GEMS = [("Determination", 21, 20), ("Molten Strike", 20, 23), ("Anomalous Haste", 20, 18)]

_MAPS = [("Toxic Grove Map", 14), ("Sandy Seabed Map", 11)]

# Sichtbare Spalten für die Bilder, in dieser Reihenfolge. Alles Weitere
# (Level, Qual., Str/Dex/Int) bleibt aus — es würde die Value-Spalte aus
# dem sichtbaren Bereich schieben.
#
# Die Icon-Spalte ist AUS (Peter, 2026-08-07). Sie bliebe in diesen
# Bildern zwangsläufig leer: Der Generator arbeitet mit erfundenen Items
# und ohne Netzzugriff, und GGGs Icon-URLs sind undurchsichtige
# CDN-Token, die sich aus einem Item-Namen nicht bauen lassen. Eine
# eingeschaltete, aber immer leere Spalte sieht nach Defekt aus.
_COLUMN_CONFIG = [(name, name in ("Position", "Name", "Prio", "Base", "Stack",
                                  "iLvl", "Mods", "Value"))
                  for name in ("Icon", "Position", "Name", "Prio", "Base", "Type", "Level",
                               "Qual.", "Stack", "iLvl", "Req.Lvl", "Str", "Dex",
                               "Int", "Mods", "Value", "Dust")]

# Prioritätenlisten des Demo-Rangers (§4.69) — so gewählt, dass die
# Prio-Spalte alle drei Farben zeigt.
_PRIORITIES = {
    "Helm": [Wish("life", 80), Wish("cold_res", 30), Wish("fire_res", 30), Wish("mana")],
    "Amulet": [Wish("dexterity", 30), Wish("fire_res", 25), Wish("attack_speed", 8),
               Wish("life", 60), Wish("strength", 20)],
    "Weapon": [Wish("attack_speed", 20), Wish("crit_multi", 25)],
    "Ring": [Wish("life", 50), Wish("chaos_res", 20), Wish("dexterity", 30),
             Wish("attack_speed", 5)],
    "BodyArmour": [Wish("life", None, 3), Wish("flat_es", 60), Wish("fire_res"),
                   Wish("cold_res"), Wish("suppress", 15)],
    "Gloves": [Wish("life", 75), Wish("fire_res", 30), Wish("cold_res", 30),
               Wish("chaos_res", 20), Wish("attack_speed", 12)],
    "Belt": [Wish("life", None, 2), Wish("chaos_res", 20), Wish("strength", 40)],
    "Boots": [Wish("movement", 25), Wish("life", 50), Wish("chaos_res"), Wish("cold_res", 30)],
    # Seit 2026-12-21: Flaschen, Juwelen, Maps und die Sammel-Einträge.
    "Flask": [Wish("mod:#% increased Charge Recovery", 40),
              Wish("mod:#% reduced Charges per use", 20)],
    "Jewel": [Wish("life_pct", 7), Wish("total_ele_res", 30), Wish("ele_res", 15)],
    "Map": [Wish("map_quantity", 80), Wish("pack_size", 25), Wish("atlas_drops")],
}

_PRICES = {"Chaos Orb": 1.0, "Divine Orb": 171.2, "Orb of Alchemy": 0.08,
           "Orb of Scouring": 0.26, "Orb of Chance": 0.06, "Vaal Orb": 0.37,
           "Determination": 3.0, "Molten Strike": 1.4, "Anomalous Haste": 22.0,
           "Toxic Grove Map": 2.0, "Sandy Seabed Map": 0.5,
           "Storm Bite": 14.0, "Beast Coil": 6.5}


def _rare(name: str, base: str, ilvl: int, mods: list[str], x: int, y: int,
          implicits: list[str] | None = None) -> Item:
    return Item.model_validate({
        "id": f"rare-{name}", "name": name, "typeLine": base, "baseType": base,
        "frameType": 2, "ilvl": ilvl, "explicitMods": mods, "x": x, "y": y,
        "implicitMods": implicits or [],
        "identified": True,
        "requirements": [{"name": "Level", "values": [[str(ilvl - 12), 0]]}],
    })


def _currency(name: str, stack: int, x: int, y: int) -> Item:
    return Item.model_validate({
        "id": f"cur-{name}", "typeLine": name, "baseType": name, "frameType": 5,
        "stackSize": stack, "maxStackSize": 5000, "x": x, "y": y,
    })


def _gem(name: str, level: int, quality: int, x: int, y: int) -> Item:
    return Item.model_validate({
        "id": f"gem-{name}", "typeLine": name, "baseType": name, "frameType": 4,
        "x": x, "y": y,
        "properties": [{"name": "Level", "values": [[str(level), 0]]},
                       {"name": "Quality", "values": [[f"+{quality}%", 1]]}],
    })


def _map_item(name: str, tier: int, x: int, y: int) -> Item:
    return Item.model_validate({
        "id": f"map-{name}", "typeLine": name, "baseType": name, "frameType": 0,
        "ilvl": 68 + tier, "x": x, "y": y,
        "properties": [{"name": "Map Tier", "values": [[str(tier), 0]]},
                       {"name": "Item Quantity", "values": [["+64%", 1]]}],
    })


def _price_index() -> PriceIndex:
    index = PriceIndex()
    index._simple.update(_PRICES)
    return index


def _stashes() -> list[StashTab]:
    colours = {"Currency": "aa9a68", "Rares": "d4b800", "Gems": "1ba29b",
               "Maps": "cc66aa"}
    return [StashTab(id=key.lower(), name=key, type="PremiumStash", index=i,
                     metadata={"colour": colours[key]})
            for i, key in enumerate(("Currency", "Rares", "Gems", "Maps"), start=1)]


def _items_by_tab() -> dict[str, list[Item]]:
    return {
        "currency": [_currency(n, s, i % 4, i // 4) for i, (n, s) in enumerate(_CURRENCY)],
        "rares": [_rare(n, b, lvl, mods, i % 5, i // 5, *rest)
                  for i, (n, b, lvl, mods, *rest) in enumerate(_RARES)],
        "gems": [_gem(n, lv, q, i, 0) for i, (n, lv, q) in enumerate(_GEMS)],
        "maps": [_map_item(n, t, i, 0) for i, (n, t) in enumerate(_MAPS)],
    }


def _characters() -> list[Character]:
    return [
        Character.model_validate({"name": "Demo Ranger", "league": LEAGUE, "classId": 5,
                                  "ascendancyClass": 1, "class": "Deadeye", "level": 96,
                                  "experience": 4_250_334_444}),
        Character.model_validate({"name": "Demo Witch", "league": LEAGUE, "classId": 1,
                                  "ascendancyClass": 2, "class": "Occultist", "level": 88,
                                  "experience": 1_998_112_003}),
    ]


def _demo_socketed(name: str, level: str, colour: str,
                   progress: float | None) -> dict:
    """Ein Sockel-Gem fuers Bild (§4.42). Die drei Zustaende — fertig,
    wartet auf einen Klick, am Leveln — sollen alle vorkommen."""
    # ``frameType`` 4 wie in echten Daten: Der Streifen filtert seit dem
    # Jewel-Fund darauf (§4.42), ohne das Feld blieben die Bilder leer.
    gem: dict = {"id": f"gem-{name}", "typeLine": name, "colour": colour,
                 "frameType": 4,
                 "properties": [{"name": "Level", "values": [[level, 0]]}]}
    if progress is not None:
        gem["additionalProperties"] = [{"name": "Experience",
                                        "values": [["1/2", 0]], "progress": progress}]
    return gem


# (Name, Stufe, Farbe, Fortschritt) — None heisst "kein Erfahrungsfeld",
# also fertig. progress 1.0 heisst "wartet auf einen Klick".
_DEMO_GEMS = [
    ("Molten Strike", "20 (Max)", "S", None),
    ("Ancestral Call Support", "20 (Max)", "S", None),
    ("Multistrike Support", "19", "S", 0.82),
    ("Determination", "20 (Max)", "S", None),
    ("Pride", "18", "S", 0.41),
    ("Grace", "19", "D", 1.0),
    ("Blood Rage", "16", "D", 0.63),
    ("Haste", "20 (Max)", "D", None),
    ("Vaal Ancestral Warchief", "17", "S", 0.29),
    ("Cast when Damage Taken Support", "1", "S", 1.0),
    ("Immortal Call", "3", "S", 0.55),
    ("Increased Duration Support", "20 (Max)", "S", None),
    ("Flame Dash", "12", "I", 0.18),
    ("Arcane Surge Support", "7", "I", 0.71),
    ("Enlighten Support", "3", "I", 0.05),
]


def _socketed_gem(level: int) -> dict:
    """Sockel-Gem im Aufbau der echten API-Daten (Rohfeld, kein eigenes
    Modell — siehe ARCHITEKTUR.md §4.33). Steigt zwischen den beiden
    Ständen unten um eine Stufe und erzeugt damit im dritten Bild die
    GRÜNE Hervorhebung, die es sonst nirgends zu sehen gäbe."""
    return {
        # Bewusst NICHT "Molten Strike": Das steht unten im Verlauf und
        # sähe aus, als hinge beides zusammen.
        "id": "demo-gem-1", "typeLine": "Blade Vortex", "socket": 0,
        "colour": "B", "frameType": 4,
        "properties": [{"name": "Level", "values": [[str(level), 0]], "displayMode": 0}],
        "additionalProperties": [
            {"name": "Experience", "values": [[f"{level * 1_000_000}/226180911", 0]],
             "progress": 0.42, "displayMode": 2},
        ],
    }


def _character_items(before: bool) -> list[Item]:
    """Zwei Stände desselben Inventars — der Unterschied erzeugt im dritten
    Bild die Türkis-/Grün-/Grau-Hervorhebung, um die es dort geht."""
    worn = [
        _rare("Dread Veil", "Lion Pelt", 84, ["+96 to maximum Life"], 0, 0),
        _rare("Vaal Regalia", "Vaal Regalia", 81, ["+112 to maximum Energy Shield"], 0, 0),
        _rare("Beast Coil", "Amethyst Ring", 86, ["+38 to maximum Life"], 0, 0),
        # Damit das Item-Feld etwas zum Vergleichen hat (§4.68).
        _rare("Plague Fist", "Titan Gauntlets", 75,
              ["+61 to maximum Life", "+18% to Fire Resistance"], 0, 0),
    ]
    for item, slot in zip(worn, ("Helm", "BodyArmour", "Ring", "Gloves")):
        item.inventoryId = slot
    worn[1].socketedItems = [_socketed_gem(19 if before else 20)]
    # Die Gem-Balken im Leveling-Feld (§4.42) speisen sich aus den
    # Sockel-Gems des Charakters — ohne sie bliebe der Streifen leer.
    worn[0].socketedItems = [_demo_socketed(*g) for g in _DEMO_GEMS]
    if before:
        bag = [_currency("Chaos Orb", 39, 0, 0), _currency("Orb of Alchemy", 88, 1, 0),
               _rare("Rift Clasp", "Onyx Amulet", 83, ["+21 to all Attributes"], 2, 0)]
    else:
        # Chaos Orbs sind mehr geworden, das Amulett ist weg, zwei Dinge neu.
        bag = [_currency("Chaos Orb", 44, 0, 0), _currency("Orb of Alchemy", 88, 1, 0),
               _map_item("Toxic Grove Map", 14, 3, 0),
               _rare("Storm Bite", "Vaal Axe", 82,
                     ["Adds 18 to 340 Lightning Damage"], 4, 0)]
    for item in bag:
        item.inventoryId = "MainInventory"
    return worn + bag


# --------------------------------------------------------------------- #
# Die Mod-Sammlung (§4.52) und das Mod-Wissen (§4.53) fuer die Bilder:
# ohne Sichtungen gaebe es keine Balken, ohne Leitern keine T-Etiketten,
# keine Slots und keine Geisterkarten. Beides erfunden, aber in der Form
# der echten Daten — die Leitern folgen dem Sechser-Raster, das PoE
# tatsaechlich fuer Resistenzen benutzt.

_DEMO_LADDERS: dict[str, list[tuple[int, int, int]]] = {
    "# to maximum Life": [(1, 3, 9), (5, 10, 19), (11, 20, 29), (18, 30, 39),
                          (24, 40, 49), (30, 50, 59), (36, 60, 69), (44, 70, 79),
                          (54, 80, 89), (64, 90, 99), (73, 100, 109), (81, 110, 119),
                          (86, 120, 129)],
    "#% to Fire Resistance": [(1, 6, 11), (12, 12, 17), (24, 18, 23), (36, 24, 29),
                              (48, 30, 35), (60, 36, 41), (72, 42, 45), (84, 46, 48)],
    "#% to Cold Resistance": [(1, 6, 11), (12, 12, 17), (24, 18, 23), (36, 24, 29),
                              (48, 30, 35), (60, 36, 41), (72, 42, 45), (84, 46, 48)],
    "#% to Lightning Resistance": [(1, 6, 11), (12, 12, 17), (24, 18, 23), (36, 24, 29),
                                   (48, 30, 35), (60, 36, 41), (72, 42, 45), (84, 46, 48)],
    "#% to Chaos Resistance": [(16, 5, 10), (30, 11, 15), (44, 16, 20), (56, 21, 25),
                               (65, 26, 30), (81, 31, 35)],
    "# to maximum Mana": [(1, 15, 19), (11, 20, 29), (18, 30, 39), (24, 40, 49),
                          (30, 50, 59), (36, 60, 69), (44, 70, 79), (54, 80, 89),
                          (64, 90, 99), (73, 100, 109), (81, 110, 119)],
    "# to maximum Energy Shield": [(1, 3, 5), (9, 6, 11), (18, 12, 17), (30, 18, 23),
                                   (42, 24, 29), (54, 30, 35), (66, 36, 41),
                                   (78, 42, 47), (86, 48, 53)],
    "#% increased Movement Speed": [(15, 10, 10), (30, 15, 15), (40, 20, 20),
                                    (55, 25, 25), (70, 30, 30), (86, 35, 35)],
    # Nie in den Demo-Items — das sind die Geisterkarten im Album.
    "# to Accuracy Rating": [(1, 5, 15), (5, 16, 60), (11, 61, 120), (23, 121, 200),
                             (35, 201, 300), (48, 301, 350), (63, 351, 400)],
    "#% increased Rarity of Items found": [(3, 6, 10), (12, 11, 14), (28, 15, 18),
                                           (61, 19, 22), (75, 23, 26)],
}
_DEMO_LADDER_CATEGORIES = ("Gloves", "Body Armour", "Helmet", "Boots", "Belt",
                           "Ring", "Amulet")


def _demo_knowledge() -> Knowledge:
    return Knowledge({(identity, kat): [TierStep(lv, lo, hi) for lv, lo, hi in stufen]
                      for identity, stufen in _DEMO_LADDERS.items()
                      for kat in _DEMO_LADDER_CATEGORIES})


def _scaled(line: str, faktor: float) -> str:
    """Dieselbe Mod-Zeile mit skalierten Zahlen — ein anderer Roll."""
    import re
    return re.sub(r"\d+", lambda m: str(max(1, round(int(m.group()) * faktor))), line)


def _seed_mod_collection(win: MainWindow) -> None:
    """Sichtungen fuer die Sammlung: jede Demo-Rare in sechs Varianten mit
    absteigenden Rolls, damit die Balken eine Spanne haben und die Slots
    mehrere Sprossen treffen. Deterministisch, damit die Bilder bei jedem
    Lauf gleich ausfallen."""
    for i, (name, base, ilvl, mods, *rest) in enumerate(_RARES):
        for k, faktor in enumerate((1.0, 0.85, 0.7, 0.55, 0.45, 0.35)):
            item = _rare(f"{name}-{k}", base, max(30, ilvl - 8 * k),
                         [_scaled(m, faktor) for m in mods], 0, 0, *rest)
            item.league = LEAGUE
            win._mod_collection.observe_item(item)
    for item in _items_by_tab()["rares"]:
        item.league = LEAGUE
        win._mod_collection.observe_item(item)
    win._mod_collection.clear_new()
    # Ein einzelner Fund dieser Sitzung, damit das ✦ im Bild vorkommt.
    fund = _rare("Demo Find", "Amethyst Ring", 80, ["+15% to Cold Resistance"], 0, 0)
    fund.league = LEAGUE
    win._mod_collection.observe_item(fund)
    win._on_mod_knowledge_loaded(_demo_knowledge())


def _build_window() -> MainWindow:
    win = MainWindow()
    win.resize(1500, 820)
    # Der BootstrapJob findet (absichtlich) kein Token und meldet "No valid
    # token — please log in". Diese Meldung soll die Bilder nicht erreichen;
    # die Verbindung wird deshalb gekappt, statt den gesetzten Zustand
    # hinterher immer wieder zu reparieren. Der Worker läuft weiter, hat
    # aber nichts mehr zu tun — es wird kein Job abgeschickt.
    win.worker.login_required.disconnect(win._on_login_required)
    win.worker.status.disconnect(win._on_status)
    items = _items_by_tab()
    now = datetime.now(timezone.utc)

    win._account_name = ACCOUNT
    win._logged_in = True
    win._login_button.setText(f"⚷ {ACCOUNT}")
    win._current_league = LEAGUE
    win._stash_trees[LEAGUE] = _stashes()
    win._leaf_stashes = list(win._stash_trees[LEAGUE])
    win._items[LEAGUE] = items
    win._last_loaded[LEAGUE] = {
        sid: (now - timedelta(minutes=7 + i * 3)).isoformat()
        for i, sid in enumerate(items)
    }
    win._all_characters = _characters()
    win._character_items = {"Demo Ranger": _character_items(before=False)}
    win._priorities_for("Demo Ranger").slots = {k: list(v) for k, v in _PRIORITIES.items()}
    win._pinned_character = "Demo Ranger"

    win._league_combo.blockSignals(True)
    win._league_combo.clear()
    win._league_combo.addItem(LEAGUE)
    win._league_combo.blockSignals(False)
    win.tree.set_stashes(win._stash_trees[LEAGUE], win._last_loaded[LEAGUE],
                         {sid: len(v) for sid, v in items.items()},
                         win._tab_positions())
    win.character_list.set_characters(win._all_characters)
    win.table_model.set_price_index(_price_index())
    win.history_model.set_price_index(_price_index())
    # Weniger Spalten als die Voreinstellung: Sonst schiebt die volle
    # Breite (Level/Qual./Str/Dex/Int) ausgerechnet die Value-Spalte aus
    # dem Bild — die, von der der README-Text daneben handelt. Gezeigt
    # wird damit auch, dass die Spaltenauswahl konfigurierbar ist.
    win._apply_column_config(_COLUMN_CONFIG)

    # Zonenanzeige und Rate-Limit-Dashboard sind Teil der Oberfläche und
    # sollen deshalb gefüllt sein — beides ohne Netzwerk, direkt gesetzt.
    # Mit Monsterlevel und Erfahrungs-Anteil (§4.56) — so steht im Bild,
    # was die Anzeige seit v0.16.0 kann.
    # Die Zahl ist die, die ``experience.penalty_caption`` fuer den
    # Demo-Ranger (Stufe 96) in einer Zone auf Level 79 ausrechnet —
    # ein Bild soll nicht behaupten, was das Programm nicht sagen wuerde.
    win._zone_label.setText("The Demo Sands (Lv 79 · 18% XP)")
    win.worker.rate_limiter.update_from_headers({
        "X-Rate-Limit-Policy": "stash-request-limit",
        "X-Rate-Limit-Rules": "Account",
        "X-Rate-Limit-Account": "15:10:60,30:300:1800",
        "X-Rate-Limit-Account-State": "3:10:0,12:300:0",
    })
    win._on_rate_limit_changed(*win.worker.rate_limiter.snapshot())
    _seed_mod_collection(win)
    return win


def _demo_session_state(win: MainWindow) -> None:
    """Angemeldeter Zustand, vor jeder Aufnahme gesetzt."""
    win._logged_in = True
    win._login_button.setText(f"⚷ {ACCOUNT}")
    win._update_online_controls_enabled()
    # Verbindungs-LED grün (§4.41). Sie hängt sonst an einem echten
    # geglückten Abruf, den es hier per Definition nicht gibt — grau
    # hieße "noch nichts abgefragt" und widerspräche allem anderen im
    # Bild.
    win._set_connection_led("online")
    # "unchanged for" (§4.31) im Bild zeigen, ohne minutenlang zu warten.
    # Zweimal aufrufen: Der erste Aufruf merkt sich den Inhalt und setzt
    # den Zeitpunkt dabei auf jetzt — erst danach lässt er sich
    # zurückdatieren, ohne gleich wieder überschrieben zu werden.
    win._note_view_updated()
    win._view_content_since = datetime.now() - timedelta(minutes=6)
    win._note_view_updated()
    win._update_refresh_status()


def _row_of(win: MainWindow, display_name: str) -> int:
    """Zeilennummer eines Items in der ANGEZEIGTEN (gefilterten,
    sortierten) Reihenfolge — feste Indizes wären beim nächsten
    Datenzusatz still falsch."""
    for row in range(win.proxy.rowCount()):
        item = win.table_model.item_at(win.proxy.mapToSource(win.proxy.index(row, 0)).row())
        if item is not None and item.display_name == display_name:
            return row
    raise LookupError(f"{display_name!r} steht nicht in der Tabelle")


def _shot(win: MainWindow, name: str) -> None:
    app = QApplication.instance()
    _demo_session_state(win)
    # Kein Hover-Kasten im Bild: Windows 11 hebt die Zelle unter dem
    # Mauszeiger hervor, und das Fenster liegt immer an derselben Stelle —
    # steht die Maus zufällig darüber, steht ein grauer Kasten in jeder
    # Aufnahme (2026-12-19 in der Wert-Spalte des Verlaufs).
    for ansicht in win.findChildren(QAbstractItemView):
        ansicht.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, False)
        ansicht.viewport().update()
    # Nach dem Setzen der Texte MUSS das Layout noch einmal laufen: Sonst
    # behält die Statuszeile die Breiten von vorher und schneidet den
    # längeren Text ab — real passiert: "unchanged for 6m" stand im Label
    # und fehlte trotzdem im Bild.
    for _ in range(3):
        app.processEvents()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    assert win.grab().save(str(path)), f"{name} ließ sich nicht schreiben"
    print(f"  {path.relative_to(OUT.parent.parent)}  ({path.stat().st_size // 1024} KB)")


def _overview(win: MainWindow) -> None:
    """Liga-weite Suche: alle Fächer und Charaktere in EINER Tabelle."""
    win._filter_edit.setText("*")
    win._enter_search_all()
    win._apply_debounced_search_filter()
    win._note_view_updated()
    win._update_refresh_status()
    _shot(win, "uebersicht.png")


def _item_details(win: MainWindow) -> None:
    """Ein einzelnes Fach mit ausgewähltem Item und seinen Mods."""
    win._filter_edit.clear()
    win._search_all_active = False
    win._current_stash_id = "rares"
    win._current_tab_name = "Rares"
    win._show_items("rares", win._items[LEAGUE]["rares"], "Rares")
    # Ein Item mit Kategorie und drei Mods, die alle eine Demo-Leiter
    # haben — so zeigt das Bild Balken UND Tier-Etiketten (§4.53.4). Das
    # Zepter, das vorher markiert war, hat als Waffe ohne Properties
    # keine Kategorie und damit nichts von beidem.
    zeile = _row_of(win, "Doom Grip")
    win.table.selectRow(zeile)
    win._on_row_selected(win.proxy.index(zeile, 0), None)
    win._note_view_updated()
    _shot(win, "item-details.png")


def _priorities(win: MainWindow) -> None:
    """Die Prioritätenlisten im Character-Viewer (§4.69)."""
    app = QApplication.instance()
    win._open_priorities(win._all_characters[0])
    dlg = win._paperdoll_dialog
    # Der Name der Vorlage oben links, mit Stern nach einer Änderung —
    # wie nach "Load…" und einer Anpassung von Hand.
    seite = dlg.priority_grid
    seite.priorities.belongs_to_file("Ranger leveling")
    seite.priorities.slots.setdefault("Boots", []).append(Wish("fire_res"))
    seite.refresh()
    for _ in range(3):
        app.processEvents()
    path = OUT / "priorities.png"
    assert dlg.grab().save(str(path)), "priorities.png ließ sich nicht schreiben"
    print(f"  {path.relative_to(OUT.parent.parent)}  ({path.stat().st_size // 1024} KB)")
    dlg.close()


def _mod_album(win: MainWindow) -> None:
    """Das Album (§4.53): Karten mit Slots, ein Geist, der Steckbrief mit
    der Leiter. Geoeffnet wie im Programm — in der Liga des Viewers."""
    app = QApplication.instance()
    win._open_mod_album()
    dlg = win._mod_album_dialog
    dlg.resize(1500, 820)
    for _ in range(3):
        app.processEvents()
    zeile = dlg._model.row_of(("explicitMods", "# to maximum Life"))
    index = dlg._proxy.mapFromSource(dlg._model.index(zeile, 0))
    dlg._table.setCurrentIndex(index)
    dlg._cards.scrollTo(index)
    for _ in range(3):
        app.processEvents()
    path = OUT / "mod-album.png"
    assert dlg.grab().save(str(path)), "mod-album.png ließ sich nicht schreiben"
    print(f"  {path.relative_to(OUT.parent.parent)}  ({path.stat().st_size // 1024} KB)")
    dlg.close()


def _demo_leveling(win: MainWindow) -> None:
    """Leveling-Feld füllen: Stufe, Erfahrung und ein Abendverlauf für den
    XP/h-Graphen (§4.40).

    Erfunden wie alles hier, aber in den Größenordnungen, die ein
    Charakter dieser Stufe wirklich liefert (`poe-verhalten.md` §3): Maps
    zwischen vier und elf Minuten, 90–160 Mio. XP/h, eine Pause und zwei
    Tode. Ohne diesen Vorrat zeigte das Bild eine leere Achse — richtig,
    aber nicht das, was das Feld kann.

    Die drei ältesten Abschnitte sind als GESCHÄTZT markiert (§4.54): So
    zeigt das Bild auch die blassen Balken, mit denen PoE-VIEW2 die Maps
    vor dem Programmstart aus der Client.txt rekonstruiert. Der zweite
    Tod liegt bewusst nach dem Aufstieg, also im Zeitraum der
    Schnitt-Linie — nur dann nennt sie Netto und Brutto (§4.40.3)."""
    jetzt = time.monotonic()
    # (Minuten her, Dauer in s, XP/h, Instanz, Stufe) — gleiche Instanz
    # heißt eine Map, die zwischendurch verlassen wurde (§4.40); die Stufe
    # begrenzt den Zeitraum der Schnitt-Linie (§4.40.1). Der letzte
    # Abschnitt ist der, den die Zahl über dem Graphen nennt.
    abschnitte = [
        (163, 540, 96_000_000, "m1", 91), (152, 420, 118_000_000, "m2", 91),
        (144, 300, 132_000_000, "m3", 91), (131, 660, 88_000_000, "m4", 91),
        (117, 480, 141_000_000, "m5", 91),
        # Pause: 40 Minuten ohne Erfahrung, im Bild eine Lücke.
        (73, 360, 124_000_000, "m6", 91), (63, 300, -22_000_000, "m7", 91),  # Tod
        # Aufstieg auf 92 — ab hier gilt die Schnitt-Linie, davor ist sie
        # nur noch gestrichelte Bezugslinie.
        (53, 540, 109_000_000, "m8", 92), (42, 420, 151_000_000, "m9", 92),
        (36, 180, -31_000_000, "m9b", 92),   # zweiter Tod, diesmal im Schnitt
        (30, 300, 128_000_000, "m10", 92),
        # Eine Map mit Verkaufspause: zwei Aufenthalte, EINE Instanz —
        # dahinter erscheint die dunkelgrüne Fläche.
        (18, 600, 134_000_000, "m11", 92), (7, 367, 41_000_000, "m11", 92),
    ]
    # Die ältesten drei stammen aus dem Rückblick in die Client.txt und
    # werden blasser gezeichnet (§4.54).
    geschaetzt = {"m1", "m2", "m3"}
    stand = 2_006_431_775
    watch = _XpWatch(since=jetzt - 3 * 3600, since_experience=stand - 300_000_000,
                     level=92, current_experience=stand)
    watch.interval_seconds = abschnitte[-1][1]
    watch.interval_source = "in Kampfzonen"
    watch.last_change_at = jetzt - abschnitte[-1][0] * 60
    watch.last_change_experience = stand
    watch.previous_change_at = watch.last_change_at - watch.interval_seconds
    watch.previous_change_experience = stand - round(
        abschnitte[-1][2] * abschnitte[-1][1] / 3600)
    watch.history = [XpPoint(at=jetzt - minuten * 60, seconds=dauer, rate=rate,
                             instance=instanz, level=stufe,
                             estimated=instanz in geschaetzt)
                     for minuten, dauer, rate, instanz, stufe in abschnitte]
    win._xp_watch["Demo Ranger"] = watch


def _demo_favourites(win: MainWindow) -> None:
    """Die Beobachtungsliste rechts im Leveling-Feld füllen (§4.45).

    Ohne sie zeigt das Bild eine leere rechte Hälfte, und ein Feature,
    das es seit v0.10.0 gibt, käme in der README gar nicht vor. Die
    Zahlen sind erfunden, die Namen echte Spielgegenstände — dieselbe
    Grenze wie beim Rest der Demo-Daten.

    Gesetzt wird direkt auf der Tabelle statt über ``_toggle_favourite``:
    Der Weg über die Einstellungen zählt anschließend über den Cache und
    fände dort nichts, weil die Demo-Fächer diese Items nicht führen.

    Der Aufruf gehört ans ENDE, unmittelbar vor die Aufnahme: Jeder
    Item-Eingang zählt neu und setzt die Tabelle dabei zurück (§4.45).
    Weiter oben gesetzt wäre sie im Bild wieder leer."""
    win.leveling.set_favourites([
        FavouriteRow("Wild Crystallised Lifeforce", 81_352),
        FavouriteRow("Primal Crystallised Lifeforce", 79_773),
        FavouriteRow("Vivid Crystallised Lifeforce", 69_751),
        FavouriteRow("Sacred Crystallised Lifeforce", 2),
        FavouriteRow("Divine Orb", 34),
        FavouriteRow("Orb of Annulment", 11, complete=False),
    ])


def _character_history(win: MainWindow) -> None:
    """Charakter-Inventar nach einem Refresh: Hervorhebung + Verlauf."""
    win._current_stash_id = None
    win._current_character_name = "Demo Ranger"
    _demo_leveling(win)
    before, after = _character_items(before=True), _character_items(before=False)
    # Erst die Vergleichsbasis dieser "Sitzung" setzen, dann den neuen
    # Stand — sonst unterdrückt der Schutz gegen gecachte Vergleichsbasen
    # die Hervorhebung, genau wie im echten Betrieb (§4.29).
    win._session_fetched_chars.add("Demo Ranger")
    win._character_items["Demo Ranger"] = before
    win._on_character_items("Demo Ranger", after, silent=False)

    now = datetime.now(timezone.utc)
    win.history_model.set_entries([
        HistoryEntry(now - timedelta(seconds=8), "added", "Demo Ranger", after[-1]),
        HistoryEntry(now - timedelta(seconds=8), "added", "Demo Ranger", after[-2]),
        HistoryEntry(now - timedelta(seconds=8), "changed", "Demo Ranger", after[4], 5),
        HistoryEntry(now - timedelta(seconds=8), "removed", "Demo Ranger", before[-1]),
        HistoryEntry(now - timedelta(minutes=4), "added", "Demo Witch",
                     _currency("Divine Orb", 1, 0, 0)),
        HistoryEntry(now - timedelta(minutes=6), "removed", "Demo Witch",
                     _gem("Molten Strike", 20, 23, 0, 0)),
    ])
    # Verlaufs-Panel aufziehen: Es ist im Betrieb auf eine Zeile
    # eingeklappt, für das Bild soll es zeigen, was es kann.
    splitter = win.history_table.parent()
    if isinstance(splitter, QSplitter):
        splitter.setSizes([460, 260])
    # Ein Item AUS DIESER Ansicht auswählen: Sonst zeigt das Detail-Panel
    # noch den Fund aus dem vorigen Bild, der hier gar nicht vorkommt.
    row = _row_of(win, "Storm Bite")
    win.table.selectRow(row)
    win._on_row_selected(win.proxy.index(row, 0), None)
    win._note_view_updated()
    _demo_favourites(win)
    _shot(win, "charakter-verlauf.png")


# Erfundene Zonen fuer das Bild. Die Gebietsnamen selbst sind
# Spielinhalt, keine Kontodaten — erfunden sind die Zahlen, und zwar so,
# dass das Bild zeigt, worum es geht: Bazaar steht auf zwei Stufen, weil
# der Gebietslevel vom Karten-Item kommt (§zone_catalog.LevelStats).
_DEMO_LEAGUE = "SSF R Allflame"
# Je Stufe: (Besuche, Eintritte, Tode, Sekunden). Besuche sind Karten,
# Eintritte jede Rückkehr dazu (§zone_catalog.LevelStats) — in Peters
# Log rund drei Eintritte je Karte, die Zahlen hier halten das Verhältnis.
_DEMO_ZONES = [
    ("MapWorldsBazaar", "Bazaar", MAP,
     {71: (3, 9, 1, 1_650), 72: (4, 11, 0, 2_280)}),
    ("MapWorldsChateau", "Chateau", MAP, {68: (11, 30, 2, 6_270)}),
    ("MapWorldsCells", "Cells", MAP, {68: (6, 17, 0, 3_300)}),
    ("MapWorldsDunes", "Dunes", MAP, {72: (5, 16, 1, 3_050)}),
    ("MapWorldsSiege", "Siege", MAP,
     {72: (4, 12, 0, 2_520), 78: (2, 7, 1, 1_380)}),
    ("MapSideArea4_2", "Ancient Catacomb", SIDE_AREA, {81: (2, 2, 0, 268)}),
    ("Delve_Main", "Azurite Mine", DELVE,
     {34: (9, 9, 0, 196), 57: (4, 4, 0, 918), 72: (6, 6, 2, 1_530)}),
    ("2_9_1", "The Blood Aqueduct", STORY, {61: (17, 24, 0, 2_805)}),
    ("1_5_3b", "The Ruined Square", STORY, {44: (3, 4, 0, 654)}),
    ("HideoutSlum", "Backstreet Hideout", REST, {60: (204, 204, 0, 0)}),
]


# Kills je Minute für die Spalte "Monsters" (§zone_catalog.attribute_kills),
# erfunden in der Spanne, die Peters echte Ablesungen zeigen (45–110 je
# Minute in Maps). Gemessen gilt je Stufe ein Drittel der Kartenzeit — die
# Ablesungen decken nie alles ab. Zonen ohne Eintrag bleiben leer, wie
# ohne Ablesung.
_DEMO_KILLS_PER_MIN = {"MapWorldsBazaar": 78, "MapWorldsChateau": 52,
                       "MapWorldsCells": 91, "MapWorldsDunes": 87,
                       "MapWorldsSiege": 70, "Delve_Main": 112}


# Erfahrung je Stunde VOR der Strafe für die Spalte "XP/h"
# (§zone_catalog.add_experience), erfunden in der Größenordnung von
# Peters Messungen (rund 30 M/h in Maps um Level 72).
_DEMO_BASE_XP_PER_H = {"MapWorldsBazaar": 28e6, "MapWorldsCells": 33e6,
                       "MapWorldsDunes": 31e6, "MapWorldsSiege": 26e6,
                       "2_9_1": 60e6}


def _demo_zone_records() -> list[ZoneRecord]:
    records = []
    for area_id, name, kategorie, stufen in _DEMO_ZONES:
        nach_level = {}
        for level, (besuche, eintritte, tode, sekunden) in stufen.items():
            tempo = _DEMO_KILLS_PER_MIN.get(area_id, 0)
            gemessen = sekunden / 3 if tempo else 0.0
            nach_level[level] = LevelStats(
                visits=besuche, entries=eintritte, deaths=tode, seconds=sekunden,
                timed_visits=besuche if sekunden else 0,
                last_seen=f"2026-09-2{level % 7 + 1}T21:0{level % 6}:11",
                kills=round(tempo * gemessen / 60), kill_seconds=gemessen,
                xp_base=_DEMO_BASE_XP_PER_H.get(area_id, 0) * sekunden / 2 / 3600,
                xp_seconds=sekunden / 2 if area_id in _DEMO_BASE_XP_PER_H else 0.0)
        records.append(ZoneRecord(area_id=area_id, name=name,
                                  category=kategorie,
                                  leagues={_DEMO_LEAGUE: LeagueStats(nach_level)}))
    # Die Zeile der Lab-Speedruns (§zone_catalog._attribute_series): ganze
    # Runs statt einzelner Kammern, Kills je Run aus /kills in der Plaza
    # und in der ersten Zone danach.
    runs = LevelStats(visits=6, entries=6, seconds=6 * 352, timed_visits=6,
                      runs=6, run_kills=6 * 143, last_seen="2026-09-27T21:04:11")
    records.append(ZoneRecord(area_id=LAB_RUNS_ID, name=LAB_RUNS_NAME, category=LABYRINTH,
                              leagues={_DEMO_LEAGUE: LeagueStats({75: runs})}))
    return records


def _zone_table(win: MainWindow) -> None:
    """Die Zonen-Tabelle (§4.56): ein Gebiet aufgeklappt, damit das Bild
    zeigt, was der Baum kann — eine Zeile je Monsterlevel mit eigenen
    Besuchen, Toden und Verweildauer.

    Gebaut mit erfundenen Zahlen statt ueber ``_open_zone_table``: Das
    liest den echten Katalog, und den gibt es hier absichtlich nicht
    (§_TMP)."""
    app = QApplication.instance()
    # Stufe 80 statt der 92 des Haupt-Charakters: Damit zeigt die Ampel
    # der Level-Zelle alle drei Farben (Story rot, 68 und 71 gelb, ab 72
    # gruen) — auf 92 waere die ganze Spalte rot.
    dlg = ZoneTableDialog(_demo_zone_records(), win, character_level=80,
                          account_name="", league=_DEMO_LEAGUE)
    # Hoehe knapp am Inhalt: Ein Bild, dessen untere Haelfte leer ist,
    # verschenkt in der README und im Forum genau den Platz, der die
    # Zeilen gross genug zeigt.
    dlg.resize(1040, 470)
    dlg.show()
    for _ in range(3):
        app.processEvents()
    # Bazaar aufklappen: die Zone, an der sich der ganze Umbau
    # entschieden hat.
    for zeile in range(dlg._proxy.rowCount()):
        index = dlg._proxy.index(zeile, 0)
        if dlg._proxy.rowCount(index):
            dlg._view.expand(index)
    for _ in range(3):
        app.processEvents()
    path = OUT / "zonen.png"
    assert dlg.grab().save(str(path)), "zonen.png ließ sich nicht schreiben"
    print(f"  {path.relative_to(OUT.parent.parent)}  ({path.stat().st_size // 1024} KB)")
    dlg.close()


def _demo_tree(tree, klasse: str, punkte: int, bevorzugt: tuple[str, ...]) -> dict:
    """Ein erfundener Baum: von Start aus immer das nächste Notable, dessen
    Thema in ``bevorzugt`` steht, samt Weg — bis ``punkte`` vergeben sind.
    Deterministisch (die Wegsuche geht sortiert vor), also bei jedem Lauf
    dasselbe Bild."""
    from poe_view.services import passive_tree as pt
    passives: dict = {"hashes": []}
    while pt.main_points(tree, passives) < punkte:
        have = pt.allocated(passives)
        kandidaten = [r for r in pt.within_reach(tree, have, max_points=6, class_name=klasse)
                      if r.node.kind == pt.NOTABLE and pt.theme(r.node) in bevorzugt]
        if not kandidaten:
            break
        neu = pt.edit_allocate(tree, passives, kandidaten[0].node.id, klasse)
        if neu is None:
            break
        passives = neu
    return passives


def _passive_tree(win: MainWindow) -> None:
    """Das Fenster "Passive tree", Reiter "Tree" (§4.60.4–6): eine erfundene
    Occultist-Skillung und eine Konfiguration "Max fire res", deren Umbau
    grün/rot im Bild steht — das zeigt, was der offizielle Planer nicht
    kann.

    Die Baumdaten sind GGGs öffentlicher Export; sie werden frisch in den
    Wegwerf-Ordner geladen (§_TMP), nicht aus Peters Datenordner gelesen."""
    from poe_view.services import passive_tree as pt
    from poe_view.services import tree_history as th
    from poe_view.ui.passive_tree_dialog import CONFIG, PassiveTreeDialog
    app = QApplication.instance()
    # Das Fenster lädt die Baumdaten beim Start selbst (Worker-Thread,
    # §api_worker). Erst darauf warten: Zwei gleichzeitige Downloads in
    # denselben Ordner stießen sich an der Zwischendatei (WinError 32).
    # Im Programm kann das nicht passieren, dort lädt nur der Worker.
    bis = time.monotonic() + 60
    while not pt.is_fresh() and time.monotonic() < bis:
        app.processEvents()
        time.sleep(0.1)
    if not pt.is_fresh() and not pt.fetch():
        print("  passive-tree.png übersprungen: GGGs Baumdaten ließen sich nicht laden")
        return
    tree = pt.load(False)
    klasse = "Occultist"
    aktuell = _demo_tree(tree, klasse, 78, (pt.MINIONS, pt.DEFENCE))
    # Sechs Aszendenz-Punkte vom Aszendenz-Start aus (§4.60.8) — sonst
    # stünde im Bild eine leere eigene Insel und "ascendancy 0".
    start = next(n.id for n in tree.nodes.values()
                 if n.ascendancy == klasse and n.kind == pt.START)
    asz, rand = [], [start]
    while rand and len(asz) < 6:
        for b in sorted(tree.nodes[rand.pop(0)].neighbours):
            if tree.nodes[b].ascendancy == klasse and b != start and b not in asz:
                asz.append(b)
                rand.append(b)
    aktuell["hashes"] = sorted(set(aktuell["hashes"]) | set(asz[:6]))
    # Umbau: einen kleinen Ast zurück (3–5 Punkte), dafür die nächsten
    # Notables mit Feuerresistenz — so viel, wie die Punkte hergeben.
    have = pt.allocated(aktuell)
    ast = max((n for n in sorted(have) if tree.nodes[n].kind in (pt.NOTABLE, pt.SMALL)
               and 3 <= len(pt.cut_off(tree, have, n, klasse)) <= 5),
              key=lambda n: len(pt.cut_off(tree, have, n, klasse)))
    umbau = pt.edit_refund(tree, aktuell, ast, klasse)
    while True:
        frei = pt.main_points(tree, aktuell) - pt.main_points(tree, umbau)
        wege = [(len(w), n.id) for n in tree.nodes.values()
                if n.kind == pt.NOTABLE and any("Fire Resistance" in z for z in n.stats)
                for w in [pt.path_to(tree, pt.allocated(umbau), n.id, klasse)]
                if w and len(w) <= frei]
        if not wege:
            break
        umbau = pt.edit_allocate(tree, umbau, min(wege)[1], klasse)
    zeichen: dict = {}
    th.record(zeichen, "Demo Witch", aktuell, level=88, ruthless=False)
    th.save_config(zeichen, "Demo Witch", "Max fire res", umbau, level=88, ruthless=False,
                   source="edited")
    dlg = PassiveTreeDialog("Demo Witch", klasse, zeichen, tree, on_change=lambda: None,
                            parent=win)
    dlg.resize(1100, 760)
    dlg.show()
    dlg.refresh((CONFIG, "Max fire res"))
    dlg.tabs.setCurrentIndex(3)
    for _ in range(5):
        app.processEvents()
    dlg.graph.fit_allocated()
    for _ in range(3):
        app.processEvents()
    path = OUT / "passive-tree.png"
    assert dlg.grab().save(str(path)), "passive-tree.png ließ sich nicht schreiben"
    print(f"  {path.relative_to(OUT.parent.parent)}  ({path.stat().st_size // 1024} KB)")
    dlg.close()


def _lab_board() -> None:
    """Die Bestenliste am Ende eines Lab-Runs (§lab_board): erfundene
    Merciless-Runs, der jüngste auf Platz 2."""
    app = QApplication.instance()
    beginn = datetime(2026, 9, 27, 20, 0)
    dauern = [412, 389, 455, 371, 402, 366, 430, 395, 381, 449, 377, 359]
    runs = []
    for i, sekunden in enumerate(dauern):
        start = beginn + timedelta(minutes=12 * i)
        runs.append(LabRun(started=start, difficulty=MERCILESS, level=75,
                           ended=start + timedelta(seconds=sekunden)))
    letzter = LabRun(started=beginn + timedelta(hours=3), difficulty=MERCILESS, level=75)
    letzter.ended = letzter.started + timedelta(seconds=363)
    runs.append(letzter)
    brett = LabBoard()
    brett.show_run(runs, letzter)
    brett._timer.stop()
    for _ in range(5):
        app.processEvents()
    path = OUT / "lab-board.png"
    assert brett.grab().save(str(path)), "lab-board.png ließ sich nicht schreiben"
    print(f"  {path.relative_to(OUT.parent.parent)}  ({path.stat().st_size // 1024} KB)")
    brett.close()


def _demo_mine() -> "MineMap":
    """Eine erfundene Mine, gebaut wie eine echte (Peters Karte vom
    2026-12-27 als Vorbild): ein Schacht voller Knoten, oben nur kurze
    Abstecher, unten verwinkelte Seitengänge. Raster wie delve_map: STEP
    Punkte je Tiefe, x quer zur Schachtmitte."""
    from poe_view.services.delve_map import STEP, MineMap
    zufall = random.Random(11)
    mine = MineMap()
    mine.cells.update((0, y) for y in range(0, 111 * STEP + 1))
    mine.nodes.update((0, t * STEP) for t in range(1, 112) if t == 111 or zufall.random() < 0.75)

    def gang(tiefe: int, seite: int, schritte: int, hoch: int = 1) -> tuple[int, int]:
        """Rechtwinklig von Knoten zu Knoten, meist nach außen."""
        x, y = 0, tiefe
        mine.nodes.add((0, tiefe * STEP))
        for nr in range(schritte):
            dx, dy = (seite, 0) if nr == 0 or zufall.random() < 0.6 else (0, zufall.choice((-hoch, 1)))
            for n in range(STEP + 1):
                mine.cells.add(((x * STEP + dx * n), (y * STEP + dy * n)))
            x, y = x + dx, y + dy
            mine.nodes.add((x * STEP, y * STEP))
        return x * STEP, y * STEP

    for tiefe, seite, schritte in ((2, 1, 2), (8, 1, 1), (15, 1, 2), (24, -1, 2), (28, 1, 3),
                                   (31, -1, 1), (35, 1, 2), (40, -1, 4), (45, -1, 1), (58, 1, 5),
                                   (61, -1, 2), (63, 1, 6), (71, 1, 7), (74, -1, 6), (81, 1, 4),
                                   (84, -1, 3), (91, 1, 8), (91, -1, 9), (95, -1, 14), (98, 1, 7),
                                   (103, 1, 9), (104, -1, 8), (108, 1, 4)):
        gang(tiefe, seite, schritte)
    mine.here = gang(109, -1, 16)
    return mine


def _delve_window() -> None:
    """Das Delve-Fenster (§4.73) mit einem erfundenen Ausflug: zehn Knoten
    um Tiefe 100 für einen Charakter auf Level 88, Ring und Mini-Karte an.
    Die Ring-Taste meldet sich nicht beim System an (``game_is_foreground``
    gepatcht): Läuft das Spiel gerade vorn, finge sie sonst ``^`` ab."""
    from poe_view.services import delve_log as dl
    from poe_view.services.delve_depth import monster_level
    from poe_view.services.delve_map import MapStore
    from poe_view.ui import delve_window as dw
    from poe_view.ui.game_capture import LEFT_OF_ONE
    app = QApplication.instance()
    dw.game_is_foreground = lambda: False
    beginn = datetime(2026, 12, 21, 20, 0)
    knoten = [("Azurite Cavity, Fungal Caverns", 96, 410, 9.1),
              ("Azurite Vault, Frozen Hollow", 97, 655, 12.4),
              ("Infested Warren, Fungal Caverns", 99, 0, 10.2),
              ("Azurite Cavity, Sulphur Vents", 100, 380, 11.0),
              ("Azurite Fissure, Petrified Forest", 102, 912, 16.8),
              ("Haunted Tomb, Fungal Caverns", 103, 0, 14.1),
              ("Azurite Vault, Sulphur Vents", 104, 702, 13.5),
              ("Smuggler's Stash, Frozen Hollow", 106, 0, 15.9),
              ("Azurite Cavity, Frozen Hollow", 108, 455, 14.4),
              ("The Grand Architect's Temple, Vaal Outpost", 110, 0, 21.7)]
    trip = dl.Trip(beginn, None, [dl.Area(beginn, beginn + timedelta(seconds=40), 34),
                                  dl.Area(beginn + timedelta(seconds=40), None, 83)])
    readings, xp, sulphite, azurite, sekunde, kills = [], [], 5200, 3100, 60, 0
    for i, (name, tiefe, gebracht, mio) in enumerate(knoten):
        at = beginn + timedelta(seconds=sekunde)
        flares = 9 if i % 4 else 7
        readings.append(dl.Reading(at, sulphite, note=f"Azurite {azurite:,} · flares "
                                   f"{flares}/9 · dynamite 3/3"))
        readings.append(dl.Reading(at, None, tiefe, monster_level(tiefe), 190 + 4 * i, name))
        trip.kills.append((at + timedelta(seconds=1), kills))
        dauer = 150 + 17 * (i % 5)
        if mio:                     # die XP des ganzen Knotens, bis zum nächsten Klick
            xp.append(dl.XpGain(at + timedelta(seconds=dauer + 20), mio * 1e6, dauer + 20,
                                monster_level(tiefe), 88, "Demo Ranger"))
        kills += 260 + 40 * (i % 3)
        sulphite -= 190 + 4 * i
        azurite += gebracht or 35 + 13 * i      # kleine Adern am Weg
        sekunde += dauer + 20
    # Beendet: Die Kachel "in the mine" zählt nur beendete Ausflüge.
    trip.ended = beginn + timedelta(seconds=sekunde + 30)
    trip.areas[-1] = trip.areas[-1]._replace(left=trip.ended)
    readings.append(dl.Reading(trip.ended - timedelta(seconds=25), sulphite, note=f"Azurite "
                               f"{azurite:,} · flares 6/9 · dynamite 2/3"))
    data = dl.DelveData([trip], xp, readings)
    mine = _demo_mine()
    karten = MapStore(lambda: "TestAccount#1234", lambda: "Demo League")
    karten._save(mine)
    fenster = dw.DelveWindow(lambda: data, lambda r: None, lambda at, k: None,
                             grab=lambda ganz: None, read=lambda bild, ganz: None,
                             hotkey=LEFT_OF_ONE, character_level=lambda: 88,
                             level_lookup=lambda: (lambda at: 88), maps=karten,
                             league=lambda: "Demo League")     # sonst bleibt die Mini-Karte leer
    fenster.metric_combo.setCurrentText("Depth, with the best range")
    fenster.resize(1400, 760)
    fenster.show()
    for _ in range(5):
        app.processEvents()
    path = OUT / "delve.png"
    assert fenster.grab().save(str(path)), "delve.png ließ sich nicht schreiben"
    print(f"  {path.relative_to(OUT.parent.parent)}  ({path.stat().st_size // 1024} KB)")
    fenster.close()


def main() -> None:
    app = QApplication.instance() or QApplication([])
    win = _build_window()
    win.show()
    print("Screenshots aus erfundenen Daten:")
    _overview(win)
    _item_details(win)
    _priorities(win)
    _mod_album(win)
    _character_history(win)
    _zone_table(win)
    _passive_tree(win)
    _lab_board()
    _delve_window()
    win.worker.stop()
    win.worker.wait(5000)
    app.processEvents()


if __name__ == "__main__":
    main()
