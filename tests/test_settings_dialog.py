"""Tests für den Settings-Dialog: Reiter "External Tools" (frei
konfigurierbare Nachschlagewerke, ab Werk leer — Peter, 2026-08-02),
"Columns" (Peter, 2026-08-01: "die Möglichkeit, die angezeigten Spalten
einzustellen") und "Zone Refresh" (Peter, 2026-08-01: "Erst nach
Zonenwechsel gibt es einen Refresh")."""

from PySide6.QtCore import Qt

from poe_view.ui.external_tools import ToolEntry
from poe_view.ui.settings_dialog import SettingsDialog


def _dialog(entries=None, columns=None, zone_enabled=False, zone_path=""):
    return SettingsDialog(entries or [], columns or [], zone_enabled, zone_path)


def test_loads_the_given_entries_into_the_table(qapp) -> None:
    entries = [ToolEntry("Wiki A", "https://a.example.test/{slug}"),
              ToolEntry("Wiki B", "https://b.example.test/{slug}", enabled=False)]
    dialog = _dialog(entries=entries)
    assert dialog.result_entries() == entries


def test_add_button_appends_an_empty_row_that_is_skipped_until_filled(qapp) -> None:
    dialog = _dialog()
    dialog._add_row(ToolEntry("", "https://"))
    assert dialog.result_entries() == []


def test_remove_button_deletes_the_selected_row(qapp) -> None:
    entries = [ToolEntry("Wiki A", "https://a.example.test/{slug}"),
              ToolEntry("Wiki B", "https://b.example.test/{slug}")]
    dialog = _dialog(entries=entries)
    dialog._table.selectRow(0)
    dialog._remove_selected_row()
    remaining = dialog.result_entries()
    assert len(remaining) == 1
    assert remaining[0].name == "Wiki B"


def test_unchecking_the_checkbox_disables_the_entry(qapp) -> None:
    dialog = _dialog(entries=[ToolEntry("Wiki A", "https://a.example.test/{slug}", enabled=True)])
    dialog._table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    assert dialog.result_entries()[0].enabled is False


def test_editing_name_and_template_cells_is_reflected_in_the_result(qapp) -> None:
    dialog = _dialog(entries=[ToolEntry("Old Name", "https://old.test/{slug}")])
    dialog._table.item(0, 1).setText("New Name")
    dialog._table.item(0, 2).setText("https://new.test/{slug}")
    result = dialog.result_entries()
    assert result[0].name == "New Name"
    assert result[0].url_template == "https://new.test/{slug}"


def test_the_separator_column_shows_an_example_and_returns_the_choice(qapp) -> None:
    """Peter, 2026-12-16: "das Trennzeichen ist hier kein "_" sondern ein
    "-" bzw. "+" bei der Suche ... eine Spalte mit Trennzeichen"."""
    dialog = _dialog(entries=[ToolEntry("Wiki", "https://a.example.test/{slug}"),
                              ToolEntry("Preise", "https://b.example.test/{slug}",
                                        separator="-")])
    wiki, preise = (dialog._table.cellWidget(z, 3) for z in (0, 1))
    assert [wiki.itemText(i) for i in range(wiki.count())] == [
        "_   Jeweller's_Orb", "-   jewellers-orb", "+   Jeweller's+Orb"]
    assert (wiki.currentData(), preise.currentData()) == ("_", "-")
    wiki.setCurrentIndex(2)
    assert [e.separator for e in dialog.result_entries()] == ["+", "-"]
    dialog._table.selectRow(0)
    dialog._remove_selected_row()
    assert [(e.name, e.separator) for e in dialog.result_entries()] == [("Preise", "-")]


# --- Reiter "Columns": Sichtbarkeit + Reihenfolge (Peter, 2026-08-01) ---

def test_loads_the_given_column_config_into_the_list(qapp) -> None:
    config = [("Name", True), ("Type", False), ("Value", True)]
    dialog = _dialog(columns=config)
    assert dialog.result_column_config() == config


