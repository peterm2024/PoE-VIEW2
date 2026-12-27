"""Tests für das Delve-Fenster (``services/delve_log``, ``ui/delve_window``)."""

import csv
import threading
import time
from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from poe_view.services import delve_log as dl
from poe_view.services.delve_bosses import AZURITE, BOSS, CITY, FOSSILS, boss_of, node_kinds
from poe_view.services.delve_map import MineMap, Section
from poe_view.services.delve_ocr import ScreenReading, Supplies
from poe_view.ui import delve_tiles as dt
from poe_view.ui import delve_window as dw
from poe_view.ui import delve_ring
from poe_view.ui.delve_ring import CursorRing, Notice

T0 = datetime(2026, 12, 18, 15, 40, 0)


def t(sekunden: int) -> datetime:
    return T0 + timedelta(seconds=sekunden)


def _zeile(sekunden: int, rest: str) -> str:
    return f"{t(sekunden):%Y/%m/%d %H:%M:%S} 123 abc [INFO Client 1] {rest}"


def _zone(sekunden: int, level: int, area: str, name: str) -> list[str]:
    return [_zeile(sekunden, f'Generating level {level} area "{area}" with seed 7'),
            _zeile(sekunden, f": You have entered {name}.")]


def _mine(sekunden: int, level: int) -> list[str]:
    return _zone(sekunden, level, "Delve_Main", "Azurite Mine")


HIDEOUT = (60, "HideoutSlum", "Backstreet Hideout")


def test_a_trip_runs_from_the_base_to_the_next_other_zone() -> None:
    zeilen = (_zone(0, *HIDEOUT) + _mine(10, 34) + _mine(30, 67)
              + [_zeile(60, ": WitchOfPeter has been slain."), _zeile(70, ": Trade accepted."),
                 _zeile(71, ": 12 Items identified"), _zeile(80, ": You have killed 1.234 monsters.")]
              + _mine(130, 69) + _zone(250, *HIDEOUT)
              + [_zeile(260, ": Trade accepted.")])
    trip, = dl.trips_from_lines(zeilen)
    assert (trip.started, trip.ended) == (t(10), t(250))
    assert [(a.level, a.seconds) for a in trip.areas] == [(34, 20), (67, 100), (69, 120)]
    assert [a.level for a in trip.delved] == [67, 69]
    assert trip.deaths == [t(60)]
    assert trip.vendor == [(t(70), "Trade accepted"), (t(71), "12 Items identified")]
    assert trip.kills == [(t(80), 1234)]


def test_only_visiting_the_base_is_no_trip() -> None:
    assert dl.trips_from_lines(_mine(0, 34) + _zone(20, *HIDEOUT)) == []


def test_closing_the_game_ends_the_trip_at_the_last_line() -> None:
    zeilen = (_mine(0, 70) + [_zeile(90, ": Trade accepted."),
                              f"{t(80000):%Y/%m/%d %H:%M:%S} ***** LOG FILE OPENING *****"]
              + _zone(80100, *HIDEOUT))
    trip, = dl.trips_from_lines(zeilen)
    assert trip.ended == t(90)


@pytest.mark.parametrize(("pause", "ausfluege"), [(600, 1), (7200, 2)])
def test_a_long_afk_splits_the_trip(pause, ausfluege) -> None:
    """In Peters Log stand er über Nacht AFK in der Mine: 1449 Minuten."""
    zeilen = (_mine(0, 68) + [_zeile(100, ': AFK mode is now ON. Autoreply "…"'),
                              _zeile(100 + pause, ": AFK mode is now OFF.")]
              + _mine(150 + pause, 69) + _zone(300 + pause, *HIDEOUT))
    trips = dl.trips_from_lines(zeilen)
    assert len(trips) == ausfluege
    if ausfluege == 2:
        assert trips[0].ended == t(100) and trips[1].started == t(150 + pause)


def test_a_running_trip_has_no_end() -> None:
    trip, = dl.trips_from_lines(_mine(0, 70))
    assert trip.ended is None and trip.areas[0].seconds is None


def _trip(anfang: int, ende: int | None, *level: int) -> dl.Trip:
    return dl.Trip(t(anfang), t(ende) if ende is not None else None,
                   [dl.Area(t(anfang), t(ende) if ende is not None else None, lv) for lv in level])


def test_sulphite_and_xp_between_two_readings() -> None:
    data = dl.DelveData(
        trips=[_trip(0, 600, 70)],
        xp=[dl.XpGain(t(200), 1_000_000, 200, 70),        # ganz dazwischen
            dl.XpGain(t(610), 2_000_000, 400, 70)],       # reicht 10 s über die Ablesung hinaus
        readings=[dl.Reading(t(0), 5000), dl.Reading(t(600), 4000)])
    knoten, = dl.nodes(data)
    assert knoten.spent == 1000
    assert knoten.xp == pytest.approx(1_000_000 + 2_000_000 * 390 / 400)
    assert knoten.xp_per_sulphite == pytest.approx(knoten.xp / 1000)


def _karte(sekunden: int, stand: int | None, kosten: int, name: str = "") -> list[dl.Reading]:
    """Ein Klick auf den Ring mit einem Knoten unter der Maus."""
    return [dl.Reading(t(sekunden), stand), dl.Reading(t(sekunden), None, 62, 74, kosten, name)]


def _ausflug_mit_kills(*kills: tuple[int, int]) -> dl.Trip:
    trip = _trip(0, 1000, 74)
    trip.kills = [(t(s), n) for s, n in kills]
    return trip


def test_xp_follow_the_kills_not_the_clock() -> None:
    """Zwei Knoten, dazwischen fünf Minuten Stillstand: Nach Zeit bekäme der
    Stillstand den größten Teil."""
    trip = _ausflug_mit_kills((101, 1000), (201, 1300), (501, 1300), (602, 1400))
    data = dl.DelveData([trip], [dl.XpGain(t(700), 4_000_000, 700, 74)],
                        _karte(100, 900, 217, "Azurite Cavity") + [dl.Reading(t(200), 683)]
                        + _karte(500, 683, 300) + [dl.Reading(t(600), 383)])
    a, b = dl.nodes(data)
    assert (a.spent, a.kills, a.seconds, a.name) == (217, 300, 100, "Azurite Cavity")
    assert (b.spent, b.kills, b.seconds) == (300, 100, 100)
    assert a.xp == pytest.approx(3_000_000) and b.xp == pytest.approx(1_000_000)


def test_one_missing_count_falls_back_to_the_clock_for_all() -> None:
    """Beides zu mischen zählte XP doppelt."""
    trip = _ausflug_mit_kills((101, 1000), (201, 1300))       # am Ende fehlt /kills
    data = dl.DelveData([trip], [dl.XpGain(t(400), 4_000_000, 400, 74)],
                        _karte(100, 900, 217) + _karte(200, 683, 300) + [dl.Reading(t(300), 383)])
    a, b = dl.nodes(data)
    assert (a.kills, b.kills) == (300, None)
    assert a.xp == b.xp == pytest.approx(1_000_000)


def test_kills_outside_the_nodes_keep_their_share() -> None:
    trip = _ausflug_mit_kills((101, 1000), (201, 1300), (301, 1600))
    data = dl.DelveData([trip], [dl.XpGain(t(400), 6_000_000, 400, 74)],
                        _karte(100, 900, 217) + [dl.Reading(t(200), 683), dl.Reading(t(300), 683)])
    knoten, = dl.nodes(data)
    assert knoten.xp == pytest.approx(3_000_000)


def test_unknown_xp_are_not_zero(qapp) -> None:
    """Der Graph zeigte 0 XP je Sulphite, solange die XP noch fehlten."""
    readings = _karte(100, 900, 217) + [dl.Reading(t(300), 683)]
    for xp in ([], [dl.XpGain(t(200), 5_000_000, 100, 74)]):      # nichts, nur die Hälfte
        data = dl.DelveData([_trip(0, 1000, 74)], xp, readings)
        knoten, = dl.nodes(data)
        assert knoten.xp is None and knoten.xp_per_sulphite is None
        assert dw.xp_per_sulphite_bars(data) == [] and dw.kills_per_node_bars(data) == []
        assert [b.value for b in dw.minutes_per_node_bars(data)] == [pytest.approx(200 / 60)]
        assert ("217", "Sulphite spent") in [k[:2] for k in dt.trip_tiles(data)]


def test_the_last_node_ends_with_the_trip_if_nobody_clicked() -> None:
    laufend, fertig = _trip(0, None, 74), _trip(0, 1000, 74)
    readings = _karte(100, 900, 217)
    assert dl.nodes(dl.DelveData([laufend], [], readings)) == []
    knoten, = dl.nodes(dl.DelveData([fertig], [], readings))
    assert (knoten.end, knoten.spent) == (t(1000), 217)
    # Ein Klick ohne Knoten ist ein Ende, kein neuer Anfang.
    knoten, = dl.nodes(dl.DelveData([fertig], [], readings + [dl.Reading(t(300), 683)]))
    assert knoten.end == t(300)


def test_a_node_only_looked_at_does_not_count() -> None:
    data = dl.DelveData([_trip(0, 1000, 74)], [],
                        _karte(100, 900, 217) + _karte(110, 900, 300) + [dl.Reading(t(400), 600)])
    knoten, = dl.nodes(data)
    assert (knoten.start, knoten.spent) == (t(110), 300)


def test_a_refill_or_an_unread_amount_uses_the_price_from_the_chart() -> None:
    for stand, danach in ((900, 5000), (None, 683), (900, None)):
        ende = _karte(400, danach, 50)
        data = dl.DelveData([_trip(0, None, 74)], [], _karte(100, stand, 217) + ende)
        knoten, = dl.nodes(data)
        assert knoten.spent == 217


@pytest.mark.parametrize(("name", "boss"), [
    ("Frigid Recess, Frozen Hollow", "Captain Stuart \"Stab-First\" Grenn"),
    ("Frigid Recess, Mines", ""),                       # anderes Biom, anderer Boss
    ("Restless Rubble, Magma Fissure", "Magmatic Golem"), ("Restless Rubble, Mines", "Golem"),
    ("The Lich'S Tomb, Abyssal City", "Kurgal, the Blackblooded"),       # str.title()
    ("Azurite Cavity, Fungal Caverns", ""), ("", "")])
def test_the_boss_behind_a_node(name, boss) -> None:
    assert boss_of(name) == boss


@pytest.mark.parametrize(("name", "arten"), [
    ("Azurite Cavity, Fungal Caverns", (AZURITE,)), ("Azurite Vault, Frozen Hollow", (AZURITE,)),
    ("Azurite Fissure, Frozen Hollow", (BOSS, AZURITE)),      # Lion of the Tunnels …
    ("Smuggler'S Stash, Petrified Forest", (BOSS,)),          # str.title() der Texterkennung
    ("The Lich'S Tomb, Abyssal City", (CITY,)), ("The Grand Architect's Temple", (CITY,)),
    ("Haunted Tomb, Fungal Caverns", (BOSS, FOSSILS)), ("Crystal Spire, Abyssal Depths", (FOSSILS,)),
    ("Infested Warren, Fungal Caverns", ()), ("Cavity", ()), ("Azurite", ()), ("", ())])
def test_what_a_node_name_gives_away(name, arten) -> None:
    """Peter, 2026-12-21: "Symbole". Nur, was der Name sicher verrät; den
    Inhalt eines allgemeinen Knotens zeigt das Spiel am Kartensymbol."""
    assert node_kinds(name) == arten


def test_node_rows_carry_symbols_and_explain_them() -> None:
    trip = _ausflug_mit_kills((101, 1000), (201, 1300), (301, 1400), (401, 1500))
    data = dl.DelveData([trip], [], _karte(100, 2000, 100, "Azurite Fissure, Frozen Hollow")
                        + _karte(200, 1900, 100, "The Lich'S Tomb, Abyssal City")
                        + _karte(300, 1800, 100, "Infested Warren, Fungal Caverns")
                        + _karte(400, 1700, 100))
    zeilen = [z for z in dw.node_rows(data) if z.remove]
    assert [(z.texts[1], z.tip) for z in zeilen] == [
        ("⚔◆ Azurite Fissure, Frozen Hollow · boss: Lion of the Tunnels, Gorgol Terror or "
         "Blackhowl", "⚔ Boss: Lion of the Tunnels, Gorgol Terror or Blackhowl\n◆ Azurite node"),
        ("♛ The Lich'S Tomb, Abyssal City · boss: Kurgal, the Blackblooded",
         "♛ City boss: Kurgal, the Blackblooded"),
        ("Infested Warren, Fungal Caverns", ""), ("node not read", "")]
    for zeichen, _was in dw.NODE_SYMBOLS.values():
        assert zeichen in dw.NODE_LEGEND


def test_the_node_column_draws_symbols_from_the_symbol_font(qapp) -> None:
    """Ohne "Segoe UI Symbol" zeichnet Windows ⚔ als blasses buntes Emoji
    und ♛ aus "MS UI Gothic" als Klecks (nativ gemessen 2026-12-21)."""
    trip = _ausflug_mit_kills((101, 1000), (201, 1300))
    quelle = _Quelle(dl.DelveData([trip], [], _karte(100, 900, 217, "Azurite Vault, Mines")))
    fenster = quelle.fenster()
    zeile = next(z for z, row in enumerate(fenster._rows) if row.remove)
    zelle = fenster.table.item(zeile, 1)
    assert zelle.text().startswith("◆ ") and zelle.toolTip() == "◆ Azurite node"
    assert dw.SYMBOL_FONT in zelle.font().families()
    assert fenster.table.horizontalHeaderItem(1).toolTip() == dw.NODE_LEGEND
    assert dw.SYMBOL_FONT not in (fenster.table.item(zeile, 0).font().families() or [])
    fenster.all_events_check.setChecked(True)
    assert fenster.table.horizontalHeaderItem(1).toolTip() == ""


