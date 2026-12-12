"""Was die nächste Stufe eines Gems bringt — aus RePoEs Gem-Daten.

Peter, 2026-12-12: "Hast du eine Idee, ob und wie wir Infos zu den
einzelnen Gems unterbringen können ohne dass wir unsere Oberfläche
überladen? z.B. was ein Level-Up des Gems bringt (mehr Schaden,
Cooldown-Reduction, mehr Manakosten,...)". Gezeigt wird es in der
Gem-Tabelle unter dem Streifen, nur für das Gem unter der Maus
(``ui/gem_progress.py``, ARCHITEKTUR §4.63).

**Quelle:** ``gems.min.json`` von https://repoe-fork.github.io/ — dieselbe
Quelle wie das Mod-Wissen (§4.53). GGGs API kennt nur die aktuelle Stufe
eines Gems, nicht die nächste. RePoE führt je Gem und Stufe Kosten,
Cooldown, Effektivität, Anforderungen und die Werte als fertigen
Spieltext (``stat_text``) — übersetzt muss nichts werden.

**Abgespeckt gespeichert:** Der Download ist rund 14 MB; behalten werden
nur die gebrauchten Felder der Stufen 1–21 (darüber kommt ein Gem-Item
nicht), ``gems.json`` im eigenen Ordner. Das Parsen beim Start bleibt
dadurch klein. Eine Woche frisch, wie das Mod-Wissen.

**Zuordnung über den Namen** (``typeLine`` des Gems = RePoEs
``display_name``, auch für Vaal- und transfigurierte Gems). Weggelassen:
Einträge ohne Gem-Item (nur gewährte Fertigkeiten), unveröffentlichte und
die "Royale"-Fassungen, die denselben Namen tragen.

Ruthless hat eigene Gem-Werte, die RePoE nicht führt — dort sind die
Angaben die der normalen Ligen.
"""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

import httpx

from poe_view import config

log = logging.getLogger(__name__)

_URL = "https://repoe-fork.github.io/gems.min.json"
_DIR_NAME = "gem-knowledge"
_FILE = "gems.json"
TTL_SECONDS = 7 * 24 * 3600
# Hochzählen, sobald sich das gespeicherte (abgespeckte) Format ändert.
CACHE_VERSION = 1
# Höher kommt ein Gem-Item nicht (20, mit Corruption 21).
MAX_LEVEL = 21
_KEEP = ("cooldown", "costs", "cost_multiplier", "damage_effectiveness",
         "damage_multiplier", "required_level", "reservations", "stat_requirements",
         "stat_text", "stored_uses")


def _cache_dir() -> Path:
    """Als Funktion, nicht als Modul-Konstante — sonst sähe die Testsuite
    ihr umgebogenes ``config.APP_DATA_DIR`` nicht (CLAUDE.md, Tests)."""
    return config.APP_DATA_DIR / _DIR_NAME


def _manifest_path() -> Path:
    return _cache_dir() / "manifest.json"


