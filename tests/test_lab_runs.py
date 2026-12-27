"""Labyrinth-Runs und ihre Bestenliste (§services/lab_runs, §ui/lab_board)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from poe_view import config
from poe_view.services import lab_runs as lr
from poe_view.services.duration_text import format_duration
from poe_view.services.zone_watcher import ZoneStay, ZoneWatcher

_TAG = datetime(2026, 12, 18, 0, 0, 0)


def _t(minute: int, sekunde: int = 0) -> datetime:
    return _TAG + timedelta(minutes=minute, seconds=sekunde)


def _stay(area_id: str, von: tuple, bis: tuple | None, level: int = 68,
          name: str | None = None, seed: str = "") -> ZoneStay:
    return ZoneStay(entered=_t(*von), left=_t(*bis) if bis else None,
                    name=name or area_id, area_id=area_id, instance="1",
                    level=level, seed=seed)


_PLAZA = "Labyrinth_Airlock"
_ENDE = "3_Labyrinth_boss_2_end_#"


def _ein_run(start: int = 0, dauer_s: int = 281) -> list[ZoneStay]:
    """Plaza, zwei Kammern, Endraum — Izaro fällt ``dauer_s`` nach dem
    Verlassen der Plaza (Endraum ab Minute start+3)."""
    return [_stay(_PLAZA, (start, 0), (start, 20), level=33, name="Aspirants' Plaza"),
            _stay("3_Labyrinth_OH_branch_door", (start, 20), (start + 1, 30), name="Estate Walkways"),
            _stay("3_Labyrinth_boss_2", (start + 1, 30), (start + 3, 0), name="Aspirant's Trial"),
            _stay(_ENDE, (start + 3, 0), (start + 6, 0), name="Aspirant's Trial")]


def test_difficulty_comes_from_the_chamber_id_not_the_plaza_level() -> None:
    assert lr.difficulty_of("1_Labyrinth_OH_branch") == lr.NORMAL
    assert lr.difficulty_of("2_Labyrinth_boss_2_end") == lr.CRUEL
    assert lr.difficulty_of("3_Labyrinth_C_straight_bottleneck") == lr.MERCILESS
    assert lr.difficulty_of("EndGame_Labyrinth_OH_straight") == lr.ETERNAL
    assert lr.difficulty_of(_PLAZA) is None
    assert lr.difficulty_of("MapWorldsAtoll") is None


# Ausgeschrieben statt aus ``DEATH_LINES`` abgeleitet: Fehlte dort eine,
# fiele sonst auch ihr Testfall weg. Die sieben aus Peters Log (§lab_runs).
_TODESZEILEN = [
    "I die for the Empire!",
    "Triumphant at last!",
    "You are free!",
    "Your destination is more dangerous than the journey, ascendant.",
    "The trap of tyranny is inescapable.",
    "Delight in your gilded dungeon, ascendant.",
    "Before your emperor, you are worthy. Before the Goddess of Justice, you are worthy. "
    "Receive our blessings. Embrace our gifts. And rise, ascendant, for this is the "
    "ending that we all deserve.",
]


@pytest.mark.parametrize("text", _TODESZEILEN)
def test_every_death_line_is_recognised(text: str) -> None:
    assert lr.is_death_line(f"2026/12/18 00:49:23 1 c [INFO Client 1] Izaro: {text}")


@pytest.mark.parametrize("zeile", [
    # Kampfzeilen im Endraum standen in Peters Log nie am Schluss.
    "2026/12/18 00:49:05 1 c [INFO Client 1] Izaro: An aspirant can afford to be "
    "promising. An emperor must keep those promises.",
    "2026/12/18 00:49:11 1 c [INFO Client 1] Izaro: A throne is the most devious trap of them all.",
    # Ein Mitspieler, der die Zeile zitiert, ist nicht Izaro.
    "2026/12/18 00:49:23 1 c [INFO Client 1] @From PeterM: Izaro said I die for the Empire!",
])
def test_other_lines_are_no_death(zeile: str) -> None:
    assert not lr.is_death_line(zeile)


def test_a_run_lasts_from_leaving_the_plaza_to_izaros_death() -> None:
    """Die Schatzkammer danach zählt nicht — Truhen öffnen ist kein Tempo."""
    runs = lr.runs_from_stays(_ein_run(), [_t(5, 1)])
    assert len(runs) == 1
    run = runs[0]
    assert (run.difficulty, run.level, run.finished) == (lr.MERCILESS, 68, True)
    assert run.started == _t(0, 20)
    assert run.seconds == 281
    assert [(s.name, s.seconds) for s in run.splits] == [
        ("Estate Walkways", 70.0), ("Aspirant's Trial", 90.0), ("Aspirant's Trial", 121.0)]
    assert [s.area_id for s in run.splits] == ["3_Labyrinth_OH_branch_door",
                                               "3_Labyrinth_boss_2", _ENDE]


def test_a_death_back_to_the_plaza_leaves_an_unfinished_run_and_starts_a_new_one() -> None:
    stays = [_stay(_PLAZA, (0, 0), (0, 20), level=33),
             _stay("3_Labyrinth_OH_branch_door", (0, 20), (2, 0)),
             *_ein_run(start=2)]
    runs = lr.runs_from_stays(stays, [_t(7, 0)])
    assert [r.finished for r in runs] == [False, True]
    assert lr.best(runs, lr.MERCILESS) == [runs[1]]


def test_izaros_lines_in_an_earlier_trial_do_not_end_the_run() -> None:
    """Nur der Endraum zählt; im Trial davor zieht er sich nur zurück."""
    runs = lr.runs_from_stays(_ein_run(), [_t(2, 0), _t(5, 1)])
    assert runs[0].seconds == 281


def test_best_recent_and_rank() -> None:
    runs = (lr.runs_from_stays(_ein_run(0), [_t(5, 1)])        # 4:41
            + lr.runs_from_stays(_ein_run(10), [_t(14, 0)])    # 3:40
            + lr.runs_from_stays(_ein_run(20), [_t(25, 30)]))  # 5:10
    assert [format_duration(r.seconds) for r in lr.best(runs, lr.MERCILESS)] == \
        ["3:40", "4:41", "5:10"]
    assert [r.started for r in lr.recent(runs, lr.MERCILESS)] == [_t(20, 20), _t(10, 20), _t(0, 20)]
    assert [lr.rank(runs, r) for r in runs] == [2, 1, 3]
    assert lr.best(runs, lr.ETERNAL) == []


def test_format_duration() -> None:
    assert format_duration(281) == "4:41"
    assert format_duration(59.6) == "1:00"
    assert format_duration(3725) == "1:02:05"


def _log_mit_run(pfad) -> None:
    zeilen = [
        "2026/12/18 00:44:18 1 c [DEBUG Client 1] Generating level 33 area \"Labyrinth_Airlock\" with seed 9",
        "2026/12/18 00:44:18 1 c [INFO Client 1] : You have entered Aspirants' Plaza.",
        "2026/12/18 00:44:41 1 c [DEBUG Client 1] Generating level 68 area \"3_Labyrinth_OH_branch_door\" with seed 1",
        "2026/12/18 00:44:42 1 c [INFO Client 1] : You have entered Estate Walkways.",
        "2026/12/18 00:49:04 1 c [DEBUG Client 1] Generating level 68 area \"3_Labyrinth_boss_2_end_#\" with seed 2",
        "2026/12/18 00:49:05 1 c [INFO Client 1] : You have entered Aspirant's Trial.",
        "2026/12/18 00:49:23 1 c [INFO Client 1] Izaro: I die for the Empire!",
        "2026/12/18 00:49:57 1 c [DEBUG Client 1] Generating level 69 area \"2_11_endgame_town\" with seed 1",
        "2026/12/18 00:49:57 1 c [INFO Client 1] : You have entered Karui Shores.",
    ]
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")


def test_the_whole_log_gives_the_run(tmp_path) -> None:
    log = tmp_path / "Client.txt"
    _log_mit_run(log)
    runs = lr.lab_runs(log)
    assert len(runs) == 1
    assert format_duration(runs[0].seconds) == "4:41"
    assert runs[0].ended == datetime(2026, 12, 18, 0, 49, 23)


def test_best_times_survive_a_cleared_client_txt(tmp_path) -> None:
    """Die Client.txt gehört dem Spiel; wer sie leert, behält seine Zeiten."""
    log = tmp_path / "Client.txt"
    _log_mit_run(log)
    assert len(lr.refresh(log, "TestAccount#1234")) == 1
    assert lr.runs_path("TestAccount#1234").parent == config.APP_DATA_DIR
    log.write_text("", encoding="utf-8")
    wieder = lr.refresh(log, "TestAccount#1234")
    assert len(wieder) == 1
    assert wieder[0].splits[-1] == lr.Split("3_Labyrinth_boss_2_end_#", "Aspirant's Trial", 18.0)
    assert format_duration(wieder[0].seconds) == "4:41"


def test_the_watcher_reports_izaros_death_with_its_time(tmp_path, qapp) -> None:
    log = tmp_path / "Client.txt"
    log.write_text("2026/12/18 00:00:00 1 c [INFO Client 1] start\n", encoding="utf-8")
    watcher = ZoneWatcher(log)
    gesehen = []
    watcher.izaro_defeated.connect(gesehen.append)
    with log.open("a", encoding="utf-8") as f:
        f.write("2026/12/18 00:49:11 1 c [INFO Client 1] Izaro: A throne is the most devious "
                "trap of them all.\n")
        f.write("2026/12/18 00:49:23 1 c [INFO Client 1] Izaro: I die for the Empire!\n")
    watcher.check_now()
    assert gesehen == [datetime(2026, 12, 18, 0, 49, 23)]


# --- Fenster (§ui/lab_board) -------------------------------------------- #

def _drei_runs():
    return (lr.runs_from_stays(_ein_run(0), [_t(5, 1)])
            + lr.runs_from_stays(_ein_run(10), [_t(14, 0)])
            + lr.runs_from_stays(_ein_run(20), [_t(25, 30)]))


def _sichtbare_texte(widget) -> list[str]:
    from PySide6.QtWidgets import QLabel
    return [label.text() for label in widget.findChildren(QLabel) if not label.isHidden()]


def test_a_new_best_time_gets_a_gold_frame_and_says_so(qapp) -> None:
    from poe_view.ui import lab_board
    runs = _drei_runs()
    fenster = lab_board.LabBoard()
    try:
        fenster.show_run(runs, runs[1])
        assert fenster.isVisible()
        assert fenster.border_color in lab_board.GOLD.values()
        texte = _sichtbare_texte(fenster)
        assert "Merciless Labyrinth" in texte and "3:40" in texte
        assert "New best time!" in texte
        fenster.show_run(runs, runs[2])
        assert fenster.border_color in lab_board.BLAU.values()
        assert "#3 of 3" in _sichtbare_texte(fenster)
    finally:
        fenster.close()


def test_the_finished_run_is_highlighted_and_old_rows_do_not_linger(qapp) -> None:
    from poe_view.ui import lab_board
    runs = _drei_runs()
    fenster = lab_board.LabBoard()
    try:
        fenster.show_run(runs, runs[0])
        fenster.show_run(runs, runs[2])
        inhalt = fenster.content
        markiert = [l.text() for l in inhalt.labels if "color" in l.styleSheet()
                    and l.font().bold() and l.text() not in ("Last 10 runs", "Best ever")]
        # In BEIDEN Listen: bei den letzten zehn und unter den besten drei.
        assert markiert.count("5:10") == 2 and "4:41" not in markiert
        assert markiert.count("◀") == 1
        # Nur die Zeilen der zweiten Anzeige sind noch im Fenster.
        assert len([l for l in inhalt.findChildren(type(inhalt.labels[0]))
                    if l.parent() is inhalt]) == len(inhalt.labels)
    finally:
        fenster.close()


def test_the_board_shows_the_time_of_day_big(qapp) -> None:
    from poe_view.ui import lab_board
    fenster = lab_board.LabBoard()
    try:
        assert fenster.uhr.text() == datetime.now().strftime("%H:%M")
        assert fenster.uhr.font().pointSizeF() >= 2.5 * fenster.font().pointSizeF()
    finally:
        fenster.close()


def test_a_click_closes_the_board_and_it_closes_by_itself(qapp) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from poe_view.ui import lab_board
    runs = _drei_runs()
    fenster = lab_board.LabBoard()
    try:
        fenster.show_run(runs, runs[0])
        assert fenster._timer.isActive() and fenster._timer.interval() == lab_board.BOARD_MS
        QTest.mouseClick(fenster, Qt.MouseButton.LeftButton)
        assert not fenster.isVisible()
    finally:
        fenster.close()


def test_the_stopwatch_runs_stops_in_gold_and_goes(qapp) -> None:
    from poe_view.ui import lab_board
    uhr = lab_board.LabStopwatch()
    try:
        start = datetime.now() - timedelta(seconds=83)
        uhr.start(start)
        assert uhr.isVisible() and uhr.running
        assert uhr.zeit.text() == "1:23"
        assert uhr.uhr.text() == datetime.now().strftime("%H:%M")
        uhr.stop(start + timedelta(seconds=281))
        assert not uhr.running and uhr.isVisible()
        assert uhr.zeit.text() == "4:41"
        assert uhr.border_color in lab_board.GOLD.values()
        uhr.cancel()
        assert not uhr.isVisible()
    finally:
        uhr.close()


def test_the_dialog_starts_on_the_last_played_difficulty(qapp) -> None:
    from poe_view.ui import lab_board
    # Cruel lag vorher; zuletzt lief Merciless — die zweite Zeile der Auswahl.
    runs = lr.runs_from_stays(
        [_stay(_PLAZA, (-30, 0), (-30, 20), level=33),
         _stay("2_Labyrinth_boss_2_end", (-30, 20), (-20, 0), level=55)], [_t(-22, 0)]) + _drei_runs()
    dialog = lab_board.LabBoardDialog(runs)
    try:
        assert dialog.difficulty_combo.count() == 2
        assert dialog.difficulty_combo.currentData() == lr.MERCILESS
        assert "3:40" in _sichtbare_texte(dialog.content)
        dialog.difficulty_combo.setCurrentIndex(dialog.difficulty_combo.findData(lr.CRUEL))
        texte = _sichtbare_texte(dialog.content)
        assert "7:40" in texte and "3:40" not in texte
    finally:
        dialog.close()


def test_the_last_ten_are_sorted_by_time_fastest_first(qapp) -> None:
    """Peter: "die Top 10 bitte nach Zeit aufsteigend sortieren"."""
    from poe_view.ui import lab_board
    runs = _drei_runs()                     # 4:41, 3:40, 5:10 in Laufreihenfolge
    inhalt = lab_board.BoardContent()
    try:
        inhalt.show_runs(runs, lr.MERCILESS)
        raster = inhalt._raster
        zeiten = [raster.itemAtPosition(zeile, 1).widget().text() for zeile in (1, 2, 3)]
        assert zeiten == ["3:40", "4:41", "5:10"]
    finally:
        inhalt.close()


def test_the_board_sits_top_left_away_from_the_loot(qapp) -> None:
    """Peter: "im linken oberen Bereich platzieren und nicht in der Mitte,
    das stört es momentan beim Loot einsammeln"."""
    from PySide6.QtCore import QRect
    from poe_view.ui import lab_board
    fenster = lab_board.LabBoard()
    try:
        fenster.show_run(_drei_runs(), _drei_runs()[0])
        flaeche = QRect(-2560, 0, 2560, 1440)          # Spiel auf dem linken Monitor
        punkt = fenster.position_on(flaeche)
        assert flaeche.x() <= punkt.x() < flaeche.x() + flaeche.width() * 0.05
        assert punkt.y() < flaeche.height() * 0.2
    finally:
        fenster.close()


