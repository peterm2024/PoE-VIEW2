"""Tests für den Zonen-Katalog (``services/zone_catalog.py``).

Die Kennungen in diesen Tests sind echte aus Peters Client.txt — das ist
der Punkt: Die Einteilung wurde an 381 vorkommenden Gebieten ausgezählt,
nicht an erdachten Mustern.
"""

from datetime import datetime, timedelta

import json

import pytest

from poe_view.services import zone_catalog as zk
from poe_view.services.league_log import UNKNOWN
from poe_view.services.zone_watcher import ZoneStay


def stay(area_id: str, name: str = "Zone", level: int = 68,
         minute: int = 0, seed: str = "", minutes: int = 5) -> ZoneStay:
    return ZoneStay(entered=datetime(2026, 9, 26, 12, minute),
                    left=datetime(2026, 9, 26, 12, minute) + timedelta(minutes=minutes),
                    name=name, area_id=area_id, instance="1", level=level,
                    seed=seed)


@pytest.mark.parametrize("area_id,gruppe", [
    ("1_2_5", zk.STORY),
    ("1_SideArea5_3_2", zk.STORY),
    ("2_7_2b", zk.STORY),
    ("MapWorldsChateau", zk.MAP),
    ("Delve_Main", zk.DELVE),
    ("MapSideArea4_2", zk.SIDE_AREA),
    ("MapSideAreaIceForest", zk.SIDE_AREA),
    ("3_Labyrinth_boss_2", zk.LABYRINTH),
    ("EndGame_Labyrinth_trials_spikes", zk.LABYRINTH),
    ("SanctumCellar", zk.SPECIAL),
    ("AbyssLeagueBoss2", zk.SPECIAL),
    ("HideoutSlum", zk.REST),
    ("2_8_town", zk.REST),
    ("HeistHub", zk.REST),
    ("KalguuranSettlersLeague", zk.REST),
    ("ChayulaLeague", zk.REST),
])
def test_categories_match_the_area_ids_seen_in_the_real_log(area_id, gruppe) -> None:
    assert zk.categorise(area_id) == gruppe


def test_a_new_rest_area_applies_to_zones_already_in_the_catalog(tmp_path) -> None:
    """Das Monastery (``ChayulaLeague``) stand bis 2026-12-12 als
    ``Special`` im gespeicherten Katalog. Als Ruhezone nachgetragen, muss
    es beim nächsten Laden dort stehen — ohne den Katalog zu verwerfen."""
    pfad = tmp_path / "katalog.json"
    pfad.write_text('{"version": %d, "zones": [{"area_id": "ChayulaLeague", '
                    '"name": "Monastery of the Keepers", "category": "Special", '
                    '"leagues": {"X": {"levels": {"1": {"visits": 3}}}}}]}' % zk.VERSION,
                    encoding="utf-8")
    eintrag = zk.load(pfad)["ChayulaLeague"]
    assert eintrag.category == zk.REST
    assert eintrag.stats("X").visits == 3


def test_the_labyrinth_wins_over_the_story_pattern() -> None:
    """``1_Labyrinth_OH_branch`` sieht aus wie Akt 1, ist aber
    Endspiel-Inhalt — mit 82 Kennungen die drittgrößte Gruppe in Peters
    Log. Die Reihenfolge der Prüfungen in ``categorise`` ist die
    Aussage."""
    assert zk.categorise("1_Labyrinth_OH_branch") == zk.LABYRINTH
    assert zk.categorise("1_4_3_3") == zk.STORY


def test_a_side_area_is_not_a_map() -> None:
    """Peter, 2026-09-26: "MapSideArea sind keine eigenen Maps, das sind
    meistens Vaal-Side-Areas." Unter ``Map`` verfälschten sie die
    Karten-Liste mit neun Einträgen, die keine Karte sind."""
    assert zk.categorise("MapSideAreaIceValley") == zk.SIDE_AREA
    assert zk.categorise("MapWorldsAtoll") == zk.MAP


def test_the_map_tier_comes_from_the_lowest_level_seen() -> None:
    """Peter: "Hier zählt natürlich nur die niedrigmöglichste Tier der
    Map." Tier 1 ist Level 68, Tier 16 ist 83."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsAtoll", "Atoll", 77),
                             stay("MapWorldsAtoll", "Atoll", 70, minute=10)])
    assert records["MapWorldsAtoll"].tier() == 3           # 70 - 67

    zk.merge_stays(records, [stay("2_9_1", "The Blood Aqueduct", 61)])
    assert records["2_9_1"].tier() is None                 # keine Karte

    # Der Fall, der die Gegenprobe zunaechst durchgelassen hat: ein
    # Gebiet, dessen Level MITTEN im Tier-Bereich liegt, das aber keine
    # Karte ist. Peters Labyrinth steht auf 68 — ohne die
    # Kategorie-Pruefung stuende dort "T1".
    zk.merge_stays(records, [stay("3_Labyrinth_boss_2", "Aspirant's Trial", 68)])
    assert records["3_Labyrinth_boss_2"].category == zk.LABYRINTH
    assert records["3_Labyrinth_boss_2"].tier() is None
    assert zk.map_tier_from_level(68) == 1                 # der Level allein schon


def test_levels_outside_the_tier_range_have_no_tier() -> None:
    """Story-Gebiete, Delve-Tiefen und Hideouts tragen einen Level, aber
    keine Tier — eine ausgerechnete wäre erfunden."""
    assert zk.map_tier_from_level(68) == 1
    assert zk.map_tier_from_level(83) == 16
    assert zk.map_tier_from_level(84) == 17
    assert zk.map_tier_from_level(85) is None
    assert zk.map_tier_from_level(60) is None
    assert zk.map_tier_from_level(0) is None


def test_an_unknown_id_becomes_special_rather_than_disappearing() -> None:
    """Eine neue Liga bringt neue Kennungen. Sie sollen in der Tabelle
    auftauchen, nicht stillschweigend fehlen."""
    assert zk.categorise("SomeNewLeagueMechanic2027") == zk.SPECIAL
    assert zk.categorise("") == zk.SPECIAL


def test_a_zone_collects_every_level_it_was_ever_seen_with() -> None:
    """Innerhalb EINER Season sammelt ein Gebiet trotzdem mehrere Level:
    ``Delve_Main`` wandert mit der Tiefe. Ohne Season-Historie landet
    alles unter ``UNKNOWN``."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("Delve_Main", "Azurite Mine", 70),
                             stay("Delve_Main", "Azurite Mine", 77, minute=10)])

    eintrag = records["Delve_Main"]
    assert eintrag.stats(UNKNOWN).levels == {70, 77}
    assert eintrag.level_text() == "70–77"
    assert eintrag.max_level() == 77
    assert eintrag.stats(None).visits == 2


