"""Sulphite, Tiefe und Knotenkosten aus EINEM Bild des Spiels lesen.

Peter, 2026-12-20: "Wir holen uns den Sulphite-Wert per Screencapture
direkt aus PoE, falls das erlaubt ist." Die Regeln, an die sich alles hier
hält (ARCHITEKTUR §4.73):

- **Nur auf Klick, ein Druck ist ein Bild** (Knopf oder Ring, §delve_ring). Nie per Zeit,
  nie als Reaktion auf etwas. GGGs Regel: "Reading from the screen or
  clipboard may only be performed once per manual key press"
  (docs/api-notes/ggg-api.md).
- **Lesen löst nie eine Eingabe ans Spiel aus.**
- **Nur die Ecke oben rechts** (Peter: "Es würde denke ich ausreichen, nur
  diesen Bereich zu screenshoten"). Das ganze Fenster nur beim Klick auf
  den Ring: Der Tooltip des Knotens steht überall auf der Karte.
- **Das Bild verlässt den Rechner nie.** Gespeichert wird es nur, wenn
  etwas darauf nicht zu lesen war (``keep_image``), damit sich der Grund
  finden lässt: die letzten ``KEEP`` im Log-Ordner. Der Tooltip sagt es.
- **Seit v0.32.0 auch in der .exe**, als "experimental" (Peter,
  2026-12-21: "Ja, als 'experimental'"), nachdem es sich zwei Tage im
  Delve bewährt hatte. Im Quellcode-Betrieb nur mit den Paketen aus
  ``requirements-ocr.txt``; fehlen sie, gibt es weder Knopf noch Ring.

Gelesen wird mit der in Windows eingebauten Texterkennung. An Peters
Screenshots (2560×1440, 2026-12-20) las sie alle Zahlen, aber nicht jede
beim ersten Versuch: 118 einmal als 778, einmal gar nicht, "Cost: 217" im
ganzen Bild als 17. Deshalb wird jede Stelle mehrfach in verschiedenen
Größen gelesen, und eine Zahl gilt erst, wenn zwei Lesungen übereinstimmen
und keine andere gleich oft vorkommt. Keine Zahl ist besser als
eine falsche, sie verdürbe den ganzen Verbrauch.

**Wo die Zahlen stehen:**

- Sulphite: oben rechts neben der Säule, in der Mine immer zu sehen. Die
  Zahl steht auf Höhe des FÜLLSTANDS, wandert also über die ganze Säule.
  Der Ausschnitt endet VOR dem Gold-Symbol daneben: Das las die Erkennung
  als "3", aus 118 wurde 1183.
- Tiefe und Monsterlevel: Text rechts davon, nur bei geöffneter
  Übersichtskarte (Tab).
- Tiefe, Monsterlevel und Kosten eines Knotens: im Tooltip der
  Subterranean Chart, dort, wo die Maus gerade steht.
"""

from __future__ import annotations

import importlib.util
import logging
import re
import sys
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from poe_view import config
from poe_view.services import delve_digits
from poe_view.services.delve_depth import base_cost, monster_level
from poe_view.services.delve_map import Fragment, Section, read_chart

log = logging.getLogger(__name__)

_PAKETE = ("winrt.windows.media.ocr", "winrt.windows.graphics.imaging",
           "winrt.windows.storage.streams", "winrt.windows.foundation.collections",
           "winrt.windows.globalization")
_SKALEN = (1, 2, 3)
# So lange darf eine Erkennung dauern (gemessen: 80 ms fürs ganze Bild).
_TIMEOUT_S = 5.0

# Der Bereich oben rechts, gemessen bei 1440 Pixeln Höhe: PoE skaliert
# seine Oberfläche mit der Fensterhöhe und hängt sie an den rechten Rand.
_HOEHE = 1440
# Breite 116: Bei 118 ragte das Gold-Symbol in zwei von 20 Bildern herein,
# aus 56 wurde 567 (2026-12-20).
_SAEULE = (580, 116, 360)        # Abstand vom rechten Rand, Breite, Höhe
_KARTENTEXT = (400, 360)         # Breite (vom rechten Rand), Höhe
# Für die eine kleine Zahl ohne Beschriftung: mehr Größen, und jede noch
# einmal mit einem dunklen Rand ringsum. Bei fünf Auflösungen × vier Bildern
# (2026-12-20) 19-mal richtig, einmal nichts, nie falsch.
_SKALEN_ZAHL = (1, 1.5, 2, 3)
# Der zweite Anlauf, schwarz-weiß: Größe (bei 1440 Pixeln Höhe) und Schwelle.
# "99" am 2026-12-20 stand rechtsbündig dicht am Rand und kam oben nur
# einmal an, hier dreimal. Bei 28 gelesenen Bildern nie eine andere Zahl
# als vorher.
_ZAHL_SW = tuple((s, t) for s in (2, 3, 4) for t in (100, 140, 180))
_SKALEN_TOOLTIP = (1, 2, 3, 4)
# Fürs Finden des Tooltips im ganzen Bild. In Originalgröße drehte Windows
# das Bild manchmal leicht und verlor ganze Wörter; bei 1,5 standen "Dept…"
# und "Monst…" in allen 16 Bildern mit Tooltip (2026-12-20).
_SKALEN_GANZ = (1.5, 1)
# Nur wenn "Sulphite" dasteht, aber kein Tooltip zu finden war: "Depth:" kam
# am 2026-12-26 in beiden Größen als "DE" und "TH:" an, hier ganz.
_SKALA_NACHSEHEN = 2
# Die Überschrift "Subterranean Chart" sagt, wo die Karte liegt: in der Mitte
# des Fensters, bei offenem Inventar 443 Pixel weiter links. Der Streifen
# (oben, Höhe), dann von der Kartenmitte aus der Anfang des ersten und das
# Ende des zweiten Wortes.
_TITEL = (40, 70)
_TITEL_VON, _TITEL_BIS = -163, 162
_MITTIG = 20                     # so genau ist die Überschrift nicht zu lesen
# So weit rückt alles, was oben rechts hängt, bei offenem Inventar nach links
# (doppelt so weit wie die Karte, die in der Mitte des Rests hängt).
_INVENTAR = 886
# Die Säule auf der Karte selbst; die Zahl wandert mit dem Füllstand.
_KARTENSAEULE = (450, 250, 116, 350)
# Auf der Karte, gemessen von ihrer MITTE, wieder bei 1440 Pixeln Höhe:
# Azurite, Flares, Dynamit untereinander (ohne die Symbole daneben), und oben
# links "Visit: …".
_VORRAT_X, _VORRAT_B, _VORRAT_H = 550, 70, 36
_VORRAT_Y = (117, 163, 211)
# Die Kachel oben links auf der Karte, "Visit: …", und darin ihr Text.
_KACHEL = (-690, 150, 330, 95)
_KACHEL_TEXT = (-600, 160, 260, 80)
# Größe und Schwelle je Versuch (None: das Bild, wie es ist). An sieben
# Bildern in drei Auflösungen (2026-12-20) nie falsch; zusammen 50 ms.
_VERSUCHE = ((1.5, None), (2, None), (3, None), (4, None),
             (2, 120), (2, 160), (4, 120), (4, 160))
