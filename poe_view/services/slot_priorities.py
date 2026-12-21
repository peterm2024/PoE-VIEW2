"""Prioritätenlisten je Ausrüstungsplatz (ARCHITEKTUR §4.69).

Peter, 2026-12-15, mit einer Skizze des Character-Viewers: je Platz eine
Liste "sortiert TopDown", dazu Zielwerte wie "> 70 Life" oder "> T3 Life"
(aus Pohx' Crafting Guide). "Das sind natürlich alles theoretische Werte
und jeder Spieler ist froh, wenn er überhaupt Items findet die ähnliche
Werte haben."

Die Wunschliste bis v0.29.0 kannte je Wertegruppe EINE Stufe für alle Plätze —
ein Ring braucht aber anderes als ein Gürtel. Hier sagt die Reihenfolge,
was wichtiger ist, und der Zielwert, wie viel davon gewünscht ist. Ein
Zielwert ist ein Ziel, keine Grenze.

Ein Eintrag (``Wish``) nennt einen Wert (``stat``):
* aus dem Katalog ``STATS`` — das Übliche, unter lesbaren Namen, auch
  Einfluss-, Veiled- und Corrupted-Mods, die in keiner natürlichen Leiter
  stehen. Auf welchen Plätzen es die gibt, stammt aus den
  ``spawn_weights`` der RePoE-Daten (nachgesehen 2026-12-15);
* oder ``mod:<Identität>`` — jeder andere Mod, der auf dem Platz rollt.

Reine Funktionen ohne Qt.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from poe_view import config
from poe_view.api.models import WEAPON_CLASSES
from poe_view.services import atomic_json
from poe_view.services.find_wishes import GuideSet, groups_of

log = logging.getLogger(__name__)

# Schlüssel der Listen → Beschriftung. Beide Ringe teilen sich eine Liste.
# Flask, Jewel und Map kamen am 2026-12-21 dazu (Peter): je eine Liste für
# alle Flaschen, für Juwelen samt Abyss (ohne Cluster) und eine reine
# Wunschliste für Maps.
SLOTS: dict[str, str] = {
    "Helm": "Helmet", "Amulet": "Amulet", "Weapon": "Weapon", "Ring": "Ring",
    "BodyArmour": "Body Armour", "Offhand": "Off Hand", "Gloves": "Gloves",
    "Belt": "Belt", "Boots": "Boots", "Flask": "Flask", "Jewel": "Jewel", "Map": "Map"}

_WEAPONS = tuple(sorted(WEAPON_CLASSES - {"Fishing Rod"}))
SLOT_CATEGORIES: dict[str, tuple[str, ...]] = {
    "Helm": ("Helmet",), "Amulet": ("Amulet",), "Weapon": _WEAPONS, "Ring": ("Ring",),
    "BodyArmour": ("Body Armour",), "Offhand": ("Shield", "Quiver", *_WEAPONS),
    "Gloves": ("Gloves",), "Belt": ("Belt",), "Boots": ("Boots",),
    "Flask": ("Flask",), "Jewel": ("Jewel",), "Map": ("Map",)}

_ARMOUR = ("Helm", "BodyArmour", "Offhand", "Gloves", "Boots")


_SLOT_OF_CATEGORY = {"Helmet": "Helm", "Amulet": "Amulet", "Ring": "Ring",
                     "Body Armour": "BodyArmour", "Shield": "Offhand", "Quiver": "Offhand",
                     "Gloves": "Gloves", "Belt": "Belt", "Boots": "Boots",
                     "Flask": "Flask", "Jewel": "Jewel"}


def slot_of_category(category: str) -> str | None:
    """"Helmet" → "Helm", jede Waffenart → "Weapon"."""
    return _SLOT_OF_CATEGORY.get(category) or ("Weapon" if category in WEAPON_CLASSES else None)


# Maps erkennt ``item_category`` nicht (und soll es nicht: Die Mod-Sammlung
# ordnet nach ihr). Seit Covens heißt die Basis "Map (Tier 16)", davor
# "Cemetery Map".
_MAP_BASE = re.compile(r"(?:^Map \(Tier \d+\)| Map)$")


def slot_of_item(category: str, base: str) -> str | None:
    """Die Liste für ein Teil: wie ``slot_of_category``, dazu Maps an
    ihrer Basis — und ohne Cluster-Juwelen. Die leben von Notables und
    Enchants, nicht von Zielwerten (Peter, 2026-12-21)."""
    if _MAP_BASE.search(base):
        return "Map"
    if base.endswith("Cluster Jewel"):
        return None
    return slot_of_category(category)


def list_slot(slot_id: str) -> str:
    """Der Listenschlüssel zu einer ``inventoryId``: "Ring2" → "Ring"."""
    return "Ring" if slot_id == "Ring2" else slot_id


@dataclass(frozen=True)
class Stat:
    key: str
    label: str
    # Die Identitäten, die zählen; die erste ist die, an deren Leiter Tiers
    # und Höchstwerte hängen.
    identities: tuple[str, ...] = ()
    # Plätze, auf denen es den Wert nur als Einfluss-, Veiled-, Eldritch-
    # oder Corrupted-Mod gibt. Die natürlichen kommen aus der Datenbank.
    slots: tuple[str, ...] = ()
    # Statt eines Mods eine Eigenschaft des Teils ("Armour: 1043").
    item_property: str = ""
    # Wie mehrere Zeilen zusammen zählen: "sum" (Vorgabe), "max" (nur die
    # stärkste) oder "elements" (Summe, jede Zeile so oft, wie sie
    # Elemente nennt — "to all Elemental Resistances" dreifach).
    combine: str = "sum"
    # Prozent auch ohne Mod-Zeile (Eigenschaften wie "Item Quantity: +65%").
    percent_property: bool = False

    @property
    def short(self) -> str:
        """Der Name für die schmalen Listen: "DoT Multi"."""
        return _SHORT.get(self.key, self.label)

    @property
    def percent(self) -> bool:
        return self.percent_property or (bool(self.identities) and "#%" in self.identities[0])


def _res(art: str) -> tuple[str, ...]:
    arten = ("Fire", "Cold", "Lightning", "Chaos")
    paare = tuple(f"#% to {a} and {b} Resistances" for i, a in enumerate(arten)
                  for b in arten[i + 1:] if art in (a, b))
    alle = ("#% to all Elemental Resistances",) if art != "Chaos" else ()
    return (f"#% to {art} Resistance", *paare, *alle)


# Alle Zeilen mit einer Element-Resistenz; die erste ist der Maßstab
# (Tier-Leiter, Höchstwert).
_ELE_RES = (
    *(f"#% to {a} Resistance" for a in ("Fire", "Cold", "Lightning")),
    *(f"#% to {a} and {b} Resistances" for a, b in (
        ("Fire", "Cold"), ("Fire", "Lightning"), ("Cold", "Lightning"),
        ("Fire", "Chaos"), ("Cold", "Chaos"), ("Lightning", "Chaos"))),
    "#% to all Elemental Resistances")


def elements_in(identity: str) -> int:
    """Wie viele Element-Resistenzen eine Zeile nennt."""
    if "all Elemental Resistances" in identity:
        return 3
    return sum(a in identity for a in ("Fire", "Cold", "Lightning"))


def _attr(name: str) -> tuple[str, ...]:
    paare = ("Strength and Dexterity", "Strength and Intelligence", "Dexterity and Intelligence")
    return (f"# to {name}", *(f"# to {p}" for p in paare if name in p), "# to all Attributes")


STATS: tuple[Stat, ...] = (
    Stat("life", "Life", ("# to maximum Life",)),
    Stat("life_pct", "increased maximum Life", ("#% increased maximum Life",),
         ("Belt", "BodyArmour", "Offhand")),
    Stat("regen", "Life Regeneration per second", ("Regenerate # Life per second",)),
    Stat("regen_pct", "Life Regeneration rate", ("#% increased Life Regeneration rate",)),
    Stat("recovery", "Life Recovery rate", ("#% increased Life Recovery rate",),
         ("Belt", "BodyArmour")),
    Stat("armour", "Armour (total)", item_property="Armour", slots=_ARMOUR),
    Stat("evasion", "Evasion (total)", item_property="Evasion Rating", slots=_ARMOUR),
    Stat("energy_shield", "Energy Shield (total)", item_property="Energy Shield", slots=_ARMOUR),
    Stat("flat_es", "maximum Energy Shield", ("# to maximum Energy Shield",)),
    Stat("mana", "Mana", ("# to maximum Mana",)),
    Stat("fire_res", "Fire Resistance", _res("Fire")),
    Stat("cold_res", "Cold Resistance", _res("Cold")),
    Stat("lightning_res", "Lightning Resistance", _res("Lightning")),
    Stat("chaos_res", "Chaos Resistance", _res("Chaos")),
    # Peter, 2026-12-21: "mittels Harvest-Crafting die Resistenzen
    # umwandeln" — welches Element, ist dann egal. Umgewandelt wird EIN
    # Mod im selben Tier, also zählt der stärkste. Für andere Skillungen
    # zählt die Summe ("Total Res"), Chaos nicht mit.
    Stat("ele_res", "Elemental Resistance", _ELE_RES, combine="max"),
    Stat("total_ele_res", "Total Elemental Resistance", _ELE_RES, combine="elements"),
    Stat("max_fire_res", "maximum Fire Resistance",
         ("#% to maximum Fire Resistance", "#% to all maximum Resistances"),
         ("BodyArmour", "Boots", "Offhand")),
    Stat("strength", "Strength", _attr("Strength")),
    Stat("dexterity", "Dexterity", _attr("Dexterity")),
    Stat("intelligence", "Intelligence", _attr("Intelligence")),
    Stat("phys_red", "Physical Damage Reduction / taken as",
         ("#% additional Physical Damage Reduction",
          *(f"#% of Physical Damage from Hits taken as {a} Damage"
            for a in ("Fire", "Cold", "Lightning", "Chaos"))),
         ("Helm", "BodyArmour", "Offhand")),
    Stat("crit_red", "reduced Damage from Critical Strikes",
         ("You take #% reduced Extra Damage from Critical Strikes",)),
    Stat("suppress", "Spell Suppression", ("#% chance to Suppress Spell Damage",)),
    Stat("movement", "Movement Speed", ("#% increased Movement Speed",)),
    Stat("dot_multi", "Damage over Time Multiplier", ("#% to Damage over Time Multiplier",)),
    Stat("fire_dot_multi", "Fire Damage over Time Multiplier",
         ("#% to Fire Damage over Time Multiplier",)),
    Stat("fire_damage", "Fire Damage", ("#% increased Fire Damage",)),
    Stat("elemental_damage", "Elemental Damage", ("#% increased Elemental Damage",),
         ("Weapon", "Belt", "Helm")),
    Stat("spell_damage", "Spell Damage", ("#% increased Spell Damage",)),
    Stat("ignite", "chance to Ignite", ("#% chance to Ignite",)),
    Stat("fire_gems", "Level of Fire Gems",
         ("# to Level of all Fire Skill Gems", "# to Level of all Fire Spell Skill Gems",
          "# to Level of Socketed Fire Gems")),
    Stat("aoe_gems", "Level of Socketed AoE Gems", ("# to Level of Socketed AoE Gems",), _ARMOUR),
    Stat("area", "Area of Effect", ("#% increased Area of Effect",),
         ("Helm", "Gloves", "Amulet", "Ring", "Offhand", "Weapon")),
    Stat("min_charges", "Minimum Charges",
         tuple(f"# to Minimum {a} Charges" for a in ("Endurance", "Frenzy", "Power")),
         ("Ring", "Amulet", "Offhand")),
    Stat("cooldown", "Cooldown Recovery Rate", ("#% increased Cooldown Recovery Rate",),
         ("Belt", "Boots")),
    # Seit Covens heißt es "+21% to Item Rarity"; ältere Items tragen den
    # alten Satz.
    Stat("rarity", "Item Rarity", ("#% to Item Rarity",
                                   "#% increased Rarity of Items found")),
    Stat("attack_speed", "Attack Speed", ("#% increased Attack Speed",)),
    Stat("cast_speed", "Cast Speed", ("#% increased Cast Speed",)),
    Stat("crit_multi", "Critical Strike Multiplier",
         ("#% to Global Critical Strike Multiplier",)),
    # Maps: Was eine Map bringt, steht als Eigenschaft darauf, ihre Mods
    # sind fast nur Nachteile. Deshalb eine reine Wunschliste (Peter,
    # 2026-12-21). "Atlas Drops" gibt es seit Covens.
    Stat("map_quantity", "Item Quantity", item_property="Item Quantity", slots=("Map",),
         percent_property=True),
    Stat("map_rarity", "Item Rarity", item_property="Item Rarity", slots=("Map",),
         percent_property=True),
    Stat("pack_size", "Monster Pack Size", item_property="Monster Pack Size", slots=("Map",),
         percent_property=True),
    Stat("atlas_drops", "Atlas Drops", item_property="Atlas Drops", slots=("Map",),
         percent_property=True),
)
# Sammeln mehrere Werte des Katalogs in einem; der Guide trägt sie nicht
# ein — sonst stünde jede Fire-Res-Zeile dreimal in der Liste.
_COMBINED = frozenset({"ele_res", "total_ele_res"})
STAT_BY_KEY = {s.key: s for s in STATS}
# Kurz, wie Peter es in seiner Skizze schreibt; der volle Name steht im
# Tooltip und in der Auswahl.
_SHORT = {
    "life_pct": "% max Life", "regen": "Life Regen /s", "regen_pct": "% Life Regen",
    "recovery": "Life Recovery", "armour": "Armour", "evasion": "Evasion",
    "energy_shield": "Energy Shield", "flat_es": "flat Energy Shield",
    "fire_res": "Fire Res", "cold_res": "Cold Res", "lightning_res": "Lightning Res",
    "chaos_res": "Chaos Res", "max_fire_res": "max Fire Res",
    "ele_res": "Ele Res", "total_ele_res": "Total Ele Res", "map_quantity": "Quantity",
    "map_rarity": "Rarity", "pack_size": "Pack Size",
    "phys_red": "Phys Dam Red", "crit_red": "Crit Dam Red", "suppress": "Spell Suppress",
    "movement": "Movement", "dot_multi": "DoT Multi", "fire_dot_multi": "Fire DoT Multi",
    "elemental_damage": "Ele Damage", "fire_gems": "Fire Gems", "aoe_gems": "AoE Gems",
    "min_charges": "Min Charges", "cooldown": "Cooldown Rec", "crit_multi": "Crit Multi",
}
_MOD_PREFIX = "mod:"
_MAX_IDENTITY = 300      # Schutz gegen Unfug beim Import
_MAX_PER_SLOT = 50


def _mod_label(identity: str) -> str:
    """"#% increased Rarity of Items found" → "increased Rarity of Items
    found" — das Ziel steht in der Liste davor."""
    text = re.sub(r"^Adds # to # ", "average added ", identity)
    text = re.sub(r"^#%? (?:to )?", "", text)
    return " ".join(text.replace("#%", "").replace("#", "").split())


