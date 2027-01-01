"""Die Liga-Auswahl der Modul-Fenster (ARCHITEKTUR §4.98).

Oben steht die Liga, in der gespielt wird, darunter die übrigen, zu denen es
etwas gibt. Wer oben stehen lässt, geht mit, wenn er die Liga wechselt.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtWidgets import QComboBox, QWidget

_PLAYING = "playing"


class LeagueChoice(QComboBox):
    def __init__(self, playing: Callable[[], str], label: QWidget | None = None) -> None:
        """``label`` verschwindet mit, wenn es nichts auszuwählen gibt."""
        super().__init__()
        self._playing, self._label = playing, label

    def league(self) -> str:
        """Die gezeigte Liga, "" wenn in keiner gespielt wird."""
        wahl = self.currentData()
        return self._playing() if wahl in (None, _PLAYING) else wahl

    def fill(self, others: Iterable[str], none: str = "No league",
             names: dict[str, str] | None = None) -> None:
        """Ohne Signal; was gewählt war, bleibt es. ``none`` steht oben, solange
        in keiner Liga gespielt wird, ``names`` ersetzt Namen in der Anzeige."""
        jetzt = self._playing()
        gewaehlt = self.currentData() or _PLAYING
        self.blockSignals(True)
        self.clear()
        self.addItem(jetzt or none, _PLAYING)
        for name in dict.fromkeys(others):
            if name != jetzt:
                self.addItem((names or {}).get(name, name), name)
        self.setCurrentIndex(max(0, self.findData(gewaehlt)))
        self.blockSignals(False)
        for teil in (self, self._label):
            if teil is not None:
                teil.setVisible(self.count() > 1)