# Dasselbe für rote Schrift (§_nur_rot).
_VERSUCHE_ROT = ((3, 80), (3, 100), (4, 80), (4, 120))
_MAX_VORRAT = 30
# Weiß genug für eine Ziffer, und so hoch ist sie mindestens (gemessen: 12
# Pixel bei 1440 Zeilen; der Punkt hat 2).
_WEISS = 180
_ZIFFER_HOCH = 8
# Ab hier scheint etwas durch: Das dunkelste "I" kam auf 93, die leere Leiste
# auf höchstens 26. Heller Untergrund allein erreicht 98, trennen lässt sich
# das also nicht.
_SCHEIN = 60
_RAND = 40


class Word(NamedTuple):
    """Ein erkanntes Wort mit seiner Lage im gelesenen Bild."""

    text: str
    x: float
    y: float
    w: float
    h: float


class ScreenReading(NamedTuple):
    """Was auf dem Bild stand; ``None``, wo nichts sicher zu lesen war.
    ``node_*`` gehören zum Knoten unter der Maus, nicht zum Standort."""

    sulphite: int | None = None
    depth: int | None = None
    level: int | None = None
    node_depth: int | None = None
    node_level: int | None = None
    node_cost: int | None = None
    node_name: str = ""
    # Der Tooltip nennt keine Kosten: Der Knoten ist besucht oder noch nicht
    # zu erreichen. Was davon, sagt der Weg auf der Karte; None heißt unklar.
    no_cost: bool = False
    visited: bool | None = None
    chart: Section | Fragment | None = None     # die Wege auf der Karte (§delve_map)

    @property
    def empty(self) -> bool:
        return self == ScreenReading()

    def missing(self, whole: bool) -> list[str]:
        """Was fehlt; ``whole``: auch der Knoten wurde gesucht. Beim Klick am
        Ende eines Ausflugs fehlt er zu Recht, das lässt sich nicht
        unterscheiden."""
        felder = {"sulphite": self.sulphite}
        if whole and self.no_cost:
            felder["visited"] = self.visited
        elif whole:
            felder |= {"node_depth": self.node_depth, "node_level": self.node_level,
                       "node_cost": self.node_cost,
                       # Zwei Zeilen: Knoten und Biom.
                       "node_name": self.node_name if "," in self.node_name else None}
        return [name for name, wert in felder.items() if wert is None]


class Supplies(NamedTuple):
    """Azurite und der Vorrat an Flares und Dynamit, (da, höchstens)."""

    azurite: int | None = None
    flares: tuple[int, int] | None = None
    dynamite: tuple[int, int] | None = None

    @property
    def short(self) -> str:
        """Was nicht aufgefüllt ist: "flares 1/9, dynamite 2/3"."""
        return ", ".join(f"{name} {v[0]}/{v[1]}" for name, v in
                         (("flares", self.flares), ("dynamite", self.dynamite))
                         if v is not None and v[0] < v[1])

    @property
    def text(self) -> str:
        teile = [f"Azurite {self.azurite:,}" if self.azurite is not None else ""]
        teile += [f"{name} {v[0]}/{v[1]}" for name, v in
                  (("flares", self.flares), ("dynamite", self.dynamite)) if v is not None]
        return " · ".join(t for t in teile if t)


def available() -> bool:
    """Ob es den Lese-Knopf überhaupt gibt (siehe Modulkopf)."""
    if sys.platform != "win32":
        return False
    try:
        return all(importlib.util.find_spec(p) is not None for p in _PAKETE)
    except ModuleNotFoundError:
        return False


# --- Aus Wörtern werden Zahlen ------------------------------------------- #

# Was die Erkennung in einer Zahl gern verwechselt: "Delve Depth: o".
_ZIFFERN = str.maketrans({"o": "0", "O": "0", "l": "1", "I": "1", "|": "1"})


def number(text: str) -> int | None:
    """"12.345", "496" oder "o" (= 0) — sonst ``None``. "3/3" ist keine."""
    roh = re.sub(r"[.,\u00a0' ]", "", text).translate(_ZIFFERN)
    return int(roh) if roh.isascii() and roh.isdigit() else None


