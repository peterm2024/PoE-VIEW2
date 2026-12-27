"""Raulfs Liste und die eigenen Arbeiter von EINEM Bild lesen (§4.84).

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
der Fensterhöhe. Gemessen an sieben Bildern (2560x1440, 40 Zeilen):
Berufe, Ränge, Kosten und Löhne alle richtig (``tools/make_worker_patterns.py``).

Rechts im selben Fenster stehen die eigenen Arbeiter, mit denselben Maßen,
aber ohne Kosten: Der Strich vor dem Lohn steht dort nur in der unteren
Hälfte der Zeile.
"""

from __future__ import annotations

import math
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
_EIGENE = 756                   # so weit rechts daneben stehen die eigenen
_SYMBOL_X, _SYMBOL = 16, 37.3   # erstes Symbol, Abstand
_MAX_SYMBOLE = 6
_TINTE = 75                     # dunkler: Symbole
_SCHWELLEN = (75, 95)           # für die Zahlen: streng, weich
_EINS_HOECHSTENS = 12           # Zeilen; eine höhere "1" ist eine blasse 3 (13 Zeilen)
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
# Rang V erkennt man am goldenen Ring um das Symbol, nicht an der Zahl: Das "V"
# steht je Beruf woanders, und am Schiff las sich der Rumpf daneben als das
# "I" von "IV". Punkte auf dem Ring ohne die Ecke mit der Zahl; golden (Rot
# weit über Blau) sind bei V mindestens 12 der 21, sonst höchstens 7.
_RING = tuple((19.3 + 15.5 * math.cos(k * math.pi / 16), 60 + 15.5 * math.sin(k * math.pi / 16))
              for k in range(11, 32))
_RING_MINDESTENS, _GOLDEN = 10, 90


class Skill(NamedTuple):
    job: str                    # "" = Symbol nicht erkannt
    rank: int | None            # 1–5


class Recruit(NamedTuple):
    row: int                    # 0 = oberste Zeile
    skills: tuple[Skill, ...]
    cost: int | None
    wage: int | None
    own: bool = False           # schon angeheuert, aus der rechten Liste
    assigned: bool = False      # arbeitet an der offenen Station (``workers``)

    @property
    def complete(self) -> bool:
        return self.wage is not None and all(s.job and s.rank for s in self.skills)


class Sheet(NamedTuple):
    """Was gelesen wurde und wo die Listen im Bild liegen (in dessen Pixeln)."""

    left: float | None          # Raulfs Liste; ohne Angebot leer
    own_left: float | None      # die eigenen Arbeiter
    scale: float
    recruits: tuple[Recruit, ...]       # erst Raulfs, dann die eigenen
    total: int | None = None    # eigene Arbeiter insgesamt, laut Spiel

    def row_rect(self, recruit: Recruit) -> QRect:
        f = self.scale
        links = self.own_left if recruit.own else self.left
        return QRect(round(links), round((_ZEILE_0 + recruit.row * _ZEILE) * f),
                     round(_BREIT * f), round(83 * f))

    def label_rect(self, recruit: Recruit) -> QRect:
        """Frei ist die Zeile zwischen dem dritten Symbol und den Kosten, bei
        den eigenen bis zu dem Wort, was sie gerade tun ("Idling")."""
        zeile = self.row_rect(recruit)
        return QRect(zeile.left() + round(zeile.width() * 0.30),
                     zeile.top() + round(zeile.height() * 0.06),
                     round(zeile.width() * (0.30 if recruit.own else 0.415)),
                     round(zeile.height() * 0.88))


class _Grau:
    """Graustufen eines Bilds; außerhalb ist es hell. Dazu die Farbe, soweit
    sie gebraucht wird."""

    def __init__(self, bild: QImage) -> None:
        grau = bild.convertToFormat(QImage.Format.Format_Grayscale8)
        self.breite, self.hoehe = grau.width(), grau.height()
        self._zeile = grau.bytesPerLine()
        self._roh = bytes(grau.constBits())
        farbig = bild.convertToFormat(QImage.Format.Format_RGB888)
        self._farbzeile, self._farben = farbig.bytesPerLine(), bytes(farbig.constBits())

    def __call__(self, x: int, y: int) -> int:
        if 0 <= x < self.breite and 0 <= y < self.hoehe:
            return self._roh[y * self._zeile + x]
        return 255

    def golden(self, x: int, y: int) -> bool:
        if not (0 <= x < self.breite and 0 <= y < self.hoehe):
            return False
        i = y * self._farbzeile + 3 * x
        return self._farben[i] - self._farben[i + 2] > _GOLDEN


def _oben(zeile: int) -> int:
    return _ZEILE_0 + round(zeile * _ZEILE)


def _dunkel(g: _Grau, x: int, zeilen: range) -> int:
    """In so vielen der Bildzeilen steht bei ``x`` ein dünner Strich: dunkel,
    dicht daneben Papier (drei Pixel; ab dem vierten beginnt schon das "C"
    von "Cost:")."""
    return sum(g(x, y) + 18 < min(g(x - 3, y), g(x + 3, y)) for y in zeilen)


