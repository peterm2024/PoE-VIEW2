"""Erzeugt ``poe_view/extras/kingsmarch/worker_patterns.py``: Berufssymbole
und Ränge aus Raulfs Recruitment-Fenster als kleine Zahlenraster (§4.84).

Aufruf: python tools/make_worker_patterns.py [ORDNER]

ORDNER (Vorgabe ``temp/kingsmarch``, nicht im Repo) enthält die
Bildschirmfotos. Welche Symbole darauf stehen, steht unten in ``BILDER``;
ein neues Bild wird dort eingetragen. Ein Teilbild braucht seine Lage im
ganzen Fenster.

Rang V braucht keine Vorlage, ihn verrät der Ring um das Symbol.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter  # noqa: E402

ZIEL = ROOT / "poe_view" / "extras" / "kingsmarch" / "worker_patterns.py"
MI, SM, FA, SH, DI, MA = "Mining", "Smelting", "Farming", "Shipping", "Disenchanting", "Mapping"
# Der Hammer ist Smelting, das runde Symbol Mapping (die Map-Device): Sebire
# Burgh, Hammer IV, stand am 2026-12-27 am Schmelzofen.
_BURGH = ((SM, 4), (SH, 2), (MI, 2))
_GULSETH = ((MA, 2), (DI, 1))
_INGRAMS = ((FA, 1), (MI, 1))
_ROSHOLT = ((SH, 1), (FA, 1), (MA, 1))
LINKS = 605             # Rand der Liste auf allen
# Datei: (Lage im ganzen Fenster, je Zeile (Berufe, Kosten, Lohn))
BILDER = {
    "2026-12-27-recruitment-vollbild.png": ((0, 0), (
        (_BURGH, 3842, 840), (_GULSETH, 2490, 1310), (((FA, 1),), 504, 73),
        (_INGRAMS, 662, 127), (_ROSHOLT, 2412, 907))),
    "2026-12-21-77.png": ((479, 0), (
        (((MA, 2),), 3037, 995), (((MI, 2), (FA, 1), (SM, 1)), 2108, 380),
        (((MI, 1), (SM, 1), (SH, 1)), 1335, 384))),
    "2026-12-21-78.png": ((500, 119), (
        (_BURGH, 3842, 840), (_GULSETH, 2490, 1310), (((MI, 1),), 347, 102),
        (((FA, 1),), 504, 73), (_INGRAMS, 662, 127), (_ROSHOLT, 2412, 907))),
    "2026-12-27-liste-1.png": ((593, 378), (
        (((SH, 4), (MI, 2), (SM, 1), (FA, 1)), 1891, 271),
        (((SM, 3), (SH, 2), (MI, 1)), 2905, 779), (((FA, 2), (DI, 2), (SM, 1)), 2182, 380),
        (((SH, 2), (MA, 1), (MI, 1)), 1746, 701), (((MA, 1), (SH, 1)), 2105, 968),
        (((MI, 1), (DI, 1)), 1232, 229))),
    "2026-12-27-liste-2.png": ((593, 378), (
        (((MI, 5), (SH, 3)), 1667, 366), (((FA, 4),), 1730, 319),
        (((SH, 4), (FA, 3)), 1816, 417), (((SM, 4),), 4921, 942),
        (((SH, 3),), 1229, 254), (((SM, 3),), 3485, 574))),
}
# Eigene Arbeiter, rechts im selben Fenster: ohne Kosten
EIGENE_LINKS = 1361
EIGENE = {
    "2026-12-27-eigene-1.png": (
        (((MI, 5), (SH, 3)), 366), (((SH, 5), (SM, 4), (MI, 4)), 957), (((FA, 4),), 319),
        (((SH, 4), (FA, 3)), 417), (((MA, 4), (FA, 3)), 2322), (((MA, 4),), 1789),
        (((SM, 4), (MI, 1)), 835)),
    "2026-12-27-eigene-2.png": (
        (((SH, 3),), 288), (((SM, 3), (FA, 1)), 581), (((SM, 3), (FA, 2), (SH, 1), (MI, 1)), 592),
        (((MA, 1),), 868), (((FA, 1),), 117), (((SH, 1), (MI, 1), (FA, 1)), 111),
        (((MI, 1),), 91)),
}
# Das Workers-Fenster einer Station: Beruf (Schiffe haben Eigennamen, davon
# gibt es keine Vorlage), die verfügbaren Arbeiter, die von hier. Daraus kommt
# nur das erste Wort des Titels.
_EMELIE, _KATHERINE = (((SH, 5), (SM, 4), (MI, 4)), 957), (((SH, 4), (FA, 3)), 417)
_ADAM, _DAVID = (((MI, 5), (SH, 3)), 366), (((SH, 4), (DI, 1)), 284)
_BRUNHILDA, _BARNABY = (((SH, 3),), 254), (((FA, 4),), 319)
_LISANNE, _ARJAN = (((SM, 4), (MI, 1)), 835), (((SM, 3), (FA, 1)), 581)
_STEFAAN, _LANTUUARA = (((SM, 3), (FA, 2), (SH, 1), (MI, 1)), 592), (((MA, 1),), 868)
_GOSCELIN, _ESILE = (((SH, 1), (MI, 1), (FA, 1)), 111), (((MA, 4), (FA, 3)), 2322)
STATIONEN = {
    "2026-12-21-80.png": (MI, (), ((((MI, 1),), 102),)),
    "2026-12-27-einsatz-schiff.png": (
        SH, (_EMELIE, _KATHERINE, _DAVID, _ADAM, _BRUNHILDA, (((SH, 3),), 288)), ()),
    "2026-12-27-einsatz-schmelze.png": (
        SM, (_EMELIE, _LISANNE, _ARJAN, _STEFAAN, _ADAM, _BARNABY), ((_BURGH, 840),)),
    "2026-12-27-einsatz-entzaubern.png": (
        DI, (_DAVID, _ADAM, _BARNABY, _KATHERINE, _BRUNHILDA, _LANTUUARA), ()),
    "2026-12-27-einsatz-mine.png": (
        MI, (_ADAM, _EMELIE, _LISANNE, _GOSCELIN, (((MI, 1),), 91), _STEFAAN),
        ((((MI, 1),), 102),)),
    "2026-12-27-einsatz-feld.png": (
        FA, (_KATHERINE, _ESILE, _STEFAAN, (((FA, 1),), 117), _GOSCELIN, _ARJAN), (_BARNABY,)),
    "2026-12-27-einsatz-karte.png": (
        MA, ((((MA, 4),), 1789), _LANTUUARA, _ADAM, _KATHERINE, _BRUNHILDA, _EMELIE), (_ESILE,)),
    "2026-12-27-einsatz-dannig.png": (
        SM, (), ((_BURGH, 840), _EMELIE, _LISANNE, _ARJAN, _STEFAAN)),
}
# Welches Erz (``output.ORES``) im Titel steht, und das im Auswahlfeld welcher
# Karte. Amber und Bismuth fehlen noch.
ERZ_TITEL = {"2026-12-27-einsatz-dannig.png": 0, "2026-12-27-einsatz-schmelze.png": 4}
ERZ_NAMEN = ("2026-12-27-einsatz-dannig.png", {0: 0, 3: 1, 4: 4})


def whole_window(pfad: Path, lage: tuple[int, int]) -> QImage:
    """Das Bild an seiner Stelle in einem 2560x1440-Fenster."""
    ganz = QImage(2560, 1440, QImage.Format.Format_RGB32)
    ganz.fill(QColor("black"))
    maler = QPainter(ganz)
    maler.drawImage(*lage, QImage(str(pfad)))
    maler.end()
    return ganz


def _mittel(listen: list[list[float]]) -> list[float]:
    return [sum(w) / len(w) for w in zip(*listen)]


def main() -> int:
    QGuiApplication.instance() or QGuiApplication([])
    ordner = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "temp" / "kingsmarch"
    if not ZIEL.exists():
        ZIEL.write_text("JOB_PATTERNS = {}\nRANK_PATTERNS = {}\nSTATION_PATTERNS = {}\n"
                        "ORE_TITLE_PATTERNS = {}\nORE_NAME_PATTERNS = {}\n", encoding="utf-8")
    from poe_view.extras.kingsmarch import recruits as r
    from poe_view.extras.kingsmarch import workers
    berufe: dict[str, list[list[float]]] = {}
    raenge: dict[int, list[list[float]]] = {}
    quellen = [(name, lage, LINKS, [z[0] for z in zeilen])
               for name, (lage, zeilen) in BILDER.items()]
    quellen += [(name, (0, 0), EIGENE_LINKS, [z[0] for z in zeilen])
                for name, zeilen in EIGENE.items()]
    for name, lage, links, zeilen in quellen:
        g = r._Grau(whole_window(ordner / name, lage))
        for nummer, skills in enumerate(zeilen):
            for i, (job, rang) in enumerate(skills):
                x, y = links + r._SYMBOL_X + round(i * r._SYMBOL), r._oben(nummer)
                berufe.setdefault(job, []).append(r.job_vector(g, x, y))
                if rang < 5:
                    raenge.setdefault(rang, []).append(r.rank_vector(g, x, y))
    muster = {rang: _mittel(liste) for rang, liste in raenge.items()}
    zeilen = ['"""Berufssymbole und Ränge für ``recruits`` — ERZEUGT von',
              '``tools/make_worker_patterns.py``, nicht von Hand ändern.',
              "",
              "Berufe: Anteil Tinte je Feld, 0–9. Ränge: Graustufen.",
              '"""', "", "JOB_PATTERNS: dict[str, str] = {"]
    zeilen += [f'    "{job}":\n        "' + "".join(
        str(round(9 * w)) for w in _mittel(berufe[job])) + '",' for job in r.JOBS]
    zeilen += ["}", "", "RANK_PATTERNS: dict[int, tuple[int, ...]] = {"]
    for rang in sorted(muster):
        werte, breite = [round(w) for w in muster[rang]], r.RANK_BOX[2]
        zeilen.append(f"    {rang}: (")
        zeilen += ["        " + ", ".join(map(str, werte[i:i + breite])) + ","
                   for i in range(0, len(werte), breite)]
        zeilen.append("    ),")
    zeilen += ["}", "", "# Erstes Wort im Titel des Workers-Fensters, Tinte je 3x3 Pixel",
               "STATION_PATTERNS: dict[str, str] = {"]
    titel = {job: name for name, (job, _frei, _hier) in STATIONEN.items() if job != SH}
    for job, name in titel.items():
        g = r._Grau(whole_window(ordner / name, (0, 0)))
        zeilen.append(f'    "{job}":\n        "' + "".join(
            str(round(9 * w)) for w in workers.title_vector(g, workers.title_start(g, 1280), job)) + '",')
    zeilen += ["}", "", "# Das zweite Wort: Nummer in output.ORES", "ORE_TITLE_PATTERNS: dict[int, str] = {"]
    for name, erz in ERZ_TITEL.items():
        g = r._Grau(whole_window(ordner / name, (0, 0)))
        zeilen.append(f'    {erz}: "' + "".join(str(round(9 * w)) for w in workers.ore_title_vector(
            g, workers.title_start(g, 1280), STATIONEN[name][0])) + '",')
    zeilen += ["}", "", "# Und im Auswahlfeld einer Karte", "ORE_NAME_PATTERNS: dict[int, str] = {"]
    g = r._Grau(whole_window(ordner / ERZ_NAMEN[0], (0, 0)))
    for karte, erz in ERZ_NAMEN[1].items():
        zeilen.append(f'    {erz}: "' + "".join(str(round(9 * w)) for w in workers.ore_name_vector(
            g, 1054, workers._KARTE_0 + round(karte * workers._KARTE_ABSTAND))) + '",')
    ZIEL.write_text("\n".join([*zeilen, "}", ""]), encoding="utf-8", newline="\n")
    print("geschrieben:", ZIEL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
