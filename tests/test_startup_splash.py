"""Startfenster (ARCHITEKTUR §4.64).

Peter, 2026-12-12: "Mir ist aufgefallen, dass der Start des Programms
relativ lange dauert. Hier könnten wir ein kleines Startfenster öffnen,
welches anzeigt, was gerade im Hintergrund geschieht." """

from __future__ import annotations

import logging

from PySide6.QtCore import QTimer

from poe_view.api.models import Item
from poe_view.services import data_cache
from poe_view.ui import startup_splash
from poe_view.ui.main_window import MainWindow
from poe_view.ui.startup_splash import SEGMENTE, STEPS, StartupSplash


def test_the_main_window_reports_every_step_in_order(qapp) -> None:
    """Jeder Schritt in ``STEPS`` kommt genau einmal und in dieser
    Reihenfolge — fehlt ein Haken in ``MainWindow.__init__``, bliebe die
    Anzeige auf dem vorigen Schritt stehen, während der lange läuft."""
    gemeldet: list[str] = []
    win = MainWindow(progress=gemeldet.append)
    try:
        assert gemeldet == list(STEPS)
    finally:
        win.worker.stop()
        win.worker.wait(5000)


def test_the_loading_step_comes_before_the_cache_is_read(qapp, monkeypatch) -> None:
    """Der langsamste Schritt (Cache laden, §4.64) muss angekündigt sein,
    BEVOR er läuft — sonst steht dort noch "Starting…"."""
    reihenfolge: list[str] = []
    orig = MainWindow._restore_cached_data

    def laden(self):
        reihenfolge.append("cache")
        return orig(self)
    monkeypatch.setattr(MainWindow, "_restore_cached_data", laden)
    win = MainWindow(progress=reihenfolge.append)
    try:
        assert reihenfolge[:2] == ["Loading saved data…", "cache"]
    finally:
        win.worker.stop()
        win.worker.wait(5000)


def test_step_shows_text_and_count(qapp) -> None:
    s = StartupSplash()
    assert s.status_label.text() == "Starting…" and s.count_label.text() == ""
    s.step(STEPS[1])
    assert s.status_label.text() == STEPS[1]
    assert s.count_label.text() == f"Step 2 of {len(STEPS)}"
    s.close()


def test_step_does_not_run_pending_timers(qapp) -> None:
    """``step`` läuft mitten in ``MainWindow.__init__``. Arbeitete es die
    Ereignisse ab, liefen dort schon gestellte Timer (etwa
    ``_seed_mod_collection_slice``) gegen eine halb aufgebaute Oberfläche."""
    s = StartupSplash()
    s.show_centered()
    gelaufen: list[bool] = []
    QTimer.singleShot(0, lambda: gelaufen.append(True))
    s.step(STEPS[0])
    assert gelaufen == []
    s.close()
    qapp.processEvents()                 # den Timer nicht für den nächsten Test liegen lassen


def test_finish_closes_and_logs_each_step(qapp, caplog) -> None:
    caplog.set_level(logging.INFO, logger=startup_splash.__name__)
    s = StartupSplash()
    s.show_centered()
    s.step(STEPS[0])
    s.step(STEPS[3])
    s.finish()
    assert not s.isVisible()
    zeile = caplog.records[-1].getMessage()
    assert zeile.startswith("Start: Hauptfenster nach ")
    assert "Loading saved data " in zeile and "Building window " in zeile


def test_the_dimmed_count_stays_readable(qapp) -> None:
    """Gedämpft, aber lesbar: mindestens 4,5:1 gegen den Fenstergrund."""
    s = StartupSplash()

    def lum(c):
        teile = [x / 255 for x in (c.red(), c.green(), c.blue())]
        teile = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in teile]
        return 0.2126 * teile[0] + 0.7152 * teile[1] + 0.0722 * teile[2]
    grund = s.palette().color(s.palette().ColorRole.Window)
    hell, dunkel = sorted((lum(s.dim_color()), lum(grund)), reverse=True)
    assert (hell + 0.05) / (dunkel + 0.05) >= 4.5
    assert s.dim_color() != s.palette().color(s.palette().ColorRole.WindowText)
    s.close()


