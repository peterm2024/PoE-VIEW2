"""Der Reiter "Runs": jeder Durchgang einer Karte für sich
(§services/map_runs, §ui/map_runs_tab)."""

import csv
import json
from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton

from poe_view.services import map_mods, map_runs, zone_catalog
from poe_view.services.league_log import UNKNOWN
from poe_view.services.map_runs import MapRun
from poe_view.services.zone_catalog import MAP, LeagueStats, LevelStats, ZoneRecord
from poe_view.services.zone_watcher import KillReading, ZoneStay
from poe_view.ui import map_runs_tab
from poe_view.ui.map_runs_tab import COLUMNS, MapRunsTab
from poe_view.ui.zone_table import ZoneTableDialog

KONTO = "TestAccount#1234"
COVENS, RUTHLESS = "Covens", "Ruthless Covens"
PORT = "MapWorldsPort"
START = datetime(2026, 12, 30, 20, 0)
QUANTITY, RARITY = ("22% increased Quantity of Items found in this Area",
                    "29% increased Rarity of Items found in this Area")


def uhr(minuten: float) -> datetime:
    return START + timedelta(minutes=minuten)


def aufenthalt(von: float, bis: float | None, area_id: str = PORT, seed: str = "77",
               level: int = 81) -> ZoneStay:
    return ZoneStay(uhr(von), None if bis is None else uhr(bis),
                    "Port" if area_id == PORT else area_id, area_id, "1", level, seed)


HIDEOUT = {"area_id": "HideoutSlum", "seed": "1", "level": 60}


# --- Aus der Client.txt ------------------------------------------------------------ #

def test_a_run_is_one_map_over_all_its_entries() -> None:
    """Per Portal ins Hideout und zurück ist derselbe Lauf, dieselbe Karte
    mit anderem Seed ein neuer."""
    stays = [aufenthalt(0, 5), aufenthalt(5, 6, **HIDEOUT), aufenthalt(6, 9),
             aufenthalt(9, 10, **HIDEOUT), aufenthalt(10, None, seed="78")]
    tode = [uhr(1), uhr(5.5), uhr(8), uhr(11)]
    eins, zwei = map_runs.from_log(stays, [], tode, lambda _zeit: COVENS).values()
    assert (eins.at, eins.zone, eins.level, eins.league) == (
        "2026-12-30T20:00:00", "Port", 81, COVENS)
    assert (eins.entries, eins.seconds, eins.deaths) == (2, 480, 2)
    # Der laufende: noch ohne Dauer, der Tod zählt schon.
    assert (zwei.entries, zwei.seconds, zwei.deaths) == (1, 0, 1)


def test_only_maps_with_a_seed_are_runs() -> None:
    stays = [aufenthalt(0, 5, seed=""), aufenthalt(5, 9, area_id="MapSideArea1"),
             aufenthalt(9, 12, area_id="Delve_Main"), aufenthalt(12, 14, **HIDEOUT)]
    assert map_runs.from_log(stays, []) == {}


def test_an_hour_long_entry_is_a_break() -> None:
    lauf, = map_runs.from_log([aufenthalt(0, 61), aufenthalt(61, 65)], []).values()
    assert (lauf.entries, lauf.seconds) == (2, 240)


def test_kills_go_to_the_run_between_two_readings() -> None:
    """Dieselben Abschnitte wie im Katalog: zwei Karten dazwischen zählen
    nicht, und bei jeder Sitzung beginnt es neu."""
    stays = [aufenthalt(0, 5), aufenthalt(5, 10, seed="78"), aufenthalt(10, 15, seed="79")]
    ablesungen = [KillReading(uhr(0.1), 100, 1), KillReading(uhr(5.1), 700, 1),
                  KillReading(uhr(14), 1500, 1), KillReading(uhr(14.8), 1600, 2)]
    laeufe = map_runs.from_log(stays, ablesungen)
    assert [(r.kills, r.kill_seconds) for r in laeufe.values()] == [(600, 294), (0, 0), (0, 0)]


