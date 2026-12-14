"""Was ein Charakter von einem Fund will — die Wunschliste hinter den
guten Funden (ARCHITEKTUR §4.67).

Peter, 2026-12-13, nach dem ersten Abend mit Stufe 1 (§4.66): "Die Items
werden zwar hervorgehoben und manchmal ertönt auch der Bass, aber sinnvoll
ist das noch nicht wirklich. D.h. wir brauchen einen Editor für die
individuellen Prioritäten." Der Log zeigte, woran es lag: Stufe 1 wertet
für jeden Charakter dasselbe — ein Steel Circlet mit Energy Shield schlug
bei seinem Life-basierten Chieftain an, jeder 4-Link bis Level 60, fast
jede Boots mit Movement Speed.

Jeder Charakter bekommt deshalb eine Wunschliste: je Wertegruppe (Life,
Fire Resistance, Spell Damage, …) eine Stufe, dazu die Verteidigungsarten
der Rüstungsteile, die Waffenarten und die Level, bis zu denen 3- und
4-Links zählen.

**Die Stufen** (Peter, 2026-12-13, statt der ersten drei Ignore/Nice/
Important): -2 Brick, -1 lieber nicht, 0 nicht relevant, 1 OK, 2 Nice to
have, 3 Essential, 4 Must have. Brick und Must have sind keine Punkte,
sondern Bedingungen: Ein Teil mit einem Brick-Mod ist nie ein Fund, eines
ohne einen Must-have-Wert auch nicht — aber nur auf Teilen, auf denen der
Wert überhaupt rollen kann (Peter: "Handschuhe müssen anders behandelt
werden als Stiefel oder Ringe"). Die Rechnung steht in ``good_finds``.

**Eigene Einträge** (``custom``): ein einzelner Mod, an seiner Identität
("#% increased Rarity of Items found"), für alles, was in keine Gruppe
passt — angelegt per Rechtsklick auf die Mod-Zeile eines Items. Ein
eigener Eintrag geht der Gruppe vor, in die derselbe Mod fiele.

**Vorbelegung, damit niemand bei null anfängt:**

* aus dem Charakter selbst (``from_character``): Verteidigung aus der
  angelegten Rüstung, Schadensart aus den Tags der Haupt-Gem, Waffenarten
  aus den angelegten Waffen. Das gilt auch ohne gespeicherte Liste.
* aus einem Build-Guide (``from_guide``): Path-of-Building-Builds wie
  Pohx' RF-Guide führen Ausrüstungs-Sets je Levelabschnitt ("Level 41-60",
  "Level 61-80"). Was auf mehreren Teilen des passenden Sets steht, ist
  wichtig, was auf einem steht, nett. Peter: "Evtl. können wir auch aus
  einem Build-Guide mehr lesen."

poe.ninja bleibt außen vor (Peters Entscheidung): Die Build-Schnittstelle
dort ist nicht dokumentiert und zeigt fast nur Endgame-Charaktere.

Reine Funktionen ohne Qt, wie ``good_finds``.
"""

from __future__ import annotations

import json
import logging
import re
import weakref
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from poe_view import config
from poe_view.api.models import WEAPON_CLASSES, Item, item_category
from poe_view.services import atomic_json
from poe_view.services.mod_collection import mod_identity

log = logging.getLogger(__name__)

BRICK, AVOID, IGNORE, OK, NICE, ESSENTIAL, MUST = -2, -1, 0, 1, 2, 3, 4
# Reihenfolge in Editor und Menü: das Wichtigste oben.
WEIGHTS = (MUST, ESSENTIAL, NICE, OK, IGNORE, AVOID, BRICK)
_WEIGHT_NAMES = {MUST: "Must have", ESSENTIAL: "Essential", NICE: "Nice to have",
                 OK: "OK", IGNORE: "Not relevant", AVOID: "Rather not", BRICK: "Brick"}


def weight_label(weight: int) -> str:
    """"+3 Essential", "0 Not relevant", "-2 Brick"."""
    zahl = f"+{weight}" if weight > 0 else str(weight)
    return f"{zahl} {_WEIGHT_NAMES[weight]}"


# Version 2: die Skala -2..4. Version 1 kannte nur 1 (Nice) und 2
# (Important) — beim Lesen umgerechnet.
FILE_VERSION = 2
_FROM_V1 = {1: NICE, 2: ESSENTIAL}
# Längste Identität, die ein eigener Eintrag tragen darf — Schutz gegen
# eine Import-Datei mit Unfug, kein echter Mod kommt in die Nähe.
_MAX_IDENTITY = 300


