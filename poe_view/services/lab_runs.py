"""Labyrinth-Runs mit ihren Zeiten — die Grundlage der Bestenliste.

Peter, 2026-12-18: "wenn wir schon einen Speedrun machen, können wir uns
ja auch eine Tabelle mit den Top-Zeiten machen. Top 10 der letzten Läufe
und eine All-Time-TopTen oder TopThree. … am Ende des Labs die
Gesamt-Tabelle. Und bitte mit gut sichtbarer Uhrzeit, weil die Zeit
vergeht hier bei solchen runs sehr schnell."

**Alles aus der Client.txt**, auf die Sekunde, auch für Runs, die vor
PoE-VIEW2 liefen. Ein Run:

- **beginnt**, wenn man die Aspirants' Plaza in eine Lab-Kammer verlässt
  (die Zeit in der Plaza — Gegenstände ablegen, /kills — zählt nicht);
- **endet** mit Izaros Todeszeile im Endraum (``DEATH_LINES``). Die
  Schatzkammer danach zählt nicht mehr: Wie lange jemand Truhen öffnet
  und den Enchant wählt, ist kein Tempo.

Ein Run ohne Todeszeile ist abgebrochen (Tod im Lab, Ausloggen,
Fenster zu) und kommt in keine Bestenliste.

**Die Todeszeilen sind ausgezählt, nicht nachgeschlagen** (poewiki.net
sperrt automatische Abrufe). An Peters Client.txt, 2026-12-18: In 52
Endräumen beginnt der Endkampf 48-mal mit "An aspirant can afford to be
promising. An emperor must keep those promises." — und genau sieben
Zeilen kommen danach als Schluss vor, zusammen 48-mal, keine davon
jemals außerhalb eines Endraums. Wo nach ihnen noch etwas kam, waren es
die Sprüche an den goldenen Türen der Schatzkammer. Die Kampfzeilen
davor ("You must navigate your empire through troubled waters." …)
standen nie am Schluss.

**Die Lab-Stufe kommt aus der Kennung der Kammern**, nicht aus dem
Gebietslevel der Plaza: Die steht bei jeder Stufe auf 33
(§zone_catalog.LAB_RUNS_ID).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from poe_view import config
from poe_view.services.atomic_json import write_json
# Die Todeszeilen stehen beim Beobachter, der sie live meldet
# (§ZoneWatcher.izaro_defeated); hier werden sie nur benutzt.
from poe_view.services.zone_watcher import (DEATH_LINES, ZoneStay, _line_time,  # noqa: F401
                                            is_death_line, zone_stays)

log = logging.getLogger(__name__)


# Stufen in Spielreihenfolge — so stehen sie auch in der Auswahl.
NORMAL, CRUEL, MERCILESS, ETERNAL = "Normal", "Cruel", "Merciless", "Eternal"
DIFFICULTIES = (NORMAL, CRUEL, MERCILESS, ETERNAL)
_PREFIXES = (("1_labyrinth", NORMAL), ("2_labyrinth", CRUEL),
             ("3_labyrinth", MERCILESS), ("endgame_labyrinth", ETERNAL))

_PLAZA_ID = "labyrinth_airlock"


def difficulty_of(area_id: str) -> str | None:
    """Die Lab-Stufe einer Kammer — oder ``None`` für alles andere."""
    kennung = (area_id or "").strip().lower()
    for praefix, stufe in _PREFIXES:
        if kennung.startswith(praefix):
            return stufe
    return None


@dataclass
class LabRun:
    """Ein Lauf durchs Labyrinth.

    ``splits``: je Kammer Name und Sekunden; die letzte bis zu Izaros Tod
    (bei einem abgebrochenen Run bis zum Verlassen)."""

    started: datetime
    difficulty: str
    level: int
    ended: datetime | None = None
    splits: list[tuple[str, float]] = field(default_factory=list)

    @property
    def finished(self) -> bool:
        return self.ended is not None

    @property
    def seconds(self) -> float:
        return (self.ended - self.started).total_seconds() if self.ended else 0.0


def izaro_deaths(log_path: Path) -> list[datetime]:
    """Die Zeitpunkte aller Todeszeilen, aufsteigend."""
    try:
        raw = log_path.read_bytes()
    except OSError:
        return []
    zeiten = []
    for line in raw.decode("utf-8", errors="replace").splitlines():
        if is_death_line(line):
            zeit = _line_time(line)
            if zeit is not None:
                zeiten.append(zeit)
    return zeiten


def runs_from_stays(stays: list[ZoneStay], deaths: list[datetime]) -> list[LabRun]:
    """Die Runs aus den Aufenthalten und Izaros Todeszeiten.

    Ein Run sind die Lab-Kammern am Stück nach einem Plaza-Aufenthalt.
    Er endet mit der ersten Todeszeile in einem Endraum dieser Folge; die
    Schatzkammer danach gehört nicht mehr dazu."""
    runs: list[LabRun] = []
    i = 0
    while i < len(stays):
        stay = stays[i]
        if stay.area_id.strip().lower() != _PLAZA_ID or i + 1 >= len(stays):
            i += 1
            continue
        j = i + 1
        stufe = difficulty_of(stays[j].area_id)
        if stufe is None:
            i += 1
            continue
        run = LabRun(started=stays[j].entered, difficulty=stufe, level=stays[j].level)
        while j < len(stays) and difficulty_of(stays[j].area_id) == stufe:
            kammer = stays[j]
            bis = kammer.left
            if "_end" in kammer.area_id.lower():
                tod = next((d for d in deaths
                            if d >= kammer.entered and (bis is None or d <= bis)), None)
                if tod is not None:
                    run.ended = tod
                    run.splits.append((kammer.name, (tod - kammer.entered).total_seconds()))
                    j += 1
                    break
            if bis is not None:
                run.splits.append((kammer.name, (bis - kammer.entered).total_seconds()))
            j += 1
        runs.append(run)
        i = j
    return runs


def lab_runs(log_path: Path) -> list[LabRun]:
    """Alle Runs der Datei, aufsteigend nach Beginn (0,1 s für Peters
    14-MB-Log)."""
    return runs_from_stays(zone_stays(log_path, datetime.min), izaro_deaths(log_path))


def best(runs: list[LabRun], difficulty: str, count: int = 3) -> list[LabRun]:
    """Die schnellsten beendeten Runs einer Stufe."""
    fertig = [r for r in runs if r.finished and r.difficulty == difficulty]
    return sorted(fertig, key=lambda r: (r.seconds, r.started))[:count]


def recent(runs: list[LabRun], difficulty: str, count: int = 10) -> list[LabRun]:
    """Die letzten beendeten Runs einer Stufe, der jüngste zuerst."""
    fertig = [r for r in runs if r.finished and r.difficulty == difficulty]
    return sorted(fertig, key=lambda r: r.started, reverse=True)[:count]


def rank(runs: list[LabRun], run: LabRun) -> int:
    """Platz eines Runs unter allen beendeten seiner Stufe (1 = Bestzeit)."""
    fertig = [r for r in runs if r.finished and r.difficulty == run.difficulty]
    return 1 + sum(1 for r in fertig if r.seconds < run.seconds)


def format_duration(sekunden: float) -> str:
    """"4:42" bzw. "1:02:05" — wie eine Stoppuhr."""
    gesamt = int(round(sekunden))
    stunden, rest = divmod(gesamt, 3600)
    minuten, sek = divmod(rest, 60)
    return f"{stunden}:{minuten:02d}:{sek:02d}" if stunden else f"{minuten}:{sek:02d}"


# --- Ablage: die Bestenliste überlebt eine geleerte Client.txt ---------- #
#
# Die Client.txt gehört dem Spiel; wer sie löscht, um Platz zu schaffen,
# verlöre sonst seine Bestzeiten. Gespeichert werden nur beendete Runs —
# ein abgebrochener taucht in keiner Liste auf.

def runs_path(account_name: str) -> Path:
    """Funktion statt Konstante (CLAUDE.md, "Tests")."""
    sicher = re.sub(r"[^A-Za-z0-9#_-]", "_", account_name or "unknown")
    return config.APP_DATA_DIR / f"lab-runs-{sicher}.json"


def _schluessel(run: LabRun) -> tuple[str, str]:
    return run.started.isoformat(timespec="seconds"), run.difficulty


def load(path: Path) -> list[LabRun]:
    try:
        roh = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    runs = []
    for eintrag in (roh.get("runs") or []) if isinstance(roh, dict) else []:
        try:
            runs.append(LabRun(
                started=datetime.fromisoformat(eintrag["started"]),
                ended=datetime.fromisoformat(eintrag["ended"]),
                difficulty=str(eintrag["difficulty"]),
                level=int(eintrag.get("level") or 0),
                splits=[(str(name), float(sek)) for name, sek in eintrag.get("splits") or []]))
        except (KeyError, TypeError, ValueError):
            continue
    return runs


def save(path: Path, runs: list[LabRun]) -> None:
    write_json(path, {"version": 1, "runs": [
        {"started": r.started.isoformat(timespec="seconds"),
         "ended": r.ended.isoformat(timespec="seconds"),
         "difficulty": r.difficulty, "level": r.level,
         "splits": [[name, round(sek, 1)] for name, sek in r.splits]}
        for r in sorted(runs, key=lambda r: r.started) if r.finished]})


def refresh(log_path: Path, account_name: str) -> list[LabRun]:
    """Gespeicherte und frisch gelesene Runs zusammen, aufsteigend. Neue
    beendete Runs werden gespeichert; was der Log jetzt hat, gewinnt."""
    pfad = runs_path(account_name)
    gespeichert = {_schluessel(r): r for r in load(pfad)}
    alle = dict(gespeichert)
    for run in lab_runs(log_path):
        alle[_schluessel(run)] = run
    neu = {k for k, r in alle.items() if r.finished} - set(gespeichert)
    if neu:
        try:
            pfad.parent.mkdir(parents=True, exist_ok=True)
            save(pfad, list(alle.values()))
        except OSError as fehler:
            log.warning("Lab-Runs nicht speicherbar (%s): %s", pfad, fehler)
    return sorted(alle.values(), key=lambda r: r.started)
