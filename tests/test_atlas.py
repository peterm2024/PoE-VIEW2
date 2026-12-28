"""Tests für den Atlas-Stand (``services/atlas.py``, §4.75): Atlas-Punkte
aus der Client.txt, "done"/"open" je Karte, die gedimmten Platzhalter
für nie betretene Karten und ihre Anzeige in der Zonen-Tabelle.

Gemessen am 2026-12-22 an Peters Client.txt: je Karte genau ein Punkt,
der Atlas im Spiel zeigte dieselbe Zahl fertiger Karten (64/100).
"""

import csv
from datetime import datetime

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QGuiApplication

from poe_view.services import atlas
from poe_view.services.zone_catalog import (MAP, STORY, LeagueStats, LevelStats,
                                            ZoneRecord)
from poe_view.services.zone_watcher import atlas_points
from poe_view.ui.zone_table import (COLUMNS, NUMERIC_SORT_ROLE, ZoneTableDialog,
                                    ZoneTreeModel, export_zones, placeholder_text)

_NAME_COL = COLUMNS.index("Zone")
_ATLAS_COL = COLUMNS.index("Atlas")
_VISITS_COL = COLUMNS.index("Visits")
_TIER_COL = COLUMNS.index("Tier")
_PLAYED_COL = COLUMNS.index("Played at")

COVENS = "Covens"
SSF = "SSF Covens"


def _zeile(zeit: str, text: str) -> str:
    return f"{zeit} 15181671 cffb0658 [INFO Client 18604] : {text}\n"


def _log(tmp_path, zeilen: list[str]):
    pfad = tmp_path / "Client.txt"
    pfad.write_text("".join(zeilen), encoding="utf-8")
    return pfad


def _karte(name: str, *ligen: str, area_id: str | None = None) -> ZoneRecord:
    return ZoneRecord(
        area_id=area_id or "MapWorlds" + name.replace(" ", ""), name=name, category=MAP,
        leagues={liga: LeagueStats(by_level={75: LevelStats(visits=1, entries=1,
                                                            last_seen="2026-12-20T10:00:00")})
                 for liga in ligen})


def _punkt(zone: str, tag: int = 20) -> tuple[datetime, str]:
    return (datetime(2026, 12, tag, 21, 0, 0), zone)


# --- Die Kartenliste ------------------------------------------------------ #

def test_the_list_holds_the_hundred_maps_the_game_counts() -> None:
    """Der Atlas im Spiel zählt 100 Karten (Peters Screenshot,
    2026-12-23). Ein versehentlich gelöschter oder doppelter Name fiele
    hier auf, nicht erst als falsche Zahl in der Tabelle."""
    assert len(atlas.MAPS) == 100
    # Jede Stufe 1–16 kommt vor, keine darüber hinaus.
    assert set(atlas.TIERS.values()) == set(range(1, 17))
    assert {"Academy", "Wasteland", "Vaal Pyramid"} <= atlas.MAPS
    # Sonderknoten der Atlas-Grafik gehören nicht dazu.
    assert not {"Vaal Temple", "Lair of the Hydra", "Citadel",
                "Valdo's Oubliette", "Blighted Lands"} & atlas.MAPS


# --- Die Punkte aus der Client.txt --------------------------------------- #

def test_a_point_belongs_to_the_zone_it_came_in(tmp_path) -> None:
    pfad = _log(tmp_path, [
        _zeile("2026/12/20 21:00:00", "You have entered Academy."),
        _zeile("2026/12/20 21:04:10", "You have received an Atlas Skill Point."),
        _zeile("2026/12/20 21:05:00", "You have entered Backstreet Hideout."),
        _zeile("2026/12/20 21:06:00", "You have entered Siege."),
        _zeile("2026/12/20 21:09:00", "You have received an Atlas Skill Point."),
    ])
    assert atlas_points(pfad) == [(datetime(2026, 12, 20, 21, 4, 10), "Academy"),
                                  (datetime(2026, 12, 20, 21, 9, 0), "Siege")]


def test_points_before_the_season_start_are_left_out(tmp_path) -> None:
    """Die Kartenliste ist die der laufenden Season — ein Punkt aus der
    vorigen gehört zu einem anderen Atlas."""
    pfad = _log(tmp_path, [
        _zeile("2026/10/01 20:00:00", "You have entered Academy."),
        _zeile("2026/10/01 20:03:00", "You have received an Atlas Skill Point."),
        _zeile("2026/12/20 21:00:00", "You have entered Siege."),
        _zeile("2026/12/20 21:03:00", "You have received an Atlas Skill Point."),
    ])
    assert [z for _t, z in atlas_points(pfad, datetime(2026, 11, 13, 20, 0))] == ["Siege"]