def _strich(g: _Grau, x: int, y: int) -> bool:
    """Ob bei ``x`` in der Zeile ab ``y`` der Strich vor den Kosten steht."""
    return _dunkel(g, x, range(y + 6, y + 62, 5)) >= 11


def _halber_strich(g: _Grau, x: int, y: int) -> bool:
    """Der Strich vor dem Lohn eines eigenen Arbeiters: nur unter dem Namen."""
    return _dunkel(g, x, range(y + 44, y + 74, 3)) >= 8 and not _strich(g, x, y)


def _links(g: _Grau, eigene: bool = False, ab_x: int = 0) -> int | None:
    """Der linke Rand der Liste, gemessen am Strich vor den Kosten: Der Rand
    selbst leuchtet hell, sobald die Maus auf der Zeile steht. Gesucht in der
    Waagerechten, weil das Fenster bei offenem Inventar nach links rücken
    dürfte wie die Karte im Delve; in der Senkrechten steht es fest. Einen
    Strich gibt es auch anderswo, eine lesbare Zeile dahinter nicht."""
    strich, ab = (_halber_strich, 44) if eigene else (_strich, 6)
    bis_x = ab_x + 11 if ab_x else g.breite - _BREIT
    for x in range(ab_x + _TRENNER, bis_x + _TRENNER):
        if strich(g, x, _ZEILE_0):
            x = min(x, x + 1, key=lambda i: sum(
                g(i, y) for y in range(_ZEILE_0 + ab, _ZEILE_0 + 62, 5)))
            zeile = _zeile(g, x - _TRENNER, 0, eigene)
            symbol = any(s.job for s in zeile.skills)
            if (symbol and (zeile.wage or ab_x)) if eigene else (zeile.cost or symbol):
                return x - _TRENNER
    return None


def _zahl(g: _Grau, x: int, y: int, breite: int, hoehe: int, lohn: bool) -> int | None:
    """Die Zahl in einem Feld, sonst nichts. Bei anderen Auflösungen als 1440
    Zeilen ist die Schrift umgerechnet und weicher, deshalb mehrere Schwellen.
    Widersprechen sie sich, gilt keine: Aus einer blassen 3 wurde sonst eine 1.
    """
    zahlen = {_zahl_bei(g, QRect(x, y, breite, hoehe), s, lohn) for s in _SCHWELLEN} - {None}
    return zahlen.pop() if len(zahlen) == 1 else None


def _zahl_bei(g: _Grau, feld: QRect, schwelle: int, lohn: bool) -> int | None:
    """Der Tausenderpunkt ist niedriger als eine Ziffer und fällt heraus.
    Alles andere muss passen, sonst gilt die Zahl nicht: Ein Lohn endet mit
    "/", Kosten enden dicht vor dem Gold. Ohne das wurde aus 3.842, dessen
    letzte Ziffern sich berührten, eine 3. Und der Strich ist schmal: Breiter
    hängt eine Ziffer daran, aus 581 wurde 58."""
    maske = [[int(g(xx, yy) < schwelle) for xx in range(feld.left(), feld.right() + 1)]
             for yy in range(feld.top(), feld.bottom() + 1)]
    teile, reste = [], []
    for fleck in delve_digits._flecken(maske):
        xs, ys = [p[0] for p in fleck], [p[1] for p in fleck]
        hoch = max(ys) - min(ys) + 1
        if hoch >= 8:
            teile.append((min(xs), max(xs), min(ys), max(ys), fleck))
        elif hoch >= 5 and min(xs) < _GOLD_AB - 10:
            reste.append(min(xs))       # Bruchstück einer Ziffer, oder schon Gold
    text, ende, strich = "", 0, False
    for x0, x1, y0, y1, fleck in sorted(teile, key=lambda t: t[0]):
        if text and lohn and y1 - y0 + 1 > 16 and x1 - x0 + 1 <= 7:
            strich = all(x > x0 for x in reste)
            break
        if not lohn and x0 >= _GOLD_AB:
            break
        if y1 - y0 + 1 > 16 or x1 - x0 + 1 > 15 or x0 == 0 or (text and x0 - ende > 9):
            return None
        zeichen = [[0] * (x1 - x0 + 1) for _ in range(y1 - y0 + 1)]
        for px, py in fleck:
            zeichen[py - y0][px - x0] = 1
        ziffer = delve_digits.digit(zeichen)
        if ziffer is None or (ziffer == "1" and y1 - y0 + 1 > _EINS_HOECHSTENS):
            return None
        text, ende = text + ziffer, x1
    fertig = strich if lohn else ende >= _GOLD_AB - 14 and not reste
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


def _umgebung(x: int, y: int, weite: int = 1):
    return ((x + dx, y + dy) for dx in range(-weite, weite + 1) for dy in (-1, 0, 1))


