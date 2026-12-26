"""Tests für ``services/delve_map`` und die Mini-Karte im Delve-Fenster.

Die Karte ist gemalt, mit den an echten Bildern gemessenen Maßen und Farben
(2026-12-20); die Bilder selbst zeigen den Chat und liegen nicht im Repo."""

import json
import math
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from poe_view import config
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


def test_a_chart_pushed_aside_reads_the_same(qapp) -> None:
    """Offenes Inventar (2026-12-26): dieselbe Karte 443 Pixel weiter links.
    Auch Fenster und Verdecktes müssen mitwandern, sonst löscht ein solches
    Bild Wege, die nur unter der Bedienung liegen."""
    seitlich = male(SCHACHT | SEITE, WEGE, mitte=(1100 - 443, 500))
    assert dm.read_chart(seitlich, middle=837) == lies()
    assert dm.read_chart(seitlich) != lies()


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
    # Und ein Seitenweg allein ist ohne bekannte Karte nutzlos.
    for knoten, weg in ((zwei, [(0, -0.8), (0, 1)]),
                        ({(0, 0): True, (1, 0): True}, [(0, 0), (1, 0)])):
        teil = dm.read_chart(male(knoten, [weg]))
        assert isinstance(teil, dm.Fragment)
        mine = dm.MineMap()
        assert not dm.merge(mine, teil) and mine.empty


# --- Bilder ohne Schacht -------------------------------------------------- #

# Ein Ast links vom Schacht, in Tiefen ab Knoten (0, 0).
AST = {(-2, 0): True, (-3, 1): True, (-5, 1): True}
AST_WEG = [[(0, 0), (-3, 0), (-3, 1), (-5, 1)], [(-2, 0), (-2, -1.5)]]
NEU = {(-5, 1): True, (-6, 2): True}
NEU_WEG = [[(-5, 1), (-5, 2), (-6, 2)]]


def _mine(*anfaenge: int) -> dm.MineMap:
    """Schacht und in jeder dieser Tiefen derselbe Ast, gelesen wie im Spiel."""
    mine = dm.MineMap()
    for tiefe in anfaenge:
        s = dm.read_chart(male(SCHACHT | AST, [WEGE[0], *AST_WEG], mitte=(1500, 600)))
        k = tiefe * 10 - min(y for x, y in s.nodes if x == -20)
        mine.cells |= {(x, y + k) for x, y in s.cells}
        mine.nodes |= {(x, y + k) for x, y in s.nodes}
    return mine


def _ohne_schacht(**mehr) -> dm.Fragment:
    """Derselbe Ast, der Schacht rechts außerhalb, dazu ein neuer Weg."""
    teil = dm.read_chart(male(AST | NEU, [*AST_WEG, *NEU_WEG],
                              **{"mitte": (2030, 700), **mehr}))
    assert isinstance(teil, dm.Fragment)
    return teil


@pytest.mark.parametrize("mehr", [{}, {"mitte": (2037, 655)},
                                  {"z": 0.5, "mitte": (2000, 800)},
                                  {"hoehe": 1080}])
def test_a_picture_without_the_shaft_finds_its_place(qapp, mehr) -> None:
    """Peters letzter Klick am 2026-12-20: Der Schacht lag rechts außerhalb,
    und der eben gegangene Weg fehlte auf der Karte."""
    mine = _mine(40)
    assert not any(x < -52 for x, _y in mine.cells)
    assert dm.merge(mine, _ohne_schacht(**mehr))
    assert any(abs(x + 60) <= 1 and abs(y - 420) <= 1 for x, y in mine.nodes)
    for x, y in ((-50, 415), (-55, 420)):
        assert {(x, y)} & dm._nah(mine.cells)
    # Nichts ist doppelt: Das Bekannte liegt genau auf dem Bekannten.
    assert mine.cells <= dm._nah(_mine(40).cells) | {(x, y) for x, y in mine.cells
                                                    if x <= -47 and 409 <= y <= 421}


@pytest.mark.parametrize("mitte", [(2030, 700), (2031, 697), (2025, 697)])
def test_known_paths_do_not_grow_thicker(qapp, mitte) -> None:
    """Ein Rasterpunkt daneben, und jeder bekannte Weg wäre doppelt so breit."""
    mine = _mine(40)
    vorher = set(mine.cells)
    assert dm.merge(mine, _ohne_schacht(mitte=mitte))
    assert len({c for c in mine.cells - vorher if c[0] > -47}) <= 6