def test_main_shows_the_splash_until_the_window_stands(monkeypatch) -> None:
    """Verdrahtung in ``main.main``: Startfenster vor dem Hauptfenster,
    Schritte gehen ans Startfenster, geschlossen erst NACH ``show()``."""
    import main
    import poe_view.ui.main_window as mw

    ablauf: list[str] = []

    class Splash:
        def show_centered(self):
            ablauf.append("splash")

        def step(self, text):
            ablauf.append(f"step:{text}")

        def fraction(self, anteil):
            ablauf.append(f"fraction:{anteil}")

        def finish(self):
            ablauf.append("finish")

    class Fenster:
        def __init__(self, progress, progress_fraction):
            progress("Loading saved data…")
            progress_fraction(0.5)

        def show(self):
            ablauf.append("show")

        def ask_about_new_extras(self):
            ablauf.append("extras")

    class App:
        def __init__(self, argv):
            pass

        def setApplicationName(self, name):
            pass

        def setWindowIcon(self, icon):
            pass

        def exec(self):
            return 0

    monkeypatch.setattr(main, "_setup_logging", lambda: None)
    monkeypatch.setattr(main, "_install_crash_logging", lambda: None)
    monkeypatch.setattr(main, "QApplication", App)
    monkeypatch.setattr(main, "StartupSplash", Splash)
    monkeypatch.setattr(mw, "MainWindow", Fenster)
    # Der Umzug in ``cache`` kommt zuerst: Das Fenster liest beim Aufbau
    # schon daraus (§cache_folder).
    monkeypatch.setattr(main.cache_folder, "move_old_caches", lambda: ablauf.append("umzug"))
    # Die Frage nach neuen Extras hielte den Start an, deshalb zuletzt (§4.88).
    monkeypatch.setattr(main.QTimer, "singleShot", lambda ms, aufruf: aufruf())
    assert main.main() == 0
    assert ablauf == ["umzug", "splash", "step:Loading saved data…", "fraction:0.5",
                      "show", "finish", "extras"]


def test_the_bar_fills_by_fraction_and_starts_over_with_each_step(qapp) -> None:
    """Zehn Abschnitte je Schritt (Peter, 2026-12-12)."""
    s = StartupSplash()
    s.show_centered()
    assert s.bar.isVisible()                     # sitzt wirklich im Fenster
    assert s.bar.y() > s.status_label.y()        # unter dem Schritt-Text
    s.step(STEPS[0])
    assert s.bar.filled == 0
    s.fraction(0.55)
    assert s.bar.filled == 5
    s.fraction(0.999)
    assert s.bar.filled == SEGMENTE - 1           # erst ganz voll, wenn fertig
    s.fraction(1.0)
    assert s.bar.filled == SEGMENTE
    s.step(STEPS[-1])                            # wieder ein Schritt mit Anteilen
    assert s.bar.filled == 0
    s.close()


def test_the_bar_is_painted_with_full_and_empty_segments(qapp) -> None:
    """Das gemalte Bild, nicht nur der Zähler: links volle, rechts leere
    Abschnitte, dazwischen der Grund."""
    s = StartupSplash()
    s.fraction(0.3)
    bild = s.bar.grab().toImage()          # Breite gibt das Layout vor
    breite = (bild.width() - 3 * (SEGMENTE - 1)) / SEGMENTE
    voll = bild.pixelColor(int(breite / 2), 4)
    leer = bild.pixelColor(int(9 * (breite + 3) + breite / 2), 4)
    assert voll == s.bar.full_color()
    assert leer == s.bar.empty_color()
    assert voll != leer
    s.close()


