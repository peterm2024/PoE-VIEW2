"""Auswahl einer Taste, die auch im Spiel wirkt (§game_capture.GlobalHotkey):
keine, die links neben der 1, oder eine frei gewählte."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QWidget

from poe_view.ui.game_capture import LEFT_OF_ONE, KeyDialog, key_label

_WAEHLEN = "?"
_FREI = 2       # Platz der frei gewählten Taste, vor "Choose a key…"


class KeyCombo(QComboBox):
    key_changed = Signal(str)

    def __init__(self, key: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.addItem("No key", "")
        self.addItem(key_label(LEFT_OF_ONE), LEFT_OF_ONE)
        if key not in ("", LEFT_OF_ONE):
            self.addItem(key_label(key), key)
        self.addItem("Choose a key…", _WAEHLEN)
        self.setCurrentIndex(max(0, self.findData(key)))
        self._vorige = self.currentIndex()
        self.currentIndexChanged.connect(self._gewaehlt)

    def key(self) -> str:
        return self.currentData()

    def ask(self) -> str:
        """Eigene Methode, damit Tests nicht auf einen Tastendruck warten."""
        dialog = KeyDialog(self)
        return dialog.chosen if dialog.exec() else ""

    def _gewaehlt(self) -> None:
        if self.currentData() == _WAEHLEN:
            neu = self.ask()
            self.blockSignals(True)
            if neu:
                if self.count() > _FREI + 1:        # höchstens eine frei gewählte
                    self.removeItem(_FREI)
                self.insertItem(_FREI, key_label(neu), neu)
                self.setCurrentIndex(_FREI)
            else:
                self.setCurrentIndex(self._vorige)
            self.blockSignals(False)
            if not neu:
                return
        self._vorige = self.currentIndex()
        self.key_changed.emit(self.key())
