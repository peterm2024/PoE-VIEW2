"""Tests für ``services/digits`` — ohne Schriftdatei und ohne
Windows-Erkennung: Die Bilder werden aus den erzeugten Ziffernmustern
gemalt, mit dem, was im echten Tooltip daneben steht (graue Beschriftung,
gelbe Kartenwege, goldene Kosten mit Symbol). Die Lagen stammen aus Peters
Bild vom 2026-12-20 20:37 (2560x1440), das Bild selbst liegt nicht im
Repo."""

import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage

from poe_view.services import digits as dd
from poe_view.services.digit_patterns import PATTERNS

WEISS, GOLD = (254, 254, 254), (231, 180, 119)


def _muster(ziffer: str, hoehe: int = 17) -> list[list[int]]:
    """Das Muster der Ziffer, dessen Höhe ``hoehe`` am nächsten kommt."""
    breite, zeilen = min(PATTERNS[ziffer], key=lambda m: abs(len(m[1]) - hoehe))
    return [[(z >> (breite - 1 - i)) & 1 for i in range(breite)] for z in zeilen]


def _bild(hoehe: int = 1440) -> QImage:
    bild = QImage(hoehe * 16 // 9, hoehe, QImage.Format.Format_RGB32)
    bild.fill(QColor(8, 12, 22))
    return bild


def _male(bild: QImage, g: list[list[int]], x: int, y: int, farbe=WEISS) -> None:
    for dy, zeile in enumerate(g):
        for dx, an in enumerate(zeile):
            if an:
                bild.setPixel(x + dx, y + dy, QColor(*farbe).rgb())


def _zahl(bild: QImage, text: str, x: int, y: int, farbe=WEISS, abstand: int = 2) -> None:
    for ziffer in text:
        g = _muster(ziffer)
        _male(bild, g, x, y, farbe)
        x += len(g[0]) + abstand


def _block(bild: QImage, x: int, y: int, b: int, h: int, farbe) -> None:
    for yy in range(y, y + h):
        for xx in range(x, x + b):
            bild.setPixel(xx, yy, QColor(*farbe).rgb())


@pytest.mark.parametrize("text", ["0", "1", "12", "209", "3456", "78", "90"])
def test_every_digit_is_known(qapp, text) -> None:
    bild = _bild(400)
    _zahl(bild, text, 40, 40)
    assert dd.read_number(bild, QRect(20, 30, 200, 40), 18) == int(text)


def test_digits_that_share_columns_are_still_two(qapp) -> None:
    """"7" und "4" greifen ineinander: Nach Spalten getrennt wäre es ein
    Zeichen."""
    bild = _bild(400)
    sieben, vier = _muster("7"), _muster("4")
    x4 = 40 + len(sieben[0]) - 2
    _male(bild, sieben, 40, 40)
    _male(bild, vier, x4, 40)
    gemeinsame_spalten = set(range(40, 40 + len(sieben[0]))) & set(range(x4, x4 + len(vier[0])))
    assert gemeinsame_spalten                                  # Voraussetzung des Tests
    m = dd.mask(bild, QRect(20, 30, 200, 40))
    assert len(dd.glyphs(m, 18)) == 2
    assert dd.read_number(bild, QRect(20, 30, 200, 40), 18) == 74


def test_a_cut_first_digit_gives_no_number(qapp) -> None:
    """2026-12-21: Von "68" blieb nur die "8" — die gefährlichste
    Fehllesung."""
    bild = _bild(400)
    _zahl(bild, "68", 40, 40)
    assert dd.read_number(bild, QRect(43, 30, 200, 40), 18) is None
    assert dd.read_number(bild, QRect(30, 30, 200, 40), 18) == 68


def test_a_shape_that_is_no_digit_gives_none(qapp) -> None:
    bild = _bild(400)
    _zahl(bild, "5", 40, 40)
    _block(bild, 52, 40, 9, 17, WEISS)                         # ein Kasten statt einer Ziffer
    assert dd.read_number(bild, QRect(20, 30, 200, 40), 18) is None


def test_gold_digits_need_the_gold_switch(qapp) -> None:
    bild = _bild(400)
    _zahl(bild, "547", 40, 40, GOLD)
    assert dd.read_number(bild, QRect(20, 30, 200, 40), 18) is None
    assert dd.read_number(bild, QRect(20, 30, 200, 40), 18, gold=True) == 547


def test_nothing_where_nothing_is(qapp) -> None:
    bild = _bild()
    assert dd.read_number(bild, QRect(-50, -50, 10, 10), 18) is None


# Je Ziffer eine echte, aus Peters Bildern ausgeschnittene Spielziffer
# (2026-12-20/21, 2560x1440), so wie ``glyphs`` sie liefert. Tooltip-Ziffern,
# wo es welche gab; "1" und "2" kamen nur in den Zählern oben rechts vor.
# Die "1" hat im Spiel einen langen Anstrich — Vorlagen aus Fontin Regular
# hielten sie für eine "3".
SPIELZIFFERN = {
    "0": ("....###...", "..#######.", ".###..###.", ".##....###", "###....###", "##.....###",
          "##......##", "##......##", "##......##", "###.....##", "###.....##", "###....###",
          ".###...##.", ".###..###.", "..######.."),
    "1": ("....##", ".#####", "######", "....##", "....##", "....##", "....##", "....##",
          "....##", "....##", "....##", "....##"),
    "2": (".#####..", "###.###.", "##...##.", ".....##.", ".....##.", "....###.", "....##..",
          "...##...", "..##....", "..#.....", ".##...##", "########"),
    "3": ("..#####...", ".#######..", ".##...###.", ".#....###.", "......###.", "......##..",
          ".....##...", "....####..", ".....####.", "......###.", ".......###", ".......###",
          ".......###", "......###.", ".....####.", "...####...", "######...."),
    "4": (".......##...", "......###...", ".....####...", ".....####...", "....##.##...",
          "...##..##...", "...##..##...", "..##...##...", "..##...##...", ".##....##...",
          ".##...###...", "############", "###########.", ".......##...", ".......##...",
          ".......##...", ".......##..."),
    "5": (".......#", ".#######", ".#......", ".#......", ".#......", "##......", "#####...",
          "....###.", ".....###", ".....###", "......##", "......##", ".....###", ".....###",
          "....###.", "...###..", "####...."),
    "6": ("....#####.", "...#######", "..###....#", ".###......", ".###......", ".##.......",
          "###.......", "#########.", "####..####", "###....###", "###....###", "###.....##",
          "###.....##", "###.....##", ".###...###", ".###...##.", "..######.."),
    "7": ("###........", "###########", ".#########.", ".......###.", ".......##..",
          "......###..", "......##...", "......##...", ".....###...", ".....##....",
          "....###....", "....##.....", "...###.....", "...##......", "...##......",
          "..###......", ".###......."),
    "8": ("...#####...", "..#######..", ".##....###.", ".##....###.", ".##....###.",
          ".###...##..", ".####.##...", "..#####....", "...#####...", "..#######..",
          ".##...####.", "###....###.", "##......###", "##......##.", "###....###.",
          ".###..###..", "..######..."),
    "9": ("...####...", "..#######.", ".##...###.", ".##....###", "###....###", "###....###",
          "###....###", "###....###", "###....###", ".#########", "..########", ".......###",
          ".......###", "......###.", "......###.", "##..####..", ".######..."),
}


@pytest.mark.parametrize("ziffer", sorted(SPIELZIFFERN))
def test_real_game_digits_match_the_font(ziffer) -> None:
    g = [[int(c == "#") for c in zeile] for zeile in SPIELZIFFERN[ziffer]]
    assert dd.digit(g) == ziffer


def test_a_gap_ends_the_number(qapp) -> None:
    bild = _bild(400)
    _zahl(bild, "74", 40, 40)
    _zahl(bild, "1", 40 + 26 + 30, 40)              # eine Zeilenhöhe und mehr dahinter
    assert dd.read_number(bild, QRect(20, 30, 200, 40), 18) == 74


def _fleck(*zeichen: list[list[int]], abstand: int = -1) -> list[tuple[int, int]]:
    """Ziffern nebeneinander; bei ``abstand`` -1 berühren sie sich."""
    punkte, x = set(), 0
    for g in zeichen:
        punkte |= {(x + dx, dy) for dy, zeile in enumerate(g) for dx, an in enumerate(zeile) if an}
        x += len(g[0]) + abstand
    return sorted(punkte)


def test_touching_digits_are_taken_apart() -> None:
    assert dd.read_blob(_fleck(_muster("5")), 5) == "5"
    for text in ("58", "00", "207"):
        assert dd.read_blob(_fleck(*map(_muster, text)), 5) == text
    klecks = [(x, y) for x in range(30) for y in range(17)]
    assert dd.read_blob(klecks, 5) is None


def _feld(*staerken: int) -> list[list[int]]:
    """Je Stärke eine Säule von 3 x 12 Pixeln."""
    zeilen = [[0] * (6 * len(staerken) + 4) for _ in range(16)]
    for i, s in enumerate(staerken):
        for y in range(2, 14):
            zeilen[y][4 + 6 * i:7 + 6 * i] = [s] * 3
    return zeilen


def test_a_reading_counts_when_two_thresholds_agree() -> None:
    def lies(*werte):
        rest = iter(werte)
        return dd.agreed(_feld(200), (.5,) * len(werte), lambda _f: next(rest), 50, 2, 10)
    assert [lies(5), lies(5, None, 7), lies(None, None), lies(5, None, 7, 7)] == [None, None, None, 7]
    assert dd.agreed(_feld(40), (.5, .5), len, 50, 2, 10) is None       # nur ein Schatten
    assert dd.agreed([], (.5, .5), len, 50, 2, 10) is None


def test_a_pale_first_digit_is_not_dropped() -> None:
    """Aus 310 mit blasser 3 wurde beim Bau eine 10."""
    assert dd.agreed(_feld(200, 200), (.3, .5, .6), len, 50, 2, 10) == 2
    assert dd.agreed(_feld(80, 200), (.3, .5, .6), len, 50, 2, 10) is None
    assert dd.agreed(_feld(80, 200), (.3, .5, .6), len, 50, 2, 13) == 1     # zu niedrig für eine Ziffer


def test_specks_do_not_reach_the_reader() -> None:
    feld = _feld(200)
    feld[0][0] = 200
    assert dd.agreed(feld, (.5, .6), lambda f: [len(x) for x in f], 50, 2, 10) == [36]
