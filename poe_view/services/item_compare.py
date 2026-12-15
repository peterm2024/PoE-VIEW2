"""Ein Teil mit dem angelegten vergleichen (ARCHITEKTUR §4.68).

Peter, 2026-12-15, mit Blick auf seine "Old"-Truhenfächer (darin alles,
was er gegen Besseres getauscht hat): "In Abhängigkeit von der Stufe des
Chars bzw. des dropbaren Itemlevels die maximal erreichbaren Werte für die
verschiedenen möglichen Tiers. Dazu die aktuellen Boni der angelegten Items
und dann in Abhängigkeit der prozentualen Verbesserung berechnen."

**Stufenlos statt Top/fast Top.** Die guten Funde (§4.66) fragen "ist das
ein Top-Roll?" — für einen Fund im Inventar die richtige Frage. Zwei Teile
gegeneinander abzuwägen braucht mehr Auflösung: 52 Life gegen 79 ist kein
Unentschieden, nur weil beide unter der obersten Sprosse liegen. Jeder Mod
bringt deshalb Stufe × (Wert ÷ bester bei diesem Charakter-Level
erreichbarer Wert). Gemessen an Peters Old-Fächern: siehe §4.68.

**Anders als bei den Funden zählt hier alles, was das Teil trägt** —
Werkbank-Crafts, implizite Mods, fractured. Ein angelegtes Teil hat fast
immer einen Craft; ließe man ihn weg, verlöre es gegen jeden Drop.

**Links und Uniques bleiben draußen** (Peter, 2026-12-15): "Natürlich
sind sie die wichtigsten Attribute, aber für den Vergleich nicht
aussagekräftig, da du ja im Game selbst sofort mitbekommst, wenn ein
Six-Link dropt. Und die Links holst du dir per Crafting." Uniques: "da
ändern sich die Stats nicht und in der Regel kaufst du das Item oder du
weißt wonach du suchst" — weder als Kandidat noch als Gegner. Ein
angelegtes Unique misst sich ohnehin schlecht an der Liste: Seine
besonderen Zeilen stehen in keiner Gruppe (an den Old-Fächern waren 4 von
6 Fehlern Rares gegen angelegte Uniques).

**Attribute nur als Differenz.** Peter: "Dexterity brauchst du auf
irgendeinem Gegenstand, um deine Gems benutzen zu können" — ob ein Minus
an Dex weh tut, hängt am ganzen Charakter, nicht am Teil. Der Vergleich
zeigt es, rechnet es aber nicht ein (außer die Liste gewichtet es).

Reine Funktionen ohne Qt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from poe_view.api.models import WEAPON_CLASSES, Item, item_category, req_level
from poe_view.services import priority_score, slot_priorities
from poe_view.services.find_wishes import BRICK, IGNORE, Wishes
from poe_view.services.good_finds import MIN_POTENTIAL, POTENTIAL_SLOTS
from poe_view.services.mod_collection import mod_identity, mod_values
from poe_view.services.slot_priorities import SlotPriorities

# Die Plätze der angelegten Ausrüstung (ohne Zweitwaffen, Flasks, Jewels).
EQUIPMENT_SLOTS = frozenset({"Weapon", "Offhand", "Helm", "BodyArmour", "Gloves", "Boots",
                             "Ring", "Ring2", "Amulet", "Belt"})

# Um so viel (Anteil am Maßstab der Art, wie bei den guten Funden) muss ein
# Teil besser sein, um als Upgrade zu gelten — darunter "ähnlich".
UPGRADE_MARGIN = 0.10

UPGRADE, SIMILAR, WORSE, BRICKED = "upgrade", "similar", "worse", "brick"

# Normal, Magic, Rare — was der Vergleich kennt. Uniques (3) und Relikte (9)
# bleiben draußen, als Kandidat wie als angelegtes Teil.
COMPARABLE_FRAMES = frozenset({0, 1, 2})

_ATTRIBUT = re.compile(r"^\+?(\d+) to (Strength|Dexterity|Intelligence|all Attributes"
                       r"|Strength and Dexterity|Strength and Intelligence"
                       r"|Dexterity and Intelligence)$")
ATTRIBUTES = ("Strength", "Dexterity", "Intelligence")


@dataclass
class Part:
    """Ein Mod, über den die Liste etwas sagt."""
    label: str
    weight: float
    value: float | None     # die Zahl auf dem Teil (nur bei Mods mit einer Zahl)
    share: float            # Wert ÷ bester erreichbarer Wert, 0 ohne Bezug
    points: float


@dataclass
class Score:
    points: float = 0.0
    parts: list[Part] = field(default_factory=list)
    brick: bool = False
    attributes: dict[str, float] = field(default_factory=dict)


def mod_lines(item: Item) -> list[str]:
    """Alles, was zählt: implizite und explizite Mods (mit Crafts und
    fractured). Ohne Verzauberungen — die hängen am Helm, nicht am Fund."""
    return list(item.implicit_mods) + list(item.explicit_mods)


def attributes(item: Item) -> dict[str, float]:
    """Strength/Dexterity/Intelligence aus den Mods, "all Attributes" auf
    alle drei verteilt."""
    summe = dict.fromkeys(ATTRIBUTES, 0.0)
    for zeile in mod_lines(item):
        treffer = _ATTRIBUT.match(zeile.strip())
        if not treffer:
            continue
        wert, was = float(treffer.group(1)), treffer.group(2)
        for attribut in ATTRIBUTES:
            if was == "all Attributes" or attribut in was:
                summe[attribut] += wert
    return {k: v for k, v in summe.items() if v}


def score(item: Item, char_level: int, knowledge, wishes: Wishes) -> Score:
    """Die Punkte eines Teils für diesen Charakter: je Mod Stufe ×
    Anteil am besten erreichbaren Wert; "lieber nicht" kostet einen Punkt."""
    kategorie = item_category(item) or ""
    ergebnis = Score(attributes=attributes(item))
    for zeile in mod_lines(item):
        identitaet = mod_identity(zeile)
        name, stufe = wishes.resolve(identitaet, kategorie)
        if stufe == IGNORE:
            continue
        if stufe == BRICK:
            ergebnis.brick = True
        werte = mod_values(zeile)
        wert = werte[0] if len(werte) == 1 else None
        if stufe < 0:
            ergebnis.parts.append(Part(name, stufe, wert, 0.0, float(stufe)))
            ergebnis.points += stufe
            continue
        bezug = (knowledge.best_value(identitaet, kategorie, char_level)
                 if knowledge is not None and wert is not None else None)
        # Ohne Untergrenze: "-23% to Fire Resistance" (Unique-Nachteil)
        # ist ein Minus, nicht nichts.
        anteil = wert / bezug if bezug else 0.0
        ergebnis.parts.append(Part(name, stufe, wert, anteil, stufe * anteil))
        ergebnis.points += stufe * anteil
    return ergebnis


def score_by_priorities(item: Item, rating: priority_score.Rating) -> Score:
    """Dasselbe nach der Prioritätenliste des Platzes (§4.69)."""
    return Score(points=rating.points, attributes=attributes(item), parts=[
        Part(slot_priorities.stat(p.wish.stat).short, p.weight, p.value, p.share, p.points)
        for p in rating.parts if slot_priorities.stat(p.wish.stat)])


def scale(category: str, knowledge, wishes: Wishes) -> float:
    """Der Maßstab einer Art — derselbe wie bei den guten Funden."""
    if knowledge is None:
        return float(MIN_POTENTIAL)
    return float(max(wishes.potential(category, knowledge, POTENTIAL_SLOTS), MIN_POTENTIAL))


def rivals(candidate: Item, equipped: list[Item]) -> list[Item]:
    """Die angelegten Teile, die der Kandidat ersetzen würde: dieselbe
    Kategorie (beide Ringe), sonst bei Waffen die Haupthand, bei Schild
    und Köcher die Nebenhand. Angelegte Uniques zählen nicht — bei einem
    Unique- und einem Rare-Ring bleibt der Rare der Gegner."""
    kategorie = item_category(candidate)
    if not kategorie:
        return []
    angelegt = [i for i in equipped if i.inventoryId in EQUIPMENT_SLOTS]
    gleich = [i for i in angelegt if item_category(i) == kategorie]
    if not gleich:
        platz = ("Weapon" if kategorie in WEAPON_CLASSES
                 else "Offhand" if kategorie in ("Shield", "Quiver") else None)
        gleich = [i for i in angelegt if i.inventoryId == platz]
    return [i for i in gleich if i.frameType in COMPARABLE_FRAMES]


@dataclass
class Comparison:
    equipped: Item
    verdict: str
    delta: float                 # (Kandidat − angelegt) ÷ Maßstab
    candidate: Score
    current: Score
    # Je Name der Unterschied der Werte (Kandidat − angelegt), nur wo sich
    # etwas ändert — "Life +25", "Fire Resistance −12".
    changes: list[tuple[str, float]] = field(default_factory=list)
    attribute_changes: dict[str, float] = field(default_factory=dict)
    required_level: int | None = None
    scale: float = float(MIN_POTENTIAL)   # Maßstab der Art, Nenner von ``delta``
    by_priorities: bool = False           # nach der Liste des Platzes gerechnet


def _values_by_label(ergebnis: Score) -> dict[str, float]:
    summe: dict[str, float] = {}
    for teil in ergebnis.parts:
        if teil.value is not None:
            summe[teil.label] = summe.get(teil.label, 0.0) + teil.value
    return summe


def compare(candidate: Item, equipped: list[Item], char_level: int, knowledge,
            wishes: Wishes, priorities: SlotPriorities | None = None) -> Comparison | None:
    """Der Kandidat gegen das angelegte Teil, das er ersetzen würde — bei
    zwei Ringen gegen den schwächeren. ``None``, wenn nichts Vergleichbares
    angelegt ist, der Kandidat selbst angelegt ist oder ein Unique ist."""
    if candidate.frameType not in COMPARABLE_FRAMES:
        return None
    if candidate.id and any(candidate.id == i.id for i in equipped
                            if i.inventoryId in EQUIPMENT_SLOTS):
        return None
    gegner = rivals(candidate, equipped)
    if not gegner:
        return None
    listen = priorities or SlotPriorities()
    eigene = priority_score.rate(candidate, listen, char_level, knowledge)
    if eigene is not None:
        # Hat der Platz eine Liste, rechnet sie — für beide Teile.
        neu = score_by_priorities(candidate, eigene)
        bewertet = [(i, score_by_priorities(i, r)) for i in gegner
                    if (r := priority_score.rate(i, listen, char_level, knowledge))]
        massstab = eigene.full_points
        if not bewertet:
            return None
    else:
        neu = score(candidate, char_level, knowledge, wishes)
        bewertet = [(i, score(i, char_level, knowledge, wishes)) for i in gegner]
        massstab = scale(item_category(candidate) or "", knowledge, wishes)
    alt_item, alt = min(bewertet, key=lambda p: p[1].points)
    delta = (neu.points - alt.points) / massstab

    if neu.brick:
        urteil = BRICKED
    elif delta >= UPGRADE_MARGIN:
        urteil = UPGRADE
    elif delta <= -UPGRADE_MARGIN:
        urteil = WORSE
    else:
        urteil = SIMILAR

    werte_neu, werte_alt = _values_by_label(neu), _values_by_label(alt)
    aenderungen = [(name, werte_neu.get(name, 0.0) - werte_alt.get(name, 0.0))
                   for name in dict.fromkeys([*werte_neu, *werte_alt])]
    aenderungen = [(n, d) for n, d in aenderungen if abs(d) > 1e-9]
    aenderungen.sort(key=lambda p: -max((t.weight for t in neu.parts + alt.parts
                                        if t.label == p[0]), default=0))
    attribut = {a: neu.attributes.get(a, 0.0) - alt.attributes.get(a, 0.0)
                for a in ATTRIBUTES}
    stufe = req_level(candidate)
    return Comparison(
        equipped=alt_item, verdict=urteil, delta=delta, candidate=neu, current=alt,
        changes=aenderungen,
        attribute_changes={a: d for a, d in attribut.items() if d},
        required_level=int(stufe) if stufe and stufe.isdigit() else None, scale=massstab,
        by_priorities=eigene is not None)


def _number(wert: float) -> str:
    text = f"{wert:+.1f}" if wert != int(wert) else f"{int(wert):+d}"
    return text.replace("-", "−")


def _change_text(label: str, wert: float) -> str:
    """"Life +28" für eine Gruppe; ein eigener Eintrag heißt wie sein Mod,
    die Zahl steht an der Stelle des "#": "+1% increased Life
    Regeneration rate"."""
    if "#" in label:
        return label.replace("#", _number(wert), 1)
    return f"{label} {_number(wert)}"