@dataclass(frozen=True)
class StatGroup:
    """Eine Wertegruppe: woran ihre Mods zu erkennen sind (an der
    Identität, also der Zeile ohne Zahlen) und wo sie zählt."""
    key: str
    label: str
    section: str
    pattern: re.Pattern
    # Nur auf diesen Kategorien (``None`` = überall). Movement Speed zählt
    # nur auf Boots — auf anderen Teilen ist es ein Nebenwert.
    categories: frozenset[str] | None = None


def _g(key: str, label: str, section: str, *muster: str,
       categories: tuple[str, ...] | None = None) -> StatGroup:
    return StatGroup(key, label, section, re.compile("|".join(f"(?:^{m}$)" for m in muster)),
                     frozenset(categories) if categories else None)


DEFENCE, RESIST, OFFENCE = "Life & defence", "Resistances & attributes", "Damage & other"

# Die Muster wurden an den Identitäten in Peters Mod-Sammlung geprüft
# (5585 Explicit-Identitäten, die häufigsten 260 von Hand durchgesehen).
# Ein Mod kann in mehrere Gruppen fallen ("Fire and Cold Resistances",
# "Armour and Energy Shield", "all Attributes") — er zählt dann mit dem
# höchsten Gewicht seiner Gruppen.
GROUPS: tuple[StatGroup, ...] = (
    _g("life", "Life", DEFENCE, r"# to maximum Life", r"#% increased maximum Life"),
    _g("life_regen", "Life Regeneration", DEFENCE, r"Regenerate # Life per second",
       r"#% increased Life Regeneration rate", r"Regenerate #% of Life per second"),
    _g("energy_shield", "Energy Shield", DEFENCE, r"# to maximum Energy Shield",
       r"#% increased (?:maximum )?Energy Shield",
       r"#% increased (?:Armour|Evasion) and Energy Shield",
       r"#% increased Armour, Evasion and Energy Shield"),
    _g("armour", "Armour", DEFENCE, r"# to Armour", r"#% increased Armour",
       r"#% increased Armour and (?:Evasion|Energy Shield)",
       r"#% increased Armour, Evasion and Energy Shield"),
    _g("evasion", "Evasion", DEFENCE, r"# to Evasion Rating", r"#% increased Evasion Rating",
       r"#% increased (?:Armour and Evasion|Evasion and Energy Shield)",
       r"#% increased Armour, Evasion and Energy Shield"),
    _g("mana", "Mana", DEFENCE, r"# to maximum Mana", r"#% increased maximum Mana",
       r"#% increased Mana Regeneration Rate", r"Regenerate # Mana per second"),
    _g("block", "Block", DEFENCE, r"#% Chance to Block.*", r"#% increased Chance to Block",
       r"#% to Chance to Block.*"),
    _g("suppress", "Spell Suppression", DEFENCE, r"#% chance to Suppress Spell Damage"),
    _g("movement", "Movement Speed (boots)", DEFENCE, r"#% increased Movement Speed",
       categories=("Boots",)),

    _g("fire_res", "Fire Resistance", RESIST, r"#% to Fire Resistance",
       r"#% to Fire and (?:Cold|Lightning|Chaos) Resistances",
       r"#% to all Elemental Resistances"),
    _g("cold_res", "Cold Resistance", RESIST, r"#% to Cold Resistance",
       r"#% to (?:Fire and Cold|Cold and Lightning|Cold and Chaos) Resistances",
       r"#% to all Elemental Resistances"),
    _g("lightning_res", "Lightning Resistance", RESIST, r"#% to Lightning Resistance",
       r"#% to (?:Fire and Lightning|Cold and Lightning|Lightning and Chaos) Resistances",
       r"#% to all Elemental Resistances"),
    _g("chaos_res", "Chaos Resistance", RESIST, r"#% to Chaos Resistance",
       r"#% to (?:Fire|Cold|Lightning) and Chaos Resistances"),
    _g("strength", "Strength", RESIST, r"# to Strength",
       r"# to Strength and (?:Dexterity|Intelligence)", r"# to all Attributes"),
    _g("dexterity", "Dexterity", RESIST, r"# to Dexterity",
       r"# to (?:Strength and Dexterity|Dexterity and Intelligence)", r"# to all Attributes"),
    _g("intelligence", "Intelligence", RESIST, r"# to Intelligence",
       r"# to (?:Strength|Dexterity) and Intelligence", r"# to all Attributes"),

    _g("physical", "Physical Damage", OFFENCE, r"#% increased (?:Global )?Physical Damage",
       r"Adds # to # Physical Damage(?: to Attacks)?"),
    _g("fire", "Fire Damage", OFFENCE, r"#% increased Fire Damage",
       r"Adds # to # Fire Damage(?: to Attacks| to Spells)?", r"#% increased Burning Damage"),
    _g("cold", "Cold Damage", OFFENCE, r"#% increased Cold Damage",
       r"Adds # to # Cold Damage(?: to Attacks| to Spells)?"),
    _g("lightning", "Lightning Damage", OFFENCE, r"#% increased Lightning Damage",
       r"Adds # to # Lightning Damage(?: to Attacks| to Spells)?"),
    _g("chaos", "Chaos Damage", OFFENCE, r"#% increased Chaos Damage",
       r"Adds # to # Chaos Damage(?: to Attacks| to Spells)?"),
    _g("elemental", "Elemental Damage", OFFENCE, r"#% increased Elemental Damage",
       r"#% increased Elemental Damage with Attack Skills"),
    _g("dot", "Damage over Time", OFFENCE, r"#% increased Damage over Time",
       r"#% to (?:Fire |Cold |Physical |Chaos )?Damage over Time Multiplier"),
    _g("spell", "Spell Damage", OFFENCE, r"#% increased Spell Damage",
       r"Adds # to # (?:Fire|Cold|Lightning|Chaos|Physical) Damage to Spells"),
    _g("attack_speed", "Attack Speed", OFFENCE, r"#% increased Attack Speed",
       r"#% increased Attack and Cast Speed"),
    _g("cast_speed", "Cast Speed", OFFENCE, r"#% increased Cast Speed",
       r"#% increased Attack and Cast Speed"),
    _g("crit", "Critical Strike", OFFENCE, r"#% increased (?:Global |Spell )?Critical Strike Chance",
       r"#% to Global Critical Strike Multiplier"),
    _g("area", "Area of Effect", OFFENCE, r"#% increased Area of Effect", r"#% increased Area Damage"),
    _g("gem_level", "+ Gem levels", OFFENCE, r"# to Level of (?:all |Socketed ).*Gems"),
    _g("minion", "Minions", OFFENCE, r"Minions .*"),
)
GROUP_BY_KEY = {g.key: g for g in GROUPS}
SECTIONS = (DEFENCE, RESIST, OFFENCE)