def _farbige_punkte(fenster: dw.DelveWindow, zeile: int, farbe: str) -> tuple[int, int]:
    """Gemalte Punkte der Knotenzelle nahe ``farbe``, und solche in
    Schriftfarbe rechts davon (der Name)."""
    tabelle = fenster.table
    fenster.show()
    QApplication.processEvents()
    bild = tabelle.viewport().grab().toImage()
    feld = tabelle.visualItemRect(tabelle.item(zeile, 1))
    ziel, schrift = QColor(farbe), tabelle.palette().text().color()
    nah = lambda a, b, d: max(abs(a.red() - b.red()), abs(a.green() - b.green()),
                              abs(a.blue() - b.blue())) <= d
    farbig = name = 0
    for x in range(feld.left(), feld.right()):
        for y in range(feld.top(), feld.bottom()):
            punkt = QColor(bild.pixel(x, y))
            farbig += nah(punkt, ziel, 40)
            name += nah(punkt, schrift, 40) and x > feld.left() + 20
    return farbig, name


def test_symbols_are_painted_in_their_colour(qapp) -> None:
    """Peter, 2026-12-21: "Kannst du Symbole farbig machen?" """
    trip = _ausflug_mit_kills((101, 1000), (201, 1300))
    quelle = _Quelle(dl.DelveData([trip], [], _karte(100, 900, 217, "Azurite Fissure, Mines")))
    fenster = quelle.fenster()
    fenster.resize(900, 500)
    zeile = next(z for z, row in enumerate(fenster._rows) if row.remove)
    dunkel = fenster.table.palette().base().color().lightnessF() < 0.5
    rot, blau = dw.SYMBOL_COLORS[dunkel][BOSS], dw.SYMBOL_COLORS[dunkel][AZURITE]
    farbig, name = _farbige_punkte(fenster, zeile, blau)
    assert farbig >= 4 and name >= 20                   # ◆ blau, der Name daneben
    assert _farbige_punkte(fenster, zeile, rot)[0] >= 4                # ⚔ rot
    andere = [z for z, row in enumerate(fenster._rows) if not row.remove]
    assert _farbige_punkte(fenster, andere[0], blau)[0] == 0      # "Entered the mine"
    # Gewählt gilt die Farbe der Auswahl; ihr Grund ist selbst blau, also rot prüfen.
    fenster.table.selectRow(zeile)
    assert _farbige_punkte(fenster, zeile, rot)[0] == 0
    fenster.close()


def test_symbol_colours_differ_and_cover_every_symbol() -> None:
    for dunkel in (True, False):
        farben = dw.SYMBOL_COLORS[dunkel]
        assert set(farben) == set(dw.NODE_SYMBOLS) and len(set(farben.values())) == len(farben)


def test_every_graph_names_the_nodes() -> None:
    trip = _ausflug_mit_kills((101, 1000), (201, 1300), (301, 1400))
    data = dl.DelveData([trip], [dl.XpGain(t(310), 6_000_000, 310, 74)],
                        _karte(100, 900, 217, "Frigid Recess, Frozen Hollow")
                        + [dl.Reading(t(200), 683), dl.Reading(t(300), 383)])
    benannt = 'Frigid Recess, Frozen Hollow, depth 62 (boss: Captain Stuart "Stab-First" Grenn)'
    for balken in (dw.xp_per_sulphite_bars, dw.kills_per_node_bars, dw.minutes_per_node_bars):
        erster, zweiter = balken(data)
        assert erster.tooltip.startswith(benannt) and zweiter.tooltip.startswith("node not read")
    stunde, = dw.xp_per_hour_bars(data)
    assert stunde.tooltip.splitlines()[-2:] == [f"• {benannt}", "• node not read"]
    data.xp = [dl.XpGain(t(90), 1.0, 80, 74)]           # vor dem ersten Knoten
    assert "•" not in dw.xp_per_hour_bars(data)[0].tooltip
    assert any("boss: Captain" in e.note for e in dl.events(data))


def _tiefen_daten() -> dl.DelveData:
    """Zwei Ausflüge: Tiefe 62, eine nicht gelesene in Monsterlevel 76, und
    eine ohne XP."""
    a, b = _trip(0, 1000, 74), _trip(5000, 6000, 34, 76)
    b.areas = [dl.Area(t(5000), t(5090), 34), dl.Area(t(5100), t(6000), 76)]
    b.deaths = [t(5150)]
    return dl.DelveData([a, b], [dl.XpGain(t(200), 1_000_000, 200, 74),
                                 dl.XpGain(t(5200), 4_000_000, 110, 76)],
                        _karte(100, 900, 100) + [dl.Reading(t(200), 800)]
                        + _karte(600, 800, 100) + [dl.Reading(t(700), 700)]
                        + [dl.Reading(t(5095), 700), dl.Reading(t(5195), 500)])


def test_a_node_without_a_read_depth_gets_the_range_of_its_monster_level() -> None:
    a, _ohne_xp, b = dl.nodes(_tiefen_daten())
    assert (a.depth, a.level, a.depths, a.deaths) == (62, 74, (62, 62), 0)
    assert (b.depth, b.level, b.depths, b.deaths) == (None, 76, (69, 73), 1)


def test_xp_by_depth_counts_only_the_time_inside_the_nodes() -> None:
    flach, tief = dw.xp_by_depth_bars(_tiefen_daten())
    assert (flach.label, tief.label) == ("59–63", "69–73")
    assert flach.value == pytest.approx(500_000 * 36)         # 100 von 200 s, 100 s lang
    assert "1 node, 1:40 each" in flach.tooltip and "0 deaths" in flach.tooltip
    assert "1 death" in tief.tooltip.splitlines() and "1 deaths" not in tief.tooltip and "monster level 76" in tief.tooltip


def test_the_depth_graph_draws_the_best_range(qapp) -> None:
    level = [85]
    quelle = _Quelle(_tiefen_daten())
    fenster = quelle.fenster(character_level=lambda: level[0],
                             level_lookup=lambda: lambda zeit: level[0])     # aus der Client.txt
    assert fenster.trip_tiles.tiles[-1][:2] == ("69–89", "best depth for level 85")
    fenster.trip_combo.setCurrentIndex(1)
    assert fenster.metric_combo.currentText() == "Depth, with the best range"
    graph = fenster.chart
    graph.resize(400, 200)
    assert graph._level == 85
    flach, _zweiter, tief = graph.bars()
    assert (flach.value, tief.value) == (62, 71) and "Depth not read, about 69–73" in tief.tooltip
    assert not graph.is_good(flach) and graph.is_good(tief)
    band, rects = graph.bands()[2], graph._rects()
    assert band.top() == pytest.approx(graph._plot().top())             # 89 ist der höchste Wert
    assert rects[0].top() > band.bottom() and band.top() < rects[2].top() < band.bottom()
    bild = graph.grab().toImage()
    rects = graph._rects()                          # nach dem Zeichnen, Qt ordnet neu
    farben = [bild.pixelColor(r.center().toPoint()) for r in rects]
    assert [f.name() for f in farben] == [graph.colour_of(b).name() for b in graph.bars()]
    assert farben[0].green() < farben[2].green()    # 62 bringt Level 85 weniger als 71
    level[0] = 0                                   # Charakter noch unbekannt
    fenster.refresh()
    assert graph.bands() == [None] * 3 and graph.is_good(graph.bars()[0])
    assert "best depth" not in fenster.trip_tiles.tiles[-1].caption


def test_every_node_gets_the_best_range_of_its_own_time(qapp) -> None:
    """Peter, 2026-12-20: "da ich heute Nacht um 2:00 noch keine 87 war und
    für diese Stelle der aktuelle grüne Bereich falsch ist"."""
    data = dl.DelveData([_trip(0, 6000, 76)],
                        [dl.XpGain(t(400), 1_000_000, 300, 76, 83),
                         dl.XpGain(t(1400), 1_000_000, 300, 76, 87)],
                        _karte(100, 900, 100) + [dl.Reading(t(400), 800)]
                        + _karte(1100, 800, 100) + [dl.Reading(t(1400), 700)]
                        + _karte(5000, 700, 100) + [dl.Reading(t(5050), 600)])
    frueh, spaet, fern = dl.nodes(data)
    assert (frueh.character_level, spaet.character_level, fern.character_level) == (83, 87, 0)
    a, b, c = dw.depth_bars(data)
    assert (a.best, b.best, c.best) == ((59, 68), (90, 128), None)
    assert (a.level, b.level, c.level) == (83, 87, 0)
    assert "Best for level 83: depth 59–68" in a.tooltip and "Best for" not in c.tooltip
    assert "Character level back then unknown" in c.tooltip
    graph = dw.BarChart()
    graph.resize(400, 200)
    graph.set_bars([a, b, c], str, "", best=(101, 145), is_depth=True)
    # Ohne Level von damals kein geratenes Band (Peter: "Was hat es mit diesem
    # Bereich am Anfang auf sich?"), und der Balken bleibt grau.
    assert [graph.range_of(x) for x in (a, b, c)] == [(59, 68), (90, 128), None]
    assert graph.is_good(a) and not graph.is_good(b)         # 62 liegt nur damals im Bereich
    assert graph.colour_of(c).name() == dw.OUTSIDE
    baender = graph.bands()
    assert baender[0].bottom() > baender[1].bottom() and baender[2] is None
    assert graph.range_of(c._replace(fallback=True)) == (101, 145)     # beim Vergleich schon
    assert baender[0].right() == pytest.approx(baender[1].left(), abs=0.6)   # ohne Lücke
    graph.set_bars([a, b, c], str, "", best=(59, 68), is_depth=True)
    assert graph.bands()[1].top() >= graph._plot().top() - 0.5               # 128 passt hinein
    bild = graph.grab().toImage()
    rects = graph._rects()
    farben = [bild.pixelColor(r.center().toPoint()).name() for r in rects]
    assert farben == [graph.colour_of(x).name() for x in (a, b, c)]
    assert graph.colour_of(a).green() > graph.colour_of(b).green()   # 62 nur damals gut


def test_the_level_comes_from_the_level_ups_in_the_game_log() -> None:
    """Peter, 2026-12-20: "nimm das Level aus der Client.txt". Auch Mitspieler
    stehen dort; gemeint ist, wer gerade spielte."""
    aufstiege = [(t(100), "WitchOfPeter", 84), (t(500), "PeterM", 90),
                 (t(1000), "WitchOfPeter", 85), (t(2000), "WitchOfPeter", 86)]
    level = dl.level_timeline(aufstiege, lambda zeit: "PeterM" if zeit > t(5000) else "WitchOfPeter")
    assert [level(t(s)) for s in (50, 100, 600, 1000, 1999, 3000, 6000)] == [
        0, 84, 84, 85, 85, 86, 90]
    assert dl.level_timeline([], lambda zeit: "x")(t(0)) == 0
    # Vor den XP, die nur ergänzen, wo die Client.txt nichts weiß.
    data = dl.DelveData([_trip(0, 3000, 76)], [dl.XpGain(t(400), 1, 300, 76, 85)],
                        _karte(100, 900, 100) + [dl.Reading(t(400), 800)]
                        + _karte(1100, 800, 100) + [dl.Reading(t(1400), 700)],
                        level_at=lambda zeit: 87 if zeit > t(1000) else 0)
    assert [n.character_level for n in dl.nodes(data)] == [85, 87]
    assert dl.only_trip(data, data.trips[0]).level_at is data.level_at


def test_the_window_takes_the_level_from_the_game_log(qapp) -> None:
    quelle = _Quelle(_tiefen_daten())
    fenster = quelle.fenster(level_lookup=lambda: lambda zeit: 84)
    fenster.trip_combo.setCurrentIndex(1)
    assert [b.level for b in fenster.chart.bars()] == [84, 84, 84]


def test_the_level_of_a_node_comes_from_the_xp_nearby() -> None:
    n = dl.Node(t(1000), t(1100), 100)
    assert dl._charakter([dl.XpGain(t(1200), 1, 50, 76, 86)], n) == 86      # kurz danach
    assert dl._charakter([dl.XpGain(t(1200), 1, 50, 76, 86),
                          dl.XpGain(t(3000), 1, 50, 76, 87)], n) == 86      # die nächste
    assert dl._charakter([dl.XpGain(t(1200), 1, 150, 76, 86),
                          dl.XpGain(t(1050), 1, 100, 76, 85)], n) == 85     # die erste darin
    assert dl._charakter([dl.XpGain(t(1100 + 31 * 60), 1, 50, 76, 86)], n) == 0
    # Die abdeckende geht vor, auch wenn eine andere näher endet.
    assert dl._charakter([dl.XpGain(t(990), 1, 5, 76, 84),
                          dl.XpGain(t(1700), 1, 700, 76, 86)], n) == 86
    assert dl._charakter([dl.XpGain(t(1050), 1, 100, 76)], n) == 0         # alte Einträge


def test_after_a_restart_the_level_comes_from_the_delve_xp(qapp) -> None:
    """Das Hauptfenster kennt den Level erst mit der nächsten Erfahrung von GGG."""
    level = [0]
    quelle = _Quelle(_daten())          # jüngste XP: Charakterlevel 90
    quelle.data.xp.insert(0, dl.XpGain(t(-8500), 1, 100, 60, 80))
    fenster = quelle.fenster(character_level=lambda: level[0], grab=lambda ganz: None,
                             maps=_Karten())
    assert fenster.trip_tiles.tiles[-1].caption == "best depth for level 90"
    assert fenster.minimap._level == 90 and fenster.chart._best == dw.best_range(90)
    level[0] = 91
    fenster.refresh()
    assert fenster.trip_tiles.tiles[-1].caption == "best depth for level 91"
    assert fenster.minimap._level == 91
    quelle.data.xp = [dl.XpGain(t(400), 3_000_000, 300, 72)]      # alte Einträge ohne Level
    level[0] = 0
    fenster.refresh()
    assert "best depth" not in fenster.trip_tiles.tiles[-1].caption and fenster.minimap._level == 0


