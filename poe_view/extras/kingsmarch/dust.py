"""Wie viel Thaumaturgic Dust ein Unique bei Rog bringt (§4.82).

    floor(125 * Wert * clamp(iLvl - 64, 1, 20)
          * (1 + 0.5 * (Einflüsse + verdorbene Implicits) + 2 * Qualität/100))

Formel und Werte: poedb.tw ("Kingsmarch", Tabelle "Disenchant"). poedb rundet
dabei auf Fünfer ab, Rog nicht: Sechs Anzeigen im Spiel (Peter, 2026-12-27)
treffen nur so, darunter 6.037 für 6.037,5. poewiki.net nennt dieselben
Aufschläge (je Prozent Qualität 2 %, je Einfluss und verdorbenem Implicit
50 %); die sind im Spiel noch nicht nachgesehen.

Nur Uniques: Bei magischen und seltenen Items hängt der Wert an der
Mindeststufe jedes Mods, und die nennt die API nicht.
"""

from __future__ import annotations

import math
import re
from typing import NamedTuple

from poe_view.api.models import Item, get_property_value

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
    unidentifiziert, dann fehlt der Name."""
    from poe_view.extras.kingsmarch.dust_table import UNIQUES
    if item.frameType != 3 or not item.identified:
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
    aufschlag = 1 + 0.5 * (n_einfluss + n_verdorben) + 2 * qualitaet / 100
    # 0,01 gegen Rechenfehler: 125 * 2,01 * 4 ergibt 1004,9999.
    gesamt = math.floor(125 * wert * stufe * aufschlag + 0.01)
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
