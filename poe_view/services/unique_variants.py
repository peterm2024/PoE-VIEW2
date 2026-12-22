"""Legacy-Uniques erkennen: alte Fassungen aus den Daten von Path of Building.

Peter, 2026-12-22: "Mir geht es in erster Linie darum, zu erkennen, ob ich
irgendwo Legacy-Items habe, die ich aufheben sollte."

**Warum Path of Building:** GGGs API kennt kein Legacy-Merkmal (geprüft an
allen 71 Feldern von 62.445 Items in Peters Cache, nur ``isRelic`` für die
Relikte von 2017). RePoE führt zwar alle Unique-Mods mit Spannen, aber
nicht, welches Unique welche trägt. Path of Building pflegt genau das: je
Unique alle Fassungen ("Variant: Pre 3.19.0", "Variant: Current") und je
Mod-Zeile, zu welchen sie gehört (``{variant:1,3}``). Außerhalb der Wikis
gibt es keine andere Liste (Suche 2026-12-22: poedb nur Kosmetik, poe.ninja
unterscheidet keine Fassungen).

**Laufzeit-Download wie RePoE, nicht im Repo:** Die Dateien tragen den
Vermerk "Item data (c) Grinding Gear Games" — dieselbe Lage wie bei
RePoE (§mod_knowledge). Geladen von GitHub (raw.githubusercontent.com),
abgespeckt lokal gespeichert, eine Woche gültig.

**Wann ein Item Legacy ist:** wenn eine seiner expliziten Zeilen nur in
einer alten Fassung vorkommt, oder ihr Wert nur in eine alte Spanne passt.
Geprüft an Peters Bestand (2026-12-22): Von 105 Uniques aus der laufenden
Liga Covens meldete die Probe keines, von gut 9.000 aus Standard und
SSF-Standard rund 2.600 aus 302 verschiedenen Uniques.

Reine Funktionen ohne Qt.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from poe_view import config
from poe_view.api.models import Item
from poe_view.services.mod_collection import mod_identity, mod_values

log = logging.getLogger(__name__)

_RAW = ("https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding/"
        "master/src/Data/Uniques/")
_FILES = ("amulet", "axe", "belt", "body", "boots", "bow", "claw", "dagger", "fishing",
          "flask", "gloves", "helmet", "jewel", "mace", "quiver", "ring", "shield", "staff",
          "sword", "tincture", "wand", "Special/New")
_DIR_NAME = "unique-variants"
_FILE = "uniques.json"
TTL_SECONDS = 7 * 24 * 3600
CACHE_VERSION = 1

# Kopfzeilen eines Eintrags, die keine Mods sind.
_KOPF = re.compile(r"^(Variant|Selected Variant|League|Source|Requires|LevelReq|Implicits|"
                   r"Sockets|Has Alt Variant|Radius|Limited to|Upgrade|Item Level|Quality|"
                   r"Corrupted|Unreleased|Shaper Item|Elder Item|Crafted|Prefix|Suffix)\b")
_EINTRAG = re.compile(r"\[\[(.*?)\]\]", re.DOTALL)
_TAG = re.compile(r"\{([^}]*)\}")
_SPANNE = re.compile(r"\((-?[\d.]+)-(-?[\d.]+)\)")


def _cache_dir() -> Path:
    """Als Funktion (CLAUDE.md, Tests)."""
    return config.APP_DATA_DIR / _DIR_NAME


def _manifest_path() -> Path:
    return _cache_dir() / "manifest.json"


def _is_old(variante: str) -> bool:
    return variante.lower().startswith("pre ")


# --- Einlesen ------------------------------------------------------------------

def _line(roh: str) -> tuple[list[int] | None, str, str, list[list[float]]]:
    """(Fassungen oder None = alle, Identität, Anzeigetext, Spannen je Zahl)."""
    varianten = None
    for tag in _TAG.findall(roh):
        if tag.startswith("variant:"):
            varianten = sorted(int(x) for x in tag[8:].split(",") if x.strip().isdigit())
    text = _TAG.sub("", roh).strip()
    spannen = [[float(a), float(b)] for a, b in _SPANNE.findall(text)]
    ohne = _SPANNE.sub("1", text)
    if not spannen:
        spannen = [[v, v] for v in mod_values(ohne)]
    return varianten, mod_identity(ohne), text, spannen


def parse(lua: str) -> dict[str, dict]:
    """Eine Unique-Datei von Path of Building → {Name: {"variants": [...],
    "lines": [[Fassungen, Identität, Text, Spannen], ...]}}. Nur Uniques
    mit mindestens einer alten Fassung — die anderen können nicht Legacy
    sein."""
    uniques: dict[str, dict] = {}
    for block in _EINTRAG.findall(lua):
        zeilen = [z.strip() for z in block.splitlines() if z.strip()]
        if len(zeilen) < 2:
            continue
        name, varianten, mods, i = zeilen[0], [], [], 1
        while i < len(zeilen):
            zeile = _TAG.sub("", zeilen[i]).strip()
            if zeile.startswith("Variant:"):
                varianten.append(zeile[8:].strip())
            elif zeile.startswith("Implicits:"):
                anzahl = int(zeile.split(":", 1)[1].strip() or 0)
                i += 1 + anzahl
                continue
            elif i > 1 and not _KOPF.match(zeile):
                mods.append(list(_line(zeilen[i])))
            i += 1
        if mods and any(_is_old(v) for v in varianten):
            uniques[name] = {"variants": varianten, "lines": mods}
    return uniques


# --- Download/Cache -----------------------------------------------------------

def is_fresh() -> bool:
    try:
        manifest = json.loads(_manifest_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if manifest.get("version") != CACHE_VERSION or not (_cache_dir() / _FILE).is_file():
        return False
    return time.time() - manifest.get("fetched_at", 0) <= TTL_SECONDS


def fetch(http: httpx.Client | None = None) -> bool:
    """Alle Dateien neu laden. Best-effort: Fehlt eine, bleibt der alte
    Stand stehen — ein halber wäre schlimmer als ein alter."""
    eigener = http is None
    client = http or httpx.Client(timeout=60.0, follow_redirects=True,
                                  headers={"User-Agent": config.user_agent()})
    try:
        alle: dict[str, dict] = {}
        for datei in _FILES:
            resp = client.get(f"{_RAW}{datei}.lua")
            if resp.status_code != 200:
                log.warning("Unique-Fassungen: %s nicht geladen (Status %s)",
                            datei, resp.status_code)
                return False
            alle.update(parse(resp.text))
        if not alle:
            log.warning("Unique-Fassungen: Download enthielt keine Uniques")
            return False
        ordner = _cache_dir()
        ordner.mkdir(parents=True, exist_ok=True)
        tmp = ordner / f"{_FILE}.tmp"
        tmp.write_text(json.dumps(alle, separators=(",", ":")), encoding="utf-8")
        tmp.replace(ordner / _FILE)
        _manifest_path().write_text(
            json.dumps({"version": CACHE_VERSION, "fetched_at": time.time()}), encoding="utf-8")
        log.info("Unique-Fassungen: %d Uniques mit alten Fassungen gespeichert", len(alle))
        return True
    except (httpx.HTTPError, OSError, ValueError):
        log.exception("Unique-Fassungen: Download fehlgeschlagen")
        return False
    finally:
        if eigener:
            client.close()


def ensure_fresh(http: httpx.Client | None = None) -> bool:
    return True if is_fresh() else fetch(http)


# --- Urteil ---------------------------------------------------------------------

@dataclass(frozen=True)
class LegacyLine:
    line: str               # die Zeile auf dem Item
    now: str | None         # was heute an ihrer Stelle steht, None = gibt es nicht mehr


@dataclass(frozen=True)
class Legacy:
    before: str             # "3.19.0": aus einer Fassung vor dieser Version
    lines: tuple[LegacyLine, ...] = field(default_factory=tuple)


def _passt(werte: list[float], spannen: list[list[float]]) -> bool:
    if len(werte) != len(spannen):
        return False
    return all(lo - 1e-9 <= w <= hi + 1e-9 or lo - 1e-9 <= -w <= hi + 1e-9
               for w, (lo, hi) in zip(werte, spannen))


def _version(variante: str) -> tuple[int, ...]:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", variante)
    return tuple(int(x or 0) for x in m.groups()) if m else (0,)


class UniqueVariants:
    def __init__(self, uniques: dict[str, dict]) -> None:
        self._uniques = uniques

    def __len__(self) -> int:
        return len(self._uniques)

    def judge(self, item: Item) -> Legacy | None:
        """Legacy-Urteil für ein Unique — ``None``, wenn es der heutigen
        Fassung entspricht oder nicht bekannt ist. Foulborn-Uniques
        (mutiert) bleiben außen vor: ihre geänderten Zeilen sind Absicht."""
        if item.frameType != 3 or getattr(item, "mutated", None) is True:
            return None
        eintrag = self._uniques.get(item.name or "")
        if eintrag is None:
            return None
        varianten: list[str] = eintrag["variants"]
        heute = {i + 1 for i, v in enumerate(varianten) if not _is_old(v)}
        alt = {i + 1 for i, v in enumerate(varianten) if _is_old(v)}
        zeilen = []
        moeglich = set(alt)
        for text in item.explicit_mods:
            ident, werte = mod_identity(text), mod_values(text)
            gleiche = [z for z in eintrag["lines"] if z[1] == ident]
            if not gleiche:
                continue
            aktuell = [z for z in gleiche if z[0] is None or set(z[0]) & heute]
            if any(_passt(werte, z[3]) for z in aktuell):
                continue
            veraltet = [z for z in gleiche if z[0] is not None and set(z[0]) & alt
                        and _passt(werte, z[3])]
            if not veraltet:
                continue                      # passt nirgends: kein Urteil daraus
            treffer = set().union(*(set(z[0]) & alt for z in veraltet))
            moeglich = (moeglich & treffer) or moeglich
            zeilen.append(LegacyLine(text, aktuell[0][2] if aktuell else None))
        if not zeilen:
            return None
        juengste = max((varianten[i - 1] for i in moeglich), key=_version)
        m = re.search(r"\d+\.\d+(?:\.\d+)?", juengste)
        return Legacy(m.group(0) if m else juengste, tuple(zeilen))


def now_short(now: str | None) -> str:
    """Kurz, was heute an der Stelle steht: nur die Zahlen der heutigen
    Zeile ("now (60-80)"), "removed since", wenn es sie nicht mehr gibt.
    Kurz, weil es hinter der Zeile im Detailbereich steht, dessen Höhe
    Zeilen zählt (§item_detail._blocks_to_html)."""
    if now is None:
        return "removed since"
    zahlen = re.findall(r"\(-?[\d.]+-[\d.]+\)|-?\d+(?:\.\d+)?", now)
    return f"now {' / '.join(zahlen)}" if zahlen else "changed since"


def load() -> UniqueVariants | None:
    try:
        daten = json.loads((_cache_dir() / _FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return UniqueVariants(daten) if isinstance(daten, dict) and daten else None