def stat(key: str) -> Stat | None:
    """Der Wert zu einem Schlüssel, ``None`` für einen unbekannten."""
    if key.startswith(_MOD_PREFIX):
        identitaet = key[len(_MOD_PREFIX):]
        if not identitaet or len(identitaet) > _MAX_IDENTITY:
            return None
        return Stat(key, _mod_label(identitaet), (identitaet,))
    return STAT_BY_KEY.get(key)


def choices(slot: str, knowledge) -> tuple[list[Stat], list[Stat]]:
    """Was sich für einen Platz wählen lässt: der Katalog (soweit es den
    Wert dort gibt) und alle übrigen Mods, die dort natürlich rollen. Ohne
    Mod-Datenbank der ganze Katalog."""
    if knowledge is None:
        return list(STATS), []
    rollbar = {i for k in SLOT_CATEGORIES[slot] for i in knowledge.identities_on(k)}
    katalog = [s for s in STATS if slot in s.slots or rollbar.intersection(s.identities[:1])
               or (s.key == "fire_gems" and rollbar.intersection(s.identities))]
    bekannt = {i for s in katalog for i in s.identities}
    uebrige = [stat(_MOD_PREFIX + i) for i in rollbar - bekannt]
    return katalog, sorted((s for s in uebrige if s), key=lambda s: s.label.lower())


