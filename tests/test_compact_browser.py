"""Schmales Edge-Fenster für die Rechtsklick-Links (poe_view/ui/compact_browser.py).

Edge selbst startet hier nie: ``Popen`` und die Fensteraufrufe sind
ersetzt. Was Edge wirklich tut (Größe nur mit eigenem Profil, zweites
Fenster ignoriert sie), ist im Modul-Docstring gemessen."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QRect

from poe_view import config
from poe_view.api.models import Item
from poe_view.ui import compact_browser, external_tools
from poe_view.ui.compact_browser import (CompactBrowser, Place, on_screen, place_beside,
                                         split_old_place, usable_saved)

SCREEN = QRect(0, 0, 2560, 1440)


# --- Platz neben dem Hauptfenster ------------------------------------------ #

def test_the_window_goes_right_of_the_main_window_at_its_height() -> None:
    assert place_beside(QRect(100, 50, 1400, 1000), SCREEN, 480) == QRect(1500, 50, 480, 1000)


def test_without_room_on_the_right_it_goes_left() -> None:
    assert place_beside(QRect(1000, 50, 1400, 1000), SCREEN, 480) == QRect(520, 50, 480, 1000)


def test_without_room_on_either_side_it_sits_at_the_right_screen_edge() -> None:
    assert place_beside(QRect(0, 0, 2560, 1440), SCREEN, 480) == QRect(2080, 0, 480, 1440)


def test_the_default_width_is_the_one_peter_dragged() -> None:
    """480 px schob poewikis Seitenleiste über den Inhalt; Peter zog das
    Fenster auf 1202 px sichtbar, gemerkt als 1216 mit Rändern."""
    assert place_beside(QRect(100, 50, 1000, 1000), SCREEN).width() == 1216


def test_the_height_is_cut_to_the_screen() -> None:
    rect = place_beside(QRect(100, 600, 1000, 1400), SCREEN)
    assert rect.top() == 600 and rect.bottom() == SCREEN.bottom()


def test_a_saved_place_only_counts_while_it_is_mostly_on_a_screen() -> None:
    assert usable_saved(QRect(1500, 50, 480, 1000), [SCREEN])
    # Monitor abgesteckt: Platz liegt nun daneben.
    assert not usable_saved(QRect(-2000, 50, 480, 1000), [SCREEN])
    assert not usable_saved(None, [SCREEN])
    assert not usable_saved(QRect(0, 0, 20, 20), [SCREEN])


# --- Startzeile ------------------------------------------------------------ #

def test_the_launch_uses_an_own_profile_under_the_app_data_dir() -> None:
    """Nur mit eigenem Profil hält Edge Größe und Lage ein (gemessen)."""
    args = compact_browser.launch_args(Path("C:/Edge/msedge.exe"), "https://example.test/a",
                                       QRect(10, 20, 480, 900), compact_browser.profile_dir())
    assert args[0] == str(Path("C:/Edge/msedge.exe"))
    assert "--app=https://example.test/a" in args
    assert "--window-position=10,20" in args and "--window-size=480,900" in args
    assert f"--user-data-dir={config.cache_dir() / 'edge-window'}" in args
    # Die Test-Fixture biegt APP_DATA_DIR um — der Pfad muss ihr folgen.
    assert "appdata" in str(compact_browser.profile_dir())


def test_the_launch_keeps_the_profile_off_any_account() -> None:
    """Ohne diese Schalter meldete Edge das Profil mit Peters Konto an und
    spielte Add-ons, Passwörter und Verlauf hinein (FALLSTRICKE #124)."""
    args = compact_browser.launch_args(Path("msedge.exe"), "https://example.test/a",
                                       QRect(10, 20, 480, 900), compact_browser.profile_dir())
    assert "--disable-features=msImplicitSignin" in args
    assert "--disable-sync" in args
    # Add-ons sind erlaubt (Peter: "AdBlock und Co. wären schon gut") —
    # selbst installiert, ohne Synchronisierung kommt keins von allein.
    assert "--disable-extensions" not in args


def test_the_add_on_setup_opens_the_same_profile_as_a_normal_window() -> None:
    args = compact_browser.setup_args(Path("msedge.exe"), compact_browser.profile_dir())
    assert compact_browser.ADDON_STORE_URL in args
    assert not any(a.startswith("--app") for a in args)
    assert f"--user-data-dir={compact_browser.profile_dir()}" in args
    assert "--disable-features=msImplicitSignin" in args and "--disable-sync" in args


# --- Einträge im Rechtsklick-Menü ------------------------------------------ #

def _entwicklermodus(an) -> None:
    ordner = compact_browser.profile_dir() / "Default"
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "Secure Preferences").write_text(
        json.dumps({"extensions": {"ui": {"developer_mode": an}}}), encoding="utf-8")


