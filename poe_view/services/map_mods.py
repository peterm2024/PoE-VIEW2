"""Die Mods einer Karte vom Bildschirm lesen und je Durchgang aufheben.

Peter, 2026-12-28: "Wenn wir den Go-Button klicken holen wir ja einen
Screenshot oder? Wenn die Map dann die Infos rechts oben anzeigt, können
wir das zur Zone-Info hinzufügen." Bis dahin schickte der Klick nur
``/kills``; jetzt macht er vorher EIN Bild. Client.txt und Schnittstelle
nennen die Mods einer laufenden Karte nicht.

**Woran die Zeilen zu erkennen sind** (gemessen an Peters Bild, 2560×1440,
auch auf 1080 und 2160 Zeilen umgerechnet): Sie enden 7 bis 9 Pixel vor
dem rechten Rand und folgen einander im Abstand von 27. Sonst endet dort
nichts: Die Gebietsinfo darüber endet bei 21, Schilder von Items bei 0, 4
und 11. Anker ist eine der Zeilen mit Quantity, Rarity, Pack size oder
Atlas Drops; von ihr aus geht es nach oben und unten weiter, bis der
Abstand nicht mehr passt.

**Auch eine weiße Karte zeigt eine Zeile** (Peters Bild, 2026-12-28): den
Quantity-Bonus des Atlas, 1 % je vier erfüllte Bonusziele. Wer also schon
vier hat und nichts liest, hat die Übersichtskarte zu (§go_button).

Die Texterkennung liest erst bei doppelter Größe alles richtig: In
Originalgröße wurde aus "12% increased" einmal "M2WlNCREASED".

Nur der englische Client. Regeln fürs Bildschirmlesen: §text_recognition.
"""

from __future__ import annotations

import difflib
import functools
import json
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage

from poe_view.services import account_files
from poe_view.services.atomic_json import write_json
from poe_view.services.text_recognition import Recognizer, Word, recognize, scaled

log = logging.getLogger(__name__)

# Alle Maße in Pixeln eines 1440 Zeilen hohen Spielfensters.
_HOEHE = 1440
_VERGROESSERT = 2
_RAND_VON, _RAND_BIS = 5.5, 10.0
_ABSTAND = 27
_ABSTAND_SPIEL = 6
# Weiter auseinander stehen zwei Wörter einer Zeile nie (gemessen: 8).
# Dahinter beginnt etwas anderes, etwa ein Item-Schild neben der Tafel.
_WORTLUECKE = 24
_ANKER = re.compile(r"INCREASED (QUANTITY OF ITEMS|RARITY OF ITEMS|PACK SIZE|ATLAS DROPS)",
                    re.IGNORECASE)


def area(breite: int, hoehe: int) -> QRect:
    """Der Teil des Spielfensters, in dem die Mods stehen: rechts oben."""
    b = min(breite, round(hoehe * 0.7))
    return QRect(breite - b, 0, b, round(hoehe * 0.75))


def read(bild: QImage, hoehe: int, erkennen: Recognizer = recognize) -> list[str]:
    """Die Mods auf dem Ausschnitt ``area`` eines ``hoehe`` Zeilen hohen
    Spielfensters, von oben nach unten. Leer, wenn keine zu sehen sind
    (Übersichtskarte zu)."""
    faktor = _VERGROESSERT * _HOEHE / hoehe
    worte = [Word(w.text, *(wert / _VERGROESSERT for wert in w[1:]))
             for w in erkennen(scaled(bild, faktor))]
    return lines(worte, bild.width() * _HOEHE / hoehe)


def lines(worte: list[Word], breite: float) -> list[str]:
    """``read`` ohne Texterkennung: Wörter in Maßen von 1440 Zeilen."""
    zeilen = [z for z in map(_from_the_right, _rows(worte))
              if _RAND_VON <= breite - (z[-1].x + z[-1].w) <= _RAND_BIS]
    mitte = [_mitte(z) for z in zeilen]
    texte = [" ".join(w.text for w in z) for z in zeilen]
    anker = next((i for i, t in enumerate(texte) if _ANKER.search(t)), None)
    if anker is None:
        return []
    von = bis = anker
    while von > 0 and _next(mitte[von - 1], mitte[von]):
        von -= 1
    while bis + 1 < len(zeilen) and _next(mitte[bis], mitte[bis + 1]):
        bis += 1
    # Das Spiel setzt Kapitälchen, die Erkennung liefert Großbuchstaben.
    return [t.capitalize() for t in texte[von:bis + 1]]