def test_the_same_zone_in_two_leagues_stays_apart() -> None:
    """Der Grund fuer die Liga-Trennung (Peter, 2026-09-26): Der Atlas
    baut sich mit jeder Season um, Atoll stand vorher auf 70 und in
    Allflame auf 77. Zusammengeworfen ergaebe das die Spanne "70–77",
    die es nie gab. Und Peters zweiter Punkt liegt darunter: Die Ligen
    EINER Season unterscheiden sich im Inhalt."""
    def liga_von(zeit):
        return "SSF Ruthless (earlier)" if zeit < datetime(2026, 7, 24)             else "SSF R Allflame"

    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [
        ZoneStay(entered=datetime(2026, 7, 1, 12, 0),
                 left=datetime(2026, 7, 1, 12, 5), name="Atoll",
                 area_id="MapWorldsAtoll", instance="1", level=70),
        ZoneStay(entered=datetime(2026, 9, 1, 12, 0),
                 left=datetime(2026, 9, 1, 12, 5), name="Atoll",
                 area_id="MapWorldsAtoll", instance="2", level=77),
    ], liga_von)

    eintrag = records["MapWorldsAtoll"]
    assert eintrag.level_text("SSF Ruthless (earlier)") == "70"
    assert eintrag.level_text("SSF R Allflame") == "77"
    assert eintrag.level_text(None) == "70–77"
    assert eintrag.tier("SSF R Allflame") == 10          # 77 - 67
    assert eintrag.seen_in("SSF R Allflame")
    assert not eintrag.seen_in("Allflame")


def test_a_stay_without_a_league_lands_in_unknown() -> None:
    """Ohne zuordenbaren Charakter wissen wir die Liga nicht.
    ``UNKNOWN`` ist ehrlicher als ein geratener Name — und als Auswahl
    in der Tabelle sichtbar."""
    records: dict[str, zk.ZoneRecord] = {}

    zk.merge_stays(records, [
        ZoneStay(entered=datetime(2026, 5, 1, 12, 0),
                 left=datetime(2026, 5, 1, 12, 5), name="Atoll",
                 area_id="MapWorldsAtoll", instance="1", level=70)],
        lambda zeit: "")

    assert set(records["MapWorldsAtoll"].leagues) == {UNKNOWN}


def test_deaths_and_dwell_time_land_in_the_right_zone() -> None:
    """Peter, 2026-09-26: "Wir koennten hier auch die Tode in eine Spalte
    nehmen und auch die durchschnittliche Dauer der Zone." Die Tode
    stehen mit Zeitstempel in derselben Client.txt; zugeordnet wird, in
    welchen Aufenthalt sie fallen."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [
        ZoneStay(entered=datetime(2026, 9, 26, 12, 0),
                 left=datetime(2026, 9, 26, 12, 10), name="Atoll",
                 area_id="MapWorldsAtoll", instance="1", level=77),
        ZoneStay(entered=datetime(2026, 9, 26, 12, 10),
                 left=datetime(2026, 9, 26, 12, 12), name="Hideout",
                 area_id="HideoutSlum", instance="2", level=60),
        ZoneStay(entered=datetime(2026, 9, 26, 12, 12),
                 left=datetime(2026, 9, 26, 12, 32), name="Atoll",
                 area_id="MapWorldsAtoll", instance="3", level=77),
    ], None, [datetime(2026, 9, 26, 12, 5),      # im ersten Atoll
              datetime(2026, 9, 26, 12, 20),     # im zweiten Atoll
              datetime(2026, 9, 26, 12, 25)])    # auch dort

    atoll = records["MapWorldsAtoll"].stats(None)
    assert atoll.deaths == 3
    assert atoll.visits == 2
    assert atoll.seconds == 600 + 1200
    assert atoll.average_seconds == 900          # 15 min im Schnitt
    assert records["HideoutSlum"].stats(None).deaths == 0


def test_a_running_stay_gets_no_deaths_and_no_time() -> None:
    """Der letzte Aufenthalt der Datei laeuft noch: Er ist nach oben
    offen, ein Tod danach gehoerte zur naechsten Zone, und eine Dauer
    von 0 s duerfte den Schnitt nicht druecken."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [
        ZoneStay(entered=datetime(2026, 9, 26, 12, 0), left=None, name="Atoll",
                 area_id="MapWorldsAtoll", instance="1", level=77)],
        None, [datetime(2026, 9, 26, 12, 5)])

    zahlen = records["MapWorldsAtoll"].stats(None)
    assert zahlen.deaths == 0
    assert zahlen.seconds == 0
    assert zahlen.average_seconds == 0


def test_a_single_level_is_shown_without_a_range() -> None:
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsCells", "Cells", 68)])
    assert records["MapWorldsCells"].level_text() == "68"


def test_a_stay_without_an_area_id_is_skipped() -> None:
    """Ohne Kennung (Log ohne DEBUG-Zeilen) ließe sich weder die Gruppe
    bestimmen noch die Zone beim nächsten Mal wiedererkennen."""
    records: dict[str, zk.ZoneRecord] = {}
    assert zk.merge_stays(records, [stay("", "Somewhere")]) == 0
    assert records == {}


