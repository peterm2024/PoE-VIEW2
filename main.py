"""Einstiegspunkt: python main.py"""

from __future__ import annotations

import faulthandler
import logging
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TextIO

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from poe_view import __version__, config
from poe_view.services import cache_folder, crash_log
from poe_view.ui.startup_splash import StartupSplash

log = logging.getLogger("poe_view.main")

# Offen gehalten, solange das Programm läuft: ``faulthandler`` schreibt im
# Absturz direkt in diese Datei, ohne sie selbst öffnen zu können. Es ist
# die Sitzungsdatei, nicht ``crash.log`` selbst (§services.crash_log).
_crash_file: TextIO | None = None
_crash_path: Path | None = None


def _setup_logging() -> None:
    """Konsole + rotierende Datei; Request-/Rate-Limit-Details auf DEBUG.

    Die Logdatei ist bewusst ausführlich; sie ist die Referenz für
    Rate-Limit-Analysen und hat bereits mehrfach Fehlerursachen
    aufgedeckt (siehe FALLSTRICKE_UND_WORKAROUNDS.md #28, #30).
    """
    config.ensure_dirs()
    handlers: list[logging.Handler] = [
        logging.StreamHandler(),
        RotatingFileHandler(config.LOG_DIR / "poe-view2.log",
                            maxBytes=1_000_000, backupCount=3, encoding="utf-8"),
    ]
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=handlers,
    )


def _install_crash_logging() -> None:
    """Spuren für einen Absturz (FALLSTRICKE #101). Peter, 2026-12-11:
    "ich glaube es ist gerade sang und klanglos gecrashed" — das Log
    endete mitten im Ablauf, Windows hatte nichts vermerkt.

    - Ein Python-Fehler, den niemand fängt, ging in der .exe ins Leere:
      Sie hat keine Konsole, ``sys.stderr`` ist dort ``None``. Jetzt steht
      er mit Traceback im Log — auch aus einem Qt-Slot (PySide meldet
      solche Fehler über ``sys.excepthook``) und aus Hintergrund-Threads.
    - Ein harter Absturz (Zugriffsverletzung in Qt) beendet den Prozess,
      bevor Python etwas loggen kann. ``faulthandler`` schreibt dann den
      Python-Stack aller Threads in die Sitzungsdatei; nach ``crash.log``
      kommt sie erst, wenn die Sitzung nicht sauber endete
      (§services.crash_log, FALLSTRICKE #116).
    """
    global _crash_file, _crash_path

    def python_fehler(typ, wert, verlauf) -> None:
        log.critical("Unbehandelter Fehler", exc_info=(typ, wert, verlauf))

    def thread_fehler(args: threading.ExceptHookArgs) -> None:
        log.critical("Unbehandelter Fehler im Thread %s", getattr(args.thread, "name", "?"),
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = python_fehler
    threading.excepthook = thread_fehler
    try:
        config.LOG_DIR.mkdir(parents=True, exist_ok=True)
        if crash_log.collect_leftovers(config.LOG_DIR):
            log.warning("Die letzte Sitzung endete nicht sauber — siehe crash.log")
        _crash_file, _crash_path = crash_log.open_session(config.LOG_DIR)
        faulthandler.enable(file=_crash_file, all_threads=True)
    except OSError:
        log.exception("Absturz-Protokoll nicht einrichtbar")


def _close_crash_logging() -> None:
    """Sauberes Ende: Die Sitzung hat nichts zu berichten."""
    if _crash_file is None or _crash_path is None:
        return
    faulthandler.disable()
    crash_log.close_session(_crash_file, _crash_path)


def main() -> int:
    _setup_logging()
    _install_crash_logging()
    # Start und Ende im Log: Fehlt die Ende-Zeile, ist das Programm
    # abgestürzt, nicht geschlossen worden (vorher sahen beide gleich aus).
    log.info("PoE-VIEW2 %s gestartet", __version__)
    cache_folder.move_old_caches()
    app = QApplication(sys.argv)
    app.setApplicationName("PoE-VIEW2")
    # Ohne das trägt das Fenster beim Start aus der Quelle heraus das
    # allgemeine Python-Symbol. Die gepackte .exe bekommt ihr Icon zwar
    # ohnehin fest eingebettet (siehe PoE-VIEW2.spec), aber ein zweiter
    # Weg schadet nicht — und für die Entwicklung ist es der einzige.
    app.setWindowIcon(QIcon(str(config.APP_ICON)))
    # Startfenster (§4.64) — vor dem Import des Hauptfensters, der allein
    # gut eine halbe Sekunde kostet: So steht es so früh wie möglich.
    splash = StartupSplash()
    splash.show_centered()
    from poe_view.ui.main_window import MainWindow
    window = MainWindow(progress=splash.step, progress_fraction=splash.fraction)
    window.show()
    splash.finish()
    # Erst wenn das Fenster steht: Die Frage hält sonst den Start an.
    QTimer.singleShot(0, window.ask_about_new_extras)
    code = app.exec()
    log.info("PoE-VIEW2 beendet (Code %s)", code)
    _close_crash_logging()
    return code


if __name__ == "__main__":
    sys.exit(main())
