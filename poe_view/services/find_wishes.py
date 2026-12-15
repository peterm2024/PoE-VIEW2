"""Was ein Charakter von einem Fund will, aus ihm selbst abgeleitet — die
Automatik hinter den guten Funden (ARCHITEKTUR §4.67).

Gilt für jeden Ausrüstungsplatz OHNE eigene Prioritätenliste (§4.69): Life
und Resistenzen, die Verteidigungsart der angelegten Rüstung, die
Schadensart der Haupt-Gem, die angelegten Waffenarten. So meldet das
Programm auch dann gute Funde, wenn niemand etwas eingestellt hat.

Bis v0.29.0 ließ sich das je Charakter in einem eigenen Fenster
überschreiben (Skala, Brick, Must have, einzelne Mods, Export). Peter,
2026-12-15: "Im Prinzip brauchen wir ja den 'Good finds wishes...' nicht
mehr, oder? Das erledigt ja jetzt die Priorities-Seite." Die Dateien
``find-wishes-<Konto>.json`` bleiben liegen, gelesen werden sie nicht mehr.

Außerdem hier: das Einlesen der Ausrüstungs-Sets eines Path-of-Building-
Builds (``guide_sets``), aus denen ``slot_priorities.from_guide`` Listen
macht.

Reine Funktionen ohne Qt, wie ``good_finds``.
"""

from __future__ import annotations

import re
import weakref
from dataclasses import dataclass, field
from xml.etree import ElementTree

from poe_view.api.models import WEAPON_CLASSES, Item, item_category
from poe_view.services.mod_collection import mod_identity, mod_values

# Wie wichtig eine Gruppe ist: gar nicht, nett, wichtig.
IGNORE, NICE, ESSENTIAL = 0, 2, 3


@dataclass(frozen=True)
class StatGroup:
    """Eine Wertegruppe: woran ihre Mods zu erkennen sind (an der
    Identität, also der Zeile ohne Zahlen) und wo sie zählt."""
    key: str
    label: str
    pattern: re.Pattern
    # Nur auf diesen Kategorien (``None`` = überall). Movement Speed zählt
    # nur auf Boots — auf anderen Teilen ist es ein Nebenwert.
    categories: frozenset[str] | None = None


def _g(key: str, label: str, *muster: str,
       categories: tuple[str, ...] | None = None) -> StatGroup:
    return StatGroup(key, label, re.compile("|".join(f"(?:^{m}$)" for m in muster)),
                     frozenset(categories) if categories else None)


