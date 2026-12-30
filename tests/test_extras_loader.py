"""Module aus Dateien (§4.88): Kein Code ohne Ja des Nutzers, und kein
Modul hält das Programm auf."""

from __future__ import annotations

import json
import re
import sys
import zipfile
import zlib
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

import poe_view
from poe_view import extras
from poe_view.extras import contract, loader
from poe_view.ui.main_window import MainWindow

_CODE = '''
from poe_view.extras.api import Extra
import pvx_probe.teil as teil
teil.liste.append("start")
EXTRA = Extra(key="probe", title="🧪 Probe", tooltip="t", description="Probe — a test",
              open=lambda c: teil.liste.append("open"), close=lambda: teil.liste.append("close"),
              wants_key=lambda: teil.taste, help_html="<h3>Probe help</h3>")
'''


def _pvx(name="probe.pvx", code=_CODE, teil="liste = []\ntaste = False\n", mehr=None, **angaben) -> Path:
    daten = {"key": "probe", "title": "🧪 Probe", "description": "Probe — a test",
             "version": "1.0", "api": "1.0", "page": "https://example.org/probe", **angaben}
    loader.folder().mkdir(parents=True, exist_ok=True)
    pfad = loader.folder() / name
    with zipfile.ZipFile(pfad, "w") as archiv:
        archiv.writestr("extra.json", json.dumps({k: v for k, v in daten.items() if v is not None}))
        archiv.writestr(f"pvx_{daten['key']}/__init__.py", code)
        archiv.writestr(f"pvx_{daten['key']}/teil.py", teil)
        for datei, inhalt in (mehr or {}).items():
            archiv.writestr(datei, inhalt)
    return pfad


def _eine() -> loader.ExtraFile:
    [datei] = loader.scan()
    return datei


def _geladen() -> loader.ExtraFile:
    datei = _eine()
    loader.accept(datei)
    assert loader.load(datei) == ""
    return datei


def _spur() -> list[str]:
    return sys.modules["pvx_probe.teil"].liste


@pytest.fixture(autouse=True)
def _nichts_bleibt_geladen():
    yield
    loader.unload_all()
    assert not [m for m in sys.modules if m.startswith("pvx_")]


# --- Nachsehen und freigeben ------------------------------------------------ #

def test_without_a_folder_there_is_nothing() -> None:
    assert loader.scan() == [] == loader.loaded()


def test_no_code_runs_before_the_user_said_yes() -> None:
    _pvx()
    datei = _eine()
    assert (datei.title, datei.version, datei.problem) == ("🧪 Probe", "1.0", "")
    assert loader.decision(datei) == loader.NEW
    with pytest.raises(ValueError):
        loader.load(datei)
    loader.load_accepted()
    assert "pvx_probe" not in sys.modules
    loader.decline(datei)
    assert loader.decision(datei) == loader.DECLINED
    with pytest.raises(ValueError):
        loader.load(datei)


def test_after_yes_it_is_an_extra_like_any_other() -> None:
    _pvx()
    _geladen()
    assert extras.all_extras()[-1].key == "probe"
    assert _spur() == ["start"]
    extras.all_extras()[-1].open(None)
    assert _spur() == ["start", "open"]
    assert not extras.key_wanted()
    sys.modules["pvx_probe.teil"].taste = True
    assert extras.key_wanted()


def test_the_yes_holds_for_exactly_this_file() -> None:
    _pvx()
    loader.accept(_eine())
    assert loader.decision(_eine()) == loader.ACCEPTED
    _pvx(teil="liste = []\ntaste = True\n")                 # gleiche Version, anderer Inhalt
    assert loader.decision(_eine()) == loader.NEW
    assert loader.accepted_version("probe") == "1.0"


def test_a_file_changed_after_the_check_does_not_run() -> None:
    _pvx()
    datei = _eine()
    loader.accept(datei)
    _pvx(teil="liste = []\ntaste = True\n")
    assert "Restart" in loader.load(datei)
    assert "pvx_probe" not in sys.modules


