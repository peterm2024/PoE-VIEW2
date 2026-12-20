"""Tests für ``services/delve_depth``: welche Tiefe sich lohnt."""

import pytest

from poe_view.services import delve_depth as dd


@pytest.mark.parametrize(("tiefe", "level"), [
    (0, 34), (1, 34), (24, 57), (53, 72), (62, 74), (63, 74), (64, 75), (65, 75), (71, 76),
    (144, 82), (145, 83), (600, 83)])
def test_the_monster_level_matches_what_peter_read_in_the_game(tiefe, level) -> None:
    assert dd.monster_level(tiefe) == level


def test_depth_and_level_go_back_and_forth() -> None:
    for level in range(34, 84):
        von, bis = dd.depth_range(level)
        assert dd.monster_level(von) == level == dd.monster_level(bis)
    assert dd.depth_range(76) == (69, 73)
    assert dd.depth_range(0) is None and dd.depth_range(84) is None


def test_the_tables_belong_together() -> None:
    assert len(dd._FIRST_DEPTH) == len(dd._EXPERIENCE) == len(dd._LIFE) == 50
    for tabelle in (dd._FIRST_DEPTH, dd._EXPERIENCE, dd._LIFE):
        assert list(tabelle) == sorted(set(tabelle))


@pytest.mark.parametrize(("charakter", "bereich"), [
    (0, None), (80, (47, 54)), (85, (69, 89)), (86, (74, 113)), (88, (101, 145)), (95, (129, 145))])
def test_the_best_range_moves_down_with_the_character(charakter, bereich) -> None:
    assert dd.best_range(charakter) == bereich


def test_the_share_compares_every_level_with_the_best() -> None:
    anteile = dd.shares(87)
    assert max(anteile.values()) == 1.0 and list(anteile) == list(range(34, 84))
    assert round(anteile[77], 2) == 0.90 and round(anteile[73], 2) == 0.51
    assert dd.shares(0) == {}


def test_too_shallow_and_too_deep_are_both_worse() -> None:
    assert dd.worth(85, 72) < dd.worth(85, 77) > dd.worth(85, 83)


@pytest.mark.parametrize(("tiefe", "preis"), [
    (0, 0), (1, 21), (8, 27), (24, 45), (62, 217), (64, 217), (65, 253), (71, 253), (82, 288),
    (500, 697)])
def test_the_base_cost_matches_the_chart(tiefe, preis) -> None:
    assert dd.base_cost(tiefe) == preis