# Die Muster wurden an den Identitäten in Peters Mod-Sammlung geprüft
# (5585 Explicit-Identitäten, die häufigsten 260 von Hand durchgesehen).
# Ein Mod kann in mehrere Gruppen fallen ("Fire and Cold Resistances",
# "Armour and Energy Shield", "all Attributes") — er zählt dann mit dem
# höchsten Gewicht seiner Gruppen.
GROUPS: tuple[StatGroup, ...] = (
    _g("life", "Life", r"# to maximum Life", r"#% increased maximum Life"),
    _g("life_regen", "Life Regeneration", r"Regenerate # Life per second",
       r"#% increased Life Regeneration rate", r"Regenerate #% of Life per second"),
    _g("energy_shield", "Energy Shield", r"# to maximum Energy Shield",
       r"#% increased (?:maximum )?Energy Shield",
       r"#% increased (?:Armour|Evasion) and Energy Shield",
       r"#% increased Armour, Evasion and Energy Shield"),
    _g("armour", "Armour", r"# to Armour", r"#% increased Armour",
       r"#% increased Armour and (?:Evasion|Energy Shield)",
       r"#% increased Armour, Evasion and Energy Shield"),
    _g("evasion", "Evasion", r"# to Evasion Rating", r"#% increased Evasion Rating",
       r"#% increased (?:Armour and Evasion|Evasion and Energy Shield)",
       r"#% increased Armour, Evasion and Energy Shield"),
    _g("mana", "Mana", r"# to maximum Mana", r"#% increased maximum Mana",
       r"#% increased Mana Regeneration Rate", r"Regenerate # Mana per second"),
    _g("block", "Block", r"#% Chance to Block.*", r"#% increased Chance to Block",
       r"#% to Chance to Block.*"),
    _g("suppress", "Spell Suppression", r"#% chance to Suppress Spell Damage"),
    _g("movement", "Movement Speed (boots)", r"#% increased Movement Speed",
       categories=("Boots",)),

    _g("fire_res", "Fire Resistance", r"#% to Fire Resistance",
       r"#% to Fire and (?:Cold|Lightning|Chaos) Resistances",
       r"#% to all Elemental Resistances"),
    _g("cold_res", "Cold Resistance", r"#% to Cold Resistance",
       r"#% to (?:Fire and Cold|Cold and Lightning|Cold and Chaos) Resistances",
       r"#% to all Elemental Resistances"),
    _g("lightning_res", "Lightning Resistance", r"#% to Lightning Resistance",
       r"#% to (?:Fire and Lightning|Cold and Lightning|Lightning and Chaos) Resistances",
       r"#% to all Elemental Resistances"),
    _g("chaos_res", "Chaos Resistance", r"#% to Chaos Resistance",
       r"#% to (?:Fire|Cold|Lightning) and Chaos Resistances"),
    _g("strength", "Strength", r"# to Strength",
       r"# to Strength and (?:Dexterity|Intelligence)", r"# to all Attributes"),
    _g("dexterity", "Dexterity", r"# to Dexterity",
       r"# to (?:Strength and Dexterity|Dexterity and Intelligence)", r"# to all Attributes"),
    _g("intelligence", "Intelligence", r"# to Intelligence",
       r"# to (?:Strength|Dexterity) and Intelligence", r"# to all Attributes"),

    _g("physical", "Physical Damage", r"#% increased (?:Global )?Physical Damage",
       r"Adds # to # Physical Damage(?: to Attacks)?"),
    _g("fire", "Fire Damage", r"#% increased Fire Damage",
       r"Adds # to # Fire Damage(?: to Attacks| to Spells)?", r"#% increased Burning Damage"),
    _g("cold", "Cold Damage", r"#% increased Cold Damage",
       r"Adds # to # Cold Damage(?: to Attacks| to Spells)?"),
    _g("lightning", "Lightning Damage", r"#% increased Lightning Damage",
       r"Adds # to # Lightning Damage(?: to Attacks| to Spells)?"),
    _g("chaos", "Chaos Damage", r"#% increased Chaos Damage",
       r"Adds # to # Chaos Damage(?: to Attacks| to Spells)?"),
    _g("elemental", "Elemental Damage", r"#% increased Elemental Damage",
       r"#% increased Elemental Damage with Attack Skills"),
    _g("dot", "Damage over Time", r"#% increased Damage over Time",
       r"#% to (?:Fire |Cold |Physical |Chaos )?Damage over Time Multiplier"),
    _g("spell", "Spell Damage", r"#% increased Spell Damage",
       r"Adds # to # (?:Fire|Cold|Lightning|Chaos|Physical) Damage to Spells"),
    _g("attack_speed", "Attack Speed", r"#% increased Attack Speed",
       r"#% increased Attack and Cast Speed"),
    _g("cast_speed", "Cast Speed", r"#% increased Cast Speed",
       r"#% increased Attack and Cast Speed"),
    _g("crit", "Critical Strike", r"#% increased (?:Global |Spell )?Critical Strike Chance",
       r"#% to Global Critical Strike Multiplier"),
    _g("area", "Area of Effect", r"#% increased Area of Effect", r"#% increased Area Damage"),
    _g("gem_level", "+ Gem levels", r"# to Level of (?:all |Socketed ).*Gems"),
    _g("minion", "Minions", r"Minions .*"),
)
GROUP_BY_KEY = {g.key: g for g in GROUPS}

# Wo die Verteidigungsart eine Wahl ist. Schilde bleiben draußen: Pohx'
# RF-Guide trägt bis 60 einen Spirit Shield (Energy Shield) zur
# Armour-Rüstung, danach einen Tower Shield.
ARMOUR_SLOTS = frozenset({"Helmet", "Body Armour", "Gloves", "Boots"})
# Was in die Waffenhand passt.
WEAPON_CHOICES = tuple(sorted(WEAPON_CLASSES - {"Fishing Rod"})) + ("Shield", "Quiver")

