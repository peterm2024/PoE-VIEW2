"""Das Absturz-Protokoll: nur Sitzungen, die nicht sauber endeten.

Code-Prüfung vor v0.31.0, 2026-12-19: In ``crash.log`` standen 22
"Windows fatal exception" mit COM-Codes (``0x8001010d``, ``0x80040155``),
obwohl das Programm jedes Mal normal weiterlief. ``faulthandler`` meldet unter
Windows auch Ausnahmen, die Windows selbst sofort abfängt (hier eine
COM-Meldung), und lässt sich darin nicht bremsen. Die README bittet aber
darum, ``crash.log`` an Fehlerberichte zu hängen — dort darf nur stehen,
was wirklich abgestürzt ist.

Deshalb schreibt jede Sitzung in eine EIGENE Datei
(``crash-session-<Zeit>-<PID>.log``). Ein sauberes Ende löscht sie. Was
beim nächsten Start noch herumliegt, war kein sauberes Ende — Absturz,
Task-Manager oder Herunterfahren — und wandert nach ``crash.log``.

Läuft eine zweite Instanz (§instance_lock: dann nur lesend), liegt auch
ihre Sitzungsdatei da, und sie ist noch geöffnet. Windows lässt eine von
einem anderen Prozess geöffnete Datei nicht löschen; daran erkennt der
Start, welche Dateien noch leben, ohne Prozess-Nummern prüfen zu müssen
(deren Wiederverwendung wäre ein eigener Fallstrick). Deshalb wird erst
gelöscht und nur bei Erfolg übernommen.

Pfade werden bei jedem Aufruf aus dem übergebenen Ordner gebildet, nicht
beim Import — der Test-Schutz in ``tests/conftest.py`` patcht
``config.LOG_DIR`` (CLAUDE.md, Abschnitt Tests).
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import TextIO

from poe_view import __version__

CRASH_LOG = "crash.log"
_SESSION_GLOB = "crash-session-*.log"

# Steht nur die Kopfzeile in einer liegengebliebenen Datei, hat Python
# nichts mehr schreiben können: Der Prozess wurde von außen beendet oder
# starb, bevor ``faulthandler`` zum Zug kam. Englisch, weil die Datei an
# Fehlerberichte gehängt wird.
NO_TRACE_NOTE = ("(no crash report: the program was ended from outside — "
                 "Task Manager, Windows shutdown — or died too hard to write one)\n")


def collect_leftovers(log_dir: Path) -> int:
    """Liegengebliebene Sitzungsdateien nach ``crash.log`` übernehmen;
    liefert, wie viele es waren. Noch geöffnete (eine laufende zweite
    Instanz) bleiben, wo sie sind."""
    uebernommen = 0
    for datei in sorted(log_dir.glob(_SESSION_GLOB)):
        try:
            inhalt = datei.read_text(encoding="utf-8", errors="replace")
            os.remove(datei)
        except OSError:
            continue          # gehört einer laufenden Instanz
        if inhalt.count("\n") <= 1:
            inhalt = inhalt.rstrip("\n") + "\n" + NO_TRACE_NOTE
        with open(log_dir / CRASH_LOG, "a", encoding="utf-8") as ziel:
            ziel.write(inhalt if inhalt.endswith("\n") else inhalt + "\n")
        uebernommen += 1
    return uebernommen


def open_session(log_dir: Path, now: datetime | None = None) -> tuple[TextIO, Path]:
    """Die Sitzungsdatei anlegen, mit Kopfzeile; offen halten, solange
    das Programm läuft (``faulthandler`` schreibt im Absturz direkt
    hinein, ohne sie selbst öffnen zu können)."""
    jetzt = now or datetime.now()
    pfad = log_dir / f"crash-session-{jetzt:%Y%m%d-%H%M%S}-{os.getpid()}.log"
    datei = open(pfad, "w", encoding="utf-8")
    datei.write(f"--- Start {jetzt:%Y-%m-%d %H:%M:%S} (PoE-VIEW2 {__version__}) ---\n")
    datei.flush()
    return datei, pfad


def close_session(datei: TextIO, pfad: Path) -> None:
    """Sauberes Ende: Datei schließen und löschen. Vorher muss
    ``faulthandler`` abgeschaltet sein, sonst schreibt er in eine
    geschlossene Datei."""
    try:
        datei.close()
        pfad.unlink(missing_ok=True)
    except OSError:
        pass   # bleibt liegen und erscheint beim nächsten Start als Absturz
