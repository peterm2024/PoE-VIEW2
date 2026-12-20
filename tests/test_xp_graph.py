"""Tests fuer den XP/h-Verlauf im Leveling-Feld (Peter, 2026-08-13: "Wir
zeichnen einen Graph ueber die letzten 3 Stunden ... Die berechnete XP/h
des letzten Abschnitts schreiben wir einfach in den Graph") —
ARCHITEKTUR.md §4.40.

Geprueft wird die Geometrie, nicht das Bild: ``graph_layout`` rechnet
ohne Qt, ein Fehler darin waere in einer Zeichenroutine sonst nur mit
dem Auge zu finden.
"""

import pytest

from poe_view.ui.theme import DASH_BAD, DASH_OK
from poe_view.ui.xp_graph import (AVERAGE_PAUSE_S, GRAPH_SPAN_S, LOSS_SHARE, XpGraph,
                                  XpPoint, average_caption, average_window,
                                  axis_label, combined_rate, graph_layout,
                                  gross_rate, group_by_instance, label_top,
                                  span_label, visible_points)

WIDTH = 300.0
HEIGHT = 100.0


def _point(minuten_her: float, dauer_s: float, rate: float) -> XpPoint:
    """Ein Abschnitt, der vor ``minuten_her`` Minuten geendet hat. Die
    Uhr steht dabei fest auf 0 — ``now`` ist in allen Tests 0.0, alles
    Aeltere damit negativ."""
    return XpPoint(at=-minuten_her * 60.0, seconds=dauer_s, rate=rate)


def test_a_fresh_section_sits_at_the_right_edge() -> None:
    """Der Graph endet beim Jetzt. Eine Map, die gerade abgeschlossen
    wurde, gehoert also ganz rechts hin — dort schaut man zuerst."""
    layout = graph_layout([_point(0, 600, 120_000_000)], 0.0, WIDTH, HEIGHT)

    x, y, w, h, rate = layout.bars[0]
    assert x + w == pytest.approx(WIDTH)
    assert w == pytest.approx(600 / GRAPH_SPAN_S * WIDTH)   # zehn Minuten von drei Stunden
    assert h == pytest.approx(HEIGHT)                       # einziger Wert = Spitze
    assert rate == 120_000_000


def test_the_bar_width_is_the_time_the_section_took() -> None:
    """Peters Begruendung fuer das Zeitfenster: "Die meisten Gamer
    schliessen eine Map innerhalb von 5 Minuten ab." Genau dieser
    Unterschied soll sichtbar sein — eine lange Map ist ein breiterer
    Balken, nicht nur ein weiterer Punkt."""
    lang, kurz = graph_layout(
        [_point(20, 900, 50_000_000), _point(2, 120, 50_000_000)],
        0.0, WIDTH, HEIGHT).bars

    assert lang[2] == pytest.approx(kurz[2] * 7.5)          # 15 min gegen 2 min


def test_gaps_stay_empty_instead_of_being_connected() -> None:
    """Wo nichts gezeichnet ist, wurde keine Erfahrung gemacht — Pause,
    Stadt, Truhe sortieren. Eine durchgezogene Linie muesste dort etwas
    behaupten; die beiden Balken duerfen sich deshalb nicht beruehren."""
    frueh, spaet = graph_layout(
        [_point(120, 300, 40_000_000), _point(5, 300, 40_000_000)],
        0.0, WIDTH, HEIGHT).bars

    assert frueh[0] + frueh[2] < spaet[0]


def test_sections_older_than_the_window_drop_out() -> None:
    layout = graph_layout([_point(240, 600, 90_000_000), _point(10, 600, 30_000_000)],
                          0.0, WIDTH, HEIGHT)

    assert len(layout.bars) == 1
    assert layout.peak == 30_000_000        # der Vier-Stunden-Balken skaliert nicht mehr mit
    assert visible_points([_point(240, 600, 1.0)], 0.0) == []


def test_a_deadly_section_hangs_below_the_zero_line() -> None:
    """Ab Akt 5 kostet der Tod Erfahrung. Ein Abschnitt mit Verlust darf
    nicht wie ein magerer Gewinn aussehen (dieselbe Entscheidung wie bei
    ``_format_xp_rate``, das das Vorzeichen ebenfalls stehen laesst)."""
    layout = graph_layout([_point(30, 600, 100.0), _point(5, 600, -25.0)],
                          0.0, WIDTH, HEIGHT)
    gewinn, verlust = layout.bars

    assert layout.zero_y == pytest.approx(HEIGHT * 100 / 125)   # Verlust unter der Kappung
    assert gewinn[1] + gewinn[3] == pytest.approx(layout.zero_y)   # endet auf der Null-Linie
    assert verlust[1] == pytest.approx(layout.zero_y)              # beginnt dort und faellt


def test_a_very_short_section_stays_visible() -> None:
    """Zwei Sekunden von drei Stunden sind ein Fuenfzigstel Pixel. Ohne
    Mindestbreite waere so ein Abschnitt unsichtbar — und ausgerechnet
    die kurzen Abschnitte tragen die hoechsten Raten."""
    x, _y, w, h, _rate = graph_layout([_point(0, 2, 900_000_000)],
                                      0.0, WIDTH, HEIGHT).bars[0]

    assert w >= 2.0
    assert x >= 0.0


def test_an_empty_history_draws_an_empty_axis() -> None:
    layout = graph_layout([], 0.0, WIDTH, HEIGHT)

    assert layout.bars == []
    assert layout.zero_y == HEIGHT          # Null-Linie unten, kein Balken darueber


def test_axis_label_is_coarser_than_the_number_next_to_it() -> None:
    """An der Achse steht die Groessenordnung, die genaue Zahl steht als
    Text im selben Feld ("119.2M XP/h"). Zweimal dieselbe Zahl
    verschieden genau nebeneinander liest sich wie ein Widerspruch."""
    assert axis_label(119_200_000) == "119M"
    assert axis_label(2_500_000_000) == "2.5B"
    assert axis_label(340_000) == "340K"
    assert axis_label(-1_000_000) == "-1M"


def test_the_widget_survives_a_paint_with_and_without_data(qapp) -> None:
    """Kein Bildvergleich, nur die Zusicherung, dass beide Faelle
    ueberhaupt durchlaufen — ein leerer Graph ist der Normalfall beim
    Start."""
    graph = XpGraph()
    graph.resize(300, 120)

    graph.clear()
    graph.render(graph.grab())

    graph.set_points([_point(20, 600, 12_000_000), _point(1, 300, -400_000)], 0.0)
    graph.render(graph.grab())

    assert len(graph._points) == 2