def test_the_newest_display_name_wins() -> None:
    """Hideouts lassen sich umbenennen, die Sprache lässt sich
    umstellen. Die Kennung bleibt, der Name folgt."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("HideoutSlum", "Backstreet Hideout", 60),
                             stay("HideoutSlum", "Mein Versteck", 60, minute=10)])
    assert records["HideoutSlum"].name == "Mein Versteck"


def test_a_saved_catalog_comes_back_unchanged(tmp_path) -> None:
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsAtoll", "Atoll", 70),
                             stay("MapWorldsAtoll", "Atoll", 77, minute=10),
                             stay("2_8_town", "The Sarn Encampment", 60)])
    pfad = tmp_path / "zones.json"
    zk.save(pfad, records)

    zurueck = zk.load(pfad)
    assert set(zurueck) == {"MapWorldsAtoll", "2_8_town"}
    assert zurueck["MapWorldsAtoll"].stats(UNKNOWN).levels == {70, 77}
    assert zurueck["MapWorldsAtoll"].stats(None).visits == 2
    assert zurueck["2_8_town"].category == zk.REST


def test_a_broken_file_yields_an_empty_catalog_instead_of_an_exception(tmp_path) -> None:
    """Der Katalog lässt sich aus der Client.txt jederzeit neu aufbauen —
    ein Programm, das deswegen nicht mehr startet, wäre der größere
    Verlust."""
    pfad = tmp_path / "zones.json"
    pfad.write_text("{kein json", encoding="utf-8")
    assert zk.load(pfad) == {}
    pfad.write_text('{"version": 99, "zones": []}', encoding="utf-8")
    assert zk.load(pfad) == {}


def test_the_catalog_path_follows_the_patched_app_data_dir(tmp_path) -> None:
    """Sonst schriebe ein Testlauf in Peters echten
    ``%LOCALAPPDATA%\\PoE-VIEW2`` (CLAUDE.md, "Tests")."""
    from poe_view import config
    assert zk.catalog_path("Gandol#4338").parent == config.APP_DATA_DIR
    assert zk.catalog_path("Gandol#4338").name == "zone-catalog-Gandol#4338.json"
    assert zk.catalog_path("a/b\\c").name == "zone-catalog-a_b_c.json"


def _log(tmp_path, zeilen: list[str]):
    pfad = tmp_path / "Client.txt"
    pfad.write_text("\n".join(zeilen), encoding="utf-8")
    return pfad


def _eintritt(zeit: str, level: int, area: str, name: str,
              seed: str = "1") -> list[str]:
    return [
        f"2026/09/26 {zeit} 123 abc [DEBUG Client 1] Client-Safe Instance ID = 1",
        f'2026/09/26 {zeit} 123 abc [DEBUG Client 1] Generating level {level} '
        f'area "{area}" with seed {seed}',
        f"2026/09/26 {zeit} 123 abc [INFO Client 1] : You have entered {name}.",
    ]


def test_refresh_reads_the_log_saves_and_survives_a_truncated_log(tmp_path) -> None:
    """Der eigentliche Zweck des Katalogs: PoE kürzt die Client.txt
    irgendwann, der Katalog behält trotzdem, was einmal gesehen wurde."""
    # Jedes Log endet mit einer Rückkehr ins Hideout: Der jeweils letzte
    # Aufenthalt läuft noch und wird erst gezählt, wenn er vorbei ist
    # (§refresh_from_log).
    pfad = _log(tmp_path, [*_eintritt("12:00:00", 68, "MapWorldsCells", "Cells"),
                           *_eintritt("12:10:00", 60, "HideoutSlum", "Hideout"),
                           *_eintritt("12:20:00", 77, "MapWorldsAtoll", "Atoll"),
                           *_eintritt("12:25:00", 60, "HideoutSlum", "Hideout")])

    records = zk.refresh_from_log(pfad, "TestAccount#1234")
    assert set(records) == {"MapWorldsCells", "HideoutSlum", "MapWorldsAtoll"}
    assert zk.catalog_path("TestAccount#1234").exists()

    gekuerzt = _log(tmp_path, [*_eintritt("12:30:00", 81, "MapWorldsPit", "Pit"),
                               *_eintritt("12:40:00", 60, "HideoutSlum", "Hideout")])
    danach = zk.refresh_from_log(gekuerzt, "TestAccount#1234")
    assert set(danach) == {"MapWorldsCells", "HideoutSlum", "MapWorldsAtoll",
                           "MapWorldsPit"}


def test_a_second_run_over_the_same_log_does_not_count_visits_twice(tmp_path) -> None:
    """Der Katalog wird bei jedem Öffnen der Tabelle aufgefrischt. Ohne
    Grenze stünde nach dem dritten Blick die dreifache Besuchszahl da."""
    pfad = _log(tmp_path, [*_eintritt("12:00:00", 68, "MapWorldsCells", "Cells"),
                           *_eintritt("12:10:00", 68, "MapWorldsCells", "Cells"),
                           *_eintritt("12:20:00", 60, "HideoutSlum", "Hideout")])

    zuerst = zk.refresh_from_log(pfad, "TestAccount#1234")
    nochmal = zk.refresh_from_log(pfad, "TestAccount#1234")

    assert zuerst["MapWorldsCells"].stats(None).visits == 2
    assert nochmal["MapWorldsCells"].stats(None).visits == 2


# --- Zahlen je Gebietslevel (VERSION 4, Peter 2026-09-27) --------------- #

def test_visits_are_counted_under_their_own_level() -> None:
    """Der Befund, der diese Ebene noetig gemacht hat: Peters Karten sind
    nummerierte Items ("Map (Tier 4)") mit dem Text "Travel to a Map of
    this tier or lower" — der Gebietslevel kommt vom Item, nicht von der
    Zone. Bazaar lief dreimal auf 71 und dreimal auf 72."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsBazaar", "Bazaar", 71, m)
                             for m in (0, 10, 20)]
                   + [stay("MapWorldsBazaar", "Bazaar", 72, m)
                      for m in (30, 40)])

    zahlen = records["MapWorldsBazaar"].stats(UNKNOWN)
    assert {lv: w.visits for lv, w in zahlen.by_level.items()} == {71: 3, 72: 2}
    assert zahlen.visits == 5                     # die Summe bleibt richtig
    assert zahlen.levels == {71, 72}


def test_deaths_and_seconds_stay_with_their_level() -> None:
    """Gepoolt waere nicht mehr zu sehen, auf welcher Stufe gestorben
    wurde — genau das war Peters Anlass."""
    records: dict[str, zk.ZoneRecord] = {}
    tod = datetime(2026, 9, 26, 12, 2)
    zk.merge_stays(records, [stay("MapWorldsBazaar", "Bazaar", 71, 0),
                             stay("MapWorldsBazaar", "Bazaar", 72, 30)],
                   deaths=[tod])

    zahlen = records["MapWorldsBazaar"].stats(UNKNOWN)
    assert zahlen.by_level[71].deaths == 1
    assert zahlen.by_level[72].deaths == 0
    assert zahlen.deaths == 1
    assert zahlen.by_level[71].average_seconds == 300      # 5 Minuten