def test_two_readings_in_one_map_add_up() -> None:
    ablesungen = [KillReading(uhr(0), 100, 1), KillReading(uhr(2), 300, 1),
                  KillReading(uhr(4), 350, 1)]
    lauf, = map_runs.from_log([aufenthalt(0, 5)], ablesungen).values()
    assert (lauf.kills, lauf.kill_seconds) == (250, 240)


# --- Speichern ----------------------------------------------------------------------- #

def test_experience_stays_when_the_log_is_read_again() -> None:
    map_runs.add_experience(KONTO, COVENS, PORT, "Port", 81, "77", 1000.4, 60)
    map_runs.add_experience(KONTO, COVENS, PORT, "Port", 81, "77", 500, 30)
    map_runs.add_experience(KONTO, COVENS, PORT, "Port", 81, "78", 7, 1)
    laeufe = map_runs.refresh(KONTO, [aufenthalt(0, 5)], [], (), lambda _zeit: COVENS)
    lauf = next(r for r in laeufe if r.seed == "77")
    assert (lauf.at, lauf.seconds, lauf.xp_base, lauf.xp_seconds) == (
        "2026-12-30T20:00:00", 300, 1500, 90)
    assert map_runs.load(map_runs.path(KONTO)) == laeufe


def test_runs_outlive_a_shortened_log() -> None:
    """Peter löscht die Client.txt vielleicht einmal: Die Läufe bleiben, und
    der, in dem sie abgeschnitten ist, behält seine vollen Zahlen."""
    map_runs.refresh(KONTO, [aufenthalt(0, 5), aufenthalt(6, 9), aufenthalt(9, 12, seed="78"),
                             aufenthalt(13, 14, seed="78")], [])
    laeufe = map_runs.refresh(KONTO, [aufenthalt(13, 14, seed="78"),
                                      aufenthalt(20, 25, seed="79")], [])
    assert [(r.seed, r.seconds) for r in laeufe] == [("77", 480), ("78", 240), ("79", 300)]


def test_an_unchanged_state_is_not_written_again(monkeypatch) -> None:
    map_runs.refresh(KONTO, [aufenthalt(0, 5)], [])
    monkeypatch.setattr(map_runs, "write_json", lambda *_a: pytest.fail("geschrieben"))
    map_runs.refresh(KONTO, [aufenthalt(0, 5)], [])


def test_an_unreadable_file_is_kept_and_the_log_still_shows() -> None:
    datei = map_runs.path(KONTO)
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("{halb", encoding="utf-8")
    assert len(map_runs.refresh(KONTO, [aufenthalt(0, 5)], [])) == 1
    map_runs.add_experience(KONTO, COVENS, PORT, "Port", 81, "77", 1, 1)
    assert datei.read_text(encoding="utf-8") == "{halb"


def test_one_broken_entry_costs_only_itself() -> None:
    map_runs.refresh(KONTO, [aufenthalt(0, 5)], [])
    datei = map_runs.path(KONTO)
    roh = json.loads(datei.read_text(encoding="utf-8"))
    roh["runs"].insert(0, {**roh["runs"][0], "level": "x"})
    datei.write_text(json.dumps(roh), encoding="utf-8")
    assert [r.seed for r in map_runs.load(datei)] == ["77"]


# --- Der Reiter ------------------------------------------------------------------------ #

def lauf(seed: str = "77", **aenderung) -> MapRun:
    werte = dict(at="2026-12-30T20:00:00", area_id=PORT, zone="Port", level=81, seed=seed,
                 league=COVENS, entries=2, seconds=480.0, deaths=1, kills=600,
                 kill_seconds=400.0, xp_base=1_000_000.0, xp_seconds=360.0)
    return MapRun(**{**werte, **aenderung})


LAEUFE = [
    (lauf(), [QUANTITY, RARITY, "19% increased Pack size", "Players cannot inflict Exposure",
              "Monsters deal 107% extra Physical Damage as Fire"]),
    (lauf("78", at="2026-12-30T21:00:00", zone="Pen", level=79, deaths=0,
          kill_seconds=100.0, xp_seconds=60.0),
     ["9% increased Pack size", "Monsters deal 90% extra Physical Damage as Fire"]),
    (lauf("79", at="2026-12-30T22:00:00", zone="Atoll", entries=1, seconds=0.0, deaths=0,
          kills=0, kill_seconds=0.0, xp_base=0.0, xp_seconds=0.0), []),
    (lauf("80", at="2026-12-29T22:00:00", league=RUTHLESS), []),
]


