"""Die Mods eines Items, wie das Spiel selbst sie nennt (§4.96).

Strg+Alt+C kopiert im Spiel ein Item samt Namen, Stufe und Spanne jedes
Affixes. Die API liefert nur die zusammengezählten Zeilen, aus denen sich die
Affixe nicht immer eindeutig erschließen lassen (§4.83).

Aufgehoben wird der Text, wie er kam, in ``copied-mods.json``. Gefunden wird
er am Inhalt des Items: Nach jedem Umbau stimmen die Zeilen nicht mehr überein
und der alte Text gilt nicht mehr.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from poe_view import config
from poe_view.api.models import Item
from poe_view.services.affixes import TOLERANCE, Affixes, Spanne, read_line
from poe_view.services.atomic_json import write_json

log = logging.getLogger(__name__)

# { Prefix Modifier "Vigorous" (Tier: 3) — Life }
_KOPF = re.compile(r'\{ (.*?)\b(Prefix|Suffix) Modifier(?: "([^"]*)")?(?: \((?:Tier|Rank): (\d+)\))?')
# +157(145-159): der Wurf und seine Spanne
_WURF = re.compile(r"([+-]?\d+(?:\.\d+)?)\(([+-]?\d+(?:\.\d+)?)-([+-]?\d+(?:\.\d+)?)\)")
_ANHANG = re.compile(r"(?: \((?:crafted|fractured|augmented)\)| — Unscalable Value)+$")


class CopiedMod(NamedTuple):
    prefix: bool
    name: str
    tier: int               # 0, wenn das Spiel keine nennt
    crafted: bool
    lines: tuple[str, ...]  # mit Spanne: "+157(145-159) to maximum Life"

    @property
    def rolled(self) -> dict[str, tuple[Spanne, ...]]:
        """Die Zeilen mit den gewürfelten Werten."""
        return dict(read_line(_WURF.sub(r"\1", z)) for z in self.lines)

    @property
    def ranges(self) -> dict[str, tuple[Spanne, ...]]:
        """Dieselben Zeilen mit den Spannen, wie RePoE sie führt."""
        return dict(read_line(_WURF.sub(_nur_spanne, z)) for z in self.lines)

    @property
    def text(self) -> str:
        """Für die Anzeige: "+157 (145–159) to maximum Life"."""
        return ", ".join(_WURF.sub(r"\1 (\2–\3)", z) for z in self.lines)


def _nur_spanne(treffer: re.Match) -> str:
    wert, a, b = treffer.groups()
    vorzeichen = wert[0] if wert[0] in "+-" and a[0] not in "+-" else ""
    return f"{vorzeichen}({a}-{b})"


class CopiedItem(NamedTuple):
    names: tuple[str, ...]      # bei seltenen Name und Basis, bei magischen eine Zeile
    ilvl: int
    detailed: bool              # mit Strg+Alt+C, nicht nur Strg+C
    mods: tuple[CopiedMod, ...]

    def is_same(self, item: Item) -> bool:
        """Ob beide dasselbe Item in demselben Zustand sind."""
        return (self.names[0] == (item.name or item.typeLine) and self.ilvl == (item.ilvl or 0)
                and _gleich(_summe(m.rolled for m in self.mods),
                            _summe([dict([read_line(z)]) for mod in item.explicit_mods
                                    for z in mod.split("\n")])))


def _summe(teile) -> dict[str, tuple[float, ...]]:
    """Das Spiel nennt jeden Mod für sich, die API zählt gleiche zusammen."""
    summe: dict[str, tuple[float, ...]] = {}
    for zeilen in teile:
        for ident, werte in zeilen.items():
            bisher = summe.get(ident, (0.0,) * len(werte))
            summe[ident] = tuple(a + w[0] for a, w in zip(bisher, werte))
    return summe


def _gleich(a: dict, b: dict) -> bool:
    return a.keys() == b.keys() and all(
        len(a[k]) == len(b[k]) and all(abs(x - y) <= TOLERANCE for x, y in zip(a[k], b[k]))
        for k in a)


def parse(text: str) -> CopiedItem | None:
    """``None``, wenn das kein kopiertes Item ist."""
    zeilen = [z.strip() for z in text.strip().splitlines()]
    if not zeilen or not zeilen[0].startswith("Item Class:") or "--------" not in zeilen:
        return None
    kopf = zeilen[1:zeilen.index("--------")]
    namen = tuple(z for z in kopf if not z.startswith("Rarity:"))
    if not namen:
        return None
    ilvl = next((int(z.split(":")[1]) for z in zeilen
                 if re.fullmatch(r"Item Level: \d+", z)), 0)
    mods: list[tuple[re.Match, list[str]]] = []
    offen: list[str] | None = None
    for zeile in zeilen:
        if zeile.startswith("{"):
            treffer = _KOPF.match(zeile)
            offen = [] if treffer else None         # implizite und einzigartige nicht
            if treffer:
                mods.append((treffer, offen))
        elif not zeile or zeile == "--------":
            offen = None
        elif offen is not None and not (zeile.startswith("(") and zeile.endswith(")")):
            offen.append(_ANHANG.sub("", zeile))    # in Klammern stehen Erklärungen
    return CopiedItem(namen, ilvl, any(z.startswith("{ ") for z in zeilen), tuple(
        CopiedMod(k[2] == "Prefix", k[3] or "", int(k[4] or 0), "Crafted" in k[1], tuple(z))
        for k, z in mods))


def store_path() -> Path:
    return config.APP_DATA_DIR / "copied-mods.json"


class CopiedMods:
    """Alle übernommenen Texte. Gelesen wird die Datei einmal, beim ersten
    Zugriff."""

    def __init__(self) -> None:
        self._texte: list[dict] | None = None
        self._items: dict[str, list[tuple[dict, CopiedItem]]] = {}

    def _laden(self) -> list[dict]:
        if self._texte is None:
            self._texte = []
            try:
                roh = json.loads(store_path().read_text(encoding="utf-8"))
                eintraege = roh["items"]
            except FileNotFoundError:
                eintraege = []
            except (OSError, ValueError, KeyError, TypeError) as fehler:
                log.warning("Kopierte Mods nicht lesbar: %s", fehler)
                eintraege = []
            for eintrag in eintraege:
                if isinstance(eintrag, dict) and isinstance(eintrag.get("text"), str):
                    self._merken(eintrag)
        return self._texte

    def _merken(self, eintrag: dict) -> None:
        kopiert = parse(eintrag["text"])
        if kopiert is not None:
            self._texte.append(eintrag)
            self._items.setdefault(kopiert.names[0], []).append((eintrag, kopiert))

    def find(self, item: Item) -> CopiedItem | None:
        self._laden()
        for _eintrag, kopiert in self._items.get(item.name or item.typeLine, ()):
            if kopiert.is_same(item):
                return kopiert
        return None

    def add(self, item: Item, text: str) -> None:
        """Nur, was zu ``item`` passt. Ein schon bekannter Text dafür weicht."""
        self._laden()
        name = item.name or item.typeLine
        alt = [e for e, kopiert in self._items.get(name, ()) if kopiert.is_same(item)]
        self._texte = [e for e in self._texte if not any(e is a for a in alt)]
        self._items[name] = [(e, k) for e, k in self._items.get(name, ())
                             if not any(e is a for a in alt)]
        self._merken({"at": datetime.now().isoformat(timespec="seconds"), "text": text.strip()})
        try:
            store_path().parent.mkdir(parents=True, exist_ok=True)
            write_json(store_path(), {"version": 1, "items": self._texte})
        except OSError as fehler:
            log.warning("Kopierte Mods nicht speicherbar: %s", fehler)

    def scores_of(self, item: Item, affixes: Affixes) -> tuple[int, int] | None:
        """Punkte für den Dust wie ``Affixes.scores_of``; ``None``, wenn das
        Item nie kopiert wurde oder ein Mod nicht in den Daten steht."""
        kopiert = self.find(item)
        if kopiert is None or not kopiert.mods:
            return None
        wenig = viel = 0
        for mod in kopiert.mods:
            punkte = affixes.scores_named(item, mod.name, mod.prefix, mod.crafted, mod.ranges)
            if punkte is None:
                log.info("Kopierter Mod nicht in den Daten: %s", mod)
                return None
            wenig, viel = wenig + punkte[0], viel + punkte[1]
        return wenig, viel
