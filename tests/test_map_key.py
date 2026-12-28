"""Die Taste für Karten (§map_key): Mods lesen und ``/kills`` schicken.

Peter, 2026-12-28: "wir könnten ja, falls man den Go Button verpasst hat,
mit unserem Hotkey die Mods manuell holen und den /kills senden"."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from poe_view import extras
from poe_view.ui import go_button, map_key
from poe_view.ui.go_button import GoButton
from poe_view.ui.key_combo import KeyCombo
from poe_view.ui.map_key import MapKey


# --- Der Druck ------------------------------------------------------------------------

@pytest.fixture
def knopf(qapp, monkeypatch):
    """``ablauf`` hält Bild und Befehl in ihrer Reihenfolge fest."""
    stand = SimpleNamespace(mods=True, grund="", uhr=1000.0, maus=QPoint(1000, 600))
    ablauf: list[str] = []
    fehler: list[str] = []
    monkeypatch.setattr(go_button.time, "monotonic", lambda: stand.uhr)
    monkeypatch.setattr(go_button.QCursor, "pos", staticmethod(lambda: stand.maus))
    k = GoButton(lambda: ablauf.append("kills") or stand.grund, lambda: False, fehler.append,
                 lambda: ablauf.append("bild") or stand.mods)
    k.stand, k.ablauf, k.fehler = stand, ablauf, fehler
    yield k
    k.vanish()
    k.close()
    k.deleteLater()


def test_the_key_works_without_the_button(knopf) -> None:
    knopf.key_pressed()
    assert knopf.ablauf == ["bild", "kills"] and not knopf.isVisible()


def test_without_mods_the_key_asks_under_the_mouse(knopf) -> None:
    """Das Gong-Fenster ist längst zu; die Frage bleibt trotzdem stehen."""
    knopf.stand.mods = False
    knopf.key_pressed()
    assert knopf.ablauf == ["bild"] and knopf.isVisible()
    assert knopf.text().startswith("No mods visible")
    assert abs(knopf.geometry().center().x() - 1000) <= 1
    knopf._pruefen(QPoint(1001, 600))
    assert knopf.isVisible()
    QTest.mouseClick(knopf, Qt.MouseButton.LeftButton)
    assert knopf.ablauf == ["bild", "bild", "kills"] and not knopf.isVisible()


def test_a_second_press_goes_anyway_even_if_the_mouse_moved(knopf) -> None:
    """Beim Spielen vertreibt die Maus die Frage sofort."""
    knopf.stand.mods = False
    knopf.key_pressed()
    knopf._pruefen(QPoint(1300, 200))
    assert not knopf.isVisible()
    knopf.stand.uhr += go_button.FRAGE_S - 1
    knopf.key_pressed()
    assert knopf.ablauf == ["bild", "bild", "kills"]


def test_much_later_it_asks_again(knopf) -> None:
    knopf.stand.mods = False
    knopf.key_pressed()
    knopf.stand.uhr += go_button.FRAGE_S + 1
    knopf.key_pressed()
    assert knopf.ablauf == ["bild", "bild"] and knopf.isVisible()


def test_one_answer_is_good_for_one_command(knopf) -> None:
    knopf.stand.mods = False
    for _ in range(3):
        knopf.key_pressed()
    assert knopf.ablauf == ["bild", "bild", "kills", "bild"]


def test_the_key_also_answers_the_question_of_a_click(knopf) -> None:
    knopf.stand.mods = False
    knopf._still_wanted = lambda: True
    knopf.pop(QPoint(1000, 600))
    QTest.mouseClick(knopf, Qt.MouseButton.LeftButton)
    knopf.key_pressed()
    assert knopf.ablauf == ["bild", "bild", "kills"] and not knopf.isVisible()


def test_a_new_map_does_not_inherit_the_question(knopf) -> None:
    knopf.stand.mods = False
    knopf._still_wanted = lambda: True
    knopf.key_pressed()
    knopf.pop(QPoint(1000, 600))
    knopf.key_pressed()
    assert knopf.ablauf == ["bild", "bild"]


def test_kills_waits_until_ctrl_is_released(knopf, monkeypatch) -> None:
    """Sonst hieße das Enter von ``/kills`` etwas anderes; ein Bild bleibt
    es trotzdem."""
    gewartet = []
    monkeypatch.setattr(go_button.QTimer, "singleShot",
                        lambda _ms, _wer, was: gewartet.append(was))
    knopf.stand.grund = "Ctrl is held down"
    knopf.key_pressed()
    assert knopf.fehler == []
    knopf.stand.grund = ""
    gewartet.pop()()
    assert knopf.ablauf == ["bild", "kills", "kills"] and gewartet == []


def test_it_gives_up_waiting(knopf, monkeypatch) -> None:
    monkeypatch.setattr(go_button.QTimer, "singleShot", lambda _ms, _wer, was: was())
    knopf.stand.grund = "Ctrl is held down"
    knopf.key_pressed()
    assert knopf.fehler == ["Ctrl is held down"]


# --- Wem die Taste gehört ----------------------------------------------------------------

@pytest.fixture
def taste(qapp, monkeypatch):
    stand = SimpleNamespace(vorn=True, karte=True, frei=True, angemeldet=[], gemeldet=[])
    monkeypatch.setattr(map_key, "game_is_foreground", lambda: stand.vorn)

    class Attrappe:
        active = False

        def __init__(self, _callback, _hotkey_id) -> None:
            pass

        def register(self, name: str) -> bool:
            stand.angemeldet.append((name, extras.key_wanted()))
            self.active = stand.frei
            return stand.frei

        def unregister(self) -> None:
            self.active = False

    monkeypatch.setattr(map_key, "GlobalHotkey", Attrappe)
    t = MapKey(lambda: None, lambda: stand.karte, stand.gemeldet.append)
    t.stand = stand
    yield t
    t.stop()


def test_the_key_is_ours_only_in_a_map_with_the_game_in_front(taste) -> None:
    taste.start("^")
    assert taste.active and extras.key_wanted()
    taste.stand.karte = False                   # Hideout, Mine, Kingsmarch
    taste.check()
    assert not taste.active and not extras.key_wanted()
    taste.stand.karte, taste.stand.vorn = True, False
    taste.check()
    assert not taste.active and not extras.key_wanted()


def test_the_claim_comes_before_the_registration(taste) -> None:
    """Der Delve-Ring gibt die Taste her, sobald ``key_wanted`` stimmt —
    bis dahin schlägt die Anmeldung fehl und wird wiederholt."""
    taste.stand.frei = False
    taste.start("^")
    taste.check()
    assert taste.stand.angemeldet == [("^", True)] * 2 and not taste.active
    taste.stand.frei = True
    taste.check()
    assert taste.active and taste.stand.gemeldet == []


def test_a_key_taken_by_another_program_is_said_once(taste) -> None:
    taste.stand.frei = False
    taste.start("^")
    for _ in range(20):
        taste.check()
    assert taste.stand.gemeldet == ["^ (key left of 1) is already used by another program."]


def test_no_key_and_stopping_release_everything(taste) -> None:
    taste.start("^")
    taste.start("")
    assert not taste.active and not extras.key_wanted() and not taste._takt.isActive()


# --- Auswahl und Hauptfenster --------------------------------------------------------------

def test_the_combo_offers_none_the_usual_and_one_of_your_own(qapp, monkeypatch) -> None:
    box = KeyCombo("^")
    gemeldet: list[str] = []
    box.key_changed.connect(gemeldet.append)
    assert [box.itemData(i) for i in range(box.count())] == ["", "^", "?"]
    antworten = iter(["key:0:117:F6", "key:0:118:F7", ""])
    monkeypatch.setattr(box, "ask", lambda: next(antworten))
    for _ in range(3):                          # F6, F7, abgebrochen
        box.setCurrentIndex(box.count() - 1)
    assert box.key() == "key:0:118:F7" and box.currentText() == "F7" and box.count() == 4
    box.setCurrentIndex(0)
    assert gemeldet == ["key:0:117:F6", "key:0:118:F7", ""]
    assert KeyCombo("key:0:117:F6").currentText() == "F6"


def test_the_main_window_ties_the_key_to_go_and_to_maps(qapp) -> None:
    from poe_view.ui.main_window import MainWindow
    win = MainWindow()
    try:
        gestartet: list[str] = []
        win._map_key.start = gestartet.append
        win._save_map_key("key:0:117:F6")
        win._set_go_session(True)
        win._set_go_session(False)
        assert gestartet == ["key:0:117:F6", ""]
        assert win._map_key_wanted() is False                   # ohne Client.txt
        for area_id, soll in (("MapWorldsPort", True), ("HideoutSlum", False),
                              ("Delve_Main", False), ("2_9_1", False)):
            win._zone_watcher = SimpleNamespace(last_area_id=area_id, last_area_seed="7",
                                                stop=lambda: None)
            assert win._map_key_wanted() is soll
        gedrueckt = []
        win._the_go_button().key_pressed = lambda: gedrueckt.append(True)
        win._on_map_key()
        assert gedrueckt == [True]
    finally:
        win._zone_watcher = None
        win.close()
        win.worker.stop()
        win.worker.wait(5000)


def test_once_both_are_read_the_game_gets_the_key_back(qapp) -> None:
    """Peter, 2026-12-28: "wenn die Kills und die Mods bereits erfolgreich
    gelesen wurden könnten wir das Feature für die Map deaktivieren"."""
    from poe_view.services import map_mods
    from poe_view.ui.main_window import MainWindow
    win = MainWindow()

    def betreten(area_id: str, seed: str) -> bool:
        win._zone_watcher = SimpleNamespace(last_area_id=area_id, last_area_level=83,
                                            last_area_seed=seed, stop=lambda: None)
        return win._map_key_wanted()

    def mods(area_id: str, seed: str) -> bool:
        win._keep_map_mods(map_mods.Reading("2026-12-28T15:00:00", area_id, "Port", 83, seed,
                                            "Covens", ["A"]))
        return win._map_key_wanted()

    def kills() -> bool:
        win._on_kills_reported(100, datetime(2026, 12, 28, 15, 0, 0))
        return win._map_key_wanted()

    try:
        assert betreten("MapWorldsPort", "7")
        assert kills()                                  # "go anyway": Mods fehlen noch
        assert not mods("MapWorldsPort", "7")
        assert not betreten("HideoutSlum", "1")
        assert not betreten("MapWorldsPort", "7")       # durchs Portal zurück
        assert betreten("MapWorldsPort", "8")           # dieselbe Karte, neu geöffnet
        assert mods("MapWorldsPort", "8")               # Antwort auf /kills steht aus
        assert not kills()
        assert betreten("MapWorldsPier", "8")
        assert betreten("MapWorldsPort", "")            # ohne Seed nie fertig
        assert mods("MapWorldsPort", "") and kills()
    finally:
        win._zone_watcher = None
        win.close()
        win.worker.stop()
        win.worker.wait(5000)


def test_a_failed_save_does_not_count_as_read(qapp, monkeypatch) -> None:
    from poe_view.services import map_mods
    from poe_view.ui.main_window import MainWindow
    monkeypatch.setattr(map_mods, "remember", lambda _datei, _karte: False)
    fenster = SimpleNamespace(_client_log_path=None, _account_name="", _map_with_mods=("", ""))
    MainWindow._keep_map_mods(fenster, map_mods.Reading("2026-12-28T15:00:00", "MapWorldsPort",
                                                        "Port", 83, "7", "", ["A"]))
    assert fenster._map_with_mods == ("", "")


def test_the_settings_carry_the_key(qapp) -> None:
    from poe_view.ui.settings_dialog import SettingsDialog
    dialog = SettingsDialog([], [], False, "", map_key="")
    assert dialog.result_map_key() == ""
    dialog._map_key_combo.setCurrentIndex(1)
    assert dialog.result_map_key() == "^"
