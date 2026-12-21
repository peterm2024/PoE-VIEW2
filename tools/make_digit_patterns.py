"""Erzeugt ``poe_view/services/delve_digit_patterns.py``: die Ziffern 0–9
als kleine Bitmuster, gezeichnet aus der Schrift, die Path of Exile für
Zahlen benutzt.

Aufruf: python tools/make_digit_patterns.py [ORDNER]

ORDNER (Vorgabe ``temp/``) muss ``Fontin-SmallCaps.ttf`` und
``Fontin-Bold.ttf`` enthalten. Beide sind frei bei exljbris zu haben
(https://www.exljbris.com/fontin.html). Die Schriftdateien selbst
gehören NICHT ins Repo: Die Lizenz erlaubt die Nutzung, auch in
Programmen, verbietet aber, die Schrift weiterzugeben. Ins Repo kommt nur,
was dieses Skript damit zeichnet.

Warum diese beiden Schnitte: An 102 ausgeschnittenen Spielziffern
(2026-12-21) erkannten Vorlagen aus Fontin Regular keine einzige "1" (das
Spiel hat einen längeren Anstrich), aus SmallCaps 101 von 102 und aus
Bold 102 von 102. Mit beiden zusammen und allen Größen von 12 bis 26 px
lag die richtige Ziffer im Tooltip am deutlichsten vorn.

Gezeichnet wird weiß auf schwarz mit Kantenglättung und danach mit
derselben Schwelle binarisiert wie das Spielbild (``delve_digits.SCHWELLE``)
— so sehen die Muster aus wie das, womit sie verglichen werden.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter  # noqa: E402

from poe_view.services.delve_digits import SCHWELLE  # noqa: E402

SCHNITTE = ("Fontin-SmallCaps.ttf", "Fontin-Bold.ttf")
GROESSEN = range(12, 27)
ZIEL = ROOT / "poe_view" / "services" / "delve_digit_patterns.py"


def zeichne(familie: str, fett: bool, ziffer: str, groesse: int) -> tuple[int, tuple[int, ...]]:
    """(Breite, Zeilen als Bitmasken), links = höchstes Bit."""
    bild = QImage(80, 80, QImage.Format.Format_RGB32)
    bild.fill(QColor("black"))
    schrift = QFont(familie)
    schrift.setPixelSize(groesse)
    # Bold meldet sich als Familie "Fontin" — ohne das Gewicht nähme Qt
    # ein installiertes Fontin Regular, falls es eins gibt.
    schrift.setBold(fett)
    schrift.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    maler = QPainter(bild)
    maler.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    maler.setFont(schrift)
    maler.setPen(QColor("white"))
    maler.drawText(10, 60, ziffer)
    maler.end()
    pix = [[QColor(bild.pixel(x, y)).red() > SCHWELLE for x in range(80)] for y in range(80)]
    ys = [y for y in range(80) if any(pix[y])]
    xs = [x for x in range(80) if any(pix[y][x] for y in range(80))]
    breite = xs[-1] - xs[0] + 1
    zeilen = tuple(sum(1 << (breite - 1 - i) for i, an in enumerate(pix[y][xs[0]:xs[-1] + 1]) if an)
                   for y in range(ys[0], ys[-1] + 1))
    return breite, zeilen


def main() -> None:
    ordner = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "temp"
    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
    familien = []
    for name in SCHNITTE:
        pfad = ordner / name
        if not pfad.is_file():
            sys.exit(f"{pfad} fehlt — siehe Kopf dieser Datei.")
        familien.append((QFontDatabase.applicationFontFamilies(
            QFontDatabase.addApplicationFont(str(pfad)))[0], "Bold" in name))
    muster: dict[str, list[tuple[int, tuple[int, ...]]]] = {d: [] for d in "0123456789"}
    for familie, fett in familien:
        for groesse in GROESSEN:
            for ziffer in muster:
                m = zeichne(familie, fett, ziffer, groesse)
                if m not in muster[ziffer]:
                    muster[ziffer].append(m)
    zeilen = ['"""Ziffern 0–9 als Bitmuster für ``delve_digits`` — ERZEUGT von',
              "``tools/make_digit_patterns.py``, nicht von Hand ändern.",
              "",
              f"Gezeichnet aus {', '.join(f + (' Bold' if b else '') for f, b in familien)}, "
              f"{GROESSEN.start}–{GROESSEN.stop - 1} px.",
              "A font by Jos Buivenga (exljbris) -> www.exljbris.com",
              "",
              "Je Muster: (Breite, Zeilen); jede Zeile eine Bitmaske, links das",
              'höchste Bit."""',
              "",
              "PATTERNS: dict[str, tuple[tuple[int, tuple[int, ...]], ...]] = {"]
    for ziffer, liste in muster.items():
        zeilen.append(f'    "{ziffer}": (')
        for breite, bits in liste:
            zeilen.append(f"        ({breite}, {bits!r}),")
        zeilen.append("    ),")
    zeilen.append("}")
    ZIEL.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    print(f"{ZIEL.relative_to(ROOT)}: {sum(map(len, muster.values()))} Muster")


if __name__ == "__main__":
    main()