# --- Eine Map mit Unterbrechung (Peter, 2026-08-13) -------------------- #
#
# Sein echter Ablauf, Zahlen aus dem Log: 17:23:13 rein, 17:29:15 raus
# (+14.643.224 in 362 s = 145,6 Mio./h), 56 s im Hideout verkauft,
# 17:30:11 zurueck, 17:32:03 raus (+686.080 in 112 s = 22,1 Mio./h).
# Beide Male dieselbe Instanz 2308728564.

_MAP = "2308728564"
_VERKAUFSPAUSE = [
    XpPoint(at=-170.0, seconds=362.0, rate=145_600_000.0, instance=_MAP),
    XpPoint(at=0.0, seconds=112.0, rate=22_100_000.0, instance=_MAP),
]


def test_two_visits_to_one_map_form_a_group() -> None:
    assert [len(g) for g in group_by_instance(_VERKAUFSPAUSE)] == [2]


def test_two_maps_of_the_same_name_are_not_grouped() -> None:
    """Der Grund, warum es die Instanz-Kennung braucht: Zwei Maps
    gleichen Namens hintereinander sind zwei Maps. Am Zonennamen waeren
    sie nicht zu unterscheiden."""
    zwei = [XpPoint(at=-600.0, seconds=300.0, rate=1.0, instance="aaa"),
            XpPoint(at=0.0, seconds=300.0, rate=1.0, instance="bbb")]

    assert [len(g) for g in group_by_instance(zwei)] == [1, 1]


def test_without_an_instance_id_nothing_is_grouped() -> None:
    """Ohne die DEBUG-Zeile in der Client.txt steht jeder Aufenthalt fuer
    sich — lieber nicht gruppieren als falsch gruppieren."""
    ohne = [XpPoint(at=-600.0, seconds=300.0, rate=1.0),
            XpPoint(at=0.0, seconds=300.0, rate=1.0)]

    assert [len(g) for g in group_by_instance(ohne)] == [1, 1]


def test_the_combined_rate_weighs_by_time_not_by_section() -> None:
    """Ein Mittel UEBER die beiden Raten waere (145,6 + 22,1) / 2 = 83,9
    Mio./h — falsch, weil der erste Abschnitt dreimal so lang war. Richtig
    ist die Summe der Erfahrung durch die Summe der GESPIELTEN Zeit."""
    assert combined_rate(_VERKAUFSPAUSE) == pytest.approx(116_400_000, rel=0.001)
    assert combined_rate(_VERKAUFSPAUSE) != pytest.approx(83_850_000, rel=0.01)


def test_the_group_area_spans_the_break_and_sits_at_the_common_rate() -> None:
    """Peter: "Zusammenfassen will ich die beiden Balken nicht, weil hier
    sieht man wirklich schoen wann man raus und wieder rein ist und was
    das gekostet hat." Also bleiben die Balken einzeln, und die Flaeche
    dahinter spannt sich UEBER die Pause — genau die macht sie sichtbar."""
    layout = graph_layout(_VERKAUFSPAUSE, 0.0, WIDTH, HEIGHT)
    (gx, gy, gw, gh), = layout.groups
    erster, zweiter = layout.bars

    assert gx == pytest.approx(erster[0])              # beginnt am ersten Aufenthalt
    assert gx + gw == pytest.approx(zweiter[0] + zweiter[2])   # endet am zweiten
    assert gw > erster[2] + zweiter[2]                 # die Pause liegt dazwischen
    # Hoehe = gemeinsame Rate, also zwischen den beiden Balken.
    assert zweiter[3] < gh < erster[3]
    assert len(layout.bars) == 2                       # die Balken bleiben getrennt


def test_a_single_section_gets_no_area_behind_it() -> None:
    """Ein Rechteck deckungsgleich hinter einem einzelnen Balken waere
    reine Verdopplung."""
    layout = graph_layout([_VERKAUFSPAUSE[0]], 0.0, WIDTH, HEIGHT)

    assert layout.groups == []


def test_the_average_line_is_the_rate_over_its_own_stretch() -> None:
    """Sie steht ruhig, waehrend die einzelnen Abschnitte springen — und
    beantwortet damit, was ein einzelner Balken nicht kann: liege ich
    ueber oder unter meinem Schnitt?

    Hier deckt der Zeitraum beide Abschnitte ab (dieselbe Stufe, 56 s
    Pause), der Wert ist also derselbe wie ueber alles Sichtbare. Wo er
    das NICHT ist, steht weiter unten."""
    layout = graph_layout(_VERKAUFSPAUSE, 0.0, WIDTH, HEIGHT)

    assert layout.average == pytest.approx(combined_rate(_VERKAUFSPAUSE))
    assert layout.average_y is not None
    # Zwischen den beiden Balken, wie die Rate selbst.
    assert layout.bars[0][1] < layout.average_y < layout.bars[1][1]


# --- Der Zeitraum, fuer den der Schnitt gilt (Peter, 2026-08-23) ------- #
#
# "Wir muessen auf alle Faelle irgendwie kenntlich machen, fuer welchen
# Bereich die gelten. Auch sollten wir ueberlegen, fuer welchen Zeitraum
# wir die maximal berechnen, wahrscheinlich am sinnvollsten der Zeitpunkt
# seit dem letzten Level zusammen mit der aktuellen Sessionlaenge (hier
# aber maximal 3h)."


def _stufe(minuten_her: float, dauer_s: float, rate: float, level: int) -> XpPoint:
    """Wie ``_point``, nur mit Stufe — die begrenzt den Zeitraum."""
    return XpPoint(at=-minuten_her * 60.0, seconds=dauer_s, rate=rate, level=level)


def test_the_stretch_stops_at_the_last_level_up() -> None:
    """Der Schnitt beantwortet "wie schnell komme ich auf DIESER Stufe
    voran". Was auf der vorigen verdient wurde, gehoert nicht hinein."""
    punkte = [_stufe(60, 600, 1_000_000, 33),
              _stufe(40, 600, 2_000_000, 33),
              _stufe(5, 600, 3_000_000, 34)]

    assert average_window(punkte, 0.0) == [punkte[-1]]