def _mitgegeben(args: list[str]) -> list[str]:
    return [a.partition("=")[2] for a in args if a.startswith("--load-extension")]


def test_the_menu_entries_wait_for_the_users_developer_mode(browser) -> None:
    """Ohne ihn schaltet Edge die Erweiterung ab dem zweiten Start ab."""
    for an in (None, False):
        if an is not None:
            _entwicklermodus(an)
        browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
        assert _mitgegeben(browser.started[-1]) == []
        browser.processes[-1].running = False
    _entwicklermodus(True)
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    ordner = compact_browser.write_menu_extension()
    assert ordner.parent == config.cache_dir()
    assert _mitgegeben(browser.started[-1]) == [str(ordner)]
    manifest = json.loads((ordner / "manifest.json").read_text(encoding="utf-8"))
    # Nur Menüeinträge: keine Seite lesen, kein Zugriff auf Adressen.
    assert manifest["permissions"] == ["contextMenus"]
    assert not {"host_permissions", "content_scripts"} & set(manifest)
    skript = (ordner / manifest["background"]["service_worker"]).read_text(encoding="utf-8")
    for eintrag in ('"Open link in this window"', '"View picture"', '"Back"'):
        assert eintrag in skript


def test_the_menu_entries_come_with_the_window_after_the_setup(browser) -> None:
    """Umgelegt wird der Schalter im Einrichtungsfenster; gespeichert ist er
    erst, wenn das zu ist."""
    browser.open_setup(Path("msedge.exe"))
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    _entwicklermodus(True)
    browser.processes[0].running = False
    browser._poll()
    assert len(browser.started) == 2 and len(_mitgegeben(browser.started[1])) == 1


def test_the_setup_window_gets_no_menu_entries(browser) -> None:
    _entwicklermodus(True)
    browser.open_setup(Path("msedge.exe"))
    assert _mitgegeben(browser.started[0]) == []


def test_the_window_opens_without_the_entries_when_they_cannot_be_written(
        browser, monkeypatch, tmp_path) -> None:
    _entwicklermodus(True)
    ordner = compact_browser.write_menu_extension()
    shutil.rmtree(ordner)
    ordner.write_text("im Weg", encoding="utf-8")
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    assert len(browser.started) == 1 and _mitgegeben(browser.started[0]) == []
    # Ein Komma trennt bei Edge zwei Erweiterungen.
    monkeypatch.setattr(config, "cache_dir", lambda: tmp_path / "a,b")
    assert compact_browser.write_menu_extension() is None


def test_changed_menu_entries_get_a_folder_of_their_own(monkeypatch) -> None:
    """Edge hält am zuerst gesehenen Skript eines Ordners fest: Peter bekam
    nach dem Update weiter das alte Menü (2026-12-26)."""
    (config.cache_dir() / "edge-menu").mkdir(parents=True)      # Name bis dahin
    (config.cache_dir() / "edge-window").mkdir()
    alt = compact_browser.write_menu_extension()
    assert compact_browser.write_menu_extension() == alt        # gleich bleibt gleich
    monkeypatch.setitem(compact_browser._MENU_FILES, "menu.js", "// anders")
    neu = compact_browser.write_menu_extension()
    assert neu != alt and (neu / "menu.js").read_text(encoding="utf-8") == "// anders"
    assert {p.name for p in config.cache_dir().iterdir()} == {neu.name, "edge-window"}