def test_loading_the_cache_reports_its_progress(tmp_path) -> None:
    """Gut ein Viertel nach dem JSON, dann je 500 geprüfte Items, am Ende
    1.0 — steigend, damit der Balken nie zurückspringt."""
    daten = data_cache.CachedData()
    daten.account_name = "PeterM"
    daten.items_by_league = {"Standard": {"tab1": [
        Item.model_validate({"typeLine": f"Chaos Orb {i}", "baseType": "Chaos Orb"})
        for i in range(1200)]}}
    pfad = tmp_path / "cache.json"
    data_cache.save(daten, pfad)
    gemeldet: list[float] = []
    assert data_cache.load(pfad, on_progress=gemeldet.append) is not None
    assert gemeldet[0] == data_cache._JSON_SHARE and gemeldet[-1] == 1.0
    assert len(gemeldet) == 4                      # 0.25, 500, 1000, 1.0
    assert gemeldet == sorted(gemeldet)


def test_the_main_window_passes_cache_progress_to_the_loading_step(qapp) -> None:
    from PySide6.QtCore import QSettings

    from poe_view import config

    daten = data_cache.CachedData()
    daten.account_name = "PeterM"
    data_cache.save(daten, data_cache.path_for("PeterM"))
    QSettings(str(config.APP_DATA_DIR / "ui-settings.ini"),
              QSettings.Format.IniFormat).setValue("account/last_active", "PeterM")
    ablauf: list = []
    win = MainWindow(progress=ablauf.append, progress_fraction=ablauf.append)
    try:
        laden = ablauf.index("Loading saved data…")
        assert ablauf[laden + 1:laden + 3] == [data_cache._JSON_SHARE, 1.0]
        assert ablauf[laden + 3] == "Backing up saved data…"
    finally:
        win.worker.stop()
        win.worker.wait(5000)


def test_zone_tracking_reports_thirds_only_during_start(qapp, tmp_path) -> None:
    """Drei Lesedurchgänge durch die Client.txt, je ein Drittel. Nach dem
    Start (Settings-Dialog) gibt es kein Startfenster mehr — dann bleibt
    es still."""
    log_datei = tmp_path / "Client.txt"
    log_datei.write_text("", encoding="utf-8")
    gemeldet: list[float] = []
    win = MainWindow(progress_fraction=gemeldet.append)
    try:
        gemeldet.clear()
        win._apply_zone_watcher_config(True, str(log_datei))
        assert gemeldet == []
        win._start_fraction = gemeldet.append
        win._apply_zone_watcher_config(True, str(log_datei))
        assert gemeldet == [1 / 3, 2 / 3, 1.0]
    finally:
        win._apply_zone_watcher_config(False, "")
        win.worker.stop()
        win.worker.wait(5000)


def test_the_bar_repaints_only_when_a_segment_is_added(qapp, monkeypatch) -> None:
    """Beim Cache-Laden kommen rund 120 Meldungen — gemalt wird nur, wenn
    ein Abschnitt dazukommt."""
    s = StartupSplash()
    s.show_centered()
    gemalt: list[int] = []
    monkeypatch.setattr(s.bar, "repaint", lambda: gemalt.append(s.bar.filled))
    for anteil in (0.31, 0.32, 0.39, 0.41, 0.41):
        s.fraction(anteil)
    assert gemalt == [3, 4]
    s.close()


def test_short_steps_show_a_full_bar_at_once(qapp) -> None:
    """Peter, 2026-12-12: "Mach den Balken bei den kurzen Abschnitten
    gleich zu 100% voll, das sieht schneller aus." Nur die Schritte mit
    eigenem Fortschritt beginnen leer."""
    s = StartupSplash()
    gefuellt = []
    for text in STEPS:
        s.step(text)
        gefuellt.append(s.bar.filled)
    # Laden und Zonen-Beobachtung melden Anteile (siehe die Tests oben),
    # Sicherung, Mod-Sammlung und Fensteraufbau nicht.
    assert gefuellt == [0, SEGMENTE, SEGMENTE, SEGMENTE, 0]
    s.close()

