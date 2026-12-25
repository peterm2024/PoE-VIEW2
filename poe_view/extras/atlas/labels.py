"""Wo die Namen im Atlas-Bild stehen, damit sie sich nicht überdecken
(§4.80). Peter, 2026-12-25: "Teilweise ist die Beschriftung auch
überlappend".

Ohne Qt: Wer zeichnet, gibt die Textbreite herein. Je Name gibt es mehrere
Plätze rund um den Knoten, ein- oder zweizeilig. Gewählt wird der billigste:
Andere Namen und Knoten zu überdecken ist teuer, eine Linie billig, und
unter dem Knoten steht ein Name am liebsten. Danach darf jeder Name so
lange umziehen, bis keiner mehr etwas gewinnt.

Gleichnamige Nachbarn (Syndicate Hideout ×4, Forgotten Shrine ×3) teilen
sich einen Namen.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import NamedTuple

Box = tuple[float, float, float, float]             # links, oben, rechts, unten
Line = tuple[tuple[float, float], tuple[float, float]]


class Mark(NamedTuple):
    """Ein Knoten: Mitte, Radius, Name und Art. Name "" = unbeschriftet, aber im Weg."""
    x: float
    y: float
    radius: float
    name: str
    kind: str


class Label(NamedTuple):
    marks: tuple[int, ...]      # welche Knoten er benennt
    lines: tuple[str, ...]
    box: Box
    leader: Line | None         # steht abseits: Strich vom Knoten zum Namen


# Gleichnamige Knoten bis zu diesem Abstand teilen sich einen Namen.
_GRUPPE = 60
_LUFT = 1.5                     # Abstand eines Namens zum eigenen Knoten
_LUFT_FREMD = 4                 # und zu fremden, sonst liest er sich als deren Name
# Zwischen zwei Namen; nebeneinander mehr, sonst werden sie zu einem
# ("Dungeon Sepulchre").
_LUFT_NAMEN = (9, 1)
_ABSEITS = (14, 28, 44)         # Abstände der Plätze mit Strich
_KOSTEN_NAME, _KOSTEN_KNOTEN, _KOSTEN_LINIE = 1000.0, 600.0, 0.25
_KOSTEN_STRICH, _KOSTEN_ZWEIZEILIG = 8.0, 0.7
_RUNDEN = 12


def groups(marks: list[Mark]) -> list[tuple[int, ...]]:
    """Die beschrifteten Knoten, gleichnamige Nachbarn zusammen."""
    ergebnis: list[list[int]] = []
    for i, m in enumerate(marks):
        if not m.name:
            continue
        for gruppe in ergebnis:
            if marks[gruppe[0]].name == m.name and any(
                    math.hypot(marks[j].x - m.x, marks[j].y - m.y) <= _GRUPPE for j in gruppe):
                gruppe.append(i)
                break
        else:
            ergebnis.append([i])
    return [tuple(g) for g in ergebnis]


def wrapped(text: str) -> tuple[str, str] | None:
    """In zwei möglichst gleich lange Zeilen; ``None`` bei einem Wort oder
    kurzem Text."""
    woerter = text.split(" ")
    if len(woerter) < 2 or len(text) < 12:
        return None
    k = min(range(1, len(woerter)),
            key=lambda k: max(len(" ".join(woerter[:k])), len(" ".join(woerter[k:]))))
    return " ".join(woerter[:k]), " ".join(woerter[k:])


def overlap(a: Box, b: Box) -> float:
    """Gemeinsame Fläche."""
    return (max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
            * max(0.0, min(a[3], b[3]) - max(a[1], b[1])))


def inside_length(box: Box, a: tuple[float, float], b: tuple[float, float]) -> float:
    """Wie viel der Strecke a–b im Kasten liegt (Liang-Barsky)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    von, bis = 0.0, 1.0
    for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]),
                 (-dy, a[1] - box[1]), (dy, box[3] - a[1])):
        if p == 0:
            if q < 0:
                return 0.0
        elif p < 0:
            von = max(von, q / p)
        else:
            bis = min(bis, q / p)
    return max(0.0, bis - von) * math.hypot(dx, dy)


def _plaetze(rahmen: Box, w: float, h: float):
    """(Kasten, Kosten, mit Strich) rund um den Knoten oder die Gruppe."""
    l, o, r, u = rahmen
    mx, my = (l + r) / 2, (o + u) / 2
    for x, y, kosten in (
            (mx - w / 2, u, 0.0), (mx - w / 2, o - h, 1.0),
            (r + 2, my - h / 2, 1.5), (l - 2 - w, my - h / 2, 1.5),
            (mx - w * 0.25, u, 1.2), (mx - w * 0.75, u, 1.2),
            (mx - w * 0.25, o - h, 2.0), (mx - w * 0.75, o - h, 2.0),
            (r - 2, u - 3, 2.2), (l + 2 - w, u - 3, 2.2),
            (r - 2, o - h + 3, 2.6), (l + 2 - w, o - h + 3, 2.6)):
        yield (x, y, x + w, y + h), kosten, False
    for abstand in _ABSEITS:
        for grad in range(0, 360, 30):
            c, s = math.cos(math.radians(grad)), math.sin(math.radians(grad))
            x = mx + c * ((r - l) / 2 + abstand + w / 2) - w / 2
            y = my + s * ((u - o) / 2 + abstand + h / 2) - h / 2
            yield (x, y, x + w, y + h), _KOSTEN_STRICH + abstand / 7, True