def test_a_switched_off_extra_is_not_loaded_and_not_asked_about() -> None:
    _pvx()
    loader.accept(_eine())
    extras.set_enabled("probe", False)
    loader.load_accepted()
    assert loader.loaded() == [] and loader.decision(_eine()) == loader.OFF
    _pvx(version="1.1")
    assert loader.decision(_eine()) == loader.OFF
    loader.accept(_eine())                                  # Häkchen wieder gesetzt
    assert loader.decision(_eine()) == loader.ACCEPTED


def test_a_late_import_comes_from_the_checked_file(tmp_path) -> None:
    """Fenster werden erst beim Öffnen importiert. Bis dahin kann die Datei
    schon gegen eine neue Fassung getauscht sein."""
    pfad = _pvx(mehr={"pvx_probe/spaet.py": "wert = 'alt'"})
    _geladen()
    pfad.unlink()
    _pvx(version="2.0", mehr={"pvx_probe/spaet.py": "wert = 'neu'"})
    import importlib
    assert importlib.import_module("pvx_probe.spaet").wert == "alt"


# --- Was nicht geht ---------------------------------------------------------- #

@pytest.mark.parametrize(("angaben", "grund"), [
    ({"api": "0.9"}, "older PoE-VIEW2 and needs an update: https://example.org/probe"),
    ({"api": f"{contract.API_VERSION[0]}.{contract.API_VERSION[1] + 1}"}, "newer PoE-VIEW2"),
    ({"api": f"{contract.API_VERSION[0] + 1}.0"}, "newer PoE-VIEW2"),
    ({"version": "neu"}, "not a version number"),
    ({"title": None}, "incomplete"),
    ({"title": 7}, "incomplete"),
    ({"key": "../x"}, "not allowed"),
    ({"mehr": {"json.py": "x"}}, "do not belong"),
    ({"mehr": {"../../x.py": "x"}}, "do not belong"),
])
def test_an_unsuitable_file_says_why(angaben, grund) -> None:
    _pvx(**angaben)
    datei = _eine()
    assert grund in datei.problem and loader.decision(datei) == loader.PROBLEM


def test_a_page_must_be_https() -> None:
    _pvx(page="file:///c:/x", api="0.9")
    assert _eine().page == "" and _eine().problem.endswith("needs an update.")


def test_broken_files_do_not_hide_the_good_one() -> None:
    _pvx()
    (loader.folder() / "a.pvx").write_bytes(b"kein zip")
    with zipfile.ZipFile(loader.folder() / "b.pvx", "w") as archiv:
        archiv.writestr("etwas.txt", "x")
    with zipfile.ZipFile(loader.folder() / "c.pvx", "w") as archiv:
        archiv.writestr("extra.json", json.dumps(dict(key="cc", title="t", description="d",
                                                      version="1.0", api="1.0")))
    gruende = {d.path.name: d.problem for d in loader.scan()}
    assert "damaged" in gruende["a.pvx"]
    assert "not an extra" in gruende["b.pvx"]
    assert "contains no program" in gruende["c.pvx"]
    assert gruende["probe.pvx"] == ""


def test_a_half_downloaded_file_does_not_stop_the_start() -> None:
    """Ein Bit in den gepackten Daten genügt: ``zipfile`` reicht dann
    ``zlib.error`` durch, und das Hauptfenster kam gar nicht erst (2026-12-29)."""
    pfad = loader.folder() / "probe.pvx"
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(pfad, "w", zipfile.ZIP_DEFLATED) as archiv:
        archiv.writestr("extra.json", json.dumps(dict(key="probe", title="t" * 200, description="d",
                                                      version="1.0", api="1.0")))
    roh = bytearray(pfad.read_bytes())
    stelle = 30 + len("extra.json")             # erstes gepacktes Byte
    roh[stelle] = 0xFF                          # Blocktyp 3 gibt es nicht
    pfad.write_bytes(roh)
    with pytest.raises(zlib.error), zipfile.ZipFile(pfad) as archiv:
        archiv.read("extra.json")
    assert "damaged" in _eine().problem