def test_sections_before_the_level_up_do_not_pull_the_average() -> None:
    """Die Gegenprobe zur Geometrie: Der WERT muss sich mit dem Zeitraum
    aendern, sonst waere die kuerzere Linie nur Kosmetik."""
    punkte = [_stufe(60, 600, 1_000_000, 33),
              _stufe(40, 600, 2_000_000, 33),
              _stufe(5, 600, 3_000_000, 34)]
    layout = graph_layout(punkte, 0.0, WIDTH, HEIGHT)

    assert layout.average == pytest.approx(3_000_000)
    assert layout.average != pytest.approx(combined_rate(punkte))


def test_a_break_longer_than_half_an_hour_ends_the_stretch() -> None:
    """Zwei Stunden nichts getan ist keine Fortsetzung derselben Runde,
    auch wenn dieselbe Stufe noch steht (spaetes Spiel, in dem eine Stufe
    laenger dauert als ein Abend)."""
    punkte = [_stufe(120, 600, 1_000_000, 90),
              _stufe(5, 600, 3_000_000, 90)]

    assert average_window(punkte, 0.0) == [punkte[-1]]


def test_a_seventeen_minute_gap_is_still_playing() -> None:
    """Die gemessene Obergrenze im laufenden Betrieb (§4.35). Eine
    Schwelle, die hier schon trennt, wuerde mitten im Spielen trennen —
    genau der Fehler, den ``_XpWatch`` fuer die Rate vermeidet."""
    punkte = [_stufe(40, 600, 1_000_000, 90),
              _stufe(13, 600, 3_000_000, 90)]  # beginnt bei -23 min

    assert average_window(punkte, 0.0) == punkte
    assert AVERAGE_PAUSE_S > 17 * 60


def test_unknown_levels_never_cut_the_stretch() -> None:
    """Stufe 0 heisst "nicht bekannt" — etwa bei einem Verlauf aus einer
    Fassung, die sie noch nicht mitgeschrieben hat. Lieber gar nicht
    trennen als an einer erfundenen Stelle."""
    punkte = [_point(40, 600, 1_000_000), _point(13, 600, 3_000_000)]

    assert average_window(punkte, 0.0) == punkte


def test_the_stretch_never_reaches_beyond_the_graph() -> None:
    """Drei Stunden sind die aeussere Grenze: Was nicht gezeichnet wird,
    darf auch nicht mitgerechnet werden."""
    punkte = [_stufe(240, 600, 9_000_000, 90), _stufe(5, 600, 3_000_000, 90)]
    layout = graph_layout(punkte, 0.0, WIDTH, HEIGHT)

    assert average_window(punkte, 0.0) == [punkte[-1]]
    assert layout.average_span_s <= GRAPH_SPAN_S


def test_the_solid_stretch_starts_where_its_first_section_starts() -> None:
    """Gezeichnet wird die Strecke, die der Schnitt abdeckt — sie beginnt
    beim Betreten der Zone, nicht bei ihrer Veroeffentlichung."""
    punkte = [_stufe(60, 600, 1_000_000, 33), _stufe(5, 600, 3_000_000, 34)]
    layout = graph_layout(punkte, 0.0, WIDTH, HEIGHT)

    assert layout.average_span_s == pytest.approx(15 * 60)      # 5 min + 10 min Dauer
    assert layout.average_x == pytest.approx(WIDTH - 15 * 60 / GRAPH_SPAN_S * WIDTH)
    assert layout.average_x == pytest.approx(layout.bars[-1][0])


def test_the_stretch_cannot_run_out_of_the_picture() -> None:
    """Ein Abschnitt, der links angeschnitten ist, zieht die Linie nicht
    aus dem Bild hinaus."""
    layout = graph_layout([_stufe(175, 900, 1_000_000, 33)], 0.0, WIDTH, HEIGHT)

    assert layout.average_x == 0.0


def test_an_uninterrupted_stretch_covers_the_full_width() -> None:
    """Ohne Aufstieg und ohne Pause gibt es nichts abzugrenzen — dann
    sieht die Linie aus wie vorher, nur eben zu Recht."""
    # Neun Abschnitte im Abstand von zehn Minuten, ueber das ganze
    # Fenster verteilt und alle auf derselben Stufe.
    punkte = [_stufe(175 - 20 * i, 600, 1_000_000, 90) for i in range(9)]
    layout = graph_layout(punkte, 0.0, WIDTH, HEIGHT)

    assert average_window(punkte, 0.0) == punkte
    assert layout.average_x == 0.0


def test_span_label_reads_as_a_length_of_time() -> None:
    """Neben dem Schnitt steht, wie lang seine Strecke ist. Unter einer
    Minute waere "0 min" irrefuehrend — es ist ja etwas gemessen worden."""
    assert span_label(34 * 60) == "34 min"
    assert span_label(90 * 60) == "1 h 30 min"
    assert span_label(30) == "1 min"


def test_the_widget_paints_a_cut_stretch(qapp) -> None:
    """Beide Zweige der Zeichnung einmal ausfuehren: gestrichelt vor dem
    Zeitraum, dick und gruen darueber."""
    graph = XpGraph()
    graph.resize(300, 120)
    graph.set_points([_stufe(60, 600, 1_000_000, 33),
                      _stufe(5, 600, 3_000_000, 34)], 0.0)
    graph.render(graph.grab())

    assert graph._points[-1].level == 34


# --- Die Beschriftung braucht Platz (Peter, 2026-08-24) ---------------- #
#
# Mit einem Bild seines Leveling-Felds: "ich kann die XP/h hier nicht
# lesen". Der Schnitt lag dicht unter der Spitze, der Text landete
# oberhalb des Widgets und obendrein in der Spitzen-Beschriftung.

ZEILE, HOEHE = 12.0, 100.0


def test_the_label_sits_above_its_line() -> None:
    """Der Normalfall bleibt, wie er war."""
    assert label_top(50.0, ZEILE, HOEHE) == 38.0


def test_a_line_near_the_top_pushes_the_label_below_it() -> None:
    """Sonst faellt der Text aus dem Bild — genau Peters Fall."""
    assert label_top(2.0, ZEILE, HOEHE) >= 0.0


def test_the_label_never_lands_in_the_first_row() -> None:
    """Dort steht die Spitze. Zwei Beschriftungen uebereinander sind
    schlechter als eine verschobene."""
    for average_y in (0.0, 1.0, 5.0, 11.0, 12.0):
        assert label_top(average_y, ZEILE, HOEHE) >= ZEILE


