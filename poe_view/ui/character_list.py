"""Charakterliste links oben (docs/ARCHITEKTUR.md §5) — bewusst kein Tree.

Charaktere haben keine Unterstruktur, ein flacher QListWidget spart eine
Baum-Ebene und die zugehörigen Auf-/Zuklapp-Klicks.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QMenu

from poe_view.api.models import Character
from poe_view.ui.shown_marker import ShownDelegate

_DATA_ROLE = Qt.ItemDataRole.UserRole


class CharacterList(QListWidget):
    character_selected = Signal(object)           # Character
    character_refresh_requested = Signal(object)   # Character — Rechtsklick "Aktualisieren"
    character_paperdoll_requested = Signal(object)  # Character — Doppelklick
    character_sheet_requested = Signal(object)     # Character — Rechtsklick "Export character sheet…"
    character_tree_requested = Signal(object)      # Character — Rechtsklick "Passive tree…" (§4.60.1)
    export_visible_requested = Signal()            # Rechtsklick-Kontextmenü, wie StashTree
    character_pin_requested = Signal(object)       # Character — Rechtsklick "Pin"/"Unpin" (§4.65)
    character_priorities_requested = Signal(object)  # Character — Rechtsklick "Priorities…" (§4.69)

    def __init__(self) -> None:
        super().__init__()
        # Der fürs Leveling-Feld angepinnte Charakter (§4.65) — trägt ein
        # 📌 vor dem Namen, auch über jeden Neuaufbau der Liste hinweg.
        self._pinned: str | None = None
        # Wessen Items die Tabelle zeigt (§4.70), None: keiner von hier.
        self._shown: str | None = None
        self.setItemDelegate(ShownDelegate(
            lambda index: index.data(_DATA_ROLE).name == self._shown, self, bar=True))
        self.itemClicked.connect(self._on_click)
        self.itemDoubleClicked.connect(self._on_double_click)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)

    def set_characters(self, characters: list[Character]) -> None:
        """Flache Liste, absteigend nach Level. Erwartet bereits liga-gefilterte Charaktere.

        **Die Auswahl überlebt den Neuaufbau** (über den NAMEN, nicht die
        Zeilennummer — ein Levelaufstieg kann die Sortierung ändern). Seit
        die Liste bei jedem Levelaufstieg neu gezeichnet wird (§_on_
        character_snapshot) wäre sie sonst mitten im Spielen plötzlich
        abgewählt. ``setCurrentItem`` löst dabei kein ``itemClicked`` aus,
        die Wiederherstellung kann also keinen Abruf nach sich ziehen."""
        # ``selectedItems``, nicht ``currentItem``: Das bleibt auch nach
        # ``clearSelection`` stehen und wählte den Charakter hier wieder
        # an, obwohl die Tabelle längst ein Fach zeigt (§4.70).
        vorher = self.selectedItems()
        ausgewaehlt = vorher[0].data(_DATA_ROLE).name if vorher else None
        self.clear()
        for char in sorted(characters, key=lambda c: (-c.level, c.name)):
            item = QListWidgetItem(self._label(char))
            item.setData(_DATA_ROLE, char)
            self.addItem(item)
            if char.name == ausgewaehlt:
                self.setCurrentItem(item)

    def _label(self, char: Character) -> str:
        zeichen = "📌 " if char.name == self._pinned else ""
        return f"{zeichen}{char.name} ({char.class_} {char.level})"

    def set_pinned(self, name: str | None) -> None:
        """Den angepinnten Charakter markieren (``None``: keiner)."""
        self._pinned = name
        for row in range(self.count()):
            item = self.item(row)
            item.setText(self._label(item.data(_DATA_ROLE)))

    def set_shown(self, name: str | None) -> None:
        """Den Charakter markieren, dessen Items die Tabelle zeigt."""
        self._shown = name
        self.viewport().update()

    def select_name(self, name: str):
        """Markiert den Charakter dieses Namens, ohne ``itemClicked`` —
        für die Wiederherstellung beim Start (§MainWindow._restore_view).
        Gibt den Charakter zurück, oder ``None``, wenn es ihn hier nicht
        (mehr) gibt."""
        for row in range(self.count()):
            item = self.item(row)
            char = item.data(_DATA_ROLE)
            if char.name == name:
                self.setCurrentItem(item)
                return char
        return None

    def _on_click(self, item: QListWidgetItem) -> None:
        self.character_selected.emit(item.data(_DATA_ROLE))

    def _on_double_click(self, item: QListWidgetItem) -> None:
        self.character_paperdoll_requested.emit(item.data(_DATA_ROLE))

    def _on_context_menu(self, pos) -> None:
        """Analog StashTree._on_context_menu: manuelles Neuladen, da es (anders
        als bei Stash-Tabs) keinen Auto-Refresh-Sweep für Charaktere gibt —
        das aktuell angezeigte Inventar hält sich selbst aktuell, alle
        anderen brauchen einen expliziten Weg. "Export visible items"
        (Peter, 2026-08-03: "Sollen wir das in der Character-Liste auch in
        den Rechtsklick mit aufnehmen?") steht — wie schon im Stash-Baum —
        IMMER zur Verfügung, auch im leeren Bereich ohne Charakter unter
        dem Cursor: es bezieht sich auf das aktuell in der Item-Tabelle
        Sichtbare, unabhängig vom angeklickten Eintrag."""
        item = self.itemAt(pos)
        menu = QMenu(self)
        if item is not None:
            char: Character = item.data(_DATA_ROLE)
            action = menu.addAction("⟳ Refresh")
            action.triggered.connect(lambda: self.character_refresh_requested.emit(char))
            sheet_action = menu.addAction("📜 Export character sheet…")
            sheet_action.triggered.connect(lambda: self.character_sheet_requested.emit(char))
            tree_action = menu.addAction("🌳 Passive tree…")
            tree_action.triggered.connect(lambda: self.character_tree_requested.emit(char))
            pin_text = ("Unpin from leveling panel" if char.name == self._pinned
                        else "📌 Pin for leveling panel")
            menu.addAction(pin_text).triggered.connect(
                lambda: self.character_pin_requested.emit(char))
            menu.addAction("★ Priorities…").triggered.connect(
                lambda: self.character_priorities_requested.emit(char))
            menu.addSeparator()
        menu.addAction("💾 Export visible items").triggered.connect(
            self.export_visible_requested.emit)
        menu.exec(self.viewport().mapToGlobal(pos))
