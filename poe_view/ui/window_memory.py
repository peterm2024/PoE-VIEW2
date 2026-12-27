"""Nebenfenster merken sich Größe, Lage, Vollbild und Trennbalken.

Peter, 2026-12-27: "Atlas, Delve und Passiv-Tree merken sich die
Fensterwerte nicht." Bis dahin schrieb jedes Fenster das Speichern selbst,
und wer es vergaß, merkte sich nichts. Jetzt genügt eine Zeile am Ende des
Aufbaus, nach ``resize`` mit der Größe fürs erste Mal.

Gespeichert wird beim Schließen. Beendet man PoE-VIEW2 bei offenem Fenster,
geht es mit dem Hauptfenster zu, OHNE ``finished`` zu senden; dafür ruft
dessen ``closeEvent`` ``save_open_windows``.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QObject
from PySide6.QtWidgets import QDialog, QSplitter, QWidget

from poe_view.extras import settings


class WindowMemory(QObject):
    """Gehört dem Fenster, lebt und stirbt mit ihm."""

    def __init__(self, window: QDialog, key: str, splitter: QSplitter | None) -> None:
        super().__init__(window)
        self._window, self._key, self._splitter = window, key, splitter
        window.finished.connect(self.save)

    def restore(self) -> None:
        """``restoreGeometry`` bringt Vollbild mit und holt ein Fenster auf
        einen vorhandenen Bildschirm zurück."""
        ablage = settings()
        for name, setzen in self._teile(lesen=False):
            wert = ablage.value(f"{self._key}/{name}")
            if isinstance(wert, str) and wert:
                setzen(QByteArray.fromBase64(wert.encode("ascii", "ignore")))

    def save(self, *_result) -> None:
        ablage = settings()
        for name, holen in self._teile(lesen=True):
            ablage.setValue(f"{self._key}/{name}", bytes(holen().toBase64()).decode("ascii"))

    def is_open(self) -> bool:
        return self._window.isVisible()

    def _teile(self, lesen: bool) -> list:
        teile = [("geometry", self._window.saveGeometry if lesen else self._window.restoreGeometry)]
        if self._splitter is not None:
            teile.append(("splitter",
                          self._splitter.saveState if lesen else self._splitter.restoreState))
        return teile


def remember_window(window: QDialog, key: str, splitter: QSplitter | None = None) -> None:
    """Den gemerkten Stand einsetzen und beim Schließen wieder merken, in den
    Einstellungen unter ``<key>/geometry`` und ``<key>/splitter``."""
    WindowMemory(window, key, splitter).restore()


def save_open_windows(parent: QWidget) -> None:
    """Alle noch offenen Fenster unter ``parent`` merken."""
    for merker in parent.findChildren(WindowMemory):
        if merker.is_open():
            merker.save()
