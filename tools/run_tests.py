"""Die Testsuite auf mehrere Prozesse verteilt — dieselben Tests, weniger
Wartezeit. Gemessen am 2026-12-19 (2700 Tests, Ryzen 7 mit 8 Kernen und 16
logischen Prozessoren, PoE lief nebenher): ein Prozess 488 s, sechs 126 s,
zehn 96 s, vierzehn 88 s.

    .venv/Scripts/python.exe tools/run_tests.py            # alles
    .venv/Scripts/python.exe tools/run_tests.py -j 4       # vier Prozesse
    .venv/Scripts/python.exe tools/run_tests.py tests/test_zone_table.py -k xp

Ohne ``-j`` richtet sich die Zahl nach dem, was gerade frei ist (Peter: "da
könnten wir ja noch höher gehen mit den Prozessen, zumindest wenn die
Prozessoren frei sind"). Die Testprozesse laufen außerdem mit niedrigerer
Priorität, damit ein später gestartetes Spiel Vorrang hat.

Was nicht ``-j`` ist, geht unverändert an pytest und bestimmt die Auswahl.

Ablauf: pytest zählt die Tests auf, die Liste wird in zusammenhängende
Blöcke geschnitten, und jeder Prozess holt sich den nächsten freien Block.
Mehr Blöcke als Prozesse, weil die Tests verschieden lange brauchen: Die
des Hauptfensters kosten im Schnitt das Sechsfache der übrigen. Innerhalb
eines Blocks bleibt die Reihenfolge die des normalen Laufs.

Kein ``pytest-xdist``: Das wäre eine weitere Abhängigkeit für etwas, das
hier ohne auskommt. Jeder Block bekommt sein eigenes ``--basetemp``, sonst
räumte ein Prozess die Verzeichnisse des anderen weg; den echten
Datenordner schützt wie immer ``tests/conftest.py``.

Rückgabewert 0 nur, wenn jeder Block grün war UND die Summe der gelaufenen
Tests der Aufzählung entspricht."""

from __future__ import annotations

import argparse
import ctypes
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent.parent
_BLOECKE_JE_PROZESS = 4
# Auch auf einem ruhigen Rechner bleiben zwei logische Prozessoren frei,
# und unter voller Last laufen trotzdem noch drei Blöcke nebeneinander.
_FREI_LASSEN = 2
_MINDESTENS = 3
_PUNKTE_RE = re.compile(r"^([.FEsxX]+)(?:\s+\[\s*\d+%\])?$")
_ERGEBNIS_RE = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)\b")


def cpu_load(sekunden: float = 1.0) -> float:
    """Auslastung aller Prozessoren über die nächste Sekunde, 0 bis 1. Lässt
    sie sich nicht messen (kein Windows), gilt 0,5."""
    if sys.platform != "win32":
        return 0.5

    def zeiten() -> tuple[int, int]:
        leer, kern, nutzer = (ctypes.c_ulonglong() for _ in range(3))
        ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(leer), ctypes.byref(kern), ctypes.byref(nutzer))
        return leer.value, kern.value + nutzer.value   # "kern" enthält den Leerlauf

    leer_vorher, alles_vorher = zeiten()
    time.sleep(sekunden)
    leer, alles = zeiten()
    return 1 - (leer - leer_vorher) / max(1, alles - alles_vorher)


def choose_processes(prozessoren: int, last: float) -> int:
    """So viele Prozesse, wie logische Prozessoren gerade frei sind."""
    hoechstens = max(1, prozessoren - _FREI_LASSEN)
    return min(hoechstens, max(_MINDESTENS, round(prozessoren * (1 - last))))