@pytest.fixture
def reiter(qapp):
    tab = MapRunsTab(KONTO)
    tab.set_league(COVENS)
    tab.set_runs(LAEUFE)
    yield tab
    tab.deleteLater()


def spalte(tab, name: str) -> list[str]:
    c = COLUMNS.index(name)
    return [tab._proxy.index(z, c).data() for z in range(tab._proxy.rowCount())]


def filtern(tab, name: str, text: str) -> None:
    tab._header.set_filter_text(COLUMNS.index(name), text)


def test_the_newest_run_of_the_league_is_on_top(reiter) -> None:
    assert spalte(reiter, "Time") == ["2026-12-30 22:00", "2026-12-30 21:00", "2026-12-30 20:00"]
    assert spalte(reiter, "Map") == ["Atoll", "Pen", "Port"]
    assert spalte(reiter, "Tier") == ["14", "12", "14"]
    assert spalte(reiter, "Duration") == ["", "8:00", "8:00"]
    assert spalte(reiter, "Deaths") == ["", "", "1"]
    assert spalte(reiter, "Quantity") == ["", "", "22%"]
    assert spalte(reiter, "Pack size") == ["", "9%", "19%"]
    assert spalte(reiter, "Mods")[2] == ("Players cannot inflict Exposure · "
                                        "Monsters deal 107% extra Physical Damage as Fire")
    assert reiter._count_label.text() == "3 runs · 2 with mods"


def test_a_rate_needs_half_of_the_run(reiter) -> None:
    """Pen: 100 bzw. 60 von 480 Sekunden gemessen. Port: hochgerechnet auf
    den ganzen Lauf."""
    assert spalte(reiter, "Monsters") == ["", "", "720"]
    assert spalte(reiter, "XP/h") == ["", "", "10.0 M"]


def test_the_rate_is_what_the_character_gets_now(reiter) -> None:
    reiter.set_character_level(95)
    assert 0 < float(spalte(reiter, "XP/h")[2].split()[0]) < 9


@pytest.mark.parametrize("name, text, erwartet", [
    ("Mods", "exposure", ["Port"]),
    ("Mods", "extra physical", ["Pen", "Port"]),
    ("Pack size", ">=10", ["Port"]),
    ("Deaths", ">0", ["Port"]),
    ("Map", "=pen", ["Pen"]),
])
def test_column_filters(reiter, name, text, erwartet) -> None:
    filtern(reiter, name, text)
    assert spalte(reiter, "Map") == erwartet
    assert not reiter._filter_bar.isHidden()
    reiter._filter_bar.button.click()
    assert len(spalte(reiter, "Map")) == 3 and reiter._filter_bar.isHidden()


def test_the_search_finds_maps_and_every_mod(reiter) -> None:
    for text, erwartet in (("po exposure", ["Port"]), ("rarity", ["Port"]), ("pen", ["Pen"])):
        reiter._search.setText(text)
        assert spalte(reiter, "Map") == erwartet


def test_columns_sort_by_number_with_empty_cells_last(reiter) -> None:
    reiter._view.sortByColumn(COLUMNS.index("Pack size"), Qt.SortOrder.DescendingOrder)
    assert spalte(reiter, "Map") == ["Port", "Pen", "Atoll"]


def test_a_suggested_mod_finds_every_roll_of_it(reiter) -> None:
    c = COLUMNS.index("Mods")
    vorschlaege = reiter._model.suggestions(c)
    assert vorschlaege == ["Players cannot inflict Exposure", "extra Physical Damage as Fire"]
    filtern(reiter, "Mods", vorschlaege[1])
    assert spalte(reiter, "Map") == ["Pen", "Port"]


