"""Die Dust-Werte der Uniques aus der Kingsmarch-Seite von poedb.tw und die
gewöhnlichen Implicits je Basis aus den RePoE-Daten (ARCHITEKTUR §4.82).

Aufruf, je Season einmal:

    curl -A "<Browser-Kennung>" -o kingsmarch.html https://poedb.tw/us/Kingsmarch
    python tools/make_dust_table.py kingsmarch.html <Spielstand>
    # z. B.: python tools/make_dust_table.py kingsmarch.html 3.30

Die RePoE-Dateien nimmt es aus dem Cache des Programms (``mod_knowledge``),
nur lesend.
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from poe_view.api.models import strip_links  # noqa: E402
from poe_view.services.affixes import read_line  # noqa: E402

ZIEL = ROOT / "poe_view" / "services" / "dust_table.py"
# Ab hier ist die Seite umgebaut worden und die Tabelle unvollständig.
MINDESTENS = 1000


def read_values(seite: str) -> dict[str, float]:
    """Name → Wert aus der Tabelle "Disenchant". Die Spalte daneben (Dust bei
    Item-Level 84) muss zur Formel passen, sonst hat sie sich geändert."""
    werte: dict[str, float] = {}
    for name, wert, bei84 in re.findall(
            r"<tr><td>(.*?)</td><td>([\d.]+)</td><td>(\d+)</td><td>\d+</td></tr>", seite):
        name = html.unescape(re.sub(r"<[^>]+>", "", name)).strip()
        if abs(float(wert) * 2500 - int(bei84)) > 1:
            raise SystemExit(f"Formel passt nicht mehr: {name} {wert} -> {bei84}")
        if werte.setdefault(name, float(wert)) != float(wert):
            raise SystemExit(f"Zwei Werte für {name}: {werte[name]} und {wert}")
    if len(werte) < MINDESTENS:
        raise SystemExit(f"Nur {len(werte)} Uniques gefunden, Seite umgebaut?")
    return werte


def read_implicits(bases: dict, mods: dict) -> dict[str, tuple[str, ...]]:
    """Basisname → ihre gewöhnlichen Implicits, ohne Zahlen."""
    ergebnis: dict[str, set[str]] = {}
    for basis in bases.values():
        for mod in basis.get("implicits") or []:
            for zeile in (mods.get(mod, {}).get("text") or "").split("\n"):
                if zeile:
                    ergebnis.setdefault(basis["name"], set()).add(read_line(strip_links(zeile))[0])
    return {name: tuple(sorted(zeilen)) for name, zeilen in sorted(ergebnis.items())}


def read_corrupted(mods: dict) -> list[str]:
    """Was eine Vaal Orb Ausrüstung und Juwelen geben kann, ohne Zahlen."""
    return sorted({read_line(strip_links(zeile))[0] for mod in mods.values()
                   if mod.get("generation_type") == "corrupted"
                   and mod.get("domain") in ("item", "jewel", "abyss_jewel")
                   for zeile in (mod.get("text") or "").split("\n") if zeile})


def write(ziel: Path, version: str, werte: dict[str, float],
          implicits: dict[str, tuple[str, ...]], verdorben: list[str]) -> None:
    zeilen = [
        f'"""Dust-Werte der Uniques ({version}) von poedb.tw und die Implicits der',
        "Basen aus RePoE — erzeugt von tools/make_dust_table.py. Nicht von Hand",
        'ändern, neu erzeugen (ARCHITEKTUR §4.82)."""',
        "",
        f'VERSION = "{version}"',
        "",
        "UNIQUES = {",
        *[f"    {n!r}: {w:g}," for n, w in sorted(werte.items())],
        "}",
        "",
        "# Basis → ihre gewöhnlichen Implicits, Zahlen als #.",
        "BASE_IMPLICITS = {",
        *[f"    {n!r}: {i!r}," for n, i in implicits.items()],
        "}",
        "",
        "# Implicits, die aus dem Verderben stammen können.",
        "CORRUPTED_IMPLICITS = frozenset({",
        *[f"    {z!r}," for z in verdorben],
        "})",
        "",
    ]
    ziel.write_text("\n".join(zeilen), encoding="utf-8", newline="\n")


def main() -> None:
    from poe_view.services import mod_knowledge
    seite, version = Path(sys.argv[1]).read_text(encoding="utf-8"), sys.argv[2]
    ordner = mod_knowledge._cache_dir()
    laden = lambda name: json.loads((ordner / name).read_text(encoding="utf-8"))  # noqa: E731
    werte = read_values(seite)
    mods = laden("mods.min.json")
    implicits = read_implicits(laden("base_items.min.json"), mods)
    write(ZIEL, version, werte, implicits, read_corrupted(mods))
    print(f"{ZIEL.name}: {len(werte)} Uniques, {len(implicits)} Basen mit Implicit")


if __name__ == "__main__":
    main()
