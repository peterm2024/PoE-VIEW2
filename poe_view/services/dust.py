"""Wie viel Thaumaturgic Dust ein Unique bei Rog bringt (§4.82).

    A    = floor(500 * Wert * (1 + 0.02 * Qualität
                               + 0.5 * (Einflüsse + verdorbene Implicits)))
    Dust = floor(A * clamp(iLvl - 64, 1, 20) / 4)

Werte und Aufschläge: poedb.tw ("Kingsmarch", Tabelle "Disenchant"). Gerundet
wird dort anders; die Reihenfolge hier (erst die Aufschläge, abrunden, dann
das Item-Level) nennt poewiki.net für magische und seltene Items. Nur so
treffen alle neun Anzeigen von Rog, die Peter am 2026-12-27 verglichen hat.
Der Aufschlag für Einfluss war nicht darunter.

Magische und seltene Items (``rare_dust``): poewiki.net nach Tests von
Kubuxu, mit Punkten je Mod nach dessen Mindeststufe (§services/affixes.py):

    A    = floor(3 * Punkte * (1 + 0.02 * Qualität + 0.5 * verdorbene Implicits))
    Dust = floor(A * Prozent(iLvl) / 100)

Fünf Items gegen Rog geprüft (Peter, 2026-12-27 bis 12-29), eines mit
Werkbank-Mod, eines mit einem verdorbenen Implicit.
"""

from __future__ import annotations

import functools
import re
from typing import NamedTuple

from poe_view.api.models import Item, get_property_value, is_map, item_category
from poe_view.services.affixes import Affixes, read_line
from poe_view.services.copied_mods import CopiedMods

_FOULBORN = "Foulborn "
# Trägt eigene Implicits statt derer seiner Basis. Sonst kam unter Peters
# 12.600 Uniques (2026-12-26) kein fremdes Implicit vor, das nicht aus dem
# Verderben stammte.
_EIGENE_IMPLICITS = frozenset({"Eyes of the Greatwolf"})


class Dust(NamedTuple):
    """Der Dust und woraus er sich ergibt."""

    total: int
    base: float             # Wert des Uniques in der Tabelle
    level_factor: int       # 1 (iLvl 65 und darunter) bis 20 (iLvl 84 und mehr)
    quality: int
    influences: int
    corrupted_implicits: int


def _qualitaet(item: Item) -> int:
    zahl = re.search(r"\d+", get_property_value(item, "Quality") or "")
    return int(zahl.group()) if zahl else 0


@functools.cache
def _von_basen() -> frozenset[str]:
    from poe_view.services.dust_table import BASE_IMPLICITS
    return frozenset(z for zeilen in BASE_IMPLICITS.values() for z in zeilen)


def corrupted_implicits(item: Item) -> int:
    """Wie viele Implicits aus dem Verderben stammen: die, die die Basis von
    Haus aus nicht hat. Die API sagt es nicht. GGG hat Basen geändert, ältere
    Items tragen noch das frühere Implicit; daran zu erkennen, dass andere
    Basen es haben, eine Vaal Orb es aber nicht gibt. Synthetisierte Items
    tragen eigene, davon unterscheiden lässt sich dort nichts."""
    if (not item.corrupted or (item.model_extra or {}).get("synthesised")
            or item.name in _EIGENE_IMPLICITS):
        return 0
    from poe_view.services.dust_table import BASE_IMPLICITS, CORRUPTED_IMPLICITS
    eigene = BASE_IMPLICITS.get(item.baseType, ())
    return sum(any(z not in eigene and (z in CORRUPTED_IMPLICITS or z not in _von_basen())
                   for z in (read_line(zeile)[0] for zeile in mod.split("\n")))
               for mod in item.implicit_mods)


def dust_for(item: Item) -> Dust | None:
    """``None``, wenn das Item kein Unique mit bekanntem Wert ist — auch
    unidentifiziert, dann fehlt der Name. Unique-Maps und
    -Flaschen stehen bei poedb mit Wert, aber Rog nimmt sie nicht an (Peter,
    2026-12-27)."""
    from poe_view.services.dust_table import UNIQUES
    if (item.frameType != 3 or not item.identified or is_map(item)
            or item_category(item) == "Flask"):
        return None
    wert = UNIQUES.get(item.name)
    if wert is None:
        # "Foulborn Tulborn" steht nur als "Tulborn" in der Tabelle.
        wert = UNIQUES.get(item.name.removeprefix(_FOULBORN))
    if wert is None:
        return None
    stufe = min(20, max(1, (item.ilvl or 0) - 64))
    qualitaet = _qualitaet(item)
    einfluesse = (item.model_extra or {}).get("influences")
    n_einfluss = sum(bool(an) for an in einfluesse.values()) if isinstance(einfluesse, dict) else 0
    n_verdorben = corrupted_implicits(item)
    # Ganze Zahlen, sonst entscheidet ein Rechenfehler übers Abrunden.
    prozent = 100 + 50 * (n_einfluss + n_verdorben) + 2 * qualitaet
    gesamt = round(500 * wert) * prozent // 100 * stufe // 4
    return Dust(gesamt, wert, stufe, qualitaet, n_einfluss, n_verdorben)


