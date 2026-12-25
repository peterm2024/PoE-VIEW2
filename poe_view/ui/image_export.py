"""Ein Widget als Bild speichern (Peter, 2026-12-25: "die Delve-Grafik/Mine
per Rechtsklick als Grafik speicherbar machen").

Gespeichert wird, was das Widget gerade zeigt (``QWidget.grab``), als PNG.
Der Dialog beginnt in Dokumente\\PoE-VIEW2 wie bei den Prioritätenlisten
(§slot_priorities.list_folder), danach im zuletzt benutzten Ordner — nie im
Arbeitsordner des Programms, der bei der Quellfassung der Projektordner ist.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from poe_view import config
from poe_view.ui import slot_priorities

log = logging.getLogger(__name__)

_FOLDER_KEY = "images/folder"


def _settings() -> QSettings:
    return QSettings(str(config.APP_DATA_DIR / "ui-settings.ini"), QSettings.Format.IniFormat)


def image_folder() -> Path:
    """Der zuletzt benutzte Ordner, sonst Dokumente/PoE-VIEW2. Über das
    Modul gerufen, damit der Umweg der Testsuite (tests/conftest.py) greift."""
    gemerkt = str(_settings().value(_FOLDER_KEY, "") or "")
    if gemerkt and Path(gemerkt).is_dir():
        return Path(gemerkt)
    return slot_priorities._documents_dir() / "PoE-VIEW2"


def file_name(*parts: str) -> str:
    """"delve-mine-Keepers-2026-12-25.png": Teile ohne Zeichen, die Windows
    in Dateinamen nicht mag, und das heutige Datum dahinter."""
    sauber = [re.sub(r'[\\/:*?"<>|\s]+', "-", p).strip("-") for p in parts if p]
    return "-".join([*sauber, date.today().isoformat()]) + ".png"


def save_widget_image(widget: QWidget, name: str,
                      ask: Callable = QFileDialog.getSaveFileName) -> Path | None:
    """Fragt nach dem Ziel und speichert das Bild. ``None``, wenn abgebrochen
    oder nicht schreibbar (dann mit Meldung)."""
    ordner = image_folder()
    try:
        ordner.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass                        # der Dialog zeigt dann eben einen anderen Ordner
    ziel, _ = ask(widget, "Save as image", str(ordner / name), "PNG image (*.png)")
    if not ziel:
        return None
    pfad = Path(ziel)
    if pfad.suffix.lower() != ".png":
        pfad = pfad.with_name(pfad.name + ".png")
    if not widget.grab().save(str(pfad), "PNG"):
        log.warning("Bild nicht speicherbar: %s", pfad)
        QMessageBox.warning(widget, "Save as image", f"Could not write\n{pfad}")
        return None
    _settings().setValue(_FOLDER_KEY, str(pfad.parent))
    return pfad
