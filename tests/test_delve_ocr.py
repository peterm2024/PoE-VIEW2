"""Tests für ``services/delve_ocr`` — ohne Windows-Erkennung: Geprüft wird,
was aus den Wörtern wird. Die Wortlagen stammen aus echten Lesungen von
Peters Screenshots (2026-12-20), die Bilder selbst liegen nicht im Repo."""

import sys
from collections import Counter

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage, QPainter, qGray

from poe_view import config
from poe_view.services import delve_ocr as o
from poe_view.services.delve_map import Section
from poe_view.services.delve_ocr import Word


def w(text: str, x: float, y: float, b: float = 60, h: float = 20) -> Word:
    return Word(text, x, y, b, h)


@pytest.mark.parametrize(("text", "zahl"), [
    ("118", 118), ("118,", 118), ("12.345", 12345), ("12,345", 12345), ("o", 0), ("O", 0),
    ("I0", 10), ("3/3", None), ("2:17", None), ("Niko", None), ("", None), ("—", None)])
def test_number_accepts_only_plain_numbers(text, zahl) -> None:
    assert o.number(text) == zahl


# So kam der Tooltip an: "Depth:" und "62" als getrennte Zeilen.
TOOLTIP = [w("AZURITE", 12, 12), w("CAVITY", 110, 13), w("FUNGAL", 12, 50), w("CAVERNS", 105, 50),
           w("DEPTH:", 12, 101), w("62", 94, 101, 24), w("74", 193, 141, 24),
           w("MONSTER", 12, 141, 100), w("LEV", 118, 141, 40), w("CONTAINS", 12, 178, 100),
           w("COST:", 12, 229), w("217", 78, 229, 36), w("SYLPHITE", 150, 229, 98)]


def test_the_tooltip_is_read_by_position() -> None:
    assert o.parse_tooltip(TOOLTIP) == {"node_depth": 62, "node_level": 74, "node_cost": 217}
    assert o._name_im_tooltip(TOOLTIP) == "Azurite Cavity, Fungal Caverns"


# So kam am 2026-12-20 um 12:12:51 ein Knoten an, der dann verloren war.
VERSCHLUCKT = [w("AZURITE", 1382, 211, 90), w("CAVITY", 1479, 211, 70),
               w("SULPHUR", 1383, 250, 95), w("VENTS", 1487, 250), w("D", 1383, 299, 14),
               w("TH:", 1421, 302, 34), w("74", 1465, 301, 24), w("M", 1383, 338, 18),
               w("NSTER", 1421, 341), w("LEVEL:", 1492, 338, 62), w("77", 1564, 340, 24),
               w("C", 1382, 377, 14), w("NTAINS", 1413, 380, 74), w("AZURITE", 1495, 377, 90),
               w("C", 1382, 427, 14), w("T:", 1421, 430, 18), w("288", 1448, 427, 36),
               w("SULPHITE", 1520, 427, 98)]


def test_a_tooltip_with_swallowed_letters_is_still_read() -> None:
    assert o.parse_tooltip(VERSCHLUCKT) == {"node_depth": 74, "node_level": 77, "node_cost": 288}
    assert o._name_im_tooltip(VERSCHLUCKT) == "Azurite Cavity, Sulphur Vents"
    tooltip = o.find_tooltip(VERSCHLUCKT)
    assert (tooltip.depth.y, tooltip.last.y, tooltip.no_cost) == (299, 427, False)


# Ein besuchter Knoten, so angekommen am 2026-12-20 um 17:58:37.
BESUCHT = [w("AZURITE", 945, 591), w("VAULT", 1041, 591), w("ABYSSAL", 945, 630),
           w("DEPTHS", 1037, 630), w("DEPTH:", 945, 679), w("39", 1028, 682, 24),
           w("MONSTER", 946, 718, 100), w("LEVEL:", 1055, 718), w("69", 1127, 718, 24),
           w("CONTAINS", 945, 757, 100), w("AZURITE", 1058, 757)]


def _tooltip(*zeilen: str) -> list[o.Word]:
    """Zeilen untereinander, jedes Wort einzeln, wie die Erkennung sie liefert."""
    worte = []
    for i, zeile in enumerate(zeilen):
        x = 18
        for wort in zeile.split():
            worte.append(o.Word(wort, x, 30 + 38 * i, 12 * len(wort), 18))
            x += 12 * len(wort) + 8
    return worte


UNTEN = ("Depth: 92", "Monster Level: 79", "Cost: 358 Sulphite")


def test_the_biome_abyssal_depths_is_not_the_depth_line() -> None:
    """Aus "Haunted Remains, Abyssal Depths" wurde "Remains"."""
    woerter = _tooltip("HAUNTED REMAINS", "ABYSSAL DEPTHS", *UNTEN)
    for reihe in (woerter, woerter[::-1]):
        assert o._name_im_tooltip(reihe) == "Haunted Remains, Abyssal Depths"
    # Auch wenn "Depth:" selbst nicht ankam: kein halber Name.
    assert o._name_im_tooltip([w for w in woerter if w.text != "Depth:"]) == ""