def _next(oben: float, unten: float) -> bool:
    return abs(unten - oben - _ABSTAND) <= _ABSTAND_SPIEL


def _mitte(zeile: list[Word]) -> float:
    return sum(w.y + w.h / 2 for w in zeile) / len(zeile)


def _rows(worte: list[Word]) -> list[list[Word]]:
    zeilen: list[list[Word]] = []
    for wort in sorted(worte, key=lambda w: w.y + w.h / 2):
        if zeilen and wort.y + wort.h / 2 - _mitte(zeilen[-1]) < _ABSTAND / 3:
            zeilen[-1].append(wort)
        else:
            zeilen.append([wort])
    return zeilen


def _from_the_right(zeile: list[Word]) -> list[Word]:
    """Von rechts so weit, wie die Wörter zusammenhängen."""
    zeile = sorted(zeile, key=lambda w: w.x, reverse=True)
    teil = [zeile[0]]
    for wort in zeile[1:]:
        if teil[-1].x - (wort.x + wort.w) > _WORTLUECKE:
            break
        teil.append(wort)
    return teil[::-1]


# --- Aufheben --------------------------------------------------------------- #

@dataclass
class Reading:
    """Die Mods EINES Durchgangs. ``seed`` ist der der Instanz: Wer per
    Portal zurückkommt, ist noch in derselben Karte."""

    at: str
    area_id: str
    zone: str
    level: int
    seed: str
    league: str
    mods: list[str] = field(default_factory=list)


def path(account_name: str) -> Path:
    """Funktion statt Konstante (CLAUDE.md, "Tests")."""
    return account_files.path("map-mods", account_name)


def load(datei: Path) -> list[Reading] | None:
    """``None``, wenn die Datei da, aber nicht zu lesen ist — dann darf sie
    auch niemand überschreiben. Ein kaputter Eintrag kostet nur sich selbst."""
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
        eintraege = roh["maps"]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        log.warning("Karten-Mods: %s nicht lesbar", datei.name)
        return None
    gelesen = []
    for e in eintraege if isinstance(eintraege, list) else []:
        try:
            datetime.fromisoformat(e["at"])
            gelesen.append(Reading(e["at"], str(e["area_id"]), str(e["zone"]),
                                   int(e["level"]), str(e["seed"]), str(e["league"]),
                                   [str(m) for m in e["mods"]]))
        except (TypeError, ValueError, KeyError):
            continue
    return gelesen


def remember(datei: Path, neu: Reading) -> bool:
    """Eine Ablesung aufheben. Dieselbe Karte ein zweites Mal gelesen
    ersetzt die erste, außer es kam weniger heraus (etwas lag davor)."""
    alle = load(datei)
    if alle is None:
        return False
    for i, alt in enumerate(alle):
        if neu.seed and (alt.area_id, alt.seed) == (neu.area_id, neu.seed):
            if len(neu.mods) >= len(alt.mods):
                alle[i] = neu
            break
    else:
        alle.append(neu)
    datei.parent.mkdir(parents=True, exist_ok=True)
    write_json(datei, {"version": 1, "maps": [asdict(r) for r in alle]})
    return True


# --- Einrasten auf die Mods, die es gibt -------------------------------------- #

# Peter, 2026-12-31: "Der Mod-Fundus der Karten ist ja ein riesiger Pool ...
# Das sollte doch die Erkennung erleichtern." Von 88 verschiedenen Zeilen aus
# 28 Karten standen 71 genau so im Vorrat (787 Zeilen aus RePoE). Die
# verlesenen lagen bei 0,927 bis 0,986 Ähnlichkeit und mindestens 0,054 vor
# dem Zweitbesten; zwei verschiedene Mods kommen sich bis 0,919 nah
# (Solaris/Lunaris fanatics).
_AEHNLICH = 0.92
_VORSPRUNG = 0.03