def test_a_stay_without_a_level_is_not_lost() -> None:
    """Die Zeile "Generating level N area" ist ein DEBUG-Eintrag; fehlt
    sie, gibt es trotzdem einen Besuch zu zaehlen. Er landet unter
    ``NO_LEVEL`` und bleibt aus jeder Level-Anzeige heraus."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsBazaar", "Bazaar", 0, 0)])

    zahlen = records["MapWorldsBazaar"].stats(UNKNOWN)
    assert zahlen.by_level[zk.NO_LEVEL].visits == 1
    assert zahlen.visits == 1
    assert zahlen.levels == set()                 # kein erfundener Level


def test_the_per_level_numbers_survive_a_save_and_load(tmp_path) -> None:
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsBazaar", "Bazaar", 71, 0),
                             stay("MapWorldsBazaar", "Bazaar", 72, 30),
                             stay("MapWorldsBazaar", "Bazaar", 72, 40)])
    pfad = tmp_path / "zonen.json"
    zk.save(pfad, records)

    zurueck = zk.load(pfad)
    zahlen = zurueck["MapWorldsBazaar"].stats(UNKNOWN)
    assert {lv: w.visits for lv, w in zahlen.by_level.items()} == {71: 1, 72: 2}
    assert zahlen.by_level[72].last_seen == "2026-09-26T12:40:00"


def test_a_catalogue_of_another_version_is_discarded_even_if_it_parses(
        tmp_path) -> None:
    """VERSION 3 fuehrte nur eine Summe je Liga; wie sie sich auf die
    Stufen verteilt, steht dort nicht. Statt sie zu erfinden, faengt der
    Katalog leer an — ``refresh_from_log`` liest die Client.txt dann von
    vorn und weiss es genau.

    Geprueft wird das mit einem Rumpf, der sich SEHR WOHL lesen liesse.
    Die erste Fassung dieses Tests nahm eine echte v3-Datei, und die ist
    unter v4-Regeln ohnehin unlesbar ( "levels" ist dort eine Liste,
    hier ein Objekt) — sie wurde also auch ohne Versionspruefung
    verworfen, und der Test bestand aus dem falschen Grund. Aufgefallen
    ist das erst in der Gegenprobe."""
    gueltiger_rumpf = ('"zones": [{"area_id": "MapWorldsBazaar", "name": '
                       '"Bazaar", "category": "Map", "leagues": {"X": '
                       '{"levels": {"71": {"visits": 6}}}}}]')
    passend = tmp_path / "passend.json"
    passend.write_text('{"version": %d, %s}' % (zk.VERSION, gueltiger_rumpf),
                       encoding="utf-8")
    assert zk.load(passend)["MapWorldsBazaar"].stats("X").visits == 6

    fremd = tmp_path / "fremd.json"
    fremd.write_text('{"version": 3, %s}' % gueltiger_rumpf, encoding="utf-8")
    assert zk.load(fremd) == {}


def test_the_tier_column_spans_what_actually_occurred() -> None:
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsBazaar", "Bazaar", 71, 0),
                             stay("MapWorldsBazaar", "Bazaar", 72, 30)])
    eintrag = records["MapWorldsBazaar"]

    assert eintrag.tier_text(UNKNOWN) == "4–5"
    assert eintrag.tier(UNKNOWN) == 4              # Sortierung: die niedrigste
    zk.merge_stays(records, [stay("1_5_3b", "The Ruined Square", 44, 0)])
    assert records["1_5_3b"].tier_text(UNKNOWN) == ""      # Story hat keine


# --- Karten statt Eintritte (VERSION 5, Peter 2026-10-01) --------------- #
# "wird hier jeder Besuch gezählt (auch Händlerbesuche) oder die gesamte
# Map?" — an seinem Log 1.130 Eintritte für 359 Karten.

def test_returning_to_the_same_map_is_one_visit_but_several_entries() -> None:
    """Map, Händler, zurück, Händler, zurück: eine Karte, drei Eintritte.
    Die Zeit addiert sich, der Schnitt gilt je Karte."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsPort", "Port", 70, m, seed="711400918")
                             for m in (0, 10, 20)])
    zahlen = records["MapWorldsPort"].stats(None)
    assert zahlen.visits == 1
    assert zahlen.entries == 3
    assert zahlen.seconds == 15 * 60
    assert zahlen.average_seconds == 15 * 60


def test_a_new_seed_is_a_new_map() -> None:
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsPort", "Port", 70, 0, seed="111"),
                             stay("MapWorldsPort", "Port", 70, 10, seed="111"),
                             stay("MapWorldsPort", "Port", 70, 20, seed="222")])
    zahlen = records["MapWorldsPort"].stats(None)
    assert (zahlen.visits, zahlen.entries) == (2, 3)
    assert zahlen.average_seconds == 15 * 60 / 2


