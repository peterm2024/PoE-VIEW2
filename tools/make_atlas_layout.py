"""Die Lage des Atlas einer Season aus der Atlas-Grafik von poedb.tw
erzeugen (ARCHITEKTUR §4.80).

Einmal je Season, von Hand:

    curl -A "<Browser-Kennung>" -o atlas.html https://poedb.tw/us/Atlas_of_Worlds
    python tools/make_atlas_layout.py atlas.html <Season> <Spielstand>
    # z. B.: python tools/make_atlas_layout.py atlas.html Coven 3.30

Schreibt ``poe_view/extras/atlas/layout_<season>.py``. Danach in
``poe_view/extras/atlas/layouts.py`` eintragen — die alten Seasons bleiben
dort stehen, damit frühere Ligen ihren eigenen Atlas behalten. Und
``services/atlas.TIERS`` von derselben Seite nachziehen.

Die Seite zeichnet den Atlas als SVG: je Knoten ein ``<text x= y=>`` mit
dem Namen und einer Klasse, je Verbindung ein ``<line>`` (doppelt, einmal
grün). Das Hintergrundbild ist GGGs Grafik auf poedb — es wird NICHT
übernommen, nur Lage, Namen und Linien.
"""

from __future__ import annotations

import html
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from poe_view.services.atlas import MAPS  # noqa: E402

# poedb-Klasse → Art des Knotens. Die 100 Karten sind "map", egal welche
# Klasse (die Klasse ist dort nur die Farbstufe der Schrift).
_ARTEN = {"unique": "unique", "magicitem": "encounter", "anomaly": "league"}
_SLOT = "WatchstoneSlotNode"


def _art(name: str, klasse: str) -> str:
    if name in MAPS:
        return "map"
    if name.endswith(_SLOT):
        return "slot"
    return _ARTEN.get(klasse, "special")


def _anzeige(name: str) -> str:
    """"ElderWatchstoneSlotNode" → "Elder watchstone slot"."""
    if name.endswith(_SLOT):
        teil = re.sub(r"(?<!^)(?=[A-Z])", " ", name[:-len(_SLOT)])
        return f"{teil} watchstone slot"
    return name


def read(seite: str) -> tuple[list[tuple[str, int, int, str]], list[tuple[str, str]]]:
    svg = re.search(r"<svg viewBox='[^']*'>.*?</svg>", seite, re.S)
    if svg is None:
        raise SystemExit("Keine Atlas-Grafik (<svg>) auf der Seite.")
    knoten = []
    for x, y, klasse, name in re.findall(
            r'<text[^>]*x="([\d.]+)" y="([\d.]+)"(?: class="([^"]*)")?>([^<]*)</text>',
            svg.group(0)):
        name = html.unescape(name).strip()
        if name and name != "Enlarge":
            knoten.append((_anzeige(name), round(float(x)), round(float(y)), _art(name, klasse)))
    linien = {tuple(map(float, l)) for l in re.findall(
        r"<line x1='([\d.]+)' y1='([\d.]+)' x2='([\d.]+)' y2='([\d.]+)'", svg.group(0))}

    def an(x: float, y: float) -> str | None:
        for name, kx, ky, _art_ in knoten:
            if math.hypot(kx - x, ky - y) < 1.5:
                return name
        return None
    kanten = set()
    for x1, y1, x2, y2 in linien:
        a, b = an(x1, y1), an(x2, y2)
        if a is None or b is None:
            raise SystemExit(f"Linie ohne Knoten: {(x1, y1, x2, y2)}")
        if a != b:
            kanten.add(tuple(sorted((a, b))))
    return knoten, sorted(kanten)


def check(knoten, kanten) -> None:
    namen = {k[0] for k in knoten}
    fehlt = MAPS - namen
    if fehlt:
        raise SystemExit(f"Karten aus atlas.MAPS fehlen in der Grafik: {sorted(fehlt)}")
    verbunden = {n for k in kanten for n in k}
    allein = sorted(n for n in MAPS if n not in verbunden)
    if allein:
        raise SystemExit(f"Karten ohne Verbindung: {allein}")


def write(ziel: Path, season: str, version: str, knoten, kanten) -> None:
    zeilen = [
        f'"""Der Atlas der Season {season} ({version}) — erzeugt von',
        "tools/make_atlas_layout.py aus der Atlas-Grafik von poedb.tw. Nicht von",
        'Hand ändern, neu erzeugen (ARCHITEKTUR §4.80)."""',
        "",
        f'SEASON = "{season}"',
        f'VERSION = "{version}"',
        "",
        "# (Name, x, y, Art) — Art: map, unique, special, encounter, league, slot.",
        "NODES = (",
        *[f"    ({n!r}, {x}, {y}, {a!r})," for n, x, y, a in knoten],
        ")",
        "",
        "EDGES = (",
        *[f"    ({a!r}, {b!r})," for a, b in kanten],
        ")",
        "",
    ]
    ziel.write_text("\n".join(zeilen), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    seite = Path(sys.argv[1]).read_text(encoding="utf-8")
    season, version = sys.argv[2], sys.argv[3]
    knoten, kanten = read(seite)
    check(knoten, kanten)
    ziel = (Path(__file__).resolve().parents[1] / "poe_view" / "extras" / "atlas"
            / f"layout_{season.lower()}.py")
    write(ziel, season, version, knoten, kanten)
    arten: dict[str, int] = {}
    for *_rest, art in knoten:
        arten[art] = arten.get(art, 0) + 1
    print(f"{ziel.name}: {len(knoten)} Knoten {arten}, {len(kanten)} Verbindungen")


if __name__ == "__main__":
    main()