def stock(text: str) -> tuple[int, int] | None:
    """"1/9" als (1, 9). Den Schrägstrich liest die Erkennung oft als 1, aus
    2/3 wird "213": Dann zählt die Teilung, die aufgeht (es ist nie mehr als
    eine: Vorrat ≤ Höchstmenge ≤ 30)."""
    text = text.translate(_ZIFFERN)
    if re.fullmatch(r"\d{1,2}/\d{1,2}", text):
        paare = [tuple(map(int, text.split("/")))]
    elif text.isascii() and text.isdigit():
        paare = [(int(text[:i]), int(text[i + 1:])) for i in range(1, len(text) - 1)
                 if text[i] == "1" and text[i + 1] != "0"]
    else:
        return None
    paare = [(a, b) for a, b in paare if a <= b <= _MAX_VORRAT]
    return paare[0] if paare else None


def _rechts_daneben(woerter: list[Word], anker: Word) -> int | None:
    """Die nächste Zahl rechts vom Anker auf derselben Höhe. Über die Lage
    statt über die erkannte Zeile: "Depth:" und "62" kommen als zwei Zeilen,
    in wechselnder Reihenfolge."""
    mitte = anker.y + anker.h / 2
    kandidaten = [(w.x, number(w.text)) for w in woerter
                  if w.x >= anker.x + anker.w * 0.8
                  and abs(w.y + w.h / 2 - mitte) < max(anker.h, w.h) * 0.6]
    zahlen = sorted((x, n) for x, n in kandidaten if n is not None)
    return zahlen[0][1] if zahlen else None


def _beschriftet(woerter: list[Word], anfang: str) -> int | None:
    for w in woerter:
        if w.text.lower().startswith(anfang):
            wert = _rechts_daneben(woerter, w)
            if wert is not None:
                return wert
    return None


def parse_sulphite(woerter: list[Word]) -> dict[str, int | None]:
    """Neben der Säule steht genau eine Zahl — zwei sind eine Fehllesung."""
    zahlen = [n for n in (number(w.text) for w in woerter) if n is not None]
    return {"sulphite": zahlen[0] if len(zahlen) == 1 else None}


def parse_overlay(woerter: list[Word]) -> dict[str, int | None]:
    """"Delve Depth: 62" und "Monster Level: 74" der Übersichtskarte."""
    return {"depth": _beschriftet(woerter, "depth"),
            "level": _beschriftet(woerter, "level")}


def _ohne_roemische(woerter: list[Word]) -> dict[str, int | None]:
    """``parse_sulphite``, wo Knoten der Karte daneben liegen können: Die
    tragen "I" und "II", das sind keine Zahlen."""
    return parse_sulphite([w for w in woerter if not re.fullmatch(r"[Il|1]{1,3}", w.text)])


def _ganze_woerter(woerter: list[Word]) -> list[Word]:
    """"Depth:" und "Cost:" wiederherstellen. Von der grauen Schrift kam
    einmal nur "D" und "C" an (2026-12-20, 12:12:51), "Level:" und "Sulphite"
    dagegen immer: "Cost" steht ganz links in der Zeile von "Sulphite",
    "Depth" ganz links in der Zeile über "Level"."""
    def ganz_links(anker: Word, hoch: float) -> Word | None:
        zeile = [w for w in woerter if w.x <= anker.x
                 and abs(w.y - (anker.y - hoch)) < anker.h * 0.6 and anker.x - w.x < anker.h * 14]
        return min(zeile, key=lambda w: w.x, default=None)

    for s in woerter:
        if not re.match(r"s.lphite", s.text, re.IGNORECASE):
            continue
        for lv in woerter:
            if not (lv.text.lower().startswith("lev") and 0 < s.y - lv.y < s.h * 8):
                continue
            kosten = ganz_links(s, 0)
            # Zeilenabstand: zwei Zeilen und ein Trennstrich bis zu den Kosten.
            tiefe = ganz_links(lv, (s.y - lv.y) * 0.43)
            if kosten and tiefe and abs(kosten.x - tiefe.x) < s.h:
                return [w._replace(text="Cost:") if w is kosten and w.text[:1] in "cC"
                        else w._replace(text="Depth:") if w is tiefe and w.text[:1] in "dD"
                        else w for w in woerter]
    return woerter


class Tooltip(NamedTuple):
    """Wo "Depth:" und die letzte Zeile im ganzen Bild stehen. Das sind die
    Kosten, außer der Knoten ist schon besucht oder noch nicht zu erreichen:
    Dann nennt er keine."""

    depth: Word
    last: Word
    no_cost: bool = False

    @property
    def rect(self) -> QRect:
        d, k = self.depth, self.last
        zeile = max(d.h, 1)
        return QRect(int(d.x - zeile), int(d.y - zeile * 6.5), int(zeile * 22),
                     int(k.y + k.h - d.y + zeile * 8))


def find_tooltip(woerter: list[Word]) -> Tooltip | None:
    """Der Knoten-Tooltip der Karte, gefunden an "Depth:" und "Cost:" links
    untereinander. Darüber stehen zwei Namenszeilen."""
    woerter = _ganze_woerter(woerter)
    tiefen = [w for w in woerter if w.text.lower().startswith("dept")]
    kosten = [w for w in woerter if w.text.lower().startswith("cost")]
    for d in tiefen:
        for k in kosten:
            zeile = max(d.h, 1)
            if abs(d.x - k.x) < zeile * 2 and 0 < k.y - d.y < zeile * 12:
                return Tooltip(d, k)
    return _ohne_kosten(woerter, tiefen)