def test_the_comparison_by_depth_uses_every_trip(qapp) -> None:
    fenster = _Quelle(_tiefen_daten()).fenster(character_level=lambda: 85)
    assert fenster.trip_combo.currentText() == "Latest trip" and len(fenster.chart.bars()) == 1
    fenster.metric_combo.setCurrentText("XP per hour, by depth (all trips)")
    assert len(fenster.chart.bars()) == 2 and fenster.chart.bands() == [None, None]
    assert [fenster.chart.is_good(b) for b in fenster.chart.bars()] == [False, True]


def test_the_table_shows_what_a_node_brought() -> None:
    trip = _ausflug_mit_kills((101, 1000), (201, 1300))
    data = dl.DelveData([trip], [dl.XpGain(t(300), 6_000_000, 300, 74)],
                        _karte(100, 900, 217, "Azurite Cavity") + [dl.Reading(t(200), 683)])
    zeilen = {(e.at, e.kind): e.note for e in dl.events(data)}
    assert zeilen[t(100), dl.NODE] == (
        "Azurite Cavity · costs 217 Sulphite · took 1:40 · 300 kills · ≈ 6,000,000 XP")
    assert zeilen[t(100), dl.READING] == "" == zeilen[t(200), dl.READING]
    data.readings = [dl.Reading(t(100), 900), dl.Reading(t(200), 683)]        # getippt
    zeilen = {(e.at, e.kind): e.note for e in dl.events(data)}
    assert zeilen[t(100), dl.READING].startswith("217 Sulphite spent · took 1:40")


def test_one_row_per_node_and_a_held_back_click_is_none() -> None:
    """Am 2026-12-20, 20:44: Der Ring hielt wegen 2/3 Dynamit auf, nach dem
    Auffüllen kam derselbe Knoten ein zweites Mal — die Tabelle zeigte zwei."""
    trip = _ausflug_mit_kills((101, 1000), (116, 1000), (201, 1300))
    trip.areas[:0] = [dl.Area(t(0), t(50), 34), dl.Area(t(115), t(115), 34)]
    trip.vendor = [(t(150), "2 Items identified")]
    trip.deaths = [t(160)]
    data = dl.DelveData([trip], [dl.XpGain(t(300), 6_000_000, 300, 74, 86)],
                        _karte(100, 900, 217, "Azurite Cavity") + _karte(115, 900, 217, "Azurite Cavity")
                        + [dl.Reading(t(200), 683)])
    zeilen = dw.node_rows(data)
    assert [z.texts[:2] for z in zeilen] == [
        ("15:40:00", dl.ENTERED), ("15:41:55", dl.ENTERED),         # gleiche Sekunde: erst hinein
        ("15:41:55", "◆ Azurite Cavity · ☠ 1 death"),
        ("15:42:30", "Vendor · 2 Items identified"), ("15:42:40", "☠ Death"),
        ("15:56:40", dl.LEFT)]
    knoten = zeilen[2]
    assert knoten.texts[2:] == ("62", "74", "1:25", "300", "", "6.0M", "254.1M", "217")
    assert knoten.remove == ((t(115), True), (t(115), False))
    assert knoten.tip == "◆ Azurite node"
    assert zeilen[-1].texts[4] == "16:40" and zeilen[0].remove == ()
    assert dw.node_rows(data, datum=True)[1].texts[0] == "2026-12-18 15:41"


def test_the_azurite_a_node_brought() -> None:
    """Peter, 2026-12-20: "wir sollten die gefarmten Azurite im jeweiligen
    Abschnitt mit in die Tabelle aufnehmen"."""
    def klick(s, stand, azurite, kosten=None):
        rs = [dl.Reading(t(s), stand, note=f"Azurite {azurite:,} · flares 9/9")]
        return rs + ([dl.Reading(t(s), None, 62, 74, kosten, "Azurite Vault")] if kosten else [])
    data = dl.DelveData([_trip(0, 3000, 74)], [],
                        klick(100, 900, 1_259, 217) + klick(200, 683, 1_651, 288)
                        + klick(300, 395, 411, 288) + klick(400, 107, 900)
                        + [dl.Reading(t(500), 50), dl.Reading(t(500), None, 62, 74, 57, "X"),
                           dl.Reading(t(600), 0)])
    erster, zweiter, dritter, *ohne = dl.nodes(data)
    assert (erster.azurite, zweiter.azurite, dritter.azurite) == (392, None, 489)  # aufgefüllt
    assert [n.azurite for n in ohne] == [None, None]          # ohne gelesenen Vorrat
    assert dw.node_rows(data)[0].texts[6] == "392"
    assert dl.azurite_in("Azurite 12,345 · flares 3/10") == 12345
    assert dl.azurite_in("flares 3/10") is None


def test_each_league_has_its_own_mine() -> None:
    """poewiki.net, Delve: "Progress through the mine is shared among all a
    player's characters in a league; different leagues will have different
    Azurite Mines"."""
    alt, neu, laufend = _trip(0, 600, 70), _trip(5000, 5600, 75), _trip(9000, None, 76)
    data = dl.DelveData([alt, neu, laufend],
                        [dl.XpGain(t(500), 1, 100, 70), dl.XpGain(t(5500), 2, 100, 75)],
                        [dl.Reading(t(100), 4000), dl.Reading(t(5100), 3000),
                         dl.Reading(t(9100), 2000)])
    liga = {alt.started: "Standard (earlier)", neu.started: "Covens"}
    covens = dl.of_league(data, "Covens", lambda zeit: liga.get(zeit, "unknown"))
    assert covens.trips == [neu, laufend]           # der laufende gehört immer dazu
    assert [x.gain for x in covens.xp] == [2]
    assert [r.sulphite for r in covens.readings] == [3000, 2000]
    assert dl.of_league(data, "", lambda zeit: "x") is data


def test_the_window_shows_the_league_being_played(qapp) -> None:
    quelle = _Quelle(_daten())          # zwei Ausflüge
    liga = {quelle.data.trips[1].started: "Covens"}
    fenster = quelle.fenster(league=lambda: "Covens",
                             league_lookup=lambda: lambda zeit: liga.get(zeit, "Standard"))
    assert fenster.trip_combo.itemText(1) == "All 1 trip in Covens"
    assert fenster._data.trips == [quelle.data.trips[1]]
    assert quelle.fenster().trip_combo.itemText(1) == "All 2 trips"     # ohne Liga: alle


def test_the_node_you_are_in_shows_as_running() -> None:
    laufend = _trip(0, None, 74)
    data = dl.DelveData([laufend], [], _karte(100, 900, 217, "Azurite Vault, Frozen Hollow"))
    zeile, = dw.node_rows(data)
    assert zeile.texts == ("15:41:40", "◆ Azurite Vault, Frozen Hollow", "62", "74", "running",
                           "", "", "", "", "217")
    assert zeile.remove == ((t(100), True), (t(100), False))
    assert zeile.tip == "◆ Azurite node"
    # Ein Klick ohne Knoten beendet ihn, und ein beendeter Ausflug hat keinen laufenden.
    assert dl.running_node(dl.DelveData([laufend], [], data.readings + [dl.Reading(t(300), 683)])) is None
    assert dl.running_node(dl.DelveData([_trip(0, 1000, 74)], [], data.readings)) is None


@pytest.mark.parametrize(("wert", "text"), [(6_049_000, "6.0M"), (266_600_000, "266.6M"),
                                            (820_400, "820K"), (950, "950"), (-1_500_000, "-1.5M")])
def test_xp_in_the_node_table(wert, text) -> None:
    assert dw._menge(wert) == text


def test_the_table_switches_between_nodes_and_every_event(qapp) -> None:
    trip = _ausflug_mit_kills((101, 1000), (201, 1300))
    quelle = _Quelle(dl.DelveData([trip], [], _karte(100, 900, 217, "Azurite Cavity")
                                  + [dl.Reading(t(200), 683)]))
    fenster = quelle.fenster()
    kopf = [fenster.table.horizontalHeaderItem(i).text() for i in range(fenster.table.columnCount())]
    assert tuple(kopf) == dw.NODE_COLUMNS and fenster.table.rowCount() == 2     # mit "Left"
    assert fenster.table.horizontalHeader().sectionResizeMode(1) == dw.QHeaderView.ResizeMode.Stretch
    assert not fenster.table.horizontalHeader().stretchLastSection()
    fenster.all_events_check.setChecked(True)
    assert fenster.table.horizontalHeader().stretchLastSection()
    assert fenster.table.columnCount() == len(dw.COLUMNS) and fenster.table.rowCount() == 7
    fenster.all_events_check.setChecked(False)
    fenster._loeschen(0)                                # "Left the mine": bleibt
    fenster._loeschen(1)                                # Knoten weg, mit Stand und Karte
    assert quelle.data.readings == [dl.Reading(t(200), 683)]
    assert fenster.table.rowCount() == 1


@pytest.mark.parametrize("readings", [
    [dl.Reading(t(0), 4000), dl.Reading(t(500), 5000)],          # aufgefüllt
    [dl.Reading(t(0), 4000), dl.Reading(t(500), None, 50)],      # nur Tiefe
    [dl.Reading(t(0), 4000), dl.Reading(t(5000), 3000)],         # anderer Ausflug
    [dl.Reading(t(2500), 4000), dl.Reading(t(2600), 3000)],      # in keinem
])
def test_readings_that_say_nothing_about_the_spending(readings) -> None:
    trips = [_trip(0, 600, 70), _trip(4800, 5400, 70)]
    assert dl.nodes(dl.DelveData(trips, [], readings)) == []


def test_depth_per_hour_within_a_trip() -> None:
    data = dl.DelveData([_trip(0, 1800, 70)], [],
                        [dl.Reading(t(0), None, 50), dl.Reading(t(900), 10, 53)])
    assert dl.depth_speeds(data) == [(t(900), 12.0)]


def test_readings_of_the_same_second_do_not_break_the_order() -> None:
    data = dl.DelveData([_trip(0, 1800, 70)], [],
                        [dl.Reading(t(5), 100), dl.Reading(t(5), None, 3)])
    assert dl.nodes(data) == [] == dl.depth_speeds(data)


def test_the_last_gain_belongs_to_the_trip_just_left() -> None:
    """GGG veröffentlicht die XP des letzten Abschnitts erst danach."""
    erster, zweiter = _trip(0, 600, 70), _trip(2000, 2600, 71)
    data = dl.DelveData([erster, zweiter], [dl.XpGain(t(900), 5.0, 100, 70)], [])
    assert [e.kind for e in dl.events(data, erster)] == [dl.LOADED, dl.LEFT, dl.XP]
    assert dl.only_trip(data, zweiter).xp == []


def test_everything_survives_the_file(tmp_path) -> None:
    trip, = dl.trips_from_lines(_mine(0, 34) + _mine(5, 70) + [
        _zeile(10, ": Trade accepted."), _zeile(11, ": You have killed 5 monsters."),
        _zeile(12, ": WitchOfPeter has been slain.")] + _zone(60, *HIDEOUT))
    data = dl.DelveData([trip], [dl.XpGain(t(60), -5000, 55.0, 70, 90, "WitchOfPeter")],
                        [dl.Reading(t(1), 5000, 60), dl.Reading(t(2), None, 61),
                         dl.Reading(t(2), None, 62, 74, 217, "Azurite Cavity")])
    dl.save(tmp_path / "d.json", data)
    assert dl.load(tmp_path / "d.json") == data
    # Einträge von vor dem 2026-12-20 haben keinen Namen.
    (tmp_path / "alt.json").write_text(
        '{"xp": [["2026-12-18T15:41:00", 5000, 55.0, 70, 90]]}', encoding="utf-8")
    assert dl.load(tmp_path / "alt.json").xp == [dl.XpGain(t(60), 5000, 55.0, 70, 90)]


def test_a_broken_entry_costs_only_itself(tmp_path) -> None:
    (tmp_path / "d.json").write_text(
        '{"xp": [["kaputt"], ["2026-12-18T15:40:00", 5, 10, 70, 90]],'
        ' "readings": [["2026-12-18T15:40:00", 4000, null]]}', encoding="utf-8")
    data = dl.load(tmp_path / "d.json")
    assert len(data.xp) == 1
    assert data.readings == [dl.Reading(t(0), 4000)]      # die erste Fassung, drei Felder
    assert dl.load(tmp_path / "fehlt.json") == dl.DelveData()


def test_trips_stay_when_the_game_log_is_emptied(tmp_path) -> None:
    logdatei = tmp_path / "Client.txt"
    logdatei.write_text("\n".join(_mine(0, 70) + _zone(60, *HIDEOUT)), encoding="utf-8")
    dl.add_reading("TestAccount#1234", dl.Reading(t(5), 4000))
    assert len(dl.refresh(logdatei, "TestAccount#1234").trips) == 1
    logdatei.write_text("", encoding="utf-8")
    data = dl.refresh(logdatei, "TestAccount#1234")
    assert len(data.trips) == 1 and data.readings == [dl.Reading(t(5), 4000)]
    dl.remove_reading("TestAccount#1234", t(5))
    assert dl.refresh(logdatei, "TestAccount#1234").readings == []



