"""Client.txt lesen und jede Zeile einer Art zuordnen (§4.76.1).

Gezählt an Peters Client.txt (151.665 Zeilen, April bis Dezember 2026):
gut 85 % sind technische Meldungen (Laden, Grafik, Netzwerk). Was ein
Spieler lesen will — Zonen, Tode, Level, /kills, Handel, Dialoge —, ist
der Rest; die Art entscheidet, was die Kästchen im Fenster ein- und
ausblenden.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple


class Kind(NamedTuple):
    key: str
    label: str           # Kästchen und Spalte "Type", englisch
    shown: bool          # Voreinstellung des Kästchens
    dark: str | None     # Schriftfarbe auf dunklem Grund, None = normal
    light: str | None    # ... auf hellem Grund
    bold: bool = False


# Farben gerechnet (2026-12-23, WCAG): auf dunklem Grund #2d2d2d/#393939
# 5,0–8,0:1, auf hellem #ffffff/#e9e9e9 5,1–8,2:1 — beide Zeilenstreifen
# über 4,5:1.
KINDS = (
    Kind("zone", "Zone", True, "#e3c26b", "#7a5c00", bold=True),
    Kind("death", "Death", True, "#f49b91", "#b3261e", bold=True),
    Kind("level", "Level up", True, "#7cc96a", "#2a6e2e"),
    Kind("kills", "/kills", True, None, None),
    Kind("atlas", "Atlas point", True, "#7cc96a", "#2a6e2e"),
    Kind("trade", "Trade", True, None, None),
    Kind("identify", "Identify", True, None, None),
    Kind("whisper", "Whisper", True, "#d89cf2", "#7b1fa2"),
    Kind("channel", "Chat channel", True, "#8fb8e8", "#1d5a96"),
    Kind("talk", "NPC / chat", True, "#8fb8e8", "#1d5a96"),
    Kind("system", "System", True, None, None),
    Kind("tech", "Technical", False, "#ababab", "#616161"),
)
KIND_BY_KEY = {k.key: k for k in KINDS}

_HEAD = re.compile(r"^(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) \d+ \S+ \[(\w+) [^\]]*\] ?(.*)$")
_TALK = re.compile(r"^[^\s:\[][^:\[]{0,40}: ")

# Sehen aus wie "Name: Text", sind aber keine Rede — je 6.858 Tile- und
# Doodad-Hashes und 447 Grafikkarten-Zeilen in Peters Log.
_TECHNICAL = ("Tile hash:", "Doodad hash:", "Enumerated adapter", "Enumerated device")
# Ebenso, aber für "was ist passiert" interessant: Passiv-Vergaben (auch
# Atlas-Knoten — direkt nach dem Atlas-Punkt steht, welcher es wurde) und
# Verbindungsabbrüche.
_SYSTEM = ("Successfully allocated", "Successfully unallocated", "Abnormal disconnect")


class LogLine(NamedTuple):
    time: str        # "2026-12-22 23:47:05", so wie angezeigt
    kind: str        # Schlüssel aus KINDS
    text: str


def classify(level: str, rest: str) -> tuple[str, str]:
    """(Art, angezeigter Text) einer Zeile nach dem Kopf."""
    if rest.startswith(": "):
        text = rest[2:]
        if text.startswith("You have entered "):
            return "zone", text
        if text.endswith(" has been slain."):
            return "death", text
        if " is now level " in text:
            return "level", text
        if text.startswith("You have killed "):
            return "kills", text
        if text.startswith("You have received an Atlas Skill Point"):
            return "atlas", text
        if text.startswith("Trade "):
            return "trade", text
        if text.endswith(" identified") and " Item" in text:
            return "identify", text
        return "system", text
    if rest.startswith(("@From ", "@To ")):
        return "whisper", rest
    if rest[:1] in "#$%&" and ": " in rest:
        return "channel", rest
    if rest.startswith(_TECHNICAL):
        return "tech", f"[{level}] {rest}"
    if rest.startswith(_SYSTEM):
        return "system", rest
    if level == "INFO" and _TALK.match(rest):
        return "talk", rest
    return "tech", f"[{level}] {rest}"


def parse_lines(data: bytes) -> list[LogLine]:
    """Ganze Zeilen in ``LogLine``; leere fallen weg. Eine Zeile ohne den
    üblichen Kopf ("***** LOG FILE OPENING *****") gilt als technisch."""
    ergebnis: list[LogLine] = []
    for zeile in data.decode("utf-8", errors="replace").splitlines():
        treffer = _HEAD.match(zeile)
        if treffer is None:
            if zeile.strip():
                ergebnis.append(LogLine(zeile[:19].replace("/", "-"), "tech", zeile[20:]))
            continue
        zeit, level, rest = treffer.groups()
        art, text = classify(level, rest)
        ergebnis.append(LogLine(zeit.replace("/", "-"), art, text))
    return ergebnis


class LogTail:
    """Liest, was seit dem letzten Mal dazukam — nur ganze Zeilen.

    Eine angefangene letzte Zeile (PoE schreibt gerade) wartet bis zum
    nächsten Mal, statt halb angezeigt zu werden. Wird die Datei kürzer
    (frische Client.txt nach einem PoE-Update), beginnt es von vorn und
    meldet das über ``restarted``."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._position = 0
        self._rest = b""
        self.restarted = False

    def read_new(self) -> list[LogLine]:
        self.restarted = False
        try:
            groesse = self.path.stat().st_size
        except OSError:
            return []
        if groesse < self._position:
            self._position, self._rest = 0, b""
            self.restarted = True
        if groesse == self._position:
            return []
        with self.path.open("rb") as datei:
            datei.seek(self._position)
            daten = self._rest + datei.read()
            self._position = datei.tell()
        ende = daten.rfind(b"\n") + 1
        daten, self._rest = daten[:ende], daten[ende:]
        return parse_lines(daten)