def test_the_label_stays_inside_the_plot() -> None:
    """Unter dem unteren Rand verschwaende sie in der Zeitachse.

    Der Fall braucht einen FLACHEN Graphen: Nur dann reicht "eine Zeile
    unter die Linie" ueber den Rand hinaus. Bei voller Hoehe greift schon
    der Normalfall (ueber der Linie), und die Begrenzung waere nie
    befragt — mit HOEHE als Plot-Hoehe pruefte dieser Test nichts."""
    flach = 25.0
    oben = label_top(20.0, ZEILE, flach)

    assert oben + ZEILE <= flach
    assert oben >= ZEILE          # und trotzdem nicht in der ersten Zeile



# --- Todes-Marker (Client.txt) an der Zeitachse ------------------------ #

def test_a_death_inside_the_window_gets_a_mark_at_its_time() -> None:
    """Eine Stunde her bei drei Stunden Fenster: der Marker sitzt bei
    zwei Dritteln der Breite."""
    layout = graph_layout([_point(5, 300, 1000.0)], now=0.0,
                          width=WIDTH, height=HEIGHT,
                          deaths=[-3600.0])
    assert layout.marks == pytest.approx([WIDTH * 2 / 3])


def test_a_death_outside_the_window_gets_no_mark() -> None:
    layout = graph_layout([_point(5, 300, 1000.0)], now=0.0,
                          width=WIDTH, height=HEIGHT,
                          deaths=[-GRAPH_SPAN_S - 1.0])
    assert layout.marks == []


def test_death_marks_survive_an_empty_graph() -> None:
    """Anlass (2026-09-13): Ein Tod ist KEIN Balken-Ereignis — er muss
    auch dann sichtbar sein, wenn (noch) kein Abschnitt im Fenster liegt,
    und erst recht auf einem gruenen Balken, in dessen Netto er
    verschwindet (Tod 19:39:09 in +1,9-Mio.-Fenster)."""
    layout = graph_layout([], now=0.0, width=WIDTH, height=HEIGHT,
                          deaths=[-1800.0])
    assert layout.bars == []
    assert layout.marks == pytest.approx([WIDTH * 5 / 6])


def test_a_death_mark_hangs_from_the_top_and_leaves_the_bars_alone(qapp) -> None:
    """Peter, 2026-09-16, zur Linie ueber die volle Hoehe aus v0.13.0:
    "das versaut die ganze Anzeige". Jetzt ein kleines Dreieck an der
    Oberkante: rot in den ersten Zeilen, darunter der Balken in seiner
    eigenen Farbe."""
    from PySide6.QtGui import QColor
    from poe_view.ui.theme import DASH_BAD, DASH_OK

    graph = XpGraph()
    graph.resize(300, 120)
    # Ein Balken ueber die volle Breite, der Tod mittendrin.
    graph.set_points([_point(0, 3 * 3600, 1000.0)], 0.0, deaths=[-5400.0])
    bild = graph.grab().toImage()
    x = 150

    assert QColor(bild.pixel(x, 1)).name() == QColor(DASH_BAD).name()
    assert QColor(bild.pixel(x, 40)).name() == QColor(DASH_OK).name()


# --- Verluste bekommen hoechstens ein Viertel der Hoehe (2026-09-16) --- #

def test_a_huge_loss_is_capped_and_marked_as_clipped() -> None:
    """Peter, 2026-09-16: "Durch die Laenge dieser Striche wird der Graph
    ganz nach oben gedrueckt und unleserlich." Ein Tod in einem
    28-Sekunden-Fenster: -584M/h gegen 86M/h Spitze. Der Verlust bekommt
    hoechstens NEGATIVE_SHARE der Hoehe, der Massstab folgt der Spitze."""
    from poe_view.ui.xp_graph import NEGATIVE_SHARE

    layout = graph_layout([_point(30, 600, 86e6), _point(5, 28, -584e6)],
                          0.0, WIDTH, HEIGHT)
    gewinn, verlust = layout.bars

    assert layout.zero_y == pytest.approx(HEIGHT * (1 - NEGATIVE_SHARE))
    assert gewinn[3] == pytest.approx(layout.zero_y)          # Spitze fuellt den Gewinn-Teil
    assert verlust[1] + verlust[3] == pytest.approx(HEIGHT)   # endet am unteren Rand
    assert layout.clipped == [1]


def test_a_loss_within_the_share_is_not_clipped() -> None:
    layout = graph_layout([_point(30, 600, 100.0), _point(5, 600, -20.0)],
                          0.0, WIDTH, HEIGHT)

    assert layout.clipped == []
    assert layout.zero_y == pytest.approx(HEIGHT * 100 / 120)


def test_the_average_line_follows_the_capped_scale() -> None:
    """Der Schnitt liegt auf demselben Massstab wie die Balken — sonst
    stuende die Linie nach der Kappung an einer falschen Hoehe."""
    layout = graph_layout([_point(30, 600, 86e6), _point(5, 28, -584e6)],
                          0.0, WIDTH, HEIGHT)
    scale = layout.zero_y / 86e6

    assert layout.average_y == pytest.approx(layout.zero_y - layout.average * scale)


def test_a_clipped_bar_carries_a_gap_near_its_end(qapp) -> None:
    """Die Bruchmarke: kurz ueber dem unteren Rand ein Spalt in
    Grundfarbe — der Balken ist sichtbar gekappt, nicht bloss kurz."""
    from PySide6.QtGui import QColor
    from poe_view.ui.theme import DASH_BAD

    graph = XpGraph()
    graph.resize(300, 120)
    graph.set_points([_point(150, 600, 86e6), _point(0, 3600, -584e6)], 0.0)
    bild = graph.grab().toImage()
    x = 250
    rot = QColor(DASH_BAD).name()
    spalte = [QColor(bild.pixel(x, y)).name() == rot for y in range(bild.height())]
    ende = max(y for y, ist_rot in enumerate(spalte) if ist_rot)   # unterstes Rot

    # Ueber dem Ende: erst Rot, dann der Spalt, darueber wieder Rot.
    assert spalte[ende] and spalte[ende - 1]
    assert not all(spalte[ende - 6:ende])                          # der Spalt
    assert spalte[ende - 8]


# --- Geschaetzte Abschnitte aus der Client.txt (Peter, 2026-09-22) ------ #