def test_a_trip_keeps_the_league_it_had_in_its_season(tmp_path) -> None:
    """Peter, 2026-12-25: "Bitte auch die Delve-Daten aufheben". Nach dem
    Season-Ende hieße die Liga nur noch "… (earlier)", und die unter dem
    echten Namen gespeicherte Mine wäre nicht mehr zu finden."""
    from poe_view.services.league_log import UNKNOWN
    logdatei = tmp_path / "Client.txt"
    logdatei.write_text("\n".join(_mine(0, 70) + _zone(60, *HIDEOUT)), encoding="utf-8")
    konto = "TestAccount#1234"
    # Unbekannt oder "(earlier)": nichts festhalten.
    assert dl.refresh(logdatei, konto, lambda z: UNKNOWN).trips[0].league == ""
    assert dl.refresh(logdatei, konto, lambda z: "Standard (earlier)").trips[0].league == ""
    assert dl.refresh(logdatei, konto, lambda z: "Covens").trips[0].league == "Covens"
    # Später: die Liga bleibt, auch wenn der Log den Ausflug noch hat.
    spaeter = dl.refresh(logdatei, konto, lambda z: "Standard (earlier)")
    assert spaeter.trips[0].league == "Covens"
    assert dl.of_league(spaeter, "Covens", lambda z: "Standard (earlier)").trips == spaeter.trips
    logdatei.write_text("", encoding="utf-8")                   # vom Spiel gekürzt
    assert dl.refresh(logdatei, konto).trips[0].league == "Covens"
    assert dl.load(dl.data_path(konto)).trips[0].league == "Covens"


def test_the_league_list_uses_the_kept_league(qapp) -> None:
    from poe_view.services.league_log import UNKNOWN
    quelle = _Quelle(_daten())
    quelle.data.trips[0].league = "Covens"
    fenster = quelle.fenster(league=lambda: "Keepers",
                             league_lookup=lambda: lambda zeit: UNKNOWN)
    assert [fenster.league_combo.itemText(i) for i in range(fenster.league_combo.count())] == [
        "Keepers", "Unknown league", "Covens"]
    assert fenster.league_combo.itemData(1) == UNKNOWN


# --- Fenster ------------------------------------------------------------- #

class _Quelle:
    """Ersetzt Client.txt und Datei."""

    def __init__(self, data: dl.DelveData) -> None:
        self.data = data

    def eintragen(self, ablesung) -> None:
        """Mit erfundener Uhrzeit, passend zum Ausflug."""
        self.data.readings.append(
            ablesung._replace(at=t(10 + 300 * len(self.data.readings))))

    def loeschen(self, at, knoten) -> None:
        self.data.readings = [r for r in self.data.readings
                              if (r.at, r.is_node) != (at, knoten)]

    def fenster(self, **mehr) -> dw.DelveWindow:
        return dw.DelveWindow(lambda: self.data, self.eintragen, self.loeschen, **mehr)


def _daten() -> dl.DelveData:
    return dl.DelveData([_trip(-9000, -8000, 60), _trip(0, 600, 34, 70, 72)],
                        [dl.XpGain(t(400), 3_000_000, 300, 72, 90)], [])


def test_two_typed_readings_give_xp_per_sulphite(qapp) -> None:
    quelle = _Quelle(_daten())
    fenster = quelle.fenster()
    quelle.data.xp = [dl.XpGain(t(400), 3_000_000, 400, 72, 90)]
    fenster.metric_combo.setCurrentText("XP per Sulphite")
    assert fenster.chart.bars() == []
    dialog = fenster.reading_dialog
    for stand, tiefe in (("5.000", "60"), ("4,000", "")):
        fenster.add_button.click()
        assert dialog.isVisible()
        fenster.sulphite_edit.setText(stand)
        fenster.depth_edit.setText(tiefe)
        QTest.keyClick(fenster.sulphite_edit, Qt.Key.Key_Return)
        assert not dialog.isVisible()           # eingetragen: zu
    # Je Enter genau eine Ablesung, auch wenn der Dialog Knöpfe hat.
    assert [(r.sulphite, r.depth) for r in quelle.data.readings] == [(5000, 60), (4000, None)]
    assert fenster.sulphite_edit.text() == "" == fenster.depth_edit.text()
    balken, = fenster.chart.bars()
    assert balken.value == pytest.approx(3_000_000 * 300 / 400 / 1000)   # 10–310 s von 0–400
    assert ("1,000", "Sulphite spent · 2K XP each") in [k[:2] for k in fenster.trip_tiles.tiles]


@pytest.mark.parametrize(("sulphite", "tiefe"), [("", ""), ("abc", ""), ("5000", "x")])
def test_nonsense_is_not_recorded(qapp, sulphite, tiefe) -> None:
    quelle = _Quelle(_daten())
    fenster = quelle.fenster()
    fenster.add_button.click()
    fenster.sulphite_edit.setText(sulphite)
    fenster.depth_edit.setText(tiefe)
    fenster.reading_dialog.ok_button.click()
    assert quelle.data.readings == []
    assert fenster.sulphite_edit.text() == sulphite
    assert fenster.reading_dialog.isVisible()          # bleibt offen zum Verbessern


def test_the_reading_fields_sit_behind_a_button(qapp) -> None:
    """Peter, 2026-12-21: "Eingabefelder ins Menü". Seit der Ring liest,
    braucht es sie selten; der Kopf des Fensters bleibt frei."""
    quelle = _Quelle(_daten())
    fenster = quelle.fenster()
    fenster.show()
    assert fenster.sulphite_edit.window() is fenster.reading_dialog
    assert fenster.depth_edit.window() is fenster.reading_dialog
    assert not fenster.reading_dialog.isVisible() and not fenster.reading_dialog.isModal()
    fenster.add_button.click()
    fenster.sulphite_edit.setText("5000")
    QTest.keyClick(fenster.reading_dialog, Qt.Key.Key_Escape)
    assert not fenster.reading_dialog.isVisible() and quelle.data.readings == []
    fenster.add_button.click()
    fenster.reading_dialog.ok_button.click()
    assert [r.sulphite for r in quelle.data.readings] == [5000]
    assert fenster.sulphite_edit.text() == ""
    fenster.close()


def test_only_readings_can_be_removed(qapp) -> None:
    quelle = _Quelle(_daten())
    quelle.eintragen(dl.Reading(t(0), 5000))
    fenster = quelle.fenster()
    fenster.all_events_check.setChecked(True)
    arten = [e.kind for e in fenster._events]
    geloescht = []
    echt, fenster._remove = fenster._remove, lambda *a: geloescht.append(a)
    fenster._loeschen(arten.index(dl.XP))
    fenster._loeschen(-1)                       # keine Zeile markiert
    assert geloescht == []
    fenster._remove = echt
    fenster._loeschen(arten.index(dl.READING))
    assert quelle.data.readings == [] and dl.READING not in [e.kind for e in fenster._events]


def test_latest_follows_a_new_trip_and_a_chosen_one_stays(qapp) -> None:
    quelle = _Quelle(_daten())
    fenster = quelle.fenster()
    assert fenster.trip_combo.currentText() == "Latest trip"
    assert fenster.table.item(0, 1).text() == dl.LEFT
    fenster.all_events_check.setChecked(True)
    assert fenster.table.item(0, 1).text() == dl.LEFT
    quelle.data.trips.append(_trip(5000, None, 75))
    fenster.refresh()
    assert fenster.table.rowCount() == 1 and fenster.table.item(0, 2).text() == "75"
    fenster.trip_combo.setCurrentIndex(fenster.trip_combo.count() - 1)      # der älteste
    quelle.data.trips.append(_trip(9000, None, 80))
    fenster.refresh()
    assert fenster.table.item(1, 2).text() == "60"


def test_all_trips_and_every_metric_can_be_drawn(qapp) -> None:
    quelle = _Quelle(_daten())
    quelle.data.xp.append(dl.XpGain(t(500), -900_000, 100, 72, 90))   # Tod
    fenster = quelle.fenster()
    fenster.trip_combo.setCurrentIndex(1)
    anzahl = {}
    for i, (name, *_rest) in enumerate(dw.METRICS):
        fenster.metric_combo.setCurrentIndex(i)
        fenster.chart.resize(400, 150)
        fenster.chart.grab()
        anzahl[name] = len(fenster.chart.bars())
        rects = fenster.chart._rects()
        assert all(fenster.chart.bar_at(r.center().x()) == n for n, r in enumerate(rects))
    assert anzahl == {"XP per hour": 2, "XP per Sulphite": 0, "Areas per hour, by trip": 2,
                      "Minutes per area": 3, "Depth per hour": 0,
                      "Kills per node": 0, "Minutes per node": 0,
                      "Depth, with the best range": 0, "XP per hour, by depth (all trips)": 0}


def test_an_aborted_trip_does_not_count_as_fast() -> None:
    data = dl.DelveData([_trip(0, 29, 70), _trip(1000, 1600, 70, 71)])
    balken, = dw.areas_per_hour_bars(data)
    assert balken.value == pytest.approx(12)


def test_the_bars_turn_green_with_the_xp_they_promise(qapp) -> None:
    """Peter, 2026-12-20: "mach die Balkenfarbe als Verlauf" — wie der Grund
    der Mini-Karte, für den Level von damals."""
    graph = dw.BarChart()
    flach, mittel, gut = (dw.Bar(t, "", depths=(t, t), level=87) for t in (20, 72, 110))
    heute = dw.Bar(72, "", depths=(72, 72))
    graph.set_bars([flach, mittel, gut, heute, dw.Bar(5, ""), dw.Bar(-5, "")], str, "",
                   is_depth=True, level=85)
    gruen = [graph.colour_of(b).green() for b in (flach, mittel, gut)]
    assert graph.colour_of(flach).name() == dw.OUTSIDE and graph.colour_of(gut).name() == dw.DASH_OK
    assert gruen[0] < gruen[1] < gruen[2]
    assert graph.colour_of(heute).green() > graph.colour_of(mittel).green()  # Level 85: besser
    assert graph.colour_of(graph.bars()[4]).name() == dw.DASH_OK            # ohne Tiefe
    assert graph.colour_of(graph.bars()[5]).name() == dw.DASH_BAD
    # Ohne jeden Level: grün im guten Bereich, sonst grau.
    graph.set_bars([dw.Bar(62, "", depths=(62, 62)), dw.Bar(70, "", depths=(70, 70))], str, "",
                   best=(69, 89), is_depth=True)
    assert [graph.colour_of(b).name() for b in graph.bars()] == [dw.OUTSIDE, dw.DASH_OK]


def test_the_depth_axis_starts_just_below_the_shallowest_bar(qapp) -> None:
    """Peter: "die Achse ab 60" — ab 0 sahen 70 und 80 gleich aus."""
    graph = dw.BarChart()
    graph.resize(400, 200)
    tiefen = [dw.Bar(t, "", depths=(t, t), best=(90, 128)) for t in (74, 81)]
    graph.set_bars(tiefen, str, "", is_depth=True)
    assert graph._grenzen() == (128, 60)
    a, b = graph._rects()
    assert a.bottom() == pytest.approx(graph._plot().bottom())
    assert b.height() / a.height() == pytest.approx((81 - 60) / (74 - 60), rel=0.05)
    graph.set_bars([b._replace(best=None) for b in tiefen], str, "", is_depth=True)   # ohne Band
    assert graph._grenzen() == (81, 60)
    graph.set_bars([dw.Bar(95, "", depths=(95, 95), best=(90, 128))], str, "", is_depth=True)
    assert graph._grenzen() == (128, 80)                          # das Band ganz zu sehen
    graph.set_bars([dw.Bar(3, "", depths=(3, 3))], str, "", is_depth=True)
    assert graph._grenzen() == (3, 0)
    graph.set_bars(tiefen, str, "", is_depth=False)                 # keine Tiefe: ab 0
    assert graph._grenzen() == (81, 0.0)


def test_negative_bars_hang_below_the_zero_line(qapp) -> None:
    graph = dw.BarChart()
    graph.resize(300, 120)
    graph.set_bars([dw.Bar(10, ""), dw.Bar(-5, "")], str, "")
    hoch, tief = graph._rects()
    assert hoch.bottom() == pytest.approx(tief.top())
    assert hoch.height() == pytest.approx(2 * tief.height())


def test_the_csv_has_every_event_with_plain_numbers(tmp_path) -> None:
    data = _daten()
    data.readings.append(dl.Reading(t(20), 5000, 60))
    pfad = tmp_path / "delve.csv"
    dw.export_events(str(pfad), dl.events(data))
    zeilen = list(csv.DictReader(pfad.open(encoding="utf-8-sig"), delimiter=";"))
    assert len(zeilen) == len(dl.events(data))
    assert [z["XP"] for z in zeilen if z["Event"] == dl.XP] == ["3000000"]
    assert [(z["Sulphite"], z["Depth"]) for z in zeilen if z["Event"] == dl.READING] == [
        ("5000", "60")]


# --- Vom Bildschirm lesen ------------------------------------------------ #

BILD = ScreenReading(sulphite=118, depth=0, level=34, node_depth=62, node_level=74, node_cost=217,
                     node_name="Azurite Cavity, Fungal Caverns")


def _warten_bis(bedingung, hoechstens_ms: int) -> bool:
    ende = time.monotonic() + hoechstens_ms / 1000
    while not bedingung() and time.monotonic() < ende:
        QTest.qWait(10)
    return bedingung()


def _abwarten(fenster) -> None:
    """Gelesen wird im Hintergrund, eingetragen gleich nach dem Klick."""
    assert _warten_bis(lambda: fenster._in_arbeit == 0, 5000)
    QTest.qWait(5)


