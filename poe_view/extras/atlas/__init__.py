"""Atlas als Bild: jede Karte des Atlas an ihrer Stelle, mit Linien, Stand
und Stufe, dazu die Sonderknoten — je Liga, auch für frühere Seasons
(ARCHITEKTUR §4.80).

Peter, 2026-12-23: "danach als neues Modul den Atlas in einem eigenen
Release"; 2026-12-25 zum Entwurf: "Entwurf passt", Sonderknoten "auch
mitnhemen", "Ja, Seasons aufheben". Das zweite Modul unter
``poe_view/extras`` (§4.76). Die Atlas-Spalte der Zonen-Tabelle bleibt,
wo sie ist; beide lesen dieselben Punkte (§services.atlas.remembered_points).
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox
from shiboken6 import isValid

from poe_view.extras.api import Extra, ExtraContext

_window = None


def no_log_text(context: ExtraContext) -> str:
    return ("Your atlas is read from Path of Exile's Client.txt, where every atlas "
            f"point appears, {context.client_log_problem()}; the atlas then fills "
            "itself from your game log, including every point you got before.")


def _laden(context: ExtraContext) -> tuple[list, list | None]:
    """(Punkte, Zonen-Zeilen). Erst die Zeilen: Sie frischen dabei die
    gespeicherten Punkte auf."""
    zeilen = context.zone_records()
    return context.atlas_points(), zeilen


def open_window(context: ExtraContext) -> None:
    global _window
    if context.client_log_path() is None:
        QMessageBox.information(context.parent, "Atlas", no_log_text(context))
        return
    if _alive() and _window.isVisible():
        _window.refresh()
        _window.raise_()
        _window.activateWindow()
        return
    from poe_view.extras.atlas.window import AtlasWindow
    close_window()
    _window = AtlasWindow(lambda: _laden(context),
                          current_league=context.current_league,
                          character_level=context.character_level,
                          parent=context.parent)
    _window.show()


def _alive() -> bool:
    return _window is not None and isValid(_window)


def close_window() -> None:
    global _window
    if _alive():
        _window.close()
        _window.deleteLater()
    _window = None


def current_window():
    return _window if _alive() else None


EXTRA = Extra(
    key="atlas",
    title="🧭 Atlas",
    tooltip="Your atlas as a picture: which maps are done, which you entered without "
            "a point, which are still open",
    description="Atlas — every map at its place, done or open, per league",
    open=open_window,
    close=close_window,
)