def test_the_tooltip_tells_the_same_over_every_column(reiter) -> None:
    def tipps(zeile):
        return {reiter._proxy.index(zeile, c).data(Qt.ItemDataRole.ToolTipRole)
                for c in range(len(COLUMNS))}
    port, = tipps(2)
    assert port.startswith("Port, monster level 81, 2026-12-30 20:00\n\n"
                           "8:00 in 2 entries, 1 death\n\n600 kills counted over 6:40\n\n"
                           "10.00 M XP per hour, measured over 6:00\n\nMap mods:\n")
    assert "  " + QUANTITY in port and "  Players cannot inflict Exposure" in port
    pen, = tipps(1)
    assert "XP measured over only 1:00, too little for a rate" in pen
    atoll, = tipps(0)
    assert atoll == ("Atoll, monster level 81, 2026-12-30 22:00\n\n1 entry\n\n"
                     "No map mods read in this run.")
    reiter.set_league(None)
    assert ", Covens" in next(iter(tipps(0)))


def test_new_runs_keep_the_filter_and_the_selection(reiter) -> None:
    filtern(reiter, "Mods", "extra physical")
    reiter._view.setCurrentIndex(reiter._proxy.index(1, 0))
    reiter.set_runs([*LAEUFE, (lauf("81", at="2026-12-31T10:00:00", zone="Cells"),
                               ["Monsters deal 90% extra Physical Damage as Fire"])])
    assert spalte(reiter, "Map") == ["Cells", "Pen", "Port"]
    assert reiter._view.currentIndex().siblingAtColumn(1).data() == "Port"


def test_the_csv_holds_the_measured_numbers(reiter, tmp_path) -> None:
    filtern(reiter, "Map", "Port")
    ziel = tmp_path / "runs.csv"
    map_runs_tab.export_runs(str(ziel), reiter.visible_rows())
    with open(ziel, encoding="utf-8-sig", newline="") as datei:
        zeile, = csv.DictReader(datei, delimiter=";")
    assert (zeile["League"], zeile["Tier"], zeile["Seconds"], zeile["Kills counted"],
            zeile["Base XP"], zeile["Quantity"], zeile["Atlas drops"]) == (
        COVENS, "14", "480", "600", "1000000", "22", "")
    assert zeile["Mods"] == ("Players cannot inflict Exposure | "
                             "Monsters deal 107% extra Physical Damage as Fire")


# --- Im Zonen-Fenster --------------------------------------------------------------------- #

def _zonen() -> list[ZoneRecord]:
    return [ZoneRecord(PORT, "Port", MAP, {
        liga: LeagueStats(by_level={81: LevelStats(visits=1, seconds=60.0, last_seen=zuletzt)})
        for liga, zuletzt in ((COVENS, "2026-12-30T20:00:00"), (RUTHLESS, "2026-12-29T22:00:00"))})]


@pytest.fixture
def fenster(qapp):
    stand = {"runs": LAEUFE}
    dialog = ZoneTableDialog(_zonen(), league=COVENS, character_level=95, reload=_zonen,
                             runs=lambda: stand["runs"])
    dialog.stand = stand
    yield dialog
    dialog.deleteLater()


def test_both_tabs_follow_the_league_box(fenster) -> None:
    assert [fenster.tabs.tabText(i) for i in range(2)] == ["Zones", "Runs"]
    assert len(spalte(fenster.runs_tab, "Map")) == 3
    fenster._league_combo.setCurrentIndex(fenster._league_combo.findData(RUTHLESS))
    assert spalte(fenster.runs_tab, "Time") == ["2026-12-29 22:00"]
    fenster._league_combo.setCurrentIndex(fenster._league_combo.findData(None))
    assert len(spalte(fenster.runs_tab, "Map")) == 4


def test_the_last_column_takes_the_rest(fenster) -> None:
    fenster.resize(3000, 600)
    fenster.show()
    for reiter, ansicht in enumerate((fenster._view, fenster.runs_tab._view)):
        fenster.tabs.setCurrentIndex(reiter)
        assert ansicht.header().length() == ansicht.viewport().width() > 2500


