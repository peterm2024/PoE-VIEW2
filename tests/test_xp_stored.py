"""Der gespeicherte XP-Verlauf: ohne Anmeldung zu sehen, je Konto getrennt,
und kein Speichern verliert ihn (FALLSTRICKE #140)."""

from __future__ import annotations

import json
import time

import pytest

from poe_view.api.models import Character
from poe_view.services import data_cache, xp_history
from poe_view.ui import xp_graph
from poe_view.ui.main_window import MainWindow
from poe_view.ui.xp_graph import XpPoint

A, B = "TestAccount#1234", "Demo#1"


def _char(name: str, level: int, xp: int) -> Character:
    return Character.model_validate({"name": name, "class": "Juggernaut", "level": level,
                                     "league": "Standard", "experience": xp})


def _ablegen(konto: str, *namen: str, ausfall: bool = True) -> None:
    jetzt = time.monotonic()
    xp_history.save({n: [XpPoint(at=jetzt - 600, seconds=300, rate=50e6, instance="1", level=92)]
                     for n in namen}, xp_history.path_for(konto), now_mono=jetzt,
                    now_wall=time.time(), last_seen={n: (2_400_000_000, jetzt - 500) for n in namen},
                    outages=[(jetzt - 900, jetzt - 800)] if ausfall else [])


def _datei(konto: str) -> dict:
    return json.loads(xp_history.path_for(konto).read_text(encoding="utf-8"))


@pytest.fixture
def win(qapp):
    f = MainWindow()
    f._account_name = A
    f._all_characters = [_char("WitchOfPeter", 92, 2_400_385_836), _char("PeterM", 50, 0)]
    yield f
    f.worker.stop()
    f.worker.wait(5000)
    f.close()


def test_without_a_login_the_last_known_state_is_shown(win) -> None:
    _ablegen(A, "WitchOfPeter")
    win._on_login_required("")
    win._set_pinned_character("WitchOfPeter")
    text = win.leveling._body.text().replace("\u2009", " ")
    assert "Level 92" in text and "2 400 385 836 XP total" in text
    assert "Log in to measure" in text and "zone change" not in text
    assert "Level 93 in ~" in text
    assert [p.rate for p in win.leveling._graph._points] == [50e6]
    assert win._xp_watch == {}                          # gezeigt, nicht als Basis benutzt
    win._set_pinned_character("PeterM")
    assert "XP total" not in win.leveling._body.text() and win.leveling._graph._points == []


def test_logging_in_and_out_changes_the_reason_at_once(win) -> None:
    win._set_pinned_character("WitchOfPeter")
    win._on_login_required("")
    assert "Log in to measure" in win.leveling._body.text()
    win._on_logged_in(A)
    assert "next zone change" in win.leveling._body.text()


def test_a_fetch_updates_what_the_next_start_will_show(win) -> None:
    win._on_character_snapshot("WitchOfPeter", 92, 2_500_000_000)
    assert win._all_characters[0].experience == 2_500_000_000
    neu = data_cache.CachedData()
    neu.characters = win._all_characters
    assert neu.characters[0].model_dump()["experience"] == 2_500_000_000


def test_another_account_gets_only_its_own_history(win) -> None:
    _ablegen(A, "WitchOfPeter")
    _ablegen(B, "DemoRanger", ausfall=False)
    win._on_character_snapshot("WitchOfPeter", 92, 2_400_000_000)
    win._on_character_snapshot("WitchOfPeter", 92, 2_410_000_000)
    win._on_logged_in(B)
    assert win._xp_watch == {}
    win._on_character_snapshot("DemoRanger", 90, 1_900_000_000)
    win._on_character_snapshot("DemoRanger", 90, 1_910_000_000)
    assert set(_datei(B)["characters"]) == {"DemoRanger"} == set(_datei(B)["last_seen"])
    assert len(_datei(B)["characters"]["DemoRanger"]) >= 1
    assert set(_datei(A)["characters"]) == {"WitchOfPeter"}
    assert _datei(B)["outages"] == [] and len(_datei(A)["outages"]) == 1


def test_an_outage_at_the_start_keeps_the_history(win) -> None:
    _ablegen(A, "WitchOfPeter", "PeterM")
    vorher = _datei(A)
    win._on_offline_changed(True)
    nachher = _datei(A)
    assert set(nachher["characters"]) == {"WitchOfPeter", "PeterM"} == set(nachher["last_seen"])
    assert nachher["last_seen"]["PeterM"]["experience"] == 2_400_000_000
    assert nachher["last_seen"]["PeterM"]["at"] == pytest.approx(
        vorher["last_seen"]["PeterM"]["at"], abs=5)
    win._on_character_snapshot("WitchOfPeter", 92, 2_400_000_000)
    assert set(_datei(A)["characters"]) == {"WitchOfPeter", "PeterM"}


def test_an_empty_graph_says_so(qapp, monkeypatch) -> None:
    graph = xp_graph.XpGraph()
    graph.resize(500, 160)

    def bild(punkte):
        graph.set_points(punkte, 20_000.0)
        return graph.grab().toImage()
    leer = bild([])
    voll = bild([XpPoint(at=19_000.0, seconds=600, rate=50e6, instance="1", level=90)])
    monkeypatch.setattr(xp_graph, "NO_POINTS", "")
    assert bild([]) != leer                             # der Satz steht wirklich da
    assert bild([XpPoint(at=19_000.0, seconds=600, rate=50e6, instance="1", level=90)]) == voll
    graph.close()
