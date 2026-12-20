"""Den XP-Verlauf über einen Programmstart hinweg aufheben (§4.44).

Peter, 2026-08-15: "Mit jeder neuen Version die ich teste beginnen die
XP-Daten wieder von vorne. Könnten wir uns das nicht merken?"

**Was hier aufgehoben wird und was ausdrücklich nicht.** Der Graph zeigt
abgeschlossene Abschnitte: je einer mit seinem Zeitpunkt, seiner Dauer
und der daraus gerechneten Rate. Das sind fertige Messungen — sie wieder
anzuzeigen erfindet nichts. Die Beobachtungs-BASIS des ``_XpWatch``
(seit wann, mit welchem Erfahrungsstand) bleibt dagegen sitzungslokal,
und zwar aus dem Grund, der dort im Docstring steht: Ein Levelaufstieg
während einer Pause vor dem Sitzungsstart würde als absurd hohe Rate
ausgewiesen. Der Verlauf ist Vergangenheit, die Basis wäre eine
Behauptung über die Gegenwart.

**Was seit dem 2026-09-22 zusätzlich drinsteht: der zuletzt gesehene
Erfahrungsstand je Charakter** (``last_seen``, mit dem Zeitpunkt, zu dem
er galt). Er ist keine Anzeige, sondern der Anker für den Rückblick beim
Start: Aus ihm und dem ersten Stand der neuen Sitzung ergibt sich der
Zuwachs, der in der Zwischenzeit angefallen ist, und die Client.txt sagt,
in welchen Maps er verdient wurde (``MainWindow._estimated_points``, §4.54).
Ohne ihn stünde nach jedem Programmstart ein einzelner Balken allein im
leeren Graphen, obwohl vorher eine Stunde gespielt wurde.

**Warum die Zeitstempel umgerechnet werden.** Im Programm laufen die
Punkte auf ``time.monotonic()`` — einer Uhr, die beim Start bei einem
beliebigen Wert beginnt und deren Nullpunkt sich mit jedem Neustart
verschiebt. Gespeichert wird deshalb die Wanduhrzeit, geladen wird
zurückgerechnet. Beides braucht beide Uhren zum selben Augenblick,
darum stehen sie als Parameter da statt im Modul zu stecken: So ist die
Umrechnung ohne laufende Uhr prüfbar.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Protocol, Sequence

from poe_view import config
from poe_view.services.atomic_json import write_json
from poe_view.services.csv_export import sanitize_filename

log = logging.getLogger(__name__)

# Erhöhen, sobald sich der Aufbau einer Zeile ändert. Ein alter Stand
# wird dann verworfen statt falsch gedeutet — der Verlauf ist Komfort,
# kein Datenbestand, für den sich eine Migration lohnte.
#
# 2 (2026-08-23): ``level`` je Zeile, damit der Schnitt im Graphen beim
# letzten Levelaufstieg enden kann (``xp_graph.average_window``). Ein
# Stand ohne die Stufe würde den Zeitraum über einen Aufstieg hinweg
# ziehen — lieber einmal ohne Verlauf starten.
# 3 (2026-09-22): ``estimated`` je Zeile und der Block ``last_seen``.
VERSION = 3

# Zeitstempel, die weiter als das in der Zukunft liegen, gelten als
# kaputt (Sommerzeit, gestellte Uhr, kopierte Datei von einem anderen
# Rechner). Lieber verwerfen als einen Balken zeichnen, der noch nicht
# passiert ist.
_FUTURE_TOLERANCE_S = 60.0


class _Point(Protocol):
    """Was dieses Modul von einem Verlaufspunkt braucht.

    Bewusst ein Protokoll statt eines Imports von ``ui.xp_graph``: Die
    Dienstschicht soll die Oberfläche nicht kennen, und für die
    Speicherung sind es ohnehin nur vier Zahlen."""

    at: float
    seconds: float
    rate: float
    instance: str
    level: int
    estimated: bool
    # Dazu, falls vorhanden, ``zones``, ``deaths``, ``lost`` (§xp_graph.XpPoint)
    # — optional gelesen, ein Punkt ohne sie bleibt speicherbar.


def path_for(account_name: str) -> Path:
    """Je Konto eine Datei, wie beim Daten-Cache.

    Als Funktion und nicht als Modul-Konstante, damit der Testschutz in
    ``tests/conftest.py`` greift (dieselbe Falle wie bei ``cache_backup``
    und ``LOG_DIR``)."""
    safe = sanitize_filename(account_name, fallback="account")
    return config.APP_DATA_DIR / f"xp-history-{safe}.json"


def to_payload(histories: dict[str, Sequence[_Point]], *,
               now_mono: float, now_wall: float,
               last_seen: dict[str, tuple[int, float]] | None = None,
               outages: Sequence[tuple[float, float | None]] = ()) -> dict:
    """Verläufe in die speicherbare Form bringen (Wanduhrzeit).

    ``last_seen`` ist je Charakter der zuletzt gesehene Erfahrungsstand
    mit dem Zeitpunkt (``time.monotonic()``), zu dem er galt — nicht der
    Zeitpunkt des Speicherns: Was zwischen beiden liegt, ist Zuwachs, der
    beim nächsten Start verteilt werden soll."""
    characters: dict[str, list[dict]] = {}
    for name, points in histories.items():
        zeilen = [{"at": now_wall - (now_mono - p.at),
                   "seconds": p.seconds,
                   "rate": p.rate,
                   "instance": p.instance,
                   "level": p.level,
                   "estimated": bool(p.estimated),
                   # Für den Tooltip (2026-10-02). Ohne Versionssprung:
                   # Ältere Zeilen haben die Felder nicht und werden mit
                   # leeren Werten geladen — der Verlauf bleibt erhalten.
                   "zones": [list(z) for z in getattr(p, "zones", ())],
                   "deaths": int(getattr(p, "deaths", 0)),
                   "lost": float(getattr(p, "lost", 0.0))}
                  for p in points]
        if zeilen:
            characters[name] = zeilen
    stand = {name: {"experience": int(experience),
                    "at": now_wall - (now_mono - at)}
             for name, (experience, at) in (last_seen or {}).items()}
    # Offline-Phasen (§xp_graph, Peter 2026-12-18), für das ganze Konto.
    # Eine noch laufende endet beim Speichern — nach einem Neustart weiß
    # niemand, wie lange sie noch ging. Ohne Versionssprung: Fehlt das
    # Feld, gibt es eben keine Phasen.
    phasen = [[now_wall - (now_mono - anfang),
               now_wall - (now_mono - (ende if ende is not None else now_mono))]
              for anfang, ende in outages]
    return {"version": VERSION, "saved_at": now_wall, "characters": characters,
            "last_seen": stand, "outages": phasen}


def from_payload(payload: dict, *, now_mono: float, now_wall: float,
                 span_s: float) -> dict[str, list[dict]]:
    """Gespeicherte Verläufe zurückrechnen und auf das Graph-Fenster kürzen.

    Was älter ist als das Fenster, wäre im Graphen ohnehin unsichtbar und
    fliegt hier schon raus — sonst wüchse die Datei über Wochen mit
    Punkten, die niemand je wieder sieht."""
    if not isinstance(payload, dict) or payload.get("version") != VERSION:
        return {}
    characters = payload.get("characters")
    if not isinstance(characters, dict):
        return {}

    wiederhergestellt: dict[str, list[dict]] = {}
    for name, zeilen in characters.items():
        if not isinstance(name, str) or not isinstance(zeilen, list):
            continue
        punkte = [p for p in (_restore_row(z, now_mono, now_wall, span_s)
                              for z in zeilen) if p is not None]
        punkte.sort(key=lambda p: p["at"])
        if punkte:
            wiederhergestellt[name] = punkte
    return wiederhergestellt


def _restore_row(row: object, now_mono: float, now_wall: float,
                 span_s: float) -> dict | None:
    if not isinstance(row, dict):
        return None
    try:
        wall_at = float(row["at"])
        seconds = float(row["seconds"])
        rate = float(row["rate"])
    except (KeyError, TypeError, ValueError):
        return None
    alter = now_wall - wall_at
    if alter >= span_s or alter < -_FUTURE_TOLERANCE_S:
        return None
    instance = row.get("instance", "")
    level = row.get("level", 0)
    deaths = row.get("deaths", 0)
    lost = row.get("lost", 0.0)
    return {"at": now_mono - alter,
            "seconds": seconds,
            "rate": rate,
            "instance": instance if isinstance(instance, str) else "",
            "level": level if isinstance(level, int) else 0,
            "estimated": bool(row.get("estimated")),
            "zones": _restore_zones(row.get("zones")),
            "deaths": deaths if isinstance(deaths, int) else 0,
            "lost": float(lost) if isinstance(lost, (int, float)) and lost > 0 else 0.0}


def _restore_zones(roh: object) -> tuple:
    """``[[Name, Kennung, Level, Sekunden], …]`` zurück in Tupel; was nicht
    passt, fällt still heraus — es ist nur Tooltip-Text."""
    if not isinstance(roh, list):
        return ()
    zonen = []
    for eintrag in roh:
        try:
            name, area_id, level, sekunden = eintrag
            zonen.append((str(name), str(area_id), int(level), float(sekunden)))
        except (TypeError, ValueError):
            continue
    return tuple(zonen)


def outages_from_payload(payload: dict, *, now_mono: float, now_wall: float,
                         span_s: float) -> list[tuple[float, float]]:
    """Die gespeicherten Offline-Phasen auf der Uhr ``time.monotonic()``,
    nur die, die noch ins Fenster reichen."""
    if not isinstance(payload, dict) or payload.get("version") != VERSION:
        return []
    phasen = []
    for eintrag in payload.get("outages") or []:
        try:
            anfang, ende = float(eintrag[0]), float(eintrag[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if now_wall - ende >= span_s or ende < anfang \
                or anfang - now_wall > _FUTURE_TOLERANCE_S:
            continue
        phasen.append((now_mono - (now_wall - anfang), now_mono - (now_wall - ende)))
    return sorted(phasen)


def load_outages(path: Path, *, now_mono: float, now_wall: float,
                 span_s: float) -> list[tuple[float, float]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return outages_from_payload(payload, now_mono=now_mono, now_wall=now_wall, span_s=span_s)


def save(histories: dict[str, Sequence[_Point]], path: Path, *,
         now_mono: float, now_wall: float,
         last_seen: dict[str, tuple[int, float]] | None = None,
         outages: Sequence[tuple[float, float | None]] = ()) -> None:
    """Verläufe ablegen. Klein genug, um bei jedem neuen Punkt zu laufen:
    Bei rund acht Veröffentlichungen pro Stunde (§4.35) sind drei Stunden
    zwei Dutzend Zeilen je Charakter."""
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, to_payload(histories, now_mono=now_mono, now_wall=now_wall,
                                last_seen=last_seen, outages=outages))


def load_last_seen(path: Path, *, max_age_s: float,
                   now_wall: float) -> dict[str, tuple[int, float]]:
    """Der zuletzt gesehene Erfahrungsstand je Charakter: Name →
    (Erfahrung, Wanduhrzeit).

    Anders als die Verläufe bleibt hier die WANDUHRZEIT stehen: Der
    einzige Abnehmer vergleicht sie mit Zeitstempeln aus der Client.txt,
    und die schreibt lokale Uhrzeit.

    ``max_age_s`` wirft alles Ältere weg (Peters Vorgabe, 2026-09-22:
    schätzen nur, "wenn lückenlos"). Ein Stand von vorgestern ließe sich
    nicht mehr sauber auf die Maps der letzten Stunden verteilen — der
    Zuwachs stammt dann größtenteils aus Runden, die gar nicht mehr im
    Fenster liegen.

    Liest die Datei ein zweites Mal statt sie mit ``load`` zu teilen: Sie
    ist ein paar Kilobyte groß, wird genau einmal beim ersten Charakter
    gelesen, und zwei schlanke Funktionen sind leichter zu prüfen als
    eine mit zwei Rückgabewerten."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError):
        log.warning("XP-Verlauf %s nicht lesbar — kein Rückblick.", path, exc_info=True)
        return {}
    if not isinstance(payload, dict) or payload.get("version") != VERSION:
        return {}
    roh = payload.get("last_seen")
    if not isinstance(roh, dict):
        return {}
    gefunden: dict[str, tuple[int, float]] = {}
    for name, zeile in roh.items():
        if not isinstance(name, str) or not isinstance(zeile, dict):
            continue
        try:
            experience = int(zeile["experience"])
            at = float(zeile["at"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= now_wall - at <= max_age_s:
            gefunden[name] = (experience, at)
    return gefunden


def load(path: Path, *, now_mono: float, now_wall: float,
         span_s: float) -> dict[str, list[dict]]:
    """Verläufe holen. Ein unlesbarer Stand ist kein Fehlerfall, sondern
    einfach kein Verlauf — der Graph startet dann leer wie bisher."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError):
        log.warning("XP-Verlauf %s nicht lesbar — Graph startet leer.",
                    path, exc_info=True)
        return {}
    return from_payload(payload, now_mono=now_mono, now_wall=now_wall,
                        span_s=span_s)
