"""Wo liegt ein Item im Spiel? Suchtext für Ctrl+F und Mini-Raster.

Peter, 2026-12-19: "Kann man eigentlich ein Truhenfach per Slash-Command
oder so direkt in PoE öffnen?" — nein, und ein Programm, das es per
simulierter Eingabe öffnete, verstieße gegen GGGs Regeln. Was erlaubt
ist und genügt: wissen, in welchem Fach das Item liegt und wo ungefähr
("Es reicht ja in der Regel, das Truhenfach bzw. Char-Inventar zu wissen
und wo der Gegenstand ungefähr ist. Und das Gitter ist ja bekannt").

Zwei Hilfen, beide ohne jeden Eingriff ins Spiel:

* ``search_text`` — ein Suchtext für die Truhensuche des Spiels (Ctrl+F),
  der genau dieses Item trifft. Kommt über das Rechtsklick-Menü in die
  Zwischenablage.
* ``tooltip_html`` — Fach bzw. Inventarplatz als Text plus ein kleines
  Bild des Rasters mit dem Item darin, als Tooltip über Icon-, Tab- und
  Position-Spalte.

Die Rastergrößen sind an Peters echtem Cache gemessen (2026-12-19, gut
70.000 Truhen-Items): Normal- und Premium-Fächer 12×12, Quad-Fächer
24×24, das Charakter-Inventar 12×5; jedes Item trägt Breite ``w`` und
Höhe ``h``. Alle übrigen Fachtypen (Währung, Fragmente, Maps, Uniques,
Gems, …) haben ein festes Spiel-eigenes Layout: Ihr ``x`` zählt nur die
Plätze durch (bis 254), ein Raster daraus wäre erfunden. Dort zeigt der
Tooltip nur das Fach und verweist auf die Suche.
"""

from __future__ import annotations

import base64
import html
import re
from functools import lru_cache

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect
from PySide6.QtGui import QColor, QPainter, QPixmap

from poe_view.api.models import Item, strip_links
from poe_view.ui.paperdoll import DOLL_SLOTS, SWAP_SLOTS, TRINKET_SLOT

# Fachtypen mit freiem Raster (Spalten, Zeilen) — gemessen, siehe oben.
GRID_SIZES: dict[str, tuple[int, int]] = {
    "NormalStash": (12, 12),
    "PremiumStash": (12, 12),
    "QuadStash": (24, 24),
}
INVENTORY_GRID = (12, 5)

# Die Truhensuche des Spiels nimmt höchstens 50 Zeichen an (so kennen es
# die Regex-Seiten wie poe.re, nicht selbst gemessen). Ein abgeschnittener
# Name trifft trotzdem noch, nur eben als Anfang.
MAX_SEARCH_LENGTH = 50

# Die Spielsuche wertet Begriffe als regulären Ausdruck aus (darauf beruhen
# die poe.re-Muster, siehe item_table.py). Ein Sonderzeichen im Namen —
# real nur die Klammern in "Map (Tier 10)", 10.281 Items in Peters Cache —
# würde dort als Gruppe gelesen. Ein Punkt passt auf jedes Zeichen, also
# auch auf das ursprüngliche: Der Begriff trifft weiter genau dieses Item.
_REGEX_SPECIAL = re.compile(r'[()\[\]{}+*?^$|\\."]')

_SLOT_LABELS: dict[str, str] = {
    **{slot_id: label for _, _, slot_id, label in DOLL_SLOTS},
    **dict(SWAP_SLOTS),
    TRINKET_SLOT[0]: TRINKET_SLOT[1],
}


# Die vier Plätze am Wickerman (Covens, 3.30), benannt wie im Spiel — dort
# steht der Platz auf dem Teil selbst ("Upper Limb").
WICKERMAN_SLOTS = {"VisceraHead": "Head", "VisceraBody": "Torso",
                   "VisceraArm": "Upper Limb", "VisceraLeg": "Lower Limb"}


def slot_text(item: Item) -> str:
    """Der Eintrag eines Charakter-Items in der Tab-Spalte: die
    ``inventoryId`` der API, am Wickerman der Platz im Klartext."""
    if item.inventoryId in WICKERMAN_SLOTS:
        return f"Wickerman: {WICKERMAN_SLOTS[item.inventoryId]}"
    return item.inventoryId or "?"


def search_text(item: Item) -> str:
    """Suchtext für Ctrl+F im Spiel, der dieses Item trifft.

    Der Name in Anführungszeichen, damit ein mehrwortiger Name EIN Begriff
    bleibt (Spielregel: Leerzeichen trennen Begriffe). Identifizierte
    Uniques und Rares über ihren Eigennamen — bei Rares ist der zwar
    gewürfelt ("Vortex Bane"), aber gerade deshalb fast nie doppelt im
    Fach. Alles andere über ``typeLine``: bei Magic-Items der volle Name
    mit Präfix und Suffix, bei Währung, Gems und Normal-Items der
    Basisname.

    Wo der Name viele gleiche Items trifft — unidentifizierte und
    Normal-Items derselben Basis —, grenzt ``ilvl:N`` ein (exakte
    Feld-Suche des Spiels, ARCHITEKTUR §4.11)."""
    name = strip_links(item.name).strip() if item.identified else ""
    phrase = name or strip_links(item.typeLine).strip() or item.baseType.strip()
    phrase = _REGEX_SPECIAL.sub(".", phrase)
    suffix = ""
    if item.ilvl and item.frameType in (0, 1, 2, 3) and (
            not item.identified or item.frameType == 0):
        suffix = f" ilvl:{item.ilvl}"
    room = MAX_SEARCH_LENGTH - len(suffix) - 2
    return f'"{phrase[:room].rstrip()}"{suffix}'