def test_estimated_sections_are_marked_in_the_layout() -> None:
    """Die Zeichnung muss sie unterscheiden koennen, ohne die Punkte
    selbst noch einmal durchzugehen — wie bei den gekappten Balken."""
    layout = graph_layout([XpPoint(at=-1800.0, seconds=600.0, rate=40e6, estimated=True),
                           XpPoint(at=-600.0, seconds=300.0, rate=40e6, estimated=True),
                           XpPoint(at=-60.0, seconds=200.0, rate=20e6)],
                          0.0, WIDTH, HEIGHT)

    assert layout.estimated == [0, 1]
    assert len(layout.bars) == 3


def test_an_estimated_bar_is_drawn_fainter_than_a_measured_one(qapp) -> None:
    """Peters Wahl 2026-09-22: "blasser, sonst gleich". Gleiche Farbe,
    gleiche Form, halbe Deckkraft — bei drei Pixel schmalen Balken
    traegt eine Schraffur nicht, ein Umriss frisst den Balken auf."""
    from PySide6.QtGui import QColor

    from poe_view.ui.theme import DASH_OK
    from poe_view.ui.xp_graph import _ESTIMATED_ALPHA

    graph = XpGraph()
    graph.resize(300, 120)
    # Zwei gleich hohe Balken nebeneinander: links geschaetzt, rechts
    # gemessen. Gleiche Rate, damit nur die Deckkraft sie unterscheidet.
    graph.set_points([XpPoint(at=-5400.0, seconds=5400.0, rate=1000.0, estimated=True),
                      XpPoint(at=0.0, seconds=5400.0, rate=1000.0)], 0.0)
    bild = graph.grab().toImage()

    gemessen = QColor(bild.pixel(250, 40))
    geschaetzt = QColor(bild.pixel(50, 40))

    assert gemessen.name() == QColor(DASH_OK).name()
    assert geschaetzt.name() != gemessen.name()
    # Halb durchsichtig auf dem Hintergrund: jeder Kanal liegt zwischen
    # Grund und voller Farbe, und zwar in der Naehe des Mischwerts.
    grund = QColor(graph.palette().window().color())
    for kanal in ("red", "green", "blue"):
        erwartet = (getattr(gemessen, kanal)() * _ESTIMATED_ALPHA
                    + getattr(grund, kanal)() * (1 - _ESTIMATED_ALPHA))
        assert abs(getattr(geschaetzt, kanal)() - erwartet) <= 2, kanal


def test_estimated_sections_still_count_towards_the_average() -> None:
    """Sie sind echte Spielzeit mit echtem Zuwachs — nur ihre Aufteilung
    ist geschaetzt. Aus dem Schnitt herauszuhalten hiesse, eine Linie
    ueber Balken zu ziehen, die nicht mitzaehlen."""
    punkte = [XpPoint(at=-1200.0, seconds=600.0, rate=10e6, estimated=True),
              XpPoint(at=-60.0, seconds=600.0, rate=30e6)]

    assert combined_rate(punkte) == pytest.approx(20e6)
    assert combined_rate(average_window(punkte, 0.0)) == pytest.approx(20e6)


# --- Netto und Brutto am Schnitt (Peter, 2026-09-23) -------------------- #
#
# Sein Bild jenes Abends, Zahlen aus dem Log: fuenf Abschnitte, drei Tode
# darin. Netto blieben in 23 Minuten 28.647 XP uebrig — 89K/h gegen eine
# Spitze von 39 Mio. "Ich bin mir nicht sicher, ob das was ich hier sehe,
# sinnvoll ist oder nuetzlich."

_PETERS_ABEND = [XpPoint(at=-1116.0, seconds=195.0, rate=-67_600_000, level=78),
                 XpPoint(at=-821.0, seconds=290.0, rate=39_500_000, level=78),
                 XpPoint(at=-341.0, seconds=378.0, rate=-18_800_000, level=78),
                 XpPoint(at=-107.0, seconds=196.0, rate=36_000_000, level=78),
                 XpPoint(at=0.0, seconds=106.0, rate=17_700_000, level=78)]


def test_the_gross_rate_leaves_the_losing_stretches_out() -> None:
    """Was hereinkaeme, wenn nichts schiefginge — gerechnet ueber die
    Abschnitte ohne Verlust, nicht ueber die Tode."""
    brutto = gross_rate(_PETERS_ABEND)

    gewinn = 39_500_000 * 290 + 36_000_000 * 196 + 17_700_000 * 106
    assert brutto == pytest.approx(gewinn / (290 + 196 + 106))
    assert round(brutto / 1e6) == 34          # gegen 89K netto


def test_a_window_without_losses_says_nothing_about_gross() -> None:
    """Sonst staende dieselbe Zahl zweimal in derselben Zeile."""
    layout = graph_layout([_point(30, 600, 40e6), _point(5, 600, 20e6)],
                          0.0, WIDTH, HEIGHT)

    assert layout.gross == 0.0
    assert average_caption(layout.average, layout.gross, 1800) == "⌀ 30M · 30 min"


def test_losses_in_the_window_put_both_numbers_in_the_caption() -> None:
    """Der Abstand der beiden Zahlen ist der Preis des Sterbens."""
    layout = graph_layout(_PETERS_ABEND, 0.0, WIDTH, HEIGHT)

    assert layout.gross > 0
    beschriftung = average_caption(layout.average, layout.gross,
                                   layout.average_span_s)
    assert "net" in beschriftung and "gross" in beschriftung
    assert beschriftung.startswith("⌀ ")
    # Netto klein, Brutto gross — genau der Kontrast, um den es geht.
    assert layout.average < layout.gross / 10


def test_a_small_negative_average_is_drawn_below_the_zero_line(qapp) -> None:
    """Wer unterm Strich Erfahrung verliert, soll das sehen. Vorher
    verschwand die Linie, sobald der Schnitt unter null rutschte — die
    wichtigste Auskunft des Graphen fiel damit genau dann aus, wenn sie am
    meisten zaehlt."""
    from PySide6.QtGui import QColor

    from poe_view.ui.xp_graph import _AVERAGE_SPAN_COLOR

    punkte = [XpPoint(at=-600.0, seconds=600.0, rate=30e6, level=78),
              XpPoint(at=0.0, seconds=600.0, rate=-35e6, level=78)]
    layout = graph_layout(punkte, 0.0, WIDTH, HEIGHT)

    assert layout.average == pytest.approx(-2.5e6)
    assert layout.average_y > layout.zero_y        # unter der Null-Linie

    graph = XpGraph()
    graph.resize(300, 120)
    graph.set_points(punkte, 0.0)
    bild = graph.grab().toImage()
    treffer = [y for x in range(0, 300, 7) for y in range(bild.height())
               if QColor(bild.pixel(x, y)).name() == QColor(_AVERAGE_SPAN_COLOR).name()]

    assert treffer, "Schnitt-Linie fehlt im Bild"
    graph_layout_y = graph_layout(punkte, 0.0, 300, 120 - 12).zero_y
    assert min(treffer) > graph_layout_y