def line_value(values: list[float]) -> float | None:
    """Der Wert einer Mod-Zeile, gemessen an einem Ziel: ihre Zahl, bei
    zweien der Durchschnitt ("Adds 46 to 80 Fire Damage" → 63). ``None``
    bei Zeilen ohne Zahl oder mit mehr Zahlen — dort ist nicht klar,
    welche zählt."""
    return sum(values) / len(values) if 1 <= len(values) <= 2 else None


def stats_for(identity: str, slot: str, knowledge) -> list[Stat]:
    """Als was sich diese Mod-Zeile auf die Liste setzen lässt: die Werte
    des Katalogs, zu denen sie zählt ("Fire and Chaos Resistances" → Fire
    und Chaos), sonst der Mod selbst."""
    treffer = [s for s in choices(slot, knowledge)[0] if identity in s.identities]
    eigen = stat(_MOD_PREFIX + identity)
    return treffer or ([eigen] if eigen else [])


# --- Zielwerte ------------------------------------------------------------ #

@dataclass(frozen=True)
class Wish:
    """Ein Eintrag: Wert und Ziel — eine Zahl, ein Tier oder nichts davon
    ("Chaos Res": Hauptsache, er ist drauf)."""
    stat: str
    value: float | None = None
    tier: int | None = None

    @property
    def goal_text(self) -> str:
        """Was im Eingabefeld steht: "70", "T3", ""."""
        if self.tier is not None:
            return f"T{self.tier}"
        return "" if self.value is None else f"{self.value:g}"

    @property
    def text(self) -> str:
        """"≥ 70 Life", "≥ 17% Life Regeneration rate", "≥ T3 Life"."""
        s = stat(self.stat)
        return self._with_goal(s.label if s else self.stat)

    @property
    def short_text(self) -> str:
        """Dasselbe für die schmalen Listen: "≥ 17% Life Regen"."""
        s = stat(self.stat)
        return self._with_goal(s.short if s else self.stat)

    def _with_goal(self, name: str) -> str:
        if not self.goal_text:
            return name
        s = stat(self.stat)
        # "≥ 17% Life Regen", nicht "≥ 17% % Life Regen".
        einheit = "%" if s and s.percent and self.tier is None else ""
        return f"≥ {self.goal_text}{einheit} {name.removeprefix('% ') if einheit else name}"


