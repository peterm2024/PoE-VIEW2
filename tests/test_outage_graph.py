"""Offline-Phasen im XP-Graphen (§xp_graph.outage_spans, Peter 2026-12-18:
"Wir könnten die ermittelten Offline-Zeitpunkte in unserem Leveling-Graph
mit einfügen" — in der Offline-Farbe, nicht in Rot)."""

from __future__ import annotations

from poe_view.services import xp_history
from poe_view.ui import theme
from poe_view.ui.xp_graph import (GRAPH_SPAN_S, XpGraph, XpPoint, graph_layout,
                                  outage_spans)

NOW = 20_000.0


def test_outages_become_spans_on_the_time_axis() -> None:
    breite = 1080.0                                   # 10 s je Pixel
    strecken = outage_spans([(NOW - 3000, NOW - 2600),     # 400 s
                             (NOW - 5000, NOW - 4995),     # ein einzelner Fehlschlag
                             (NOW - 300, None),            # läuft noch
                             (NOW - GRAPH_SPAN_S - 500, NOW - GRAPH_SPAN_S - 100)],  # zu alt
                            NOW, breite)
    assert len(strecken) == 3
    assert strecken[0] == (breite - 300, breite - 260)
    assert strecken[1][1] - strecken[1][0] >= 2.0         # schmal, aber sichtbar
    assert strecken[2] == (breite - 30, breite)


def test_the_layout_carries_outages_even_without_bars() -> None:
    layout = graph_layout([], NOW, 1080, 100, outages=[(NOW - 600, NOW - 500)])
    assert layout.outages == [(1020.0, 1030.0)]


def test_the_tooltip_names_the_outage_and_the_bar_above_it(qapp) -> None:
    graph = XpGraph()
    graph.resize(1080, 160)
    punkt = XpPoint(at=NOW - 2600, seconds=600, rate=90e6, instance="1", level=83)
    graph.set_points([punkt], NOW, now_wall=1_800_000_000.0,
                     outages=[(NOW - 2900, NOW - 2700)])
    try:
        text = graph.tooltip_at(1080 - 280)
        assert "GGG not reachable" in text and "in combat" in text
        assert "(3:20)" in text
        nur_phase = graph.tooltip_at(1080 - 1)
        assert nur_phase is None
        graph.set_points([], NOW, now_wall=1_800_000_000.0, outages=[(NOW - 100, None)])
        assert "since" in graph.tooltip_at(1080 - 5)
    finally:
        graph.close()


def test_the_outage_is_painted_in_the_offline_colour_below_the_plot(qapp) -> None:
    """Das gemalte Pixel, nicht der gesetzte Wert (CLAUDE.md) — und Orange,
    nicht das Rot der Verluste und Tode."""
    graph = XpGraph()
    graph.resize(1080, 160)
    graph.set_points([], NOW, outages=[(NOW - 3000, NOW - 2000)])
    try:
        bild = graph.grab().toImage()
        x = round(1080 - 250)
        y = round(graph._plot_height()) + 1
        assert bild.pixelColor(x, y).name() == theme.OFFLINE_COLOR
        assert theme.OFFLINE_COLOR != theme.DASH_BAD
    finally:
        graph.close()


def test_outages_survive_saving_and_a_running_one_ends_at_the_save(tmp_path) -> None:
    pfad = tmp_path / "xp.json"
    xp_history.save({}, pfad, now_mono=NOW, now_wall=1_800_000_000.0,
                    outages=[(NOW - 600, NOW - 500), (NOW - 60, None),
                             (NOW - GRAPH_SPAN_S - 900, NOW - GRAPH_SPAN_S - 800)])
    # "Neustart" eine Minute später, auf einer anderen monotonen Uhr.
    zurueck = xp_history.load_outages(pfad, now_mono=500.0, now_wall=1_800_000_060.0,
                                      span_s=GRAPH_SPAN_S)
    assert zurueck == [(500.0 - 660, 500.0 - 560), (500.0 - 120, 500.0 - 60)]


def test_a_history_without_outages_still_loads(tmp_path) -> None:
    pfad = tmp_path / "xp.json"
    pfad.write_text('{"version": 3, "saved_at": 1, "characters": {}}', encoding="utf-8")
    assert xp_history.load_outages(pfad, now_mono=NOW, now_wall=2.0, span_s=GRAPH_SPAN_S) == []


def _fenster():
    from poe_view.ui.main_window import MainWindow
    win = MainWindow()
    win._account_name = "TestAccount#1234"
    return win


def _zu(win) -> None:
    win.worker.stop()
    win.worker.wait(5000)
    win.close()


def test_the_main_window_records_outages_and_they_survive_a_restart(qapp) -> None:
    import time
    win = _fenster()
    try:
        win._on_offline_changed(True)
        win._on_offline_changed(False)
        phasen = win._outage_phases(time.monotonic())
        assert len(phasen) == 1 and phasen[0][1] is not None
        win._show_leveling("WitchOfPeter")
        assert len(win.leveling._graph._outages) == 1
    finally:
        _zu(win)
    neu = _fenster()
    try:
        assert len(neu._outage_phases(time.monotonic())) == 1
    finally:
        _zu(neu)


def test_a_running_outage_reaches_the_graph_at_once(qapp) -> None:
    import time
    win = _fenster()
    try:
        win._current_character_name = "WitchOfPeter"
        win._on_offline_changed(True)
        assert win.leveling._graph._outages[-1][1] is None
        assert win._outage_phases(time.monotonic())[-1][1] is None
    finally:
        _zu(win)