def test_of_two_versions_the_newer_one_is_used() -> None:
    _pvx("probe.pvx", version="1.9")
    _pvx("probe (1).pvx", version="1.10")
    assert {d.version: d.problem for d in loader.scan()} == {
        "1.10": "", "1.9": "probe (1).pvx is used instead."}


def test_in_use_is_what_the_user_wants_even_if_it_no_longer_runs() -> None:
    """Für den Update-Hinweis (§4.57)."""
    def benutzt():
        return [(d.key, d.version) for d in loader.in_use(loader.scan())]
    _pvx()
    assert benutzt() == [("probe", "1.0")]
    loader.accept(_eine())
    _pvx("probe (1).pvx", version="1.10", api="0.9")        # läuft hier nicht mehr
    _pvx("probe (2).pvx", version="1.9")
    _pvx("kaputt.pvx", key="kaputt", version="neu")
    assert benutzt() == [("probe", "1.10")]
    extras.set_enabled("probe", False)
    assert benutzt() == []
    extras.set_enabled("probe", True)
    [neueste] = [d for d in loader.scan() if d.version == "1.10"]
    loader.decline(neueste)                                 # Nein zu genau dieser
    assert benutzt() == []


def test_text_from_the_file_stays_one_short_line() -> None:
    _pvx(description="good\n\nLoad it?   Yes" + "x" * 1000)
    assert _eine().description.startswith("good Load it? Yes") and len(_eine().description) == 300


@pytest.mark.parametrize("code", [
    "import gibtsnicht", "1/0", "raise SystemExit", "x = (", "EXTRA = 5",
    _CODE.replace('key="probe"', 'key="other"')])
def test_a_crash_while_loading_leaves_nothing_behind(code) -> None:
    _pvx(code=code)
    loader.accept(_eine())
    [datei] = loader.load_accepted()
    assert "log file" in datei.problem and "https://example.org/probe" in datei.problem
    assert loader.loaded() == []
    assert not [m for m in sys.modules if m.startswith("pvx_")]


def test_a_crash_inside_an_extra_stays_there(monkeypatch) -> None:
    kaputt = _CODE.replace('teil.liste.append("open")', "1/0").replace(
        'teil.liste.append("close")', "1/0").replace("teil.taste", "1/0")
    _pvx(code=kaputt)
    _geladen()
    gesagt = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: gesagt.append(a[2]))
    fehler = []
    monkeypatch.setattr(loader.log, "exception", lambda *a: fehler.append(a[-1]))
    [extra] = loader.loaded()
    extra.open(extras.ExtraContext(parent=None, client_log_path=lambda: None))
    assert "could not be opened" in gesagt[0]
    extra.close()
    assert [extras.key_wanted() for _ in range(3)] == [False] * 3
    assert fehler == ["probe", "close", "wants_key"]        # nicht bei jeder Frage neu


def test_a_traceback_names_the_file_and_the_line() -> None:
    import traceback
    _pvx(teil="liste = []\ntaste = False\ndef f():\n    1/0\n")
    _geladen()
    try:
        sys.modules["pvx_probe.teil"].f()
    except ZeroDivisionError:
        text = traceback.format_exc()
    assert "probe.pvx/pvx_probe/teil.py" in text and "line 4" in text


# --- Im Programm ---------------------------------------------------------------- #

@pytest.fixture
def fenster(qapp, monkeypatch):
    offen = []

    def bauen(antwort=None):
        win = MainWindow()
        gefragt = []
        monkeypatch.setattr(win, "_confirm_extra", lambda d: gefragt.append(d.version) or antwort)
        offen.append(win)
        return win, gefragt
    yield bauen
    for win in offen:
        win.close()