def test_a_deep_negative_average_keeps_its_number_but_drops_the_line(qapp) -> None:
    """Der Verlust-Bereich hat nur ein Viertel der Hoehe
    (§NEGATIVE_SHARE) — ein Schnitt von -584M gegen 86M Spitze liegt weit
    darunter. Am Rand geklemmt zerschnitte die Linie den gekappten Balken
    und behauptete eine Hoehe, die nicht stimmt. Sie bleibt deshalb weg;
    die Zahl steht trotzdem da."""
    from PySide6.QtGui import QColor

    from poe_view.ui.xp_graph import _AVERAGE_COLOR, _AVERAGE_SPAN_COLOR

    punkte = [_point(150, 600, 86e6), _point(0, 3600, -584e6)]
    layout = graph_layout(punkte, 0.0, WIDTH, HEIGHT)
    assert layout.average_y > HEIGHT               # ausserhalb des Bildes

    graph = XpGraph()
    graph.resize(300, 120)
    graph.set_points(punkte, 0.0)
    bild = graph.grab().toImage()
    farben = {QColor(bild.pixel(x, y)).name()
              for x in range(0, 300, 3) for y in range(bild.height())}

    assert QColor(_AVERAGE_SPAN_COLOR).name() not in farben     # keine Linie
    assert QColor(_AVERAGE_COLOR).name() in farben              # aber die Zahl


def test_the_caption_still_fits_the_panel(qapp) -> None:
    """Die Zeile steht IM Graphen, nicht darunter. Gemessen statt
    gezaehlt: der laengstmoegliche Wortlaut in der Schrift, die
    ``paintEvent`` benutzt, gegen die Breite aus Peters Bild."""
    from PySide6.QtGui import QFontMetrics

    graph = XpGraph()
    graph.resize(520, 150)
    schrift = graph.font()
    schrift.setPointSizeF(max(7.0, schrift.pointSizeF() - 1.5))

    lang = average_caption(-89_000, 331_000_000, 3 * 3600)
    assert QFontMetrics(schrift).horizontalAdvance(lang) < 520 - 4, lang


# --- Tooltip je Balken (Peter, 2026-10-02: "für jede Area ein Mouseover
# ... welche Map oder Zone, wieviel XP/h, wieviel XP-Malus") ------------- #

from poe_view.ui.xp_graph import XpPoint, bar_at, graph_layout, point_tooltip  # noqa: E402

_NOW = 10_000.0
_WALL = 1_790_000_000.0   # 2026-09-21 irgendwann — nur die Uhrzeit zählt


def test_the_tooltip_names_zone_tier_rate_and_penalty() -> None:
    punkt = XpPoint(at=_NOW - 60, seconds=600, rate=6_000_000, level=79,
                    zones=(("Port", "MapWorldsPort", 70, 600.0),))
    text = point_tooltip(punkt, [punkt], _NOW, _WALL)
    assert "Port (tier 3, level 70)" in text
    assert "10:00 in combat" in text
    assert "+1 000 000 XP" in text
    assert "6.00 M XP/h" in text
    # Sicherheitsabstand bei 79: 7 Level; 9 Level Abstand → 91 %
    assert "Character level 79 in area level 70: 91% XP" in text


def test_no_penalty_is_said_plainly() -> None:
    punkt = XpPoint(at=_NOW, seconds=60, rate=600_000, level=79,
                    zones=(("Azurite Mine", "Delve_Main", 78, 60.0),))
    text = point_tooltip(punkt, [punkt], _NOW, _WALL)
    assert "Azurite Mine (level 78)" in text          # keine Tier im Bergwerk
    assert "tier" not in text
    assert "no penalty" in text


def test_several_zones_are_listed_with_their_time() -> None:
    punkt = XpPoint(at=_NOW, seconds=660, rate=1e6, level=79,
                    zones=(("Port", "MapWorldsPort", 70, 600.0),
                           ("Ancient Catacomb", "MapSideArea4_2", 81, 60.0)))
    text = point_tooltip(punkt, [punkt], _NOW, _WALL)
    assert "Port + Ancient Catacomb" in text
    assert "Port (tier 3, level 70): 10:00" in text
    assert "Ancient Catacomb (tier 14, level 81): 1:00" in text


def test_deaths_group_and_estimate_are_mentioned() -> None:
    a = XpPoint(at=_NOW - 900, seconds=300, rate=2e6, instance="7", level=79,
                zones=(("Port", "MapWorldsPort", 70, 300.0),), deaths=2,
                estimated=True)
    b = XpPoint(at=_NOW, seconds=300, rate=4e6, instance="7", level=79)
    text = point_tooltip(a, [a, b], _NOW, _WALL)
    assert "☠ 2 deaths" in text
    assert "Whole map, 2 sections: 10:00 · 3.00 M XP/h" in text
    assert "Estimated" in text


def test_an_old_point_without_zones_still_gets_a_tooltip() -> None:
    punkt = XpPoint(at=_NOW, seconds=120, rate=900_000, level=79)
    text = point_tooltip(punkt, [punkt], _NOW, _WALL)
    assert "2:00 in combat" in text
    assert "900 K XP/h" in text
    assert "penalty" not in text and "area level" not in text


def _tod(minuten_her: float, dauer_s: float, rate: float, lost: float = 10e6) -> XpPoint:
    return XpPoint(at=-minuten_her * 60.0, seconds=dauer_s, rate=rate, level=84, deaths=1,
                   lost=lost)