def _value_text(label: str, wert: float | None) -> str:
    """"111 Life" bzw. "8% increased Life Regeneration rate"."""
    if wert is None:
        return label.replace("#", "?", 1)
    if "#" in label:
        return label.replace("#", f"{wert:g}", 1)
    return f"{wert:g} {label}"


def summary(vergleich: Comparison, limit: int = 4) -> str:
    """Eine Zeile für das Detail-Panel: "★ Upgrade +18% vs Gloves · Life +25,
    Fire Resistance −12 · Dex −30"."""
    kopf = {UPGRADE: "★ Upgrade", SIMILAR: "≈ Similar", WORSE: "▼ Worse",
            BRICKED: "✖ Brick"}[vergleich.verdict]
    prozent = round(vergleich.delta * 100)
    teile = [f"{kopf} {prozent:+d}%".replace("-", "−")
             + f" vs equipped {vergleich.equipped.lookup_name}"]
    if vergleich.changes:
        teile.append(", ".join(_change_text(n, d) for n, d in vergleich.changes[:limit]))
    # Was schon als Wert der Liste dasteht ("Dexterity −40"), nicht noch
    # einmal als Attribut.
    genannt = {n for n, _ in vergleich.changes[:limit]}
    attribute = {a: d for a, d in vergleich.attribute_changes.items() if a not in genannt}
    if attribute:
        teile.append(", ".join(f"{a[:3]} {_number(d)}" for a, d in attribute.items()))
    return " · ".join(teile)