# --- Kammer-Zeiten (§lab_runs.chamber_times, §lab_board.ChamberSplit) --- #

def test_chamber_times_count_every_run_but_not_the_final_room() -> None:
    """Auch ein abgebrochener Run hat eine Kammer gemessen; der Endraum
    endet mit Izaros Tod, nicht mit dem Weitergehen."""
    abgebrochen = lr.runs_from_stays(_ein_run(30)[:3], [])          # ohne Endraum
    runs = _drei_runs() + abgebrochen
    assert abgebrochen[0].finished is False
    assert lr.chamber_times(runs, "3_Labyrinth_OH_branch_door", lr.MERCILESS) == [70.0] * 4
    assert lr.chamber_times(runs, _ENDE, lr.MERCILESS) == []
    assert lr.chamber_times(runs, "3_Labyrinth_OH_branch_door", lr.ETERNAL) == []


def test_the_current_split_is_the_last_chamber_of_the_running_run() -> None:
    laufend = lr.runs_from_stays(_ein_run(30)[:3], [])
    jetzt = lr.current_split(_drei_runs() + laufend)
    assert jetzt is not None
    # Der jüngste Schritt ging von Estate Walkways in den Trial.
    assert jetzt[1] == lr.Split("3_Labyrinth_OH_branch_door", "Estate Walkways", 70.0)
    assert lr.current_split(_drei_runs()) is None          # zuletzt beendet