def test_a_death_in_a_map_shows_what_was_earned_and_what_it_cost() -> None:
    """Peters Bild vom 2026-12-20: 10,0 Mio. verdient, 10,1 verloren, zu
    sehen war ein Strich von einem Pixel."""
    punkte = [_point(40, 60, 192e6), _tod(20, 308, -1.588e6, 10_135_211)]
    layout = graph_layout(punkte, 0.0, WIDTH, HEIGHT)

    assert layout.zero_y == pytest.approx(HEIGHT * (1 - LOSS_SHARE))
    _x, y, _w, h, rate = layout.bars[1]
    assert rate == pytest.approx(116.9e6, rel=0.01)
    assert h == pytest.approx(layout.zero_y * rate / 192e6) and y + h == layout.zero_y
    assert layout.losses == [(1, pytest.approx(HEIGHT * LOSS_SHARE), True)]
    assert layout.clipped == []
    assert layout.peak == 192e6


def test_a_death_after_seconds_does_not_flatten_the_other_bars() -> None:
    """Zehn Sekunden: 3,6 Mrd./h Verlust und fast ebenso viel "verdient"."""
    ohne = graph_layout([_point(40, 600, 80e6)], 0.0, WIDTH, HEIGHT)
    mit = graph_layout([_point(40, 600, 80e6), _tod(20, 10, -100e6)], 0.0, WIDTH, HEIGHT)

    assert mit.peak == 80e6
    assert mit.bars[0][3] == pytest.approx(ohne.bars[0][3] * (1 - LOSS_SHARE))
    assert mit.clipped_top == [1] and mit.bars[1][1] == pytest.approx(0.0)
    assert mit.losses[0][1] <= HEIGHT * LOSS_SHARE + 1e-9


def test_a_small_loss_takes_only_the_room_it_needs() -> None:
    layout = graph_layout([_point(40, 600, 100e6), _tod(10, 3600, 40e6, 5e6)],
                          0.0, WIDTH, HEIGHT)
    (_i, tiefe, gekappt), = layout.losses
    assert not gekappt and tiefe == pytest.approx(HEIGHT * 5 / 105)
    assert layout.zero_y + tiefe == pytest.approx(HEIGHT)


def test_a_real_negative_stretch_keeps_its_quarter_next_to_a_death() -> None:
    layout = graph_layout([_point(60, 600, 50e6), _point(40, 600, -500e6), _tod(10, 300, 1e6)],
                          0.0, WIDTH, HEIGHT)
    assert layout.zero_y == pytest.approx(HEIGHT * 0.75)
    assert layout.clipped == [1]


@pytest.mark.parametrize("rate", [-5e6, 5e6, -120e6])
def test_a_death_as_the_only_section_still_fits(rate) -> None:
    """-120e6 bei fuenf Minuten: genau nichts verdient."""
    layout = graph_layout([_tod(10, 300, rate)], 0.0, WIDTH, HEIGHT)
    (_x, y, _w, h, _rate), = layout.bars
    (_i, tiefe, _gekappt), = layout.losses
    assert y >= -_PIXEL and y + h + tiefe <= HEIGHT + _PIXEL
    assert tiefe > 5
    if rate > -100e6:        # etwas verdient: das füllt den Platz darüber, ungekappt
        assert h == pytest.approx(HEIGHT * (1 - LOSS_SHARE)) and layout.clipped_top == []


_PIXEL = 1.0


def test_the_gross_rate_gives_back_what_the_death_took() -> None:
    punkte = [_point(30, 600, 60e6), _tod(5, 600, 0.0, 10e6)]
    layout = graph_layout([p._replace(level=84) for p in punkte], 0.0, WIDTH, HEIGHT)
    assert layout.average == pytest.approx(30e6)
    assert layout.gross == pytest.approx(60e6)


def test_the_tooltip_splits_the_death_from_the_earnings() -> None:
    punkt = XpPoint(at=_NOW, seconds=308, rate=-135_869 * 3600 / 308, level=84, deaths=1,
                    zones=(("Overgrown Shrine", "MapWorldsOvergrownShrine", 72, 308.0),),
                    lost=10_135_211)
    text = point_tooltip(punkt, [punkt], _NOW, _WALL)
    assert "-135 869 XP" in text
    assert "☠ 1 death: ≈ -10 135 211 XP (10% of the level)" in text
    assert "Earned without it: ≈ +9 999 342 XP" in text


def test_the_split_is_painted_green_above_and_red_below(qapp) -> None:
    graph = XpGraph()
    graph.resize(300, 120)
    graph.set_points([_point(170, 60, 100e6), _tod(0, 3600, 50e6, 50e6)], 0.0)
    bild = graph.grab().toImage()
    layout = graph_layout(graph._points, 0.0, 300, graph._plot_height())
    x = round(layout.bars[1][0] + layout.bars[1][2] / 2)
    assert bild.pixelColor(x, round(layout.zero_y) - 20).name() == DASH_OK
    assert bild.pixelColor(x, round(layout.zero_y) + 3).name() == DASH_BAD


def test_the_zone_name_is_escaped() -> None:
    punkt = XpPoint(at=_NOW, seconds=60, rate=1e6,
                    zones=(("<b>Evil</b>", "MapWorldsPort", 70, 60.0),))
    assert "<b>Evil</b>" not in point_tooltip(punkt, [punkt], _NOW, _WALL)


def test_the_bar_under_the_mouse_is_found_also_next_to_a_thin_one() -> None:
    punkte = [XpPoint(at=_NOW - 3000, seconds=600, rate=1e6),
              XpPoint(at=_NOW - 100, seconds=1, rate=1e6)]   # schmal
    layout = graph_layout(punkte, _NOW, 1000, 100)
    (x0, _, w0, _, _), (x1, _, w1, _, _) = layout.bars
    assert bar_at(layout, x0 + w0 / 2) == 0
    assert bar_at(layout, x1 + w1 + 2) == 1                   # knapp daneben
    assert bar_at(layout, (x0 + w0 + x1) / 2) is None          # in der Lücke


def test_the_widget_answers_with_the_tooltip_of_the_hovered_bar(qapp) -> None:
    graph = XpGraph()
    graph.resize(600, 120)
    punkt = XpPoint(at=_NOW - 60, seconds=600, rate=6_000_000, level=79,
                    zones=(("Port", "MapWorldsPort", 70, 600.0),))
    graph.set_points([punkt], _NOW, now_wall=_WALL)
    layout = graph_layout([punkt], _NOW, graph.width(), graph._plot_height())
    x, _, w, _, _ = layout.bars[0]
    assert "Port (tier 3" in graph.tooltip_at(x + w / 2)
    assert graph.tooltip_at(5) is None