def test_the_key_takes_the_picture_and_the_click_records_it(qapp, monkeypatch) -> None:
    """Peter, 2026-12-24: "ein Bild beim Hotkey" — der Klick nimmt keins
    mehr; eingetragen wird erst mit ihm."""
    quelle = _Quelle(_daten())
    bilder, gelesen, threads = [], [], []

    def lesen(bild, ganz):
        threads.append(threading.current_thread())
        gelesen.append((bild, ganz))
        return BILD
    fenster = quelle.fenster(grab=lambda ganz: bilder.append(ganz) or f"Bild {len(bilder)}",
                             read=lesen)
    monkeypatch.setattr(fenster._hotkey, "held", lambda: True)
    ring = fenster._ring
    ring.start()
    assert ring.isVisible() and bilder == [True]     # das eine Bild: beim Druck
    _abwarten(fenster)
    assert gelesen == [("Bild 1", True)] and quelle.data.readings == []    # noch nicht eingetragen
    QTest.mousePress(ring, Qt.MouseButton.LeftButton)
    assert bilder == [True] and ring.isVisible()     # kein zweites Bild; erst mit dem Loslassen weg
    QTest.mouseRelease(ring, Qt.MouseButton.LeftButton)
    assert not ring.isVisible()
    QTest.qWait(50)
    assert not ring.isVisible()                      # Taste noch unten: kein zweites Bild
    _abwarten(fenster)
    assert gelesen == [("Bild 1", True)] and threads[0] is not threading.main_thread()
    assert fenster._notice.isVisible()
    assert fenster._notice.text == (
        "✓ 118 Sulphite\nAzurite Cavity, Fungal Caverns\n✓ depth 62 · costs 217")
    stand, knoten = quelle.data.readings
    assert (stand.sulphite, stand.depth, stand.level, stand.is_node) == (118, 0, 34, False)
    assert (knoten.sulphite, knoten.depth, knoten.level, knoten.cost) == (None, 62, 74, 217)
    zeile = next(e for e in fenster._events if e.kind == dl.NODE)
    assert zeile.note.startswith("Azurite Cavity, Fungal Caverns · costs 217 Sulphite")
    assert "118 Sulphite, depth 0" in fenster.read_status.text()


def test_the_depth_of_a_node_or_the_base_is_not_where_you_are() -> None:
    data = dl.DelveData([_trip(0, 1800, 70)], [], [
        dl.Reading(t(0), None, 0, 34), dl.Reading(t(60), None, 62, 74, 217),
        dl.Reading(t(120), None, 50), dl.Reading(t(480), None, 51)])
    assert dl.depth_speeds(data) == [(t(480), 10.0)]


def test_removing_a_node_keeps_the_reading_of_the_same_second(tmp_path) -> None:
    konto = "TestAccount#1234"
    for r in dw.readings_from_screen(BILD, t(0)):
        dl.add_reading(konto, r)
    dl.remove_reading(konto, t(0), node=True)
    assert [r.sulphite for r in dl.load(dl.data_path(konto)).readings] == [118]


@pytest.mark.parametrize(("antwort", "meldung"), [
    ((lambda ganz: None, None), "not open"), ((lambda ganz: 1 / 0, None), "failed"),
    ((lambda ganz: "Bild", lambda bild, ganz: ScreenReading()), "no numbers"),
    ((lambda ganz: "Bild", lambda bild, ganz: 1 / 0), "failed")])
def test_a_failed_picture_says_why_and_records_nothing(qapp, antwort, meldung) -> None:
    quelle = _Quelle(_daten())
    fenster = quelle.fenster(grab=antwort[0], read=antwort[1])
    fenster.read_from_game(whole=True)
    _abwarten(fenster)
    assert meldung in fenster.read_status.text()
    assert fenster._notice.isVisible()               # auch im Spiel zu sehen
    assert quelle.data.readings == []


def test_the_button_takes_only_the_corner_and_shows_nothing_in_the_game(qapp) -> None:
    quelle = _Quelle(_daten())
    bilder = []
    fenster = quelle.fenster(grab=lambda ganz: bilder.append(ganz) or "Bild",
                             read=lambda bild, ganz: ScreenReading(sulphite=118))
    schilder = []
    fenster._notice.pop = lambda *was: schilder.append(was)
    fenster.read_button.click()
    _abwarten(fenster)
    assert bilder == [False] and schilder == []
    assert [x.sulphite for x in quelle.data.readings] == [118]


@pytest.mark.parametrize(("gelesen", "zeilen", "gut"), [
    (BILD._replace(sulphite=None), ["✗ your Sulphite was not read"], False),
    (BILD._replace(node_cost=None), ["✓ 118 Sulphite", "✗ the cost was not read"], False),
    (ScreenReading(sulphite=1234), ["✓ 1,234 Sulphite", "no node under the mouse"], True)])
def test_the_notice_names_what_is_missing(gelesen, zeilen, gut) -> None:
    text, ok = dw.notice_text(gelesen)
    assert ok is gut and all(z in text.split("\n") for z in zeilen)


def test_the_ring_stays_away_until_the_key_was_really_released(qapp) -> None:
    """Nach dem Tippen von /kills meldete Windows die gehaltene Taste als
    neuen Druck, der Ring fing auch den zweiten Klick ab (2026-12-20)."""
    unten, ablauf = [True], []
    ring = CursorRing(lambda: unten[0], lambda: ablauf.append("Bild"),
                      lambda: ablauf.append("los") or ring.start())
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert ablauf == ["Bild", "los"] and not ring.isVisible()
    QTest.qWait(40)
    ring.start()
    assert not ring.isVisible()
    unten[0] = False
    QTest.qWait(40)
    unten[0] = True
    ring.start()
    assert ring.isVisible()
    QTest.mousePress(ring, Qt.MouseButton.LeftButton)
    ring.start()                     # Wiederholung mitten im Klick
    QTest.mouseRelease(ring, Qt.MouseButton.LeftButton)
    assert ablauf == ["Bild", "los"] * 2
    ring.stop()


def _kills_fenster(grund: str = "", an: bool = True, **mehr):
    ablauf = []
    fenster = _Quelle(_daten()).fenster(
        grab=lambda ganz: ablauf.append("Bild") or "Bild", read=lambda bild, ganz: BILD,
        send_kills=lambda: ablauf.append("/kills") or grund, kills_on=an, **mehr)
    return fenster, ablauf


def _ring_klick(fenster) -> None:
    fenster._ring.start()
    QTest.mouseClick(fenster._ring, Qt.MouseButton.LeftButton)
    _abwarten(fenster)


def test_one_click_takes_the_picture_first_and_sends_kills_once(qapp) -> None:
    fenster, ablauf = _kills_fenster()
    fenster.read_button.click()
    _abwarten(fenster)
    assert ablauf == ["Bild"]                        # der Knopf tippt nie etwas
    _ring_klick(fenster)
    assert ablauf == ["Bild", "Bild", "/kills"]
    assert fenster._antwort_fehlt.isActive()
    fenster.kills_answered()
    assert not fenster._antwort_fehlt.isActive()


def _vorrat_fenster(vorrat: Supplies, **mehr):
    quelle = _Quelle(_daten())
    fenster = quelle.fenster(grab=lambda ganz: "Bild", read=lambda bild, ganz: BILD,
                             read_supplies=lambda bild: vorrat, **mehr)
    fenster._hotkey.held = lambda: True
    return quelle, fenster


KNAPP = Supplies(474, (1, 9), (2, 3))


@pytest.mark.parametrize(("vorrat", "fehlt"), [
    (KNAPP, "flares 1/9, dynamite 2/3"), (Supplies(1108, (3, 9), (3, 3)), "flares 3/9"),
    (Supplies(1982, (0, 9), (3, 3)), "flares 0/9"),
    (Supplies(414, (9, 9), (3, 3)), ""), (Supplies(), "")])
def test_the_ring_holds_back_without_full_supplies(qapp, vorrat, fehlt) -> None:
    """Überall, nicht nur in der Basis. Peter, 2026-12-20: "Wir sollten den
    Ring-Button auch in der Mine blockieren"."""
    haelt_auf = bool(fehlt)
    gesendet = []
    quelle, fenster = _vorrat_fenster(vorrat, kills_on=True,
                                      send_kills=lambda: gesendet.append(1) or "")
    ring = fenster._ring
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert ring.isVisible() is haelt_auf and gesendet == [1]
    if haelt_auf:
        text = fenster._notice.text
        assert f"Not restocked: {fehlt}\n" in text
        QTest.mouseClick(ring, Qt.MouseButton.LeftButton)        # der zweite Klick: abgefangen
        assert not ring.isVisible() and gesendet == [1]
    _abwarten(fenster)
    assert ("Not restocked" in fenster._notice.text) is haelt_auf
    assert "118 Sulphite" in fenster._notice.text
    stand = next(r for r in quelle.data.readings if not r.is_node)
    assert stand.note == vorrat.text
    ring.stop()


# Ein Paar, nur zusammen und in dieser Reihenfolge aussagekräftig
# (FALLSTRICKE #122): Der erste Test lässt ein Fenster mit laufendem
# /kills-Zeitgeber liegen, wie es viele Tests hier tun, der zweite prüft,
# dass die Autouse-Fixture in conftest.py ihn dazwischen angehalten hat.
_LIEGEN_GELASSEN: list = []


def test_a_window_left_behind_still_waits_for_the_kills_answer(qapp) -> None:
    fenster, _ = _kills_fenster()
    _ring_klick(fenster)
    assert fenster._antwort_fehlt.isActive() and fenster._notice.isVisible()
    _LIEGEN_GELASSEN.append(fenster)


def test_no_timer_of_a_window_left_behind_fires_into_a_later_test(qapp) -> None:
    """Sonst meldete es "No answer to /kills" mitten in einem fremden Test
    und nahm dort einem Tooltip das Fenster weg."""
    if not _LIEGEN_GELASSEN:
        pytest.skip("braucht den Test davor im selben Prozess")
    fenster = _LIEGEN_GELASSEN.pop()
    assert not fenster._antwort_fehlt.isActive()
    assert not fenster._notice.isVisible()


def test_the_way_home_is_never_held_back(qapp) -> None:
    """Peter, 2026-12-20: "Wenn ich zurück in die Basis porten will kommt die
    Meldung bzgl restock auch, was nicht sinnvoll ist"."""
    heim = [True]
    quelle, fenster = _vorrat_fenster(KNAPP, leads_home=lambda bild: heim[0] or 1 / 0)
    ring = fenster._ring
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert not ring.isVisible()
    _abwarten(fenster)
    assert "Not restocked" not in fenster._notice.text
    assert any(r.note == KNAPP.text for r in quelle.data.readings)      # gelesen wird trotzdem
    ring.stop()
    heim[0] = False             # nicht erkannt: Der vorige Klick zählt nicht mehr
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert ring.isVisible()
    _abwarten(fenster)
    ring.stop()


def test_a_fast_double_click_is_held_back_too(qapp) -> None:
    """Der zweite Klick kommt bei Qt als Doppelklick an."""
    _quelle, fenster = _vorrat_fenster(KNAPP)
    bilder = []
    fenster._grab = lambda ganz: bilder.append(ganz) or "Bild"
    ring = fenster._ring
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    QTest.mouseDClick(ring, Qt.MouseButton.LeftButton)
    QTest.mouseRelease(ring, Qt.MouseButton.LeftButton)        # schickt mouseDClick nicht
    assert bilder == [True] and not ring.isVisible()
    _abwarten(fenster)


def test_a_released_key_takes_the_red_ring_away(qapp) -> None:
    unten = [True]
    ring = CursorRing(lambda: unten[0], lambda: True)
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    QTest.qWait(40)
    assert ring.isVisible()
    unten[0] = False
    QTest.qWait(40)
    assert not ring.isVisible()


def _maus(ring, art) -> None:
    """Wie Qt zustellt: auch an ein Fenster, das inzwischen weg ist."""
    mitte = QPointF(ring.rect().center())
    unten = art == QEvent.Type.MouseButtonPress
    QApplication.sendEvent(ring, QMouseEvent(
        art, mitte, ring.mapToGlobal(mitte), Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton if unten else Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier))


@pytest.mark.parametrize("vorher_unten", [False, True])
def test_a_late_click_does_not_lock_the_key(qapp, vorher_unten) -> None:
    """Der zweite Klick auf den roten Ring kam erst an, als die Taste schon
    los und der Ring weg war. Danach tat die Taste nichts mehr (Peter,
    2026-12-26: "gerade funktioniert der Hotkey nicht")."""
    unten, haelt_auf = [True], [True]
    ring = CursorRing(lambda: unten[0], lambda: haelt_auf[0])
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert ring.holding()
    haelt_auf[0] = False             # eingetragen: der Druck ist erledigt
    if vorher_unten:                 # Fenster zu, während die Maus unten ist
        _maus(ring, QEvent.Type.MouseButtonPress)
        ring.stop()
    else:
        unten[0] = False
        QTest.qWait(40)
        assert not ring.isVisible()
        _maus(ring, QEvent.Type.MouseButtonPress)
    _maus(ring, QEvent.Type.MouseButtonRelease)
    unten[0] = True
    ring.start()
    assert ring.isVisible()
    ring.stop()


def test_the_red_ring_is_red(qapp) -> None:
    ring = CursorRing(lambda: True, lambda: True)
    ring.start()
    farben = []
    for _ in range(2):
        bild = ring.grab().toImage()
        farben.append({bild.pixelColor(x, 38).name() for x in range(38)})
        QTest.mousePress(ring, Qt.MouseButton.LeftButton)
        QTest.mouseRelease(ring, Qt.MouseButton.LeftButton)
        if not ring.isVisible():
            break
    assert dw.DASH_BAD not in farben[0] and dw.DASH_BAD in farben[1]
    ring.stop()