_ZAHL = re.compile(r"^(\d+(?:[.,]\d+)?)\s*%?$")
_TIER = re.compile(r"^T\s*(\d{1,2})$", re.IGNORECASE)
_MAX_VALUE = 100_000


def parse_goal(text: str) -> tuple[float | None, int | None]:
    """"70", "> 70", "≥17%", "+1" → (Zahl, None); "T3", "> T3" → (None,
    Tier); leer → (None, None). ``ValueError`` mit einem Satz für den
    Nutzer bei allem anderen."""
    sauber = re.sub(r"^\s*(?:>=|≥|>|\+)\s*", "", text).strip()
    if not sauber:
        return None, None
    tier = _TIER.match(sauber)
    if tier and int(tier.group(1)) > 0:
        return None, int(tier.group(1))
    zahl = _ZAHL.match(sauber)
    wert = float(zahl.group(1).replace(",", ".")) if zahl else 0.0
    if 0 < wert <= _MAX_VALUE:
        return wert, None
    raise ValueError("Enter a number (70), a tier (T3) or leave it empty.")


def ladder(s: Stat, slot: str, knowledge, category: str = "") -> list:
    """Die Tier-Leiter des Werts auf diesem Platz. Wo mehrere Arten auf den
    Platz passen (Waffen, Nebenhand), die des angelegten Teils
    (``category``), sonst die mit dem höchsten Wert."""
    if knowledge is None or not s.identities:
        return []
    arten = SLOT_CATEGORIES[slot]
    if category in arten:
        arten = (category,)
    leitern = [l for i in s.identities for k in arten if (l := knowledge.ladder(i, k))
               ] if s.key == "fire_gems" else [
                   l for k in arten if (l := knowledge.ladder(s.identities[0], k))]
    return max(leitern, key=lambda l: max(t.high for t in l), default=[])