# --- Markierung des Balkens unter der Maus (Peter, 2026-10-02: "Können
# wir den Bereich markieren der für den Tooltip verwendet wird?") ------- #

def _graph_mit_flachem_balken(qapp):
    graph = XpGraph()
    graph.resize(600, 120)
    punkte = [XpPoint(at=_NOW - 2400, seconds=561, rate=40_000),     # flach
              XpPoint(at=_NOW - 900, seconds=300, rate=1_200_000)]
    graph.set_points(punkte, _NOW, now_wall=_WALL)
    layout = graph_layout(punkte, _NOW, graph.width(), graph._plot_height())
    return graph, layout


def test_moving_the_mouse_marks_the_bar_of_the_tooltip(qapp) -> None:
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    graph, layout = _graph_mit_flachem_balken(qapp)
    graph.show()
    # Erst bewegen, wenn das Fenster steht: Lief davor ein Test mit
    # Mausklicks (Verlauf, FALLSTRICKE #94), kam die Bewegung sonst nicht an.
    assert QTest.qWaitForWindowExposed(graph)
    x, _y, w, _h, _r = layout.bars[0]
    QTest.mouseMove(graph, QPoint(int(x + w / 2), 10))
    qapp.processEvents()
    assert graph.hovered_bar(layout) == 0
    # Dieselbe Regel wie der Tooltip: Markiert ist, wovon er spricht.
    assert graph.tooltip_at(graph._hover_x) == graph.tooltip_at(x + w / 2)

    from PySide6.QtCore import QEvent
    graph.leaveEvent(QEvent(QEvent.Type.Leave))
    assert graph.hovered_bar(layout) is None


def test_the_marked_span_is_lighter_over_its_full_height(qapp) -> None:
    """Auch über einem Balken, der nur ein paar Pixel hoch ist, ist die
    markierte Spanne zu sehen — der Streifen reicht bis oben."""
    graph, layout = _graph_mit_flachem_balken(qapp)
    x, y, w, _h, _r = layout.bars[0]
    mitte = int(x + w / 2)
    ohne = graph.grab().toImage().pixelColor(mitte, 5)
    graph._hover_x = x + w / 2
    mit = graph.grab().toImage().pixelColor(mitte, 5)
    # Unterschied statt "heller": Die Offscreen-Palette der Tests ist
    # hell, dort wird der Streifen dunkler — genau wie im hellen
    # Windows-Design.
    assert abs(mit.lightness() - ohne.lightness()) > 10
    # Neben der Spanne bleibt alles, wie es war.
    daneben = int(x + w + 20)
    assert graph.grab().toImage().pixelColor(daneben, 5) == ohne


# --- Ende des Schnitt-Zeitraums (Peter, 2026-10-02, 17:17) --------------- #

def test_after_a_long_break_the_average_ends_with_the_last_section() -> None:
    """Sein Bild: ein Balken 14:18–14:21, danach drei Stunden Hideout —
    und "⌀ 5M · 2 h 58 min" mit dicker Linie über die volle Breite."""
    jetzt = 20_000.0
    punkt = XpPoint(at=jetzt - 10_500, seconds=150, rate=4_800_000, estimated=True)
    layout = graph_layout([punkt], jetzt, 520, 100)
    assert layout.average_span_s == pytest.approx(150)
    x, _y, w, _h, _r = layout.bars[0]
    assert layout.average_end_x == pytest.approx(x + w, abs=1)


def test_while_playing_the_average_still_reaches_now() -> None:
    """Weniger als eine halbe Stunde seit dem letzten Abschnitt: Es läuft
    vermutlich gerade die nächste Map — die gehört dazu."""
    jetzt = 20_000.0
    punkt = XpPoint(at=jetzt - 600, seconds=300, rate=1_000_000)
    layout = graph_layout([punkt], jetzt, 520, 100)
    assert layout.average_end_x == pytest.approx(520)
    assert layout.average_span_s == pytest.approx(900)


# --- Welche Rate die Zeit bis zur nächsten Stufe trägt (2026-10-02) ------

from poe_view.ui.xp_graph import pace_for_next_level  # noqa: E402

_AQUEDUCT = ("The Blood Aqueduct", "2_9_1", 61)


def _abschnitt(minuten_her, rate, zone=_AQUEDUCT, sekunden=240):
    name, area_id, level = zone
    return XpPoint(at=_NOW - minuten_her * 60, seconds=sekunden, rate=rate, level=79,
                   zones=((name, area_id, level, float(sekunden)),))


def test_the_pace_comes_from_the_current_zone_at_its_level() -> None:
    """Die Strafe hängt am Gebietslevel — Maps sagen nichts über den
    Aqueduct."""
    punkte = [_abschnitt(50, 1_000_000, ("Port", "MapWorldsPort", 70)),
              _abschnitt(20, 4_000_000), _abschnitt(10, 5_000_000)]
    rate, zone = pace_for_next_level(punkte, _NOW, _AQUEDUCT)
    assert rate == pytest.approx(4_500_000)
    assert zone == "The Blood Aqueduct"


def test_a_different_level_of_the_same_zone_does_not_count() -> None:
    punkte = [_abschnitt(10, 5_000_000, ("The Blood Aqueduct", "2_9_1", 68))]
    rate, zone = pace_for_next_level(punkte, _NOW, _AQUEDUCT)
    assert zone == ""                      # Schnitt statt Zonen-Tempo
    assert rate == pytest.approx(5_000_000)


def test_without_sections_of_this_zone_the_average_is_used() -> None:
    punkte = [_abschnitt(20, 1_000_000, ("Port", "MapWorldsPort", 70)),
              _abschnitt(10, 3_000_000, ("Cage", "MapWorldsCage", 70))]
    rate, zone = pace_for_next_level(punkte, _NOW, None)
    assert zone == ""
    assert rate == pytest.approx(2_000_000)


def test_nothing_to_project_without_a_positive_rate() -> None:
    assert pace_for_next_level([], _NOW, _AQUEDUCT) is None
    assert pace_for_next_level([_abschnitt(10, -2_000_000)], _NOW, _AQUEDUCT) is None


def test_the_tooltip_says_how_much_of_the_level_a_section_was() -> None:
    from poe_view.services.experience import level_span
    punkt = _abschnitt(0, 4_500_000)
    anteil = punkt.gain / level_span(79)
    assert f"({anteil:.1%} of level 79)" in point_tooltip(punkt, [punkt], _NOW, _WALL)