class RareDust(NamedTuple):
    lowest: int             # beide gleich, wenn der Dust feststeht
    highest: int
    scores: tuple[int, int]     # Punkte aller Mods, mindestens und höchstens
    level_percent: int      # 50 (bis iLvl 46) bis 500 (ab iLvl 84)
    quality: int
    copied: bool = False    # die Mods nannte das Spiel selbst (§copied_mods)
    corrupted_implicits: int = 0


def rare_dust(item: Item, affixes: Affixes | None,
              copied: CopiedMods | None = None) -> RareDust | None:
    """Lassen sich die Zeilen verschieden auf Mods aufteilen, steht nur die
    Spanne fest. ``None``, wenn gar keine Aufteilung passt oder das Item etwas
    trägt, wovon nicht gemessen ist, wie es zählt (Einfluss, Eldritch- und
    synthetisierte Implicits)."""
    if affixes is None or item.frameType not in (1, 2) or not item.identified or is_map(item):
        return None
    extra = item.model_extra or {}
    if any(extra.get(k) for k in ("influences", "searing", "tangled", "synthesised")):
        return None
    genau = copied.scores_of(item, affixes) if copied is not None else None
    punkte = genau or affixes.scores_of(item)
    if punkte is None:
        return None
    stufe = item.ilvl or 0
    prozent = (50 if stufe <= 46 else 50 + 50 * (stufe - 46) // 22 if stufe < 68
               else min(500, 100 + 25 * (stufe - 68)))
    qualitaet = _qualitaet(item)
    verdorben = corrupted_implicits(item)
    aufschlag = 100 + 2 * qualitaet + 50 * verdorben
    wenig, viel = (3 * p * aufschlag // 100 * prozent // 100 for p in punkte)
    return RareDust(wenig, viel, punkte, prozent, qualitaet, genau is not None, verdorben)


class DustCell(NamedTuple):
    """Eine Zelle der Dust-Spalten von Item-Liste und Verlauf."""

    total: int          # bei einer Spanne die Mitte; danach wird sortiert
    spread: int         # so weit kann es davon abweichen, meist 0
    tooltip: str

    @property
    def text(self) -> str:
        """Ohne Tausendertrennzeichen: Der Spaltenfilter läse "10,748" als
        10,748."""
        return f"{self.total} ±{_grob(self.spread)}" if self.spread else str(self.total)


def _grob(zahl: int) -> str:
    """Zwei Stellen genügen: 1989 wird "2k", 1450 "1.4k", 447 "450"."""
    rund = round(zahl, 2 - len(str(zahl))) if zahl >= 100 else zahl
    return f"{rund / 1000:g}k" if rund >= 1000 else str(rund)


def dust_cell(item: Item, affixes: Affixes | None,
              copied: CopiedMods | None = None) -> DustCell | None:
    """Zahl und Erklärung für die Dust-Spalten."""
    if (unique := dust_for(item)) is not None:
        return DustCell(unique.total, 0, explain(unique, item.ilvl))
    selten = rare_dust(item, affixes, copied)
    if selten is None:
        return None
    # Peter, 2026-12-29: "Nimm den Mittelwert 6234 und schreibe dahinter +- ~2k"
    mitte = (selten.lowest + selten.highest) // 2
    offen = selten.highest > selten.lowest
    dust = f"{selten.lowest:,} to {selten.highest:,}" if offen else f"{mitte:,}"
    punkte = "{} to {}".format(*selten.scores) if offen else selten.scores[0]
    text = (f"Dust {dust} (modifiers: {punkte} points, "
            f"item level {item.ilvl or 0}: {selten.level_percent}%")
    if selten.quality:
        text += f", quality {selten.quality}%: +{2 * selten.quality}%"
    if n := selten.corrupted_implicits:
        text += f", {n} corrupted implicit{'s' if n > 1 else ''}: +{50 * n}%"
    text += ")"
    if selten.copied:
        text += "\nModifiers as copied from the game."
    elif offen:
        text += "\nMore than one set of modifiers fits the lines on this item."
    return DustCell(mitte, selten.highest - mitte, text)


def explain(dust: Dust, ilvl: int | None) -> str:
    """Für den Tooltip, englisch: woraus sich die Zahl ergibt."""
    teile = [f"item level {ilvl or 0}: {dust.level_factor} of 20"]
    if dust.quality:
        teile.append(f"quality {dust.quality}%: +{2 * dust.quality}%")
    for anzahl, was in ((dust.influences, "influence"),
                        (dust.corrupted_implicits, "corrupted implicit")):
        if anzahl:
            teile.append(f"{anzahl} {was}{'s' if anzahl > 1 else ''}: +{50 * anzahl}%")
    return f"Dust {dust.total:,} ({', '.join(teile)})"