def check_goal(wish: Wish, slot: str, knowledge, category: str = "") -> str:
    """Was gegen dieses Ziel spricht, als Satz — leer, wenn nichts."""
    s = stat(wish.stat)
    if wish.tier is None or s is None:
        return ""
    if knowledge is None:
        return "Tiers need the mod database, which is not loaded yet — enter a number."
    stufen = ladder(s, slot, knowledge, category)
    if not stufen:
        return f"{s.label} has no tiers here — enter a number."
    if wish.tier > len(stufen):
        return f"{s.label} only has T1 to T{len(stufen)} here."
    return ""


def reach_text(s: Stat, slot: str, level: int, knowledge, category: str = "") -> str:
    """Was es gibt, als Hilfe beim Eintragen: "Level 73: up to 114 · T1
    100–114, T2 85–99, T3 70–84"."""
    if knowledge is None or not s.identities:
        return ""
    einheit = "%" if s.percent else ""
    stufen = ladder(s, slot, knowledge, category)
    if not stufen:
        bester = knowledge.best_value(s.identities[0], "", level)
        return "" if bester is None else (
            f"Level {level}: up to {bester:g}{einheit}. No tiers — this one does not roll "
            "naturally here (influence, veiled, bench or corrupted).")
    erreichbar = [t.high for t in stufen if t.required_level <= level]
    teile = [f"T{n} {t.low:g}–{t.high:g}{einheit}" if t.low != t.high
             else f"T{n} {t.high:g}{einheit}"
             for n, t in enumerate(reversed(stufen), 1)][:4]
    kopf = f"Level {level}: up to {max(erreichbar):g}{einheit}" if erreichbar \
        else f"Rolls from level {stufen[0].required_level}"
    return f"{kopf} · " + ", ".join(teile)


