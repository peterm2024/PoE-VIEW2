"""Aus welchen Affixen besteht ein magisches oder seltenes Item? (§4.83)

Die API nennt nur die Zeilen auf dem Item, nicht die Mods dahinter und auch
nicht ihre Mindeststufe. Für den Dust (§4.82) zählt genau die. Hier wird sie
aus RePoE erschlossen: Gesucht sind alle Kombinationen von Präfixen und
Suffixen, die auf dieser Basis bei diesem Item-Level rollen können und
zusammen genau diese Zeilen ergeben.

Die Tier-Leitern des Mod-Albums (§4.53) genügen dafür nicht: Sie kennen nur
Mods mit einer einzigen Zeile, und ein Wert wie "+30 to Armour" kann auch die
Summe aus einem reinen und einem Hybrid-Mod sein.

Passen mehrere Kombinationen mit verschiedenem Ergebnis, lässt sich nicht
sagen, welche es war: ``score_of`` nennt dann keines.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import NamedTuple

from poe_view.api.models import Item, strip_links

_ZAHL = re.compile(r"[+-]?\(\s*[+-]?[\d.]+\s*-\s*[+-]?[\d.]+\s*\)|[+-]?\d+(?:\.\d+)?")
_SPANNE = re.compile(r"([+-]?)\(\s*([+-]?[\d.]+)\s*-\s*([+-]?[\d.]+)\s*\)")
# Bis hierher gilt ein Wert als getroffen: Das Spiel zeigt höchstens zwei
# Nachkommastellen.
_TOLERANZ = 0.02
# Mehr Schritte braucht kein gewöhnliches Item (Peters Bestand, 2026-12-27);
# darüber gilt es als nicht bestimmbar statt die Tabelle aufzuhalten.
_MAX_SCHRITTE = 4000
# Ältere Items tragen noch den früheren Wortlaut.
_FRUEHER = {"#% increased Rarity of Items found": "#% to Item Rarity"}

Spanne = tuple[float, float]


def identity(zeile: str) -> str:
    """Eine Mod-Zeile ohne ihre Zahlen, aus der API ("+28 to maximum Life")
    wie aus RePoE ("+(20-30) to maximum Life")."""
    return _ZAHL.sub("#", zeile).strip()


def _spanne(zahl: str) -> Spanne:
    if treffer := _SPANNE.fullmatch(zahl):
        vorzeichen = -1.0 if treffer[1] == "-" else 1.0
        a, b = float(treffer[2]) * vorzeichen, float(treffer[3]) * vorzeichen
        return min(a, b), max(a, b)
    return float(zahl), float(zahl)


def _lesen(zeile: str) -> tuple[str, tuple[Spanne, ...]]:
    ident = identity(zeile)
    return _FRUEHER.get(ident, ident), tuple(_spanne(z) for z in _ZAHL.findall(zeile))


class Affix(NamedTuple):
    key: str
    prefix: bool
    groups: frozenset[str]
    level: int                              # die Mindeststufe
    lines: dict[str, tuple[Spanne, ...]]
    spawn_weights: list[dict]
    crafted_on: frozenset[str] | None       # Werkbank: Item-Klassen, sonst None
    special: bool                           # Essenz- und enthüllte Mods


def score(level: int) -> int:
    """Punkte eines Mods für den Dust; Formel von Kubuxu über poewiki.net,
    an vier Items gegen Rogs Vorschau geprüft."""
    return int(5.4 * 1.05 ** level + 0.52)


class Affixes:
    """Alle Affixe für Ausrüstung aus RePoE, nach Zeile nachschlagbar."""

    def __init__(self, mods: dict, base_items: dict, bench: list | None = None) -> None:
        self._bases = {b["name"]: (frozenset(b.get("tags") or ()), b.get("item_class", ""))
                       for b in base_items.values() if b.get("name")}
        rezepte: dict[str, set[str]] = defaultdict(set)
        for rezept in bench or ():
            if mod := (rezept.get("actions") or {}).get("add_explicit_mod"):
                rezepte[mod].update(rezept.get("item_classes") or ())
        self._by_line: dict[str, list[Affix]] = defaultdict(list)
        for key, mod in mods.items():
            affix = self._affix(key, mod, rezepte)
            if affix is not None:
                for zeile in affix.lines:
                    self._by_line[zeile].append(affix)
        self._merker: dict[tuple, int | None] = {}

    @staticmethod
    def _affix(key: str, mod: dict, rezepte: dict[str, set[str]]) -> Affix | None:
        domain, art, text = mod.get("domain"), mod.get("generation_type"), mod.get("text")
        # "Royale" war ein eigener Spielmodus; auf gewöhnlichen Items liegen
        # seine Mods nie, ihre Werte überschneiden sich aber mit den echten.
        if (domain not in ("item", "crafted", "unveiled") or art not in ("prefix", "suffix")
                or not text or "Royale" in key):
            return None
        return Affix(key, art == "prefix", frozenset(mod.get("groups") or (key,)),
                     mod.get("required_level", 0),
                     dict(_lesen(strip_links(z)) for z in text.split("\n")),
                     mod.get("spawn_weights") or [],
                     # Ohne Rezept bleibt die Menge leer: Das gibt es nicht mehr.
                     frozenset(rezepte.get(key, ())) if domain == "crafted" else None,
                     domain == "unveiled" or bool(mod.get("is_essence_only")))

    def score_of(self, item: Item) -> int | None:
        """Die Punkte aller Mods zusammen (§``score``), ``None``, wenn sie
        sich nicht eindeutig bestimmen lassen."""
        flags = (item.model_extra or {}).get("explicitModsFlags") or ()
        zeilen: dict[tuple[str, bool], tuple[Spanne, ...]] = {}
        for nr, mod in enumerate(item.explicit_mods):
            werkbank = nr < len(flags) and "crafted" in flags[nr]
            for zeile in mod.split("\n"):
                ident, werte = _lesen(zeile)
                zeilen[(ident, werkbank)] = werte
        basis = self._bases.get(item.baseType)
        if not zeilen or basis is None:
            return None
        merker = (item.baseType, item.ilvl, item.frameType, tuple(sorted(zeilen.items())))
        if merker not in self._merker:
            self._merker[merker] = self._loesen(zeilen, *basis, item.ilvl or 0,
                                                1 if item.frameType == 1 else 3)
        return self._merker[merker]

    def _loesen(self, zeilen, tags: frozenset[str], klasse: str, ilvl: int,
                hoechstens: int) -> int | None:
        # Erst nur, was auf dieser Basis von selbst rollt; dann mit Essenzen
        # und enthüllten Mods; zuletzt mit allem (Delve, Incursion, Einfluss).
        for stufe in range(3):
            suche = _Suche(self._kandidaten(zeilen, tags, klasse, ilvl, stufe),
                           zeilen, hoechstens)
            if suche.summen or suche.fertig:
                return next(iter(suche.summen)) if len(suche.summen) == 1 else None
        return None

    def _kandidaten(self, zeilen, tags, klasse, ilvl, stufe) -> dict[tuple, list[Affix]]:
        from poe_view.services.mod_knowledge import _eligible

        def moeglich(affix: Affix, werkbank: bool) -> bool:
            if (affix.crafted_on is not None) != werkbank:
                return False
            for zeile, spannen in affix.lines.items():
                werte = zeilen.get((zeile, werkbank))
                if werte is None or len(werte) != len(spannen) or any(
                        s[0] > w[0] + _TOLERANZ for s, w in zip(spannen, werte)):
                    return False
            if werkbank:
                return klasse in affix.crafted_on
            if affix.level > ilvl:
                return False
            if stufe == 2 or (stufe == 1 and affix.special):
                return True
            return not affix.special and _eligible(affix.spawn_weights, tags)

        return {(zeile, werkbank): [a for a in self._by_line.get(zeile, ())
                                    if moeglich(a, werkbank)]
                for zeile, werkbank in zeilen}


class _Suche:
    """Kombinationen, deren Spannen sich zu den Zeilen aufaddieren. Beim
    zweiten verschiedenen Ergebnis ist Schluss (``fertig``)."""

    def __init__(self, kandidaten, zeilen, hoechstens: int) -> None:
        self._kandidaten, self._zeilen, self._hoechstens = kandidaten, zeilen, hoechstens
        self._gesehen: set[frozenset[str]] = set()
        self.summen: set[int] = set()
        self.fertig = False
        if all(kandidaten.values()):
            self._weiter([], {})
            if len(self._gesehen) >= _MAX_SCHRITTE:
                self.summen, self.fertig = set(), True

    def _weiter(self, wahl: list[Affix], summe: dict) -> None:
        offen = None
        for schluessel, werte in self._zeilen.items():
            bisher = summe.get(schluessel)
            if bisher is None:
                offen = offen or schluessel
                continue
            for (tief, hoch), (wert, _) in zip(bisher, werte):
                if tief > wert + _TOLERANZ:
                    return
                if hoch < wert - _TOLERANZ:
                    offen = offen or schluessel
        if offen is None:
            self.summen.add(sum(score(a.level) for a in wahl))
            self.fertig = len(self.summen) > 1
            return
        for affix in self._kandidaten[offen]:
            if self.fertig:
                return
            if (sum(a.prefix == affix.prefix for a in wahl) >= self._hoechstens
                    or any(a.groups & affix.groups for a in wahl)):
                continue
            neu = frozenset([affix.key, *(a.key for a in wahl)])
            if neu in self._gesehen or len(self._gesehen) >= _MAX_SCHRITTE:
                continue
            self._gesehen.add(neu)
            danach = dict(summe)
            for zeile, spannen in affix.lines.items():
                schluessel = (zeile, affix.crafted_on is not None)
                alt = danach.get(schluessel)
                danach[schluessel] = spannen if alt is None else tuple(
                    (a[0] + b[0], a[1] + b[1]) for a, b in zip(alt, spannen))
            self._weiter([*wahl, affix], danach)
