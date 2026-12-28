"""Karten-Mods vom Bildschirm (§map_mods).

Peter, 2026-12-28: "Wenn die Map dann die Infos rechts oben anzeigt,
können wir das zur Zone-Info hinzufügen." Die Lagen stammen aus seinem
Bild (2560×1440), gelesen mit der Texterkennung von Windows.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage

from poe_view.services import map_mods, zone_catalog
from poe_view.services.league_log import UNKNOWN
from poe_view.services.map_mods import Reading
from poe_view.services.text_recognition import Word
from poe_view.services.zone_catalog import MAP, LeagueStats, LevelStats, ZoneRecord
from poe_view.ui import main_window
from poe_view.ui.zone_table import ZoneTreeModel, export_zones

BREITE = 1008
COVENS = "Covens"

MODS = ["MONSTERS POISON ON HIT", "MONSTERS ARE HEXPROOF",
        "32% INCREASED ATLAS DROPS IN THIS AREA",
        "16% INCREASED QUANTITY OF ITEMS FOUND IN THIS AREA",
        "18% INCREASED RARITY OF ITEMS FOUND IN THIS AREA", "12% INCREASED PACK SIZE"]


def _zeile(text: str, mitte: float, rand: float) -> list[Word]:
    """Eine Zeile, die ``rand`` Pixel vor dem rechten Rand endet."""
    worte, x = [], BREITE - rand
    for wort in reversed(text.split()):
        x -= 11 * len(wort)
        worte.append(Word(wort, x, mitte - 9, 11 * len(wort), 18))
        x -= 8
    return worte


def _bild(mods: list[str] = MODS) -> list[Word]:
    """Was die Texterkennung auf Peters Bild fand, samt Umgebung."""
    worte = (_zeile("DRAGO", 38, 0) + _zeile("EZOMYTE AXE", 77, 4)
             + _zeile("Covens League", 142, 21) + _zeile("TIGER H", 158, 11)
             + _zeile("Map Complete", 269, 21))
    for i, mod in enumerate(mods):
        worte += _zeile(mod, 351 + 27 * i, 7 + i % 3)
    return worte + _zeile("Explore the Atlas of Worlds", 574, 231)


def test_it_finds_the_mods_and_nothing_else() -> None:
    assert map_mods.lines(_bild(), BREITE) == [m.capitalize() for m in MODS]


def test_a_white_map_still_shows_the_atlas_bonus() -> None:
    """Peters weiße Marshes: nur der Quantity-Bonus des Atlas."""
    bonus = "16% INCREASED QUANTITY OF ITEMS FOUND IN THIS AREA"
    assert map_mods.lines(_bild([bonus]), BREITE) == [bonus.capitalize()]


@pytest.mark.parametrize("anker", [m for m in MODS if "%" in m])
def test_any_reward_line_is_enough_to_find_the_block(anker) -> None:
    """Ohne vier Bonusziele fehlt der Quantity-Bonus, Mods hat die Karte
    trotzdem."""
    mods = ["MONSTERS POISON ON HIT", anker]
    assert map_mods.lines(_bild(mods), BREITE) == [m.capitalize() for m in mods]


def test_nothing_on_screen_gives_nothing() -> None:
    """Auch dann nicht, wenn einmal ein Item-Schild genau am selben Rand
    endet."""
    assert map_mods.lines(_bild([]), BREITE) == []
    assert map_mods.lines(_bild([]) + _zeile("HIGHBORN STAFF", 400, 8), BREITE) == []


def test_an_item_label_beside_or_below_the_panel_does_not_join_in() -> None:
    worte = _bild() + [Word("HARMONIC", 300, 477, 90, 18)]          # neben "Pack size"
    worte += _zeile("CORAL AMULET", 351 + 27 * 6 + 14, 8)            # falscher Abstand
    assert map_mods.lines(worte, BREITE) == [m.capitalize() for m in MODS]


@pytest.mark.parametrize("rand", [0, 4, 11, 21])
def test_a_line_at_another_edge_does_not_join_in(rand) -> None:
    """Genau im Zeilenabstand, aber am Rand der Schilder und Gebietsinfo."""
    worte = _bild() + _zeile("MAP COMPLETE", 351 - 27, rand)
    worte += _zeile("CORAL AMULET", 351 + 27 * 6, rand)
    assert map_mods.lines(worte, BREITE) == [m.capitalize() for m in MODS]


@pytest.mark.parametrize("hoehe", [1080, 1440, 2160])
def test_reading_scales_with_the_game_window(qapp, hoehe) -> None:
    """Die Erkennung bekommt das Bild immer gleich groß und doppelt so groß
    wie bei 1440 Zeilen; erst da las sie "12% increased" richtig."""
    teil = map_mods.area(hoehe * 16 // 9, hoehe)
    assert teil.right() + 1 == hoehe * 16 // 9 and teil.top() == 0
    bild = QImage(teil.width(), teil.height(), QImage.Format.Format_RGB32)
    gesehen = []

    def erkennen(gross: QImage) -> list[Word]:
        gesehen.append((gross.width(), gross.height()))
        return [Word(w.text, *(2 * wert for wert in w[1:])) for w in _bild()]

    assert map_mods.read(bild, hoehe, erkennen) == [m.capitalize() for m in MODS]
    assert gesehen == [(2016, 2160)]


# --- Aufheben ------------------------------------------------------------------ #

def _lesung(at: str = "2026-12-28T13:10:50", seed: str = "77", level: int = 83,
            liga: str = COVENS, mods: tuple[str, ...] = ("A", "B")) -> Reading:
    return Reading(at, "MapWorldsPort", "Port", level, seed, liga, list(mods))


def test_the_same_map_is_kept_once(tmp_path) -> None:
    """Per Portal zurück ist derselbe Seed und damit derselbe Durchgang."""
    datei = tmp_path / "mods.json"
    assert map_mods.load(datei) == []
    map_mods.remember(datei, _lesung())
    map_mods.remember(datei, _lesung(at="2026-12-28T13:20:00", mods=("A", "B", "C")))
    map_mods.remember(datei, _lesung(at="2026-12-28T13:30:00", mods=("A",)))
    assert [r.mods for r in map_mods.load(datei)] == [["A", "B", "C"]]
    map_mods.remember(datei, _lesung(seed="78"))
    assert len(map_mods.load(datei)) == 2


def test_an_unreadable_file_is_never_overwritten(tmp_path) -> None:
    datei = tmp_path / "mods.json"
    datei.write_text("{halb", encoding="utf-8")
    assert map_mods.load(datei) is None
    assert map_mods.remember(datei, _lesung()) is False
    assert datei.read_text(encoding="utf-8") == "{halb"


def test_one_broken_entry_costs_only_itself(tmp_path) -> None:
    datei = tmp_path / "mods.json"
    map_mods.remember(datei, _lesung())
    roh = json.loads(datei.read_text(encoding="utf-8"))
    roh["maps"].insert(0, {"at": "gestern"})
    datei.write_text(json.dumps(roh), encoding="utf-8")
    assert [r.zone for r in map_mods.load(datei)] == ["Port"]


# --- Zonen-Tabelle ---------------------------------------------------------------- #

def _port() -> ZoneRecord:
    return ZoneRecord("MapWorldsPort", "Port", MAP, {
        COVENS: LeagueStats(by_level={82: LevelStats(visits=1, seconds=60.0),
                                      83: LevelStats(visits=1, seconds=60.0)}),
        "Allflame": LeagueStats(by_level={70: LevelStats(visits=1, seconds=60.0)})})


def test_the_tooltip_shows_the_latest_mods_per_league_and_level() -> None:
    port = _port()
    map_mods.annotate([port], [
        _lesung(mods=("Monsters are hexproof",)),
        _lesung(at="2026-12-27T10:00:00", seed="5", level=82, mods=("Monsters poison on hit",))])
    model = ZoneTreeModel([port], league=COVENS)
    eltern = model.index(0, 0)

    def tipp(index) -> str:
        return model.data(index, Qt.ItemDataRole.ToolTipRole) or ""

    assert "Map mods on 2026-12-28 13:10, level 83:\n  Monsters are hexproof" in tipp(eltern)
    assert "poison" not in tipp(eltern)
    assert "Monsters poison on hit" in tipp(model.index(0, 0, eltern))      # Level 82
    assert "hexproof" in tipp(model.index(1, 0, eltern))                    # Level 83
    model.set_league("Allflame")
    assert "Map mods" not in tipp(model.index(0, 0))


def test_an_unknown_league_is_looked_up_again() -> None:
    port = _port()
    map_mods.annotate([port], [_lesung(liga=""), _lesung(seed="6", liga=UNKNOWN)],
                      lambda zeit: COVENS if zeit == datetime(2026, 12, 28, 13, 10, 50) else "")
    assert len(port.map_mods[COVENS]) == 2


def test_the_csv_carries_the_mods_of_each_level(tmp_path) -> None:
    port = _port()
    map_mods.annotate([port], [_lesung()])
    ziel = tmp_path / "zonen.csv"
    export_zones(str(ziel), [port], COVENS)
    with open(ziel, encoding="utf-8-sig", newline="") as datei:
        zeilen = {z["Monster level"]: z["Last map mods"]
                  for z in csv.DictReader(datei, delimiter=";")}
    assert zeilen == {"82": "", "83": "A | B"}


# --- Der Klick --------------------------------------------------------------------- #

@pytest.fixture
def klick(monkeypatch):
    """``_go_ready`` an einem Fenster-Ersatz; ``danach`` hält fest, was auf
    nach dem Klick verschoben wurde."""
    fenster = SimpleNamespace(
        bilder=[], danach=[], status=[], mods=["A", "B"],
        _zone_watcher=SimpleNamespace(last_area_id="MapWorldsPort", last_area_level=83,
                                      last_area_seed="77"),
        hinweise=[], _last_zone_name="Port", _account_name="TestAccount#1234", _client_log_path="Client.txt",
        _league_lookup=lambda _pfad: (lambda _zeit: COVENS))
    fenster._on_status = fenster.status.append
    fenster._map_note = SimpleNamespace(pop=fenster.hinweise.append)
    fenster._keep_map_mods = lambda k: main_window.MainWindow._keep_map_mods(fenster, k)

    def aufnahme(bereich):
        assert bereich(2560, 1440) == QRect(1552, 0, 1008, 1080)
        fenster.bilder.append(True)
        return QImage(1008, 1080, QImage.Format.Format_RGB32)

    monkeypatch.setattr(main_window, "grab_game_window", aufnahme)
    monkeypatch.setattr(main_window, "game_is_foreground", lambda: True)
    monkeypatch.setattr(main_window.text_recognition, "available", lambda: True)
    monkeypatch.setattr(main_window.QTimer, "singleShot", lambda _ms, was: fenster.danach.append(was))
    monkeypatch.setattr(main_window.map_mods, "read", lambda _bild, _hoehe: fenster.mods)
    fenster.bereit = lambda: main_window.MainWindow._go_ready(fenster)
    return fenster


def test_one_click_takes_one_picture_and_keeps_the_mods(qapp, klick) -> None:
    assert klick.bereit() is True
    assert len(klick.bilder) == 1
    klick._zone_watcher.last_area_id = "HideoutSlum"        # inzwischen woanders
    speichern, = klick.danach
    assert klick.hinweise == []
    speichern()
    assert klick.hinweise == [2]
    gelesen, = map_mods.load(map_mods.path("TestAccount#1234"))
    assert (gelesen.area_id, gelesen.zone, gelesen.level, gelesen.seed, gelesen.league,
            gelesen.mods) == ("MapWorldsPort", "Port", 83, "77", COVENS, ["A", "B"])
    assert klick.status == ["Map mods read: 2 lines for Port"]


def test_a_map_without_visible_mods_is_not_ready(qapp, klick) -> None:
    """Dann fragt der Knopf nach (§go_button)."""
    klick.mods = []
    assert klick.bereit() is False
    assert klick.danach == []


@pytest.mark.parametrize("area_id", [zone_catalog.AQUEDUCT_ID, "Delve_Main", "MapSideArea1", ""])
def test_outside_maps_there_is_no_picture_and_no_question(qapp, klick, area_id) -> None:
    klick._zone_watcher.last_area_id, klick.mods = area_id, []
    assert klick.bereit() is True and klick.bilder == []


def test_another_window_in_front_is_never_photographed(qapp, klick, monkeypatch) -> None:
    monkeypatch.setattr(main_window, "game_is_foreground", lambda: False)
    assert klick.bereit() is True and klick.bilder == []


def test_without_text_recognition_it_never_asks(qapp, klick, monkeypatch) -> None:
    monkeypatch.setattr(main_window.text_recognition, "available", lambda: False)
    assert klick.bereit() is True and klick.bilder == []


def test_a_failing_picture_does_not_stop_kills(qapp, klick, monkeypatch) -> None:
    def kaputt(_bereich):
        raise RuntimeError("kein Bild")
    monkeypatch.setattr(main_window, "grab_game_window", kaputt)
    assert klick.bereit() is True


def test_the_window_hands_the_check_to_its_button(qapp, klick, monkeypatch) -> None:
    """Ohne diese Verdrahtung fragte der Knopf nie."""
    klick._go_session, klick._go_button, klick._kills_popup = True, None, None
    klick._leveling_target, klick._campaign_done = lambda: "", lambda: set()
    klick._go_ready = lambda: False
    klick._the_go_button = lambda: main_window.MainWindow._the_go_button(klick)
    monkeypatch.setattr(main_window.kills_reminder, "game_window_rect", lambda: QRect(0, 0, 9, 9))
    main_window.MainWindow._maybe_pop_go_button(klick, "MapWorldsPort")
    try:
        assert klick._go_button._ready() is False
    finally:
        klick._go_button.close()