# --- Die Listen eines Charakters ------------------------------------------ #

# Unter diesem Schlüssel steht neben den Plätzen, aus welcher Datei die
# Listen stammen. v0.30.0 übergeht ihn beim Lesen (kein bekannter Platz).
_FILE_KEY = "_file"


@dataclass
class SlotPriorities:
    """Alle Listen eines Charakters, dazu die Datei, aus der sie stammen.

    Peter, 2026-12-16: "den Namen der Liste, falls sie importiert wurde,
    und einen *, falls Änderungen stattgefunden haben. Dann kann man sich
    selber Templates anlegen". Gemerkt wird ein Abdruck des Standes in der
    Datei statt eines Schalters "geändert": So zählt jede Änderung, egal
    von wo, und wer sie zurücknimmt, hat wieder die Liste aus der Datei."""
    slots: dict[str, list[Wish]] = field(default_factory=dict)
    file_name: str = field(default="", compare=False)
    _file_mark: str = field(default="", compare=False, repr=False)

    def wishes(self, slot: str) -> list[Wish]:
        return self.slots.setdefault(list_slot(slot), [])

    def is_empty(self) -> bool:
        return not any(self.slots.values())

    def _mark(self) -> str:
        stand = [(slot, [(w.stat, w.goal_text) for w in self.slots[slot]])
                 for slot in sorted(self.slots) if self.slots[slot]]
        return hashlib.sha1(repr(stand).encode("utf-8")).hexdigest()

    def belongs_to_file(self, name: str) -> None:
        """Der jetzige Stand ist der in dieser Datei (Import, Export).
        Ein leerer Name löst die Verbindung."""
        self.file_name = name
        self._file_mark = self._mark() if name else ""

    @property
    def changed(self) -> bool:
        """Weicht der Stand von der Datei ab? Ohne Datei: nein."""
        return bool(self.file_name) and self._mark() != self._file_mark

    def to_payload(self) -> dict:
        return {slot: [{"stat": w.stat}
                       | ({"value": w.value} if w.value is not None else {})
                       | ({"tier": w.tier} if w.tier is not None else {}) for w in liste]
                for slot, liste in self.slots.items() if liste}

    @classmethod
    def from_payload(cls, roh: object) -> SlotPriorities | None:
        """Unbekannte Plätze und Werte, kaputte Ziele und Doppelte fallen
        heraus — der Rest der Liste bleibt brauchbar."""
        if not isinstance(roh, dict):
            return None
        ergebnis = cls()
        for slot, liste in roh.items():
            if slot not in SLOTS or not isinstance(liste, list):
                continue
            gesehen: dict[str, Wish] = {}
            for e in liste:
                if not isinstance(e, dict) or not isinstance(e.get("stat"), str) \
                        or stat(e["stat"]) is None:
                    continue
                wert, tier = e.get("value"), e.get("tier")
                if isinstance(wert, bool) or not isinstance(wert, (int, float)) \
                        or not 0 < wert <= _MAX_VALUE:
                    wert = None
                if isinstance(tier, bool) or not isinstance(tier, int) or not 0 < tier < 100:
                    tier = None
                gesehen.setdefault(e["stat"], Wish(e["stat"], None if tier else wert, tier))
            if gesehen:
                ergebnis.slots[slot] = list(gesehen.values())[:_MAX_PER_SLOT]
        datei = roh.get(_FILE_KEY)
        if isinstance(datei, dict) and isinstance(datei.get("name"), str) \
                and isinstance(datei.get("mark"), str):
            ergebnis.file_name, ergebnis._file_mark = datei["name"], datei["mark"]
        return ergebnis


