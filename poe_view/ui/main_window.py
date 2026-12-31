"""Hauptfenster: verdrahtet Worker-Signale mit den Widgets (Mockup: docs/ui-mockup.html).

Alle Slots hier laufen im Main-Thread (Qt queued connections aus dem Worker).
Die UI löst API-Arbeit ausschließlich über ``worker.submit(Job)`` aus.

"""

from __future__ import annotations

import gc
import html
import json
import logging
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, Iterator

from PySide6.QtCore import QByteArray, QRect, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QDesktopServices, QGuiApplication,
                           QKeySequence, QMouseEvent, QPixmap, QShortcut)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QProgressDialog, QSizePolicy, QSplitter,
                               QTableView, QToolBar, QToolButton, QVBoxLayout,
                               QWidget)

from poe_view import __version__, config
from poe_view.api.models import (Character, Item, StashTab,
                                 dominant_category, is_ggg_suffix, item_category)
from poe_view.api.ninja import PriceIndex
from poe_view.services import (atlas, cache_backup, cache_writer, data_cache, gem_xp_log,
                               icon_cache, mod_collection, mod_knowledge,
                               league_log, poe2_probe, price_cache,
                               season_log, xp_history, zone_catalog)
from poe_view import extras
from poe_view.extras import loader as extra_files
from poe_view.extras import auto_open, moved
from poe_view.services.copied_mods import CopiedItem, CopiedMods
from poe_view.services.dust import DustCell, dust_cell
from poe_view.services.experience import (death_loss, experience_multiplier, penalty_caption,
                                          time_to_next_level)
from poe_view.services.instance_lock import InstanceLock
from poe_view.services import (find_wishes, good_finds, item_compare, pob_import,
                               priority_score, slot_priorities)
from poe_view.services import (extra_updates, kills_log, map_mods, map_runs, passive_tree,
                               text_recognition, tree_history, update_check, zone_loot_log)
from poe_view.services.zone_watcher import (ZoneWatcher, atlas_points, deaths_since,
                                              is_rest_area, kill_readings,
                                              resolve_client_log_path, zone_stays)
from poe_view.services.api_worker import (ApiWorker, BootstrapJob,
                                          BulkProgress, CheckUpdateJob,
                                          FetchAllItemsJob,
                                          FetchCharacterItemsJob,
                                          FetchCharactersJob, FetchIconJob,
                                          FetchLeaguesJob, FetchModKnowledgeJob,
                                          FetchPassiveTreeJob,
                                          FetchPricesJob, FetchStashItemsJob,
                                          FetchStashListJob, LOGIN_EXPIRED,
                                          LOGIN_NO_TOKEN, LoginJob,
                                          LogoutJob, Poe2ProbeJob)
from poe_view.services.csv_export import export_items, sanitize_filename
from poe_view.ui import compact_browser, copied_mods_box, external_tools, item_location, mod_bar, site_links
from poe_view.ui.help_dialog import HelpDialog
from poe_view.ui.login_prompts import SessionExpiredDialog, WelcomeDialog
from poe_view.ui.character_list import CharacterList
from poe_view.ui.item_detail import ItemDetail
from poe_view.ui.favourites import favourite_rows
from poe_view.ui.gem_progress import gem_progress_of
from poe_view.ui import go_button, good_find_overlay, good_find_sound
from poe_view.ui.leveling_panel import LevelingPanel
from poe_view.ui.mod_album import ModAlbumDialog
from poe_view.ui.window_memory import save_open_windows
from poe_view.ui.xp_graph import GRAPH_SPAN_S, XpPoint, pace_for_next_level
from poe_view.ui import kills_reminder
from poe_view.ui.game_capture import LEFT_OF_ONE, game_is_foreground, grab_game_window
from poe_view.ui.game_command import pass_mouse, send_kills
from poe_view.ui.map_key import MapKey
from poe_view.ui.map_note import MapNote
from poe_view.ui.zone_table import ZoneTableDialog
from poe_view.ui.column_filter import PLACEHOLDER, FilterBar, FilterHeader
from poe_view.ui.offline_bar import OfflineBar
from poe_view.ui.item_table import (COLUMNS, CONFIGURABLE_COLUMNS, DUST_COL, ICON_COL,
                                    MODS_COL, POSITION_COL, PRIORITY_COL, TAB_COL,
                                    VALUE_COL, ItemFilterProxy, ItemTableModel,
                                    compile_search, format_chaos_value)
from poe_view.ui.item_history import (BASE_COL as HISTORY_BASE_COL,
                                      CHARACTER_COL as HISTORY_CHARACTER_COL,
                                      DUST_COL as HISTORY_DUST_COL,
                                      EVENT_COL as HISTORY_EVENT_COL,
                                      ICON_COL as HISTORY_ICON_COL,
                                      NAME_COL as HISTORY_NAME_COL,
                                      STACK_COL as HISTORY_STACK_COL,
                                      TIME_COL as HISTORY_TIME_COL,
                                      VALUE_COL as HISTORY_VALUE_COL,
                                      HistoryEntry, ItemHistoryModel)
from poe_view.ui.item_zoom import ItemZoomDialog
from poe_view.ui.character_sheet import build_character_sheet
from poe_view.ui.paperdoll import EQUIPPED_SLOTS, PaperdollDialog
from poe_view.ui import leveling_view
from poe_view.ui.leveling_view import LevelingWindow
from poe_view.ui.passive_tree_dialog import PassiveTreeDialog
from poe_view.ui.priority_column import PriorityDelegate
from poe_view.ui.settings_dialog import ExtraRow, SettingsDialog
from poe_view.ui.rate_limit_dashboard import RateLimitDashboard
from poe_view.ui.raw_data_viewer import RawDataViewer
from poe_view.ui.slot_priorities import WishDialog
from poe_view.ui.stash_tree import StashTree
from poe_view.ui.theme import (LED_OFFLINE, LED_ONLINE, OFFLINE_COLOR,
                               LED_UNKNOWN, MAP_TYPE, OTHER_TYPE,
                               TYPE_FILTER_COLORS)

log = logging.getLogger(__name__)

# Kantenlänge der Verbindungs-LED in der Statuszeile (§4.41), Peters Maß
# vom 2026-08-13. Steht hier und nicht im Stylesheet-Text, weil derselbe
# Wert zweimal gebraucht wird: als Größe und als halber Eckenradius, der
# aus dem Quadrat einen Kreis macht.
_LED_SIZE = 14


class _SearchField(QLineEdit):
    """Suchfeld, das bei schmalem Fenster nachgibt. Mit fester Breite
    schöbe die Werkzeugleiste die Häkchen dahinter ins "»"-Menü — und eine
    eingeschaltete Begrenzung ("Selection only") muss man sehen können."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumWidth(150)
        self.setMaximumWidth(260)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt-API)
        return QSize(260, super().sizeHint().height())


class _TypeFilterCheckBox(QCheckBox):
    """Checkbox für einen Item-Typ-Filter mit Zusatzgesten (Peter,
    2026-07-28): ein normaler Klick isoliert diesen Typ (alle anderen aus)
    — der weitaus häufigere Wunsch als "nur diesen einen abwählen". Wer
    gezielt einen weiteren Typ zur aktuellen Ansicht hinzufügen oder wieder
    herausnehmen will, hält dafür Strg — das ist das native
    Einzel-Umschalten von QCheckBox, hier nur nicht mehr der Normalfall.
    Strg+Umschalt+Klick sowie Doppelklick setzen wieder alle Typen an
    (zwei Wege zum selben Ziel, beide leicht zu finden). Ohne die eigene
    mouseDoubleClickEvent-Behandlung würde Qt einen Doppelklick als zwei
    normale Klicks werten — der Haken wäre danach unverändert (zweimal
    umgeschaltet) statt zurückgesetzt."""

    solo_requested = Signal()
    reset_requested = Signal()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            mods = event.modifiers()
            if mods & Qt.KeyboardModifier.ControlModifier:
                if mods & Qt.KeyboardModifier.ShiftModifier:
                    self.reset_requested.emit()
                    event.accept()
                    return
                super().mousePressEvent(event)  # normales Einzel-Umschalten
                return
            self.solo_requested.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.reset_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


@dataclass
class _PublishWatch:
    """Buchführung je Charakter für EINE offene Frage: Wovon hängt es ab,
    wann GGG neue Inventardaten veröffentlicht?

    Peter, 2026-08-05: "Evtl. hängt der Refresh auch von irgendwelchen
    anderen Sachen ab, wie aktiv man im Spiel ist oder wieviel Items im
    Inventar sind und nicht, wie wir bisher annehmen, von der Zeit."
    Beantworten lässt sich das nicht aus dem, was bisher protokolliert
    wird — Inhaltsänderungen tauchten nur in der Oberfläche auf, nie im
    Log. Diese Klasse hält die Bezugsgrößen, die eine einzelne Log-Zeile
    pro Änderung braucht, damit sich die Frage nach ein paar
    Spielabenden aus Daten statt aus Vermutungen beantworten lässt
    (dieselbe Reihenfolge wie bei FALLSTRICKE #61/#62/#64: erst messen).
    """

    since: float                      # time.monotonic() der letzten Änderung
    fetches: int = 0                  # Abrufe seitdem
    zone_changes_at: int = 0          # Stand des Zonenwechsel-Zählers damals
    # Der allererste Abruf eines Charakters in einer Sitzung ist keine
    # beobachtete Änderung, sondern nur der Startpunkt — der daraus
    # gemessene Abstand sagt nichts über GGG aus und wird als solcher
    # gekennzeichnet, statt die Auswertung still zu verfälschen.
    from_session_start: bool = True


@dataclass
class _ZoneStay:
    """Ein Aufenthalt in einer Zone, auf der Uhr des Programms
    (``time.monotonic()``) — das laufende Gegenstück zu
    ``zone_watcher.ZoneStay``, das dasselbe aus der Client.txt liest.

    ``until`` ist ``None``, solange der Charakter noch drin ist.
    ``area_id`` ist die technische Gebiets-Kennung; ohne sie (fehlende
    DEBUG-Zeile im Spiel-Log) gilt der Aufenthalt als Kampfzone, siehe
    ``zone_watcher.is_rest_area``."""

    at: float
    until: float | None
    name: str
    area_id: str
    instance: str
    # Der Monsterlevel aus derselben Client.txt-Zeile wie ``area_id``
    # (``zone_watcher._AREA_LINE``). Hier festgehalten statt beim
    # Auswerten nachgeschlagen: Die Beute-Mitschrift schreibt ihn einem
    # Aufenthalt zu, der beim Schreiben oft schon der VORIGE ist
    # (§zone_loot_log) — der Beobachter steht dann längst in der
    # nächsten Zone und kennt deren Level, nicht mehr diesen.
    level: int = 0
    seed: str = ""      # welcher Durchgang der Karte (§map_runs)

    @property
    def resting(self) -> bool:
        return is_rest_area(self.area_id, self.level)


@dataclass
class _XpWatch:
    """Erfahrungs-Fortschritt EINES Charakters für die XP/h-Anzeige (Peter,
    2026-08-10, direkt aus der §4.33-Diagnose entstanden: GGGs Antwort auf
    ``/character/{name}`` trägt ``level``/``experience`` neben den
    Item-Listen, bisher stillschweigend verworfen — kein zusätzlicher
    Request nötig, die Werte kommen ohnehin bei jedem Auto-/Single-Refresh
    mit, solange der Charakter offen ist).

    Rein session-lokal wie ``_PublishWatch`` — ein aus der Datei geladener
    Stand taugt nicht als Basis: ein Levelaufstieg während einer längeren
    Pause vor dem heutigen Sitzungsstart würde sonst als absurd hohe Rate
    ausgewiesen (derselbe Grund wie beim Item-Verlauf, siehe
    ``_log_character_item_history``/``stale_baseline``).

    **Gemessen wird von Veröffentlichung zu Veröffentlichung, nicht bis
    "jetzt"** (Peter, 2026-08-10: "Wir müssen die XP-Berechnung pausieren,
    sobald sie sich nicht mehr ändert"). Die erste Fassung teilte den
    Zuwachs durch die verstrichene Uhrzeit seit dem ersten Abruf — steht
    der Charakter still, wächst dabei nur der Nenner, und die angezeigte
    Rate sinkt, obwohl gar nichts passiert ist.

    Die Messung aus §4.35 zeigt, warum eine simple Pausenerkennung ("seit
    N Sekunden keine Änderung") der falsche Weg gewesen wäre: GGG
    veröffentlicht die Erfahrung in Schüben, in einer Spielstunde nur
    achtmal, mit Abständen von anderthalb bis SIEBZEHN Minuten. Jede
    Schwelle unterhalb von zwanzig Minuten hätte mitten im Spielen
    pausiert, jede darüber die echte Pause zu spät bemerkt.

    Deshalb ohne Schwelle: Der Zeitzähler läuft nur von Veröffentlichung zu
    Veröffentlichung. Hört die Erfahrung auf zu kommen, hört auch die
    gemessene Spanne auf zu wachsen — die Anzeige friert von selbst auf
    ihrem letzten Wert ein, ohne dass irgendwo "pausiert" entschieden
    werden müsste.

    **Und zwar nur über das ZULETZT abgeschlossene Intervall** (Peter,
    2026-08-11: "Ingame wird mir meine momentane XP/h bei 182.3M angezeigt,
    im Tool bei 14.1M"). Die Fassung davor mittelte über die ganze Spanne
    von der ersten bis zur letzten Änderung — das verhinderte zwar, dass
    Zeit NACH der letzten Veröffentlichung verwässert, aber nicht die
    Pausen DAZWISCHEN. An Peters Sitzung nachgerechnet: vier
    Veröffentlichungen in 114 Minuten, darunter eine Lücke von 87 Minuten,
    in der er offensichtlich nicht gespielt hat. Über die ganze Spanne
    ergab das 2,3 Mio./h, über das letzte Intervall 23,8 Mio./h — Faktor
    10,4, und damit genau die Größenordnung, um die seine Anzeige daneben
    lag.

    **Als Nenner zählt die Zeit in KAMPFZONEN seit der vorigen
    Veröffentlichung** (Peter, 2026-09-22, nach einem Abgleich über 110
    Veröffentlichungen gegen seine Client.txt: "vor allem die client.txt
    beachten, da diese 100% zuverlässig die Verweildauer in den Maps
    zurückliefert"). Hideout, Stadt und die Hubs zählen nicht mit — dort
    steht die Erfahrung still, ihre Zeit gehört in keine Rate.

    Der Abgleich zeigte, wo die Regel davor ("die Verweildauer in der
    zuletzt verlassenen Zone, höchstens bis zur vorigen
    Veröffentlichung") danebenlag. Sie traf 97 von 110 Fällen; die
    übrigen 13 verteilten sich auf zwei Muster, die beide aus derselben
    Verengung auf EINE Zone stammen:

    - **Zu niedrig**, wenn die Veröffentlichung nicht zu einem
      Zonenwechsel gehörte (Händler, Identifizieren im Hideout, §4.36):
      Dann teilte sie durch das volle Intervall inklusive Standzeit.
      Real am 2026-09-12 16:58: 2,4 Mio./h angezeigt, 626 s gespielt,
      also 23,9 Mio./h. Faktor 10.
    - **Zu hoch**, wenn zwischen zwei Veröffentlichungen MEHRERE Maps
      lagen: Der ganze Zuwachs fiel der zuletzt verlassenen zu. Real am
      2026-09-13 20:32: 63,6 statt 31,5 Mio./h.

    Beides verschwindet, wenn nicht eine Zone den Nenner stellt, sondern
    die gespielte Zeit im Fenster (``MainWindow._active_seconds``). Die
    alte Regel bleibt als Rückfall, falls die Client.txt keine
    Gebiets-Kennungen führt (sie stehen in DEBUG-Zeilen, siehe
    ``zone_watcher._AREA_LINE``): Ohne sie ließen sich Ruhezonen nicht
    erkennen, und Hideout-Zeit im Nenner wäre schlechter als die
    bisherige Verengung.

    Ein Zwischenstand, der falsch war und den Peter binnen einer Runde
    entlarvt hat ("Hatte gerade 1.53B XP/h"): Zuerst startete die Uhr beim
    ersten Zonenwechsel NACH einer Veröffentlichung — unter der Annahme,
    der Charakter stehe beim Veröffentlichen immer in der Zone, in die er
    gerade zurückgekehrt ist. Peters Protokoll widerlegt das:

    ``22:07:37 Trial of Lingering Pain`` → ``22:07:40 Veröffentlichung``
    → ``22:10:01 Plaza`` → ``22:10:04 Veröffentlichung (+2.192.450)``

    Die Veröffentlichung um 22:07:40 kam, als er längst in der nächsten
    Zone war. Der "erste Zonenwechsel danach" war deshalb nicht der
    Aufbruch, sondern schon wieder der Ausgang — drei Sekunden vor der
    nächsten Veröffentlichung, was 2.192.450 XP auf 3 Sekunden verteilte
    und 2,99 Mrd. XP/h ergab. Die Verweildauer-Regel liefert für dieselbe
    Zeile die 144 Sekunden im Trial und damit 54,8 Mio./h.

    Warum das ohne eine Liste von Städten und Hideouts auskommt: Eine
    Zone, in der nichts verdient wurde, erzeugt beim Verlassen gar keine
    Veröffentlichung (die Erfahrung hat sich ja nicht geändert). Jede
    Veröffentlichung gehört damit von selbst zu einer Zone, in der etwas
    passiert ist. Ohne laufende Zonen-Beobachtung (standardmäßig aus) oder
    wenn eine Veröffentlichung ausnahmsweise nicht auf einen Zonenwechsel
    folgt (Händler, §4.36), fällt die Rechnung auf das volle Intervall
    seit der vorigen Veröffentlichung zurück.

    Schneller als bis zum Ende einer Map geht es nicht: GGG veröffentlicht
    die Erfahrung erst, wenn der Charakter die Map verlässt (in Peters
    Protokoll ausnahmslos beim Betreten des Hideouts, §4.35). Vorher
    existiert die Zahl außerhalb des Spiels nirgends.

    **Der Graph braucht mehr als die Anzeige**, deshalb liegt seit dem
    2026-08-13 zusätzlich ``history`` daneben: je abgeschlossenem
    Abschnitt ein Punkt statt nur der letzten zwei Veröffentlichungen.
    Die ANZEIGE benutzt ihn nicht — sie bleibt bei der zuletzt
    gemessenen Rate, weil ein Mittelwert über drei Stunden etwas anderes
    beantwortet als "wie schnell komme ich gerade voran" (§4.40)."""

    since: float                # time.monotonic() des ersten Abrufs dieser Sitzung
    since_experience: int
    # Wann galt ``current_experience`` zuletzt? Das ist der Anker, den die
    # nächste Sitzung braucht (§4.54): Der Zuwachs SEIT diesem Zeitpunkt
    # gehört in die Maps, die danach gelaufen sind.
    last_snapshot_at: float = 0.0
    level: int = 0
    current_experience: int = 0
    # Die letzten ZWEI beobachteten Änderungen — mehr braucht die Rate über
    # das zuletzt abgeschlossene Intervall nicht. Solange erst eine
    # vorliegt, ist ``previous_change_at`` None und es gibt noch keine Rate.
    previous_change_at: float | None = None
    previous_change_experience: int = 0
    last_change_at: float | None = None
    last_change_experience: int = 0
    # Sekunden, auf die der Zuwachs zu verteilen ist — beim Veröffentlichen
    # einmal festgehalten, damit die Anzeige nicht bei jedem Aufruf neu
    # entscheiden muss, welche Regel gegriffen hat.
    interval_seconds: float | None = None
    # Woher der Nenner kam: "in Kampfzonen" (Regelfall,
    # §_active_seconds), "in der verlassenen Zone" (Rückfall ohne
    # Gebiets-Kennungen) oder "(volles Intervall)". Nur fürs Log — die
    # Anzeige unterscheidet das nicht.
    interval_source: str = "(volles Intervall)"
    # War der Vorgänger dieses Intervalls der Sitzungs-Startwert statt
    # einer echten vorigen Veröffentlichung? Gilt nur für die allererste
    # beobachtete Änderung und nur unter engen Bedingungen, siehe
    # ``MainWindow._baseline_starts_the_interval``. Ebenfalls nur fürs Log.
    interval_from_baseline: bool = False
    # Instanz der Zone, in der dieser Abschnitt verbracht wurde — leer,
    # wenn der Nenner nicht aus einer Verweildauer kam oder die
    # Client.txt keine Kennung liefert. Gruppiert die Balken im Graphen
    # (§4.40).
    interval_instance: str = ""
    # Für den Tooltip des Balkens (§xp_graph.point_tooltip): die
    # Kampfzonen des Abschnitts und die Tode darin.
    interval_zones: tuple = ()
    interval_deaths: int = 0
    # Der Verlauf für den Graphen (§4.40): je abgeschlossenem Abschnitt
    # ein Punkt, begrenzt auf das gezeichnete Zeitfenster. Session-lokal
    # wie alles andere hier — ein aus der Datei geladener Verlauf zeigte
    # nach einer Nacht Pause Balken, die nichts mit dem heutigen Abend zu
    # tun haben.
    history: list[XpPoint] = field(default_factory=list)
    # GGG war seit der letzten Änderung zeitweise nicht erreichbar
    # (§MainWindow._on_offline_changed) — der nächste Abschnitt ist dann
    # unsicher, siehe ``MainWindow._merge_after_outage``.
    outage_since_change: bool = False
    # Ein unsicherer Abschnitt wartet auf den nächsten, um mit ihm
    # zusammengelegt zu werden: sein Anfang (Zeit, Erfahrung) und sein
    # Punkt im Verlauf.
    uncertain_from: tuple[float, int] | None = None
    uncertain_point: XpPoint | None = None


# Listenfelder, die vor dem Vergleich nach der ``id`` ihrer Einträge
# sortiert werden. Reine Vorsichtsmaßnahme: Über 47 aufeinanderfolgende
# Messpunkte aus Peters echter Spielrunde (gem-xp-log.csv, 2026-08-10) war
# die Reihenfolge von ``socketedItems`` AUSNAHMSLOS stabil — die zunächst
# vermutete Reihenfolge-Instabilität ließ sich also NICHT bestätigen. Die
# Sortierung kostet nichts und hält den Vergleich unabhängig davon, bleibt
# aber ausdrücklich unbelegt, damit sie niemand später als gemessene
# Tatsache weiterträgt.
_VOLATILE_LIST_ORDER_FIELDS = ("socketedItems",)

# Gem-Eigenschaften, die sich bei JEDEM Abruf ändern, während gespielt
# wird, ohne dass an der Ausrüstung etwas passiert ist: die Erfahrung der
# Sockel-Gems. DAS war die eigentliche Ursache dafür, dass nach jedem
# Zonenwechsel praktisch die gesamte Ausrüstung türkis aufleuchtete
# (Peter, 2026-08-10, ARCHITEKTUR.md §4.33). Gemessen, nicht vermutet:
# zwischen zwei zwölf Sekunden auseinanderliegenden Abrufen hatten 25 von
# 29 Sockel-Gems neue Erfahrungswerte — jedes sockelbare Ausrüstungsteil
# gilt damit über Pydantics Gleichheit dauernd als "geändert".
#
# Die Gem-STUFE bleibt bewusst im Vergleich: Ein Gem, das tatsächlich
# aufsteigt, ist eine echte Änderung, die Peter sehen soll. Nur der
# Erfahrungsbalken darauf hin fliegt raus.
_VOLATILE_GEM_PROPERTIES = ("Experience",)


# Dasselbe eine Ebene höher, am Item selbst: Flaschen führen in
# ``properties`` mit, wie voll sie gerade sind. Der Wert schwankt beim
# Spielen dauernd, die MAXIMALE Ladungszahl steht in derselben Zeile und
# ändert sich nie (Peter, 2026-08-11: "Flaschen-Ladungen spielen generell
# keine Rolle, da sich die maximale Anzahl nicht ändert und beim Spielen
# die aktuellen Ladungen ständig schwanken"). An einem einzigen Spielabend
# haben Flaschen deshalb viermal grundlos aufgeleuchtet.
#
# Nur DIESE eine Eigenschaft fliegt raus, nicht ``properties`` als Ganzes:
# Dort steht bei Stapeln auch die Stapelgröße, und die ist eine echte,
# anzeigenswerte Änderung.
_VOLATILE_ITEM_PROPERTIES = ("Currently has {0} Charges",)


def _without_volatile_properties(dump: dict) -> None:
    """Entfernt ``_VOLATILE_ITEM_PROPERTIES`` aus ``dump["properties"]``.
    Arbeitet an Ort und Stelle, weil ``dump`` bereits die Kopie aus
    ``model_dump()`` ist — anders als bei den Sockel-Gems, wo das Rohfeld
    unkopiert durchgereicht wird (siehe ``_gem_without_experience``)."""
    properties = dump.get("properties")
    if not isinstance(properties, list):
        return
    dump["properties"] = [p for p in properties
                          if not (isinstance(p, dict)
                                  and p.get("name") in _VOLATILE_ITEM_PROPERTIES)]


def _gem_without_experience(gem: dict) -> dict:
    """``gem`` ohne die Einträge aus ``_VOLATILE_GEM_PROPERTIES`` in
    ``additionalProperties``. Gibt bewusst eine NEUE Dict-Ebene zurück,
    statt zu filtern und zurückzuschreiben: ``model_dump()`` reicht die
    über ``extra="allow"`` mitgeführten Rohfelder unkopiert durch (sie
    sind keine Pydantic-Modelle), eine Änderung an Ort und Stelle würde
    also den zwischengespeicherten Item-Zustand selbst verstümmeln."""
    properties = gem.get("additionalProperties")
    if not isinstance(properties, list):
        return gem
    kept = [p for p in properties
            if not (isinstance(p, dict) and p.get("name") in _VOLATILE_GEM_PROPERTIES)]
    if len(kept) == len(properties):
        return gem
    return {**gem, "additionalProperties": kept}


def _stable_item_dump(item: Item) -> dict:
    """``item.model_dump()``, aber um alles bereinigt, was sich beim
    Spielen ohnehin ständig ändert, bevor zwei Item-Zustände verglichen
    werden: die Erfahrung der Sockel-Gems fällt raus, die Reihenfolge der
    Felder aus ``_VOLATILE_LIST_ORDER_FIELDS`` wird vereinheitlicht.
    Grundlage für ``_diff_character_items`` UND
    ``MainWindow._differing_fields`` — dieselbe Normalisierung an beiden
    Stellen, sonst würde die Diagnose-Zeile aus §4.33 weiterhin
    "geändert" behaupten, obwohl der eigentliche Änderungs-Vergleich das
    längst nicht mehr so sieht.

    Beides kann eine ECHTE Änderung nicht verstecken: Ein Gem, das
    aufgestuft oder ausgetauscht wurde, unterscheidet sich weiterhin in
    seiner Stufe bzw. seiner ``id`` — nur sein Erfahrungsstand und seine
    Position in der umgebenden Liste zählen nicht mehr mit."""
    dump = item.model_dump()
    _without_volatile_properties(dump)
    for feld in _VOLATILE_LIST_ORDER_FIELDS:
        value = dump.get(feld)
        if isinstance(value, list) and value and isinstance(value[0], dict):
            dump[feld] = sorted((_gem_without_experience(entry) for entry in value
                                  if isinstance(entry, dict)),
                                 key=lambda entry: entry.get("id") or "")
    return dump


def _gem_levels(item: Item) -> dict[str, str]:
    """Stufe je Sockel-Gem, ``id`` → Stufe als Rohtext. Grundlage der
    Grün-Hervorhebung aus ``_gem_level_changed``. Rohtext statt ``int``,
    weil hier nur auf Gleichheit geprüft wird: Eine Stufe, die GGG einmal
    anders schreibt, wäre als Zahl ein stiller Ausfall, als Text ein
    sichtbarer Unterschied — und ein Unterschied ist genau das, was die
    Anzeige zeigen soll."""
    levels: dict[str, str] = {}
    for gem in getattr(item, "socketedItems", None) or []:
        if not isinstance(gem, dict):
            continue
        gem_id = gem.get("id")
        if not gem_id:
            continue
        for prop in gem.get("properties") or []:
            if isinstance(prop, dict) and prop.get("name") == "Level":
                values = prop.get("values") or []
                if values:
                    levels[gem_id] = str(values[0][0])
                break
    return levels


def _gem_level_changed(previous: Item, current: Item) -> bool:
    """Ist in ``current`` ein Gem aufgestiegen, das in ``previous`` schon
    steckte? Peter, 2026-08-11: "die Markierungsfarbe für gelevelte Gems
    auf Grün ändern, dann erkennt man sofort dass ein Gem eine Stufe
    aufgestiegen ist."

    Nur Gems, die in BEIDEN Ständen vorkommen, zählen: Ein frisch
    eingesockeltes Gem bringt seine Stufe mit, ohne aufgestiegen zu sein —
    das ist ein Sockelwechsel und bleibt türkis."""
    old = _gem_levels(previous)
    if not old:
        return False
    return any(gem_id in old and old[gem_id] != level
               for gem_id, level in _gem_levels(current).items())


class MainWindow(QMainWindow):
    # Vorrang-Regel des Sweeps: Fächer, die jünger als einen Tag sind,
    # fasst er von sich aus nicht an (dafür reicht der manuelle Refresh
    # völlig). Ist danach KEIN Kandidat mehr übrig — der Normalfall,
    # sobald eine Liga einmal durchgeladen ist —, fällt der Sweep auf den
    # Rundlauf des Stash-Modus zurück, statt stillzustehen
    # (§_pick_auto_sweep_candidate).
    AUTO_REFRESH_MIN_AGE = timedelta(days=1)
    # Spezial-Eltern (UniqueStash/MapStash mit bereits entdeckten Kindern)
    # sind keine ladbaren Einheiten mehr (§_flatten_stashes) und würden vom
    # Sweep nie wieder abgerufen — dabei ist NUR ihr Abruf der Weg, ein neu
    # entstandenes Unter-Fach zu entdecken (die erste Unique einer Kategorie
    # legt eines an) oder ein verschwundenes loszuwerden. Deshalb bekommen
    # sie einen eigenen Vorrang-Takt (§_pick_due_special_parent). 10 Minuten
    # sind bewusst deutlich flotter als der Rundlauf (~100 min bei Peters
    # Truhe): Die Antwort ist winzig (nur die Kinderliste, keine Items) und
    # kostet ~2 der ~128 Sweep-Abrufe pro Stunde (Peter, 2026-09-08).
    SPECIAL_PARENT_REFRESH_AGE = timedelta(minutes=10)
    # Fenster des Death Counters: rollierende 24 h statt Kalendertag
    # (Peter, 2026-09-14: "Die meisten Gamer zocken über Mitternacht
    # hinaus und das ist dann blöd, wenn das zurückgesetzt wird").
    DEATH_WINDOW = timedelta(hours=24)
    # Nur eine kleine Notreserve für manuelle Klicks halten, kein hartes
    # 50/50-Splitting mehr (Peter: "sollte doch eigentlich permanent
    # laufen — Manual-Refresh kann ich ja auch jederzeit machen"). Alle
    # Jobs — auto wie manuell — laufen ohnehin durch dieselbe FIFO-Queue
    # und werden vom Rate-Limiter gleich gedrosselt; die Reserve verhindert
    # nur, dass ein manueller Klick ausgerechnet den letzten freien Request
    # vor einer 429-Sperre wegschnappt.
    AUTO_REFRESH_MIN_HEADROOM = 0.1

    # Stash-Modus bevorzugt gefüllte Fächer (Items > 0) vor leeren — leere
    # sind uninteressant und sollen den Takt nicht mit unnötigen Requests
    # blockieren. Damit ein einmal als leer bekanntes Fach aber nicht für
    # immer unbeachtet bleibt, hängt sich nach jeder vollständigen Runde
    # durch alle AKTUELL gefüllten Fächer automatisch ein einziger
    # zusätzlicher Check für das nächste noch leere Fach an
    # (§_pick_stash_mode_candidate) — reihum nach Fächerreihenfolge, nicht
    # nach Alter, damit ein im Spiel nach vorne verschobenes Fach auch hier
    # schneller wieder drankommt. Bewusst kein fester Anteil (z. B. "jeder
    # 10. Pick"): die Häufigkeit soll sich automatisch an die Truhengröße
    # anpassen (bei 5 gefüllten Fächern alle 5 Picks eins, bei 80 gefüllten
    # alle 80). Keine Sonderbehandlung mehr für bestimmte Positionen
    # (z. B. "immer die vordersten 10") — das soll später über eine
    # Favoriten-Markierung gelöst werden, nicht über einen festen Index.

    # Typ-Filter-Checkboxen: die vier PoE-Rarities, dazu
    # Gem/Currency/Divination Card, Maps und "Sonstige" (OTHER_TYPE) für den
    # Rest (Quest, Prophecy, Relic, Unbekanntes).
    TYPE_FILTER_ENTRIES = (
        (0, "Normal"), (1, "Magic"), (2, "Rare"), (3, "Unique"),
        (4, "Gem"), (5, "Currency"), (6, "Div Card"),
        (MAP_TYPE, "Map"), (OTHER_TYPE, "Other"),
    )

    # Pause zwischen letztem Tastendruck im Suchfeld und dem tatsächlichen
    # Zeilen-Filter — siehe Kommentar bei self._search_debounce.
    SEARCH_DEBOUNCE_MS = 350

    # Ab dieser Item-Anzahl im Liga-Aggregat schaltet die Suche von "live"
    # auf "on demand" um (§_enter_search_all, FALLSTRICKE #40): das
    # komplette ungefilterte Aggregat als Qt-Modell aufzubauen kostet ab
    # hier spürbar (gemessen ~8s bei 200.000 Items) — Peter hat mit 19704
    # Items noch deutlich Luft darunter.
    LIVE_SEARCH_ITEM_LIMIT = 50_000

    # Refresh-Modi, die sich selbst im gerechneten Takt weitertreiben
    # (§_drive_refresh_mode). Nur "pause" gehört nicht dazu — dort ist
    # _drive_refresh_mode ein No-Op.
    #
    # "auto" hing bis 2026-08-21 stattdessen an einem FESTEN 40s-Timer und
    # war damit der einzige Modus, der das Rate-Limit-Budget nicht aus
    # GGGs Headern ausrechnete. An Peters echtem Log gemessen (Sitzung vom
    # 2026-08-21, 00:13-02:30): 195 Charakter-Abrufe, wo unter dem Takt,
    # den Single/Stash längst fahren, 632 hineingepasst hätten; das
    # 300s-Fenster stand im Median bei 8 von 30 Treffern. Siehe
    # ARCHITEKTUR.md §4.8 und FALLSTRICKE #72.
    STEPPING_REFRESH_MODES = ("single", "stash", "auto")

    def __init__(self, progress: Callable[[str], None] | None = None,
                 progress_fraction: Callable[[float], None] | None = None) -> None:
        """``progress`` bekommt vor jedem langsamen Startschritt dessen
        Text, ``progress_fraction`` innerhalb eines Schritts den Anteil
        0..1 — beides für das Startfenster (§4.64,
        ``startup_splash.STEPS``)."""
        super().__init__()
        schritt = progress or (lambda text: None)
        # Nur während des Starts verdrahtet (am Ende von __init__ wieder
        # still): ``_apply_zone_watcher_config`` läuft auch nach dem
        # Settings-Dialog, und dann gibt es kein Startfenster mehr.
        self._start_fraction: Callable[[float], None] = (
            progress_fraction or (lambda anteil: None))
        self.setWindowTitle(f"PoE-VIEW2 v{__version__}")
        # Tooltips auch, wenn das Spiel den Fokus hat. Qt zeigt sie sonst
        # nur im AKTIVEN Fenster — und neben dem Spiel ist PoE-VIEW2 fast
        # nie aktiv (Peter, 2026-12-19: "Ich habe im angefügten Truhenfach
        # keinen Tooltip bekommen", während er spielte).
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.resize(1200, 700)
        # Liga/Typ-Filter/Suche sitzen seit 2026-08-01 in einer eigenen
        # zweiten Toolbar-Zeile (siehe _build_ui). Unter ~740px (real am
        # Fenster gemessen, siehe FALLSTRICKE #55) klappt genau diese
        # Zeile zusammen und versteckt das Suchfeld hinter "…". 800x600
        # (Peter, 2026-08-01: "pragmatisch auf die bekannte Größe") liegt
        # mit Puffer darüber — bewusst kein exaktes Mindestmaß, ein
        # gängiger Standard-Wert für Mindestfenstergrößen.
        self.setMinimumSize(800, 600)

        # Konto-Trennung (Peter, 2026-08-02: "Wenn ich den Account wechsle,
        # habe ich dann meine eigenen Daten?"): `_account_name` ist doppelt
        # belegt — Anzeigename UND Schlüssel, unter dem `_persist_cache`
        # sichert (`data_cache.path_for`). "" bedeutet "auf diesem Rechner
        # war noch nie jemand angemeldet"; ein Logout ändert ihn nicht.
        self._account_name: str = ""
        # Umfang dessen, was für dieses Konto auf der Platte liegt (Maß
        # siehe `_cache_scale`). Grundlage des Überschreibschutzes in
        # `_persist_cache`; 0 heißt "dort liegt nichts Nennenswertes".
        self._persisted_scale: int = 0
        # Schreibt den Datei-Cache in einem eigenen Thread und fasst
        # schnell aufeinanderfolgende Anforderungen zusammen
        # (§cache_writer). Beendet wird er in `closeEvent`.
        self._cache_writer = cache_writer.CacheWriter()
        self._stash_trees: dict[str, list[StashTab]] = {}      # Liga → Baumstruktur
        self._items: dict[str, dict[str, list[Item]]] = {}     # Liga → {stash_id: Items}
        self._last_loaded: dict[str, dict[str, str]] = {}      # Liga → {stash_id: ISO-Zeitstempel}
        self._leaf_stashes: list[StashTab] = []                # abgeflacht, nur aktuelle Liga
        self._all_characters: list[Character] = []             # ligenübergreifend, ungefiltert
        self._current_league: str = ""
        self._prices_asked: set[str] = set()    # §_price_index_of
        self._current_tab_name: str = ""
        self._bulk_dialog: QProgressDialog | None = None
        # Hilfe-Fenster: einmal gebaut, danach wiederverwendet
        # (nicht modal, siehe _open_help_dialog).
        self._help_dialog: HelpDialog | None = None
        self._help_kapitel: tuple[tuple[str, str], ...] = ()    # aus Modulen (§4.88)
        self._bulk_progress: BulkProgress | None = None  # letzter Tick, für den Sekunden-Countdown
        # Aufschlüsselung der Abruf-Gesamtzahl (§_bulk_breakdown). Einmal
        # beim Öffnen des Dialogs berechnet: Die Zusammensetzung steht bei
        # Start des Laufs fest und ändert sich nicht mehr.
        self._bulk_breakdown_rows: list[tuple[int, str]] = []
        self._bulk_next_fetch_at = 0.0   # time.monotonic()-Zeitpunkt des nächsten Bulk-Abrufs
        # Rest der aktuellen Rate-Limit-Zwangspause, gespeist vom
        # Sekunden-Countdown des RateLimitManagers (§_on_rate_limit_changed).
        # 0 = keine Sperre aktiv.
        self._rate_limit_wait_until = 0.0
        self._showing_aggregate = False
        self._search_all_active = False        # Suchfeld → liga-weite Ansicht aktiv
        # Charakter, der vor der liga-weiten Suche zu sehen war (Rückkehrziel
        # neben _current_stash_id/_current_stash_selection).
        self._search_return_character: str | None = None
        # Zwischengespeichertes, UNGEFILTERTES Aggregat für die "on demand"-
        # Suche (§_enter_search_all/_run_large_search) — None = normaler
        # Live-Modus. Nur gesetzt, solange eine Suche über ein Aggregat
        # oberhalb LIVE_SEARCH_ITEM_LIMIT aktiv ist.
        self._large_search_items: tuple[list[Item], list[str],
                                        list[int | None], list[str | None]] | None = None
        self._current_stash_id: str | None = None  # zuletzt gewähltes Fach (Rückkehrziel)
        # Was die Tabelle gerade zeigt, für die Markierung in beiden Listen
        # (§_mark_shown): Fach-IDs und Charaktername.
        self._shown_view: tuple[tuple[str, ...], str | None] = ((), None)
        # Mehrfachauswahl im Stash-Baum (Peter, 2026-08-02): Liste der
        # ausgewählten Blatt-Fach-IDs, solange diese Ansicht aktiv ist, sonst
        # None. BEWUSST getrennt von `_current_stash_id`/`_current_tab_name`
        # — die bleiben bei einer Mehrfachauswahl unverändert (zeigen weiter
        # auf das zuletzt EINZELN angeklickte Fach), damit die Refresh-Modi
        # "Single"/"Stash" und der Zonenwechsel-Trigger unbeeinflusst davon
        # weiterlaufen (ToDo.md). Siehe `_show_stash_selection`.
        self._current_stash_selection: list[str] | None = None
        self._character_items: dict[str, list[Item]] = {}       # Charaktername → Ausrüstung+Inventar
        self._character_items_loaded: dict[str, str] = {}       # Charaktername → ISO-Zeitstempel
        self._current_character_name: str | None = None         # gerade angezeigter Charakter
        # Fürs Leveling-Feld angepinnt (§4.65): Das Feld zeigt dann ihn,
        # egal was ausgewählt ist, und er wird bei jedem Zonenwechsel
        # abgefragt. ``None``: Das Feld folgt der Auswahl wie bisher.
        self._pinned_character: str | None = None
        # Gute Funde je Charakter (§4.66): Item-Kennung → Urteil, solange
        # das Item im Inventar liegt. Nur im Speicher — nach einem
        # Neustart ist der Moment vorbei, in dem es zählte.
        self._good_finds: dict[str, dict[str, good_finds.Verdict]] = {}
        # Kennungen, die in dieser Sitzung getragen bzw. schon als Fund
        # gemeldet wurden (§_note_good_finds).
        self._worn_ids: set[str] = set()
        self._announced_ids: set[str] = set()
        # Prioritätenlisten je Platz (§4.69), je Konto beim ersten Bedarf.
        self._slot_priorities: dict[str, slot_priorities.SlotPriorities] = {}
        self._slot_priorities_account: str | None = None
        # Doppelklick auf einen Char ohne Cache-Treffer: die Paperdoll öffnet
        # sich erst, sobald FetchCharacterItemsJob (vom vorangehenden
        # Einzelklick ausgelöst, siehe _on_character_selected) fertig ist.
        self._paperdoll_pending_char: str | None = None
        self._priorities_pending_char: str | None = None
        self._copied_mods = CopiedMods()
        # Divination-Card-Artwork, das noch über FetchIconJob unterwegs ist
        # (URL, Ziel-ItemZoomDialog) — siehe _request_card_art/_on_icon.
        self._pending_card_art: tuple[str, ItemZoomDialog] | None = None
        self._worker_busy = False
        self._price_indexes: dict[str, PriceIndex] = {}  # Liga → PriceIndex (Cache-Hit oder Worker-Ergebnis)
        # Startwert True: der bestehende `_current_league`-Guard blockiert den
        # Auto-Refresh ohnehin, bis eine Liga aktiv ist (was einen
        # erfolgreichen Login voraussetzt) — dieses Flag greift nur für den
        # Fall, dass der Token MITTEN in der Session abläuft (`login_required`
        # setzt es dann auf False, `logged_in` wieder auf True).
        self._logged_in = True
        self._auto_refresh_counts: dict[str, int] = {}  # Liga → auto-aktualisierte Tabs (Session)
        self._auto_refresh_counted: dict[str, set[str | int]] = {}  # Liga → Truhenplätze (§_count_silent_refresh)
        # Refresh-Modus: "auto" (Standard) | "single" | "stash" — siehe
        # _drive_refresh_mode. Nicht persistiert, startet nach jedem
        # Neustart bewusst wieder bei "auto" (keine Überraschung durch
        # volles Tempo direkt nach dem Programmstart).
        self._refresh_mode = "auto"
        self._refresh_mode_pending = False  # schon ein eigener Job in der Queue?
        self._refresh_mode_next_due = 0.0  # time.monotonic()-Zeitpunkt des nächsten Takts
        # Policy-Name des ZULETZT VOM MODUS SELBST gesehenen Requests — nicht
        # der globale rate_limiter._last_policy, der von JEDEM Request (auch
        # einem dazwischengefunkten Klick auf einen anderen Endpunkt)
        # überschrieben werden kann (§steady_pace_interval_s).
        self._refresh_mode_policy: str | None = None
        self._stash_mode_round_picks = 0  # normale Picks seit dem letzten Coverage-Pick
        self._stash_mode_coverage_cursor = 0  # Rundlauf-Index durch die leeren Fächer, §_pick_stash_mode_candidate
        self._stash_mode_list_refresh_due = False  # nächster Tick lädt die Fach-LISTE neu, §_drive_refresh_mode
        # Fächer, die GGG mit 404 beantwortet hat, je Liga (§4.50). Sie
        # fallen aus dem automatischen Rundlauf; ein bewusster Klick
        # versucht es weiterhin, und ein geglückter Abruf nimmt sie wieder
        # auf. Sitzungslokal und bewusst nicht im Cache: Ob es das Fach
        # gibt, entscheidet GGG, nicht unser letzter Programmlauf.
        self._missing_stashes: dict[str, set[str]] = {}
        # Auto-Modus wechselt sich Takt für Takt zwischen seinen zwei
        # Pflichten ab (offene Ansicht / Sweep) — §_maybe_auto_refresh.
        # Startet bei der offenen Ansicht: Die sieht der Nutzer, sie soll
        # nicht erst einen Takt später anspringen.
        self._auto_next_is_sweep = False
        # Nicht-modale Login-Dialoge (§4.47). Als Attribut, weil wir sie
        # später wiederfinden müssen: schließen nach einem geglückten
        # Login, und beim Ablauf-Popup verhindern, dass sich mehrere
        # stapeln. Am Leben hält sie seit 2026-08-22 das Hauptfenster als
        # Elternteil, nicht mehr diese Referenz.
        self._welcome_dialog: WelcomeDialog | None = None
        self._session_expired_dialog: SessionExpiredDialog | None = None
        # Angeklicktes Fach, das im Stash-Modus als nächstes drankommen soll
        # (§_prioritise_selection_in_refresh_mode) — vordrängeln statt sofort feuern.
        self._refresh_mode_priority_id: str | None = None
        self._raw_data_viewer: RawDataViewer | None = None
        # Eigene Instanz derselben Klasse für den PoE2-Abzug (§4.43): Der
        # Betrachter oben wird bei jedem Tab-Wechsel überschrieben und
        # nähme den Abzug beim ersten Klick im Baum wieder mit.
        self._poe2_viewer: RawDataViewer | None = None
        self._zone_watcher: ZoneWatcher | None = None
        # Tode aus der Client.txt: Charaktername → Zeitpunkte (naive lokale
        # Zeit, wie das Spiel sie schreibt). Beim Anlegen des Watchers mit
        # den letzten 24 h aus der Datei gefüllt (§_apply_zone_watcher_config),
        # danach live ergänzt (§_on_death_seen). Quelle ist bewusst die
        # Client.txt und NICHT die XP-Deltas — ein Tod in einem langen
        # Messfenster verschwindet im Netto (FALLSTRICKE #83).
        self._deaths: dict[str, list[datetime]] = {}
        # Messung zu Peters offener Frage, wovon GGGs Veröffentlichung
        # abhängt (§_PublishWatch). Der Zonenwechsel-Zähler ist global,
        # die Buchführung pro Charakter.
        self._zone_changes = 0
        self._last_zone_at: float | None = None
        # Der vorletzte Zonenwechsel: Sein Abstand zum letzten ist die
        # Verweildauer in der gerade verlassenen Zone — der Nenner der
        # XP-Rate (§_XpWatch).
        self._previous_zone_at: float | None = None
        # Kennung der Gebiets-INSTANZ zu diesen beiden Zeitpunkten
        # (ZoneWatcher.last_instance_id). Sie unterscheidet "zurück in
        # dieselbe Map" von "nächste Map gleichen Namens" — am Zonennamen
        # allein ist das NICHT zu erkennen (§4.40).
        self._last_zone_instance = ""
        self._previous_zone_instance = ""
        self._last_zone_name = ""
        # Die Aufenthalte des laufenden Betriebs (§_ZoneStay): Aus ihnen
        # kommt der Nenner der XP-Rate — die Zeit in KAMPFZONEN seit der
        # vorigen Veröffentlichung (§_active_seconds). Begrenzt auf das
        # Graph-Fenster; ältere Aufenthalte kann keine Rate mehr brauchen.
        self._zone_stays: list[_ZoneStay] = []
        # Der Zuwachs des laufenden Abrufs, zwischen den beiden Signalen
        # abgelegt: ``character_items_loaded`` kennt die Items,
        # ``character_snapshot_loaded`` die Erfahrung — und beide
        # gehören zu EINER Veröffentlichung (§zone_loot_log). Die
        # Reihenfolge ist fest (``ApiWorker`` sendet sie unmittelbar
        # nacheinander), ein ``None`` heißt "nichts Verwertbares".
        self._pending_loot: dict[str, zone_loot_log.Tally | None] = {}
        # /kills (§_on_kills_reported): letzte Ablesung dieser Sitzung als
        # (Zähler, Zeitpunkt) und die Kampfzonen seither.
        self._kills_last_reading: tuple[int, datetime] | None = None
        self._kills_zones: list[str] = []
        self._kills_last_seed = ""
        self._kills_popup = None
        self._find_overlay = None           # §_show_good_find_overlay
        self._extra_items_at = float("-inf")        # §_request_items_for_extra
        self._auto_open = auto_open.AutoOpen()
        self._go_on = self._load_go_on()    # GO-Knopf für /kills (§go_button)
        self._go_button = None
        self._map_key = MapKey(self._on_map_key, self._map_key_wanted, self._on_status, self)
        self._map_note = None               # §_keep_map_mods
        self._map_runs: list[map_runs.MapRun] = []      # §_runs_with_mods
        self._zone_table_timer = QTimer(self)       # §_zone_table_due
        self._zone_table_timer.setSingleShot(True)
        self._zone_table_timer.setInterval(300)
        self._zone_table_timer.timeout.connect(self._zone_table_due)
        # Die Karte (Gebiet, Seed), in der zuletzt /kills beantwortet bzw.
        # die Mods gelesen wurden (§_map_key_wanted).
        self._map_with_kills = self._map_with_mods = ("", "")
        # Speedruns (§_maybe_remind_kills): die Serie der letzten Kampfzone
        # bzw. des letzten Startpunkts, und je Serie das Häkchen im
        # Erinnerungsfenster — gemerkt, solange das Programm läuft.
        self._kills_series: str | None = None
        self._kills_speedrun: dict[str, bool] = {}
        # Wann hat GGG fuer diesen Charakter zuletzt etwas
        # veroeffentlicht? Der Anfang des Abschnitts, den die naechste
        # Zeile der Beute-Mitschrift abdeckt (§zone_loot_log.Row.interval).
        self._last_publication_at: dict[str, float] = {}
        # Zeitpunkte der Händler-Ereignisse (``time.monotonic()``), für
        # die Beute-Mitschrift. Nur so weit zurück, wie ein Abschnitt
        # lang werden kann — alles Ältere kann in keiner Zeile mehr
        # auftauchen.
        self._vendor_events: list[float] = []
        self._publish_watch: dict[str, _PublishWatch] = {}
        self._xp_watch: dict[str, _XpWatch] = {}
        # Aus der Datei geholte Verläufe (§4.44), erst beim ersten
        # gebrauchten Charakter gelesen. ``None`` = noch nicht gelesen,
        # damit ein fehlender Stand nicht bei jedem Charakter erneut
        # einen Dateizugriff auslöst.
        self._restored_xp_history: dict[str, list[XpPoint]] | None = None
        # Offline-Phasen für den XP-Graphen (§_outage_phases): [Anfang,
        # Ende oder None] auf der Uhr time.monotonic(). ``None`` = noch
        # nicht aus der Datei geholt.
        self._outages: list[list] | None = None
        # Der zuletzt gesehene Erfahrungsstand der VORIGEN Sitzung, Anker
        # des Rückblicks (§_estimated_points). ``None`` = noch nicht
        # gelesen, wie beim Verlauf darüber.
        self._last_seen: dict[str, tuple[int, float]] | None = None
        # Die Client.txt, aus der der Rückblick die Map-Zeiten holt —
        # dieselbe Datei, die der Watcher live liest. ``None``, solange
        # die Zonen-Beobachtung aus ist (dann gibt es keinen Rückblick).
        self._client_log_path: Path | None = None
        # Leveling-Plan (§4.60.14): Level je Charakter beim letzten Abruf und
        # live aus der Client.txt; der Charakter, dem Statusleiste und
        # Mini-Fenster folgen; das Mini-Fenster selbst.
        self._api_levels: dict[str, int] = {}
        self._live_levels: dict[str, int] = {}
        self._leveling_char = ""
        self._leveling_window: LevelingWindow | None = None
        self._tree_refetch_requested = False     # §4.60.15, einmal je Sitzung
        # Charakter-Item-Verlauf (Peter, 2026-08-02): letzte 120 Items, die
        # neu im Inventar aufgetaucht oder daraus verschwunden sind — über
        # ALLE Charaktere hinweg, unabhängig davon, welcher gerade angezeigt
        # wird (appendleft: Zeile 0 = jüngstes Ereignis, siehe item_history.py).
        self._item_history: deque[HistoryEntry] = deque(maxlen=120)
        # Charaktere, für die in DIESER Sitzung schon einmal ein Stand
        # eintraf. Erst ab dem zweiten Abruf ist ein Vergleich sinnvoll —
        # ein aus der Datei geladener Stand kann wochenalt sein. Gilt für
        # BEIDE Auswertungen des Vergleichs: den Verlauf
        # (§_log_character_item_history) und die Türkis-/Grau-Hervorhebung
        # (§_show_character_items). Der Vergleich ist entweder gültig oder
        # nicht — an welcher Stelle sein Ergebnis landet, ändert daran
        # nichts.
        self._session_fetched_chars: set[str] = set()
        # Zuletzt angezeigter Tabelleninhalt und der Zeitpunkt, seit dem er
        # unverändert ist — Grundlage des "unchanged for X" in der
        # Statuszeile (§_note_view_updated).
        self._view_signature: int | None = None
        self._view_content_since: datetime | None = None
        # Davon die Sekunden, in denen der Hintergrund-Refresh gar nicht
        # abgefragt hat (Rate-Limit-Pause, Pause-Modus, …). Sie zählen
        # nicht als "geprüft und unverändert" (§_tick_unchanged_accounting).
        self._unchanged_idle_s = 0.0
        self._offline = False  # GGG nicht erreichbar (Wartung am Patchday)
        # Eine andere Instanz bewirtschaftet dieses Konto bereits — dann
        # läuft diese hier nur lesend (§_claim_account, instance_lock.py).
        self._account_lock: InstanceLock | None = None
        self._read_only = False
        self._live_leagues: set[str] | None = None  # letzte /account/leagues-Antwort; None = noch unbekannt
        # Die Mod-Sammlung (§4.52). Bis zum Laden leer — ohne Kontonamen
        # gibt es keine Datei, und das ist der Zustand vor dem Login.
        self._mod_collection = mod_collection.ModCollection()
        # Echte Tier-Leitern aus RePoE (§4.53) — None, solange nichts
        # geladen ist (kein Cache, noch kein Download gelungen) oder noch
        # gar keine Antwort da ist. Rein lesend verwendet: Album
        # (§4.53.1–4.53.5), Balken und Tier-Etikett am Item (§4.53.4).
        self._mod_knowledge: mod_knowledge.Knowledge | None = None
        # Unique-Fassungen von Path of Building (§4.74): erkennt Legacy-Uniques.
        self._unique_variants = None
        # "full" = alles einlesen, "backfill" = nur Tier-Belege und/oder
        # Hauptwerte nachtragen, "rebuild" = Zaehlstaende neu aufbauen
        # (§_restore_mod_collection).
        self._mod_seed_mode = "full"
        # Items, die noch in die Sammlung müssen. Der Cache liefert beim
        # Start knapp 60.000 auf einmal; sie in einem Rutsch einzulesen
        # kostet gemessen 1,3 Sekunden, und die stünde das Fenster still.
        self._mod_seed_queue: list[Item] = []
        self._mod_saved_at = 0.0
        schritt("Loading saved data…")
        self._restore_cached_data()
        schritt("Backing up saved data…")
        self._backup_cached_data()
        schritt("Loading mod collection…")
        self._restore_mod_collection()

        self.worker = ApiWorker()
        # BootstrapJob muss als ERSTER Job in der Queue landen — vor jedem
        # Job, den `_build_ui()` (z. B. über `_populate_cached_leagues()` →
        # `_on_league_changed`) synchron mit-auslöst. Sonst würde ein
        # ungeloggter FetchStashListJob vor dem Bootstrap laufen, mit einem
        # HTTP-Client ohne gesetzten Token — GGG antwortet mit 401, unser
        # AuthError-Handler löscht daraufhin den (eigentlich gültigen!)
        # gespeicherten Token, und Bootstrap findet ihn dann schon gelöscht
        # vor. Real beobachtet: Rückfrage "warum wird mein Token
        # zwischendurch invalid, sollte doch Stunden gültig sein" — der Token
        # war nie wirklich abgelaufen, wir haben ihn uns selbst zerstört
        # (FALLSTRICKE #30). `submit()` ist eine reine Queue-Operation und
        # funktioniert bereits vor `worker.start()`.
        self.worker.submit(BootstrapJob())
        # Anders als Bootstrap spielt die Reihenfolge hier keine Rolle:
        # Das RePoE-Mod-Wissen braucht keinen Login und hängt an nichts,
        # was `_build_ui()` auslöst — es darf irgendwo in der Warteschlange
        # stehen, Hauptsache es läuft einmal pro Start (§FetchModKnowledgeJob).
        self.worker.submit(FetchModKnowledgeJob())

        # Vor `_build_ui()`: Schon der Aufbau kann Charaktere und Fächer
        # aus dem Cache einsetzen, und dabei soll die Auswahl greifen.
        self._pending_view = self._load_pending_view()
        schritt("Building window…")
        self._build_ui()
        # Update-Hinweis (§4.57): nur in der .exe — wer aus dem Quellcode
        # startet, hat Git — und nur, solange die Einstellung an ist. Nach
        # ``_build_ui()``, das die Module lädt.
        if config.RUNNING_AS_EXE and self._load_update_check_enabled():
            self.worker.submit(CheckUpdateJob(self._extras_to_check()))
        # Fenster wie beim letzten Beenden — Lage, Größe, maximiert (Peter,
        # 2026-10-02). Nach `_build_ui()`, damit die Voreinstellung aus
        # `resize()` überschrieben wird, nicht umgekehrt.
        self._restore_window_geometry()
        # Nach `_build_ui()` (Liste und Feld müssen stehen) und nach
        # `_restore_cached_data()` (das Konto muss feststehen, §4.65).
        self._load_pinned_character()
        # NACH `_build_ui()` (die Anzeige muss stehen), aber VOR
        # `worker.start()`: Bis dahin ist die Job-Queue nur gefüllt, nicht
        # abgearbeitet — die von `_build_ui()` mit eingereihten Daten-Jobs
        # sehen das Ergebnis dieser Zeile also noch, auch wenn sie vorher
        # abgeschickt wurden.
        self._claim_account(self._account_name)
        self._connect_worker()
        self.worker.start()
        schritt("Starting zone tracking…")
        self._apply_zone_watcher_config(*self._load_zone_watcher_config())
        if self._go_on:
            self._map_key.start(self._load_map_key())

        # Sekündliches Ticken der Countdown-Anzeige — und zugleich der
        # Herzschlag, an dem alle taktenden Modi hängen
        # (§_drive_refresh_mode). Peter: "ca. 5 Minuten gewartet ohne dass irgendwas
        # passiert ist" — ohne sichtbaren Countdown ist von außen nicht zu
        # unterscheiden, ob der Timer noch läuft oder der nächste Tick aus
        # gutem Grund (Rate-Limit, Token abgelaufen, …) nichts tut.
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._update_auto_refresh_countdown)
        # Die Uhr in der Toolbar hängt am selben Sekundentakt — ein
        # zweiter Timer für dieselbe Frequenz wäre reine Verschwendung.
        self._countdown_timer.timeout.connect(self._update_clock)
        # Ebenso die Buchführung hinter "unchanged for X": Sie muss
        # sekündlich mitzählen, weil sich zwischen zwei Neuaufbauten der
        # Tabelle keine Aussage darüber gewinnen lässt, ob in der
        # Zwischenzeit überhaupt abgefragt wurde.
        self._countdown_timer.timeout.connect(self._tick_unchanged_accounting)
        self._countdown_timer.start()
        self._update_auto_refresh_countdown()
        self._update_clock()
        self._start_fraction = lambda anteil: None

    # ------------------------------------------------------------------ #

    # Settings-Schlüssel: welches Konto war zuletzt aktiv (siehe
    # _restore_cached_data/_on_logged_in) — persistiert in ui-settings.ini,
    # NICHT im Daten-Cache selbst, weil er schon vor dem allerersten
    # Cache-Zugriff gebraucht wird (kalter Start kennt den Account-Namen
    # sonst erst nach dem asynchronen /profile-Aufruf, siehe unten).
    _ACCOUNT_SETTING_KEY = "account/last_active"

    def _restore_cached_data(self) -> None:
        """Lädt den letzten Daten-Cache (überlebt einen Neustart) — rein in-memory.

        Das Rendern übernimmt der normale Ablauf, sobald eine Liga aktiv
        wird (_on_league_changed → _activate_stash_tree), genau wie bei
        frisch von der API geladenen Daten.

        Konto-Trennung (Peter, 2026-08-02): welches Konto geladen wird,
        muss VOR dem Bootstrap/Login feststehen, sonst gäbe es beim Start
        keine Offline-Ansicht (die läuft komplett ohne Netzwerk, ein
        Warten auf den account-liefernden /profile-Aufruf würde sie
        kaputt machen). Die letzte bekannte Kontokennung kommt deshalb aus
        `ui-settings.ini`, nicht aus einem API-Aufruf.

        Fehlt der Hinweis (erster Start nach dieser Funktion, oder ganz
        neue Installation) ODER existiert die kontospezifische Datei noch
        NICHT (real beobachtet, Peter 2026-08-02: eine kurze erste Sitzung
        schrieb den Hinweis bereits über `_on_logged_in`, ohne dass
        `_persist_cache()` je gelaufen wäre — jeder weitere Start versuchte
        danach nur noch die fehlende Datei und gab auf, obwohl die alte,
        52 MB große `data-cache.json` unverändert daneben lag), fällt das
        auf den alten, kontounabhängigen Pfad zurück. Übernommen wird er
        aber NUR, wenn sein eigener gespeicherter `account_name` zum
        Hinweis passt (oder gar kein Hinweis existiert) — sonst würde ein
        ECHTER Kontowechsel, dessen neue Datei aus einer kurzen Sitzung
        noch fehlt, fälschlich wieder die Daten des VORHERIGEN Kontos
        zeigen. Migration ohne Kopier-/Löschcode: der nächste
        `_persist_cache()`-Aufruf schreibt bereits in die neue,
        kontospezifische Datei; die alte bleibt unverändert liegen.
        """
        hint = str(self._settings().value(self._ACCOUNT_SETTING_KEY, ""))
        cached = (data_cache.load(data_cache.path_for(hint), on_progress=self._start_fraction)
                  if hint else None)
        if cached is None:
            legacy = data_cache.load()
            if legacy is not None and (not hint or legacy.account_name == hint):
                cached = legacy
        if cached is None:
            return
        self._account_name = hint or cached.account_name
        self._all_characters = cached.characters
        # Ältere Caches liegen noch flach vor (Ordner-Inhalte auf oberster
        # Ebene, teils zusätzlich im Ordner) — beim Laden einmal aufräumen,
        # sonst zeigt der Baum bis zum nächsten Listen-Refresh die alte,
        # falsche Reihenfolge samt Dubletten (§_nest_folder_members).
        self._stash_trees = {league: self._nest_folder_members(tree)
                             for league, tree in cached.stash_trees.items()}
        self._items = cached.items_by_league
        self._last_loaded = cached.last_loaded
        self._character_items = cached.character_items
        self._character_items_loaded = cached.character_items_loaded
        self._persisted_scale = self._scale_of(cached)
        log.info("Daten-Cache geladen: %d Charaktere, %d Liga(en), Umfang %d",
                 len(cached.characters), len(cached.stash_trees),
                 self._persisted_scale)
        self._freeze_heap()

    @staticmethod
    def _freeze_heap() -> None:
        """Die geladenen Daten aus Pythons Speicherbereinigung herausnehmen.

        Peter, 2026-10-06: "Am meisten stört mich, dass das Programm beim
        Abruf der Daten kurz freezed und man mitten in der Bewegung
        verharren muss." Gemessen an seinem Cache (59.220 Items): Python
        bewacht danach 1,9 Mio. Objekte, eine volle Bereinigung dauert
        470 ms und hält dabei JEDEN Thread an — sie springt von selbst an,
        sobald genug neue Objekte entstanden sind, also gern beim
        Verarbeiten eines Abrufs. ``gc.freeze()`` schiebt alles Lebende in
        eine Generation, die die Bereinigung nicht mehr durchsucht: danach
        0 ms. Freigegeben wird trotzdem, sobald niemand mehr ein Objekt
        hält (Referenzzählung); nur Kreise unter eingefrorenen Objekten
        räumt niemand mehr auf — darum vorher die jüngste Generation.

        Zwei Fallen, beide im laufenden Programm gemessen, nicht in der
        Einzelprobe: Ein VOLLES ``gc.collect()`` davor und
        ``gc.get_freeze_count()`` danach kosteten je rund 90 ms — die
        Zählung geht jedes eingefrorene Objekt einzeln durch. Beides hätte
        die Pause, die das Einfrieren vermeiden soll, bei jedem Abruf
        wieder eingeführt. ``gc.collect(0)`` und ``gc.freeze()`` selbst
        kosten 0,0 ms."""
        gc.collect(0)
        gc.freeze()

    # Wie viele Items je Scheibe in die Sammlung wandern. 4000 kosten
    # gemessen rund 0,09 s — kurz genug, dass zwischen zwei Scheiben
    # Mausklicks und Zeichnen drankommen, groß genug, dass Peters Bestand
    # in gut einer Sekunde durch ist.
    _MOD_SEED_SLICE = 4000

    # Höchstens einmal pro Minute schreiben. Die Datei ist rund 1,5 MB
    # groß; sie nach jedem geladenen Fach neu zu schreiben wäre dieselbe
    # Verschwendung, wegen der der Daten-Cache seinen ``cache_writer`` hat.
    _MOD_SAVE_INTERVAL_S = 60.0

    def _mod_mark_for(self, item: Item, owner: str | None = None):
        """Die Balkenspalte für DIESES Item (§4.52.2), eingefärbt nach der
        Prioritätenliste von ``owner`` (Character-Viewer) oder des
        Charakters, für den gerade gemessen wird (§4.69).

        Nur noch die Verdrahtung — gebaut wird sie in ``ui/mod_bar.py``.
        Sie stand hier, solange sie aus zwei Zeichen bestand; mit dem
        gezeichneten Balken kamen Farben, Zellenzahl und die Klemmung der
        Ränder dazu, und das ist eine eigene Sache mit eigenen Tests."""
        return mod_bar.mark_for(self._mod_collection, item, self._mod_knowledge,
                                self._rating_for(item, owner), self._copied_mods.find(item))

    def _mod_tail_for(self, item: Item):
        """Das Tier-Etikett hinter jeder Mod-Zeile DIESES Items (§4.53.4)
        — ``None``-sicher: ohne geladenes Mod-Wissen bleibt es leer."""
        return mod_bar.tail_for(item, self._mod_knowledge, self._copied_mods.find(item))

    def _restore_mod_collection(self) -> None:
        """Die Sammlung des aktiven Kontos holen und, falls sie noch leer
        ist, aus dem Cache füllen (§4.52).

        Die Erstbefüllung läuft in Scheiben über den Ereignis-Zyklus statt
        in einem Rutsch: 59.249 Items sind gemessen 1,3 Sekunden, und ein
        Fenster, das beim Start eine Sekunde steht, ist genau die Sorte
        Ruckler, über die Peter sich ohnehin beschwert."""
        if not self._account_name:
            return
        pfad = mod_collection.path_for(self._account_name)
        self._mod_collection = mod_collection.load(pfad)
        self._mod_collection.copied = self._copied_for_counting
        if self._mod_collection.needs_rebuild:
            # Ein Stand aus Aufbau <= 6 zaehlte jeden Abruf als Sichtung
            # (§4.52.7). Die alte Datei bleibt daneben liegen, die Zahlen
            # werden aus dem Cache neu gezaehlt — jedes Item genau einmal;
            # nur ``first_seen`` ueberlebt in den Huellen.
            alt = mod_collection.retire(pfad)
            self._mod_seed_queue = list(self._all_cached_items())
            self._mod_seed_mode = "rebuild"
            log.info("Mod-Sammlung aus Aufbau vor 7 — Zaehlstaende werden aus "
                     "%d Cache-Items neu aufgebaut, alte Datei liegt unter %s.",
                     len(self._mod_seed_queue), alt)
            QTimer.singleShot(0, self._seed_mod_collection_slice)
            return
        if len(self._mod_collection):
            log.info("Mod-Sammlung geladen: %s",
                     mod_collection.summary(self._mod_collection))
            if self._mod_collection.needs_recategorize or self._mod_collection.links_removed:
                try:
                    kopie = mod_collection.keep_copy(pfad)
                except OSError:
                    log.warning("Mod-Sammlung: Kopie vor dem Umbau nicht angelegt",
                                exc_info=True)
                    kopie = None
                log.info("Mod-Sammlung wird auf Aufbau %d gebracht, alter Stand unter %s.",
                         mod_collection.VERSION, kopie)
            if self._mod_collection.needs_recategorize:
                # Aufbau 9 (FALLSTRICKE #109): 14 Basen lagen unter Body
                # Armour. VOR ``clear_new``, sonst stünde eine neu
                # angelegte Hauptwert-Zeile im Album als Fund da.
                umgebucht = self._mod_collection.recategorize(self._all_cached_items())
                log.info("Mod-Sammlung: %d Belege aus Body Armour in die richtige "
                         "Kategorie umgebucht.", umgebucht)
            self._mod_collection.clear_new()
            # Ein Stand aus der Zeit vor den Tier-Belegen (§4.52.4) oder
            # vor den Hauptwerten (§4.52.8) kennt sie nicht. Nachtragen
            # statt neu einlesen: Neu einlesen zaehlte jede Sichtung ein
            # zweites Mal, und das liesse sich nie wieder herausrechnen.
            self._mod_backfill_tiers = not self._mod_collection.has_tier_evidence()
            self._mod_backfill_stats = not self._mod_collection.has_base_stats()
            if self._mod_backfill_tiers or self._mod_backfill_stats:
                self._mod_seed_queue = list(self._all_cached_items())
                self._mod_seed_mode = "backfill"
                if self._mod_seed_queue:
                    log.info("Mod-Sammlung ohne %s — %d Items aus dem Cache "
                             "werden dafuer nachgelesen.",
                             " und ".join(w for w, fehlt in (
                                 ("Tier-Belege", self._mod_backfill_tiers),
                                 ("Hauptwerte", self._mod_backfill_stats)) if fehlt),
                             len(self._mod_seed_queue))
                    QTimer.singleShot(0, self._seed_mod_collection_slice)
            else:
                self._book_copied_mods(self._all_cached_items())
            return
        self._mod_seed_queue = list(self._all_cached_items())
        self._mod_seed_mode = "full"
        if self._mod_seed_queue:
            log.info("Mod-Sammlung ist leer — %d Items aus dem Cache werden "
                     "in Scheiben nachgetragen.", len(self._mod_seed_queue))
            QTimer.singleShot(0, self._seed_mod_collection_slice)

    def _all_cached_items(self) -> Iterator[Item]:
        """Alles, was der Cache an Items hergibt — Fächer wie Charaktere."""
        for faecher in self._items.values():
            for liste in faecher.values():
                yield from liste
        for liste in self._character_items.values():
            yield from liste

    def _seed_mod_collection_slice(self) -> None:
        """Eine Scheibe der Erstbefüllung, dann zurück an den Ereignis-
        Zyklus. Meldet sich zum Schluss einmal im Log — das ist der
        Moment, in dem die Sammlung ihren Grundstock hat."""
        if not self._mod_seed_queue:
            return
        scheibe = self._mod_seed_queue[:self._MOD_SEED_SLICE]
        del self._mod_seed_queue[:len(scheibe)]
        nachtrag = getattr(self, "_mod_seed_mode", "full") == "backfill"
        if nachtrag:
            if getattr(self, "_mod_backfill_tiers", False):
                self._mod_collection.backfill_tiers(scheibe)
            if getattr(self, "_mod_backfill_stats", False):
                self._mod_collection.backfill_base_stats(scheibe)
        else:
            self._mod_collection.observe_items(scheibe)
        if self._mod_seed_queue:
            QTimer.singleShot(0, self._seed_mod_collection_slice)
        else:
            if self._mod_collection.needs_rebuild:
                # Huellen, die beim Neuzaehlen nicht mehr auftauchten,
                # sind verkaufte oder zerlegte Items (§4.52.7).
                weg = self._mod_collection.prune_unseen()
                log.info("Mod-Sammlung neu gezaehlt, %d Eintraege ohne "
                         "Item im Cache entfernt.", weg)
            log.info("Mod-Sammlung %s: %s",
                     "nachgetragen (Tier-Belege/Hauptwerte)" if nachtrag
                     else "aus dem Cache gefüllt",
                     mod_collection.summary(self._mod_collection))
            # Der Grundstock ist kein Fund: 6125 Einträge auf einmal wären
            # 6125 Sterne im Detail-Panel.
            self._mod_collection.clear_new()
            self._save_mod_collection(force=True)

    def _save_mod_collection(self, *, force: bool = False) -> None:
        """Ablegen, wenn es etwas abzulegen gibt — und nicht öfter als
        ``_MOD_SAVE_INTERVAL_S``. ``force`` überspringt nur den Takt,
        nicht die Prüfungen in ``ModCollection.save``."""
        if not self._account_name or not self._mod_collection.dirty:
            return
        jetzt = time.monotonic()
        if not force and jetzt - self._mod_saved_at < self._MOD_SAVE_INTERVAL_S:
            return
        self._mod_saved_at = jetzt
        try:
            self._mod_collection.save(mod_collection.path_for(self._account_name))
        except OSError:
            # Wie beim XP-Verlauf: Die Sammlung ist Komfort, ein
            # fehlgeschlagenes Speichern darf die Sitzung nicht stören.
            log.warning("Mod-Sammlung konnte nicht gespeichert werden.", exc_info=True)

    def _backup_cached_data(self) -> None:
        """Sichert den geladenen Cache, bevor diese Sitzung schreiben kann.

        Direkt nach ``_restore_cached_data`` und lange vor dem ersten
        ``_persist_cache``: Genau hier trägt die Datei noch garantiert den
        Stand der VORIGEN Sitzung. Was diese Sitzung anrichtet — ein
        Programmfehler, ein Absturz mitten im Schreiben, eine Änderung am
        Datenmodell, die beim Speichern Felder verliert (FALLSTRICKE
        #66) —, ist damit rückholbar.

        Kostet gemessene 0,33 s bei 67,5 MB und läuft absichtlich
        synchron: Eine Sicherung, die nebenher im Hintergrund entsteht,
        könnte mit dem ersten Schreibvorgang um dieselbe Datei rennen —
        also mit genau dem, wogegen sie schützt.

        Fehler bleiben folgenlos: ``cache_backup`` fängt Dateifehler
        selbst ab, und der weite ``except`` hier deckt den Rest. Das ist
        bewusst weit gefasst — ein misslungenes Backup ist ärgerlich, ein
        Programm, das deswegen nicht mehr startet, ist ein Totalausfall.
        Diese Funktion liefert der Anwendung nichts, was sie zum Laufen
        braucht; sie darf sie deshalb auch nicht aufhalten."""
        if not self._account_name:
            return  # noch nie angemeldet, es gibt nichts zu sichern
        try:
            cache_backup.run(data_cache.path_for(self._account_name))
        except Exception:  # noqa: BLE001 - siehe Docstring
            log.exception("Cache-Backup beim Start fehlgeschlagen")

    def _claim_account(self, account_name: str) -> None:
        """Beansprucht das Konto für DIESE Instanz — oder schaltet auf
        Nur-Lesen um, wenn eine andere es schon hat.

        Peter, 2026-08-05: "Zweitstart theoretisch ja, aber nur im
        Offline-Modus bzw. anderer Account." Der Anspruch gilt deshalb pro
        Konto: Zwei Fenster mit verschiedenen Konten stören einander
        nicht (getrennte Cache-Dateien, getrennte Rate-Limit-Budgets, weil
        GGG pro Konto zählt). Aufgerufen beim Start und nach jeder
        bestätigten Anmeldung — meldet sich die zweite Instanz mit einem
        anderen Konto an, wird sie dadurch vollwertig."""
        if self._account_lock is not None:
            if self._account_lock.account_name == account_name:
                return
            self._account_lock.release()
            self._account_lock = None
        if not account_name:
            self._set_read_only(False)
            return
        lock = InstanceLock(account_name)
        if lock.acquire():
            self._account_lock = lock
            self._set_read_only(False)
        else:
            self._set_read_only(True)

    def _set_read_only(self, read_only: bool) -> None:
        """Ein Schalter, drei Wirkungen: Der Worker verwirft Daten-Jobs
        (der eigentliche Schutz, §_skip_read_only), ``_persist_cache``
        schreibt nicht, und die Oberfläche sagt es."""
        self._read_only = read_only
        self.worker.read_only = read_only
        self._read_only_label.setText(
            "🔒 Read-only — this account is open in another window" if read_only else "")
        self._update_online_controls_enabled()

    # Überschreibschutz (siehe `_persist_cache`): Ein Bestand gilt ab
    # dieser Menge als nennenswert; darunter greift der Schutz gar nicht,
    # damit ein frisches Konto normal anwachsen kann.
    _CACHE_GUARD_MIN = 20
    # Blockiert wird, wenn weniger als dieser Bruchteil des bekannten
    # Bestands übrig bliebe (4 = weniger als ein Viertel). Bewusst grob:
    # er soll Einbrüche abfangen, nicht normales Schrumpfen bewerten.
    _CACHE_GUARD_FRACTION = 4

    def _cache_scale(self) -> int:
        """Grobes Maß für "wie viel steckt in diesem Bestand" — Grundlage
        des Überschreibschutzes. Gezählt wird, was teuer erarbeitet wurde:
        geladene Fächer (dominieren mit Abstand), Charaktere und
        Charakter-Inventare. Nicht die Baumstruktur: die kommt mit einem
        einzigen Listen-Abruf zurück und ist deshalb kein Verlust."""
        return (sum(len(tabs) for tabs in self._items.values())
                + len(self._all_characters) + len(self._character_items))

    @staticmethod
    def _scale_of(cached: data_cache.CachedData) -> int:
        """``_cache_scale`` für einen von der Platte gelesenen Stand."""
        return (sum(len(tabs) for tabs in cached.items_by_league.values())
                + len(cached.characters) + len(cached.character_items))

    def _persist_cache(self) -> None:
        """Sichert den Speicherstand in die Datei dieses Kontos.

        Zwei Schutzstufen, beide aus echten Datenverlusten entstanden:

        1. **Kein aktives Konto** (noch nie angemeldet) → gar nichts
           schreiben, es gibt keine Datei dafür.
        2. **Kein Einbruch des Umfangs** (FALLSTRICKE #62). Beide
           Datenverluste dieser Woche entstanden nicht beim Lesen, sondern
           dadurch, dass ein magerer Speicherstand einen reichen
           Dateistand überschrieb — einmal wegen einer zu früh greifenden
           Migrationsweiche, einmal wegen eines Logouts ohne Nachladen.
           Beide Löcher sind gestopft, aber die Bauart lädt weitere ein:
           Wo die Anwendung ihren gesamten Zustand in eine Datei spiegelt,
           ist JEDER Pfad, der den Speicher leert, zugleich ein möglicher
           Löschbefehl für die Platte. Dieser Wächter arbeitet deshalb
           bewusst pfad-unabhängig — er kennt die Ursache nicht und muss
           sie nicht kennen.

        Die Fehlerrichtung ist mit Absicht einseitig: Im Zweifel bleibt zu
        VIEL in der Datei stehen (harmlos, der nächste Abruf korrigiert
        es) statt zu wenig (Verlust). Ein echter Rückgang um mehr als drei
        Viertel kommt im Betrieb praktisch nicht vor — dafür müsste man
        Tausende Truhenfächer im Spiel löschen. Sollte es doch je nötig
        sein, hilft das Entfernen der Datei über den Explorer (bewusst
        keine Löschfunktion im Programm, Peters Entscheidung 2026-08-02).
        """
        if not self._account_name:
            return
        if self._read_only:
            # Eine andere Instanz bewirtschaftet dieses Konto und schreibt
            # dieselbe Datei (§_claim_account). Ohne diese Zeile könnte ein
            # Stand aus dieser Instanz — der mangels Abrufen zwangsläufig
            # älter ist — den frischeren der anderen überschreiben.
            return
        scale = self._cache_scale()
        if (self._persisted_scale >= self._CACHE_GUARD_MIN
                and scale * self._CACHE_GUARD_FRACTION < self._persisted_scale):
            log.warning(
                "Cache-Sicherung übersprungen: der Speicherstand (%d) ist "
                "drastisch kleiner als der gesicherte (%d) — die Datei "
                "bleibt unverändert, damit nichts verlorengeht (Konto %s).",
                scale, self._persisted_scale, self._account_name)
            return
        data = data_cache.CachedData()
        data.account_name = self._account_name
        data.characters = self._all_characters
        data.stash_trees = self._stash_trees
        data.items_by_league = self._items
        data.last_loaded = self._last_loaded
        data.character_items = self._character_items
        data.character_items_loaded = self._character_items_loaded
        # Nur der billige Teil läuft hier (Messung siehe
        # data_cache.Snapshot: 0,009 s statt 1,4 s) — das Umwandeln der
        # Stash-Items und das Schreiben übernimmt der Hintergrund-Thread.
        # Peter, 2026-08-12: "Gibt es eine Möglichkeit, die kurzzeitigen
        # Freezes beim Updaten der Fächer zu umgehen?"
        self._cache_writer.request(
            data_cache.Snapshot(data, data_cache.path_for(self._account_name)))
        self._freeze_heap()
        # Bewusst SOFORT gesetzt, nicht erst nach dem tatsächlichen
        # Schreiben: Der Überschreibschutz oben soll den Umfang des
        # zuletzt BEABSICHTIGTEN Stands kennen, sonst hielte er nach einem
        # asynchronen Speichervorgang jeden weiteren für einen Rückgang.
        # Verhalten wie vorher — auch die synchrone Fassung setzte den
        # Wert unabhängig davon, ob das Schreiben geklappt hat.
        self._persisted_scale = scale

    # ------------------------------------------------------------------ #

    def _build_ui(self) -> None:
        # QMainWindow bietet per Default ein Rechtsklick-Kontextmenü über der
        # Toolbar an, mit dem sie sich komplett ausblenden lässt — ohne Menü-
        # leiste gäbe es dann keinen Weg mehr zurück (Login, Refresh, Liga-
        # Wahl, Suche — alles verschwunden). aus Versehen
        # passiert. Deaktiviert.
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        toolbar = QToolBar()
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        # Liga/Typ-Filter/Suche in eine eigene zweite Zeile (Peter,
        # 2026-08-01: die erste Zeile wurde bei schmalerem Fenster am
        # rechten Rand abgeschnitten, Suche/Filter dadurch unsichtbar).
        # addToolBarBreak() erzwingt den Zeilenumbruch vor der nächsten
        # addToolBar()-Toolbar.
        self.addToolBarBreak()
        filter_toolbar = QToolBar()
        filter_toolbar.setMovable(False)
        self.addToolBar(filter_toolbar)

        # Ein QToolButton statt einer schlichten QAction (Peter, 2026-08-02:
        # "Wer sich mit einem ANDEREN GGG-Konto anmelden will, muss den
        # Eintrag ... von Hand löschen ... Sackgasse") — nach dem Login
        # bekommt derselbe Button ein Menü mit "Log out" statt einfach nur
        # deaktiviert zu werden. Ausgeloggt bleibt das Verhalten identisch
        # zur alten QAction: ein Klick startet direkt den Login (kein Menü
        # im Weg), da `_account_menu` erst in `_on_logged_in` angehängt
        # wird. `InstantPopup` sorgt dafür, dass ein Klick mit Menü das
        # Menü öffnet statt `clicked` auszulösen — ein einziger Button und
        # ein einziger Klick-Handler genügen für beide Zustände.
        self._login_button = QToolButton()
        self._login_button.setText("🔑 Log in")
        self._login_button.setAutoRaise(True)
        self._login_button.clicked.connect(lambda: self.worker.submit(LoginJob()))
        toolbar.addWidget(self._login_button)
        self._account_menu = QMenu(self._login_button)
        self._account_menu.addAction("🚪 Log out").triggered.connect(self._on_logout_clicked)
        # Diagnose, kein Betriebsmittel — deshalb hier im Konto-Menü und
        # nicht als eigener Knopf in der Leiste (Peter, 2026-08-15). Das
        # Programm unterstützt PoE2 nicht; der Eintrag zeigt nur, was GGGs
        # API für den anderen Realm überhaupt herausgibt (§4.43).
        self._poe2_action = self._account_menu.addAction("🔎 PoE2 raw data…")
        self._poe2_action.setToolTip(
            "Ask GGG's API what it returns for the PoE2 realm and show the "
            "raw JSON. Diagnostic only — this tool reads PoE 1.")
        self._poe2_action.triggered.connect(self._on_poe2_probe_clicked)

        self._refresh_action = QAction("⟳ Refresh", self)
        self._refresh_action.triggered.connect(self._refresh)
        toolbar.addAction(self._refresh_action)

        toolbar.addWidget(QLabel(" Mode: "))
        self._refresh_mode_combo = QComboBox()
        self._refresh_mode_combo.addItems(["Auto", "Single", "Stash", "Pause"])
        self._refresh_mode_combo.setToolTip(
            "Auto: alternates between keeping the open tab/character live and "
            "sweeping the rest of the stash, on the same steady clock as the "
            "modes below (default, reserves budget for manual clicks).\n"
            "Single: refreshes just the currently selected tab or character "
            "on a steady clock, as tight as the rate limit allows.\n"
            "Stash: cycles through the whole stash on that same steady clock, "
            "non-empty tabs first. For an immediate one-off pass, use "
            "\"Load All Tabs\" instead.\n"
            "Pause: no background requests at all — clicks and \"Load All "
            "Tabs\" still work and get the full rate limit budget.")
        self._refresh_mode_combo.currentTextChanged.connect(self._on_refresh_mode_changed)
        toolbar.addWidget(self._refresh_mode_combo)

        self._load_all_action = QAction("⇊ Load All Tabs", self)
        self._load_all_action.setToolTip(
            "Load items from all stash tabs of the current league one by one "
            "(can take a while depending on tab count and rate limit)")
        self._load_all_action.triggered.connect(self._load_all_items)
        toolbar.addAction(self._load_all_action)

        self._export_action = QAction("💾 Export CSV", self)
        self._export_action.setToolTip("Save the currently visible (filtered) items as CSV")
        self._export_action.triggered.connect(self._export_csv)
        toolbar.addAction(self._export_action)

        self._settings_action = QAction("⚙ Settings", self)
        self._settings_action.setToolTip("Configure the item right-click menu")
        self._settings_action.triggered.connect(self._open_settings_dialog)
        toolbar.addAction(self._settings_action)

        # Extras (Peter, 2026-12-21): Mod-Album, Zonen, Lab und Delve sind
        # Statistiken zum Nachschlagen bzw. nur für den, der Lab/Delve läuft —
        # keine API-Hauptfunktion. Deshalb hinter EINEM Knopf statt vier
        # nebeneinander. Die QActions bleiben unter ihren Namen erhalten.
        self._extras_menu = QMenu(self)
        self._extras_menu.setToolTipsVisible(True)

        self._mod_album_action = QAction("📚 Mods", self)
        self._mod_album_action.setToolTip(
            "Browse your mod collection: every mod line ever seen, "
            "searchable, with the full range per rarity and league")
        self._mod_album_action.triggered.connect(self._open_mod_album)
        self._extras_menu.addAction(self._mod_album_action)

        self._zones_action = QAction("🗺 Zones", self)
        self._zones_action.setToolTip(
            "Every zone you have entered, with its monster level — "
            "story, maps, special areas; exportable as CSV")
        self._zones_action.triggered.connect(self._open_zone_table)
        self._extras_menu.addAction(self._zones_action)

        # Abschaltbare Module (§4.76, poe_view/extras): unter einem Strich,
        # je eins mit eigenem Häkchen unter Settings > Extras.
        self._extras_menu.addSeparator()
        # Darunter, unter einem zweiten Strich, was nur ein Hinweis ist. Ohne
        # Hinweise zeigt Qt den Strich nicht.
        self._extras_notices = self._extras_menu.addSeparator()
        self._extra_actions: dict[str, QAction] = {}
        self._compact_browser: compact_browser.CompactBrowser | None = None
        self._extra_files = extra_files.load_accepted()     # .pvx-Dateien (§4.88)
        for extra in extras.all_extras():
            self._add_extra_action(extra)
        for datei in self._extra_files:
            if datei.problem:
                self._add_extra_problem(datei)
        for umgezogen in moved.missing({d.key for d in self._extra_files}):
            self._add_moved_hint(umgezogen)

        self._extras_button = QToolButton()
        self._extras_button.setText("🧰 Extras")
        self._extras_button.setToolTip(
            "Mod collection, zone table and the optional extras "
            "(Settings > Extras)")
        self._extras_button.setAutoRaise(True)
        self._extras_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._extras_button.setMenu(self._extras_menu)
        toolbar.addWidget(self._extras_button)

        self._help_action = QAction("❓ Help", self)
        self._help_action.setToolTip("What the columns, filters and modes mean")
        self._help_action.triggered.connect(self._open_help_dialog)
        toolbar.addAction(self._help_action)

        # Live-Anzeige der zuletzt aus der Client.txt erkannten Zone (Peter,
        # 2026-08-03: erst als kurz aufblinkende LED vorgeschlagen, dann
        # verworfen zugunsten dieser Positionsanzeige — "das ist denke ich
        # noch besser"). Reine Diagnose-/Komfort-Anzeige ohne eigene
        # Wirkung: zeigt IMMER die zuletzt erkannte Zone an, unabhängig
        # davon, ob ein Refresh danach tatsächlich folgt (Pause-Modus/
        # Rate-Limit können das weiterhin verhindern, siehe
        # ``_on_zone_changed``). Bleibt leer, solange der Zonen-Beobachter
        # deaktiviert ist oder noch keine Zeile erkannt hat — das ALLEIN
        # ist für Peter schon die gesuchte Aussage ("ob wir das überhaupt
        # machen").
        toolbar.addWidget(QLabel(" Zone: "))
        self._zone_label = QLabel("–")
        self._zone_label.setToolTip(
            "Last zone change detected in Client.txt — confirms the zone "
            "watcher is actually reacting, independent of whether a "
            "refresh follows. Stays empty if the zone watcher is disabled "
            "or the log shows no activity (Settings > Zone Refresh).\n\n"
            "The number in brackets is the zone's monster level, straight "
            "from the log. Behind it, once the experience penalty bites, "
            "the share of experience a character of your level still "
            "gets there.")
        toolbar.addWidget(self._zone_label)

        # Uhr ganz rechts außen (Peter, 2026-08-04: "dann sieht man im
        # gleichen Screenshot was Sache ist"). Zweck ist nicht, die Uhrzeit
        # zu wissen — die steht in der Taskleiste —, sondern dass ein
        # Screenshot allein auswertbar wird: erst im Vergleich mit dieser
        # Uhr sagt das "Updated HH:MM:SS" der Statuszeile, ob die Ansicht
        # gerade frisch ist oder seit zehn Minuten steht.
        clock_spacer = QWidget()
        clock_spacer.setSizePolicy(QSizePolicy.Policy.Expanding,
                                   QSizePolicy.Policy.Preferred)
        toolbar.addWidget(clock_spacer)
        self._clock_label = QLabel("")
        self._clock_label.setToolTip(
            "Current date and time — so a screenshot shows how fresh the "
            "\"Updated\" time in the status bar actually is")
        # Schnellknöpfe der eigenen Nachschlage-Seiten (§4.79) direkt links
        # neben der Uhr (Peter, 2026-12-23: "probiere die Position mal links
        # neben dem Timestamp"). Anker für insertAction ist eine schmale
        # Lücke vor der Uhr, sonst klebte das letzte Symbol an der Ziffer.
        self._toolbar = toolbar
        self._site_link_actions: list[QAction] = []
        luecke = QWidget()
        luecke.setFixedWidth(8)
        self._site_links_anchor = toolbar.addWidget(luecke)
        toolbar.addWidget(self._clock_label)
        self._refresh_site_links()
        QTimer.singleShot(2000, self, self._harvest_site_icons)

        filter_toolbar.addWidget(QLabel(" League: "))
        self._league_combo = QComboBox()
        self._league_combo.setMinimumWidth(160)
        self._league_combo.currentTextChanged.connect(self._on_league_changed)
        filter_toolbar.addWidget(self._league_combo)

        filter_toolbar.addWidget(QLabel("  Type: "))
        # 9 Checkboxen statt Namen (Namen wären zu lang) —
        # die Farbe des Käschchens IST das Label, Tooltip trägt den Namen.
        # Die letzte ("Sonstige", Pink) fängt alles ohne eigene Kategorie
        # auf: Quest, Prophecy, Relic, unbekannte frameTypes (§4.11).
        self._type_checks: dict[int, QCheckBox] = {}
        for type_key, name in self.TYPE_FILTER_ENTRIES:
            box = _TypeFilterCheckBox()
            box.setChecked(True)
            box.setToolTip(f"{name}\n"
                          f"click: show only this type\n"
                          f"Ctrl+click: add/remove this type\n"
                          f"Ctrl+Shift+click or double-click: show all types")
            colour = TYPE_FILTER_COLORS[type_key]
            box.setStyleSheet(
                f"QCheckBox::indicator {{ width: 13px; height: 13px; border-radius: 3px; "
                f"border: 2px solid {colour}; }} "
                f"QCheckBox::indicator:checked {{ background-color: {colour}; }}")
            box.toggled.connect(lambda checked, tk=type_key: self._on_type_toggled(tk, checked))
            box.solo_requested.connect(lambda tk=type_key: self._solo_type_filter(tk))
            box.reset_requested.connect(self._reset_type_filters)
            self._type_checks[type_key] = box
            filter_toolbar.addWidget(box)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        filter_toolbar.addWidget(spacer)
        self._filter_edit = _SearchField()
        self._filter_edit.setClearButtonEnabled(True)  # eingebautes "x" zum Leeren
        # Strg+F wie im Spiel ("You can press CTRL + F as a shortcut").
        # Markiert den vorhandenen Text mit, damit ein zweites Strg+F die
        # alte Suche direkt überschreibt statt sie zu verlängern.
        such_kuerzel = QShortcut(QKeySequence.StandardKey.Find, self)
        such_kuerzel.activated.connect(self._focus_search_field)
        filter_toolbar.addWidget(self._filter_edit)
        # Regex-Umschalter, standardmäßig AN: entspricht PoEs eigener
        # Truhensuche, sodass auf poe.re zusammengeklickte Muster
        # ("r-r-g|r-g-r|g-r-r", "-\w-.-") unverändert funktionieren. Wer
        # nur nach einem Namen sucht, merkt davon nichts — ein reiner Text
        # ist auch als Regex ein Teilstring-Treffer.
        self._regex_toggle = QCheckBox(".*")
        self._regex_toggle.setToolTip(
            "Regular expressions\n"
            "on: search text is a regex — poe.re socket patterns work here\n"
            "off: plain text search")
        self._regex_toggle.setChecked(self._load_regex_enabled())
        self._regex_search_enabled = self._regex_toggle.isChecked()
        self._regex_toggle.toggled.connect(self._on_regex_toggled)
        filter_toolbar.addWidget(self._regex_toggle)
        self._search_limit_toggle = QCheckBox("Selection only")
        self._search_limit_toggle.setToolTip(
            "on: search only in what is selected on the left — a tab, a folder, "
            "several tabs or a character;\n"
            "the search text stays when you select something else\n"
            "off: search all loaded tabs and characters of the league")
        self._search_limit_toggle.setChecked(self._load_search_limit())
        self._search_limit_toggle.toggled.connect(self._on_search_limit_toggled)
        self._update_search_placeholder()
        filter_toolbar.addWidget(self._search_limit_toggle)

        self._update_online_controls_enabled()

        # Linke Seite: Charakterliste (flach) oben, Stash-Baum unten — je mit
        # eigener Überschrift statt eines gemeinsamen Wrapper-Baums (spart
        # eine Ebene).
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(2)

        char_label = QLabel("Characters")
        char_label.setStyleSheet("font-weight: 600; padding: 2px 4px;")
        self.character_list = CharacterList()
        self.character_list.character_selected.connect(self._on_character_selected)
        self.character_list.character_refresh_requested.connect(self._on_character_refresh)
        self.character_list.character_paperdoll_requested.connect(
            self._on_character_paperdoll_requested)
        self.character_list.character_sheet_requested.connect(
            self._on_character_sheet_requested)
        self.character_list.character_tree_requested.connect(
            self._on_character_tree_requested)
        self.character_list.export_visible_requested.connect(self._export_csv)
        self.character_list.character_pin_requested.connect(self._toggle_pinned_character)
        self.character_list.character_priorities_requested.connect(self._open_priorities)
        self.character_list.setMaximumHeight(220)

        stash_label = QLabel("Stash")
        stash_label.setStyleSheet("font-weight: 600; padding: 2px 4px;")
        self._hide_empty_box = QCheckBox("Hide empty")
        self._hide_empty_box.setToolTip(
            "Hide stash tabs that are known to hold no items.\n"
            "Tabs that have never been loaded stay visible — an empty count "
            "column means unknown, not empty.\n"
            "This only affects the tree; every tab keeps being refreshed in "
            "the background, so a tab reappears as soon as you put something in it.")
        self._hide_empty_box.setChecked(self._load_hide_empty())
        self._hide_empty_box.toggled.connect(self._on_hide_empty_toggled)
        stash_header = QHBoxLayout()
        stash_header.setContentsMargins(0, 0, 0, 0)
        stash_header.addWidget(stash_label)
        stash_header.addStretch(1)
        stash_header.addWidget(self._hide_empty_box)
        self.tree = StashTree()
        self.tree.set_hide_empty(self._hide_empty_box.isChecked())
        self.tree.stash_selected.connect(self._on_stash_selected)
        self.tree.selection_changed.connect(self._show_stash_selection)
        self.tree.export_visible_requested.connect(self._export_csv)
        self.tree.stash_refresh_requested.connect(self._on_stash_refresh)
        self.tree.raw_data_requested.connect(self._on_raw_data_requested)

        left_layout.addWidget(char_label)
        left_layout.addWidget(self.character_list)
        left_layout.addLayout(stash_header)
        left_layout.addWidget(self.tree, stretch=1)

        # Rechte Seite: Tabelle + Detail
        self.table_model = ItemTableModel(
            icon_requester=lambda url: self.worker.submit(FetchIconJob(url)))
        self.proxy = ItemFilterProxy()
        self.proxy.setSourceModel(self.table_model)
        # Erst hier möglich: der Umschalter entsteht schon in der Toolbar
        # (oben), der Proxy aber erst jetzt.
        self.proxy.set_regex_enabled(self._regex_search_enabled)
        # Dämpfer für den eigentlichen Zeilen-Filter (SEARCH_DEBOUNCE_MS):
        # bei liga-weiten Aggregaten mit zehntausenden Items kostet
        # invalidateFilter() spürbar Zeit — bei jedem Tastendruck sofort
        # angewendet, ruckelte das merklich (Peter, 2026-07-28: "All Tabs
        # liefert mir 19704 Items"). Das Umschalten in/aus dem Aggregat
        # (_enter_search_all/_leave_search_all) bleibt dagegen sofort, da es
        # ohnehin nur EINMAL pro Such-Session läuft, nicht pro Tastendruck.
        self._search_debounce = QTimer(self)
        self._search_debounce.setSingleShot(True)
        self._search_debounce.setInterval(self.SEARCH_DEBOUNCE_MS)
        self._search_debounce.timeout.connect(self._apply_debounced_search_filter)
        self._filter_edit.textChanged.connect(self._on_filter_text_changed)

        self.table = QTableView()
        # Filterzeile direkt unter den Spaltennamen, wie in der
        # Zonen-Tabelle (Peter, 2026-10-02: "Oder wir machen auch so eine
        # Filterzeile bei den Items wie bei den Zones"). Seit die Filter
        # über einen Neustart erhalten bleiben, muss ein gesetzter Filter
        # zu SEHEN sein — sonst fehlen nach dem Start Items, und nichts
        # sagt warum. VOR setModel gesetzt, wie dort (§zone_table).
        self._filter_header = FilterHeader(self.table)
        self.table.setHorizontalHeader(self._filter_header)
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        # Voreinstellung statt roher API-Reihenfolge: aufsteigend nach Wert,
        # damit unbekannte/geringe Preise ("wahrscheinlich Schrott", siehe
        # VALUE_COL-Abblendung) von selbst oben gruppiert sind (ToDo.md:
        # "Schrott-Items finden"). Nur der Startzustand — ein Klick auf
        # einen anderen Header überschreibt ihn wie jede normale
        # Sortierung, Qt merkt sich das eigenständig.
        # Seit 2026-10-02 gemerkt: Wer einmal auf "Name" umgestellt hat,
        # findet es nach dem Neustart wieder so (§_restore_item_sort).
        self._restore_item_sort()
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().hide()
        self.table.setColumnWidth(0, 36)
        self.table.setColumnWidth(1, 110)
        self.table.setColumnWidth(POSITION_COL, 100)
        for name in ("Req.Lvl", "Str", "Dex", "Int"):  # schmale Zahlenspalten
            self.table.setColumnWidth(COLUMNS.index(name), 58)
        self.table.setColumnWidth(MODS_COL, 320)
        # Das Farbfeld der Prioritätenliste (§4.69). Die Spalte zeigt sich
        # nur, wo Listen gelten — ohne Listen wäre sie überall leer.
        self.table.setColumnWidth(PRIORITY_COL, 58)
        self._priority_delegate = PriorityDelegate(self.table)
        self.table.setItemDelegateForColumn(PRIORITY_COL, self._priority_delegate)
        self.table.setColumnWidth(DUST_COL, 82)        # "13340 ±3.3k"
        self.table_model.dust_source = self._dust_of
        self.table_model.rater_source = self._rater_for_view
        self.table_model.tab_type_source = self._tab_type_of
        self.table_model.modelReset.connect(self._show_priority_column)
        self.table.selectionModel().currentRowChanged.connect(self._on_row_selected)
        # Rechtsklick auf eine Zeile: die selbst konfigurierten
        # Nachschlagewerke zum markierten Item (§external_tools.py).
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_table_row_menu)
        # Doppelklick auf eine Zeile: vergrößerte Item-Ansicht (ToDo.md:
        # "Doppelklick auf ein Item 'beleuchtet' dies", Peter 2026-07-31).
        self.table.doubleClicked.connect(self._on_table_row_double_clicked)
        # Spalten per Rechtsklick auf den Header an-/abwählbar;
        # die Wahl überlebt den Neustart (ui-settings.ini im APP_DATA_DIR).
        table_header = self.table.horizontalHeader()
        table_header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        table_header.customContextMenuRequested.connect(self._on_table_header_menu)
        self._apply_column_config(self._load_column_config())
        self._setup_filter_row()

        # Charakter-Item-Verlauf (Peter, 2026-08-02): eigenes, schlankes
        # Spaltenformat statt der Item-Tabelle (§item_history.py) — deshalb
        # eigener Header, anders als ursprünglich angedacht ("Header ist
        # der gleiche wie oben, deshalb nicht angezeigt" galt nur für die
        # zunächst erwogene Wiederverwendung des Item-Tabellen-Formats).
        self.history_model = ItemHistoryModel(
            icon_requester=lambda url: self.worker.submit(FetchIconJob(url)))
        self.history_model.dust_source = self._dust_of
        self.history_table = QTableView()
        self.history_table.setModel(self.history_model)
        self.history_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.history_table.verticalHeader().hide()
        # Kein Autoscroll (FALLSTRICKE #94): Zusammengeklappt ist der
        # Verlauf eine Zeile hoch, der ganze Bereich liegt damit im
        # Autoscroll-Rand. Ein Klick mit einem Pixel Ziehen ließ die Zeilen
        # mehrmals pro Sekunde hin- und herspringen — auch nach dem
        # Loslassen weiter (Peter, 2026-10-02/03). Mausrad und Scrollbalken
        # reichen für 120 Zeilen.
        self.history_table.setAutoScroll(False)
        # Spaltenbreiten wie bei der Item-Tabelle von Hand: die Qt-Vorgabe
        # (überall 100px) verschenkt Platz an Icon/Event und schneidet
        # dafür lange Item-Namen ab ("Awakened Deadly Ailments Support").
        for col, width in ((HISTORY_ICON_COL, 36), (HISTORY_TIME_COL, 70),
                           (HISTORY_CHARACTER_COL, 130), (HISTORY_EVENT_COL, 50),
                           (HISTORY_NAME_COL, 220), (HISTORY_BASE_COL, 160),
                           (HISTORY_STACK_COL, 60), (HISTORY_VALUE_COL, 90),
                           (HISTORY_DUST_COL, 82)):
            self.history_table.setColumnWidth(col, width)
        self.history_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.history_table.customContextMenuRequested.connect(self._on_history_row_menu)
        self.history_table.doubleClicked.connect(self._on_history_row_double_clicked)

        self.detail = ItemDetail()
        self.detail.mod_menu_requested.connect(self._show_mod_menu)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        # Vertikaler Splitter statt fixer Höhe: standardmäßig auf eine
        # Zeile kollabiert (nur das jüngste Verlaufs-Ereignis sichtbar),
        # per Ziehen am Griff beliebig aufziehbar (Peter: "kann aufgezogen
        # werden") — QSplitter bringt das ohne eigene Resize-Logik mit.
        table_splitter = QSplitter(Qt.Orientation.Vertical)
        table_splitter.addWidget(self.table)
        table_splitter.addWidget(self.history_table)
        table_splitter.setStretchFactor(0, 1)
        table_splitter.setStretchFactor(1, 0)
        one_row_height = (self.history_table.horizontalHeader().sizeHint().height()
                          + self.history_table.verticalHeader().defaultSectionSize()
                          + 2 * self.history_table.frameWidth())
        table_splitter.setSizes([1000, one_row_height])
        self._table_splitter = table_splitter
        self._offline_bar = OfflineBar()
        right_layout.addWidget(self._offline_bar)
        right_layout.addWidget(self._build_filter_bar())
        right_layout.addWidget(table_splitter, stretch=1)
        # Detail links, Leveling rechts (Peter, 2026-08-12): Seit das
        # Detail-Panel seine Blöcke durch Linien trennt (§4.39), zogen
        # die sich über die ganze Fensterbreite. Der Splitter begrenzt
        # sie — und die Fläche daneben bekommt eine Aufgabe, statt leer
        # zu bleiben. Beide Hälften sind vom Nutzer verschiebbar.
        self.leveling = LevelingPanel()
        # Entlassen auch aus der Favoriten-Tabelle heraus (§4.45): Ein
        # Item, von dem gerade nichts da ist, steht in keiner
        # Item-Tabelle mehr — über den Rechtsklick dort wäre es nie
        # wieder loszuwerden.
        self.leveling.favourites.remove_requested.connect(self._toggle_favourite)
        self.leveling.favourites.order_changed.connect(self._reorder_favourites)
        self.leveling.unpin_requested.connect(lambda: self._set_pinned_character(None))
        bottom_splitter = QSplitter(Qt.Orientation.Horizontal)
        bottom_splitter.addWidget(self.detail)
        bottom_splitter.addWidget(self.leveling)
        # Die Trennlinie sitzt dort, wo eine typische Mod-Zeile endet
        # (`ItemDetail.preferred_width`, aus 201.426 echten Mod-Zeilen
        # bemessen) — vorher waren es geratene 900/300 Pixel. Beim
        # Vergrößern des Fensters wächst das Leveling-Feld, das
        # Item-Detail behält seine Breite: Ein Text, der breiter wird,
        # gewinnt nichts, das Feld für den späteren Graphen schon.
        bottom_splitter.setStretchFactor(0, 0)
        bottom_splitter.setStretchFactor(1, 1)
        bottom_splitter.setSizes([self.detail.preferred_width(), 1])
        self._bottom_splitter = bottom_splitter
        right_layout.addWidget(bottom_splitter)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        # 340px, nicht mehr 260: die Pos.-Spalte (§_tab_positions) kam später
        # dazu und braucht neben Name/#/Status zusätzlichen Platz, sonst
        # schneidet der Baum ohne manuelles Nachziehen etwas ab (Peter,
        # 2026-07-28). Fensterbreite um denselben Betrag erhöht, damit die
        # Item-Tabelle rechts nicht kleiner wird als vorher.
        splitter.setSizes([340, 840])
        self._main_splitter = splitter
        # Die Voreinstellungen oben gelten nur beim allerersten Start;
        # danach steht jeder Trennbalken, wo er zuletzt stand.
        self._restore_splitters()

        self.dashboard = RateLimitDashboard()
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(splitter, stretch=1)
        layout.addWidget(self.dashboard)
        self.setCentralWidget(central)

        self._status_msg = QLabel("Starting…")
        self.statusBar().addWidget(self._status_msg, stretch=1)
        # Leveling-Plan (§4.60.14): der nächste Passivpunkt, fest stehend —
        # das Meldungsfeld daneben überschreiben die Abrufe laufend.
        self._plan_status = QLabel()
        self._plan_status.hide()
        self.statusBar().addWidget(self._plan_status)
        # Range (0, 0) macht aus der QProgressBar einen "busy"-Indikator mit
        # eingebauter Lauf-Animation (kein eigener QTimer/keine Assets nötig).
        self._busy_indicator = QProgressBar()
        self._busy_indicator.setRange(0, 0)
        self._busy_indicator.setFixedSize(90, 14)
        self._busy_indicator.setTextVisible(False)
        self._busy_indicator.hide()
        self.statusBar().addWidget(self._busy_indicator)
        # Verbindungs-LED, direkt links vom Offline-Banner (§4.41). Sie
        # zeigt DENSELBEN Zustand, aber immer — das Banner kann nur
        # "kaputt" sagen, denn im Normalfall ist es leer, und leer heißt
        # sowohl "alles gut" als auch "noch nichts versucht".
        # Feste 14×14 Pixel (Peters Maß) als gefüllter Kreis, nicht als
        # Zeichen "●": Ein Glyph ist so groß, wie die Schrift des Systems
        # ihn macht, und säße bei einer anderen Skalierung neben der Größe,
        # die hier ausdrücklich gewünscht ist.
        self._connection_led = QLabel()
        self._connection_led.setFixedSize(_LED_SIZE, _LED_SIZE)
        self.statusBar().addPermanentWidget(self._connection_led)
        self._set_connection_led("unknown")
        # Permanentes Offline-Banner (GGG-Wartung am
        # Patchday/Liga-Start) — separat vom transienten _status_msg, damit
        # es nicht von der nächsten "Lade …"-Meldung überschrieben wird.
        self._offline_label = QLabel("")
        self._offline_label.setStyleSheet(f"color: {OFFLINE_COLOR}; font-weight: 600;")
        self.statusBar().addPermanentWidget(self._offline_label)
        # Zweite Instanz auf demselben Konto (§_claim_account). Eigenes
        # Label statt Mitbenutzung des Offline-Banners: Beide Zustände
        # können gleichzeitig gelten, und sie haben verschiedene Ursachen.
        # Leerer Text kostet keinen Platz — die Zeile bleibt im Normalfall
        # so schmal wie zuvor.
        self._read_only_label = QLabel("")
        self._read_only_label.setStyleSheet("color: #d9a441; font-weight: 600;")
        self._read_only_label.setToolTip(
            "Another PoE-VIEW2 window already has this account open, and only "
            "one of them may fetch and save data —\notherwise both would write "
            "over each other. This window still browses everything already "
            "loaded:\nsearch, filters, item details and CSV export all work.\n"
            "Log in with a different account here, or close the other window "
            "and restart this one, to make it live again.")
        self.statusBar().addPermanentWidget(self._read_only_label)
        # Summe der Stack-Größen über die gerade sichtbaren (gefilterten)
        # Items — die häufigste Alltagsfrage ("wie viel Chaos hab ich"),
        # bisher musste man die Stack-Spalte selbst zusammenzählen oder nach
        # CSV exportieren (Peter, 2026-07-28).
        #
        # NUR an modelReset gehängt (ein einziges Signal pro set_items()-
        # Aufruf, unabhängig von der Zeilenzahl) — NICHT an layoutChanged/
        # rowsInserted/rowsRemoved (FALLSTRICKE #39, zweiter Teil): sobald
        # eine QTableView am Proxy hängt, feuert QSortFilterProxyModel bei
        # einer Textsuche über ein liga-weites Aggregat pro ZUSAMMENHÄNGENDEM
        # Block verborgener/wieder sichtbarer Zeilen ein eigenes rowsRemoved/
        # rowsInserted — bei über die ganze Liste verstreuten Treffern
        # (z. B. "Currency 7" bei 19704 Items) waren das ~395 Aufrufe. Jeder
        # rief _update_stack_sum() mit einer erneuten O(sichtbare Zeilen)-
        # Schleife auf — zusammen O(n²), gemessen 9,5 SEKUNDEN für einen
        # einzigen Tastendruck. Stattdessen wird _update_summaries() (ruft
        # _update_stack_sum() + _update_value_sum()) jetzt an jeder Stelle,
        # die den Filter ändert, GENAU EINMAL explizit aufgerufen
        # (_apply_debounced_search_filter, _on_type_toggled,
        # _apply_column_filter, _clear_column_filters).
        self._stack_sum_label = QLabel("")
        self.statusBar().addPermanentWidget(self._stack_sum_label)
        # Gesamtwert der sichtbaren Items (poe.ninja, §ARCHITEKTUR.md §4.14)
        # — dieselbe Update-Disziplin wie die Stack-Summe: nur explizite
        # Aufrufe, nie an rowsInserted/rowsRemoved (FALLSTRICKE #39).
        self._value_sum_label = QLabel("")
        self.statusBar().addPermanentWidget(self._value_sum_label)
        # Zeitpunkt, zu dem der ANGEZEIGTE Inhalt zuletzt neu aufgebaut
        # wurde (Peter, 2026-08-04: "Bin im 'Single' Mode und habe die
        # ganze Zeit mein Inventar beobachtet ... aber es hat sich nichts
        # getan"). Die Abrufe liefen dabei nachweislich alle ~13 s
        # durch — ohne diese Anzeige ließ sich nicht unterscheiden, ob
        # die Ansicht nicht neu gesetzt oder nur nicht neu gezeichnet
        # wurde. Nebenbei die Antwort auf "wie frisch ist das hier?".
        self._view_updated_label = QLabel("")
        self._view_updated_label.setToolTip(
            "When the table below was last rebuilt with fresh data.\n"
            "\"unchanged for\" means the data kept arriving but stayed "
            "identical — usually because\nthe API has not published a new "
            "stash state yet; changing zone in the game triggers that.")
        self.statusBar().addPermanentWidget(self._view_updated_label)
        self.proxy.modelReset.connect(self._update_summaries)
        # An dasselbe Signal gehängt wie die Summen: `modelReset` feuert
        # genau einmal pro `set_items()` und damit bei JEDEM Neuaufbau der
        # Tabelle — egal aus welcher Ansicht heraus. Kein Aufrufer muss
        # daran denken, und es kann keine Ansicht vergessen werden.
        self.proxy.modelReset.connect(self._note_view_updated)
        # Eine Anzeige statt zweier: Zustand des Hintergrund-Refresh
        # ("Single — next update in 9s") und der Sweep-Zähler ("12/94
        # tabs") standen bis 2026-08-04 als getrennte Segmente
        # nebeneinander und sagten teils dasselbe. Peter: "für Punkt 2
        # geht uns langsam der Platz aus."
        self._refresh_status_label = QLabel("")
        self.statusBar().addPermanentWidget(self._refresh_status_label)
        self._refresh_status_label.setStyleSheet("color: #8a8478;")
        # Neueres Release auf GitHub (§4.57). Ganz rechts und leer, bis
        # ``update_available`` kommt — im Normalfall kostet es keinen Platz.
        self._update_label = QLabel("")
        self._update_label.setTextFormat(Qt.TextFormat.RichText)
        self._update_label.setOpenExternalLinks(True)
        self._new_release: update_check.Release | None = None
        self._extra_updates: list[extra_updates.ExtraUpdate] = []
        self.statusBar().addPermanentWidget(self._update_label)

        # Liga-Dropdown SOFORT aus dem Cache befüllen — unabhängig vom
        # Netzwerk nutzbar (GGG-Wartung am Patchday). Muss
        # als letztes hier stehen: braucht Tree/League-Combo bereits gebaut.
        self._populate_cached_leagues()

    def _populate_cached_leagues(self) -> None:
        """Zeigt gecachte Ligen im Dropdown, bevor überhaupt ein Netzwerk-Call
        stattgefunden hat — die spätere LIVE-Liste (``_on_leagues``) ersetzt
        das vollständig, sobald sie eintrifft. Ohne das wäre die App bei
        GGG-Wartung beim Start komplett leer, obwohl der Cache längst alles
        Nötige hätte."""
        self._rebuild_league_combo(None)

    def _league_has_content(self, league: str) -> bool:
        """Hat der Nutzer dort tatsächlich einen Spielstand (Charaktere oder
        bereits geladene Items)? Grundlage der Dropdown-Sortierung — GGG legt
        pro Account automatisch leere Hardcore-/Ruthless-Varianten an, auch
        wenn der Nutzer dort nie gespielt hat ("Hardcore
        zuerst, obwohl ich noch keinen Hardcore-Spielstand habe")."""
        if any(c.league == league for c in self._all_characters):
            return True
        return any(self._items.get(league, {}).values())

    def _sort_by_content(self, leagues: list[str]) -> list[str]:
        """Ligen mit Spielstand zuerst — stabil, die restliche Reihenfolge
        (Cache: alphabetisch; live: API-Reihenfolge) bleibt sonst erhalten."""
        return sorted(leagues, key=lambda league: not self._league_has_content(league))

    # Nicht-auswählbare "Überschrift" statt eines blanken Trennstrichs —
    # macht sichtbar explizit, WARUM die unteren Einträge getrennt sind
    # ("als Offline-Liga anhängen", nicht nur positionell
    # trennen). Text bewusst so gewählt, dass er nie mit einem echten
    # Liga-Namen kollidiert.
    _ARCHIVED_HEADER = "── Ended leagues (cache only, no online access) ──"

    def _rebuild_league_combo(self, live_leagues: list[str] | None) -> None:
        """Baut das Liga-Dropdown neu auf: aktuell gültige
        Ligen oben (nach Spielstand sortiert, §_sort_by_content), abgelaufene
        — nur noch im Cache vorhandene — Ligen darunter, per nicht wählbarer
        Überschrift abgetrennt. ``live_leagues=None`` heißt "wissen wir noch
        nicht" (Start vor der ersten API-Antwort, §4.12): dann gilt der
        gesamte Cache als "oben", ohne Abtrennung, da wir noch nicht
        unterscheiden können, was inzwischen abgelaufen ist."""
        # Beim ERSTEN Aufbau ist noch nichts gewählt — dann gilt die Liga aus
        # der letzten Sitzung (§4.51). Danach trägt ``previous`` die laufende
        # Auswahl, und der gemerkte Wert hat nichts mehr zu suchen: Ein
        # Rebuild mitten in der Sitzung (neue Liga-Antwort, Kontowechsel)
        # darf die aktuelle Auswahl nicht auf den Startwert zurückreißen.
        previous = self._league_combo.currentText() or self._load_last_league()
        if live_leagues is None:
            top, bottom = sorted(self._stash_trees), []
        else:
            live_set = set(live_leagues)
            top = list(live_leagues)
            bottom = sorted(league for league in self._stash_trees if league not in live_set)
        top = self._sort_by_content(top)

        self._league_combo.blockSignals(True)
        self._league_combo.clear()
        self._league_combo.addItems(top)
        if top and bottom:
            self._league_combo.addItem(self._ARCHIVED_HEADER)
            header_item = self._league_combo.model().item(self._league_combo.count() - 1)
            header_item.setEnabled(False)  # nur Überschrift, nicht anwählbar
        self._league_combo.addItems(bottom)
        # Auswahl möglichst über den Rebuild hinweg erhalten (leeres previous
        # nicht suchen — sonst würde findText("") zufällig etwas mit leerem
        # Text treffen).
        idx = self._league_combo.findText(previous) if previous else -1
        self._league_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._league_combo.blockSignals(False)
        if self._league_combo.count():
            self._on_league_changed(self._league_combo.currentText())
        self._update_tree_offline_display()  # auch wenn _on_league_changed oben früh returnt

    def _current_league_is_archived(self) -> bool:
        """True, wenn die aktuelle Liga zwar im Cache existiert, aber nicht
        mehr in der letzten Live-Antwort von /account/leagues auftaucht,
        etwa weil eine temporäre Liga beendet wurde. Auf deren Inhalte gibt
        es dann keinen Online-Zugriff mehr.

        ``None`` bedeutet, dass noch nie eine Live-Antwort eintraf, und gilt
        nicht als archiviert. Sonst würde ein Offline-Start (§4.12)
        fälschlich jede gecachte Liga als beendet markieren."""
        return self._live_leagues is not None and self._current_league not in self._live_leagues

    def _update_tree_offline_display(self) -> None:
        """Baum zeigt 📴 statt ⟳, wenn entweder GGG global nicht erreichbar
        ist (§4.12) oder die aktuell angezeigte Liga archiviert ist (Liga
        beendet, kein Online-Zugriff mehr) — für den Nutzer bedeutet beides
        dasselbe: "das hier ist garantiert nur Cache"."""
        self.tree.set_offline(self._offline or self._current_league_is_archived())

    def _archived_league_guard(self, message: str) -> bool:
        """True (+ zeigt ``message``), wenn für die aktuelle Liga kein
        Online-Zugriff mehr besteht — verhindert nutzlose Netzwerk-Versuche
        für beendete Ligen. Bewusst PRÄVENTIV statt "versuchen und Fehler
        behandeln": unklar, ob GGG dafür einen Fehler liefert oder still
        eine leere Antwort (die den Cache überschreiben würde) — beides
        wird durch den Verzicht auf den Versuch gleichermaßen vermieden."""
        if self._current_league_is_archived():
            self._status_msg.setText(message)
            return True
        return False

    def _on_type_toggled(self, type_key: int, visible: bool) -> None:
        self.proxy.set_type_visible(type_key, visible)
        self._save_column_filters()
        self._update_summaries()

    def _solo_type_filter(self, type_key: int) -> None:
        """Normaler Klick auf ein Typ-Symbol: nur diesen Typ zeigen, alle
        anderen aus — der weitaus häufigere Fall als "nur diesen einen
        abwählen", das native Einzel-Umschalten bleibt über Strg+Klick
        erreichbar."""
        for tk, box in self._type_checks.items():
            box.setChecked(tk == type_key)

    def _reset_type_filters(self) -> None:
        """Strg+Umschalt+Klick oder Doppelklick auf ein Typ-Symbol: wieder
        alle Typen zeigen."""
        for box in self._type_checks.values():
            box.setChecked(True)

    def _update_stack_sum(self, *_args) -> None:
        """Summe der Stack-Größe über die aktuell sichtbaren (gefilterten)
        Zeilen — nur Items MIT Stack-Größe zählen mit; ein Item ohne
        Stack-Angabe (Ausrüstung) ist kein "Stack von 1".

        Zeigt die Summe NUR, wenn alle stapelbaren Treffer denselben Namen
        tragen — bei "*" oder einer ungefilterten Truhe mit mehreren
        Currency-Sorten wäre eine Summe über verschiedene Item-Typen hinweg
        (Chaos + Portal Scrolls + …) bedeutungslos (Peter, 2026-07-28: "*"
        ergab "Stack total: 604.911" quer über die ganze Liga). Verborgen
        auch, wenn gar nichts Stapelbares sichtbar ist, statt immer
        "Stack total: 0" zu zeigen.

        Signatur akzeptiert beliebige Args, weil sie direkt an mehrere
        unterschiedliche Proxy-Signale gehängt ist (modelReset,
        layoutChanged, rowsInserted/-Removed mit je eigenen Parametern)."""
        total = 0
        names: set[str] = set()
        for row in range(self.proxy.rowCount()):
            source_row = self.proxy.mapToSource(self.proxy.index(row, 0)).row()
            item = self.table_model.item_at(source_row)
            if item is not None and item.stackSize:
                total += item.stackSize
                names.add(item.display_name)
        self._stack_sum_label.setText(f"Stack total: {total:,}" if len(names) == 1 else "")

    def _update_clock(self) -> None:
        """Datum und Uhrzeit rechts außen in der Toolbar.

        Bewusst mit Datum und in fester Schreibweise (ISO-nah statt
        Landesformat): Ein Screenshot soll ohne Rückfrage auswertbar
        sein, auch wenn er Tage später auftaucht — und 04.08. vs. 08.04.
        wäre genau die Mehrdeutigkeit, die man dabei nicht gebrauchen
        kann."""
        self._clock_label.setText(datetime.now().strftime("%Y-%m-%d  %H:%M:%S "))

    def _note_view_updated(self, *_args) -> None:
        """Hält fest, wann die Tabelle zuletzt neu aufgebaut wurde — und
        seit wann ihr Inhalt dabei derselbe geblieben ist.

        Entstanden als Diagnosemittel (Peter, 2026-08-04: im Single-Modus
        tat sich beim Zuschauen nichts, obwohl das Log durchgehend
        erfolgreiche Abrufe zeigte). Läuft die Zeit hier weiter, während
        die Tabelle unverändert aussieht, liegt es am Neuzeichnen und
        nicht am Nachladen — ohne diese Anzeige war das nicht
        auseinanderzuhalten. Bleibt auch danach nützlich: sie beantwortet
        die Frage "wie frisch ist das, was ich hier sehe?".

        Der Zusatz "unchanged for X" beantwortet die zwangsläufige
        Anschlussfrage: Ein weiterlaufender Zeitstempel allein sagt nicht,
        ob GGG tatsächlich Neues liefert. Genau daran hing die Diagnose
        vom 2026-08-04 (FALLSTRICKE #58: Die API veröffentlicht neue
        Fach-Inhalte oft erst nach einem Zonenwechsel). Beide Angaben
        zusammen trennen die drei Fälle sauber: Zeitstempel steht = wir
        holen nichts mehr; Zeitstempel läuft mit "unchanged for 12m" = wir
        holen, GGG liefert Altes; Zeitstempel läuft ohne Zusatz = alles in
        Ordnung."""
        signature = self.table_model.content_signature()
        now = datetime.now()
        if signature != self._view_signature:
            self._view_signature = signature
            self._view_content_since = now
            self._unchanged_idle_s = 0.0  # neue Vergleichsbasis, neue Buchführung
        text = f"Updated {now.strftime('%H:%M:%S')}"
        unchanged = self._unchanged_duration_text(self._view_content_since, now,
                                                  self._unchanged_idle_s)
        if unchanged:
            text += f" · {unchanged}"
        self._view_updated_label.setText(text)

    def _tick_unchanged_accounting(self) -> None:
        """Sekundentakt: zählt mit, wie lange der Hintergrund-Refresh
        NICHT abgefragt hat.

        Peter, 2026-08-05: ""unchanged" war jetzt 9 Minuten, aber gerade
        wieder Daten bekommen." Das Log löste es auf — von diesen neun
        Minuten waren fünf eine Rate-Limit-Pause (der Zähler stand bei
        25/30, ``pacing_blocked`` bremste planmäßig). In dieser Zeit hat
        niemand nachgesehen; sie als "unverändert" mitzuzählen behauptet
        eine Prüfung, die nicht stattgefunden hat. Genau der Fehler, den
        die Messung "bis zum letzten Neuaufbau statt bis jetzt" schon
        vermeiden sollte — nur eine Ebene tiefer: Zwischen zwei
        Neuaufbauten kann ebenfalls eine Pause liegen."""
        if self._refresh_idle_reason() is not None:
            self._unchanged_idle_s += self._countdown_timer.interval() / 1000

    # Unter dieser Dauer bleibt der Zusatz weg: Zwischen zwei Abrufen
    # liegen im Single-Modus ~13 s, und dass sich in dieser Zeit nichts
    # geändert hat, ist der Normalfall und keine Meldung wert. Der Zusatz
    # soll auffallen, wenn er auftaucht.
    _UNCHANGED_HINT_AFTER_S = 60

    @classmethod
    def _unchanged_duration_text(cls, since: datetime | None, now: datetime,
                                 idle_seconds: float = 0.0) -> str:
        """"unchanged for 12m" / "unchanged for 2h 5m", leer unterhalb der
        Schwelle.

        Gemessen wird bis zum letzten Neuaufbau, NICHT bis jetzt: Ohne
        Neuaufbau haben wir nicht nachgesehen, und "unchanged" würde eine
        Prüfung behaupten, die nicht stattgefunden hat. Im Pause-Modus
        friert dadurch die ganze Anzeige gemeinsam ein — Zeitstempel und
        Zusatz gehören zusammen und sollen nicht auseinanderlaufen.

        ``idle_seconds`` zieht davon die Zeit ab, in der zwar die Uhr
        lief, aber niemand abgefragt hat (§_tick_unchanged_accounting).
        Ohne diesen Abzug zählte eine fünfminütige Rate-Limit-Pause voll
        als "geprüft und unverändert" mit — real beobachtet am
        2026-08-05, mehr als die Hälfte einer 9-Minuten-Anzeige."""
        if since is None:
            return ""
        seconds = int((now - since).total_seconds() - idle_seconds)
        if seconds < cls._UNCHANGED_HINT_AFTER_S:
            return ""
        minutes = seconds // 60
        if minutes < 60:
            return f"unchanged for {minutes}m"
        hours, minutes = divmod(minutes, 60)
        return f"unchanged for {hours}h" + (f" {minutes}m" if minutes else "")

    def _update_summaries(self, *_args) -> None:
        """Einziger Anschlusspunkt für beide Statuszeilen-Summen (Stack,
        Wert) — siehe FALLSTRICKE #39: nur an modelReset hängen bzw. GENAU
        EINMAL explizit nach jeder Filteränderung aufrufen, nie an
        rowsInserted/rowsRemoved/layoutChanged."""
        self._update_stack_sum()
        self._update_value_sum()
        self._update_filter_bar()

    # Statt einer leeren Wertspalte kommentarlos dazustehen (Spielertest
    # 2026-08-03: die leere Spalte sah nach einem Defekt aus). Kurz genug
    # für die Statuszeile, die Begründung steht im Tooltip. Bewusst OHNE
    # das Wort SSF im Kurztext: Ein vorübergehender Ausfall von poe.ninja
    # sieht von hier aus genauso aus (FALLSTRICKE #49), und eine falsche
    # Ursachenbehauptung wäre schlechter als gar keine.
    _NO_PRICES_TEXT = "No prices for this league"
    _NO_PRICES_TOOLTIP = (
        "poe.ninja derives prices from trading activity, and Solo Self-Found "
        "leagues have none —\nso they are not tracked at all. A temporary "
        "outage at poe.ninja looks the same from here.\nEither way it is a "
        "limit of the data source, not a fault in PoE-VIEW2.")

    def _update_value_sum(self) -> None:
        """Gesamt-Chaos-Wert der aktuell sichtbaren (gefilterten) Zeilen,
        soweit poe.ninja dafür einen Preis kennt — anders als die Stack-
        Summe unabhängig vom Item-Namen sinnvoll (verschiedene Item-Typen
        lassen sich in Chaos aufaddieren, anders als in Stack-Größe).
        Bleibt leer, solange kein Preis-Index für die aktuelle Liga
        vorliegt oder kein sichtbares Item einen Preis hat.

        Führt poe.ninja die Liga gar nicht, steht dort stattdessen ein
        Hinweis. Er ersetzt die Summe auch dann, wenn zufällig doch ein
        Wert zustande käme: In einem leeren Index bepreist nur die fest
        eingebaute Chaos-Orb-Referenz überhaupt etwas, und "Value: 20c"
        für einen Stapel Chaos Orbs neben lauter wertlos aussehenden
        Zeilen wäre irreführender als der Hinweis."""
        index = self._price_indexes.get(self._current_league)
        if index is not None and index.is_empty:
            self._value_sum_label.setText(self._NO_PRICES_TEXT)
            self._value_sum_label.setToolTip(self._NO_PRICES_TOOLTIP)
            return
        total = 0.0
        known = False
        for row in range(self.proxy.rowCount()):
            source_row = self.proxy.mapToSource(self.proxy.index(row, 0)).row()
            value = self.table_model.value_at(source_row)
            if value is not None:
                total += value
                known = True
        alter = self._price_age_text()
        summe = f"Value: {format_chaos_value(total, index)}" if known else ""
        self._value_sum_label.setText("  ·  ".join(t for t in (summe, alter) if t))
        self._value_sum_label.setToolTip(self._price_age_tooltip())

    def _price_age_text(self) -> str:
        """Wie alt sind die poe.ninja-Preise dieser Liga (Peter: "Wir
        brauchen irgendwo die Info, welcher Datenstand von PoE.Ninja
        ist").

        Steht neben der Wertsumme statt in einem eigenen Feld: Beides
        beantwortet dieselbe Frage — wie ernst ist diese Zahl zu nehmen.
        Erscheint auch dann, wenn gerade kein sichtbares Item einen Preis
        hat; dass Preise VORLIEGEN, ist eine andere Aussage als dass eine
        Summe zustande kommt."""
        stamp = price_cache.fetched_at(self._current_league) if self._current_league else None
        if stamp is None:
            return ""
        stunden = (time.time() - stamp) / 3600
        if stunden < 1:
            return f"poe.ninja {max(1, round(stunden * 60))} min ago"
        if stunden < 48:
            return f"poe.ninja {round(stunden)} h ago"
        return f"poe.ninja {round(stunden / 24)} d ago"

    def _price_age_tooltip(self) -> str:
        stamp = price_cache.fetched_at(self._current_league) if self._current_league else None
        if stamp is None:
            return ""
        geholt = datetime.fromtimestamp(stamp).astimezone()
        return (f"poe.ninja prices fetched {geholt:%Y-%m-%d %H:%M}.\n"
                f"They are refetched when they get older than "
                f"{round(price_cache.TTL_SECONDS / 3600)} h.")

    # --- Spalten-Sichtbarkeit + Reihenfolge der Item-Tabelle --------- #

    # "Type" ist standardmäßig aus: die Rarity steckt bereits in der
    # Namensfarbe. Die Tab-Spalte wird automatisch verwaltet (aus bei
    # Einzelfach, an bei Aggregat) und ist deshalb nicht konfigurierbar
    # (CONFIGURABLE_COLUMNS, siehe item_table.py).
    DEFAULT_HIDDEN_COLUMNS = frozenset({"Type"})

    # Zuletzt gewählte Liga (§4.51). Peter, 2026-08-24: "Wir sollten uns
    # merken, welche Liga zuletzt ausgewählt war, und die nach dem Neustart
    # anzeigen."
    _LAST_LEAGUE_SETTING_KEY = "league/last"

    def _load_last_league(self) -> str:
        """Die Liga aus der letzten Sitzung — leer, wenn es keine gibt.

        Bewusst OHNE Prüfung, ob es sie noch gibt: Das entscheidet der
        Aufbau des Dropdowns von selbst, weil ``findText`` sie dann nicht
        findet und die Auswahl auf den ersten Eintrag fällt. Eine eigene
        Prüfung hier wäre dieselbe Logik ein zweites Mal, nur an einer
        Stelle, die die fertige Liste noch gar nicht kennt."""
        return str(self._settings().value(self._LAST_LEAGUE_SETTING_KEY, "") or "")

    _HIDE_EMPTY_SETTING_KEY = "stash_tree/hide_empty"

    def _load_hide_empty(self) -> bool:
        return str(self._settings().value(self._HIDE_EMPTY_SETTING_KEY, "")).lower() in ("true", "1")

    def _on_hide_empty_toggled(self, hide: bool) -> None:
        """Reine Anzeige-Einstellung (§4.48) — sie fasst weder
        ``_leaf_stashes`` noch den Cache an, der Hintergrund-Refresh läuft
        über alle Fächer weiter."""
        self.tree.set_hide_empty(hide)
        self._settings().setValue(self._HIDE_EMPTY_SETTING_KEY, "true" if hide else "false")

    def _settings(self) -> QSettings:
        """INI-Datei statt Registry, konsistent zum Datei-Cache-Ansatz."""
        return QSettings(str(config.APP_DATA_DIR / "ui-settings.ini"),
                         QSettings.Format.IniFormat)

    # --- Gemerkte Ansicht (Peter, 2026-10-02) --------------------------- #
    # "Was wir noch machen könnten ist uns die verschiedenen Settings
    # merken, Fensterposition, maximiert, welcher character ausgewählt,
    # was angepinnt, bei Zones: welche filter ausgewählt, gruppe".
    # Geschrieben wird beim Beenden (Fenster, Trennbalken) oder sofort bei
    # der Änderung (Auswahl, Filter, Sortierung) — Letzteres, weil ein
    # Absturz sonst genau das verschluckte, was man zuletzt eingestellt hat.

    _WINDOW_GEOMETRY_KEY = "window/geometry"
    _SPLITTER_KEYS = (("window/main_splitter", "_main_splitter"),
                      ("window/table_splitter", "_table_splitter"),
                      ("window/bottom_splitter", "_bottom_splitter"))
    _ITEM_SORT_KEY = "item_table/sort"
    _LAST_VIEW_KEY = "view/last"
    _ZONE_TABLE_STATE_KEY = "zone_table/state"

    def _restore_window_geometry(self) -> None:
        """``restoreGeometry`` bringt "maximiert" mit und holt ein Fenster
        zurück auf einen vorhandenen Bildschirm, wenn der zweite Monitor
        inzwischen fehlt."""
        stored = self._settings().value(self._WINDOW_GEOMETRY_KEY)
        if stored:
            # ERST das native Fenster anlegen (FALLSTRICKE #93): Vor dem
            # ersten Anzeigen verwirft Windows eine Lage auf einem Monitor
            # links vom Hauptmonitor (negative Koordinaten) — an Peters
            # vier Monitoren landete das Fenster so immer auf dem
            # Hauptmonitor.
            self.winId()
            self.restoreGeometry(QByteArray.fromBase64(str(stored).encode("ascii")))

    def _restore_splitters(self) -> None:
        settings = self._settings()
        for key, attr in self._SPLITTER_KEYS:
            stored = settings.value(key)
            if stored:
                getattr(self, attr).restoreState(
                    QByteArray.fromBase64(str(stored).encode("ascii")))

    def _save_window_layout(self) -> None:
        settings = self._settings()
        settings.setValue(self._WINDOW_GEOMETRY_KEY,
                          bytes(self.saveGeometry().toBase64()).decode("ascii"))
        for key, attr in self._SPLITTER_KEYS:
            settings.setValue(key, bytes(getattr(self, attr).saveState()
                                         .toBase64()).decode("ascii"))

    def _restore_item_sort(self) -> None:
        """Gemerkte Sortierung, sonst aufsteigend nach Wert. Gespeichert
        wird bei jedem Umschalten (``sortIndicatorChanged``), über den
        Spalten-NAMEN."""
        spalte, richtung = VALUE_COL, Qt.SortOrder.AscendingOrder
        stored = str(self._settings().value(self._ITEM_SORT_KEY, "") or "")
        name, _, order = stored.rpartition(":")
        if name in COLUMNS:
            spalte = COLUMNS.index(name)
            if order == "desc":
                richtung = Qt.SortOrder.DescendingOrder
        self.table.sortByColumn(spalte, richtung)
        self.table.horizontalHeader().sortIndicatorChanged.connect(self._save_item_sort)

    def _save_item_sort(self, col: int, order) -> None:
        if 0 <= col < len(COLUMNS):
            richtung = "desc" if order == Qt.SortOrder.DescendingOrder else "asc"
            self._settings().setValue(self._ITEM_SORT_KEY, f"{COLUMNS[col]}:{richtung}")

    def _remember_view(self, kind: str, key: str) -> None:
        """Charakter oder einzelnes Fach, das gerade gezeigt wird. Eine
        Mehrfachauswahl, ein Ordner oder "All Tabs" werden nicht gemerkt —
        nach dem Start steht dann das zuletzt einzeln gewählte da.

        Ein Klick vor dem Eintreffen der Daten gewinnt: Wer schon etwas
        anderes ausgewählt hat, will nicht zurückgerissen werden."""
        self._pending_view = None
        if self._current_league:
            self._settings().setValue(self._LAST_VIEW_KEY, json.dumps(
                {"league": self._current_league, "kind": kind, "key": key}))

    def _load_pending_view(self) -> dict | None:
        stored = self._settings().value(self._LAST_VIEW_KEY)
        if not stored:
            return None
        try:
            roh = json.loads(str(stored))
        except ValueError:
            return None
        if (not isinstance(roh, dict) or roh.get("kind") not in ("character", "stash")
                or not all(isinstance(roh.get(k), str) and roh.get(k)
                           for k in ("league", "key"))):
            return None
        return roh

    def _restore_view(self) -> None:
        """Die Auswahl der letzten Sitzung wieder anwählen — einmal, sobald
        Charakterliste bzw. Fach-Baum der Liga dafür stehen. Gerufen nach
        jedem Befüllen; wirkt nur, solange noch etwas aussteht.

        Die angepinnten Tab- und Position-Filter gehören zu genau dieser
        Ansicht (§_clear_view_relative_column_filters räumt sie bei jedem
        Ansichtswechsel weg). Sie werden deshalb nach dem Anwählen wieder
        eingesetzt — sonst überlebte "Tab = MainInventory" den Neustart nie."""
        pending = getattr(self, "_pending_view", None)
        if pending is None or pending["league"] != self._current_league:
            return
        if pending["kind"] == "character":
            char = self.character_list.select_name(pending["key"])
            if char is None:
                return
            ansicht = lambda: self._on_character_selected(char)  # noqa: E731
        else:
            if not any(s.id == pending["key"] for s in self._leaf_stashes):
                return
            stash = self._find_stash(self._stash_trees.get(self._current_league, []),
                                     pending["key"])
            if stash is None:
                return
            self.tree.highlight_stash(stash.id)
            ansicht = lambda: self._on_stash_selected(stash.id, stash.display_name)  # noqa: E731
        gepinnt = {col: self.proxy.column_filter(col)
                   for col in (TAB_COL, POSITION_COL) if self.proxy.column_filter(col)}
        # Das Wiedereinsetzen ist keine neue Wahl: Die Leiste sagt weiter
        # "from your last session" (§_build_filter_bar).
        aus_letzter_sitzung = self._filters_from_last_session
        ansicht()
        for col, expr in gepinnt.items():
            self._apply_column_filter(col, expr)
        self._filters_from_last_session = aus_letzter_sitzung
        self._update_filter_bar()

    def _restore_zone_table_state(self, dialog) -> None:
        stored = self._settings().value(self._ZONE_TABLE_STATE_KEY)
        if not stored:
            return
        try:
            dialog.apply_view_state(json.loads(str(stored)))
        except ValueError:
            pass

    def _save_zone_table_state(self, dialog) -> None:
        self._settings().setValue(self._ZONE_TABLE_STATE_KEY,
                                  json.dumps(dialog.view_state()))

    # --- Beobachtete Stapelgrößen (§4.45) ------------------------------ #

    # {Liga: [Namen]}, die zuletzt geänderte Liga am Ende.
    _FAVOURITES_SETTING_KEY = "favourites/by_league"
    # Bis 2026-12-27 eine Liste für alle; Vorlage für Ligen ohne eigene.
    _SHARED_FAVOURITES_KEY = "favourites/names"
    # Mehr Zeilen als der Streifen über dem Graphen trägt, ohne ihn zu
    # verdrängen. Wer darüber hinaus will, beobachtet nicht mehr, sondern
    # führt Inventar — dafür ist die Haupttabelle da.
    _MAX_FAVOURITES = 12

    def _stored_favourites(self, key: str) -> object:
        """Als JSON und nicht als QSettings-Stringliste: Letztere zerlegt
        einen einzelnen Eintrag beim Zurücklesen je nach Plattform wieder in
        Zeichen."""
        try:
            return json.loads(str(self._settings().value(key) or "null"))
        except ValueError:
            return None

    def _clean_favourites(self, roh: object) -> list[str]:
        if not isinstance(roh, list):
            return []
        namen = [e for e in roh if isinstance(e, str) and e]
        return list(dict.fromkeys(namen))[:self._MAX_FAVOURITES]

    def _favourite_lists(self) -> dict[str, list[str]]:
        roh = self._stored_favourites(self._FAVOURITES_SETTING_KEY)
        if not isinstance(roh, dict):
            return {}
        return {liga: self._clean_favourites(namen) for liga, namen in roh.items()}

    def _favourite_names(self) -> list[str]:
        """Die beobachteten Namen der Liga, in der die Watchlist zählt, in der
        gespeicherten Reihenfolge.

        Je Liga eine Liste (Peter, 2026-12-27: "In Ruthless will ich andere
        Währung beobachten als in einer Trade-League"). Eine Liga ohne eigene
        beginnt mit der zuletzt geänderten ihrer Art (Ruthless oder nicht),
        damit zum Seasonstart nicht alles neu einzugeben ist."""
        liga = self._favourites_league()
        listen = self._favourite_lists()
        if liga in listen:
            return listen[liga]
        ruthless = passive_tree.is_ruthless({}, liga)
        for andere in reversed(listen):
            if passive_tree.is_ruthless({}, andere) == ruthless:
                return listen[andere]
        return self._clean_favourites(self._stored_favourites(self._SHARED_FAVOURITES_KEY))

    def _save_favourite_names(self, names: list[str]) -> None:
        listen = self._favourite_lists()
        liga = self._favourites_league()
        listen.pop(liga, None)
        listen[liga] = names[:self._MAX_FAVOURITES]
        self._settings().setValue(self._FAVOURITES_SETTING_KEY,
                                  json.dumps(listen, ensure_ascii=False))

    def _toggle_favourite(self, name: str) -> None:
        """Aufnehmen oder entlassen. Neue kommen ans Ende, damit die
        gewohnten Zeilen ihre Position behalten."""
        namen = self._favourite_names()
        if name in namen:
            namen.remove(name)
        elif len(namen) >= self._MAX_FAVOURITES:
            self._status_msg.setText(
                f"Watch list is full ({self._MAX_FAVOURITES}) — "
                "remove one first.")
            return
        else:
            namen.append(name)
        self._save_favourite_names(namen)
        self._update_favourites()

    def _reorder_favourites(self, names: list[str]) -> None:
        """Nach dem Ziehen: neue Reihenfolge sichern.

        Sofort gespeichert, nicht erst beim Beenden — die Liste hat ihren
        Zweck darin, dass sie über Sitzungen hinweg gleich bleibt, und
        eine Sortierung, die ein Programmabsturz verschluckt, wäre genau
        die Arbeit, die man zweimal macht.

        Anschließend NICHT neu gezählt: Die Tabelle hat die Zeilen samt
        Mengen schon umgehängt, und ein zweiter Durchlauf über alle Items
        der Liga brächte dieselben Zahlen noch einmal."""
        self._save_favourite_names([str(name) for name in names])

    def _update_favourites(self) -> None:
        """Die Mengen neu zählen und ins Leveling-Panel geben.

        Läuft nach jedem Item-Eingang. Das klingt teuer, ist es aber
        nicht: gezählt wird über dieselbe Liste, die die liga-weite Suche
        ohnehin aufbaut, und nur für eine Handvoll Namen."""
        namen = self._favourite_names()
        if not namen:
            self.leveling.set_favourites([])
            return
        liga = self._favourites_league()
        if liga and liga not in self._favourite_lists():
            # Die übernommene Liste gehört ab jetzt dieser Liga, sonst
            # änderte sie sich mit der, von der sie stammt.
            self._save_favourite_names(namen)
        self.leveling.set_favourites(
            favourite_rows(self._items_of_league(liga), namen,
                           complete=self._league_fully_loaded(liga)),
            league=liga if liga != self._current_league else "")

    def _favourites_league(self) -> str:
        """In welcher Liga die Watchlist zählt: in der des angepinnten
        Charakters (Peter, 2026-12-13 — das Feld gehört dann ganz zu ihm,
        Level, Graph, Gems und Vorräte aus derselben Liga), sonst in der
        oben gewählten (§4.65)."""
        if self._pinned_character:
            for char in self._all_characters:
                if char.name == self._pinned_character and char.league:
                    return char.league
        return self._current_league

    def _items_of_league(self, league: str) -> Iterator[Item]:
        """Alle geladenen Items einer Liga, ohne Herkunftsangaben.

        Bewusst nicht ``_league_wide_items``: Das baut zusätzlich drei
        parallele Listen mit Fachname, Position und Fach-ID auf — bei
        Peters Bestand knapp 59.000 Einträge je Liste, die hier niemand
        braucht. Ein Generator zählt durch, ohne etwas aufzubauen."""
        for items in self._items.get(league, {}).values():
            yield from items
        for char in self._all_characters:
            if char.league == league:
                yield from self._character_items.get(char.name, ())

    def _league_fully_loaded(self, league: str) -> bool:
        """Ist jedes Fach dieser Liga schon einmal abgerufen worden?

        Nur dann ist die Summe vollständig; sonst trägt die Zeile ein
        ``≥``. Ohne diese Unterscheidung sähe eine frisch gestartete
        Sitzung mit halbem Cache wie ein Bestandsverlust aus."""
        geladen = self._items.get(league, {})
        # Für die gewählte Liga liegt die abgeflachte Liste schon bereit;
        # eine andere (die des angepinnten Charakters) wird aus ihrem Baum
        # abgeflacht — derselbe Weg, auf dem ``_leaf_stashes`` entsteht.
        blaetter = (self._leaf_stashes if league == self._current_league
                    else self._flatten_stashes(self._stash_trees.get(league, [])))
        if not blaetter:
            return False
        return all(stash.id in geladen for stash in blaetter)

    def _default_column_config(self) -> list[tuple[str, bool]]:
        return self._with_new_columns([(name, name not in self.DEFAULT_HIDDEN_COLUMNS)
                                       for name in CONFIGURABLE_COLUMNS
                                       if name not in self._NEW_COLUMNS])

    # Später hinzugekommene Spalten und hinter welcher sie stehen: Ganz
    # rechts hinter den Mods wären sie meist nicht zu sehen.
    _NEW_COLUMNS = {"Prio": "Name", "Dust": "Value"}

    @classmethod
    def _with_new_columns(cls, config: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
        """Einsetzen, was die Reihenfolge — auch eine gespeicherte — noch
        nicht kennt."""
        for neu, nachbar in cls._NEW_COLUMNS.items():
            namen = [name for name, _ in config]
            if neu not in namen:
                stelle = namen.index(nachbar) + 1 if nachbar in namen else 0
                config = [*config[:stelle], (neu, True), *config[stelle:]]
        return config

    def _load_column_config(self) -> list[tuple[str, bool]]:
        """Reihenfolge + Sichtbarkeit als JSON-Liste (Peter, 2026-08-01:
        Settings-Dialog mit Drag&Drop-Reihenfolge statt nur einer reinen
        Sichtbarkeits-Menge). Fehlt eine konfigurierbare Spalte im
        gespeicherten Stand (z. B. weil sie erst später hinzukam), wird sie
        sichtbar ans Ende angehängt statt stillschweigend zu verschwinden."""
        stored = self._settings().value("item_table/column_config")
        if stored:
            try:
                raw = json.loads(str(stored))
                order = [(str(d["name"]), bool(d["visible"])) for d in raw
                        if str(d.get("name", "")) in CONFIGURABLE_COLUMNS]
            except (ValueError, TypeError, KeyError):
                order = []
            if order:
                seen = {name for name, _ in order}
                order += [(name, True) for name in CONFIGURABLE_COLUMNS
                          if name not in seen and name not in self._NEW_COLUMNS]
                return self._with_new_columns(order)
        # Migration von der alten reinen Sichtbarkeits-Einstellung (keine
        # Reihenfolge) — sonst Standardreihenfolge, alles sichtbar außer "Type".
        legacy = self._settings().value("item_table/hidden_columns")
        if legacy is not None:
            hidden = {name for name in str(legacy).split(";") if name}
            return self._with_new_columns(
                [(name, name not in hidden) for name in CONFIGURABLE_COLUMNS
                 if name not in self._NEW_COLUMNS])
        return self._default_column_config()

    def _save_column_config(self, column_config: list[tuple[str, bool]]) -> None:
        payload = json.dumps([{"name": name, "visible": visible} for name, visible in column_config])
        self._settings().setValue("item_table/column_config", payload)

    def _apply_column_config(self, column_config: list[tuple[str, bool]]) -> None:
        """Setzt Sichtbarkeit UND visuelle Reihenfolge. Die Tab-Spalte
        bleibt fix an erster Stelle (sie ist nicht Teil von
        ``column_config``, ihre Sichtbarkeit steuert allein die
        Einzelfach-/Aggregat-Logik andernorts)."""
        header = self.table.horizontalHeader()
        header.moveSection(header.visualIndex(TAB_COL), 0)
        target_visual = 1
        for name, visible in column_config:
            col = COLUMNS.index(name)
            self.table.setColumnHidden(col, not visible)
            header.moveSection(header.visualIndex(col), target_visual)
            target_visual += 1
        self._show_priority_column()

    def _show_priority_column(self) -> None:
        """Sichtbar, wenn der Nutzer sie will UND gerade Listen gelten."""
        gewollt = dict(self._load_column_config()).get("Prio", True)
        self.table.setColumnHidden(PRIORITY_COL,
                                   not (gewollt and self.table_model.has_priorities))

    def _toggle_column(self, name: str) -> None:
        """Vom Header-Rechtsklickmenü genutzt: Sichtbarkeit EINER Spalte
        umschalten, Reihenfolge bleibt unangetastet."""
        column_config = [(n, (not visible) if n == name else visible)
                         for n, visible in self._load_column_config()]
        self._apply_column_config(column_config)
        self._save_column_config(column_config)

    def _load_regex_enabled(self) -> bool:
        """Default AN — entspricht PoEs eigener Truhensuche (§4.11)."""
        stored = self._settings().value("item_table/regex_search")
        if stored is None:
            return True
        return str(stored).lower() in ("true", "1")

    def _load_search_limit(self) -> bool:
        """Ab Werk AUS: Die Suche über die ganze Liga ist der Normalfall."""
        stored = self._settings().value("item_table/search_selection_only")
        return str(stored).lower() in ("true", "1")

    def _update_search_placeholder(self) -> None:
        self._filter_edit.setPlaceholderText(
            "🔍 Search only in the selection"
            if self._search_limit_toggle.isChecked()
            else "🔍 Search all tabs of the league — * for everything")

    def _on_search_limit_toggled(self, enabled: bool) -> None:
        """Häkchen "Selection only" (Peter, 2026-12-20). Eine laufende Suche
        zieht sofort um: in die Auswahl zurück oder hinaus auf die Liga."""
        self._settings().setValue("item_table/search_selection_only", enabled)
        self._update_search_placeholder()
        if not self._filter_edit.text():
            return
        if enabled and self._search_all_active and self._search_scope() is not None:
            self._leave_search_all()
        elif not enabled and not self._search_all_active:
            self._enter_search_all()
        self._apply_debounced_search_filter()

    def _on_regex_toggled(self, enabled: bool) -> None:
        self._regex_search_enabled = enabled
        self._settings().setValue("item_table/regex_search", enabled)
        self.proxy.set_regex_enabled(enabled)
        # Laufende Suche sofort mit dem neuen Modus neu auswerten, statt
        # bis zum nächsten Tastendruck den alten Treffer-Stand zu zeigen.
        if self._filter_edit.text():
            self._apply_debounced_search_filter()
        else:
            self._update_summaries()

    _COLUMN_FILTERS_SETTING_KEY = "item_table/column_filters"

    def _setup_filter_row(self) -> None:
        """Ein Feld je Spalte im Kopf (§column_filter.FilterHeader), dazu
        die Filter aus der letzten Sitzung (Peter, 2026-10-02: "was
        angepinnt").

        Getippt wird gedämpft wie im Suchfeld (SEARCH_DEBOUNCE_MS): Jeder
        Filterwechsel läuft über alle Zeilen, und bei der liga-weiten
        Ansicht sind das zehntausende. Ein Pin oder das Löschen greift
        dagegen sofort (§_apply_column_filter)."""
        kopf = self._filter_header
        kopf.set_column_count(len(COLUMNS), f"Filter this column: {PLACEHOLDER}")
        # Die Icon-Spalte hat keinen Text, nach dem sich filtern ließe.
        icon_feld = kopf.filter_edit(ICON_COL)
        icon_feld.setEnabled(False)
        icon_feld.setPlaceholderText("")
        icon_feld.setToolTip("")
        kopf.filter_changed.connect(self._on_filter_field_changed)
        kopf.field_focused.connect(self._build_column_filter_edit)
        self._pending_field_filters: dict[int, str] = {}
        self._field_filter_debounce = QTimer(self)
        self._field_filter_debounce.setSingleShot(True)
        self._field_filter_debounce.setInterval(self.SEARCH_DEBOUNCE_MS)
        self._field_filter_debounce.timeout.connect(self._apply_pending_field_filters)
        gemerkt = self._load_column_filters()
        for col, expr in gemerkt.items():
            self.proxy.set_column_filter(col, expr)
            kopf.set_filter_text_silently(col, expr)
        # Solange niemand einen Filter anfasst, stammen die aktiven aus der
        # letzten Sitzung — das sagt die Leiste dann auch so (§4.62).
        self._filters_from_last_session = bool(gemerkt)
        self._filter_side, self._filter_sets = self._load_other_filter_side()
        self._set_type_boxes(self._load_hidden_types())

    # Charakter- und Truhenansicht haben je eigene Filter (Peter,
    # 2026-12-21: "Wenn ich kurz in die Truhe schalte und zurück, sind die
    # Filter bisher immer gelöscht"). Der Satz der gerade gezeigten Seite
    # steht in den Feldern/Kästchen selbst, der andere hier gemerkt.
    _OTHER_FILTER_SIDE_KEY = "item_table/column_filters_other_side"
    _HIDDEN_TYPES_KEY = "item_table/hidden_types"
    _FILTER_SIDES = ("character", "stash")

    @staticmethod
    def _filters_from_names(roh) -> dict[int, str]:
        """Über den Spalten-NAMEN gespeichert, nicht die Nummer: Kommt eine
        Spalte dazu, rutschte ein gemerkter Filter sonst in die falsche."""
        if not isinstance(roh, dict):
            return {}
        return {COLUMNS.index(name): expr.strip() for name, expr in roh.items()
                if name in COLUMNS and COLUMNS.index(name) > ICON_COL
                and isinstance(expr, str) and expr.strip()}

    def _types_from_list(self, roh) -> set[int]:
        """Ausgeblendete Typen als Liste von Typ-Nummern; Unbekanntes fällt
        weg (eine Kategorie, die es nicht mehr gibt, blendet nichts aus)."""
        if not isinstance(roh, list):
            return set()
        return {tk for tk in roh if isinstance(tk, int) and tk in self._type_checks}

    def _load_hidden_types(self) -> set[int]:
        stored = self._settings().value(self._HIDDEN_TYPES_KEY)
        if not stored:
            return set()
        try:
            return self._types_from_list(json.loads(str(stored)))
        except ValueError:
            return set()

    def _set_type_boxes(self, hidden: set[int]) -> None:
        """Kästchen und Filter in einem Durchgang — ohne Signal liefe je
        Kästchen ein eigener Filterdurchgang (und ein eigenes Speichern)."""
        for tk, box in self._type_checks.items():
            box.blockSignals(True)
            box.setChecked(tk not in hidden)
            box.blockSignals(False)
        self.proxy.replace_filters(
            {c: self.proxy.column_filter(c) for c in self.proxy.filtered_columns()}, hidden)

    @staticmethod
    def _filters_by_name(columns: dict[int, str]) -> dict[str, str]:
        return {COLUMNS[c]: columns[c] for c in sorted(columns)}

    def _load_column_filters(self) -> dict[int, str]:
        stored = self._settings().value(self._COLUMN_FILTERS_SETTING_KEY)
        if not stored:
            return {}
        try:
            return self._filters_from_names(json.loads(str(stored)))
        except ValueError:
            return {}

    def _load_other_filter_side(self) -> tuple[str, dict[str, dict]]:
        """Welche Seite die gemerkten Spaltenfilter meinen, und die Filter
        der anderen. Ohne Eintrag (erster Start nach dem Update) gilt die
        Seite der zuletzt gezeigten Ansicht. Die Typ-Kästchen gehören mit
        dazu (Peter, 2026-12-21: "ja mach bitte")."""
        roh = None
        stored = self._settings().value(self._OTHER_FILTER_SIDE_KEY)
        if stored:
            try:
                roh = json.loads(str(stored))
            except ValueError:
                roh = None
        if isinstance(roh, dict) and roh.get("side") in self._FILTER_SIDES:
            andere = roh["side"]
            gezeigt = next(s for s in self._FILTER_SIDES if s != andere)
            spalten = self._filters_from_names(roh.get("columns"))
            return gezeigt, {andere: {
                "columns": spalten,
                "hidden_types": self._types_from_list(roh.get("hidden_types")),
                "from_last_session": bool(spalten)}}
        pending = getattr(self, "_pending_view", None)
        return (pending["kind"] if pending else "stash"), {}

    def _save_column_filters(self) -> None:
        self._settings().setValue(
            self._COLUMN_FILTERS_SETTING_KEY,
            json.dumps({COLUMNS[c]: self.proxy.column_filter(c)
                        for c in sorted(self.proxy.filtered_columns())}))
        self._settings().setValue(self._HIDDEN_TYPES_KEY,
                                  json.dumps(sorted(self.proxy.hidden_types())))
        andere = next(s for s in self._FILTER_SIDES if s != self._filter_side)
        satz = self._filter_sets.get(andere)
        self._settings().setValue(self._OTHER_FILTER_SIDE_KEY, json.dumps(
            {"side": andere,
             "columns": self._filters_by_name(satz["columns"] if satz else {}),
             "hidden_types": sorted(satz["hidden_types"]) if satz else []}))

    def _use_filter_set(self, side: str) -> None:
        """Auf die Filter der Charakter- bzw. Truhenseite umschalten: Die
        bisherigen (Spaltenfilter UND Typ-Kästchen) werden für ihre Seite
        gemerkt, die der neuen kommen zurück. Innerhalb einer Seite bleibt
        alles wie es ist — zwischen Fächern räumt danach weiter
        §_clear_view_relative_column_filters den Tab-Filter ab."""
        if side == self._filter_side:
            return
        # Ein gerade getippter, noch gedämpfter Filter gehört zur alten Seite.
        self._field_filter_debounce.stop()
        self._apply_pending_field_filters()
        self._filter_sets[self._filter_side] = {
            "columns": {c: self.proxy.column_filter(c) for c in self.proxy.filtered_columns()},
            "hidden_types": self.proxy.hidden_types(),
            "from_last_session": self._filters_from_last_session}
        neu = self._filter_sets.pop(side, None) or {
            "columns": {}, "hidden_types": set(), "from_last_session": False}
        self._filter_side = side
        self.proxy.replace_filters(neu["columns"], neu["hidden_types"])
        for col in range(len(COLUMNS)):
            self._filter_header.set_filter_text_silently(col, neu["columns"].get(col, ""))
        for tk, box in self._type_checks.items():
            # Ohne Signal: sonst liefe je Kästchen ein eigener Filterdurchgang.
            box.blockSignals(True)
            box.setChecked(tk not in neu["hidden_types"])
            box.blockSignals(False)
        self._filters_from_last_session = neu["from_last_session"]
        self._save_column_filters()
        self._update_summaries()

    def _on_filter_field_changed(self, col: int, text: str) -> None:
        self._pending_field_filters[col] = text
        self._field_filter_debounce.start()

    def _apply_pending_field_filters(self) -> None:
        pending, self._pending_field_filters = self._pending_field_filters, {}
        for col, text in pending.items():
            self.proxy.set_column_filter(col, text)
        if pending:
            self._column_filters_changed()

    def _build_column_filter_edit(self, col: int) -> QLineEdit:
        """Das Feld der Spalte im Kopf, mit Vorschlägen aus den Werten, die
        JETZT in der Spalte stehen (Peter, 2026-08-02: "eine Art
        Autovervollständigen mit Combobox über die Items in der Spalte").
        Geholt, sobald das Feld den Fokus bekommt — nicht vorab für alle
        Spalten, siehe ``FilterHeader.field_focused``."""
        self._filter_header.set_suggestions(col, self.table_model.distinct_values(col))
        return self._filter_header.filter_edit(col)

    def _on_table_header_menu(self, pos) -> None:
        header = self.table.horizontalHeader()
        clicked_col = header.logicalIndexAt(pos)
        menu = QMenu(self.table)
        # Das Filterfeld stand bis 2026-10-02 hier im Menü; seither sitzt
        # es in der Zeile unter den Spaltennamen (§_setup_filter_row).
        # Geblieben ist das Löschen aller Filter auf einmal.
        if clicked_col > ICON_COL and self.proxy.filtered_columns():
            clear_action = menu.addAction("✕ Clear All Column Filters")
            clear_action.triggered.connect(self._clear_column_filters)
            menu.addSeparator()
        visible_names = {name for name, visible in self._load_column_config() if visible}
        for i, name in enumerate(COLUMNS):
            if i == TAB_COL:
                continue
            action = menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(name in visible_names)
            action.triggered.connect(lambda _=False, n=name: self._toggle_column(n))
        menu.exec(header.mapToGlobal(pos))

    def _apply_column_filter(self, col: int, expr: str) -> None:
        """Von außen gesetzt (Pin, Test): sofort, und das Feld zeigt ihn."""
        self._pending_field_filters.pop(col, None)
        self._filter_header.set_filter_text_silently(col, (expr or "").strip())
        self.proxy.set_column_filter(col, expr)
        self._column_filters_changed()

    def _column_filters_changed(self) -> None:
        self._filters_from_last_session = False
        self._save_column_filters()
        shown, total = self.proxy.rowCount(), self.table_model.rowCount()
        active = ", ".join(f"{COLUMNS[c]} {self.proxy.column_filter(c)}"
                           for c in sorted(self.proxy.filtered_columns()))
        self._status_msg.setText(
            f"Column filter [{active}]: {shown} of {total} items visible"
            if active else f"Column filter removed — {total} items")
        self._update_summaries()

    def _clear_column_filters(self) -> None:
        self._pending_field_filters.clear()
        for col in range(len(COLUMNS)):
            self._filter_header.set_filter_text_silently(col, "")
        self.proxy.clear_column_filters()
        self._save_column_filters()
        self._status_msg.setText(
            f"All column filters cleared — {self.table_model.rowCount()} items")
        self._update_summaries()

    def _build_filter_bar(self) -> FilterBar:
        """Leiste über der Item-Liste, solange ein Spaltenfilter greift
        (Peter, 2026-12-11: "sonst nicht alle Items angezeigt werden bzw.
        unbewusst ausgeblendet worden sein könnten"). Die Filter bleiben
        über einen Neustart erhalten (2026-10-02, "was angepinnt"); das
        Feld im Spaltenkopf allein ist zu leicht zu übersehen. Bewusst kein
        Nachfrage-Fenster beim Start (Peters Wahl): Die Leiste stört nicht
        und verschwindet mit dem letzten Filter (ARCHITEKTUR §4.62)."""
        self._filter_bar = FilterBar("items")
        self._filter_bar.clear_requested.connect(self._clear_column_filters)
        return self._filter_bar

    def _update_filter_bar(self) -> None:
        """Text und Sichtbarkeit der Leiste — mit den Summen aufgerufen,
        also nach jedem Neuaufbau und jeder Filteränderung."""
        self._filter_bar.update_filters(
            [(COLUMNS[c], self.proxy.column_filter(c))
             for c in sorted(self.proxy.filtered_columns())],
            self.proxy.rowCount(), self.table_model.rowCount(),
            "your last session" if self._filters_from_last_session else "")

    def _connect_worker(self) -> None:
        w = self.worker
        w.logged_in.connect(self._on_logged_in)
        w.login_required.connect(self._on_login_required)
        w.leagues_loaded.connect(self._on_leagues)
        w.characters_loaded.connect(self._on_characters)
        w.stash_list_loaded.connect(self._on_stash_list)
        w.stash_items_loaded.connect(self._on_stash_items)
        w.stash_children_loaded.connect(self._on_stash_children)
        w.character_items_loaded.connect(self._on_character_items)
        w.character_snapshot_loaded.connect(self._on_character_snapshot)
        w.character_tree_loaded.connect(self._on_character_tree)
        w.icon_loaded.connect(self._on_icon)
        w.poe2_probe_loaded.connect(self._on_poe2_probe_loaded)
        w.rate_limit_changed.connect(self._on_rate_limit_changed)
        w.status.connect(self._on_status)
        w.busy_changed.connect(self._on_busy_changed)
        w.job_error.connect(self._on_error)
        w.stash_missing.connect(self._on_stash_missing)
        w.bulk_progress.connect(self._on_bulk_progress)
        w.bulk_finished.connect(self._on_bulk_finished)
        w.offline_changed.connect(self._on_offline_changed)
        w.silent_job_failed.connect(self._on_silent_job_failed)
        w.character_items_loaded.connect(self._note_api_data)
        w.stash_items_loaded.connect(self._note_api_data)
        w.prices_loaded.connect(self._on_prices_loaded)
        w.mod_knowledge_loaded.connect(self._on_mod_knowledge_loaded)
        w.gem_knowledge_loaded.connect(self._on_gem_knowledge_loaded)
        w.unique_variants_loaded.connect(self._on_unique_variants_loaded)
        w.passive_tree_updated.connect(self._on_passive_tree_updated)
        w.update_available.connect(self._on_update_available)
        w.extra_updates_available.connect(self._on_extra_updates_available)

    # --- Worker-Slots (Main-Thread) ------------------------------------ #

    def _on_rate_limit_changed(self, policy: str, rules: list[dict],
                               wait_s: float) -> None:
        """Dashboard aktualisieren und die Rest-Sperre merken.

        Der ``RateLimitManager`` meldet während einer Zwangspause im
        Sekundentakt die Restzeit (§rate_limiter._countdown). Das ist die
        EINZIGE Quelle dafür: die selbst auferlegte Pause (Fenster voll,
        kein HTTP 429) steckt in keinem Header und taucht deshalb auch in
        ``snapshot()`` nicht auf. Der Bulk-Dialog zeigt sie damit an, statt
        minutenlang scheinbar zu hängen."""
        self.dashboard.update_state(policy, rules, wait_s)
        self._rate_limit_wait_until = (time.monotonic() + wait_s) if wait_s > 0 else 0.0

    def _on_logged_in(self, account_name: str) -> None:
        """``account_name`` kommt aus einem frischen ``/profile``-Aufruf
        (§ApiWorker._after_auth) — sowohl nach einem interaktiven Login als
        auch nach einem kalten Start mit noch gültigem gespeichertem Token.

        Steht im Speicher nicht bereits der Stand GENAU DIESES Kontos, wird
        er über ``_switch_active_account_data`` hergestellt: alles Alte
        verwerfen, danach die Cache-Datei dieses Kontos laden. Das deckt
        zwei Fälle ab, die beide dieselbe Behandlung brauchen:

        * **Kontowechsel** — der Stand des ALTEN Kontos wird verworfen,
          nicht vermischt (Peter, 2026-08-02: "Wenn ich den Account
          wechsle, habe ich dann meine eigenen Daten?").
        * **Anmeldung, während gar kein Konto aktiv ist** — bis zum
          2026-12-27 auch nach jedem Logout, der den Speicher damals
          leerte. Hier MUSS von der Platte nachgeladen
          werden. Die frühere Fassung prüfte zusätzlich auf
          ``self._account_name`` und übersprang den Zweig deshalb genau
          dann, wenn nichts geladen war — der leere Speicher blieb leer,
          und der erste ``_persist_cache()`` danach überschrieb die
          gefüllte Cache-Datei mit dem Nichts. Realer Datenverlust bei
          Peter, 2026-08-03 (FALLSTRICKE #62).

        Der Normalfall — kalter Start, bei dem ``_restore_cached_data``
        den Stand schon geladen hat — durchläuft den Zweig nicht, die
        Namen stimmen dann bereits überein."""
        if account_name != self._account_name:
            self._switch_active_account_data(account_name)
        self._account_name = account_name
        # Erst jetzt steht das Konto bestätigt fest. Eine Instanz, die
        # beim Start in den Nur-Lese-Modus musste, wird hier vollwertig,
        # wenn sie sich mit einem anderen Konto anmeldet — Peters Bedingung
        # "bzw. anderer Account".
        self._claim_account(account_name)
        self._settings().setValue(self._ACCOUNT_SETTING_KEY, account_name)
        self._logged_in = True
        # Die Fixierung gehört zum Konto (§4.65); einmal abrufen, damit
        # die XP-Basis steht, bevor der erste Zonenwechsel kommt.
        self._load_pinned_character()
        self._fetch_pinned_character()
        self._login_button.setText(f"⚷ {account_name}")
        self._login_button.setMenu(self._account_menu)
        self._login_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._update_online_controls_enabled()
        # Der Login IST ein geglückter Abruf (``/profile``, §ApiWorker.
        # _after_auth) — damit ist die LED belegt grün. Ohne diesen Anschluss
        # bliebe sie die ganze Sitzung grau: ``offline_changed`` meldet nur
        # ZUSTANDSWECHSEL, und wer nie offline war, bekommt nie ein Signal.
        self._set_connection_led("online")
        self._close_login_prompts()
        self.worker.submit(FetchLeaguesJob())
        self.worker.submit(FetchCharactersJob())

    # --- Login sichtbar machen (§4.47) ---------------------------------- #

    _WELCOME_SEEN_KEY = "welcome/seen"
    _WELCOME_ON_STARTUP_KEY = "welcome/on_startup"

    def _cache_summary_text(self) -> str:
        """Eine Zeile für den Willkommensdialog: Lohnt sich das Einloggen
        überhaupt, oder ist ohnehin alles da?

        Gezählt werden die Fächer MIT DATEN (``_last_loaded``), nicht die
        bekannten Fächer: Ein Baum mit 2295 Einträgen, von denen zwei
        geladen sind, wäre eine irreführende Zahl."""
        leagues = len(self._stash_trees)
        tabs = sum(len(v) for v in self._last_loaded.values())
        characters = len(self._all_characters)
        if not (leagues or tabs or characters):
            return "No local data yet — logging in is the only way to see anything."
        stamps = [iso for league in self._last_loaded.values() for iso in league.values()]
        stamps += list(self._character_items_loaded.values())
        teile = [f"{leagues} league(s)", f"{tabs} stash tab(s) with data",
                 f"{characters} character(s)"]
        text = "Stored on this PC: " + ", ".join(teile) + "."
        if stamps:
            neueste = datetime.fromisoformat(max(stamps)).astimezone()
            text += f" Last updated {neueste:%Y-%m-%d %H:%M}."
        return text

    def _maybe_show_welcome_dialog(self) -> None:
        """Startdialog, wenn kein gültiges Token vorliegt.

        Peters Wunsch war "beim ersten Start zum Konfigurieren und Login,
        danach nur noch wenn kein Token da ist". Beides ist dieselbe
        Bedingung: Beim allerersten Start GIBT es nie ein gültiges Token.
        Unterschiedlich ist nur der Inhalt — ``first_run`` blendet den
        "Getting started"-Abschnitt ein.

        Der Dialog hängt als Kind am Hauptfenster und liegt dadurch
        dauerhaft darüber (§_LoginPromptBase). Gemerkt wird er trotzdem,
        um ihn nach einem geglückten Login wieder schließen zu können."""
        settings = self._settings()
        first_run = str(settings.value(self._WELCOME_SEEN_KEY, "")).lower() not in ("true", "1")
        on_startup = str(settings.value(self._WELCOME_ON_STARTUP_KEY, "true")).lower() in ("true", "1")
        settings.setValue(self._WELCOME_SEEN_KEY, "true")
        if not (first_run or on_startup):
            return
        dialog = WelcomeDialog(self._cache_summary_text(), first_run=first_run,
                               show_on_startup=on_startup, parent=self)
        dialog.login_requested.connect(lambda: self.worker.submit(LoginJob()))
        dialog.settings_requested.connect(self._open_settings_dialog)
        dialog.finished.connect(
            lambda _result: self._settings().setValue(
                self._WELCOME_ON_STARTUP_KEY,
                "true" if dialog.show_again.isChecked() else "false"))
        self._welcome_dialog = dialog
        dialog.show()

    def _show_session_expired_dialog(self, reason: str) -> None:
        """Ablauf mitten in der Sitzung. Nicht-modal, damit der Cache
        durchsuchbar bleibt (§4.8, FALLSTRICKE #46).

        Nur EIN Exemplar: Nach einem 401 kann eine ganze Reihe bereits
        eingereihter Jobs hinterherlaufen und jeweils denselben Anlass
        melden — ohne diese Sperre stapelten sich die Fenster."""
        vorhandener = self._session_expired_dialog
        if vorhandener is not None and vorhandener.isVisible():
            vorhandener.raise_()
            return
        dialog = SessionExpiredDialog(reason, parent=self)
        dialog.login_requested.connect(lambda: self.worker.submit(LoginJob()))
        self._session_expired_dialog = dialog
        dialog.show()

    def _close_login_prompts(self) -> None:
        """Nach einem erfolgreichen Login haben beide Dialoge ihren Zweck
        erfüllt — ein stehengebliebenes "Your login has expired" neben
        einem angemeldeten Fenster wäre schlicht falsch. Betrifft auch
        den Fall, dass der Login über den Toolbar-Knopf lief, während
        das Popup offen stand."""
        for attribut in ("_welcome_dialog", "_session_expired_dialog"):
            dialog = getattr(self, attribut)
            if dialog is not None:
                dialog.close()
                setattr(self, attribut, None)

    def _on_login_required(self, reason: str, kind: str = "") -> None:
        """Auch vom Token-Ablauf MITTEN in der Session erreicht (nicht nur
        beim Start) — ``AuthError`` kann aus jedem Job kommen, auch einem
        stillen Auto-Refresh-Tick. ``_logged_in = False`` stoppt in diesem
        Fall den Auto-Refresh (§4.8), sonst würde er im Takt mit demselben,
        bereits als ungültig bekannten Token weiter gegen die API laufen —
        real beobachtet: mehrere Minuten lang HTTP 401 im Log, alle exakt
        einen Takt auseinander (damals der feste 40s-Timer), bis der Nutzer
        den Login-Button von Hand bemerkt (Rückfrage "Automatik hat nicht
        hingehauen").

        Ändert BEWUSST NICHTS an ``self._account_name`` oder den geladenen
        Fach-/Item-/Charakterdaten — ein unfreiwilliger Token-Ablauf soll
        die gerade sichtbare (Cache-)Ansicht nicht wegreißen, ein
        ausdrücklicher Logout ebenso wenig. Einen Kontowechsel erkennt
        ``_on_logged_in``.

        ``kind`` unterscheidet die drei Anlässe (§4.47): Programmstart
        ohne Token, Ablauf mitten in der Sitzung, ausdrücklicher Logout.
        Der Aufräumteil unten ist für alle drei gleich, nur der Hinweis
        an den Nutzer nicht — nach einem selbst ausgelösten Logout wäre
        ein Fenster "Sie sind nicht mehr angemeldet" eine Frechheit.
        Default ``""`` heißt "Anlass unbekannt": dann nur aufräumen, kein
        Dialog."""
        self._logged_in = False
        self._login_button.setText("🔑 Log in")
        self._login_button.setMenu(None)
        self._login_button.setPopupMode(QToolButton.ToolButtonPopupMode.DelayedPopup)
        self._status_msg.setText(reason)
        self._update_online_controls_enabled()
        self._refresh_leveling_panel()          # sagt jetzt, warum keine Rate kommt
        # Zurück auf Grau, nicht auf Rot: Ohne Token fragen wir gar nicht
        # erst (§_skip_unauthenticated). Über GGGs Erreichbarkeit sagt das
        # nichts, und Rot hieße hier "GGG ist weg", obwohl der Server
        # einwandfrei laufen kann.
        self._set_connection_led("unknown")
        if kind == LOGIN_NO_TOKEN:
            self._maybe_show_welcome_dialog()
        elif kind == LOGIN_EXPIRED:
            self._show_session_expired_dialog(reason)

    def _on_logout_clicked(self) -> None:
        """Nutzer wählt "Log out" im Konto-Menü (Peter, 2026-08-02, zum
        fehlenden Logout: "Für ein öffentliches Werkzeug eine Sackgasse").

        Nur das Token geht; Konto und Ansicht bleiben, wie bei einem
        abgelaufenen Token (``_on_login_required``) und wie nach einem
        Neustart ohne Anmeldung. Bis zum 2026-12-27 wurde hier alles
        geleert: Zonen, Atlas und Delve suchten danach unter einem Konto
        ohne Namen und waren leer (Peter: "funktionieren noch nicht im
        Offline-Modus"). Meldet sich ein ANDERES Konto an, verwirft
        ``_on_logged_in`` das alte."""
        self.worker.submit(LogoutJob())

    def _reset_session_data(self) -> None:
        """Leert alle konto-/liga-gebundenen Daten im Speicher UND die
        sichtbaren Widgets, beim Kontowechsel
        (``_switch_active_account_data``). Absichtlich NICHT betroffen:
        ``_price_indexes`` (poe.ninja-Preise gelten pro Liga, nicht pro
        Konto, ein Neuabruf nur wegen des Kontowechsels wäre verschwendet)
        und ``_offline``/``_live_leagues`` (Spielzustand, kein Konto-Bezug).
        """
        self._all_characters = []
        self._stash_trees = {}
        self._items = {}
        self._last_loaded = {}
        self._character_items = {}
        self._character_items_loaded = {}
        # Der Speicher ist jetzt leer — was für das bisherige Konto auf der
        # Platte lag, sagt über das nächste nichts mehr aus. Der Aufrufer
        # setzt den Wert neu, sobald er einen Kontostand geladen hat
        # (``_switch_active_account_data``).
        self._persisted_scale = 0
        self._leaf_stashes = []
        self._current_league = ""
        self._current_tab_name = ""
        self._current_stash_id = None
        self._current_character_name = None
        self._current_stash_selection = None
        self._showing_aggregate = False
        self._search_all_active = False
        self._large_search_items = None
        self._item_history.clear()
        self._session_fetched_chars.clear()
        self._filter_edit.clear()
        self.tree.set_stashes([])
        self.character_list.set_characters([])
        self._mark_shown()
        self.table_model.set_items([])
        self.history_model.set_entries([])

    def _switch_active_account_data(self, account_name: str) -> None:
        """Von ``_on_logged_in`` gerufen, wenn das gerade bestätigte Konto
        NICHT dem entspricht, dessen Daten im Speicher stehen (siehe dort).
        Leert zunächst alles (``_reset_session_data``), lädt danach den
        eigenen Cache-Stand des neuen Kontos (falls vorhanden — ein noch
        nie auf diesem Rechner genutztes Konto startet einfach leer, wird
        aber nicht mit dem alten vermischt)."""
        # Die Sammlung des BISHERIGEN Kontos noch sichern, bevor der Name
        # wechselt — danach zeigte ``path_for`` auf die falsche Datei.
        self._save_mod_collection(force=True)
        self._reset_session_data()
        cached = data_cache.load(data_cache.path_for(account_name))
        if cached is not None:
            self._all_characters = cached.characters
            self._stash_trees = {league: self._nest_folder_members(tree)
                                 for league, tree in cached.stash_trees.items()}
            self._items = cached.items_by_league
            self._last_loaded = cached.last_loaded
            self._character_items = cached.character_items
            self._character_items_loaded = cached.character_items_loaded
            self._persisted_scale = self._scale_of(cached)
        self._account_name = account_name    # §4.52 braucht ihn für den Pfad
        # Erst mit dem neuen Namen: Wer zwischendurch nachliest, holte sonst
        # noch einmal den Verlauf des alten Kontos. Bis zum 2026-12-27 blieb
        # er stehen und landete in der Datei des neuen (FALLSTRICKE #140).
        self._xp_watch.clear()
        self._restored_xp_history = self._last_seen = self._outages = None
        self._restore_mod_collection()
        self._rebuild_league_combo(None)

    def _update_online_controls_enabled(self) -> None:
        """Sperrt Online-Funktionen, solange kein gültiger Login besteht.

        Ohne dieses Gate blieb z. B. "Load All Tabs" bei abgelaufenem oder
        fehlendem Token anklickbar, solange noch ein Daten-Cache aus einer
        früheren Sitzung vorlag (der auch ohne Login sichtbar bleibt, siehe
        ``_restore_cached_data``): der Fortschrittsdialog öffnete sich, der
        zugehörige Job wurde vom Worker aber lautlos verworfen
        (``ApiWorker._skip_unauthenticated``) — der Dialog blieb dadurch für
        immer bei 0 % hängen, ohne jede Fehlermeldung.

        Bewusst NICHT betroffen: Stash-Baum, Charakterliste und
        Liga-Auswahl bleiben nutzbar, damit gecachte Daten weiter offline
        durchsuchbar sind — genau der Zweck des Caches.

        Dieselbe Sperre greift, wenn eine ANDERE Instanz dieses Konto
        bewirtschaftet (§_claim_account). Sie ist dort allerdings nur
        Höflichkeit gegenüber dem Nutzer, damit niemand ins Leere klickt —
        der eigentliche Schutz sitzt im Worker (``_skip_read_only``) und
        hängt nicht daran, dass hier jeder Knopf aufgezählt ist."""
        live = self._logged_in and not self._read_only
        self._refresh_action.setEnabled(live)
        self._load_all_action.setEnabled(live)
        self._refresh_mode_combo.setEnabled(live)

    def _on_leagues(self, leagues: list[str]) -> None:
        self._live_leagues = set(leagues)
        self._rebuild_league_combo(leagues)

    def _on_league_changed(self, league: str) -> None:
        if not league or league == self._current_league or league == self._ARCHIVED_HEADER:
            return  # Header-Zeile ist nicht anwählbar, aber sicherheitshalber abgefangen
        self._current_league = league
        self._settings().setValue(self._LAST_LEAGUE_SETTING_KEY, league)
        if self._pending_view is not None and self._pending_view["league"] != league:
            self._pending_view = None  # andere Liga gewählt: nichts mehr zurückholen
        self._showing_aggregate = False
        self._current_stash_id = None  # Fach-IDs gelten nur innerhalb einer Liga
        self._search_return_character = None
        self._current_character_name = None
        self._current_stash_selection = None
        # Itemliste gehoerte zur vorigen Liga (Fach/Charakter dort ausgewaehlt) —
        # ohne dieses Leeren blieb sie nach einem Liga-Wechsel sichtbar stehen,
        # obwohl keine Auswahl mehr dazu passt (Peter, 2026-08-03).
        self._mark_shown()
        self.table_model.set_items([])
        self.history_model.set_entries([])
        self._status_msg.setText(f"{league}: select a tab or character to view items")
        self._apply_character_league_filter()
        cached_tree = self._stash_trees.get(league)
        if cached_tree is not None:
            # Sofort anzeigen (aus dieser Session oder vom letzten Programmstart) …
            self._activate_stash_tree(cached_tree)
        else:
            self.tree.set_stashes([])
            self._leaf_stashes = []
        if self._search_all_active or self._filter_edit.text():
            # Laufende Suche auf die neue Liga umziehen. Auch eine auf die
            # Auswahl begrenzte: Dort ist noch nichts ausgewählt.
            self._enter_search_all()
        self._update_tree_offline_display()
        if self._current_league_is_archived():
            # Liga beendet (nicht mehr in /account/leagues) — kein Netzwerk-
            # Versuch, der ohnehin nur scheitern kann.
            self._status_msg.setText(
                f"{league}: league ended — showing the last known state "
                "(no more online access).")
        elif self.worker.rate_limiter.pacing_blocked("stash-list-request-limit"):
            # Fenster für Fach-LISTEN-Abrufe schon zu voll (z. B. mehrere
            # schnelle Liga-Wechsel hintereinander) — der gecachte Baum
            # steht bereits, der nächste Auto-Sweep oder ein manueller
            # Refresh holt die Bestätigung nach (FALLSTRICKE #47/#48).
            self._ensure_prices_loaded(league)
        else:
            # … und trotzdem im Hintergrund bestätigen/aktualisieren (wie bisher).
            self.worker.submit(FetchStashListJob(league))
            self._ensure_prices_loaded(league)
        # ERST NACH _ensure_prices_loaded: bei einem Cache-Treffer landet der
        # Preis-Index synchron in self._price_indexes (siehe dort) — davor
        # aufgerufen würde stets None sehen, auch wenn der Cache-Treffer
        # direkt danach eintrifft.
        self.table_model.set_price_index(self._price_indexes.get(league))
        self.history_model.set_price_index(self._price_indexes.get(league))
        # Die Liste ist beim Liga-Wechsel bereits geleert worden, der dabei
        # ausgelöste modelReset lief also noch gegen den Preis-Index der
        # VORIGEN Liga. Ohne diesen Aufruf bliebe der "No prices"-Hinweis
        # beim Wechsel nach SSF aus (und beim Wechsel zurück stehen).
        self._update_value_sum()
        # Stash-Modus soll sofort auf die neue Liga umsteigen statt den
        # Rest-Takt der vorherigen Liga abzuwarten. NICHT zurückgesetzt:
        # _refresh_mode_policy — die Policy eines Fach-Abrufs
        # ("stash-request-limit") ist liga-unabhängig, ein Reset hier
        # würde `pacing_blocked`/`steady_pace_interval_s` bis zum ersten
        # Job der neuen Liga auf den globalen, kontaminierbaren
        # `_last_policy`-Fallback zurückwerfen — exakt die Lücke, die
        # FALLSTRICKE #33 schon einmal geschlossen hat (FALLSTRICKE #48).
        self._refresh_mode_pending = False
        self._refresh_mode_next_due = 0.0
        self._stash_mode_round_picks = 0
        self._stash_mode_coverage_cursor = 0
        self._stash_mode_list_refresh_due = False
        self._refresh_mode_priority_id = None  # Fach-IDs gelten nur innerhalb einer Liga

    def _ensure_prices_loaded(self, league: str) -> None:
        """Preise für eine Liga bereitstellen: Disk-Cache zuerst (kein
        Netzwerk, sofort verfügbar), sonst Nachladen im Hintergrund über
        den Worker — unabhängig vom GGG-Login/Online-Status, poe.ninja ist
        ein eigener, unauthentifizierter Dienst."""
        if league in self._price_indexes:
            return
        cached = price_cache.load(league)
        if cached is not None:
            self._price_indexes[league] = cached
            return
        self.worker.submit(FetchPricesJob(league))

    def _on_prices_loaded(self, league: str, index: PriceIndex) -> None:
        self._price_indexes[league] = index
        price_cache.save(league, index)
        if league == self._current_league:
            # Preise treffen meist NACH den Items ein (Hintergrund-Abruf,
            # §_ensure_prices_loaded) — Value-Spalte/-Summe füllen sich
            # dadurch nachträglich, ohne dass der Nutzer neu klicken muss.
            self.table_model.set_price_index(index)
            self.history_model.set_price_index(index)
            self._update_value_sum()
            self._refresh_detail()
        self._drive_refresh_mode()

    def _on_update_available(self, release: update_check.Release) -> None:
        """Ein neueres Release (§4.57) — als Link, geklickt wird selbst.

        Ohne eigene Farbe: Qt nimmt die Link-Farbe der Systempalette, auf
        Peters Windows 11 dunkel #99ebff auf #1e1e1e, Kontrast 12,5:1
        (nativ gemessen). Eine feste Farbe hätte im hellen Modus neu
        gerechnet werden müssen und läge näher an den gelben Warnungen
        links daneben."""
        self._new_release = release
        self._show_updates()

    def _on_extra_updates_available(self, neuere: list[extra_updates.ExtraUpdate]) -> None:
        self._extra_updates = neuere
        self._show_updates()

    def _extras_to_check(self) -> tuple[extra_updates.Installed, ...]:
        """Nur Module aus unserem Repo: Ein fremdes mit demselben Schlüssel
        hat mit unseren Versionsnummern nichts zu tun."""
        return tuple(extra_updates.Installed(d.key, d.name, d.version)
                     for d in extra_files.in_use(self._extra_files)
                     if d.page.rstrip("/") == extra_updates.PAGE)

    def _show_updates(self) -> None:
        """PoE-VIEW2 und die Module in einer Anzeige. Ein Modul steht mit
        Namen da, mehrere nur als Zahl — die Statusleiste ist voll genug,
        die Einzelheiten nennt der Tooltip."""
        def link(adresse: str, text: str) -> str:
            return f'<a href="{html.escape(adresse, quote=True)}">{html.escape(text)}</a>'

        teile, zeilen = [], []
        if self._new_release is not None:
            teile.append(link(self._new_release.url, f"{self._new_release.version} available"))
            zeilen.append(f"PoE-VIEW2 {self._new_release.version} (you have {__version__})")
        if self._extra_updates:
            erstes = self._extra_updates[0]
            text = (f"{erstes.title} {erstes.version} available" if len(self._extra_updates) == 1
                    else f"{len(self._extra_updates)} newer extras available")
            if any(u.needs_newer_app for u in self._extra_updates):
                text += " (update PoE-VIEW2 first)"
            teile.append(link(erstes.url, text))
            zeilen += [f"{u.title} {u.version} (you have {u.installed})"
                       + (", needs a newer PoE-VIEW2" if u.needs_newer_app else "")
                       for u in self._extra_updates]
        self._update_label.setText(" · ".join(teile))
        text = "\n".join([
            "Available on GitHub:", *zeilen, "",
            "Nothing is downloaded automatically, the link opens the release page.",
            "The check can be switched off under Settings → Updates."])
        # Namen stammen aus den Moduldateien: kein HTML daraus.
        self._update_label.setToolTip(
            f'<p style="white-space:pre">{html.escape(text)}</p>')

    def _on_mod_knowledge_loaded(self, knowledge: mod_knowledge.Knowledge | None) -> None:
        """Ergebnis von `FetchModKnowledgeJob` (§4.53) — `None`, wenn
        weder ein gültiger Cache noch ein frischer Download vorlagen
        (z. B. erster Start ohne Netz)."""
        self._mod_knowledge = knowledge
        if knowledge is None:
            log.info("Mod-Wissen: kein Stand verfügbar (kein Cache, Download fehlgeschlagen)")
        else:
            log.info("Mod-Wissen geladen: %d Tier-Leitern", len(knowledge))
        # Steht das Album schon offen, bekommt es die Leitern nachgereicht
        # (§4.53.6) — der Download braucht beim Start ein paar Sekunden,
        # und ein Album ohne Tiers wäre bis zum nächsten Öffnen blind.
        dialog = getattr(self, "_mod_album_dialog", None)
        if knowledge is not None and dialog is not None and dialog.isVisible():
            dialog.update_knowledge(knowledge)
        self._refresh_priority_views()
        self.table_model.refresh_dust()
        self.history_model.refresh_dust()

    def _dust_of(self, item: Item) -> DustCell | None:
        """Für die Dust-Spalten von Liste und Verlauf (§4.83)."""
        wissen = self._mod_knowledge
        return dust_cell(item, wissen.affixes if wissen is not None else None,
                         self._copied_mods)

    def _dust_text(self, item: Item) -> str:
        zelle = self._dust_of(item)
        return f"Dust {zelle.text}" if zelle is not None else ""

    def _on_mods_taken_over(self, item: Item) -> None:
        self.table_model.refresh_dust()
        self.history_model.refresh_dust()
        self._book_copied_mods([item])
        self._refresh_detail()

    def _copied_for_counting(self, item: Item) -> CopiedItem | None:
        """Beim Zählen selbst ist der Text gleich mit verbucht."""
        return self._copied_mods.take_unbooked(item) or self._copied_mods.find(item)

    def _book_copied_mods(self, items: Iterable[Item]) -> None:
        """Die Mod-Sammlung nach den Texten aus dem Spiel berichtigen
        (§4.96), jeden Text einmal."""
        for item in items:
            if not self._copied_mods.has_unbooked():
                return
            kopiert = self._copied_mods.take_unbooked(item)
            if kopiert is not None:
                n = self._mod_collection.split_rolls(item, kopiert)
                log.info("Mod-Sammlung: %d Zeilen nach dem Spiel berichtigt.", n)

    def _on_unique_variants_loaded(self, varianten) -> None:
        """Die Unique-Fassungen (§4.74) — ``None`` ohne Cache und ohne Netz;
        dann bleibt Legacy einfach unerkannt."""
        self._unique_variants = varianten
        if varianten is None:
            log.info("Unique-Fassungen: kein Stand verfügbar")
            return
        log.info("Unique-Fassungen geladen: %d Uniques mit alten Fassungen", len(varianten))
        self.table_model.legacy_source = lambda item: self._legacy_of(item) is not None
        self.table_model.refresh_search_haystacks()
        self._refresh_detail()

    def _legacy_of(self, item: Item):
        return self._unique_variants.judge(item) if self._unique_variants is not None else None

    def _on_gem_knowledge_loaded(self, knowledge) -> None:
        """RePoEs Gem-Daten (§4.63) — ``None`` ohne Cache und ohne Netz;
        dann fehlt im Gem-Tooltip nur der Block "nächste Stufe"."""
        if knowledge is None:
            log.info("Gem-Wissen: kein Stand verfügbar")
        else:
            log.info("Gem-Wissen geladen: %d Gems", len(knowledge))
        self.leveling.set_gem_knowledge(knowledge)

    def _on_characters(self, characters: list[Character]) -> None:
        """/character liefert ligenübergreifend; gefiltert wird lokal übers Dropdown.

        Kein eigener Liga-Level in der Liste (spart eine Ebene) — das
        Liga-Dropdown steuert Charaktere und Stash-Tabs gemeinsam, ein
        Wechsel zwischen Ligen ist bei Items/Stash ohnehin nicht möglich.
        """
        self._all_characters = characters
        self._apply_character_league_filter()
        self._persist_cache()

    def _apply_character_league_filter(self) -> None:
        filtered = [c for c in self._all_characters if c.league == self._current_league]
        self.character_list.set_characters(filtered)
        self._restore_view()

    def _activate_stash_tree(self, stashes: list[StashTab]) -> None:
        """Baum rendern + abgeflachte Liste aktualisieren — für Live- und
        Cache-Daten. Setzt voraus, dass ``stashes`` bereits unter der
        aktuellen Liga in ``_stash_trees`` hängt: ``_tab_positions()`` für
        die Pos.-Spalte liest von dort."""
        self._leaf_stashes = self._flatten_stashes(stashes)
        last_loaded = self._last_loaded.get(self._current_league, {})
        item_counts = self._item_counts_for_current_league()
        self.tree.set_stashes(stashes, last_loaded=last_loaded, item_counts=item_counts,
                              positions=self._tab_positions())
        self._update_refresh_status()
        # Der eine Ort, an dem die abgeflachte Fachliste entsteht — für
        # Live- wie Cache-Daten. Damit sind Programmstart, Liga-Wechsel
        # und ein neuer Fach-Abruf mit einem Aufruf abgedeckt (§4.45).
        self._update_favourites()
        self._restore_view()

    def _item_counts_for_current_league(self) -> dict[str, int]:
        """stash_id → tatsächlich geladene Item-Anzahl — überschreibt im Baum
        den bloßen API-Hinweis (metadata.items bei Map-/Unique-Kindern)."""
        return {sid: len(items)
                for sid, items in self._items.get(self._current_league, {}).items()}

    def _on_stash_list(self, stashes: list[StashTab], silent: bool) -> None:
        """``silent=True`` kommt vom periodischen Listen-Refresh des
        Stash-Modus (§_drive_refresh_mode) — deckt Umsortierungen/neue/
        entfernte Fächer auf, die ein reiner Item-Sweep nie bemerken würde,
        ohne den laufenden Sweep selbst zu unterbrechen."""
        # Erst die flache Liste in die echte Ordner-Struktur bringen, dann
        # mergen: so füllen sich die Ordner aus der Liste selbst und der Merge
        # kümmert sich nur noch um Spezial-Tab-Kinder (§_nest_folder_members).
        stashes = self._nest_folder_members(stashes)
        # Die Liga-LISTE der API kennt die Kinder von Spezial-Tabs (MapStash,
        # UniqueStash) nicht — ohne Merge gingen bereits entdeckte Unter-Tabs
        # bei jedem Listen-Refresh/Liga-Wechsel wieder verloren.
        old = self._stash_trees.get(self._current_league)
        if old:
            self._merge_known_children(stashes, old)
        self._stash_trees[self._current_league] = stashes
        self._activate_stash_tree(stashes)
        if self._search_all_active:
            self._enter_search_all()  # Suchansicht auf die frische Liste umstellen
        self._persist_cache()
        if silent:
            # Policy-Name JETZT festhalten, siehe Kommentar in
            # _count_silent_refresh.
            self._refresh_mode_policy = self.worker.rate_limiter.last_policy
            self._note_refresh_mode_job_done()

    @staticmethod
    def _nest_folder_members(stashes: list[StashTab]) -> list[StashTab]:
        """Ordner-Inhalte aus der flachen API-Liste unter ihren Ordner hängen.

        GGG liefert die Fächer FLACH: ein Fach, das im Spiel in einem Ordner
        liegt, kommt als ganz normaler Listeneintrag mit ``folder`` = ID des
        Ordners. Dessen ``index`` setzt die Zählung des Ordners fort und
        überschneidet sich mit der anderer Ordner — als Truhen-Position ist er
        ohnehin unbrauchbar (FALLSTRICKE #21). Ohne diese Umformung landen die
        Ordner-Inhalte auf der obersten Ebene und schieben sich zwischen die
        echten Fächer; die Baum-Reihenfolge weicht dadurch von der im Spiel ab
        und die Ordner bleiben leer (FALLSTRICKE #38).

        Ein Mitglied, das der Ordner bereits kennt (aus einem früheren Abruf
        grafted), wird ersetzt statt ein zweites Mal eingehängt — sonst stünde
        dasselbe Fach zweimal im Baum. Bereits entdeckte Unter-Tabs des
        alten Eintrags bleiben dabei erhalten.

        Zeigt ``folder`` auf eine unbekannte ID, bleibt das Fach oben stehen:
        besser an der falschen Stelle sichtbar als gar nicht.
        """
        folders = {s.id: s for s in stashes if s.is_folder}
        if not folders:
            return list(stashes)
        top: list[StashTab] = []
        for stash in stashes:
            parent = folders.get(stash.folder) if stash.folder else None
            if parent is None or parent is stash:
                top.append(stash)
                continue
            for i, known in enumerate(parent.children):
                if known.id == stash.id:
                    if not stash.children and known.children:
                        stash.children = known.children
                    parent.children[i] = stash
                    break
            else:
                parent.children.append(stash)
        return top

    @staticmethod
    def _merge_known_children(new_stashes: list[StashTab],
                              old_stashes: list[StashTab]) -> None:
        """Überträgt in früheren Abrufen entdeckte Spezial-Tab-Kinder in die
        frisch geladene Stash-Liste (in-place).

        Läuft nach ``_nest_folder_members``, die Ordner also bereits aus der
        Liste selbst gefüllt. Ein LEERER Ordner ist damit echt leer und darf
        seine alten Mitglieder nicht zurückbekommen — sonst tauchten im Spiel
        gelöschte oder herausgezogene Fächer wieder auf."""
        old_by_id: dict[str, StashTab] = {}

        def index(stashes: list[StashTab]) -> None:
            for stash in stashes:
                old_by_id[stash.id] = stash
                index(stash.children)

        def graft(stashes: list[StashTab]) -> None:
            for stash in stashes:
                if stash.children:
                    graft(stash.children)  # Ordner: Kinder kommen aus der Liste selbst
                elif not stash.is_folder:
                    old = old_by_id.get(stash.id)
                    if old is not None and old.children:
                        stash.children = old.children

        index(old_stashes)
        graft(new_stashes)

    @staticmethod
    def _flatten_stashes(stashes: list[StashTab]) -> list[StashTab]:
        """Rekursiv alle Nicht-Container-Tabs einsammeln (Reihenfolge wie im Baum).

        Container = Ordner oder Spezial-Tabs mit bereits entdeckten Kindern
        (MapStash/UniqueStash) — bei denen sind die KINDER die ladbaren
        Einheiten. Ein Spezial-Tab vor seiner Entdeckung hat keine children
        und zählt als Leaf — sein erster Abruf liefert dann die Kinder.
        """
        flat: list[StashTab] = []
        for stash in stashes:
            if stash.is_folder or stash.children:
                flat.extend(MainWindow._flatten_stashes(stash.children))
            else:
                flat.append(stash)
        return flat

    @staticmethod
    def _find_stash(stashes: list[StashTab], stash_id: str) -> StashTab | None:
        for stash in stashes:
            if stash.id == stash_id:
                return stash
            found = MainWindow._find_stash(stash.children, stash_id)
            if found is not None:
                return found
        return None

    # Tab-Typen, die am Einzel-Endpunkt children statt items liefern (§4.10)
    SPECIAL_TAB_TYPES = frozenset({"MapStash", "UniqueStash"})

    def _parent_id_of(self, stash_id: str) -> str | None:
        """Substash-Eltern-ID (nur bei Kindern von Spezial-Tabs, sonst None)."""
        stash = self._find_stash(self._stash_trees.get(self._current_league, []), stash_id)
        return stash.parent if stash is not None else None

    def _clear_view_relative_column_filters(self) -> None:
        """Tab- und Position-Spalte sind relativ zur gerade angezeigten
        Ansicht (Charakter-Slot- vs. Truhenfach-Namen, Fach-Position vs.
        gar keine Position) — ein Filter darauf verliert beim Wechsel zu
        einer anderen Ansicht seinen Sinn und kann dort ALLE Items
        unsichtbar machen, ohne dass der Grund erkennbar ist, wenn die
        Spalte in der neuen Ansicht sogar automatisch ausgeblendet ist
        (Peter, 2026-08-02: "Tab->MainInventory gibt es im Stash nicht und
        es werden deshalb keine Items angezeigt"). Aufgerufen an jeder
        Stelle, die auf eine tatsächlich ANDERE Quelle umschaltet (Baum-
        Klick, Charakter-Klick, Aggregat/Suche betreten) — NICHT bei einem
        stillen Refresh derselben Ansicht, dort soll ein aktiver Filter auf
        anderen Spalten (Name, Value, …) bestehen bleiben.

        Jede dieser Stellen zeigt Truhen-Items (Fach, Auswahl, "All Tabs",
        Suche) — vorher kommen deshalb die Filter der Truhenseite zurück
        (§_use_filter_set); die eines Charakters bleiben für ihn gemerkt."""
        self._use_filter_set("stash")
        if self.proxy.filtered_columns() & {TAB_COL, POSITION_COL}:
            for col in (TAB_COL, POSITION_COL):
                self._pending_field_filters.pop(col, None)
                self._filter_header.set_filter_text_silently(col, "")
                self.proxy.set_column_filter(col, "")
            self._save_column_filters()

    def _use_character_filters(self) -> None:
        """Beim Klick auf einen Charakter: die Filter der Charakterseite.
        Wer schon einen ansieht, behält seinen Filter — Peter, 2026-12-15:
        "Wenn ich z.B. MainInventory anpinne und den selben Char im
        Char-Menü klicke, verschwindet die Anpinnung." Die Plätze heißen
        bei jedem Charakter gleich, der Filter passt also auch beim Wechsel
        zu einem anderen. Kommt man aus der Truhe, kehren die zurück, die
        beim Verlassen der Charakterseite galten (Peter, 2026-12-21)."""
        self._use_filter_set("character")

    def _mark_shown(self, stash_ids=(), character: str | None = None) -> None:
        """In Charakterliste und Fach-Baum markieren, wessen Items die
        Tabelle zeigt (§4.70). Ohne Angabe: nichts Einzelnes (Suche,
        "All Tabs", leere Tabelle). Jede Stelle, die die Tabelle für eine
        andere Ansicht füllt, ruft das hier.

        Qts eigene Auswahl zieht nur beim WECHSEL nach: Die Ansicht wird
        beim Aktualisieren alle paar Sekunden neu gesetzt, und ein gerade
        angeklicktes, noch ladendes Fach verlöre dabei sein Grau."""
        self.tree.set_shown(stash_ids)
        self.character_list.set_shown(character)
        neu = (tuple(stash_ids), character)
        if neu == self._shown_view:
            return
        self._shown_view = neu
        if character is None:
            self.character_list.clearSelection()
        else:
            self.character_list.select_name(character)
        if not stash_ids:
            self.tree.clearSelection()
        elif self._current_stash_selection is None:
            self.tree.select_only(stash_ids[0])

    def _on_stash_selected(self, stash_id: str, name: str) -> None:
        self.character_list.clearSelection()
        self._remember_view("stash", stash_id)
        self._clear_view_relative_column_filters()
        self._showing_aggregate = False
        self._search_all_active = False  # Baum-Klick beendet die liga-weite Suchansicht
        self._large_search_items = None
        self._current_stash_selection = None  # Einzelauswahl beendet eine evtl. Mehrfachauswahl
        self._clear_search_field_on_selection()
        stash = self._find_stash(self._stash_trees.get(self._current_league, []), stash_id)
        if stash is not None and stash.type in self.SPECIAL_TAB_TYPES and stash.parent is None:
            if stash.children:
                # Struktur bekannt: alle bereits geladenen Unter-Fächer
                # aggregiert anzeigen — mit Fach-Namen ("Map (Tier 1)") in
                # der Tab-Spalte.
                self._show_special_parent_aggregate(stash, name)
                return
            # Spezial-Tab ohne bekannte Kinder: immer fetchen, den Item-Cache
            # bewusst ignorieren — ein alter "0 Items"-Eintrag (von vor dem
            # Spezial-Tab-Feature) wäre sonst ein permanenter Cache-Treffer,
            # und die Kinder-Entdeckung fände nie statt. Ausnahme ist eine
            # archivierte Liga, dort gibt es nichts mehr zu entdecken.
            if self._archived_league_guard(
                    f"{name}: league ended — sub-tabs no longer available."):
                return
            self.worker.submit(FetchStashItemsJob(self._current_league, stash_id, name))
            return
        league_items = self._items.get(self._current_league, {})
        if stash_id in league_items:
            # Speicher-/Datei-Cache: kein erneuter API-Call (Doku §5)
            self._show_items(stash_id, league_items[stash_id], name)
            # … im Stash-Modus zusätzlich als nächstes Ziel vormerken, damit
            # das angeklickte Fach als Erstes an die Reihe kommt.
            self._prioritise_selection_in_refresh_mode(stash_id)
            return
        if self._archived_league_guard(
                f"{name}: never loaded — league ended, no longer available."):
            return
        self.worker.submit(FetchStashItemsJob(self._current_league, stash_id, name,
                                              parent_id=self._parent_id_of(stash_id)))

    def _on_stash_refresh(self, stash_id: str, name: str) -> None:
        """Klick auf den Refresh-Button eines Tabs — bewusst AM Cache vorbei."""
        self._clear_view_relative_column_filters()
        self._showing_aggregate = False
        self._current_stash_selection = None  # Refresh eines Einzelfachs beendet eine Mehrfachauswahl
        if self._archived_league_guard(f"{name}: league ended — refresh no longer possible."):
            return
        self.worker.submit(FetchStashItemsJob(self._current_league, stash_id, name,
                                              parent_id=self._parent_id_of(stash_id)))

    def _count_silent_refresh(self, league: str, stash_id: str) -> None:
        """Zählt einen Tab für "X von Y Stash-Tabs aktualisiert" genau
        einmal pro Session — unabhängig davon, ob er (auch aus einer
        früheren Session/dem Datei-Cache) schon vorher geladen war.

        Ein reiner ``already_loaded``-Check anhand von ``_last_loaded``
        wäre hier falsch: Wer eine Liga schon einmal komplett heruntergeladen
        hat, hat für JEDEN Tab ``already_loaded=True``, sobald der Cache
        beim Start geladen ist — der Zähler bliebe dann für immer bei 0
        stehen, obwohl der Sweep im Hintergrund längst reihum die ältesten
        Tabs auffrischt (real beobachtet: "0 von 94" dauerhaft, obwohl der
        Zeitstempel im Baum sich sichtbar aktualisiert). Das eigene
        Session-Set verhindert stattdessen nur das ursprüngliche Problem
        (FALLSTRICKE #27): das wiederholte Live-Halten des GERADE
        angezeigten Fachs bei jedem Tick soll nicht mehrfach zählen.

        Gezählt wird der echte Truhenplatz (`_tab_positions()`), nicht die
        rohe `stash_id` — sonst zählt jede einzelne Map-/Unique-Sektion als
        eigener "Tab" und "Y" wäre die aufgeblähte Zahl ladbarer Einheiten
        statt der tatsächlichen Fächer-Anzahl (real beobachtet: "939" statt
        391 echter Fächer in Standard, FALLSTRICKE #36 — derselbe
        Zähl-Fehler wie bei der Positions-Spalte, nur an anderer Stelle)."""
        slot = self._tab_positions(league).get(stash_id, stash_id)
        counted = self._auto_refresh_counted.setdefault(league, set())
        if slot not in counted:
            counted.add(slot)
            self._auto_refresh_counts[league] = len(counted)
        # Policy-Name JETZT festhalten, nicht erst in _drive_refresh_mode
        # auslesen — sonst könnte ein dazwischengefunkter anderer Request
        # (z. B. der normale Refresh-Button) den globalen Stand vorher
        # schon wieder überschrieben haben.
        self._refresh_mode_policy = self.worker.rate_limiter.last_policy
        self._note_refresh_mode_job_done()

    def _note_refresh_mode_job_done(self) -> None:
        """Ein eigener Job eines taktenden Modus ist durch (Erfolg wie
        Fehler): Kette freigeben und den nächsten Takt AB JETZT zählen.
        Im "pause"-Modus ein No-Op, da ``_drive_refresh_mode`` dort nichts tut.

        Der Takt läuft bewusst ab dem ENDE eines Requests, nicht ab seinem
        Absenden. Wartet der Rate-Limiter mitten im Job minutenlang
        (``check_and_wait``), wäre eine beim Absenden gesetzte Fälligkeit
        längst abgelaufen — der nächste Pick feuerte dann sofort hinterher.
        Genau das hat sich real hochgeschaukelt: 300s-Sperre → Doppel-Request
        beim Wiederanlauf → dadurch erneut 29 Treffer im Fenster → wieder
        Sperre, endlos (FALLSTRICKE #34).

        **Die Fälligkeit wächst ab dem bisherigen Termin, nicht ab jetzt**,
        sobald ein Ereignis-Trigger (Zonenwechsel, Händler) vorgezogen hat
        — Peter, 2026-08-10: "die dadurch gesparte Zeit auf den Timer zum
        nächsten Trigger addieren". Im gewöhnlichen Fall ändert das nichts
        (der Job lief ja, WEIL er fällig war, dann ist ``now`` bereits
        später als der Termin). Ein vorgezogener Abruf zahlt seine
        Ersparnis dagegen zurück, statt die Uhr auf null zu stellen: Vier
        Trigger dicht hintereinander verschieben den nächsten regulären
        Takt auf rund eine Minute, danach läuft alles wie zuvor weiter.
        Ohne das wäre jeder Trigger ein geschenkter Request gewesen und
        eine Serie davon (Rucksack beim Händler ausräumen) hätte genau das
        300s-Fenster gefüllt, das der Takt sonst sorgfältig freihält."""
        self._refresh_mode_pending = False
        interval = self.worker.rate_limiter.steady_pace_interval_s(self._refresh_mode_policy)
        self._refresh_mode_next_due = max(time.monotonic(),
                                          self._refresh_mode_next_due) + interval
        self._drive_refresh_mode()

    def _on_stash_items(self, league: str, stash_id: str, name: str,
                        items: list[Item], silent: bool) -> None:
        """``league`` kommt aus dem Signal (nicht ``self._current_league``!) —
        sonst würde ein spät eintreffender Hintergrund-Job die Daten der
        MOMENTAN aktiven Liga verfälschen, falls der Nutzer zwischenzeitlich
        die Liga gewechselt hat."""
        # Ein geglückter Abruf hebt einen früheren 404 auf (§4.50): Legt der
        # Nutzer eine Karte in ein Map-Stash-Unterfach, gibt es das Fach
        # plötzlich — dann gehört es zurück in den Rundlauf.
        self._missing_stashes.get(league, set()).discard(stash_id)
        # Nur, was in DIESEM Fach neu oder verändert ist (§4.52.7) — der
        # Rundlauf holt dasselbe Fach immer wieder, und jeder Abruf zählte
        # sonst jedes Item erneut.
        self._mod_collection.observe_items(mod_collection.fresh_items(
            items, self._items.get(league, {}).get(stash_id, [])))
        self._last_loaded.setdefault(league, {})[stash_id] = datetime.now(timezone.utc).isoformat()
        self._items.setdefault(league, {})[stash_id] = items
        if silent:
            self._count_silent_refresh(league, stash_id)
        relabelled = self._stamp_category(league, stash_id, items)
        self._persist_cache()
        if league != self._current_league:
            return
        self.tree.mark_loaded(stash_id, self._last_loaded[league][stash_id], count=len(items))
        if relabelled is not None:
            self.tree.update_label(stash_id, relabelled)
        self._update_favourites()
        if silent:
            self._update_refresh_status()
        # Bei einem STILLEN Refresh die sichtbare Tabelle nur dann live
        # aktualisieren, wenn genau DIESES Fach gerade als Einzelansicht
        # offen ist (Regression, das Live-Halten des
        # aktuellen Fachs aktualisierte bisher nur den Cache/Baum, nicht
        # die Tabelle — "lebt" war es also gar nicht). Bei einem
        # Sweep-Kandidaten (ein ANDERES Fach) oder während einer Aggregat-/
        # Such-Ansicht bleibt die Tabelle unangetastet, sonst würde ein
        # Hintergrund-Job die aktuelle Ansicht des Nutzers wegreißen.
        if not self._showing_aggregate and (not silent or stash_id == self._current_stash_id):
            self._show_items(stash_id, items, name)

    def _on_stash_children(self, league: str, stash_id: str, name: str,
                           children: list[StashTab], silent: bool) -> None:
        """Ein Spezial-Tab (MapStash/UniqueStash) hat statt Items Unter-Tabs
        geliefert — in Baumstruktur und Anzeige einhängen. Deren Items werden
        wie bei normalen Tabs erst per Klick (oder Auto-Refresh) geladen."""
        self._last_loaded.setdefault(league, {})[stash_id] = datetime.now(timezone.utc).isoformat()
        # Ein evtl. vorhandener alter Item-Eintrag des Eltern-Tabs ist
        # ungültig (Spezial-Tabs haben nie eigene Items) — er muss weg,
        # sonst wäre der nächste Klick wieder ein irreführender
        # "0 Items"-Cache-Treffer.
        self._items.get(league, {}).pop(stash_id, None)
        tree = self._stash_trees.get(league)
        if tree is not None:
            tab = self._find_stash(tree, stash_id)
            if tab is not None:
                self._carry_over_stamps(tab.children, children)
                self._restamp_from_cached_items(league, children)
                tab.children = children
            # Erst NACH dem Anhängen der Kinder neu abflachen — die neu
            # entdeckten Unter-Fächer sind ab jetzt die ladbaren Einheiten
            # (Sweep, Bulk-Load). Die Pos.-Spalte hängt nicht hieran,
            # sondern direkt am Baum (§_tab_positions).
            self._leaf_stashes = self._flatten_stashes(tree)
        if silent:
            self._count_silent_refresh(league, stash_id)
        self._persist_cache()
        if league != self._current_league:
            return
        league_loaded = self._last_loaded.get(league, {})
        item_counts = self._item_counts_for_current_league()
        self.tree.set_children(stash_id, children, last_loaded=league_loaded,
                               item_counts=item_counts, expand=not silent,
                               positions=self._tab_positions())
        # Gesamtsumme über die Kinder (bekannte API-Hinweise + evtl. schon
        # geladene) auch am Eltern-Knoten zeigen.
        counts = [item_counts.get(c.id, c.metadata.get("items")) for c in children]
        total = sum(c or 0 for c in counts) if any(c is not None for c in counts) else None
        self.tree.mark_loaded(stash_id, league_loaded[stash_id], count=total)
        self._update_refresh_status()
        if not silent:
            self._status_msg.setText(
                f"{name}: special tab with {len(children)} sub-tabs — "
                "click a sub-tab to load its items")
            self._update_raw_viewer(stash_id, name)

    @staticmethod
    def _carry_over_stamps(old: list[StashTab], new: list[StashTab]) -> None:
        """Selbst vergebene Metadaten (Präfix ``poeview_``) von den alten auf
        die frisch abgerufenen Unter-Tabs übertragen, zugeordnet über die ID.

        Ein erneuter Abruf des Eltern-Fachs liefert die Kinder komplett neu —
        und Unique-Stash-Kinder sind in der API namenlos. Ohne diese
        Übernahme fällt jedes bereits getaufte Fach (§_stamp_category) auf
        "UniqueStash" zurück, sobald das Eltern-Fach nochmal geladen wird:
        real beobachtet nach einem "Load All Tabs"-Lauf, der Spezial-Tabs
        immer neu abruft — von 20 benannten Fächern blieb nur das eine
        übrig, dessen Items NACH dem Eltern-Abruf durchkamen. Der Verlust
        wanderte über ``_persist_cache`` auch gleich in den Datei-Cache.

        Nur ``poeview_``-Schlüssel wandern mit: alles andere kommt von GGG
        und muss die frische Antwort gewinnen lassen (eine im Spiel geleerte
        Item-Anzahl darf nicht am alten Stand kleben bleiben).
        """
        stamps = {tab.id: {k: v for k, v in tab.metadata.items()
                           if k.startswith("poeview_")}
                  for tab in old}
        for tab in new:
            tab.metadata.update(stamps.get(tab.id) or {})

    def _restamp_from_cached_items(self, league: str, children: list[StashTab]) -> None:
        """Namenlose Unter-Tabs, deren Items schon im Cache liegen, sofort
        (neu) taufen — ohne dafür einen Request auszulösen.

        Zweck ist die Reparatur bereits verlorener Namen: Cache-Dateien, in
        denen die Kategorie-Stempel vor dem Fix (§_carry_over_stamps)
        überschrieben wurden, heilen so beim nächsten Abruf des Eltern-Fachs
        von selbst, statt zu warten, bis jedes einzelne Unter-Fach wieder
        an der Reihe ist. Dieselbe Regel wie ``_stamp_category``: nur echte
        Namenlose, und nur wenn sich aus den Items überhaupt eine dominante
        Kategorie ergibt."""
        cached = self._items.get(league, {})
        for tab in children:
            if ((tab.name.strip() and not is_ggg_suffix(tab.name))
                    or tab.metadata.get("map")
                    or tab.metadata.get("poeview_category")):
                continue
            category = dominant_category(cached.get(tab.id) or [])
            if category:
                tab.metadata["poeview_category"] = category

    def _stamp_category(self, league: str, stash_id: str, items: list[Item]) -> str | None:
        """Namenlose Unique-Stash-Fächer nach dem ersten Item-Load taufen
        ("über die Kategorie gehen, z. B. Two Handed Axe,
        Ring, Flask"). Die Kategorie wandert als synthetischer Schlüssel
        ``poeview_category`` in die Tab-Metadaten — landet damit im
        Datei-Cache und überlebt den Neustart. Rückgabe: neuer Anzeigename,
        falls sich einer ergeben hat, sonst None."""
        tab = self._find_stash(self._stash_trees.get(league, []), stash_id)
        if tab is None or tab.parent is None:
            return None  # nur Kinder von Spezial-Tabs sind namenlos
        if (tab.name.strip() and not is_ggg_suffix(tab.name)) or tab.metadata.get("map"):
            return None  # hat bereits einen brauchbaren Namen (Map-Fächer etc.)
        category = dominant_category(items)
        if not category or tab.metadata.get("poeview_category") == category:
            return None
        tab.metadata["poeview_category"] = category
        return tab.display_name

    def _tab_positions(self, league: str | None = None) -> dict[str, int]:
        """1-basierte Position jedes Fachs in der Reihenfolge, in der die
        API sie für die angegebene (oder sonst die aktuelle) Liga
        zurückliefert. Grundlage der Position-Spalte in der Item-Tabelle
        (§4.11), der Pos.-Spalte im Stash-Baum (§4.7.1) und des
        Auto-Refresh-Zählers (§_count_silent_refresh, §_sweep_counter_text).

        Explizite ``league`` nötig, wenn der Aufrufer für eine ANDERE als
        die gerade aktive Liga rechnet (z. B. ein spät eintreffender
        Hintergrund-Job nach einem Liga-Wechsel) — sonst würde
        ``self._current_league`` stillschweigend die falsche Truhe befragen.

        ``StashTab.index`` ist dafür ungeeignet: Fächer wandern beim
        Liga-Ende nach Standard und behalten ihren ursprünglichen Index aus
        der alten Liga, sodass dort mehrere Fächer denselben Wert tragen
        (FALLSTRICKE #21). Die Reihenfolge der API-Antwort entspricht
        dagegen der tatsächlichen Position in der Truhen-Leiste.

        Gezählt wird, was in der Truhen-Leiste einen Platz belegt — NICHT
        ``_leaf_stashes``, das die ladbaren EINHEITEN beschreibt und damit
        eine andere Frage beantwortet. Der Unterschied betrifft die
        Spezial-Tabs: ein Map-/Unique-Stash ist EIN Fach in der Leiste,
        seine Sektionen liegen innerhalb dieses einen Platzes. In
        ``_leaf_stashes`` ist es umgekehrt (der Eltern-Tab fällt raus,
        die Kinder sind die ladbaren Einheiten) — direkt daraus
        nummeriert, bekamen Map-/Unique-Tabs gar keine Position, während
        ihre Sektionen je eine eigene verbrauchten und alle folgenden
        Fächer verschoben (real: ein einzelner Map-Stash belegte die
        Positionen 28–38). Die Sektionen erben deshalb hier die Nummer
        ihres Eltern-Tabs, damit auch Items aus ihnen den richtigen
        Truhenplatz anzeigen. Ordner belegen wie bisher keinen eigenen
        Platz, sondern nur die Fächer darin.
        """
        positions: dict[str, int] = {}
        counter = 0

        def walk(nodes: list[StashTab]) -> None:
            nonlocal counter
            for stash in nodes:
                if stash.is_folder:
                    walk(stash.children)
                    continue
                counter += 1
                positions[stash.id] = counter
                for child in self._flatten_stashes(stash.children):
                    positions[child.id] = counter

        walk(self._stash_trees.get(league or self._current_league) or [])
        return positions

    def _show_items(self, stash_id: str, items: list[Item], name: str) -> None:
        self._current_tab_name = name
        self._current_stash_id = stash_id  # Rückkehrziel nach liga-weiter Suche
        self._current_character_name = None
        self._current_stash_selection = None
        self._mark_shown((stash_id,))
        tab_index = self._tab_positions().get(stash_id)
        self.table.setColumnHidden(TAB_COL, True)  # redundant bei Einzelfach
        self.table_model.set_items(items, [name] * len(items), [tab_index] * len(items),
                                   [stash_id] * len(items))
        self._status_msg.setText(f"{name}: {len(items)} Items")
        # Beim Wechsel auf ein Truhenfach die Leveling-Anzeige leeren: Sie
        # gehört zu EINEM Charakter, und eine stehengebliebene Rate neben
        # einem Fach behauptete einen Zusammenhang, den es nicht gibt.
        # Ausnahme: ein angepinnter Charakter (§4.65), dann bleibt er.
        self._refresh_leveling_panel()
        self._update_raw_viewer(stash_id, name)
        self._note_limited_search()

    def _show_special_parent_aggregate(self, stash: StashTab, name: str) -> None:
        """Klick auf einen Spezial-Tab-Elternknoten (Map/Unique): Items ALLER
        bereits geladenen Unter-Fächer zusammen anzeigen; die Tab-Spalte trägt
        den Fach-Namen ("Map (Tier 1)")."""
        self._showing_aggregate = True
        self._current_tab_name = name
        self._current_stash_id = stash.id  # Rückkehrziel nach liga-weiter Suche
        self._current_character_name = None
        self._current_stash_selection = None
        self._mark_shown((stash.id,))
        league_items = self._items.get(self._current_league, {})
        positions = self._tab_positions()
        items: list[Item] = []
        sources: list[str] = []
        tab_indices: list[int | None] = []
        stash_ids: list[str | None] = []
        loaded = 0
        for child in stash.children:
            cached = league_items.get(child.id)
            if cached is None:
                continue
            loaded += 1
            items.extend(cached)
            sources.extend([child.display_name] * len(cached))
            tab_indices.extend([positions.get(child.id)] * len(cached))
            stash_ids.extend([child.id] * len(cached))
        self.table.setColumnHidden(TAB_COL, False)  # hier trägt sie die Info
        self.table_model.set_items(items, sources, tab_indices, stash_ids,
                                   request_icons=False)  # lazy
        self._status_msg.setText(
            f"{name}: {len(items)} items from {loaded} of {len(stash.children)} "
            "loaded sub-tabs")
        self._update_raw_viewer(stash.id, name)
        self._note_limited_search()

    def _show_stash_selection(self, stash_ids: list[str]) -> None:
        """Mehrfachauswahl im Stash-Baum (Peter, 2026-08-02: "Wenn ich im
        Stash-Tree ein oder mehrere Stashs bzw. Überordner auswähle, soll
        die Itemliste dies wiederspiegeln und nur Items aus diesen
        Ordnern/Tabs anzeigen"), verdrahtet an ``StashTree.selection_
        changed``. ``stash_ids`` sind bereits rekursiv aufgelöste
        Blatt-Fach-IDs — Ordner/Gruppen sind für diese Methode nicht mehr
        sichtbar.

        NUR aus dem Cache — eine Mehrfachauswahl darf NIE selbst einen
        API-Abruf auslösen: ein Shift-Klick über 20 nie geladene Fächer
        würde sonst 20 Requests auf einmal abfeuern und das Rate-Limit
        sprengen. Nicht gecachte Fächer werden in der Statuszeile benannt,
        nicht automatisch nachgeladen — Laden bleibt eine ausdrückliche
        Handlung (⟳ oder "Load All Tabs").

        ``_current_stash_id``/``_current_character_name``/
        ``_current_tab_name`` bleiben ABSICHTLICH unverändert: sie zeigen
        weiter auf das zuletzt EINZELN angeklickte Fach bzw. den zuletzt
        angeklickten Charakter, damit die Refresh-Modi "Single"/"Stash",
        der Zonenwechsel-Trigger und "Auto" unbeeinflusst von einer
        Mehrfachauswahl weiterlaufen (ToDo.md-Entscheidung — "eine
        Mehrfachauswahl ändert daran nichts"). ``_current_stash_selection``
        trägt stattdessen die WAS-WIRD-GERADE-ANGEZEIGT-Information für
        ``_leave_search_all`` (Rückkehr nach dem Verlassen einer globalen
        Suche) und ``_default_export_filename`` (CSV-Dateiname)."""
        self._clear_view_relative_column_filters()
        self._showing_aggregate = True  # blockiert stille Einzelfach-Overwrites (§_on_stash_items)
        self._search_all_active = False
        self._large_search_items = None
        self._current_stash_selection = stash_ids
        self._mark_shown(stash_ids)
        self._clear_search_field_on_selection()
        league_items = self._items.get(self._current_league, {})
        positions = self._tab_positions()
        tree = self._stash_trees.get(self._current_league, [])
        items: list[Item] = []
        sources: list[str] = []
        tab_indices: list[int | None] = []
        result_stash_ids: list[str | None] = []
        loaded = 0
        for stash_id in stash_ids:
            cached = league_items.get(stash_id)
            if cached is None:
                continue
            loaded += 1
            stash = self._find_stash(tree, stash_id)
            name = stash.display_name if stash is not None else stash_id
            items.extend(cached)
            sources.extend([name] * len(cached))
            tab_indices.extend([positions.get(stash_id)] * len(cached))
            result_stash_ids.extend([stash_id] * len(cached))
        self.table.setColumnHidden(TAB_COL, False)  # mehrere Fächer: Herkunft zeigen
        self.table_model.set_items(items, sources, tab_indices, result_stash_ids,
                                   request_icons=False)  # lazy
        tabs_word = "tab" if len(stash_ids) == 1 else "tabs"
        status = f"{len(stash_ids)} {tabs_word} selected: {loaded} loaded"
        not_loaded = len(stash_ids) - loaded
        if not_loaded:
            status += f", {not_loaded} never loaded (select ⟳ or Load All Tabs to fetch)"
        status += f" — {len(items)} items"
        self._status_msg.setText(status)
        self._note_limited_search()

    # --- Alle Tabs laden (Bulk) ----------------------------------------- #

    def _load_all_items(self) -> None:
        if self._bulk_dialog is not None:
            return  # läuft schon
        if not self._leaf_stashes:
            QMessageBox.information(
                self, "Load All Tabs",
                "No stash tabs loaded — please select a league first.")
            return
        if self._current_league_is_archived():
            # Liga beendet — keiner der nicht gecachten Tabs ist noch
            # abrufbar, "Alle Tabs laden" kann nur den Cache zusammenfassen.
            self._show_aggregate()
            self._status_msg.setText(
                "League ended — showing the last known state of all loaded tabs.")
            return
        league_items = self._items.get(self._current_league, {})
        # Spezial-Tabs ohne entdeckte Kinder immer mitnehmen: ein evtl.
        # vorhandener Item-Cache-Eintrag ist bei ihnen bedeutungslos (§4.10).
        to_fetch = [s for s in self._leaf_stashes
                    if s.id not in league_items or s.type in self.SPECIAL_TAB_TYPES]
        # Älteste bzw. nie geladene Fächer zuerst — bricht der Nutzer über
        # "Abbrechen" vorzeitig ab, sind es die dringendsten, die schon
        # durch sind, nicht die per Zufall der Truhen-Reihenfolge nach
        # vorne gerutschten.
        league_loaded = self._last_loaded.get(self._current_league, {})
        to_fetch.sort(key=lambda s: (self._NEVER_LOADED if s.id not in league_loaded
                                     else datetime.fromisoformat(league_loaded[s.id])))
        if not to_fetch:
            self._show_aggregate()  # schon alles im Cache
            return

        # Der BALKEN läuft über die tatsächlichen Abrufe, nicht über
        # Truhenplätze: nur die Abrufe wachsen bei jedem Schritt. Ein großer
        # MapStash bündelt hunderte Sektionen auf EINEM Platz — an Plätzen
        # gemessen stünde die Anzeige dort über eine Stunde still
        # (FALLSTRICKE #42). Die Platz-Zahl bleibt als Text im Label
        # (_on_bulk_progress), weil sie die Frage "wie viele meiner Fächer
        # sind durch" beantwortet.
        positions = self._tab_positions()

        self._bulk_breakdown_rows = self._bulk_breakdown(to_fetch)
        self._bulk_dialog = QProgressDialog(
            "Loading stash tabs…", "Cancel", 0, len(to_fetch), self)
        # Eigenes Label mit ausdrücklichem Rich-Text-Format: Die
        # Aufschlüsselung ist eine Tabelle (§_bulk_breakdown_html), und auf
        # Qts Auto-Erkennung soll sich das nicht verlassen müssen.
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.RichText)
        self._bulk_dialog.setLabel(label)
        self._bulk_dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self._bulk_dialog.setMinimumDuration(0)
        self._bulk_dialog.canceled.connect(self.worker.cancel_bulk)
        self._bulk_progress = None
        self._bulk_next_fetch_at = 0.0
        self.worker.submit(FetchAllItemsJob(self._current_league, to_fetch, positions))

    # Mehr Zeilen als diese fasst die Aufschlüsselung zusammen — bei einem
    # Dutzend Spezial-Fächern wäre die Tabelle länger als der halbe Dialog
    # und erklärte dann nichts mehr, sondern erschlüge.
    _BULK_BREAKDOWN_MAX_ROWS = 6

    def _bulk_breakdown(self, to_fetch: list[StashTab]) -> list[tuple[int, str]]:
        """Woraus sich die Gesamtzahl der Abrufe zusammensetzt, als Zeilen
        ``(Anzahl, Bezeichnung)``.

        Peter, 2026-08-06: "noch eine Zeile für die Erklärung der
        Berechnung '1465 = 289 Tabs + 1 x Uniq á 12 + 1 x Uniq á 15 + …'
        … oder als mini Tabelle und anschließend als Summe". Anlass ist
        der Spielertest: Die beiden Zähler im Fortschrittsdialog ("Section
        42 of 1456" neben "tab 1 of 362") sehen aus wie ein Widerspruch.
        Sie sind beide richtig — ein Map-/Unique-Fach belegt EINEN Platz
        in der Truhenleiste, bündelt darin aber Dutzende bis Hunderte
        Sektionen, die je einen eigenen Abruf brauchen (FALLSTRICKE
        #37/#42). Die Rechnung geht auf, sobald man sie sieht.

        Leere Liste, wenn gar kein Spezial-Fach dabei ist: Dann sind beide
        Zähler ohnehin gleich und es gibt nichts zu erklären."""
        tree = self._stash_trees.get(self._current_league, [])
        plain = 0
        per_parent: dict[str, int] = {}
        for stash in to_fetch:
            if stash.parent:
                per_parent[stash.parent] = per_parent.get(stash.parent, 0) + 1
            else:
                plain += 1
        if not per_parent:
            return []
        rows = [(plain, "plain tabs")] if plain else []
        biggest = sorted(per_parent.items(), key=lambda kv: -kv[1])
        budget = self._BULK_BREAKDOWN_MAX_ROWS - len(rows)
        # Passt nicht alles, kostet die Sammelzeile selbst einen Platz.
        shown = biggest if len(biggest) <= budget else biggest[:budget - 1]
        for parent_id, count in shown:
            rows.append((count, f"sections in one {self._special_tab_kind(tree, parent_id)} tab"))
        rest = biggest[len(shown):]
        if rest:
            # Die Sammelzeile nennt die Art mit, sofern es nur eine gibt.
            # "12 further special tabs" ließ genau die Frage offen, die
            # Peter am 2026-08-06 dann stellen musste ("Was sind denn die
            # further Special Tabs?") — es waren zwölf Unique-Fächer, und
            # das hätte dastehen können. Nur bei gemischten Arten bleibt
            # das neutrale Wort stehen, weil dann nichts Genaueres stimmt.
            kinds = {self._special_tab_kind(tree, pid) for pid, _ in rest}
            kind = kinds.pop() if len(kinds) == 1 else "special"
            rows.append((sum(c for _, c in rest),
                         f"sections in {len(rest)} further {kind} tabs"))
        return rows

    def _special_tab_kind(self, tree: list[StashTab], parent_id: str) -> str:
        """"map"/"unique" aus dem Typ des Spezial-Fachs ("MapStash" →
        "map"). Unbekannt oder nicht gefunden → "special", das stimmt
        immer."""
        parent = self._find_stash(tree, parent_id)
        kind = (parent.type if parent is not None else "").replace("Stash", "").lower()
        return kind or "special"

    @staticmethod
    def _bulk_breakdown_html(rows: list[tuple[int, str]], total: int) -> str:
        """Die Aufschlüsselung als kleine Tabelle mit Summe darunter.

        Rechtsbündige Zahlen, damit sich die Summe unter ihren Summanden
        wiederfindet — als Fließtext ("1456 = 289 + 802 + 365") ließe sich
        das nicht auf einen Blick nachrechnen, und genau darum geht es
        hier. Rich Text statt einer Monospace-Schrift für den ganzen
        Dialog: Sonst sähen auch "Loading: …" und die Restzeit nach
        Konsole aus."""
        if not rows:
            return ""
        cells = "".join(
            f"<tr><td align='right'>{count}&nbsp;&nbsp;</td><td>{label}</td></tr>"
            for count, label in rows)
        return (f"<table cellspacing='0' cellpadding='0'>{cells}"
                f"<tr><td align='right'><b>{total}</b>&nbsp;&nbsp;</td>"
                f"<td><b>requests in total</b></td></tr></table>")

    @staticmethod
    def _format_remaining(seconds: float) -> str:
        """"about 2 h 55 min remaining" — grob gerundet, weil die Schätzung
        über Stunden hinweg ohnehin nur größenordnungsgenau ist."""
        if seconds < 0:
            return ""
        minutes = int(seconds // 60)
        if minutes < 1:
            return "less than a minute remaining"
        if minutes < 60:
            return f"about {minutes} min remaining"
        return f"about {minutes // 60} h {minutes % 60} min remaining"

    def _on_bulk_progress(self, progress: BulkProgress) -> None:
        """Balken läuft über die ABRUFE — nur die wachsen bei jedem Schritt.
        Der Truhenplatz-Zähler steht bei einem großen Spezial-Tab sonst über
        eine Stunde still (FALLSTRICKE #42), beantwortet aber als Text die
        Frage "wie viele meiner Fächer sind durch" und bleibt deshalb
        daneben stehen — nur eben nicht mehr als "stash tabs" beschriftet,
        was er nie war (FALLSTRICKE #37).

        Zusätzlich wandert die Auswahl im Stash-Baum auf das gerade
        abgerufene Fach (Peter, 2026-07-30: "dann sieht man das auch ein
        bisschen mehr"). ``highlight_stash`` klappt die nötigen
        Eltern-Ordner auf und scrollt hin, löst aber bewusst kein
        ``stash_selected`` aus — der Bulk-Lauf soll die Item-Tabelle nicht
        bei jedem Tick umschalten."""
        if self._bulk_dialog is None:
            return
        self._bulk_progress = progress
        self._bulk_next_fetch_at = time.monotonic() + progress.next_wait_s
        self._bulk_dialog.setValue(progress.done_requests)
        self.tree.highlight_stash(progress.stash_id)
        self._update_bulk_label()

    def _bulk_wait_line(self) -> str:
        """Sekundengenaue Auskunft, worauf gerade gewartet wird.

        Zwischen zwei Abrufen liegen ~11s Takt (§_fetch_all_items) und
        gelegentlich eine mehrminütige Rate-Limit-Zwangspause. Ohne
        Countdown ist beides von außen nicht von einem Absturz zu
        unterscheiden — dieselbe Frage wie beim Auto-Refresh-Countdown
        ("ca. 5 Minuten gewartet ohne dass irgendwas passiert ist")."""
        now = time.monotonic()
        locked_for = self._rate_limit_wait_until - now
        if locked_for > 1:
            return f"⏸ Rate limit — resuming in {round(locked_for)}s"
        pace_left = self._bulk_next_fetch_at - now
        if pace_left > 0:
            return f"Next tab in {round(pace_left)}s"
        return "Fetching…"

    def _update_bulk_label(self) -> None:
        """Label des Bulk-Dialogs neu setzen. Läuft auch aus dem
        Sekunden-Tick (§_update_auto_refresh_countdown), damit der Countdown
        zwischen zwei Fortschritts-Ticks weiterläuft — ein eigener QTimer
        wäre dafür überflüssig."""
        progress = self._bulk_progress
        if self._bulk_dialog is None or progress is None:
            return
        # Der Fach-Zähler steht VORN: "tab 3 of 362" ist die Zahl, die ein
        # Spieler kennt und erwartet. Die Abrufe dahinter sind die
        # technische Größe, an der Balken und Restzeit hängen — sie waren
        # bisher zuerst genannt und noch dazu "Section" betitelt, ein
        # Wort, das es in PoEs Truhen-Oberfläche gar nicht gibt
        # (Spielertest 2026-08-03).
        lines = [f"Loading: {progress.name}",
                 f"tab {progress.done_slots} of {progress.total_slots}"
                 f" &nbsp;—&nbsp; {progress.done_requests} of "
                 f"{progress.total_requests} requests"]
        breakdown = self._bulk_breakdown_html(self._bulk_breakdown_rows,
                                              progress.total_requests)
        if breakdown:
            lines.append("Map and unique tabs need one request per section:")
            lines.append(breakdown)
        tail = [self._bulk_wait_line()]
        eta = self._format_remaining(progress.remaining_s)
        if eta:
            # Die Restzeit hängt allein an GGGs Rate-Limit, nicht an der
            # Anwendung — ohne diesen Zusatz liest sich "about 4 h 12 min"
            # wie ein Defekt (Spielertest 2026-08-03).
            tail.append(f"{eta} (GGG rate limit)")
        lines.append(" &nbsp;·&nbsp; ".join(tail))
        self._bulk_dialog.setLabelText("<br>".join(lines))

    def _on_bulk_finished(self, success: int, total: int) -> None:
        if self._bulk_dialog is not None:
            self._bulk_dialog.close()
            self._bulk_dialog = None
        self._bulk_progress = None
        self._bulk_next_fetch_at = 0.0
        self._status_msg.setText(f"All tabs loaded: {success}/{total} successful.")
        self._show_aggregate()

    def _show_aggregate(self) -> None:
        """Items aller bereits geladenen Tabs und Charaktere dieser Liga
        zusammen anzeigen (lokal filter-/exportierbar), siehe `_league_wide_items`."""
        self._clear_view_relative_column_filters()
        self._showing_aggregate = True
        self._search_all_active = False
        self._large_search_items = None
        self._current_tab_name = "All Tabs"
        self._current_stash_id = None  # Rückkehr aus der Suche landet wieder hier
        self._current_character_name = None
        self._current_stash_selection = None
        self._mark_shown()
        items, sources, tab_indices, stash_ids = self._league_wide_items()
        self.table.setColumnHidden(TAB_COL, False)  # Aggregat: Herkunft zeigen
        self.table_model.set_items(items, sources, tab_indices, stash_ids,
                                   request_icons=False)  # lazy
        self._status_msg.setText(f"All Tabs: {len(items)} items total")

    def _league_wide_items(self, league: str | None = None,
                           ) -> tuple[list[Item], list[str], list[int | None], list[str | None]]:
        """Alle gecachten Items einer Liga (ohne Angabe der gezeigten), je Item
        ergänzt um Herkunfts-Fachname, Tab-Position und Tab-ID.

        Die Tab-Position stammt aus ``_tab_positions``, wie in jeder anderen
        Ansicht, und unterscheidet gleichnamige Fächer. Bis 2026-12-26
        zählte sie hier die Unterfächer von Map- und Unique-Tab mit, und die
        Suche nannte bei Peter für Fach 94 die Nummer 145. Die Tab-ID dient der Baum-Hervorhebung bei
        Zeilenauswahl.

        Zusätzlich enthalten sind Ausrüstung und Inventar aller Charaktere
        derselben Liga, sofern bereits geladen (§4.13). Als Herkunft steht
        dort "Charaktername: Slot" statt eines Fach-Namens; Position und
        Tab-ID bleiben ``None``, da kein Truhenfach beteiligt ist."""
        league = league or self._current_league
        league_items = self._items.get(league, {})
        positions = self._tab_positions(league)
        items: list[Item] = []
        sources: list[str] = []
        tab_indices: list[int | None] = []
        stash_ids: list[str | None] = []
        faecher = (self._leaf_stashes if league == self._current_league
                   else self._flatten_stashes(self._stash_trees.get(league, [])))
        for stash in faecher:
            cached = league_items.get(stash.id)
            if cached is None:
                continue
            items.extend(cached)
            sources.extend([stash.display_name] * len(cached))
            tab_indices.extend([positions.get(stash.id)] * len(cached))
            stash_ids.extend([stash.id] * len(cached))
        for char in self._all_characters:
            if char.league != league:
                continue
            cached = self._character_items.get(char.name)
            if not cached:
                continue
            items.extend(cached)
            sources.extend(f"{char.name}: {item_location.slot_text(item)}" for item in cached)
            tab_indices.extend([None] * len(cached))
            stash_ids.extend([None] * len(cached))
        return items, sources, tab_indices, stash_ids

    # --- Fächerübergreifende Suche --------------------- #

    def _on_filter_text_changed(self, text: str) -> None:
        """Tippen sucht liga-weit über alle bereits geladenen Fächer; Leeren
        des Felds kehrt zur vorher gewählten Ansicht zurück. Eingrenzen auf
        ein Fach geht weiterhin: Baum-Klick oder Spalten-Filter auf "Tab".

        Das Umschalten in/aus dem Aggregat läuft SOFORT (nur einmal pro
        Such-Session), der eigentliche Zeilen-Filter dagegen gedämpft über
        ``_search_debounce`` — sonst kostet ``invalidateFilter()`` bei
        zehntausenden Items spürbar Zeit bei JEDEM Tastendruck.

        Mit "Selection only" bleibt die Ansicht stehen und wird nur
        gefiltert. Ist nichts ausgewählt, gibt es nichts zu begrenzen —
        dann sucht auch das Häkchen liga-weit."""
        begrenzt = self._search_limit_toggle.isChecked() and self._search_scope() is not None
        if text and not self._search_all_active and not begrenzt:
            self._enter_search_all()
        elif not text and self._search_all_active:
            self._leave_search_all()
        elif not text and begrenzt:
            self._status_msg.setText(
                f"{self._search_scope()}: {self.table_model.rowCount()} items")
        self._search_debounce.start()

    def _search_scope(self) -> str | None:
        """Name dessen, worauf "Selection only" begrenzt — ``None``, wenn
        links nichts ausgewählt ist. Gilt auch während einer liga-weiten
        Suche (dann: die Ansicht, zu der sie zurückkehrt)."""
        if self._current_stash_selection is not None:
            anzahl = len(self._current_stash_selection)
            return f"{anzahl} tab{'' if anzahl == 1 else 's'}"
        character = (self._search_return_character if self._search_all_active
                     else self._current_character_name)
        if character is not None:
            return character
        return self._current_tab_name if self._current_stash_id is not None else None

    def _note_limited_search(self) -> None:
        """Statuszeile einer auf die Auswahl begrenzten Suche. Nennt auch
        nie geladene Fächer: Was dort liegt, kann die Suche nicht finden."""
        if (not self._search_limit_toggle.isChecked() or self._search_all_active
                or not self._filter_edit.text().strip()):
            return
        scope = self._search_scope()
        if scope is None:
            return
        status = (f"Searching only {scope}: {self.proxy.rowCount()} of "
                  f"{self.table_model.rowCount()} items match")
        ids = self._current_stash_selection
        if ids is None:
            stash = self._find_stash(self._stash_trees.get(self._current_league, []),
                                     self._current_stash_id or "")
            ids = [child.id for child in stash.children] if stash is not None else []
        geladen = self._items.get(self._current_league, {})
        fehlend = sum(1 for stash_id in ids if stash_id not in geladen)
        if fehlend:
            status += f", {fehlend} tab{'' if fehlend == 1 else 's'} never loaded"
        self._status_msg.setText(
            f'{status} — untick "Selection only" to search the whole league')

    def _apply_debounced_search_filter(self) -> None:
        if self._large_search_items is not None:
            self._run_large_search(self._filter_edit.text())
        else:
            self.proxy.setFilterFixedString(self._filter_edit.text())
            self._update_summaries()
            self._note_limited_search()

    def _enter_search_all(self) -> None:
        self._clear_view_relative_column_filters()
        if not self._search_all_active:     # nicht beim Auffrischen einer laufenden Suche
            self._search_return_character = self._current_character_name
        self._search_all_active = True
        self._showing_aggregate = True  # späte Einzel-Ergebnisse nicht reinfunken lassen
        self._current_character_name = None
        self._mark_shown()
        items, sources, tab_indices, stash_ids = self._league_wide_items()
        self.table.setColumnHidden(TAB_COL, False)  # Herkunft ist Teil der Antwort
        if len(items) > self.LIVE_SEARCH_ITEM_LIMIT:
            # "On demand" statt live (FALLSTRICKE #40, Peter 2026-07-28):
            # das komplette ungefilterte Aggregat NIE als Qt-Modell aufbauen
            # (allein das kostet bei 200k Items ~8s) — nur zwischenspeichern,
            # _run_large_search() füllt das Modell dann direkt mit den
            # gefilterten Treffern, sobald der Dämpfer abgelaufen ist.
            self._large_search_items = (items, sources, tab_indices, stash_ids)
            self.table_model.set_items([])
            self._status_msg.setText(
                f"{len(items)} items in this league — keep typing, "
                "results appear once you pause")
            # Auch ohne Tastendruck: Kommt mitten in der Suche eine frische
            # Fächerliste oder ein Ligawechsel, bliebe die Liste sonst leer.
            self._search_debounce.start()
            return
        self._large_search_items = None
        # request_icons=False: sonst würde die Suche zigtausend Icon-Jobs in
        # die Worker-Queue schieben — Icons kommen lazy für sichtbare Zeilen.
        self.table_model.set_items(items, sources, tab_indices, stash_ids, request_icons=False)
        loaded = len({s for s in sources})
        self._status_msg.setText(
            f"Searching {loaded} loaded tabs/characters ({len(items)} items) — "
            "clear the field to return to the tab view")

    def _run_large_search(self, text: str) -> None:
        """"On demand"-Suche für Ligen oberhalb LIVE_SEARCH_ITEM_LIMIT.

        Filtert reines Python direkt auf den in `_enter_search_all`
        zwischengespeicherten Listen (kein Qt-Modell, kein
        Python↔Qt-Aufruf-Overhead pro Zeile) — bei 200.000 Items gemessen
        ~180ms statt der ~8s, die das bloße BEFÜLLEN eines Qt-Modells mit
        derselben Menge kostet. Nur die TREFFER bekommen danach eine
        Tabellenzeile spendiert; Typ- und Spalten-Filter greifen wie gehabt
        über den Proxy auf diese (viel kleinere) Ergebnismenge.

        Sanduhr statt Fortschrittsanzeige: die Aktion ist kurz genug
        (Zielgröße < 1s), dass ein `QProgressDialog` überdimensioniert wäre
        — der Cursor genügt als Rückmeldung "hier passiert gerade etwas"."""
        items, sources, tab_indices, stash_ids = self._large_search_items
        text = text.strip()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if text == "*":
                matched = range(len(items))
            else:
                # Dieselbe Muster-Logik wie im Proxy (§item_table), damit
                # der Regex-Umschalter in beiden Suchpfaden identisch wirkt.
                query = compile_search(text.lower(), self._regex_search_enabled)
                matched = [i for i, (item, source) in enumerate(zip(items, sources))
                          if query.matches(ItemTableModel._build_haystack(item, source))]
            matched_items = [items[i] for i in matched]
            matched_sources = [sources[i] for i in matched]
            matched_tabs = [tab_indices[i] for i in matched]
            matched_stash_ids = [stash_ids[i] for i in matched]
            self.table_model.set_items(matched_items, matched_sources, matched_tabs,
                                       matched_stash_ids, request_icons=False)
            self.proxy.setFilterFixedString("")  # Modell enthält bereits nur Treffer
            loaded = len({s for s in matched_sources})
        finally:
            QApplication.restoreOverrideCursor()
        self._status_msg.setText(
            f"{len(matched_items)} of {len(items)} items match ({loaded} tabs/characters) — "
            "clear the field to return to the tab view")
        self._update_summaries()

    def _leave_search_all(self) -> None:
        self._search_all_active = False
        self._large_search_items = None
        # Mehrfachauswahl zuerst prüfen: `_current_stash_id` bleibt während
        # einer Mehrfachauswahl unverändert (siehe `_show_stash_selection`),
        # zeigt hier also noch auf das zuletzt EINZELN angeklickte Fach —
        # ohne diese Reihenfolge würde das Verlassen der Suche fälschlich
        # dorthin zurückspringen statt zur Mehrfachauswahl.
        character = self._search_return_character
        if self._current_stash_selection is not None:
            self._show_stash_selection(self._current_stash_selection)
        elif character is not None and character in self._character_items:
            self._use_character_filters()
            self._current_character_name = character
            self._show_character_items(character, self._character_items[character])
        elif self._current_stash_id is not None:
            self._on_stash_selected(self._current_stash_id, self._current_tab_name)
        elif self._leaf_stashes:
            self._show_aggregate()
        else:
            self.table_model.set_items([])

    def _clear_search_field_on_selection(self) -> None:
        """Auswahl eines Stash-Tabs/Ordners oder Charakters leert das
        Suchfeld (Peter, 2026-08-02: "Die Suche sollte meiner Meinung nach
        Global weiter funktionieren und beim Auswählen eines Stash-Tabs
        oder Ordners oder Characters evtl. sogar gelöscht werden") —
        Auswahl bestimmt den angezeigten Umfang, das Suchfeld bleibt für
        das globale Muster reserviert statt unsichtbar weiterzufiltern.

        Nur bei vorhandenem Text leeren, sonst löst jeder Klick unnötig
        ``_on_filter_text_changed``/den Such-Debounce aus. MUSS aufgerufen
        werden, NACHDEM ``_search_all_active`` bereits auf ``False`` steht
        (bei ``_on_stash_selected``/``_on_character_selected`` der Fall):
        sonst würde ``.clear()`` über ``_on_filter_text_changed`` einen
        Re-Entry in ``_leave_search_all()`` auslösen, die selbst wieder
        eine Ansicht aufbaut — mitten im Aufruf, der diese Ansicht gerade
        erst festlegt.

        Mit "Selection only" bleibt der Text stehen und gilt für die neue
        Auswahl: Dort ist das Begrenzen ja gewollt, und die Statuszeile sagt
        es dazu. Der Filter des Proxys ist nach einer Suche in einer großen
        Liga leer (§_run_large_search) und muss deshalb neu gesetzt werden."""
        text = self._filter_edit.text()
        if not text:
            return
        if self._search_limit_toggle.isChecked():
            self.proxy.setFilterFixedString(text)
        else:
            self._filter_edit.clear()

    # --- CSV-Export ------------------------------------------------------ #

    # Zweiter Dateityp statt eines eigenen Dialogs mit Häkchen: Der
    # Speichern-Dialog hat die Auswahlliste ohnehin, und die Roh-JSON-
    # Variante ist genau das — dieselbe Datei mit einer Zusatzspalte
    # (siehe csv_export.py, warum sie nicht die Voreinstellung ist).
    _CSV_FILTER = "CSV files (*.csv)"
    _CSV_RAW_FILTER = "CSV with raw JSON column (*.csv)"

    def _export_csv(self) -> None:
        """Toolbar-Knopf: alle aktuell sichtbaren (gefilterten) Zeilen."""
        self._export_rows(self._visible_rows(), "No items loaded to export.")

    def _export_selected_csv(self) -> None:
        """Rechtsklick-Menü (Peter, 2026-08-02): nur die markierten Zeilen.
        Die Item-Tabelle erlaubt Mehrfachauswahl (Qt-Vorgabe
        ``ExtendedSelection``), Strg-/Umschalt-Klick funktioniert also."""
        self._export_rows(self._selected_rows(), "No items selected to export.")

    def _export_rows(self, rows: list[tuple[str, Item]], empty_hint: str) -> None:
        if not rows:
            QMessageBox.information(self, "CSV Export", empty_hint)
            return
        default_path = str(config.downloads_dir() / self._default_export_filename(len(rows)))
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "Export Items as CSV", default_path,
            f"{self._CSV_FILTER};;{self._CSV_RAW_FILTER}")
        if not path:
            return
        count = export_items(path, rows,
                             price_index=self._price_indexes.get(self._current_league),
                             raw_json=selected_filter == self._CSV_RAW_FILTER)
        self._status_msg.setText(f"Exported {count} items to {path}.")

    def _default_export_filename(self, count: int) -> str:
        """Dateiname-Vorschlag: Liga + Umfang (aktiver Filtertext, Mehrfach-
        auswahl oder Tab-/Aggregat-Name) + Item-Anzahl + Zeitstempel.

        Anzahl und Zeitstempel kamen dazu (Peter, 2026-08-03: "etwas
        aussagekräftiger"), weil "Export selected items" und "Export
        visible items" aus derselben Ansicht sonst denselben Namen
        vorschlagen — ein 5- und ein 200-Item-Export derselben Truhe waren
        im Downloads-Ordner nicht mehr auseinanderzuhalten, und ein
        zweiter Export derselben Ansicht überschrieb den ersten
        kommentarlos, sobald man den Dialog nur bestätigte.

        Die Liga gehört immer mit rein — Items sind nie liga-übergreifend
        gültig, das soll auch am Dateinamen erkennbar sein.

        Mehrfachauswahl-Sonderfall: `_current_tab_name` bleibt während einer
        Mehrfachauswahl UNVERÄNDERT (zeigt weiter auf das zuletzt einzeln
        angeklickte Fach, siehe `_show_stash_selection`) — für den
        Dateinamen wird deshalb hier direkt aus `_current_stash_selection`
        abgeleitet, statt den irreführenden alten Namen zu verwenden.
        """
        filter_text = self._filter_edit.text().strip()
        if filter_text:
            base = sanitize_filename(filter_text)
        elif self._current_stash_selection is not None:
            base = sanitize_filename(f"{len(self._current_stash_selection)}-tabs-selected")
        else:
            base = sanitize_filename(self._current_tab_name)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        parts = [p for p in (sanitize_filename(self._current_league, ""), base,
                             f"{count}items", timestamp) if p]
        return f"poe-view2-{'-'.join(parts)}.csv"

    def _visible_rows(self) -> list[tuple[str, Item]]:
        """(Tab-Name, Item)-Paare für die AKTUELL sichtbaren (gefilterten) Zeilen."""
        return self._rows_for([self.proxy.index(row, 0)
                               for row in range(self.proxy.rowCount())])

    def _selected_rows(self) -> list[tuple[str, Item]]:
        """(Tab-Name, Item)-Paare der markierten Zeilen, in Anzeige-
        Reihenfolge. ``selectedRows`` liefert je Zeile genau einen Index
        (nicht je Zelle), sortiert wird nach der sichtbaren Position statt
        nach Auswahl-Reihenfolge — sonst hinge die Reihenfolge im Export
        daran, in welcher Folge geklickt wurde."""
        indexes = self.table.selectionModel().selectedRows()
        return self._rows_for(sorted(indexes, key=lambda idx: idx.row()))

    def _rows_for(self, indexes: list) -> list[tuple[str, Item]]:
        rows: list[tuple[str, Item]] = []
        for index in indexes:
            source_idx = self.proxy.mapToSource(index)
            item = self.table_model.item_at(source_idx.row())
            if item is not None:
                rows.append((self.table_model.source_at(source_idx.row()), item))
        return rows

    def _on_character_selected(self, char: Character) -> None:
        """Zeigt Ausrüstung + Inventar des Charakters in der Item-Tabelle —
        wie bei Stash-Fächern: Cache-Treffer zeigen sofort an, sonst wird
        einmalig nachgeladen (kein automatisches Neuladen bei jedem Klick,
        Doku §4.4/§5)."""
        self._remember_view("character", char.name)
        self.tree.clearSelection()
        self._use_character_filters()
        self._search_all_active = False  # Charakter-Klick beendet die liga-weite Suchansicht
        self._large_search_items = None
        self._current_stash_selection = None  # Charakter-Auswahl beendet eine Mehrfachauswahl
        self._clear_search_field_on_selection()
        self._current_character_name = char.name
        cached = self._character_items.get(char.name)
        if cached is not None:
            self._show_character_items(char.name, cached)
            # Keine Sonderbehandlung nötig: der Single-Modus zielt ohnehin
            # immer auf die aktuelle Auswahl (§_pick_single_target), der
            # neue Charakter ist also beim nächsten regulären Takt dran.
            return
        self._status_msg.setText(f"Loading equipment: {char.name}…")
        self.worker.submit(FetchCharacterItemsJob(char.name))

    def _on_character_refresh(self, char: Character) -> None:
        """Rechtsklick → "Aktualisieren" — bewusst AM Cache vorbei, analog
        `_on_stash_refresh`. Schaltet die Ansicht (wie beim Stash-Refresh
        auch) auf diesen Charakter um, sobald das Ergebnis eintrifft."""
        self._use_character_filters()
        self._current_stash_selection = None  # Charakter-Refresh beendet eine Mehrfachauswahl
        self._current_character_name = char.name
        self._status_msg.setText(f"Loading equipment: {char.name}…")
        self.worker.submit(FetchCharacterItemsJob(char.name))

    def _apply_level_to_character_list(self, name: str, level: int,
                                       experience: int) -> None:
        """Frischen Level (und die Erfahrung dazu, für den Start ohne
        Anmeldung, §_shown_watch) aus ``/character/{name}`` in die Charakterliste
        übernehmen.

        **Warum das überhaupt nötig ist:** Die Liste (Name, Klasse, Level)
        stammt aus einem ANDEREN Endpunkt als die Charakterdaten selbst —
        ``/character`` gegen ``/character/{name}``. Nur der erste füllt
        ``_all_characters``, und er läuft praktisch nie: In Peters Log
        stehen 1301 Einzelabrufe gegen 4 Listenabrufe, der letzte davon
        beim Programmstart. Ein Charakter, der während der Sitzung von 13
        auf 24 steigt, stand deshalb stundenlang mit "13" in der Liste,
        obwohl der richtige Wert bei jedem einzelnen der 1301 Abrufe
        mitgeliefert wurde — er landete nur ausschließlich im
        Leveling-Feld (``_XpWatch``), nie in der Liste daneben.

        Die Listenabrufe zu häufen wäre der falsche Hebel: Ihre eigene
        Policy ist die knappste von allen (``character-list-request-limit``,
        real 2 pro 10s und 5 pro 300s), und die Antwort enthält nichts,
        was hier nicht schon vorliegt. Bleibt eine Lücke, die dieser Weg
        NICHT schließt: Ein Charakter, der gar nicht abgerufen wird, altert
        weiter vor sich hin, und ein im Spiel NEU angelegter taucht erst
        beim nächsten echten Listenabruf auf (Programmstart, Liga-Wechsel,
        "⟳ Refresh"). Beides braucht die Liste, nicht diesen Wert.

        Nur bei echter Änderung neu zeichnen — ein Neuaufbau der Liste je
        Takt wäre sonst Dauerbetrieb für nichts."""
        char = next((c for c in self._all_characters if c.name == name), None)
        if char is None:
            return
        char.experience = experience
        if char.level == level:
            return
        char.level = level
        self._apply_character_league_filter()
        # Sonst zeigte die Liste nach einem Neustart wieder den alten Stand:
        # _all_characters wandert genau so in den Datei-Cache (§4.7).
        self._persist_cache()

    # --- Passiv-Baum (§4.60) ------------------------------------------- #

    def _trees(self) -> dict:
        """Die gespeicherten Bäume des Kontos, beim ersten Zugriff geladen."""
        konto = self._account_name or ""
        if getattr(self, "_trees_account", None) != konto:
            self._trees_account = konto
            self._trees_data = tree_history.load(tree_history.path_for(konto))
        return self._trees_data

    def _on_character_tree(self, name: str, passives: dict, ruthless) -> None:
        """Bei jedem Charakter-Abruf; gespeichert wird nur eine Änderung."""
        char = next((c for c in self._all_characters if c.name == name), None)
        if not isinstance(ruthless, bool):
            ruthless = passive_tree.is_ruthless({}, char.league if char else "")
        watch = self._xp_watch.get(name)
        level = watch.level if watch and watch.level else (char.level if char else 0)
        self._check_tree_version(passives, ruthless)
        baeume = self._trees()
        if not tree_history.record(baeume, name, passives, level=level, ruthless=ruthless,
                                   tree=passive_tree.current_id()):
            return
        self._save_trees()
        dialog = getattr(self, "_tree_dialog", None)
        if dialog is not None and dialog.isVisible() and dialog._name == name:
            dialog.refresh()
        self._update_leveling(name)

    def _check_tree_version(self, passives: dict, ruthless: bool) -> None:
        """Trägt ein Charakter Knoten, die der gespeicherte Baum nicht
        kennt, hat GGG einen neuen — sofort holen statt bis zu einer Woche
        zu warten (§4.60.15). Einmal je Sitzung: Bringt der Download nichts
        Neues (Knoten wirklich unbekannt), wird nicht jeder Abruf zum
        Download."""
        if self._tree_refetch_requested:
            return
        baum = passive_tree.load(bool(ruthless))
        if baum is None or not passive_tree.unknown_nodes(baum, passives):
            return
        self._tree_refetch_requested = True
        log.info("Passiv-Baum: Charakter trägt unbekannte Knoten — lade die Baumdaten neu")
        self.worker.submit(FetchPassiveTreeJob())

    def _on_passive_tree_updated(self, neu: bool) -> None:
        """Ein neuer Baum ist da: Der alte liegt im Archiv (§4.60.15), ein
        offenes Baum-Fenster rechnet ab jetzt mit dem neuen."""
        if not neu:
            return
        self._on_status("A new passive tree from GGG was loaded — older trees stay viewable "
                        "(read-only).")
        dialog = getattr(self, "_tree_dialog", None)
        if dialog is not None and dialog.isVisible():
            dialog.set_live_tree(passive_tree.load(
                dialog._live_tree.ruthless if dialog._live_tree is not None else False))

    def _save_trees(self) -> None:
        try:
            tree_history.save(tree_history.path_for(self._account_name or ""), self._trees())
        except OSError:
            log.exception("Passiv-Baum: Speichern fehlgeschlagen")

    def _on_character_tree_requested(self, char: Character) -> None:
        """Rechtsklick "Passive tree…" — aktueller Baum, Verlauf und
        Konfigurationen (§4.60.1). Der Baum (Ruthless oder nicht) folgt dem
        aufgezeichneten Stand, sonst dem Liga-Namen."""
        eintrag = tree_history.current(self._trees(), char.name)
        ruthless = (bool(eintrag.get("ruthless")) if eintrag
                    else passive_tree.is_ruthless({}, char.league or ""))
        name = char.name

        def geaendert() -> None:
            self._save_trees()
            self._update_leveling(name)
        self._tree_dialog = PassiveTreeDialog(
            char.name, char.class_, self._trees(), passive_tree.load(ruthless),
            on_change=geaendert, parent=self,
            on_mini_window=lambda: self._show_leveling_window(name))
        level = self._level_of(name)
        if level:
            self._tree_dialog.set_level(level)
        self._tree_dialog.show()

    # --- Leveling-Plan (§4.60.14) ---------------------------------------- #

    def _level_of(self, name: str) -> int:
        """Das Level eines Charakters: live aus der Client.txt, sonst vom
        letzten Abruf."""
        char = next((c for c in self._all_characters if c.name == name), None)
        api = self._api_levels.get(name) or (char.level if char else 0) or 0
        return max(self._live_levels.get(name, 0), api)

    def _note_api_level(self, name: str, level: int) -> None:
        if level and self._api_levels.get(name) != level:
            self._api_levels[name] = level
            self._update_leveling(name)
            if name == self._measuring_character():
                self._refresh_priority_views()

    def _on_level_up(self, name: str, level: int) -> None:
        """"… is now level N" in der Client.txt. Hat der Charakter einen
        Plan, folgen Statusleiste und Mini-Fenster ihm, und die Meldung
        sagt, welcher Punkt jetzt dran ist."""
        self._live_levels[name] = level
        # Was mit dem Level rechnet, sofort nachziehen (Peter, 2026-12-20, bei
        # der Mini-Karte der Mine) — GGG liefert ihn erst beim Abruf nach.
        self._update_open_zone_table_level()
        extras.tell("level_up", self._extra_context())
        if self._last_zone_name:
            self._zone_label.setText(self._zone_caption(self._last_zone_name))
        if tree_history.leveling(self._trees(), name) is None:
            return
        self._leveling_char = name
        stand = self._update_leveling(name)
        if stand is not None and stand[1] is not None and stand[1].now is not None:
            self._on_status(f"{name} reached level {level} — "
                            f"{stand[1].now_text(stand[0])}")

    def _change_quest(self, name: str, delta: int) -> None:
        """"+1 quest"/"−1 quest" im Mini-Fenster (§4.60.14)."""
        baum, klasse = self._leveling_context(name)
        if baum is None:
            return
        stand = leveling_view.progress(baum, self._trees(), name, klasse, self._level_of(name))
        if stand is None or not leveling_view.change_quest(self._trees(), name, stand, delta):
            return
        self._save_trees()
        self._update_leveling(name)             # bringt auch ein offenes Baum-Fenster nach

    def _leveling_context(self, name: str):
        """Baum und Klasse eines Charakters für den Plan."""
        char = next((c for c in self._all_characters if c.name == name), None)
        eintrag = tree_history.current(self._trees(), name)
        if char is None or eintrag is None:
            return None, ""
        return passive_tree.load(bool(eintrag.get("ruthless"))), char.class_

    def _update_leveling(self, name: str):
        """Statusleiste, Mini-Fenster und ein offenes Baum-Fenster auf den
        Stand des Plans von ``name`` bringen. Gibt (Baum, Stand) zurück."""
        level = self._level_of(name)
        dialog = getattr(self, "_tree_dialog", None)
        if dialog is not None and dialog.isVisible() and dialog._name == name and level:
            dialog.set_level(level)
        if tree_history.leveling(self._trees(), name) is None:
            if name == self._leveling_char:
                self._plan_status.hide()
                if self._leveling_window is not None:
                    self._leveling_window.show_progress(None, name, None)
            return None
        if not self._leveling_char:
            self._leveling_char = name
        if name != self._leveling_char:
            return None
        baum, klasse = self._leveling_context(name)
        stand = (leveling_view.progress(baum, self._trees(), name, klasse, level)
                 if baum is not None else None)
        text = leveling_view.status_text(baum, stand) if stand is not None else ""
        self._plan_status.setText(text)
        self._plan_status.setVisible(bool(text))
        if self._leveling_window is not None and self._leveling_window.isVisible():
            self._leveling_window.show_progress(baum, name, stand)
        return baum, stand

    def _show_leveling_window(self, name: str) -> None:
        if self._leveling_window is None:
            self._leveling_window = LevelingWindow(self, on_quest=self._change_quest)
        self._leveling_char = name
        self._leveling_window.show()
        self._leveling_window.raise_()
        self._update_leveling(name)

    def _on_character_snapshot(self, name: str, level: int, experience: int) -> None:
        self._note_api_level(name, level)
        self._on_character_snapshot_xp(name, level, experience)
        # Das Feld ERST jetzt neu zeichnen: Der Worker schickt die Items
        # vor der Erfahrung, das Neuzeichnen in ``_on_character_items``
        # sah also noch den Stand des VORIGEN Abrufs. Für den gerade
        # angezeigten Charakter fiel das kaum auf (der nächste Takt kommt
        # in Sekunden), für einen angepinnten, der nur beim Zonenwechsel
        # abgefragt wird, hinge es eine ganze Zone hinterher (§4.65).
        if name == self._leveling_target():
            self._show_leveling(name, self._character_items.get(name))

    def _on_character_snapshot_xp(self, name: str, level: int, experience: int) -> None:
        """Läuft bei JEDEM Abruf von ``/character/{name}`` mit, egal ob
        gerade angezeigt oder ein stiller Hintergrund-Refresh — anders als
        die Türkis-Hervorhebung, die nur die offene Ansicht betrifft
        (§4.20). Der erste Abruf eines Charakters in dieser Sitzung setzt
        NUR die Basis (siehe ``_XpWatch``). Eine Rate gibt es danach
        entweder bei der zweiten beobachteten Änderung oder schon bei der
        ersten, wenn diese Basis nachweislich vor dem Betreten der
        gemessenen Zone lag (``_baseline_starts_the_interval``).

        Ein RÜCKGANG zählt als Änderung wie jeder andere: Ab Akt 5 kostet
        der Tod in PoE Erfahrung, das ist ein echtes Ereignis und gehört
        in die Rechnung, nicht herausgefiltert."""
        # VOR dem _XpWatch-Zweig: Der allererste Abruf eines Charakters in
        # dieser Sitzung legt nur die Basis an und kehrt zurück — genau
        # dieser Abruf trägt aber den frischesten Level und ist der, der
        # kurz nach dem Programmstart einen veralteten Listenstand
        # geradezieht.
        self._apply_level_to_character_list(name, level, experience)
        # Wer JETZT spielt, steht damit fest — und wird mitgeschrieben,
        # damit die Zonen-Tabelle die Aufenthalte später der richtigen
        # Liga zuordnen kann (§league_log). Die Marken aus der Client.txt
        # (Tode, Aufstiege) decken nur 92 % ab und sind interpoliert;
        # dieses Protokoll ist genau.
        league_log.record_seen(name, datetime.now())
        watch = self._xp_watch.get(name)
        now = time.monotonic()
        if watch is None:
            # Der Verlauf kommt aus der vorigen Sitzung zurück (§4.44),
            # die BASIS ausdrücklich nicht — siehe ``_XpWatch``.
            self._xp_watch[name] = _XpWatch(since=now, since_experience=experience,
                                            level=level, current_experience=experience,
                                            last_snapshot_at=now,
                                            history=self._history_from_disk(name))
            self._update_open_zone_table_level()
            self._add_estimated_points(name, level, experience, now)
            # Den Anker sofort auf diesen Stand setzen: Bräche das
            # Programm gleich wieder ab, stünde sonst der Stand der
            # vorletzten Sitzung in der Datei und der Rückblick würde
            # denselben Zeitraum ein zweites Mal verteilen.
            self._persist_xp_history()
            return
        watch.level = level
        watch.last_snapshot_at = now
        self._update_open_zone_table_level()
        # VOR dem Fortschreiben von ``current_experience``: Der Zuwachs
        # ist die Differenz zum zuletzt veröffentlichten Stand, und die
        # Beute des Abrufs liegt seit ``_on_character_items`` bereit
        # (§zone_loot_log).
        self._log_zone_loot(name, experience, experience - watch.current_experience)
        if experience != watch.current_experience:
            unsicher = watch.outage_since_change
            watch.outage_since_change = False
            watch.interval_from_baseline = self._baseline_starts_the_interval(watch, now)
            if watch.interval_from_baseline:
                watch.previous_change_at = watch.since
                watch.previous_change_experience = watch.since_experience
            else:
                watch.previous_change_at = watch.last_change_at
                watch.previous_change_experience = watch.last_change_experience
            self._merge_after_outage(watch)
            watch.last_change_at = now
            watch.last_change_experience = experience
            seit_vorher = (now - watch.previous_change_at
                           if watch.previous_change_at is not None else None)
            # Regelfall: die gespielte Zeit im Fenster. Nur wenn die
            # Client.txt keine Gebiets-Kennungen führt, bleibt es bei der
            # alten Verengung auf die zuletzt verlassene Zone (§_XpWatch).
            aktiv = (self._active_seconds(watch.previous_change_at, now)
                     if watch.previous_change_at is not None else None)
            if watch.previous_change_at is not None:
                watch.interval_zones = self._combat_zones(watch.previous_change_at, now)
                watch.interval_deaths = self._deaths_between(name, watch.previous_change_at, now)
            if aktiv is not None:
                watch.interval_seconds, watch.interval_instance = aktiv
                watch.interval_source = "in Kampfzonen"
            else:
                zone_seconds = self._zone_dwell_seconds(now)
                watch.interval_seconds = self._interval_seconds(zone_seconds, seit_vorher)
                watch.interval_instance = (self._previous_zone_instance
                                           if zone_seconds is not None else "")
                watch.interval_source = ("in der verlassenen Zone" if zone_seconds is not None
                                         else "(volles Intervall)")
            self._record_xp_point(watch, now)
            # Der eben entstandene Punkt (falls einer entstand — ohne Rate
            # legt _record_xp_point keinen an).
            punkt = (watch.history[-1] if watch.history and watch.history[-1].at == now
                     else None)
            if unsicher and watch.previous_change_at is not None:
                # Auf den nächsten Abschnitt warten; der Zonen-Tabelle erst
                # den zusammengelegten gutschreiben, sonst zählte derselbe
                # Zuwachs dort zweimal.
                watch.uncertain_from = (watch.previous_change_at,
                                        watch.previous_change_experience)
                watch.uncertain_point = punkt
            elif punkt is not None:
                self._note_zone_experience(name, punkt)
                extras.tell("xp_gained", self._extra_context(), extras.XpGain(
                    name, punkt.level, punkt.gain, punkt.seconds, punkt.zones))
            self._log_xp_publication(name, watch)
            # ERST den Stand fortschreiben, dann speichern: In die Datei
            # gehört der Stand, der jetzt gilt, nicht der davor.
            watch.current_experience = experience
            self._persist_xp_history()

    @staticmethod
    def _merge_after_outage(watch: _XpWatch) -> None:
        """Den vorigen, unsicheren Abschnitt mit diesem zusammenlegen.

        Peter, 2026-12-18, 16:10: 1,99 Mrd. XP/h und eine Spitze im
        Graphen. Sein Log: GGG antwortete ab 16:06:14 mit 502. Der erste
        gelungene Abruf um 16:08:52 trug noch den Stand von etwa 16:06:31
        (22 Items, elf fehlten) — das Programm hielt ihn für "jetzt" und
        rechnete +4,8 Mio. über 236 s. Der echte Stand kam erst 16:10:03,
        und seine +6,4 Mio. aus zweieinhalb Minuten Mine fielen auf die
        12 s Kampfzeit seit 16:08:52.

        Ob ein Stand veraltet ist, lässt sich nicht erkennen. Ehrlich bleibt
        aber die Summe: Ein Abschnitt, in dem GGG zeitweise nicht
        erreichbar war, wartet auf den nächsten, und beide werden EIN
        Abschnitt — gesamter Zuwachs durch gesamte Kampfzeit. Gröber,
        aber nicht falsch. Hier dasselbe Beispiel: 11,2 Mio. über rund
        vier Minuten Mine statt 73,6 Mio./h und 1,99 Mrd./h.

        War auch der zusammengelegte Abschnitt gestört, wartet er wiederum
        auf den nächsten."""
        if watch.uncertain_from is None:
            return
        if watch.uncertain_point is not None and watch.history \
                and watch.history[-1] is watch.uncertain_point:
            watch.history.pop()
        watch.previous_change_at, watch.previous_change_experience = watch.uncertain_from
        watch.interval_from_baseline = False
        watch.uncertain_from = None
        watch.uncertain_point = None

    @staticmethod
    def _interval_seconds(zone_seconds: float | None,
                          since_previous: float | None) -> float | None:
        """Der Nenner: die Verweildauer in der verlassenen Zone, aber
        **nie länger als seit der vorigen Veröffentlichung**.

        Die Begrenzung stammt aus Peters Live-Daten vom 2026-08-13,
        18:38:52. Sein Log:

            18:29:07  Zone betreten (Burial Chambers)
            18:36:53  +14.550.145 in 485s (volles Intervall)   ← mitten in der Map
            18:38:52  +6.167.471 in 582s in der verlassenen Zone → 38,1 Mio./h

        GGG veröffentlicht meist erst beim Zonenwechsel, aber eben nicht
        immer (`poe-verhalten.md` §1: rund 5 % Nachzügler ohne
        Zonenwechsel). Passiert das MITTEN in einer Zone, sind bei der
        nächsten Veröffentlichung große Teile der Verweildauer längst
        abgerechnet — hier 466 der 582 Sekunden. Der Rest wurde in 119
        Sekunden verdient, die ehrliche Rate ist also 186,6 Mio./h, nicht
        38,1.

        Man kann dieselbe Erfahrung nicht zweimal verdienen: Ein
        Abschnitt beginnt beim SPÄTEREN von Zonenbetreten und voriger
        Veröffentlichung. Im Normalfall (Veröffentlichung beim Verlassen
        der vorigen Zone) liegt diese vor dem Betreten, dann ändert die
        Grenze nichts.

        Nebenwirkung, die genauso wichtig ist: Ohne sie überlappen sich
        im Graphen zwei Balken zeitlich — sie beanspruchen dieselben
        Minuten doppelt."""
        if zone_seconds is None:
            return since_previous
        if since_previous is None:
            return zone_seconds
        return min(zone_seconds, since_previous)

    def _baseline_starts_the_interval(self, watch: _XpWatch, now: float) -> bool:
        """Darf der Sitzungs-Startwert als Vorgänger der ERSTEN
        beobachteten Änderung dienen?

        Peter, 2026-08-13: "Ich habe eine Anfangs-XP im Tool gehabt und
        bin vom Hideout in eine Map gegangen. Nach der Map (ca. 10
        Minuten) zurück ins Hideout und da habe ich eine End-XP bekommen,
        aber noch keine Rate, was theoretisch jetzt möglich wäre." Genau
        so war es: Der Weg ins Hideout ändert die Erfahrung nicht, es gab
        also nur EINE beobachtete Änderung, und die Rate verlangte zwei.
        Dass der Nenner (die zehn Minuten in der Map) längst gemessen
        vorlag, half nichts — der Zähler fehlte.

        Er lag aber ebenfalls vor: ``since_experience``. Warum der
        trotzdem nicht allgemein taugt, steht in
        ``test_a_single_experience_change_is_not_enough_for_a_rate`` — was
        in der ersten Änderung steckt, wurde teils schon VOR dem Start
        dieser Sitzung verdient, und gegen die Zeit seit Programmstart
        gerechnet ergäbe das eine erfundene Rate.

        Mit Gebiets-Kennungen ist die Frage direkt zu beantworten: Jede
        Kampfzone des Fensters muss NACH dem Startwert betreten worden
        sein (plus Auslöse-Fenster). Lief beim Start schon eine Map, ist
        unbekannt, wie viel davon vorher verdient wurde.

        Ohne Kennungen bleibt es bei den drei Bedingungen von vorher:

        - Der Nenner kommt aus der Verweildauer in der verlassenen Zone,
          nicht aus dem vollen Intervall. Ohne Zonen-Beobachtung bleibt
          es also beim alten, vorsichtigen Verhalten.
        - Die Zone wurde erst betreten, nachdem diese Sitzung ihren
          Startwert gelesen hatte. Alles, was seither dazukam, gehört
          damit in diese Zone — die Zone davor hätte beim Verlassen eine
          eigene Veröffentlichung ausgelöst, und die wäre eine beobachtete
          Änderung gewesen.
        - Dazu ein Sicherheitsabstand in Höhe des Auslöse-Fensters: Fällt
          der Programmstart in die ein bis drei Sekunden zwischen einem
          Zonenwechsel und seiner Veröffentlichung, ist der Startwert noch
          der Stand VOR der letzten Zone. Dann gehörte ein Teil des
          Zuwachses dorthin."""
        if watch.last_change_at is not None:
            return False
        stays = self._stays_since(watch.since, now)
        if any(stay.area_id for stay in stays):
            kampf = [stay for stay in stays if not stay.resting]
            return bool(kampf) and all(
                stay.at >= watch.since + self._XP_ZONE_TRIGGER_WINDOW_S
                for stay in kampf)
        if self._zone_dwell_seconds(now) is None or self._previous_zone_at is None:
            return False
        return watch.since + self._XP_ZONE_TRIGGER_WINDOW_S <= self._previous_zone_at

    def _add_estimated_points(self, name: str, level: int, experience: int,
                              now: float) -> None:
        """Den Verlauf um die Maps ergänzen, die zwischen dem letzten
        bekannten Erfahrungsstand und dem Programmstart liefen (§4.54).

        Peter, 2026-09-22: "Auch wenn das Tool noch nicht geladen wurde
        können wir aus den Zeitpunkten der client.txt die Verweildauer in
        den Maps seit dem letzten Tool-Start holen und die geschätzten
        XP/h darauf aufteilen. Das ist auf alle Fälle besser als ein
        alleinstehender Peak." Genau das war sein Bild vom selben Abend:
        acht Minuten Cage vor dem Start, dann ein einzelner 70-Sekunden-
        Balken im sonst leeren Drei-Stunden-Fenster.

        Was hier SICHER ist und was geschätzt: Die Verweildauern kommen
        auf die Sekunde genau aus der Client.txt, und der Zuwachs ist die
        Differenz zweier tatsächlich beobachteter Stände. Geschätzt ist
        allein die Verteilung — alle Maps bekommen dieselbe Rate. Deshalb
        werden die Balken blasser gezeichnet (``XpPoint.estimated``).

        Grenzen, bewusst eng gezogen:

        - Nur mit lückenlosem Anker (Peters Wahl): Ist der gespeicherte
          Stand älter als das Graph-Fenster, wird nicht geschätzt
          (``xp_history.load_last_seen``).
        - Nur ABGESCHLOSSENE Kampfzonen vor dem Programmstart. Die Map,
          die gerade läuft, hat ihre Erfahrung noch gar nicht
          veröffentlicht — ihre Zeit dürfte den Zuwachs nicht mit
          verdünnen.
        - Nur ein Zuwachs. Ein Rückgang (Tod in der Programmpause) ließe
          sich nicht sinnvoll verteilen; er steckt dann stillschweigend
          im nächsten gemessenen Abschnitt."""
        punkte = self._estimated_points(name, level, experience, now)
        if not punkte:
            return
        watch = self._xp_watch[name]
        watch.history = sorted([*watch.history, *punkte], key=lambda p: p.at)
        log.info("XP-Rückblick %s: %d Maps aus der Client.txt, %+d XP auf "
                 "%.0fs verteilt — %.1f Mio. XP/h.",
                 name, len(punkte), round(sum(p.gain for p in punkte)),
                 sum(p.seconds for p in punkte), punkte[0].rate / 1_000_000)

    def _estimated_points(self, name: str, level: int, experience: int,
                          now: float) -> list[XpPoint]:
        """Die rekonstruierten Abschnitte selbst (§_add_estimated_points)."""
        stand = self._last_seen_for(name)
        if stand is None or self._client_log_path is None:
            return []
        vorheriger_stand, vorher_wall = stand
        gain = experience - vorheriger_stand
        if gain <= 0:
            return []
        now_wall = time.time()
        seit = datetime.fromtimestamp(vorher_wall)
        bis = datetime.fromtimestamp(now_wall)
        abschnitte = []
        for stay in zone_stays(self._client_log_path, seit):
            if stay.left is None or stay.resting:
                continue
            anfang, ende = max(stay.entered, seit), min(stay.left, bis)
            dauer = (ende - anfang).total_seconds()
            # Auf die Uhr des Programms umrechnen, wie beim geladenen
            # Verlauf (§xp_history) — der Graph rechnet in monotonic.
            at = now - (now_wall - ende.timestamp())
            if dauer > 0 and at > now - GRAPH_SPAN_S:
                abschnitte.append((at, dauer, stay))
        gesamt = sum(dauer for _, dauer, _ in abschnitte)
        if gesamt <= 0:
            return []
        rate = gain / (gesamt / 3600)
        return [XpPoint(at=at, seconds=dauer, rate=rate, instance=stay.instance,
                        level=level, estimated=True,
                        zones=((stay.name, stay.area_id, stay.level, dauer),))
                for at, dauer, stay in abschnitte]

    def _last_seen_for(self, name: str) -> tuple[int, float] | None:
        """Der Anker aus der Datei, beim ersten Gebrauch gelesen."""
        if self._last_seen is None:
            self._last_seen = self._read_last_seen()
        return self._last_seen.get(name)

    def _read_last_seen(self) -> dict[str, tuple[int, float]]:
        if not self._account_name:
            return {}
        try:
            return xp_history.load_last_seen(
                xp_history.path_for(self._account_name),
                max_age_s=GRAPH_SPAN_S, now_wall=time.time())
        except OSError:
            log.warning("Anker für den XP-Rückblick nicht lesbar.", exc_info=True)
            return {}

    def _history_from_disk(self, name: str) -> list[XpPoint]:
        """Den gespeicherten Verlauf dieses Charakters holen (§4.44).

        Beim ersten Aufruf wird die Datei gelesen, danach nur noch die
        Kopie im Speicher befragt. Ohne Kontonamen gibt es keinen Pfad
        und damit auch keinen Verlauf — das ist der Zustand vor dem
        Login, in dem ohnehin keine Charakterdaten eintreffen."""
        if self._restored_xp_history is None:
            self._restored_xp_history = self._read_xp_history()
        return list(self._restored_xp_history.get(name, ()))

    def _read_xp_history(self) -> dict[str, list[XpPoint]]:
        if not self._account_name:
            return {}
        roh = xp_history.load(xp_history.path_for(self._account_name),
                              now_mono=time.monotonic(), now_wall=time.time(),
                              span_s=GRAPH_SPAN_S)
        wiederhergestellt = {name: [XpPoint(**zeile) for zeile in zeilen]
                             for name, zeilen in roh.items()}
        if wiederhergestellt:
            log.info("XP-Verlauf geladen: %d Charaktere, %d Abschnitte",
                     len(wiederhergestellt),
                     sum(len(p) for p in wiederhergestellt.values()))
        return wiederhergestellt

    def _outage_phases(self, now: float) -> list[tuple[float, float | None]]:
        """Die Offline-Phasen im Graph-Fenster — beim ersten Mal aus der
        Datei ergänzt, damit sie einen Neustart überstehen."""
        if self._outages is None:
            self._outages = []
            if self._account_name:
                self._outages = [list(p) for p in xp_history.load_outages(
                    xp_history.path_for(self._account_name), now_mono=now,
                    now_wall=time.time(), span_s=GRAPH_SPAN_S)]
        self._outages = [p for p in self._outages
                         if p[1] is None or p[1] > now - GRAPH_SPAN_S]
        return [(p[0], p[1]) for p in self._outages]

    def _note_outage(self, offline: bool) -> None:
        """Eine Offline-Phase beginnen oder beenden (§_on_offline_changed)
        und gleich ablegen — ein Absturz während des Ausfalls soll ihn
        nicht verlieren."""
        jetzt = time.monotonic()
        self._outage_phases(jetzt)
        if offline:
            self._outages.append([jetzt, None])
        elif self._outages and self._outages[-1][1] is None:
            self._outages[-1][1] = jetzt
        else:
            return
        self._persist_xp_history()
        if self._leveling_target():
            self._refresh_leveling_panel()

    def _persist_xp_history(self) -> None:
        """Nach jedem neuen Abschnitt ablegen.

        Bewusst sofort und nicht erst beim Beenden: Ein Absturz oder ein
        abgewürgter Prozess ist genau der Fall, nach dem man den Verlauf
        vermisst. Die Datei ist ein paar Kilobyte groß, das
        Zusammenfassen wie beim Daten-Cache (``cache_writer``) lohnt
        hier nicht."""
        if not self._account_name:
            return
        jetzt, wand = time.monotonic(), time.time()
        # Was in dieser Sitzung noch niemand abgerufen hat, steht nur in der
        # Datei und muss mit: Sonst löschte schon eine Offline-Phase beim
        # Start den ganzen Verlauf (FALLSTRICKE #140).
        self._history_from_disk("")
        self._last_seen_for("")
        try:
            xp_history.save({**self._restored_xp_history,
                             **{name: watch.history for name, watch in self._xp_watch.items()}},
                            xp_history.path_for(self._account_name),
                            now_mono=jetzt, now_wall=wand,
                            last_seen={**{name: (xp, jetzt - (wand - at))
                                          for name, (xp, at) in self._last_seen.items()},
                                       **{name: (watch.current_experience,
                                                 watch.last_snapshot_at)
                                          for name, watch in self._xp_watch.items()}},
                            outages=self._outage_phases(jetzt))
        except OSError:
            # Der Verlauf ist Komfort. Ein fehlgeschlagenes Speichern
            # darf die laufende Messung nicht stören.
            log.warning("XP-Verlauf konnte nicht gespeichert werden.",
                        exc_info=True)

    # Unter diesem Anteil wird ein Abschnitt nicht in die Zonen-XP
    # zurückgerechnet (§_note_zone_experience): Bei 1–2 % vergrößert das
    # Teilen durch die Strafe jede kleine Messabweichung hundertfach, und
    # die Formel kennt unten eine Untergrenze von 1 %, unter der die
    # wahre Strafe liegen kann.
    _ZONE_XP_MIN_SHARE = 0.02

    # So lange darf eine zweite Kampfzone in einem Abschnitt stehen, ohne
    # ihn unbrauchbar zu machen — dieselbe Grenze wie bei den /kills-
    # Ablesungen (§zone_catalog._KILL_GRACE_S). Anlass (Peter, 2026-12-23,
    # "Warum fehlen eigentlich in der Tabelle XP/h-Werte?"): Carcass blieb
    # leer, weil sein Abschnitt fünf Sekunden eines Rücksprungs nach
    # Caldera enthielt; 11 von 68 Covens-Karten hatten keinen Wert.
    _ZONE_XP_GRACE_S = 30.0

    def _note_zone_experience(self, name: str, point: XpPoint) -> None:
        """Die Erfahrung eines Abschnitts seiner Zone gutschreiben — vor der
        Strafe (§zone_catalog.add_experience).

        Nur ein Abschnitt aus EINER Kampfzone, ohne Tod, mit Zuwachs und
        nicht geschätzt: Zwei Zonen ließen sich nicht teilen, ein Tod zöge
        die Zahl ins Minus (Sulphur Vents, 2026-10-03), ein geschätzter
        Abschnitt ist keine Messung. Weitere Zonen mit zusammen unter
        ``_ZONE_XP_GRACE_S`` stören nicht: Die ganze Erfahrung geht an die
        Hauptzone, gerechnet mit deren Zeit. Länger als eine Stunde heißt
        Pause, wie überall im Katalog. Ein Fehler hier darf die
        XP-Rechnung nicht stören."""
        if point.estimated or point.deaths or not point.zones or point.level <= 0:
            return
        haupt = max(point.zones, key=lambda z: z[3])
        if sum(z[3] for z in point.zones) - haupt[3] >= self._ZONE_XP_GRACE_S:
            return
        zone, area_id, level, sekunden = haupt
        gewinn = point.gain
        if not area_id or level <= 0 or gewinn <= 0 or not 0 < sekunden <= 3600:
            return
        anteil = experience_multiplier(point.level, level)
        if anteil < self._ZONE_XP_MIN_SHARE:
            return
        liga = next((c.league for c in self._all_characters
                     if c.name == name and c.league), league_log.UNKNOWN)
        try:
            zone_catalog.add_experience(self._account_name or "", liga, area_id,
                                        zone, level, gewinn / anteil, sekunden)
            if zone_catalog.categorise(area_id) == zone_catalog.MAP:
                seed = self._seed_of_section(name, area_id, level, point.at)
                if seed:
                    map_runs.add_experience(self._account_name or "", liga, area_id, zone,
                                            level, seed, gewinn / anteil, sekunden)
        except Exception:  # noqa: BLE001 — siehe Docstring
            log.exception("Zonen-XP nicht gespeichert (%s, Stufe %d)", area_id, level)

    def _seed_of_section(self, name: str, area_id: str, level: int, bis: float) -> str:
        """Der Durchgang, in dem ein XP-Abschnitt entstand — leer, wenn
        dieselbe Karte darin zweimal vorkam: Dann ließe er sich nicht teilen."""
        watch = self._xp_watch.get(name)
        if watch is None or watch.previous_change_at is None:
            return ""
        seeds = {s.seed for s in self._stays_since(watch.previous_change_at, bis)
                 if (s.area_id, s.level) == (area_id, level)}
        return seeds.pop() if len(seeds) == 1 else ""

    @staticmethod
    def _record_xp_point(watch: "_XpWatch", now: float) -> None:
        """Einen Punkt für den Graphen aufheben (§4.40) — dieselbe Zahl,
        die auch im Leveling-Feld steht, nur mit ihrem Abschnitt daneben.

        Hier entsteht der Zeitreihen-Speicher, an dem der Graph bisher
        hing. Er bleibt trotzdem klein: Bei rund acht Veröffentlichungen
        pro Stunde (§4.35) sind drei Stunden zwei Dutzend Einträge, und
        was aus dem Fenster fällt, fliegt sofort raus."""
        rate = MainWindow._watch_rate(watch)
        if rate is None or watch.interval_seconds is None:
            return
        watch.history.append(XpPoint(at=now, seconds=watch.interval_seconds, rate=rate,
                                     instance=watch.interval_instance,
                                     level=watch.level,
                                     zones=watch.interval_zones,
                                     deaths=watch.interval_deaths,
                                     lost=death_loss(
                                         watch.level, watch.previous_change_experience,
                                         watch.last_change_experience, watch.interval_deaths,
                                         [zone[1] for zone in watch.interval_zones])))
        cutoff = now - GRAPH_SPAN_S
        while watch.history and watch.history[0].at <= cutoff:
            watch.history.pop(0)

    # Wie kurz nach einem Zonenwechsel muss eine Veröffentlichung
    # eintreffen, damit sie als von ihm ausgelöst gilt? Real gemessen
    # liegen 1–3 Sekunden dazwischen (ARCHITEKTUR.md §4.34); zehn Sekunden
    # lassen Luft für einen langsamen Abruf, ohne dass eine Minuten später
    # eintrudelnde Händler-Veröffentlichung (§4.36) fälschlich einer Zone
    # zugerechnet würde.
    _XP_ZONE_TRIGGER_WINDOW_S = 10.0

    def _note_zone_stay(self, zone_name: str, now: float) -> None:
        """Den vorigen Aufenthalt schließen und den neuen eröffnen.

        Die Liste reicht nur so weit zurück wie der Graph: Was älter ist
        als sein Fenster, kann in keiner Rate mehr auftauchen."""
        if self._zone_stays:
            self._zone_stays[-1].until = now
        self._zone_stays.append(_ZoneStay(
            at=now, until=None, name=zone_name,
            area_id=self._zone_watcher.last_area_id if self._zone_watcher else "",
            instance=self._last_zone_instance,
            level=self._zone_watcher.last_area_level if self._zone_watcher else 0,
            seed=self._zone_watcher.last_area_seed if self._zone_watcher else ""))
        cutoff = now - GRAPH_SPAN_S
        while len(self._zone_stays) > 1 and (self._zone_stays[0].until or now) <= cutoff:
            self._zone_stays.pop(0)

    def _combat_zones(self, since: float, now: float) -> tuple:
        """Die Kampfzonen im Fenster ``(since, now]`` für den Tooltip:
        ``(Name, Kennung, Level, Sekunden)``, je Gebiet und Level
        zusammengezählt, längste zuerst — dieselbe Zuschneidung wie in
        ``_active_seconds``, damit Tooltip und Rate dieselbe Zeit meinen."""
        summen: dict[tuple[str, str, int], float] = {}
        for stay in self._stays_since(since, now):
            if stay.resting:
                continue
            anfang = max(stay.at, since)
            ende = min(stay.until if stay.until is not None else now, now)
            if ende > anfang:
                schluessel = (stay.name, stay.area_id, stay.level)
                summen[schluessel] = summen.get(schluessel, 0.0) + (ende - anfang)
        return tuple((n, a, lv, s) for (n, a, lv), s in
                     sorted(summen.items(), key=lambda e: -e[1]))

    def _deaths_between(self, name: str, since: float, now: float) -> int:
        """Tode dieses Charakters im Fenster, aus der Client.txt
        (``self._deaths`` hält Wanduhrzeiten, das Fenster läuft auf
        ``time.monotonic()``)."""
        versatz = time.time() - now
        von = datetime.fromtimestamp(since + versatz)
        bis = datetime.fromtimestamp(now + versatz)
        return sum(1 for zeit in self._deaths.get(name, ()) if von < zeit <= bis)

    def _seed_running_stay(self, log_path: Path) -> None:
        """Den Aufenthalt nachtragen, in dem der Charakter beim
        Programmstart schon steht.

        Peter, 2026-10-02, zu zwei Nadeln im Graphen: "die beiden Peaks
        sind auffällig, aber ich weiß nicht, was da los war". Sein Log:

            12:40:41  Azurite Mine betreten (Tiefe 55)
            12:42:43  Programmstart, Startwert gelesen
            12:50:02  nächster Knoten
            12:50:04  +108.725 in 1s in Kampfzonen — 431,7 Mio. XP/h

        Der Beobachter beginnt am Dateiende und kannte den Aufenthalt
        von 12:40:41 nicht. Die Liste begann mit dem Knoten von 12:50:02 —
        und der lag NACH dem Startwert, also hielt
        ``_baseline_starts_the_interval`` den Startwert für einen
        gültigen Vorgänger und teilte neuneinhalb Minuten Erfahrung durch
        eine Sekunde. Dasselbe um 13:27 nach dem Neustart auf v0.19.0
        (204 Mio. XP/h).

        Mit dem nachgetragenen Aufenthalt sieht die Regel, was sie sehen
        muss: Eine Kampfzone lief schon vor dem Startwert, wie viel davon
        vorher verdient wurde, ist unbekannt — die erste Änderung wird
        Basis, keine Rate. Nur wenn die Liste noch leer ist (ein Wechsel
        der Einstellungen darf nichts doppelt eintragen) und der
        Aufenthalt jünger als das Graph-Fenster ist; ältere könnte ohnehin
        keine Rate mehr berühren."""
        if self._zone_stays:
            return
        aufenthalte = zone_stays(log_path, datetime.now() - timedelta(seconds=GRAPH_SPAN_S))
        if not aufenthalte or aufenthalte[-1].left is not None:
            return
        letzter = aufenthalte[-1]
        alter = time.time() - letzter.entered.timestamp()
        if not 0 <= alter <= GRAPH_SPAN_S:
            return
        self._zone_stays.append(_ZoneStay(
            at=time.monotonic() - alter, until=None, name=letzter.name,
            area_id=letzter.area_id, instance=letzter.instance,
            level=letzter.level, seed=letzter.seed))
        log.info("Zonen-Verlauf: beim Start bereits in %s (%s, Stufe %d) seit "
                 "%.0f s.", letzter.name, letzter.area_id or "?", letzter.level, alter)

    def _stays_since(self, since: float, now: float) -> list[_ZoneStay]:
        """Die Aufenthalte, die im Fenster ``(since, now]`` noch liefen."""
        return [stay for stay in self._zone_stays if (stay.until or now) > since]

    def _active_seconds(self, since: float, now: float) -> tuple[float, str] | None:
        """Zeit in Kampfzonen im Fenster ``(since, now]`` und die Instanz
        der letzten davon — der Nenner der XP-Rate und die Gruppierung im
        Graphen (§_XpWatch).

        ``None`` heißt "diese Rechnung trägt hier nicht", und zwar in
        zwei Fällen:

        - Kein einziger Aufenthalt im Fenster trägt eine Gebiets-Kennung.
          Dann lässt sich Ruhezeit nicht von Spielzeit trennen, und der
          Aufrufer fällt auf die alte Regel zurück (Verweildauer in der
          zuletzt verlassenen Zone).
        - Es kam Erfahrung dazu, ohne dass eine Kampfzone im Fenster lag.
          Das ist ein Widerspruch (Quest-Belohnung im Hideout, verpasster
          Zonenwechsel) — durch null zu teilen wäre die schlechteste
          Antwort darauf.

        Aufenthalte werden am Fenster ZUGESCHNITTEN, nicht als Ganzes
        gezählt: Veröffentlicht GGG mitten in einer Map (rund 5 % der
        Fälle, `poe-verhalten.md` §1), ist der vordere Teil dieser Map
        schon abgerechnet. Dieselbe Erfahrung zweimal zu verteilen wäre
        derselbe Fehler, den die alte Kappung verhindert hat."""
        stays = self._stays_since(since, now)
        if not any(stay.area_id for stay in stays):
            return None
        aktiv = 0.0
        instance = ""
        for stay in stays:
            if stay.resting:
                continue
            anfang = max(stay.at, since)
            ende = min(stay.until if stay.until is not None else now, now)
            if ende > anfang:
                aktiv += ende - anfang
                instance = stay.instance
        return (aktiv, instance) if aktiv > 0 else None

    def _zone_dwell_seconds(self, now: float) -> float | None:
        """Verweildauer in der zuletzt verlassenen Zone — der Nenner der
        XP-Rate, siehe ``_XpWatch``. ``None``, wenn diese Veröffentlichung
        nicht zu einem Zonenwechsel gehört oder noch kein zweiter bekannt
        ist; dann rechnet der Aufrufer über das volle Intervall."""
        if self._last_zone_at is None or self._previous_zone_at is None:
            return None
        if now - self._last_zone_at > self._XP_ZONE_TRIGGER_WINDOW_S:
            return None
        dwell = self._last_zone_at - self._previous_zone_at
        return dwell if dwell > 0 else None

    @staticmethod
    def _log_xp_publication(name: str, watch: _XpWatch) -> None:
        """Jede Veröffentlichung der Charakter-Erfahrung mitschreiben.

        Bis hierher gab es über die Charakter-XP keine einzige Zeile im
        Log — als Peters Anzeige um den Faktor 13 danebenlag, musste die
        Ursache über die Gem-Mitschrift ERSCHLOSSEN werden, weil die
        eigentlichen Zahlen nirgends standen. Das ist der Fehler, den man
        genau einmal macht. Die Zeile fällt nur bei einer echten Änderung
        an, also ein paar Mal pro Spielstunde."""
        if watch.previous_change_at is None or watch.interval_seconds is None:
            log.info("Erfahrung %s: erster beobachteter Stand %d (Stufe %d) — "
                     "Basis, noch keine Rate.",
                     name, watch.last_change_experience, watch.level)
            return
        seconds = watch.interval_seconds
        gesamt = watch.last_change_at - watch.previous_change_at
        gain = watch.last_change_experience - watch.previous_change_experience
        rate = gain / (seconds / 3600) if seconds > 0 else 0.0
        log.info("Erfahrung %s: %+d in %.0fs %s (Stufe %d) — %.1f Mio. XP/h; "
                 "seit %s sind %.0fs vergangen.",
                 name, gain, seconds, watch.interval_source,
                 watch.level, rate / 1_000_000,
                 "dem Sitzungs-Startwert" if watch.interval_from_baseline
                 else "der vorigen Veröffentlichung", gesamt)

    def _xp_per_hour(self, name: str) -> float | None:
        """Rate über das ZULETZT abgeschlossene Intervall zwischen zwei
        Veröffentlichungen — ``None``, solange erst eine beobachtet wurde
        und der Sitzungs-Startwert nicht als Vorgänger taugt
        (``_baseline_starts_the_interval``). Der Wert friert zwischen zwei
        Veröffentlichungen von selbst ein; die ausführliche Begründung
        steht an ``_XpWatch``."""
        watch = self._xp_watch.get(name)
        return self._watch_rate(watch) if watch is not None else None

    @staticmethod
    def _watch_rate(watch: _XpWatch) -> float | None:
        """Die eine Stelle, an der aus einem Beobachtungsstand eine Rate
        wird — Anzeige und Graph teilen sie sich, damit die Kurve nicht
        etwas anderes behaupten kann als die Zahl darüber."""
        if watch.interval_seconds is None or watch.previous_change_at is None:
            return None
        elapsed_h = watch.interval_seconds / 3600
        if elapsed_h <= 0:
            return None
        return (watch.last_change_experience - watch.previous_change_experience) / elapsed_h

    def _xp_rate_age_s(self, name: str) -> float | None:
        """Wie alt ist die angezeigte Rate? Zwischen zwei
        Veröffentlichungen ändert sie sich nicht — ohne diese Angabe wäre
        eine zehn Minuten alte Zahl von einer frischen nicht zu
        unterscheiden, und genau darum ging es Peter ("so schnell wie
        möglich und auch so akkurat wie möglich")."""
        watch = self._xp_watch.get(name)
        if watch is None or watch.last_change_at is None:
            return None
        return time.monotonic() - watch.last_change_at

    @staticmethod
    def _format_xp_rate(rate: float) -> str:
        """"12.4M XP/h" — die Größenordnung, in der PoEs kumulierte
        Erfahrung üblicherweise anfällt (zweistellige Millionen pro
        Stunde bei einem eingespielten Charakter). Ein negativer Wert
        kommt zustande, wenn ``experience`` unterm Strich SINKT — ab Akt 5
        kostet der Tod in PoE Erfahrung. Er taucht unverändert mit
        Vorzeichen auf, statt versteckt zu werden: Eine Stunde, in der
        mehr gestorben als verdient wurde, ist eine Aussage."""
        sign = "-" if rate < 0 else ""
        magnitude = abs(rate)
        if magnitude >= 1_000_000_000:
            return f"{sign}{magnitude / 1_000_000_000:.2f}B XP/h"
        if magnitude >= 1_000_000:
            return f"{sign}{magnitude / 1_000_000:.1f}M XP/h"
        if magnitude >= 1_000:
            return f"{sign}{magnitude / 1_000:.0f}K XP/h"
        return f"{sign}{magnitude:.0f} XP/h"

    def _on_character_items(self, name: str, items: list[Item], silent: bool) -> None:
        """``name`` kommt aus dem Signal, nicht aus der Auswahl — sonst könnte
        ein spät eintreffender Job Daten eines inzwischen abgewählten
        Charakters in die aktuelle Ansicht einsickern lassen (analog
        `_on_stash_items`)."""
        previous_items = self._character_items.get(name)  # vor dem Überschreiben: Diff-Basis
        # Nur neue/veränderte Items zählen (§4.52.7): Der Charakter wird
        # beim Auto-Refresh alle ~56 s abgeholt — ohne diesen Filter stand
        # ein Paar Boots nach 81 Abrufen mit "71× gesehen" im Album.
        self._mod_collection.observe_items(mod_collection.fresh_items(
            items, previous_items or []))
        # Taugt dieser vorige Stand überhaupt als Vergleichsbasis? Beim
        # ersten Abruf eines Charakters in dieser Sitzung stammt er aus der
        # Datei und kann wochenalt sein — dann ist JEDER daraus abgeleitete
        # Unterschied wertlos, im Verlauf wie in der Hervorhebung
        # (§_session_fetched_chars).
        stale_baseline = name not in self._session_fetched_chars
        self._session_fetched_chars.add(name)
        watch = self._publish_watch.setdefault(
            name, _PublishWatch(since=time.monotonic(),
                                zone_changes_at=self._zone_changes))
        watch.fetches += 1
        self._character_items[name] = items
        self._character_items_loaded[name] = datetime.now(timezone.utc).isoformat()
        # Mit dem Charakter-Stand, sofern schon bekannt (§gem_xp_log):
        # Erst Gem-Zuwachs UND Charakter-Zuwachs nebeneinander ergeben die
        # Erfahrungs-Strafe.
        gem_stand = self._xp_watch.get(name)
        gem_xp_log.append(name, items,
                          gem_stand.level if gem_stand else 0,
                          gem_stand.current_experience if gem_stand else 0)
        self._log_character_item_history(name, previous_items, items, stale_baseline)
        funde = self._note_good_finds(name, previous_items, items, stale_baseline)
        self._note_pending_loot(name, previous_items, items, stale_baseline)
        self._persist_cache()
        # Auch Charakter-Inventare zählen in die beobachteten Mengen
        # (§4.45) — Währung liegt oft im Rucksack, nicht nur im Fach.
        self._update_favourites()
        if silent:
            # Policy-Name jetzt festhalten, siehe Kommentar in
            # _count_silent_refresh.
            self._refresh_mode_policy = self.worker.rate_limiter.last_policy
            self._note_refresh_mode_job_done()
        if name == self._paperdoll_pending_char:
            # Unabhängig von _current_character_name: der Doppelklick galt
            # genau diesem Charakter, auch wenn die Auswahl inzwischen
            # weitergesprungen ist.
            self._paperdoll_pending_char = None
            self._open_paperdoll(name, items)
        # Während einer Mehrfachauswahl von Fächern läuft das Aktualisieren
        # des Charakters weiter (§_show_stash_selection), die Ansicht bleibt
        # aber bei den Fächern — vorher sprang sie beim nächsten Abruf um.
        if name == self._current_character_name and self._current_stash_selection is None:
            self._show_character_items(name, items,
                                       None if stale_baseline else previous_items)
        # NACH der Anzeige: Die setzt ihre eigene Statuszeile und überschriebe
        # die Meldung sonst sofort.
        self._announce_good_find(funde)
        self._show_good_find_overlay(name, funde)
        extras.tell("items_updated", self._extra_context(), extras.ItemsUpdate(
            name, next((c.league or "" for c in self._all_characters if c.name == name), ""),
            items, None if stale_baseline else previous_items))

    def _on_character_paperdoll_requested(self, char: Character) -> None:
        """Doppelklick auf einen Charakter (ToDo.md: "Doppelklick auf einen
        Char 'beleuchtet' diesen"). Der vorangehende Einzelklick (Teil
        derselben Doppelklick-Sequenz) hat _on_character_selected bereits
        ausgelöst — bei fehlendem Cache wartet die Paperdoll auf dessen
        Ergebnis (siehe _on_character_items)."""
        cached = self._character_items.get(char.name)
        if cached is not None:
            self._open_paperdoll(char.name, cached)
        else:
            self._paperdoll_pending_char = char.name

    def _open_priorities(self, char: Character) -> None:
        """Rechtsklick → "Priorities…": der Character-Viewer, gleich auf
        dem Reiter mit den Listen (§4.69). Anders als dem Doppelklick geht
        dem Rechtsklick keine Auswahl voraus — fehlen die Items noch, holt
        er sie selbst."""
        self._priorities_pending_char = char.name
        self._on_character_paperdoll_requested(char)
        if self._paperdoll_pending_char == char.name:
            self._status_msg.setText(f"Loading equipment: {char.name}…")
            self.worker.submit(FetchCharacterItemsJob(char.name))

    def _open_paperdoll(self, name: str, items: list[Item]) -> None:
        char = next((c for c in self._all_characters if c.name == name), None)
        if char is None:
            return
        self._paperdoll_dialog = PaperdollDialog(char, items, self.table_model.pixmap_for,
                                                 mark_for=lambda i, n=name:
                                                 self._mod_mark_for(i, n),
                                                 tail_for=self._mod_tail_for,
                                                 priorities=self._priorities_for(name),
                                                 knowledge=lambda: self._mod_knowledge,
                                                 level=self._level_of(name),
                                                 load_guide=self._load_guide_sets,
                                                 parent=self)
        if name == self._priorities_pending_char:
            self._priorities_pending_char = None
            self._paperdoll_dialog.show_priorities()
        # Listen und Konto festhalten: Das Fenster kann einen Kontowechsel
        # überleben und speichert dann weiter beim richtigen.
        self._paperdoll_dialog.priority_grid.changed.connect(
            lambda listen=self._slot_priorities, konto=self._slot_priorities_account:
            self._on_priorities_changed(name, listen, konto))
        # Im Character-Viewer gehört das Item diesem Charakter.
        self._paperdoll_dialog.detail.mod_menu_requested.connect(
            lambda item, line, pos, n=name: self._show_mod_menu(item, line, pos, n))
        self._paperdoll_dialog.show()

    def _on_character_sheet_requested(self, char: Character) -> None:
        """Rechtsklick "Export character sheet…" (Peter, 2026-08-21: "eine
        Hommage ... im Stile der alten Pen&Paper RPGs"). Anders als die
        Paperdoll wartet dieser Weg NICHT auf einen laufenden Ladevorgang
        — ein Export ist eine ausdrückliche, einmalige Handlung (dieselbe
        Haltung wie beim CSV-Export: "Laden bleibt eine ausdrückliche
        Handlung", §_export_rows), kein guter Ort für eine stille
        Warteschlange."""
        items = self._character_items.get(char.name)
        if items is None:
            QMessageBox.information(
                self, "Character Sheet",
                f"{char.name} hasn't been opened yet — select it first "
                "to load its equipment.")
            return
        watch = self._xp_watch.get(char.name)
        baum = tree_history.current(self._trees(), char.name)
        text = build_character_sheet(
            char, items,
            level=watch.level if watch else None,
            experience=watch.current_experience if watch else None,
            tree_entry=baum,
            tree=passive_tree.load(bool(baum.get("ruthless"))) if baum else None)
        default_name = f"{char.league or 'league'}-{char.name}-character-sheet.md"
        default_path = str(config.downloads_dir() / default_name)
        path, _selected_filter = QFileDialog.getSaveFileName(
            self, "Export Character Sheet", default_path, "Markdown files (*.md)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        self._status_msg.setText(f"Exported character sheet to {path}.")

    @staticmethod
    def _diff_character_items(
            previous_items: list[Item] | None,
            items: list[Item]) -> tuple[frozenset[str], frozenset[str], list[Item]]:
        """Vergleicht den vorigen mit dem aktuellen Item-Stand eines
        Charakters (Peter 2026-08-01: "die Zeilen hervorgehoben (Türkis),
        welche sich geändert haben"; verschwundene Items grau/durchgestrichen
        statt sofort zu verschwinden). ``previous_items=None`` heißt "kein
        vorheriger Ladevorgang zum Vergleichen" (erstes Öffnen dieses
        Charakters) — dann bewusst KEIN Hervorheben, sonst wäre beim
        allerersten Anzeigen sofort alles "neu".

        Items ohne ``id`` (in echten Daten bislang nicht beobachtet, laut
        Modell aber möglich) bleiben unberücksichtigt — ohne stabile
        Kennung ist "gleiches Item, anderer Zustand" von "verschwunden +
        neues Item" nicht unterscheidbar.

        Rückgabe: (added_ids, changed_ids, removed_items).
        - ``added_ids``: ``item.id`` kam in ``previous_items`` gar nicht
          vor — ein echter Neuzugang (z. B. Loot, Handel).
        - ``changed_ids``: ``item.id`` existierte schon, aber der Item-Wert
          hat sich geändert (z. B. Stack-Größe) — bewusst GETRENNT von
          ``added_ids``: ein neu aufgetauchtes Item ist etwas anderes als
          ein vorhandenes, das sich nur verändert hat. Die Türkis-
          Hervorhebung deckt beide Fälle gleich ab (``_show_character_
          items``), der Charakter-Item-Verlauf (Peter, 2026-08-02:
          ``_log_character_item_history``) dagegen NUR ``added_ids``, um
          reine Stack-Größen-Änderungen nicht als "neues Item" zu loggen.
        - ``removed_items``: Item-Objekte aus ``previous_items``, die im
          aktuellen Stand fehlen — der Aufrufer der Türkis-/Grau-Anzeige
          hängt sie ans Ende der angezeigten Liste an, damit sie für GENAU
          EINEN Refresh-Zyklus sichtbar bleiben (sie stecken nicht in
          ``self._character_items``, der eigentlichen Diff-Basis, also
          fallen sie beim nächsten Refresh von selbst wieder raus).

        Der Vergleich läuft über ``_stable_item_dump`` statt über rohe
        Pydantic-Gleichheit (Peter, 2026-08-10, ARCHITEKTUR.md §4.33):
        GGGs API liefert die Reihenfolge von ``socketedItems`` nicht
        stabil zwischen zwei Abrufen, was sonst jedes sockelbare
        Ausrüstungsteil bei praktisch jedem Refresh als "geändert"
        markiert hätte, obwohl an den Gems selbst nichts geschah."""
        if previous_items is None:
            return frozenset(), frozenset(), []
        previous_by_id = {item.id: item for item in previous_items if item.id}
        current_ids = {item.id for item in items if item.id}
        added_ids = frozenset(item.id for item in items
                              if item.id and item.id not in previous_by_id)
        changed_ids = frozenset(
            item.id for item in items
            if item.id and item.id in previous_by_id
            and _stable_item_dump(item) != _stable_item_dump(previous_by_id[item.id])
        )
        removed_items = [item for item_id, item in previous_by_id.items()
                         if item_id not in current_ids]
        return added_ids, changed_ids, removed_items

    # Peter, 2026-08-10 (ToDo.md): "Beim Refresh der Itemliste nach dem
    # Zonenwechsel aus einer Map ins Hideout werden auch die angelegten
    # Items als frisch erkannt." Die Diagnose-Zeile unten zeigte am selben
    # Abend acht von acht sockelbaren Ausrüstungsteilen gleichzeitig, jedes
    # Mal exakt im Feld ``socketedItems`` — Ursache war die Erfahrung der
    # Sockel-Gems, die beim Spielen bei praktisch jedem Abruf hochzählt
    # (``_VOLATILE_GEM_PROPERTIES``, ARCHITEKTUR.md §4.33).
    #
    # Die Diagnose bleibt bestehen und deckt seit Peters zweiter Meldung
    # ("meine angelegten Gegenstände werden immer noch markiert") ALLE
    # Slots ab statt nur der Ausrüstung, plus eine Zusammenfassungszeile
    # bei jedem Refresh. Nicht, weil dort ein Fehler vermutet würde — die
    # Beschränkung auf Ausrüstung war schlicht eine Wette darauf, WO der
    # Fehler steckt, und die kostet beim nächsten Mal einen ganzen
    # Spielabend, wenn sie danebenliegt. Die Zusammenfassung sagt, wie
    # viele Zeilen die Anzeige selbst für hervorgehoben hält: Weicht das
    # von dem ab, was auf dem Bildschirm zu sehen ist, liegt der Fehler
    # nicht im Vergleich, sondern in der Darstellung.
    #
    # Beides hat sich am 2026-08-11 bezahlt gemacht: Peters dritte
    # Meldung ("auch Weapon und Offhand markiert") ließ sich allein aus
    # diesen Zeilen plus der Gem-Mitschrift als KORREKTE Anzeige
    # nachweisen — zwei frisch gesockelte Gems auf niedriger Stufe, die
    # im Minutentakt aufsteigen (ARCHITEKTUR.md §4.33).
    _ZONE_EQUIP_DIFF_LOG_WINDOW_S = 5.0

    @staticmethod
    def _differing_fields(previous: Item, current: Item) -> list[str]:
        """Namen der Felder, in denen sich zwei sonst identisch geführte
        Item-Zustände unterscheiden — für die Log-Zeile unten. Über
        ``_stable_item_dump`` statt rohem ``model_dump()``, damit diese
        Diagnose dieselbe Normalisierung sieht wie der eigentliche
        Änderungs-Vergleich in ``_diff_character_items`` — sonst würde
        die Zeile weiterhin "geändert" behaupten für Fälle, die dort
        längst nicht mehr als Änderung zählen. Nur die FELDNAMEN werden
        geloggt, nicht ihre Werte — reicht, um beim nächsten Auftreten
        gezielt nachzusehen, ohne Mod-Texte o. Ä. ins Log zu schreiben."""
        old_dump = _stable_item_dump(previous)
        new_dump = _stable_item_dump(current)
        keys = sorted(set(old_dump) | set(new_dump))
        return [k for k in keys if old_dump.get(k) != new_dump.get(k)]

    @staticmethod
    def _gem_leveled_ids(previous_items: list[Item] | None,
                         items: list[Item]) -> frozenset[str]:
        """``item.id`` aller Items, in denen seit dem letzten Refresh ein
        Sockel-Gem aufgestiegen ist — die grün hervorgehobenen Zeilen
        (§4.33). Bewusst NEBEN ``_diff_character_items`` statt darin: Das
        ist eine zusätzliche Aussage ÜBER eine bereits erkannte Änderung,
        keine weitere Art von Änderung. Die Menge ist deshalb immer eine
        Teilmenge von deren ``changed_ids`` — eine Stufe im Gem ist auch
        ein Unterschied im Item."""
        if previous_items is None:
            return frozenset()
        previous_by_id = {item.id: item for item in previous_items if item.id}
        return frozenset(
            item.id for item in items
            if item.id and item.id in previous_by_id
            and _gem_level_changed(previous_by_id[item.id], item)
        )

    def _log_character_item_diff(self, name: str, previous_items: list[Item] | None,
                                 items: list[Item], added_ids: frozenset[str],
                                 changed_ids: frozenset[str],
                                 leveled_ids: frozenset[str] = frozenset()) -> None:
        """Diagnose für ToDo.md/Peter, 2026-08-10 (siehe Kommentar oben an
        ``_ZONE_EQUIP_DIFF_LOG_WINDOW_S``).

        Zwei Ebenen:

        - Eine Zusammenfassung bei JEDEM Refresh, sobald überhaupt etwas
          hervorgehoben wird — sie hält fest, wie viele der angezeigten
          Zeilen die Anzeige selbst für neu bzw. geändert hält, und wie
          viele davon auf einen Gem-Aufstieg zurückgehen (die grünen).
          Genau dieser Abgleich mit dem, was auf dem Bildschirm farbig
          ist, trennt einen Fehler im Vergleich von einem in der
          Darstellung — und die Gem-Zahl beantwortet gleich mit, ob eine
          Markierung berechtigt war.
        - Je eine Zeile pro betroffenem Item mit den abweichenden
          FELDNAMEN, begrenzt auf ein enges Zeitfenster nach dem letzten
          Zonenwechsel — sonst schriebe jede eingesammelte Währung während
          des Mappens mit. Läuft nur, solange überhaupt schon ein
          Zonenwechsel beobachtet wurde (``_last_zone_at``).

        Nur Feldnamen, keine Werte: reicht, um gezielt nachzusehen, ohne
        Mod-Texte o. Ä. ins Log zu schreiben."""
        if previous_items is None or not (added_ids or changed_ids):
            return
        log.info("Hervorhebung %s: %d von %d angezeigten Zeilen "
                 "(%d neu, %d geändert, davon %d mit Gem-Aufstieg)",
                 name, len(added_ids | changed_ids), len(items),
                 len(added_ids), len(changed_ids), len(leveled_ids))
        if self._last_zone_at is None:
            return
        if time.monotonic() - self._last_zone_at > self._ZONE_EQUIP_DIFF_LOG_WINDOW_S:
            return
        previous_by_id = {item.id: item for item in previous_items if item.id}
        for item in items:
            # Ausrüstung ausdrücklich benennen (``paperdoll.EQUIPPED_SLOTS``
            # — dieselbe Liste, die auch die Puppe befüllt, nicht neu
            # erfunden), damit die Zeilen weiter unterscheidbar bleiben,
            # nachdem die Diagnose auf alle Slots ausgeweitet wurde.
            kind = "Ausrüstung" if item.inventoryId in EQUIPPED_SLOTS else "Item"
            if item.id in added_ids:
                log.info("%s als NEU erkannt kurz nach Zonenwechsel (%s, %s in %s): "
                        "vorherige ID unbekannt — evtl. vergibt GGG bei Zonenwechseln neue "
                        "Item-IDs.",
                        kind, name, item.typeLine or item.name or "?", item.inventoryId)
            elif item.id in changed_ids:
                previous = previous_by_id.get(item.id)
                if previous is None:
                    continue
                diff = self._differing_fields(previous, item)
                log.info("%s als GEÄNDERT erkannt kurz nach Zonenwechsel "
                        "(%s, %s in %s): abweichende Felder: %s",
                        kind, name, item.typeLine or item.name or "?", item.inventoryId,
                        ", ".join(diff) or "(keine? bitte Item.__eq__ prüfen)")

    @staticmethod
    def _stack_size_changes(previous_items: list[Item] | None,
                            items: list[Item]) -> list[tuple[Item, int]]:
        """Items, deren Stack-Größe sich seit dem letzten Ladevorgang
        geändert hat (Peter, 2026-08-03: "In unserer Item-History-Liste
        berücksichtigen wir keine Items die sich ändern, wie Currency ...
        sobald sich Currency ändert, wandert diese wieder ganz oben auf die
        Liste mit Vermerk, wieviel sich geändert hat" — bewusst nicht auf
        Currency beschränkt, jedes stapelbare Item zählt, Currency ist nur
        das häufigste Beispiel; und bewusst nur Charakter-Inventar, siehe
        Peters Antwort "Nur die im Charakter-Inventar").

        GETRENNT von ``changed_ids`` in ``_diff_character_items`` (die auch
        auf beliebige andere Feldänderungen anschlägt, z. B. Identifizieren)
        — hier zählt ausschließlich eine tatsächliche Stack-Größen-Differenz,
        sonst würde z. B. ein gerade identifiziertes Item fälschlich als
        "Menge geändert" geloggt. Items, die gerade erst neu aufgetaucht
        sind, haben keinen Vorgänger und tauchen hier nicht auf (die zählen
        als ``added``, nicht als ``changed``)."""
        if previous_items is None:
            return []
        previous_by_id = {item.id: item for item in previous_items if item.id}
        changes = []
        for item in items:
            previous = previous_by_id.get(item.id) if item.id else None
            if previous is None:
                continue
            delta = (item.stackSize or 0) - (previous.stackSize or 0)
            if delta != 0:
                changes.append((item, delta))
        return changes

    def _log_character_item_history(self, name: str, previous_items: list[Item] | None,
                                    items: list[Item],
                                    stale_baseline: bool = False) -> None:
        """Protokolliert neu aufgetauchte/verschwundene/mengenmäßig
        veränderte Items eines Charakters im globalen Verlauf (Peter,
        2026-08-02: "eine Liste mit den letzten 120 Items, die durchs
        Inventar gewandert sind ... was du gerade in die Truhe getan hast
        oder verkauft hast oder gehandelt hast"; Stack-Änderungen wie bei
        Currency ergänzt am 2026-08-03, siehe ``_stack_size_changes``).
        Läuft für JEDEN Charakter, unabhängig davon, ob er gerade angezeigt
        wird — anders als die Türkis-/Grau-Anzeige in
        ``_show_character_items``, die nur die aktuell offene Ansicht
        betrifft. ``previous_items=None`` (erster Ladevorgang dieses
        Charakters) loggt bewusst nichts, sonst würde jeder erstmalige
        Charakter-Load die komplette Ausrüstung als "neu" eintragen.

        **Ein aus der Datei geladener Stand zählt dabei NICHT als
        Vergleichsbasis** (Peter, 2026-08-04: "Hab gerade gesehen, dass in
        meiner History noch Kishara's Star drin war. Ein Item, das ich
        schon lange nicht mehr habe"). Der Verlauf selbst überlebt keinen
        Neustart, der Inventarstand der Charaktere schon — der erste
        Abruf nach dem Start verglich deshalb gegen einen womöglich
        wochenalten Stand und schrieb sämtliche zwischenzeitlichen
        Änderungen mit der AKTUELLEN Uhrzeit ins Protokoll. Das ist
        schlicht falsch: Der Verlauf soll zeigen, was gerade durchs
        Inventar gewandert ist, nicht was irgendwann seit dem letzten
        Programmlauf passiert ist. Protokolliert wird deshalb erst ab dem
        ZWEITEN Abruf eines Charakters in dieser Sitzung; der erste setzt
        nur die Vergleichsbasis. Ob dieser Abruf der erste ist, entscheidet
        der Aufrufer (``stale_baseline``, aus ``_session_fetched_chars``) —
        die Türkis-Hervorhebung braucht dieselbe Auskunft, und sie darf
        nicht davon abhängen, wer von beiden zuerst gefragt hat."""
        if stale_baseline:
            return
        added_ids, _changed_ids, removed_items = self._diff_character_items(previous_items, items)
        stack_changes = self._stack_size_changes(previous_items, items)
        if not added_ids and not removed_items and not stack_changes:
            return
        self._log_publish_interval(name, len(added_ids), len(removed_items),
                                   len(stack_changes), len(items))
        now = datetime.now(timezone.utc)
        for item in items:
            if item.id in added_ids:
                self._item_history.appendleft(HistoryEntry(now, "added", name, item))
        for item, delta in stack_changes:
            self._item_history.appendleft(HistoryEntry(now, "changed", name, item, delta))
        for item in removed_items:
            self._item_history.appendleft(HistoryEntry(now, "removed", name, item))
        self.history_model.set_entries(list(self._item_history))

    def _log_publish_interval(self, name: str, added: int, removed: int,
                              changed: int, total: int) -> None:
        """Eine Zeile pro beobachteter Inventar-Änderung — die Rohdaten zu
        Peters Frage, wovon GGGs Veröffentlichung abhängt (§_PublishWatch).

        Bewusst alles in EINER Zeile und nur bei einer Änderung: Ein
        Eintrag pro Abruf (alle ~13 s) würde das Log fluten und die
        Rate-Limit-Zeilen unlesbar machen; die Abrufe zwischen zwei
        Änderungen stehen stattdessen als Zahl mit drin. Damit trägt jede
        Zeile alle drei zur Debatte stehenden Größen nebeneinander:
        verstrichene Zeit, Spielaktivität (Zonenwechsel als einziger von
        außen sichtbarer Anhaltspunkt) und Umfang des Inventars."""
        watch = self._publish_watch.get(name)
        if watch is None:
            return
        elapsed = time.monotonic() - watch.since
        zone_changes = self._zone_changes - watch.zone_changes_at
        if self._last_zone_at is None:
            zone_note = "kein Zonenwechsel bekannt"
        else:
            zone_note = (f"letzter Zonenwechsel vor {time.monotonic() - self._last_zone_at:.0f}s "
                        f"({self._last_zone_name}), seit der letzten Änderung {zone_changes}")
        log.info("Inventar-Änderung %s: +%d/-%d/~%d, jetzt %d Items — %.0fs und %d Abrufe "
                "seit %s; %s",
                name, added, removed, changed, total, elapsed, watch.fetches,
                "Sitzungsbeginn" if watch.from_session_start else "der letzten Änderung",
                zone_note)
        self._publish_watch[name] = _PublishWatch(
            since=time.monotonic(), zone_changes_at=self._zone_changes,
            from_session_start=False)

    def _note_pending_loot(self, name: str, previous_items: list[Item] | None,
                           items: list[Item], stale_baseline: bool) -> None:
        """Den Zuwachs dieses Abrufs für die Beute-Mitschrift bereitlegen
        (§zone_loot_log). Geschrieben wird er erst, wenn gleich darauf die
        Erfahrung eintrifft — sie gehört zur selben Veröffentlichung.

        ``stale_baseline`` legt ``None`` ab statt nichts: Der erste Abruf
        eines Charakters vergleicht gegen einen womöglich wochenalten
        Stand, sein "Zuwachs" wäre das halbe Inventar. Derselbe Grund wie
        beim Item-Verlauf (``_log_character_item_history``)."""
        if stale_baseline:
            self._pending_loot[name] = None
            return
        added_ids, _changed_ids, _removed = self._diff_character_items(previous_items, items)
        liga = self._league_of_character(name)
        self._pending_loot[name] = zone_loot_log.tally(
            [item for item in items if item.id in added_ids],
            self._stack_size_changes(previous_items, items),
            self._price_indexes.get(liga))

    def _league_of_character(self, name: str) -> str:
        """Die Liga aus der Charakterliste — live und damit exakt, anders
        als die rückwirkende Zuordnung über die Client.txt (§league_log)."""
        for character in self._all_characters:
            if character.name == name:
                return character.league or ""
        return ""

    def _loot_zone(self, now: float) -> tuple[_ZoneStay, str] | None:
        """Welcher Zone gehört, was gerade veröffentlicht wurde?

        **Eine Veröffentlichung kurz nach einem Zonenwechsel berichtet
        über die Zone, die gerade VERLASSEN wurde** — dieselbe Regel, mit
        der schon die XP-Rate rechnet (§_XpWatch), und an Peters Log
        belegt: Von 108 Zuwächsen unmittelbar nach einem Wechsel landeten
        95 im Hideout (§zone_loot_log). Die Beute stammt dann aus der Map
        davor, nicht aus dem Hideout.

        Dieselbe Regel deckt die Gegenrichtung mit ab: Wer aus dem
        Hideout in die Map portet und dabei einen Zuwachs veröffentlicht,
        hat ihn aus der Truhe geholt — er fällt der Ruhezone zu und damit
        aus der Mitschrift heraus."""
        if not self._zone_stays:
            return None
        if (self._last_zone_at is not None
                and now - self._last_zone_at <= self._XP_ZONE_TRIGGER_WINDOW_S
                and len(self._zone_stays) >= 2):
            return self._zone_stays[-2], "zone change"
        return self._zone_stays[-1], "in zone"

    def _log_zone_loot(self, name: str, experience: int, gain: int) -> None:
        """Eine Zeile der Beute-Mitschrift, sofern es etwas zu sagen gibt.

        Nichts geschrieben wird bei einer Ruhezone (dort droppt nichts,
        siehe ``_loot_zone``) und bei einer Veröffentlichung ohne Beute
        UND ohne Erfahrung — das ist ein Abruf, keine Veröffentlichung.
        Eine Zone, die Erfahrung gebracht hat, aber keine Items, bekommt
        dagegen ihre Zeile: Das ist eine Aussage über die Itemdichte,
        keine fehlende Messung."""
        beute = self._pending_loot.pop(name, None)
        if beute is None or (beute.empty and not gain):
            return
        jetzt = time.monotonic()
        # VOR allen weiteren Abbruchbedingungen fortschreiben: Fuer den
        # Abschnitt zaehlt, dass veroeffentlicht wurde — nicht, ob daraus
        # eine Zeile wurde. Sonst schluege eine uebersprungene
        # Hideout-Veroeffentlichung ihre Zeit der naechsten Map zu.
        vorher = self._last_publication_at.get(name)
        self._last_publication_at[name] = jetzt
        zugeordnet = self._loot_zone(jetzt)
        if zugeordnet is None:
            return
        stay, trigger = zugeordnet
        if stay.resting:
            return
        ende = stay.until or jetzt
        beginn = max(stay.at, vorher) if vorher is not None else stay.at
        zone_loot_log.append(zone_loot_log.Row(
            character=name, league=self._league_of_character(name),
            zone=stay.name, area_id=stay.area_id, instance=stay.instance,
            level=stay.level, trigger=trigger,
            seconds=ende - stay.at, interval=max(ende - beginn, 0.0),
            experience=experience, experience_gain=gain,
            vendor_events=self._vendor_events_between(beginn, ende)), beute)

    def _show_character_items(self, name: str, items: list[Item],
                              previous_items: list[Item] | None = None) -> None:
        """Slot (``inventoryId``, z. B. "Weapon"/"BodyArmour"/"MainInventory")
        übernimmt die Rolle der Tab-Spalte — analog zu den Aggregat-Ansichten
        der Stash-Tabs. Kein Truhenfach beteiligt: Position-Spalte zeigt nur
        die Item-Koordinate (falls vorhanden), Baum-Hervorhebung entfällt.

        ``previous_items`` ist der Item-Stand VOR diesem Refresh (``None``
        beim ersten Anzeigen bzw. aus dem Cache, siehe
        ``_on_character_selected``) — Grundlage der Türkis-/Grau-Diff-
        Hervorhebung, siehe ``_diff_character_items``.

        ``None`` reicht der Aufrufer auch dann, wenn zwar ein voriger Stand
        vorliegt, dieser aber aus einem früheren Programmlauf stammt
        (``_on_character_items``, ``stale_baseline``): Ein wochenalter Stand
        ließe beim ersten Abruf halbe Inventare türkis aufleuchten, als
        wäre das gerade eben passiert. Derselbe Grund wie beim Verlauf
        (``_log_character_item_history``), nur eine Ebene weiter vorn."""
        self._showing_aggregate = False
        self._search_all_active = False
        self._large_search_items = None
        self._current_stash_id = None
        self._current_stash_selection = None
        self._mark_shown(character=name)
        self.table.setColumnHidden(TAB_COL, False)
        added_ids, changed_ids, removed_items = self._diff_character_items(previous_items, items)
        leveled_ids = self._gem_leveled_ids(previous_items, items)
        self._log_character_item_diff(name, previous_items, items, added_ids, changed_ids,
                                      leveled_ids)
        display_items = items + removed_items
        sources = [item_location.slot_text(item) for item in display_items]
        removed_ids = frozenset(item.id for item in removed_items if item.id)
        self.table_model.set_items(display_items, sources, [None] * len(display_items),
                                   [None] * len(display_items),
                                   changed_ids=added_ids | changed_ids, removed_ids=removed_ids,
                                   leveled_ids=leveled_ids,
                                   find_worth={i: v.worth for i, v in
                                               self._good_finds.get(name, {}).items()})
        status = f"{name}: {len(items)} items (equipment + inventory)"
        rate = self._xp_per_hour(name)
        if rate is not None:
            # Alter dazu, weil die Rate zwischen zwei Veröffentlichungen
            # unverändert stehen bleibt (§_XpWatch): Ohne die Angabe sähe
            # eine zehn Minuten alte Zahl aus wie eine frische.
            status += f" — {self._format_xp_rate(rate)}{self._xp_rate_age_note(name)}"
        self._status_msg.setText(status)
        self._refresh_leveling_panel()
        self._note_limited_search()

    def _note_good_finds(self, name: str, previous_items: list[Item] | None,
                         items: list[Item], stale_baseline: bool
                         ) -> list[tuple[Item, good_finds.Verdict]]:
        """Frisch im Inventar angekommene Items bewerten (§4.66).

        Peters Ablauf: Inventar vollsammeln, im Hideout bei Helena
        identifizieren, zurück in die Stadt verkaufen. Der Zonenwechsel
        dorthin bringt die identifizierten Items — genau dann, vor dem
        Verkaufen, soll ein guter Fund auffallen.

        Nur ``MainInventory``: Angelegte Ausrüstung ist kein Fund (die
        erste Probe an Peters Daten meldete seinen eigenen 5-Link-
        Brustpanzer). Nicht beim ersten Abruf der Sitzung
        (``stale_baseline``) — sonst schlüge das halbe Inventar an, das
        dort schon lag.

        **Eigene Ausrüstung ist auch im Inventar kein Fund** (Peter,
        2026-12-26: "wenn ich Gegenstände, die ich angezogen habe, ins
        Inventar lege, der Good-Find-Event kommt"). Beim Umziehen fehlt ein
        Teil leicht in einem Abruf — am Mauszeiger, in der Truhe, an der
        Werkbank — und galt beim nächsten als neu. Was einmal getragen
        wurde, wird deshalb nie gemeldet, und ein schon gemeldeter Fund
        nicht noch einmal, wenn er nach einer Pause zurückkommt. Liegt er
        dagegen durchgehend im Inventar und bekommt neue Mods, meldet er
        sich wie bisher.

        Gibt alle neuen Funde zurück, in der Reihenfolge des Inventars."""
        self._worn_ids |= {item.id for item in (*(previous_items or []), *items)
                           if item.id and item.inventoryId in EQUIPPED_SLOTS}
        gefunden = self._good_finds.setdefault(name, {})
        vorhanden = {item.id for item in items if item.id}
        for kennung in [k for k in gefunden if k not in vorhanden]:
            del gefunden[kennung]           # verkauft, eingelagert, angelegt
        level = self._level_of(name)
        if stale_baseline or self._mod_knowledge is None or not level:
            return []
        funde: list[tuple[Item, good_finds.Verdict]] = []
        wuensche = self._wishes_for(name, items)
        listen = self._priorities_for(name)
        vorher = {item.id for item in previous_items or []}
        for item in mod_collection.fresh_items(items, previous_items or []):
            if (item.inventoryId != "MainInventory" or not item.id
                    or item.id in self._worn_ids):
                continue
            urteil = good_finds.evaluate(item, level, self._mod_knowledge, wuensche, listen)
            if urteil.worth == good_finds.NOTHING:
                continue
            gefunden[item.id] = urteil              # die Farbe in der Tabelle
            if item.id in self._announced_ids and item.id not in vorher:
                continue
            self._announced_ids.add(item.id)
            log.info("Guter Fund (%s, Stufe %d): %s %s — %s", name, urteil.worth,
                     item.name, item.typeLine, "; ".join(urteil.reasons))
            funde.append((item, urteil))
        return funde

    # --- Was bei guten Funden zählt (§4.67, §4.69) ------------------------------ #

    def _wishes_for(self, name: str, items: list[Item] | None = None) -> find_wishes.Wishes:
        """Was zählt, wo keine Prioritätenliste angelegt ist (§4.67): aus
        dem abgeleitet, was der Charakter gerade trägt — wandert also mit,
        wenn er umrüstet."""
        char = next((c for c in self._all_characters if c.name == name), None)
        return find_wishes.from_character(
            char.class_ if char else "",
            items if items is not None else self._character_items.get(name, []))

    @staticmethod
    def _load_guide_sets(text: str) -> list[find_wishes.GuideSet]:
        """Die Ausrüstungs-Sets eines Builds (pobb.in-Link oder PoB-Code)."""
        return find_wishes.guide_sets(pob_import.read_xml(text), mod_knowledge.base_categories())

    def _priorities_for(self, name: str) -> slot_priorities.SlotPriorities:
        """Die Listen dieses Charakters (§4.69) — dasselbe Objekt für jedes
        Fenster, das sie zeigt."""
        if self._slot_priorities_account != self._account_name:
            self._slot_priorities = (
                slot_priorities.load(slot_priorities.path_for(self._account_name))
                if self._account_name else {})
            self._slot_priorities_account = self._account_name
        return self._slot_priorities.setdefault(name, slot_priorities.SlotPriorities())

    def _save_slot_priorities(self, listen: dict[str, slot_priorities.SlotPriorities],
                              konto: str | None) -> None:
        if not konto:
            return
        try:
            slot_priorities.save(listen, slot_priorities.path_for(konto))
        except OSError:
            log.warning("Prioritaetenlisten nicht gespeichert", exc_info=True)
            self._on_status("Could not save the slot priorities.")

    def _menu_targets(self, owner: str | None) -> list[str]:
        """Für wen ein Rechtsklick auf eine Mod-Zeile gilt: den Besitzer
        (Character-Viewer), sonst den gerade angezeigten Charakter, sonst
        den angepinnten — sonst stehen die Charaktere der Liga zur Wahl."""
        for name in (owner, self._current_character_name, self._pinned_character):
            if name:
                return [name]
        liga = [c.name for c in self._all_characters if c.league == self._current_league]
        return liga or [c.name for c in self._all_characters]

    def _show_mod_menu(self, item: Item, line: str, pos, owner: str | None = None,
                            ) -> QMenu | None:
        """Rechtsklick auf eine explizite Mod-Zeile (§4.69): den Mod in die
        Prioritäten des Platzes aufnehmen. Gibt das Menü zurück (für
        Tests), gezeigt wird es nur mit Position."""
        namen = self._menu_targets(owner)
        if not namen:
            return None
        identitaet = mod_collection.mod_identity(line)
        menu = QMenu(self)
        if priority_score.slot_of(item) is None:
            # Jewels, Flasks, Maps: Für sie gibt es keinen Platz im Viewer.
            menu.addAction("No priorities for this kind of item").setEnabled(False)
        elif len(namen) == 1:
            menu.addAction(f"Priorities — {namen[0]}".replace("&", "&&")).setEnabled(False)
            self._fill_priority_menu(menu, namen[0], item, identitaet)
        else:
            menu.addAction("Priorities for").setEnabled(False)
            for name in namen:
                self._fill_priority_menu(menu.addMenu(name.replace("&", "&&")), name, item,
                                         identitaet)
        if pos is not None:
            menu.exec(pos)
        return menu

    def _refresh_comparison(self) -> None:
        """Die Vergleichszeile des gezeigten Items neu rechnen — nach
        einer Änderung der Prioritäten."""
        item = self.detail.current_item()
        if item is not None:
            self.detail.set_comparison(*self._comparison_texts(item))

    def _measuring_character(self) -> str | None:
        """Für wen die Items der Ansicht gemessen werden (Prio-Spalte,
        Vergleich): der gezeigte Charakter, sonst der angepinnte — der nur,
        wenn er in der Liga der gezeigten Truhe spielt."""
        if self._current_character_name:
            return self._current_character_name
        name = self._pinned_character
        char = next((c for c in self._all_characters if c.name == name), None)
        if char is None or (self._current_league and char.league != self._current_league):
            return None
        return name

    # --- Prioritätenlisten in Tabelle und Item-Feld (§4.69) --------------- #

    def _rater(self, name: str | None):
        """Womit die Items an den Listen dieses Charakters gemessen werden,
        ``None`` ohne Listen. Nur identifizierte Magic- und Rare-Teile:
        Uniques sucht man gezielt (§4.68)."""
        level = self._level_of(name) if name else 0
        listen = self._priorities_for(name) if level else None
        if listen is None or listen.is_empty():
            return None
        wissen = self._mod_knowledge

        def messen(item: Item) -> priority_score.Rating | None:
            if not item.identified or item.frameType not in (1, 2):
                return None
            return priority_score.rate(item, listen, level, wissen)
        return messen

    def _rater_for_view(self):
        return self._rater(self._measuring_character())

    def _rating_for(self, item: Item, owner: str | None) -> priority_score.Rating | None:
        messen = self._rater(owner or self._measuring_character())
        return messen(item) if messen else None

    def _refresh_priority_views(self) -> None:
        """Spalte und Item-Feld neu messen — Listen, Level, angepinnter
        Charakter oder die Mod-Datenbank haben sich geändert."""
        self.table_model.refresh_ratings()
        self._show_priority_column()
        self._refresh_detail()

    def _refresh_detail(self) -> None:
        """Das Item-Feld mit dem gerade gezeigten Item neu aufbauen."""
        item = self.detail.current_item()
        if item is not None:
            self._show_in_detail(item)
            self._refresh_comparison()

    def _show_in_detail(self, item: Item) -> None:
        self.detail.show_item(item, self.table_model.pixmap_for(item),
                              self._mod_mark_for(item), self._mod_tail_for(item),
                              self.table_model.price_text_for(item),
                              dust=self._dust_text(item),
                              legacy=self._legacy_of(item))

    def _on_priorities_changed(self, name: str, listen: dict[str, slot_priorities.SlotPriorities],
                               konto: str | None) -> None:
        self._save_slot_priorities(listen, konto)
        if listen is self._slot_priorities:
            self._rejudge_good_finds(name)
            self._refresh_priority_views()

    def _edit_priority(self, name: str, slot: str, key: str, category: str) -> None:
        """Rechtsklick auf eine Mod-Zeile → Ziel eintragen oder ändern."""
        wuensche = self._priorities_for(name).wishes(slot)
        index = next((i for i, w in enumerate(wuensche) if w.stat == key), None)
        dialog = WishDialog(slot, self._level_of(name), self._mod_knowledge, category,
                            slot_priorities.Wish(key) if index is None else wuensche[index],
                            frozenset(w.stat for w in wuensche), parent=self,
                            adding=index is None)
        if dialog.exec() != dialog.DialogCode.Accepted or dialog.result_wish is None:
            return
        if index is None:
            wuensche.append(dialog.result_wish)
        else:
            wuensche[index] = dialog.result_wish
        self._after_priority_edit(name, slot, dialog.result_wish.text)

    def _remove_priority(self, name: str, slot: str, key: str) -> None:
        wuensche = self._priorities_for(name).wishes(slot)
        wuensche[:] = [w for w in wuensche if w.stat != key]
        self._after_priority_edit(name, slot, f"{slot_priorities.stat(key).label} removed")

    def _after_priority_edit(self, name: str, slot: str, was: str) -> None:
        self._on_priorities_changed(name, self._slot_priorities, self._slot_priorities_account)
        dialog = getattr(self, "_paperdoll_dialog", None)
        if dialog is not None and dialog.priority_grid is not None:
            dialog.priority_grid.refresh()
        self._on_status(f"{slot_priorities.SLOTS[slot]} priorities for {name}: {was}")

    def _fill_priority_menu(self, menu: QMenu, name: str, item: Item, identity: str) -> None:
        """Die Einträge "Add Life to Ring priorities…"."""
        slot = priority_score.slot_of(item)
        wuensche = self._priorities_for(name).wishes(slot)
        titel = slot_priorities.SLOTS[slot]
        kategorie = item_category(item) or ""
        for s in slot_priorities.stats_for(identity, slot, self._mod_knowledge):
            schon = next((w for w in wuensche if w.stat == s.key), None)
            text = (f"Add {s.label} to {titel} priorities…" if schon is None
                    else f"Change “{schon.text}” in {titel} priorities…")
            menu.addAction(text.replace("&", "&&")).triggered.connect(
                lambda _=False, k=s.key: self._edit_priority(name, slot, k, kategorie))
            if schon is not None:
                menu.addAction(f"Remove {s.label} from {titel} priorities".replace("&", "&&")) \
                    .triggered.connect(lambda _=False, k=s.key:
                                       self._remove_priority(name, slot, k))

    def _comparison_texts(self, item: Item) -> tuple[str, str]:
        """Zeile und Tooltip "gegen das angelegte Teil" (§4.68) — leer,
        wenn es nichts zu vergleichen gibt.

        Gegen wen: wie beim Rechtsklick auf eine Mod-Zeile den gezeigten
        Charakter, sonst den angepinnten; der nur, wenn er in der Liga der
        gezeigten Truhe spielt (ein Standard-Teil kommt nicht nach Covens).
        Nur Magic und Rare (Peter: Uniques kauft man oder weiß, wonach man
        sucht) — ``item_compare`` lässt sie auch als Gegner weg."""
        if self._mod_knowledge is None or not item.identified or item.frameType not in (1, 2):
            return "", ""
        name = self._measuring_character()
        if not name:
            return "", ""
        ausruestung = self._character_items.get(name)
        level = self._level_of(name)
        if not ausruestung or not level:
            return "", ""
        vergleich = item_compare.compare(item, ausruestung, level, self._mod_knowledge,
                                         self._wishes_for(name, ausruestung),
                                         self._priorities_for(name))
        if vergleich is None:
            return "", ""
        return (item_compare.summary(vergleich),
                item_compare.details(vergleich, name, level))

    def _rejudge_good_finds(self, name: str) -> None:
        """Die schon markierten Funde nach der neuen Liste neu bewerten —
        was nicht mehr zählt, verliert die Farbe. Nicht markierte Items
        bleiben unbewertet: Sie lagen schon im Inventar, ein Fund ist,
        was frisch hineinkommt."""
        gefunden = self._good_finds.get(name)
        level = self._level_of(name)
        if not gefunden or self._mod_knowledge is None or not level:
            return
        wuensche = self._wishes_for(name)
        listen = self._priorities_for(name)
        nach_kennung = {item.id: item for item in self._character_items.get(name, []) if item.id}
        for kennung in list(gefunden):
            item = nach_kennung.get(kennung)
            urteil = (good_finds.evaluate(item, level, self._mod_knowledge, wuensche, listen)
                      if item is not None else good_finds.Verdict())
            if urteil.worth == good_finds.NOTHING:
                del gefunden[kennung]
            else:
                gefunden[kennung] = urteil
        if name == self._current_character_name:
            self.table_model.set_find_worth({i: v.worth for i, v in gefunden.items()})

    def _announce_good_find(self, funde: list[tuple[Item, good_finds.Verdict]]) -> None:
        """Den besten neuen Fund melden — Statusleiste, beim sehr guten
        dazu der Orgelbass (§4.66). Bei Gleichstand der erste."""
        if not funde:
            return
        item, urteil = max(funde, key=lambda f: f[1].worth)
        stern = "★★" if urteil.worth >= good_finds.GREAT else "★"
        titel = " ".join(t for t in (item.name, item.typeLine) if t)
        self._on_status(f"{stern} Good find: {titel} — {'; '.join(urteil.reasons)}")
        if urteil.worth >= good_finds.GREAT:
            good_find_sound.play()

    # --- Gute Funde über dem Spiel (§4.66.1, §good_find_overlay) ---------- #

    _COPIED_MODS_KEY = "item_window/copied_mods"

    def _load_copied_mods_enabled(self) -> bool:
        return str(self._settings().value(self._COPIED_MODS_KEY, "false")).lower() in ("true", "1")

    def _save_copied_mods_enabled(self, enabled: bool) -> None:
        self._settings().setValue(self._COPIED_MODS_KEY, "true" if enabled else "false")

    _FIND_OVERLAY_KEY = "good_finds/overlay"

    def _load_find_overlay_enabled(self) -> bool:
        """An, bis man es abschaltet: Peter wollte es so ("ja, bau es ein")."""
        return str(self._settings().value(self._FIND_OVERLAY_KEY, "true")).lower() in ("true", "1")

    def _save_find_overlay_enabled(self, enabled: bool) -> None:
        self._settings().setValue(self._FIND_OVERLAY_KEY, "true" if enabled else "false")
        if not enabled and self._find_overlay is not None:
            self._find_overlay.hide()

    def _show_good_find_overlay(self, name: str,
                                funde: list[tuple[Item, good_finds.Verdict]]) -> None:
        """Die neuen Funde nebeneinander über dem Spiel — nur, wenn es läuft:
        Ohne Spielfenster (Abruf von Hand, Spiel zu) reicht die
        Statusleiste, und ein Fenster mitten auf dem Desktop stünde im Weg."""
        if not funde or not self._load_find_overlay_enabled():
            return
        spiel = kills_reminder.game_window_rect()
        if spiel is None:
            return
        bildschirm = kills_reminder.target_screen(self.screen())
        markierung = self._mod_mark_for
        if self._find_overlay is None:
            self._find_overlay = good_find_overlay.GoodFindOverlay()
        self._find_overlay.show_finds(
            name,
            [good_find_overlay.Find(item, urteil, self.table_model.pixmap_for(item),
                                    markierung(item, name), self._mod_tail_for(item))
             for item, urteil in funde],
            spiel, bildschirm.availableGeometry() if bildschirm is not None else None)
        # Fehlende Bilder anfordern; ``_on_icon`` setzt sie nachträglich ein.
        for url in self._find_overlay.missing_icons():
            self.worker.submit(FetchIconJob(url))

    def _hide_good_find_overlay(self) -> None:
        if self._find_overlay is not None:
            self._find_overlay.hide()

    def _focus_search_field(self) -> None:
        """Strg+F (§Suchfeld). Der vorhandene Text wird MARKIERT, nicht
        gelöscht: Ein zweites Strg+F überschreibt damit die alte Suche
        durch bloßes Tippen, lässt sie aber stehen, wenn man doch nur
        etwas anhängen will."""
        self._filter_edit.setFocus()
        self._filter_edit.selectAll()

    # --- Angepinnter Charakter fürs Leveling-Feld (§4.65) ---------------- #
    # Peter, 2026-12-12: "Wir könnten einen Character 'anpinnen' welcher
    # dann beobachtet wird und für das Feld rechts unten zählt. Dann kann
    # ich theoretisch auch andere Fächer und Charactere anwählen, ohne
    # dass die Fixierung auf diesen Character verloren geht."

    _PIN_CHARACTER_KEY = "leveling/pinned_character"
    _PIN_ACCOUNT_KEY = "leveling/pinned_account"

    def _leveling_target(self) -> str | None:
        """Wen das Leveling-Feld zeigt: den angepinnten Charakter, sonst
        den gerade angezeigten."""
        return self._pinned_character or self._current_character_name

    def _refresh_leveling_panel(self) -> None:
        ziel = self._leveling_target()
        if ziel is None:
            self.leveling.clear()
            return
        self._show_leveling(ziel, self._character_items.get(ziel))

    def _load_pinned_character(self) -> None:
        """Die Fixierung aus ``ui-settings.ini`` — nur, wenn sie zum
        aktiven Konto gehört: Ein Charaktername des einen Kontos hat im
        anderen nichts zu suchen."""
        einstellungen = self._settings()
        name = str(einstellungen.value(self._PIN_CHARACTER_KEY, "") or "")
        konto = str(einstellungen.value(self._PIN_ACCOUNT_KEY, "") or "")
        self._pinned_character = name if name and konto == self._account_name else None
        self.character_list.set_pinned(self._pinned_character)
        self._refresh_leveling_panel()
        self._update_favourites()

    def _set_pinned_character(self, name: str | None) -> None:
        self._pinned_character = name or None
        einstellungen = self._settings()
        if self._pinned_character:
            einstellungen.setValue(self._PIN_CHARACTER_KEY, self._pinned_character)
            einstellungen.setValue(self._PIN_ACCOUNT_KEY, self._account_name)
        else:
            einstellungen.remove(self._PIN_CHARACTER_KEY)
            einstellungen.remove(self._PIN_ACCOUNT_KEY)
        self.character_list.set_pinned(self._pinned_character)
        self._refresh_leveling_panel()
        self._update_favourites()
        self._refresh_priority_views()
        # Gleich einmal holen: frischer Stand im Feld und die XP-Basis.
        self._fetch_pinned_character()

    def _toggle_pinned_character(self, char: Character) -> None:
        self._set_pinned_character(None if char.name == self._pinned_character
                                   else char.name)

    def _fetch_pinned_character(self) -> bool:
        """Den angepinnten Charakter abrufen, falls er nicht ohnehin die
        offene Ansicht ist (dann holt ihn schon ``_refresh_current_view``
        bzw. der Takt). Ein eigener Job-Typ ``pinned``: still wie ein
        Hintergrund-Abruf, aber KEIN Takt des Refresh-Modus — sonst
        rückte er dessen Fälligkeit und Policy (§_note_refresh_mode_
        job_done) für eine Ansicht weiter, die er gar nicht geladen hat."""
        ziel = self._pinned_character
        if self._read_only or not ziel or ziel == self._current_character_name:
            return False
        self.worker.submit(FetchCharacterItemsJob(ziel, pinned=True))
        return True

    def _shown_watch(self, name: str) -> _XpWatch:
        """Was das Leveling-Feld zeigt: die laufende Beobachtung oder, solange
        in dieser Sitzung nichts abgerufen ist, der letzte bekannte Stand mit
        dem Verlauf aus der Datei. Peter, 2026-12-27, ohne Anmeldung:
        "Solange keine Exp dastehen, sieht der Leveling-Bereich unfertig aus."
        Nur zum Zeigen, nie nach ``_xp_watch``: Als Basis gäbe er falsche
        Raten (§_XpWatch)."""
        watch = self._xp_watch.get(name)
        if watch is not None:
            return watch
        char = next((c for c in self._all_characters if c.name == name), None)
        xp = int(getattr(char, "experience", None) or 0)
        return _XpWatch(since=time.monotonic(), since_experience=xp, current_experience=xp,
                        level=self._level_of(name), history=self._history_from_disk(name))

    def _show_leveling(self, name: str, items: list[Item] | None = None) -> None:
        """Dieselben Zahlen wie in der Statuszeile, nur größer und
        dauerhaft (§4.39), dazu der Verlauf als Graph (§4.40).

        Das Zeitfenster des Graphen wandert damit bei jedem Refresh
        weiter — ein eigener Timer wäre Aufwand für nichts: Solange ein
        Charakter offen ist, läuft ohnehin alle paar Sekunden ein
        Abruf."""
        watch = self._shown_watch(name)
        rate = self._xp_per_hour(name)
        # Todes-Zeitpunkte für den Graphen von der Wanduhr (Client.txt) auf
        # dessen Uhr (time.monotonic()) umrechnen — beide "jetzt" direkt
        # nacheinander gelesen, der Versatz ist vernachlässigbar.
        tode = self._recent_deaths(name)
        now_mono, now_wall = time.monotonic(), time.time()
        self.leveling.show_character(
            name,
            level=watch.level,
            experience=watch.current_experience,
            rate_text=self._format_xp_rate(rate) if rate is not None else None,
            age_note=self._xp_rate_age_note(name),
            points=watch.history,
            now=now_mono,
            gems=gem_progress_of(items or []),
            recent_deaths=len(tode) if self._zone_watcher is not None else None,
            death_marks=[now_mono - (now_wall - zeit.timestamp()) for zeit in tode],
            next_level=self._next_level_text(watch, now_mono),
            outages=self._outage_phases(now_mono),
            measuring=self._logged_in)
        # Fürs "Needs character level" im Gem-Block (§4.63): das Level
        # auch ohne Erfahrungs-Beobachtung — live aus der Client.txt oder
        # vom letzten Abruf (§_level_of).
        self.leveling.set_gem_character_level(self._level_of(name))
        self.leveling.set_pinned(name == self._pinned_character, name)

    def _pace_zone(self) -> tuple[str, str, int] | None:
        """Die Zone, nach der sich die Hochrechnung richtet: die, in der
        der Charakter steht — oder, im Hideout oder in der Stadt, die
        letzte Kampfzone davor. Wer zwischen zwei Aqueducts verkauft,
        meint den Aqueduct."""
        for stay in reversed(self._zone_stays):
            if not stay.resting and stay.area_id:
                return stay.name, stay.area_id, stay.level
        return None

    def _next_level_text(self, watch: _XpWatch,
                         now: float) -> tuple[str, str] | None:
        """``("⏱ Level 80 in ~2 h 34 min", Erklärung)`` — oder ``None``,
        wenn es nichts Belastbares hochzurechnen gibt.

        Kurz, weil die Textspalte des Panels schmal ist (rechts daneben
        steht die Währungsliste): Eine lange Zeile bräche um und drückte
        den Graphen zusammen. Welche Rate dahintersteckt, steht im
        Tooltip."""
        if not watch.level or not watch.current_experience:
            return None
        tempo = pace_for_next_level(watch.history, now, self._pace_zone())
        if tempo is None:
            return None
        rate, zone = tempo
        sekunden = time_to_next_level(watch.level, watch.current_experience, rate)
        if sekunden is None:
            return None
        quelle = (f"your pace in {zone} at this area level" if zone
                  else "your average pace (the stretch of the average line)")
        return (f"⏱ Level {watch.level + 1} in ~{self._format_duration(sekunden)}",
                f"Projected from {quelle}: {self._format_xp_rate(rate)}.\n"
                "Holds only as long as you keep playing like that.")

    @staticmethod
    def _format_duration(sekunden: float) -> str:
        """"2 h 34 min", "48 min", "> 99 h" — für eine Hochrechnung reicht
        die Minute; Sekunden täuschten eine Genauigkeit vor, die eine
        geschätzte Rate nicht hat."""
        minuten = round(sekunden / 60)
        if minuten < 60:
            return f"{max(minuten, 1)} min"
        stunden, rest = divmod(minuten, 60)
        if stunden > 99:
            return "> 99 h"
        return f"{stunden} h {rest} min" if rest else f"{stunden} h"

    def _recent_deaths(self, name: str) -> list[datetime]:
        """Die Tode eines Charakters der letzten 24 h — rollierendes
        Fenster statt Kalendertag (Peter, 2026-09-14: wer über
        Mitternacht spielt, will keinen Reset mittendrin). Beim Anzeigen
        gefiltert statt beim Sammeln: Alte Einträge fallen von selbst
        heraus, ohne dass irgendwo aufgeräumt werden muss."""
        grenze = datetime.now() - self.DEATH_WINDOW
        return [zeit for zeit in self._deaths.get(name, ())
                if zeit >= grenze]

    # --- /kills: Erinnerung und Mitschrift (§kills_log, §kills_reminder) -- #

    _KILLS_REMINDER_KEY = "kills/reminder"

    def _load_kills_reminder_enabled(self) -> bool:
        """Standardmäßig aus — siehe Settings-Reiter "Zone Refresh"."""
        return str(self._settings().value(self._KILLS_REMINDER_KEY, "")).lower() in ("true", "1")

    def _save_kills_reminder_enabled(self, enabled: bool) -> None:
        self._settings().setValue(self._KILLS_REMINDER_KEY, "true" if enabled else "false")
        if not enabled and getattr(self, "_kills_popup", None) is not None:
            self._kills_popup.hide()

    def _maybe_remind_kills(self, zone_name: str) -> None:
        """Beim Betreten einer NEUEN Kampfzone: die Zone vormerken und, wenn
        eingeschaltet, an ``/kills`` erinnern.

        "Neu" heißt: anderer Seed als die letzte Kampfzone. Wer per Portal
        in dieselbe Map zurückkehrt, bekommt keinen zweiten Gong — der Seed
        bleibt dabei gleich, die Instanz-Kennung nicht (FALLSTRICKE #90).
        Vorgemerkt wird auch bei ausgeschalteter Erinnerung: Liest jemand
        von sich aus ab, sollen die Zonen dazwischen trotzdem stimmen.

        **Speedruns** (§zone_catalog.series_of): Am Startpunkt einer Serie
        — Aspirants' Plaza, Basis des Bergwerks — gongt es einmal, mit dem
        Häkchen "Speedrun". Ist es gesetzt, bleibt es in den Kammern bzw.
        Knoten still, und erst die erste Kampfzone außerhalb der Serie
        gongt wieder. Die Ablesungen davor und danach verteilt der
        Katalog auf die Runs (§zone_catalog._attribute_series). Das Blood
        Aqueduct hat keinen Startpunkt: Dort trägt das Fenster der ersten
        Instanz das Häkchen, ohne Häkchen das jeder weiteren."""
        beobachter = self._zone_watcher
        if beobachter is None:
            return
        area_id, level = beobachter.last_area_id, beobachter.last_area_level
        serie = zone_catalog.series_of(area_id, level)
        if zone_catalog.is_series_start(area_id, level):
            self._remind_kills_at_series_start(zone_name, serie)
            return
        if is_rest_area(area_id, level):
            return
        seed = beobachter.last_area_seed
        if seed and seed == getattr(self, "_kills_last_seed", ""):
            return
        self._kills_last_seed = seed
        self._kills_zones.append(zone_name)
        vorige_serie = getattr(self, "_kills_series", None)
        self._kills_series = serie
        if (serie is not None and serie == vorige_serie
                and self._speedrun_on(serie)):
            return
        if not self._kills_reminder_wanted(serie):
            return
        kills_reminder.play_gong()
        self._kills_reminder_popup().pop(zone_name, kills_reminder.target_screen(self.screen()),
                                         go=self._go_on, **self._aqueduct_tick(serie))
        self._maybe_pop_go_button(area_id)

    def _aqueduct_tick(self, serie: str | None) -> dict:
        """Das Häkchen "Speedrun" für ``pop``, nur im Blood Aqueduct: Lab und
        Delve haben es am Startpunkt, in Kammern und Knoten fehlt es."""
        if serie != zone_catalog.AQUEDUCT:
            return {}
        return {"series": serie, "speedrun": self._speedrun_on(serie)}

    def _kills_reminder_wanted(self, serie: str | None) -> bool:
        """Eingeschaltet, und kein Modul zählt hier schon selbst. Peter,
        2026-12-20: "Benötigen wir unser Kills-Fenster eigentlich noch beim
        Betreten von der Mine?" Mit dem Ring von Delve nicht: Er schickt
        ``/kills`` am Anfang und Ende jedes Knotens, in der Basis davor
        stirbt nichts."""
        if serie is not None and any(extras.tell("counts_kills", serie)):
            return False
        return self._load_kills_reminder_enabled()

    def _kills_reminder_popup(self):
        if getattr(self, "_kills_popup", None) is None:
            self._kills_popup = kills_reminder.KillsReminder()
            self._kills_popup.speedrun_toggled.connect(self._on_speedrun_toggled)
            self._kills_popup.go_toggled.connect(self._set_go_on)
        return self._kills_popup

    # --- GO-Knopf (§go_button) ------------------------------------------ #

    # Wer jemals in den Karui Shores war, hat die Kampagne hinter sich
    # (Peter, 2026-12-21). Je Konto: {Konto: [Charaktere]}.
    _CAMPAIGN_DONE_KEY = "kills/campaign_done"

    def _campaign_done_all(self) -> dict:
        try:
            roh = json.loads(str(self._settings().value(self._CAMPAIGN_DONE_KEY, "") or "{}"))
        except ValueError:
            return {}
        return roh if isinstance(roh, dict) else {}

    def _campaign_done(self) -> set[str]:
        namen = self._campaign_done_all().get(self._account_name or "", [])
        return {n for n in namen if isinstance(n, str)} if isinstance(namen, list) else set()

    def _note_campaign_done(self, area_id: str) -> None:
        """Betritt der verfolgte Charakter (angepinnt, sonst angezeigt) die
        Karui Shores, ist seine Kampagne durch. Die Client.txt nennt bei
        einem Zonenwechsel keinen Namen — deshalb der, den PoE-VIEW2 gerade
        verfolgt."""
        ziel = self._leveling_target()
        if area_id != go_button.KARUI_SHORES or not ziel or ziel in self._campaign_done():
            return
        alle = self._campaign_done_all()
        alle[self._account_name or ""] = sorted(self._campaign_done() | {ziel})
        self._settings().setValue(self._CAMPAIGN_DONE_KEY, json.dumps(alle))
        log.info("Kampagne abgeschlossen (Karui Shores): %s", ziel)

    _GO_KEY = "kills/go"

    def _load_go_on(self) -> bool:
        """Ab Werk aus. Anfangs galt das Häkchen je Sitzung ("eine bewusste
        Entscheidung der jeweiligen Session"); nach einem Neustart fehlte es
        dann, und die Taste tat ohne Hinweis nichts. Peter, 2026-12-28:
        "doch besser, sich den Zustand des Go-Häkchens zu merken"."""
        return str(self._settings().value(self._GO_KEY, "")).lower() in ("true", "1")

    def _set_go_on(self, an: bool) -> None:
        """Gilt ab dem nächsten Gong und über das Programmende hinaus. Die
        Taste für Karten (§map_key) hängt an derselben Entscheidung."""
        self._go_on = an
        self._settings().setValue(self._GO_KEY, "true" if an else "false")
        self._map_key.start(self._load_map_key() if an else "")
        if not an and self._go_button is not None:
            self._go_button.vanish()

    def _maybe_pop_go_button(self, area_id: str) -> None:
        """Mit dem roten Gong-Fenster, wenn eingeschaltet,
        das Spiel läuft und die Zone passt (§go_button.wanted)."""
        if not self._go_on or kills_reminder.game_window_rect() is None:
            return
        ziel = self._leveling_target()
        if not go_button.wanted(area_id, bool(ziel) and ziel in self._campaign_done()):
            return
        self._the_go_button().pop()

    def _the_go_button(self) -> go_button.GoButton:
        if self._go_button is None:
            self._go_button = go_button.GoButton(
                send_kills,
                lambda: self._kills_popup is not None and self._kills_popup.isVisible(),
                lambda grund: self._on_status(f"/kills not sent: {grund}"),
                self._go_ready, pass_mouse)
        return self._go_button

    # --- Taste für Karten (§map_key) ------------------------------------- #

    _MAP_KEY_KEY = "kills/map_key"

    def _load_map_key(self) -> str:
        return str(self._settings().value(self._MAP_KEY_KEY, LEFT_OF_ONE))

    def _save_map_key(self, key: str) -> None:
        self._settings().setValue(self._MAP_KEY_KEY, key)

    def _map_key_wanted(self) -> bool:
        """In einer Karte, bis dort beides gelesen ist (Peter, 2026-12-28):
        "wenn die Kills und die Mods bereits erfolgreich gelesen wurden
        könnten wir das Feature für die Map deaktivieren". Danach sieht das
        Spiel die Taste wieder. Ohne Seed ist die Karte nicht von der
        nächsten zu unterscheiden, dann bleibt sie an."""
        beobachter = self._zone_watcher
        if (beobachter is None
                or zone_catalog.categorise(beobachter.last_area_id) != zone_catalog.MAP):
            return False
        karte = (beobachter.last_area_id, beobachter.last_area_seed)
        return not karte[1] or not karte == self._map_with_kills == self._map_with_mods

    def _on_map_key(self) -> None:
        self._the_go_button().key_pressed()

    def _go_ready(self) -> bool:
        """Vor ``/kills`` die Karten-Mods lesen (§map_mods): ein Klick, ein
        Bild. ``False`` nur, wenn in einer Karte keine zu sehen sind — dann
        fragt der Knopf nach. Vor dem Senden, weil der Befehl den Chat
        öffnet. Ein Fehler darf ``/kills`` nicht verhindern."""
        beobachter = self._zone_watcher
        if (beobachter is None or not text_recognition.available()
                or zone_catalog.categorise(beobachter.last_area_id) != zone_catalog.MAP
                or not game_is_foreground()):
            return True
        hoehen: list[int] = []

        def teil(breite: int, hoehe: int):
            hoehen.append(hoehe)
            return map_mods.area(breite, hoehe)

        try:
            bild = grab_game_window(teil)
            if bild is None:
                return True
            mods = map_mods.read(bild, hoehen[0])
        except Exception:  # noqa: BLE001 — siehe Docstring
            log.exception("Karten-Mods: Lesen fehlgeschlagen")
            return True
        if not mods:
            return False
        # Der Stand VON JETZT: Bis gespeichert ist, kann die Zone gewechselt
        # haben. Gespeichert wird erst nach dem Klick, die Liga steht im Log.
        karte = map_mods.Reading(
            datetime.now().isoformat(timespec="seconds"), beobachter.last_area_id,
            self._last_zone_name or "", beobachter.last_area_level or 0,
            beobachter.last_area_seed, "", mods)
        QTimer.singleShot(300, lambda: self._keep_map_mods(karte))
        return True

    def _keep_map_mods(self, karte: map_mods.Reading) -> None:
        try:
            if self._client_log_path is not None:
                karte.league = self._league_lookup(self._client_log_path)(
                    datetime.fromisoformat(karte.at)) or ""
            if map_mods.remember(map_mods.path(self._account_name or ""), karte):
                self._map_with_mods = (karte.area_id, karte.seed)
                zahl = len(karte.mods)
                log.info("Karten-Mods gelesen: %s, %d Zeilen", karte.zone, zahl)
                self._on_status(f"Map mods read: {zahl} {'line' if zahl == 1 else 'lines'} "
                                f"for {karte.zone}")
                if game_is_foreground():
                    if self._map_note is None:
                        self._map_note = MapNote()
                    self._map_note.pop(zahl)
        except Exception:  # noqa: BLE001 — eine Zugabe, nie ein Hindernis
            log.exception("Karten-Mods: Speichern fehlgeschlagen")

    def _on_speedrun_toggled(self, serie: str, an: bool) -> None:
        if getattr(self, "_kills_speedrun", None) is None:
            self._kills_speedrun = {}
        self._kills_speedrun[serie] = an

    def _speedrun_on(self, serie: str) -> bool:
        """Vorbelegt mit "an" — dafür war das Ganze gedacht."""
        return (getattr(self, "_kills_speedrun", None) or {}).get(serie, True)

    def _remind_kills_at_series_start(self, zone_name: str, serie: str) -> None:
        """Einmal je Serie: Wer zwischen zwei Lab-Runs übers Hideout zurück
        in die Plaza kommt oder zum Verkaufen in die Basis, bleibt in
        derselben Serie und hört keinen zweiten Gong."""
        if getattr(self, "_kills_series", None) == serie:
            return
        self._kills_series = serie
        if not self._kills_reminder_wanted(serie):
            return
        kills_reminder.play_gong()
        self._kills_reminder_popup().pop(zone_name, kills_reminder.target_screen(self.screen()),
                                         series=serie,
                                         speedrun=self._speedrun_on(serie),
                                         go=self._go_on)
        beobachter = self._zone_watcher
        self._maybe_pop_go_button(beobachter.last_area_id if beobachter is not None else "")

    def _remind_kills_at_start(self, log_path: Path) -> None:
        """Steht der Charakter beim Programmstart schon in einer Kampfzone:
        dieselbe Erinnerung, aber gelb und nach drei Sekunden weg.

        Peter, 2026-10-04: "Hab gerade das Tool gestartet, aber erst als
        ich in die Map gegangen bin. Wir sollten das so machen, dass dann
        überprüft wird, ob ich schon in einer Map bin, der Gong und das
        Fenster dann trotzdem aufpoppt, aber der Rahmen des Fensters gelb
        ist und nach 3 Sekunden automatisch verschwindet."

        "Schon in einer Map" heißt: Der letzte Aufenthalt der Client.txt
        ist noch offen, liegt in einer Kampfzone, ist höchstens eine Stunde
        alt (länger gilt auch sonst als Pause, §zone_catalog.MAX_DWELL_S)
        und das Spiel läuft — ohne Spielfenster ist der letzte Eintrag nur
        der Stand vom letzten Spielen. Der Seed wird vorgemerkt wie bei
        einem echten Zonenwechsel: Ein Portal zurück in dieselbe Map gongt
        nicht noch einmal, und ein späterer Wechsel der Einstellungen (der
        den Beobachter neu aufsetzt) auch nicht."""
        grenze = datetime.now() - timedelta(seconds=zone_catalog.MAX_DWELL_S)
        aufenthalte = zone_stays(log_path, grenze)
        if not aufenthalte:
            return
        letzter = aufenthalte[-1]
        # ``zone_stays`` liefert auch den Aufenthalt, der vor ``grenze``
        # begann und noch lief — das Alter deshalb eigens prüfen.
        if letzter.left is not None or not letzter.area_id or letzter.entered < grenze:
            return
        # Start in der Plaza bzw. der Basis des Bergwerks: Das ist eine
        # Ruhezone, aber der Startpunkt einer Serie — dieselbe Erinnerung
        # mit Häkchen wie beim Betreten (rot, nicht gelb: dort kämpft man
        # nicht). Vorher kam erst in der ersten Kammer ein Gong, ohne
        # Häkchen, und der Run fehlte in "Labyrinth runs" (Code-Prüfung
        # 2026-12-19).
        if zone_catalog.is_series_start(letzter.area_id, letzter.level):
            if kills_reminder.game_window_rect() is not None:
                self._remind_kills_at_series_start(
                    letzter.name, zone_catalog.series_of(letzter.area_id, letzter.level))
            return
        if letzter.resting:
            return
        if letzter.seed and letzter.seed == getattr(self, "_kills_last_seed", ""):
            return
        if kills_reminder.game_window_rect() is None:
            return
        self._kills_last_seed = letzter.seed
        self._kills_zones.append(letzter.name)
        self._kills_series = zone_catalog.series_of(letzter.area_id, letzter.level)
        if not self._kills_reminder_wanted(self._kills_series):
            return
        kills_reminder.play_gong()
        self._kills_reminder_popup().pop(letzter.name,
                                         kills_reminder.target_screen(self.screen()),
                                         late=True, **self._aqueduct_tick(self._kills_series))

    def _league_lookup_now(self) -> Callable[[datetime], str]:
        """Für Module: wie bei der Zonen-Tabelle; 50 ms auf Peters Log."""
        pfad = self._client_log_path
        return self._league_lookup(pfad) if pfad is not None else (lambda zeit: "")

    def _level_lookup_now(self) -> Callable[[datetime], int]:
        """Das Level aus den Aufstiegen der Client.txt, für den Charakter,
        der gerade spielte (dieselben Marken wie beim Liga-Filter)."""
        pfad = self._client_log_path
        if pfad is None:
            return lambda zeit: 0
        marken = sorted(league_log.load_sessions() + league_log.marks_from_log(pfad))
        return league_log.level_timeline(league_log.level_ups_from_log(pfad),
                                         lambda zeit: league_log.character_at(zeit, marken))

    def _active_character_name(self) -> str:
        """Wie ``_active_character_level``: der Charakter mit der jüngsten
        Veröffentlichung, sonst der gerade angezeigte."""
        watches = [(name, w) for name, w in self._xp_watch.items() if w.level]
        if watches:
            return max(watches, key=lambda nw: nw[1].last_snapshot_at)[0]
        return self._current_character_name or ""

    def _on_kills_reported(self, total: int, at: datetime) -> None:
        """Eine Ablesung aus der Client.txt: Fenster zu, Zeile in die
        Mitschrift, Unterschied in die Statusleiste.

        Welche Zonen der Unterschied abdeckt: alle vorgemerkten, AUSSER der
        gerade betretenen, wenn man in ihr abliest — wer der Erinnerung
        folgt, steht am Anfang der neuen Map, und deren Kills gehören zur
        nächsten Zeile. Liest man im Hideout ab, deckt die Zeile alles."""
        if getattr(self, "_kills_popup", None) is not None:
            self._kills_popup.hide()
        extras.tell("kills_reported", self._extra_context(), total, at)
        beobachter = self._zone_watcher
        aktuell = self._last_zone_name or ""
        if beobachter is not None:
            self._map_with_kills = (beobachter.last_area_id, beobachter.last_area_seed)
        in_kampfzone = beobachter is not None and not is_rest_area(
            beobachter.last_area_id, beobachter.last_area_level)
        if in_kampfzone and self._kills_zones and self._kills_zones[-1] == aktuell:
            abgedeckt, rest = self._kills_zones[:-1], self._kills_zones[-1:]
        else:
            abgedeckt, rest = list(self._kills_zones), []
        vorher = self._kills_last_reading
        seit = total - vorher[0] if vorher is not None else None
        sekunden = (at - vorher[1]).total_seconds() if vorher is not None else None
        kills_log.append(kills_log.Reading(
            at=at, character=self._active_character_name(), total=total,
            since_last=seit, seconds=sekunden, zones=abgedeckt,
            current_zone=aktuell,
            area_level=beobachter.last_area_level if beobachter is not None else 0))
        self._kills_last_reading = (total, at)
        self._kills_zones = rest
        zahl = f"{total:,}".replace(",", " ")
        if seit is None:
            self._on_status(f"/kills: {zahl} — first reading this session")
        else:
            wo = f" in {', '.join(abgedeckt)}" if abgedeckt else ""
            unterschied = f"{seit:+,}".replace(",", " ")
            self._on_status(f"/kills: {zahl} — {unterschied} since the last reading{wo}")

    def _on_death_seen(self, name: str, at: datetime) -> None:
        """Ein Tod aus der Client.txt (§ZoneWatcher.death_seen). In einer
        Gruppe kommen hier auch fremde Namen an — die stören nicht, die
        Anzeige fragt ohnehin nur nach dem gerade gezeigten Charakter."""
        self._deaths.setdefault(name, []).append(at)
        if name == self._leveling_target():
            # Sofort nachziehen statt auf den nächsten Charakter-Refresh zu
            # warten — die zwischengespeicherte Ausrüstung hält die
            # Gem-Balken dabei stabil.
            self._show_leveling(name, self._character_items.get(name))

    def _xp_rate_age_note(self, name: str) -> str:
        """" (2m ago)" hinter der XP-Rate — leer, solange die Zahl frisch
        ist. Die Grenze liegt bei einer Minute, weil GGG die Erfahrung
        ohnehin nur alle paar Minuten veröffentlicht (§4.35): Alles
        darunter ist so aktuell, wie es überhaupt sein kann, und ein
        Hinweis darauf wäre nur Lärm."""
        age = self._xp_rate_age_s(name)
        if age is None or age < 60:
            return ""
        # Abgerundet, nicht gerundet: "10m ago" bei zehneinhalb Minuten ist
        # eine Untergrenze und damit immer wahr. Gerundet hinge die Anzeige
        # bei genau x,5 Minuten außerdem an Pythons kaufmännischer Rundung
        # (``round(10.5) == 10``), was niemand erwartet.
        return f" ({int(age // 60)}m ago)"

    def _on_icon(self, url: str, data: bytes) -> None:
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            return
        self.table_model.set_icon(url, pixmap)
        self.history_model.set_icon(url, pixmap)
        if self._find_overlay is not None and self._find_overlay.isVisible():
            self._find_overlay.set_icon(url, pixmap)
        if self._pending_card_art and self._pending_card_art[0] == url:
            _, dialog = self._pending_card_art
            self._pending_card_art = None
            dialog.set_icon_pixmap(pixmap)

    def _on_row_selected(self, current, _previous) -> None:
        source_idx = self.proxy.mapToSource(current)
        item = self.table_model.item_at(source_idx.row())
        if item:
            self._show_in_detail(item)
            self.detail.set_comparison(*self._comparison_texts(item))
        # Herkunfts-Fach im Baum hervorheben (v. a. bei "*"
        # bzw. Aggregat-Ansichten mit mehreren Quell-Tabs) — highlight_stash
        # nutzt bewusst setCurrentItem statt eines Klick-Signals, damit die
        # aktuelle Such-/Aggregat-Ansicht in der Item-Tabelle nicht verändert
        # wird (kein stash_selected-Signal, siehe StashTree.highlight_stash).
        stash_id = self.table_model.stash_id_at(source_idx.row())
        if stash_id is not None:
            self.tree.highlight_stash(stash_id)

    def _on_table_row_double_clicked(self, index) -> None:
        """Doppelklick auf ein Item: vergrößerte Ansicht (ToDo.md, Peter
        2026-07-31) — dieselben Daten wie das kompakte Detail-Panel, nur
        ohne dessen Zeilen-Kürzung und mit größerem Icon."""
        source_idx = self.proxy.mapToSource(index)
        item = self.table_model.item_at(source_idx.row())
        if item is None:
            return
        self._open_item_window(item, self.table_model.pixmap_for(item))

    def _open_item_window(self, item: Item, bild: QPixmap | None) -> None:
        self._item_zoom_dialog = ItemZoomDialog(item, bild, parent=self)
        self._item_zoom_dialog.mod_menu_requested.connect(self._show_mod_menu)
        an = self._load_copied_mods_enabled()
        if copied_mods_box.fits(item) and (an or self._copied_mods.find(item) is not None):
            fuss = copied_mods_box.CopiedModsBox(item, self._copied_mods, an, self._dust_text)
            fuss.taken_over.connect(lambda: self._on_mods_taken_over(item))
            self._item_zoom_dialog.add_footer(fuss)
        self._item_zoom_dialog.show()
        if item.frameType == 6:  # Divination Card — echtes Artwork nachladen
            self._request_card_art(item, self._item_zoom_dialog)

    def _request_card_art(self, item: Item, dialog: ItemZoomDialog) -> None:
        """Ersetzt das generische (für jede Div-Card identische) Icon durch
        das echte Karten-Artwork (FALLSTRICKE #52). Cache-Treffer sind ein
        schneller, synchroner Datei-Read (wie an anderen Stellen auch),
        sonst läuft der Download wie jedes andere Icon über den Worker."""
        url = external_tools.divination_card_art_url(item)
        if url is None:
            return
        cached = icon_cache.load(url)
        if cached is not None:
            pixmap = QPixmap()
            if pixmap.loadFromData(cached):
                dialog.set_icon_pixmap(pixmap)
            return
        self._pending_card_art = (url, dialog)
        self.worker.submit(FetchIconJob(url))

    def _on_table_row_menu(self, pos) -> None:
        """Rechtsklick auf ein Item: externe Tools dazu öffnen (ToDo.md,
        Peter 2026-07-30) und CSV-Export (Peter, 2026-08-02)."""
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        # Eine bestehende Mehrfachauswahl NICHT zerstören: Rechtsklick
        # INNERHALB der Auswahl lässt sie stehen (sonst könnte man 20
        # markierte Zeilen nie exportieren — das Öffnen des Menüs hätte die
        # Auswahl gerade auf eine Zeile zusammengestrichen), Rechtsklick
        # außerhalb wählt wie gewohnt die angeklickte Zeile.
        if not self.table.selectionModel().isRowSelected(index.row()):
            self.table.selectRow(index.row())
        source_idx = self.proxy.mapToSource(index)
        item = self.table_model.item_at(source_idx.row())
        if item is None:
            return
        menu = self._build_item_tools_menu(item)
        # Direkt unter "Copy item text", vor dem Trennstrich der Nachschlagewerke.
        suche = self._search_text_action(menu, source_idx.row())
        aktionen = menu.actions()
        if len(aktionen) > 1:
            menu.insertAction(aktionen[1], suche)
        else:
            menu.addAction(suche)
        self._add_favourite_action(menu, item)
        self._add_pin_action(menu, index.column(), source_idx.row())
        self._add_export_actions(menu)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _add_favourite_action(self, menu: QMenu, item: Item) -> None:
        """Ein Item zur Stapel-Beobachtung aufnehmen oder wieder entlassen
        (§4.45). Derselbe Eintrag in beide Richtungen — beobachtet wird der
        angezeigte Name, nicht dieses eine Exemplar."""
        name = item.display_name
        if not name or name == "?":
            return
        beobachtet = name in self._favourite_names()
        text = (f"★ Stop watching \"{name}\"" if beobachtet
                else f"⭐ Watch stack size of \"{name}\"")
        # Mit angepinntem Charakter gehört die Liste zu dessen Liga.
        liga = self._favourites_league()
        if liga != self._current_league:
            text += f" in {liga}"
        action = menu.addAction(text)
        action.triggered.connect(
            lambda _=False, n=name: self._toggle_favourite(n))

    def _add_pin_action(self, menu: QMenu, col: int, source_row: int) -> None:
        """"Pin" für die angeklickte ZELLE: setzt den Spaltenfilter auf
        genau ihren Wert.

        Peter, 2026-08-05: "Wenn ich in der Item-Liste ein Item
        Rechtsklicke, würde ich gerne die Spalte und die Zeile dazu
        benutzen um einen Punkt 'Pin this...' im Rechtsklick-Menü, was
        sozusagen den Spaltenfilter auf diese Auswahl setzt, z. B. RK auf
        'MainInventory' -> Spaltenfilter wird auf 'MainInventory'
        gesetzt." Der Filter war bis dahin nur über den
        Header-Rechtsklick und Tippen erreichbar — obwohl der Wert, nach
        dem man filtern will, meistens schon unter dem Mauszeiger steht.

        Gesetzt wird ``=Wert`` (exakt), nicht der nackte Wert: "Pin"
        heißt "nur noch diese", und ohne Operator wäre es eine
        Teilstring-Suche, bei der "Ring" auch "Ring of Wisdom" mitnähme.

        Übersprungen wird die Icon-Spalte (kein Text) und der Platzhalter
        "–" (kein Wert) — auf beides lässt sich sinnvoll nicht filtern."""
        if col <= ICON_COL:
            return
        value = self.table_model.display_text(source_row, col)
        if not value or value == "–":
            return
        action = menu.addAction(f"📌 Pin {COLUMNS[col]} = \"{value}\"")
        action.triggered.connect(
            lambda _=False, c=col, v=value: self._apply_column_filter(c, f"={v}"))

    def _add_export_actions(self, menu: QMenu) -> None:
        """Export-Einträge ans Ende eines Item-Kontextmenüs. Die Anzahl steht
        im Text, damit vor dem Speichern-Dialog klar ist, was gleich in der
        Datei landet."""
        menu.addSeparator()
        selected = len(self.table.selectionModel().selectedRows())
        export_selected = menu.addAction(f"💾 Export selected items ({selected})…")
        export_selected.triggered.connect(self._export_selected_csv)
        export_visible = menu.addAction(
            f"💾 Export visible items ({self.proxy.rowCount()})…")
        export_visible.triggered.connect(self._export_csv)

    def _build_item_tools_menu(self, item: Item) -> QMenu:
        """Losgelöst von ``_on_table_row_menu``, damit Tests die
        Menü-Zusammenstellung prüfen können, ohne ``QMenu.exec()`` (blockiert
        ohne echte Nutzerinteraktion) auszulösen. Einträge kommen aus den
        konfigurierbaren ``ToolEntry``s (Settings-Dialog), es gibt keine
        fest verdrahteten und ab Werk auch keine vorbelegten — siehe
        ``external_tools``-Modul-Docstring.

        Der Kopieren-Eintrag steht fest im Menü und nicht in der
        konfigurierbaren Liste: Er öffnet keine fremde Seite, sondern legt
        Text in die Zwischenablage — die Begründung für die leere
        Vorbelegung (niemanden ungefragt kontaktieren) trifft ihn also
        nicht. Ohne aktiven Tool-Eintrag steht darunter statt eines leeren
        Popups ein deaktivierter Hinweis auf den Settings-Dialog."""
        menu = QMenu(self.table)
        menu.addAction("📋 Copy item text (for Path of Building)",
                       lambda checked=False, i=item: self._copy_item_text(i))
        menu.addSeparator()
        added = False
        for entry in self._load_tool_entries():
            if not entry.enabled or external_tools.is_favourite(entry):
                continue
            url = external_tools.build_url(entry, item, self._current_league)
            if url is None:
                # Ein Platzhalter ohne Wert, etwa {unique} bei einem Rare.
                continue
            menu.addAction(f"Open in {entry.name}".replace("&", "&&"),
                           lambda checked=False, u=url: self._open_tool_url(u))
            added = True
        if not added:
            hint = menu.addAction("No item tools configured — see Settings")
            hint.setEnabled(False)
        return menu

    def _tab_type_of(self, stash_id: str) -> str | None:
        """Fachtyp einer Tab-ID in der aktuellen Liga ("QuadStash", …) —
        für das Mini-Raster im Lage-Tooltip (``item_location``)."""
        stash = self._find_stash(self._stash_trees.get(self._current_league, []), stash_id)
        return stash.type if stash is not None else None

    def _search_text_action(self, menu: QMenu, row: int) -> QAction:
        """Menüeintrag: Suchtext für Ctrl+F im Spiel kopieren (Peter,
        2026-12-19). Ein Fach im Spiel öffnen kann kein fremdes Programm —
        dieser Weg tut es mit einem Einfügen. Die Statuszeile nennt dazu
        das Fach, in dem man suchen muss."""
        item = self.table_model.item_at(row)
        text = item_location.search_text(item)
        ort = self.table_model.place_text_at(row)

        def kopieren() -> None:
            QGuiApplication.clipboard().setText(text)
            self._status_msg.setText(f"Copied search text {text}" + (f" — {ort}" if ort else ""))

        action = QAction("🔍 Copy search text for the game (Ctrl+F)", menu)
        action.triggered.connect(kopieren)
        return action

    def _copy_item_text(self, item: Item) -> None:
        """Item im Textformat des Spiels in die Zwischenablage — das, was
        Path of Building beim Einfügen erwartet (§4.38). Wunsch von Peters
        Betatester, 2026-08-12: "Kann man eigentlich von da in den Path of
        Building rein copypasten?"

        Der Nutzen liegt bei Truhen-Items: Charaktere holt sich PoB selbst
        von GGGs Seite, an die Truhe kommt es nicht heran."""
        QGuiApplication.clipboard().setText(external_tools.item_export_text(item))
        self._status_msg.setText(f"Copied item text: {item.display_name}")

    def _on_history_row_double_clicked(self, index) -> None:
        """Doppelklick auf einen Verlaufs-Eintrag: dieselbe vergrößerte
        Ansicht wie in der Item-Tabelle (Peter, 2026-08-02: "nochmal kurz
        nachschauen, was du gerade ... verkauft hast oder gehandelt
        hast") — kein eigener Proxy, der Verlauf hat kein Filter/Sort."""
        entry = self.history_model.entry_at(index.row())
        if entry is None:
            return
        self._open_item_window(entry.item, self.history_model.pixmap_for(entry.item))

    def _on_history_row_menu(self, pos) -> None:
        """Rechtsklick auf einen Verlaufs-Eintrag: dieselben externen Tools
        wie in der Item-Tabelle (§_build_item_tools_menu)."""
        index = self.history_table.indexAt(pos)
        if not index.isValid():
            return
        entry = self.history_model.entry_at(index.row())
        if entry is None:
            return
        menu = self._build_item_tools_menu(entry.item)
        menu.exec(self.history_table.viewport().mapToGlobal(pos))

    # --- Schmales Edge-Fenster für die Nachschlage-Links (§4.78) -------- #
    _COMPACT_WINDOW_KEY = "external_tools/compact_window"
    _COMPACT_GEOMETRY_KEY = "external_tools/compact_window_geometry"
    _COMPACT_MAXIMIZED_KEY = "external_tools/compact_window_maximized"

    def _load_compact_window_enabled(self) -> bool:
        """Ab Werk AUS (Peter, 2026-12-23: "explizit über Settings
        eingestellt")."""
        wert = self._settings().value(self._COMPACT_WINDOW_KEY, "false")
        return str(wert).lower() in ("true", "1")

    def _save_compact_window_enabled(self, enabled: bool) -> None:
        self._settings().setValue(self._COMPACT_WINDOW_KEY, enabled)

    def _save_compact_window_place(self, place: compact_browser.Place) -> None:
        r = place.rect
        self._settings().setValue(self._COMPACT_GEOMETRY_KEY,
                                  f"{r.x()},{r.y()},{r.width()},{r.height()}")
        self._settings().setValue(self._COMPACT_MAXIMIZED_KEY, place.maximized)

    def _compact_window_place(self) -> compact_browser.Place:
        """Wo und wie das Fenster zuletzt stand, sonst rechts neben dem
        Hauptfenster (``compact_browser.place_beside``). Fehlt der
        Bildschirm, bleibt der Zustand: maximiert dann auf dem des
        Hauptfensters."""
        gemerkt = self._settings().value(self._COMPACT_MAXIMIZED_KEY)
        maximiert = str(gemerkt).lower() in ("true", "1")
        saved = None
        try:
            x, y, w, h = (int(v) for v in
                          str(self._settings().value(self._COMPACT_GEOMETRY_KEY, "")).split(","))
            saved = QRect(x, y, w, h)
        except ValueError:
            pass
        screens = [s.availableGeometry() for s in QGuiApplication.screens()]
        if compact_browser.usable_saved(saved, screens):
            if gemerkt is None:
                return compact_browser.split_old_place(saved, screens)
            return compact_browser.Place(saved, maximiert)
        return compact_browser.Place(
            compact_browser.place_beside(self.frameGeometry(), self.screen().availableGeometry()),
            maximiert)

    def _compact_browser_instance(self) -> compact_browser.CompactBrowser:
        if self._compact_browser is None:
            self._compact_browser = compact_browser.CompactBrowser(
                on_place=self._save_compact_window_place,
                on_failed=lambda u: QDesktopServices.openUrl(QUrl(u)))
        return self._compact_browser

    def _open_compact_addon_setup(self) -> None:
        """Knopf "Set up add-ons…" in Settings → External Tools."""
        edge = compact_browser.find_edge()
        if edge is not None:
            self._compact_browser_instance().open_setup(edge)

    # --- Schnellknöpfe der Nachschlage-Seiten (§4.79) -------------------- #
    _VISITED_HOSTS_KEY = "external_tools/visited_hosts"

    def _visited_hosts(self) -> set[str]:
        wert = str(self._settings().value(self._VISITED_HOSTS_KEY, "") or "")
        # Ältere Einträge trugen noch "www." (site_links.host_of).
        return {h.removeprefix("www.") for h in wert.split(",") if h}

    def _add_visited_host(self, url: str) -> bool:
        """True, wenn die Seite neu dazukam."""
        host = site_links.host_of(url)
        bekannt = self._visited_hosts()
        if host is None or host in bekannt:
            return False
        self._settings().setValue(self._VISITED_HOSTS_KEY, ",".join(sorted(bekannt | {host})))
        return True

    def _refresh_site_links(self) -> None:
        """Knöpfe neu aufbauen: je besuchter Seite mit aktivem Eintrag einer."""
        for aktion in self._site_link_actions:
            self._toolbar.removeAction(aktion)
            aktion.deleteLater()
        self._site_link_actions = []
        for site in site_links.sites(self._load_tool_entries(), self._visited_hosts()):
            aktion = QAction(site_links.site_icon(site, self.palette()), site.label, self)
            aktion.setToolTip(f"{site.label} — opens {site.url}\n"
                              f"From your item tools: {', '.join(site.names)}")
            aktion.triggered.connect(lambda checked=False, u=site.url: self._open_tool_url(u))
            self._toolbar.insertAction(self._site_links_anchor, aktion)
            self._site_link_actions.append(aktion)

    def _harvest_site_icons(self) -> None:
        """Symbole besuchter Seiten aus dem eigenen Edge-Profil übernehmen
        (keine eigene Anfrage, siehe ``site_links``)."""
        fehlen = {h for h in self._visited_hosts() if not site_links.icon_path(h).exists()}
        if not fehlen:
            return
        symbole = site_links.icons_from_edge_profile(compact_browser.profile_dir(), fehlen)
        if site_links.save_icons(symbole):
            self._refresh_site_links()

    def _open_tool_url(self, url: str) -> None:
        """Rechtsklick-Link öffnen: im schmalen Edge-Fenster, wenn in den
        Settings eingeschaltet und Edge da ist, sonst im normalen Browser.
        Die erste Seite eines Rechners bekommt einen Schnellknopf; sein
        Symbol legt Edge nach etwa 13 s ab, darum zweimal nachsehen."""
        if self._add_visited_host(url):
            self._refresh_site_links()
        if not site_links.icon_path(site_links.host_of(url) or "-").exists():
            QTimer.singleShot(20_000, self, self._harvest_site_icons)
            QTimer.singleShot(60_000, self, self._harvest_site_icons)
        if self._load_compact_window_enabled():
            edge = compact_browser.find_edge()
            if edge is not None:
                self._compact_browser_instance().open(edge, url, self._compact_window_place())
                return
            log.warning("Edge nicht gefunden — Link geht in den normalen Browser")
        QDesktopServices.openUrl(QUrl(url))

    def _load_tool_entries(self) -> list[external_tools.ToolEntry]:
        stored = self._settings().value("external_tools/entries")
        return external_tools.tools_from_json(stored if isinstance(stored, str) else None)

    def _save_tool_entries(self, entries: list[external_tools.ToolEntry]) -> None:
        self._settings().setValue("external_tools/entries", external_tools.tools_to_json(entries))

    def _client_log_problem(self) -> str:
        """Warum es keine Client.txt gibt, als Satzende für die Hinweise der
        Fenster, die sie brauchen. Vorher hieß es immer "currently off",
        auch wenn nur der Pfad nicht stimmte (gefunden 2026-12-24)."""
        if self._load_zone_watcher_config()[0]:
            return ("but there is no Client.txt at the path set under Settings > "
                    "Zone Refresh.\n\nPoint it at your Path of Exile folder there")
        return ("and the zone watcher is currently off.\n\nTurn it on under "
                "Settings > Zone Refresh")

    def _load_zone_watcher_config(self) -> tuple[bool, str]:
        settings = self._settings()
        enabled = str(settings.value("zone_watcher/enabled", "")).lower() in ("true", "1")
        path = str(settings.value("zone_watcher/log_path", "") or "")
        return enabled, path

    def _load_update_check_enabled(self) -> bool:
        """Standardmäßig AN (Peter, 2026-09-28) — ausgeschaltet erreichte
        der Hinweis genau die nicht, die ihn brauchen."""
        wert = self._settings().value("update_check/enabled", "true")
        return str(wert).lower() in ("true", "1")

    def _save_update_check_enabled(self, enabled: bool) -> None:
        self._settings().setValue("update_check/enabled", enabled)

    def _save_zone_watcher_config(self, enabled: bool, path: str) -> None:
        settings = self._settings()
        settings.setValue("zone_watcher/enabled", enabled)
        settings.setValue("zone_watcher/log_path", path)

    def _apply_zone_watcher_config(self, enabled: bool, path: str) -> None:
        """Ersetzt einen laufenden Watcher komplett statt ihn umzukonfigurieren
        — einfacher als ein zweites Update-Codepfad und läuft nur beim
        Programmstart bzw. nach dem Settings-Dialog, also selten genug,
        dass der Neuaufbau nicht ins Gewicht fällt."""
        if self._zone_watcher is not None:
            self._zone_watcher.setParent(None)
            self._zone_watcher.deleteLater()
            self._zone_watcher = None
        self._deaths = {}
        self._client_log_path = None
        if not enabled:
            log.info("Zonen-Beobachtung deaktiviert (Settings > Zone Refresh).")
            return
        resolved = resolve_client_log_path(path)
        if resolved is None:
            # ungültiger/leerer Pfad — Dialog zeigt das schon live an, keine
            # weitere Fehlermeldung dort nötig, aber im Log muss stehen,
            # WARUM keine Beobachtung stattfindet (Peter, 2026-08-03:
            # "Überwachen wir überhaupt? Oder überwachen wir die falsche
            # Datei?").
            log.warning("Zonen-Beobachtung: Pfad %r ergibt keine existierende "
                        "Client.txt — keine Beobachtung aktiv.", path)
            return
        self._client_log_path = resolved
        self._zone_watcher = ZoneWatcher(resolved, self)
        self._zone_watcher.zone_changed.connect(self._on_zone_changed)
        self._zone_watcher.inventory_event.connect(self._on_inventory_event)
        self._zone_watcher.death_seen.connect(self._on_death_seen)
        self._zone_watcher.kills_reported.connect(self._on_kills_reported)
        self._zone_watcher.izaro_defeated.connect(
            lambda at: extras.tell("izaro_defeated", self._extra_context(), at))
        self._zone_watcher.level_up.connect(self._on_level_up)
        self._zone_watcher.lines_read.connect(
            lambda zeilen: extras.tell("log_lines", self._extra_context(), zeilen))
        # Dreimal wird hier die Client.txt gelesen — im Startfenster (§4.64)
        # je ein Drittel des Balkens.
        self._seed_running_stay(resolved)
        self._start_fraction(1 / 3)
        self._remind_kills_at_start(resolved)
        self._start_fraction(2 / 3)
        # Die letzten 24 h aus der Datei nachladen, damit der Zaehler einen
        # App-Neustart uebersteht — der Watcher selbst beginnt am Dateiende.
        self._deaths = deaths_since(resolved, datetime.now() - self.DEATH_WINDOW)
        self._start_fraction(1.0)
        if self._deaths:
            log.info("Todes-Zaehler: %d Tode in den letzten 24 h laut Client.txt (%s).",
                     sum(len(zeiten) for zeiten in self._deaths.values()),
                     ", ".join(sorted(self._deaths)))

    # Wie weit dürfen Ereignis-Trigger den regulären Takt vor sich her
    # schieben, ausgedrückt in ganzen Takt-Intervallen? Peter, 2026-08-10:
    # "Dann haben wir meinetwegen 4 Trigger kurz hintereinander, aber der
    # 5. Trigger kommt dann trotzdem erst nach 60 Sekunden und ab dann
    # wieder alle 15 Sekunden oder so." Bewusst als ANZAHL INTERVALLE statt
    # als feste 60 Sekunden: Das Takt-Intervall berechnet der Rate-Limiter
    # live aus GGGs tatsächlich gemeldeten Regeln (bei "30 Treffer/300s"
    # rund 10-15s) — Peters Verhältnis bleibt damit auch dann erhalten,
    # wenn GGG die Regel ändert, während eine fest verdrahtete Minute
    # stillschweigend zu großzügig oder zu knapp würde.
    _TRIGGER_BURST_INTERVALS = 4

    def _trigger_budget_spent(self) -> bool:
        """Hat die Ereignis-Serie den regulären Takt schon so weit vor sich
        her geschoben, dass weitere Trigger warten müssen? Ohne diese
        Grenze bliebe die Schuldenrechnung aus ``_note_refresh_mode_job_
        done`` zahnlos: Sie verschiebt zwar den nächsten Takt, hält aber
        keinen einzigen Trigger auf — zwanzig Verkäufe in Folge wären
        zwanzig Requests in wenigen Sekunden und damit sofort die
        5-pro-10s-Grenze.

        Die Grenze liegt bewusst ein HALBES Intervall vor dem vollen
        Vielfachen: Nach vier Triggern steht die Schuld exakt auf vier
        Intervallen, und ein Vergleich genau auf diesen Wert entschiede
        über Mikrosekunden Uhrdrift, ob der fünfte noch durchrutscht.
        Zwischen dem vierten und fünften Intervall gibt es dagegen nichts
        zu verwechseln."""
        interval = self.worker.rate_limiter.steady_pace_interval_s(self._refresh_mode_policy)
        ahead = self._refresh_mode_next_due - time.monotonic()
        return ahead >= interval * (self._TRIGGER_BURST_INTERVALS - 0.5)

    def _event_refresh_blocked(self) -> bool:
        """Gemeinsame Abbruchgründe für alle Ereignis-Trigger
        (Zonenwechsel wie Händler): Pause-Modus als ausdrückliche
        Nutzerwahl "keine Hintergrund-Anfragen", ein laufendes "Load All
        Tabs" (das taktet sich selbst und verdoppelte sonst die Rate),
        kein Login/keine aktive Liga — und die harte
        Rate-Limit-Obergrenze."""
        return (self._refresh_mode == "pause" or self._bulk_dialog is not None
                or not self._logged_in or not self._current_league
                or self._current_league_is_archived()
                or self.worker.rate_limiter.pacing_blocked())

    # Wie weit zurück werden Händler-Zeitpunkte aufgehoben? Ein
    # Abschnitt der Beute-Mitschrift reicht höchstens von einer
    # Veröffentlichung zur nächsten; die längste gemessene Lücke lag bei
    # 17 Minuten (§_XpWatch). Eine Stunde ist reichlich und hält die
    # Liste klein.
    _VENDOR_MEMORY_S = 3600.0

    def _vendor_events_between(self, von: float, bis: float) -> int:
        """Wie viele Händler-Ereignisse fielen in diesen Abschnitt?

        Die Zahl steht in jeder Zeile der Beute-Mitschrift, weil sie in
        der Azurite Mine den Unterschied zwischen Beute und Einkauf
        ausmacht (§zone_loot_log.Row.vendor_events)."""
        return sum(1 for t in self._vendor_events if von <= t <= bis)

    def _on_inventory_event(self, description: str) -> None:
        """Peter, 2026-08-10: "Die Interaktion mit einem Händler,
        Verkaufen, Identifizieren, ... triggert auch das Senden der
        neuesten Items von GGG-Seite." Derselbe gezielte Einzel-Refresh
        wie beim Zonenwechsel, nur ein anderer Anlass —
        ``_INVENTORY_LINES`` im ZoneWatcher liest ihn aus derselben
        Client.txt, die ohnehin laufend auf neue Bytes geprüft wird.

        Anders als der Zonenwechsel läuft dieser Trigger NUR innerhalb des
        Burst-Budgets (``_trigger_budget_spent``): Beim Ausräumen des
        Rucksacks kommen "Trade accepted"-Zeilen in schneller Folge, und
        jede einzelne davon zu bedienen brächte kaum neue Erkenntnis,
        kostete aber je einen Request."""
        # Für die Beute-Mitschrift: In der Azurite Mine ist das
        # der EINZIGE Hinweis auf einen Händler-Ausflug — eine
        # Zonenzeile schreibt das Spiel dafür nicht
        # (poe-verhalten.md §1).
        jetzt = time.monotonic()
        self._vendor_events.append(jetzt)
        grenze = jetzt - self._VENDOR_MEMORY_S
        self._vendor_events = [t for t in self._vendor_events
                               if t >= grenze]
        if self._event_refresh_blocked() or self._trigger_budget_spent():
            return
        if self._refresh_current_view():
            self._on_status(f"{description} — refreshing current view")

    def _on_zone_changed(self, zone_name: str) -> None:
        """Peter, 2026-08-01: "Erst nach Zonenwechsel gibt es einen
        Refresh" — live bestätigt (FALLSTRICKE #58). Lädt NUR die gerade
        offene Ansicht neu (dieselbe ``_refresh_current_view`` wie die
        gezielte Pflicht des Auto-Modus), kein Sweep, kein Burst — ein einzelner
        Request pro Zonenwechsel. Abbruchgründe und Burst-Budget teilt er
        sich mit dem Händler-Trigger (``_on_inventory_event``): Seit
        beide dieselbe Schuldenrechnung füttern, wäre eine Ausnahme für
        den Zonenwechsel ein Loch in genau der Grenze, die sie zieht —
        wer zwischen Hideout und Map hin- und herportet, löst sonst
        beliebig viele Abrufe aus."""
        self._zone_label.setText(self._zone_caption(zone_name))
        # Die Funde gehörten zur Zone, in der sie ankamen (§4.66.1): Wer
        # die Stadt verlässt, hat sie gesehen oder verkauft.
        self._hide_good_find_overlay()
        if self._zone_watcher is not None:
            self._note_campaign_done(self._zone_watcher.last_area_id)
        self._zone_table_timer.start()
        # VOR den Abbruchbedingungen: Für die Messung zählt, dass ein
        # Zonenwechsel stattgefunden hat — nicht, ob daraufhin ein
        # Refresh lief (§_PublishWatch, gleiche Begründung wie beim
        # Label eine Zeile darüber).
        self._zone_changes += 1
        # Den vorigen Zeitpunkt aufheben, BEVOR er überschrieben wird: Der
        # Abstand der letzten beiden Zonenwechsel ist die Verweildauer in
        # der gerade verlassenen Zone und damit der Nenner der XP-Rate
        # (§_XpWatch). Aus demselben Grund wie die Zähler darüber vor allen
        # Abbruchbedingungen — es zählt, dass der Wechsel stattgefunden
        # hat, nicht ob daraufhin ein Refresh lief.
        self._previous_zone_at = self._last_zone_at
        # Dieselbe Verschiebung für die Instanz-Kennung: Der Abschnitt, der
        # gleich veröffentlicht wird, wurde in der Zone verbracht, die wir
        # gerade VERLASSEN — also gehört ihm die Kennung, die bis eben die
        # aktuelle war (§4.40, Gruppierung im Graphen).
        self._previous_zone_instance = self._last_zone_instance
        self._last_zone_instance = (self._zone_watcher.last_instance_id
                                    if self._zone_watcher else "")
        jetzt = time.monotonic()
        self._last_zone_at = jetzt
        self._last_zone_name = zone_name
        self._note_zone_stay(zone_name, jetzt)
        kontext, zone = self._extras_zone(zone_name)
        # Vor der Erinnerung an /kills: Öffnet sich Delve gerade erst, zählt
        # sein Ring selbst, und sie erschiene umsonst (§4.95).
        self._auto_open.entered(kontext, zone)
        self._maybe_remind_kills(zone_name)
        extras.tell("zone_changed", kontext, zone)
        if self._event_refresh_blocked() or self._trigger_budget_spent():
            return
        if self._refresh_current_view():
            self._on_status(f"Zone changed to {zone_name!r} — refreshing current view")
        # Beim Zonenwechsel veröffentlicht GGG die Erfahrung (§4.34) —
        # genau dann den angepinnten Charakter holen (§4.65).
        self._fetch_pinned_character()

    def _extras_zone(self, zone_name: str) -> tuple[extras.ExtraContext,
                                                      extras.ZoneChange]:
        """Der Zonenwechsel für die Module. Die vorige Zone kommt aus dem Verlauf, nicht aus dem letzten
        Aufruf: Nach einem Programmstart ist die laufende dort schon aus der
        Client.txt nachgetragen (§_seed_running_stay)."""
        verlauf = self._zone_stays
        return self._extra_context(), extras.ZoneChange(
            zone_name, verlauf[-1].area_id or "",
            (verlauf[-2].area_id or "") if len(verlauf) >= 2 else "", verlauf[-1].level)

    def _zone_caption(self, zone_name: str) -> str:
        """"Chateau (Lv 68 · 14% XP)" — was in der Toolbar steht.

        Der Level kommt aus derselben Client.txt-Zeile wie die
        Gebiets-Kennung (``zone_watcher._AREA_LINE``), die Strafe aus
        ``services/experience``. Beide Zusätze fallen weg, sobald sie
        nichts zu sagen haben: kein Level im Log, kein Charakterlevel
        bekannt, oder schlicht keine Strafe. Eine Anzeige, die immer
        etwas zeigt, wird nicht mehr gelesen."""
        level = self._zone_watcher.last_area_level if self._zone_watcher else 0
        if not level:
            return zone_name
        strafe = penalty_caption(self._active_character_level(), level)
        return f"{zone_name} (Lv {level}{' · ' + strafe if strafe else ''})"

    def _active_character_level(self) -> int:
        """Der Level des Charakters, der gerade spielt — das ist der mit
        der JÜNGSTEN Veröffentlichung, nicht der gerade angezeigte: Wer
        beim Mappen in die Truhe eines anderen Charakters schaut, meint
        trotzdem die Map, in der er steht. 0, solange kein Charakter
        Erfahrung veröffentlicht hat. Ein Aufstieg aus der Client.txt zählt
        sofort; der eines Mitspielers steht dort auch, ändert hier aber
        nichts."""
        watches = [(name, w) for name, w in self._xp_watch.items() if w.level]
        if not watches:
            return 0
        name, watch = max(watches, key=lambda nw: nw[1].last_snapshot_at)
        return max(watch.level, self._live_levels.get(name, 0))

    def _active_league(self) -> str:
        """Die Liga des Charakters, der gerade spielt, aus demselben Grund wie
        oben. Ohne veröffentlichte Erfahrung die des angepinnten, sonst die
        gewählte."""
        namen = sorted(self._xp_watch, key=lambda n: self._xp_watch[n].last_snapshot_at,
                       reverse=True)
        ligen = {c.name: c.league for c in self._all_characters}
        return next((ligen[n] for n in namen if ligen.get(n)), "") or self._favourites_league()

    def _open_zone_table(self) -> None:
        """Die Zonen-Tabelle (§4.56). Wie das Mod-Album eine neue Instanz
        je Klick: Sie soll den Stand von jetzt zeigen, und der Katalog
        wird beim Öffnen aus der Client.txt aufgefrischt — das kostet auf
        Peters 11-MB-Log ein Zehntel einer Sekunde."""
        pfad = self._client_log_path
        konto = self._account_name or ""
        if pfad is None:
            QMessageBox.information(
                self, "Zones",
                "The zone table is built from Path of Exile's Client.txt, "
                f"{self._client_log_problem()}; "
                "the table then "
                "fills itself from your game log, including everything you "
                "played before.")
            return
        records = self._load_zone_records()
        if records is None:
            return
        self._zone_table_dialog = ZoneTableDialog(
            records, self, character_level=self._active_character_level(),
            account_name=konto,
            league=self._current_league_of_play(
                {r.area_id: r for r in records}),
            reload=self._load_zone_records, runs=self._runs_with_mods)
        dialog = self._zone_table_dialog
        self._restore_zone_table_state(dialog)
        dialog.finished.connect(lambda _result, d=dialog: self._save_zone_table_state(d))
        dialog.show()

    def _load_zone_records(self) -> list | None:
        """Den Katalog aus der Client.txt auffrischen und als Liste
        liefern — ``None``, wenn der Zonen-Beobachter aus ist. Eigene
        Methode, weil drei Stellen sie brauchen: das Öffnen, der
        Aktualisieren-Knopf im Dialog und der Zonenwechsel
        (§_refresh_open_zone_table). Kostet auf Peters 11-MB-Log rund
        180 ms (gemessen 2026-10-01: Aufenthalte 122, Tode 25,
        Liga-Marken 30).

        Danach der Atlas-Stand (§atlas.annotate): Punkte erst ab dem
        Beginn der laufenden Season, denn die Kartenliste ist die dieser
        Season. Er geht nur in die Anzeige, nicht in den Katalog."""
        pfad = self._client_log_path
        if pfad is None:
            return None
        marken = self._player_marks(pfad)
        liga_von = self._league_lookup(pfad, marken)
        konto = self._account_name or ""

        def ein_charakter(von: datetime, bis: datetime) -> bool:
            return league_log.same_character(von, bis, marken)

        aufenthalte, ablesungen = zone_stays(pfad, datetime.min), kill_readings(pfad)
        tode = [zeit for zeiten in deaths_since(pfad, datetime.min).values()
                for zeit in zeiten]
        records = zone_catalog.refresh_from_log(pfad, konto, liga_von, tode,
                                                aufenthalte, ablesungen, ein_charakter)
        try:
            self._map_runs = map_runs.refresh(konto, aufenthalte, ablesungen, tode,
                                              liga_von, ein_charakter)
        except Exception:  # noqa: BLE001 — die Läufe dürfen die Tabelle nicht verhindern
            log.exception("Karten-Läufe nicht ermittelbar")
            self._map_runs = []
        liste = sorted(records.values(), key=lambda r: (r.category, r.name))
        try:
            beginn = max((s.start for s in season_log.load()), default=None)
            punkte = self._atlas_points(liga_von)
            liga_je = {p.at: p.league for p in punkte}
            liste = atlas.annotate(
                liste, [(p.at, p.zone) for p in punkte if beginn is None or p.at >= beginn],
                lambda zeit: liga_je.get(zeit) or liga_von(zeit))
        except Exception:  # noqa: BLE001 — der Atlas darf die Tabelle nicht verhindern
            log.exception("Atlas-Stand nicht ermittelbar")
        return liste

    def _runs_with_mods(self) -> list[tuple[map_runs.MapRun, list[str]]]:
        """Die Läufe des letzten ``_load_zone_records``, jeder mit seinen
        abgelesenen Mods, an den echten Mods eingerastet (§map_mods.Pool).
        Ohne Mod-Wissen (noch nicht geladen) stehen sie da wie gelesen."""
        wissen = self._mod_knowledge
        vorrat = map_mods.pool(wissen.map_mods if wissen is not None else ())
        gelesen = {(r.area_id, r.level, r.seed): r.mods
                   for r in map_mods.load(map_mods.path(self._account_name or "")) or []}
        return [(lauf, [vorrat.snap(mod) for mod in gelesen.get(lauf.key, ())])
                for lauf in self._map_runs]

    def _atlas_points(self, liga_von=None) -> list[atlas.AtlasPoint]:
        """Alle Atlas-Punkte mit Liga, gespeicherte und frische aus der
        Client.txt (§atlas.remembered_points) — für die Zonen-Tabelle und
        das Atlas-Fenster."""
        pfad = self._client_log_path
        if pfad is None:
            return []
        if liga_von is None:
            liga_von = self._league_lookup(pfad)
        return atlas.remembered_points(atlas_points(pfad), self._account_name or "", liga_von)

    def _zone_table_due(self) -> None:
        """Die Tabelle braucht knapp eine halbe Sekunde (2026-12-28), und so
        lange steht das Programm. Also erst nach dem Gong-Fenster, und nicht,
        solange der GO-Knopf auf einen Klick wartet."""
        if self._go_button is not None and self._go_button.isVisible():
            self._zone_table_timer.start()
        else:
            self._refresh_open_zone_table()

    def _refresh_open_zone_table(self) -> None:
        """Die Zonen-Tabelle nachziehen, wenn sie offen ist (Peter,
        2026-10-01: "einen aktualisieren Button ... oder eine automatische
        aktualisierung" — es sind beide geworden).

        Gerufen bei jedem Zonenwechsel: Genau dann endet der Aufenthalt
        davor, und erst ein beendeter Aufenthalt kommt in den Katalog
        (§zone_catalog.refresh_from_log). Die Zeit dafür fällt nur an,
        solange das Fenster zu sehen ist.

        Ein Fehler hier darf den Zonenwechsel nicht abbrechen — an ihm
        hängen der Refresh der Ansicht und die XP-Rechnung."""
        dialog = getattr(self, "_zone_table_dialog", None)
        if dialog is None or not dialog.isVisible():
            return
        try:
            dialog.refresh()
        except Exception:  # noqa: BLE001 — siehe Docstring
            log.exception("Zonen-Tabelle: Aktualisieren beim Zonenwechsel "
                          "fehlgeschlagen")

    def _update_open_zone_table_level(self) -> None:
        """Die offene Zonen-Tabelle rechnet "XP %", "XP/h" und die Tönung
        mit dem Charakterlevel. Er kam früher nur beim Öffnen hinein und
        blieb nach einem Aufstieg stehen (bemerkt am 2026-12-19)."""
        dialog = getattr(self, "_zone_table_dialog", None)
        level = self._active_character_level()
        if dialog is not None and dialog.isVisible() and level:
            dialog.set_character_level(level)

    @staticmethod
    def _player_marks(log_path: Path) -> list[league_log.Mark]:
        """Wer wann nachweislich gespielt hat, aufsteigend."""
        return sorted(league_log.load_sessions() + league_log.marks_from_log(log_path))

    def _league_lookup(self, log_path: Path, marken: list[league_log.Mark] | None = None):
        """Eine Funktion "Zeitpunkt → Liga" (§league_log).

        Zwei Quellen, in dieser Reihenfolge zusammengelegt: das live
        mitgeschriebene Protokoll (genau, aber erst ab heute) und die
        Zeitmarken aus der Client.txt (Tode und Aufstiege, decken 92 %
        der Zonen-Eintritte ab, aber interpoliert). Vor dem Beginn der
        laufenden Season ist beides wertlos — dort sind die Charaktere
        längst in die permanente Liga gewandert —, deshalb die Grenze."""
        if marken is None:
            marken = self._player_marks(log_path)
        ligen = {c.name: c.league for c in self._all_characters if c.league}
        seasons = season_log.load()
        grenze = max((s.start for s in seasons), default=None)
        return lambda zeit: league_log.league_at(zeit, marken, ligen, grenze)

    def _current_league_of_play(self, records) -> str | None:
        """Die Liga, in der zuletzt gespielt wurde — die Vorauswahl der
        Tabelle. Aus dem Katalog selbst, nicht aus der Liga-Auswahl des
        Viewers: Wer gerade die Standard-Truhe eines alten Charakters
        durchsieht, meint trotzdem die Liga, in der er spielt."""
        zuletzt: dict[str, str] = {}
        for record in records.values():
            for name, werte in record.leagues.items():
                zuletzt[name] = max(zuletzt.get(name, ""), werte.last_seen)
        echte = {n: z for n, z in zuletzt.items() if n != league_log.UNKNOWN}
        return max(echte, key=lambda n: echte[n]) if echte else None

    def _open_help_dialog(self) -> None:
        """Bewusst nicht modal (``show()`` statt ``exec()``): Die Hilfe soll
        neben dem Fenster stehen bleiben können, während man das Erklärte
        ausprobiert. Die Instanz hängt deshalb am Fenster — ohne die
        Referenz würde Python sie sofort wieder einsammeln."""
        kapitel = tuple((e.title, e.help_html) for e in extras.all_extras()
                        if e.help_html and extras.is_enabled(e.key))
        if self._help_dialog is None or self._help_kapitel != kapitel:
            if self._help_dialog is not None:
                self._help_dialog.close()
                self._help_dialog.deleteLater()
            self._help_dialog, self._help_kapitel = HelpDialog(self, kapitel), kapitel
        self._help_dialog.show()
        self._help_dialog.raise_()
        self._help_dialog.activateWindow()

    def _open_mod_album(self) -> None:
        """Ein Schnappschuss beim Öffnen, keine Live-Ansicht (§4.52,
        Stufe 3 — ``ui/mod_album.py``). Eine neue Instanz bei jedem Klick,
        wie bei der Paperdoll: Das Fenster soll den aktuellen Stand
        zeigen, nicht den vom letzten Öffnen."""
        # Das Mod-Wissen (§4.53) wird mitgegeben, nicht im Album selbst
        # geholt: Es trifft asynchron ein (``FetchModKnowledgeJob``), und
        # das Album soll den Stand vom Öffnen zeigen — wie die Sammlung
        # daneben. Ist es noch nicht da, fällt die Tier-Tabelle auf die
        # geschätzten Bänder zurück.
        # Vorbelegt mit der Liga des Viewers und "Normal / Magic / Rare"
        # (Peter, 2026-08-29): Wer ein Album aufschlägt, meint die Liga,
        # die er gerade spielt — und die gerollten Items darin.
        self._mod_album_dialog = ModAlbumDialog(self._mod_collection, self,
                                               self._mod_knowledge,
                                               league=self._current_league)
        self._mod_album_dialog.show()

    def _open_settings_dialog(self) -> None:
        dialog = SettingsDialog(self._load_tool_entries(), self._load_column_config(),
                                *self._load_zone_watcher_config(), self,
                                update_check_enabled=self._load_update_check_enabled(),
                                kills_reminder_enabled=self._load_kills_reminder_enabled(),
                                find_overlay_enabled=self._load_find_overlay_enabled(),
                                copied_mods_enabled=self._load_copied_mods_enabled(),
                                go_on=self._go_on, map_key=self._load_map_key(),
                                extras=self._extra_rows(),
                                open_extras_folder=self._open_extras_folder,
                                compact_window_enabled=self._load_compact_window_enabled(),
                                setup_addons=self._open_compact_addon_setup)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._save_tool_entries(dialog.result_entries())
            self._refresh_site_links()
            self._save_compact_window_enabled(dialog.result_compact_window_enabled())
            column_config = dialog.result_column_config()
            self._save_column_config(column_config)
            self._apply_column_config(column_config)
            zone_enabled, zone_path = dialog.result_zone_watcher_config()
            self._save_zone_watcher_config(zone_enabled, zone_path)
            self._apply_zone_watcher_config(zone_enabled, zone_path)
            self._save_update_check_enabled(dialog.result_update_check_enabled())
            self._save_kills_reminder_enabled(dialog.result_kills_reminder_enabled())
            self._save_find_overlay_enabled(dialog.result_find_overlay_enabled())
            self._save_copied_mods_enabled(dialog.result_copied_mods_enabled())
            self._save_map_key(dialog.result_map_key())         # vor dem Einschalten
            self._set_go_on(dialog.result_go_on())
            self._apply_extras_enabled(dialog.result_extras_enabled())
            for key, an in dialog.result_extra_switches().items():
                extras.set_switch(key, an)
            extras.tell("switched", self._extra_context())

    def _extra_context(self) -> extras.ExtraContext:
        return extras.ExtraContext(
            parent=self, client_log_path=lambda: self._client_log_path,
            client_log_problem=self._client_log_problem,
            account_name=lambda: self._account_name or "",
            current_league=self._active_league,
            character_level=self._active_character_level,
            zone_records=self._load_zone_records,
            atlas_points=self._atlas_points,
            leagues=self._leagues_with_items,
            league_items=self._league_item_places,
            price_index=self._price_index_of,
            is_legacy=lambda item: self._legacy_of(item) is not None,
            current_area=self._current_area_id,
            league_lookup=self._league_lookup_now, level_lookup=self._level_lookup_now,
            character_name=self._active_character_name,
            request_items=self._request_items_for_extra,
            item_picture=self.table_model.pixmap_for,
            open_link=self._open_tool_url, show_status=self._on_status)

    # So oft höchstens holt ein Modul den spielenden Charakter: Diese Abrufe
    # zählen nicht zum Takt (§FetchCharacterItemsJob.pinned).
    _EXTRA_ITEMS_GAP_S = 20.0

    def _request_items_for_extra(self) -> bool:
        """Ein Modul braucht die Items des Charakters, der gerade spielt
        (§4.93). Den gezeigten und den angepinnten holt der Zonenwechsel
        ohnehin, ein zweiter Abruf brächte nichts."""
        name = self._active_character_name()
        if not name or self._read_only or self._event_refresh_blocked():
            return False
        if name == self._pinned_character or (name == self._current_character_name
                                              and self._current_stash_id is None):
            return True
        jetzt = time.monotonic()
        if jetzt - self._extra_items_at < self._EXTRA_ITEMS_GAP_S or self._trigger_budget_spent():
            return False
        self._extra_items_at = jetzt
        self.worker.submit(FetchCharacterItemsJob(name, pinned=True))
        return True

    def _current_area_id(self) -> str:
        return self._zone_stays[-1].area_id if self._zone_stays else ""

    def _leagues_with_items(self) -> list[str]:
        """Die Ligen, aus denen Items geladen sind, in der Reihenfolge der
        Auswahl oben im Hauptfenster (laufende zuerst)."""
        mit_items = {liga for liga, faecher in self._items.items() if any(faecher.values())}
        mit_items |= {c.league for c in self._all_characters if self._character_items.get(c.name)}
        namen = [self._league_combo.itemText(i) for i in range(self._league_combo.count())]
        return [n for n in namen if n in mit_items]

    def _league_item_places(self, liga: str) -> list[extras.ItemPlace]:
        """Die geladenen Items einer Liga, je Item mit dem Fachtyp."""
        items, namen, nummern, fach_ids = self._league_wide_items(liga)
        # Ein Fach ohne bekannten Typ bleibt ein Fach (""), kein Charakter.
        typen = {s.id: s.type or "" for s in
                 self._flatten_stashes(self._stash_trees.get(liga, []))}
        typen = {i: typen.get(i, "") for i in fach_ids if i is not None}
        return [extras.ItemPlace(item, name, nummer, typen.get(fach))
                for item, name, nummer, fach in zip(items, namen, nummern, fach_ids, strict=True)]

    def _price_index_of(self, liga: str) -> PriceIndex | None:
        """Die Preise einer Liga. Das Hauptfenster lädt sonst nur die der
        gezeigten; fehlen sie, kommen sie im Hintergrund."""
        if liga and liga not in self._price_indexes and liga not in self._prices_asked:
            self._prices_asked.add(liga)
            self._ensure_prices_loaded(liga)
        return self._price_indexes.get(liga)

    # --- Module aus Dateien (§4.88) ----------------------------------------- #

    def _add_extra_action(self, extra: extras.Extra) -> None:
        aktion = QAction(extra.title, self)
        aktion.setToolTip(extra.tooltip)
        aktion.triggered.connect(lambda _c=False, e=extra: e.open(self._extra_context()))
        aktion.setVisible(extras.is_enabled(extra.key))
        # Nach Namen, auch das eben erst zugelassene: Es steht gleich dort,
        # wo es nach dem nächsten Start steht.
        danach = min((key for key in self._extra_actions if key > extra.key), default=None)
        self._extras_menu.insertAction(
            self._extra_actions[danach] if danach else self._extras_notices, aktion)
        self._extra_actions[extra.key] = aktion

    def _add_extra_problem(self, datei: extra_files.ExtraFile) -> None:
        """Ein Modul, das gestern noch da war, soll nicht wortlos fehlen."""
        aktion = QAction(f"⚠ {datei.name}: not loaded…", self)
        aktion.setToolTip(datei.problem)
        aktion.triggered.connect(lambda _c=False: QMessageBox.information(
            self, datei.name, f"{datei.path.name} was not loaded.\n\n{datei.problem}"))
        self._extras_menu.addAction(aktion)

    def _add_moved_hint(self, umgezogen: moved.Moved) -> None:
        aktion = QAction(f"{umgezogen.title} (now a separate download)…", self)
        aktion.triggered.connect(lambda: self._show_moved_hint(umgezogen, aktion))
        self._extras_menu.addAction(aktion)

    def _show_moved_hint(self, umgezogen: moved.Moved, aktion: QAction) -> None:
        kasten = QMessageBox(
            QMessageBox.Icon.Information, umgezogen.title,
            f"{umgezogen.title} is no longer part of PoE-VIEW2 itself. It is an extra you can add:\n\n"
            f"1. Download {umgezogen.key}.pvx.\n2. Put it into the extras folder "
            "(Settings > Extras opens it).\n3. Restart PoE-VIEW2.\n\n"
            "Everything it recorded so far is still there, and it goes on from there.",
            QMessageBox.StandardButton.Close, self)
        laden = kasten.addButton("Open download page", QMessageBox.ButtonRole.AcceptRole)
        weg = kasten.addButton("Hide this entry", QMessageBox.ButtonRole.DestructiveRole)
        kasten.exec()
        if kasten.clickedButton() is laden:
            QDesktopServices.openUrl(QUrl(moved.PAGE))
        elif kasten.clickedButton() is weg:
            moved.hide(umgezogen.key)
            aktion.setVisible(False)

    def ask_about_new_extras(self) -> None:
        """Einmal je neuer Datei, nach dem Start (main.py). Erst nach Ja
        läuft Code daraus."""
        for datei in self._extra_files:
            if extra_files.decision(datei) == extra_files.NEW:
                if self._confirm_extra(datei):
                    self._start_extra(datei)
                else:
                    extra_files.decline(datei)
        extras.tell("started", self._extra_context())

    def _confirm_extra(self, datei: extra_files.ExtraFile) -> bool:
        vorher = extra_files.accepted_version(datei.key)
        was = (f"{datei.name} has changed: version {vorher} → {datei.version}." if vorher
               else f"New extra found: {datei.name} {datei.version}")
        frage = QMessageBox(
            QMessageBox.Icon.Question, "Load this extra?",
            f"{was}\n\n{datei.description}\n\nFile: {datei.path}\n\n"
            "An extra is a program: it can do everything on this PC that you can. "
            "Only load it if you know where the file comes from.\n\nLoad it?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        frage.setDefaultButton(QMessageBox.StandardButton.No)
        # Name und Beschreibung stammen aus der Datei: kein HTML daraus.
        frage.setTextFormat(Qt.TextFormat.PlainText)
        return frage.exec() == QMessageBox.StandardButton.Yes

    def _start_extra(self, datei: extra_files.ExtraFile) -> None:
        extra_files.accept(datei)
        grund = extra_files.load(datei)
        if grund:
            QMessageBox.warning(self, datei.name, f"{datei.path.name} was not loaded.\n\n{grund}")
            return
        self._add_extra_action(next(e for e in extra_files.loaded() if e.key == datei.key))

    def _open_extras_folder(self) -> None:
        ordner = extra_files.folder()
        ordner.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(ordner)))

    def _extra_rows(self) -> list[ExtraRow]:
        """Die Zeilen für Settings > Extras, mit frischem Blick in den Ordner."""
        self._extra_files = extra_files.scan()
        jetzt = {d.key: d for d in self._extra_files if not d.problem}
        zeilen = []
        for extra in extras.all_extras():
            schalter = [s for s in (auto_open.switch_of(extra), *extra.switches) if s is not None]
            datei, notiz = extra_files.loaded_file(extra.key), ""
            if datei is not None:
                notiz = f"Version {datei.version} · {datei.path.name}"
                neu = jetzt.get(extra.key)
                if neu is None:
                    notiz += " · file removed, gone after a restart"
                elif neu.sha256 != datei.sha256:
                    notiz += f" · restart PoE-VIEW2 for version {neu.version}"
            zeilen.append(ExtraRow(
                extra.key, extra.description, extras.is_enabled(extra.key), notiz,
                switches=tuple((s.key, s.text, extras.switch_on(s)) for s in schalter)))
        for d in self._extra_files:
            if d.problem:
                zeilen.append(ExtraRow(d.path.name, d.name, False,
                                       f"{d.path.name} · not loaded: {d.problem}", True))
            elif extra_files.loaded_file(d.key) is None:
                zeilen.append(ExtraRow(
                    d.key, d.description, False,
                    f"Version {d.version} · {d.path.name} · not loaded. Tick it to load it; an extra "
                    "can do everything on this PC that you can."))
        return zeilen

    def _apply_extras_enabled(self, enabled: dict[str, bool]) -> None:
        """Häkchen aus Settings > Extras: merken, Menüeintrag zeigen oder
        verbergen, ein abgeschaltetes Modul schließt sein Fenster. Ein
        Häkchen an einer noch nicht geladenen Datei ist das Ja zu ihr."""
        for datei in self._extra_files:
            if (not datei.problem and enabled.get(datei.key)
                    and datei.key not in self._extra_actions):
                self._start_extra(datei)
        for extra in extras.all_extras():
            if extra.key not in enabled:
                continue
            an = enabled[extra.key]
            extras.set_enabled(extra.key, an)
            self._extra_actions[extra.key].setVisible(an)
            if not an:
                extra.close()

    def _on_status(self, text: str) -> None:
        """Reiner Verlaufstext — Busy-Zustand kommt separat über busy_changed
        (siehe FALLSTRICKE_UND_WORKAROUNDS.md #8)."""
        self._status_msg.setText(text)

    def _on_busy_changed(self, busy: bool) -> None:
        self._busy_indicator.setVisible(busy)
        self._worker_busy = busy

    def _on_stash_missing(self, league: str, stash_id: str, message: str) -> None:
        """Ein Fach, das es bei GGG nicht gibt, aus dem Rundlauf nehmen.

        Ohne diesen Merker wählt ``_pick_auto_refresh_candidate`` es bei
        JEDEM Takt erneut: Es gilt als nie geladen, also als unendlich alt,
        also immer als ältester Kandidat — und weil der Abruf scheitert,
        wird auch nie ein Ladezeitpunkt geschrieben, der das ändern würde.
        Real beobachtet am 2026-08-24 in Peters Log: neun Abrufe desselben
        Map-Stash-Unterfachs in fünf Minuten, kein einziger auf ein anderes
        Fach derselben Liga. Der Rundlauf stand still (§4.50).

        Die Kette des taktenden Modus wird hier freigegeben, weil dieser
        Weg ``job_error`` gerade NICHT auslöst — ohne die Freigabe stünde
        der Modus für den Rest der Sitzung."""
        self._missing_stashes.setdefault(league, set()).add(stash_id)
        if message:
            self._status_msg.setText(f"Error: {message}")
        if self._refresh_mode in self.STEPPING_REFRESH_MODES:
            self._note_refresh_mode_job_done()

    def _on_error(self, message: str) -> None:
        self._status_msg.setText(f"Error: {message}")
        log.error("%s", message)
        # Ein gescheiterter Job überspringt den Erfolgs-Signal-Pfad, über
        # den die Kette eines taktenden Modus sich sonst selbst weitertreibt
        # (§_drive_refresh_mode) — ohne diesen Reset könnte ein einzelner
        # Fehler (z. B. ein transienter Netzwerk-Hänger) die Kette für den
        # Rest der Session stillschweigend stoppen. Im "pause"-Modus ein No-Op.
        # Der Takt wird dabei mitgezählt wie bei Erfolg: ein Fehlschlag darf
        # keinen Sofort-Retry auslösen, der das Rate-Limit-Budget verheizt.
        if self._refresh_mode in self.STEPPING_REFRESH_MODES:
            self._note_refresh_mode_job_done()

    def _on_silent_job_failed(self) -> None:
        """Ein stiller Abruf scheiterte, weil GGG nicht erreichbar ist —
        Kette freigeben wie bei Erfolg, nur ohne Statuszeile (die gehört
        dem Offline-Banner). Peter, 2026-12-18: nach einem einzelnen 502
        um 17:52 kam sechs Minuten lang keine Abfrage mehr, bis er von
        Hand aktualisierte (FALLSTRICKE #115). Der Takt zählt ab dem
        Fehlschlag, ein Sofort-Retry entsteht dadurch nicht."""
        if self._refresh_mode in self.STEPPING_REFRESH_MODES:
            self._note_refresh_mode_job_done()

    def _on_offline_changed(self, offline: bool) -> None:
        """GGG nicht erreichbar (Wartung/kein Netz, §4.12) — permanentes
        Banner statt einer Fehlermeldung, die die nächste Statuszeile
        wegwischt, und Markierung im Baum, dass Fächer aus dem Cache kommen."""
        was_offline = getattr(self, "_offline", False)
        self._offline = offline
        self._update_offline_bar(offline, was_offline)
        if offline != was_offline:
            self._note_outage(offline)
        if offline:
            # Was GGG als Nächstes liefert, kann ein älterer Stand sein —
            # der nächste XP-Abschnitt gilt als unsicher (§_merge_after_outage).
            for watch in self._xp_watch.values():
                watch.outage_since_change = True
        self._update_tree_offline_display()
        self._set_connection_led("offline" if offline else "online")
        self._offline_label.setText(
            "📴 Offline — GGG unreachable, showing cached data"
            if offline else "")

    def _update_offline_bar(self, offline: bool, was_offline: bool) -> None:
        """Rote Leiste über der Item-Liste (§offline_bar)."""
        if offline and not was_offline:
            self._offline_bar.show_offline(datetime.now(),
                                           getattr(self, "_last_api_data_at", None))
        elif not offline and was_offline:
            self._offline_bar.show_recovering()

    def _note_api_data(self, *_args) -> None:
        """Ein Abruf mit Daten ist angekommen. Steht die Leiste im Zustand
        "zurück", war das der Abruf, auf den sie gewartet hat. Der Abruf,
        der GGG wieder erreicht, kommt VOR der Meldung "online" (der
        Worker meldet sie nach dem Abruf) — er zählt also noch nicht."""
        self._last_api_data_at = datetime.now()
        if not getattr(self, "_offline", False) and self._offline_bar.state == "recovering":
            self._offline_bar.clear()

    # Die drei Zustände der Verbindungs-LED (§4.41). Als Tabelle statt als
    # if-Kette, damit Farbe und Erklärung nebeneinanderstehen — die LED
    # allein sagt "rot", der Tooltip sagt, was das für die angezeigten
    # Daten bedeutet.
    _LED_STATES = {
        "unknown": (LED_UNKNOWN, "Not talking to GGG yet — anything shown "
                                 "comes from the local cache."),
        "online": (LED_ONLINE, "GGG API reachable — data is live."),
        "offline": (LED_OFFLINE, "GGG API unreachable (maintenance or no "
                                 "network) — showing cached data."),
    }

    def _set_connection_led(self, state: str) -> None:
        """``unknown``/``online``/``offline`` — der Zustand wird zusätzlich
        gemerkt, damit weder Test noch Aufrufer die Farbe aus einem
        Stylesheet zurücklesen muss.

        Der Radius ist die halbe Kantenlänge, damit aus dem Quadrat ein
        Kreis wird; der dünne dunkle Rand hält die graue LED auch auf
        einer hellen Statuszeile sichtbar."""
        colour, erklaerung = self._LED_STATES[state]
        self._connection_led_state = state
        self._connection_led.setStyleSheet(
            f"background-color: {colour}; border-radius: {_LED_SIZE // 2}px;"
            f" border: 1px solid rgba(0, 0, 0, 90);")
        self._connection_led.setToolTip(erklaerung)

    def _refresh(self) -> None:
        """Stash-Liste + Charaktere neu laden; Item-Daten bleiben unangetastet
        (dafür gibt es die gezielten Refresh-Buttons je Tab im Baum). Für
        eine archivierte (beendete) Liga macht ein Stash-Listen-Refresh
        keinen Sinn — /character bleibt aber liga-unabhängig sinnvoll."""
        if self._current_league and not self._current_league_is_archived():
            self.worker.submit(FetchStashListJob(self._current_league))
        self.worker.submit(FetchCharactersJob())

    # --- Rohdaten-Mini-Viewer (Rechtsklick im Baum) ----- #

    def _on_raw_data_requested(self, stash_id: str, name: str) -> None:
        if self._raw_data_viewer is None:
            self._raw_data_viewer = RawDataViewer(self)
        self._raw_data_viewer.show()
        self._raw_data_viewer.raise_()
        self._raw_data_viewer.activateWindow()
        # Lädt bei Bedarf nach (wie ein normaler Linksklick) — _show_items
        # aktualisiert den jetzt sichtbaren Viewer im selben Zug.
        self._on_stash_selected(stash_id, name)

    # --- PoE2-Rohdaten-Abzug (Konto-Menü, §4.43) -------------------- #

    def _on_poe2_probe_clicked(self) -> None:
        """Fenster sofort öffnen, Abruf einreihen.

        Der Abzug läuft über dieselbe Job-Queue wie alles andere und kann
        deshalb hinter einem Rate-Limit-Takt warten. Ohne das sofort
        sichtbare Fenster sähe ein Klick nach nichts aus."""
        viewer = self._poe2_viewer
        if viewer is None:
            viewer = self._poe2_viewer = RawDataViewer(self)
            viewer.setWindowTitle("PoE2 Raw Data")
        viewer.show()
        viewer.raise_()
        viewer.activateWindow()
        if self._read_only:
            # Der Worker verwürfe den Job (§_skip_read_only), das Fenster
            # bliebe sonst dauerhaft bei "Querying…" stehen.
            viewer.show_document(
                "Not available",
                "This account is open in another PoE-VIEW2 window.\n"
                "Close that one first — only one window queries GGG per "
                "account.")
            return
        viewer.show_document("Querying the PoE2 realm…", "")
        self.worker.submit(Poe2ProbeJob())

    def _on_poe2_probe_loaded(self, probe) -> None:
        """Abzug anzeigen und daneben als Datei ablegen.

        Die Datei, weil ein vollständiges Charakter-JSON zu lang für einen
        Bildschirmfoto-Ausschnitt ist — weitergeben lässt sich nur die
        Datei. Pfad steht in der Kopfzeile, damit man sie auch findet."""
        text = poe2_probe.build_report(probe)
        try:
            path = poe2_probe.save_report(text)
            title = f"PoE2 raw data  ·  saved to {path}"
        except OSError as exc:
            # Der Abzug ist auch ungespeichert brauchbar — ein
            # fehlgeschlagener Schreibversuch darf ihn nicht verwerfen.
            log.warning("PoE2-Abzug nicht gespeichert: %s", exc)
            title = "PoE2 raw data  ·  not saved (see log)"
        if self._poe2_viewer is None:
            self._poe2_viewer = RawDataViewer(self)
            self._poe2_viewer.setWindowTitle("PoE2 Raw Data")
            self._poe2_viewer.show()
        self._poe2_viewer.show_document(title, text)

    def _update_raw_viewer(self, stash_id: str, name: str) -> None:
        """Hält den (falls geöffneten) Mini-Viewer beim Tab-Wechsel synchron."""
        if self._raw_data_viewer is None or not self._raw_data_viewer.isVisible():
            return
        payload = self._build_raw_stash_payload(stash_id)
        if payload is not None:
            self._raw_data_viewer.show_payload(stash_id, name, payload)

    def _build_raw_stash_payload(self, stash_id: str) -> dict | None:
        """Setzt Tab-Metadaten (aus der Stash-Liste) und Items (aus dem Item-Cache)
        wieder zu einem vollständigen Objekt zusammen. Dank ``extra="allow"`` in
        den pydantic-Modellen (api/models.py) verlustfrei identisch zu dem, was
        die API tatsächlich liefert — kein separater Rohtext-Cache nötig.
        Bei Spezial-Tabs (MapStash, …) sind die children Teil der Rohdaten."""
        tab = self._find_stash(self._stash_trees.get(self._current_league, []), stash_id)
        if tab is None:
            return None
        items = self._items.get(self._current_league, {}).get(stash_id, [])
        payload = tab.model_dump(mode="json")
        payload["items"] = [item.model_dump(mode="json") for item in items]
        return self._strip_synthetic_keys(payload)

    @staticmethod
    def _strip_synthetic_keys(obj):
        """Von uns gestempelte "poeview_*"-Schlüssel aus den Rohdaten entfernen —
        der Viewer verspricht, zu zeigen, was die API WIRKLICH liefert."""
        if isinstance(obj, dict):
            return {k: MainWindow._strip_synthetic_keys(v)
                    for k, v in obj.items() if not k.startswith("poeview_")}
        if isinstance(obj, list):
            return [MainWindow._strip_synthetic_keys(x) for x in obj]
        return obj

    # --- Hintergrund-Auto-Refresh ---------------------- #

    def _auto_refresh_blocked_reason(self) -> str | None:
        """Grund, warum der nächste Takt des Auto-Modus nichts täte, oder
        ``None``, wenn er normal laufen würde. Von ``_maybe_auto_refresh``
        als Guard genutzt und von ``_refresh_idle_reason`` für die
        Statuszeile — eine Quelle für beides, damit Anzeige und
        tatsächliches Verhalten nie auseinanderlaufen.

        Das sind die Gründe, die NUR für Auto gelten; die für jeden
        taktenden Modus stehen in ``_drive_refresh_mode``."""
        if not self._current_league:
            return "no league selected"
        if self._worker_busy or self._bulk_dialog is not None:
            return "busy"
        if not self._logged_in:
            # Token abgelaufen/ungültig (AuthError, z. B. mitten in der
            # Session) — ohne diese Bremse würde jeder Tick erneut mit dem
            # bereits als ungültig bekannten Token gegen die API laufen und
            # scheitern, real beobachtet über mehrere Minuten alle 40s in
            # Folge (siehe _on_login_required). Manuelle Klicks dürfen es
            # trotzdem versuchen — die zeigen ihr Ergebnis sofort sichtbar.
            return "not logged in"
        if self._current_league_is_archived():
            return "league ended"  # jeder Versuch würde nur scheitern (oder Cache überschreiben)
        if self.worker.rate_limiter.headroom_fraction() < self.AUTO_REFRESH_MIN_HEADROOM:
            return "rate limit budget reserved for manual requests"
        return None

    def _update_auto_refresh_countdown(self) -> None:
        """Sekündlich aktualisierte Anzeige neben dem Auto-Refresh-Zähler:
        Countdown bis zum nächsten Tick, oder der Grund, warum der nächste
        Tick nichts tun wird. ``remainingTime()`` fragt den echten
        Timer-Zustand ab statt eine eigene Restzeit mitzuführen — bleibt so
        auch nach einem Neustart der App/des Timers automatisch korrekt.

        Aktualisiert nebenbei auch das Rate-Limit-Dashboard aus einem reinen
        Snapshot (kein echter Request) — sonst friert die Anzeige während
        einer Auto-Refresh-Pause ein, weil ohne Request auch kein neuer
        Header mehr reinkommt, der sie sonst antreiben würde (Rückfrage
        "Policy-Statusleiste aktualisiert sich während der Pause nicht")."""
        self.dashboard.update_state(*self.worker.rate_limiter.snapshot())
        # Der Sekundentakt ist auch die Gelegenheit, die Mod-Sammlung
        # abzulegen — hoechstens einmal pro Minute und nur, wenn seither
        # etwas dazugekommen ist (§4.52). Ein eigener Timer waere Aufwand
        # fuer nichts.
        self._save_mod_collection()
        self.tree.refresh_age_colors()
        self._update_bulk_label()  # Countdown im Bulk-Dialog weiterzählen
        # Sicherheitsnetz für Single/Stash: falls die Job-Kette (§_drive_
        # refresh_mode) je stockt — etwa weil ein Fehler den erwarteten
        # Erfolgs-Signal-Pfad übersprungen hat —, stößt der ohnehin
        # laufende Sekunden-Timer sie spätestens hier wieder an.
        self._drive_refresh_mode()
        self._update_refresh_status()

    def _on_refresh_mode_changed(self, mode: str) -> None:
        self._refresh_mode = mode.lower()
        self._refresh_mode_pending = False
        self._refresh_mode_next_due = 0.0  # sofort beim Umschalten aktualisieren, nicht erst nach einem Takt
        # _refresh_mode_policy bewusst NICHT zurückgesetzt — siehe
        # Kommentar in _on_league_changed (FALLSTRICKE #48).
        self._refresh_mode_priority_id = None
        self.dashboard.set_paused(self._refresh_mode == "pause")
        self._drive_refresh_mode()

    def _prioritise_selection_in_refresh_mode(self, stash_id: str) -> None:
        """Ein bewusst angeklicktes Fach kommt im Stash-Modus als NÄCHSTES
        dran — es drängelt sich in der Abarbeitungsliste nach vorn, löst
        aber keinen eigenen Request aus.

        Früher übersprang ein Klick den laufenden Takt und feuerte sofort
        (``_kick_refresh_mode_after_selection``). Das war ein Extra-Request
        neben dem gleichmäßigen Takt und hat real mit dazu beigetragen, das
        300s-Fenster auf die Auslöseschwelle zu treiben (FALLSTRICKE #34).
        Der konservative Weg kostet bis zu einen Takt Wartezeit (~11s bei
        30/300s), hält die Anfragerate dafür aber unter allen Umständen
        konstant — egal wie oft und schnell geklickt wird.

        Nur für Cache-Treffer gedacht: bei einem Cache-Miss ist über den
        normalen Auswahl-Pfad ohnehin schon ein (nicht-stiller) Fetch
        unterwegs, eine Vormerkung wäre ein doppelter Request.
        """
        if self._refresh_mode == "stash":
            self._refresh_mode_priority_id = stash_id

    def _pick_single_target(self) -> tuple[str, str, str | None] | None:
        """Aktuell gewählte Zeile für den Single-Modus — Fach oder Charakter,
        gegenseitig exklusiv wie überall sonst (``_current_stash_id`` /
        ``_current_character_name``). Wird bei jedem Kettenglied neu
        ausgewertet, folgt also automatisch, wenn der Nutzer währenddessen
        eine andere Zeile auswählt."""
        if self._current_stash_id is not None:
            return ("stash", self._current_stash_id, self._parent_id_of(self._current_stash_id))
        if self._current_character_name is not None:
            return ("character", self._current_character_name, None)
        return None

    def _pick_stash_mode_candidate(self) -> StashTab | None:
        """Nächster Kandidat für den Stash-Modus: das am längsten nicht
        aktualisierte GEFÜLLTE Fach (Items > 0) — leere Fächer sind
        uninteressant und sollen den Takt nicht mit unnötigen Requests
        blockieren. Läuft, weil der jeweils frisch geladene Kandidat danach
        "jung" ist und erst wieder drankommt, wenn alle anderen gefüllten
        einmal durch waren, quasi endlos rundenweise durch die gefüllten
        Fächer.

        Sobald eine solche Runde vollständig war (`_stash_mode_round_picks`
        erreicht die Anzahl der aktuell gefüllten Fächer), passiert ZWEIERLEI:
        ein zusätzlicher Pick für das nächste noch leere Fach hängt sich an
        (sofern eins existiert), UND `_stash_mode_list_refresh_due` wird für
        den NÄCHSTEN Tick gesetzt — `_drive_refresh_mode` löst daraus einen
        stillen `FetchStashListJob` aus, der Umsortierungen/neue/entfernte
        Fächer aufdeckt, die ein reiner Item-Sweep nie bemerken würde. Danach
        beginnt die Zählung neu. Bewusst kein fester Anteil (z. B. "jeder 10.
        Pick") für beides — die Häufigkeit soll sich automatisch an die
        Truhengröße anpassen. Der Rundlauf durch die leeren Fächer
        (`_stash_mode_coverage_cursor`) folgt der FÄCHERREIHENFOLGE, nicht
        dem Alter: verschiebt der Nutzer im Spiel ein Fach weiter nach
        vorne, rückt es in `_leaf_stashes` ebenso weiter nach vorne und ist
        dadurch beim Rundlauf schneller wieder dran.

        Einmal geladene Remove-only-Fächer (`_is_remove_only_tab`) fallen aus
        diesem Rundlauf raus (Peter, 2026-08-02: "da hier niemals neue Items
        hinzukommen und nur herausgenommen werden können") — sie kommen nur
        noch dran, wenn es sonst KEIN anderes gefülltes Fach gibt. Vor dem
        ersten Laden sind sie ganz normal in ``empty`` und werden über den
        üblichen Rundlauf durch die leeren Fächer trotzdem einmal geladen."""
        if not self._leaf_stashes:
            return None
        # Ein bewusst angeklicktes Fach drängelt sich einmalig nach vorn,
        # ohne einen Extra-Request auszulösen (§_prioritise_selection_in_refresh_mode).
        # Zählt als normaler Pick der laufenden Runde, damit die
        # Leer-Fach-Abdeckung dadurch nicht ins Stocken gerät.
        if self._refresh_mode_priority_id is not None:
            priority_id, self._refresh_mode_priority_id = self._refresh_mode_priority_id, None
            for stash in self._leaf_stashes:
                if stash.id == priority_id:
                    self._stash_mode_round_picks += 1
                    return stash
        item_counts = self._item_counts_for_current_league()
        fehlend = self._missing_stashes.get(self._current_league, set())
        vorhanden = [s for s in self._leaf_stashes if s.id not in fehlend]
        non_empty = [s for s in vorhanden if item_counts.get(s.id)]
        empty = [s for s in vorhanden if not item_counts.get(s.id)]
        regular = [s for s in non_empty if not self._is_remove_only_tab(s)]
        cycle_pool = regular or non_empty

        if cycle_pool and self._stash_mode_round_picks >= len(cycle_pool):
            self._stash_mode_round_picks = 0
            self._stash_mode_list_refresh_due = True
            if empty:
                candidate = empty[self._stash_mode_coverage_cursor % len(empty)]
                self._stash_mode_coverage_cursor += 1
                return candidate
            # Keine leeren Fächer (alles bekannt gefüllt) -> normaler Pick unten.

        league_loaded = self._last_loaded.get(self._current_league, {})

        def sort_key(stash: StashTab) -> tuple[bool, datetime]:
            is_empty = not item_counts.get(stash.id)
            iso = league_loaded.get(stash.id)
            age = self._NEVER_LOADED if iso is None else datetime.fromisoformat(iso)
            return (is_empty, age)

        self._stash_mode_round_picks += 1
        return min(cycle_pool or vorhanden or self._leaf_stashes, key=sort_key)

    def _drive_refresh_mode(self) -> None:
        """Hält Single-/Stash-Modus am Laufen: ein GLEICHMÄSSIGER Takt,
        kein Burst — der Rate-Limit-Gesamtdurchsatz wäre bei beidem
        identisch, aber ein Burst-dann-Warten sähe minutenlang aus wie
        "nichts passiert" (genau das Problem, das wir für Auto schon
        gefixt haben). Für einen einmaligen Sofort-Burst gibt es bereits
        "Load All Tabs".

        Takt kommt aus ``steady_pace_interval_s(self._refresh_mode_policy)``
        — live aus den tatsächlich bekannten Rate-Limit-Regeln berechnet
        (Peters Beobachtung: bei "30 Treffer/300s" wären das rund 10s), mit
        einem konservativen Default, solange noch keine Regel bekannt ist.
        ``_refresh_mode_policy`` ist bewusst der beim EIGENEN letzten Job
        gemerkte Policy-Name, nicht der globale ``rate_limiter._last_policy``
        — sonst hätte ein dazwischengefunkter Request an einen ANDEREN
        Endpunkt (z. B. der normale "Refresh"-Button, der die Charakter-
        LISTE lädt statt eines einzelnen Charakters) kurzzeitig dessen
        Policy eingemischt und den Takt verfälscht (real beobachtet: 35s
        statt der erwarteten ~10s). Ausgelöst wird dieser Timer-artige Takt
        vom 1-Sekunden-Tick in ``_update_auto_refresh_countdown`` — kein
        eigener QTimer nötig. Die Fälligkeit des nächsten Takts setzt nicht
        diese Methode, sondern ``_note_refresh_mode_job_done`` beim Eintreffen
        der Antwort — siehe dort, warum das nicht schon beim Absenden passieren
        darf.

        Anders als Auto (§_auto_refresh_blocked_reason) wird kein festes
        Budget für manuelle Klicks reserviert — der Nutzer hat den Modus
        bewusst gewählt, um den Pool für genau dieses Ziel einzusetzen.
        Eine Obergrenze gibt es trotzdem: ``rate_limiter.pacing_blocked()``
        stoppt den Takt, sobald das Fenster ohnehin schon zu voll ist.
        Ohne sie taktete der Modus stur weiter, während ungetaktete
        Requests (Klicks, Liga-Wechsel, Programmstart) dasselbe Fenster
        mitfüllten — real endete das in 289s Zwangspause
        (FALLSTRICKE #47)."""
        if self._refresh_mode not in self.STEPPING_REFRESH_MODES:
            return  # "pause" heißt: gar keine Hintergrund-Anfragen
        if (self._refresh_mode_pending or not self._logged_in
                or not self._current_league or self._current_league_is_archived()):
            return
        if self._read_only:
            # Zweitinstanz auf demselben Konto (§instance_lock): Der Worker
            # verwürfe jeden Job lautlos (§_skip_read_only) — dann käme aber
            # auch nie die Antwort zurück, die ``_refresh_mode_pending``
            # wieder freigibt, und die Kette stünde für den Rest der Sitzung
            # still. ``_refresh_current_view`` schützt sich aus genau diesem
            # Grund schon selbst; hier gilt es für alle taktenden Modi.
            return
        if self._bulk_dialog is not None:
            # "Load All Tabs" taktet sich selbst durch die ganze Truhe
            # (§ApiWorker._fetch_all_items). Liefe der Modus daneben weiter,
            # verdoppelte sich die Anfragerate und beide zusammen liefen
            # prompt in die 300s-Sperre, die jeder für sich vermeidet.
            return
        if self.worker.rate_limiter.pacing_blocked(self._refresh_mode_policy):
            return
        now = time.monotonic()
        if now < self._refresh_mode_next_due:
            return
        if self._refresh_mode == "single":
            target = self._pick_single_target()
            if target is None:
                return
            kind, ident, parent_id = target
            self._refresh_mode_pending = True
            if kind == "stash":
                self.worker.submit(FetchStashItemsJob(
                    self._current_league, ident, self._current_tab_name,
                    parent_id=parent_id, silent=True))
            else:
                self.worker.submit(FetchCharacterItemsJob(ident, silent=True))
        elif self._refresh_mode == "stash":
            if self._stash_mode_list_refresh_due:
                # Eine Runde durch die gefüllten Fächer ist durch (§_pick_
                # stash_mode_candidate) — jetzt einmalig die Fach-LISTE
                # auffrischen statt eines weiteren Items-Picks, sonst würden
                # Umsortierungen/neue/entfernte Fächer im Spiel nie sichtbar.
                self._stash_mode_list_refresh_due = False
                self._refresh_mode_pending = True
                self.worker.submit(FetchStashListJob(self._current_league, silent=True))
                return
            candidate = self._pick_due_special_parent() or self._pick_stash_mode_candidate()
            if candidate is None:
                return
            self._refresh_mode_pending = True
            self.worker.submit(FetchStashItemsJob(
                self._current_league, candidate.id, candidate.display_name,
                parent_id=candidate.parent, silent=True))
        elif self._refresh_mode == "auto":
            self._maybe_auto_refresh()

    def _maybe_auto_refresh(self) -> None:
        """EIN Schritt des Auto-Modus. Der Modus hat zwei Pflichten und
        erledigt je Takt genau eine, abwechselnd:

        1. Das gerade angezeigte Fach oder den gerade angezeigten
           Charakter, unabhängig vom Alter der Daten, damit die offene
           Ansicht aktuell bleibt. Beide schließen sich gegenseitig aus,
           siehe ``_current_stash_id`` und ``_current_character_name``.
        2. Den Sweep, der nach und nach den Rest der Truhe auffrischt
           (§_pick_auto_sweep_candidate).

        Liefert die Pflicht, die gerade an der Reihe ist, nichts — nichts
        geöffnet bzw. kein Sweep-Kandidat —, übernimmt die andere noch im
        SELBEN Takt, statt ihn ungenutzt verfallen zu lassen.

        **Warum abwechselnd und nicht beides pro Takt (bis 2026-08-21 so):**
        Der Takt kommt aus ``steady_pace_interval_s`` und beschreibt den
        Abstand zwischen zwei REQUESTS, nicht zwischen zwei Ticks. Zwei
        Jobs je Takt wären also der doppelte Durchsatz, den die Rechnung
        zulässt — genau die Art Fehler, die schon zweimal in einer
        300s-Zwangspause endete (FALLSTRICKE #34, #47). Ein Job je Takt
        hält den Modus dagegen exakt in derselben Spur wie Single/Stash.

        **Der alte Doppel-Abruf-Schutz ist damit entfallen:** Früher gingen
        beide Jobs im selben Tick raus, weshalb der Sweep-Kandidat
        ausdrücklich gegen ``_current_stash_id`` geprüft werden musste.
        Jetzt liegt zwischen beiden Pflichten ein voller Takt, in dem das
        offene Fach seinen Zeitstempel bereits aufgefrischt hat — es ist
        danach das JÜNGSTE und wird von beiden Kandidatenauswahlen
        (ältester zuerst) von selbst gemieden. Nur in einer Liga mit einem
        einzigen Fach fallen sie zusammen; dann verhält sich Auto dort wie
        Single, was richtig ist, und nicht wie ein Doppel-Request.

        Zusätzlich zu den Gründen, die für alle taktenden Modi gelten
        (§_drive_refresh_mode), gibt Auto als der "höfliche" Modus noch
        weiteren Anlässen nach — laufender Worker, Notreserve fürs
        Rate-Limit-Budget (§_auto_refresh_blocked_reason).

        Charaktere haben keinen eigenen Sweep. Anders als bei mehreren
        hundert Stash-Tabs ist die Charakterliste klein genug, dass ein
        automatischer Durchlauf keinen Mehrwert brächte; nicht angezeigte
        Charaktere bleiben bis zum nächsten Klick oder einem manuellen
        Refresh per Rechtsklick unverändert."""
        if self._refresh_mode != "auto":
            return
        if self._auto_refresh_blocked_reason() is not None:
            return
        duties = (self._drive_auto_sweep, self._refresh_current_view)
        if not self._auto_next_is_sweep:
            duties = tuple(reversed(duties))
        self._auto_next_is_sweep = not self._auto_next_is_sweep
        for duty in duties:
            if duty():
                return

    def _drive_auto_sweep(self) -> bool:
        """Sweep-Schritt des Auto-Modus — gibt zurück, ob ein Job rausging.

        Ganz vorne steht der Vorrang-Takt der Spezial-Eltern
        (§_pick_due_special_parent) — die stehen in keiner anderen
        Kandidatenauswahl mehr. Danach hat weiterhin die 1-Tag-Regel Vorrang
        (``_pick_auto_refresh_candidate``): noch nie geladene Fächer
        zuerst, danach alles, was älter als einen Tag ist. Erst wenn die
        nichts mehr hergibt, übernimmt der Rundlauf des Stash-Modus
        (``_pick_stash_mode_candidate``, gefüllte Fächer vor leeren,
        Remove-only zuletzt, Fach-Liste am Rundenende).

        Ohne diesen Rückfall stand der Sweep im Alltag schlicht still: In
        Peters Log vom 2026-08-21 ging zwischen 00:14 und 01:30 — 76
        Minuten — kein einziger Sweep-Abruf raus, weil in der
        durchgeladenen Liga jedes Fach jünger als einen Tag war. Auto war
        damit nicht "Single plus Sweep", sondern ein Single ohne Sweep.
        Die 1-Tag-Regel bleibt trotzdem vorne, weil sie eine andere Frage
        beantwortet als der Rundlauf: sie holt Unbekanntes nach, er hält
        Bekanntes frisch."""
        if self._stash_mode_list_refresh_due:
            # Der Rundlauf hat eine volle Runde hinter sich (§_pick_stash_
            # mode_candidate) und will einmalig die Fach-LISTE sehen, sonst
            # bliebe eine im Spiel umsortierte Truhe für immer unentdeckt.
            self._stash_mode_list_refresh_due = False
            self._refresh_mode_pending = True
            self.worker.submit(FetchStashListJob(self._current_league, silent=True))
            return True
        candidate = (self._pick_due_special_parent()
                     or self._pick_auto_refresh_candidate()
                     or self._pick_stash_mode_candidate())
        if candidate is None:
            return False
        self._refresh_mode_pending = True
        self.worker.submit(FetchStashItemsJob(
            self._current_league, candidate.id, candidate.display_name,
            parent_id=candidate.parent, silent=True))
        return True

    def _refresh_current_view(self) -> bool:
        """Lädt das gerade angezeigte Fach oder den gerade angezeigten
        Charakter neu, unabhängig vom Alter der Daten — der gezielte
        (nicht der Sweep-)Teil von ``_maybe_auto_refresh``, gemeinsam
        genutzt mit ``_on_zone_changed`` (§ZoneWatcher). Gibt zurück, ob
        überhaupt etwas angezeigt war, das sich neu laden ließ.

        **Meldet den Abruf beim gleichmäßigen Takt an**
        (``_refresh_mode_pending``). Ohne das wusste der Takt nichts von
        einem Zonenwechsel-Refresh: Der Sekunden-Tick sah seine
        Fälligkeit abgelaufen und keinen laufenden Job — und schickte
        einen ZWEITEN Abruf desselben Ziels hinterher, während der erste
        noch unterwegs war. Im Log vom 2026-08-04 dreimal belegt, jedes
        Mal mit einer Sekunde Abstand und jedes Mal direkt nach einem
        Zonenwechsel (kleinster Abstand im ganzen Fenster: 1 s bei einem
        Sollabstand von 13 s). Der zweite Abruf kann nichts liefern, was
        der erste nicht ohnehin holt, kostet aber Rate-Limit-Kontingent —
        und genau daran fehlte es, als der Takt um 22:54:44 in die
        fünfminütige Zwangspause lief (FALLSTRICKE #64).

        Freigegeben wird die Anmeldung von
        ``_note_refresh_mode_job_done``, das für JEDEN stillen Job läuft,
        unabhängig vom Refresh-Modus."""
        if self._read_only:
            # Der Worker verwürfe den Job ohnehin (§_skip_read_only) — dann
            # käme aber auch nie die Antwort zurück, die die Anmeldung
            # wieder freigibt, und der Takt stünde dauerhaft still.
            return False
        current_id = self._current_stash_id
        if current_id is not None:
            self._refresh_mode_pending = True
            self.worker.submit(FetchStashItemsJob(
                self._current_league, current_id, self._current_tab_name,
                parent_id=self._parent_id_of(current_id), silent=True))
            return True
        if self._current_character_name is not None:
            self._refresh_mode_pending = True
            self.worker.submit(FetchCharacterItemsJob(self._current_character_name, silent=True))
            return True
        return False

    def _sweep_counter_text(self) -> str:
        """Der Sweep-Zähler als "X/Y tabs" — wie viele Truhenfächer der
        Hintergrund-Refresh in dieser Liga schon erwischt hat.

        "Y" ist die Zahl echter Truhenplätze (eindeutige Werte aus
        ``_tab_positions()``), NICHT ``len(self._leaf_stashes)`` — das zählt
        jede Map-/Unique-Sektion einzeln und blähte "Y" real auf 939 statt
        391 tatsächlicher Fächer auf (FALLSTRICKE #36). ``_count_silent_
        refresh`` zählt "X" in derselben Einheit, sonst passt der Bruch nicht."""
        total = len(set(self._tab_positions().values()))
        if not total:
            return ""
        count = self._auto_refresh_counts.get(self._current_league, 0)
        return f"{count}/{total} tabs"

    def _refresh_idle_reason(self) -> str | None:
        """Warum fragt der Hintergrund-Refresh gerade GAR NICHT ab?
        ``None`` heißt "er fragt" (bzw. wartet nur auf seinen nächsten
        Takt, was etwas anderes ist als gar nicht zu fragen).

        Eine Quelle für zwei Verwerter: die Statuszeilen-Beschriftung
        (``_refresh_state_text``) und die Buchführung hinter "unchanged
        for X" (``_tick_unchanged_accounting``). Die beiden dürfen sich
        nicht widersprechen — genau das war am 2026-08-04 der Fehler:
        Die Anzeige sagte korrekt "waiting for rate-limit headroom",
        während "unchanged for" die Pause trotzdem als geprüfte Zeit
        mitzählte."""
        if not self._current_league:
            return "no league selected"
        if self._refresh_mode == "pause":
            return "Pause — no background requests"
        if self._refresh_mode == "auto":
            # Auto gibt zusätzlich zum gemeinsamen Takt-Grund unten noch
            # eigenen Anlässen nach (Worker beschäftigt, Notreserve fürs
            # Budget) — die gehören genauso ins Label, sonst zählt
            # "unchanged for X" eine Pause als geprüfte Zeit mit.
            reason = self._auto_refresh_blocked_reason()
            if reason is not None:
                return f"Auto-refresh paused ({reason})"
        # Pausiert der Takt wegen zu vollen Fensters, gehört genau das
        # ins Label — ein weiterlaufender Countdown, der bei 0s stehen
        # bleibt, sähe wieder wie ein Hänger aus (§pacing_blocked).
        if self.worker.rate_limiter.pacing_blocked(self._refresh_mode_policy):
            mode_name = self._refresh_mode_combo.currentText()
            return f"{mode_name} — waiting for rate-limit headroom"
        return None

    def _refresh_state_text(self) -> str:
        """Was der Hintergrund-Refresh gerade tut — bzw. warum nicht."""
        if not self._current_league:
            return ""
        idle = self._refresh_idle_reason()
        if idle is not None:
            return idle
        mode_name = self._refresh_mode_combo.currentText()
        seconds = max(0, round(self._refresh_mode_next_due - time.monotonic()))
        ziel = self._refresh_target_text()
        return f"{mode_name} — {ziel}next update in {seconds}s"

    def _refresh_target_text(self) -> str:
        """Was der Takt aktuell hält, für die Statuszeile (§4.70) — der
        Stash-Modus geht reihum durch alle Fächer und hat kein festes."""
        ziel = self._pick_single_target()
        if ziel is None or self._refresh_mode not in ("single", "auto"):
            return ""
        name = ziel[1] if ziel[0] == "character" else f'tab "{self._current_tab_name}"'
        if len(name) > 30:
            name = name[:29] + "…"
        return f"{name} + other tabs — " if self._refresh_mode == "auto" else f"{name} — "

    def _update_refresh_status(self) -> None:
        """Zustand und Sweep-Zähler in EINER Anzeige (Peter, 2026-08-04:
        "für Punkt 2 geht uns langsam der Platz aus"). Vorher zwei
        Segmente nebeneinander, die sich teilweise dasselbe sagten:
        "Auto-refresh: 0 of 94 stash tabs updated | Refresh mode: Single
        — next update in 1s" ist jetzt "Single — next update in 1s ·
        0/94 tabs"."""
        parts = [text for text in (self._refresh_state_text(),
                                   self._sweep_counter_text()) if text]
        self._refresh_status_label.setText("  ·  ".join(parts))

    # Noch nie geladene Tabs zählen als "unendlich alt" — sie kommen vor
    # jedem tatsächlich datierten Tab dran (siehe _pick_auto_refresh_candidate).
    _NEVER_LOADED = datetime.min.replace(tzinfo=timezone.utc)

    @staticmethod
    def _is_remove_only_tab(stash: StashTab) -> bool:
        """GGGs Zusatz-Hinweis " (Remove-only)" steckt im `name`-Feld selbst
        (siehe `models.is_ggg_suffix`), sowohl bei Top-Level-Fächern als auch
        bei Unique-Stash-Kindern — ein solches Fach kann nur noch schrumpfen,
        nie wachsen (Peter, 2026-08-02: "da hier niemals neue Items
        hinzukommen und nur herausgenommen werden können"). Genutzt von
        `_pick_auto_refresh_candidate` UND `_pick_stash_mode_candidate`, um
        solche Fächer beim Refresh nachrangig zu behandeln."""
        return "remove-only" in stash.name.lower()

    @staticmethod
    def _special_parents(stashes: list[StashTab]) -> list[StashTab]:
        """Spezial-Tabs (MapStash/UniqueStash) mit bereits entdeckten Kindern
        einsammeln — das Gegenstück zu ``_flatten_stashes``, das genau diese
        Knoten überspringt. Ordner werden durchlaufen (ein Spezial-Tab kann
        in einem Ordner stecken, Peters "Uniq" liegt im Ordner "Special");
        unterhalb eines Spezial-Tabs gibt es keine weiteren Container."""
        found: list[StashTab] = []
        for stash in stashes:
            if stash.is_folder:
                found.extend(MainWindow._special_parents(stash.children))
            elif stash.children:
                found.append(stash)
        return found

    def _pick_due_special_parent(self) -> StashTab | None:
        """Fälliger Spezial-Eltern-Tab (älter als SPECIAL_PARENT_REFRESH_AGE),
        der älteste zuerst — oder None, wenn keiner fällig ist.

        Läuft in beiden Sweep-Treibern VOR der normalen Kandidatenwahl:
        Spezial-Eltern stehen nicht in ``_leaf_stashes`` und würden sonst nie
        wieder abgerufen (real beobachtet: Peters Unique-Tab stand 7 Tage auf
        demselben Zeitstempel, während seine Unter-Fächer im Takt liefen —
        ein NEUES Unter-Fach hätte der Sweep nie entdeckt). Der Abruf eines
        Eltern-Tabs liefert nur die Kinderliste und läuft über den normalen
        ``_on_stash_children``-Pfad, der auch den Zeitstempel setzt — damit
        stimmt nebenbei die Alters-Anzeige im Baum wieder. Ein Fach, das GGG
        mit 404 beantwortet, bleibt außen vor (§4.50, dieselbe Regel wie in
        den anderen Pickern)."""
        tree = self._stash_trees.get(self._current_league)
        if not tree:
            return None
        league_loaded = self._last_loaded.get(self._current_league, {})
        fehlend = self._missing_stashes.get(self._current_league, set())
        now = datetime.now(timezone.utc)
        due: list[tuple[datetime, StashTab]] = []
        for stash in self._special_parents(tree):
            if stash.id in fehlend:
                continue
            iso = league_loaded.get(stash.id)
            loaded_at = self._NEVER_LOADED if iso is None else datetime.fromisoformat(iso)
            if now - loaded_at >= self.SPECIAL_PARENT_REFRESH_AGE:
                due.append((loaded_at, stash))
        if not due:
            return None
        return min(due, key=lambda pair: pair[0])[1]

    def _pick_auto_refresh_candidate(self) -> StashTab | None:
        """Ältester Tab der aktuellen Liga — inkl. noch nie geladener Tabs (⬇).

        Noch nie geladene Tabs gelten als "unendlich alt" und werden immer
        als Kandidat betrachtet (die 1-Tag-Schonfrist gilt nur für bereits
        bekannte Daten — es gibt nichts zu schonen, wenn noch gar keine
        Daten da sind). So füllt sich der Stash über die Zeit von selbst,
        ohne dass 391 Tabs einzeln angeklickt werden müssen.
        Remove-only-Fächer (`_is_remove_only_tab`) werden nachrangig behandelt
        — nur falls es sonst keinen anderen Kandidaten gibt, kommen sie doch dran.
        """
        league_loaded = self._last_loaded.get(self._current_league, {})
        fehlend = self._missing_stashes.get(self._current_league, set())
        now = datetime.now(timezone.utc)
        candidates: list[tuple[datetime, StashTab]] = []
        for stash in self._leaf_stashes:
            # Ein Fach, das GGG mit 404 beantwortet, gilt als nie geladen und
            # wäre damit für immer der älteste Kandidat — der Rundlauf käme
            # an kein anderes Fach mehr heran (§4.50).
            if stash.id in fehlend:
                continue
            iso = league_loaded.get(stash.id)
            if iso is None:
                candidates.append((self._NEVER_LOADED, stash))
                continue
            loaded_at = datetime.fromisoformat(iso)
            if now - loaded_at >= self.AUTO_REFRESH_MIN_AGE:
                candidates.append((loaded_at, stash))
        if not candidates:
            return None
        preferred = [pair for pair in candidates if not self._is_remove_only_tab(pair[1])]
        pool = preferred or candidates
        return min(pool, key=lambda pair: pair[0])[1]  # älteste (bzw. nie geladene) zuerst

    # ------------------------------------------------------------------ #

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_window_layout()
        # Das schmale Edge-Fenster gehört zu PoE-VIEW2 und geht mit zu.
        if self._compact_browser is not None:
            self._compact_browser.close()
        if self._kills_popup is not None:
            self._kills_popup.close()
        if self._find_overlay is not None:
            self._find_overlay.close()
        self._map_key.stop()            # gibt die Taste an Windows zurück
        if self._go_button is not None:
            self._go_button.close()
        if self._map_note is not None:
            self._map_note.close()
        # Ein offenes Zonen-Fenster geht mit dem Hauptfenster zu, ohne
        # ``finished`` zu senden — sein Stand wird deshalb hier gesichert.
        zonen = getattr(self, "_zone_table_dialog", None)
        if zonen is not None and zonen.isVisible():
            self._save_zone_table_state(zonen)
        save_open_windows(self)
        if self._raw_data_viewer is not None:
            self._raw_data_viewer.close()
        if self._poe2_viewer is not None:
            self._poe2_viewer.close()
        for extra in extras.all_extras():
            extra.close()
        # Die Login-Dialoge hängen als Kinder am Hauptfenster (§4.47) und
        # gingen mit ihm ohnehin zu. Ausdrücklich schließen kostet nichts
        # und macht die Absicht sichtbar, statt sie Qts Aufräumen zu
        # überlassen.
        self._close_login_prompts()
        self._save_mod_collection(force=True)
        self.worker.stop()
        if not self.worker.wait(3000):
            log.warning("ApiWorker reagierte nicht innerhalb von 3s auf stop() — erzwinge Beendigung.")
            self.worker.terminate()
            self.worker.wait(1000)
        # Erst jetzt, nach dem letzten möglichen `_persist_cache()`: Der
        # Schreiber läuft als Daemon-Thread und stürbe sonst mit dem
        # Prozess, mitsamt dem zuletzt angeforderten Stand. Vor der
        # Freigabe der Konto-Sperre, denn bis dahin gehört die Datei uns.
        if not self._cache_writer.flush():
            log.warning("Daten-Cache: Der letzte Speicherstand war beim Beenden "
                        "noch nicht geschrieben — die Datei enthält einen etwas "
                        "älteren Stand.")
        # Nach dem Worker: Solange noch ein Job laufen könnte, gehört das
        # Konto dieser Instanz. Ein Prozessende gäbe die Sperre ohnehin
        # frei — ausdrücklich freigeben lässt aber ein zweites Fenster
        # sofort weiterarbeiten, statt erst nach dem Beenden des ganzen
        # Programms.
        if self._account_lock is not None:
            self._account_lock.release()
            self._account_lock = None
        event.accept()
