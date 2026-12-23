"""Client.txt-Viewer: die Zeilen der Client.txt als Tabelle, neueste oben,
nach Art ein- und ausblendbar (§4.76.1). Das erste Modul unter
``poe_view/extras`` (§4.76).

Nur lesend und nur auf dem Bildschirm: Chat und Whisper enthalten Namen
anderer Spieler, der Viewer speichert und exportiert nichts davon.
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox
from shiboken6 import isValid

from poe_view.extras import Extra, ExtraContext

_window = None


def open_window(context: ExtraContext) -> None:
    """Das Fenster öffnen oder, wenn es schon offen ist, nach vorn holen.
    Ein neues gibt es, wenn die Client.txt inzwischen eine andere ist."""
    global _window
    pfad = context.client_log_path()
    if pfad is None:
        QMessageBox.information(
            context.parent, "Client log",
            "The client log viewer shows Path of Exile's Client.txt, and the "
            "zone watcher is currently off.\n\nTurn it on under Settings > "
            "Zone Refresh and point it at your Path of Exile folder.")
        return
    from poe_view.extras.client_log.window import ClientLogWindow
    if _alive() and _window.isVisible() and _window.path == pfad:
        _window.raise_()
        _window.activateWindow()
        return
    close_window()
    _window = ClientLogWindow(pfad, context.parent)
    _window.show()


def _alive() -> bool:
    """Das Fenster hängt am Hauptfenster; geht das zu, ist es mit weg —
    die Python-Hülle bliebe sonst als Verweis auf nichts stehen."""
    return _window is not None and isValid(_window)


def close_window() -> None:
    global _window
    if _alive():
        _window.close()
        _window.deleteLater()
    _window = None


def current_window():
    """Das offene Fenster oder ``None`` — für Tests und das Hauptfenster."""
    return _window if _alive() else None


EXTRA = Extra(
    key="client_log",
    title="📜 Client log",
    tooltip="Path of Exile's Client.txt as a table, newest line first: zone "
            "changes, deaths, level-ups, trades, NPC lines and more, with a "
            "search that jumps to the line",
    description="📜 Client log — Path of Exile's Client.txt as a table, newest "
                "line first, filtered by type, with a search that jumps to the line. "
                "Reads only; nothing is stored.",
    open=open_window,
    close=close_window,
)
