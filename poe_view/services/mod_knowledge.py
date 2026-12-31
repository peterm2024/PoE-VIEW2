"""Echte Tier-Leitern aus RePoE — das Fundament der Mod-Datenbank (§4.53).

Anlass: Peter beim Betrachten der aus dem Item-Level GESCHÄTZTEN
Prozent-Bänder (`mod_tiers.py`): "was sehe ich hier und was bringt mir
das? [...] Ich bin mir nicht sicher, ob wir hier was Sinnvolles machen
oder einem Gespenst hinterherjagen." Eine echte Machbarkeitsmessung
(read-only gegen Peters Bestand, nichts davon gespeichert) ergab: kein
Gespenst — 63,3 % seiner 109.888 tier-fähigen Sichtungen haben bereits
eine belegte Ground-Truth-Leiter, sobald man Item-Basis-Tags statt
Slot-Namen verwendet und Jewels (`domain: "misc"`, nicht `"item"`) nicht
vergisst. Dieses Modul ist die Umsetzung dieser Messung als Dauerbetrieb.

**Quelle:** `repoe-fork/repoe` (GitHub-Org, aktiv gepflegt), Exporte unter
https://repoe-fork.github.io/ als `mods.min.json`,
`stat_translations.min.json`, `base_items.min.json`.

**Lizenz-Falle, deshalb Laufzeit-Download statt Repo-Bündelung:** RePoEs
CODE ist MIT, die generierten DATEN gehören laut dessen eigenem
`LICENSE.md` GGG. Die Dateien dürfen deshalb nicht ins öffentliche
PoE-VIEW2-Repo — genau wie beim poe.ninja-Preis-Cache (`price_cache.py`)
lädt die App sie zur Laufzeit und hält sie lokal vor, statt sie
mitzuliefern.

**Warum die exakte Umrechnung der `index_handlers` (negate,
divide_by_X, milliseconds_to_seconds, ...) hier fehlt:**
`mod_collection.mod_identity()` ersetzt JEDE Ziffernfolge durch `#` —
für die Identität reicht deshalb ein plausibel-numerischer gerenderter
Text, die tatsächliche Umrechnung würde nur die ANGEZEIGTE Größe
betreffen, nie das Identitäts-Matching. Das war Teil der Messung, nicht
nur eine Abkürzung hier.

**Warum Kategorien über Tag-Vereinigung statt über einzelne Basen:**
`mod_collection` schlüsselt das Kontenbuch nach `item_category()`
("Boots", "Ring", ...) — gröber als RePoEs Tags ("dex_boots", ...). Eine
Leiter muss in genau diesem Namensraum liegen, um mit dem Kontenbuch
vergleichbar zu sein. Die Vereinigung ALLER Tags ausgelieferter Basen
je Kategorie ist eine Annäherung (kann vereinzelt einen Mod fälschlich
als für eine ganze Kategorie eligible ansehen, der nur eine
Rüstungsvariante trifft) — dieselbe Annäherung, mit der die 63,3-%-Zahl
gemessen wurde.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from poe_view import config
from poe_view.api.models import strip_links
from poe_view.services.affixes import Affixes
from poe_view.services.mod_collection import mod_identity

log = logging.getLogger(__name__)

_BASE_URL = "https://repoe-fork.github.io"
_FILES = ("mods.min.json", "stat_translations.min.json", "base_items.min.json",
          "crafting_bench_options.min.json")

_DIR_NAME = "mod-knowledge"


def _cache_dir() -> Path:
    """Als Funktion statt Modul-Konstante — wie `cache_backup.directory()`.
    Eine bei Modul-Import eingefrorene Konstante hätte `config.APP_DATA_DIR`
    NICHT mehr gesehen, sobald Tests es umbiegen (dieselbe wiederkehrende
    Falle wie einst bei `cache_backup.BACKUP_DIR`/`config.LOG_DIR`)."""
    return config.cache_dir() / _DIR_NAME


# RePoE ändert sich mit Spiel-Patches, nicht mit Sitzungen — eine Woche
# hält den ~30-MB-Download selten, ohne nach einem Liga-Patch wochenlang
# veraltete Mod-Listen zu zeigen.
TTL_SECONDS = 7 * 24 * 3600

# Hochzählen, sobald sich das GESPEICHERTE FORMAT ändert (nicht die
# heruntergeladenen Rohdaten selbst) — wie bei price_cache.CACHE_VERSION.
CACHE_VERSION = 1

# RePoEs Bezeichnung -> unsere item_category() (nur eingetragen, wo sie
# abweichen; sonst identisch). Die Waffen heißen bei RePoE "One Hand
# Sword", bei uns "One Handed Sword". "AbyssJewel" fällt bei uns mit
# "Jewel" zusammen: `item_category()` entscheidet über die
# baseType-Endung, und ein "Searching Eye Jewel" endet auf "Jewel" wie
# jedes andere. Die Leitern beider Jewel-Arten landen dadurch in einem
# Topf — dieselbe Annäherung wie bei den Rüstungstypen, siehe §4.53.
_CLASS_RENAME = {
    "One Hand Sword": "One Handed Sword", "Two Hand Sword": "Two Handed Sword",
    "Thrusting One Hand Sword": "Thrusting One Handed Sword",
    "One Hand Axe": "One Handed Axe", "Two Hand Axe": "Two Handed Axe",
    "One Hand Mace": "One Handed Mace", "Two Hand Mace": "Two Handed Mace",
    "AbyssJewel": "Jewel",
    # ``item_category`` kennt nur "Flask" (an der Endung des Basisnamens).
    "LifeFlask": "Flask", "ManaFlask": "Flask", "HybridFlask": "Flask",
    "UtilityFlask": "Flask",
}

# Unsere Kategorien, auf denen Jewel-Mods leben. Getrennt von der
# übrigen Ausrüstung, weil RePoE sie über die DOMAIN trennt und nicht
# über Tags: Ein Jewel-Mod wie `DexterityJewel` trägt
# `[{not_dex: 300}, {default: 500}]` — auf ein Amulett (Tags
# `{amulet, default}`) passt `default`, der Mod wäre also für JEDE
# Kategorie zugelassen und schob sich vor die echten Amulett-Sprossen.
# Genau eine Sprosse zu viel gegenüber Peters CraftOfExile-Screenshot.
JEWEL_CATEGORIES = frozenset({"Jewel"})

# Domains, deren Mods ausschließlich auf Jewels erscheinen. "misc" waren
# die gewöhnlichen Jewels (nicht "item", was lange unbemerkt blieb),
# "abyss_jewel" die aus den Abyss-Fassungen. RePoE nennt die gewöhnlichen
# inzwischen "jewel" — gefunden 2026-12-21, als Peter ein Cobalt Jewel mit
# "% increased maximum Life" nicht in seine Liste bekam: Im aktuellen
# Export gibt es keinen "misc"-Mod mehr, 780 "jewel"-Mods, und die
# Datenbank kannte für Juwelen nur noch die Abyss-Mods (FALLSTRICKE #121).
# "misc" bleibt für ältere Stände. "affliction_jewel" (Cluster) bleibt
# draußen.
_JEWEL_DOMAINS = frozenset({"jewel", "misc", "abyss_jewel"})

# Flaschen-Mods stehen in einer eigenen Domain (2026-12-21: 83 Präfixe,
# 163 Suffixe), bis dahin gar nicht in der Datenbank — für die
# Prioritätenliste "Flask" (§4.69) nachgetragen.
FLASK_CATEGORIES = frozenset({"Flask"})
_FLASK_DOMAINS = frozenset({"flask"})


# --- Download/Cache (Muster: services/price_cache.py) ------------------- #

def _manifest_path() -> Path:
    return _cache_dir() / "manifest.json"


def is_fresh() -> bool:
    """Liegt ein vollständiger, nicht abgelaufener Download vor?"""
    manifest = _read_manifest()
    if manifest is None or manifest.get("version") != CACHE_VERSION:
        return False
    if not all((_cache_dir() / name).is_file() for name in _FILES):
        return False
    age = time.time() - manifest.get("fetched_at", 0)
    return age <= TTL_SECONDS


def _read_manifest() -> dict | None:
    path = _manifest_path()
    if not path.is_file():
        return None
    try:
        roh = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):   # auch: kein UTF-8
        return None
    return roh if isinstance(roh, dict) else None


def fetch(http: httpx.Client | None = None) -> bool:
    """Lädt alle RePoE-Dateien neu. Best-effort wie beim
    Preis-Cache: Ein Netzwerkfehler darf die App nicht zum Absturz
    bringen, nur den bisherigen Cache unverändert lassen. Schreibt erst
    dann, wenn alle Dateien vollständig da sind — ein Teil-Download
    (z. B. Abbruch nach `mods.min.json`) darf keinen inkonsistenten
    Stand hinterlassen, in dem eine Datei neuer ist als die anderen."""
    owns_client = http is None
    client = http or httpx.Client(
        timeout=60.0, headers={"User-Agent": config.user_agent()}, follow_redirects=True)
    try:
        payloads: dict[str, bytes] = {}
        for name in _FILES:
            resp = client.get(f"{_BASE_URL}/{name}")
            if resp.status_code != 200:
                log.warning("Mod-Wissen: Download von %s fehlgeschlagen (Status %s)",
                            name, resp.status_code)
                return False
            payloads[name] = resp.content

        cache_dir = _cache_dir()
        cache_dir.mkdir(parents=True, exist_ok=True)
        for name, data in payloads.items():
            tmp = cache_dir / f"{name}.tmp"
            tmp.write_bytes(data)
            tmp.replace(cache_dir / name)
        _manifest_path().write_text(
            json.dumps({"version": CACHE_VERSION, "fetched_at": time.time()}), encoding="utf-8")
        return True
    except (httpx.HTTPError, OSError):
        log.exception("Mod-Wissen: Download fehlgeschlagen")
        return False
    finally:
        if owns_client:
            client.close()


def ensure_fresh(http: httpx.Client | None = None) -> bool:
    """Lädt nur nach, wenn der Cache fehlt oder abgelaufen ist."""
    return True if is_fresh() else fetch(http)


def _load_raw() -> tuple[dict, list, dict] | None:
    cache_dir = _cache_dir()
    try:
        mods = json.loads((cache_dir / "mods.min.json").read_text(encoding="utf-8"))
        translations = json.loads(
            (cache_dir / "stat_translations.min.json").read_text(encoding="utf-8"))
        base_items = json.loads((cache_dir / "base_items.min.json").read_text(encoding="utf-8"))
        return mods, translations, base_items
    except (OSError, ValueError):   # auch: kein UTF-8
        return None


def _load_bench() -> list:
    """Die Werkbank-Rezepte. Fehlen sie (Cache von vor 2026-12-27, bis zum
    nächsten Abruf), kennt ``Affixes`` nur keine Werkbank-Mods."""
    try:
        roh = json.loads((_cache_dir() / _FILES[3]).read_text(encoding="utf-8"))
    except (OSError, ValueError):   # auch: kein UTF-8
        return []
    return roh if isinstance(roh, list) else []


# --- Übersetzung stat_id+Wert -> Mod-Identität --------------------------- #

# Wie das Spiel einen Rohwert für die Anzeige umrechnet (RePoE
# ``index_handlers``). Anlass (Peter, 2026-12-13, Handschuhe "Grim Grip"):
# "Regenerate 1.8 Life per second" fand keine Stufe, weil die Leiter in
# Life pro MINUTE stand (60–120 statt 1–2). Gezählt in den gecachten
# Übersetzungen: negate 3255×, divide_by_one_hundred 163×,
# per_minute_to_per_second 146×, milliseconds_to_seconds 138× — die
# Varianten mit "_0dp"/"_1dp"/"_2dp"/"_if_required" regeln nur die
# Nachkommastellen und rechnen gleich. Unbekannte Regeln lassen den Wert
# unverändert (z. B. "passive_hash", "locations_to_metres" — Letzteres
# kommt nur bei Radius-Mods ohne Tier-Belang vor).
_HANDLER_FAKTOR = {
    "per_minute_to_per_second": 1 / 60,
    "milliseconds_to_seconds": 1 / 1000,
    "deciseconds_to_seconds": 1 / 10,
    "divide_by_one_hundred": 1 / 100,
    "divide_by_one_thousand": 1 / 1000,
    "divide_by_ten": 1 / 10,
    "divide_by_two": 1 / 2,
    "divide_by_five": 1 / 5,
    "divide_by_twelve": 1 / 12,
    "negate": -1,
    "negate_and_double": -2,
    "double": 2,
    "times_twenty": 20,
    "30%_of_value": 0.3,
    "60%_of_value": 0.6,
}
_HANDLER_ZUSATZ = re.compile(r"(_\ddp)?(_if_required)?$")


def _variant(entry: dict, value: float) -> dict | None:
    """Die Übersetzungs-Variante, deren Bedingung ``value`` erfüllt
    (sonst die erste)."""
    varianten = entry.get("English") or []
    for v in varianten:
        cond = (v.get("condition") or [{}])[0] or {}
        lo, hi = cond.get("min"), cond.get("max")
        if (lo is None or value >= lo) and (hi is None or value <= hi):
            return v
    return varianten[0] if varianten else None


def display_value(by_id: dict, stat_id: str, value: float) -> float:
    """Der Rohwert so, wie das Spiel ihn auf dem Item zeigt: 108 Life pro
    Minute → 1,8 pro Sekunde, -10 bei "reduced" → 10."""
    entry = by_id.get(stat_id)
    v = _variant(entry, value) if entry else None
    if v is None:
        return value
    for handler in ((v.get("index_handlers") or [[]])[0] or []):
        faktor = _HANDLER_FAKTOR.get(_HANDLER_ZUSATZ.sub("", str(handler)))
        if faktor is not None:
            value *= faktor
    return value


def display_range(by_id: dict, stat_id: str, low: float, high: float) -> tuple[float, float]:
    """Eine Spanne in Anzeige-Einheiten, aufsteigend (``negate`` dreht sie)."""
    a, b = display_value(by_id, stat_id, low), display_value(by_id, stat_id, high)
    return (a, b) if a <= b else (b, a)


def render_identity(by_id: dict, stat_id: str, value: float) -> str | None:
    """Rendert einen stat_id+Wert wie das Spiel es als Mod-Zeile zeigen
    würde, und liefert dessen Identität (siehe Modul-Docstring, warum
    die grobe Formatierung hier reicht). ``None``, wenn die
    Übersetzungstabelle diese stat_id nicht führt oder das Format
    fehlerhaft ist."""
    entry = by_id.get(stat_id)
    if entry is None:
        return None
    v = _variant(entry, value)
    if v is None:
        return None
    fmt = (v.get("format") or ["#"])[0]
    text = f"+{value:g}" if fmt == "+#" and value >= 0 else f"{value:g}"
    try:
        rendered = v["string"].format(text)
    except (IndexError, KeyError):
        return None
    # RePoE trägt dieselben Verweise wie die API (``[Blind]``).
    return mod_identity(strip_links(rendered))


def _eligible(spawn_weights: list[dict], tags: frozenset) -> bool:
    """Kann ein Mod mit diesen `spawn_weights` auf einer Basis mit genau
    diesen Tags auftreten?

    **Die Reihenfolge der Liste entscheidet, nicht die der Tags.** Das
    Spiel geht `spawn_weights` von oben nach unten durch und nimmt den
    ERSTEN Eintrag, dessen Tag die Basis trägt; `default` steht deshalb
    immer am Ende und fängt alles Übrige. Der erste Entwurf hatte
    stattdessen über die Tags der Basis iteriert und in einer
    Gewichts-Tabelle nachgeschlagen — dieselbe Menge, andere Reihenfolge,
    und weil `tags` ein `frozenset` ist, war die Reihenfolge zwischen
    zwei Prozessen sogar verschieden (Pythons Hash-Randomisierung). Ein
    Mod wie `Dexterity1` (`[{amulet: 1000}, {default: 0}]`) fiel damit
    mal durch und mal nicht: An Peters CraftOfExile-Screenshot gemessen
    fehlten acht von neun Amulett-Sprossen (§4.53)."""
    for eintrag in spawn_weights:
        if eintrag["tag"] == "default" or eintrag["tag"] in tags:
            return eintrag["weight"] > 0
    return False


# --- Tier-Leitern --------------------------------------------------------- #

@dataclass(frozen=True)
class TierStep:
    """Eine Sprosse der echten Leiter: ab `required_level` erreichbar,
    mit Wertspanne `low`..`high`."""

    required_level: int
    low: float
    high: float


def tier_number(ladder: list, index: int) -> str:
    """PoE zählt Tiers von OBEN: die zuletzt freigeschaltete Sprosse ist
    T1. ``index`` ist die Position in der nach Freischalt-Level
    aufsteigend sortierten Leiter. Hier statt im Album, weil Album UND
    Item-Detail (``ui/mod_bar.py``) dieselbe Zählung brauchen."""
    return f"T{len(ladder) - index}"


class Knowledge:
    """Ladders je (Mod-Identität, Item-Kategorie) — schreibgeschützt
    nach dem Bau, damit sie sich wie das Kontenbuch nur lesend
    verwenden lässt."""

    def __init__(self, ladders: dict[tuple[str, str], list[TierStep]],
                 extra: dict[str, list[TierStep]] | None = None,
                 affixes: Affixes | None = None,
                 map_mods: tuple[str, ...] = ()) -> None:
        self._ladders = ladders
        # Alle Mods, die eine Karte haben kann, eine Zeile je Eintrag, mit
        # Spannen statt Werten ("(20-50)% larger"): Daran rastet die
        # Texterkennung ein (§map_mods.Pool).
        self.map_mods = map_mods
        # Alle Affixe mit ihrer Mindeststufe (§4.83), hier mitgebaut, weil
        # dieselben 23 MB sonst zweimal gelesen würden.
        self.affixes = affixes
        # Werkbank- und Veiled-Mods (§4.68): keine Tier-Leiter — die
        # Werkbank-Mods sagen in RePoE nicht, auf welchen Teilen sie gehen
        # (alle Gewichte 0, das steht erst in den Werkbank-Rezepten) —, aber
        # der Bezugswert für Mods, die es NUR so gibt: "+#% to Fire and
        # Chaos Resistances" rollt nie natürlich. Je Identität, ohne
        # Kategorie. Getrennt von den Leitern, damit Album und gute Funde
        # (Top-Roll = oberste natürliche Sprosse) unverändert bleiben.
        self._extra = extra or {}
        # Je Identität ihre Kategorien — die Grundlage der Geisterkarten
        # (§4.53.5): "Welche Mods gibt es überhaupt, die ich noch nie
        # gesehen habe?" Sortiert, damit die Anzeige deterministisch ist.
        kategorien: dict[str, list[str]] = {}
        for identity, category in ladders:
            kategorien.setdefault(identity, []).append(category)
        self._categories = {identity: sorted(kats)
                            for identity, kats in kategorien.items()}
        # Umgekehrt je Kategorie ihre Identitäten — was auf Handschuhen
        # überhaupt rollen kann (Maßstab der guten Funde, §4.67).
        je_kategorie: dict[str, set[str]] = {}
        for identity, category in ladders:
            je_kategorie.setdefault(category, set()).add(identity)
        self._identities_on = {k: frozenset(v) for k, v in je_kategorie.items()}

    def ladder(self, identity: str, category: str) -> list[TierStep]:
        return self._ladders.get((identity, category), [])

    def identities(self) -> frozenset[str]:
        """Alle Mod-Identitäten, für die irgendeine Leiter bekannt ist."""
        return frozenset(self._categories)

    def categories(self, identity: str) -> list[str]:
        """Die Kategorien, auf denen dieser Mod rollen kann — leer für
        eine unbekannte Identität."""
        return list(self._categories.get(identity, ()))

    def identities_on(self, category: str) -> frozenset[str]:
        """Alle Mod-Identitäten, die auf dieser Kategorie rollen können."""
        return self._identities_on.get(category, frozenset())

    def has(self, identity: str, category: str) -> bool:
        return (identity, category) in self._ladders

    def best_value(self, identity: str, category: str, level: int) -> float | None:
        """Der höchste Wert, den dieser Mod bei diesem Level erreichen
        kann — der Bezug, an dem der Vergleich mit dem angelegten Teil
        einen Roll misst (§4.68: 52 Life von 79 möglichen sind 66 %).

        Zuerst die natürliche Leiter dieser Kategorie, dann die beste
        Leiter einer anderen Kategorie (implizite Mods: das Amethyst Ring-
        Chaos-Resistenz-Implicit misst sich an der Ring-Leiter, ein
        Implicit ohne eigene an der nächstbesten), zuletzt Werkbank und
        Veiled-Mods. Ist bei diesem Level noch keine Sprosse erreichbar,
        zählt die unterste — sonst stünde ein früher Fund ohne Bezug da.
        ``None``, wenn der Mod nirgends bekannt ist."""
        leiter = self._ladders.get((identity, category))
        if leiter:
            return _best_reachable(leiter, level)
        andere = [_best_reachable(self._ladders[(identity, k)], level)
                  for k in self._categories.get(identity, ())]
        if andere:
            return max(andere)
        extra = self._extra.get(identity)
        return _best_reachable(extra, level) if extra else None

    def __len__(self) -> int:
        return len(self._ladders)


def _best_reachable(steps: list[TierStep], level: int) -> float:
    """Die höchste Obergrenze unter den bei ``level`` erreichbaren
    Sprossen — ohne erreichbare die der untersten."""
    erreichbar = [s.high for s in steps if s.required_level <= level]
    return max(erreichbar) if erreichbar else min(steps, key=lambda s: s.required_level).high


def base_categories() -> dict[str, str]:
    """Basisname → Kategorie ("Void Sceptre" → "Sceptre"), aus dem
    gecachten RePoE-Stand. Für Builds aus Path of Building (§4.67): Deren
    Items nennen nur die Basis, die Kategorie kennt erst RePoE. Leer, wenn
    nichts gecacht ist. Liest nur ``base_items``, nicht die großen
    Mod-Tabellen."""
    try:
        base_items = json.loads((_cache_dir() / "base_items.min.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):   # auch: kein UTF-8
        return {}
    ergebnis: dict[str, str] = {}
    for base in base_items.values() if isinstance(base_items, dict) else ():
        cls, name = base.get("item_class"), base.get("name")
        if base.get("release_state") == "released" and cls and name:
            ergebnis.setdefault(name, _CLASS_RENAME.get(cls, cls))
    return ergebnis


def _bases_by_category(base_items: dict) -> dict[str, set[frozenset[str]]]:
    """Je Kategorie die Tag-Mengen ihrer ausgelieferten Basen — EINE
    Menge je Basis, nicht eine Vereinigung über alle.

    Die Vereinigung wäre falsch, obwohl sie naheliegt: Sie mischt die
    Tags verschiedener Basen zu einer Basis, die es nicht gibt, und die
    Reihenfolge-Regel in `_eligible` liefert für dieses Phantom eine
    andere Antwort als für jede echte Basis. Ein Mod gilt für die
    Kategorie, wenn er auf IRGENDEINER ihrer Basen erscheinen kann —
    das ist die Frage, die zum gröberen Kategorie-Begriff von
    `item_category()` passt.

    Dedupliziert, weil viele Basen dieselben Tags tragen (866 Mengen
    statt gut 2000 Basen)."""
    basen: dict[str, set[frozenset[str]]] = {}
    for base in base_items.values():
        cls = base.get("item_class")
        if base.get("release_state") != "released" or not cls:
            continue
        category = _CLASS_RENAME.get(cls, cls)
        basen.setdefault(category, set()).add(frozenset(base.get("tags") or []))
    return basen


def build() -> Knowledge | None:
    """Baut die Leitern aus dem gecachten RePoE-Stand. ``None``, wenn
    (noch) nichts gecacht ist — der Aufrufer entscheidet dann, ob er
    zuerst ``fetch()`` versucht."""
    raw = _load_raw()
    if raw is None:
        return None
    mods, translations, base_items = raw
    by_id = {t["ids"][0]: t for t in translations if len(t.get("ids") or []) == 1}
    bases_by_category = _bases_by_category(base_items)
    equipment = set(bases_by_category) - JEWEL_CATEGORIES - FLASK_CATEGORIES

    ladders: dict[tuple[str, str], list[TierStep]] = {}
    extra: dict[str, list[TierStep]] = {}
    for mod in mods.values():
        domain, art = mod.get("domain"), mod.get("generation_type")
        if domain in _EXTRA_DOMAINS or (domain == "item" and (
                art in _EXTRA_GENERATIONS
                or (art in ("prefix", "suffix") and mod.get("is_essence_only")))):
            _collect_extra(mod, by_id, extra)
            continue
        categories = (JEWEL_CATEGORIES if domain in _JEWEL_DOMAINS
                      else FLASK_CATEGORIES if domain in _FLASK_DOMAINS
                      else equipment if domain == "item" else None)
        if not categories:
            continue
        if art not in ("prefix", "suffix"):
            continue
        if mod.get("is_essence_only"):
            continue
        stats = mod.get("stats") or []
        if len(stats) != 1:
            if domain == "item":
                _collect_extra(mod, by_id, extra)
            continue
        stat = stats[0]
        spawn_weights = mod.get("spawn_weights") or []
        required_level = mod.get("required_level", 0)

        identity: str | None = None
        spanne: tuple[float, float] | None = None
        passt = False
        for category in categories:
            if not any(_eligible(spawn_weights, tags)
                      for tags in bases_by_category[category]):
                continue
            passt = True
            if identity is None:
                identity = render_identity(by_id, stat["id"], stat["min"])
                if identity is None:
                    break
                spanne = display_range(by_id, stat["id"], stat["min"], stat["max"])
            ladders.setdefault((identity, category), []).append(
                TierStep(required_level, *spanne))
        if not passt and domain == "item":
            # Auf keiner unbeeinflussten Basis möglich: Einfluss-Mods
            # (Shaper, Elder, …) — als Bezugswert behalten.
            _collect_extra(mod, by_id, extra)

    return Knowledge({schluessel: _tidy(steps) for schluessel, steps in ladders.items()},
                     {identitaet: _tidy(steps) for identitaet, steps in extra.items()},
                     Affixes(mods, base_items, _load_bench()),
                     tuple(sorted({zeile.strip() for mod in mods.values()
                                   if mod.get("domain") == "area"
                                   for zeile in strip_links(mod.get("text") or "").splitlines()
                                   if zeile.strip()})))


# Nur als Bezugswert (``Knowledge.best_value``), nie als Tier-Leiter:
# Werkbank ("crafted"), enthüllte Veiled-Mods ("unveiled"), dazu aus der
# Domain "item" die Eldritch- und Corrupted-Implicits, Essenzen und
# Einfluss-Mods. Gefunden an Peters Helm: "+2 to Level of Socketed AoE
# Gems" und "9% increased Area of Effect" sind EIN enthüllter Veiled-Mod
# mit zwei Werten — ohne Bezug zählten beide nichts.
_EXTRA_DOMAINS = frozenset({"crafted", "unveiled"})
_EXTRA_GENERATIONS = frozenset({"searing_exarch_implicit", "eater_of_worlds_implicit",
                                "corrupted"})


def _collect_extra(mod: dict, by_id: dict, extra: dict[str, list[TierStep]]) -> None:
    """Jeden Wert eines Mods als eigene Zeile aufnehmen — das Spiel zeigt
    einen Mod mit zwei Werten (Life + Armour) als zwei Zeilen. Werte ohne
    eigene Übersetzung (Bedingungen wie "requires unique monster
    presence") fallen dabei heraus."""
    if mod.get("generation_type") not in ("prefix", "suffix", *_EXTRA_GENERATIONS):
        return
    for stat in mod.get("stats") or []:
        identity = render_identity(by_id, stat["id"], stat["min"])
        if identity is None:
            continue
        spanne = display_range(by_id, stat["id"], stat["min"], stat["max"])
        extra.setdefault(identity, []).append(
            TierStep(mod.get("required_level", 0), *spanne))


def _tidy(steps: list[TierStep]) -> list[TierStep]:
    """Sprossen nach Freischalt-Level ordnen und wertgleiche
    zusammenfassen.

    Zwei Sprossen mit derselben Spanne sind für den Betrachter dieselbe
    Stufe, auch wenn RePoE sie getrennt führt: Bei Jewels stehen der
    gewöhnliche und der Abyss-Mod nebeneinander (beide `12–16`), und die
    Leiter zeigte sonst zwei Stufen, die sich um nichts unterscheiden.
    Behalten wird die früheste — das Freischalt-Level ist eine Aussage
    darüber, ab wann die Spanne erreichbar ist."""
    beste: dict[tuple[float, float], TierStep] = {}
    for step in sorted(steps, key=lambda s: s.required_level):
        beste.setdefault((step.low, step.high), step)
    return sorted(beste.values(), key=lambda s: s.required_level)


_cached: Knowledge | None = None


def get(rebuild: bool = False) -> Knowledge | None:
    """Im-Speicher-Singleton — das Bauen liest und verarbeitet ~30 MB
    JSON, das lohnt sich nicht bei jeder Abfrage neu."""
    global _cached
    if rebuild or _cached is None:
        _cached = build()
    return _cached
