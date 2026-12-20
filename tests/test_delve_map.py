"""Tests für ``services/delve_map`` und die Mini-Karte im Delve-Fenster.

Die Karte ist gemalt, mit den an echten Bildern gemessenen Maßen und Farben
(2026-12-20); die Bilder selbst zeigen den Chat und liegen nicht im Repo."""

import math

import pytest
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from poe_view.services import delve_map as dm
from poe_view.ui import delve_minimap as mm

GELB, RING = QColor(255, 226, 40), QColor(250, 185, 72)


def male(knoten: dict[tuple[float, float], bool], wege=(), z: float = 1.0, hoehe: int = 1440,
         mitte: tuple[float, float] = (1100, 500), stoerung=()) -> QImage:
    """``knoten``: (quer, abwärts) in Tiefen ab dem Knoten in ``mitte``,
    besucht oder nicht. Wege sind Linienzüge in denselben Maßen."""
    f = hoehe / 1440
    bild = QImage(round(2560 * f), hoehe, QImage.Format.Format_RGB32)
    bild.fill(QColor("#201c18"))
    maler = QPainter(bild)
    maler.scale(f, f)

    def ort(x, y):
        return QPointF(mitte[0] + x * 130 * z, mitte[1] + y * 130 * z)
    maler.setPen(QPen(GELB, 4 * z))
    for weg in wege:
        for a, b in zip(weg, weg[1:]):
            maler.drawLine(ort(*a), ort(*b))
    for (x, y), besucht in knoten.items():
        m = ort(x, y)
        # Der dunkle Sockel unterbricht die Linie, 33 darüber bis 19 darunter.
        maler.fillRect(QRectF(m.x() - 18 * z, m.y() - 33 * z, 36 * z, 52 * z), QColor("#201c18"))
        maler.setPen(QPen(RING, 5 * z))
        maler.drawArc(QRectF(m.x() - 21 * z, m.y() - 10.5 * z, 42 * z, 21 * z), 180 * 16, 180 * 16)
        if besucht:
            for r in (4, 9):
                maler.setPen(QPen(RING, 2.5 * z))
                maler.drawEllipse(m - QPointF(0, 20 * z), r * z, r * z)
    for x, y in stoerung:
        maler.fillRect(QRectF(x, y, 6, 4), GELB)
    maler.end()
    return bild


SCHACHT = {(0, y): True for y in range(-2, 5)}
SEITE = {(-1, 1): True, (-1.3, 2): True, (1, 0): True}
WEGE = [[(0, -3), (0, 5)], [(0, 1), (-1, 1)], [(-1.3, 1), (-1.3, 2), (0, 2)], [(0, 0), (1, 0)]]


def lies(**mehr) -> dm.Section:
    return dm.read_chart(male(SCHACHT | SEITE, WEGE, **mehr))


def test_nodes_and_paths_land_on_the_grid(qapp) -> None:
    s = lies()                      # Zeile 0 ist der oberste Knoten
    assert {(0, y * 10) for y in range(7)} <= s.nodes
    for x, y in ((-10, 30), (-13, 40), (10, 20)):
        assert any(abs(x - a) <= 1 and abs(y - b) <= 1 for a, b in s.nodes)
    assert len(s.nodes) == len(SCHACHT) + len(SEITE)
    assert any(abs(x + 13) <= 1 and y == 35 for x, y in s.cells)
    assert not any(x > 12 or x < -15 for x, _y in s.cells)


@pytest.mark.parametrize("mehr", [{"z": 0.5}, {"hoehe": 1080}, {"mitte": (1300, 560)},
                                  {"z": 0.75, "hoehe": 1080}])
def test_zoom_window_size_and_position_do_not_matter(qapp, mehr) -> None:
    """Sonst passten zwei Bilder nicht übereinander."""
    eins, zwei = lies(), lies(**mehr)
    # Die Zeile 0 kann bei einem anderen Knoten liegen, um ganze Tiefen.
    versatz = min(y for x, y in zwei.nodes) - min(y for x, y in eins.nodes)
    assert round(versatz / 10) * 10 - versatz in (-1, 0, 1)
    k = round(versatz / 10) * 10
    nah = dm._nah({(x, y + k) for x, y in eins.cells})
    assert zwei.cells and len(zwei.cells - nah) <= 1
    assert len(eins.nodes) == len(zwei.nodes)


def test_gold_icons_of_the_interface_leave_no_crumbs(qapp) -> None:
    sauber = lies()
    kerze = [(700 + 12 * i, 180) for i in range(6)]
    assert lies(stoerung=[(1250, 900), *kerze]).cells == sauber.cells


def test_a_shifted_tooltip_names_no_node(qapp) -> None:
    """Am Rand der Karte verschiebt das Spiel den Tooltip. Der nächstbeste
    Knoten darunter bekäme dann eine fremde Tiefe."""
    bild = male(SCHACHT | SEITE | {(1, 0): False}, WEGE)
    s = dm.read_chart(bild, (1230 - 199 + 15, 291), 419, 62)
    assert s.target is None and s.depth is None