@pytest.mark.parametrize("seed", ["1", ""])
def test_fixed_or_missing_seeds_count_every_entry(seed) -> None:
    """Hideout und Städte stehen immer auf Seed 1 — jede Rückkehr ist
    ein eigener Aufenthalt. Ohne Seed bleibt es beim alten Zählen."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("HideoutSlum", "Hideout", 60, m, seed=seed)
                             for m in (0, 10, 20)])
    zahlen = records["HideoutSlum"].stats(None)
    assert (zahlen.visits, zahlen.entries) == (3, 3)


def test_a_map_counts_as_timed_once_even_if_only_a_later_entry_was_measurable() -> None:
    """Der erste Eintritt ist zu lang (Feierabend in der offenen Instanz,
    §MAX_DWELL_S), der zweite gemessen: eine Karte mit Dauer, nicht
    null und nicht zwei."""
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsPort", "Port", 70, 0, seed="9", minutes=120),
                             stay("MapWorldsPort", "Port", 70, 10, seed="9", minutes=4),
                             stay("MapWorldsPort", "Port", 70, 20, seed="9", minutes=6)])
    zahlen = records["MapWorldsPort"].stats(None)
    assert zahlen.timed_visits == 1
    assert zahlen.average_seconds == 10 * 60


def test_entries_are_summed_across_leagues() -> None:
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsPort", "Port", 70, 0, seed="5"),
                             stay("MapWorldsPort", "Port", 70, 10, seed="5")],
                   league_of=lambda zeit: "A")
    zk.merge_stays(records, [stay("MapWorldsPort", "Port", 70, 30, seed="6")],
                   league_of=lambda zeit: "B")
    gesamt = records["MapWorldsPort"].stats(None)
    assert (gesamt.visits, gesamt.entries) == (2, 3)


def test_a_map_spanning_two_refreshes_is_counted_once(tmp_path) -> None:
    """Der Katalog arbeitet die Client.txt in Stücken ein. Läuft dieselbe
    Karte über die Grenze, muss er sich ihren Seed gemerkt haben —
    sonst zählte jedes Öffnen der Tabelle mitten im Lauf eine Karte
    mehr."""
    zeilen = [*_eintritt("12:00:00", 70, "MapWorldsPort", "Port", "4242"),
              *_eintritt("12:05:00", 60, "HideoutSlum", "Hideout")]
    pfad = _log(tmp_path, zeilen)
    zk.refresh_from_log(pfad, "TestAccount#1234")
    zeilen += [*_eintritt("12:07:00", 70, "MapWorldsPort", "Port", "4242"),
               *_eintritt("12:12:00", 60, "HideoutSlum", "Hideout")]
    pfad = _log(tmp_path, zeilen)
    records = zk.refresh_from_log(pfad, "TestAccount#1234")
    zahlen = records["MapWorldsPort"].stats(None)
    assert (zahlen.visits, zahlen.entries) == (1, 2)
    assert zahlen.average_seconds == 10 * 60


def test_the_running_stay_is_counted_only_once_it_ended_with_its_time(tmp_path) -> None:
    """Der Fehler, der dabei auffiel: Wer die Tabelle mitten in einer
    Map öffnete, bekam sie mit 0 Sekunden eingetragen — und weil sie
    danach vor der Grenze lag, nie korrigiert."""
    zeilen = [*_eintritt("12:00:00", 60, "HideoutSlum", "Hideout"),
              *_eintritt("12:01:00", 70, "MapWorldsPort", "Port", "77")]
    pfad = _log(tmp_path, zeilen)
    mitten = zk.refresh_from_log(pfad, "TestAccount#1234")
    assert "MapWorldsPort" not in mitten
    zeilen += _eintritt("12:09:00", 60, "HideoutSlum", "Hideout")
    pfad = _log(tmp_path, zeilen)
    danach = zk.refresh_from_log(pfad, "TestAccount#1234")
    zahlen = danach["MapWorldsPort"].stats(None)
    assert zahlen.visits == 1
    assert zahlen.seconds == 8 * 60


def test_seed_memory_survives_save_and_load(tmp_path) -> None:
    records: dict[str, zk.ZoneRecord] = {}
    zk.merge_stays(records, [stay("MapWorldsPort", "Port", 70, 0, seed="31"),
                             stay("MapWorldsPort", "Port", 70, 10, seed="31")])
    pfad = tmp_path / "katalog.json"
    zk.save(pfad, records)
    geladen = zk.load(pfad)
    stufe = geladen["MapWorldsPort"].leagues[UNKNOWN].by_level[70]
    assert (stufe.visits, stufe.entries) == (1, 2)
    assert stufe.last_seed == "31" and stufe.last_seed_timed
    zk.merge_stays(geladen, [stay("MapWorldsPort", "Port", 70, 20, seed="31")])
    assert geladen["MapWorldsPort"].stats(None).visits == 1


def test_a_version_4_catalog_is_rebuilt_instead_of_reinterpreted(tmp_path) -> None:
    """Version-4-Zahlen zählen Eintritte als Besuche; als Karten gelesen
    wären sie dreimal zu hoch. Verworfen und neu aufgebaut."""
    pfad = tmp_path / "alt.json"
    pfad.write_text(json.dumps({"version": 4, "zones": [
        {"area_id": "MapWorldsPort", "name": "Port", "category": "Map",
         "leagues": {"A": {"levels": {"70": {"visits": 72}}}}}]}),
        encoding="utf-8")
    assert zk.load(pfad) == {}



# --- Monster je Karte aus /kills (§attribute_kills) --------------------- #
# Peter, 2026-10-03: "Wir können jetzt für die Zones auch eine
# Monsters-Spalte einführen."

from poe_view.services.zone_watcher import KillReading  # noqa: E402


def _zeit(minute: int, sekunde: int = 0) -> datetime:
    return datetime(2026, 9, 26, 12, minute, sekunde)


def _ablesung(minute: int, total: int, sekunde: int = 0, session: int = 1) -> KillReading:
    return KillReading(_zeit(minute, sekunde), total, session)


def _karte(area_id: str, von: int, bis: int, seed: str, level: int = 77,
           von_s: int = 0, bis_s: int = 0) -> ZoneStay:
    return ZoneStay(entered=_zeit(von, von_s), left=_zeit(bis, bis_s), name=area_id,
                    area_id=area_id, instance="1", level=level, seed=seed)


def _hideout(von: int, bis: int, von_s: int = 0, bis_s: int = 0) -> ZoneStay:
    return ZoneStay(entered=_zeit(von, von_s), left=_zeit(bis, bis_s), name="Hideout",
                    area_id="HideoutSlum", instance="1", level=60, seed="1")


def _katalog(stays) -> dict:
    records: dict = {}
    zk.merge_stays(records, stays)
    return records


def test_two_readings_in_the_same_map_count_for_that_map() -> None:
    """Peters 01:04 und 01:19 in der Haunted Mansion — beide Ablesungen in
    derselben Karte. Die erste Fassung (über die eigene Mitschrift)
    ordnete das keiner Zone zu."""
    stays = [_karte("MapWorldsAtoll", 0, 20, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(1, 1000), _ablesung(16, 1600)])
    stufe = records["MapWorldsAtoll"].stats(UNKNOWN).by_level[77]
    assert stufe.kills == 600
    assert stufe.kill_seconds == 15 * 60
    assert stufe.kills_per_minute == 40


def test_the_reminder_routine_counts_the_previous_map_and_drops_the_first_seconds() -> None:
    """Ablesung ein paar Sekunden nach dem Betreten jeder neuen Karte: Der
    Abschnitt enthält die ganze vorige Karte samt Hideout-Gängen und zehn
    Sekunden der neuen — die fallen weg, statt ihn zu verwerfen."""
    stays = [_karte("MapWorldsAtoll", 0, 6, "222"), _hideout(6, 7),
             _karte("MapWorldsAtoll", 7, 10, "222"), _hideout(10, 11),
             _karte("MapWorldsCells", 11, 20, "333", level=68)]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 1000, sekunde=10),
                                        _ablesung(11, 1700, sekunde=10)])
    atoll = records["MapWorldsAtoll"].stats(UNKNOWN).by_level[77]
    assert atoll.kills == 700
    assert atoll.kill_seconds == 9 * 60 - 10      # 6 + 3 Minuten, ab der Ablesung
    assert records["MapWorldsCells"].stats(UNKNOWN).by_level[68].kills == 0


def test_two_maps_between_readings_cannot_be_split_and_count_for_neither() -> None:
    stays = [_karte("MapWorldsAtoll", 0, 6, "222"), _hideout(6, 7),
             _karte("MapWorldsCells", 7, 12, "333", level=68)]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0), _ablesung(13, 900)])
    assert records["MapWorldsAtoll"].stats(UNKNOWN).kills == 0
    assert records["MapWorldsCells"].stats(UNKNOWN).kills == 0


def test_the_same_map_twice_with_another_seed_is_two_maps() -> None:
    stays = [_karte("MapWorldsAtoll", 0, 6, "222"), _hideout(6, 7),
             _karte("MapWorldsAtoll", 7, 12, "999")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0), _ablesung(13, 900)])
    assert records["MapWorldsAtoll"].stats(UNKNOWN).kills == 0


def _ueber_die_anmeldung(kills: int = 1600, same_player=lambda _von, _bis: True,
                         stays=None) -> tuple[int, dict]:
    """Die letzte Karte des Abends, abgelesen in der ersten des nächsten."""
    stays = stays or [_karte("MapWorldsAtoll", 0, 10, "222"), _hideout(10, 40),
                      _karte("MapWorldsCells", 40, 50, "333", level=68)]
    ablesungen = [_ablesung(0, 1000, sekunde=10, session=1),
                  _ablesung(40, kills, sekunde=10, session=2)]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, ablesungen, same_player=same_player)
    kills_je_lauf = zk.kills_by_map(stays, ablesungen, same_player)
    gezaehlt = sum(r.stats(UNKNOWN).kills + r.stats(UNKNOWN).run_kills for r in records.values())
    assert gezaehlt == sum(k for k, _s in kills_je_lauf.values())    # beide Reiter gleich
    return gezaehlt, kills_je_lauf


def test_the_last_map_of_an_evening_counts_across_the_login() -> None:
    """Peter, 2026-12-31: "da gibt es Maps ohne Kills ... sessionübergreifend,
    das müsste aus der Client.txt doch eindeutig heraus sichtbar sein"."""
    kills, je_lauf = _ueber_die_anmeldung()
    assert kills == 600 and je_lauf == {("MapWorldsAtoll", 77, "222"): (600, 590.0)}