def test_a_failed_supplies_reading_costs_nothing(qapp) -> None:
    quelle, fenster = _vorrat_fenster(KNAPP)
    fenster._read_supplies = lambda bild: 1 / 0
    fenster._ring.start()
    QTest.mouseClick(fenster._ring, Qt.MouseButton.LeftButton)
    _abwarten(fenster)
    assert not fenster._ring.isVisible() and len(quelle.data.readings) == 2


def test_the_last_seen_supplies_have_a_fixed_place(qapp) -> None:
    """Peter, 2026-12-20: "Seh ich mein Azurite und Co im PV irgendwo?\""""
    _quelle, fenster = _vorrat_fenster(KNAPP)
    assert fenster.supply_tiles.isHidden()              # noch nie gelesen
    fenster._ring.start()
    QTest.mouseClick(fenster._ring, Qt.MouseButton.LeftButton)
    _abwarten(fenster)
    assert not fenster.supply_tiles.isHidden()
    stand = next(r for r in _quelle.data.readings if not r.is_node)       # erfundene Uhrzeit
    assert [(k.value, k.caption, k.tone) for k in fenster.supply_tiles.tiles] == [
        ("118", f"Sulphite · {stand.at:%Y-%m-%d %H:%M}", dt.OK), ("474", "Azurite", dt.OK),
        ("1/9", "flares", dt.BAD), ("2/3", "dynamite", dt.WARN)]
    # Ohne Lese-Knopf liest niemand den Vorrat.
    quelle = _Quelle(_daten())
    quelle.data.readings = [dl.Reading(t(0), 118, note="Azurite 474")]
    assert quelle.fenster().supply_tiles.isHidden()


def test_the_supplies_take_the_newest_reading_and_date_an_old_one() -> None:
    alt = dl.Reading(t(0), 900, note="Azurite 1,474 · flares 1/9")
    neu = dl.Reading(t(60), None, note="Azurite 480")
    knoten = dl.Reading(t(90), None, 74, 77, 217, "Azurite Vault")
    ohne = dl.Reading(t(120), 683)
    assert dt.supply_tiles([alt, neu, knoten, ohne], t(200)) == [
        dt.Tile("480", "Azurite", tip=dt.supply_tiles([neu], t(200))[0].tip)]
    sulphite, azurite, flares = dt.supply_tiles([alt], t(86400))
    assert sulphite.caption == f"Sulphite · {t(0):%Y-%m-%d %H:%M}" and azurite.value == "1,474"
    assert f"{t(0):%Y-%m-%d %H:%M}" in flares.tip
    assert dt.supply_tiles([knoten, ohne], t(200)) == []


@pytest.mark.parametrize(("da", "voll", "stufe"), [
    (9, 9, dt.OK), (10, 9, dt.OK), (8, 9, dt.WARN), (5, 10, dt.WARN), (2, 3, dt.WARN),
    (4, 9, dt.BAD), (3, 10, dt.BAD), (1, 3, dt.BAD), (0, 9, dt.BAD)])
def test_short_supplies_turn_yellow_then_red(da, voll, stufe) -> None:
    """Peter, 2026-12-20: "Ich bin mit fast leeren Flares losgerannt"."""
    assert dt._stufe(da, voll) == stufe


def test_the_trip_in_tiles(qapp) -> None:
    data = _tiefen_daten()
    zeit, xp, sulphite, tode, bester = dt.trip_tiles(data, 86)
    assert zeit[:2] == ("33:20", "in the mine · 2 areas")             # die Basis zählt nicht
    assert xp[:2] == ("58M/h", "XP · 5M in total")
    assert sulphite[:2] == ("400", "Sulphite spent · 14K XP each")
    assert tode == dt.Tile("1", "death", dt.BAD)
    assert bester[:2] == ("74–113", "best depth for level 86")
    data.trips[1].deaths = []
    assert dt.trip_tiles(data)[-1] == dt.Tile("0", "deaths")         # ohne Level kein Bereich
    assert dt.trip_tiles(dl.DelveData()) == [dt.Tile("–", "no Delve trips in the game log yet")]


def test_tiles_in_colour_and_only_the_new_ones_are_seen(qapp) -> None:
    reihe = dt.TileRow()
    reihe.show_tiles([dt.Tile("3/10", "flares", dt.BAD), dt.Tile("9/9", "flares")])
    rot, normal = (reihe._aufbau.itemAt(i).widget().findChild(dt.QLabel, "value")
                   for i in range(2))
    dunkel = reihe.palette().color(dt.QPalette.ColorRole.Window).lightnessF() < 0.5
    assert dt.TONE_COLORS[dunkel][dt.BAD] in rot.styleSheet() and normal.styleSheet() == ""
    alte = [reihe._aufbau.itemAt(i).widget() for i in range(2)]
    reihe.show_tiles([dt.Tile("2", "deaths", dt.BAD)])
    assert reihe._aufbau.count() == 1 and all(w.isHidden() for w in alte)
    reihe.show_tiles([])
    assert reihe.isHidden()


def test_the_supplies_are_not_taken_for_the_name_of_a_node() -> None:
    data = dl.DelveData([_trip(0, 1000, 74)], [], [
        dl.Reading(t(100), 900, note="Azurite 474 · flares 1/9"), dl.Reading(t(200), 683)])
    assert dl.nodes(data)[0].name == ""
    assert any(e.note.startswith("Azurite 474 · flares 1/9 · 217 Sulphite") for e in dl.events(data))


def test_kills_is_off_unless_chosen(qapp) -> None:
    gemerkt = []
    fenster, ablauf = _kills_fenster(an=False, save_kills_on=gemerkt.append)
    _ring_klick(fenster)
    assert ablauf == ["Bild"]
    fenster.kills_check.setChecked(True)
    assert gemerkt == [True]


def test_the_notice_says_when_kills_was_not_sent_or_not_answered(qapp) -> None:
    fenster, _ablauf = _kills_fenster("Alt is held down")
    _ring_klick(fenster)
    text = fenster._notice.text
    assert "118 Sulphite" in text and "/kills was not sent: Alt is held down." in text
    assert not fenster._antwort_fehlt.isActive()
    fenster._ring.stop()
    fenster._send_kills = lambda: ""
    fenster._antwort_fehlt.setInterval(300)
    _ring_klick(fenster)
    assert "not sent" not in fenster._notice.text
    assert _warten_bis(lambda: "No answer" in fenster._notice.text, 2000)


def test_kills_show_the_difference_within_a_trip() -> None:
    trip = _trip(0, 600, 34, 70)
    trip.kills = [(t(20), 81_286), (t(200), 81_507)]
    zeilen = [e.note for e in dl.events(dl.DelveData([trip])) if e.kind == dl.KILLS]
    assert zeilen == ["81,286 monsters in total", "+221 since the last one · 81,507 monsters in total"]


def test_the_ring_goes_when_the_key_is_released(qapp) -> None:
    unten = [True]
    ring = CursorRing(lambda: unten[0], lambda: None)
    ring.start()
    QTest.qWait(40)
    assert ring.isVisible()
    QTest.mousePress(ring, Qt.MouseButton.LeftButton)
    unten[0] = False
    QTest.qWait(40)
    assert ring.isVisible()          # mitten im Klick nicht, das Spiel bekäme die Hälfte
    QTest.mouseRelease(ring, Qt.MouseButton.LeftButton)
    assert not ring.isVisible()
    unten[0] = True
    ring.start()
    unten[0] = False
    QTest.qWait(40)
    assert not ring.isVisible()


def test_without_text_recognition_there_is_no_button(qapp) -> None:
    assert not hasattr(_Quelle(_daten()).fenster(), "read_button")


F8, F9 = "key:2:119:Ctrl+F8", "key:0:120:F9"


def test_a_key_chosen_earlier_stays_in_the_list(qapp) -> None:
    for gespeichert, text in ((F8, "Ctrl+F8"), ("F7", "F7"), ("^", "^ (key left of 1)")):
        fenster = _Quelle(_daten()).fenster(grab=lambda ganz: None, hotkey=gespeichert)
        assert fenster.hotkey_combo.currentText() == text
        assert fenster.hotkey_combo.count() == (3 if gespeichert == "^" else 4)


def test_the_key_area_is_framed_in_red(qapp) -> None:
    """Peter, 2026-12-20: "Umrande den Key-Bereich mit rot. Das ist wichtig
    sonst kapiert das niemand." """
    fenster = _Quelle(_daten()).fenster(grab=lambda ganz: None, send_kills=lambda: "")
    for teil in (fenster.hotkey_combo, fenster.ring_help, fenster.kills_check):
        assert fenster.key_frame.isAncestorOf(teil)
    assert not fenster.key_frame.isAncestorOf(fenster.read_button)
    dunkel = fenster.palette().color(dw.QPalette.ColorRole.Window).lightnessF() < 0.5
    assert f"solid {dw.KEY_FRAME_COLORS[dunkel]}" in fenster.key_frame.styleSheet()


def test_the_ring_explains_itself(qapp) -> None:
    """Nicht modal: Wer die Schritte ausprobiert, hat die Hilfe offen, und ein
    modales Fenster sperrte den Ring."""
    fenster = _Quelle(_daten()).fenster(grab=lambda ganz: None)
    fenster.ring_help.click()
    hilfe = fenster._ring_hilfe
    assert hilfe.isVisible() and hilfe.text() == dw.RING_HELP
    assert hilfe.windowModality() == Qt.WindowModality.NonModal
    assert QApplication.activeModalWidget() is None
    assert hilfe.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    fenster.ring_help.click()                         # kein zweites Fenster
    assert fenster._ring_hilfe is hilfe
    hilfe.close()
    # Peter, 2026-12-20: erst der Tooltip des Spiels, dann die Taste, dann
    # der Doppelklick.
    text = dw.RING_HELP
    assert text.index("tooltip") < text.index("hold the ring key") < text.index("Double-click")
    # Und zurück ins Lager auch mit dem Ring, sonst hat der letzte Knoten kein Ende.
    assert text.index("Let go") < text.index("7. Going back to the camp")


def test_the_key_is_ours_only_while_the_window_is_open_and_the_game_in_front(
        qapp, monkeypatch) -> None:
    """Sonst ließe sich in keinem Programm mehr ein "^" tippen."""
    vorn, belegt, gemerkt = [False], [None], []

    class _Taste:
        def __init__(self, _callback) -> None:
            pass

        active = property(lambda self: belegt[0] is not None)

        def register(self, name) -> bool:
            if name == F9:
                return False
            belegt[0] = name
            return True

        def unregister(self) -> None:
            belegt[0] = None
    monkeypatch.setattr(dw, "GlobalHotkey", _Taste)
    monkeypatch.setattr(dw, "game_is_foreground", lambda: vorn[0])
    fenster = _Quelle(_daten()).fenster(grab=lambda ganz: None, save_hotkey=gemerkt.append)
    vorn[0] = True
    fenster._taste_abgleichen()
    assert belegt == [None]                          # Fenster noch zu
    vorn[0] = False
    fenster.show()
    assert belegt == [None]
    vorn[0] = True
    assert _warten_bis(lambda: belegt == ["^"], 2000)     # die Vorgabe, von selbst
    fenster._key_free = lambda: False                # in Kingsmarch (§4.84)
    fenster._taste_abgleichen()
    assert belegt == [None]
    fenster._key_free = lambda: True
    fenster._taste_abgleichen()
    assert belegt == ["^"]
    vorn[0] = False
    assert _warten_bis(lambda: belegt == [None], 2000)
    antworten = [F9, F8, F8, ""]
    fenster._taste_fragen = lambda: antworten.pop(0)
    fenster.hotkey_combo.setCurrentText("Choose a key…")
    assert gemerkt == [F9] and "F9 is already used" in fenster.read_status.text()
    fenster.hotkey_combo.setCurrentText("Choose a key…")
    assert belegt == [None] and fenster.read_status.text() == ""
    # Nur EINE frei gewählte steht in der Liste, und sie steht vor "Choose".
    assert [fenster.hotkey_combo.itemText(i) for i in range(fenster.hotkey_combo.count())] == [
        "No key", "^ (key left of 1)", "Ctrl+F8", "Choose a key…"]
    fenster.hotkey_combo.setCurrentText("Choose a key…")      # dieselbe noch einmal
    assert fenster.hotkey_combo.count() == 4 and fenster.hotkey_combo.currentText() == "Ctrl+F8"
    vorn[0] = True
    fenster._taste_abgleichen()
    assert belegt == [F8]
    fenster.hotkey_combo.setCurrentIndex(0)
    assert gemerkt[-1] == "" and belegt == [None]
    fenster.hotkey_combo.setCurrentText("Choose a key…")      # abgebrochen
    assert fenster.hotkey_combo.currentIndex() == 0 and gemerkt[-1] == "" and not antworten
    fenster.hotkey_combo.setCurrentText("Ctrl+F8")
    assert belegt == [F8]
    fenster.close()
    assert belegt == [None] and not fenster._wache.isActive()


# --- Mini-Karte (§delve_map) --------------------------------------------- #

class _Karten:
    def __init__(self) -> None:
        self.mine, self.dazu = MineMap(), []

    def load(self, league=None) -> MineMap:
        return self.mine

    def add(self, section) -> bool:
        self.dazu.append(section)
        self.mine = MineMap({(0, 620)}, {(0, 620)}, (10, 620))
        return True


