"""Raulfs Liste der Arbeiter von EINEM Bild des Spiels lesen (§4.84).

Peter, 2026-12-21: "für Kingsmarch benötige ich unbedingt ein Tool". Die
API kennt Kingsmarch nicht, also derselbe Weg wie beim Delve-Ring und mit
denselben Regeln (§delve_ocr): ein Tastendruck, ein Bild, das Bild bleibt
auf dem Rechner, und Lesen löst nie eine Eingabe ans Spiel aus.

Die Texterkennung von Windows ist hier nicht nötig: Das Fenster hängt
immer an derselben Stelle, die Zahlen sind dieselbe Schrift wie im Delve
(§delve_digits), und Berufe und Ränge sind kleine Zeichnungen, die sich
nur vergleichen lassen. Die Namen (Handschrift) werden nicht gelesen, das
Ergebnis steht ja neben ihrer Zeile.

Alle Maße gelten für 1440 Bildzeilen; PoE skaliert seine Oberfläche mit
der Fensterhöhe. Gemessen an fünf Bildern (2560x1440, 26 Zeilen, 55
Symbole): Berufe, Ränge, Kosten und Löhne alle richtig. **Rang V war nur
einmal dabei**, an einer Spitzhacke (``tools/make_worker_patterns.py``).
"""

from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage

from poe_view.extras.kingsmarch.worker_patterns import JOB_PATTERNS, RANK_PATTERNS
from poe_view.services import delve_digits

JOBS = ("Mining", "Smelting", "Farming", "Shipping", "Disenchanting", "Mapping")
RANKS = ("I", "II", "III", "IV", "V")
# Arbeit je Stunde im Vergleich zu Rang I. poewiki.net nennt die Werte "true
# for farmers and disenchanters". Beim Schmelzen passt Rang IV: 367 Verisium
# je Stunde sind 2,72 mal die 135 eines Bergarbeiters mit Rang I (Peters
# Bilder, 2026-12-21 und 2026-12-27). Für die übrigen eine Annahme; bei
# Shipping und Mapping zählt der Rang nicht als Tempo, sondern gegen das
# Risiko.
WORK = (1.0, 1.5, 2.05, 2.72, 3.5)

HEIGHT = 1440
MAX_ROWS = 7                    # poewiki.net: "maximum listings" 7
_ZEILE_0, _ZEILE = 390, 97.25   # Oberkante der ersten Zeile, Abstand
_BREIT, _TRENNER = 583, 423     # Zeile; Strich zwischen Berufen und Kosten
_KOSTEN = (485, 8, 66, 26)      # von links oben der Zeile: x, y, Breite, Höhe
_LOHN = (485, 46, 66, 28)
_SYMBOL_X, _SYMBOL = 16, 37.3   # erstes Symbol, Abstand
_MAX_SYMBOLE = 6
_TINTE = 75                     # dunkler: Symbole
_SCHWELLEN = (75, 95)           # für die Zahlen, in dieser Reihenfolge
_GOLD_AB = 62                   # im Feld der Kosten beginnt hier das Gold-Symbol
# Der Kasten eines Symbols, in N x N Felder zu je 3 Pixeln, und die Ecke
# unten rechts, in der der Rang steht (gehört nicht zum Symbol).
JOB_BOX, JOB_N = (1, 42, 36, 36), 12
RANK_BOX = (22, 64, 13, 7)
# Ab Rang III leuchtet es hinter dem Symbol, bei V steht ein Ring darum: Bis
# 0,20 vom Mittel der anderen Ränge weicht es ab, der nächste falsche Beruf
# liegt immer mindestens 0,09 dahinter (55 Symbole).
_JOB_HOECHSTENS, _JOB_VORSPRUNG = 0.25, 0.05
_RANG_MINDESTENS, _RANG_VORSPRUNG = 0.65, 0.12


class Skill(NamedTuple):
    job: str                    # "" = Symbol nicht erkannt
    rank: int | None            # 1–5


class Recruit(NamedTuple):
    row: int                    # 0 = oberste Zeile
    skills: tuple[Skill, ...]
    cost: int | None
    wage: int | None

    @property
    def complete(self) -> bool:
        return self.wage is not None and all(s.job and s.rank for s in self.skills)


class Sheet(NamedTuple):
    """Was gelesen wurde und wo die Liste im Bild liegt (in dessen Pixeln)."""

    left: float
    scale: float
    recruits: tuple[Recruit, ...]

    def row_rect(self, row: int) -> QRect:
        f = self.scale
        return QRect(round(self.left), round((_ZEILE_0 + row * _ZEILE) * f),
                     round(_BREIT * f), round(83 * f))


