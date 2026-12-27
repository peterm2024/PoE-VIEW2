"""Wen arbeiten lassen, wen anheuern: der Vergleich mit den eigenen (§4.86)."""

from __future__ import annotations

from datetime import datetime

import pytest

from poe_view.extras.kingsmarch import advice as ad
from poe_view.extras.kingsmarch import crew
from poe_view.extras.kingsmarch import recruit_log as rl
from poe_view.extras.kingsmarch import recruit_panel as rp
from poe_view.extras.kingsmarch.recruits import Recruit, Skill


def _w(lohn: int, *skills: tuple[str, int], works: str = "", number: int = 0) -> crew.Worker:
    return crew.Worker(tuple(Skill(*s) for s in skills), lohn, works,
                       datetime(2026, 12, 27, 5, 0), "", number=number)


def _rat(w: crew.Worker, alle: list[crew.Worker], ab: int = 15, kurz: bool = False):
    return ad.advise(w.skills[0], ad.place(w.recruit, w.skills[0], alle), ab, kurz)


ARJAN, STEFAAN = _w(581, ("Smelting", 3), ("Farming", 1)), _w(592, ("Smelting", 3))
SEBIRE, EMELIE = _w(840, ("Smelting", 4)), _w(957, ("Smelting", 4))
SCHMELZER = [EMELIE, SEBIRE, ARJAN, STEFAAN]


def test_the_cheapest_for_the_same_work_comes_first() -> None:
    """Rang IV kostet 840, schafft aber auch mehr als III für 581."""
    assert [_rat(w, SCHMELZER) for w in (ARJAN, STEFAAN, SEBIRE, EMELIE)] == [
        ("use first", True), ("use 2nd, 581/h is 2% cheaper", True),
        ("use 3rd, 581/h is 8% cheaper", True), ("leave idle, 581/h is 19% cheaper", False)]
    assert _rat(EMELIE, SCHMELZER, 20) == ("use 4th, 581/h is 19% cheaper", True)
    assert _rat(EMELIE, SCHMELZER, 19)[1] is False              # gemessen wird, was dasteht
    assert _rat(EMELIE, SCHMELZER, kurz=True) == ("leave idle (best \N{MINUS SIGN}19%)", False)


def test_a_risky_job_compares_wages_from_the_same_rank_up() -> None:
    vier, teuer, eins = (_w(1789, ("Mapping", 4)), _w(2322, ("Mapping", 4)), _w(868, ("Mapping", 1)))
    alle = [teuer, vier, eins]
    assert _rat(vier, alle) == ("use first at rank IV", True)   # I ist billiger, aber gefährlicher
    assert _rat(eins, alle) == ("use first at rank I", True)
    assert _rat(teuer, alle) == ("leave idle, 1,789/h is 23% cheaper", False)
    drei = _w(1800, ("Mapping", 3))
    assert "1,789/h" in _rat(drei, [*alle, drei])[0]            # höherer Rang für weniger


def test_a_ship_needs_a_crew_so_nobody_is_sent_away() -> None:
    a, b = _w(284, ("Shipping", 4)), _w(417, ("Shipping", 4))
    assert _rat(b, [a, b]) == ("use 2nd, 284/h is 32% cheaper", False)


def test_an_equal_one_is_no_reason_to_idle() -> None:
    zwilling = STEFAAN._replace(number=1)
    assert ad.place(STEFAAN.recruit, STEFAAN.skills[0], [STEFAAN]) == ad.Place(1, 0.0, None)
    assert _rat(STEFAAN, [STEFAAN, zwilling]) == ("use first", True)
    angebot = Recruit(0, STEFAAN.skills, 3000, 592)
    assert ad.saving(angebot, angebot.skills[0], [STEFAAN]) == (pytest.approx(0), STEFAAN)


@pytest.mark.parametrize(("zahl", "wort"), [(1, "first"), (2, "2nd"), (3, "3rd"), (4, "4th"),
                                            (11, "11th"), (12, "12th"), (21, "21st")])
def test_places_are_counted_in_english(zahl: int, wort: str) -> None:
    assert ad._ordinal(zahl) == wort


# --- Raulfs Angebote ----------------------------------------------------------- #