def test_a_click_on_the_ring_adds_to_the_map(qapp) -> None:
    karten, quelle = _Karten(), _Quelle(_daten())
    teil = Section(frozenset({(0, 0)}), frozenset(), (-1, -1, 1, 1))
    fenster = quelle.fenster(grab=lambda ganz: "Bild", maps=karten,
                             read=lambda bild, ganz: BILD._replace(chart=teil if ganz else None))
    fenster.read_from_game()
    _abwarten(fenster)
    assert karten.dazu == [] and fenster.minimap._mine.empty
    fenster.read_from_game(whole=True)
    _abwarten(fenster)
    assert karten.dazu == [teil]
    assert fenster.minimap._mine.here == (10, 620)


class _Unplatzierbar(_Karten):
    def add(self, section) -> bool:
        self.dazu.append(section)
        return False


_TEIL = Section(frozenset({(0, 0)}), frozenset(), (-1, -1, 1, 1))
_OHNE_KNOTEN = dict(node_depth=None, node_level=None, node_cost=None, node_name="")


@pytest.mark.parametrize(("gelesen", "heim", "karten", "fehlt"), [
    (BILD._replace(chart=_TEIL), False, _Karten, []),               # alles da
    (BILD._replace(chart=_TEIL), False, _Unplatzierbar, ["map"]),   # 2026-12-21, Tiefe 2
    (BILD, False, _Karten, ["map"]),                                # keine Karte gefunden
    (BILD._replace(chart=_TEIL, **_OHNE_KNOTEN), True, _Unplatzierbar, []),     # Heimweg
    (BILD._replace(**_OHNE_KNOTEN), False, _Karten,
     ["node_depth", "node_level", "node_cost", "node_name"]),
    (BILD._replace(sulphite=None, **_OHNE_KNOTEN), True, _Karten, ["sulphite"])])
def test_a_picture_is_kept_when_something_was_missing(qapp, gelesen, heim, karten,
                                                     fehlt) -> None:
    """Auch, wenn die Karte es nicht unterbringen konnte: Am 2026-12-21 kam
    ein Klick auf Tiefe 2 nicht hinein, und das Bild war weg, weil alle
    Zahlen gelesen waren. Beim Heimweg fehlt der Knoten zu Recht."""
    aufgehoben, gefragt = [], []
    fenster = _Quelle(_daten()).fenster(
        grab=lambda ganz: "Bild", maps=karten(), read=lambda bild, ganz: gelesen,
        leads_home=lambda bild: gefragt.append(bild) or heim,
        keep=lambda bild, was: aufgehoben.append((bild, was)))
    fenster._taste_gedrueckt()              # voller Vorrat: Der Heimweg wird trotzdem erkannt
    fenster._ring_geklickt()
    fenster._nach_dem_klick()               # losgelassen
    _abwarten(fenster)
    _warten_bis(lambda: aufgehoben, 300 if fehlt else 0)
    assert gefragt == ["Bild"]
    assert aufgehoben == ([("Bild", fehlt)] if fehlt else [])


def test_the_button_keeps_a_picture_only_without_sulphite(qapp) -> None:
    aufgehoben = []
    lesen = [BILD._replace(node_depth=None), ScreenReading()]
    fenster = _Quelle(_daten()).fenster(grab=lambda ganz: "Ecke", maps=_Unplatzierbar(),
                                        read=lambda bild, ganz: lesen.pop(0),
                                        keep=lambda bild, was: aufgehoben.append(was))
    for _ in range(2):
        fenster.read_from_game()
        _abwarten(fenster)
    _warten_bis(lambda: aufgehoben, 300)    # keep läuft auf dem Lese-Thread
    assert aufgehoben == [["sulphite"]]


def test_a_narrow_window_keeps_the_room_for_the_table(qapp) -> None:
    fenster = _Quelle(_daten()).fenster(grab=lambda ganz: None, maps=_Karten())
    fenster.show()
    assert fenster.minimap.isVisible()
    tabelle = fenster.table.width()
    fenster.resize(100, 600)                # so schmal, wie es geht
    qapp.processEvents()
    assert not fenster.minimap.isVisible()
    assert fenster.table.width() > fenster.width() - 40 and fenster.width() > 400
    fenster.resize(fenster.width() + 200, 600)
    qapp.processEvents()
    assert fenster.minimap.isVisible() and fenster.table.width() < tabelle + 200
    fenster.close()


@pytest.mark.parametrize(("besucht", "satz"), [
    (True, "already visited"), (False, "no path to this node yet"),
    (None, "no cost shown: already visited, or no path to it yet")])
def test_the_notice_says_why_a_node_costs_nothing(besucht, satz) -> None:
    """Peter, 2026-12-26: Ein nicht erreichbarer Knoten hieß "already visited"."""
    text, gut = dw.notice_text(ScreenReading(sulphite=56, no_cost=True, visited=besucht))
    assert text == f"✓ 56 Sulphite\n{satz}" and gut


def test_without_the_ring_there_is_no_map(qapp) -> None:
    assert _Quelle(_daten()).fenster(maps=_Karten()).minimap is None


def test_the_restock_warning_is_coloured_and_easy_to_scan() -> None:
    """Peter, 2026-12-24: das Restock-Fenster sei "nicht schnell erfassbar
    ... bring evtl etwas Farbe da rein". Was fehlt rot mit ✗, was voll ist
    grün mit ✓, die Überschrift groß."""
    from poe_view.ui import delve_window as dw
    html = dw.restock_html(Supplies(1108, (3, 9), (3, 3)), "✓ 118 Sulphite\nA <b> & C")
    assert "NOT RESTOCKED" in html
    flares, dynamite = html.split("Flares")[1], html.split("Dynamite")[1]
    assert f"color:{dw._ROT}" in flares.split("</tr>")[0] and "3 / 9" in flares and "✗" in flares.split("</tr>")[0]
    assert f"color:{dw._GRUEN}" in dynamite.split("</tr>")[0] and "3 / 3" in dynamite
    assert "Click the node again to go anyway" in html
    # Wie die Vorratskacheln: fehlt nur ein wenig, gelb.
    knapp = dw.restock_html(Supplies(1108, (6, 9), (3, 3)), "")
    assert f"color:{dw._GELB}" in knapp.split("Flares")[1].split("</tr>")[0]
    # Das Gelesene darunter, maskiert; das Häkchen grün.
    assert "A &lt;b&gt; &amp; C" in html
    assert f'<span style="color:{dw._GRUEN}; font-weight:700">✓</span> 118 Sulphite' in html


@pytest.mark.parametrize("noch_da", [False, True])
def test_the_notice_never_shows_the_previous_text(qapp, monkeypatch, noch_da) -> None:
    """Gemalt wird sofort, und zu sehen ist er erst danach (Peter,
    2026-12-26: "zuerst noch der alte dargestellt"). Ohne Ereignisschleife
    dazwischen: Nach dem Hinweis baut sich erst das Delve-Fenster neu auf.

    Ein eben erst gezeigtes Fenster malt offscreen nie sofort, unter Windows
    durch ``UpdateWindow`` schon (nativ gemessen, FALLSTRICKE #132); hier
    zählt dann nur, dass ``paint_now`` an der richtigen Stelle kommt."""
    verlauf = []
    echt = delve_ring.paint_now
    monkeypatch.setattr(delve_ring, "paint_now",
                        lambda f: (verlauf.append(("jetzt", f.text)), echt(f)))

    class Mitschrift(Notice):
        def paintEvent(self, ereignis) -> None:  # noqa: N802 — Qt-Name
            verlauf.append(("gemalt", self.text))
            super().paintEvent(ereignis)

        def show(self) -> None:
            verlauf.append(("gezeigt", self.text))
            super().show()

        def setWindowOpacity(self, wert: float) -> None:  # noqa: N802 — Qt-Name
            verlauf.append(("Deckkraft", wert))
            super().setWindowOpacity(wert)

    hinweis = Mitschrift()
    hinweis.pop("alt", False, QPoint(300, 300))
    qapp.processEvents()
    if not noch_da:
        hinweis.hide()
        qapp.processEvents()
    verlauf.clear()
    hinweis.pop("neu", True, QPoint(500, 300))
    assert verlauf[0] == ("Deckkraft", 0) and verlauf[-1] == ("Deckkraft", 1)
    assert verlauf.index(("gezeigt", "neu")) < verlauf.index(("jetzt", "neu"))
    assert ("gemalt", "alt") not in verlauf
    assert not noch_da or ("gemalt", "neu") in verlauf
    assert hinweis.isVisible() and hinweis.windowOpacity() == 1


def test_the_notice_shows_the_coloured_form_only_when_held_back(qapp) -> None:
    quelle, fenster = _vorrat_fenster(KNAPP)
    ring = fenster._ring
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert fenster._notice.label.textFormat() == Qt.TextFormat.RichText
    assert "NOT RESTOCKED" in fenster._notice.label.text()
    assert "Not restocked: flares 1/9, dynamite 2/3" in fenster._notice.text
    ring.stop()
    voll, fenster2 = _vorrat_fenster(Supplies(414, (9, 9), (3, 3)))
    ring2 = fenster2._ring
    ring2.start()
    QTest.mouseClick(ring2, Qt.MouseButton.LeftButton)
    _abwarten(fenster2)
    assert fenster2._notice.label.textFormat() == Qt.TextFormat.PlainText
    ring2.stop()


# --- Wie viel fehlen darf, nach den Kosten der Strecke ---------------------- #

def test_the_allowance_follows_the_length_of_the_trip() -> None:
    """Peter: "Wir müssen die Sulphitegrenze dynamisch in Abhängigkeit der
    Tiefe machen" — Kosten ÷ Grundpreis der Tiefe ist die Länge der
    gestrichelten Linie: 1,0 kurz, 1,9 mittel, 2,7 lang (gemessen an seinen
    44 Knoten). (Flares, Dynamit), die fehlen dürfen."""
    from poe_view.ui import delve_window as dw
    assert dw.allowed_missing(358, 95) == (2, 1)        # 1,0× auf Tiefe 95
    assert dw.allowed_missing(680, 93) == (1, 1)        # 1,9×
    assert dw.allowed_missing(872, 86) == (0, 0)        # 2,7×
    assert dw.allowed_missing(217, 62) == dw.allowed_missing(358, 95)   # gleiche Länge, andere Tiefe
    assert dw.allowed_missing(17, 64) == (2, 1)         # schon erkundet, fast umsonst
    assert dw.allowed_missing(None, 95) == dw.allowed_missing(358, None) == (0, 0)
    assert dw.allowed_missing(358, 0) == (0, 0)         # Basis: kein Grundpreis
    v = Supplies(500, (10, 11), (3, 4))
    assert dw.too_short(v, (1, 1)) == ""
    assert dw.too_short(v, (0, 0)) == "flares 10/11, dynamite 3/4"
    assert dw.too_short(Supplies(500, (11, 11), (2, 4)), (2, 1)) == "dynamite 2/4"


def _strecke(vorrat: Supplies, kosten: int | None, fehler: bool = False):
    quelle = _Quelle(_daten())

    def lesen(bild, ganz):
        if fehler:
            raise RuntimeError("OCR kaputt")
        return BILD._replace(node_cost=kosten)

    fenster = quelle.fenster(grab=lambda ganz: "Bild", read=lesen,
                             read_supplies=lambda bild: vorrat)
    fenster._hotkey.held = lambda: True
    ring = fenster._ring
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    return fenster, ring


def test_a_short_trip_with_one_flare_missing_lets_you_go(qapp) -> None:
    fenster, ring = _strecke(Supplies(500, (10, 11), (3, 3)), 217)
    # Bis die Kosten gelesen sind, hält der Ring — aber nicht rot.
    assert ring.isVisible() and ring._wartet
    _abwarten(fenster)
    assert not ring.isVisible()
    assert "Not restocked" not in fenster._notice.text
    ring.stop()


def test_a_long_trip_with_one_flare_missing_warns(qapp) -> None:
    fenster, ring = _strecke(Supplies(500, (10, 11), (3, 3)), 590)     # 2,7× auf Tiefe 62
    _abwarten(fenster)
    assert ring.holding() and not ring._wartet
    assert "Not restocked: flares 10/11 for a long trip (590 Sulphite)" in fenster._notice.text
    assert "Long trip (2.7× the depth's base cost) — needs full supplies" in fenster._notice.label.text()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)          # trotzdem los
    assert not ring.isVisible()
    ring.stop()


def test_a_middle_trip_allows_exactly_one(qapp) -> None:
    eins, ring1 = _strecke(Supplies(500, (10, 11), (3, 3)), 323)
    _abwarten(eins)
    assert not ring1.isVisible()
    ring1.stop()
    zwei, ring2 = _strecke(Supplies(500, (9, 11), (3, 3)), 323)
    _abwarten(zwei)
    assert ring2.holding()
    assert ("Medium trip (1.5× the depth's base cost) — up to 1 flare and 1 dynamite may be missing"
            in zwei._notice.label.text())
    ring2.stop()


def test_unread_trip_costs_mean_full_supplies(qapp) -> None:
    for kosten, fehler in ((None, False), (217, True)):
        fenster, ring = _strecke(Supplies(500, (10, 11), (3, 3)), kosten, fehler)
        _abwarten(fenster)
        assert ring.holding(), (kosten, fehler)
        assert "Not restocked: flares 10/11" in fenster._notice.text
        ring.stop()


def test_much_missing_warns_at_once_without_waiting(qapp) -> None:
    fenster, ring = _strecke(Supplies(500, (8, 11), (3, 3)), 100)
    assert ring.holding() and not ring._wartet
    assert "More missing than any trip allows" in fenster._notice.label.text()
    _abwarten(fenster)
    ring.stop()


