"""Tests für das erste Extra-Modul: den Client.txt-Viewer
(``poe_view/extras/client_log``, ARCHITEKTUR §4.76) samt der
Modul-Schnittstelle (``poe_view/extras``).

Peter, 2026-12-23: eine durchgehende Tabelle, neueste Zeile oben, die
Kästchen filtern, die Suche springt zur Zeile.
"""

from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from poe_view import extras
from poe_view.extras import client_log
from poe_view.extras.client_log.parse import (KIND_BY_KEY, KINDS, LogTail, classify,
                                              parse_lines)
from poe_view.extras.client_log.window import ClientLogModel, ClientLogWindow
from poe_view.ui.theme import contrast


def _z(zeit: str, text: str, level: str = "INFO") -> str:
    return f"2026/12/22 {zeit} 15181671 cffb0658 [{level} Client 18604] {text}\n"


BEISPIEL = "".join([
    _z("23:00:00", ": You have entered Carcass."),
    _z("23:00:01", "Tile hash: 2407509049"),
    _z("23:00:02", "Mora of Umbra: Wilt!"),
    _z("23:01:00", ": You have received an Atlas Skill Point."),
    _z("23:01:30", "Successfully allocated passive skill id: atlas_x, name: Shaping"),
    _z("23:02:00", ": WitchOfPeter has been slain."),
    _z("23:03:00", ": You have entered Backstreet Hideout."),
])


def _log(tmp_path, text: str = BEISPIEL) -> Path:
    pfad = tmp_path / "Client.txt"
    pfad.write_text(text, encoding="utf-8")
    return pfad


# --- Einordnen ------------------------------------------------------------ #

@pytest.mark.parametrize("level, rest, art", [
    ("INFO", ": You have entered Carcass.", "zone"),
    ("INFO", ": WitchOfPeter has been slain.", "death"),
    ("INFO", ": WitchOfPeter (Witch) is now level 88", "level"),
    ("INFO", ": You have killed 1.234 monsters.", "kills"),
    ("INFO", ": You have received an Atlas Skill Point.", "atlas"),
    ("INFO", ": Trade accepted.", "trade"),
    ("INFO", ": 12 Items identified", "identify"),
    ("INFO", ": 1 Item identified", "identify"),
    ("INFO", ": This Hideout instance no longer allows trading.", "system"),
    ("INFO", ": You have received 2 Atlas Passive Respec Points.", "system"),
    ("INFO", "@From PeterM: hi", "whisper"),
    ("INFO", "@To PeterM: hi", "whisper"),
    ("INFO", "&PeterM: GUILD UPDATE", "channel"),
    ("INFO", "#PeterM: wts", "channel"),
    ("INFO", "Mora of Umbra: Wilt!", "talk"),
    ("INFO", "Valerie, the Corsair: Aye.", "talk"),
    # Sehen aus wie "Name: Text", sind aber technisch (gezählt an Peters Log)
    ("INFO", "Tile hash: 2407509049", "tech"),
    ("INFO", "Doodad hash: 0", "tech"),
    ("INFO", "Enumerated adapter: NVIDIA", "tech"),
    # ... oder für "was ist passiert" interessant
    ("INFO", "Successfully allocated passive skill id: x, name: Shaping", "system"),
    ("INFO", "Abnormal disconnect: An unexpected disconnection occurred.", "system"),
    ("DEBUG", 'Generating level 77 area "MapWorldsCarcass" with seed 1', "tech"),
    ("INFO", "[JOB] Irrecoverable Exception Callback: SET", "tech"),
])
def test_each_line_gets_its_kind(level, rest, art) -> None:
    assert classify(level, rest)[0] == art


def test_lines_without_the_usual_head_count_as_technical() -> None:
    zeilen = parse_lines(b"2026/04/12 15:19:26 ***** LOG FILE OPENING *****\n\n")
    assert [(z.time, z.kind) for z in zeilen] == [("2026-04-12 15:19:26", "tech")]


def test_the_text_drops_the_head_and_the_leading_colon() -> None:
    (zeile,) = parse_lines(_z("23:00:00", ": You have entered Carcass.").encode())
    assert zeile == ("2026-12-22 23:00:00", "zone", "You have entered Carcass.")