def test_without_the_shaft_it_must_be_the_only_place(qapp) -> None:
    mine = _mine(40, 60)
    vorher = set(mine.cells)
    assert not dm.merge(mine, _ohne_schacht()) and mine.cells == vorher


def test_a_tooltip_decides_between_two_places(qapp) -> None:
    mine, teil = _mine(40, 60), _ohne_schacht()
    ziel = min(teil.views[0].nodes)                 # (-6, 2), also Tiefe 62
    teil = teil._replace(depth=62, views=[v._replace(target=ziel) for v in teil.views[:1]])
    assert dm.merge(mine, teil)
    assert abs(mine.here[0] + 60) <= 1 and abs(mine.here[1] - 620) <= 1


def test_a_known_path_that_should_be_visible_speaks_against_the_place(qapp) -> None:
    mine = _mine(40)
    mine.cells |= {(x, y) for x in range(-45, -25) for y in (425, 430, 435)}
    assert not dm.merge(mine, _ohne_schacht())


def test_nothing_is_placed_above_the_mine(qapp) -> None:
    mine = _mine(0)                                 # der Ast nach oben läge über Tiefe 0
    mine.cells = {c for c in mine.cells if c[1] >= 0}
    assert not dm.merge(mine, _ohne_schacht())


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


# --- Besucht oder nicht zu erreichen --------------------------------------- #

def _zeigen(knoten, wege, ziel, z: float = 1.0, hoehe: int = 1440, abdecken: bool = True,
            hoeher: int = 0):
    """Die Karte mit der Maus auf ``ziel`` und dem Tooltip darüber, um
    ``hoeher`` Pixel nach oben verschoben."""
    bild = male(knoten, wege, z=z, hoehe=hoehe)
    x, y, f = 1100 + ziel[0] * 130 * z, 500 + ziel[1] * 130 * z, hoehe / 1440
    letzte = y - 38 - 51 * z - hoeher
    if abdecken:
        maler = QPainter(bild)
        maler.fillRect(QRectF((x - 213) * f, (letzte - 250) * f, 426 * f, 285 * f), QColor("#0a0a0a"))
        maler.end()
    return dm.read_chart(bild, ((x - 199) * f, (letzte - 128) * f), letzte * f, 62)


@pytest.mark.parametrize("mehr", [{}, {"z": 0.5}, {"hoehe": 1080}])
def test_a_yellow_path_tells_visited_from_out_of_reach(qapp, mehr) -> None:
    """Beide Tooltips nennen keine Kosten (Peter, 2026-12-26). Einen Ring
    bekommt beim Zeigen auch ein unbesuchter Knoten."""
    for ziel in ((-1, 1), (1, 0), (0, 2)):              # Seitenast rechts, links, Schacht
        assert _zeigen(SCHACHT | SEITE, WEGE, ziel, **mehr).linked is True, ziel
    fern = SCHACHT | SEITE | {(3, 1): False}
    s = _zeigen(fern, WEGE, (3, 1), **mehr)
    assert s.target is not None and s.linked is False


@pytest.mark.parametrize("z", [1.0, 0.5])
def test_the_path_alone_is_enough(qapp, z) -> None:
    """Auf der kleinen Karte ist von der Spirale zu wenig zu sehen."""
    for ziel, weg in (((2, 1), [(0, 1), (2, 1)]), ((-2, 1), [(0, 1), (-2, 1)]),
                      ((2, 1), [(0, 2), (2, 2), (2, 1)])):      # von links, rechts, unten
        knoten = SCHACHT | {ziel: False}                # nur der Ring
        assert _zeigen(knoten, [WEGE[0], weg], ziel, z=z).linked is True, weg


def test_a_dead_end_from_above_is_known_by_its_spiral(qapp) -> None:
    """Der einzige Weg liegt unter dem Tooltip."""
    knoten, wege = SCHACHT | {(2, 1): True}, [WEGE[0], [(0, 0), (2, 0), (2, 1)]]
    assert _zeigen(knoten, wege, (2, 1)).linked is True


@pytest.mark.parametrize("mehr", [{}, {"z": 0.5}, {"hoehe": 1080}])
def test_a_node_without_a_ring_is_out_of_reach(qapp, mehr) -> None:
    """Um einen Knoten, zu dem kein Weg führt, legt das Spiel beim Zeigen
    keinen Ring (fünf Bilder von Peter, 2026-12-26, 17:42)."""
    s = _zeigen(SCHACHT | SEITE, WEGE, (3, 1), **mehr)
    assert s.target is None and s.linked is False