def test_a_second_click_while_waiting_was_held_back_and_says_so_in_red(qapp) -> None:
    """Peter, 2026-12-24: grün angezeigt, "obwohl der Start durch fehlen von
    Explosives verhindert wurde". Der Ring nahm beide Klicks, das Spiel
    keinen: Der Hinweis ist rot und sagt, was fehlt."""
    fenster, ring = _strecke(Supplies(500, (10, 11), (3, 3)), 590)
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert not ring.isVisible()
    _abwarten(fenster)
    assert "Not restocked: flares 10/11 for a long trip (590 Sulphite)" in fenster._notice.text
    assert "NOT RESTOCKED" in fenster._notice.label.text()
    ring.stop()


def test_a_second_click_while_waiting_on_enough_supplies_asks_to_click_again(qapp) -> None:
    fenster, ring = _strecke(Supplies(500, (10, 11), (3, 3)), 217)
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    _abwarten(fenster)
    assert "Not restocked" not in fenster._notice.text
    assert "click the node again to start" in fenster._notice.text
    assert "#c05b4d" in fenster._notice.label.styleSheet()      # roter Rahmen
    ring.stop()


# --- Das Bild beim Hotkey, das Schild neben dem Ring ------------------------ #

def _druck(vorrat: Supplies, kosten: int | None = 217, heim: bool = False):
    quelle = _Quelle(_daten())
    bilder = []
    fenster = quelle.fenster(grab=lambda ganz: bilder.append(ganz) or "Bild",
                             read=lambda bild, ganz: BILD._replace(node_cost=kosten),
                             read_supplies=lambda bild: vorrat,
                             leads_home=lambda bild: heim)
    fenster._hotkey.held = lambda: True
    fenster._ring.start()
    return quelle, fenster, fenster._ring, bilder


def _schild(ring) -> str:
    return ring._badge.label.text() if ring._badge.isVisible() else ""


def test_the_badge_shows_the_supplies_right_after_the_key(qapp) -> None:
    """Peter: "rechts neben dem Ring das Ergebnis anzeigen: Haken/Kreuz bei
    Flare/Dynamite"."""
    from poe_view.ui import delve_window as dw
    quelle, fenster, ring, bilder = _druck(Supplies(500, (11, 11), (3, 3)))
    assert bilder == [True]
    assert _schild(ring).count("✓") == 2 and "🔥" in _schild(ring) and "🧨" in _schild(ring)
    # Untereinander, Flares oben (Peter).
    assert _schild(ring).index("🔥") < _schild(ring).index("<br>") < _schild(ring).index("🧨")
    assert not ring._gesperrt
    _abwarten(fenster)
    ring.stop()
    assert not ring._badge.isVisible()                  # geht mit dem Ring
    assert dw.supply_badge_html(Supplies(1, (8, 11), (3, 3)), None, True).count("✗") == 1


def test_a_long_trip_turns_the_ring_red_before_the_click(qapp) -> None:
    quelle, fenster, ring, _ = _druck(Supplies(500, (10, 11), (3, 3)), kosten=590)
    assert "…" in _schild(ring) and not ring._gesperrt   # wartet auf die Kosten
    _abwarten(fenster)
    assert "✗" in _schild(ring) and ring._gesperrt       # vor dem Klick schon rot
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert ring.holding() and not ring._wartet           # hält sofort, ohne zu warten
    QTest.qWait(5)
    assert "for a long trip (590 Sulphite)" in fenster._notice.text
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)    # trotzdem los
    assert not ring.isVisible()
    ring.stop()


def test_a_short_trip_known_before_the_click_lets_you_go_at_once(qapp) -> None:
    quelle, fenster, ring, _ = _druck(Supplies(500, (10, 11), (3, 3)), kosten=217)
    _abwarten(fenster)
    assert "…" not in _schild(ring) and "✗" not in _schild(ring) and not ring._gesperrt
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert not ring.isVisible()                          # keine Sekunde mehr warten
    QTest.qWait(5)
    assert any(r.is_node for r in quelle.data.readings)
    ring.stop()


def test_letting_go_without_a_click_records_nothing(qapp) -> None:
    """Wer die Taste ohne Klick loslässt, hat keinen Knoten gewählt."""
    quelle, fenster, ring, bilder = _druck(Supplies(500, (11, 11), (3, 3)))
    _abwarten(fenster)
    ring.stop()
    assert quelle.data.readings == []
    ring.start()                                         # der nächste Druck: neues Bild
    assert bilder == [True, True]
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    _abwarten(fenster)
    assert len([r for r in quelle.data.readings if r.is_node]) == 1
    ring.stop()


def test_a_picture_of_an_old_press_is_thrown_away(qapp) -> None:
    quelle, fenster, ring, _ = _druck(Supplies(500, (11, 11), (3, 3)))
    alt = fenster._druck
    ring.stop()
    ring.start()                                         # neuer Druck, bevor das alte Bild fertig ist
    assert fenster._druck is not alt
    _abwarten(fenster)
    assert quelle.data.readings == []
    ring.stop()


def test_no_badge_on_the_way_home(qapp) -> None:
    quelle, fenster, ring, _ = _druck(Supplies(500, (2, 11), (0, 3)), heim=True)
    assert _schild(ring) == "" and not ring._gesperrt
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    assert not ring.isVisible()
    _abwarten(fenster)
    ring.stop()


def test_a_clicked_node_is_recorded_even_if_the_key_comes_again_before_it_is_read(qapp) -> None:
    """Geklickt, solange das Bild noch gelesen wurde, und gleich wieder die
    Taste: Der angeklickte Knoten gehört eingetragen, mit SEINEM Vorrat."""
    quelle = _Quelle(_daten())
    halt = threading.Event()
    vorraete = [Supplies(500, (11, 11), (3, 3)), Supplies(400, (7, 11), (3, 3))]

    def lesen(bild, ganz):
        if bild == "Bild 1":
            halt.wait(2)
        return BILD
    bilder = []
    fenster = quelle.fenster(grab=lambda ganz: bilder.append(ganz) or f"Bild {len(bilder)}",
                             read=lesen, read_supplies=lambda bild: vorraete.pop(0))
    fenster._hotkey.held = lambda: True
    ring = fenster._ring
    ring.start()
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)     # Bild 1 noch nicht gelesen
    ring.stop()
    ring.start()                                          # der nächste Druck
    halt.set()
    _abwarten(fenster)
    knoten = [r for r in quelle.data.readings if r.is_node]
    assert len(knoten) == 1
    stand = [r for r in quelle.data.readings if not r.is_node]
    assert stand and "flares 11/11" in stand[0].note
    ring.stop()


def test_an_old_press_does_not_decide_for_the_current_one(qapp) -> None:
    """Druck 1 (kurze Strecke) ohne Klick, Druck 2 (lange Strecke): Das
    späte Ergebnis von Druck 1 darf Druck 2 nicht freigeben."""
    quelle = _Quelle(_daten())
    halt = threading.Event()

    def lesen(bild, ganz):
        if bild == "Bild 1":
            halt.wait(2)
            return BILD._replace(node_cost=100)
        return BILD._replace(node_cost=590)
    bilder = []
    fenster = quelle.fenster(grab=lambda ganz: bilder.append(ganz) or f"Bild {len(bilder)}",
                             read=lesen, read_supplies=lambda bild: Supplies(500, (10, 11), (3, 3)))
    fenster._hotkey.held = lambda: True
    ring = fenster._ring
    ring.start()
    ring.stop()                                           # losgelassen, ohne Klick
    ring.start()
    halt.set()
    _abwarten(fenster)
    assert ring._gesperrt and "✗" in ring._badge.label.text()
    assert quelle.data.readings == []
    ring.stop()



def test_the_click_lets_the_ring_go_before_anything_is_recorded(qapp) -> None:
    """Peter, 2026-12-24: "Der Doppelklick funktioniert nicht mehr" — das
    Eintragen baute mitten im ersten Klick das Fenster neu, der Ring ging
    zu spät weg, und der zweite Klick traf ihn statt das Spiel."""
    quelle, fenster, ring, _ = _druck(Supplies(500, (11, 11), (3, 3)))
    _abwarten(fenster)                          # das Bild ist vor dem Klick gelesen
    beim_eintragen = []
    eintragen = fenster._add
    fenster._add = lambda ablesung: beim_eintragen.append(ring.isVisible()) or eintragen(ablesung)
    QTest.mousePress(ring, Qt.MouseButton.LeftButton)
    assert beim_eintragen == []                 # nicht im Klick selbst
    QTest.mouseRelease(ring, Qt.MouseButton.LeftButton)
    assert not ring.isVisible() and beim_eintragen == []
    QTest.qWait(5)
    assert beim_eintragen and not any(beim_eintragen)
    ring.stop()



def test_a_picture_read_between_press_and_release_waits_for_the_release(qapp) -> None:
    """Sonst trüge es mitten im Klick ein — derselbe späte Ring."""
    quelle = _Quelle(_daten())
    halt = threading.Event()

    def lesen(bild, ganz):
        halt.wait(2)
        return BILD
    fenster = quelle.fenster(grab=lambda ganz: "Bild", read=lesen,
                             read_supplies=lambda bild: Supplies(500, (11, 11), (3, 3)))
    fenster._hotkey.held = lambda: True
    ring = fenster._ring
    ring.start()
    beim_eintragen = []
    eintragen = fenster._add
    fenster._add = lambda ablesung: beim_eintragen.append(ring.isVisible()) or eintragen(ablesung)
    QTest.mousePress(ring, Qt.MouseButton.LeftButton)
    halt.set()
    _abwarten(fenster)                          # das Bild kommt, der Klick ist noch unten
    assert beim_eintragen == []
    QTest.mouseRelease(ring, Qt.MouseButton.LeftButton)
    QTest.qWait(5)
    assert beim_eintragen and not any(beim_eintragen)
    assert len([r for r in quelle.data.readings if r.is_node]) == 1      # genau einmal
    ring.stop()



def test_an_unread_dynamite_shows_a_question_mark_and_keeps_the_picture(qapp) -> None:
    """Peter, 2026-12-24, mit 4/4 Dynamit: "eine Anzeige neben dem Ring gibt
    es nicht mehr für Dynamite"."""
    aufgehoben = []
    quelle = _Quelle(_daten())
    fenster = quelle.fenster(grab=lambda ganz: "Bild", read=lambda bild, ganz: BILD,
                             read_supplies=lambda bild: Supplies(500, (12, 12), None),
                             keep=lambda bild, was: aufgehoben.append(was))
    fenster._hotkey.held = lambda: True
    ring = fenster._ring
    ring.start()
    schild = ring._badge.label.text()
    assert "🧨" in schild and "?" in schild.split("🧨")[1]
    QTest.mouseClick(ring, Qt.MouseButton.LeftButton)
    _abwarten(fenster)
    _warten_bis(lambda: aufgehoben, 300)
    assert aufgehoben and "dynamite" in aufgehoben[0]
    ring.stop()



def test_one_dynamite_may_be_missing_except_on_a_long_trip(qapp) -> None:
    """Peter: "Danymite wird in der Regel nur bei Mauern benötigt und die sind
    seltener" — eins darf fehlen, auf langer Strecke nicht; zwei nie."""
    kurz, f1, ring1, _ = _druck(Supplies(500, (12, 12), (3, 4)), kosten=217)
    _abwarten(f1)
    assert not ring1._gesperrt and "✓" in _schild(ring1).split("🧨")[1]
    ring1.stop()
    lang, f2, ring2, _ = _druck(Supplies(500, (12, 12), (3, 4)), kosten=590)
    _abwarten(f2)
    assert ring2._gesperrt and "✗" in _schild(ring2).split("🧨")[1]
    ring2.stop()
    zwei, f3, ring3, _ = _druck(Supplies(500, (12, 12), (2, 4)), kosten=217)
    assert ring3._gesperrt and "…" not in _schild(ring3)       # sofort, ohne zu warten
    QTest.mouseClick(ring3, Qt.MouseButton.LeftButton)
    _abwarten(f3)
    assert "Not restocked: dynamite 2/4" in f3._notice.text
    assert "More missing than any trip allows" in f3._notice.label.text()
    ring3.stop()

def test_earlier_leagues_stay_viewable(qapp) -> None:
    """Peter, 2026-12-25: "Bitte auch die Delve-Daten aufheben". Gespeichert
    war alles, das Fenster zeigte aber nur die Liga, in der gespielt wird."""
    quelle = _Quelle(_daten())          # zwei Ausflüge
    liga = {quelle.data.trips[1].started: "Covens"}
    karten = _Karten()
    gezeigt = []
    karten.load = lambda league=None: gezeigt.append(league) or MineMap()
    fenster = quelle.fenster(league=lambda: "Keepers", maps=karten, grab=lambda ganz: None,
                             league_lookup=lambda: lambda zeit: liga.get(zeit, "Standard"))
    assert [fenster.league_combo.itemText(i) for i in range(fenster.league_combo.count())] == [
        "Keepers", "Covens", "Standard"]            # die laufende oben, dann jüngste zuerst
    assert fenster.league_combo.isVisibleTo(fenster) and fenster._data.trips == []
    assert gezeigt[-1] == "Keepers"
    fenster.league_combo.setCurrentIndex(2)
    assert fenster.shown_league() == "Standard"
    assert fenster._data.trips == [quelle.data.trips[0]]
    assert fenster.trip_combo.itemText(1) == "All 1 trip in Standard"
    assert gezeigt[-1] == "Standard" and fenster.minimap.image_league == "Standard"
    assert fenster.chart.image_parts[-1] == "Standard"
    # Ein Neuladen behält die Wahl.
    fenster.refresh()
    assert fenster.shown_league() == "Standard"
    # Nur eine Liga: keine Auswahl.
    allein = quelle.fenster(league=lambda: "Covens",
                            league_lookup=lambda: lambda zeit: "Covens")
    assert allein.league_combo.count() == 1 and not allein.league_combo.isVisibleTo(allein)
