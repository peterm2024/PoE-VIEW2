"""Eigene Ziffernerkennung für die Zahlen im Tooltip der Subterranean Chart.

Die Windows-Texterkennung (``delve_ocr``) ist für Fließtext gebaut und
rät aus dem Zusammenhang. Eine einzelne kurze Zahl gibt ihr wenig zum
Raten: "Monster Level: 77" kam am 2026-12-20 als 97, 97, 77 und gar nicht
an, "Depth: 38" als 8 oder 37, und manchmal fehlt eine Zahl ganz.

Peters Einwand (2026-12-21): "Wir haben einen festen Bereich, die Zahlen
bestehen immer aus dem selben Font, die Position der Zahlen zum Tooltip
Ursprung ändert sich nicht." Genau das nutzt dieses Modul:

- **Stelle:** fest zur "Depth:"-Zeile des Tooltips (``read_tooltip``),
  in Vielfachen der Zeilenhöhe, damit es nicht an 2560x1440 hängt.
- **Farbe:** Die Beschriftungen sind grau (höchstens 127), die Zahlen
  weiß (254), die Kostenzeile gold (231, 180, 119). Gelbe Wege der Karte
  scheinen durch den halb durchsichtigen Tooltip; sie haben kaum Blau.
- **Zeichen:** zusammenhängende Flecken statt Spalten — "7" und "4"
  greifen ineinander.
- **Vergleich:** mit den Ziffern der Schrift selbst (Fontin SmallCaps und
  Bold, ``delve_digit_patterns``), auf eine feste Höhe gebracht, mittig,
  leicht weichgezeichnet.

Gemessen an 102 Ziffern aus Peters Bildern: 101 richtig, die eine falsche
war ein abgeschnittener Ausschnitt der Messung. Im Tooltip lag der
Abstand der richtigen Ziffer höchstens bei 0,062, ihr Vorsprung vor der
zweitbesten mindestens bei 0,033 — daran hängen ``HOECHSTENS`` und
``VORSPRUNG``. Zweifelt der Vergleich, liefert er nichts: Lieber keine
Zahl als eine falsche.
"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage

from poe_view.services.delve_digit_patterns import PATTERNS

if TYPE_CHECKING:
    from poe_view.services.delve_ocr import Tooltip

# Weiß: alle drei Kanäle darüber. Auch die Schwelle, mit der
# ``tools/make_digit_patterns.py`` die Schrift binarisiert.
SCHWELLE = 150
N = 16                       # Kantenlänge des Vergleichsrasters
HOECHSTENS = 0.10            # größter Abstand, der noch als Ziffer gilt
VORSPRUNG = 0.02             # Mindestabstand zur zweitbesten Ziffer

Bitmap = list[list[int]]


def _tinte(r: int, g: int, b: int, gold: bool) -> bool:
    if gold:
        # Kosten (231, 180, 119); ein gelber Weg hat kaum Blau.
        return r > 170 and b > 75 and r - b < 140
    return min(r, g, b) > SCHWELLE


def mask(bild: QImage, stelle: QRect, gold: bool = False) -> Bitmap:
    """1 für jedes Pixel in Zahlenfarbe, 0 sonst."""
    stelle = stelle.intersected(bild.rect())
    if stelle.isEmpty():
        return []
    teil = bild.copy(stelle).convertToFormat(QImage.Format.Format_RGB32)
    roh = bytes(teil.constBits())                       # im Speicher BGRX
    zeile = teil.bytesPerLine()
    return [[int(_tinte(roh[y * zeile + 4 * x + 2], roh[y * zeile + 4 * x + 1],
                        roh[y * zeile + 4 * x], gold))
             for x in range(teil.width())] for y in range(teil.height())]


def _flecken(m: Bitmap) -> list[list[tuple[int, int]]]:
    """Zusammenhängende Flecken, Nachbarn auch über Eck."""
    hoehe = len(m)
    breite = len(m[0]) if hoehe else 0
    gesehen: set[tuple[int, int]] = set()
    flecken = []
    for y in range(hoehe):
        for x in range(breite):
            if not m[y][x] or (x, y) in gesehen:
                continue
            stapel, punkte = [(x, y)], []
            gesehen.add((x, y))
            while stapel:
                px, py = stapel.pop()
                punkte.append((px, py))
                for nx in (px - 1, px, px + 1):
                    for ny in (py - 1, py, py + 1):
                        if (0 <= nx < breite and 0 <= ny < hoehe and m[ny][nx]
                                and (nx, ny) not in gesehen):
                            gesehen.add((nx, ny))
                            stapel.append((nx, ny))
            flecken.append(punkte)
    return flecken


def glyphs(m: Bitmap, schrift: float) -> list[Bitmap]:
    """Die Zeichen der ersten Zahl von links. ``schrift`` ist die
    Zeilenhöhe; was nicht ungefähr so hoch ist (Punkte, Symbole, Reste der
    Karte) oder breiter als eine Ziffer, zählt nicht. Eine Lücke von fast
    einer Zeilenhöhe beendet die Zahl — dahinter steht bei den Kosten das
    Sulphite-Symbol.

    Steht am linken Rand etwas Hohes angeschnitten, gibt es keine Zahl:
    Am 2026-12-21 lag ein Feld wenige Pixel zu weit rechts, von "68" blieb
    nur die "8" — die gefährlichste Fehllesung, eine verlorene erste
    Ziffer."""
    teile = []
    for fleck in _flecken(m):
        xs = [p[0] for p in fleck]
        ys = [p[1] for p in fleck]
        hoch, breit = max(ys) - min(ys) + 1, max(xs) - min(xs) + 1
        if min(xs) == 0 and hoch >= 0.4 * schrift:
            return []
        if 0.6 * schrift <= hoch <= 1.25 * schrift and breit <= 0.9 * schrift:
            teile.append((min(xs), max(xs), min(ys), max(ys), fleck))
    teile.sort(key=lambda t: t[0])
    zahl = []
    for teil in teile:
        if zahl and teil[0] - zahl[-1][1] > 0.9 * schrift:
            break
        zahl.append(teil)
    zeichen = []
    for x0, x1, y0, y1, fleck in zahl:
        g = [[0] * (x1 - x0 + 1) for _ in range(y1 - y0 + 1)]
        for x, y in fleck:
            g[y - y0][x - x0] = 1
        zeichen.append(g)
    return zeichen


def _vektor(g: Bitmap) -> list[float]:
    """Auf Höhe N gebracht, Seitenverhältnis bleibt, mittig in ein NxN-Feld
    und 3x3 weichgezeichnet: Ein, zwei Pixel Versatz zählen dann kaum. Ohne
    die Mitte landete der Strich einer schmalen "1" je nach Anstrich an
    verschiedenen Stellen, und sie glich eher einer "3"."""
    hoehe, breite = len(g), len(g[0])
    bn = max(1, min(N, round(breite * N / hoehe)))
    links = (N - bn) // 2
    v = [[0.0] * N for _ in range(N)]
    for y in range(N):
        quelle = g[min(hoehe - 1, int((y + .5) * hoehe / N))]
        for x in range(bn):
            v[y][links + x] = quelle[min(breite - 1, int((x + .5) * breite / bn))]
    return [sum(v[yy][xx] for yy in range(max(0, y - 1), min(N, y + 2))
                for xx in range(max(0, x - 1), min(N, x + 2))) / 9
            for y in range(N) for x in range(N)]


def _bits(breite: int, zeilen: tuple[int, ...]) -> Bitmap:
    return [[(z >> (breite - 1 - i)) & 1 for i in range(breite)] for z in zeilen]


@lru_cache(maxsize=1)
def _vorlagen() -> tuple[tuple[str, tuple[float, ...]], ...]:
    return tuple((ziffer, tuple(_vektor(_bits(*muster))))
                 for ziffer, liste in PATTERNS.items() for muster in liste)


def digit(g: Bitmap) -> str | None:
    """Die Ziffer, der ``g`` am nächsten kommt — oder nichts, wenn sie zu
    weit weg ist oder eine zweite Ziffer fast genauso nah."""
    return _digit(tuple(map(tuple, g)))


@lru_cache(maxsize=512)
def _digit(g: tuple[tuple[int, ...], ...]) -> str | None:
    """Gemerkt, weil ein Vergleich 4 ms dauert und das Spiel dieselbe Ziffer
    an derselben Stelle pixelgleich zeichnet: Der Ring liest den Vorrat bei
    jedem Klick und soll sofort verschwinden."""
    v = _vektor(g)
    bester: dict[str, float] = {}
    for ziffer, vorlage in _vorlagen():
        abstand = sum(abs(a - b) for a, b in zip(v, vorlage)) / len(v)
        if abstand < bester.get(ziffer, 9.0):
            bester[ziffer] = abstand
    rang = sorted((abstand, ziffer) for ziffer, abstand in bester.items())
    if rang[0][0] > HOECHSTENS or rang[1][0] - rang[0][0] < VORSPRUNG:
        return None
    return rang[0][1]


def read_number(bild: QImage, stelle: QRect, schrift: float, gold: bool = False) -> int | None:
    """Die Zahl am Anfang von ``stelle``; nichts, sobald eine Ziffer zweifelt."""
    zeichen = glyphs(mask(bild, stelle, gold), schrift)
    ziffern = [digit(g) for g in zeichen]
    if not ziffern or None in ziffern:
        return None
    return int("".join(ziffern))


# Der Vorrat auf der Karte, bei 1440 Bildzeilen: Ziffern sind 12 bis 14
# Pixel hoch, der Schrägstrich 19, zwischen zwei Zeichen liegen höchstens 7
# (in "4.956" steht dort der Punkt). Gemessen an Peters Bildern vom
# 2026-12-24 und 2026-12-26.
_VORRAT_ZEICHEN = 8          # niedriger: Punkt, Reste
_VORRAT_STRICH = 17          # höher: der Schrägstrich
_VORRAT_LUECKE = 11


def read_supply(bild: QImage, faktor: float) -> str | None:
    """"4956" oder "11/12" aus dem Ausschnitt EINER Vorratszeile. Dort steht
    sonst nichts Weißes; was nicht als Zeichen dieser Zahl durchgeht, macht
    sie deshalb ungültig, statt übergangen zu werden wie in ``glyphs``."""
    teile = []
    for fleck in _flecken(mask(bild, bild.rect())):
        xs, ys = [p[0] for p in fleck], [p[1] for p in fleck]
        if max(ys) - min(ys) + 1 >= _VORRAT_ZEICHEN * faktor:
            teile.append((min(xs), max(xs), min(ys), max(ys), fleck))
    teile.sort(key=lambda t: t[0])
    if not teile or teile[0][0] == 0:
        return None                 # am Rand angeschnitten
    if any(b[0] - a[1] > _VORRAT_LUECKE * faktor for a, b in zip(teile, teile[1:])):
        return None
    text = ""
    for x0, x1, y0, y1, fleck in teile:
        if y1 - y0 + 1 > _VORRAT_STRICH * faktor:
            text += "/"
            continue
        g = [[0] * (x1 - x0 + 1) for _ in range(y1 - y0 + 1)]
        for x, y in fleck:
            g[y - y0][x - x0] = 1
        ziffer = digit(g)
        if ziffer is None:
            return None
        text += ziffer
    return text


# Zeilenhöhe der Tooltip-Schrift bei 1440 Bildzeilen. Die Oberfläche des
# Spiels skaliert mit der Bildhöhe.
ZEILE_BEI_1440 = 18


def line_height(bild: QImage) -> float:
    """Aus der Bildhöhe, NICHT aus dem Wortkasten: Den misst die
    Windows-Erkennung je nach Vergrößerung verschieden (2026-12-21: 20,7
    statt 18 px bei 1,5-fach), und die Felder rutschten mit."""
    return ZEILE_BEI_1440 * bild.height() / 1440


def read_tooltip(bild: QImage, tooltip: Tooltip) -> dict[str, int | None]:
    """``node_depth``, ``node_level`` und (nur unbesucht) ``node_cost``.

    Die Abstände zur "Depth:"-Zeile, gemessen bei 2560x1440 an acht
    Tooltips (Zeilenhöhe 18 px): Die Tiefe beginnt 82 px rechts vom Anfang
    der Zeile, das Level 181 px rechts und 39 px tiefer, die Kosten 67 px
    rechts vom Anfang der "Cost:"-Zeile. "Depth:" und "Monster Level:"
    sind grau und fallen durch die Maske — diese Felder beginnen deshalb
    großzügig davor. "Cost:" aber ist gold wie die Zahl, dort muss das
    Feld zwischen Doppelpunkt und Zahl anfangen."""
    d = tooltip.depth
    h = line_height(bild)

    def feld(x: float, y: float, breite: float) -> QRect:
        return QRect(round(x), round(y - 0.3 * h), round(breite * h), round(1.6 * h))

    gelesen: dict[str, int | None] = {
        "node_depth": read_number(bild, feld(d.x + 2 * h, d.y, 7), h),
        "node_level": read_number(bild, feld(d.x + 5 * h, d.y + 2.17 * h, 8.5), h),
    }
    if not tooltip.no_cost:
        c = tooltip.last
        gelesen["node_cost"] = read_number(bild, feld(c.x + 3.4 * h, c.y, 6.7), h, gold=True)
    return gelesen