def test_no_chart_no_section(qapp) -> None:
    leer = QImage(2560, 1440, QImage.Format.Format_RGB32)
    leer.fill(0)
    assert dm.read_chart(leer) is None and dm.read_chart(QImage()) is None
    # Zwei Knoten untereinander können auch ein Seitenweg sein.
    zwei = {(0, 0): True, (0, 1): True}
    assert dm.read_chart(male(zwei, [[(0, -0.8), (0, 1)]])) is None
    # Nur ein Seitenweg, der Schacht ist nicht im Bild.
    assert dm.read_chart(male({(0, 0): True, (1, 0): True}, [[(0, 0), (1, 0)]])) is None


def _mit_tooltip(mitte=(1100, 500), hoehe=1440) -> dm.Section:
    """Der unbesuchte Knoten (1, 0) unter der Maus, sein Tooltip darüber."""
    bild = male(SCHACHT | SEITE | {(1, 0): False}, WEGE, mitte=mitte, hoehe=hoehe)
    x, y, f = mitte[0] + 130, mitte[1], hoehe / 1440
    return dm.read_chart(bild, ((x - 199) * f, (y - 209) * f), (y - 81) * f, 62)


@pytest.mark.parametrize("hoehe", [1440, 1080, 2160])
def test_the_tooltip_says_how_deep_the_picture_is(qapp, hoehe) -> None:
    s = _mit_tooltip(hoehe=hoehe)
    assert s.target is not None and abs(s.target[0] - 10) <= 1
    mine = dm.MineMap()
    assert dm.merge(mine, s)
    assert mine.here is not None and round(mine.here[1] / 10) == 62
    ganz_links = min(mine.nodes)
    assert round(ganz_links[1] / 10) == 64          # zwei Reihen unter ihm gemalt


def test_without_a_tooltip_the_side_paths_are_recognised(qapp) -> None:
    mine = dm.MineMap()
    assert dm.merge(mine, lies()) is False and mine.empty      # nichts bekannt
    assert dm.merge(mine, _mit_tooltip())
    vorher = set(mine.nodes)
    weiter = lies(mitte=(1300, 640))
    assert dm.known_depth(weiter, mine) == 60       # oberster Knoten, zwei über 62
    assert dm.merge(mine, weiter)
    # Neu ist nur der Knoten, der vorhin noch nicht besucht war.
    neu = mine.nodes - dm._nah(vorher)
    assert len(neu) == 1 and round(neu.pop()[1] / 10) == 62


def test_old_crumbs_vanish_with_the_next_picture(qapp) -> None:
    mine = dm.MineMap()
    assert dm.merge(mine, _mit_tooltip())
    sauber = set(mine.cells)
    mine.cells |= {(-85, 480), (-84, 480), (-86, 483), (-85, 483)}
    assert dm.merge(mine, _mit_tooltip()) and mine.cells == sauber


def test_a_picture_that_contradicts_the_map_is_dropped(qapp) -> None:
    """Eine falsch gelesene Tiefe setzte sonst alles doppelt an."""
    mine = dm.MineMap()
    assert dm.merge(mine, _mit_tooltip())
    vorher = set(mine.cells), set(mine.nodes), mine.here
    assert dm.merge(mine, _mit_tooltip()._replace(depth=82)) is False
    assert (mine.cells, mine.nodes, mine.here) == vorher


def test_two_equal_places_are_no_answer() -> None:
    def ast(tiefe):
        return {(x, tiefe * 10) for x in range(0, 25)}
    s = dm.Section(frozenset(ast(0)), frozenset(), (-40, -5, 40, 5))
    assert dm.known_depth(s, dm.MineMap(ast(60))) == 60
    assert dm.known_depth(s, dm.MineMap(ast(60) | ast(70))) is None


def test_a_short_match_is_no_match() -> None:
    """Auf einer fast leeren Karte passte ein kurzer Ast irgendwohin."""
    kurz = {(x, 240) for x in range(0, 25)}
    viel = frozenset({(x, 0) for x in range(0, 25)} | {(-x, 13) for x in range(4, 60)})
    s = dm.Section(viel, frozenset(), (-70, -5, 40, 20))
    assert dm.known_depth(s, dm.MineMap(kurz)) is None


def test_a_known_path_missing_in_the_picture_speaks_against_it() -> None:
    def ast(tiefe, richtung=1):
        return {(x * richtung, tiefe * 10) for x in range(0, 25)}
    mine = dm.MineMap(ast(60) | ast(60, -1))
    s = dm.Section(frozenset(ast(0)), frozenset(), (-40, -5, 40, 5))
    assert dm.known_depth(s, mine) is None
    # Verdeckt ihn der Tooltip, spricht er nicht dagegen.
    assert dm.known_depth(s._replace(hidden=((-40, -5, -2, 5),)), mine) == 60


# --- Ablage --------------------------------------------------------------- #

