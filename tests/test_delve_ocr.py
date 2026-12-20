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
