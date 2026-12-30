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

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QWidget

from poe_view import config

log = logging.getLogger(__name__)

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
    # Mit Lab und Delve (§4.89): Liga und Level zu einem früheren Zeitpunkt,
    # aus der Client.txt. Zwei Schritte, weil der erste sie liest (50 ms) und
    # der zweite für viele Zeitpunkte gerufen wird; "" und 0 = unbekannt.
    league_lookup: Callable[[], Callable[[datetime], str]] = lambda: lambda at: ""
    level_lookup: Callable[[], Callable[[datetime], int]] = lambda: lambda at: 0
    # Mit den Lieferungen in Kingsmarch (§4.93), auf Vorrat für weitere Module:
    # der Charakter, der gerade spielt, wie ``character_level``.
    character_name: Callable[[], str] = lambda: ""
    # Seine Items beim nächsten Mal mitholen; die Antwort kommt über
    # ``ExtraListener.items_updated``. ``False`` = gerade nicht möglich (Pause,
    # nicht angemeldet, Grenze der API erreicht).
    request_items: Callable[[], bool] = lambda: False
    # Das Bild eines Items, ``None`` solange es nicht geladen ist.
    item_picture: Callable[[Item], QPixmap | None] = lambda item: None
    # Eine Webseite öffnen, wie die Nachschlage-Links des Hauptfensters.
    open_link: Callable[[str], None] = lambda url: None
    # Eine Zeile in die Statusleiste des Hauptfensters.
    show_status: Callable[[str], None] = lambda text: None
    # Von selbst geöffnet, weil man das Gebiet betrat, nicht aus dem Menü:
    # nichts fragen, nichts nach vorn holen (§auto_open.show_window).
    quiet: bool = False


class ZoneChange(NamedTuple):
    """Eine Zone wurde betreten. ``area_id`` wie in der Client.txt
    ("3_Labyrinth_boss_2"), "" wenn sie keine nennt; ``level`` ist das der
    Monster, 0 = unbekannt."""

    name: str
    area_id: str
    previous_area_id: str
    level: int = 0


class ItemsUpdate(NamedTuple):
    """Die Items eines Charakters kamen frisch von GGG, getragene und die im
    Inventar (``inventoryId`` "MainInventory"). ``previous`` ist der Stand
    davor, ``None`` beim ersten Abruf seit dem Start: Der davor kann Wochen alt
    sein. Neue Stände gibt GGG fast nur beim Zonenwechsel heraus."""

    character: str
    league: str
    items: list[Item]
    previous: list[Item] | None


class XpGain(NamedTuple):
    """GGG hat neue Erfahrung veröffentlicht. ``seconds`` ist die Kampfzeit
    des Abschnitts, ``zones`` verteilt sie: (Name, Kennung, Level, Sekunden).
    Nur Gemessenes, nie der nachträglich geschätzte Rückblick."""

    character: str
    level: int
    gain: float
    seconds: float
    zones: tuple[tuple[str, str, int, float], ...]


class ExtraListener:
    """Was ein Modul auch ohne offenes Fenster mitbekommen will: davon
    ableiten und überschreiben, was gebraucht wird. Gerufen wird nur, solange
    das Modul eingeschaltet ist; ein Fehler darin hält nichts auf."""

    def zone_changed(self, context: ExtraContext, zone: ZoneChange) -> None:
        """Nachdem das Hauptfenster selbst fertig ist."""

    def xp_gained(self, context: ExtraContext, gain: XpGain) -> None: ...

    def items_updated(self, context: ExtraContext, update: ItemsUpdate) -> None: ...

    def log_lines(self, context: ExtraContext, lines: list[str]) -> None:
        """Neue Zeilen der Client.txt, unverändert und vor allen anderen
        Ereignissen, die aus ihnen folgen."""

    def level_up(self, context: ExtraContext) -> None:
        """Des eigenen Charakters; das Level sagt ``character_level``."""

    def kills_reported(self, context: ExtraContext, total: int, at: datetime) -> None:
        """Die Antwort des Spiels auf ``/kills``."""

    def izaro_defeated(self, context: ExtraContext, at: datetime) -> None: ...

    def switched(self, context: ExtraContext) -> None:
        """OK in den Einstellungen: Eigene Schalter können anders stehen."""

    def counts_kills(self, series: str) -> bool:
        """Ob das Modul in dieser Serie (``DELVE_SERIES``) gerade selbst
        ``/kills`` schickt — dann schweigt die Erinnerung daran."""
        return False

    def picture_taken(self, picture: QImage) -> bool:
        """Ein anderes Modul hat auf Tastendruck das Spiel aufgenommen und
        nichts damit anfangen können (§share_picture). Ob dieses es konnte."""
        return False