def _ohne_kosten(woerter: list[Word], tiefen: list[Word]) -> Tooltip | None:
    """Der Tooltip eines Knotens, der nichts kostet: "Depth:", direkt darunter und
    linksbündig "Monster Level:", keine Kosten. Danach noch ein, zwei Zeilen
    Text."""
    for d in tiefen:
        h = max(d.h, 1)
        # "Delve Depth: 62" der Übersichtskarte steht nicht am Zeilenanfang.
        if any(w.text.lower().startswith("delve") and abs(w.y - d.y) < h for w in woerter):
            continue
        darin = sorted((w for w in woerter if d.x - h < w.x < d.x + h * 20 and w.y > d.y + h),
                       key=lambda w: w.y)
        if not any(w.text.lower().startswith("monst") and w.y - d.y < h * 3
                   and abs(w.x - d.x) < h for w in darin):
            continue
        letzte = d
        for w in darin:
            if w.y - letzte.y > h * 3:
                break
            if re.match(r"s.lphite|cost", w.text, re.IGNORECASE):
                return None         # Kosten gibt es, nur nicht ganz gelesen
            letzte = w
        return Tooltip(d, letzte, no_cost=True)
    return None


def parse_tooltip(woerter: list[Word]) -> dict[str, int | None]:
    woerter = _ganze_woerter(woerter)
    return {"node_depth": _beschriftet(woerter, "dept"),
            # "Level" ist einmal als "LEV" angekommen.
            "node_level": _beschriftet(woerter, "lev"),
            "node_cost": _beschriftet(woerter, "cost")}


def _name_im_tooltip(woerter: list[Word]) -> str:
    """Die zwei Namenszeilen über "Depth:" — "Azurite Cavity, Fungal Caverns"."""
    woerter = _ganze_woerter(woerter)
    # "Depth:" beginnt seine Zeile. Das Biom "Abyssal Depths" tut das nicht;
    # damit verwechselt, blieb von "Haunted Remains, Abyssal Depths" nur
    # "Remains" (2026-12-24 bis 2026-12-26, jedes Mal).
    tiefe = next((w for w in woerter if w.text.lower().startswith("dept")
                  and not any(v.x < w.x and abs(v.y - w.y) < w.h * 0.6 for v in woerter)), None)
    if tiefe is None:
        return ""
    oben = sorted((w for w in woerter if w.y + w.h < tiefe.y and w.x >= tiefe.x - tiefe.h),
                  key=lambda w: w.y)
    zeilen: list[list[Word]] = []
    for w in oben:
        if zeilen and abs(zeilen[-1][0].y - w.y) < w.h * 0.6:
            zeilen[-1].append(w)
        else:
            zeilen.append([w])
    texte = [" ".join(w.text for w in sorted(z, key=lambda w: w.x)) for z in zeilen]
    # Erst aussortieren, dann die letzten zwei: Zwischen Biom und "Depth:"
    # kam auch einmal eine einzelne "1" an.
    texte = [t.title() for t in texte if re.fullmatch(r"[A-Za-z' \-]{4,}", t)]
    return ", ".join(texte[-2:])


def vote(lesungen: list[dict[str, int | None]]) -> dict[str, int | None]:
    """Je Feld der Wert, den mindestens zwei Lesungen nennen und der öfter
    vorkommt als jeder andere."""
    ergebnis: dict[str, int | None] = {}
    for feld in lesungen[0] if lesungen else ():
        zaehler = Counter(x[feld] for x in lesungen if x[feld] is not None)
        (wert, stimmen), (_, zweite) = (zaehler.most_common(2) + [(None, 0)] * 2)[:2]
        ergebnis[feld] = wert if stimmen >= 2 and stimmen > zweite else None
    return ergebnis


# --- Das Bild ------------------------------------------------------------ #

Recognizer = Callable[[QImage], list[Word]]


def chart_middle(bild: QImage, erkennen: Recognizer | None = None) -> float:
    """Wo die Mitte der Karte im Bild liegt, abgelesen an ihrer Überschrift.
    Ohne lesbare Überschrift die Mitte des Fensters, dort hängt sie sonst.
    Ein offenes Inventar schiebt sie zur Seite (Peter, 2026-12-26: roter
    Rahmen trotz vollem Vorrat). Kostet 7 ms."""
    return _ueberschriften(bild, erkennen)[0]


def _ueberschriften(bild: QImage, erkennen: Recognizer | None) -> tuple[float, bool]:
    """``chart_middle``, und ob das Inventar offen ist, OHNE dass eine Karte
    zu erkennen war."""
    erkennen = erkennen or recognize
    fenstermitte = bild.width() / 2
    if bild.isNull():
        return fenstermitte, False
    inventar = False
    faktor = bild.height() / _HOEHE
    streifen = bild.copy(QRect(0, round(_TITEL[0] * faktor), bild.width(),
                               round(_TITEL[1] * faktor)))
    for w in erkennen(_skaliert(streifen, 1 / faktor)):
        text = w.text.lower()
        if text.startswith("subterr"):
            mitte = (w.x - _TITEL_VON) * faktor
        elif text == "chart":
            mitte = (w.x + w.w - _TITEL_BIS) * faktor
        else:
            inventar |= text == "inventory"
            continue
        return (fenstermitte if abs(mitte - fenstermitte) < _MITTIG * faktor else mitte), False
    return fenstermitte, inventar


def corner_rect(breite: int, hoehe: int) -> QRect:
    """Die Ecke oben rechts eines Spielfensters dieser Größe: Säule und
    Kartentext, mehr braucht ``read_corner`` nicht."""
    faktor = hoehe / _HOEHE
    b, h = round(_SAEULE[0] * faktor), round(_SAEULE[2] * faktor)
    return QRect(breite - b, 0, b, h)


