"""Die eigenen Arbeiter, je Liga gemerkt (§4.85).

Peter, 2026-12-27: "Wir sollten in PV auch eine Tabelle mit unseren aktuell
rekrutierten Arbeitern anzeigen". Die API kennt sie nicht, also wächst die
Liste aus den Ablesungen: Raulfs rechte Liste und die Workers-Fenster der
Stationen zeigen je sechs oder sieben auf einmal.

Der Name ist Handschrift und wird nicht gelesen, sondern als kleines Bild
aufgehoben. Wiedererkannt wird ein Arbeiter an Berufen, Rängen und Lohn;
stehen auf EINEM Bild zwei gleiche, sind es zwei.

Wer entlassen wurde, fehlt einfach, und das sagt kein Bild allein. Oben im
Fenster steht aber, wie viele es sind ("18/90"): Sind so viele innerhalb von
``SCAN`` gelesen, gehören die übrigen nicht mehr dazu.
"""

from __future__ import annotations

import base64
import json
import logging
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, Qt
from PySide6.QtGui import QImage

from poe_view import config
from poe_view.extras.kingsmarch import recruits as r
from poe_view.extras.kingsmarch.recruits import Recruit, Sheet, Skill
from poe_view.extras.kingsmarch.workers import Workers
from poe_view.services.atomic_json import write_json

log = logging.getLogger(__name__)

SCAN = timedelta(minutes=15)
IDLE = "Idle"
# In der Zeile bzw. Karte: x, y, Breite, Höhe bei 1440 Bildzeilen.
_NAME_LISTE, _NAME_KARTE = (18, 2, 178, 34), (0, 2, 160, 34)
_TUN = (10, 50, 304, 20)        # was jemand gerade tut, nur auf den Karten
_IDLING = range(35, 63)         # so breit ist "Idling"; "Mapping" hat 76


class Seen(NamedTuple):
    """Ein Arbeiter auf dem Bild von eben."""
    recruit: Recruit
    works: str | None           # Station, ``IDLE`` oder ``None`` = nicht zu sehen
    name: QImage


class Worker(NamedTuple):
    skills: tuple[Skill, ...]
    wage: int
    works: str                  # wo zuletzt gesehen, "" = noch nicht bekannt
    seen: datetime
    name: str                   # PNG, base64
    gone: bool = False
    number: int = 0             # unterscheidet zwei gleiche

    @property
    def recruit(self) -> Recruit:
        return Recruit(0, self.skills, None, self.wage, own=True)

    def name_image(self) -> QImage:
        return QImage.fromData(QByteArray.fromBase64(self.name.encode("ascii")))


class Crew(NamedTuple):
    total: int | None           # laut Spiel, ``None`` = noch nie gelesen
    workers: tuple[Worker, ...]     # ohne die entlassenen


# --- Vom Bild ------------------------------------------------------------------ #