def test_splits_saved_before_the_chamber_id_still_load(tmp_path) -> None:
    pfad = tmp_path / "lab-runs.json"
    pfad.write_text('{"version": 1, "runs": [{"started": "2026-04-13T13:01:52", '
                    '"ended": "2026-04-13T13:25:19", "difficulty": "Eternal", "level": 75, '
                    '"splits": [["Estate Crossing", 226.0]]}]}', encoding="utf-8")
    runs = lr.load(pfad)
    assert runs[0].splits == [lr.Split("", "Estate Crossing", 226.0)]


def test_a_chamber_split_compares_against_the_best_in_that_chamber(qapp) -> None:
    from poe_view.ui import lab_board
    fenster = lab_board.ChamberSplit()
    try:
        fenster.show_split("Estate Path", 29.0, [27.0, 29.0, 34.0])
        assert fenster.isVisible()
        assert fenster.zeit.text() == "0:29"
        assert fenster.vergleich.text() == "best 0:27 · +0:02"
        assert fenster.platz.text() == "#2 of 3 times in this chamber"
        assert fenster.border_color in lab_board.BLAU.values()
        fenster.show_split("Estate Path", 24.0, [24.0, 27.0, 29.0])
        assert fenster.vergleich.text() == "New best! −0:03"
        assert fenster.platz.text() == "#1 of 3 times in this chamber"
        assert fenster.border_color in lab_board.GOLD.values()
        fenster.show_split("Mansion Atrium", 40.0, [40.0])
        assert fenster.vergleich.text() == "first time here"
        assert fenster.border_color in lab_board.BLAU.values()
    finally:
        fenster.close()