def _part_lines(ergebnis: Score) -> list[str]:
    zeilen = []
    for teil in ergebnis.parts:
        text = _value_text(teil.label, teil.value)
        if teil.weight < 0:
            zeilen.append(f"  {text}: {teil.points:+.1f}")
        else:
            zeilen.append(f"  {text}: {round(teil.share * 100)}% × {teil.weight:.2g}"
                          f" = {teil.points:.1f}")
    return zeilen or ["  (nothing on your list)"]


def details(vergleich: Comparison, char_name: str, char_level: int) -> str:
    """Der Tooltip: beide Teile Mod für Mod — Wert, Anteil am besten bei
    diesem Level erreichbaren Wert, Stufe der Liste, Punkte."""
    zeilen = [summary(vergleich, limit=99), "",
              f"For {char_name} (level {char_level}), "
              "each priority: value ÷ goal × weight, the top of the list weighs most."
              if vergleich.by_priorities else
              f"For {char_name} (level {char_level}), "
              "each mod: value ÷ best reachable value × weight on the list."]
    unterschied = _number(round(vergleich.candidate.points - vergleich.current.points, 1))
    zeilen.append(f"Difference {unterschied} points of the {vergleich.scale:g} "
                  "this kind of item can carry from your list.")
    if vergleich.required_level and vergleich.required_level > char_level:
        zeilen.append(f"Requires level {vergleich.required_level}.")
    zeilen += ["", f"This item: {vergleich.candidate.points:.1f} points"]
    zeilen += _part_lines(vergleich.candidate)
    zeilen += ["", f"Equipped {vergleich.equipped.lookup_name}: "
               f"{vergleich.current.points:.1f} points"]
    zeilen += _part_lines(vergleich.current)
    return "\n".join(zeilen)