def test_respec_points_are_not_atlas_points(tmp_path) -> None:
    """Am 2026-12-21 stand in Peters Log "You have received 2 Atlas
    Passive Respec Points." — eine erste Zählung nahm sie mit."""
    pfad = _log(tmp_path, [
        _zeile("2026/12/21 16:13:00", "You have entered Siege."),
        _zeile("2026/12/21 16:13:16", "You have received 2 Atlas Passive Respec Points."),
    ])
    assert atlas_points(pfad) == []


def test_an_unreadable_log_gives_no_points(tmp_path) -> None:
    assert atlas_points(tmp_path / "fehlt.txt") == []


# --- done / open / Platzhalter ------------------------------------------- #

def test_a_map_with_a_point_is_done_an_entered_one_without_is_open() -> None:
    akademie, saeulen = _karte("Academy", COVENS), _karte("Colonnade", COVENS)
    liste = atlas.annotate([akademie, saeulen], [_punkt("Academy")], lambda _z: COVENS)
    assert akademie.atlas == {COVENS: atlas.DONE}
    assert saeulen.atlas == {COVENS: atlas.OPEN}
    assert not akademie.placeholder and not saeulen.placeholder
    assert atlas.progress(liste, COVENS) == (1, 100)


def test_maps_never_entered_come_as_placeholders() -> None:
    liste = atlas.annotate([_karte("Academy", COVENS)], [_punkt("Academy")],
                           lambda _z: COVENS)
    platzhalter = [r for r in liste if r.placeholder]
    assert len(platzhalter) == 99
    assert all(r.category == MAP and r.atlas == {COVENS: atlas.OPEN}
               and COVENS in r.leagues for r in platzhalter)
    assert all(r.area_id.startswith(atlas.PLACEHOLDER_PREFIX) for r in platzhalter)


def test_without_any_point_there_is_no_atlas_column() -> None:
    """Ohne Punkt ist nicht zu sagen, ob dort gemappt wurde — 99 graue
    Zeilen in einer Liga, die nur gelevelt wurde, wären Rauschen."""
    karte = _karte("Academy", COVENS)
    liste = atlas.annotate([karte], [], lambda _z: COVENS)
    assert liste == [karte] and karte.atlas == {}
    assert atlas.progress(liste, COVENS) is None


def test_each_league_has_its_own_atlas() -> None:
    """Covens und SSF Covens sind zwei Atlanten: Ein Punkt in der einen
    Liga macht die Karte in der anderen nicht fertig, und eine Liga ohne
    Punkt bekommt keine Spalte."""
    akademie = _karte("Academy", COVENS, SSF)
    ligen = {20: COVENS, 21: SSF}
    liste = atlas.annotate([akademie, _karte("Siege", SSF)],
                           [_punkt("Academy", 20), _punkt("Siege", 21)],
                           lambda z: ligen[z.day])
    assert akademie.atlas == {COVENS: atlas.DONE, SSF: atlas.OPEN}
    assert atlas.progress(liste, COVENS) == (1, 100)
    assert atlas.progress(liste, SSF) == (1, 100)
    assert atlas.progress(liste, "Standard") is None


def test_a_map_seen_only_in_another_league_still_gets_a_placeholder() -> None:
    """Siege wurde nur in SSF betreten; in Covens fehlt es — dort steht
    es als Platzhalter, die echte Zeile bleibt die der anderen Liga."""
    belagerung = _karte("Siege", SSF)
    liste = atlas.annotate([_karte("Academy", COVENS), belagerung],
                           [_punkt("Academy")], lambda _z: COVENS)
    platz = next(r for r in liste if r.placeholder and r.name == "Siege")
    assert platz.atlas == {COVENS: atlas.OPEN}
    assert belagerung.atlas == {}


def test_points_outside_the_list_and_non_maps_are_ignored() -> None:
    """Maven's Crucible gibt auch einen Punkt, ist aber keine Atlas-Karte.
    Und eine Story-Zone mit dem Namen einer Karte bleibt, was sie ist."""
    strand = ZoneRecord(area_id="1_1_1", name="Strand", category=STORY,
                        leagues={COVENS: LeagueStats()})
    liste = atlas.annotate([strand, _karte("Academy", COVENS)],
                           [_punkt("The Maven's Crucible"), _punkt("Academy")],
                           lambda _z: COVENS)
    assert strand.atlas == {}
    assert atlas.progress(liste, COVENS) == (1, 100)


def test_points_outside_the_list_are_logged(caplog) -> None:
    """Viele Punkte außerhalb der Liste hießen: Die Liste ist veraltet
    (neue Season, neuer Atlas). Das soll im Log stehen, nicht still
    verschwinden."""
    import logging
    with caplog.at_level(logging.INFO, logger="poe_view.services.atlas"):
        atlas.annotate([_karte("Academy", COVENS)],
                       [_punkt("Academy"), _punkt("Brand New Map")], lambda _z: COVENS)
    assert "1 Punkt(e) außerhalb der Kartenliste" in caplog.text


