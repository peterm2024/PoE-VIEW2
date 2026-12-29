"""Module aus Dateien laden, die der Nutzer selbst abgelegt hat (§4.88).

Eine ``.pvx`` ist eine ZIP-Datei im Ordner ``extras`` des Datenordners:

    extra.json          key, title, description, version, api, page
    pvx_<key>/          das Python-Paket; ``EXTRA`` darin ist der Eintrag

Ein Modul ist ein Programm und darf alles, was PoE-VIEW2 darf. Deshalb:

- PoE-VIEW2 holt nie selbst eines aus dem Netz.
- Kein Code läuft, bevor der Nutzer zu GENAU dieser Datei Ja gesagt hat
  (gemerkt wird ihr SHA-256). Bis dahin wird nur ``extra.json`` gelesen.
- Ausgeführt werden die geprüften Bytes aus dem Speicher, nicht die Datei:
  Sie darf ersetzt werden, während das Programm läuft, und was erst beim
  Öffnen eines Fensters importiert wird, passt trotzdem zum Rest.

Ein kaputtes oder unpassendes Modul hält das Programm nie auf; warum es
fehlt, steht im Extras-Menü und in den Einstellungen.
"""

from __future__ import annotations

import hashlib
import importlib
import io
import json
import logging
import re
import sys
import zipfile
from collections.abc import Callable
from dataclasses import replace
from importlib.abc import InspectLoader, MetaPathFinder
from importlib.machinery import ModuleSpec
from importlib.util import spec_from_loader
from pathlib import Path
from typing import Any, NamedTuple

from PySide6.QtWidgets import QMessageBox

from poe_view import config, extras
from poe_view.extras import Extra
from poe_view.extras.contract import API_VERSION

log = logging.getLogger(__name__)

SUFFIX = ".pvx"
MANIFEST = "extra.json"
_MAX_FILE = 50_000_000
_MAX_MANIFEST = 64_000
_DANEBEN = {MANIFEST, "LICENSE", "README.md"}      # sonst nur das Paket
_TEXTE = ("key", "title", "description", "version", "api")

# Was der Nutzer zu einer Datei gesagt hat
NEW, ACCEPTED, DECLINED, OFF, PROBLEM = "new", "accepted", "declined", "off", "problem"


class ExtraFile(NamedTuple):
    """Eine Datei im Ordner, ohne dass Code daraus gelaufen wäre."""

    path: Path
    sha256: str
    key: str = ""
    title: str = ""
    description: str = ""
    version: str = ""
    page: str = ""          # wo es neuere Fassungen gibt
    problem: str = ""       # englisch, für den Nutzer; leer = ladbar

    @property
    def name(self) -> str:
        return self.title or self.path.name


class _Unbrauchbar(Exception):
    """Text englisch, er steht in der Oberfläche."""


def folder() -> Path:
    """Funktion statt Konstante (CLAUDE.md, "Tests")."""
    return config.APP_DATA_DIR / "extras"


def _zahlen(text: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d+(\.\d+){1,2}", text):
        raise _Unbrauchbar(f"“{text}” is not a version number.")
    return tuple(int(t) for t in text.split("."))


def _kurz(text: str) -> str:
    """Eine Zeile: Der Text steht in der Frage, ob man die Datei laden will,
    und soll dort nichts vortäuschen können."""
    return " ".join(text.split())[:300]


def _paket(key: str) -> str:
    return f"pvx_{key}"


# --- Nachsehen, ohne etwas auszuführen ------------------------------------ #

def _angaben(archiv: zipfile.ZipFile) -> dict[str, str]:
    try:
        if archiv.getinfo(MANIFEST).file_size > _MAX_MANIFEST:
            raise _Unbrauchbar(f"Its {MANIFEST} is too large.")
        daten = json.loads(archiv.read(MANIFEST).decode("utf-8"))
    except (KeyError, ValueError) as fehler:
        raise _Unbrauchbar(f"It has no readable {MANIFEST}, so it is not an extra.") from fehler
    if not isinstance(daten, dict) or any(not isinstance(daten.get(f), str) or not daten[f].strip()
                                          for f in _TEXTE):
        raise _Unbrauchbar(f"Its {MANIFEST} is incomplete.")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,30}", daten["key"]):
        raise _Unbrauchbar(f"Its key “{daten['key']}” is not allowed.")
    return daten


def _pruefen(archiv: zipfile.ZipFile, daten: dict[str, str], page: str) -> None:
    paket = _paket(daten["key"])
    namen = [n for n in archiv.namelist() if not n.endswith("/")]
    if f"{paket}/__init__.py" not in namen:
        raise _Unbrauchbar("It contains no program.")
    if any(n not in _DANEBEN and not n.startswith(f"{paket}/") for n in namen):
        raise _Unbrauchbar("It contains files that do not belong to an extra.")
    _zahlen(daten["version"])
    braucht = _zahlen(daten["api"])[:2]
    if braucht[0] < API_VERSION[0]:
        raise _Unbrauchbar("It was made for an older PoE-VIEW2 and needs an update"
                           + (f": {page}" if page else "."))
    if braucht > API_VERSION:
        raise _Unbrauchbar("It needs a newer PoE-VIEW2 than this one.")