def read_image(bild: QImage, erkennen: Recognizer | None = None) -> ScreenReading:
    """Ecke, Knoten und die Wege der Karte, aus einem Bild des ganzen
    Spielfensters. ``erkennen`` ist für Tests austauschbar."""
    if bild.isNull():
        return ScreenReading()
    mitte, inventar = _ueberschriften(bild, erkennen)
    rechts = corner_rect(bild.width(), bild.height())
    if inventar:
        # Am 2026-12-26, 17:56:12, stand 14.472 gut lesbar im Bild, gesucht
        # wurde sie im Inventar.
        rechts.translate(-round(_INVENTAR * bild.height() / _HOEHE), 0)
    ecke, stimmen = _corner(bild.copy(rechts), erkennen,
                            _ohne_roemische if inventar else parse_sulphite)
    tooltip, kosten_da = None, False
    for skala in (*_SKALEN_GANZ, _SKALA_NACHSEHEN):
        if skala == _SKALA_NACHSEHEN and not kosten_da:
            break
        woerter = (erkennen or recognize)(_skaliert(bild, skala))
        tooltip = find_tooltip([Word(w.text, *(wert / skala for wert in w[1:]))
                                for w in woerter])
        if tooltip is not None:
            break
        kosten_da |= any(re.match(r"s.lphite", w.text, re.IGNORECASE) for w in woerter)
    if mitte != bild.width() / 2:
        # Oben rechts liegt jetzt das Inventar oder die Karte, nicht die Säule.
        ecke, stimmen = ScreenReading(), Counter()
    ecke = ecke._replace(sulphite=_beide_saeulen(
        (ecke.sulphite, stimmen), _read_chart_gauge(bild, mitte, tooltip, erkennen)))
    knoten = read_node(bild, tooltip, erkennen)
    try:
        karte = read_chart(bild, tooltip and (tooltip.depth.x, tooltip.depth.y),
                           tooltip.last.y if tooltip else 0, knoten.get("node_depth"), mitte)
    except Exception:  # noqa: BLE001 — Schmuck, darf die Zahlen nicht kosten
        log.exception("Delve: Karte nicht gelesen")
        karte = None
    if tooltip is not None and tooltip.no_cost:
        # Seine Tiefe hilft der Karte, er ist aber kein neuer Knoten.
        besucht = karte.linked if karte else None
        # Zu einem unerreichbaren führt der Klick nicht: Der Standort bleibt.
        return ecke._replace(no_cost=True, visited=besucht,
                             chart=karte and karte._replace(stays=besucht is not True))
    return ecke._replace(**knoten, chart=karte)


def read_corner(bild: QImage, erkennen: Recognizer | None = None) -> ScreenReading:
    """Sulphite, Tiefe und Monsterlevel aus dem Ausschnitt ``corner_rect``."""
    return _corner(bild, erkennen)[0]


def _corner(bild: QImage, erkennen: Recognizer | None,
            deuten: Callable[[list[Word]], dict[str, int | None]] = parse_sulphite,
            ) -> tuple[ScreenReading, Counter[int]]:
    """``read_corner``, dazu wie oft jede Sulphite-Zahl gelesen wurde."""
    erkennen = erkennen or recognize
    if bild.isNull():
        return ScreenReading(), Counter()
    faktor = bild.height() / _SAEULE[2]
    abstand, breite, hoehe = (round(x * faktor) for x in _SAEULE)
    saeule = bild.copy(QRect(bild.width() - abstand, 0, breite, hoehe))
    sulphite, stimmen = _read_gauge(saeule, faktor, erkennen, deuten)
    breite, hoehe = (round(x * faktor) for x in _KARTENTEXT)
    text = bild.copy(QRect(bild.width() - breite, 0, breite, hoehe))
    felder = vote([parse_overlay(erkennen(_skaliert(text, s))) for s in _SKALEN])
    return ScreenReading(sulphite=sulphite, **felder), stimmen


def _read_gauge(saeule: QImage, faktor: float, erkennen: Recognizer,
                deuten: Callable[[list[Word]], dict[str, int | None]] = parse_sulphite,
                waehlen: Callable[[list[dict[str, int | None]]], dict[str, int | None]] = vote,
                ) -> tuple[int | None, Counter[int]]:
    """Die eine Zahl links neben einer Sulphite-Säule, und wie oft welche
    gelesen wurde (§_beide_saeulen)."""
    lesungen = [deuten(erkennen(_skaliert(b, s)))
                for b in (saeule, _mit_rand(saeule)) for s in _SKALEN_ZAHL]
    wert = waehlen(lesungen)["sulphite"]
    if wert is None:
        lesungen += [deuten(erkennen(_schwarzweiss(_skaliert(saeule, s / faktor), t)))
                     for s, t in _ZAHL_SW]
        wert = waehlen(lesungen)["sulphite"]
    return wert, Counter(x["sulphite"] for x in lesungen if x["sulphite"] is not None)