# Die Property-Namen, an denen die API die Verteidigung einer Rüstung zeigt.
_DEFENCE_PROPERTY = {"Armour": "Armour", "Evasion Rating": "Evasion",
                     "Energy Shield": "Energy Shield"}


def groups_of(identity: str, category: str) -> list[str]:
    """Alle Gruppen, zu denen dieser Mod auf dieser Kategorie gehört."""
    return [g.key for g in GROUPS if g.pattern.match(identity)
            and (g.categories is None or category in g.categories)]


# Je Mod-Datenbank und Kategorie: die Gruppen, die dort rollen können.
# Schwach referenziert, damit eine neu gebaute Datenbank die alte freigibt.
_ROLLBAR: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def rollable_groups(knowledge, category: str) -> frozenset[str]:
    """Die Gruppen, von denen auf dieser Kategorie mindestens ein Mod
    rollen kann (nach den Leitern der Mod-Datenbank)."""
    je = _ROLLBAR.setdefault(knowledge, {})
    if category not in je:
        je[category] = frozenset(g for identitaet in knowledge.identities_on(category)
                                 for g in groups_of(identitaet, category))
    return je[category]


def item_defences(item: Item) -> frozenset[str]:
    """Die Verteidigungsarten einer Rüstung, an ihren Properties."""
    return frozenset(_DEFENCE_PROPERTY[p.name] for p in item.properties
                     if p.name in _DEFENCE_PROPERTY)


@dataclass
class Wishes:
    weights: dict[str, int] = field(default_factory=dict)
    # Leere Menge = keine Einschränkung.
    defences: set[str] = field(default_factory=set)
    weapons: set[str] = field(default_factory=set)
    # Bis zu welchem Charakter-Level 3- bzw. 4-Links als Fund zählen.
    # Peters Log vom 2026-12-13: Bis Level 60 war jeder 4-Link ein Fund —
    # zu viel. Und: "Bis zu vier verlinkte Sockel kann ich mir jederzeit
    # mit wenig Währung mittels crafting holen ... Die Sockel zählen nur
    # am Anfang, wenn man noch wenig oder keine Währung hat." 5- und
    # 6-Links zählen immer.
    three_link_until: int = 20
    four_link_until: int = 30

    def weight(self, key: str) -> int:
        return self.weights.get(key, IGNORE)

    def resolve(self, identity: str, category: str) -> tuple[str, int]:
        """Was über einen Mod auf dieser Kategorie entscheidet: Name und
        Gewicht der höchsten seiner Gruppen ("Fire and Cold Resistances"
        fällt in zwei). ``("", 0)`` für einen Mod ohne Gruppe."""
        gruppen = groups_of(identity, category)
        if not gruppen:
            return "", IGNORE
        hoechste = max(gruppen, key=self.weight)
        return GROUP_BY_KEY[hoechste].label, self.weight(hoechste)

    def potential(self, category: str, knowledge, slots: int) -> int:
        """Die Punkte der ``slots`` höchsten Gruppen, die auf dieser
        Kategorie rollen können — woran ein Teil gemessen wird. Ein Ring
        wird so nicht an Movement Speed gemessen."""
        stufen = [self.weight(g) for g in rollable_groups(knowledge, category)]
        return sum(sorted(stufen, reverse=True)[:slots])

    def allows(self, item: Item, category: str) -> bool:
        """Kommt das Teil überhaupt in Frage — Verteidigungsart und
        Waffenart?

        Ein Rüstungsteil braucht MINDESTENS EINE gewünschte Art, nicht nur
        gewünschte. Peter, 2026-12-13, zu Armour/Evasion-Handschuhen bei
        einer Armour+ES-Liste: "Das ist zwar nicht optimal, ist aber
        momentan nebensächlich, zumal auf der Rüstung Flat + Percent Armour
        drauf ist ... Die Evasion spielt keine Rolle." Reines Evasion oder
        reines ES bleiben bei einer Armour-Liste draußen."""
        if category in ARMOUR_SLOTS and self.defences:
            eigene = item_defences(item)
            if eigene and not eigene & self.defences:
                return False
        if self.weapons and category in WEAPON_CHOICES and category not in self.weapons:
            return False
        return True