def test_kind_colours_are_readable_on_both_row_shades() -> None:
    """Gerechnet, nicht begutachtet: beide Zeilenstreifen, beide Designs."""
    for art in KINDS:
        if art.dark:
            assert min(contrast(QColor(art.dark), QColor(g)) for g in ("#2d2d2d", "#393939")) >= 4.5
        if art.light:
            assert min(contrast(QColor(art.light), QColor(g)) for g in ("#ffffff", "#e9e9e9")) >= 4.5


# --- Nachlesen ---------------------------------------------------------- #

def test_the_tail_reads_only_whole_new_lines(tmp_path) -> None:
    pfad = _log(tmp_path, _z("23:00:00", ": You have entered Carcass."))
    tail = LogTail(pfad)
    assert [z.kind for z in tail.read_new()] == ["zone"]
    assert tail.read_new() == []
    with pfad.open("a", encoding="utf-8") as datei:
        datei.write(_z("23:01:00", ": Trade accepted.") + "2026/12/22 23:02:00 1 x [INFO Cl")
    assert [z.kind for z in tail.read_new()] == ["trade"]      # angefangene Zeile wartet
    with pfad.open("a", encoding="utf-8") as datei:
        datei.write("ient 1] : WitchOfPeter has been slain.\n")
    assert [z.kind for z in tail.read_new()] == ["death"]


def test_a_shorter_file_starts_over(tmp_path) -> None:
    pfad = _log(tmp_path)
    tail = LogTail(pfad)
    tail.read_new()
    pfad.write_text(_z("08:00:00", ": You have entered Lioneye's Watch."), encoding="utf-8")
    assert [z.text for z in tail.read_new()] == ["You have entered Lioneye's Watch."]
    assert tail.restarted


def test_a_missing_file_gives_nothing(tmp_path) -> None:
    assert LogTail(tmp_path / "fehlt.txt").read_new() == []


# --- Tabelle ------------------------------------------------------------- #

def _modell(shown=None) -> ClientLogModel:
    model = ClientLogModel(shown or {k.key for k in KINDS if k.shown})
    model.append(parse_lines(BEISPIEL.encode()))
    return model


def test_the_newest_line_is_on_top_and_technical_lines_start_hidden(qapp) -> None:
    model = _modell()
    texte = [model.index(r, 2).data() for r in range(model.rowCount())]
    assert texte[0] == "You have entered Backstreet Hideout."
    assert texte[-1] == "You have entered Carcass."
    assert not any("Tile hash" in t for t in texte)
    assert model.counts["tech"] == 1 and model.counts["zone"] == 2


def test_a_box_hides_and_shows_its_kind(qapp) -> None:
    model = _modell()
    model.set_shown("zone", False)
    assert all(model.line(r).kind != "zone" for r in range(model.rowCount()))
    model.set_shown("tech", True)
    assert any(model.line(r).kind == "tech" for r in range(model.rowCount()))


def test_new_visible_lines_come_in_on_top(qapp) -> None:
    model = _modell()
    dazu = model.append(parse_lines((_z("23:04:00", "Tile hash: 1")
                                     + _z("23:04:01", ": Trade accepted.")).encode()))
    assert dazu == 1                                   # die technische zählt nicht
    assert model.index(0, 2).data() == "Trade accepted."


def test_kinds_are_coloured_by_the_palette(qapp) -> None:
    model = _modell()
    tod = next(r for r in range(model.rowCount()) if model.line(r).kind == "death")
    farbe = model.index(tod, 2).data(0x0009)           # ForegroundRole
    hell = QApplication.palette().color(QPalette.ColorRole.Base).lightnessF() >= 0.5
    erwartet = KIND_BY_KEY["death"].light if hell else KIND_BY_KEY["death"].dark
    assert farbe.color() == QColor(erwartet)
    assert model.index(tod, 2).data(0x0006).bold()     # FontRole
    assert model.index(tod, 0).data(0x0006) is None    # die Zeit bleibt schmal


