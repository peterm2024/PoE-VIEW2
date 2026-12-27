"""Das "Workers"-Fenster einer Station lesen (§4.84).

Es öffnet sich, wenn man auf der Karte von Kingsmarch Mine, Schmelze, Feld,
Schiff, Map-Device oder Disenchanting anklickt: links, wer dort arbeitet,
rechts, wer zu haben ist. Peter, 2026-12-27: "Im 'Workers'-Screen bräuchten
wir dann auch ein Overlay."

Symbole und Ziffern sind dieselben wie bei Raulf (``recruits``), nur stehen
sie in Karten, und die Symbole mittig statt links. Welche Station offen ist,
sagt das erste Wort des Titels. Schiffe haben Eigennamen, davon ist nur
"Seavalour" bekannt; ein fremder Titel gilt deshalb als Schiff, wenn dort oder
an erster Stelle der Liste jemand mit Shipping steht (das Spiel sortiert die
passenden Berufe nach oben).

Alle Maße bei 1440 Bildzeilen, das Fenster sitzt in der Mitte des Bilds.
Gemessen an sieben Bildern (2560x1440, 41 Karten): alles richtig.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage

from poe_view.extras.kingsmarch import recruits as r
from poe_view.extras.kingsmarch.output import NOTHING, ORES, UNKNOWN
from poe_view.extras.kingsmarch.recruits import Recruit, Skill
from poe_view.extras.kingsmarch.worker_patterns import (ORE_NAME_PATTERNS, ORE_TITLE_PATTERNS,
                                                             STATION_PATTERNS)
from poe_view.services import delve_digits

MAX_CARDS = 6                   # so viele zeigt jede Liste auf einmal
# Vom Strich zwischen Name und Symbolen aus; der steht im Bild rechts bzw.
# links der Mitte.
_STRICHE = ((False, 191), (True, -225))
_KARTE = (-162, 326, 122)       # linker Rand, Breite, Höhe
_KARTE_0, _KARTE_ABSTAND = 349, 136.75
# Linke Kante eines einzelnen Symbols, in der linken Liste etwas weiter links
# (Peter, 2026-12-27: Dort blieb jeder Rang III ungelesen).
_SYMBOLE_MITTE = {False: 63.0, True: 62.3}
# Jedes sitzt ein wenig anders. Sucht man nur einen Pixel weit, wird aus einem
# verschobenen III eine II, deren Striche sich mit zweien davon decken. Weit
# genug gesucht gewinnt III, aber knapper als sonst.
_WEITE, _RANG_VORSPRUNG = 3, 0.04
_SYMBOLE_BIS = 160              # Ende des Felds
_LOHN = (-104, 90, 68, 28)
# Das Schild steht neben dem Fenster: In der Karte ist kein Platz frei.
_SCHILD = (236, 96)
_SCHILD_RECHTS, _SCHILD_LINKS = 242, -444
# Je Zeile ein Erz, in der Reihenfolge von ``ORES``. Auf der Karte unter "Town
# Resources" am linken Rand (das geschürfte, daneben das noch zu schürfende),
# in der Stadt in der Tabelle hinter dem Fenster.
_VORRAT_X = {"Smelting": 100, "Mining": 222}
_VORRAT_KARTE, _VORRAT_STADT = (639, 673, 707, 741, 774), (647, 700, 753, 806, 859)
_ERZ_AB = {"Smelting": 67, "Mining": 54}        # zweites Wort des Titels
_GESAMT = (140, 292, 110, 28)   # von der Bildmitte: x; y, Breite, Höhe
_TITEL = (-315, -110, 247, 27)  # von der Bildmitte: x von, x bis; y, Höhe
# So viele Felder zu 3 Pixeln reicht das erste Wort; hinter "Mining" beginnt
# schon das Erz. Dasselbe Wort weicht umgerechnet bis 0,19 ab, jedes andere
# mindestens 0,30 ("Seavalour" von "Smelting").
TITLE_COLUMNS = {"Mining": 16}
_TITEL_SPALTEN = 21
_TITEL_HOECHSTENS = 0.24


class Workers(NamedTuple):
    job: str                    # Beruf dieser Station, "" = nicht erkannt
    middle: float               # Mitte des Fensters, in Bildpixeln
    scale: float
    recruits: tuple[Recruit, ...]       # erst die verfügbaren, dann die von hier
    # Je Arbeiter das Erz, an dem er arbeitet oder arbeiten würde
    # (``output.ORES``); leer, wenn es hier keins gibt.
    ores: tuple[int, ...] = ()
    total: int | None = None    # eigene Arbeiter insgesamt ("18/90")

    def _rechteck(self, recruit: Recruit, x: int, y: int, breite: int, hoehe: int) -> QRect:
        f = self.scale
        x += dict(_STRICHE)[recruit.assigned]
        return QRect(round(self.middle + x * f),
                     round((_KARTE_0 + recruit.row * _KARTE_ABSTAND + y) * f),
                     round(breite * f), round(hoehe * f))

    def row_rect(self, recruit: Recruit) -> QRect:
        return self._rechteck(recruit, _KARTE[0], 0, *_KARTE[1:])

    def label_rect(self, recruit: Recruit) -> QRect:
        return self._rechteck(recruit, _SCHILD_LINKS if recruit.assigned else _SCHILD_RECHTS,
                              (_KARTE[2] - _SCHILD[1]) // 2, *_SCHILD)


def _symbole(g: r._Grau, strich: int, y: int, hier: bool) -> tuple[Skill, ...]:
    """Die Symbole stehen mittig, ihre Lage hängt also von ihrer Zahl ab. Es
    gilt die Zahl, bei der alle erkannt sind und daneben nichts mehr steht."""
    for anzahl in (4, 3, 2, 1):
        erstes = strich + _SYMBOLE_MITTE[hier] - (anzahl - 1) / 2 * r._SYMBOL
        davor, *lagen, danach = (round(erstes + i * r._SYMBOL) for i in range(-1, anzahl + 1))
        if any(sum(r.job_vector(g, x, y)) < 3 for x in lagen):
            continue
        if any(strich < x and x + r.JOB_BOX[2] < strich + _SYMBOLE_BIS
               and sum(r.job_vector(g, x, y)) >= 3 for x in (davor, danach)):
            continue
        skills = tuple(r.skill_at(g, x, y, _WEITE, _RANG_VORSPRUNG) for x in lagen)
        if all(s.job for s in skills):
            return skills
    return (Skill("", None),)


def _raster(tinte: Callable[[int, int], bool], x: int, y: int, spalten: int,
            zeilen: int) -> list[float]:
    return [sum(tinte(x + 3 * i + a, y + 3 * j + b) for a in range(3) for b in range(3)) / 9
            for j in range(zeilen) for i in range(spalten)]


def _abstand(v: list[float], muster: str) -> float:
    """0 = gleich, 1 = kein gemeinsames Feld."""
    b = [int(z) / 9 for z in muster]
    return sum(abs(p - q) for p, q in zip(v, b)) / max(sum(v) + sum(b), 1)


def title_start(g: r._Grau, mitte: int) -> int | None:
    von, bis, y, hoehe = _TITEL
    return next((x for x in range(mitte + von, mitte + bis)
                 if sum(g(x, yy) < r._TINTE for yy in range(y, y + hoehe)) >= 3), None)


def title_vector(g: r._Grau, links: int, job: str) -> list[float]:
    """Tinte je 3x3 Pixel am Anfang des Titels."""
    _von, _bis, y, hoehe = _TITEL
    return _raster(lambda xx, yy: g(xx, yy) < r._TINTE, links, y,
                   TITLE_COLUMNS.get(job, _TITEL_SPALTEN), hoehe // 3)


def title_distances(g: r._Grau, mitte: int) -> list[tuple[float, str]]:
    """Leer ohne Titel. Der Anfang des Worts darf um zwei Pixel daneben liegen."""
    links, abstand = title_start(g, mitte), []
    if links is None:
        return []
    for job, muster in STATION_PATTERNS.items():
        for x in range(links - 2, links + 3):
            abstand.append((_abstand(title_vector(g, x, job), muster), job))
    return sorted(abstand)


def _station(g: r._Grau, mitte: int, recruits: list[Recruit]) -> str:
    titel = title_distances(g, mitte)
    if not titel:
        return ""
    if titel[0][0] <= _TITEL_HOECHSTENS:
        return titel[0][1]
    seefahrer = [any(s.job == "Shipping" for s in w.skills) for w in recruits
                 if w.assigned or w.row == 0]
    return "Shipping" if seefahrer and all(seefahrer) else ""


def _vorrat(g: r._Grau, x: int, mitte: int, breite: int, hoehe: int) -> str:
    """Die Ziffern in einem Feld, "?" für jede unlesbare."""
    maske = [[int(g(x + dx, mitte - hoehe // 2 + dy) < r._TINTE) for dx in range(breite)]
             for dy in range(hoehe)]
    text = ""
    for fleck in sorted(delve_digits._flecken(maske), key=lambda f: min(p[0] for p in f)):
        x0, y0 = (min(p[i] for p in fleck) for i in (0, 1))
        w, h = (max(p[i] for p in fleck) - o + 1 for i, o in ((0, x0), (1, y0)))
        if h < 5:
            continue                    # der Tausenderpunkt
        zeichen = [[0] * w for _ in range(h)]
        for px, py in fleck:
            zeichen[py - y0][px - x0] = 1
        text += (delve_digits.digit(zeichen) if w <= 15 and h <= 18 else None) or "?"
    return text


def _vorraete(g: r._Grau, job: str) -> list[bool | None]:
    """Je Erz, ob welches daliegt; ``None`` = nicht zu lesen. Beim Schmied und
    beim Bergmann in der Stadt schaut nur der Anfang jeder Zahl hinter dem
    Fenster hervor, auch der genügt."""
    for zeilen, x, breite in ((_VORRAT_KARTE, _VORRAT_X[job], 100), (_VORRAT_STADT, 828, 23)):
        texte = [_vorrat(g, x, y, breite, 28) for y in zeilen]
        if all(texte) and any(z.isdigit() for text in texte for z in text):
            return [None if text[0] == "?" else text[0] != "0" for text in texte]
    return [None] * len(ORES)


def ore_title_vector(g: r._Grau, links: int, job: str) -> list[float]:
    """Tinte am Anfang des zweiten Worts im Titel; ``links``: Anfang des Titels."""
    _von, _bis, y, _hoehe = _TITEL
    return _raster(lambda xx, yy: g(xx, yy) < r._TINTE, links + _ERZ_AB[job], y, 14, 9)


def ore_name_vector(g: r._Grau, strich: int, oben: int) -> list[float] | None:
    """Der Anfang des Namens im schwarzen Auswahlfeld einer Karte, hell auf
    dunkel. Das Feld gibt es nur beim Schmied und beim Bergmann in der Stadt."""
    if max(g(strich - 40 + dx, oben + 47) for dx in range(0, 90, 10)) > 40:
        return None
    x = next((x for x in range(strich - 114, strich - 90)
              if sum(g(x, y) > 130 for y in range(oben + 48, oben + 72)) >= 2), None)
    return None if x is None else _raster(lambda xx, yy: g(xx, yy) > 130, x, oben + 48, 14, 8)


def _erz_name(vektoren: list[list[float]], muster: dict[int, str]) -> int:
    abstand, nummer = min((_abstand(v, m), nummer) for v in vektoren for nummer, m in muster.items())
    return nummer if abstand <= _TITEL_HOECHSTENS else UNKNOWN


def _an_der_reihe(gewaehlt: int, muster: dict[int, str], da: list[bool | None]) -> int:
    """Gibt es das gewählte Erz nicht mehr, nimmt das Spiel das wertvollste, das
    noch daliegt (Peter, 2026-12-27: "vom Höchsten zum niedrigsten"). Ein nicht
    erkanntes ist eins, von dem wir noch kein Muster haben; führen alle davon
    zum selben, ist auch das bekannt."""
    if not any(d is not False for d in da):
        return NOTHING
    def dran(erz: int) -> int:
        if da[erz] is not False:
            return erz
        rest = next(i for i in reversed(range(len(da))) if da[i] is not False)
        return rest if da[rest] else UNKNOWN
    moeglich = {dran(e) for e in ([gewaehlt] if gewaehlt >= 0 else set(range(len(da))) - set(muster))}
    return moeglich.pop() if len(moeglich) == 1 else UNKNOWN


def _erze(g: r._Grau, mitte: int, job: str, liste: list[Recruit]) -> tuple[int, ...]:
    da, links = _vorraete(g, job), title_start(g, mitte)
    titel = (UNKNOWN if links is None else
             _erz_name([ore_title_vector(g, links + dx, job) for dx in range(-2, 3)],
                       ORE_TITLE_PATTERNS))
    erze = []
    for w in liste:
        name = (ore_name_vector(g, mitte + dict(_STRICHE)[True] - 1,
                                _KARTE_0 + round(w.row * _KARTE_ABSTAND)) if w.assigned else None)
        erze.append(_an_der_reihe(titel, ORE_TITLE_PATTERNS, da) if name is None else
                    _an_der_reihe(_erz_name([name], ORE_NAME_PATTERNS), ORE_NAME_PATTERNS, da))
    return tuple(erze)


def _strich(g: r._Grau, x: int, y: int) -> bool:
    return r._dunkel(g, x, range(y + 5, y + 35, 3)) >= 8


def read_workers(bild: QImage) -> Workers | None:
    """Beide Listen des offenen Workers-Fensters; ``None``, wenn keins da ist."""
    faktor = bild.height() / r.HEIGHT
    if bild.height() != r.HEIGHT:
        bild = bild.scaledToHeight(r.HEIGHT, Qt.TransformationMode.SmoothTransformation)
    g = r._Grau(bild)
    mitte, liste = bild.width() // 2, []
    for hier, abstand in _STRICHE:
        for zeile in range(MAX_CARDS):
            oben = _KARTE_0 + round(zeile * _KARTE_ABSTAND)
            strich = mitte + abstand - 1
            if not any(_strich(g, strich + dx, oben) for dx in (0, 1, -1, 2)):
                break
            x, y, breite, hoehe = _LOHN
            liste.append(Recruit(zeile, _symbole(g, strich, oben - 40, hier), None,
                                 r._zahl(g, strich + x, oben + y, breite, hoehe, True),
                                 own=True, assigned=hier))
    if not any(s.job for w in liste for s in w.skills):
        return None
    station = _station(g, mitte, liste)
    return Workers(station, mitte * faktor, faktor, tuple(liste),
                   _erze(g, mitte, station, liste) if station in _ERZ_AB else (),
                   r._zahl(g, mitte + _GESAMT[0], *_GESAMT[1:], True))