# --- Ableitung aus dem Charakter ---------------------------------------- #

# Aszendenz → Grundklasse. Die API nennt bei einem aufgestiegenen
# Charakter nur die Aszendenz ("Chieftain").
_BASE_CLASS = {
    "Juggernaut": "Marauder", "Berserker": "Marauder", "Chieftain": "Marauder",
    "Deadeye": "Ranger", "Raider": "Ranger", "Pathfinder": "Ranger", "Warden": "Ranger",
    "Necromancer": "Witch", "Occultist": "Witch", "Elementalist": "Witch",
    "Slayer": "Duelist", "Gladiator": "Duelist", "Champion": "Duelist",
    "Inquisitor": "Templar", "Hierophant": "Templar", "Guardian": "Templar",
    "Assassin": "Shadow", "Trickster": "Shadow", "Saboteur": "Shadow",
    "Ascendant": "Scion", "Reliquarian": "Scion",
}
_CLASS_DEFENCES = {
    "Marauder": {"Armour"}, "Ranger": {"Evasion"}, "Witch": {"Energy Shield"},
    "Duelist": {"Armour", "Evasion"}, "Templar": {"Armour", "Energy Shield"},
    "Shadow": {"Evasion", "Energy Shield"}, "Scion": set(),
}
_EQUIPPED_SLOTS = frozenset({"Weapon", "Offhand", "Helm", "BodyArmour", "Gloves", "Boots",
                             "Ring", "Ring2", "Amulet", "Belt"})
_WEAPON_SLOTS = frozenset({"Weapon", "Offhand"})
# Gem-Tags → Gruppen, die dann "nett" sind.
_TAG_GROUPS = {
    "Fire": ("fire",), "Cold": ("cold",), "Lightning": ("lightning",),
    "Chaos": ("chaos",), "Physical": ("physical",), "Spell": ("spell", "cast_speed"),
    "Attack": ("attack_speed",), "Minion": ("minion",), "AoE": ("area",),
    "Duration": (), "Critical": ("crit",),
}


def base_class(char_class: str) -> str:
    return _BASE_CLASS.get(char_class, char_class)


def _main_skill_tags(equipped: list[Item]) -> list[str]:
    """Die Tags der Haupt-Gem: der aktiven Gem in der größten Link-Gruppe
    der angelegten Ausrüstung."""
    beste: tuple[int, list[str]] = (0, [])
    for item in equipped:
        gruppen: dict[int, int] = {}
        for sockel in item.sockets:
            gruppen[sockel.group] = gruppen.get(sockel.group, 0) + 1
        for gem in getattr(item, "socketedItems", None) or []:
            if not isinstance(gem, dict) or gem.get("support"):
                continue
            nummer = gem.get("socket")
            groesse = (gruppen.get(item.sockets[nummer].group, 1)
                       if isinstance(nummer, int) and 0 <= nummer < len(item.sockets) else 1)
            props = gem.get("properties") or []
            tags = str(props[0].get("name", "")) if props and isinstance(props[0], dict) else ""
            if groesse > beste[0]:
                beste = (groesse, [t.strip() for t in tags.split(",") if t.strip()])
    return beste[1]


