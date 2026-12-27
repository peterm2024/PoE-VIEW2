"""Wen arbeiten lassen, wen nicht: der Vergleich unter den eigenen (§4.86).

Peter, 2026-12-27: "Für mich ist nur von Interesse, so wenig Gold wie möglich
auszugeben um den maximalen Ertrag zu bekommen, zumal die Arbeiter mehr Idle
sind als arbeiten". Wie lange etwas dauert, zählt also nicht, und wer nichts
tut, kostet nichts. Dann soll immer der arbeiten, bei dem dieselbe Arbeit am
wenigsten Gold kostet; eine feste Grenze braucht es nicht.

Beim Schürfen, Schmelzen, Ernten und Entzaubern macht der Rang nur schneller,
verglichen wird der Lohn für gleich viel Arbeit. Beim Segeln und Kartenlaufen
senkt er das Risiko: Da zählt der Lohn selbst, und nur gegen Arbeiter mit
mindestens demselben Rang.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

from poe_view.extras.kingsmarch.crew import Worker
from poe_view.extras.kingsmarch.recruits import RANKS, WORK, Recruit, Skill, work_price

RISK = ("Shipping", "Mapping")
# Ein Schiff braucht mehrere, da ist auch der Drittbilligste nicht überflüssig.
_CREW = "Shipping"
IDLE_FROM = 15          # Prozent: so viel billiger muss ein anderer sein
PAYBACK_HOURS = 24      # so schnell sollen die Kosten fürs Anheuern wieder drin sein


class Place(NamedTuple):
    position: int               # 1 = der billigste
    cheaper: float              # um so viel ist der billigste andere billiger, 0 bis 1
    best: Worker | None         # dieser andere, ``None`` = keiner ist billiger


def _price(skill: Skill, wage: int) -> float:
    return wage if skill.job in RISK else work_price(wage, skill.rank)


def _able(skill: Skill, workers: Iterable[Worker]) -> list[tuple[float, Worker]]:
    """Wer dasselbe kann, mit seinem Preis, billigste zuerst."""
    return sorted(((_price(s, w.wage), w) for w in workers for s in w.skills
                   if s.job == skill.job and (s.job not in RISK or s.rank >= skill.rank)),
                  key=lambda paar: paar[0])


def place(recruit: Recruit, skill: Skill, workers: Iterable[Worker]) -> Place:
    """Er selbst darf unter den ``workers`` sein: Es zählt nur, wer billiger ist."""
    billiger, preis = _able(skill, workers), _price(skill, recruit.wage)
    billiger = [paar for paar in billiger if paar[0] < preis]
    if not billiger:
        return Place(1, 0.0, None)
    return Place(1 + len(billiger), 1 - billiger[0][0] / preis, billiger[0][1])


def saving(recruit: Recruit, skill: Skill, workers: Iterable[Worker]) -> tuple[float, Worker] | None:
    """So viel Gold spart jede Stunde, die der Neue statt des billigsten eigenen
    arbeitet, für dieselbe Menge. ``None``: Das kann noch keiner."""
    eigene = _able(skill, workers)
    if not eigene:
        return None
    preis, bester = eigene[0]
    menge = 1.0 if skill.job in RISK else WORK[skill.rank - 1]
    return preis * menge - recruit.wage, bester


def riskier(skill: Skill, bester: Worker) -> bool:
    """Ob der eigene in einem gefährlichen Beruf den höheren Rang hat."""
    return skill.job in RISK and any(s.job == skill.job and s.rank > skill.rank
                                     for s in bester.skills)


def _ordinal(zahl: int) -> str:
    endung = "th" if zahl % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(zahl % 10, "th")
    return "first" if zahl == 1 else f"{zahl}{endung}"


def advise(skill: Skill, platz: Place, idle_from: int, kurz: bool = False) -> tuple[str, bool]:
    """Text, und ob er arbeiten soll. Statt des Namens steht der Lohn des
    Billigeren da, Namen liest das Programm nicht. ``kurz`` für die schmalen
    Schilder über der eigenen Liste bei Raulf."""
    if platz.best is None:
        return "use first" + (f" at rank {RANKS[skill.rank - 1]}" if skill.job in RISK else ""), True
    prozent = round(platz.cheaper * 100)            # gemessen wird, was dasteht
    gut = prozent < idle_from
    was = (f"use {_ordinal(platz.position)}" if gut or skill.job == _CREW else "leave idle")
    return (f"{was} (best \N{MINUS SIGN}{prozent}%)" if kurz else
            f"{was}, {platz.best.wage:,}/h is {prozent}% cheaper"), gut