DEFENCES = ("Armour", "Evasion", "Energy Shield")
# Wo die Verteidigungsart eine Wahl ist. Schilde bleiben draußen: Pohx'
# RF-Guide trägt bis 60 einen Spirit Shield (Energy Shield) zur
# Armour-Rüstung, danach einen Tower Shield.
ARMOUR_SLOTS = frozenset({"Helmet", "Body Armour", "Gloves", "Boots"})
# Was in die Waffenhand passt; die Auswahl im Editor.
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
    # Eigene Einträge: Mod-Identität → Stufe (auch 0, das überstimmt dann
    # eine Gruppe).
    custom: dict[str, int] = field(default_factory=dict)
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
    # Woher die Liste stammt, für den Editor ("character", "guide").
    source: str = "character"
    # Bei einer Guide-Vorbelegung: Link/Code und der Name des Sets, damit
    # "neu einlesen" ohne Suchen geht.
    guide: str = ""
    guide_set: str = ""

    def weight(self, key: str) -> int:
        return self.weights.get(key, IGNORE)

    def resolve(self, identity: str, category: str) -> tuple[str, int]:
        """Was über einen Mod auf dieser Kategorie entscheidet: Name und
        Stufe. Sein eigener Eintrag, sonst seine Gruppen; fällt er in
        mehrere ("Fire and Cold Resistances"), die höchste — und nur wenn
        keine positiv ist, die niedrigste, damit ein "lieber nicht" nicht
        von einem "nicht relevant" verdeckt wird. ``("", 0)`` für einen Mod,
        über den nichts gesagt ist."""
        if identity in self.custom:
            return identity, self.custom[identity]
        gruppen = groups_of(identity, category)
        if not gruppen:
            return "", IGNORE
        hoechste = max(gruppen, key=self.weight)
        if self.weight(hoechste) <= 0:
            hoechste = min(gruppen, key=self.weight)
        return GROUP_BY_KEY[hoechste].label, self.weight(hoechste)

    def mod_weight(self, identity: str, category: str) -> int:
        return self.resolve(identity, category)[1]

    def missing_musts(self, identities: list[str], category: str, knowledge) -> list[str]:
        """Die Must-have-Einträge, die dem Teil fehlen — nur die, die auf
        dieser Kategorie überhaupt rollen können (ein Zepter fällt nicht
        wegen "Must have Life" heraus). Die Namen, für das Log."""
        fehlend = []
        moeglich = rollable_groups(knowledge, category)
        for schluessel, stufe in self.weights.items():
            if stufe != MUST or schluessel not in moeglich:
                continue
            if not any(schluessel in groups_of(i, category) for i in identities):
                fehlend.append(GROUP_BY_KEY[schluessel].label)
        for identitaet, stufe in self.custom.items():
            if stufe == MUST and knowledge.has(identitaet, category) \
                    and identitaet not in identities:
                fehlend.append(identitaet)
        return fehlend

    def potential(self, category: str, knowledge, slots: int) -> int:
        """Die Punkte der ``slots`` höchsten positiven Einträge, die auf
        dieser Kategorie rollen können — woran ein Teil gemessen wird.
        Ein Ring wird so nicht an Movement Speed gemessen."""
        moeglich = rollable_groups(knowledge, category)
        stufen = [self.weight(g) for g in moeglich if self.weight(g) > 0]
        stufen += [w for i, w in self.custom.items() if w > 0 and knowledge.has(i, category)]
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

    def to_payload(self) -> dict:
        return {"weights": {k: v for k, v in self.weights.items() if v},
                "custom": dict(sorted(self.custom.items())),
                "defences": sorted(self.defences), "weapons": sorted(self.weapons),
                "three_link_until": self.three_link_until,
                "four_link_until": self.four_link_until,
                "source": self.source, "guide": self.guide, "guide_set": self.guide_set}

    @classmethod
    def from_payload(cls, roh: object, version: int = FILE_VERSION) -> Wishes | None:
        if not isinstance(roh, dict):
            return None
        gewichte = roh.get("weights")
        gewichte = gewichte if isinstance(gewichte, dict) else {}
        if version < 2:
            gewichte = {k: _FROM_V1.get(v) for k, v in gewichte.items()}
        eigene = roh.get("custom")
        eigene = eigene if isinstance(eigene, dict) else {}
        return cls(
            weights={k: v for k, v in gewichte.items()
                     if k in GROUP_BY_KEY and _is_weight(v) and v != IGNORE},
            custom={k: v for k, v in eigene.items()
                    if isinstance(k, str) and 0 < len(k) <= _MAX_IDENTITY and _is_weight(v)},
            defences={d for d in roh.get("defences") or [] if d in DEFENCES},
            weapons={w for w in roh.get("weapons") or [] if w in WEAPON_CHOICES},
            three_link_until=_int(roh.get("three_link_until"), 20),
            four_link_until=_int(roh.get("four_link_until"), 30),
            source=str(roh.get("source") or "character"),
            guide=str(roh.get("guide") or ""),
            guide_set=str(roh.get("guide_set") or ""))