def test_a_chamber_split_goes_by_itself_or_on_a_click_and_sits_top_left(qapp) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from poe_view.ui import lab_board
    fenster = lab_board.ChamberSplit()
    try:
        fenster.show_split("Estate Path", 29.0, [29.0])
        assert fenster._timer.isActive() and fenster._timer.interval() == lab_board.SPLIT_MS
        flaeche = fenster.screen().geometry()
        assert fenster.x() < flaeche.x() + flaeche.width() * 0.05
        QTest.mouseClick(fenster, Qt.MouseButton.LeftButton)
        assert not fenster.isVisible()
        # Und von selbst: die Uhr verkürzt, abgelaufen ist das Fenster weg.
        fenster.show_split("Estate Path", 29.0, [29.0])
        fenster._timer.setInterval(20)
        fenster._timer.start()
        QTest.qWait(150)
        assert not fenster.isVisible()
    finally:
        fenster.close()


# --- Falsche Türen und der Zusatz der Kennung ---------------------------- #

_A, _B, _C = "3_Labyrinth_C_branch_bottleneck_2", "3_Labyrinth_C_straight_bottleneck", "3_Labyrinth_boss_2"


def test_a_wrong_door_is_no_chamber_time_and_the_chamber_before_stays_whole() -> None:
    """Hinein, falsche Tür, zurück: kein 0:03-Rekord, und die Kammer davor
    zählt mit beiden Teilen (Seed bleibt bei der Rückkehr gleich)."""
    stays = [_stay(_PLAZA, (0, 0), (0, 10), level=33),
             _stay(_A, (0, 10), (0, 40), seed="a", name="Sepulchre Halls"),
             _stay(_B, (0, 40), (0, 43), seed="b", name="Sepulchre Passage"),   # falsche Tür
             _stay(_A, (0, 43), (1, 3), seed="a", name="Sepulchre Halls"),
             _stay(_C, (1, 3), (2, 0), seed="c", name="Aspirant's Trial")]
    run = lr.runs_from_stays(stays, [])[0]
    assert run.splits == [lr.Split(_A, "Sepulchre Halls", 50.0)]
    assert lr.chamber_times([run], _B, lr.MERCILESS) == []