def _beide_saeulen(ecke: tuple[int | None, Counter[int]],
                   karte: tuple[int | None, Counter[int]]) -> int | None:
    """Dieselbe Zahl steht zweimal im Bild: oben rechts und auf der Karte.
    Oben rechts scheint die Spielwelt durch, und ein blauer Kristall machte
    am 2026-12-26 aus 9.702 dreimal 29.702 — in der Liste standen danach
    20.323 Sulphite für einen Knoten (Peter: "Kannst du auch mal nachkucken,
    was es mit den 20.323 und 20,000 Sulphite auf sich hat?"). Widersprechen
    sich beide, gilt die Zahl, die über alles mindestens doppelt so oft
    gelesen wurde wie die andere, sonst keine."""
    (a, stimmen_a), (b, stimmen_b) = ecke, karte
    if a is None or b is None or a == b:
        return b if a is None else a
    alle = stimmen_a + stimmen_b
    mehr, weniger = sorted((a, b), key=lambda n: -alle[n])
    log.info("Delve: Sulphite widerspricht sich (oben rechts %s, Karte %s)", a, b)
    return mehr if alle[mehr] >= 2 * alle[weniger] else None


def _read_chart_gauge(bild: QImage, mitte: float, tooltip: Tooltip | None,
                      erkennen: Recognizer | None = None) -> tuple[int | None, Counter[int]]:
    """Das Sulphite an der Säule der Karte: die einzige bei offenem Inventar,
    sonst die Gegenprobe (§_beide_saeulen). Oben rechts scheint die Spielwelt durch, und vor
    hellem Gestein blieb 4.571 am 2026-12-24 ungelesen; hier ist der Grund
    dunkel. Liegt der Tooltip darüber, lieber nichts als eine halb verdeckte
    Zahl."""
    faktor = bild.height() / _HOEHE
    x, y, b, h = _KARTENSAEULE
    kasten = QRect(round(mitte + x * faktor), round(y * faktor),
                   round(b * faktor), round(h * faktor))
    if tooltip is not None and tooltip.rect.intersects(kasten):
        return None, Counter()

    def unstrittig(lesungen: list[dict[str, int | None]]) -> dict[str, int | None]:
        # Steht ein "I" direkt vor der Zahl, wird aus 3.925 mal 3.925, mal
        # 13.925 (Bild vom 2026-12-24, 15:21:19). Dann gilt keine.
        zaehler = Counter(x["sulphite"] for x in lesungen if x["sulphite"] is not None)
        return vote(lesungen) if sum(n >= 2 for n in zaehler.values()) == 1 else {"sulphite": None}
    return _read_gauge(bild.copy(kasten), faktor, erkennen or recognize, _ohne_roemische,
                       unstrittig)


def read_supplies(bild: QImage, erkennen: Recognizer | None = None) -> Supplies:
    """Azurite, Flares und Dynamit von der geöffneten Karte. Läuft beim Klick
    auf den Ring, bevor er verschwindet, und muss deshalb schnell sein."""
    erkennen = erkennen or recognize
    if bild.isNull():
        return Supplies()
    faktor = bild.height() / _HOEHE
    mitte = chart_middle(bild, erkennen)

    def stelle(x: float, y: float, b: float, h: float) -> QImage:
        return bild.copy(QRect(round(mitte + x * faktor), round(y * faktor),
                               round(b * faktor), round(h * faktor)))

    def lesen(y: int, deuten: Callable[[str], object]):
        roh = stelle(_VORRAT_X, y, _VORRAT_B, _VORRAT_H)
        ausschnitt = _ohne_durchschein(roh, faktor)
        wert = lesen_aus(ausschnitt, deuten)
        # Windows lässt "11/12" und "11/14" oft ganz aus, bei gestochen
        # scharfer Schrift (fünf von neun Bildern, 2026-12-24 bis
        # 2026-12-26), der Ziffernvergleich las sie alle.
        eigen = deuten(delve_digits.read_supply(ausschnitt, faktor) or "")
        if eigen is not None:
            if wert is not None and wert != eigen:
                log.info("Delve: Vorrat widerspricht sich (Windows %s, Ziffernvergleich %s)",
                         wert, eigen)
                return None
            return eigen
        if wert is None and ausschnitt is not roh:
            # Nur heller Untergrund: Abgedeckt gingen in einem von 91 Bildern
            # die Flares verloren (2026-12-24, 14:17:44).
            wert = lesen_aus(roh, deuten)
        return wert

    def lesen_aus(ausschnitt: QImage, deuten: Callable[[str], object]):
        werte = []
        for skala, schwelle in _VERSUCHE:
            teil = _skaliert(ausschnitt, skala / faktor)
            # Mit dunklem Rand: Die Zahl steht ganz rechts im Ausschnitt, und
            # Schrift am Rand erkennt Windows schlecht. Gemessen an Peters 20
            # aufgehobenen Bildern (2026-12-24): ohne Rand blieben viermal die
            # Flares und einmal sein neues 4/4 Dynamit ungelesen, mit Rand
            # keins, bei gleichen Werten (67 statt 54 ms je Ablesung).
            woerter = erkennen(_mit_rand(teil if schwelle is None else _schwarzweiss(teil, schwelle)))
            werte.append({"x": deuten(woerter[0].text) if len(woerter) == 1 else None})
        if (wert := vote(werte)["x"]) is not None or deuten is not stock:
            return wert
        rot = _nur_rot(ausschnitt)
        werte = []
        for skala, schwelle in _VERSUCHE_ROT:
            woerter = erkennen(_schwarzweiss(_skaliert(rot, skala / faktor), schwelle))
            werte.append({"x": deuten(woerter[0].text) if len(woerter) == 1 else None})
        return vote(werte)["x"]

    azurite, flares, dynamit = (lesen(y, d) for y, d in
                                zip(_VORRAT_Y, (number, stock, stock), strict=True))
    if flares is None and dynamit is None:
        return Supplies()           # keine Karte offen; eine Zahl allein kann alles sein
    return Supplies(azurite, flares, dynamit)