def _is_weight(wert: object) -> bool:
    return isinstance(wert, int) and not isinstance(wert, bool) and wert in WEIGHTS


def _int(wert: object, ersatz: int) -> int:
    return wert if isinstance(wert, int) and not isinstance(wert, bool) and 0 <= wert <= 100 \
        else ersatz


# --- Speichern ------------------------------------------------------------ #

def path_for(account_name: str) -> Path:
    """Eine Datei je Konto. Als Funktion, damit die Testfixture greift
    (CLAUDE.md, "Tests")."""
    sicher = re.sub(r"[^A-Za-z0-9#_-]", "_", account_name or "unknown")
    return config.APP_DATA_DIR / f"find-wishes-{sicher}.json"


def load(path: Path) -> dict[str, Wishes]:
    try:
        roh = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(roh, dict) or not isinstance(roh.get("characters"), dict):
        return {}
    version = roh.get("version") if isinstance(roh.get("version"), int) else 1
    ergebnis = {}
    for name, eintrag in roh["characters"].items():
        wuensche = Wishes.from_payload(eintrag, version)
        if wuensche is not None:
            ergebnis[str(name)] = wuensche
    return ergebnis


def save(wishes: dict[str, Wishes], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json.write_json(path, {"version": FILE_VERSION, "characters": {
        name: w.to_payload() for name, w in sorted(wishes.items())}})


# --- Export/Import einer einzelnen Liste ---------------------------------- #
# Peter, 2026-12-13: "man sollte den Filter exportieren und importieren
# können, dass ich ihn austauschen oder speichern kann." Eine Datei je
# Liste, OHNE Konto- und Charakternamen — sie soll sich weitergeben lassen.

EXPORT_KIND = "PoE-VIEW2 good-find wishes"


def write_export(wishes: Wishes, path: Path) -> None:
    atomic_json.write_json(path, {"kind": EXPORT_KIND, "version": FILE_VERSION,
                                  "wishes": wishes.to_payload()})


def read_export(path: Path) -> Wishes:
    """Eine exportierte Liste. ``ValueError`` mit einem Satz für den
    Nutzer, wenn die Datei keine ist."""
    try:
        roh = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"the file could not be read ({exc.strerror or exc})") from exc
    except ValueError as exc:
        raise ValueError("the file is not valid JSON") from exc
    if not isinstance(roh, dict) or roh.get("kind") != EXPORT_KIND:
        raise ValueError("the file is not a PoE-VIEW2 good-find wish list")
    version = roh.get("version") if isinstance(roh.get("version"), int) else 1
    if version > FILE_VERSION:
        raise ValueError("the file comes from a newer PoE-VIEW2 — please update")
    wuensche = Wishes.from_payload(roh.get("wishes"), version)
    if wuensche is None:
        raise ValueError("the file contains no wish list")
    return wuensche


