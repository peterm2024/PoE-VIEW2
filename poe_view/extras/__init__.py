"""Abschaltbare Extras: Module, die sich über eine kleine, feste
Schnittstelle ins Hauptfenster hängen (ARCHITEKTUR §4.76).

Peter, 2026-12-22: Lab und Delve als Plugins? Entschieden wurde gegen
Download-Plugins (fremder Code zum Ausführen, kaum Größengewinn,
Versionspflege) und für Module im Programm, je eins in einem eigenen
Ordner, in den Einstellungen einzeln abschaltbar ("Ja, Module klingen
gut"). Gebaut wird die Schnittstelle mit dem ersten neuen Extra, nicht auf
Vorrat — das ist der Client.txt-Viewer (``client_log``).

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

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QWidget

from poe_view import config


@dataclass(frozen=True)
class ExtraContext:
    """Was ein Modul beim Öffnen vom Hauptfenster bekommt."""

    parent: QWidget
    # Eine Funktion statt eines Werts: Der Pfad kann sich in den
    # Einstellungen ändern, während ein Fenster des Moduls offen ist.
    client_log_path: Callable[[], Path | None]


@dataclass(frozen=True)
class Extra:
    """Ein Modul. Texte englisch — sie stehen in der Oberfläche."""

    key: str            # Schlüssel in den Einstellungen, nie ändern
    title: str          # Menüeintrag, mit Symbol
    tooltip: str        # Tooltip des Menüeintrags
    description: str    # Text neben dem Häkchen in den Einstellungen
    open: Callable[[ExtraContext], None]
    close: Callable[[], None]   # beim Abschalten: offene Fenster schließen


def all_extras() -> list[Extra]:
    """Alle Module, in der Reihenfolge des Menüs. Ausdrücklich importiert,
    damit PyInstaller sie in die .exe packt (kein Suchen im Ordner)."""
    from poe_view.extras import client_log
    return [client_log.EXTRA]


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