@pytest.fixture
def panel(qapp):
    p = rp.RecruitPanel(lambda: "Covens", lambda: "", lambda: None)
    p._eigene = (_w(111, ("Farming", 1)), _w(91, ("Mining", 1)), _w(1789, ("Mapping", 4)), ARJAN)
    yield p
    p.close()


def _offen(kosten: int, lohn: int, *skills: tuple[str, int]) -> Recruit:
    return Recruit(0, tuple(Skill(*s) for s in skills), kosten, lohn)


@pytest.mark.parametrize(("angebot", "text", "gruen"), [
    (_offen(504, 73, ("Farming", 1)), "saves 38/h, cost back after 14 h", True),
    (_offen(1200, 73, ("Farming", 1)), "saves 38/h, cost back after 32 h", False),
    # Rang IV schafft 2,72-mal so viel, dafür nähme der eigene 302.
    (_offen(1730, 333, ("Farming", 4)), "no better than yours at 111/h", False),
    (_offen(1730, 200, ("Farming", 4)), "saves 102/h, cost back after 17 h", True),
    (_offen(600, 127, ("Mining", 1)), "no better than yours at 91/h", False),
    (_offen(2490, 1310, ("Mapping", 2)), "saves 479/h, but more risk", False),
    (_offen(6000, 1500, ("Mapping", 4)), "saves 289/h, cost back after 21 h", True),
    (_offen(1200, 200, ("Disenchanting", 1)), "first one seen", False),
])
def test_an_offer_is_measured_against_your_cheapest(panel, angebot, text, gruen) -> None:
    schild, gut = panel._schild(angebot)
    assert schild.split("<br>")[-1] == text and gut is gruen


def test_the_job_that_pays_back_first_is_named(panel) -> None:
    """Beim Mining bringt er nichts, beim Farming spart er."""
    schild, gut = panel._schild(_offen(300, 95, ("Mining", 1), ("Farming", 1)))
    assert schild.startswith("<b>Farming I</b>") and gut
    box = panel.rank_combos["Farming"]
    box.setCurrentIndex(box.findText("not needed"))
    panel._eigene = (_w(91, ("Mining", 1)), _w(111, ("Farming", 1)))
    assert panel._schild(_offen(300, 95, ("Mining", 1), ("Farming", 1)))[0].startswith("<b>Mining I</b>")


def test_with_nobody_of_your_own_the_usual_price_decides(panel) -> None:
    panel._gesehen = [_offen(900, 300 + i, ("Disenchanting", 1)) for i in range(5)]
    schild, gut = panel._schild(_offen(1200, 200, ("Disenchanting", 1)))
    assert schild.endswith("cheaper than 5 of 5") and gut


def test_a_station_says_more_than_the_narrow_notes_at_raulf(panel) -> None:
    teuer = _w(140, ("Farming", 1)).recruit
    assert (panel._schild(teuer)[0]
            == "<b>Farming I</b> · 140/h<br>1,556 gold/1k Zanthimum<br>leave idle (best \N{MINUS SIGN}21%)")
    panel._station = "Farming"
    assert panel._schild(teuer)[0].endswith(
        "90 Zanthimum/h, 1,556 gold/1k<br>leave idle, 111/h is 21% cheaper")


def test_who_is_cheapest_here_is_not_sent_elsewhere(panel) -> None:
    beides = _w(100, ("Mining", 2), ("Farming", 1)).recruit
    panel._station = "Farming"
    assert panel._schild(beides)[0].endswith("use first")
    panel._eigene = (_w(50, ("Farming", 1)),)
    assert panel._schild(beides)[0].endswith("50% cheaper<br>better used for Mining II")


def test_the_list_repeats_what_the_notes_say(panel) -> None:
    crew.add("Covens", [crew.Seen(_w(111, ("Farming", 1)).recruit, None, _bildchen())], 1)
    panel.recruits = (_offen(504, 73, ("Farming", 1)), _w(111, ("Farming", 1)).recruit)
    panel.refresh()
    zeilen = [[panel.table.item(z, s).text() for s in (5, 9)] for z in range(2)]
    assert zeilen == [["811", "saves 38/h, cost back after 14 h"], ["1,233", "use first"]]
    assert rl.load() == []


def _bildchen():
    from PySide6.QtGui import QImage
    return QImage(160, 34, QImage.Format.Format_RGB32)
