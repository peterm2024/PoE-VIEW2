"""Prüft vor einem Release, ob die Umgebung sicher und die richtige ist.

Aufruf: python tools/check_deps.py

1. Stimmt die laufende Umgebung mit ``requirements-lock.txt`` überein?
   Gebaut wird nur, was dort steht — eine abweichende Version landete
   sonst unbemerkt in der .exe.
2. Hat eine der festgeschriebenen Versionen eine bekannte Lücke? Gefragt
   wird die öffentliche Datenbank OSV (osv.dev), die die Python-eigenen
   Meldungen (PYSEC) und die von GitHub (GHSA) zusammenführt. Gesendet
   werden nur Paketnamen und Versionsnummern.

Anlass (2026-12-21, Peter: "mindestens einmal täglich überprüfen, ob
unsere Toolchain und unsere verwendeten Bibliotheken noch auf dem
aktuellen Stand sind"): Die erste Prüfung fand sechs bekannte Lücken in
anyio, certifi und setuptools — certifi vertraute einer
Zertifizierungsstelle mit kompromittierten Schlüsseln, und das in jeder
bis dahin veröffentlichten .exe. GitHub hatte nichts gemeldet, weil die
Requirements nur Mindestversionen nannten.

Täglich prüft dasselbe GitHub (``.github/workflows/dependency-audit.yml``);
dieses Skript ist der Schritt vor dem Bauen (RELEASING.md).

Rückgabe: 0 alles gut, 1 Abweichung oder Lücke, 2 Datenbank nicht erreichbar.
"""

from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "requirements-lock.txt"
OSV_BATCH = "https://api.osv.dev/v1/querybatch"
# Werkzeuge, die in einer Bau-Umgebung liegen dürfen, ohne in die .exe zu
# gehen.
_ERLAUBT_EXTRA = frozenset({"pip", "pip-audit"})


def normalize(name: str) -> str:
    """Paketnamen wie PyPI vergleichen: "PySide6_Essentials" = "pyside6-essentials"."""
    return re.sub(r"[-_.]+", "-", name).lower()


def read_lock(text: str) -> dict[str, str]:
    """``name==version`` je Zeile; Kommentare und Leerzeilen zählen nicht.
    Eine Zeile ohne feste Version ist ein Fehler — dann ist es keine
    Sperrdatei."""
    gesperrt: dict[str, str] = {}
    for zeile in text.splitlines():
        zeile = zeile.split("#", 1)[0].strip()
        if not zeile:
            continue
        name, gleich, version = zeile.partition("==")
        if not gleich or not version.strip() or any(c in name for c in "<>=~!;["):
            raise ValueError(f"Keine feste Version: {zeile!r}")
        gesperrt[normalize(name.strip())] = version.strip()
    return gesperrt


def compare(gesperrt: dict[str, str], installiert: dict[str, str]) -> list[str]:
    """Was in der Umgebung anders ist als in der Sperrdatei, als Sätze."""
    fehler = []
    for name, version in sorted(gesperrt.items()):
        ist = installiert.get(name)
        if ist is None:
            fehler.append(f"fehlt: {name}=={version}")
        elif ist != version:
            fehler.append(f"anders: {name} ist {ist}, gesperrt {version}")
    for name in sorted(set(installiert) - set(gesperrt) - _ERLAUBT_EXTRA):
        fehler.append(f"nicht gesperrt: {name}=={installiert[name]}")
    return fehler


def installed() -> dict[str, str]:
    return {normalize(d.metadata["Name"]): d.version for d in metadata.distributions()
            if d.metadata["Name"]}


def vulnerabilities(gesperrt: dict[str, str],
                    client: httpx.Client | None = None) -> dict[str, list[str]]:
    """Je Paket die Kennungen bekannter Lücken dieser Version (nur Pakete
    mit Treffern)."""
    pakete = sorted(gesperrt.items())
    anfrage = {"queries": [{"package": {"name": name, "ecosystem": "PyPI"}, "version": version}
                           for name, version in pakete]}
    eigener = client is None
    client = client or httpx.Client(timeout=30)
    try:
        antwort = client.post(OSV_BATCH, json=anfrage)
        antwort.raise_for_status()
        ergebnisse = antwort.json().get("results", [])
    finally:
        if eigener:
            client.close()
    if len(ergebnisse) != len(pakete):
        raise ValueError("OSV hat nicht auf jedes Paket geantwortet")
    return {f"{name}=={version}": [v["id"] for v in r.get("vulns") or []]
            for (name, version), r in zip(pakete, ergebnisse) if r.get("vulns")}


def main() -> int:
    gesperrt = read_lock(LOCK.read_text(encoding="utf-8"))
    abweichung = compare(gesperrt, installed())
    for satz in abweichung:
        print(f"Umgebung {satz}")
    try:
        luecken = vulnerabilities(gesperrt)
    except (httpx.HTTPError, ValueError) as fehler:
        print(f"OSV nicht erreichbar oder unklare Antwort: {fehler}")
        return 2
    for paket, kennungen in luecken.items():
        print(f"LÜCKE {paket}: {', '.join(kennungen)}")
    if not abweichung and not luecken:
        print(f"In Ordnung: {len(gesperrt)} Pakete wie gesperrt, keine bekannte Lücke.")
    return 1 if abweichung or luecken else 0


if __name__ == "__main__":
    sys.exit(main())