def test_a_stray_mark_is_not_a_name() -> None:
    """Zwischen Biom und "Depth:" kam eine "1" an, der Knoten fiel weg."""
    woerter = _tooltip("AZURITE CAVITY", "FUNGAL CAVERNS", "1", *UNTEN)
    assert o._name_im_tooltip(woerter) == "Azurite Cavity, Fungal Caverns"


def test_a_complete_name_beats_a_partial_one(qapp) -> None:
    """Real las eine von vier Größen "REN/IAINS" statt "REMAINS". Auch wenn
    es die Mehrheit ist: Der ganze Name gilt."""
    ganz = _tooltip("HAUNTED REMAINS", "ABYSSAL DEPTHS", *UNTEN)
    halb = _tooltip("HAUNTED REN/IAINS", "ABYSSAL DEPTHS", *UNTEN)
    lesungen = iter([halb, ganz, halb, halb])
    bild = QImage(600, 400, QImage.Format.Format_RGB32)
    bild.fill(0)
    tooltip = o.find_tooltip(ganz)
    assert o.read_node(bild, tooltip, lambda _b: next(lesungen))["node_name"] == \
        "Haunted Remains, Abyssal Depths"


def test_a_visited_node_names_no_cost() -> None:
    tooltip = o.find_tooltip(BESUCHT)
    assert tooltip.no_cost and (tooltip.depth.y, tooltip.last.y) == (679, 757)
    # Kosten da, nur nicht ganz gelesen: dann fehlen sie nicht.
    assert o.find_tooltip([*BESUCHT, w("SULPHITE", 1083, 807)]) is None
    karte = [w("Delve", 1870, 72), w("Depth:", 1945, 72), w("Monster", 1945, 104)]
    assert o.find_tooltip(karte) is None


def test_a_visited_node_is_no_new_one_but_helps_the_map(qapp, monkeypatch) -> None:
    gefragt = []
    karte = [None]
    monkeypatch.setattr(o, "read_chart", lambda *a: gefragt.append(a[1:]) or karte[0])

    def erkennen(bild: QImage) -> list[Word]:
        if bild.width() in (116, 174):
            return [w("56", 80, 300)]
        if bild.width() == 3840:
            return [Word(x.text, *(1.5 * v for v in x[1:])) for x in BESUCHT]
        # In Originalgröße gehen Wörter verloren.
        return BESUCHT if bild.width() not in (400, 800, 1200, 2560) else []
    gelesen = o.read_image(_bild(), erkennen)
    assert gelesen == o.ScreenReading(sulphite=56, no_cost=True)
    assert gefragt == [((945, 679), 757, 39, 1280)]
    # Unklar, ob besucht: Das Bild wird aufgehoben, sonst nicht.
    assert gelesen.missing(True) == ["visited"] and gelesen.missing(False) == []
    for weg in (True, False):
        karte[0] = Section(frozenset(), frozenset(), (0, 0, 1, 1), linked=weg)
        gelesen = o.read_image(_bild(), erkennen)
        assert gelesen.visited is weg and gelesen.missing(True) == []
        assert gelesen.node_depth is None           # so oder so kein neuer Knoten
        assert gelesen.chart.stays is not weg       # nur zum besuchten geht es hin


def test_a_depth_that_lost_its_first_digit_is_no_depth(qapp) -> None:
    """Real: "Depth: 38, Monster Level: 68" kam mehrheitlich als 8 an."""
    woerter = [x._replace(text={"39": "8", "69": "68"}.get(x.text, x.text)) for x in BESUCHT]
    gelesen = o.read_node(_bild(), o.find_tooltip(BESUCHT), lambda bild: woerter)
    assert gelesen["node_depth"] is None and gelesen["node_level"] == 68


def test_a_misread_level_does_not_cost_the_depth(qapp) -> None:
    """Real (2026-12-20 20:37): "Depth: 74" in allen vier Größen richtig,
    "Monster Level: 77" als 97, 97, 77 und gar nicht — die Abstimmung nahm
    97, und die Prüfung strich die richtige Tiefe."""
    tooltip = [w("AZURITE", 1355, 345), w("CAVITY", 1450, 345), w("DEPTH:", 1355, 424, 72),
               w("74", 1435, 424, 24), w("MONSTER", 1355, 464, 100), w("LEVEL:", 1462, 464),
               w("CONTAINS", 1355, 503, 100), w("COST:", 1354, 552, 56),
               w("547", 1418, 552, 36), w("SULPHITE", 1490, 552, 98)]
    levels = iter(["97", "97", "77", None])

    def erkennen(bild: QImage) -> list[Word]:
        level = next(levels)
        return tooltip + ([w(level, 1535, 464, 24)] if level else [])
    gelesen = o.read_node(_bild(), o.find_tooltip(tooltip), erkennen)
    assert (gelesen["node_depth"], gelesen["node_level"], gelesen["node_cost"]) == (74, 77, 547)


def test_sulphite_without_a_tooltip_makes_none() -> None:
    assert o.find_tooltip([w("SULPHITE", 1520, 427), w("288", 1448, 427)]) is None
    assert o.find_tooltip([w("LEVEL:", 1492, 338), w("SULPHITE", 1520, 427)]) is None


