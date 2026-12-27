"""Wie viel Thaumaturgic Dust ein Unique bei Rog bringt (§4.82).

    A    = floor(500 * Wert * (1 + 0.02 * Qualität
                               + 0.5 * (Einflüsse + verdorbene Implicits)))
    Dust = floor(A * clamp(iLvl - 64, 1, 20) / 4)

Werte und Aufschläge: poedb.tw ("Kingsmarch", Tabelle "Disenchant"). Gerundet
wird dort anders; die Reihenfolge hier (erst die Aufschläge, abrunden, dann
das Item-Level) nennt poewiki.net für magische und seltene Items. Nur so
treffen alle neun Anzeigen von Rog, die Peter am 2026-12-27 verglichen hat.
Der Aufschlag für Einfluss war nicht darunter.

Nur Uniques: Bei magischen und seltenen Items hängt der Wert an der
Mindeststufe jedes Mods, und die nennt die API nicht.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from poe_view.api.models import Item, get_property_value, is_map

_ZAHL = re.compile(r"[+-]?\(\s*[+-]?[\d.]+\s*-\s*[+-]?[\d.]+\s*\)|[+-]?\d+(?:\.\d+)?")
_FOULBORN = "Foulborn "
# Trägt eigene Implicits statt derer seiner Basis. Sonst kam unter Peters
# 12.600 Uniques (2026-12-26) kein fremdes Implicit vor, das nicht aus dem
# Verderben stammte.
_EIGENE_IMPLICITS = frozenset({"Eyes of the Greatwolf"})


def identity(zeile: str) -> str:
    """Eine Mod-Zeile ohne ihre Zahlen, aus der API ("+28 to maximum Life")
    wie aus RePoE ("+(20-30) to maximum Life")."""
    return _ZAHL.sub("#", zeile).strip()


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


def corrupted_implicits(item: Item) -> int:
    """Wie viele Implicits aus dem Verderben stammen: die, die die Basis von
    Haus aus nicht hat. Die API sagt es nicht. Synthetisierte Uniques tragen
    eigene, davon unterscheiden lässt sich dort nichts."""
    if (not item.corrupted or (item.model_extra or {}).get("synthesised")
            or item.name in _EIGENE_IMPLICITS):
        return 0
    from poe_view.extras.kingsmarch.dust_table import BASE_IMPLICITS
    eigene = BASE_IMPLICITS.get(item.baseType, ())
    return sum(any(identity(zeile) not in eigene for zeile in mod.split("\n"))
               for mod in item.implicit_mods)


def dust_for(item: Item) -> Dust | None:
    """``None``, wenn das Item kein Unique mit bekanntem Wert ist — auch
    unidentifiziert, dann fehlt der Name. Unique-Maps stehen bei poedb mit
    Wert, aber Rog nimmt keine Maps an (Peter, 2026-12-27)."""
    from poe_view.extras.kingsmarch.dust_table import UNIQUES
    if item.frameType != 3 or not item.identified or is_map(item):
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