def test_annotating_again_starts_from_scratch() -> None:
    """Der Dialog lädt bei jedem Zonenwechsel neu; ein Stand von vorhin
    darf nicht stehen bleiben."""
    karte = _karte("Academy", COVENS)
    karte.atlas = {"Alte Liga": atlas.DONE}
    atlas.annotate([karte], [_punkt("Academy")], lambda _z: COVENS)
    assert karte.atlas == {COVENS: atlas.DONE}


# --- Anzeige in der Zonen-Tabelle ---------------------------------------- #

def _tabelle() -> list[ZoneRecord]:
    return atlas.annotate([_karte("Academy", COVENS), _karte("Colonnade", COVENS),
                           ZoneRecord(area_id="HideoutBackstreet", name="Backstreet Hideout",
                                      category="Rest",
                                      leagues={COVENS: LeagueStats(by_level={
                                          1: LevelStats(visits=3, entries=3)})})],
                          [_punkt("Academy")], lambda _z: COVENS)


def _zeile_von(model: ZoneTreeModel, name: str) -> int:
    return next(z for z in range(model.rowCount())
                if model.record_at(z).name == name)


def test_the_atlas_column_says_done_or_open() -> None:
    model = ZoneTreeModel(_tabelle(), league=COVENS)
    text = lambda name: model.data(model.index(_zeile_von(model, name), _ATLAS_COL),
                                   Qt.ItemDataRole.DisplayRole)
    assert text("Academy") == "done"
    assert text("Colonnade") == "open"
    assert text("Backstreet Hideout") == ""
    tipp = model.data(model.index(_zeile_von(model, "Colonnade"), _NAME_COL),
                      Qt.ItemDataRole.ToolTipRole)
    assert "entered, but no atlas point" in tipp


def test_a_placeholder_row_is_dimmed_and_shows_no_numbers() -> None:
    """Peter, 2026-12-23: "als dunkelgraue Zeilen". Leere Zellen statt
    Nullen — "0 Visits" sähe aus wie gemessen."""
    model = ZoneTreeModel(_tabelle(), league=COVENS)
    zeile = _zeile_von(model, "Wasteland")
    anzeige = [model.data(model.index(zeile, s), Qt.ItemDataRole.DisplayRole)
               for s in range(len(COLUMNS))]
    assert anzeige[_NAME_COL] == "Wasteland" and anzeige[_ATLAS_COL] == "open"
    assert anzeige[_VISITS_COL] == ""
    farbe = model.data(model.index(zeile, _VISITS_COL), Qt.ItemDataRole.ForegroundRole)
    assert farbe.color() == placeholder_text(QGuiApplication.palette())
    assert model.data(model.index(zeile, _VISITS_COL), NUMERIC_SORT_ROLE) == -1
    assert model.rowCount(model.index(zeile, 0)) == 0
    # Echte Zeilen behalten ihre normale Schrift.
    echt = _zeile_von(model, "Academy")
    assert model.data(model.index(echt, _VISITS_COL), Qt.ItemDataRole.ForegroundRole) is None


def test_a_placeholder_row_shows_the_tier_from_the_list() -> None:
    """Peter, 2026-12-23: "Der Tier sollte bei den offenen Karten auch
    schon drin stehen." Sortiert wird nach derselben Zahl."""
    model = ZoneTreeModel(_tabelle(), league=COVENS)
    zeile = _zeile_von(model, "Wasteland")
    assert model.data(model.index(zeile, _TIER_COL), Qt.ItemDataRole.DisplayRole) == "15"
    assert model.data(model.index(zeile, _TIER_COL), NUMERIC_SORT_ROLE) == 15


def test_ruthless_leagues_get_no_tier_from_the_list() -> None:
    """Ruthless hat eigene Kartenstufen (poe-verhalten.md: Colonnade dort
    6 statt 5) — lieber keine Zahl als eine falsche."""
    ruthless = "SSF R Covens"
    liste = atlas.annotate([_karte("Academy", ruthless)], [_punkt("Academy")],
                           lambda _z: ruthless)
    model = ZoneTreeModel(liste, league=ruthless)
    zeile = _zeile_von(model, "Wasteland")
    assert model.data(model.index(zeile, _TIER_COL), Qt.ItemDataRole.DisplayRole) == ""
    assert model.data(model.index(zeile, _TIER_COL), NUMERIC_SORT_ROLE) == -1
    assert atlas.tier_of("Wasteland", ruthless) is None
    assert atlas.tier_of("Wasteland", None) is None