def _ansehen(pfad: Path) -> ExtraFile:
    datei = ExtraFile(pfad, "")
    try:
        if pfad.stat().st_size > _MAX_FILE:
            raise _Unbrauchbar("The file is too large for an extra.")
        roh = pfad.read_bytes()
        datei = datei._replace(sha256=hashlib.sha256(roh).hexdigest())
        with zipfile.ZipFile(io.BytesIO(roh)) as archiv:
            daten = _angaben(archiv)
            seite = daten.get("page")
            seite = seite if isinstance(seite, str) and seite.startswith("https://") else ""
            datei = datei._replace(page=seite, **{f: _kurz(daten[f]) for f in _TEXTE if f != "api"})
            _pruefen(archiv, daten, seite)
    except _Unbrauchbar as fehler:
        return datei._replace(problem=str(fehler))
    except Exception:  # noqa: BLE001 — ein beschädigtes ZIP wirft vieles, auch zlib.error
        log.exception("Extra %s nicht lesbar", pfad.name)
        return datei._replace(problem="The file is damaged or cannot be read.")
    return datei


def scan() -> list[ExtraFile]:
    """Alle Dateien im Ordner. Je Schlüssel ist höchstens eine ladbar: Wer
    die neue Fassung dazulegt ("kingsmarch (1).pvx"), bekommt die neue."""
    try:
        pfade = sorted(folder().glob(f"*{SUFFIX}"))
    except OSError:
        log.exception("Extras-Ordner nicht lesbar")
        return []
    dateien = [_ansehen(p) for p in pfade if p.is_file()]
    ladbar = sorted((d for d in dateien if not d.problem),
                    key=lambda d: _zahlen(d.version), reverse=True)
    beste: dict[str, ExtraFile] = {}
    for d in ladbar:
        beste.setdefault(d.key, d)

    def einordnen(d: ExtraFile) -> ExtraFile:
        if d.problem:
            return d
        if beste[d.key] is not d:
            return d._replace(problem=f"{beste[d.key].path.name} is used instead.")
        return d
    return [einordnen(d) for d in dateien]


# --- Was der Nutzer entschieden hat ----------------------------------------- #

def _gemerkt(key: str, was: str) -> str:
    return str(extras.settings().value(f"extras/{key}/{was}", "") or "")


def decision(datei: ExtraFile) -> str:
    if datei.problem:
        return PROBLEM
    angenommen = _gemerkt(datei.key, "accepted_sha256")
    if angenommen and not extras.is_enabled(datei.key):
        return OFF                      # auch eine neuere Fassung: nicht nachfragen
    if angenommen == datei.sha256:
        return ACCEPTED
    return DECLINED if _gemerkt(datei.key, "declined_sha256") == datei.sha256 else NEW


def in_use(dateien: list[ExtraFile]) -> list[ExtraFile]:
    """Je Modul die neueste Datei, wenn der Nutzer es benutzt oder benutzen
    will: nicht abgeschaltet, nicht abgelehnt. Auch eine, die hier nicht mehr
    läuft; gerade die braucht eine neuere Fassung (§4.57)."""
    beste: dict[str, tuple[tuple[int, ...], ExtraFile]] = {}
    for d in dateien:
        try:
            nummer = _zahlen(d.version)
        except _Unbrauchbar:
            continue
        if d.key and (d.key not in beste or nummer > beste[d.key][0]):
            beste[d.key] = nummer, d
    return [d for _nummer, d in beste.values() if extras.is_enabled(d.key)
            and (_gemerkt(d.key, "accepted_sha256") == d.sha256
                 or _gemerkt(d.key, "declined_sha256") != d.sha256)]


def accepted_version(key: str) -> str:
    """Die Fassung, zu der der Nutzer zuletzt Ja gesagt hat, sonst ""."""
    return _gemerkt(key, "accepted_version")


def accept(datei: ExtraFile) -> None:
    speicher = extras.settings()
    speicher.setValue(f"extras/{datei.key}/accepted_sha256", datei.sha256)
    speicher.setValue(f"extras/{datei.key}/accepted_version", datei.version)
    extras.set_enabled(datei.key, True)


def decline(datei: ExtraFile) -> None:
    extras.settings().setValue(f"extras/{datei.key}/declined_sha256", datei.sha256)


# --- Laden -------------------------------------------------------------------- #

