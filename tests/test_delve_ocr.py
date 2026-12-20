"""Tests für ``services/delve_ocr`` — ohne Windows-Erkennung: Geprüft wird,
was aus den Wörtern wird. Die Wortlagen stammen aus echten Lesungen von
Peters Screenshots (2026-12-20), die Bilder selbst liegen nicht im Repo."""

import pytest
from PySide6.QtGui import QImage

from poe_view import config
from poe_view.services import delve_ocr as o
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
        if bild.width() == 2560:
            return [w(x.text, x.x + 1042, x.y + 92, x.w) for x in TOOLTIP]
        return []

    assert o.read_image(_bild(), erkennen) == o.ScreenReading()
    assert 1980 + gesehen[0][0] < 2099 and gesehen[0] == (118, 360)
    assert (400, 360) in gesehen
    stelle = o.find_tooltip([w(x.text, x.x + 1042, x.y + 92, x.w) for x in TOOLTIP])
    assert stelle.left() < 1054 and stelle.right() > 1042 + 190 + 24
    assert stelle.top() < 92 + 12 and stelle.bottom() > 92 + 229 + 20


def test_everything_together() -> None:
    def erkennen(bild: QImage) -> list[Word]:
        if bild.width() == 2560:
            return TOOLTIP
        if bild.width() in (118, 177):
            return [w("118", 80, 300)]
        return TOOLTIP if bild.width() not in (400, 800, 1200) else [
            w("Delve", 40, 72, 50), w("Depth:", 95, 72), w("o", 160, 72, 10)]

    assert o.read_image(_bild(), erkennen) == o.ScreenReading(
        118, 0, None, 62, 74, 217, "Azurite Cavity, Fungal Caverns")


def test_the_exe_never_offers_it(monkeypatch) -> None:
    monkeypatch.setattr(config, "RUNNING_AS_EXE", True)
    assert o.available() is False


def test_the_corner_alone_is_enough_for_the_sulphite() -> None:
    ecke = o.corner_rect(2560, 1440)
    assert (ecke.x(), ecke.y(), ecke.width(), ecke.height()) == (1980, 0, 580, 360)
    assert o.corner_rect(1920, 1080).width() == 435
    groessen = set()

    def erkennen(bild: QImage) -> list[Word]:
        groessen.add(bild.width())
        return [w("118", 80, 300)] if bild.width() in (118, 177) else []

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
    assert o.keep_unread(_bild(), GELESEN, True) is None
    assert not o.unread_dir().exists()
    erstes = o.keep_unread(_bild(), o.ScreenReading(), True)
    assert QImage(str(erstes)).width() == 2560
    fremd = o.unread_dir() / "notiz.png"
    fremd.write_bytes(b"")
    neue = [o.keep_unread(_bild(), o.ScreenReading(), True) for _ in range(3)]
    assert not erstes.exists() and all(p.exists() for p in neue) and fremd.exists()


def test_a_picture_that_cannot_be_saved_costs_nothing(qapp, monkeypatch) -> None:
    monkeypatch.setattr(QImage, "save", lambda self, ziel: False)
    assert o.keep_unread(_bild(), o.ScreenReading(), True) is None


@pytest.mark.parametrize(("text", "vorrat"), [
    ("1/9", (1, 9)), ("119", (1, 9)), ("213", (2, 3)), ("919", (9, 9)), ("10/12", (10, 12)),
    ("9110", (9, 10)), ("11112", (11, 12)), ("0/3", (0, 3)), ("3/2", None), ("474", None),
    ("1.283", None), ("99/99", None), ("", None), ("Niko", None)])
def test_a_slash_read_as_a_one_is_still_a_stock(text, vorrat) -> None:
    assert o.stock(text) == vorrat


def _karten_leser(zeilen: dict[int, str], ort: list[str]):
    """Erkennt an der Größe des Ausschnitts, welche Stelle gelesen wird; die
    Zahlenfelder kommen in fester Reihenfolge, acht Versuche je Feld."""
    aufrufe = []

    def erkennen(bild: QImage) -> list[Word]:
        if bild.width() >= 2 * bild.height() and bild.width() in (260, 520):
            return [w(t, 0, 0) for t in ort]
        aufrufe.append(bild.size())
        text = zeilen[(len(aufrufe) - 1) // len(o._VERSUCHE)]
        return [w(text, 0, 0)] if text else []
    return erkennen


@pytest.mark.parametrize(("ort", "place"), [
    (["VISIT:", "MINÉ", "ENCAMPME"], "mine"), (["VISIT:", "THEMINE"], "base"), ([], "")])
def test_the_chart_tells_the_supplies_and_where_you_are(qapp, ort, place) -> None:
    leser = _karten_leser({0: "1.283", 1: "119", 2: "3/3"}, ort)
    vorrat = o.read_supplies(_bild(), leser)
    assert vorrat == o.Supplies(1283, (1, 9), (3, 3), place)
    assert vorrat.short == "flares 1/9"
    assert vorrat.text == "Azurite 1,283 · flares 1/9 · dynamite 3/3"


def test_without_a_chart_there_are_no_supplies(qapp) -> None:
    """Irgendeine Zahl an der Stelle ist noch kein Azurite."""
    assert o.read_supplies(_bild(), _karten_leser({0: "77", 1: "", 2: ""}, [])) == o.Supplies()
    assert o.read_supplies(QImage(), lambda bild: []) == o.Supplies()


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
    stelle = o.find_tooltip(erkennen_einmal := [w("DEPTH:", 12, 101), w("COST:", 12, 229)])
    BREIT = [stelle.intersected(_bild().rect()).width()]
    assert erkennen_einmal and o.read_node(_bild(), erkennen) == {
        "node_depth": 64, "node_level": 75, "node_cost": 217,
        "node_name": "Azurite Fissure, Fungal Caverns"}
