"""Settings-Dialog mit mehreren Reitern (Peter, 2026-08-01), darunter:

- "External Tools": das konfigurierbare Rechtsklick-Menü ("Das
  Rechtsklick-Menü ist variabel... dann kann man z.B. das Wiki selber
  einbinden").
- "Columns": welche Item-Tabellen-Spalten sichtbar sind und in welcher
  Reihenfolge ("Wir haben ja alle möglichen Attribute pro Item... die
  Möglichkeit, die angezeigten Spalten einzustellen").
- "Zone Refresh": ob und über welchen Pfad PoE-VIEW2 Peters eigene
  Client.txt beobachtet, um beim Zonenwechsel gezielt die gerade offene
  Ansicht neu zu laden ("Erst nach Zonenwechsel gibt es einen Refresh").
  Standardmäßig AUS, Pfad muss Peter selbst eintragen — kein Rätselraten
  über Installationsorte.

Bewusst schlichte Tabelle/Liste statt eigener Zeilen-Widgets — Peter ist
kein Python-Programmierer und bearbeitet hier nur Text/Häkchen/
Reihenfolge, keinen Code. Persistiert wird über ``main_window.py``
(QSettings), dieser Dialog kennt nur die reinen Datenlisten/-werte
rein/raus.

**Texte auf Englisch**, wie die gesamte Oberfläche und die README —
Kommentare und Projektdoku bleiben deutsch (bewusste Trennung, siehe
README/ARCHITEKTUR, gleiche Regel wie in ``help_dialog.py``). Dieser
Dialog war bis 2026-08-05 die einzige Ausnahme: Reiter englisch, Titel
und sämtliche Beschriftungen deutsch. Aufgefallen ist das beim
Spielertest — für die Zielgruppe wäre der Dialog damit über weite
Strecken unlesbar gewesen. Ein Test hält die Grenze jetzt fest, sonst
verrutscht sie beim nächsten neuen Feld wieder."""

from __future__ import annotations

from typing import NamedTuple
from urllib.parse import unquote

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton,
                               QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout,
                               QWidget)

from poe_view.services.zone_watcher import resolve_client_log_path
from poe_view.ui import compact_browser
from poe_view.ui.external_tools import SEPARATORS, ToolEntry
from poe_view.ui.game_capture import LEFT_OF_ONE
from poe_view.ui.key_combo import KeyCombo

_COL_ENABLED, _COL_NAME, _COL_TEMPLATE, _COL_SEPARATOR = range(4)
# Den Schalter darf nur der Nutzer umlegen (§compact_browser).
MENU_HINT = ("PoE-VIEW2 can add “Open link in this window”, “View picture” and “Back”. To allow it, once: "
             "click “Set up add-ons…”, enter edge://extensions in the address bar there, "
             "switch on “Developer mode” and close that window.")


def _separator_example(schreibweise) -> str:
    """"Jeweller's Orb", lesbar (ohne %27 aus der Suchform)."""
    return unquote(schreibweise("Jeweller's Orb"))


class ExtraRow(NamedTuple):
    """Eine Zeile im Reiter "Extras". ``locked``: nicht ladbar, ``note``
    sagt dann, warum. ``switches``: eigene Häkchen des Moduls, je
    (Schlüssel, Text, an)."""

    key: str
    text: str
    enabled: bool
    note: str = ""
    locked: bool = False
    switches: tuple[tuple[str, str, bool], ...] = ()