def test_a_chart_that_fails_costs_no_numbers(qapp, monkeypatch) -> None:
    def kaputt(*_):
        raise ValueError
    monkeypatch.setattr(o, "read_chart", kaputt)
    gelesen = o.read_image(_bild(), lambda bild: [w("118", 80, 300)]
                           if bild.width() in (116, 174) else [])
    assert gelesen == o.ScreenReading(sulphite=118)


def test_the_overlay_does_not_take_a_number_from_another_line() -> None:
    woerter = [w("Monster", 10, 40, 70), w("Level:", 85, 40), w("74", 150, 40, 20),
               w("Delve", 40, 72, 50), w("Depth:", 95, 72), w("Covens", 70, 104)]
    assert o.parse_overlay(woerter) == {"depth": None, "level": 74}


def test_two_numbers_beside_the_gauge_count_as_a_misreading() -> None:
    assert o.parse_sulphite([w("118", 40, 300), w("3", 110, 300, 8)]) == {"sulphite": None}
    assert o.parse_sulphite([w("118", 40, 300)]) == {"sulphite": 118}


@pytest.mark.parametrize(("lesungen", "ergebnis"), [
    ([118, 118, 778], 118), ([118, None, None], None), ([118, 118, 778, 778], None),
    ([1183, 118, 118, 118, 1183], 118), ([], None)])
def test_a_number_needs_two_votes_and_the_majority(lesungen, ergebnis) -> None:
    assert o.vote([{"x": n} for n in lesungen]).get("x") == ergebnis


def _bild() -> QImage:
    bild = QImage(2560, 1440, QImage.Format.Format_ARGB32)
    bild.fill(0)
    return bild


def test_the_regions_fit_the_screenshot() -> None:
    """Säule, Kartentext und der Tooltip dort, wo die Karte ihn zeigt. Das
    Gold-Symbol ab x=2099 darf nicht in den Ausschnitt der Säule."""
    gesehen = []

    def erkennen(bild: QImage) -> list[Word]:
        gesehen.append((bild.width(), bild.height()))
        if bild.width() == 3840:        # das ganze Bild, anderthalbfach
            return [Word(x.text, *(1.5 * v for v in (x.x + 1042, x.y + 92, x.w, x.h)))
                    for x in TOOLTIP]
        return []

    assert o.read_image(_bild(), erkennen) == o.ScreenReading()
    assert gesehen.pop(0) == (2560, 70)         # erst die Überschrift: Wo liegt was?
    assert 1980 + gesehen[0][0] < 2099 and gesehen[0] == (116, 360)
    assert (400, 360) in gesehen
    stelle = o.find_tooltip([w(x.text, x.x + 1042, x.y + 92, x.w) for x in TOOLTIP]).rect
    assert stelle.left() < 1054 and stelle.right() > 1042 + 190 + 24
    assert stelle.top() < 92 + 12 and stelle.bottom() > 92 + 229 + 20


def test_everything_together() -> None:
    def erkennen(bild: QImage) -> list[Word]:
        if bild.width() == 3840:
            return [Word(x.text, *(1.5 * v for v in x[1:])) for x in TOOLTIP]
        if bild.width() in (116, 174):
            return [w("118", 80, 300)]
        return TOOLTIP if bild.width() not in (400, 800, 1200) else [
            w("Delve", 40, 72, 50), w("Depth:", 95, 72), w("o", 160, 72, 10)]

    assert o.read_image(_bild(), erkennen) == o.ScreenReading(
        118, 0, None, 62, 74, 217, "Azurite Cavity, Fungal Caverns")


def test_a_short_number_gets_a_second_attempt_in_black_and_white(qapp) -> None:
    """Real am 2026-12-20: "99" rechtsbündig am Rand, von acht Lesungen kam
    eine an. Schwarz-weiß gehen die Graustufen verloren."""
    ecke = _bild().copy(o.corner_rect(2560, 1440))
    gefragt = []

    def erkennen(bild: QImage) -> list[Word]:
        sw = bild.format() == QImage.Format.Format_ARGB32 and bild.pixelColor(0, 0).name() == "#ffffff"
        gefragt.append(sw)
        return [w("99", 80, 300)] if sw and bild.width() < 600 else []
    assert o.read_corner(ecke, erkennen).sulphite == 99
    assert sum(gefragt) == len(o._ZAHL_SW)
    # Wer gleich gelesen wird, bekommt keinen zweiten Anlauf.
    gefragt.clear()
    assert o.read_corner(ecke, lambda bild: gefragt.append(1) or [w("118", 80, 300)]).sulphite == 118
    assert len(gefragt) == 2 * len(o._SKALEN_ZAHL) + len(o._SKALEN)


def test_the_exe_offers_it_too(monkeypatch) -> None:
    """Seit v0.32.0 (Peter: "Ja, als 'experimental'"). Es hängt nur an den
    Paketen, nicht daran, ob es die .exe ist."""
    monkeypatch.setattr(o.importlib.util, "find_spec", lambda name: object())
    for als_exe in (True, False):
        monkeypatch.setattr(config, "RUNNING_AS_EXE", als_exe)
        assert o.available() is (sys.platform == "win32")
    monkeypatch.setattr(o.importlib.util, "find_spec", lambda name: None)
    assert o.available() is False