class ExtraSwitch(NamedTuple):
    """Ein eigenes Häkchen unter dem des Moduls in Settings > Extras,
    gespeichert unter ``key`` (§switch_on)."""

    key: str
    text: str
    default: bool


class ExtraArea(NamedTuple):
    """Das Gebiet im Spiel, zu dem das Fenster des Moduls gehört. Daraus
    entsteht das Häkchen "Open its window when I enter …" (§auto_open)."""

    name: str           # wie im Satz: "Kingsmarch", "the Azurite Mine"
    # Wie in der Client.txt, groß oder klein. Bei vielen Gebieten, etwa allen
    # Karten, stattdessen eine Prüfung; sie bekommt die Kennung klein.
    area_id: str | Callable[[str], bool]
    # Was außer Städten und Hideouts dazugehört, ohne selbst zu öffnen: Von
    # dort zurückzukommen ist keine neue Ankunft. Die Kennung kommt klein.
    includes: Callable[[str], bool] = lambda area_id: False

    def is_here(self, area_id: str) -> bool:
        """``area_id`` klein geschrieben."""
        return self.area_id(area_id) if callable(self.area_id) else area_id == self.area_id.lower()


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
    listener: ExtraListener | None = None
    switches: tuple[ExtraSwitch, ...] = ()
    # Von selbst öffnen (§4.95): wo, und welches Fenster gerade offen ist.
    area: ExtraArea | None = None
    window: Callable[[], QWidget | None] = lambda: None


def all_extras() -> list[Extra]:
    """Alle geladenen Module, in der Reihenfolge des Menüs."""
    from poe_view.extras import loader
    return loader.loaded()


_reserved = False


def reserve_key(on: bool) -> None:
    """Das Hauptfenster braucht die Lese-Taste selbst (§ui/map_key)."""
    global _reserved
    _reserved = on


def key_wanted() -> bool:
    """Ob gerade irgendein Modul oder das Hauptfenster die Lese-Taste
    braucht. Dafür muss keiner den anderen beim Namen kennen."""
    return _reserved or any(extra.wants_key() for extra in all_extras())


def share_picture(picture: QImage) -> bool:
    """Die Taste gehört immer nur einem, ein Druck ist aber ein Bild für alle:
    Wer darauf nichts findet, reicht es weiter. Ob es jemand brauchen konnte."""
    return any(tell("picture_taken", picture))


def settings() -> QSettings:
    """Dieselbe Datei wie das Hauptfenster. Als Funktion, damit die
    Testfixture (gepatchtes ``APP_DATA_DIR``) greift."""
    return QSettings(str(config.APP_DATA_DIR / "ui-settings.ini"), QSettings.Format.IniFormat)


def switch_on(schalter: ExtraSwitch) -> bool:
    wert = str(settings().value(schalter.key, "")).lower()
    return wert in ("true", "1") or schalter.default and wert not in ("false", "0")


def set_switch(key: str, on: bool) -> None:
    settings().setValue(key, "true" if on else "false")


def listeners() -> list[tuple[str, ExtraListener]]:
    return [(e.key, e.listener) for e in all_extras() if e.listener is not None and is_enabled(e.key)]


def tell(event: str, *was: Any) -> list[Any]:
    """Ein Ereignis (Methode von ``ExtraListener``) an alle eingeschalteten
    Module; zurück kommen ihre Antworten."""
    antworten = []
    for key, zuhoerer in listeners():
        try:
            antworten.append(getattr(zuhoerer, event)(*was))
        except Exception:  # noqa: BLE001 — ein Modul hält das Programm nie auf
            log.exception("Extra %s: %s", key, event)
    return antworten


def _enabled_key(key: str) -> str:
    return f"extras/{key}/enabled"


def is_enabled(key: str) -> bool:
    """An, bis man es abschaltet — ein neues Modul soll man finden."""
    return str(settings().value(_enabled_key(key), "true")).lower() in ("true", "1")


def set_enabled(key: str, enabled: bool) -> None:
    settings().setValue(_enabled_key(key), "true" if enabled else "false")