# --- Vorbelegung aus dem Charakter ---------------------------------------- #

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
    """Eine Wunschliste aus dem, was der Charakter trägt.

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
    return Wishes(weights=gewichte, defences=verteidigung, weapons=waffen, source="character")


# --- Vorbelegung aus einem Build-Guide ------------------------------------ #

@dataclass
class GuideItem:
    slot: str
    base: str
    category: str
    lines: list[tuple[str, bool]]            # (Identität, gecraftet)
    defences: frozenset[str]
    unique: bool = False


@dataclass
class GuideSet:
    title: str
    low: int
    high: int
    items: list[GuideItem]


_PERCENTILE = {"ArmourBasePercentile": "Armour", "EvasionBasePercentile": "Evasion",
               "EnergyShieldBasePercentile": "Energy Shield"}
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
    verteidigung = frozenset(_PERCENTILE[z.split(":", 1)[0]] for z in rest
                             if z.split(":", 1)[0] in _PERCENTILE)
    implizit = 0
    mods: list[tuple[str, bool]] = []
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
        praefix = _PREFIX.match(zeile)
        gecraftet = bool(praefix and "{crafted}" in praefix.group(0))
        sauber = _FARBE.sub("", _PREFIX.sub("", zeile))
        sauber = _SPANNE.sub(lambda m: m.group(1), sauber)
        mods.append((mod_identity(sauber), gecraftet))
    return GuideItem(slot, base, _guide_slot_category(slot, base, base_categories),
                     mods, verteidigung, unique=rarity == "UNIQUE")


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


def from_guide(satz: GuideSet, guide: str = "") -> Wishes:
    """Eine Wunschliste aus einem Ausrüstungs-Set.

    Je Gruppe gezählt, auf wie vielen Teilen sie gewürfelt steht: ab
    zwei Teilen Essential, auf einem Nice to have. Gecraftete Zeilen zählen höchstens
    als nett — der Guide craftet sie, ein Drop mit ihnen ist ein Bonus.
    Ausnahme Movement Speed auf Boots: Peter: "Movement Speed ist
    natürlich am Anfang auch wichtig", und Pohx craftet es nur, weil es
    auf seinen Beispiel-Boots fehlt."""
    teile_je_gruppe: dict[str, int] = {}
    nur_gecraftet: dict[str, bool] = {}
    verteidigung: set[str] = set()
    waffen: set[str] = set()
    for teil in satz.items:
        if teil.slot.startswith("Weapon") and teil.category in WEAPON_CHOICES:
            waffen.add(teil.category)
        # Uniques sagen nichts darüber, was ein Rare-Drop haben soll —
        # weder ihre festen Mods noch ihre Basis (Pohx' "Scholar's Robe"
        # ab Level 90 ist ein Unique auf Energy-Shield-Basis).
        if teil.unique:
            continue
        if teil.category in ARMOUR_SLOTS:
            verteidigung |= teil.defences
        gesehen: dict[str, bool] = {}
        for identitaet, gecraftet in teil.lines:
            for schluessel in groups_of(identitaet, teil.category):
                gesehen[schluessel] = gesehen.get(schluessel, True) and gecraftet
        for schluessel, gecraftet in gesehen.items():
            teile_je_gruppe[schluessel] = teile_je_gruppe.get(schluessel, 0) + 1
            nur_gecraftet[schluessel] = nur_gecraftet.get(schluessel, True) and gecraftet
    gewichte = {}
    for schluessel, anzahl in teile_je_gruppe.items():
        if schluessel == "movement" or (anzahl >= 2 and not nur_gecraftet[schluessel]):
            gewichte[schluessel] = ESSENTIAL
        else:
            gewichte[schluessel] = NICE
    return Wishes(weights=gewichte, defences=verteidigung, weapons=waffen,
                  source="guide", guide=guide, guide_set=satz.title)