def test_the_corner_alone_is_enough_for_the_sulphite() -> None:
    ecke = o.corner_rect(2560, 1440)
    assert (ecke.x(), ecke.y(), ecke.width(), ecke.height()) == (1980, 0, 580, 360)
    assert o.corner_rect(1920, 1080).width() == 435
    groessen = set()

    def erkennen(bild: QImage) -> list[Word]:
        groessen.add(bild.width())
        return [w("118", 80, 300)] if bild.width() in (116, 174) else []

    assert o.read_corner(_bild().copy(ecke), erkennen) == o.ScreenReading(sulphite=118)
    assert max(groessen) < 2560


GELESEN = o.ScreenReading(118, 0, 34, 62, 74, 217, "Azurite Cavity, Fungal Caverns")


@pytest.mark.parametrize(("gelesen", "whole", "fehlt"), [
    (GELESEN, True, []),
    (GELESEN._replace(depth=None, level=None), True, []),       # nur mit Tab-Karte da
    (GELESEN._replace(node_name="Cavity"), True, ["node_name"]),     # real, 02:40:53
    (GELESEN._replace(sulphite=None, node_cost=None), True, ["sulphite", "node_cost"]),
    (o.ScreenReading(sulphite=0), False, []), (o.ScreenReading(), False, ["sulphite"])])
def test_what_is_missing_on_a_picture(gelesen, whole, fehlt) -> None:
    assert gelesen.missing(whole) == fehlt


def test_only_unread_pictures_are_kept_and_only_the_last_ones(qapp, monkeypatch) -> None:
    """Nur im Log-Ordner, den conftest umbiegt."""
    monkeypatch.setattr(o, "KEEP", 3)
    assert o.keep_image(_bild(), []) is None
    assert not o.unread_dir().exists()
    erstes = o.keep_image(_bild(), ["sulphite"])
    assert QImage(str(erstes)).width() == 2560
    fremd = o.unread_dir() / "notiz.png"
    fremd.write_bytes(b"")
    neue = [o.keep_image(_bild(), ["map"]) for _ in range(3)]
    assert not erstes.exists() and all(p.exists() for p in neue) and fremd.exists()


def test_a_picture_that_cannot_be_saved_costs_nothing(qapp, monkeypatch) -> None:
    monkeypatch.setattr(QImage, "save", lambda self, ziel: False)
    assert o.keep_image(_bild(), ["sulphite"]) is None


@pytest.mark.parametrize(("text", "vorrat"), [
    ("1/9", (1, 9)), ("119", (1, 9)), ("213", (2, 3)), ("919", (9, 9)), ("10/12", (10, 12)),
    ("9110", (9, 10)), ("11112", (11, 12)), ("0/3", (0, 3)), ("3/2", None), ("474", None),
    ("1.283", None), ("99/99", None), ("", None), ("Niko", None)])
def test_a_slash_read_as_a_one_is_still_a_stock(text, vorrat) -> None:
    assert o.stock(text) == vorrat


def _karten_leser(*felder: str):
    """Die Zahlenfelder kommen in fester Reihenfolge, acht Versuche je Feld.
    Der Streifen mit der Überschrift davor ist so breit wie das Fenster."""
    texte = iter([t for text in felder for t in [text] * len(o._VERSUCHE)])

    def erkennen(bild: QImage) -> list[Word]:
        if bild.width() == 2560:
            return []
        text = next(texte)
        return [w(text, 0, 0)] if text else []
    return erkennen


def test_the_chart_tells_the_supplies(qapp) -> None:
    vorrat = o.read_supplies(_bild(), _karten_leser("1.283", "119", "3/3"))
    assert vorrat == o.Supplies(1283, (1, 9), (3, 3))
    assert vorrat.short == "flares 1/9"
    assert vorrat.text == "Azurite 1,283 · flares 1/9 · dynamite 3/3"


@pytest.mark.parametrize(("text", "heim"), [
    ("VISIT: MINE ENCAMPMENT (UPGRADES AVAILABLE!)", True),
    ("VISIT: MINE (UPG5 AMPMENTAVAILABLE!)", True),              # so kam es am 2026-12-20 an
    ("VISIT: THE MINE (UPGRADES AVAILABLE!)", False), ("VISIT: THE (UPGRADES", False), ("", False)])
def test_the_tile_back_to_the_encampment(qapp, text, heim) -> None:
    def erkennen(_bild: QImage) -> list[Word]:
        return [w(t, 0, 0) for t in text.split()]
    for maus in (QPoint(640, 200), QPoint(880, 220)):
        assert o.leads_home(_bild(), maus, erkennen) is heim
    # Daneben liegen Knoten, und darunter geht die Karte weiter.
    for maus in (QPoint(640, 260), QPoint(960, 200), QPoint(1280, 700)):
        assert not o.leads_home(_bild(), maus, erkennen)
    assert not o.leads_home(QImage(), QPoint(640, 200), erkennen)