def _menue(win) -> list[str]:
    return [a.text() for a in win._extras_menu.actions() if a.isVisible() and a.text()]


def test_a_new_file_is_asked_about_once_and_then_in_the_menu(fenster) -> None:
    _pvx()
    win, gefragt = fenster(True)
    assert "🧪 Probe" not in _menue(win) and gefragt == []
    win.ask_about_new_extras()
    assert gefragt == ["1.0"] and _menue(win)[-1] == "🧪 Probe"
    win._extra_actions["probe"].trigger()
    assert _spur() == ["start", "open"]
    win.ask_about_new_extras()
    assert gefragt == ["1.0"]
    loader.unload_all()                                     # nächster Start
    win, gefragt = fenster(True)
    win.ask_about_new_extras()
    assert gefragt == [] and _menue(win)[-1] == "🧪 Probe"


def test_a_module_learns_that_the_program_runs_even_one_just_allowed(fenster, monkeypatch) -> None:
    """Sonst liefe es erst mit der nächsten Zone oder dem nächsten Abruf los."""
    _pvx()
    win, _gefragt = fenster(True)
    gesagt = []
    monkeypatch.setattr(extras, "tell", lambda was, *mehr: gesagt.append(
        (was, [e.key for e in extras.all_extras()], mehr[0].parent is win)))
    win.ask_about_new_extras()
    assert gesagt == [("started", ["probe"], True)]


def test_no_is_remembered_and_can_be_changed_in_the_settings(fenster) -> None:
    _pvx()
    win, gefragt = fenster(False)
    win.ask_about_new_extras()
    win.ask_about_new_extras()
    assert gefragt == ["1.0"] and "pvx_probe" not in sys.modules
    [zeile] = [z for z in win._extra_rows() if z.key == "probe"]
    assert not zeile.enabled and "not loaded" in zeile.note and not zeile.locked
    win._apply_extras_enabled({"probe": False})
    assert "pvx_probe" not in sys.modules
    win._apply_extras_enabled({"probe": True})
    assert _menue(win)[-1] == "🧪 Probe"
    [zeile] = [z for z in win._extra_rows() if z.key == "probe"]
    assert zeile.enabled and zeile.note == "Version 1.0 · probe.pvx"
    win._apply_extras_enabled({"probe": False})
    assert "🧪 Probe" not in _menue(win) and _spur()[-1] == "close"
    assert not extras.is_enabled("probe")


def test_an_extra_that_does_not_fit_stays_visible_as_not_loaded(fenster, monkeypatch) -> None:
    _pvx(api="0.9")
    win, gefragt = fenster(True)
    win.ask_about_new_extras()
    assert gefragt == [] and _menue(win)[-1] == "⚠ 🧪 Probe: not loaded…"
    gesagt = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: gesagt.append(a[2]))
    win._extras_menu.actions()[-1].trigger()
    assert "older PoE-VIEW2" in gesagt[0]
    from PySide6.QtWidgets import QCheckBox

    from poe_view.ui.settings_dialog import SettingsDialog
    zeilen = win._extra_rows()
    assert ["older PoE-VIEW2" in z.note for z in zeilen if z.locked] == [True]
    dialog = SettingsDialog([], [], False, "", extras=zeilen)
    assert dialog.result_extras_enabled() == {}
    [box] = [b for b in dialog.findChildren(QCheckBox) if b.text() == "🧪 Probe"]
    assert not box.isEnabled()


def test_the_settings_notice_a_new_version_and_a_removed_file(fenster) -> None:
    pfad = _pvx()
    loader.accept(_eine())
    win, _ = fenster()

    def notiz():
        return next(z.note for z in win._extra_rows() if z.key == "probe")
    _pvx(version="1.1")
    assert "restart PoE-VIEW2 for version 1.1" in notiz()
    win._apply_extras_enabled({"probe": True})              # läuft schon: kein zweites Laden
    assert loader.loaded_file("probe").version == "1.0"
    pfad.unlink()
    assert "gone after a restart" in notiz()