def test_search_finds_time_kind_and_text_case_insensitive(qapp) -> None:
    model = _modell()
    assert len(model.find("carcass")) == 1
    assert len(model.find("23:0")) == model.rowCount()
    assert len(model.find("ATLAS POINT")) == 1            # die Art
    assert model.find("   ") == []


# --- Fenster ------------------------------------------------------------- #

@pytest.fixture
def fenster(qapp, tmp_path):
    w = ClientLogWindow(_log(tmp_path))
    yield w
    w.done(0)
    w.deleteLater()


def test_search_jumps_to_the_newest_match_then_older_then_back(fenster) -> None:
    """Peter: "die freie Suche, welche dann zur entsprechenden Zeile
    springt" — sie filtert nicht."""
    zeilen = fenster.model.rowCount()
    fenster.search.setText("entered")
    fenster.find(0)
    assert fenster.model.rowCount() == zeilen
    assert fenster.view.currentIndex().row() == 0          # Hideout, die neueste
    assert fenster.match_label.text() == "1 of 2"
    fenster.find(+1)
    assert fenster.model.line(fenster.view.currentIndex().row()).text == "You have entered Carcass."
    assert fenster.match_label.text() == "2 of 2"
    fenster.find(+1)                                       # am Ende von vorn
    assert fenster.match_label.text() == "1 of 2"
    fenster.find(-1)                                       # rückwärts ebenso
    assert fenster.match_label.text() == "2 of 2"
    fenster.search.setText("gibt es nicht")
    fenster.find(0)
    assert fenster.match_label.text() == "no match"


def test_shift_enter_goes_back_one_match(fenster) -> None:
    """Mit mehr als zwei Treffern: vor, vor, zurück landet in der Mitte —
    bei zweien sähen vorwärts und rückwärts gleich aus."""
    fenster.search.setText("23:0")
    fenster.find(0)
    fenster.find(+1)
    fenster.find(+1)
    assert fenster.match_label.text() == f"3 of {fenster.model.rowCount()}"
    fenster.find(-1)
    assert fenster.match_label.text() == f"2 of {fenster.model.rowCount()}"


def test_the_boxes_are_remembered(qapp, tmp_path) -> None:
    eins = ClientLogWindow(_log(tmp_path))
    eins.boxes["zone"].setChecked(False)
    eins.boxes["tech"].setChecked(True)
    eins.done(0)
    zwei = ClientLogWindow(_log(tmp_path))
    try:
        assert not zwei.boxes["zone"].isChecked() and zwei.boxes["tech"].isChecked()
        assert "zone" not in zwei.model.shown()
    finally:
        zwei.done(0)


def test_a_broken_box_setting_falls_back_sensibly(qapp, tmp_path) -> None:
    extras.settings().setValue("extras/client_log/hidden_kinds", "quatsch")
    w = ClientLogWindow(_log(tmp_path))
    try:
        assert w.model.shown() == {k.key for k in KINDS}    # unbekanntes fällt weg
    finally:
        w.done(0)


def test_toggling_keeps_the_selected_line(fenster) -> None:
    fenster.search.setText("slain")
    fenster.find(0)
    fenster.boxes["zone"].setChecked(False)
    assert fenster.model.line(fenster.view.currentIndex().row()).kind == "death"


def test_live_lines_appear_on_top_and_reading_below_stays_put(qapp, tmp_path) -> None:
    pfad = _log(tmp_path, "".join(_z(f"22:{m:02d}:00", ": Trade accepted.") for m in range(60)))
    w = ClientLogWindow(pfad)
    w.resize(600, 300)
    w.show()
    qapp.processEvents()
    try:
        from PySide6.QtWidgets import QAbstractItemView
        assert w.view.verticalScrollMode() == QAbstractItemView.ScrollMode.ScrollPerItem
        leiste = w.view.verticalScrollBar()
        leiste.setValue(20)
        oben = w.view.rowAt(0)
        zeile_oben = w.model.line(oben)
        with pfad.open("a", encoding="utf-8") as datei:
            datei.write(_z("23:30:00", ": You have entered Carcass.")
                        + _z("23:30:01", ": 3 Items identified"))
        w.poll()
        qapp.processEvents()
        assert w.model.index(0, 2).data() == "3 Items identified"
        assert w.model.line(w.view.rowAt(0)) is zeile_oben     # Ansicht steht
        assert w.boxes["identify"].text() == "Identify (1)"
    finally:
        w.done(0)