def test_every_league_has_its_own_mine(qapp) -> None:
    liga = ["Covens"]
    karten = dm.MapStore(lambda: "TestAccount#1234", lambda: liga[0])
    assert karten.load().empty
    assert karten.add(lies()) is False and not dm.map_path("TestAccount#1234").exists()
    assert karten.add(_mit_tooltip())
    voll = karten.load()
    assert voll.cells and voll.nodes and round(voll.here[1] / 10) == 62
    liga[0] = "Standard"
    assert karten.load().empty
    karten.add(_mit_tooltip())
    karten.clear()
    assert karten.load().empty
    liga[0] = "Covens"
    assert karten.load() == voll


@pytest.mark.parametrize("inhalt", ["kaputt", "[]", '{"leagues": 3}', '{"leagues": {"A": 5}}',
                                    '{"leagues": {"A": {"rows": [["x", 1]]}}}'])
def test_a_broken_file_starts_over(inhalt) -> None:
    pfad = dm.map_path("TestAccount#1234")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt, encoding="utf-8")
    assert dm.MapStore(lambda: "TestAccount#1234", lambda: "A").load().empty


# --- Die Leiste ----------------------------------------------------------- #

def _leiste(mine: dm.MineMap, level=86, hoehe=500) -> mm.MineMapView:
    leiste = mm.MineMapView(lambda: None)
    leiste.resize(mm.WIDTH, hoehe)
    leiste.set_map(mine, level)
    return leiste


def test_the_strip_is_to_scale_and_shows_the_best_range(qapp) -> None:
    leiste = _leiste(dm.MineMap({(0, y) for y in range(600, 750)} | {(20, 700)}))
    a, b, c = leiste.point(0, 700), leiste.point(20, 700), leiste.point(0, 720)
    assert math.isclose(b.x() - a.x(), c.y() - a.y())
    assert leiste.depth_at(a.y()) == 70
    assert leiste.point(0, 1130).y() < leiste.height()
    assert leiste.tooltip_at(a.y()).startswith("Depth 70 · monster level 76\n")


def test_a_long_side_path_stays_inside_the_strip(qapp) -> None:
    for richtung in (-1, 1):
        leiste = _leiste(dm.MineMap({(x * richtung, 600) for x in range(0, 400)}))
        x = leiste.point(399 * richtung, 600).x()
        assert 0 <= x <= leiste.width() and 0 <= leiste.point(0, 0).x() <= leiste.width()


def test_paths_and_the_last_node_are_painted(qapp) -> None:
    leiste = _leiste(dm.MineMap({(x, 700) for x in range(-60, 61)}, set(), (30, 800)), 0)
    bild = leiste.grab().toImage()

    def farbe(x, y):
        p = leiste.point(x, y)
        return bild.pixelColor(round(p.x()), round(p.y()))
    assert farbe(30, 800).name() == mm.HERE
    nah = [bild.pixelColor(round(leiste.point(-40, 700).x()), round(leiste.point(0, 700).y()) + d)
           for d in (-1, 0, 1)]
    assert max(c.red() for c in nah) > 120


def test_the_ground_turns_from_black_to_green_with_the_xp(qapp) -> None:
    """Peter, 2026-12-20: "nicht so hart markieren sondern einen Farbverlauf
    von Schwarz nach grün"."""
    def gruen(level, *tiefen):
        leiste = _leiste(dm.MineMap(), level)
        bild = leiste.grab().toImage()
        return [bild.pixelColor(50, round(leiste.point(0, t * 10).y())).green() for t in tiefen]
    flach, mittel, knapp, beste = gruen(87, 20, 60, 77, 107)
    assert abs(flach - QColor(mm.GROUND).green()) <= 1
    assert flach + 5 < mittel < knapp - 5 < beste - 10
    assert abs(beste - QColor(mm.GREEN).green()) <= 1
    # Kein Sprung von einer Tiefe zur nächsten.
    reihe = gruen(87, *range(0, 120))
    assert max(abs(a - b) for a, b in zip(reihe, reihe[1:])) <= 3
    # Ein Level höher wird dieselbe Tiefe dunkler, ohne Level bleibt es schwarz.
    assert gruen(86, 77) > gruen(87, 77)
    assert set(gruen(0, 0, 10, 24)) == {QColor(mm.GROUND).green()}


def test_the_tooltip_names_the_share_of_the_best_xp(qapp) -> None:
    leiste = _leiste(dm.MineMap(), 87)
    assert "\nAbout 90% of the best XP for level 87\n" in leiste.tooltip_at(leiste.point(0, 770).y())
    leiste = _leiste(dm.MineMap(), 0)
    assert "best XP" not in leiste.tooltip_at(leiste.point(0, 10).y())


def test_level_and_depth_have_their_own_colour(qapp) -> None:
    bild = _leiste(dm.MineMap()).grab().toImage()

    def farben(von, bis):
        return {bild.pixelColor(x, y).name() for x in range(von, bis) for y in range(bild.height())}
    links, rechts = farben(0, 40), farben(mm.WIDTH - 40, mm.WIDTH)
    assert mm.LEVEL_TEXT in links and mm.DEPTH_TEXT not in links
    assert mm.DEPTH_TEXT in rechts and mm.LEVEL_TEXT not in rechts