def test_unchecking_a_column_hides_it_without_changing_order(qapp) -> None:
    dialog = _dialog(columns=[("Name", True), ("Type", True)])
    dialog._column_list.item(1).setCheckState(Qt.CheckState.Unchecked)
    assert dialog.result_column_config() == [("Name", True), ("Type", False)]


def test_reordering_the_list_changes_the_result_order(qapp) -> None:
    """Simuliert das Ergebnis eines Drag&Drop-Umsortierens: die Reihenfolge
    der QListWidgetItems bestimmt direkt die Ergebnis-Reihenfolge, ganz
    ohne die Drag-Geste selbst nachzubilden."""
    dialog = _dialog(columns=[("Name", True), ("Type", True), ("Value", True)])
    item = dialog._column_list.takeItem(2)  # "Value"
    dialog._column_list.insertItem(0, item)
    assert dialog.result_column_config() == [("Value", True), ("Name", True), ("Type", True)]


# --- Reiter "Zone Refresh": Peter gibt den Pfad explizit an ------------- #

def test_loads_the_given_enabled_flag_and_path(qapp) -> None:
    dialog = _dialog(zone_enabled=True, zone_path=r"C:\PoE")
    assert dialog.result_zone_watcher_config() == (True, r"C:\PoE")


def test_defaults_to_disabled_with_an_empty_path(qapp) -> None:
    dialog = _dialog()
    assert dialog.result_zone_watcher_config() == (False, "")


def test_toggling_the_checkbox_is_reflected_in_the_result(qapp) -> None:
    dialog = _dialog(zone_enabled=False)
    dialog._zone_enabled_check.setChecked(True)
    assert dialog.result_zone_watcher_config()[0] is True


def test_editing_the_path_field_is_reflected_in_the_result(qapp) -> None:
    dialog = _dialog()
    dialog._zone_path_edit.setText(r"D:\Games\Path of Exile")
    assert dialog.result_zone_watcher_config()[1] == r"D:\Games\Path of Exile"


def test_status_label_confirms_a_resolvable_path(qapp, tmp_path) -> None:
    log = tmp_path / "Client.txt"
    log.write_text("", encoding="utf-8")
    dialog = _dialog()
    dialog._zone_path_edit.setText(str(tmp_path))
    assert "Found" in dialog._zone_path_status.text()


def test_status_label_flags_an_unresolvable_path(qapp) -> None:
    dialog = _dialog()
    dialog._zone_path_edit.setText(r"Z:\does\not\exist")
    assert "No Client.txt" in dialog._zone_path_status.text()


def test_status_label_is_empty_for_an_empty_path(qapp) -> None:
    dialog = _dialog(zone_path=r"C:\PoE")
    dialog._zone_path_edit.setText("")
    assert dialog._zone_path_status.text() == ""


# --- Sprachgrenze -------------------------------------------------------- #

