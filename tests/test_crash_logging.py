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


def test_the_crash_file_is_opened_with_a_start_line(eingerichtet) -> None:
    text = (config.LOG_DIR / "crash.log").read_text(encoding="utf-8")
    assert text.startswith("--- Start ") and "PoE-VIEW2" in text
    assert faulthandler.is_enabled()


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
    text = (tmp_path / "crash.log").read_text(encoding="utf-8")
    assert "--- Start " in text
    assert "Fatal Python error" in text or "fatal exception" in text
    assert "abgestuerzt_hier" in text