@pytest.mark.parametrize("aenderung", [
    {"same_player": None},
    {"same_player": lambda _von, _bis: False},      # ein anderer spielte dazwischen
    {"kills": 11000},                               # sein Zähler: über 1000 je Minute
    {"kills": 1000},                                # nichts dazugekommen
    {"stays": [_karte("MapWorldsAtoll", 0, 10, "222"), _karte("MapWorldsCells", 10, 15, "333"),
               _karte("MapWorldsCells", 40, 50, "444")]},
    # Eine Serie zählte innerhalb einer Anmeldung, hier nicht.
    {"stays": [_karte(zk.AQUEDUCT_ID, 0, 10, "222"), _karte(zk.AQUEDUCT_ID, 10, 15, "333")]},
    {"stays": [_karte("1_Labyrinth_OH_branch", 0, 10, "222"), _hideout(10, 40)]},
])
def test_across_a_login_only_the_clear_case_counts(aenderung) -> None:
    assert _ueber_die_anmeldung(**aenderung) == (0, {})


def test_an_older_catalog_gets_these_kills_once(monkeypatch) -> None:
    """Was vor ``kills_until`` liegt, wird genau einmal nachgetragen, und
    nur die Abschnitte über eine Anmeldung."""
    stays = [_karte("MapWorldsAtoll", 0, 10, "222"), _hideout(10, 40),
             _karte("MapWorldsCells", 40, 50, "333", level=68)]
    ablesungen = [_ablesung(0, 1000, sekunde=10, session=1),
                  _ablesung(40, 1600, sekunde=10, session=2), _ablesung(49, 1700, session=2)]

    def auffrischen(same_player):
        records = zk.refresh_from_log(None, "TestAccount#1234", None, [], stays, ablesungen,
                                      same_player)
        return [records[k].stats(UNKNOWN).kills for k in ("MapWorldsAtoll", "MapWorldsCells")]

    assert auffrischen(None) == [0, 100]
    # Eine XP-Buchung dazwischen darf das Nachtragen nicht als erledigt melden.
    zk.add_experience("TestAccount#1234", UNKNOWN, "MapWorldsAtoll", "Atoll", 77, 1, 1)
    assert auffrischen(lambda _von, _bis: True) == [600, 100]
    zk.add_experience("TestAccount#1234", UNKNOWN, "MapWorldsAtoll", "Atoll", 77, 1, 1)
    assert auffrischen(lambda _von, _bis: True) == [600, 100]


def test_a_falling_counter_is_skipped() -> None:
    stays = [_karte("MapWorldsAtoll", 0, 20, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(1, 5000), _ablesung(16, 1600)])
    assert records["MapWorldsAtoll"].stats(UNKNOWN).kill_seconds == 0


def test_a_break_in_the_map_keeps_the_pace_out() -> None:
    """Underground Sea in Peters Log: 11 Kills/min über 2,8 Stunden — eine
    Pause, kein Spiel. Dieselbe Grenze wie für die Durchschnittszeit."""
    stays = [ZoneStay(entered=datetime(2026, 9, 26, 10, 0), left=datetime(2026, 9, 26, 12, 0),
                      name="Sea", area_id="MapWorldsUndergroundSea", instance="1",
                      level=73, seed="5")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [
        KillReading(datetime(2026, 9, 26, 10, 1), 0, 1),
        KillReading(datetime(2026, 9, 26, 11, 59), 1800, 1)])
    assert records["MapWorldsUndergroundSea"].stats(UNKNOWN).kills == 0


def test_already_counted_readings_are_not_counted_again() -> None:
    stays = [_karte("MapWorldsAtoll", 0, 20, "222")]
    records = _katalog(stays)
    ablesungen = [_ablesung(1, 1000), _ablesung(16, 1600)]
    bis = zk.attribute_kills(records, stays, ablesungen)
    assert bis == "2026-09-26T12:16:00"
    zk.attribute_kills(records, stays, ablesungen, since=bis)
    assert records["MapWorldsAtoll"].stats(UNKNOWN).kills == 600


def test_monsters_per_visit_is_the_pace_times_the_average_time() -> None:
    stufe = zk.LevelStats(seconds=1200, timed_visits=2, kills=300, kill_seconds=300)
    assert stufe.kills_per_minute == 60
    assert stufe.monsters_per_visit == 600


def test_kills_survive_saving_and_loading(tmp_path) -> None:
    stays = [_karte("MapWorldsAtoll", 0, 20, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(1, 1000), _ablesung(16, 1600)])
    pfad = tmp_path / "katalog.json"
    zk.save(pfad, records, "2026-09-26T12:16:00")
    wieder = zk.load(pfad)
    stufe = wieder["MapWorldsAtoll"].stats(UNKNOWN).by_level[77]
    assert (stufe.kills, stufe.kill_seconds) == (600, 900)
    assert zk._load_kills_state(pfad)[0] == "2026-09-26T12:16:00"


def _kills_zeile(zeit: str, total: str) -> str:
    return f"2026/09/26 {zeit} 123 abc [INFO Client 1] : You have killed {total} monsters."


def test_refresh_counts_kills_once_even_when_called_again(tmp_path) -> None:
    pfad = _log(tmp_path, [*_eintritt("12:00:00", 77, "MapWorldsAtoll", "Atoll", seed="222"),
                           _kills_zeile("12:00:20", "1.000"),
                           _kills_zeile("12:09:20", "1.540"),
                           *_eintritt("12:10:00", 60, "HideoutSlum", "Hideout")])
    zk.refresh_from_log(pfad, "TestAccount#1234")
    records = zk.refresh_from_log(pfad, "TestAccount#1234")
    stufe = records["MapWorldsAtoll"].stats(UNKNOWN).by_level[77]
    assert stufe.kills == 540
    assert stufe.kill_seconds == 9 * 60


def test_kills_add_up_over_all_leagues() -> None:
    eintrag = zk.ZoneRecord("MapWorldsAtoll", "Atoll", zk.MAP, leagues={
        "Mirage": zk.LeagueStats(by_level={70: zk.LevelStats(kills=100, kill_seconds=60)}),
        "Allflame": zk.LeagueStats(by_level={70: zk.LevelStats(kills=200, kill_seconds=120)})})
    gesamt = eintrag.stats(None)
    assert (gesamt.kills, gesamt.kill_seconds) == (300, 180)



# --- XP je Stufe, vor der Strafe (§add_experience) ---------------------- #

def test_experience_is_added_to_its_level_and_kept_on_disk() -> None:
    zk.add_experience("TestAccount#1234", "Allflame", "MapWorldsAtoll", "Atoll", 77,
                      3_000_000, 600)
    zk.add_experience("TestAccount#1234", "Allflame", "MapWorldsAtoll", "Atoll", 77,
                      1_000_000, 300)
    records = zk.load(zk.catalog_path("TestAccount#1234"))
    stufe = records["MapWorldsAtoll"].stats("Allflame").by_level[77]
    assert (stufe.xp_base, stufe.xp_seconds) == (4_000_000, 900)
    assert stufe.base_xp_per_hour == 16_000_000


