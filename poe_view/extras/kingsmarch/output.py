"""Was ein Arbeiter je Stunde schafft, und ob das den Lohn wert ist (§4.84).

Peter, 2026-12-27: "wieviel pro Stunde erledigt wird und ob sich das rentiert
mit diesem Arbeiter oder ob der Arbeiter lieber idlen soll".

Eine Tabelle der Raten gibt es nirgends, sie stammt aus Peters Bildern: 135
Verisium je Stunde schürft Rang I, 367 schmilzt Rang IV; 1.470 Crimson Iron
schmilzt Rang IV, 918 Orichalcum und 740 Amber Rang III, 245 Blue Zanthimum
erntet Rang IV. Durch ``WORK`` geteilt bleibt die Rate von Rang I, auf 0,3 % gleich.
Bismuth folgt aus den angezeigten Restzeiten. Dass Bergleute auch die anderen
Erze so schnell schaffen wie Schmelzer, passt zu einer Restzeit auf 1,5 %.

Der Maßstab ist der Shipment Value (poewiki.net), denn verschickt wird am Ende
alles. Beim Schmelzen zählt nur, was der Barren mehr wert ist als das Erz.
Fürs Segeln, Kartenlaufen und Entzaubern gibt es keine solche Zahl.
"""

from __future__ import annotations

from typing import NamedTuple

from poe_view.extras.kingsmarch.recruits import WORK


class Ore(NamedTuple):
    name: str
    rate: float                 # Stück je Stunde mit Rang I, schürfen wie schmelzen
    ore: int                    # Shipment Value
    bar: int


# In der Reihenfolge des Spiels, von oben nach unten. Bearbeitet wird von
# unten nach oben (Peter: "vom Höchsten zum niedrigsten").
ORES = (Ore("Crimson Iron", 540, 4, 16), Ore("Orichalcum", 448, 5, 22),
        Ore("Amber", 360, 7, 30), Ore("Bismuth", 225, 12, 50), Ore("Verisium", 135, 22, 90))
# poewiki.net: Alle Feldfrüchte bringen in derselben Zeit denselben Wert.
_CROP, _CROP_RATE, _CROP_VALUE = "Zanthimum", 90, 24
UNKNOWN, NOTHING = -2, -1       # statt einer Nummer: nicht erkannt; keins mehr da
_MIDDLE = 2                     # Amber liegt beim Wert je Stunde in der Mitte


class Output(NamedTuple):
    what: str                   # "" = welches Erz, ist nicht bekannt
    per_hour: float
    value: float                # Shipment Value je Stunde

    def per_gold(self, wage: int) -> float:
        return self.value / max(wage, 1)

    def per_thousand(self, wage: int) -> float:
        """Gold Lohn für 1.000 Barren, Erze oder Feldfrüchte."""
        return 1000 * wage / self.per_hour


def output(job: str, rank: int, ore: int = len(ORES) - 1) -> Output | None:
    """``ore``: Nummer in ``ORES``. ``None`` für Berufe ohne zählbaren Ertrag."""
    if job == "Farming":
        menge = _CROP_RATE * WORK[rank - 1]
        return Output(_CROP, menge, menge * _CROP_VALUE)
    if job not in ("Mining", "Smelting"):
        return None
    erz = ORES[ore if ore >= 0 else _MIDDLE]
    menge = erz.rate * WORK[rank - 1]
    return Output(erz.name if ore >= 0 else "", menge, menge * (erz.ore if job == "Mining" else erz.bar - erz.ore))