def leads_home(bild: QImage, maus: QPoint, erkennen: Recognizer | None = None) -> bool:
    """Ob die Maus auf "Visit: Mine Encampment" steht, dem Rückweg ins Lager.
    Im Lager steht an derselben Stelle "Visit: The Mine". Vom langen Namen
    liest Windows öfter nur Teile, "The" kam in jedem Bild an; deshalb
    entscheidet das Fehlen von "The"."""
    erkennen = erkennen or recognize
    if bild.isNull():
        return False
    faktor = bild.height() / _HOEHE
    mitte = chart_middle(bild, erkennen)

    def kasten(x: float, y: float, b: float, h: float) -> QRect:
        return QRect(round(mitte + x * faktor), round(y * faktor),
                     round(b * faktor), round(h * faktor))
    if not kasten(*_KACHEL).contains(maus):
        return False
    text = "".join(w.text.lower() for s in (1, 2)
                   for w in erkennen(_skaliert(bild.copy(kasten(*_KACHEL_TEXT)), s / faktor)))
    return bool(text) and "the" not in text


def _ohne_durchschein(bild: QImage, faktor: float) -> QImage:
    """Deckt alles links von der ersten weißen Ziffer ab. Die Leiste ist halb
    durchsichtig, und Knoten dahinter tragen "I", "II" oder "III" — direkt vor
    2.504 lasen am 2026-12-26 vier von acht Versuchen 12.504 (Peter: "Gerade
    gesehen, das kann auch schief gehen"). Die Ziffern sind weiß (254), was
    durchscheint, kam auf höchstens 157. Eine rote Null bleibt, wie sie ist.
    Gibt es nichts abzudecken, kommt ``bild`` selbst zurück."""
    vorher = bild
    bild = bild.convertToFormat(QImage.Format.Format_RGB32)     # im Speicher BGRX
    roh, zeile = bytes(bild.constBits()), bild.bytesPerLine()
    anfang, oben, unten = None, bild.height(), -1
    for x in range(bild.width()):
        weiss = [y for y in range(bild.height())
                 if min(roh[y * zeile + 4 * x:y * zeile + 4 * x + 3]) > _WEISS]
        if not weiss:
            anfang, oben, unten = None, bild.height(), -1
            continue
        anfang = x if anfang is None else anfang
        oben, unten = min(oben, weiss[0]), max(unten, weiss[-1])
        if unten - oben + 1 >= _ZIFFER_HOCH * faktor:
            links = anfang - round(2 * faktor)      # der weiche Rand der Ziffer
            if any(min(roh[y * zeile + 4 * i:y * zeile + 4 * i + 3]) > _SCHEIN
                   for y in range(bild.height()) for i in range(links)):
                maler = QPainter(bild)
                maler.fillRect(0, 0, links, bild.height(), bild.pixelColor(links, 0))
                maler.end()
                return bild
            break
    return vorher


def _nur_rot(bild: QImage) -> QImage:
    """Wie rot jedes Pixel ist, als Graubild. Einen leeren Vorrat schreibt das
    Spiel reinrot statt weiß; in Grau ist das so dunkel, dass "0/9" am
    2026-12-20 fehlte — der Fall, vor dem die Sperre am dringendsten warnt."""
    bild = bild.convertToFormat(QImage.Format.Format_RGB32)     # im Speicher BGRX
    roh = bytes(bild.constBits())
    rot = bytes(max(0, r - g) for r, g in zip(roh[2::4], roh[1::4]))
    return QImage(rot, bild.width(), bild.height(), bild.width(),
                  QImage.Format.Format_Grayscale8).copy()


def _schwarzweiss(bild: QImage, schwelle: int) -> QImage:
    """Schwarze Schrift auf weißem Grund, mit Rand."""
    grau = bild.convertToFormat(QImage.Format.Format_Grayscale8)
    roh = bytes(grau.constBits()).translate(
        bytes(0 if i > schwelle else 255 for i in range(256)))
    klar = QImage(roh, grau.width(), grau.height(), grau.bytesPerLine(),
                  QImage.Format.Format_Grayscale8)
    rand = 30
    gross = QImage(bild.width() + 2 * rand, bild.height() + 2 * rand,
                   QImage.Format.Format_ARGB32)
    gross.fill(QColor("#ffffff"))
    maler = QPainter(gross)
    maler.drawImage(rand, rand, klar)
    maler.end()
    return gross


def read_node(bild: QImage, tooltip: Tooltip | None,
              erkennen: Recognizer | None = None) -> dict:
    """Die ``node_*``-Felder aus dem Tooltip der Karte, leer ohne Tooltip."""
    erkennen = erkennen or recognize
    if tooltip is None:
        return {}
    ausschnitt = bild.copy(tooltip.rect.intersected(bild.rect()))
    lesungen = [erkennen(_skaliert(ausschnitt, s)) for s in _SKALEN_TOOLTIP]
    namen = [n for n in map(_name_im_tooltip, lesungen) if n]
    # Vollständige zuerst: Knoten und Biom.
    namen = Counter([n for n in namen if "," in n] or namen)
    werte = [parse_tooltip(w) for w in lesungen]
    tiefe = vote(werte)["node_depth"]
    level = vote(werte)["node_level"]
    # Umgekehrt das Level falsch: "Monster Level: 77" kam am 2026-12-20 als
    # 97, 97, 77 und gar nicht an, "Depth: 74" viermal richtig. Passt eine
    # Level-Lesung zur Tiefe, gilt die Tiefe.
    bestaetigt = tiefe is not None and any(
        w["node_level"] == monster_level(tiefe) for w in werte)
    if (tiefe is not None and level is not None and level != monster_level(tiefe)
            and not bestaetigt):
        # Verlorene erste Ziffer: "Depth: 38" kam mehrheitlich als 8 an.
        for w in werte:
            w["node_depth"] = None
    elif tiefe is not None:
        for w in werte:
            # Verlorene erste Ziffer: 217 kam in zwei von drei Größen als 17
            # an (2026-12-20, Tiefe 64) und hätte die Abstimmung gewonnen.
            if w["node_cost"] is not None and w["node_cost"] < base_cost(tiefe) / 2:
                w["node_cost"] = None
            # Steht fest, sobald die Tiefe feststeht.
            w["node_level"] = monster_level(tiefe)
    return {**_zweitmeinung(vote(werte), delve_digits.read_tooltip(bild, tooltip)),
            "node_name": namen.most_common(1)[0][0] if namen else ""}