def test_back_and_forth_gives_both_chambers_their_whole_time() -> None:
    """Peters 17.12. 23:52: A → B 3 s → A 2 s → B — beide durchquert."""
    stays = [_stay(_PLAZA, (0, 0), (0, 10), level=33),
             _stay(_A, (0, 10), (0, 40), seed="a"),
             _stay(_B, (0, 40), (0, 43), seed="b"),
             _stay(_A, (0, 43), (0, 45), seed="a"),
             _stay(_B, (0, 45), (1, 30), seed="b"),
             _stay(_C, (1, 30), (2, 0), seed="c")]
    run = lr.runs_from_stays(stays, [])[0]
    assert run.splits == [lr.Split(_A, _A, 32.0), lr.Split(_B, _B, 48.0)]


def test_nothing_is_shown_right_after_turning_back() -> None:
    stays = [_stay(_PLAZA, (0, 0), (0, 10), level=33),
             _stay(_A, (0, 10), (0, 40), seed="a"),
             _stay(_B, (0, 40), (0, 43), seed="b"),
             _stay(_A, (0, 43), None, seed="a")]                     # zurück, steht noch da
    assert lr.current_split(lr.runs_from_stays(stays, [])) is None
    weiter = stays[:3] + [_stay(_A, (0, 43), (1, 3), seed="a"), _stay(_C, (1, 3), None, seed="c")]
    jetzt = lr.current_split(lr.runs_from_stays(weiter, []))
    assert jetzt is not None and jetzt[1] == lr.Split(_A, _A, 50.0)