def test_a_tooltip_out_of_its_place_claims_nothing(qapp) -> None:
    """Am Rand des Fensters schiebt das Spiel den Tooltip woandershin, der
    Knoten kann dann auch besucht sein."""
    assert _zeigen(SCHACHT | SEITE, WEGE, (3, 0)).linked is False
    # Dieselbe Stelle, nur stößt der Tooltip oben, links oder rechts an.
    assert _zeigen(SCHACHT | SEITE, WEGE, (3, 0), hoeher=155).linked is None
    bild = male(SCHACHT | SEITE, WEGE)
    for x in (10, 2560 - 420):
        assert dm.read_chart(bild, (x, 700), 830, 62).linked is None, x
    assert lies().linked is None


def test_a_tooltip_below_a_visited_node_claims_nothing(qapp) -> None:
    """Oben ist kein Platz, also könnte er zu dem Knoten darüber gehören."""
    knoten = SCHACHT | {(3, 0): True}
    x, y = 1100 + 3 * 130, 500
    bild = male(knoten, WEGE)
    assert dm.read_chart(bild, (x - 199, y + 45 + 125), y + 300, 62).linked is None
    assert dm.read_chart(bild, (x - 199, y + 145 + 125), y + 400, 62).linked is False


def test_a_chart_without_shaft_knows_it_too(qapp) -> None:
    teil = _ohne_schacht()._replace(views=[])
    assert teil.linked is None
    sicht = dm._Ansicht(130, [], None, False)
    assert teil._replace(views=[sicht, sicht._replace(linked=None)]).linked is False
    assert teil._replace(views=[sicht, sicht._replace(linked=True)]).linked is None


def test_a_node_out_of_reach_does_not_move_the_position(qapp) -> None:
    mine = dm.MineMap(here=(3, 600))
    s = _mit_tooltip()
    assert dm.merge(mine, s._replace(stays=True)) and mine.here == (3, 600)
    assert dm.merge(mine, s) and mine.here != (3, 600)
    mine, teil = _mine(40, 60), _ohne_schacht()
    ziel, vorher = min(teil.views[0].nodes), mine.here
    teil = teil._replace(depth=62, stays=True,
                         views=[v._replace(target=ziel) for v in teil.views[:1]])
    assert dm.merge(mine, teil) and mine.here == vorher


def test_a_fragment_without_a_place_says_so(caplog) -> None:
    with caplog.at_level("INFO", logger=dm.log.name):
        assert dm.merge(dm.MineMap(), dm.Fragment([(1, 2)], [], (10, 10), [], 2)) is False
    assert "Bild ohne Schacht, keine eindeutige Stelle (1 gelbe Punkte, Tiefe laut " \
        "Tooltip 2)" in caplog.text


def test_without_a_tooltip_the_side_paths_are_recognised(qapp, caplog) -> None:
    mine = dm.MineMap()
    with caplog.at_level("INFO", logger=dm.log.name):
        assert dm.merge(mine, lies()) is False and mine.empty      # nichts bekannt
    # Seit 2026-12-21 sagt das Log, warum: Ein Klick auf Tiefe 2 fehlte spurlos.
    assert "Delve-Karte: Tiefe unbekannt" in caplog.text and "Ziel None" in caplog.text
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

def test_every_league_has_its_own_mine_in_its_own_file(qapp) -> None:
    liga = ["Covens"]
    karten = dm.MapStore(lambda: "TestAccount#1234", lambda: liga[0])
    assert karten.load().empty
    assert karten.add(lies()) is False
    assert not dm.map_path("TestAccount#1234", "Covens").exists()
    assert karten.add(_mit_tooltip())
    voll = karten.load()
    assert voll.cells and voll.nodes and round(voll.here[1] / 10) == 62
    liga[0] = "SSF Covens HC"
    assert karten.load().empty
    karten.add(_mit_tooltip())
    # Je Liga eine Datei, der Name liest sich (Peter, 2026-12-25: "eine
    # Datei je Liga").
    namen = sorted(p.name for p in config.APP_DATA_DIR.glob("delve-map-*.json"))
    assert namen == ["delve-map-TestAccount#1234-Covens.json",
                     "delve-map-TestAccount#1234-SSF_Covens_HC.json"]
    # Eine frühere Liga ansehen, ohne in sie zu wechseln (Peter, 2026-12-25:
    # "Bitte auch die Delve-Daten aufheben").
    liga[0] = "Keepers"
    assert karten.load("Covens") == voll and karten.load().empty