def test_the_settings_say_how_to_get_the_menu_entries(qapp) -> None:
    def text() -> str:
        return _dialog(qapp, lambda: Path("C:/Edge/msedge.exe"), True)._compact_status.text()
    assert "edge://extensions" in text() and "Developer mode" in text()
    _entwicklermodus(True)
    assert "“Back” are on" in text() and "Developer mode" not in text()
    assert _dialog(qapp, lambda: Path("C:/Edge/msedge.exe"))._compact_status.text() == ""


def _profil(angemeldet: bool) -> Path:
    profil = compact_browser.profile_dir()
    (profil / "Default").mkdir(parents=True)
    daten = {"account_info": [{"gaia": "x"}]} if angemeldet else {"account_info": []}
    (profil / "Default" / "Preferences").write_text(json.dumps(daten), encoding="utf-8")
    return profil


def test_a_signed_in_profile_is_thrown_away_before_the_start(browser) -> None:
    profil = _profil(angemeldet=True)
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    assert not profil.exists()
    assert len(browser.started) == 1


def test_a_profile_without_account_is_kept(browser) -> None:
    profil = _profil(angemeldet=False)
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    assert profil.exists()


def test_find_edge_takes_the_first_existing_candidate(monkeypatch, tmp_path) -> None:
    fehlt = tmp_path / "nope" / "msedge.exe"
    da = tmp_path / "Edge" / "msedge.exe"
    da.parent.mkdir()
    da.write_bytes(b"")
    monkeypatch.setattr(compact_browser, "_registry_edge", lambda: fehlt)
    monkeypatch.setattr(compact_browser, "_standard_edge_paths", lambda: [da])
    assert compact_browser.find_edge() == da
    monkeypatch.setattr(compact_browser, "_standard_edge_paths", lambda: [])
    assert compact_browser.find_edge() is None


# --- Ein Fenster, das ersetzt wird ------------------------------------------ #

class _Process:
    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.running = True

    def poll(self):
        return None if self.running else 0


class _Win32:
    def __init__(self) -> None:
        self.windows: dict[int, list[int]] = {}
        self.rects: dict[int, QRect] = {}
        self.closed: list[int] = []
        self.maximized: set[int] = set()
        self.maximize_calls: list[int] = []

    def windows_of(self, pid):
        return list(self.windows.get(pid, []))

    def place(self, hwnd):
        rect = self.rects.get(hwnd)
        return None if rect is None else Place(rect, hwnd in self.maximized)

    def maximize(self, hwnd):
        self.maximize_calls.append(hwnd)
        self.maximized.add(hwnd)

    def close(self, hwnd):
        self.closed.append(hwnd)


@pytest.fixture
def browser(qapp):
    started: list[list[str]] = []
    processes: list[_Process] = []
    win32 = _Win32()
    geometries: list[Place] = []
    failed: list[str] = []

    def popen(args):
        started.append(args)
        process = _Process(100 + len(processes))
        processes.append(process)
        win32.windows[process.pid] = [process.pid * 10]
        win32.rects[process.pid * 10] = QRect(5, 5, 480, 900)
        return process

    b = CompactBrowser(popen=popen, win32=win32, on_place=geometries.append,
                       on_failed=failed.append)
    b.started, b.processes, b.win32, b.geometries, b.failed = (
        started, processes, win32, geometries, failed)
    yield b
    b.close()


def test_the_first_link_starts_edge_at_once(browser) -> None:
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    assert len(browser.started) == 1
    assert "--window-position=1,2" in browser.started[0]


def test_a_second_link_closes_the_old_window_and_waits_for_its_process(browser) -> None:
    """Startete Edge, solange der alte Prozess läuft, übergäbe es an ihn und
    vergäße Größe und Lage — darum erst schließen, dann warten."""
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    # Der Nutzer hat das Fenster verschoben.
    browser.win32.rects[1000] = QRect(300, 40, 600, 800)

    browser.open(Path("msedge.exe"), "https://example.test/b", Place(QRect(1, 2, 480, 900)))
    assert browser.win32.closed == [1000]
    assert browser.geometries == [Place(QRect(300, 40, 600, 800))]
    assert len(browser.started) == 1          # noch nicht: alter Prozess läuft

    browser._poll()
    assert len(browser.started) == 1
    browser.processes[0].running = False
    browser._poll()
    assert len(browser.started) == 2
    neu = browser.started[1]
    assert "--app=https://example.test/b" in neu
    # Der neue steht da, wo der Nutzer den alten hingeschoben hatte.
    assert "--window-position=300,40" in neu and "--window-size=600,800" in neu