def from_character(char_class: str, items: list[Item]) -> Wishes:
    """Was zählt, aus dem, was der Charakter trägt.

    Verteidigung aus der angelegten Rüstung (sonst aus der Klasse), Life
    wichtig außer bei reinem Energy Shield, die drei Elementar-Resistenzen
    und Movement Speed wichtig, Chaos-Resistenz nett (Peter: "später kommt
    dann Chaos-Resistenz dazu"). Schadensgruppen aus den Tags der
    Haupt-Gem nett, Waffenarten aus den angelegten Waffen."""
    angelegt = [i for i in items if i.inventoryId in _EQUIPPED_SLOTS]
    zaehler: dict[str, int] = {}
    ruestungen = 0
    waffen: set[str] = set()
    for item in angelegt:
        kategorie = item_category(item) or ""
        if kategorie in ARMOUR_SLOTS and item_defences(item):
            ruestungen += 1
            for art in item_defences(item):
                zaehler[art] = zaehler.get(art, 0) + 1
        if item.inventoryId in _WEAPON_SLOTS and kategorie in WEAPON_CHOICES:
            waffen.add(kategorie)
    # Nur, was mindestens die Hälfte der Rüstungsteile trägt: Ein einzelner
    # Hybrid-Helm macht einen Armour-Charakter nicht zum ES-Charakter
    # (Probe an Peters Bestand am 2026-12-13: ohne die Schwelle galten
    # bei den meisten seiner Marauder-Charaktere alle drei Arten).
    verteidigung = {art for art, n in zaehler.items() if 2 * n >= ruestungen}
    if not verteidigung:
        verteidigung = set(_CLASS_DEFENCES.get(base_class(char_class), set()))

    gewichte = {"fire_res": ESSENTIAL, "cold_res": ESSENTIAL, "lightning_res": ESSENTIAL,
                "chaos_res": NICE, "movement": ESSENTIAL}
    if verteidigung == {"Energy Shield"}:
        gewichte |= {"energy_shield": ESSENTIAL, "life": NICE}
    else:
        gewichte["life"] = ESSENTIAL
        for art, schluessel in (("Armour", "armour"), ("Evasion", "evasion"),
                                ("Energy Shield", "energy_shield")):
            if art in verteidigung:
                gewichte[schluessel] = NICE
    for tag in _main_skill_tags(angelegt):
        for schluessel in _TAG_GROUPS.get(tag, ()):
            gewichte.setdefault(schluessel, NICE)
    return Wishes(weights=gewichte, defences=verteidigung, weapons=waffen)


# --- Ausrüstungs-Sets eines Build-Guides ------------------------------------ #

@dataclass
class GuideItem:
    slot: str
    base: str
    category: str
    # (Identität, Zahlen) — bei einer Spanne ihr unteres Ende.
    lines: list[tuple[str, list[float]]]
    unique: bool = False


@dataclass
class GuideSet:
    title: str
    low: int
    high: int
    items: list[GuideItem]


_PREFIX = re.compile(r"^(?:\{[^}]*\})+")
_SPANNE = re.compile(r"\((-?[\d.]+)-(-?[\d.]+)\)")
_FARBE = re.compile(r"\^(?:x[0-9A-Fa-f]{6}|[0-9])")
# Zeilen im Item-Text, die keine Mods sind.
_KOPF = re.compile(r"^(?:Rarity|Unique ID|Item Level|LevelReq|Quality|Sockets|Implicits|"
                   r"Prefix|Suffix|Crafted|Selected Variant|Variant|Catalyst|Has Alt Variant|"
                   r"Radius|Limited to|League|Armour|Evasion|Energy Shield|Ward|"
                   r"\w+BasePercentile|Shaper Item|Elder Item|Crusader Item|Hunter Item|"
                   r"Redeemer Item|Warlord Item|Synthesised Item|Fractured Item|Corrupted|"
                   r"Talisman Tier|Influence|Requires|Mirrored|Split|Cluster Jewel)\b")
# PoB hängt Varianten an die Basis: "Two-Stone Ring (Fire/Cold)".
_VARIANTE = re.compile(r"\s*\([^)]*\)$")
_LEVEL_SPANNE = re.compile(r"(\d+)\s*[-–]\s*(\d+)")
_LEVEL_EINZELN = re.compile(r"(?:Lvl|Level)\s*(\d+)", re.IGNORECASE)


def _guide_slot_category(slot: str, base: str, base_categories: dict[str, str]) -> str:
    kategorie = base_categories.get(base) or base_categories.get(_VARIANTE.sub("", base))
    if kategorie:
        return kategorie
    probe = Item.model_validate({"typeLine": base, "baseType": base})
    return item_category(probe) or ""


def _resolve_base(zeilen: list[str], rarity: str, base_categories: dict[str, str]) -> str:
    """Die Basis: bei Rare/Unique die zweite Namenszeile, bei Magic steckt
    sie im Namen ("Cauterising Jingling Spirit Shield") — dann die längste
    bekannte Basis, die darin vorkommt."""
    if not zeilen:
        return ""
    if rarity in ("RARE", "UNIQUE") and len(zeilen) >= 2:
        return zeilen[1]
    name = zeilen[0]
    if rarity == "MAGIC" and base_categories:
        treffer = [b for b in base_categories if b in name]
        if treffer:
            return max(treffer, key=len)
    return name