def test_without_a_chart_there_are_no_supplies(qapp) -> None:
    """Irgendeine Zahl an der Stelle ist noch kein Azurite."""
    def nur_azurite(bild: QImage) -> list[Word]:
        if bild.width() == 2560:            # die Überschrift
            return []
        texte.append("77" if len(texte) < len(o._VERSUCHE) else "")
        return [w(texte[-1], 0, 0)] if texte[-1] else []
    texte: list[str] = []
    assert o.read_supplies(_bild(), nur_azurite) == o.Supplies()
    assert len(texte) == 3 * len(o._VERSUCHE) + 2 * len(o._VERSUCHE_ROT)
    # Azurite ist nie rot; ohne Karte kostet es keine weiteren Versuche.
    versuche: list[int] = []
    assert o.read_supplies(_bild(), lambda bild: versuche.append(1) or []) == o.Supplies()
    assert len(versuche) == 1 + 3 * len(o._VERSUCHE) + 2 * len(o._VERSUCHE_ROT)
    assert o.read_supplies(QImage(), lambda bild: []) == o.Supplies()


def test_an_empty_stock_is_written_in_red(qapp) -> None:
    """Real am 2026-12-20, 20:22: "0/9" in Reinrot. In Grau ist das fast so
    dunkel wie der Grund, gelesen wurde nichts, und der Ring hielt nicht auf.
    Hier dunkler als echt: Dünne Schrift verliert beim Skalieren an Farbe."""
    bild = _bild()
    maler = QPainter(bild)
    maler.fillRect(bild.rect(), QColor("#0a0e18"))
    for y, farbe in ((117, "#f0f0f0"), (163, "#960000"), (211, "#f0f0f0")):
        maler.fillRect(1870, y + 10, 24, 14, QColor(farbe))
    maler.end()

    def dunkles(bild: QImage) -> list[Word]:
        """Liest wie Windows nur, was sich klar abhebt."""
        mitte = QColor(bild.pixel(round(bild.width() * .7), bild.height() // 2))
        rand = QColor(bild.pixel(bild.width() // 4, bild.height() // 2))
        klar = abs(qGray(mitte.rgb()) - qGray(rand.rgb())) > 120
        return [w("0/9", 0, 0)] if klar else []
    vorrat = o.read_supplies(bild, dunkles)
    assert vorrat.flares == (0, 9) and vorrat.short == "flares 0/9, dynamite 0/9"


def test_a_cost_that_lost_its_first_digit_does_not_win_the_vote(qapp) -> None:
    """Real am 2026-12-20: "Cost: 217" kam in zwei von drei Größen als 17 an,
    "Monster Level: 75" in keiner als eigene Zahl."""
    def erkennen(bild: QImage) -> list[Word]:
        f = 1 if bild.width() == 2560 else bild.width() / BREIT[0]
        BREIT.append(bild.width())
        kosten = "217" if f >= 3 else "17"
        return [w("AZURITE", 12 * f, 12 * f, 60 * f, 20 * f),
                w("FISSURE", 110 * f, 13 * f, 60 * f, 20 * f),
                w("FUNGAL", 12 * f, 50 * f, 60 * f, 20 * f),
                w("CAVERNS", 105 * f, 50 * f, 60 * f, 20 * f),
                w("DEPTH:", 12 * f, 101 * f, 60 * f, 20 * f), w("64", 94 * f, 101 * f, 24 * f, 20 * f),
                w("LEVELs75", 118 * f, 141 * f, 60 * f, 20 * f),
                w("COST:", 12 * f, 229 * f, 60 * f, 20 * f), w(kosten, 78 * f, 229 * f, 36 * f, 20 * f)]
    stelle = o.find_tooltip(erkennen_einmal := [w("DEPTH:", 12, 101), w("COST:", 12, 229)]).rect
    BREIT = [stelle.intersected(_bild().rect()).width()]
    assert erkennen_einmal and o.read_node(
            _bild(), o.find_tooltip(erkennen_einmal), erkennen) == {
        "node_depth": 64, "node_level": 75, "node_cost": 217,
        "node_name": "Azurite Fissure, Fungal Caverns"}


# --- Zweitmeinung: eigener Ziffernvergleich (§delve_digits) ------------ #

@pytest.mark.parametrize(("windows", "eigen", "ergebnis"), [
    # Fehlt eine, gilt die andere — das Level folgt aus der Tiefe.
    ({"node_depth": None, "node_level": None, "node_cost": 547},
     {"node_depth": 74, "node_level": 77, "node_cost": None},
     {"node_depth": 74, "node_level": 77, "node_cost": 547}),
    # Beide gleich.
    ({"node_depth": 74, "node_level": 77, "node_cost": 547},
     {"node_depth": 74, "node_level": 77, "node_cost": 547},
     {"node_depth": 74, "node_level": 77, "node_cost": 547}),
    # Widerspruch: lieber keine Zahl.
    ({"node_depth": 8, "node_level": None, "node_cost": None},
     {"node_depth": 38, "node_level": None, "node_cost": None},
     {"node_depth": None, "node_level": None, "node_cost": None}),
    # Die eigene Lesung besteht die Probe nicht: Level passt nicht zur Tiefe.
    ({"node_depth": None, "node_level": 68, "node_cost": None},
     {"node_depth": 74, "node_level": 68, "node_cost": None},
     {"node_depth": None, "node_level": 68, "node_cost": None}),
    # Ohne eigene Lesung wie bisher.
    ({"node_depth": 64, "node_level": 75, "node_cost": 217}, {},
     {"node_depth": 64, "node_level": 75, "node_cost": 217}),
    # Kosten unter der Hälfte des Grundpreises: verlorene erste Ziffer.
    ({"node_depth": None, "node_level": None, "node_cost": 17},
     {"node_depth": 64, "node_level": 75, "node_cost": None},
     {"node_depth": 64, "node_level": 75, "node_cost": None})])
def test_the_second_opinion_fills_gaps_and_vetoes_contradictions(windows, eigen,
                                                                 ergebnis) -> None:
    assert o._zweitmeinung(windows, eigen) == ergebnis


def test_a_contradiction_is_logged(caplog) -> None:
    with caplog.at_level("INFO"):
        o._zweitmeinung({"node_depth": 8, "node_level": None, "node_cost": None},
                        {"node_depth": 38})
    assert "node_depth widerspricht sich (Windows 8, Ziffernvergleich 38)" in caplog.text


def test_the_digits_on_screen_rescue_a_number_windows_missed(qapp) -> None:
    """Der Fall vom 2026-12-20 20:37, ganzer Weg durch ``read_node``: Die
    Windows-Erkennung liefert das Level nie, die Ziffern im Bild schon."""
    from tests.test_delve_digits import _bild as spielbild
    from tests.test_delve_digits import _tooltip as male_tooltip
    bild = spielbild()
    tooltip = male_tooltip(bild)
    woerter = [w("DEPTH:", 1355, 424, 72, 18), w("MONSTER", 1355, 464, 100), w("LEVEL:", 1462, 464),
               w("COST:", 1354, 552, 56, 18), w("547", 1418, 552, 36), w("SULPHITE", 1490, 552, 98)]
    gelesen = o.read_node(bild, tooltip, lambda b: woerter)
    assert (gelesen["node_depth"], gelesen["node_level"], gelesen["node_cost"]) == (74, 77, 547)


def test_the_supplies_are_read_with_a_dark_margin(qapp) -> None:
    """Die Zahl steht ganz rechts im Ausschnitt; ohne Rand blieb Peters
    neues 4/4 Dynamit ungelesen (2026-12-24: sieben von acht Versuchen
    leer), mit Rand nicht — gemessen an seinen 20 aufgehobenen Bildern."""
    groessen = []

    def erkennen(bild: QImage) -> list[Word]:
        if bild.width() != 2560:            # nicht die Überschrift
            groessen.append((bild.width(), bild.height(), bild.pixelColor(2, 2).name()))
        return [w("4/4", 0, 0)]
    vorrat = o.read_supplies(_bild(), erkennen)
    assert vorrat.dynamite == (4, 4)
    for skala, _ in o._VERSUCHE:
        breite = round(o._VORRAT_B * skala) + 2 * o._RAND
        assert any(abs(b - breite) <= 2 for b, _h, _f in groessen), skala
    assert all(farbe == "#101010" for _b, _h, farbe in groessen)


# --- Wo die Karte liegt (Peter, 2026-12-26: roter Rahmen trotz vollem Vorrat) #

def _streifen(links: int):
    """So kommt die Überschrift an, gemessen bei 2560×1440."""
    return [w("SUBTERRANEAN", links, 20, 217), w("CHART", links + 225, 20, 100)]


@pytest.mark.parametrize(("breite", "hoehe", "woerter", "mitte"), [
    (2560, 1440, _streifen(1117), 1280), (2560, 1440, _streifen(674), 837),
    (2560, 1440, _streifen(674)[1:], 837),              # ein Wort genügt
    (2560, 1440, _streifen(1122), 1280),                # ungenau gelesen ist nicht verschoben
    (2560, 1440, [], 1280), (2560, 1440, [w("INVENTORY", 2034, 30)], 1280),
    (1920, 1080, _streifen(674), 837 * .75)])
def test_the_title_tells_where_the_chart_is(qapp, breite, hoehe, woerter, mitte) -> None:
    bild = QImage(breite, hoehe, QImage.Format.Format_ARGB32)
    bild.fill(0)
    assert o.chart_middle(bild, lambda _b: woerter) == pytest.approx(mitte, abs=1)
    assert o.chart_middle(QImage(), lambda _b: 1 / 0) == 0


def _seitlich(links: int = 674, saeule: str = "20.376", ecke: str = ""):
    """Ein Bild mit hellen Stellen dort, wo die Zahlen stehen, und ein Leser,
    der sie nur sieht, wenn der Ausschnitt sie trifft."""
    mitte = links + 163
    bild = _bild()
    maler = QPainter(bild)
    for x, y, farbe in ((mitte + 600, 125, "#0000f1"), (mitte + 600, 170, "#0000f2"),
                        (mitte + 600, 220, "#0000f3"), (mitte + 540, 366, "#0000f4"),
                        (mitte - 500, 200, "#0000f5"), (2060, 300, "#0000f6")):
        maler.fillRect(x, y, 14, 14, QColor(farbe))
    maler.end()
    texte = {241: "1.105", 242: "12/12", 243: "4/4", 244: saeule, 245: "MINE", 246: ecke}

    def erkennen(b: QImage) -> list[Word]:
        if b.width() == 2560 and b.height() == 70:
            return _streifen(links)
        if b.width() >= 2560:
            return []
        # Farben überleben das Skalieren nur ungefähr; die Flächen sind einfarbig.
        b = b.convertToFormat(QImage.Format.Format_RGB32)
        roh = bytes(b.constBits())
        da = {roh[i] for i in range(0, len(roh), 4) if roh[i] > 240 and roh[i + 1] < 6}
        return [w(texte[n], 0, 0) for n in sorted(da & texte.keys()) if texte[n]]
    return bild, erkennen


def test_with_the_inventory_open_everything_is_read_further_left(qapp) -> None:
    """Das Bild von 13:04:09: Vorrat voll, aber weder Flares noch Dynamit noch
    Sulphite gelesen — der Hinweis rot, und gewarnt hätte der Ring nie."""
    bild, erkennen = _seitlich()
    assert o.read_supplies(bild, erkennen) == o.Supplies(1105, (12, 12), (4, 4))
    assert o.read_image(bild, erkennen).sulphite == 20376
    # Die Kachel wandert mit; wo sie sonst liegt, sind jetzt Knoten.
    assert o.leads_home(bild, QPoint(337, 200), erkennen)
    assert not o.leads_home(bild, QPoint(780, 200), erkennen)


def test_the_corner_counts_only_while_the_chart_is_in_the_middle(qapp) -> None:
    # Unter dem Inventar ist eine Zahl oben rechts keine Säule.
    assert o.read_image(*_seitlich(ecke="777")).sulphite == 20376
    assert o.read_image(*_seitlich(1117, "", ecke="777")).sulphite == 777
    # Vor hellem Gestein ungelesen (2026-12-24, 15:15:30): die auf der Karte.
    assert o.read_image(*_seitlich(1117, "4.571")).sulphite == 4571


def test_the_gauge_on_the_chart_gives_no_doubtful_number(qapp) -> None:
    bild, _ = _seitlich()
    tooltip = o.Tooltip(w("DEPTH:", 1200, 400), w("COST:", 1200, 530))
    assert o._read_chart_gauge(bild, 837, tooltip, lambda _b: [w("376", 0, 0)])[0] is None
    assert o._read_chart_gauge(bild, 837, None, lambda _b: [w("376", 0, 0)])[0] == 376
    # "I" und "II" sind Knoten; steht eins direkt vor der Zahl, ist sie strittig.
    assert o._read_chart_gauge(bild, 837, None, lambda _b: [w("II", 0, 0), w("3.925", 50, 0)])[0] == 3925
    assert o._read_chart_gauge(bild, 837, None, lambda _b: [w("II", 0, 0)])[0] is None
    wechselnd = iter(["3.925", "13.925", "13.925"] * 9)
    assert o._read_chart_gauge(bild, 837, None, lambda _b: [w(next(wechselnd), 0, 0)])[0] is None


def test_both_gauges_check_each_other(qapp) -> None:
    """9.702 am 2026-12-26 um 18:50:46: Der Kristall dahinter machte daraus
    oben rechts dreimal 29.702, auf der Karte stand achtmal 9.702."""
    ecke, karte = Counter({29702: 3, 9702: 1}), Counter({9702: 8})
    assert o._beide_saeulen((29702, ecke), (9702, karte)) == 9702
    # Von der Karte fehlte manchmal die führende 1: Dann hilft oben rechts,
    # und steht es unentschieden, gilt keine.
    assert o._beide_saeulen((17160, Counter({17160: 8})), (None, Counter({7160: 5}))) == 17160
    assert o._beide_saeulen((17160, Counter({17160: 8})), (7160, Counter({7160: 8}))) is None
    assert o._beide_saeulen((None, Counter()), (4571, Counter({4571: 8}))) == 4571
    assert o._beide_saeulen((None, Counter()), (None, Counter())) is None
    # Und im ganzen Bild: zwei gleich sichere Zahlen ergeben keine.
    assert o.read_image(*_seitlich(1117, "9.702", ecke="9.702")).sulphite == 9702
    assert o.read_image(*_seitlich(1117, "9.702", ecke="29.702")).sulphite is None


def _leiste(davor: int | None, ziffer: str = "#fefefe", grund: int = 12) -> QImage:
    """Eine Vorratszeile, 70x36: "I" in dieser Helligkeit, dann eine Ziffer."""
    bild = QImage(70, 36, QImage.Format.Format_RGB32)
    bild.fill(QColor(grund, grund, grund))
    maler = QPainter(bild)
    if davor is not None:
        maler.fillRect(14, 8, 3, 18, QColor(davor, davor, davor))
    maler.fillRect(24, 10, 3, 12, QColor(ziffer))
    maler.end()
    return bild


@pytest.mark.parametrize("hell", [93, 157])
def test_a_numeral_shining_through_is_covered(qapp, hell) -> None:
    """Peter, 2026-12-26, drei Ausschnitte mit "I", "II" und "III" vor 2.504:
    "Gerade gesehen, das kann auch schief gehen"."""
    bild = o._ohne_durchschein(_leiste(hell), 1)
    assert max(qGray(bild.pixel(x, y)) for x in range(22) for y in range(36)) < 20
    assert [qGray(bild.pixel(x, 15)) for x in (24, 25, 26)] == [254] * 3


def test_nothing_to_cover_leaves_the_picture_alone(qapp) -> None:
    leer, rot = _leiste(None), _leiste(93, ziffer="#fe0000")
    assert o._ohne_durchschein(leer, 1) is leer
    # Eine rote Null hat keine weiße Ziffer, an der sich der Rand fände.
    assert o._ohne_durchschein(rot, 1) is rot


def test_a_covered_number_gets_a_second_look(qapp, monkeypatch) -> None:
    """14:17:44 am 2026-12-24: heller Untergrund, kein "I", und abgedeckt
    waren die 11/12 Flares weg."""
    bild, erkennen = _seitlich()
    leer = QImage(70, 36, QImage.Format.Format_RGB32)
    leer.fill(QColor("black"))
    monkeypatch.setattr(o, "_ohne_durchschein", lambda _b, _f: leer)
    assert o.read_supplies(bild, erkennen) == o.Supplies(1105, (12, 12), (4, 4))


@pytest.mark.parametrize(("windows", "eigen", "flares"), [
    ("", "11/12", (11, 12)), ("12/12", None, (12, 12)), ("12/12", "12/12", (12, 12)),
    ("12/12", "11/12", None), ("12/12", "13/12", (12, 12)), ("", None, None)])
def test_the_own_digits_fill_a_gap_in_the_supplies(qapp, monkeypatch, windows, eigen,
                                                   flares) -> None:
    """Der Ring zeigte "?", weil Windows "11/12" ausließ (2026-12-26)."""
    monkeypatch.setattr(o.delve_digits, "read_supply",
                        lambda b, _f: eigen if b.pixelColor(50, 15).blue() == 242 else None)
    bild, lesen = _seitlich()

    def erkennen(b: QImage) -> list[Word]:
        return [x._replace(text=windows) if x.text == "12/12" else x for x in lesen(b)
                if windows or x.text != "12/12"]
    assert o.read_supplies(bild, erkennen) == o.Supplies(1105, flares, (4, 4))


@pytest.mark.parametrize(("titel", "worte", "sulphite"), [
    ("INVENTORY", ["14.472"], 14472), ("", ["14.472"], None),
    ("INVENTORY", ["II"], None)])       # ein Knoten der Karte ist keine 11
def test_the_inventory_alone_moves_the_gauge_too(qapp, titel, worte, sulphite) -> None:
    """Das Bild von 17:56:12: Inventar offen, keine Karte. 14.472 stand links
    neben der verschobenen Säule, gelesen wurde das Inventar."""
    bild = _bild()
    maler = QPainter(bild)
    maler.fillRect(1160, 180, 14, 14, QColor("#0000f1"))
    maler.end()

    def erkennen(b: QImage) -> list[Word]:
        if b.width() == 2560 and b.height() == 70:
            return [w(titel, 2034, 30)] if titel else []
        if b.width() >= 2560:
            return []
        b = b.convertToFormat(QImage.Format.Format_RGB32)
        da = 241 in bytes(b.constBits())[::4]
        return [w(t, 0, 0) for t in worte] if da else []
    assert o.read_image(bild, erkennen).sulphite == sulphite


def test_the_map_is_read_where_the_chart_is(qapp, monkeypatch) -> None:
    gefragt = []
    monkeypatch.setattr(o, "read_chart", lambda *a: gefragt.append(a[-1]))
    o.read_image(*_seitlich())
    assert gefragt == [837]


def test_a_tooltip_in_pieces_gets_a_larger_look(qapp) -> None:
    """Real am 2026-12-26, 12:58:22: "DE" und "TH:" in beiden Größen, der
    Hinweis sagte "no node under the mouse"."""
    zerstueckelt = [w("DE", 12, 101, 30), w("TH:", 50, 104, 24), w("97", 94, 101, 24),
                    w("79", 193, 141, 24), w("SULPHITE", 150, 229, 98)]
    gross = []

    def leser(woerter: list[Word]):
        def erkennen(bild: QImage) -> list[Word]:
            if bild.width() == 5120:
                gross.append(1)
                return [Word(x.text, *(2 * v for v in x[1:])) for x in TOOLTIP]
            if bild.width() == 3840 or bild.size() == _bild().size():
                return woerter
            return [] if bild.width() in (116, 400, 800, 1200) else TOOLTIP
        return erkennen
    assert o.read_image(_bild(), leser(zerstueckelt)).node_cost == 217
    assert gross == [1]
    # Ohne Knoten unter der Maus kostet es keine zusätzliche Zeit.
    assert o.read_image(_bild(), leser([])).node_cost is None and gross == [1]
