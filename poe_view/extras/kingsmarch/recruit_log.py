"""Welche Arbeiter Raulf schon angeboten hat, und was sie wert sind (§4.84).

Eine Tabelle üblicher Löhne gibt es nirgends (poewiki.net, poedb.tw und
die gängigen Anleitungen, 2026-12-27), und sie schwanken je Beruf stark.
Der Maßstab wächst deshalb aus den eigenen Ablesungen: Jeder gelesene
Arbeiter wird einmal gemerkt, und ein neuer wird mit denen verglichen,
die denselben Beruf haben.

Verglichen wird der Lohn für gleich viel Arbeit (``recruits.work_price``),
nicht der Lohn selbst: Rang II kostet mehr, schafft aber auch mehr.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Mapping
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import NamedTuple

from poe_view.extras.api import data_dir
from poe_view.extras.kingsmarch.recruits import Recruit, Skill, work_price

log = logging.getLogger(__name__)

MIN_SEEN = 5            # vorher gibt es kein Urteil, nur die Zahl
GOOD_SHARE = 0.75       # billiger als so viele: grün


def log_path() -> Path:
    """Als Funktion, damit die Testfixture greift. Neben, nicht in ``cache``:
    Was Raulf einmal angeboten hat, kommt nicht wieder."""
    return data_dir() / "kingsmarch-recruits.jsonl"


def _schluessel(liga: str, r: Recruit) -> tuple:
    return liga, r.skills, r.cost, r.wage


def load() -> list[tuple[str, Recruit]]:
    """(Liga, Arbeiter), in der Reihenfolge der Ablesung."""
    try:
        zeilen = log_path().read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    except OSError:
        log.exception("Kingsmarch: Arbeiter nicht gelesen")
        return []
    liste = []
    for zeile in zeilen:
        try:
            d = json.loads(zeile)
            liste.append((str(d["league"]), Recruit(
                0, tuple(Skill(str(job), int(rang)) for job, rang in d["skills"]),
                d["cost"], int(d["wage"]))))
        except (ValueError, KeyError, TypeError):
            continue                    # eine beschädigte Zeile kostet nur sich selbst
    return liste


def add(liga: str, recruits: Iterable[Recruit]) -> int:
    """Die vollständig gelesenen merken, jeden einmal: Dieselbe Liste noch
    einmal zu lesen, darf den Vergleich nicht verschieben. Die eigenen nicht,
    sie standen vor dem Anheuern in Raulfs Liste."""
    bekannt = {_schluessel(ligename, r) for ligename, r in load()}
    neu = []
    for r in recruits:
        if not r.own and r.complete and r.skills and _schluessel(liga, r) not in bekannt:
            bekannt.add(_schluessel(liga, r))
            neu.append(json.dumps({
                "at": f"{datetime.now():%Y-%m-%dT%H:%M:%S}", "league": liga,
                "skills": [list(s) for s in r.skills], "cost": r.cost, "wage": r.wage}))
    if neu:
        try:
            log_path().parent.mkdir(parents=True, exist_ok=True)
            with log_path().open("a", encoding="utf-8", newline="\n") as datei:
                datei.write("\n".join(neu) + "\n")
        except OSError:
            log.exception("Kingsmarch: Arbeiter nicht gespeichert")
            return 0
    return len(neu)


def prices(seen: Iterable[Recruit], job: str) -> list[float]:
    """Der Lohn je Arbeitsstunde aller, die den Beruf haben, billigste zuerst."""
    return sorted(work_price(r.wage, s.rank) for r in seen for s in r.skills
                  if s.job == job and r.wage is not None and s.rank)


class Verdict(NamedTuple):
    skill: Skill
    price: float                # Gold je Arbeitsstunde
    seen: int                   # so viele andere mit diesem Beruf
    cheaper_than: int           # davon teurer als dieser
    usual: float | None         # Mitte der anderen

    @property
    def share(self) -> float | None:
        return self.cheaper_than / self.seen if self.seen >= MIN_SEEN else None

    @property
    def good(self) -> bool:
        return self.share is not None and self.share >= GOOD_SHARE


def judge(recruit: Recruit, seen: Iterable[Recruit],
          wanted: Mapping[str, int]) -> Verdict | None:
    """Wofür sich der Arbeiter am ehesten lohnt. ``wanted``: Beruf → Mindestrang,
    was fehlt, wird nicht gesucht. ``None``, wenn nichts davon passt oder der
    Lohn nicht zu lesen war. Jeder Arbeiter tut immer nur eins, deshalb
    zählt der beste Beruf, nicht die Summe."""
    if recruit.wage is None:
        return None
    # Ohne die Kosten: Bei einem eigenen Arbeiter stehen sie nicht mehr da.
    andere = [r for r in seen if (r.skills, r.wage) != (recruit.skills, recruit.wage)]
    urteile = []
    for s in recruit.skills:
        if not s.job or not s.rank or s.rank < wanted.get(s.job, 9):
            continue
        preis = work_price(recruit.wage, s.rank)
        liste = prices(andere, s.job)
        urteile.append(Verdict(s, preis, len(liste), sum(p > preis for p in liste),
                               median(liste) if liste else None))
    # Ohne genug andere entscheidet der höhere Rang, bei gleichem der Beruf,
    # der sonst am ehesten so viel kostet: 907 je Stunde für Shipping I und
    # Mapping I ist der Lohn fürs Mapping.
    return max(urteile, key=lambda u: (u.share if u.share is not None else -1, u.skill.rank,
                                       (u.usual or 0) / max(u.price, 1)), default=None)