def _breite(bild: QImage, feld: QRect) -> int:
    """So breit ist die graue Schrift im Feld, gemessen am Papier jeder Spalte."""
    g = r._Grau(bild)
    def tinte(x: int) -> bool:
        spalte = [g(x, y) for y in range(feld.top(), feld.bottom() + 1)]
        papier = sorted(spalte)[len(spalte) * 3 // 4]
        return sum(wert < papier - 22 for wert in spalte) >= 2
    xs = [x for x in range(feld.left(), feld.right() + 1) if tinte(x)]
    return xs[-1] - xs[0] + 1 if xs else 0


def from_picture(bild: QImage, blatt: Sheet | Workers) -> list[Seen]:
    """Die eigenen, soweit vollständig gelesen."""
    karte, f = isinstance(blatt, Workers), blatt.scale
    if karte and bild.height() != r.HEIGHT:
        klein = bild.scaledToHeight(r.HEIGHT, Qt.TransformationMode.SmoothTransformation)
    else:
        klein = bild
    liste = []
    for w in blatt.recruits:
        if not (w.own and w.complete and w.skills):
            continue
        zeile = blatt.row_rect(w)
        x, y, breite, hoehe = _NAME_KARTE if karte else _NAME_LISTE
        name = bild.copy(zeile.left() + round(x * f), zeile.top() + round(y * f),
                         round(breite * f), round(hoehe * f))
        tut = None
        if karte and w.assigned:
            tut = blatt.job or None
        elif karte:
            x, y, breite, hoehe = _TUN
            feld = QRect(round(zeile.left() / f) + x, round(zeile.top() / f) + y, breite, hoehe)
            tut = IDLE if _breite(klein, feld) in _IDLING else None
        liste.append(Seen(w, tut, name))
    return liste


def _png(bild: QImage) -> str:
    puffer = QBuffer()
    puffer.open(QIODevice.OpenModeFlag.WriteOnly)
    bild.scaledToHeight(34, Qt.TransformationMode.SmoothTransformation).convertToFormat(
        QImage.Format.Format_Grayscale8).save(puffer, "PNG")
    return bytes(puffer.data().toBase64()).decode("ascii")


# --- Datei --------------------------------------------------------------------- #

def crew_path() -> Path:
    """Als Funktion, damit die Testfixture greift."""
    return config.APP_DATA_DIR / "kingsmarch-workers.json"


def _lesen() -> dict[str, Any] | None:
    """``None``, wenn die Datei da ist, aber nicht zu lesen: Dann darf sie auch
    niemand überschreiben."""
    try:
        roh = json.loads(crew_path().read_text(encoding="utf-8"))
        return roh if isinstance(roh, dict) else None
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log.exception("Kingsmarch: eigene Arbeiter nicht gelesen")
        return None


def _arbeiter(roh: dict[str, Any], liga: str) -> tuple[int | None, list[Worker]]:
    eintrag = roh.get(liga) or {}
    return eintrag.get("total"), [
        Worker(tuple(Skill(str(job), int(rang)) for job, rang in d["skills"]), int(d["wage"]),
               str(d["works"]), datetime.fromisoformat(d["seen"]), str(d["name"]),
               bool(d["gone"]), int(d["number"])) for d in eintrag.get("workers", [])]


def leagues() -> list[str]:
    return list(_lesen() or {})


def load(liga: str) -> Crew:
    try:
        total, alle = _arbeiter(_lesen() or {}, liga)
    except (KeyError, TypeError, ValueError):
        log.exception("Kingsmarch: eigene Arbeiter von %s nicht gelesen", liga)
        return Crew(None, ())
    return Crew(total, tuple(w for w in alle if not w.gone))


def add(liga: str, gesehen: Iterable[Seen], total: int | None,
        jetzt: datetime | None = None) -> bool:
    """Eintragen, was auf einem Bild stand. ``False``, wenn nichts gespeichert
    werden konnte."""
    jetzt, roh = jetzt or datetime.now(), _lesen()
    if roh is None:
        return False
    try:
        alt, liste = _arbeiter(roh, liga)
    except (KeyError, TypeError, ValueError):
        log.exception("Kingsmarch: eigene Arbeiter von %s nicht gelesen", liga)
        return False
    alle = {(w.skills, w.wage, w.number): w for w in liste}
    gleiche: Counter[tuple] = Counter()
    for s in gesehen:
        art = (s.recruit.skills, s.recruit.wage)
        schluessel = (*art, gleiche[art])
        gleiche[art] += 1
        vorher = alle.get(schluessel)
        alle[schluessel] = Worker(
            *art, s.works if s.works is not None else vorher.works if vorher else "", jetzt,
            vorher.name if vorher else _png(s.name), False, schluessel[2])
    total = alt if total is None else total
    neueste = sorted(alle.values(), key=lambda w: w.seen, reverse=True)
    if total and len(neueste) > total and neueste[0].seen - neueste[total - 1].seen <= SCAN:
        neueste[total:] = [w._replace(gone=True) for w in neueste[total:]]
    roh[liga] = {"total": total, "workers": [
        {**w._asdict(), "skills": [list(s) for s in w.skills],
         "seen": w.seen.isoformat(timespec="seconds")} for w in neueste]}
    try:
        crew_path().parent.mkdir(parents=True, exist_ok=True)
        write_json(crew_path(), roh)
    except OSError:
        log.exception("Kingsmarch: eigene Arbeiter nicht gespeichert")
        return False
    return True