# --- Aus einem Build-Guide ------------------------------------------------ #

# Verteidigungswerte auf Rüstungsteilen: Im Guide stehen sie als Flat- und
# Prozent-Mods, die zusammen den Wert des Teils ergeben. Als einzelne
# Einträge wären sie irreführend ("≥ 60% increased Armour"), das Ziel
# "Armour (total)" trägt man selbst ein.
_LOCAL_DEFENCE = frozenset({"armour", "evasion", "energy_shield"})


def from_guide(satz: GuideSet, knowledge) -> SlotPriorities:
    """Listen aus einem Ausrüstungs-Set des Guides: je Platz, was dort auf
    dem Rare steht, mit dem Wert des Guides als Ziel (bei beiden Ringen
    dem kleineren). Uniques sagen nichts darüber, was ein Rare-Drop haben
    soll.

    Oben steht, was der Guide auf den meisten Teilen hat — die Reihenfolge
    der Zeilen im Guide ist nur die von Präfix und Suffix."""
    je_platz: dict[str, dict[str, float]] = {}
    teile_mit: dict[str, int] = {}
    for teil in satz.items:
        slot = slot_of_item(teil.category, teil.base)
        if teil.unique or slot is None:
            continue
        auf_dem_teil: dict[str, float] = {}
        for identitaet, zahlen in teil.lines:
            wert = line_value(zahlen)
            if wert is None or wert <= 0:
                continue                      # nicht messbar oder ein Nachteil
            gruppen = groups_of(identitaet, teil.category)
            for s in stats_for(identitaet, slot, knowledge):
                if s.key in _COMBINED:
                    continue
                # Aus dem Katalog alles, sonst nur Mods einer bekannten
                # Gruppe — ein Guide-Teil hat auch Füller ("increased Stun
                # and Block Recovery").
                if s.key not in STAT_BY_KEY and (
                        not gruppen or _LOCAL_DEFENCE.intersection(gruppen)):
                    continue
                auf_dem_teil[s.key] = auf_dem_teil.get(s.key, 0.0) + wert
        ziele = je_platz.setdefault(slot, {})
        for key, wert in auf_dem_teil.items():
            teile_mit[key] = teile_mit.get(key, 0) + 1
            ziele[key] = min(wert, ziele.get(key, wert))
    return SlotPriorities({
        slot: [Wish(key, wert) for key, wert in
               sorted(ziele.items(), key=lambda z: -teile_mit[z[0]])][:_MAX_PER_SLOT]
        for slot, ziele in je_platz.items() if ziele})