def test_enter_in_a_field_presses_no_button(fenster) -> None:
    assert not any(k.autoDefault() for k in fenster.findChildren(QPushButton))


def test_refresh_brings_new_runs(fenster) -> None:
    fenster.stand["runs"] = LAEUFE[:1]
    fenster.refresh()
    assert spalte(fenster.runs_tab, "Map") == ["Port"]


def test_the_level_reaches_the_runs(fenster) -> None:
    vorher = spalte(fenster.runs_tab, "XP/h")[2]
    assert vorher != "10.0 M"
    fenster.set_character_level(81)
    assert spalte(fenster.runs_tab, "XP/h")[2] == "10.0 M"


def test_the_zones_tooltip_no_longer_names_mods(fenster) -> None:
    """Sie gehören zum Lauf, nicht zur Zone (Peter, 2026-12-31)."""
    index = fenster._proxy.index(0, 1)
    assert "mods" not in fenster._model.data(fenster._proxy.mapToSource(index),
                                             Qt.ItemDataRole.ToolTipRole)


def test_the_tab_and_its_filters_come_back(fenster) -> None:
    filtern(fenster.runs_tab, "Mods", "exposure")
    fenster.runs_tab._search.setText("port")
    fenster.runs_tab._view.sortByColumn(COLUMNS.index("Rarity"), Qt.SortOrder.AscendingOrder)
    fenster.tabs.setCurrentIndex(1)
    gemerkt = json.loads(json.dumps(fenster.view_state()))
    neu = ZoneTableDialog(_zonen(), league=COVENS, runs=lambda: LAEUFE)
    try:
        neu.apply_view_state(gemerkt)
        assert neu.tabs.currentIndex() == 1
        assert neu.view_state()["runs"] == gemerkt["runs"]
        assert spalte(neu.runs_tab, "Map") == ["Port"]
        assert "from last time" in neu.runs_tab._filter_bar.label.text()
    finally:
        neu.deleteLater()


@pytest.mark.parametrize("unsinn", [None, 5, {"filters": 3, "sort": "x", "search": 1},
                                    {"filters": {"Nope": "x", "Map": 4}, "sort": ["Nope", "asc"]}])
def test_a_broken_state_is_ignored(fenster, unsinn) -> None:
    fenster.apply_view_state({"runs": unsinn, "tab": 7})
    assert len(spalte(fenster.runs_tab, "Map")) == 3 and fenster.tabs.currentIndex() == 0


# --- Verdrahtung ------------------------------------------------------------------------------ #

def _log_zeilen(eintritte) -> str:
    zeilen = []
    for minute, area_id, level, name, seed in eintritte:
        stempel = uhr(minute).strftime("%Y/%m/%d %H:%M:%S")
        zeilen += [f'{stempel} 1 abc [DEBUG Client 1] Generating level {level} '
                   f'area "{area_id}" with seed {seed}',
                   f"{stempel} 1 abc [INFO Client 1] : You have entered {name}."]
    return "\n".join(zeilen) + "\n"


def test_the_window_joins_log_mods_and_pool(qapp, tmp_path) -> None:
    from poe_view.services.mod_knowledge import Knowledge
    from poe_view.ui.main_window import MainWindow
    client = tmp_path / "Client.txt"
    client.write_text(_log_zeilen([(0, PORT, 81, "Port", "77"),
                                   (8, "HideoutSlum", 60, "Backstreet Hideout", "1")]),
                      encoding="utf-8")
    win = MainWindow()
    try:
        win._account_name, win._client_log_path = KONTO, client
        map_mods.remember(map_mods.path(KONTO), map_mods.Reading(
            "2026-12-30T20:01:00", PORT, "Port", 81, "77", COVENS, ["Area ts corrupted"]))
        assert win._load_zone_records() is not None
        (r, mods), = win._runs_with_mods()
        assert (r.seed, r.seconds, mods) == ("77", 480, ["Area ts corrupted"])
        win._mod_knowledge = Knowledge({}, map_mods=("Monsters Poison on Hit",))
        assert win._runs_with_mods()[0][1] == ["Area is Corrupted"]
        win._open_zone_table()
        dialog = win._zone_table_dialog
        dialog._league_combo.setCurrentIndex(dialog._league_combo.findData(None))
        assert spalte(dialog.runs_tab, "Mods") == ["Area is Corrupted"]
        dialog.close()
    finally:
        win.worker.stop()
        win.worker.wait(5000)