def test_a_process_that_does_not_end_is_given_up_on(browser, monkeypatch) -> None:
    monkeypatch.setattr(compact_browser, "_CLOSE_TIMEOUT_MS", 100)
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    browser.open(Path("msedge.exe"), "https://example.test/b", Place(QRect(1, 2, 480, 900)))
    browser._poll()
    assert len(browser.started) == 1
    browser._poll()
    assert len(browser.started) == 2


def test_a_window_the_user_closed_is_not_waited_for(browser) -> None:
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    browser.processes[0].running = False
    browser.open(Path("msedge.exe"), "https://example.test/b", Place(QRect(7, 8, 480, 900)))
    assert len(browser.started) == 2
    assert "--window-position=7,8" in browser.started[1]
    assert browser.win32.closed == []


def test_a_failed_start_hands_the_link_back(qapp) -> None:
    failed: list[str] = []

    def popen(args):
        raise OSError("kaputt")

    b = CompactBrowser(popen=popen, win32=_Win32(), on_failed=failed.append)
    b.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    assert failed == ["https://example.test/a"]


def test_close_closes_only_our_window_and_remembers_its_place(browser) -> None:
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    browser.win32.windows[555] = [5550]       # fremdes Edge-Fenster
    browser.close()
    assert browser.win32.closed == [1000]
    assert browser.geometries == [Place(QRect(5, 5, 480, 900))]
    assert not browser._watch.isActive()


# --- Settings -------------------------------------------------------------- #

def _dialog(qapp, finder, enabled=False):
    from poe_view.ui.settings_dialog import SettingsDialog
    return SettingsDialog([], [], False, "", compact_window_enabled=enabled,
                          edge_finder=finder)


def test_the_compact_window_is_off_out_of_the_box(qapp) -> None:
    dialog = _dialog(qapp, lambda: Path("C:/Edge/msedge.exe"))
    assert dialog.result_compact_window_enabled() is False


def test_switching_it_on_without_edge_explains_and_stays_off(qapp, monkeypatch) -> None:
    gezeigt: list[str] = []
    monkeypatch.setattr("poe_view.ui.settings_dialog.QMessageBox.information",
                        lambda parent, title, text: gezeigt.append(title))
    dialog = _dialog(qapp, lambda: None)
    dialog._compact_check.setChecked(True)
    assert gezeigt == ["Microsoft Edge not found"]
    assert dialog.result_compact_window_enabled() is False


def test_switching_it_on_with_edge_shows_where_it_was_found(qapp) -> None:
    dialog = _dialog(qapp, lambda: Path("C:/Edge/msedge.exe"))
    dialog._compact_check.setChecked(True)
    assert dialog.result_compact_window_enabled() is True
    assert "msedge.exe" in dialog._compact_status.text()


def test_a_saved_on_without_edge_opens_as_off(qapp) -> None:
    """Edge inzwischen deinstalliert: das Kästchen zeigt die Wahrheit."""
    dialog = _dialog(qapp, lambda: None, enabled=True)
    assert dialog.result_compact_window_enabled() is False


# --- Verdrahtung im Hauptfenster --------------------------------------------- #

@pytest.fixture
def win(qapp):
    from poe_view.ui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.worker.stop()
    w.worker.wait(5000)


def _opened_urls(monkeypatch) -> list[str]:
    urls: list[str] = []
    monkeypatch.setattr("poe_view.ui.main_window.QDesktopServices.openUrl",
                        lambda url: urls.append(url.toString()))
    return urls


def _menu_link(win) -> None:
    win._save_tool_entries([external_tools.ToolEntry("Wiki", "https://example.test/{slug}")])
    item = Item.model_validate({"typeLine": "Chaos Orb", "baseType": "Chaos Orb", "frameType": 5})
    aktion = next(a for a in win._build_item_tools_menu(item).actions()
                  if a.text() == "Open in Wiki")
    aktion.trigger()


