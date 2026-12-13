"""Der Orgelbass für einen besonders guten Fund (ARCHITEKTUR §4.66).

Peter, 2026-12-13: "... bei einem besonders gutem Item sogar einen Ton
(einen tiefen Orgel-Bass, was richtig mächtiges) abspielen."

**Gerechnet, nicht mitgeliefert** — wie der /kills-Gong (§kills_reminder):
keine Audiodatei im Repo, keine Lizenzfrage, kein Multimedia-Modul in der
.exe. Ein Akkord aus Orgelpfeifen, C-G-C über vier Oktaven (die leere
Quinte klingt mächtiger als ein Dur-Dreiklang und nie fröhlich), jede
Pfeife mit ihren Obertönen.

**Der Grundton allein trüge nicht.** Das tiefe C (32,7 Hz) geben
Laptop-Lautsprecher und viele Headsets praktisch nicht wieder. Die
Obertöne der tiefen Pfeifen und die höheren Pfeifen darüber lassen das
Ohr den Bass trotzdem hören ("fehlender Grundton") — auf großen
Lautsprechern kommt er dazu.

Abgespielt asynchron über ``winsound``; außerhalb von Windows bleibt es
beim Systemton. Die Datei wird einmal geschrieben und liegt dann im
Datenordner; ``VERSION`` im Namen, damit ein geänderter Klang die alte
Datei nicht weiterbenutzt.
"""

from __future__ import annotations

import logging
import math
import struct
import sys
import wave
from pathlib import Path

from PySide6.QtWidgets import QApplication

from poe_view import config

log = logging.getLogger(__name__)

VERSION = 1
_RATE = 44_100
DAUER_S = 2.6
_ANSTIEG_S = 0.09        # Orgelpfeifen sprechen weich an, nicht wie ein Schlag
_AUSKLANG_S = 0.7
# (Frequenz in Hz, Lautstärke): C1, C2, G2, C3, G3, C4.
PFEIFEN = ((32.70, 1.0), (65.41, 0.9), (98.00, 0.6), (130.81, 0.55),
           (196.00, 0.35), (261.63, 0.3))
# Obertöne je Pfeife (Vielfaches, Anteil) — ein Prinzipal-Register.
OBERTOENE = ((1, 1.0), (2, 0.5), (3, 0.3), (4, 0.18), (5, 0.1), (6, 0.06))
_SPITZE = 0.6


def sound_path() -> Path:
    """Funktion statt Konstante (CLAUDE.md, "Tests")."""
    return config.APP_DATA_DIR / f"good-find-organ-v{VERSION}.wav"


def samples() -> list[float]:
    """Der Klang als Folge von Werten -1..1 (auf die Spitze normiert)."""
    teile = [(2 * math.pi * f * k / _RATE, amp * anteil)
             for f, amp in PFEIFEN for k, anteil in OBERTOENE
             if f * k < _RATE / 2]
    anzahl = int(_RATE * DAUER_S)
    werte = []
    for n in range(anzahl):
        t = n / _RATE
        huelle = min(t / _ANSTIEG_S, 1.0, (DAUER_S - t) / _AUSKLANG_S)
        werte.append(huelle * sum(a * math.sin(w * n) for w, a in teile))
    spitze = max(abs(w) for w in werte) or 1.0
    return [w / spitze for w in werte]


def write_sound(path: Path) -> None:
    """Als 16-Bit-Mono-WAV schreiben."""
    daten = b"".join(struct.pack("<h", int(32767 * _SPITZE * w)) for w in samples())
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as datei:
        datei.setnchannels(1)
        datei.setsampwidth(2)
        datei.setframerate(_RATE)
        datei.writeframes(daten)


def play() -> None:
    """Asynchron abspielen. Ein Fehler hier darf nichts aufhalten; es
    bleibt dann beim Systemton."""
    try:
        if sys.platform != "win32":
            QApplication.beep()
            return
        import winsound
        pfad = sound_path()
        if not pfad.exists():
            write_sound(pfad)
        winsound.PlaySound(str(pfad), winsound.SND_FILENAME | winsound.SND_ASYNC
                           | winsound.SND_NODEFAULT)
    except Exception:  # noqa: BLE001 — siehe Docstring
        log.exception("Guter Fund: Orgelbass nicht abgespielt")
        QApplication.beep()