class _AusDemSpeicher(MetaPathFinder, InspectLoader):
    """Importiert das Paket eines Moduls aus den schon geprüften Bytes."""

    def __init__(self, datei: ExtraFile, archiv: zipfile.ZipFile) -> None:
        self._herkunft = datei.path.name
        self._quellen: dict[str, tuple[str, str, bool]] = {}    # Name → Pfad, Text, Paket?
        for pfad in archiv.namelist():
            if not pfad.endswith(".py") or not pfad.startswith(_paket(datei.key) + "/"):
                continue
            teile = pfad.removesuffix(".py").split("/")
            ist_paket = teile[-1] == "__init__"
            self._quellen[".".join(teile[:-1] if ist_paket else teile)] = (
                pfad, archiv.read(pfad).decode("utf-8-sig"), ist_paket)

    def find_spec(self, name: str, path: Any = None, target: Any = None) -> ModuleSpec | None:
        if name not in self._quellen:
            return None
        return spec_from_loader(name, self, origin=f"{self._herkunft}/{self._quellen[name][0]}",
                                is_package=self._quellen[name][2])

    def is_package(self, name: str) -> bool:
        return self._quellen[name][2]

    def get_source(self, name: str) -> str:
        return self._quellen[name][1]

    def get_code(self, name: str) -> Any:
        """Mit Dateiname, damit ein Traceback im Log die Stelle nennt."""
        pfad, text, _ = self._quellen[name]
        return compile(text, f"{self._herkunft}/{pfad}", "exec", dont_inherit=True)


_geladen: dict[str, tuple[Extra, ExtraFile]] = {}


def loaded() -> list[Extra]:
    return [extra for extra, _datei in _geladen.values()]


def loaded_file(key: str) -> ExtraFile | None:
    return _geladen[key][1] if key in _geladen else None


def _geschuetzt(extra: Extra, datei: ExtraFile) -> Extra:
    """Ein Fehler im Modul bleibt im Modul: Das Hauptfenster ruft ``close``
    beim Beenden und ``wants_key`` mehrmals in der Sekunde."""
    gemeldet: set[str] = set()

    def ruhig(name: str, was: Callable[[], Any], sonst: Any) -> Callable[[], Any]:
        def aufruf() -> Any:
            try:
                return was()
            except Exception:
                if name not in gemeldet:        # nicht mehrmals je Sekunde ins Log
                    gemeldet.add(name)
                    log.exception("Extra %s: %s", datei.key, name)
                return sonst
        return aufruf

    def oeffnen(context: extras.ExtraContext) -> None:
        try:
            extra.open(context)
        except Exception:
            log.exception("Extra %s: open", datei.key)
            if context.quiet:       # niemand hat geklickt, das Spiel läuft
                return
            QMessageBox.warning(context.parent, datei.name,
                                f"{datei.name} {datei.version} could not be opened. The reason is "
                                f"in the log file:\n{config.LOG_DIR / 'poe-view2.log'}"
                                + (f"\n\nNewer versions: {datei.page}" if datei.page else ""))

    return replace(extra, open=oeffnen, close=ruhig("close", extra.close, None),
                   wants_key=ruhig("wants_key", extra.wants_key, False))


def _vergessen(paket: str, finder: _AusDemSpeicher | None) -> None:
    if finder in sys.meta_path:
        sys.meta_path.remove(finder)
    for name in [n for n in sys.modules if n == paket or n.startswith(paket + ".")]:
        del sys.modules[name]


def load(datei: ExtraFile) -> str:
    """Führt den Code der Datei aus. Leer, wenn es geklappt hat, sonst der
    Grund. Nur aufrufen, wenn ``decision`` ``ACCEPTED`` sagt."""
    if datei.key in _geladen:
        return ""
    if decision(datei) != ACCEPTED:
        raise ValueError(f"{datei.path.name}: nicht freigegeben")
    paket, finder = _paket(datei.key), None
    try:
        roh = datei.path.read_bytes()
        if hashlib.sha256(roh).hexdigest() != datei.sha256:
            return "The file has just changed. Restart PoE-VIEW2."
        with zipfile.ZipFile(io.BytesIO(roh)) as archiv:
            finder = _AusDemSpeicher(datei, archiv)
        sys.meta_path.append(finder)
        extra = importlib.import_module(paket).EXTRA
        if not isinstance(extra, Extra) or extra.key != datei.key:
            raise TypeError(f"EXTRA von {datei.path.name} passt nicht zu {MANIFEST}")
    except (Exception, SystemExit):
        log.exception("Extra %s %s nicht geladen", datei.key, datei.version)
        _vergessen(paket, finder)
        return ("It could not be started. The reason is in the log file."
                + (f" Newer versions: {datei.page}" if datei.page else ""))
    _geladen[datei.key] = (_geschuetzt(extra, datei), datei)
    log.info("Extra geladen: %s %s (%s)", datei.key, datei.version, datei.path.name)
    return ""


def load_accepted() -> list[ExtraFile]:
    """Beim Start: alles laden, wozu der Nutzer Ja gesagt hat. Zurück kommen
    alle Dateien, bei einem Fehlschlag mit ``problem``."""
    dateien = []
    for datei in scan():
        if decision(datei) == ACCEPTED and (grund := load(datei)):
            datei = datei._replace(problem=grund)
        dateien.append(datei)
    return dateien


def unload_all() -> None:
    """Für Tests: Im Programm bleibt ein Modul bis zum Ende geladen."""
    for key in list(_geladen):
        _geladen.pop(key)[0].close()
        _vergessen(_paket(key), None)
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, _AusDemSpeicher)]
