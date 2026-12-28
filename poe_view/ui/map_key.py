"""Die Taste für Karten: Mods lesen und ``/kills`` schicken, wenn der
GO-Knopf verpasst wurde.

Peter, 2026-12-28: "wir könnten ja, falls man den Go Button verpasst hat,
mit unserem Hotkey die Mods manuell holen und den /kills senden". Ein Druck
ist ein Bild und ein Befehl, wie beim Klick (§go_button).

**Wem die Taste gehört.** Ab Werk ist es dieselbe wie beim Ring von Delve
und bei Kingsmarch ("^"). Windows gibt eine Taste nur einmal her, deshalb
ist sie hier nur angemeldet, solange das Spiel vorn ist und ``wanted()`` es
will (GO für diese Sitzung an, in einer Karte, bis dort Mods und ``/kills``
gelesen sind). Den Vorrang vor dem Ring
meldet ``extras.reserve_key``: Er gibt sie darauf bei seinem nächsten Takt
her, bis dahin schlägt die Anmeldung fehl und wird wiederholt.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer

from poe_view import extras
from poe_view.ui.game_capture import GlobalHotkey, game_is_foreground, key_label

HOTKEY_ID = 0xD33           # 0xD31 Delve, 0xD32 Kingsmarch
_TAKT_MS = 300
# So oft hintereinander darf die Anmeldung scheitern (der Ring gibt die
# Taste erst her), bevor es ein fremdes Programm sein muss.
_GEDULD = 5


class MapKey(QObject):
    def __init__(self, pressed: Callable[[], None], wanted: Callable[[], bool],
                 taken: Callable[[str], None], parent: QObject | None = None) -> None:
        """``taken(text)`` meldet einmal, dass die Taste vergeben ist."""
        super().__init__(parent)
        self._wanted, self._taken = wanted, taken
        self._hotkey = GlobalHotkey(pressed, HOTKEY_ID)
        self._key = ""
        self._gescheitert = 0
        self._takt = QTimer(self)
        self._takt.setInterval(_TAKT_MS)
        self._takt.timeout.connect(self.check)

    @property
    def active(self) -> bool:
        return self._hotkey.active

    def start(self, key: str) -> None:
        """Mit dieser Taste laufen; "" heißt: gar nicht."""
        self.stop()
        self._key = key
        if key:
            self._takt.start()
            self.check()

    def stop(self) -> None:
        self._takt.stop()
        self._gescheitert = 0
        self._release()

    def check(self) -> None:
        if not (game_is_foreground() and self._wanted()):
            self._release()
            return
        extras.reserve_key(True)
        if self._hotkey.active:
            return
        if self._hotkey.register(self._key):
            self._gescheitert = 0
            return
        self._gescheitert += 1
        if self._gescheitert == _GEDULD:
            self._taken(f"{key_label(self._key)} is already used by another program.")

    def _release(self) -> None:
        extras.reserve_key(False)
        self._hotkey.unregister()