def test_switched_off_the_link_opens_in_the_normal_browser(win, monkeypatch) -> None:
    urls = _opened_urls(monkeypatch)
    monkeypatch.setattr(compact_browser, "find_edge", lambda: Path("C:/Edge/msedge.exe"))
    _menu_link(win)
    assert urls == ["https://example.test/Chaos_Orb"]
    assert win._compact_browser is None


def test_switched_on_the_link_goes_to_the_compact_window(win, monkeypatch) -> None:
    urls = _opened_urls(monkeypatch)
    geoeffnet = []
    monkeypatch.setattr(compact_browser, "find_edge", lambda: Path("C:/Edge/msedge.exe"))
    monkeypatch.setattr(CompactBrowser, "open",
                        lambda self, edge, url, place: geoeffnet.append((url, place)))
    win._save_compact_window_enabled(True)
    win._save_compact_window_place(Place(QRect(50, 60, 500, 700), True))
    monkeypatch.setattr("poe_view.ui.main_window.QGuiApplication.screens",
                        lambda: [type("S", (), {"availableGeometry": lambda self: SCREEN})()])
    _menu_link(win)
    assert urls == []
    assert geoeffnet == [("https://example.test/Chaos_Orb", Place(QRect(50, 60, 500, 700), True))]


def test_switched_on_but_edge_gone_the_normal_browser_takes_over(win, monkeypatch) -> None:
    urls = _opened_urls(monkeypatch)
    monkeypatch.setattr(compact_browser, "find_edge", lambda: None)
    win._save_compact_window_enabled(True)
    _menu_link(win)
    assert urls == ["https://example.test/Chaos_Orb"]


def test_without_a_saved_place_the_window_goes_beside_the_main_window(win) -> None:
    assert win._compact_window_place() == Place(
        place_beside(win.frameGeometry(), win.screen().availableGeometry()), False)


def test_closing_poe_view2_closes_the_compact_window(win) -> None:
    geschlossen = []

    class _Fake:
        def close(self):
            geschlossen.append(True)

    win._compact_browser = _Fake()
    win.close()
    assert geschlossen == [True]


def test_a_saved_place_off_every_screen_falls_back_beside_the_main_window(win) -> None:
    """Monitor abgesteckt: lieber neben dem Hauptfenster als unsichtbar."""
    win._save_compact_window_place(Place(QRect(-90000, 50, 480, 900), True))
    daneben = place_beside(win.frameGeometry(), win.screen().availableGeometry())
    assert win._compact_window_place() == Place(daneben, True)      # der Zustand bleibt


def test_a_size_the_user_drags_is_remembered_even_if_he_closes_the_window(browser) -> None:
    """Peter zog das Fenster breiter und schloss es mit X — ohne
    laufendes Nachsehen blieb der alte, schmale Platz gemerkt."""
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    assert browser._watch.isActive()
    browser._remember_place()
    assert browser.geometries == [Place(QRect(5, 5, 480, 900))]
    browser._remember_place()                  # unverändert: nichts Neues
    assert browser.geometries == [Place(QRect(5, 5, 480, 900))]
    browser.win32.rects[1000] = QRect(5, 5, 800, 900)
    browser._remember_place()
    assert browser.geometries[-1] == Place(QRect(5, 5, 800, 900))
    browser.processes[0].running = False       # Nutzer schließt mit X
    browser._remember_place()
    assert not browser._watch.isActive()
    assert browser.geometries[-1] == Place(QRect(5, 5, 800, 900))