def _guide_item(slot: str, text: str, base_categories: dict[str, str]) -> GuideItem | None:
    zeilen = [z.strip() for z in text.strip().splitlines() if z.strip()]
    if not zeilen or not zeilen[0].startswith("Rarity:"):
        return None
    rarity = zeilen[0].split(":", 1)[1].strip().upper()
    kopf: list[str] = []
    rest = zeilen[1:]
    # Namenszeilen: bis zur ersten Zeile mit Doppelpunkt oder Mod-Prefix.
    while rest and ":" not in rest[0] and not rest[0].startswith("{") and len(kopf) < 2:
        kopf.append(rest.pop(0))
    base = _resolve_base(kopf, rarity, base_categories)
    implizit = 0
    mods: list[tuple[str, list[float]]] = []
    for zeile in rest:
        if zeile.startswith("Implicits:"):
            try:
                implizit = int(zeile.split(":", 1)[1])
            except ValueError:
                implizit = 0
            continue
        if _KOPF.match(_PREFIX.sub("", zeile)) and not zeile.startswith("{"):
            continue
        if implizit > 0:                      # Implizite hängen an der Basis
            implizit -= 1
            continue
        sauber = _FARBE.sub("", _PREFIX.sub("", zeile))
        sauber = _SPANNE.sub(lambda m: m.group(1), sauber)
        mods.append((mod_identity(sauber), mod_values(sauber)))
    return GuideItem(slot, base, _guide_slot_category(slot, base, base_categories),
                     mods, unique=rarity == "UNIQUE")


def _level_range(titel: str) -> tuple[int, int]:
    spanne = _LEVEL_SPANNE.search(titel)
    if spanne:
        a, b = int(spanne.group(1)), int(spanne.group(2))
        if 1 <= a <= b <= 100:
            return a, b
    einzeln = _LEVEL_EINZELN.search(titel)
    if einzeln:
        a = int(einzeln.group(1))
        return a, 100
    return 0, 0


# PoB-Verweise auf Baum-Nummern in Set-Titeln: "Level 41-60 {3}", "{6,7}".
_VERWEIS = re.compile(r"\{[\d,\s]*\}")


def clean_title(titel: str) -> str:
    """"^4Level 41-60 {3}" → "Level 41-60"."""
    return " ".join(_VERWEIS.sub("", _FARBE.sub("", titel)).split())


def guide_sets(wurzel: ElementTree.Element,
               base_categories: dict[str, str] | None = None) -> list[GuideSet]:
    """Die Ausrüstungs-Sets eines PoB-Builds, mit Levelspanne aus dem
    Titel ("Level 41-60" → 41–60, "Lvl 90 …" → 90–100, sonst 0–0)."""
    basen = base_categories or {}
    items_knoten = wurzel.find("Items")
    if items_knoten is None:
        return []
    texte = {it.get("id"): it.text or "" for it in items_knoten.findall("Item")}
    ergebnis = []
    for satz in items_knoten.findall("ItemSet"):
        titel = clean_title(satz.get("title") or "") or f"Set {satz.get('id')}"
        teile = []
        for slot in satz.findall("Slot"):
            name, kennung = slot.get("name") or "", slot.get("itemId") or "0"
            if kennung == "0" or name.startswith("Flask") or "Abyssal" in name \
                    or "Swap" in name or kennung not in texte:
                continue
            teil = _guide_item(name, texte[kennung], basen)
            if teil is not None:
                teile.append(teil)
        low, high = _level_range(titel)
        ergebnis.append(GuideSet(titel, low, high, teile))
    return ergebnis


def choose_set(saetze: list[GuideSet], level: int) -> GuideSet | None:
    """Das Set für dieses Level: das, dessen Spanne es enthält; sonst das
    mit der höchsten Untergrenze darunter; sonst das erste."""
    if not saetze:
        return None
    passend = [s for s in saetze if s.low and s.low <= level <= s.high]
    if passend:
        return min(passend, key=lambda s: s.high - s.low)
    darunter = [s for s in saetze if s.low and s.low <= level]
    if darunter:
        return max(darunter, key=lambda s: s.low)
    return saetze[0]