class SettingsDialog(QDialog):
    def __init__(self, entries: list[ToolEntry], column_config: list[tuple[str, bool]],
                zone_watcher_enabled: bool, zone_watcher_path: str,
                parent=None, *, update_check_enabled: bool = True,
                kills_reminder_enabled: bool = False,
                find_overlay_enabled: bool = True, copied_mods_enabled: bool = False,
                go_on: bool = False,
                map_key: str = LEFT_OF_ONE,
                extras: list[ExtraRow] | None = None,
                open_extras_folder=None,
                compact_window_enabled: bool = False,
                edge_finder=compact_browser.find_edge,
                setup_addons=None) -> None:
        super().__init__(parent)
        self._edge_finder = edge_finder
        self._setup_addons = setup_addons
        self._open_extras_folder = open_extras_folder
        self.setWindowTitle("PoE-VIEW2 — Settings")
        self.resize(720, 420)

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self._build_tools_tab(entries, compact_window_enabled), "External Tools")
        tabs.addTab(self._build_columns_tab(column_config), "Columns")
        tabs.addTab(self._build_item_window_tab(copied_mods_enabled), "Item Window")
        tabs.addTab(self._build_zone_refresh_tab(zone_watcher_enabled, zone_watcher_path,
                                                 kills_reminder_enabled, find_overlay_enabled,
                                                 go_on, map_key),
                    "Zone Refresh")
        tabs.addTab(self._build_updates_tab(update_check_enabled), "Updates")
        tabs.addTab(self._build_extras_tab(extras or []), "Extras")
        layout.addWidget(tabs)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # --- Reiter "External Tools" ------------------------------------- #

    def _build_tools_tab(self, entries: list[ToolEntry],
                         compact_window_enabled: bool = False) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(QLabel(
            "Right-click menu for items — add your own reference sites "
            "here.\nThe list is empty out of the box: PoE-VIEW2 "
            "deliberately ships without any third-party site."))

        self._table = QTableWidget(0, 4)
        self._table.setHorizontalHeaderLabels(["Active", "Name", "URL template", "Separator"])
        self._table.horizontalHeader().setSectionResizeMode(_COL_TEMPLATE, QHeaderView.ResizeMode.Stretch)
        self._table.setColumnWidth(_COL_ENABLED, 50)
        self._table.setColumnWidth(_COL_SEPARATOR, 170)
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        for entry in entries:
            self._add_row(entry)
        layout.addWidget(self._table)

        # Platzhalter und Schreibweisen: external_tools.FIELDS/FORMATS.
        hinweis = QLabel(
            "Placeholders: {name} {unique} {base} {class} {group} {league}. "
            "Style after a colon, e.g. {base:-}:\n"
            "_ wiki style, - page-name style, + search style, lower, json. "
            "{slug} is {name} in the Separator column's style.\n"
            "If a placeholder has no value (e.g. {unique} on a rare), the entry "
            "is left out for that item. Entries without placeholders are "
            "favourites: a toolbar button only, not in the right-click menu.")
        hinweis.setWordWrap(True)
        layout.addWidget(hinweis)

        row_buttons = QHBoxLayout()
        add_button = QPushButton("Add")
        add_button.clicked.connect(lambda: self._add_row(ToolEntry("", "https://")))
        remove_button = QPushButton("Remove")
        remove_button.clicked.connect(self._remove_selected_row)
        row_buttons.addWidget(add_button)
        row_buttons.addWidget(remove_button)
        row_buttons.addStretch(1)
        layout.addLayout(row_buttons)

        # Schmales Edge-Fenster (compact_browser.py): ab Werk aus, beim
        # Einschalten wird geprüft, ob Edge da ist (Peter, 2026-12-23:
        # "explizit über Settings eingestellt werden, zuvor überprüft").
        self._compact_check = QCheckBox(
            "Open these links in a compact Microsoft Edge window next to PoE-VIEW2")
        self._compact_check.setToolTip(
            "An Edge window without address bar or tabs, beside PoE-VIEW2.\n"
            "One window: a new link replaces "
            "the open page, and the window keeps the place you move it to.\n"
            "Off: links open in your normal browser.")
        self._compact_status = QLabel()
        self._compact_status.setWordWrap(True)
        self._compact_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if compact_window_enabled and self._edge_finder() is None:
            compact_window_enabled = False
        # Add-ons wie ein Werbeblocker: einmal selbst im eigenen Profil
        # installieren (Peter, 2026-12-23, "Variante B").
        self._addons_button = QPushButton("Set up add-ons…")
        self._addons_button.setToolTip(
            "Opens the compact window's own Edge profile as a normal window in\n"
            "Microsoft's add-on store, so you can install an ad blocker there.\n"
            "Your normal Edge stays untouched. Don't sign in there: PoE-VIEW2\n"
            "keeps this profile free of accounts and resets it if one appears.")
        self._addons_button.clicked.connect(self._on_setup_addons)
        self._compact_check.setChecked(compact_window_enabled)
        self._update_compact_status()
        self._compact_check.toggled.connect(self._on_compact_toggled)
        zeile = QHBoxLayout()
        zeile.addWidget(self._compact_check)
        zeile.addStretch(1)
        zeile.addWidget(self._addons_button)
        layout.addLayout(zeile)
        layout.addWidget(self._compact_status)
        return tab

    def _on_setup_addons(self) -> None:
        if self._setup_addons is not None:
            self._setup_addons()

    def _update_compact_status(self) -> None:
        edge = self._edge_finder() if self._compact_check.isChecked() else None
        an = compact_browser.developer_mode(compact_browser.profile_dir())
        self._compact_status.setText(
            f"Edge: {edge}\nIts right-click menu: " + (
                "“Open link in this window”, “View picture” and “Back” are on."
                if an else MENU_HINT) if edge else "")
        self._compact_status.setVisible(edge is not None)
        self._addons_button.setEnabled(edge is not None and self._setup_addons is not None)

    def _on_compact_toggled(self, checked: bool) -> None:
        if checked and self._edge_finder() is None:
            QMessageBox.information(
                self, "Microsoft Edge not found",
                "PoE-VIEW2 could not find Microsoft Edge (msedge.exe) on this "
                "computer.\nLinks keep opening in your normal browser.")
            self._compact_check.setChecked(False)
        self._update_compact_status()

    def result_compact_window_enabled(self) -> bool:
        return self._compact_check.isChecked()

    def _add_row(self, entry: ToolEntry) -> None:
        row = self._table.rowCount()
        self._table.insertRow(row)

        checkbox_item = QTableWidgetItem()
        checkbox_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled
                               | Qt.ItemFlag.ItemIsSelectable)
        checkbox_item.setCheckState(Qt.CheckState.Checked if entry.enabled else Qt.CheckState.Unchecked)
        self._table.setItem(row, _COL_ENABLED, checkbox_item)
        self._table.setItem(row, _COL_NAME, QTableWidgetItem(entry.name))
        self._table.setItem(row, _COL_TEMPLATE, QTableWidgetItem(entry.url_template))
        # Mit Beispiel statt nur des Zeichens: Man sieht, dass "-" auch
        # klein schreibt und den Apostroph weglässt.
        auswahl = QComboBox()
        for zeichen, schreibweise in SEPARATORS.items():
            auswahl.addItem(f"{zeichen}   {_separator_example(schreibweise)}", zeichen)
        auswahl.setCurrentIndex(max(0, auswahl.findData(entry.separator)))
        self._table.setCellWidget(row, _COL_SEPARATOR, auswahl)

    def _remove_selected_row(self) -> None:
        rows = {index.row() for index in self._table.selectedIndexes()}
        for row in sorted(rows, reverse=True):
            self._table.removeRow(row)

    def result_entries(self) -> list[ToolEntry]:
        """Nur Zeilen mit ausgefülltem Namen UND Vorlage — leere
        Neu-Zeilen (z. B. "Hinzufügen" geklickt, dann doch nicht befüllt)
        werden stillschweigend übersprungen statt kaputte Menüeinträge zu
        erzeugen."""
        entries = []
        for row in range(self._table.rowCount()):
            name = self._table.item(row, _COL_NAME).text().strip()
            template = self._table.item(row, _COL_TEMPLATE).text().strip()
            if not name or not template:
                continue
            enabled = self._table.item(row, _COL_ENABLED).checkState() == Qt.CheckState.Checked
            separator = self._table.cellWidget(row, _COL_SEPARATOR).currentData()
            entries.append(ToolEntry(name, template, enabled, separator))
        return entries

    # --- Reiter "Columns" ---------------------------------------------- #

    def _build_columns_tab(self, column_config: list[tuple[str, bool]]) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(QLabel(
            "Columns of the item table and their order "
            "(tick = visible, drag to reorder):"))

        self._column_list = QListWidget()
        self._column_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        for name, visible in column_config:
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled
                          | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled)
            item.setCheckState(Qt.CheckState.Checked if visible else Qt.CheckState.Unchecked)
            self._column_list.addItem(item)
        layout.addWidget(self._column_list)
        return tab

    def result_column_config(self) -> list[tuple[str, bool]]:
        return [
            (self._column_list.item(row).text(),
             self._column_list.item(row).checkState() == Qt.CheckState.Checked)
            for row in range(self._column_list.count())
        ]

    # --- Reiter "Item Window" (§4.96) ----------------------------------- #

    def _build_item_window_tab(self, enabled: bool) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        text = QLabel(
            "GGG's API only gives the finished lines of an item. The game knows more: "
            "Ctrl+Alt+C on an item copies the name, tier and range of every modifier. "
            "With them the Dust column shows one number where it otherwise only knows "
            "a range.")
        text.setWordWrap(True)
        layout.addWidget(text)
        self._copied_mods_check = QCheckBox(
            "While an item window is open, take over the item I copy in the game")
        self._copied_mods_check.setChecked(enabled)
        layout.addWidget(self._copied_mods_check)
        mehr = QLabel(
            "Double-click a magic or rare item to open its window, then press "
            "Ctrl+Alt+C on the same item in Path of Exile. The clipboard is read once "
            "for each copy, only while Path of Exile is in front and the window is "
            "open, and each window can switch it off. Needs the English game client. "
            "The texts are kept in copied-mods.json in the data folder.")
        mehr.setWordWrap(True)
        layout.addWidget(mehr)
        layout.addStretch(1)
        return tab

    def result_copied_mods_enabled(self) -> bool:
        return self._copied_mods_check.isChecked()

    # --- Reiter "Zone Refresh" ------------------------------------------ #

    def _build_zone_refresh_tab(self, enabled: bool, path: str, kills_reminder: bool = False,
                                find_overlay: bool = True,
                                go_on: bool = False,
                                map_key: str = LEFT_OF_ONE) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(QLabel(
            "Path of Exile records every zone change in its own Client.txt, "
            "along with vendor sales\nand item identification. PoE-VIEW2 only "
            "reads that file, which GGG permits. Watching it\nrefreshes the "
            "open stash tab or character at the moment new data actually "
            "appears,\ninstead of polling and hoping. Off by default — the "
            "path is yours to point at."))

        self._zone_enabled_check = QCheckBox(
            "Refresh the current view on zone changes, vendor sales and "
            "identifying")
        self._zone_enabled_check.setChecked(enabled)
        layout.addWidget(self._zone_enabled_check)

        path_row = QHBoxLayout()
        self._zone_path_edit = QLineEdit(path)
        self._zone_path_edit.setPlaceholderText(
            r"e.g. D:\SteamLibrary\steamapps\common\Path of Exile "
            r"(or the Client.txt itself)")
        self._zone_path_edit.textChanged.connect(self._update_zone_path_status)
        browse_button = QPushButton("Browse…")
        browse_button.clicked.connect(self._browse_for_poe_folder)
        path_row.addWidget(self._zone_path_edit, stretch=1)
        path_row.addWidget(browse_button)
        layout.addLayout(path_row)

        self._zone_path_status = QLabel()
        layout.addWidget(self._zone_path_status)
        self._update_zone_path_status(path)

        # Die Kill-Erinnerung (§kills_reminder) hängt am selben Log und
        # steht deshalb hier. Aus, bis man sie will: Ein Gong bei jeder Map
        # ist ein Messwerkzeug, keine Grundausstattung.
        self._kills_reminder_check = QCheckBox(
            "Remind me to type /kills when entering a new combat zone\n"
            "(a short gong and a small window; the answers are logged to "
            "kills-log.csv)")
        self._kills_reminder_check.setChecked(kills_reminder)
        layout.addWidget(self._kills_reminder_check)
        # GO-Knopf (§go_button).
        self._go_check = QCheckBox(
            "With the gong, put a GO >> button under the mouse that sends /kills\n"
            "(in act zones only until your character has finished the campaign)")
        self._go_check.setChecked(go_on)
        layout.addWidget(self._go_check)
        # Die Taste dazu (§map_key). Gilt nur, solange GO an ist.
        self._map_key_combo = KeyCombo(map_key)
        self._map_key_combo.setToolTip(
            "Missed the button? In a map this key reads the map mods and sends /kills.\n"
            "Works while GO >> is on and Path of Exile is in front,\n"
            "until both are read for that map; the game does not see the key then.\n"
            "It may be the same one as for the Delve ring or Kingsmarch:\n"
            "in maps it belongs to this.")
        taste = QHBoxLayout()
        taste.setContentsMargins(22, 0, 0, 0)
        taste.addWidget(QLabel("Key that does the same anywhere in a map:"))
        taste.addWidget(self._map_key_combo)
        taste.addStretch(1)
        layout.addLayout(taste)

        # Gute Funde (§good_find_overlay): kommen mit dem Abruf beim
        # Zonenwechsel und gehen beim nächsten — deshalb auch hier.
        self._find_overlay_check = QCheckBox(
            "Show good finds over the game, next to the life globe\n"
            "(when identified items arrive; closes on a click or the next "
            "zone change)")
        self._find_overlay_check.setChecked(find_overlay)
        layout.addWidget(self._find_overlay_check)

        layout.addStretch(1)
        return tab

    def _browse_for_poe_folder(self) -> None:
        start_dir = self._zone_path_edit.text().strip() or ""
        chosen = QFileDialog.getExistingDirectory(
            self, "Select the Path of Exile folder", start_dir)
        if chosen:
            self._zone_path_edit.setText(chosen)

    def _update_zone_path_status(self, path: str) -> None:
        resolved = resolve_client_log_path(path)
        if resolved is not None:
            self._zone_path_status.setText(f"✓ Found: {resolved}")
        elif path.strip():
            self._zone_path_status.setText("✗ No Client.txt found at this path")
        else:
            self._zone_path_status.setText("")

    def result_kills_reminder_enabled(self) -> bool:
        return self._kills_reminder_check.isChecked()

    def result_go_on(self) -> bool:
        return self._go_check.isChecked()

    def result_map_key(self) -> str:
        return self._map_key_combo.key()

    def result_find_overlay_enabled(self) -> bool:
        return self._find_overlay_check.isChecked()

    def result_zone_watcher_config(self) -> tuple[bool, str]:
        return self._zone_enabled_check.isChecked(), self._zone_path_edit.text().strip()

    # --- Reiter "Updates" (§4.57) ----------------------------------------- #

    def _build_updates_tab(self, enabled: bool) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(QLabel(
            "At startup, PoE-VIEW2 asks GitHub once whether there is a newer "
            "release of it or of the extras\nyou use. If so, a link to the "
            "release page appears at the right end of the status bar. "
            "Nothing\nis downloaded or installed automatically. The answer is "
            "kept for six hours.\n\nOnly the .exe checks; running from source never "
            "does. Takes effect at the next start."))
        self._update_check_box = QCheckBox("Check for a newer release at startup")
        self._update_check_box.setChecked(enabled)
        layout.addWidget(self._update_check_box)
        layout.addStretch(1)
        return tab

    def result_update_check_enabled(self) -> bool:
        return self._update_check_box.isChecked()

    # --- Reiter "Extras" (§4.76) ------------------------------------------ #

    def _build_extras_tab(self, extras: list[ExtraRow]) -> QWidget:
        """Ein Häkchen je Modul, darunter Fassung und Datei (§4.88)."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(QLabel(
            "Optional tools under 🧰 Extras. An extra you switch off disappears "
            "from the menu\nand stops running; its window closes."
            if extras else "No extras yet."))
        self._extra_checks: dict[str, QCheckBox] = {}
        self._extra_switches: dict[str, QCheckBox] = {}
        for zeile in (ExtraRow(*e) for e in extras):
            box = QCheckBox(zeile.text)
            box.setChecked(zeile.enabled)
            box.setEnabled(not zeile.locked)
            layout.addWidget(box)
            if zeile.note:
                notiz = QLabel(zeile.note)
                notiz.setTextFormat(Qt.TextFormat.PlainText)
                notiz.setWordWrap(True)
                notiz.setIndent(24)
                layout.addWidget(notiz)
            if not zeile.locked:
                self._extra_checks[zeile.key] = box
            for key, text, an in zeile.switches:
                schalter = QCheckBox(text)
                schalter.setChecked(an)
                schalter.setEnabled(zeile.enabled)
                box.toggled.connect(schalter.setEnabled)
                reihe = QHBoxLayout()
                reihe.addSpacing(24)
                reihe.addWidget(schalter)
                layout.addLayout(reihe)
                self._extra_switches[key] = schalter
        layout.addStretch(1)
        if self._open_extras_folder is not None:
            hinweis = QLabel(
                "Extras are separate downloads: Delve, Labyrinth best times, a picture of your atlas, "
                "a viewer for the game log, dust values and workers in Kingsmarch. Get the .pvx files from "
                "<a href='https://github.com/peterm2024/PoE-VIEW2-extras/releases'>their own page</a>, put them into "
                "the extras folder and restart PoE-VIEW2.<br>To remove one, delete its file while "
                "PoE-VIEW2 is closed; what it collected stays. PoE-VIEW2 never downloads extras by itself.")
            hinweis.setTextFormat(Qt.TextFormat.RichText)
            hinweis.setOpenExternalLinks(True)
            hinweis.setWordWrap(True)
            layout.addWidget(hinweis)
            knopf = QPushButton("Open extras folder")
            knopf.clicked.connect(self._open_extras_folder)
            zeile_knopf = QHBoxLayout()
            zeile_knopf.addWidget(knopf)
            zeile_knopf.addStretch(1)
            layout.addLayout(zeile_knopf)
        return tab

    def result_extras_enabled(self) -> dict[str, bool]:
        return {key: box.isChecked() for key, box in self._extra_checks.items()}

    def result_extra_switches(self) -> dict[str, bool]:
        return {key: box.isChecked() for key, box in self._extra_switches.items()}