def split_blocks(ids: list[str], anzahl: int) -> list[list[str]]:
    """``ids`` in höchstens ``anzahl`` zusammenhängende, etwa gleich große
    Blöcke — jeder Test in genau einem."""
    anzahl = max(1, min(anzahl, len(ids)))
    grenzen = [len(ids) * i // anzahl for i in range(anzahl + 1)]
    return [ids[a:b] for a, b in zip(grenzen, grenzen[1:]) if a < b]


def count_results(ausgabe: str) -> dict[str, int]:
    """Die Zahlen aus der letzten Zeile von pytest ("3 failed, 40 passed")."""
    for zeile in reversed(ausgabe.splitlines()):
        treffer = _ERGEBNIS_RE.findall(zeile)
        if treffer and " in " in zeile:
            return {art.rstrip("s") if art.startswith("error") else art: int(zahl)
                    for zahl, art in treffer}
    return {}


def crashed_at(ausgabe: str, ids: list[str]) -> str:
    """Der Test, bei dem ein Block abgestürzt ist — pytest malt je fertigem
    Test ein Zeichen, der nächste war es also. Leer, wenn er bis zum Ende
    kam."""
    if count_results(ausgabe):
        return ""
    fertig = sum(len(m.group(1)) for z in ausgabe.splitlines()
                 if (m := _PUNKTE_RE.match(z.strip())))
    return ids[fertig] if fertig < len(ids) else "nach dem letzten Test"


def _pytest(argumente: list[str], ordner: Path) -> subprocess.CompletedProcess:
    umgebung = {**os.environ, "PYTHONIOENCODING": "utf-8",
                "PYTHONUNBUFFERED": "1"}      # sonst nimmt ein Absturz die Punkte mit
    umgebung.setdefault("QT_QPA_PLATFORM", "offscreen")
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *argumente],
        cwd=ordner, env=umgebung, capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=False,
        creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))


def run(auswahl: list[str], prozesse: int, ordner: Path = PROJEKT) -> int:
    start = time.monotonic()
    liste = _pytest(["--collect-only", *auswahl], ordner)
    ids = [z.strip() for z in liste.stdout.splitlines() if "::" in z]
    if liste.returncode or not ids:
        print(liste.stdout, liste.stderr, sep="\n")
        return liste.returncode or 5      # 5 = pytest: "no tests collected"

    bloecke = split_blocks(ids, prozesse * _BLOECKE_JE_PROZESS)
    print(f"{len(ids)} Tests, {len(bloecke)} Blöcke, {prozesse} Prozesse", flush=True)
    summe: dict[str, int] = {}
    kaputt = False
    with (tempfile.TemporaryDirectory(prefix="poe-view2-tests-",
                                      ignore_cleanup_errors=True) as temp,
          ThreadPoolExecutor(prozesse) as pool):

        def block_laufen(nummer: int) -> subprocess.CompletedProcess:
            datei = Path(temp) / f"block{nummer}.txt"
            datei.write_text("\n".join(bloecke[nummer]), encoding="utf-8")
            return _pytest([f"--basetemp={Path(temp) / f'tmp{nummer}'}", f"@{datei}"], ordner)

        laeufe = {pool.submit(block_laufen, n): n for n in range(len(bloecke))}
        for fertig, lauf in enumerate(as_completed(laeufe), 1):
            ergebnis = lauf.result()
            for art, zahl in count_results(ergebnis.stdout).items():
                summe[art] = summe.get(art, 0) + zahl
            print(f"  [{fertig}/{len(bloecke)}] {time.monotonic() - start:4.0f} s", flush=True)
            stelle = crashed_at(ergebnis.stdout, bloecke[laeufe[lauf]])
            if ergebnis.returncode or stelle:
                kaputt = True
                print(f"--- Block {laeufe[lauf]} (Rückgabewert {ergebnis.returncode}), "
                      f"ab {bloecke[laeufe[lauf]][0]}")
                print(ergebnis.stdout, ergebnis.stderr, sep="\n", flush=True)
                if stelle:
                    print(f"ABGESTÜRZT bei {stelle}", flush=True)

    gelaufen = sum(summe.values())
    print(", ".join(f"{zahl} {art}" for art, zahl in sorted(summe.items()))
          + f" in {time.monotonic() - start:.0f} s")
    if gelaufen != len(ids):
        # Ein abgestürzter Block meldet keine Zahlen — das darf nicht wie
        # ein kürzerer, grüner Lauf aussehen.
        print(f"ACHTUNG: {len(ids)} Tests aufgezählt, {gelaufen} gelaufen")
        kaputt = True
    print("FEHLGESCHLAGEN" if kaputt else "Alles grün")
    return 1 if kaputt else 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     allow_abbrev=False)
    parser.add_argument("-j", type=int, help="Anzahl Prozesse (sonst nach freier CPU)")
    optionen, auswahl = parser.parse_known_args()
    prozesse = optionen.j
    if prozesse is None:
        last = cpu_load()
        prozesse = choose_processes(os.cpu_count() or 2, last)
        print(f"CPU zu {last:.0%} ausgelastet")
    return run(auswahl, max(1, prozesse))


if __name__ == "__main__":
    sys.exit(main())