def _zweitmeinung(windows: dict[str, int | None],
                  eigen: dict[str, int | None]) -> dict[str, int | None]:
    """Die Zahlen der Windows-Erkennung, ergänzt um den eigenen
    Ziffernvergleich (§delve_digits). Fehlt eine, gilt die andere; sagen
    beide dasselbe, gut; widersprechen sie sich, gilt die Zahl als nicht
    gelesen — lieber keine als eine falsche. Die eigene Lesung muss
    dieselbe Probe bestehen wie die der Windows-Erkennung: Das Level folgt
    aus der Tiefe."""
    tiefe, level = eigen.get("node_depth"), eigen.get("node_level")
    if tiefe is not None and level is not None and level != monster_level(tiefe):
        eigen = {**eigen, "node_depth": None, "node_level": None}
    ergebnis: dict[str, int | None] = {}
    for feld, wert in windows.items():
        zweit = eigen.get(feld)
        if wert is not None and zweit is not None and wert != zweit:
            log.info("Delve: %s widerspricht sich (Windows %s, Ziffernvergleich %s)",
                     feld, wert, zweit)
            ergebnis[feld] = None
        else:
            ergebnis[feld] = wert if wert is not None else zweit
    tiefe = ergebnis.get("node_depth")
    if tiefe is not None:
        ergebnis["node_level"] = monster_level(tiefe)
        kosten = ergebnis.get("node_cost")
        if kosten is not None and kosten < base_cost(tiefe) / 2:
            ergebnis["node_cost"] = None
    return ergebnis


KEEP = 20


def unread_dir() -> Path:
    """Funktion statt Konstante (CLAUDE.md, "Tests")."""
    return config.LOG_DIR / "delve-unread"


def keep_image(bild: QImage, fehlt: list[str], prefix: str = "delve") -> Path | None:
    """Ein Bild aufheben, auf dem ``fehlt`` nicht zu lesen war, von den
    eigenen nur die jüngsten ``KEEP``. Was fehlt, entscheidet das
    Delve-Fenster: Nur dort ist bekannt, ob der Klick heim führte (dann fehlt
    der Knoten zu Recht) und ob die Karte das Bild unterbringen konnte. Ein
    Fehler dabei darf die Ablesung nicht kosten. ``prefix`` trennt die Bilder
    anderer Fenster (Kingsmarch: "recruits"), jedes mit seinen eigenen ``KEEP``."""
    if not fehlt:
        return None
    ordner = unread_dir()
    ziel = ordner / f"{prefix}-{datetime.now():%Y%m%d-%H%M%S-%f}.png"
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        if not bild.save(str(ziel)):
            raise OSError("Qt konnte das Bild nicht schreiben")
        for alt in sorted(ordner.glob(f"{prefix}-*.png"))[:-KEEP]:
            alt.unlink()
    except OSError:
        log.exception("%s: Bild nicht gespeichert", prefix)
        return None
    log.info("%s: aufgehoben wegen %s; Bild: %s", prefix, ", ".join(fehlt), ziel.name)
    return ziel


def _mit_rand(bild: QImage) -> QImage:
    """Schrift am Bildrand erkennt Windows schlechter."""
    gross = QImage(bild.width() + 2 * _RAND, bild.height() + 2 * _RAND,
                   QImage.Format.Format_ARGB32)
    gross.fill(QColor("#101010"))
    maler = QPainter(gross)
    maler.drawImage(_RAND, _RAND, bild)
    maler.end()
    return gross


def _skaliert(bild: QImage, faktor: float) -> QImage:
    if faktor == 1:
        return bild
    return bild.scaled(round(bild.width() * faktor), round(bild.height() * faktor),
                       Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)


# Windows' Texterkennung ist asynchron und darf im Qt-Thread nicht
# blockierend abgewartet werden — deshalb ein eigener Thread.
_pool: ThreadPoolExecutor | None = None


def recognize(bild: QImage) -> list[Word]:
    """Ein Bild durch die Texterkennung von Windows."""
    global _pool
    if _pool is None:
        _pool = ThreadPoolExecutor(1, thread_name_prefix="delve-ocr")
    roh = bild.convertToFormat(QImage.Format.Format_ARGB32)     # im Speicher BGRA
    daten = bytes(roh.constBits())
    return _pool.submit(_recognize, daten, roh.width(), roh.height()).result(_TIMEOUT_S)


def _recognize(daten: bytes, breite: int, hoehe: int) -> list[Word]:
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("Windows hat keine Sprache mit Texterkennung installiert")
    schreiber = DataWriter()
    schreiber.write_bytes(daten)
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        schreiber.detach_buffer(), BitmapPixelFormat.BGRA8, breite, hoehe)
    ergebnis = engine.recognize_async(bitmap).get()
    return [Word(w.text, w.bounding_rect.x, w.bounding_rect.y, w.bounding_rect.width,
                 w.bounding_rect.height) for zeile in ergebnis.lines for w in zeile.words]