# Steht auf der Karte zwischen den Mods, ist aber keiner.
_KEIN_MOD = ("Area is Corrupted",)

_SPANNE = re.compile(r"\([-+]?[\d.]+[-–][-+]?[\d.]+\)|\d+(?:\.\d+)?")
_ZAHL = re.compile(r"\d+(?:\.\d+)?")
# Ein Wort mit Ziffern, das nicht nur eine Zahl ist ("1O%"): verlesen.
_SAUBER = re.compile(r"[-+]?\d+(?:\.\d+)?%?,?")


def _schluessel(zeile: str) -> str:
    return " ".join(_SPANNE.sub("#", zeile).replace("+", "").lower().split())


class Pool:
    """Die Zeilen, die auf einer Karte stehen können. ``snap`` macht aus
    "Players are cursed wrrh enfeeble" wieder den echten Mod; die Zahl bleibt
    die gelesene, und eine nicht sicher gelesene wird "?". Was der Vorrat
    nicht oder nicht eindeutig kennt, bleibt, wie es gelesen wurde."""

    def __init__(self, texte: tuple[str, ...] = ()) -> None:
        self._vorlagen = {_schluessel(t): _SPANNE.sub("#", t) for t in texte}
        if self._vorlagen:
            self._vorlagen |= {_schluessel(t): t for t in _KEIN_MOD}
        self._fertig: dict[str, str] = {}

    def snap(self, zeile: str) -> str:
        if zeile not in self._fertig:
            vorlage = self._vorlage(_schluessel(zeile))
            self._fertig[zeile] = zeile if vorlage is None else _fill(vorlage, zeile)
        return self._fertig[zeile]

    def _vorlage(self, schluessel: str) -> str | None:
        genau = self._vorlagen.get(schluessel)
        if genau is not None:
            return genau
        nah = difflib.get_close_matches(schluessel, self._vorlagen, n=2, cutoff=_AEHNLICH)
        if not nah:
            return None
        werte = [difflib.SequenceMatcher(None, k, schluessel).ratio() for k in nah]
        if len(nah) > 1 and werte[0] - werte[1] < _VORSPRUNG:
            return None
        return self._vorlagen[nah[0]]


@functools.lru_cache(maxsize=2)
def pool(texte: tuple[str, ...]) -> Pool:
    """Ein Vorrat je Stand des Mod-Wissens (§mod_knowledge.Knowledge)."""
    return Pool(texte)


def _fill(vorlage: str, zeile: str) -> str:
    zahlen = _ZAHL.findall(zeile)
    if (len(zahlen) != vorlage.count("#")
            or any(not _SAUBER.fullmatch(w) for w in zeile.split() if re.search(r"\d", w))):
        return vorlage.replace("#", "?")
    werte = iter(zahlen)
    return re.sub("#", lambda _m: next(werte), vorlage)


# --- Was die Karte bringt ------------------------------------------------------- #

BONUS = ("Quantity", "Rarity", "Pack size", "Atlas drops")
_BONUS = tuple(re.compile(rf"(?:([\d.]+|\?)% )?increased {text}", re.IGNORECASE) for text in (
    "quantity of items found in this area", "rarity of items found in this area",
    "pack size", "atlas drops in this area"))


def split(mods: list[str]) -> tuple[list[float | None], list[str]]:
    """Die vier Boni in der Folge von ``BONUS`` (``None``: nicht dabei oder
    ohne lesbare Zahl) und die übrigen Mods."""
    boni: list[float | None] = [None] * len(_BONUS)
    rest = []
    for mod in mods:
        for i, muster in enumerate(_BONUS):
            treffer = muster.fullmatch(mod)
            if treffer:
                zahl = treffer.group(1)
                boni[i] = float(zahl) if zahl and zahl != "?" else None
                break
        else:
            rest.append(mod)
    return boni, rest