class _Grau:
    """Graustufen eines Bilds; außerhalb ist es hell."""

    def __init__(self, bild: QImage) -> None:
        grau = bild.convertToFormat(QImage.Format.Format_Grayscale8)
        self.breite, self.hoehe = grau.width(), grau.height()
        self._zeile = grau.bytesPerLine()
        self._roh = bytes(grau.constBits())

    def __call__(self, x: int, y: int) -> int:
        if 0 <= x < self.breite and 0 <= y < self.hoehe:
            return self._roh[y * self._zeile + x]
        return 255


def _oben(zeile: int) -> int:
    return _ZEILE_0 + round(zeile * _ZEILE)


def _strich(g: _Grau, x: int, y: int) -> bool:
    """Ob bei ``x`` in der Zeile ab ``y`` der Strich vor den Kosten steht:
    durchgehend dunkel, dicht daneben Papier (drei Pixel; ab dem vierten
    beginnt schon das "C" von "Cost:")."""
    return sum(g(x, yy) + 18 < min(g(x - 3, yy), g(x + 3, yy))
               for yy in range(y + 6, y + 62, 5)) >= 11


def _links(g: _Grau) -> int | None:
    """Der linke Rand der Liste, gemessen am Strich vor den Kosten: Der Rand
    selbst leuchtet hell, sobald die Maus auf der Zeile steht. Gesucht in der
    Waagerechten, weil das Fenster bei offenem Inventar nach links rücken
    dürfte wie die Karte im Delve; in der Senkrechten steht es fest. Einen
    Strich gibt es auch anderswo, eine lesbare Zeile dahinter nicht."""
    for x in range(_TRENNER, g.breite - _BREIT + _TRENNER):
        if _strich(g, x, _ZEILE_0):
            x = min(x, x + 1, key=lambda i: sum(
                g(i, y) for y in range(_ZEILE_0 + 6, _ZEILE_0 + 62, 5)))
            zeile = _zeile(g, x - _TRENNER, 0)
            if zeile.wage or zeile.cost or any(s.job for s in zeile.skills):
                return x - _TRENNER
    return None


def _zahl(g: _Grau, x: int, y: int, breite: int, hoehe: int, lohn: bool) -> int | None:
    """Die Zahl in einem Feld, sonst nichts. Bei anderen Auflösungen als 1440
    Zeilen ist die Schrift umgerechnet und weicher, deshalb mehrere Schwellen."""
    for schwelle in _SCHWELLEN:
        zahl = _zahl_bei(g, QRect(x, y, breite, hoehe), schwelle, lohn)
        if zahl is not None:
            return zahl
    return None


def _zahl_bei(g: _Grau, feld: QRect, schwelle: int, lohn: bool) -> int | None:
    """Der Tausenderpunkt ist niedriger als eine Ziffer und fällt heraus.
    Alles andere muss passen, sonst gilt die Zahl nicht: Ein Lohn endet mit
    "/", Kosten enden dicht vor dem Gold. Ohne das wurde aus 3.842, dessen
    letzte Ziffern sich berührten, eine 3."""
    maske = [[int(g(xx, yy) < schwelle) for xx in range(feld.left(), feld.right() + 1)]
             for yy in range(feld.top(), feld.bottom() + 1)]
    teile = []
    for fleck in delve_digits._flecken(maske):
        xs, ys = [p[0] for p in fleck], [p[1] for p in fleck]
        hoch = max(ys) - min(ys) + 1
        if hoch >= 8:
            teile.append((min(xs), max(xs), min(ys), max(ys), fleck))
        elif hoch >= 5 and min(xs) < _GOLD_AB - 10:
            return None                 # Bruchstück einer Ziffer
    text, ende, strich = "", 0, False
    for x0, x1, y0, y1, fleck in sorted(teile, key=lambda t: t[0]):
        if text and lohn and y1 - y0 + 1 > 16 and x1 - x0 + 1 <= 12:
            strich = True
            break
        if not lohn and x0 >= _GOLD_AB:
            break
        if y1 - y0 + 1 > 16 or x1 - x0 + 1 > 15 or x0 == 0 or (text and x0 - ende > 9):
            return None
        zeichen = [[0] * (x1 - x0 + 1) for _ in range(y1 - y0 + 1)]
        for px, py in fleck:
            zeichen[py - y0][px - x0] = 1
        ziffer = delve_digits.digit(zeichen)
        if ziffer is None:
            return None
        text, ende = text + ziffer, x1
    fertig = strich if lohn else ende >= _GOLD_AB - 14
    return int(text) if text and fertig else None