def _pen(liga: str, level: int = 79) -> list[ZoneRecord]:
    pen = ZoneRecord(area_id="MapWorldsPen", name="Pen", category=MAP, leagues={
        liga: LeagueStats(by_level={level: LevelStats(visits=1, seconds=291.0)})})
    return atlas.annotate([pen], [_punkt("Pen")], lambda _z: liga)


def test_the_tier_is_the_maps_own_and_played_at_the_one_you_ran() -> None:
    """Peter, 2026-12-28: "Mir ist gerade aufgefallen, dass Pen als T12
    Map zählt, obwohl es eine T11 Map ist" — sein Pen lief auf Level 79.
    Gefiltert und sortiert wird jede Spalte nach ihrer eigenen Zahl."""
    model = ZoneTreeModel(_pen(COVENS), league=COVENS)
    zeile = _zeile_von(model, "Pen")
    assert model.display_text(zeile, _TIER_COL) == "11"
    assert model.display_text(zeile, _PLAYED_COL) == "12"
    assert model.data(model.index(zeile, _TIER_COL), NUMERIC_SORT_ROLE) == 11
    assert model.data(model.index(zeile, _PLAYED_COL), NUMERIC_SORT_ROLE) == 12
    offen = _zeile_von(model, "Wasteland")
    assert model.display_text(offen, _PLAYED_COL) == ""
    assert model.data(model.index(offen, _PLAYED_COL), NUMERIC_SORT_ROLE) == -1


def test_without_a_list_the_tier_stays_the_played_one() -> None:
    """Ruthless und ältere Ligen: Die Kartenliste ist die des laufenden
    Atlas und gälte dort nicht."""
    ruthless = "SSF R Covens"
    model = ZoneTreeModel(_pen(ruthless), league=ruthless)
    zeile = _zeile_von(model, "Pen")
    assert (model.display_text(zeile, _TIER_COL),
            model.display_text(zeile, _PLAYED_COL)) == ("12", "12")

    alt = _pen(COVENS)
    alt[0].leagues["Allflame"] = LeagueStats(by_level={70: LevelStats(visits=1)})
    model = ZoneTreeModel(alt, league="Allflame")
    assert model.display_text(0, _TIER_COL) == "3"
    model.set_league(None)
    assert model.display_text(0, _TIER_COL) == "3–12"


def test_the_csv_has_both_tiers(tmp_path) -> None:
    ziel = tmp_path / "zonen.csv"
    export_zones(str(ziel), _pen(COVENS), league=COVENS)
    with open(ziel, encoding="utf-8-sig", newline="") as datei:
        zeilen = list(csv.DictReader(datei, delimiter=";"))
    pen = next(z for z in zeilen if z["Zone"] == "Pen")
    assert (pen["Tier"], pen["Played at"], pen["Monster level"]) == ("11", "12", "79")


def test_the_count_leaves_placeholders_out_and_shows_the_atlas(qapp) -> None:
    dialog = ZoneTableDialog(_tabelle(), league=COVENS)
    try:
        # 3 echte Zonen; die 98 Platzhalter stehen in der Tabelle, zählen
        # aber nicht als Zonen.
        assert dialog._proxy.rowCount() == 101
        assert dialog._count_label.text() == "3 zones · atlas 1/100"
        dialog._filter_header.filter_edit(_ATLAS_COL).setText("open")
        assert dialog._proxy.rowCount() == 99
        assert dialog._count_label.text().startswith("1 of 3 zones")
    finally:
        dialog.deleteLater()


def test_placeholders_stay_out_of_the_all_leagues_view(qapp) -> None:
    """Über alle Ligen gibt es keinen einen Atlas."""
    dialog = ZoneTableDialog(_tabelle(), league=COVENS)
    try:
        dialog._model.set_league(None)
        dialog._proxy.invalidate()
        assert dialog._proxy.rowCount() == 3
        namen = {dialog._model.record_at(dialog._proxy.mapToSource(
            dialog._proxy.index(z, 0)).row()).name for z in range(3)}
        assert "Wasteland" not in namen
    finally:
        dialog.deleteLater()


def test_the_csv_keeps_its_old_columns_in_place(tmp_path) -> None:
    ziel = tmp_path / "zonen.csv"
    export_zones(str(ziel), _tabelle(), league=COVENS)
    with open(ziel, encoding="utf-8-sig", newline="") as datei:
        zeilen = list(csv.reader(datei, delimiter=";"))
    assert zeilen[0][-3:] == ["Atlas", "Played at", "Last map mods"]
    stand = {z[2]: z[-3] for z in zeilen[1:]}
    # Platzhalter haben keine Stufe und damit keine CSV-Zeile.
    assert stand == {"Academy": "done", "Colonnade": "open", "Backstreet Hideout": ""}
