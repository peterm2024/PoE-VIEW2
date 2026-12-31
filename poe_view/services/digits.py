"""Eigene Ziffernerkennung für die Zahlen, die das Spiel zeichnet.

Die Windows-Texterkennung (``text_recognition``) ist für Fließtext gebaut
und rät aus dem Zusammenhang. Eine einzelne kurze Zahl gibt ihr wenig zum
Raten: "Monster Level: 77" kam am 2026-12-20 als 97, 97, 77 und gar nicht
an.

Peters Einwand (2026-12-21): "Wir haben einen festen Bereich, die Zahlen
bestehen immer aus dem selben Font, die Position der Zahlen zum Tooltip
Ursprung ändert sich nicht." Wo eine Zahl steht, weiß das Modul, das sie
liest (Delve, Kingsmarch); hier steht, wie aus Pixeln Ziffern werden:

- **Farbe:** weiß (254) oder das Gold der Kosten (231, 180, 119).
  Beschriftungen sind grau (höchstens 127).
- **Zeichen:** zusammenhängende Flecken statt Spalten — "7" und "4"
  greifen ineinander.
- **Vergleich:** mit den Ziffern der Schrift selbst (Fontin SmallCaps und
  Bold, ``digit_patterns``), auf eine feste Höhe gebracht, mittig,
  leicht weichgezeichnet.

Gemessen an 102 Ziffern aus Peters Bildern: 101 richtig, die eine falsche
war ein abgeschnittener Ausschnitt der Messung. Im Tooltip der Mine lag der
Abstand der richtigen Ziffer höchstens bei 0,062, ihr Vorsprung vor der
zweitbesten mindestens bei 0,033 — daran hängen ``HOECHSTENS`` und
``VORSPRUNG``. Zweifelt der Vergleich, liefert er nichts: Lieber keine
Zahl als eine falsche.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import TypeVar

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage

from poe_view.services.digit_patterns import PATTERNS

# Weiß: alle drei Kanäle darüber. Auch die Schwelle, mit der
# ``tools/make_digit_patterns.py`` die Schrift binarisiert.
SCHWELLE = 150
N = 16                       # Kantenlänge des Vergleichsrasters
HOECHSTENS = 0.10            # größter Abstand, der noch als Ziffer gilt
VORSPRUNG = 0.02             # Mindestabstand zur zweitbesten Ziffer

Bitmap = list[list[int]]
T = TypeVar("T")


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


def blobs(m: Bitmap) -> list[list[tuple[int, int]]]:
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
    for fleck in blobs(m):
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


def _vektor(g: Bitmap) -> list[int]:
    """Auf Höhe N gebracht, Seitenverhältnis bleibt, mittig in ein NxN-Feld
    und 3x3 weichgezeichnet (0 bis 9 je Feld): Ein, zwei Pixel Versatz zählen dann kaum. Ohne
    die Mitte landete der Strich einer schmalen "1" je nach Anstrich an
    verschiedenen Stellen, und sie glich eher einer "3"."""
    hoehe, breite = len(g), len(g[0])
    bn = max(1, min(N, round(breite * N / hoehe)))
    links = (N - bn) // 2
    v = [[0] * N for _ in range(N)]
    for y in range(N):
        quelle = g[min(hoehe - 1, int((y + .5) * hoehe / N))]
        for x in range(bn):
            v[y][links + x] = quelle[min(breite - 1, int((x + .5) * breite / bn))]
    return [sum(v[yy][xx] for yy in range(max(0, y - 1), min(N, y + 2))
                for xx in range(max(0, x - 1), min(N, x + 2)))
            for y in range(N) for x in range(N)]


def _bits(breite: int, zeilen: tuple[int, ...]) -> Bitmap:
    return [[(z >> (breite - 1 - i)) & 1 for i in range(breite)] for z in zeilen]


def _strichliste(g: Bitmap) -> int:
    """Je Feld so viele von neun Bits, wie dort Tinte ist. Der Abstand zweier Bilder
    ist dann die Zahl der verschiedenen Bits, und die zählt Python viel
    schneller, als es 256 Felder addiert: 0,3 statt 2,4 ms je Ziffer."""
    zahl = 0
    for wert in _vektor(g):
        zahl = zahl << 9 | (1 << wert) - 1
    return zahl


@lru_cache(maxsize=1)
def _vorlagen() -> tuple[tuple[str, int], ...]:
    return tuple((ziffer, _strichliste(_bits(*muster)))
                 for ziffer, liste in PATTERNS.items() for muster in liste)


def digit(g: Bitmap) -> str | None:
    """Die Ziffer, der ``g`` am nächsten kommt — oder nichts, wenn sie zu
    weit weg ist oder eine zweite Ziffer fast genauso nah."""
    return _digit(tuple(map(tuple, g)))


@lru_cache(maxsize=512)
def _digit(g: tuple[tuple[int, ...], ...]) -> str | None:
    """Gemerkt, weil das Spiel dieselbe Ziffer an derselben Stelle pixelgleich
    zeichnet: Der Ring liest den Vorrat bei jedem Klick und soll sofort
    verschwinden."""
    v = _strichliste(g)
    bester: dict[str, float] = {}
    for ziffer, vorlage in _vorlagen():
        abstand = (v ^ vorlage).bit_count() / (9 * N * N)
        if abstand < bester.get(ziffer, 9.0):
            bester[ziffer] = abstand
    rang = sorted((abstand, ziffer) for ziffer, abstand in bester.items())
    if rang[0][0] > HOECHSTENS or rang[1][0] - rang[0][0] < VORSPRUNG:
        return None
    return rang[0][1]


def read_blob(fleck: list[tuple[int, int]], schmal: int) -> str | None:
    """Die Ziffer, oder mehrere, die sich berühren: getrennt, wo am wenigsten
    Tinte ist, und nur, wenn dann jeder Teil für sich eine Ziffer ist.
    ``schmal``: Weniger Pixel breit ist keine, auch keine 1."""
    x0, y0 = min(p[0] for p in fleck), min(p[1] for p in fleck)
    breit, hoch = max(p[0] for p in fleck) - x0 + 1, max(p[1] for p in fleck) - y0 + 1
    zeichen = [[0] * breit for _ in range(hoch)]
    for x, y in fleck:
        zeichen[y - y0][x - x0] = 1
    if ziffer := digit(zeichen):
        return ziffer
    if breit < .9 * hoch:
        return None
    tinte = [sum(z[x] for z in zeichen) for x in range(breit)]
    schmal = max(schmal, hoch // 4)
    # Alle Stellen, denn auch in der Mitte einer 0 ist wenig Tinte.
    for x in sorted(range(schmal, min(breit - schmal, hoch)), key=tinte.__getitem__):
        links = read_blob([p for p in fleck if p[0] - x0 < x], schmal)
        rechts = read_blob([p for p in fleck if p[0] - x0 > x], schmal) if links else None
        if rechts:
            return links + rechts
    return None


def agreed(abstand: Bitmap, anteile: tuple[float, ...], lesen: Callable[[list], T | None],
           mindestens: int, klein: int, ziffer: int) -> T | None:
    """Was ``lesen`` bei zwei Schwellen gleich liest. ``abstand``: wie weit jedes
    Pixel vom Grund abweicht. Je weniger Bildpunkte das Spiel hat, desto blasser
    ist seine Schrift; die Schwellen sind deshalb Anteile an ihrer kräftigsten
    Stelle, und die muss sich um ``mindestens`` abheben. ``lesen`` bekommt die
    Flecken von links nach rechts, ohne die mit höchstens ``klein`` Pixeln.

    Eine blasse erste Ziffer verschwindet bei den strengen Schwellen ganz, aus 310
    würde 10. Steht bei der weichsten links von allem etwas, das mindestens
    ``ziffer`` Pixel hoch ist, gilt eine Schwelle deshalb nur, wenn sie es auch sieht."""
    alle = sorted(a for zeile in abstand for a in zeile)
    kraeftig = alle[-16 * klein:][0] if alle else 0
    if kraeftig < mindestens:
        return None

    def flecken_bei(anteil: float) -> list[list[tuple[int, int]]]:
        flecken = blobs([[int(a > kraeftig * anteil) for a in zeile] for zeile in abstand])
        return sorted((f for f in flecken if len(f) > klein), key=lambda f: min(p[0] for p in f))

    def anfang(flecken: list[list[tuple[int, int]]]) -> int:
        for f in flecken:
            x, hoch = min(p[0] for p in f), max(p[1] for p in f) - min(p[1] for p in f) + 1
            if x > 0 and ziffer <= hoch <= 2 * ziffer:      # am Rand ist es nur der Untergrund
                return x
        return len(abstand[0])
    links = anfang(flecken_bei(min(anteile))) + ziffer // 3
    gelesen: list[T | None] = []
    for anteil in anteile:
        flecken = flecken_bei(anteil)
        wert = lesen(flecken) if anfang(flecken) <= links else None
        if wert is not None and wert in gelesen:
            return wert
        gelesen.append(wert)
    return None


def read_number(bild: QImage, stelle: QRect, schrift: float, gold: bool = False) -> int | None:
    """Die Zahl am Anfang von ``stelle``; nichts, sobald eine Ziffer zweifelt."""
    zeichen = glyphs(mask(bild, stelle, gold), schrift)
    ziffern = [digit(g) for g in zeichen]
    if not ziffern or None in ziffern:
        return None
    return int("".join(ziffern))
