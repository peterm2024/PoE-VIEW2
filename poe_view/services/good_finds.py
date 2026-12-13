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

Reine Funktionen ohne Qt — prüfbar ohne Fenster und über Peters echten
Bestand laufen zu lassen, bevor eine Schwelle festgeschrieben wird.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from poe_view.api.models import Item, item_category, req_level
from poe_view.services.find_wishes import GROUP_BY_KEY, IMPORTANT, Wishes, from_character, groups_of
from poe_view.services.mod_collection import (item_buckets, mod_identity, mod_values,
                                              tierable)

# Was ist ein Fund wert? 0 nichts, 1 hervorheben, 2 hervorheben + Orgelbass.
NOTHING, GOOD, GREAT = 0, 1, 2

# Bewertet wird, was der Charakter bald tragen kann (Peters Vorgabe
# "Anforderungslevel höchstens dein Level + 5").
LEVEL_HEADROOM = 5

# Mods im besten (Rang 0) oder zweitbesten (Rang 1) für das Item-Level
# möglichen Tier. Hervorheben ab 2 solchen, wenn einer davon "wichtig" ist;
# Orgelbass ab 3 "wichtigen" im besten.
GOOD_RANK = 1
GOOD_COUNT = 2
GREAT_COUNT = 3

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


def evaluate(item: Item, char_level: int, knowledge, wishes: Wishes | None = None) -> Verdict:
    """Wie gut ist dieser Fund für einen Charakter dieses Levels und
    dieser Wünsche?"""
    wuensche = wishes or DEFAULT_WISHES
    if not item.identified or item.frameType not in (1, 2):
        return Verdict()
    anforderung = req_level(item)
    if anforderung and anforderung.isdigit() and int(anforderung) > char_level + LEVEL_HEADROOM:
        return Verdict()
    kategorie = item_category(item) or ""
    if not wuensche.allows(item, kategorie):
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
        top: list[tuple[str, int]] = []
        gut: list[tuple[str, int]] = []
        for i, zeile in enumerate(item.explicit_mods):
            if i < len(gecraftet) and gecraftet[i]:
                continue
            werte = mod_values(zeile)
            if len(werte) != 1:
                continue
            identitaet = mod_identity(zeile)
            gruppen = [g for g in groups_of(identitaet, kategorie) if wuensche.weight(g)]
            if not gruppen:
                continue
            # Ein Mod in mehreren Gruppen ("Fire and Cold Resistances")
            # zählt mit der gewichtigsten.
            gruppe = max(gruppen, key=wuensche.weight)
            gewicht = wuensche.weight(gruppe)
            leiter = knowledge.ladder(identitaet, kategorie)
            if not leiter:
                continue
            ergebnis = rank_for_item_level(leiter, werte[0], max(ilvl, char_level))
            if ergebnis is None:
                continue
            rang, sprossen = ergebnis
            if rang == 0 and sprossen < MIN_STEPS_FOR_TOP:
                continue
            if rang > GOOD_RANK or (rang > 0 and sprossen < MIN_STEPS_FOR_NEAR):
                continue
            eintrag = (GROUP_BY_KEY[gruppe].label, gewicht)
            gut.append(eintrag)
            if rang == 0:
                top.append(eintrag)
        if sum(1 for _, g in top if g == IMPORTANT) >= GREAT_COUNT:
            urteil.worth = GREAT
        elif len(gut) >= GOOD_COUNT and any(g == IMPORTANT for _, g in gut):
            urteil.worth = max(urteil.worth, GOOD)
        if gut:
            urteil.reasons.append(_summary([n for n, _ in top], [n for n, _ in gut]))
    if urteil.worth == NOTHING:
        urteil.reasons = []
    return urteil


def _summary(top: list[str], gut: list[str]) -> str:
    """"top: Life, Fire Resistance · near top: Cold Resistance" — kurz für
    die Statusleiste, jede Gruppe beim Namen."""
    nah = list(gut)
    for gruppe in top:
        nah.remove(gruppe)
    teile = []
    if top:
        teile.append(f"top: {', '.join(top)}")
    if nah:
        teile.append(f"near top: {', '.join(nah)}")
    return " · ".join(teile)