def test_the_add_on_setup_replaces_the_window_without_taking_its_place(browser) -> None:
    """Das Einrichtungsfenster läuft im selben Profil, also im selben
    Prozess: Das Nachschlage-Fenster geht dafür zu. Seine Größe (ein
    normales Browserfenster) darf nicht als Platz gemerkt werden."""
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    browser.open_setup(Path("msedge.exe"))
    assert browser.win32.closed == [1000]
    browser.processes[0].running = False
    browser._poll()
    assert compact_browser.ADDON_STORE_URL in browser.started[1]
    gemerkt = list(browser.geometries)
    browser.win32.rects[1010] = QRect(0, 0, 1900, 1200)    # großes Store-Fenster
    browser._remember_place()
    assert browser.geometries == gemerkt
    # Der nächste Link kommt wieder an den gewünschten Platz, nicht an den
    # des Store-Fensters.
    browser.open(Path("msedge.exe"), "https://example.test/b", Place(QRect(7, 8, 480, 900)))
    assert browser.geometries == gemerkt
    browser.processes[1].running = False
    browser._poll()
    assert "--window-position=7,8" in browser.started[2]


def test_a_failed_add_on_setup_does_not_fall_back_to_the_normal_browser(qapp) -> None:
    """Dort landete das Add-on im falschen Profil."""
    failed: list[str] = []

    def popen(args):
        raise OSError("kaputt")

    b = CompactBrowser(popen=popen, win32=_Win32(), on_failed=failed.append)
    b.open_setup(Path("msedge.exe"))
    assert failed == []


def test_the_add_on_button_works_only_while_the_window_is_switched_on(qapp) -> None:
    from poe_view.ui.settings_dialog import SettingsDialog
    geklickt = []
    dialog = SettingsDialog([], [], False, "", edge_finder=lambda: Path("C:/Edge/msedge.exe"),
                            setup_addons=lambda: geklickt.append(True))
    assert not dialog._addons_button.isEnabled()
    dialog._compact_check.setChecked(True)
    assert dialog._addons_button.isEnabled()
    dialog._addons_button.click()
    assert geklickt == [True]


def test_the_settings_dialog_gets_the_add_on_setup(win, monkeypatch) -> None:
    from PySide6.QtWidgets import QDialog
    bekommen = {}

    class _Fake:
        def __init__(self, *args, **kwargs):
            bekommen.update(kwargs)

        def exec(self):
            return QDialog.DialogCode.Rejected

    monkeypatch.setattr("poe_view.ui.main_window.SettingsDialog", _Fake)
    win._open_settings_dialog()
    geoeffnet = []
    monkeypatch.setattr(compact_browser, "find_edge", lambda: Path("C:/Edge/msedge.exe"))
    monkeypatch.setattr(CompactBrowser, "open_setup", lambda self, edge: geoeffnet.append(edge))
    bekommen["setup_addons"]()
    assert geoeffnet == [Path("C:/Edge/msedge.exe")]


# --- Größe und Zustand getrennt ---------------------------------------------- #
# Peter, 2026-12-26: "Die Größe sollte natürlich die nicht maximierte Größe
# sein und der Zustand unabhängig davon, der Bildschirm auf dem es maximiert
# war". Was Windows meldet, ist im Modul-Docstring gemessen.

HOCHKANT = QRect(-4000, 406, 1440, 1280)


def test_a_maximized_window_starts_in_its_normal_size_and_is_then_maximized(browser) -> None:
    normal = QRect(-3900, 520, 1216, 900)
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(normal, True))
    assert "--window-position=-3900,520" in browser.started[0]
    assert "--window-size=1216,900" in browser.started[0]
    # Noch kein Fenster da: warten, und nichts merken.
    fenster = browser.win32.windows.pop(100)
    browser._maximize_when_there()
    browser._remember_place()
    assert browser.win32.maximize_calls == [] and browser.geometries == []
    browser.win32.windows[100] = fenster
    browser.win32.rects[1000] = normal
    browser._remember_place()                  # da, aber noch nicht maximiert
    assert browser.geometries == []
    browser._maximize_when_there()
    assert browser.win32.maximize_calls == [1000] and not browser._maximizing.isActive()
    browser._remember_place()
    assert browser.geometries == [Place(normal, True)]


def test_a_normal_window_is_not_maximized(browser) -> None:
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    assert not browser._maximizing.isActive()