def job_distances(g: _Grau, x: int, y: int, weite: int = 1) -> list[tuple[float, str]]:
    abstand = {job: 9.0 for job in JOB_PATTERNS}
    for px, py in _umgebung(x, y, weite):
        v = job_vector(g, px, py)
        for job, muster in JOB_PATTERNS.items():
            b = [int(z) / 9 for z in muster]
            # Bezogen auf die Tinte: Die Schaufel ist dünn, die Spitzhacke
            # nicht, und 0 heißt gleich, 1 ohne gemeinsames Feld.
            d = sum(abs(p - q) for p, q in zip(v, b)) / max(sum(v) + sum(b), 1)
            abstand[job] = min(abstand[job], d)
    return sorted((d, job) for job, d in abstand.items())


def rank_scores(g: _Grau, x: int, y: int, weite: int = 1) -> list[tuple[float, int]]:
    wert = {rang: -1.0 for rang in RANK_PATTERNS}
    for px, py in _umgebung(x, y, weite):
        v = rank_vector(g, px, py)
        for rang, muster in RANK_PATTERNS.items():
            wert[rang] = max(wert[rang], _gleichlauf(v, list(muster)))
    return sorted(((w, rang) for rang, w in wert.items()), reverse=True)


def _ring(g: _Grau, x: int, y: int) -> bool:
    return any(sum(g.golden(round(px + rx), round(py + ry)) for rx, ry in _RING)
               >= _RING_MINDESTENS for px, py in _umgebung(x, y))


def _rang(g: _Grau, x: int, y: int, weite: int, vorsprung: float) -> int | None:
    if _ring(g, x, y):
        return 5
    (bester, rang), (zweiter, _rang2), *_rest = rank_scores(g, x, y, weite)
    return rang if bester >= _RANG_MINDESTENS and bester - zweiter >= vorsprung else None


def _beruf(g: _Grau, x: int, y: int, weite: int) -> str:
    jobs = job_distances(g, x, y, weite)
    return (jobs[0][1] if jobs[0][0] <= _JOB_HOECHSTENS
            and jobs[1][0] - jobs[0][0] >= _JOB_VORSPRUNG else "")


def skill_at(g: _Grau, x: int, y: int, weite: int = 1, vorsprung: float = _RANG_VORSPRUNG) -> Skill:
    """``weite``: So viele Pixel neben ``x`` wird die Zahl gesucht, der Beruf nur,
    wenn er an seinem Platz unklar bleibt. Für den Ring gilt das nicht: Der
    Schein von IV sieht verschoben aus wie der Ring von V."""
    job = _beruf(g, x, y, 1) or (weite > 1 and _beruf(g, x, y, weite)) or ""
    return Skill(job, _rang(g, x, y, weite, vorsprung))


def _skills(g: _Grau, x: int, y: int) -> tuple[Skill, ...]:
    gefunden = []
    for i in range(_MAX_SYMBOLE):
        sx = x + _SYMBOL_X + round(i * _SYMBOL)
        if sum(job_vector(g, sx, y)) < 3:
            break                               # leeres Papier
        gefunden.append(skill_at(g, sx, y))
    return tuple(gefunden)


def _zeile(g: _Grau, links: int, zeile: int, eigene: bool = False) -> Recruit:
    y = _oben(zeile)
    kosten = None if eigene else _zahl(g, links + _KOSTEN[0], y + _KOSTEN[1], *_KOSTEN[2:], False)
    return Recruit(zeile, _skills(g, links, y), kosten,
                   _zahl(g, links + _LOHN[0], y + _LOHN[1], *_LOHN[2:], True), eigene)


def _anzahl(bild: QImage, eigene_links: int) -> int | None:
    """Wie viele Arbeiter man hat, über der eigenen Liste ("18/90"). Die
    Schrift ist dort größer als bei den Löhnen und wird darauf verkleinert."""
    feld = bild.copy(eigene_links + 258, 343, 80, 26).scaled(
        64, 21, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return _zahl(_Grau(feld), 0, 0, feld.width(), feld.height(), True)


def read_recruits(bild: QImage) -> Sheet | None:
    """Beide Listen auf dem Bild des ganzen Spielfensters; ``None``, wenn das
    Recruitment-Fenster nicht zu finden ist."""
    faktor = bild.height() / HEIGHT
    if bild.height() != HEIGHT:
        bild = bild.scaledToHeight(HEIGHT, Qt.TransformationMode.SmoothTransformation)
    g = _Grau(bild)
    links, lagen, liste = None, [], []
    for eigene, strich in ((False, _strich), (True, _halber_strich)):
        links = _links(g, eigene, 0 if links is None else links + _EIGENE - 5)
        lagen.append(None if links is None else links * faktor)
        for zeile in range(MAX_ROWS if links is not None else 0):
            if not strich(g, links + _TRENNER, _oben(zeile)):
                break
            liste.append(_zeile(g, links, zeile, eigene))
    if not liste:
        return None
    return Sheet(*lagen, faktor, tuple(liste),
                 None if lagen[1] is None else _anzahl(bild, links))


def work_price(wage: int, rank: int) -> float:
    """Gold für so viel Arbeit, wie ein Arbeiter mit Rang I je Stunde schafft."""
    return wage / WORK[rank - 1]
