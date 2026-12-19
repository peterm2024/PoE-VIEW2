"""Spuren eines Absturzes (FALLSTRICKE #101). Peter, 2026-12-11: "ich
glaube es ist gerade sang und klanglos gecrashed" — das Log endete
mitten im Ablauf, Windows hatte nichts vermerkt."""

from __future__ import annotations

import faulthandler
import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from poe_view import config

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def eingerichtet(monkeypatch):
    import main
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    main._install_crash_logging()
    yield main
    faulthandler.disable()
    if main._crash_file is not None:
        main._crash_file.close()
        main._crash_file = None
        main._crash_path = None
    faulthandler.enable(file=sys.__stderr__)        # pytest wieder seinen Wächter


def test_uncaught_python_errors_go_to_the_log(eingerichtet, caplog) -> None:
    """In der .exe ist ``sys.stderr`` None — ein ungefangener Fehler (auch
    aus einem Qt-Slot, PySide meldet sie über ``sys.excepthook``) ging ins
    Leere."""
    caplog.set_level(logging.CRITICAL, logger="poe_view.main")
    try:
        raise ValueError("kaputt im Slot")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    eintrag = caplog.records[-1]
    assert eintrag.levelno == logging.CRITICAL and eintrag.getMessage() == "Unbehandelter Fehler"
    assert "kaputt im Slot" in caplog.text and "Traceback" in caplog.text

    t = threading.Thread(target=lambda: 1 / 0, name="Hintergrund")
    t.start()
    t.join()
    assert caplog.records[-1].getMessage() == "Unbehandelter Fehler im Thread Hintergrund"
    assert "ZeroDivisionError" in caplog.text


def test_the_session_file_is_opened_with_a_start_line(eingerichtet) -> None:
    """Geschrieben wird in die Sitzungsdatei, nicht in ``crash.log``
    (§services.crash_log): Dorthin kommt nur, was nicht sauber endete."""
    text = eingerichtet._crash_path.read_text(encoding="utf-8")
    assert text.startswith("--- Start ") and "PoE-VIEW2" in text
    assert eingerichtet._crash_path.parent == config.LOG_DIR
    assert not (config.LOG_DIR / "crash.log").exists()
    assert faulthandler.is_enabled()


def test_a_clean_end_leaves_nothing_behind(eingerichtet) -> None:
    """Code-Prüfung 2026-12-19: 22 "Windows fatal exception" mit COM-Codes
    in crash.log, obwohl das Programm normal weiterlief.
    ``faulthandler`` meldet auch Ausnahmen, die Windows selbst abfängt."""
    pfad = eingerichtet._crash_path
    eingerichtet._crash_file.write("Windows fatal exception: code 0x8001010d\n")
    eingerichtet._close_crash_logging()
    eingerichtet._crash_file = None
    assert not pfad.exists()
    assert not faulthandler.is_enabled()
    from poe_view.services import crash_log
    assert crash_log.collect_leftovers(config.LOG_DIR) == 0
    assert not (config.LOG_DIR / "crash.log").exists()


def test_a_hard_crash_leaves_the_python_stack_in_crash_log(tmp_path) -> None:
    """Ein echter harter Absturz in einem eigenen Prozess: Der Stack muss
    in ``crash.log`` stehen, obwohl Python selbst nichts mehr loggen
    kann."""
    skript = (
        "import sys; from pathlib import Path\n"
        f"sys.path.insert(0, {str(REPO)!r})\n"
        "from poe_view import config\n"
        f"config.LOG_DIR = Path({str(tmp_path)!r})\n"
        "import main\n"
        "main._install_crash_logging()\n"
        "import faulthandler\n"
        "def abgestuerzt_hier():\n"
        "    faulthandler._sigsegv()\n"
        "abgestuerzt_hier()\n")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", skript], cwd=tmp_path, env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode != 0
    # Erst der nächste Start übernimmt die liegengebliebene Sitzung.
    assert not (tmp_path / "crash.log").exists()
    from poe_view.services import crash_log
    assert crash_log.collect_leftovers(tmp_path) == 1
    assert not list(tmp_path.glob("crash-session-*.log"))
    text = (tmp_path / "crash.log").read_text(encoding="utf-8")
    assert "--- Start " in text
    assert "Fatal Python error" in text or "fatal exception" in text
    assert "abgestuerzt_hier" in text


def test_a_leftover_without_a_report_says_so(tmp_path) -> None:
    """Task-Manager oder Herunterfahren: nur die Kopfzeile, kein Stack."""
    from poe_view.services import crash_log
    (tmp_path / "crash-session-20261219-100000-42.log").write_text(
        "--- Start 2026-12-19 10:00:00 (PoE-VIEW2 0.31.0) ---\n", encoding="utf-8")
    assert crash_log.collect_leftovers(tmp_path) == 1
    text = (tmp_path / "crash.log").read_text(encoding="utf-8")
    assert text.startswith("--- Start 2026-12-19 10:00:00")
    assert crash_log.NO_TRACE_NOTE in text


@pytest.mark.skipif(sys.platform != "win32", reason="Windows sperrt geöffnete Dateien")
def test_the_session_file_of_a_running_second_instance_stays(tmp_path) -> None:
    """Eine zweite Instanz hält ihre Sitzungsdatei offen — sie ist kein
    Absturz und darf nicht nach crash.log wandern."""
    from poe_view.services import crash_log
    offen, pfad = crash_log.open_session(tmp_path)
    try:
        assert crash_log.collect_leftovers(tmp_path) == 0
        assert pfad.exists()
        assert not (tmp_path / "crash.log").exists()
    finally:
        crash_log.close_session(offen, pfad)
    assert not pfad.exists()


def test_the_start_takes_over_what_the_last_session_left(monkeypatch) -> None:
    import main
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    (config.LOG_DIR / "crash-session-20261219-090000-7.log").write_text(
        "--- Start 2026-12-19 09:00:00 (PoE-VIEW2 0.31.0) ---\nFatal Python error\n",
        encoding="utf-8")
    main._install_crash_logging()
    try:
        assert "Fatal Python error" in (config.LOG_DIR / "crash.log").read_text(encoding="utf-8")
    finally:
        main._close_crash_logging()
        main._crash_file = main._crash_path = None
        faulthandler.enable(file=sys.__stderr__)