def _visible_texts(dialog) -> list[str]:
    """Alles, was im Dialog tatsaechlich lesbar ist — quer durch die
    Widget-Arten, damit kein Feld durchrutscht, nur weil es kein QLabel
    ist."""
    from PySide6.QtWidgets import (QAbstractButton, QLabel, QLineEdit,
                                   QTabWidget)

    texts = [dialog.windowTitle()]
    for kind in (QLabel, QAbstractButton):
        for widget in dialog.findChildren(kind):
            texts.append(widget.text())
            texts.append(widget.toolTip())
    for edit in dialog.findChildren(QLineEdit):
        texts.append(edit.placeholderText())
    for tabs in dialog.findChildren(QTabWidget):
        texts += [tabs.tabText(i) for i in range(tabs.count())]
    table = dialog._table
    texts += [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
    return [t for t in texts if t]


def test_the_settings_dialog_is_written_in_english_like_the_rest_of_the_ui(qapp) -> None:
    """Oberflaeche und README sind englisch, Kommentare und Projektdoku
    deutsch (bewusste Trennung, gleiche Regel wie in help_dialog.py).
    Dieser Dialog war bis 2026-08-05 die einzige Ausnahme: Reiter
    englisch, Titel und saemtliche Beschriftungen deutsch. Fuer die
    Zielgruppe waere er damit ueber weite Strecken unlesbar."""
    dialog = _dialog(entries=[ToolEntry("Wiki", "https://x.example.test/{slug}")],
                     columns=[("Name", True)], zone_path="C:/nirgendwo")
    text = " ".join(_visible_texts(dialog)).lower()

    for umlaut in "äöüß":
        assert umlaut not in text, f"deutscher Text im Settings-Dialog: {umlaut!r}"
    for german in (" der ", " die ", " das ", " und ", " oder ", " nicht ",
                   " wird ", " werden ", "einstellungen", "gefunden",
                   "hinzufügen", "entfernen", "durchsuchen"):
        assert german not in text, f"deutscher Text im Settings-Dialog: {german!r}"

    dialog.deleteLater()


def test_the_language_check_actually_sees_every_kind_of_field(qapp) -> None:
    """Gegenprobe zum Test darueber: Er taugt nur, wenn er die Felder
    wirklich einsammelt. Geprueft an je einem Vertreter aus jeder Quelle
    — Titel, Reiter, Label, Knopf, Tabellenkopf, Platzhalter."""
    dialog = _dialog(zone_path="C:/nirgendwo")
    texts = _visible_texts(dialog)

    assert "PoE-VIEW2 — Settings" in texts          # Fenstertitel
    assert "Zone Refresh" in texts                  # Reiter
    assert "Add" in texts and "Browse…" in texts    # Knoepfe
    assert "URL template" in texts                  # Tabellenkopf
    assert any("{slug}" in t for t in texts)        # Label
    assert any("SteamLibrary" in t for t in texts)  # Platzhalter

    dialog.deleteLater()



def test_the_clipboard_switch_is_off_and_returns_the_choice(qapp) -> None:
    aus, an = _dialog(), SettingsDialog([], [], False, "", copied_mods_enabled=True)
    assert aus.result_copied_mods_enabled() is False
    assert an.result_copied_mods_enabled() is True
    aus.deleteLater()
    an.deleteLater()


def test_the_kills_reminder_box_shows_and_returns_the_choice(qapp) -> None:
    from poe_view.ui.settings_dialog import SettingsDialog
    aus = SettingsDialog([], [], False, "")
    an = SettingsDialog([], [], False, "", kills_reminder_enabled=True)
    try:
        assert aus.result_kills_reminder_enabled() is False
        assert an.result_kills_reminder_enabled() is True
        an._kills_reminder_check.setChecked(False)
        assert an.result_kills_reminder_enabled() is False
    finally:
        aus.deleteLater()
        an.deleteLater()


def test_a_module_has_its_own_boxes_and_they_go_grey_with_it(qapp) -> None:
    from poe_view.ui.settings_dialog import ExtraRow, SettingsDialog
    dialog = SettingsDialog([], [], False, "", extras=[
        ExtraRow("lab", "Lab", True, switches=(("lab/board", "Board", True),
                                               ("lab/stopwatch", "Stopwatch", False))),
        ExtraRow("aus", "Aus", False, switches=(("aus/x", "X", True),))])
    try:
        assert dialog.result_extra_switches() == {"lab/board": True, "lab/stopwatch": False,
                                                  "aus/x": True}
        assert dialog._extra_switches["lab/board"].isEnabled()
        assert not dialog._extra_switches["aus/x"].isEnabled()
        dialog._extra_checks["lab"].setChecked(False)
        assert not dialog._extra_switches["lab/board"].isEnabled()
        dialog._extra_switches["lab/stopwatch"].setChecked(True)
        assert dialog.result_extra_switches()["lab/stopwatch"] is True
        assert dialog.result_extras_enabled() == {"lab": False, "aus": False}
    finally:
        dialog.deleteLater()
