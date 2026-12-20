"""Welche Delve-Tiefe sich für einen Charakter lohnt.

Peter, 2026-12-20: "In erster Linie zählt momentan für mich die optimale
Tiefe fürs Delven herauszufinden, d.h. leichte Gegner (keine Tode und
schneller Progress) bei vielen XP."

Gerechnet wird **XP je Monster nach der Level-Strafe, geteilt durch sein
Leben**: Beides wächst mit der Tiefe, und die Strafe für zu leichte Gegner
verschwindet dabei. Zu flach frisst sie die XP, zu tief werden die Monster
schneller zäher als wertvoller. Dazwischen liegt ein breiter, flacher
Gipfel; als guter Bereich gilt alles ab ``GOOD`` seines Werts.

Was NICHT darin steckt: wie viele Monster ein Knoten hat, welcher Boss
wartet, ob der Charakter den Schaden aushält. Deshalb steht daneben, was die
eigenen Knoten gebracht haben (§delve_window).

Quelle: poewiki.net, Cargo-Tabellen ``delve_level_scaling`` und
``monster_base_stats`` (abgerufen 2026-12-20). Die Tiefen stimmen mit Peters
Ablesungen überein (62 = Monsterlevel 74, 65 = 75, 71 = 76).
"""

from __future__ import annotations

from bisect import bisect_right
from functools import lru_cache

from poe_view.services.experience import experience_multiplier

_MIN_LEVEL = 34
# Erste Tiefe je Monsterlevel, 34 bis 83. Ab 145 bleibt er stehen, und die
# Monster bekommen nur noch mehr Leben: tiefer lohnt sich für XP nie.
_FIRST_DEPTH = (
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25,
    26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 39, 43, 47, 51, 55, 59, 64, 69, 74, 81, 90, 101, 114,
    129, 145)
MAX_DEPTH = _FIRST_DEPTH[-1]
# Grundwerte eines Monsters je Level, 34 bis 83.
_EXPERIENCE = (
    2386, 2543, 2705, 2873, 3045, 3227, 3407, 3597, 3796, 3993, 4203, 4415, 4634, 4854, 5086,
    5318, 5561, 5808, 6064, 6324, 6585, 6859, 7134, 7413, 7703, 7996, 8265, 8525, 8781, 9032,
    9283, 9532, 9773, 10014, 10255, 10487, 10720, 10949, 11170, 11388, 11601, 11804, 12004,
    12192, 12377, 12549, 12712, 12863, 13006, 13132)
_LIFE = (
    630, 678, 730, 785, 843, 905, 972, 1042, 1118, 1198, 1284, 1375, 1472, 1575, 1685, 1802,
    1927, 2059, 2200, 2350, 2509, 2678, 2858, 3050, 3253, 3469, 3698, 3942, 4201, 4476, 4768,
    5078, 5407, 5756, 6127, 6520, 6937, 7380, 7850, 8348, 8876, 9436, 10030, 10660, 11328,
    12036, 12787, 13582, 14425, 15319)
# Grundpreis eines Knotens in Sulphite: ab dieser Tiefe dieser Preis. Längere
# Wege kosten mehr (gesehen: 412 statt 217 auf Tiefe 60).
_BASE_COST = (
    (1, 21), (5, 27), (12, 31), (17, 39), (22, 45), (28, 53), (33, 61), (35, 77), (41, 112),
    (47, 147), (53, 182), (59, 217), (65, 253), (74, 288), (83, 323), (92, 358), (101, 393),
    (110, 429), (122, 482), (134, 536), (146, 589), (159, 643), (171, 697))
GOOD = 0.97


def monster_level(depth: int) -> int:
    """Der Monsterlevel einer Tiefe; 0 ist die Basis."""
    return _MIN_LEVEL + max(0, bisect_right(_FIRST_DEPTH, depth) - 1)


def depth_range(level: int) -> tuple[int, int] | None:
    """Die Tiefen mit diesem Monsterlevel. Beim letzten gibt es kein Ende,
    er bekommt nur seinen Anfang."""
    i = level - _MIN_LEVEL
    if not 0 <= i < len(_FIRST_DEPTH):
        return None
    ende = _FIRST_DEPTH[i + 1] - 1 if i + 1 < len(_FIRST_DEPTH) else _FIRST_DEPTH[i]
    return _FIRST_DEPTH[i], ende


def base_cost(depth: int) -> int:
    """Was ein Knoten in dieser Tiefe mindestens kostet, 0 in der Basis."""
    i = bisect_right(_BASE_COST, (depth, 10**9)) - 1
    return _BASE_COST[i][1] if i >= 0 else 0


def worth(character_level: int, level: int) -> float:
    """XP je Monsterleben, nur im Vergleich zweier Monsterlevel sinnvoll."""
    i = level - _MIN_LEVEL
    return _EXPERIENCE[i] * experience_multiplier(character_level, level) / _LIFE[i]


@lru_cache(maxsize=128)
def shares(character_level: int) -> dict[int, float]:
    """Monsterlevel → Wert im Verhältnis zum besten (1.0), leer bei
    unbekanntem Charakterlevel."""
    if character_level <= 0:
        return {}
    werte = {lv: worth(character_level, lv)
             for lv in range(_MIN_LEVEL, _MIN_LEVEL + len(_FIRST_DEPTH))}
    bester = max(werte.values())
    return {lv: wert / bester for lv, wert in werte.items()}


def best_range(character_level: int) -> tuple[int, int] | None:
    """Von welcher bis zu welcher Tiefe sich Delve für diesen Charakter
    lohnt, ``None`` bei unbekanntem Level."""
    gut = [lv for lv, anteil in shares(character_level).items() if anteil >= GOOD]
    if not gut:
        return None
    return depth_range(gut[0])[0], depth_range(gut[-1])[1]