def test_closing_stops_the_polling(fenster) -> None:
    assert fenster._timer.isActive()
    fenster.done(0)
    assert not fenster._timer.isActive()


# --- Modul-Schnittstelle ------------------------------------------------- #

def test_an_extra_is_on_until_switched_off(qapp) -> None:
    assert extras.is_enabled("client_log")
    extras.set_enabled("client_log", False)
    assert not extras.is_enabled("client_log")
    assert [e.key for e in extras.all_extras()] == ["atlas", "kingsmarch", "client_log"]


def _kontext(parent, pfad):
    return extras.ExtraContext(parent=parent, client_log_path=lambda: pfad)


def test_opening_without_a_client_log_explains_why(qapp, monkeypatch) -> None:
    from PySide6.QtWidgets import QWidget
    meldungen = []
    monkeypatch.setattr("poe_view.extras.client_log.QMessageBox.information",
                        lambda *a, **_k: meldungen.append(a[2]))
    eltern = QWidget()
    client_log.open_window(_kontext(eltern, None))
    assert client_log.current_window() is None
    assert "zone watcher is currently off" in meldungen[0]


def test_opening_twice_brings_the_same_window_forward(qapp, tmp_path) -> None:
    from PySide6.QtWidgets import QWidget
    eltern = QWidget()
    pfad = _log(tmp_path)
    try:
        client_log.open_window(_kontext(eltern, pfad))
        erstes = client_log.current_window()
        client_log.open_window(_kontext(eltern, pfad))
        assert client_log.current_window() is erstes
        # Eine andere Client.txt gibt ein neues Fenster.
        andere = tmp_path / "anders" / "Client.txt"
        andere.parent.mkdir()
        andere.write_text(BEISPIEL, encoding="utf-8")
        client_log.open_window(_kontext(eltern, andere))
        assert client_log.current_window() is not erstes
        assert client_log.current_window().path == andere
    finally:
        client_log.close_window()
    assert client_log.current_window() is None


def test_a_closed_parent_does_not_leave_a_dead_window_behind(qapp, tmp_path) -> None:
    """Das Fenster hängt am Hauptfenster; ist das weg, darf der nächste
    Aufruf nicht an einem gelöschten Qt-Objekt scheitern."""
    from PySide6.QtWidgets import QWidget
    from shiboken6 import delete
    eltern = QWidget()
    client_log.open_window(_kontext(eltern, _log(tmp_path)))
    delete(eltern)
    assert client_log.current_window() is None
    client_log.close_window()


def test_the_settings_dialog_has_a_box_per_extra(qapp) -> None:
    from poe_view.ui.settings_dialog import SettingsDialog
    dialog = SettingsDialog([], [], False, "", extras=[("client_log", "📜 Client log — …", True)])
    assert dialog.result_extras_enabled() == {"client_log": True}
    dialog._extra_checks["client_log"].setChecked(False)
    assert dialog.result_extras_enabled() == {"client_log": False}


def test_the_menu_entry_opens_the_viewer_with_the_watched_log(qapp, tmp_path) -> None:
    from poe_view.ui.main_window import MainWindow
    win = MainWindow()
    try:
        win._client_log_path = _log(tmp_path)
        win._extra_actions["client_log"].trigger()
        assert client_log.current_window().path == win._client_log_path
        # Abschalten: Eintrag weg, Fenster zu.
        win._apply_extras_enabled({"client_log": False})
        assert not win._extra_actions["client_log"].isVisible()
        assert client_log.current_window() is None
        assert not extras.is_enabled("client_log")
    finally:
        client_log.close_window()
        win.worker.stop()
        win.worker.wait(5000)


def test_a_switched_off_extra_has_no_menu_entry_after_a_restart(qapp) -> None:
    from poe_view.ui.main_window import MainWindow
    extras.set_enabled("client_log", False)
    win = MainWindow()
    try:
        assert not win._extra_actions["client_log"].isVisible()
    finally:
        win.worker.stop()
        win.worker.wait(5000)
