"""Pytest-Setup: Qt läuft in Tests headless (kein echtes Display nötig)."""

import os
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    yield QApplication.instance() or QApplication([])


@pytest.fixture(scope="session", autouse=True)
def _immer_eine_qt_anwendung():
    """Auch für Tests, die ``qapp`` vergessen: Ohne Anwendung bricht schon
    ein ``QPixmap`` den ganzen Prozess ab. Sonst fällt das nur auf, wenn so
    ein Test als erster seines Blocks dran ist (FALLSTRICKE #119). Nicht
    über ``qapp``, das manche Module enger gefasst überschreiben."""
    yield QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _isolated_local_state(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """Isoliert MainWindow() von echtem lokalem State: OAuth-Token (FALLSTRICKE #6),
    data-cache.json, ui-settings.ini (Spalten-Sichtbarkeit) und dem
    RePoE-Download (§4.53)."""
    monkeypatch.setattr("poe_view.services.token_store.load_token", lambda: None)
    # Kein Test tippt je in das laufende Spiel (§game_command).
    monkeypatch.setattr("poe_view.ui.game_command._send",
                        lambda folge: pytest.fail("Ein Test wollte Tasten senden"))
    monkeypatch.setattr("poe_view.services.data_cache._CACHE_FILE",
                        tmp_path / "unused-data-cache.json")
    # _settings() baut den Pfad bei jedem Aufruf aus config.APP_DATA_DIR —
    # deshalb reicht das Patchen des Modul-Globals hier aus.
    monkeypatch.setattr("poe_view.config.APP_DATA_DIR", tmp_path / "appdata")
    # Kein Test legt einen Ordner in den echten Dokumenten an (Speichern der
    # Prioritätenlisten, §ui/slot_priorities.list_folder).
    monkeypatch.setattr("poe_view.ui.slot_priorities._documents_dir",
                        lambda: tmp_path / "Documents")
    # LOG_DIR ist dagegen eine KONSTANTE, einmal beim Import aus dem
    # UNGEPATCHTEN APP_DATA_DIR berechnet (config.py: "LOG_DIR =
    # APP_DATA_DIR / 'logs'") — das Patchen von APP_DATA_DIR oben ändert
    # daran nichts mehr. Ohne diese Zeile hätte jeder Test, der eine
    # Charakter-Aktualisierung simuliert, ``gem_xp_log.append()`` in Peters
    # ECHTEN Log-Ordner schreiben lassen (dieselbe Falle wie bei
    # ``cache_backup``, die dort sechs Fremddateien verursacht hat, siehe
    # ``services/cache_backup.py``).
    monkeypatch.setattr("poe_view.config.LOG_DIR", tmp_path / "appdata" / "logs")
    # Ebenso eingefroren. Dass es keine weiteren solchen Pfade gibt, prüft
    # tests/test_isolation.py über alle Module.
    monkeypatch.setattr("poe_view.config.ICON_CACHE_DIR", tmp_path / "appdata" / "icon-cache")
    # Die Gem-XP-Mitschrift lässt sich per Umgebungsvariable ein- und
    # ausschalten (§gem_xp_log.enabled). Steht die auf einem Entwickler-
    # rechner gesetzt, würde sie sonst hineinregieren und Tests je nach
    # Umgebung anders ausgehen lassen — Tests bestimmen ihren Zustand
    # selbst.
    monkeypatch.delenv("POEVIEW_GEM_XP_LOG", raising=False)
    # Dasselbe für die Beute-Mitschrift (§zone_loot_log.enabled).
    monkeypatch.delenv("POEVIEW_ZONE_LOOT_LOG", raising=False)
    # MainWindow() reiht bei jedem Start einen FetchModKnowledgeJob ein
    # (§4.53) — ohne diese Zeile würde JEDER Test, der ein MainWindow()
    # baut, echt gegen repoe-fork.github.io abrufen (der Cache in
    # tmp_path ist immer leer, also nie "fresh"). fetch() als
    # Fehlschlag simulieren reicht: ensure_fresh() greift dann nie zum
    # Netz, build() findet nichts und liefert None — schnell und
    # deterministisch, kein Verhalten der App wird dadurch verändert
    # (ein echter Offline-Start ohne Cache liefert genau dasselbe None).
    monkeypatch.setattr("poe_view.services.mod_knowledge.fetch", lambda http=None: False)
    # Dasselbe für die Baumdaten von GGG (§passive_tree), die im selben Job
    # mitkommen — rund 13 MB, die kein Test laden soll.
    monkeypatch.setattr("poe_view.services.passive_tree.fetch", lambda http=None: False)
    # Und RePoEs Gem-Daten (§4.63), im selben Job — rund 14 MB.
    monkeypatch.setattr("poe_view.services.gem_knowledge.fetch", lambda http=None: False)
    # Und die Unique-Fassungen von Path of Building (§4.74), ebenfalls im
    # selben Job — gut 20 Dateien von GitHub.
    monkeypatch.setattr("poe_view.services.unique_variants.fetch", lambda http=None: False)
    # Kein Abruf bei pobb.in/pastebin (§pob_import): Wer einen Build aus
    # dem Netz braucht, reicht einen eigenen Client mit MockTransport herein.
    def _kein_netz(request):
        raise httpx.ConnectError("Testsuite: kein Netz für pob_import", request=request)
    monkeypatch.setattr("poe_view.services.pob_import._http",
                        lambda: httpx.Client(transport=httpx.MockTransport(_kein_netz)))
    # Kein Gong aus der Testsuite (§kills_reminder): Ein Test, der die
    # Erinnerung einschaltet, soll prüfen, DASS sie klingt, nicht klingen.
    monkeypatch.setattr("poe_view.ui.kills_reminder.play_gong", lambda: None)
    # Ebenso kein Orgelbass für gute Funde (§4.66).
    monkeypatch.setattr("poe_view.ui.good_find_sound.play", lambda: None)
    # ... und kein Blick auf ein echtes, gerade laufendes Spielfenster:
    # Ob PoE nebenher offen ist, darf kein Testergebnis ändern.
    monkeypatch.setattr("poe_view.ui.kills_reminder.game_window_rect", lambda: None)


# --- Kein Abruf-Thread überlebt seinen Test (FALLSTRICKE #110) ------------- #
# Jedes MainWindow startet beim Aufbau seinen ``ApiWorker``. Ließ ein Test
# ihn laufen, endete pytest nach "alle bestanden" mit 0xC0000409 (Git Bash:
# 127): Qt bricht beim Beenden hart ab, wenn ein laufender QThread zerstört
# wird — ohne Meldung und ohne Hinweis auf den Test. Deshalb nach JEDEM
# Test: noch laufende Abruf-Threads anhalten und den Test beim Namen nennen.

_ABRUF_THREADS: weakref.WeakSet = weakref.WeakSet()


@pytest.fixture(scope="session", autouse=True)
def _abruf_threads_merken():
    from poe_view.services.api_worker import ApiWorker
    echt = ApiWorker.__init__

    def merken(self, *args, **kwargs):
        echt(self, *args, **kwargs)
        _ABRUF_THREADS.add(self)

    ApiWorker.__init__ = merken
    yield
    ApiWorker.__init__ = echt


def _laeuft(thread) -> bool:
    try:
        return thread.isRunning()
    except RuntimeError:                  # Qt-Objekt schon weg
        return False


@pytest.fixture(autouse=True)
def _kein_abruf_thread_bleibt_laufen():
    yield
    laufend = [t for t in list(_ABRUF_THREADS) if _laeuft(t)]
    for thread in laufend:
        thread.stop()
        thread.wait(5000)
    if laufend:
        pytest.fail(f"{len(laufend)} Abruf-Thread(s) liefen nach dem Test weiter — "
                    "worker.stop() und worker.wait() fehlen (FALLSTRICKE #110).",
                    pytrace=False)


# --- Kein Delve-Zeitgeber feuert in einen späteren Test (FALLSTRICKE #122) - #
# Ein Delve-Fenster, das ein Test nur baut und nie zeigt, lebt nach dem Test
# weiter, und sein ``hideEvent`` (das im Programm alles anhält) kommt nie.
# Der 5-s-Zeitgeber "keine Antwort auf /kills" feuerte dann im nächsten
# Test, der die Ereignisschleife dreht, und blendete dort eine ``Notice``
# ein — offscreen wird sie trotz ``WA_ShowWithoutActivating`` das aktive
# Fenster. Ein Tooltip-Test fiel dadurch, aber nur im Einzelprozess mit
# genug Tests dazwischen. Deshalb nach JEDEM Test: alle Zeitgeber der
# Delve-Fenster anhalten und Ring und Hinweis ausblenden.

def _delve_fenster_anhalten() -> None:
    import sys
    delve_window = sys.modules.get("poe_view.ui.delve_window")
    if delve_window is None:            # noch nie geladen: kein Fenster da
        return
    from PySide6.QtCore import QTimer

    from poe_view.ui.delve_ring import CursorRing, Notice
    for fenster in QApplication.topLevelWidgets():
        if isinstance(fenster, (delve_window.DelveWindow, CursorRing, Notice)):
            for zeitgeber in fenster.findChildren(QTimer):
                zeitgeber.stop()
            fenster.hide()


@pytest.fixture(autouse=True)
def _kein_delve_zeitgeber_bleibt_laufen():
    yield
    _delve_fenster_anhalten()