def test_deleting_a_leagues_file_starts_only_that_mine_over(qapp) -> None:
    """Der einzige Weg, eine Mine zu verwerfen (Peter, 2026-12-25: "Ich bin
    kein Fan davon sowas direkt per Klick löschen zu können")."""
    liga = ["Covens"]
    karten = dm.MapStore(lambda: "TestAccount#1234", lambda: liga[0])
    karten.add(_mit_tooltip())
    liga[0] = "Standard"
    karten.add(_mit_tooltip())
    dm.map_path("TestAccount#1234", "Covens").unlink()
    assert karten.load("Covens").empty and not karten.load("Standard").empty
    assert not hasattr(karten, "clear")


@pytest.mark.parametrize("inhalt", ["kaputt", "[]", '{"rows": 3}', '{"rows": [["x", 1]]}',
                                    '{"nodes": [[1]]}', '{"here": 5}'])
def test_a_broken_file_starts_over(inhalt) -> None:
    pfad = dm.map_path("TestAccount#1234", "A")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt, encoding="utf-8")
    assert dm.MapStore(lambda: "TestAccount#1234", lambda: "A").load().empty


def _alte_datei(inhalt) -> Path:
    alt = config.APP_DATA_DIR / "delve-map-TestAccount#1234.json"
    alt.parent.mkdir(parents=True, exist_ok=True)
    alt.write_text(inhalt if isinstance(inhalt, str) else json.dumps(inhalt), encoding="utf-8")
    return alt


def test_the_old_shared_file_is_split_once_per_league(qapp) -> None:
    covens = {"rows": [[5, 0, 1], [6, 0]], "nodes": [[0, 6]], "here": [1, 5]}
    standard = {"rows": [[9, 3]], "nodes": [], "here": None}
    alt = _alte_datei({"version": 1, "leagues": {"Covens": covens, "Standard": standard}})
    karten = dm.MapStore(lambda: "TestAccount#1234", lambda: "Covens")
    mine = karten.load()
    assert mine.cells == {(0, 5), (1, 5), (0, 6)} and mine.nodes == {(0, 6)}
    assert mine.here == (1, 5)
    assert karten.load("Standard").cells == {(3, 9)}
    # Die alte Datei liegt danach in backups, nicht mehr daneben.
    assert not alt.exists()
    beiseite = list((config.APP_DATA_DIR / "backups").glob("delve-map-TestAccount#1234.vor-aufteilung-*.json"))
    assert len(beiseite) == 1
    assert json.loads(beiseite[0].read_text(encoding="utf-8"))["leagues"]["Covens"] == covens
    gespeichert = json.loads(dm.map_path("TestAccount#1234", "Covens").read_text(encoding="utf-8"))
    assert gespeichert["league"] == "Covens"


def test_splitting_keeps_an_existing_league_file(qapp) -> None:
    karten = dm.MapStore(lambda: "TestAccount#1234", lambda: "Covens")
    karten.add(_mit_tooltip())
    jetzt = karten.load()
    _alte_datei({"version": 1, "leagues": {"Covens": {"rows": [[9, 3]]}}})
    assert karten.load() == jetzt


def test_a_broken_old_file_is_put_aside_without_a_crash() -> None:
    alt = _alte_datei("kaputt")
    assert dm.MapStore(lambda: "TestAccount#1234", lambda: "Covens").load().empty
    assert not alt.exists()
    assert list((config.APP_DATA_DIR / "backups").glob("delve-map-*.vor-aufteilung-*.json"))


# --- Die Leiste ----------------------------------------------------------- #

def _leiste(mine: dm.MineMap, level=86, hoehe=500) -> mm.MineMapView:
    leiste = mm.MineMapView()
    leiste.resize(mm.WIDTH, hoehe)
    leiste.set_map(mine, level)
    return leiste


def test_the_right_click_menu_only_saves_a_picture(qapp) -> None:
    """Kein "Clear this map" mehr (Peter, 2026-12-25: "Ich bin kein Fan
    davon sowas direkt per Klick löschen zu können")."""
    leiste = _leiste(dm.MineMap({(0, y) for y in range(600, 750)}))
    texte = [a.text() for a in leiste.context_menu().actions() if not a.isSeparator()]
    assert texte == ["🖼 Save as image…"]
    assert _leiste(dm.MineMap()).context_menu() is None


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
