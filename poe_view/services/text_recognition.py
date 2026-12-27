"""Wörter auf einem Bild lesen, mit der in Windows eingebauten
Texterkennung, und Bilder aufheben, auf denen etwas nicht zu lesen war.

Für die Module (§extras/api): Sie bringen keine eigenen Bibliotheken mit,
deshalb liegt das hier und nicht bei ihnen. Was die Wörter bedeuten, weiß
nur das Modul. Die Regeln gelten für jedes (ARCHITEKTUR §4.88):

- **Ein Tastendruck, ein Bild.** Nie per Zeit, nie als Reaktion auf etwas.
  GGGs Regel: "Reading from the screen or clipboard may only be performed
  once per manual key press" (docs/api-notes/ggg-api.md).
- **Lesen löst nie eine Eingabe ans Spiel aus.**
- **Das Bild verlässt den Rechner nie.** Gespeichert wird es nur, wenn
  etwas darauf nicht zu lesen war (``keep_image``).

In der .exe steckt die Texterkennung immer. Im Quellcode-Betrieb braucht
sie die Pakete aus ``requirements-ocr.txt``; fehlen sie, sagt
``available`` Nein.
"""

from __future__ import annotations

import importlib.util
import logging
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

from poe_view import config

log = logging.getLogger(__name__)

_PAKETE = ("winrt.windows.media.ocr", "winrt.windows.graphics.imaging",
           "winrt.windows.storage.streams", "winrt.windows.foundation.collections",
           "winrt.windows.globalization")
# So lange darf eine Erkennung dauern (gemessen: 80 ms für 2560×1440).
_TIMEOUT_S = 5.0
_RAND = 40


class Word(NamedTuple):
    """Ein erkanntes Wort mit seiner Lage im gelesenen Bild."""

    text: str
    x: float
    y: float
    w: float
    h: float


Recognizer = Callable[[QImage], list[Word]]


def available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return all(importlib.util.find_spec(p) is not None for p in _PAKETE)
    except ModuleNotFoundError:
        return False


def with_margin(bild: QImage) -> QImage:
    """Schrift am Bildrand erkennt Windows schlechter."""
    gross = QImage(bild.width() + 2 * _RAND, bild.height() + 2 * _RAND,
                   QImage.Format.Format_ARGB32)
    gross.fill(QColor("#101010"))
    maler = QPainter(gross)
    maler.drawImage(_RAND, _RAND, bild)
    maler.end()
    return gross


def scaled(bild: QImage, faktor: float) -> QImage:
    if faktor == 1:
        return bild
    return bild.scaled(round(bild.width() * faktor), round(bild.height() * faktor),
                       Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)


# Windows' Texterkennung ist asynchron und darf im Qt-Thread nicht
# blockierend abgewartet werden — deshalb ein eigener Thread.
_pool: ThreadPoolExecutor | None = None


def recognize(bild: QImage) -> list[Word]:
    """Ein Bild durch die Texterkennung von Windows."""
    global _pool
    if _pool is None:
        _pool = ThreadPoolExecutor(1, thread_name_prefix="ocr")
    roh = bild.convertToFormat(QImage.Format.Format_ARGB32)     # im Speicher BGRA
    daten = bytes(roh.constBits())
    return _pool.submit(_recognize, daten, roh.width(), roh.height()).result(_TIMEOUT_S)


def _recognize(daten: bytes, breite: int, hoehe: int) -> list[Word]:
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("Windows hat keine Sprache mit Texterkennung installiert")
    schreiber = DataWriter()
    schreiber.write_bytes(daten)
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        schreiber.detach_buffer(), BitmapPixelFormat.BGRA8, breite, hoehe)
    ergebnis = engine.recognize_async(bitmap).get()
    return [Word(w.text, w.bounding_rect.x, w.bounding_rect.y, w.bounding_rect.width,
                 w.bounding_rect.height) for zeile in ergebnis.lines for w in zeile.words]


# --- Bilder, auf denen etwas fehlte ---------------------------------------- #

KEEP = 20


def unread_dir() -> Path:
    """Im Log-Ordner, damit die Bilder dort liegen, wo man bei Fehlern
    nachsieht. Der Name stammt von Delve, dem ersten, das sie brauchte."""
    return config.LOG_DIR / "delve-unread"


def keep_image(bild: QImage, fehlt: list[str], prefix: str) -> Path | None:
    """Ein Bild aufheben, auf dem ``fehlt`` nicht zu lesen war. ``prefix``
    trennt die Bilder der Module ("recruits"); von den eigenen bleiben nur
    die jüngsten ``KEEP``. Ein Fehler dabei darf die Ablesung nicht kosten."""
    if not fehlt:
        return None
    ordner = unread_dir()
    ziel = ordner / f"{prefix}-{datetime.now():%Y%m%d-%H%M%S-%f}.png"
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        if not bild.save(str(ziel)):
            raise OSError("Qt konnte das Bild nicht schreiben")
        for alt in sorted(ordner.glob(f"{prefix}-*.png"))[:-KEEP]:
            alt.unlink()
    except OSError:
        log.exception("%s: Bild nicht gespeichert", prefix)
        return None
    log.info("%s: aufgehoben wegen %s; Bild: %s", prefix, ", ".join(fehlt), ziel.name)
    return ziel
