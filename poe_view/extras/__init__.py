"""Extras: Module, die der Nutzer als Dateien dazulegt (ARCHITEKTUR §4.76,
§4.88). Hier steht, was ein Modul ist (``Extra``) und was es beim Öffnen vom
Hauptfenster bekommt (``ExtraContext``); was es sonst von PoE-VIEW2 benutzen
darf, steht in ``api.py``.

Peter, 2026-12-27: PoE-VIEW2 ist die Basis, "schlicht, ohne andere Tools".
Die Module liegen im Repo PoE-VIEW2-extras.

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


def all_extras() -> list[Extra]:
    """Alle geladenen Module, in der Reihenfolge des Menüs."""
    from poe_view.extras import loader
    return loader.loaded()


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