def test_without_seeds_every_visit_is_a_chamber_of_its_own() -> None:
    stays = [_stay(_PLAZA, (0, 0), (0, 10), level=33),
             _stay(_A, (0, 10), (0, 40)), _stay(_B, (0, 40), (0, 43)),
             _stay(_A, (0, 43), (1, 3)), _stay(_C, (1, 3), (2, 0))]
    assert [t.seconds for t in lr.runs_from_stays(stays, [])[0].splits] == [30.0, 3.0, 20.0]


@pytest.mark.parametrize("area_id, zusatz", [
    ("3_Labyrinth_C_branch_bottleneck_2", "bottleneck 2"),
    ("3_Labyrinth_DG_branch_bottleneck_1_#", "bottleneck 1"),
    ("3_Labyrinth_C_straight_bottleneck", "bottleneck"),
    ("3_Labyrinth_OH_branch_door", "door"),
    ("3_Labyrinth_OH_quad_#", ""),
    ("3_Labyrinth_OH_straight", ""),
    ("3_Labyrinth_boss_2", ""),
])
def test_the_variant_the_game_does_not_show(area_id: str, zusatz: str) -> None:
    assert lr.variant_of(area_id) == zusatz


def test_the_chamber_label_names_the_variant() -> None:
    assert lr.chamber_label(lr.Split(_A, "Sepulchre Halls", 1.0)) == "Sepulchre Halls (bottleneck 2)"
    assert lr.chamber_label(lr.Split("3_Labyrinth_OH_straight", "Estate Path", 1.0)) == "Estate Path"
