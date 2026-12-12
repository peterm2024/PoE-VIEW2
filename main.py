"""Einstiegspunkt: python main.py"""

from __future__ import annotations

import faulthandler
import logging
import sys
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler
from typing import TextIO

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from poe_view import __version__, config
from poe_view.ui.startup_splash import StartupSplash

log = logging.getLogger("poe_view.main")

# Offen gehalten, solange das Programm läuft: ``faulthandler`` schreibt im
# Absturz direkt in diese Datei, ohne sie selbst öffnen zu können.
_crash_file: TextIO | None = None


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
      Python-Stack aller Threads nach ``crash.log``.
    """
    global _crash_file

    def python_fehler(typ, wert, verlauf) -> None:
        log.critical("Unbehandelter Fehler", exc_info=(typ, wert, verlauf))

    def thread_fehler(args: threading.ExceptHookArgs) -> None:
        log.critical("Unbehandelter Fehler im Thread %s", getattr(args.thread, "name", "?"),
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = python_fehler
    threading.excepthook = thread_fehler
    try:
        config.LOG_DIR.mkdir(parents=True, exist_ok=True)
        _crash_file = open(config.LOG_DIR / "crash.log", "a", encoding="utf-8")
        _crash_file.write(f"--- Start {datetime.now():%Y-%m-%d %H:%M:%S} "
                          f"(PoE-VIEW2 {__version__}) ---\n")
        _crash_file.flush()
        faulthandler.enable(file=_crash_file, all_threads=True)
    except OSError:
        log.exception("Absturz-Protokoll nicht einrichtbar")


def main() -> int:
    _setup_logging()
    _install_crash_logging()
    # Start und Ende im Log: Fehlt die Ende-Zeile, ist das Programm
    # abgestürzt, nicht geschlossen worden (vorher sahen beide gleich aus).
    log.info("PoE-VIEW2 %s gestartet", __version__)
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
    code = app.exec()
    log.info("PoE-VIEW2 beendet (Code %s)", code)
    return code


if __name__ == "__main__":
    sys.exit(main())