def test_adding_experience_keeps_the_kills_marker(tmp_path) -> None:
    pfad = zk.catalog_path("TestAccount#1234")
    stays = [stay("MapWorldsAtoll", seed="2")]
    records: dict = {}
    zk.merge_stays(records, stays)
    zk.save(pfad, records, "2026-09-26T12:16:00")
    zk.add_experience("TestAccount#1234", UNKNOWN, "MapWorldsAtoll", "Atoll", 68, 1, 1)
    assert zk._load_kills_state(pfad)[0] == "2026-09-26T12:16:00"


def test_experience_adds_up_over_all_leagues() -> None:
    eintrag = zk.ZoneRecord("MapWorldsAtoll", "Atoll", zk.MAP, leagues={
        "Mirage": zk.LeagueStats(by_level={70: zk.LevelStats(xp_base=100, xp_seconds=60)}),
        "Allflame": zk.LeagueStats(by_level={70: zk.LevelStats(xp_base=200, xp_seconds=120)})})
    gesamt = eintrag.stats(None).by_level[70]
    assert (gesamt.xp_base, gesamt.xp_seconds) == (300, 180)


# --- Speedruns: Labyrinth und Delve als Serie (§_attribute_series) ------ #

def _ort(area_id: str, von: int, bis: int, level: int, seed: str = "1",
         von_s: int = 0, bis_s: int = 0) -> ZoneStay:
    return ZoneStay(entered=_zeit(von, von_s), left=_zeit(bis, bis_s), name=area_id,
                    area_id=area_id, instance="1", level=level, seed=seed)


_PLAZA = "Labyrinth_Airlock"
_KAMMER_A = "3_Labyrinth_C_branch_bottleneck_2"
_KAMMER_B = "3_Labyrinth_OH_branch_door"
_IZARO = "3_Labyrinth_boss_2"


def test_series_of_knows_the_lab_the_mine_and_their_start() -> None:
    assert zk.series_of(_PLAZA, 83) == zk.LABYRINTH
    assert zk.series_of(_KAMMER_A, 83) == zk.LABYRINTH
    assert zk.series_of("Delve_Main", 34) == zk.DELVE
    assert zk.series_of("Delve_Main", 65) == zk.DELVE
    assert zk.series_of("2_9_1", 61) == zk.AQUEDUCT
    assert not zk.is_series_start("2_9_1", 61)      # kämpfen kann man dort gleich
    assert zk.series_of("MapWorldsAtoll", 77) is None
    assert zk.series_of("HideoutSlum", 60) is None
    assert zk.is_series_start(_PLAZA, 83)
    assert zk.is_series_start("Delve_Main", 34)
    assert not zk.is_series_start("Delve_Main", 65)
    assert not zk.is_series_start(_KAMMER_A, 83)
    assert not zk.is_series_start("HideoutSlum", 60)


def test_a_lab_speedrun_counts_per_run_on_its_own_row_and_leaves_the_chambers_empty() -> None:
    """Peter: "Dort einmal den /kills starten lassen und sobald eine andere
    Gegner-Instanz geöffnet wird … die kills auf die Anzahl der Lab-Runs
    aufteilen. Die einzelnen Kammern ignorieren wir dabei." Zwei Runs,
    abgelesen in der Plaza und in den ersten Sekunden der Map danach."""
    stays = [_ort(_PLAZA, 0, 1, 83),
             _ort(_KAMMER_A, 1, 3, 83, "a"), _ort(_KAMMER_B, 3, 5, 83, "b"),
             _ort(_IZARO, 5, 7, 83, "c"), _hideout(7, 8),
             _ort(_PLAZA, 8, 9, 83),
             _ort(_KAMMER_A, 9, 11, 83, "d"), _ort(_IZARO, 11, 13, 83, "e"),
             _hideout(13, 14), _karte("MapWorldsAtoll", 14, 20, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 1000, sekunde=20),
                                        _ablesung(14, 1500, sekunde=10)])
    assert records[_PLAZA].stats(UNKNOWN).runs == 0
    lab = records[zk.LAB_RUNS_ID]
    assert (lab.name, lab.category) == ("Labyrinth runs", zk.LABYRINTH)
    stufe = lab.stats(UNKNOWN).by_level[83]
    assert (stufe.runs, stufe.run_kills, stufe.visits) == (2, 500, 2)
    assert stufe.monsters_estimate == 250
    assert stufe.last_seen == "2026-09-26T12:09:00"     # Verlassen der zweiten Plaza
    for kammer in (_KAMMER_A, _KAMMER_B, _IZARO):
        assert not records[kammer].stats(UNKNOWN).monsters_measured
    assert records["MapWorldsAtoll"].stats(UNKNOWN).kills == 0


def test_a_death_in_the_lab_back_to_the_plaza_is_a_run_of_its_own() -> None:
    stays = [_ort(_PLAZA, 0, 1, 83), _ort(_KAMMER_A, 1, 3, 83, "a"),
             _ort(_PLAZA, 3, 4, 83),
             _ort(_KAMMER_A, 4, 6, 83, "b"), _ort(_IZARO, 6, 8, 83, "c"),
             _karte("MapWorldsAtoll", 8, 20, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0, sekunde=20),
                                        _ablesung(8, 300, sekunde=10)])
    assert records[zk.LAB_RUNS_ID].stats(UNKNOWN).runs == 2


def test_a_run_with_a_single_chamber_is_still_a_run_not_chamber_kills() -> None:
    """Code-Prüfung 2026-12-19: Ablesung in der Plaza, Tod nach zwei
    Minuten in der ersten Kammer, raus, Ablesung in den ersten Sekunden
    der Map. Mit nur EINER Kampfzone im Abschnitt lief das am Lab vorbei
    und schrieb die Kills der Kammer gut."""
    stays = [_ort(_PLAZA, 0, 1, 83), _ort(_KAMMER_A, 1, 3, 83, "a"),
             _hideout(3, 4), _karte("MapWorldsAtoll", 4, 20, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0, sekunde=20),
                                        _ablesung(4, 120, sekunde=10)])
    assert not records[_KAMMER_A].stats(UNKNOWN).monsters_measured
    stufe = records[zk.LAB_RUNS_ID].stats(UNKNOWN).by_level[83]
    assert (stufe.runs, stufe.run_kills) == (1, 120)