def test_the_next_link_keeps_the_state_the_user_gave_the_window(browser) -> None:
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    browser.win32.maximized.add(1000)          # der Nutzer maximiert
    browser._remember_place()
    assert browser.geometries[-1] == Place(QRect(5, 5, 480, 900), True)
    browser.open(Path("msedge.exe"), "https://example.test/b", Place(QRect(1, 2, 480, 900)))
    browser.processes[0].running = False
    browser._poll()
    assert "--window-size=480,900" in browser.started[1] and browser._maximizing.isActive()
    browser._maximize_when_there()
    # Zurück auf normal: gleiche Größe, Zustand weg.
    browser.win32.maximized.clear()
    browser._remember_place()
    assert browser.geometries[-1] == Place(QRect(5, 5, 480, 900), False)


def test_a_minimized_window_keeps_the_last_seen_place(browser) -> None:
    """Minimiert steht ein Fenster bei -32000 — das ist kein Platz."""
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900)))
    browser._remember_place()
    browser.win32.rects.pop(1000)              # ``place`` gibt dann None
    browser._remember_place()
    assert browser.geometries == [Place(QRect(5, 5, 480, 900))]
    browser.open(Path("msedge.exe"), "https://example.test/b", Place(QRect(7, 8, 480, 900), True))
    browser.processes[0].running = False
    browser._poll()
    assert "--window-position=7,8" in browser.started[1] and browser._maximizing.isActive()


def test_waiting_for_the_window_ends(browser, monkeypatch) -> None:
    monkeypatch.setattr(compact_browser, "_APPEAR_TIMEOUT_MS", 100)
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900), True))
    browser.win32.windows.clear()
    browser._maximize_when_there()
    assert browser._maximizing.isActive()
    browser._maximize_when_there()
    assert not browser._maximizing.isActive()
    browser.open(Path("msedge.exe"), "https://example.test/b", Place(QRect(1, 2, 480, 900), True))
    browser.processes[-1].running = False      # gleich wieder geschlossen
    browser._maximize_when_there()
    assert not browser._maximizing.isActive()


def test_the_add_on_setup_is_never_maximized(browser) -> None:
    browser.open(Path("msedge.exe"), "https://example.test/a", Place(QRect(1, 2, 480, 900), True))
    browser.win32.windows.clear()
    browser.open_setup(Path("msedge.exe"))
    assert not browser._maximizing.isActive()


def test_the_normal_size_moves_to_the_screen_the_window_is_maximized_on() -> None:
    schon_da = QRect(-3900, 520, 1216, 900)
    assert on_screen(schon_da, HOCHKANT) == schon_da
    gezogen = on_screen(QRect(300, 100, 1216, 900), HOCHKANT)
    assert gezogen.size() == schon_da.size() and HOCHKANT.contains(gezogen)
    # Größer als der Bildschirm: dann höchstens so groß wie er.
    assert on_screen(QRect(0, 0, 2000, 1400), HOCHKANT) == HOCHKANT


def test_a_place_saved_maximized_by_an_older_version_is_recognised() -> None:
    """So stand es bei Peter: der ganze Bildschirm samt Rändern als Größe."""
    alt = split_old_place(QRect(-4008, 398, 1456, 1296), [SCREEN, HOCHKANT])
    assert alt.maximized and alt.rect.width() == compact_browser.DEFAULT_WIDTH
    assert HOCHKANT.contains(alt.rect) and alt.rect.height() < HOCHKANT.height()
    normal = QRect(50, 60, 500, 700)
    assert split_old_place(normal, [SCREEN, HOCHKANT]) == Place(normal)


def test_the_window_state_survives_a_restart(win, monkeypatch) -> None:
    monkeypatch.setattr("poe_view.ui.main_window.QGuiApplication.screens", lambda: [
        type("S", (), {"availableGeometry": lambda self, r=r: r})() for r in (SCREEN, HOCHKANT)])
    # Alter Eintrag, ohne Zustand.
    win._settings().setValue(win._COMPACT_GEOMETRY_KEY, "-4008,398,1456,1296")
    assert win._compact_window_place().maximized
    platz = Place(QRect(-3900, 520, 1216, 900), True)
    win._save_compact_window_place(platz)
    assert win._compact_window_place() == platz
    win._save_compact_window_place(platz._replace(maximized=False))
    assert win._compact_window_place() == platz._replace(maximized=False)