# --- Speichern, Export, Import -------------------------------------------- #

FILE_VERSION = 1
EXPORT_KIND = "PoE-VIEW2 slot priorities"


def path_for(account_name: str) -> Path:
    """Eine Datei je Konto. Als Funktion, damit die Testfixture greift."""
    sicher = re.sub(r"[^A-Za-z0-9#_-]", "_", account_name or "unknown")
    return config.APP_DATA_DIR / f"slot-priorities-{sicher}.json"


def load(path: Path) -> dict[str, SlotPriorities]:
    """Alle Listen eines Kontos. Eine unlesbare Datei wird beiseitegelegt
    statt beim nächsten Speichern überschrieben: Die Listen sind von Hand
    angelegt, es gibt sie nur hier."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log.warning("Prioritaetenlisten nicht lesbar: %s", path.name, exc_info=True)
        return _set_aside(path)
    try:
        roh = json.loads(text)
    except ValueError:
        return _set_aside(path)
    if not isinstance(roh, dict) or not isinstance(roh.get("characters"), dict):
        return _set_aside(path)
    if _version(roh) > FILE_VERSION:
        return _set_aside(path)
    return {str(name): p for name, eintrag in roh["characters"].items()
            if (p := SlotPriorities.from_payload(eintrag)) is not None}


def _version(roh: dict) -> int:
    wert = roh.get("version")
    return wert if isinstance(wert, int) and not isinstance(wert, bool) else 1


def _set_aside(path: Path) -> dict[str, SlotPriorities]:
    ziel = path.with_suffix(".unreadable.json")
    try:
        path.replace(ziel)
        log.warning("Prioritaetenlisten unlesbar, beiseitegelegt als %s", ziel.name)
    except OSError:
        log.warning("Prioritaetenlisten unlesbar und nicht verschiebbar", exc_info=True)
    return {}


def save(priorities: dict[str, SlotPriorities], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json.write_json(path, {"version": FILE_VERSION, "characters": {
        name: p.to_payload() | ({_FILE_KEY: {"name": p.file_name, "mark": p._file_mark}}
                                if p.file_name else {})
        for name, p in sorted(priorities.items()) if not p.is_empty()}})


def write_export(priorities: SlotPriorities, path: Path) -> None:
    """Ohne Konto- und Charakternamen, zum Weitergeben. Danach gehören die
    Listen zu dieser Datei, wie nach "Speichern unter"."""
    atomic_json.write_json(path, {"kind": EXPORT_KIND, "version": FILE_VERSION,
                                  "slots": priorities.to_payload()})
    priorities.belongs_to_file(path.stem)


def read_export(path: Path) -> SlotPriorities:
    """Eine exportierte Datei. ``ValueError`` mit einem Satz für den Nutzer,
    wenn sie keine ist."""
    try:
        roh = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"the file could not be read ({exc.strerror or exc})") from exc
    except ValueError as exc:
        raise ValueError("the file is not valid JSON") from exc
    if not isinstance(roh, dict) or roh.get("kind") != EXPORT_KIND:
        raise ValueError("the file does not contain PoE-VIEW2 slot priorities")
    if _version(roh) > FILE_VERSION:
        raise ValueError("the file comes from a newer PoE-VIEW2 — please update")
    ergebnis = SlotPriorities.from_payload(roh.get("slots"))
    if ergebnis is None or ergebnis.is_empty():
        raise ValueError("the file contains no priorities")
    ergebnis.belongs_to_file(path.stem)
    return ergebnis