def job_vector(g: _Grau, x: int, y: int) -> list[float]:
    """Anteil Tinte je Feld des Symbolkastens, ohne die Ecke mit dem Rang."""
    bx, by, breite, _h = JOB_BOX
    k = breite // JOB_N
    werte = []
    for j in range(JOB_N):
        for i in range(JOB_N):
            if i >= 7 and j >= 6:
                continue
            werte.append(sum(g(x + bx + i * k + a, y + by + j * k + b) < _TINTE
                             for a in range(k) for b in range(k)) / (k * k))
    return werte


def rank_vector(g: _Grau, x: int, y: int) -> list[float]:
    bx, by, breite, hoehe = RANK_BOX
    return [float(g(x + bx + i, y + by + j)) for j in range(hoehe) for i in range(breite)]


def _gleichlauf(a: list[float], b: list[float]) -> float:
    """Normierte Korrelation, 1 = gleiches Muster. Hell und dunkel des
    Untergrunds spielen so keine Rolle: Hinter Rang IV leuchtet es golden."""
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    oben = sum((p - ma) * (q - mb) for p, q in zip(a, b))
    unten = (sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b)) ** 0.5
    return oben / unten if unten else 0.0


def _umgebung(x: int, y: int):
    return ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))


def job_distances(g: _Grau, x: int, y: int) -> list[tuple[float, str]]:
    abstand = {job: 9.0 for job in JOB_PATTERNS}
    for px, py in _umgebung(x, y):
        v = job_vector(g, px, py)
        for job, muster in JOB_PATTERNS.items():
            b = [int(z) / 9 for z in muster]
            # Bezogen auf die Tinte: Die Schaufel ist dünn, die Spitzhacke
            # nicht, und 0 heißt gleich, 1 ohne gemeinsames Feld.
            d = sum(abs(p - q) for p, q in zip(v, b)) / max(sum(v) + sum(b), 1)
            abstand[job] = min(abstand[job], d)
    return sorted((d, job) for job, d in abstand.items())


def rank_scores(g: _Grau, x: int, y: int) -> list[tuple[float, int]]:
    wert = {rang: -1.0 for rang in RANK_PATTERNS}
    for px, py in _umgebung(x, y):
        v = rank_vector(g, px, py)
        for rang, muster in RANK_PATTERNS.items():
            wert[rang] = max(wert[rang], _gleichlauf(v, list(muster)))
    return sorted(((w, rang) for rang, w in wert.items()), reverse=True)


def _skills(g: _Grau, x: int, y: int) -> tuple[Skill, ...]:
    gefunden = []
    for i in range(_MAX_SYMBOLE):
        sx = x + _SYMBOL_X + round(i * _SYMBOL)
        if sum(job_vector(g, sx, y)) < 3:
            break                               # leeres Papier
        jobs, raenge = job_distances(g, sx, y), rank_scores(g, sx, y)
        job = (jobs[0][1] if jobs[0][0] <= _JOB_HOECHSTENS
               and jobs[1][0] - jobs[0][0] >= _JOB_VORSPRUNG else "")
        rang = (raenge[0][1] if raenge[0][0] >= _RANG_MINDESTENS
                and raenge[0][0] - raenge[1][0] >= _RANG_VORSPRUNG else None)
        gefunden.append(Skill(job, rang))
    return tuple(gefunden)


def _zeile(g: _Grau, links: int, zeile: int) -> Recruit:
    y = _oben(zeile)
    return Recruit(zeile, _skills(g, links, y),
                   _zahl(g, links + _KOSTEN[0], y + _KOSTEN[1], *_KOSTEN[2:], False),
                   _zahl(g, links + _LOHN[0], y + _LOHN[1], *_LOHN[2:], True))


def read_recruits(bild: QImage) -> Sheet | None:
    """Die Liste auf dem Bild des ganzen Spielfensters; ``None``, wenn das
    Recruitment-Fenster nicht zu finden ist."""
    faktor = bild.height() / HEIGHT
    if bild.height() != HEIGHT:
        bild = bild.scaledToHeight(HEIGHT, Qt.TransformationMode.SmoothTransformation)
    g = _Grau(bild)
    links = _links(g)
    if links is None:
        return None
    liste = []
    for zeile in range(MAX_ROWS):
        if not _strich(g, links + _TRENNER, _oben(zeile)):
            break
        liste.append(_zeile(g, links, zeile))
    return Sheet(links * faktor, faktor, tuple(liste))


def work_price(wage: int, rank: int) -> float:
    """Gold für so viel Arbeit, wie ein Arbeiter mit Rang I je Stunde schafft."""
    return wage / WORK[rank - 1]
