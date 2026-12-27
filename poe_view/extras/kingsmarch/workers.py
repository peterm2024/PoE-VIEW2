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

from typing import NamedTuple

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage

from poe_view.extras.kingsmarch import recruits as r
from poe_view.extras.kingsmarch.recruits import Recruit, Skill
from poe_view.extras.kingsmarch.worker_patterns import STATION_PATTERNS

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
_SCHILD = (236, 78)
_SCHILD_RECHTS, _SCHILD_LINKS = 242, -444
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


def title_start(g: r._Grau, mitte: int) -> int | None:
    von, bis, y, hoehe = _TITEL
    return next((x for x in range(mitte + von, mitte + bis)
                 if sum(g(x, yy) < r._TINTE for yy in range(y, y + hoehe)) >= 3), None)


def title_vector(g: r._Grau, links: int, job: str) -> list[float]:
    """Tinte je 3x3 Pixel am Anfang des Titels."""
    _von, _bis, y, hoehe = _TITEL
    return [sum(g(links + 3 * i + a, y + 3 * j + b) < r._TINTE
                for a in range(3) for b in range(3)) / 9
            for j in range(hoehe // 3) for i in range(TITLE_COLUMNS.get(job, _TITEL_SPALTEN))]


def title_distances(g: r._Grau, mitte: int) -> list[tuple[float, str]]:
    """Leer ohne Titel. Der Anfang des Worts darf um zwei Pixel daneben liegen."""
    links, abstand = title_start(g, mitte), []
    if links is None:
        return []
    for job, muster in STATION_PATTERNS.items():
        b = [int(z) / 9 for z in muster]
        for x in range(links - 2, links + 3):
            v = title_vector(g, x, job)
            abstand.append((sum(abs(p - q) for p, q in zip(v, b)) / max(sum(v) + sum(b), 1), job))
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
    return Workers(_station(g, mitte, liste), mitte * faktor, faktor, tuple(liste))
