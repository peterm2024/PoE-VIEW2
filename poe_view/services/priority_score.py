"""Ein Teil an der Prioritätenliste seines Platzes messen (ARCHITEKTUR §4.69).

Peter, 2026-12-15: "Wir sollten ... auch irgendwie sichtbar machen,
wieviele Attribute von den gewünschten auf einem Item liegen (evtl: Grün:
2 Stats, Blau: 3 Stats, Weiß: 4+ Stats). Und die Intensität der Farben
sagt etwas über die Power der Stats aus."

Je Eintrag der Liste: wie viel des Ziels ist erreicht?
* **Mit Ziel** ("≥ 70 Life") zählt er ab ``HIT_SHARE`` des Ziels als
  Treffer. "> 70" ist ein Wunsch, keine Grenze — 69 Life sind nicht
  nichts. Was auf diesem Charakter-Level noch gar nicht rollen kann,
  senkt das Ziel auf den besten erreichbaren Wert.
* **Ohne Ziel** ("Chaos Res") zählt er ab ``BARE_SHARE`` dessen, was auf
  diesem Level möglich ist. Ganz ohne Schwelle wurde ein Schild mit 12 %
  des möglichen Life und 8 % der möglichen Fire Res zum grünen Teil.

Drei Antworten daraus: die Zahl der Treffer (Farbe), ihre Stärke
(Intensität) und Punkte für den Vergleich zweier Teile.

Reine Funktionen ohne Qt.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from poe_view.api.models import Item, get_property_value, item_category
from poe_view.services import slot_priorities
from poe_view.services.mod_collection import mod_identity, mod_values
from poe_view.services.slot_priorities import SlotPriorities, Stat, Wish

HIT_SHARE = 0.7
BARE_SHARE = 1 / 3

# Wie viel ein Eintrag weniger wiegt als der über ihm, und was über das
# Ziel hinaus noch zählt. Beides an Peters Old-Fächern geeicht (§4.69).
RANK_STEP = 0.08
MIN_WEIGHT = 0.3
BEYOND_GOAL = 0.25

def slot_of(item: Item) -> str | None:
    """Auf welchen Platz (Listenschlüssel) dieses Teil gehört."""
    return slot_priorities.slot_of_item(item_category(item) or "",
                                        item.baseType or item.typeLine)


def rank_weight(index: int) -> float:
    """Das Gewicht des Eintrags an dieser Stelle der Liste (0 = oben)."""
    return max(MIN_WEIGHT, 1.0 - RANK_STEP * index)


@dataclass
class Part:
    """Ein Eintrag der Liste an diesem Teil gemessen."""
    wish: Wish
    weight: float
    value: float = 0.0            # was auf dem Teil steht, 0 = nichts davon
    goal: float | None = None     # das Ziel in Zahlen, ans Level angepasst
    share: float = 0.0            # Wert ÷ Ziel (ohne Ziel: ÷ Höchstwert), auch über 1
    hit: bool = False

    @property
    def points(self) -> float:
        anteil = self.share if self.share <= 1 else 1 + (self.share - 1) * BEYOND_GOAL
        return self.weight * anteil


@dataclass
class Rating:
    slot: str
    parts: list[Part] = field(default_factory=list)

    @property
    def hits(self) -> int:
        return sum(p.hit for p in self.parts)

    @property
    def strength(self) -> float:
        """Wie gut die Treffer sind, 0 bis 1 — gewichtet nach ihrem Platz
        in der Liste. Was fehlt, zählt hier nicht: Das sagt die Anzahl."""
        treffer = [p for p in self.parts if p.hit]
        gewicht = sum(p.weight for p in treffer)
        return sum(min(1.0, p.share) * p.weight for p in treffer) / gewicht if gewicht else 0.0

    @property
    def points(self) -> float:
        return sum(p.points for p in self.parts)

    @property
    def full_points(self) -> float:
        """Was ein Teil brächte, das jedes Ziel genau trifft."""
        return sum(p.weight for p in self.parts)

    def part_for(self, line: str) -> Part | None:
        """Der Eintrag, zu dem diese Zeile beiträgt: ein Mod oder ein
        Hauptwert ("Body Armour: Armour 668"). Passt sie zu mehreren
        ("Fire and Chaos Resistances"), der oberste, der ein Treffer ist."""
        identitaet = mod_identity(line)
        passend = [p for p in self.parts if (s := slot_priorities.stat(p.wish.stat))
                   and (identitaet in s.identities
                        or (s.item_property and identitaet.endswith(f": {s.item_property} #")))]
        return next((p for p in passend if p.hit), passend[0] if passend else None)


def _value(item: Item, s: Stat) -> float:
    if s.item_property:
        text = (get_property_value(item, s.item_property) or "").replace(",", "")
        werte = mod_values(text)
        return werte[0] if werte else 0.0
    werte = [((slot_priorities.line_value(mod_values(zeile)) or 0.0), mod_identity(zeile))
             for zeile in (*item.implicit_mods, *item.explicit_mods)
             if mod_identity(zeile) in s.identities]
    if s.combine == "max":
        return max((wert for wert, _ in werte), default=0.0)
    if s.combine == "elements":
        return sum(wert * slot_priorities.elements_in(i) for wert, i in werte)
    return sum(wert for wert, _ in werte)


def _best(s: Stat, category: str, level: int, knowledge) -> float | None:
    if knowledge is None:
        return None
    werte = [w for i in s.identities
             if (w := knowledge.best_value(i, category, level)) is not None]
    # Der erste Name ist der Maßstab ("Fire Resistance", nicht "all
    # Elemental"); nur bei gleichwertigen Schreibweisen zählt der höchste.
    if s.key in ("fire_gems", "min_charges", "phys_red"):
        return max(werte, default=None)
    return werte[0] if werte else None


def _goal(wish: Wish, s: Stat, slot: str, category: str, best: float | None,
          knowledge) -> float | None:
    ziel = wish.value
    if wish.tier is not None:
        stufen = slot_priorities.ladder(s, slot, knowledge, category)
        ziel = stufen[-min(wish.tier, len(stufen))].low if stufen else None
    if ziel is not None and best is not None and best > 0:
        ziel = min(ziel, best)
    return ziel


def rate(item: Item, priorities: SlotPriorities, level: int, knowledge) -> Rating | None:
    """Das Teil an der Liste seines Platzes. ``None``, wenn es auf keinen
    Platz gehört oder für ihn keine Liste da ist."""
    slot = slot_of(item)
    wuensche = priorities.slots.get(slot or "")
    if not slot or not wuensche:
        return None
    kategorie = item_category(item) or ""
    ergebnis = Rating(slot)
    for i, wish in enumerate(wuensche):
        s = slot_priorities.stat(wish.stat)
        teil = Part(wish, rank_weight(i))
        ergebnis.parts.append(teil)
        if s is None:
            continue
        teil.value = _value(item, s)
        bester = _best(s, kategorie, level, knowledge)
        teil.goal = _goal(wish, s, slot, kategorie, bester, knowledge)
        bezug = teil.goal if teil.goal is not None else bester
        if bezug:
            teil.share = teil.value / bezug
            teil.hit = teil.share >= (HIT_SHARE if teil.goal is not None else BARE_SHARE)
        elif teil.value > 0:          # kein Maßstab bekannt: Hauptsache, er ist drauf
            teil.share, teil.hit = 1.0, True
    return ergebnis


def explain(rating: Rating) -> str:
    """Der Tooltip der Spalte: jeder Eintrag der Liste, oben das
    Wichtigste — was drauf ist, was fehlt."""
    zeilen = [f"{rating.hits} of {len(rating.parts)} priorities"
              f" — {slot_priorities.SLOTS[rating.slot]}"]
    for teil in rating.parts:
        s = slot_priorities.stat(teil.wish.stat)
        einheit = "%" if s and s.percent else ""
        name = s.label if s else teil.wish.stat
        ziel = f" (goal {teil.goal:g}{einheit})" if teil.goal is not None else ""
        if not teil.value:
            zeilen.append(f"–  {name}{ziel}")
        else:
            marke = "✓" if teil.hit else "·"
            zeilen.append(f"{marke}  {teil.value:g}{einheit} {name}{ziel}")
    return "\n".join(zeilen)