@pytest.mark.parametrize("wer, monster", [("WitchOfPeter", "600"), ("PeterM", "")])
def test_the_last_map_before_quitting_gets_its_monsters(qapp, tmp_path, wer, monster) -> None:
    """Abgelesen wird sie erst nach der nächsten Anmeldung. Nennt die
    Client.txt dazwischen einen anderen Charakter, bleibt sie leer."""
    from poe_view.ui.main_window import MainWindow

    def zeile(minute, text):
        return f"{uhr(minute).strftime('%Y/%m/%d %H:%M:%S')} 1 abc [INFO Client 1] {text}\n"
    client = tmp_path / "Client.txt"
    client.write_text(
        _log_zeilen([(0, PORT, 81, "Port", "77")])
        + zeile(0, ": You have killed 1.000 monsters.")
        + zeile(1, ": WitchOfPeter (Chieftain) is now level 90")
        + _log_zeilen([(8, "HideoutSlum", 60, "Backstreet Hideout", "1")])
        + zeile(100, "Async connecting to fra.login.pathofexile.com:20488")
        + zeile(101, f": {wer} (Chieftain) is now level 91")
        + _log_zeilen([(102, PORT, 81, "Port", "78")])
        + zeile(102.1, ": You have killed 1.600 monsters."), encoding="utf-8")
    win = MainWindow()
    try:
        win._account_name, win._client_log_path = KONTO, client
        records = {r.area_id: r for r in win._load_zone_records()}
        tab = MapRunsTab()
        tab.set_runs(win._runs_with_mods())
        assert spalte(tab, "Monsters") == ["", monster]
        assert records[PORT].stats(None).kills == int(monster or 0)
    finally:
        win.worker.stop()
        win.worker.wait(5000)


@pytest.mark.parametrize("zweiter_seed, erwartet", [("77", [("77", 5_000_000, 600)]), ("78", [])])
def test_a_publication_credits_its_run(qapp, monkeypatch, zweiter_seed, erwartet) -> None:
    """Zwei Eintritte in einem Abschnitt: derselbe Durchgang bekommt alles,
    bei zweien ließe es sich nicht teilen."""
    from poe_view.ui import main_window
    from tests.test_main_window_helpers import _betritt, _KennungsWatcher
    mono = [10_000.0]
    monkeypatch.setattr(main_window.time, "monotonic", lambda: mono[0])
    monkeypatch.setattr(main_window.time, "time", lambda: 1_790_000_000.0 + mono[0])
    win = main_window.MainWindow()
    win._account_name = KONTO
    try:
        win._on_character_snapshot("WitchOfPeter", 79, 1_000_000)
        win._zone_watcher = _KennungsWatcher()

        def betritt(name, area_id, level, seed, dauer):
            win._zone_watcher.last_area_level, win._zone_watcher.last_area_seed = level, seed
            _betritt(win, name, area_id, seed)
            mono[0] += dauer
        mono[0] += 30
        betritt("Port", PORT, 75, "77", 300)
        betritt("Backstreet Hideout", "HideoutSlum", 60, "1", 20)
        betritt("Port", PORT, 75, zweiter_seed, 300)
        betritt("Backstreet Hideout", "HideoutSlum", 60, "1", 2)
        win._on_character_snapshot("WitchOfPeter", 79, 6_000_000)
        assert [(r.seed, r.xp_base, r.xp_seconds)
                for r in map_runs.load(map_runs.path(KONTO))] == erwartet
        # Der Katalog zählt beides, dort geht es um die Karte.
        katalog = zone_catalog.load(zone_catalog.catalog_path(KONTO))
        assert katalog[PORT].stats(UNKNOWN).by_level[75].xp_seconds == 600
    finally:
        win.worker.stop()
        win.worker.wait(5000)