def test_the_question_names_file_and_risk_and_defaults_to_no(fenster, monkeypatch) -> None:
    _pvx(description="<b>nice</b>")
    win = MainWindow()
    try:
        gesehen = []

        def exec_(box):
            gesehen.append(box)
            return QMessageBox.StandardButton.No
        monkeypatch.setattr(QMessageBox, "exec", exec_)
        win.ask_about_new_extras()
        [box] = gesehen
        assert "New extra found: 🧪 Probe 1.0" in box.text() and "probe.pvx" in box.text()
        assert "everything on this PC" in box.text()
        assert box.textFormat() == Qt.TextFormat.PlainText
        assert box.defaultButton() is box.button(QMessageBox.StandardButton.No)
        assert "pvx_probe" not in sys.modules
        loader.accept(_eine())
        _pvx(version="1.1")
        win._extra_files = loader.scan()
        win.ask_about_new_extras()
        assert "version 1.0 → 1.1" in gesehen[1].text()
    finally:
        win.close()


def test_the_help_gets_a_chapter_while_the_extra_is_on(fenster) -> None:
    _pvx()
    loader.accept(_eine())
    win, _ = fenster()
    win._open_help_dialog()
    erstes = win._help_dialog
    assert erstes.topics[-1] == ("🧪 Probe", "<h3>Probe help</h3>")
    erstes._topics.setCurrentRow(len(erstes.topics) - 1)
    assert "Probe help" in erstes._text.toPlainText()
    win._open_help_dialog()
    assert win._help_dialog is erstes
    win._apply_extras_enabled({"probe": False})
    win._open_help_dialog()
    assert win._help_dialog.topics[-1][0] != "🧪 Probe"


def test_the_folder_button_creates_the_folder(fenster, monkeypatch) -> None:
    from poe_view.ui import main_window
    from poe_view.ui.settings_dialog import SettingsDialog
    win, _ = fenster()
    offen = []
    monkeypatch.setattr(main_window.QDesktopServices, "openUrl", lambda u: offen.append(u.toLocalFile()))
    dialog = SettingsDialog([], [], False, "", extras=win._extra_rows(),
                            open_extras_folder=win._open_extras_folder)
    from PySide6.QtWidgets import QPushButton
    [knopf] = [k for k in dialog.findChildren(QPushButton) if k.text() == "Open extras folder"]
    knopf.click()
    assert loader.folder().is_dir() and Path(offen[0]) == loader.folder()


# --- Zusagen ---------------------------------------------------------------------- #

def test_the_exe_is_built_with_everything_promised() -> None:
    import importlib
    for name in (*contract.STDLIB, *contract.QT):
        importlib.import_module(name)
    spec = (Path(poe_view.__file__).parent.parent / "PoE-VIEW2.spec").read_text(encoding="utf-8")
    assert re.search(r"hiddenimports \+= \[\*zusagen\['STDLIB'\], \*zusagen\['QT'\], "
                     r"'poe_view\.extras\.api'\]", spec)


def test_without_extras_the_settings_say_where_to_get_them(qapp) -> None:
    from PySide6.QtWidgets import QLabel

    from poe_view.ui.settings_dialog import SettingsDialog
    dialog = SettingsDialog([], [], False, "", extras=[], open_extras_folder=lambda: None)
    texte = [b for b in dialog.findChildren(QLabel)]
    assert any(b.text() == "No extras yet." for b in texte)
    [hinweis] = [b for b in texte if ".pvx" in b.text()]
    assert "github.com/peterm2024/PoE-VIEW2-extras/releases" in hinweis.text()
    assert hinweis.openExternalLinks()