def _read_manifest() -> dict | None:
    try:
        return json.loads(_manifest_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def is_fresh() -> bool:
    manifest = _read_manifest()
    if not manifest or manifest.get("version") != CACHE_VERSION:
        return False
    if not (_cache_dir() / _FILE).is_file():
        return False
    return time.time() - manifest.get("fetched_at", 0) <= TTL_SECONDS


def slim(raw: dict) -> dict[str, dict[str, dict]]:
    """RePoEs Gem-Datei → {Name: {Stufe: {Feld: Wert}}}."""
    gems: dict[str, dict[str, dict]] = {}
    for eintrag in raw.values():
        item = eintrag.get("base_item")
        name = eintrag.get("display_name")
        if (not item or not name or item.get("release_state") == "unreleased"
                or str(item.get("id") or "").endswith("Royale")):
            continue
        stufen = {stufe: {feld: werte[feld] for feld in _KEEP if feld in werte}
                  for stufe, werte in (eintrag.get("per_level") or {}).items()
                  if str(stufe).isdigit() and int(stufe) <= MAX_LEVEL}
        # Bei doppeltem Namen gewinnt der Eintrag mit mehr Stufen — die
        # echte Fassung, nicht ein Rest mit wenigen.
        if len(stufen) > len(gems.get(name, {})):
            gems[name] = stufen
    return gems


def fetch(http: httpx.Client | None = None) -> bool:
    """Neu laden und abgespeckt speichern. Best-effort: Ein Fehler lässt
    den bisherigen Stand stehen."""
    eigener = http is None
    client = http or httpx.Client(timeout=60.0, follow_redirects=True,
                                  headers={"User-Agent": config.user_agent()})
    try:
        resp = client.get(_URL)
        if resp.status_code != 200:
            log.warning("Gem-Wissen: Download fehlgeschlagen (Status %s)", resp.status_code)
            return False
        daten = slim(resp.json())
        if not daten:
            log.warning("Gem-Wissen: Download enthielt keine Gems")
            return False
        ordner = _cache_dir()
        ordner.mkdir(parents=True, exist_ok=True)
        tmp = ordner / f"{_FILE}.tmp"
        tmp.write_text(json.dumps(daten, separators=(",", ":")), encoding="utf-8")
        tmp.replace(ordner / _FILE)
        _manifest_path().write_text(
            json.dumps({"version": CACHE_VERSION, "fetched_at": time.time()}), encoding="utf-8")
        log.info("Gem-Wissen: %d Gems gespeichert", len(daten))
        return True
    except (httpx.HTTPError, OSError, ValueError):
        log.exception("Gem-Wissen: Download fehlgeschlagen")
        return False
    finally:
        if eigener:
            client.close()


def ensure_fresh(http: httpx.Client | None = None) -> bool:
    return True if is_fresh() else fetch(http)


def load() -> GemKnowledge | None:
    """Der gespeicherte Stand — ``None`` ohne Datei (erster Start ohne Netz)."""
    try:
        daten = json.loads((_cache_dir() / _FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return GemKnowledge(daten) if isinstance(daten, dict) and daten else None


class GemKnowledge:
    def __init__(self, gems: dict[str, dict[str, dict]]) -> None:
        self._gems = gems

    def __len__(self) -> int:
        return len(self._gems)

    def level(self, name: str, level: int) -> dict | None:
        return (self._gems.get(name) or {}).get(str(level))

    def next_step(self, name: str, level: int) -> list[str] | None:
        """Was Stufe ``level + 1`` gegenüber ``level`` ändert, als Zeilen —
        ``None`` ohne Daten für eine der beiden Stufen."""
        jetzt, danach = self.level(name, level), self.level(name, level + 1)
        if jetzt is None or danach is None:
            return None
        return step_lines(jetzt, danach)

    def required_level(self, name: str, level: int) -> int | None:
        werte = self.level(name, level)
        return int(werte["required_level"]) if werte and "required_level" in werte else None


# --- Unterschied zweier Stufen als Text ---------------------------------- #

# Die Änderung steht in Klammern hinter dem neuen Wert — "Mana cost 13
# (+1)" — und ist zwischen diese beiden Zeichen gefasst, damit die
# Anzeige sie dezent einfärben kann (Peter, 2026-12-12: "die
# Wertänderung in Klammern dahinter setzen und dezent farblich
# hervorheben gegenüber dem Namen"). Zeichen aus dem privaten Bereich von
# Unicode: kommen in keinem Spieltext vor und übersteht ``html.escape``.
DELTA_START, DELTA_END = "\ue000", "\ue001"


def plain(text: str) -> str:
    """Die Zeile ohne die Markierung der Änderung."""
    return text.replace(DELTA_START, "").replace(DELTA_END, "")


_ZAHL = r"\d+(?:\.\d+)?"
# "12 to 17" als ein Wert — sonst würde aus zwei Spannen zwei Änderungen
# statt "16–24 (+4–7)".
_SPANNE = re.compile(rf"({_ZAHL}) to ({_ZAHL})")
# Vorzeichen und Prozent gehören zum Wert: "82% (+1%)", "+0.2 (+0.1)".
_ZAHLEN = re.compile(rf"[+-]?{_ZAHL}(?:–{_ZAHL})?%?")
# Endet eine Zeile auf eines dieser Wörter, setzt die nächste denselben
# Satz fort: RePoE bricht manche Werte so um, wie das Spiel sie zeigt
# ("…deal 71% more Damage with" / "Ailments caused by Melee Hits").
# Getrennt verglichen, fiel die unveränderte zweite Hälfte weg.
_BINDEWOERTER = frozenset({"with", "of", "to", "and", "or", "for", "by", "from",
                           "the", "a", "an", "in", "on", "while", "when", "if"})
_KOSTEN = {"Mana": "Mana cost", "Life": "Life cost", "ES": "Energy Shield cost",
           "ManaPerMinute": "Mana per minute"}
_ATTRIBUTE = (("str", "Str"), ("dex", "Dex"), ("int", "Int"))


def _stellen(zahl: str) -> int:
    return len(zahl.split(".")[1]) if "." in zahl else 0


def delta(alt: str, neu: str, einheit: str = "") -> str:
    """" (+1)" bzw. " (+4–7)" für zwei Werte gleicher Form, markiert
    (§DELTA_START) — leer, wenn sich nichts geändert hat oder die Form
    nicht passt. Nachkommastellen wie beim genaueren der beiden Werte."""
    prozent = neu.endswith("%")
    a_teile = alt.rstrip("%").split("–")
    b_teile = neu.rstrip("%").split("–")
    if len(a_teile) != len(b_teile):
        return ""
    stellen = max(_stellen(z.lstrip("+-")) for z in a_teile + b_teile)
    try:
        diffs = [float(b) - float(a) for a, b in zip(a_teile, b_teile)]
    except ValueError:
        return ""
    if not any(round(d, stellen) for d in diffs):
        return ""
    texte = [f"{d:+.{stellen}f}" for d in diffs]
    if len(texte) == 2:
        # "+4–7" statt "+4–+7", wenn beide Enden steigen. Sonst je Ende
        # eigens: "+1 / +0" — "+1–0" las sich wie eine Spanne von eins bis
        # null, "-1–1" wie eine von minus eins bis eins.
        gleich = all(round(d, stellen) > 0 for d in diffs)
        text = f"{texte[0]}–{texte[1][1:]}" if gleich else " / ".join(texte)
    else:
        text = texte[0]
    text += ("%" if prozent else "") + einheit
    return f" {DELTA_START}({text}){DELTA_END}"


def _wert(alt, neu, einheit: str = "") -> str:
    """Neuer Wert, dahinter die Änderung: "13 (+1)", "90% (+10%)"."""
    return f"{neu}{einheit}{delta(f'{alt}{einheit}', f'{neu}{einheit}')}"


def merge_line(alt: str, neu: str) -> str:
    """Zwei Fassungen derselben Zeile: Unterscheiden sie sich nur in
    Zahlen, die neue Zeile mit der Änderung hinter jeder geänderten Zahl
    ("Deals 16–24 (+4–7) Cold Damage"); sonst die neue Zeile."""
    a, b = _SPANNE.sub(r"\1–\2", alt), _SPANNE.sub(r"\1–\2", neu)
    if _ZAHLEN.split(a) != _ZAHLEN.split(b):
        return neu
    teile = _ZAHLEN.split(b)
    zahlen = zip(_ZAHLEN.findall(a), _ZAHLEN.findall(b))
    ergebnis = teile[0]
    for (za, zb), rest in zip(zahlen, teile[1:]):
        ergebnis += zb + ("" if za == zb else delta(za, zb)) + rest
    return ergebnis


def _saetze(text: str) -> list[str]:
    """Die Zeilen eines Werts, umgebrochene Sätze wieder zusammengesetzt."""
    saetze: list[str] = []
    for zeile in text.split("\n"):
        if saetze and saetze[-1].split()[-1:] and saetze[-1].split()[-1] in _BINDEWOERTER:
            saetze[-1] += " " + zeile
        else:
            saetze.append(zeile)
    return saetze


def _text_lines(jetzt: dict, danach: dict) -> list[str]:
    zeilen: list[str] = []
    alt_texte = jetzt.get("stat_text") or {}
    for schluessel, neu in (danach.get("stat_text") or {}).items():
        alt = alt_texte.get(schluessel)
        if alt == neu:
            continue
        if alt is None:
            zeilen += [f"New: {z}" for z in _saetze(neu)]
            continue
        a, b = _saetze(alt), _saetze(neu)
        if len(a) != len(b):
            zeilen += b
            continue
        zeilen += [merge_line(x, y) for x, y in zip(a, b) if x != y]
    return zeilen


def step_lines(jetzt: dict, danach: dict) -> list[str]:
    """Die geänderten Angaben in der Reihenfolge des Spiel-Tooltips:
    Kosten und Zeiten zuerst, dann die Werte, zuletzt die Anforderung."""
    zeilen: list[str] = []
    alt_kosten, neu_kosten = jetzt.get("costs") or {}, danach.get("costs") or {}
    for art in sorted(set(alt_kosten) | set(neu_kosten)):
        a, b = alt_kosten.get(art), neu_kosten.get(art)
        if a != b and a is not None and b is not None:
            zeilen.append(f"{_KOSTEN.get(art, art)} {_wert(a, b)}")
    alt_res, neu_res = jetzt.get("reservations") or {}, danach.get("reservations") or {}
    for art, einheit in (("mana_flat", ""), ("mana_percent", "%")):
        a, b = alt_res.get(art), neu_res.get(art)
        if a != b and a is not None and b is not None:
            zeilen.append(f"Reserves {_wert(a, b, einheit)} Mana")
    a, b = jetzt.get("cost_multiplier"), danach.get("cost_multiplier")
    if a != b and a is not None and b is not None:
        zeilen.append(f"Cost & Reservation Multiplier {_wert(a, b, '%')}")
    a, b = jetzt.get("cooldown"), danach.get("cooldown")
    if a != b and a is not None and b is not None:
        zeilen.append(f"Cooldown {b / 1000:.2f} s{delta(f'{a / 1000:.2f}', f'{b / 1000:.2f}', ' s')}")
    a, b = jetzt.get("stored_uses"), danach.get("stored_uses")
    if a != b and a is not None and b is not None:
        zeilen.append(f"Uses {_wert(a, b)}")
    a, b = jetzt.get("damage_effectiveness"), danach.get("damage_effectiveness")
    if a != b and a is not None and b is not None:
        zeilen.append(f"Effectiveness of Added Damage {_wert(a, b, '%')}")
    a, b = jetzt.get("damage_multiplier"), danach.get("damage_multiplier")
    if a != b and a is not None and b is not None:
        zeilen.append(f"Attack Damage {_wert(f'{a / 100:.1f}', f'{b / 100:.1f}', '%')} of base")
    zeilen += _text_lines(jetzt, danach)
    anforderung = []
    if danach.get("required_level"):
        anforderung.append(f"level {danach['required_level']}")
    werte = danach.get("stat_requirements") or {}
    anforderung += [f"{name} {werte[k]}" for k, name in _ATTRIBUTE if werte.get(k)]
    if anforderung:
        zeilen.append("Requires " + ", ".join(anforderung))
    return zeilen