def test_without_the_speedrun_tick_a_reading_per_chamber_still_counts_for_it() -> None:
    """Ohne Häkchen gongt jede Kammer (README: "Untick it to be reminded in
    every chamber"): Ablesung beim Betreten, die nächste in der folgenden
    Kammer. Das ist eine Kammer-Messung und darf nicht in "Labyrinth runs"
    verschwinden — Peters Katalog hat 23 solche Kammern."""
    stays = [_ort(_PLAZA, 0, 1, 83), _ort(_KAMMER_A, 1, 3, 83, "a", bis_s=0),
             _ort(_KAMMER_B, 3, 6, 83, "b")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(1, 0, sekunde=5),
                                        _ablesung(3, 90, sekunde=5)])
    assert records[_KAMMER_A].stats(UNKNOWN).kills == 90
    assert zk.LAB_RUNS_ID not in records


def test_delve_nodes_share_the_kills_evenly_at_their_depth() -> None:
    stays = [_ort("Delve_Main", 0, 1, 34, "base1"),
             _ort("Delve_Main", 1, 3, 64, "n1"), _ort("Delve_Main", 3, 5, 65, "n2"),
             _ort("Delve_Main", 5, 6, 34, "base2"),
             _ort("Delve_Main", 6, 8, 65, "n3"),
             _hideout(8, 9), _karte("MapWorldsAtoll", 9, 20, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0, sekunde=20),
                                        _ablesung(9, 900, sekunde=10)])
    tiefen = records["Delve_Main"].stats(UNKNOWN).by_level
    assert (tiefen[64].runs, tiefen[64].run_kills) == (1, 300)
    assert (tiefen[65].runs, tiefen[65].run_kills) == (2, 600)
    assert tiefen[34].runs == 0
    assert records["Delve_Main"].stats(UNKNOWN).monsters_estimate == 300


def test_blood_aqueduct_runs_share_the_kills_evenly() -> None:
    """Abgelesen im ersten Aqueduct und in der ersten Map danach."""
    stays = [_ort("2_9_1", 0, 4, 61, "a"), _hideout(4, 5), _ort("2_9_1", 5, 8, 61, "b"),
             _hideout(8, 9), _ort("2_9_1", 9, 12, 61, "c"),
             _hideout(12, 13), _karte("MapWorldsAtoll", 13, 20, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0, sekunde=10),
                                        _ablesung(13, 1500, sekunde=10)])
    stufe = records["2_9_1"].stats(UNKNOWN).by_level[61]
    assert (stufe.runs, stufe.run_kills, stufe.monsters_estimate) == (3, 1500, 500)
    assert records["MapWorldsAtoll"].stats(UNKNOWN).kills == 0


def test_lab_and_a_map_in_one_reading_still_count_for_nothing() -> None:
    """Ohne Ablesung in der Plaza steckt die vorige Map mit drin — wie
    bisher lässt sich das nicht aufteilen."""
    stays = [_karte("MapWorldsAtoll", 0, 5, "222"), _ort(_PLAZA, 5, 6, 83),
             _ort(_KAMMER_A, 6, 8, 83, "a"), _ort(_IZARO, 8, 10, 83, "b"),
             _karte("MapWorldsCells", 10, 20, "333", level=68)]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0, sekunde=20),
                                        _ablesung(10, 900, sekunde=10)])
    assert zk.LAB_RUNS_ID not in records
    assert records["MapWorldsAtoll"].stats(UNKNOWN).kills == 0


def test_lab_and_delve_in_one_reading_are_no_series() -> None:
    stays = [_ort(_PLAZA, 0, 1, 83), _ort(_KAMMER_A, 1, 3, 83, "a"),
             _ort(_IZARO, 3, 5, 83, "b"), _ort("Delve_Main", 5, 6, 34, "base"),
             _ort("Delve_Main", 6, 8, 64, "n1"), _karte("MapWorldsAtoll", 8, 20, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0, sekunde=20),
                                        _ablesung(8, 900, sekunde=10)])
    assert zk.LAB_RUNS_ID not in records
    assert records["Delve_Main"].stats(UNKNOWN).runs == 0


def test_runs_survive_saving_and_loading(tmp_path) -> None:
    records = {"Delve_Main": zk.ZoneRecord("Delve_Main", "Azurite Mine", zk.DELVE)}
    stufe = records["Delve_Main"].leagues.setdefault("Covens", zk.LeagueStats()).at(65)
    stufe.run_kills, stufe.runs = 450.5, 3
    pfad = tmp_path / "zones.json"
    zk.save(pfad, records)
    wieder = zk.load(pfad)["Delve_Main"].stats("Covens").by_level[65]
    assert (wieder.run_kills, wieder.runs) == (450.5, 3)
    assert zk.load(pfad)["Delve_Main"].stats(None).runs == 3


def test_whole_runs_win_over_the_pace_estimate() -> None:
    stufe = zk.LevelStats(seconds=600, timed_visits=1, kills=600, kill_seconds=600,
                          run_kills=900, runs=3)
    assert stufe.monsters_per_visit == 600
    assert stufe.monsters_estimate == 300
    assert zk.LevelStats().monsters_measured is False
    assert zk.LevelStats(runs=1).monsters_measured is True


def test_merciless_and_eternal_runs_stay_apart_though_the_plaza_is_33_for_both() -> None:
    """Die Plaza steht bei jeder Lab-Stufe auf 33 (an Peters Log: April
    Eternal, Dezember Merciless). Gezählt wird bei der Stufe der Kammern."""
    stays = [_ort(_PLAZA, 0, 1, 33), _ort(_KAMMER_A, 1, 3, 68, "a"),
             _ort(_IZARO, 3, 5, 68, "b"), _hideout(5, 6),
             _karte("MapWorldsAtoll", 6, 10, "222"),
             _ort(_PLAZA, 10, 11, 33), _ort("EndGame_Labyrinth_OH_straight", 11, 13, 75, "c"),
             _ort("EndGame_Labyrinth_boss_2_end", 13, 15, 75, "d"),
             _karte("MapWorldsCells", 15, 20, "333", level=68)]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0, sekunde=20),
                                        _ablesung(6, 300, sekunde=10),
                                        _ablesung(10, 700, sekunde=20),
                                        _ablesung(15, 1500, sekunde=10)])
    stufen = records[zk.LAB_RUNS_ID].stats(UNKNOWN).by_level
    assert {lv: (w.runs, w.run_kills) for lv, w in stufen.items()} == {68: (1, 300), 75: (1, 800)}


def test_the_lab_runs_row_survives_loading_with_its_group(tmp_path) -> None:
    stays = [_ort(_PLAZA, 0, 1, 33), _ort(_KAMMER_A, 1, 3, 68, "a"),
             _ort(_IZARO, 3, 5, 68, "b"), _karte("MapWorldsAtoll", 5, 10, "222")]
    records = _katalog(stays)
    zk.attribute_kills(records, stays, [_ablesung(0, 0, sekunde=20), _ablesung(5, 300, sekunde=10)])
    pfad = tmp_path / "zones.json"
    zk.save(pfad, records)
    wieder = zk.load(pfad)[zk.LAB_RUNS_ID]
    assert wieder.category == zk.LABYRINTH
    assert wieder.stats(None).runs == 1