def grid_size(item: Item, tab_type: str | None) -> tuple[int, int] | None:
    """Spalten und Zeilen des Rasters, in dem das Item liegt — ``None``,
    wenn es kein freies Raster ist (Spezialfach, angelegt, unbekannt)."""
    if item.x is None or item.y is None:
        return None
    if tab_type is not None:
        return GRID_SIZES.get(tab_type)
    if item.inventoryId == "MainInventory":
        return INVENTORY_GRID
    return None


def place_text(item: Item, tab_name: str, tab_index: int | None,
               tab_type: str | None) -> str:
    """Wo das Item liegt, als eine Zeile Text (englisch, Oberfläche).

    Truhen-Items erkennt man am bekannten Fachtyp (``tab_type``), alle
    anderen sind Charakter-Items: Rucksack, angelegt, Flaschengürtel oder
    Juwel im Passiv-Baum."""
    if tab_type is not None:
        nummer = f"#{tab_index} " if tab_index is not None else ""
        return f'Stash tab {nummer}"{tab_name}"'
    slot = item.inventoryId
    if slot == "MainInventory":
        return "Character inventory"
    if slot == "Flask" and item.x is not None:
        return f"Flask slot {item.x + 1}"
    if slot == "PassiveJewels":
        return "Socketed in the passive tree"
    if slot in WICKERMAN_SLOTS:
        return slot_text(item)
    if slot in _SLOT_LABELS:
        return f"Worn: {_SLOT_LABELS[slot]}"
    return f'"{tab_name}"' if tab_name else ""


def tooltip_html(item: Item, tab_name: str, tab_index: int | None,
                 tab_type: str | None) -> str | None:
    """Tooltip mit Fach und, wo es eins gibt, dem Mini-Raster."""
    ort = place_text(item, tab_name, tab_index, tab_type)
    if not ort:
        return None
    zeilen = [f"<b>{html.escape(ort, quote=False)}</b>"]
    raster = grid_size(item, tab_type)
    if raster is not None:
        breite = (item.model_extra or {}).get("w") or 1
        hoehe = (item.model_extra or {}).get("h") or 1
        bild = _grid_png(raster[0], raster[1], item.x, item.y, int(breite), int(hoehe))
        zeilen.append(f'<img src="data:image/png;base64,{bild}">')
    elif tab_type is not None:
        zeilen.append("Fixed slots, no free grid — find it with Ctrl+F in the game.")
    return "<br>".join(zeilen)


# Farben des Mini-Rasters. Das Bild bringt seinen eigenen Grund mit und
# hängt damit nicht von der Tooltip-Palette ab. Gerechnet (WCAG):
# leere Zelle gegen Gitterlinie 1,75:1 — das Gitter ist zu sehen, drängt
# sich aber nicht vor —, Item gegen leere Zelle 4,56:1.
GRID_BACKGROUND = "#161616"
GRID_CELL = "#404040"
GRID_ITEM = "#e0a030"

# Bildbreite des Rasters in Pixeln (ungefähr): 12 Spalten zu je 12 px,
# 24 zu je 6 px — Normal- und Quad-Fach erscheinen damit gleich groß, wie
# im Spiel. Mit 120 px waren die Quad-Zellen (5 px) nativ gerade noch zu
# erkennen.
GRID_PIXELS = 144


@lru_cache(maxsize=512)
def _grid_png(cols: int, rows: int, x: int, y: int, w: int, h: int) -> str:
    """Das Raster als PNG, Base64-kodiert für ``<img src="data:…">``."""
    zelle = max(4, GRID_PIXELS // max(cols, rows))
    bild = QPixmap(cols * zelle + 1, rows * zelle + 1)
    bild.fill(QColor(GRID_BACKGROUND))
    maler = QPainter(bild)
    for spalte in range(cols):
        for zeile in range(rows):
            maler.fillRect(spalte * zelle + 1, zeile * zelle + 1, zelle - 1, zelle - 1,
                           QColor(GRID_CELL))
    w = max(1, min(w, cols - x))
    h = max(1, min(h, rows - y))
    maler.fillRect(QRect(x * zelle + 1, y * zelle + 1, w * zelle - 1, h * zelle - 1),
                   QColor(GRID_ITEM))
    maler.end()
    daten = QByteArray()
    puffer = QBuffer(daten)
    puffer.open(QIODevice.OpenModeFlag.WriteOnly)
    bild.save(puffer, "PNG")
    return base64.b64encode(bytes(daten)).decode("ascii")
