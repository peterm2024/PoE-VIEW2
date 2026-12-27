"""Die Tabelle der eigenen Arbeiter in Kingsmarch (§4.85). Die Bilder
zeichnet ``test_kingsmarch_recruits``."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from tests.test_kingsmarch_recruits import (EIGENE, FREI, HIER, LINKS, TINTE, ZEILEN, _bild, _fenster,
                                      _grau, _muster)

from poe_view.extras.kingsmarch import crew
from poe_view.extras.kingsmarch import crew_panel as cp
from poe_view.extras.kingsmarch import recruits as r
from poe_view.extras.kingsmarch import workers as w
from poe_view.extras.kingsmarch.recruits import Recruit, Skill

JETZT = datetime(2026, 12, 27, 5, 0)


def _da(job: str, rang: int, lohn: int, works: str | None = None) -> crew.Seen:
    return crew.Seen(Recruit(0, (Skill(job, rang),), None, lohn, own=True), works,
                     QImage(160, 34, QImage.Format.Format_RGB32))


MINER, FARMER, SMELTER = _da("Mining", 1, 102), _da("Farming", 4, 319), _da("Smelting", 4, 835)


def _loehne(liga: str = "Covens") -> set[int]:
    return {a.wage for a in crew.load(liga).workers}


def _tut(bild: QImage, breite: int, strich: int, zeile: int) -> None:
    """Graue Schrift dieser Breite, mittig in der Karte."""
    maler = QPainter(bild)
    x = strich + 1 - breite // 2
    for dx in range(0, breite, 3):
        maler.fillRect(x + dx, 349 + round(zeile * 136.75) + 53, 1, 14, _grau(100))
    maler.end()


def test_a_station_says_who_works_and_who_idles() -> None:
    bild = _fenster("Smelting", FREI[:2], HIER)
    _tut(bild, 49, 1470, 0)                             # "Idling"
    _tut(bild, 76, 1470, 1)                             # "Mapping": arbeitet woanders
    for hoehe in (1440, 2880):
        b = bild.scaledToHeight(hoehe, Qt.TransformationMode.FastTransformation)
        gesehen = crew.from_picture(b, w.read_workers(b))
        assert [s.works for s in gesehen] == [crew.IDLE, None, "Smelting", "Smelting"]
        assert gesehen[0].name.width() == 160 * hoehe // 1440


def test_only_your_own_are_taken_from_raulfs_window() -> None:
    bild = _bild(ZEILEN, eigene=EIGENE)
    gesehen = crew.from_picture(bild, r.read_recruits(bild))
    assert [(s.recruit.wage, s.works) for s in gesehen] == [(957, None), (117, None)]


def _gross(maler, text: str, x: int, y: int) -> None:
    """In der größeren Schrift über Raulfs rechter Liste."""
    bild = QImage(64, 21, QImage.Format.Format_RGB32)
    bild.fill(_grau(150))
    klein = QPainter(bild)
    dx = 14
    for z in text:
        breite, zeilen = _muster(z)
        for j, bits in enumerate(zeilen):
            for i in range(breite):
                if bits >> (breite - 1 - i) & 1:
                    klein.fillRect(dx + i, 3 + j, 1, 1, _grau(TINTE))
        dx += breite + 1
    klein.fillRect(dx + 1, 1, 2, 19, _grau(TINTE))
    klein.end()
    maler.drawImage(x, y, bild.scaled(80, 26, Qt.AspectRatioMode.IgnoreAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))


def test_the_number_of_workers_is_read_in_both_windows() -> None:
    bild = _bild(ZEILEN, eigene=EIGENE)
    assert r.read_recruits(bild).total is None
    maler = QPainter(bild)
    _gross(maler, "18", LINKS + 756 + 258, 343)
    maler.end()
    assert r.read_recruits(bild).total == 18
    bild = _fenster("Smelting", FREI, HIER)
    assert w.read_workers(bild).total is None
    maler = QPainter(bild)
    x = 1450
    for z in "19":
        breite, zeilen = _muster(z)
        for j, bits in enumerate(zeilen):
            for i in range(breite):
                if bits >> (breite - 1 - i) & 1:
                    maler.fillRect(x + i, 300 + j, 1, 1, _grau(TINTE))
        x += breite + 1
    maler.fillRect(x + 2, 297, 2, 20, _grau(TINTE))
    maler.end()
    assert w.read_workers(bild).total == 19


def test_workers_are_kept_per_league_and_updated() -> None:
    assert crew.add("Covens", [MINER, FARMER], 3, JETZT)
    crew.add("Ruthless", [SMELTER], 1, JETZT)
    crew.add("Covens", [_da("Mining", 1, 102, "Mining")], None, JETZT + timedelta(minutes=1))
    stand = crew.load("Covens")
    assert stand.total == 3 and _loehne() == {102, 319} and _loehne("Ruthless") == {835}
    assert stand.workers[0].works == "Mining" and stand.workers[0].seen > JETZT
    crew.add("Covens", [MINER], None, JETZT + timedelta(minutes=2))     # bei Raulf: kein Wort dazu
    assert crew.load("Covens").workers[0].works == "Mining"
    assert crew.load("Covens").workers[0].name_image().height() == 34
    assert crew.leagues() == ["Covens", "Ruthless"]


def test_two_alike_on_one_picture_are_two() -> None:
    crew.add("Covens", [MINER, MINER], 2, JETZT)
    crew.add("Covens", [MINER, MINER], 2, JETZT)
    assert len(crew.load("Covens").workers) == 2


def test_who_left_disappears_once_all_others_were_read() -> None:
    crew.add("Covens", [MINER, FARMER, SMELTER], 3, JETZT)
    spaeter = JETZT + timedelta(days=1)
    crew.add("Covens", [FARMER], 2, spaeter)
    assert _loehne() == {102, 319, 835}         # wer von den beiden ging, ist noch offen
    crew.add("Covens", [SMELTER], 2, spaeter + timedelta(minutes=1))
    assert _loehne() == {319, 835}
    crew.add("Covens", [_da("Mapping", 1, 868)], 3, spaeter + timedelta(minutes=2))
    assert _loehne() == {319, 835, 868}         # ein neuer holt den alten nicht zurück
    crew.add("Covens", [MINER], 4, spaeter + timedelta(minutes=3))
    assert 102 in _loehne()                     # er selbst schon


def test_a_slow_scan_throws_nobody_out() -> None:
    crew.add("Covens", [MINER, FARMER, SMELTER], 3, JETZT)
    crew.add("Covens", [FARMER], 2, JETZT + timedelta(days=1))
    crew.add("Covens", [SMELTER], 2, JETZT + timedelta(days=1, minutes=16))
    assert _loehne() == {102, 319, 835}


def test_a_damaged_file_is_not_overwritten() -> None:
    crew.crew_path().parent.mkdir(parents=True, exist_ok=True)
    crew.crew_path().write_text("{kaputt", encoding="utf-8")
    assert not crew.add("Covens", [MINER], 1, JETZT)
    assert crew.crew_path().read_text(encoding="utf-8") == "{kaputt"
    assert crew.load("Covens") == crew.Crew(None, ())


@pytest.fixture
def liga():
    return {"name": "Covens"}


@pytest.fixture
def tabelle(liga):
    p = cp.CrewPanel(lambda: liga["name"], lambda: 15)
    p.show()
    yield p
    p.close()


def _spalte(p: cp.CrewPanel, col: int) -> list[str]:
    return [p.table.item(z, col).text() for z in range(p.table.rowCount())]


def test_the_table_shows_wage_output_and_verdict(tabelle) -> None:
    assert "No workers read" in tabelle.summary.text() and "Show Idle Only" in tabelle.hint.text()
    crew.add("Covens", [_da("Farming", 3, 417), FARMER, _da("Smelting", 4, 1094, "Smelting"),
                        _da("Shipping", 3, 254)], 5, JETZT)
    tabelle.refresh()
    assert "4 of your 5 workers read, 2,084 gold per hour" in tabelle.summary.text()
    assert not tabelle.hint.isHidden()
    assert _spalte(tabelle, cp.BEST_COL) == ["Farming IV", "Farming III", "Shipping III",
                                             "Smelting IV"]
    assert _spalte(tabelle, cp.VERDICT_COL) == ["use first", "leave idle, 319/h is 42% cheaper",
                                                "use first at rank III", "use first"]
    # Peter, 2026-12-27: "mache eine weitere Spalte mit Gold pro 1000 Barren".
    assert _spalte(tabelle, cp.THOUSAND_COL) == ["1,303", "2,260", "", "2,979"]
    assert _spalte(tabelle, cp.VALUE_COL) == ["18", "11", "", "23"]
    assert _spalte(tabelle, cp.MAKES_COL)[3] == "367 Verisium"
    assert _spalte(tabelle, cp.WORKS_COL)[3] == "Smelting"
    tabelle.table.sortByColumn(cp.WAGE_COL, Qt.SortOrder.AscendingOrder)
    assert _spalte(tabelle, cp.WAGE_COL) == ["254", "319", "417", "1,094"]
    crew.add("Covens", [], 4, JETZT)
    tabelle.refresh()
    assert tabelle.hint.isHidden()


def test_every_job_has_its_advice_and_says_where_the_cheaper_one_is(tabelle) -> None:
    beide = crew.Seen(Recruit(0, (Skill("Mining", 5), Skill("Farming", 1)), None, 366, own=True),
                      None, MINER.name)
    crew.add("Covens", [beide, _da("Farming", 1, 117, "Mapping")], 2, JETZT)
    tabelle.refresh()
    tipps = [tabelle.table.item(z, cp.VERDICT_COL).toolTip() for z in range(2)]
    assert ("Mining V: use first\nFarming I: leave idle, 117/h is 68% cheaper (now Mapping)"
            in tipps)
    assert "Last read 2026-12-27 05:00" in tabelle.table.item(0, cp.NAME_COL).toolTip()


def test_when_too_many_are_known_it_says_what_to_do(tabelle) -> None:
    crew.add("Covens", [MINER], 2, JETZT)
    crew.add("Covens", [FARMER, SMELTER], 2, JETZT + timedelta(hours=1))
    crew.add("Covens", [MINER], 3, JETZT + timedelta(hours=2))
    crew.add("Covens", [], 2, JETZT + timedelta(hours=2))
    tabelle.refresh()
    assert "Kingsmarch says you have 2" in tabelle.hint.text()


def test_the_league_you_play_in_is_shown_first(tabelle, liga) -> None:
    crew.add("Covens", [MINER], 1, JETZT)
    crew.add("Ruthless", [SMELTER, FARMER], 2, JETZT)
    tabelle.refresh()
    assert tabelle.table.rowCount() == 1 and not tabelle.league_combo.isHidden()
    tabelle.league_combo.setCurrentIndex(1)
    assert tabelle.table.rowCount() == 2
    tabelle.league_combo.setCurrentIndex(0)
    liga["name"] = "Ruthless"
    tabelle.refresh()
    assert tabelle.table.rowCount() == 2


def test_a_key_press_fills_the_table(monkeypatch) -> None:
    from poe_view.extras.kingsmarch.window import DustWindow
    from poe_view.ui import game_capture as gc
    monkeypatch.setattr(gc, "game_is_foreground", lambda: False)
    monkeypatch.setattr(gc, "game_to_screen", lambda rechteck: rechteck)
    fenster = DustWindow(lambda _l: [], lambda _l: None, lambda: "Covens")
    monkeypatch.setattr(fenster.recruits, "_grab", lambda: _fenster("Smelting", FREI, HIER))
    fenster.recruits.read_now()
    assert fenster.tabs.tabText(2) == "Your workers"
    assert fenster.crew.table.rowCount() == len(FREI + HIER)
    spalte = _spalte(fenster.crew, cp.VERDICT_COL)
    fenster.recruits.idle_spin.setValue(1)              # gilt sofort auch hier
    assert "use 2nd, 581/h is 2% cheaper" in spalte
    assert "leave idle, 581/h is 2% cheaper" in _spalte(fenster.crew, cp.VERDICT_COL)
    fenster.close()
