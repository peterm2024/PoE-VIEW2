"""Abschaltbare Extras: Module, die sich über eine kleine, feste
Schnittstelle ins Hauptfenster hängen (ARCHITEKTUR §4.76).

Peter, 2026-12-22: Lab und Delve als Plugins? Entschieden wurde gegen
Download-Plugins (fremder Code zum Ausführen, kaum Größengewinn,
Versionspflege) und für Module im Programm, je eins in einem eigenen
Ordner, in den Einstellungen einzeln abschaltbar ("Ja, Module klingen
gut"). Seit 2026-12-27 sollen sie als eigene Dateien außerhalb der .exe
liegen können (§4.87, ``extras/api.py``). Gebaut wird die Schnittstelle
mit dem ersten neuen Extra, nicht auf Vorrat — das ist der
Client.txt-Viewer (``client_log``).

Was ein Modul heute bekommt, ist genau das, was der Viewer braucht:
einen Menüeintrag unter Extras, ein Häkchen im Reiter "Extras" der
Einstellungen und beim Öffnen einen ``ExtraContext``. Zonenwechsel und
Client.txt-Zeilen als Ereignisse kommen dazu, wenn Lab oder Delve
umziehen und sie wirklich brauchen.

Ein abgeschaltetes Modul taucht nirgends auf und läuft nicht: kein
Menüeintrag, ein offenes Fenster wird geschlossen (``Extra.close``).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QWidget

from poe_view import config

if TYPE_CHECKING:
    from poe_view.api.models import Item
    from poe_view.api.ninja import PriceIndex


class ItemPlace(NamedTuple):
    """Ein Item einer Liga und wo es liegt. ``stash_type`` ist der
    Fachtyp, ``None`` bei einem Charakter."""

    item: Item
    tab_name: str
    tab_index: int | None
    stash_type: str | None


@dataclass(frozen=True)
class ExtraContext:
    """Was ein Modul beim Öffnen vom Hauptfenster bekommt."""

    parent: QWidget
    # Eine Funktion statt eines Werts: Der Pfad kann sich in den
    # Einstellungen ändern, während ein Fenster des Moduls offen ist.
    client_log_path: Callable[[], Path | None]
    # Dazu gekommen mit dem Atlas (§4.80), alle als Funktionen aus demselben
    # Grund; die Vorgaben stehen für "weiß das Hauptfenster nicht".
    # Satzende "…, and the zone watcher is currently off. Turn it on …" oder
    # "…, but there is no Client.txt at the path …" (§MainWindow._client_log_problem).
    client_log_problem: Callable[[], str] = (
        lambda: "and the zone watcher is currently off.\n\nTurn it on under "
                "Settings > Zone Refresh")
    account_name: Callable[[], str] = lambda: ""
    current_league: Callable[[], str] = lambda: ""
    character_level: Callable[[], int] = lambda: 0
    zone_records: Callable[[], list | None] = lambda: None   # §zone_catalog, samt Atlas-Spalte
    atlas_points: Callable[[], list] = lambda: []            # §atlas.remembered_points
    # Mit Kingsmarch (§4.82): die Ligen mit geladenen Items, dazu je Liga die
    # Items und die Preise. ``current_league`` ist die, in der gespielt wird.
    leagues: Callable[[], list[str]] = lambda: []
    league_items: Callable[[str], list[ItemPlace]] = lambda league: []
    price_index: Callable[[str], PriceIndex | None] = lambda league: None
    is_legacy: Callable[[Item], bool] = lambda item: False   # §4.74
    # Gebietskennung aus der Client.txt ("KalguuranSettlersLeague"), "" ohne.
    current_area: Callable[[], str] = lambda: ""


@dataclass(frozen=True)
class Extra:
    """Ein Modul. Texte englisch — sie stehen in der Oberfläche."""

    key: str            # Schlüssel in den Einstellungen, nie ändern
    title: str          # Menüeintrag, mit Symbol
    tooltip: str        # Tooltip des Menüeintrags
    description: str    # Text neben dem Häkchen in den Einstellungen
    open: Callable[[ExtraContext], None]
    close: Callable[[], None]   # beim Abschalten: offene Fenster schließen
    # Ob die Lese-Taste gerade diesem Modul gehört, nicht dem Delve-Ring.
    wants_key: Callable[[], bool] = lambda: False
    # Ein Kapitel im Hilfe-Fenster (HTML, englisch); leer = keins.
    help_html: str = ""


def builtin_extras() -> list[Extra]:
    """Die Module, die im Programm stecken. Ausdrücklich importiert, damit
    PyInstaller sie in die .exe packt (kein Suchen im Ordner)."""
    from poe_view.extras import atlas, client_log, kingsmarch
    return [atlas.EXTRA, kingsmarch.EXTRA, client_log.EXTRA]


def all_extras() -> list[Extra]:
    """Alle Module, in der Reihenfolge des Menüs: die eingebauten, dann die
    aus Dateien geladenen (§4.88)."""
    from poe_view.extras import loader
    return builtin_extras() + loader.loaded()


def key_wanted() -> bool:
    """Ob gerade irgendein Modul die Lese-Taste braucht. Das Hauptfenster
    muss dafür kein Modul beim Namen kennen."""
    return any(extra.wants_key() for extra in all_extras())


def settings() -> QSettings:
    """Dieselbe Datei wie das Hauptfenster. Als Funktion, damit die
    Testfixture (gepatchtes ``APP_DATA_DIR``) greift."""
    return QSettings(str(config.APP_DATA_DIR / "ui-settings.ini"), QSettings.Format.IniFormat)


def _enabled_key(key: str) -> str:
    return f"extras/{key}/enabled"


def is_enabled(key: str) -> bool:
    """An, bis man es abschaltet — ein neues Modul soll man finden."""
    return str(settings().value(_enabled_key(key), "true")).lower() in ("true", "1")


def set_enabled(key: str, enabled: bool) -> None:
    settings().setValue(_enabled_key(key), "true" if enabled else "false")
