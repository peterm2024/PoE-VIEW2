"""Nebenfenster mit Minimieren-Knopf bekommen einen eigenen
Taskleisten-Knopf (``ui/taskbar.py``, FALLSTRICKE #104).

Peter, 2026-12-12: Ein minimiertes "Passive tree"-Fenster tauchte weder
in der Taskleiste noch in Alt+Tab auf. Den Windows-Stil selbst setzt
erst ein natives Fenster — offscreen ist ``show_in_taskbar`` ein No-op.
Geprüft wird hier, dass alle drei Fenster ihn tragen und dass er beim
Zeigen greift; die Wirkung auf ein echtes Fenster belegt die native
Probe (FALLSTRICKE #104)."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog

from poe_view.ui import taskbar
from poe_view.ui.taskbar import _ShowFilter, show_in_taskbar


def _traegt_filter(dialog) -> bool:
    return bool(dialog.findChildren(_ShowFilter))


def test_the_passive_tree_window_gets_a_taskbar_button(qapp) -> None:
    from poe_view.ui.passive_tree_dialog import PassiveTreeDialog
    dialog = PassiveTreeDialog("WitchOfPeter", "Marauder", {}, None, on_change=lambda: None)
    try:
        assert _traegt_filter(dialog)
    finally:
        dialog.deleteLater()


def test_the_zone_table_gets_a_taskbar_button(qapp) -> None:
    from poe_view.ui.zone_table import ZoneTableDialog
    dialog = ZoneTableDialog([], league="Standard")
    try:
        assert _traegt_filter(dialog)
    finally:
        dialog.deleteLater()


def test_the_mod_album_gets_a_taskbar_button(qapp) -> None:
    from poe_view.services.mod_collection import ModCollection
    from poe_view.ui.mod_album import ModAlbumDialog
    dialog = ModAlbumDialog(ModCollection())
    try:
        assert _traegt_filter(dialog)
    finally:
        dialog.deleteLater()


def test_the_style_is_set_on_every_show(qapp, monkeypatch) -> None:
    """Bei JEDEM Zeigen: Qt baut das native Fenster bei manchen Änderungen
    neu, mit frischem Stil."""
    gesetzt = []
    monkeypatch.setattr(taskbar, "_set_app_window", gesetzt.append)
    dialog = QDialog()
    show_in_taskbar(dialog)
    try:
        dialog.show()
        dialog.hide()
        dialog.show()
        assert gesetzt == [dialog, dialog]
    finally:
        dialog.close()
        dialog.deleteLater()


def test_offscreen_it_does_nothing(qapp) -> None:
    """Ohne natives Windows-Fenster kein Stil und kein Fehler."""
    dialog = QDialog()
    try:
        assert taskbar.ex_style(dialog) is None
        taskbar._set_app_window(dialog)
    finally:
        dialog.deleteLater()
