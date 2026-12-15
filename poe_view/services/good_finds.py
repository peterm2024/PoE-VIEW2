"""Gute Funde im Inventar erkennen (ARCHITEKTUR §4.66).

Peter, 2026-12-13: "Wir sollten aber lieber in die Richtung gehen, dass wir
besondere Items mit guten oder gewünschten/gesuchten Werten im Inventar
hervorheben und bei einem besonders gutem Item sogar einen Ton (einen
tiefen Orgel-Bass, was richtig mächtiges) abspielen."

Stufe 1: ohne Einstellungen, aus den Mod-Tiers (RePoE-Leitern, §4.53) und
den Links. Seine Vorgaben dazu: Charakter-Level berücksichtigen ("Gute
Drops mit Stufe 5 sind andere als mit Stufe 90"), das Item-Level auch
("die Items können ja nur bestimmte Werte in Abhängigkeit vom Itemlevel
bekommen"), und beim Leveln zählen Sockets/Links, Energy Shield, Life,
Resistenzen, später Chaos-Resistenz, und Movement Speed.

**Tier relativ zum Item-Level — aber nie unter dem Charakter-Level.**
Gezählt wird nicht T1, sondern der Abstand zum besten Tier, das erreichbar
war: Die Leiter kennt je Sprosse das Item-Level, ab dem sie rollt. Ein
Life-Roll in der obersten Sprosse für Item-Level 50 ist damit ein
Top-Roll, auch wenn es auf Item-Level 86 noch drei bessere gäbe. Die
Bezugsgröße ist das HÖHERE von Item-Level und Charakter-Level: Die erste
Probe an Peters Bestand meldete einen Iron Hat mit Item-Level 7 als
Top-Fund für seinen Level-54-Charakter — für Item-Level 7 stimmt das, für
ihn ist das Ding wertlos ("Gute Drops mit Stufe 5 sind andere als mit
Stufe 90").

**Stufe 2 (§4.67): Was zählt, sagt die Wunschliste des Charakters**
(``find_wishes``) — Gewichte je Wertegruppe, Verteidigungs- und
Waffenarten, Link-Grenzen. Ohne gespeicherte Liste wird sie aus dem
Charakter abgeleitet. Stufe 1 wertete für jeden Charakter dasselbe, und
Peters erster Abend damit zeigte die Folgen (ES-Circlet für einen
Life-Chieftain, jeder 4-Link bis Level 60).

**Stufe 3 (§4.67): Punkte statt Zählen.** Peter, 2026-12-13, schlug die
Skala -2..4 vor (Brick … Must have); seine Handschuhe mit Life T1,
Life-Regeneration und Dexterity scheiterten an "zwei gute Rolls, einer
davon wichtig". Jetzt bringt jeder gewünschte Mod Stufe × Güte (Top-Roll
voll, zweitbester halb), "lieber nicht" kostet einen Punkt. Gemessen wird
die Summe an dem, was diese ART Teil von der Liste tragen kann (Peter:
"Handschuhe müssen anders behandelt werden als Stiefel oder Ringe"):
den ``POTENTIAL_SLOTS`` höchsten Stufen, die dort rollen können.

Reine Funktionen ohne Qt — prüfbar ohne Fenster und über Peters echten
Bestand laufen zu lassen, bevor eine Schwelle festgeschrieben wird.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from poe_view.api.models import Item, item_category, req_level
from poe_view.services import priority_score
from poe_view.services.find_wishes import BRICK, IGNORE, Wishes, from_character
from poe_view.services.mod_collection import (item_buckets, mod_identity, mod_values,
                                              tierable)
from poe_view.services.slot_priorities import SlotPriorities

# Was ist ein Fund wert? 0 nichts, 1 hervorheben, 2 hervorheben + Orgelbass.
NOTHING, GOOD, GREAT = 0, 1, 2

# Bewertet wird, was der Charakter bald tragen kann (Peters Vorgabe
# "Anforderungslevel höchstens dein Level + 5").
LEVEL_HEADROOM = 5

# Mods im besten (Rang 0) oder zweitbesten (Rang 1) für das Item-Level
# möglichen Tier bringen Punkte: Stufe × Güte.
GOOD_RANK = 1
TOP_SHARE = 1.0
NEAR_SHARE = 0.5
# Woran ein Teil gemessen wird: die so vielen höchsten Stufen der Liste,
# die auf seiner Art rollen können — nie weniger als MIN_POTENTIAL (drei
# Essential). Sonst wäre bei einer knappen Liste ("nur Fire Resistance")
# jeder Top-Roll ein Orgelbass, und bei einer Liste aus lauter Nice to
# have zwei nette Rolls schon das Höchste.
POTENTIAL_SLOTS = 4
MIN_POTENTIAL = 9
# Anteil daran: hervorheben ab GOOD_SHARE, Orgelbass ab GREAT_SHARE.
# Geeicht am 2026-12-13 an Peters Bestand mit seiner gespeicherten Liste
# (acht Werte Essential, zehn Nice to have, Maßstab damit 12 auf jeder
# Art): Von 78 Covens-Drops (Drop-Zeitpunkt nachgestellt) schlagen ab 40 %
# 13 an, ab 60 % einer (Leather Belt, drei Top-Rolls: Armour, Life
# Regeneration, Fire Resistance); ab 75 % — "drei Top-Rolls Essential",
# die alte Orgelbass-Regel — gar keiner. Von 30 angelegten Teilen seiner
# Standard-RF-Charaktere (Level 91–100) schlagen 2 an.
GOOD_SHARE = 0.4
GREAT_SHARE = 0.6

# Mit einer Prioritätenliste für den Platz (§4.69) zählen Treffer statt
# Punkte: hervorheben ab GOOD_HITS oder einem weniger, wenn alle stark
# sind; Orgelbass einen höher. Geeicht am 2026-12-15 an 64 Covens-Teilen
# (Charakter-Level = Item-Level) mit Peters RF-Listen: 16 hervorgehoben,
# 2 mit Bass — etwa so viele wie mit der Wunschliste (13 und 1 von 78).
GOOD_HITS = 3
GREAT_HITS = 4
STRONG = 0.8

# Wie viele Sprossen mindestens erreichbar sein müssen, damit "bestes"
# bzw. "zweitbestes" Tier etwas heißt. Die Probe an Peters Covens-Truhe
# (Drop-Zeitpunkt nachgestellt: Charakter-Level = Item-Level) meldete 25
# von 55 Items, fast alle niedrige Gürtel und Ringe: Bei Item-Level 8 sind
# pro Mod oft nur zwei Sprossen erreichbar, da ist JEDER Roll "bestes oder
# zweitbestes". Mit diesen Grenzen: siehe §4.66.
MIN_STEPS_FOR_TOP = 2
MIN_STEPS_FOR_NEAR = 3

# Ohne Charakterdaten: die Vorbelegung eines Charakters ohne Ausrüstung —
# Life, Elementar-Resistenzen, Movement Speed wichtig, Chaos-Resistenz nett.
DEFAULT_WISHES = from_character("", [])


def rank_for_item_level(ladder: list, value: float, ilvl: int) -> tuple[int, int] | None:
    """Abstand zum besten Tier, das bis zu diesem Level rollen konnte: 0
    ist die oberste erreichbare Sprosse. Dazu die Zahl der erreichbaren
    Sprossen — ohne sie hieße "bestes Tier" bei einer Leiter mit nur einer
    erreichbaren Sprosse gar nichts. ``None``, wenn der Wert auf keiner
    Sprosse liegt (gecraftet, Essenz, beeinflusst)."""
    erreichbar = [i for i, step in enumerate(ladder) if step.required_level <= ilvl]
    if not erreichbar:
        return None
    # Alle Sprossen, auf denen der Wert liegt — auch eine über dem Level
    # (Item-Level über dem Charakter-Level): Dann ist es ein Top-Roll.
    treffer = [i for i, step in enumerate(ladder) if step.low <= value <= step.high]
    if not treffer:
        return None
    return max(0, max(erreichbar) - max(treffer)), len(erreichbar)


@dataclass
class Verdict:
    worth: int = NOTHING
    reasons: list[str] = field(default_factory=list)


def _crafted(item: Item) -> list[bool]:
    flags = item.mod_flags("explicitMods")
    return [("crafted" in f) for f in flags] if flags else []


def _link_worth(links: int, char_level: int, wishes: Wishes) -> int:
    """5- und 6-Links immer Orgelbass. Ein 4-Link früh (bis zur 3-Link-
    Grenze) ebenso, danach bis zur 4-Link-Grenze hervorheben; ein 3-Link
    bis zu seiner Grenze hervorheben."""
    if links >= 5:
        return GREAT
    if links == 4 and char_level <= wishes.four_link_until:
        return GREAT if char_level <= wishes.three_link_until else GOOD
    if links == 3 and char_level <= wishes.three_link_until:
        return GOOD
    return NOTHING


def evaluate(item: Item, char_level: int, knowledge, wishes: Wishes | None = None,
             priorities: SlotPriorities | None = None) -> Verdict:
    """Wie gut ist dieser Fund für einen Charakter dieses Levels und
    dieser Wünsche? Hat der Platz des Teils eine Prioritätenliste,
    entscheidet sie statt der Wunschliste."""
    wuensche = wishes or DEFAULT_WISHES
    if not item.identified or item.frameType not in (1, 2):
        return Verdict()
    anforderung = req_level(item)
    if anforderung and anforderung.isdigit() and int(anforderung) > char_level + LEVEL_HEADROOM:
        return Verdict()
    kategorie = item_category(item) or ""
    erlaubt = wuensche.allows(item, kategorie)
    rating = (priority_score.rate(item, priorities, char_level, knowledge)
              if priorities is not None else None)
    if rating is not None:
        return _by_priorities(item, rating, char_level, wuensche, erlaubt)
    if not erlaubt:
        return Verdict()
    identitaeten = [mod_identity(z) for z in item.explicit_mods]
    # Bedingungen vor allem anderen, auch vor den Links: Ein Brick-Mod
    # macht das Teil wertlos, ein fehlendes Must have ebenso.
    if any(wuensche.mod_weight(i, kategorie) == BRICK for i in identitaeten):
        return Verdict()
    if knowledge is not None and kategorie \
            and wuensche.missing_musts(identitaeten, kategorie, knowledge):
        return Verdict()
    urteil = Verdict()

    links = item.max_links
    wert = _link_worth(links, char_level, wuensche)
    if wert:
        urteil.worth = wert
        urteil.reasons.append(f"{links}-link")

    ilvl = int(item.ilvl or 0)
    _liga, rarity = item_buckets(item)
    if knowledge is not None and kategorie and tierable(rarity, ilvl):
        gecraftet = _crafted(item)
        punkte = 0.0
        top: list[str] = []
        nah: list[str] = []
        abzug: list[str] = []
        for i, zeile in enumerate(item.explicit_mods):
            if i < len(gecraftet) and gecraftet[i]:
                continue
            name, stufe = wuensche.resolve(identitaeten[i], kategorie)
            if stufe == IGNORE:
                continue
            if stufe < 0:                     # "lieber nicht": egal wie gerollt
                punkte += stufe
                abzug.append(name)
                continue
            guete = _roll_share(zeile, identitaeten[i], kategorie, knowledge,
                                max(ilvl, char_level))
            if guete:
                punkte += stufe * guete
                (top if guete == TOP_SHARE else nah).append(name)
        massstab = max(wuensche.potential(kategorie, knowledge, POTENTIAL_SLOTS),
                       MIN_POTENTIAL)
        anteil = punkte / massstab
        if anteil >= GREAT_SHARE:
            urteil.worth = GREAT
        elif anteil >= GOOD_SHARE:
            urteil.worth = max(urteil.worth, GOOD)
        if anteil >= GOOD_SHARE:
            urteil.reasons.append(_summary(top, nah, abzug, anteil))
    if urteil.worth == NOTHING:
        urteil.reasons = []
    return urteil


def _by_priorities(item: Item, rating: priority_score.Rating, char_level: int,
                   wishes: Wishes, links_count: bool) -> Verdict:
    """Das Urteil nach der Prioritätenliste (§4.69). Links zählen wie
    gewohnt, aber nur auf einer Rüstungs- oder Waffenart des Builds —
    Peters 6-Link mit Evasion und ES nützte seinem Charakter nichts."""
    urteil = Verdict()
    wert = _link_worth(item.max_links, char_level, wishes) if links_count else NOTHING
    if wert:
        urteil.worth = wert
        urteil.reasons.append(f"{item.max_links}-link")
    stark = rating.strength >= STRONG
    if rating.hits >= GREAT_HITS or (rating.hits == GREAT_HITS - 1 and stark):
        stufe = GREAT
    elif rating.hits >= GOOD_HITS or (rating.hits == GOOD_HITS - 1 and stark):
        stufe = GOOD
    else:
        return urteil
    urteil.worth = max(urteil.worth, stufe)
    namen = [priority_score.slot_priorities.stat(p.wish.stat).short
             for p in rating.parts if p.hit]
    urteil.reasons.append(f"{rating.hits}/{len(rating.parts)} priorities: {', '.join(namen)}"
                          f" · {round(rating.strength * 100)}%")
    return urteil


def _roll_share(zeile: str, identitaet: str, kategorie: str, knowledge, bezug: int) -> float:
    """Wie gut ein Roll ist: ``TOP_SHARE`` im besten erreichbaren Tier,
    ``NEAR_SHARE`` im zweitbesten, sonst 0 — und 0, wo das nichts heißt
    (zu wenig Sprossen, kein Wert auf der Leiter, mehrere Zahlen)."""
    werte = mod_values(zeile)
    if len(werte) != 1:
        return 0.0
    leiter = knowledge.ladder(identitaet, kategorie)
    if not leiter:
        return 0.0
    ergebnis = rank_for_item_level(leiter, werte[0], bezug)
    if ergebnis is None:
        return 0.0
    rang, sprossen = ergebnis
    if rang == 0:
        return TOP_SHARE if sprossen >= MIN_STEPS_FOR_TOP else 0.0
    if rang <= GOOD_RANK and sprossen >= MIN_STEPS_FOR_NEAR:
        return NEAR_SHARE
    return 0.0


def _summary(top: list[str], nah: list[str], abzug: list[str], anteil: float) -> str:
    """"top: Life, Fire Resistance · near top: Cold Resistance · 55%" —
    kurz für die Statusleiste, jeder Wert beim Namen. Der Anteil ist der
    an dem, was diese Art Teil von der Liste tragen kann."""
    teile = []
    if top:
        teile.append(f"top: {', '.join(top)}")
    if nah:
        teile.append(f"near top: {', '.join(nah)}")
    if abzug:
        teile.append(f"minus: {', '.join(abzug)}")
    teile.append(f"{round(anteil * 100)}%")
    return " · ".join(teile)