def _mit_abstand(b: Box) -> Box:
    return (b[0] - _LUFT_NAMEN[0], b[1] - _LUFT_NAMEN[1],
            b[2] + _LUFT_NAMEN[0], b[3] + _LUFT_NAMEN[1])


def _strich(m: Mark, box: Box) -> Line:
    """Vom Rand des Knotens zur nächsten Stelle des Namens."""
    x, y = min(max(m.x, box[0]), box[2]), min(max(m.y, box[1]), box[3])
    weit = math.hypot(x - m.x, y - m.y) or 1
    return (m.x + (x - m.x) * m.radius / weit, m.y + (y - m.y) * m.radius / weit), (x, y)


def _stoeren_sich(a: Label, b: Label) -> float:
    """Kosten zweier Namen: überdeckt oder zu nah, oder der Strich des einen
    läuft durch den anderen."""
    flaeche = overlap(_mit_abstand(a.box), b.box)
    kosten = _KOSTEN_NAME + flaeche if flaeche > 0 else 0.0
    for strich, box in ((a.leader, b.box), (b.leader, a.box)):
        if strich is not None and inside_length(box, *strich) > 0:
            kosten += _KOSTEN_NAME
    return kosten


def _reichweite(moeglich: list[tuple[Label, float]]) -> Box:
    """Der Kasten um alle Plätze eines Namens."""
    kaesten = [label.box for label, _kosten in moeglich]
    return (min(b[0] for b in kaesten), min(b[1] for b in kaesten),
            max(b[2] for b in kaesten), max(b[3] for b in kaesten))


def place(marks: list[Mark], lines: list[Line],
          measure: Callable[[str, str], tuple[float, float]]) -> list[Label]:
    """``measure(text, art)`` → Breite und Höhe einer Zeile."""
    def um(m: Mark, luft: float) -> Box:
        r = m.radius + luft
        return m.x - r, m.y - r, m.x + r, m.y + r

    knoten = [um(m, _LUFT_FREMD) for m in marks]
    auswahl: list[list[tuple[Label, float]]] = []
    for gruppe in groups(marks):
        dabei = [marks[i] for i in gruppe]
        rahmen = (min(m.x - m.radius for m in dabei), min(m.y - m.radius for m in dabei),
                  max(m.x + m.radius for m in dabei), max(m.y + m.radius for m in dabei))
        text = dabei[0].name + (f" ×{len(gruppe)}" if len(gruppe) > 1 else "")
        formen = [(text,)] + ([zwei] if (zwei := wrapped(text)) else [])
        moeglich = []
        for form in formen:
            masse = [measure(zeile, dabei[0].kind) for zeile in form]
            w, h = max(m[0] for m in masse), sum(m[1] for m in masse)
            moeglich += [(Label(gruppe, form, box, _strich(dabei[0], box) if strich else None),
                          kosten + _KOSTEN_ZWEIZEILIG * (len(form) - 1))
                         for box, kosten, strich in _plaetze(rahmen, w, h)]
        # Nur was in Reichweite liegt, wird je Platz geprüft: Über alle
        # Knoten und Linien dauerte es zwei Sekunden.
        weit = _reichweite(moeglich)
        fremde = [k for i, k in enumerate(knoten) if i not in gruppe and overlap(weit, k) > 0]
        eigene = [um(m, _LUFT) for m in dabei]
        nahe = [(a, b) for a, b in lines if inside_length(weit, a, b) > 0]
        for n, (label, kosten) in enumerate(moeglich):
            for k in fremde:
                if (flaeche := overlap(label.box, k)) > 0:
                    kosten += _KOSTEN_KNOTEN + flaeche
                # Ein Strich durch einen fremden Knoten zeigt auf den falschen.
                if label.leader is not None and inside_length(k, *label.leader) > 0:
                    kosten += _KOSTEN_KNOTEN
            for k in eigene:
                # Die Ecke des eigenen Knotens (schräge Plätze) zählt nicht.
                if (flaeche := overlap(label.box, k)) >= 0.12 * (k[2] - k[0]) ** 2:
                    kosten += _KOSTEN_KNOTEN + flaeche
            kosten += _KOSTEN_LINIE * sum(inside_length(label.box, a, b) for a, b in nahe)
            moeglich[n] = (label, kosten)
        moeglich.sort(key=lambda m: m[1])
        auswahl.append(moeglich)

    # Nur wer sich überhaupt je berühren kann, wird verglichen.
    reichweite = [_reichweite(a) for a in auswahl]
    nachbarn = [[j for j in range(len(auswahl)) if j != i
                 and overlap(_mit_abstand(reichweite[i]), reichweite[j]) > 0] for i in range(len(auswahl))]
    gewaehlt = [a[0][0] for a in auswahl]
    for _runde in range(_RUNDEN):
        umgezogen = False
        for i, moeglich in enumerate(auswahl):
            andere = [gewaehlt[j] for j in nachbarn[i]]
            bester, beste_kosten = gewaehlt[i], math.inf
            for label, kosten in moeglich:
                if kosten >= beste_kosten:
                    break                               # sortiert: billiger wird es nicht
                kosten += sum(_stoeren_sich(label, a) for a in andere)
                if kosten < beste_kosten:
                    bester, beste_kosten = label, kosten
            if bester is not gewaehlt[i]:
                gewaehlt[i], umgezogen = bester, True
        if not umgezogen:
            break
    return gewaehlt
