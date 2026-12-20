"""Welcher Boss in einem Delve-Knoten wartet.

Peter, 2026-12-20: "Wir müssen auch die Namen der Nodes im Graphen-Tooltip
anzeigen lassen. Daraus kannst du den 'Boss' lesen und somit sehen, wie
schwer bzw. lukrativ der Node ist."

Quelle: poewiki.net, Artikel "Delve" (abgerufen 2026-12-20). Im Spiel noch
nicht gegengeprüft. Nicht jeder Knoten steht dort; für die übrigen gibt es
keine Auskunft, auch nicht "kein Boss".
"""

from __future__ import annotations

ANY = ""
# (Knoten, Biom) -> Boss; ``ANY`` gilt für jedes Biom ohne eigenen Eintrag.
_BOSSES = {
    ("The Grand Architect's Temple", "Vaal Outpost"): "Ahuatotli, the Blind",
    ("The Lich's Tomb", "Abyssal City"): "Kurgal, the Blackblooded",
    ("The Crystal King's Throne", "Primeval Ruins"): "Aul, the Crystal King",
    ("Haunted Tomb", "Fungal Caverns"): "Miner's Grip",
    ("Molten Cavity", "Magma Fissure"): "Gehennix",
    ("Stonewood Hollow", "Petrified Forest"): "Priest of the Blood Covenant",
    ("Humid Fissure", "Sulphur Vents"): "Petrification Statue",
    ("Unspeakable Shrine", "Abyssal Depths"): "Harrowed Soulbinder (3)",
    ("Smuggler's Stash", ANY): "Rogue Exiles (6)",
    ("Abandoned Amplifier", "Mines"): "Amplifier Defender",
    ("Frigid Recess", "Frozen Hollow"): "Captain Stuart \"Stab-First\" Grenn",
    ("Restless Rubble", "Magma Fissure"): "Magmatic Golem",
    ("Restless Rubble", ANY): "Golem",
    ("Beast Burrow", "Fungal Caverns"): "Primordial Beast",
    ("Azurite Fissure", ANY): "Lion of the Tunnels, Gorgol Terror or Blackhowl",
    ("Necromancer's Excavation", "Abyssal Depths"): "Diabolic Whisperer",
    ("Necromancer's Excavation", "Fungal Caverns"): "Diabolic Whisperer",
    ("Grim Copse", "Petrified Forest"): "Diabolic Whisperer",
}


def _norm(text: str) -> str:
    """Die Texterkennung schreibt "The Lich'S Tomb" oder lässt das
    Häkchen weg."""
    return "".join(z for z in text.lower() if z.isalpha())


_GESUCHT = {(_norm(k), _norm(b)): boss for (k, b), boss in _BOSSES.items()}


def boss_of(name: str) -> str:
    """Zu "Frigid Recess, Frozen Hollow" der Boss, leer ohne Auskunft."""
    knoten, _, biom = name.partition(",")
    return (_GESUCHT.get((_norm(knoten), _norm(biom)))
            or _GESUCHT.get((_norm(knoten), ANY), ""))
