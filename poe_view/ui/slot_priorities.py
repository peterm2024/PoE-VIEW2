"""Die Prioritätenlisten im Character-Viewer (ARCHITEKTUR §4.69): je Platz
ein Kasten, angeordnet wie die Ausrüstung, das Wichtigste oben.

Peters Skizze, 2026-12-15. Bedienung: ziehen (oder Alt+Pfeiltasten)
sortiert, Doppelklick ändert, "+" fügt hinzu, Entf entfernt. Beide Ringe
zeigen dieselbe Liste. Jede Änderung gilt sofort — ``changed`` sagt dem
Hauptfenster, dass es speichern soll.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import (QEvent, QPoint, QSettings, QSize, QStandardPaths, Qt, QTimer,
                            Signal)
from PySide6.QtGui import QDragLeaveEvent, QGuiApplication, QKeyEvent
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog,
                               QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPushButton, QToolButton,
                               QVBoxLayout, QWidget)

from poe_view import config
from poe_view.services import find_wishes, slot_priorities
from poe_view.services.slot_priorities import SLOTS, SlotPriorities, Wish
from poe_view.ui.item_detail import ElidedLabel

log = logging.getLogger(__name__)

_KEY_ROLE = Qt.ItemDataRole.UserRole
_LIST_WIDTH = 150
_VISIBLE_ROWS = 7        # wie in Peters Skizze



# --- Wohin die Listen gespeichert werden ------------------------------------------------ #
# Vorher schlug "Save as..." nur einen Dateinamen vor, und Windows öffnete den
# Dialog im Arbeitsordner des Programms — bei der Quellfassung der
# Projektordner, wo Peters "RF-priorities_Leveling.json" am 2026-12-22 neben
# dem Code lag (und bei einem unbedachten "git add" ins öffentliche Repo
# gegangen wäre). Jetzt: Dokumente\PoE-VIEW2, danach der zuletzt benutzte Ordner.

_FOLDER_KEY = "slot_priorities/folder"


def _documents_dir() -> Path:
    """Als Funktion: Die Testsuite biegt sie um (tests/conftest.py) — sonst
    legte ein Test einen Ordner in den echten Dokumenten an."""
    return Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DocumentsLocation))


def _settings() -> QSettings:
    return QSettings(str(config.APP_DATA_DIR / "ui-settings.ini"), QSettings.Format.IniFormat)


def list_folder() -> Path:
    """Der zuletzt benutzte Ordner, sonst Dokumente/PoE-VIEW2."""
    gemerkt = str(_settings().value(_FOLDER_KEY, "") or "")
    if gemerkt and Path(gemerkt).is_dir():
        return Path(gemerkt)
    return _documents_dir() / "PoE-VIEW2"


def remember_folder(datei: Path) -> None:
    _settings().setValue(_FOLDER_KEY, str(datei.parent))


class WishDialog(QDialog):
    """Einen Eintrag anlegen oder ändern: Wert wählen, Ziel eintragen."""

    def __init__(self, slot: str, level: int, knowledge, category: str = "",
                 wish: Wish | None = None, taken: frozenset[str] = frozenset(),
                 parent: QWidget | None = None, adding: bool = False) -> None:
        """``wish`` ist der Eintrag, auf dem der Dialog öffnet — mit
        ``adding`` ein neuer Vorschlag (Rechtsklick auf eine Mod-Zeile)."""
        super().__init__(parent)
        art = "add" if adding or wish is None else "change"
        self.setWindowTitle(f"{SLOTS[slot]} — {art} priority")
        self._slot, self._level = slot, level
        self._knowledge, self._category = knowledge, category
        self.result_wish: Wish | None = None

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter, e.g. life, chaos, gems…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.stats = QListWidget()

        katalog, uebrige = slot_priorities.choices(slot, knowledge)
        if wish and all(s.key != wish.stat for s in katalog + uebrige):
            eigen = slot_priorities.stat(wish.stat)      # z. B. aus einer Datei
            katalog = katalog + ([eigen] if eigen else [])
        for s in katalog + uebrige:
            if s.key in taken and (wish is None or s.key != wish.stat):
                continue                                  # steht schon in der Liste
            eintrag = QListWidgetItem(s.label)
            eintrag.setData(_KEY_ROLE, s.key)
            self.stats.addItem(eintrag)
            if wish and s.key == wish.stat:
                self.stats.setCurrentItem(eintrag)

        self.goal = QLineEdit(wish.goal_text if wish else "")
        self.goal.setPlaceholderText("70, T3 or empty")
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(3 * self.hint.fontMetrics().lineSpacing())
        self.hint.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                        | QDialogButtonBox.StandardButton.Cancel)
        # Erst hier verbinden: ``_update`` braucht alle Teile des Dialogs.
        self.stats.currentItemChanged.connect(lambda *_: self._update())
        self.stats.itemDoubleClicked.connect(lambda *_: self._accept())
        self.goal.textChanged.connect(lambda *_: self._update())
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)

        ziel = QHBoxLayout()
        ziel.addWidget(QLabel("At least:"))
        ziel.addWidget(self.goal, stretch=1)
        outer = QVBoxLayout(self)
        outer.addWidget(self.search)
        outer.addWidget(self.stats, stretch=1)
        outer.addLayout(ziel)
        outer.addWidget(self.hint)
        outer.addWidget(self.buttons)
        self.resize(400, 460)
        if wish:
            self.goal.setFocus()
            self.goal.selectAll()
        else:
            self.search.setFocus()
        self._update()

    def _filter(self, text: str) -> None:
        worte = text.lower().split()
        erster = None
        for i in range(self.stats.count()):
            eintrag = self.stats.item(i)
            zeigen = all(w in eintrag.text().lower() for w in worte)
            eintrag.setHidden(not zeigen)
            if zeigen and erster is None:
                erster = eintrag
        aktuell = self.stats.currentItem()
        if worte and (aktuell is None or aktuell.isHidden()):
            self.stats.setCurrentItem(erster)

    def _current(self) -> tuple[Wish | None, str]:
        """Der eingestellte Eintrag — oder warum er keiner ist."""
        eintrag = self.stats.currentItem()
        if eintrag is None or eintrag.isHidden():
            return None, "Pick a value from the list."
        try:
            wert, tier = slot_priorities.parse_goal(self.goal.text())
        except ValueError as exc:
            return None, str(exc)
        wish = Wish(eintrag.data(_KEY_ROLE), wert, tier)
        fehler = slot_priorities.check_goal(wish, self._slot, self._knowledge, self._category)
        return (None, fehler) if fehler else (wish, "")

    def _update(self) -> None:
        wish, fehler = self._current()
        eintrag = self.stats.currentItem()
        s = slot_priorities.stat(eintrag.data(_KEY_ROLE)) if eintrag else None
        hilfe = slot_priorities.reach_text(s, self._slot, self._level, self._knowledge,
                                           self._category) if s else ""
        self.hint.setText("\n".join(t for t in (fehler, hilfe) if t))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(wish is not None)

    def _accept(self) -> None:
        wish, _fehler = self._current()
        if wish is not None:
            self.result_wish = wish
            self.accept()


class _WishList(QListWidget):
    """Die Liste eines Platzes, per Ziehen und Alt+Pfeiltasten sortierbar."""

    order_changed = Signal()
    remove_requested = Signal()
    edit_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setAlternatingRowColors(True)
        # Mindestens sieben Zeilen; mit dem Fenster wächst die Liste mit.
        self.setMinimumSize(_LIST_WIDTH, _VISIBLE_ROWS * self.row_height()
                            + 2 * self.frameWidth() + 2)

    def sizeHint(self) -> QSize:  # noqa: N802 — Qt-Name
        # Qts Vorgabe (256 × 192) machte das Fenster 1350 Pixel breit.
        return self.minimumSize()

    def row_height(self) -> int:
        """Eng gesetzt: Der Windows-Stil gäbe jeder Zeile 30 Pixel."""
        return self.fontMetrics().height() + 4

    def keys(self) -> list[str]:
        return [self.item(i).data(_KEY_ROLE) for i in range(self.count())]

    def dropEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        """Selbst verschieben statt ``super().dropEvent``: Qts Testumgebung
        kann nicht ziehen, so ist wenigstens das Ablegen prüfbar
        (FALLSTRICKE #112)."""
        super().dragLeaveEvent(QDragLeaveEvent())    # Auto-Scrollen und Marke aus
        if event.source() is not self:
            event.ignore()
            return
        # Nicht "Move" melden — darauf löschte Qt die gezogene Zeile.
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        von, ziel = self.currentRow(), self.drop_row(event.position().toPoint())
        # Erst, wenn Qt mit dem Ziehen fertig ist: Darauf füllt sich die
        # Liste neu.
        QTimer.singleShot(0, lambda: self.move_row(von, ziel - 1 if ziel > von else ziel))

    def drop_row(self, pos: QPoint) -> int:
        """Vor welcher Zeile abgelegt wird: obere Hälfte davor, untere
        dahinter, unter der letzten ans Ende."""
        eintrag = self.itemAt(pos)
        if eintrag is None:
            return self.count()
        return self.row(eintrag) + (pos.y() > self.visualItemRect(eintrag).center().y())

    def move_current(self, schritt: int) -> None:
        self.move_row(self.currentRow(), self.currentRow() + schritt)

    def move_row(self, von: int, nach: int) -> None:
        if von == nach or not (0 <= von < self.count() and 0 <= nach < self.count()):
            return
        self.insertItem(nach, self.takeItem(von))
        self.setCurrentRow(nach)
        self.order_changed.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 — Qt-Name
        taste = event.key()
        if event.modifiers() & Qt.KeyboardModifier.AltModifier and taste in (
                Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.move_current(-1 if taste == Qt.Key.Key_Up else 1)
        elif taste == Qt.Key.Key_Delete:
            self.remove_requested.emit()
        elif taste in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.edit_requested.emit()
        else:
            super().keyPressEvent(event)


class PriorityGrid(QWidget):
    """Alle Listen eines Charakters, angeordnet wie ``doll_slots``.

    ``priorities`` wird direkt verändert; ``knowledge`` ist eine Funktion,
    weil die Mod-Datenbank erst nach dem Öffnen des Fensters fertig sein
    kann. ``categories`` nennt je Platz die Art des angelegten Teils."""

    changed = Signal()

    def __init__(self, priorities: SlotPriorities, doll_slots, level: int,
                 knowledge: Callable[[], object], categories: dict[str, str] | None = None,
                 parent: QWidget | None = None,
                 load_guide: Callable[[str], list[find_wishes.GuideSet]] | None = None) -> None:
        super().__init__(parent)
        self.priorities = priorities
        self._level = level
        self._knowledge = knowledge
        self._categories = categories or {}
        self._load_guide = load_guide
        self.lists: dict[str, _WishList] = {}

        raster = QGridLayout()
        # Welche Liste das ist — in der Ecke, die die Anordnung frei lässt.
        self.name_label = ElidedLabel()
        self.name_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.name_label.setStyleSheet("font-weight: 600;")
        raster.addWidget(self.name_label, 0, 0, 1, 2, Qt.AlignmentFlag.AlignTop)
        for row, col, slot_id, label in doll_slots:
            raster.addWidget(self._box(slot_id, label), row, col)
        for i in range(raster.columnCount()):
            raster.setColumnStretch(i, 1)
        for i in range(raster.rowCount()):
            raster.setRowStretch(i, 1)

        hinweis = QLabel("Most important on top: drag to sort, double-click to change. "
                         "Both rings share one list.")
        hinweis.setWordWrap(True)
        self.guide_button = QPushButton("Fill from build guide…")
        self.guide_button.setToolTip(
            "Paste a pobb.in link or a Path of Building code. Each slot gets what the "
            "guide's rare item has there, with its values as goals.")
        self.guide_button.clicked.connect(self._ask_guide)
        self.guide_button.setVisible(load_guide is not None)
        self.save_button = QPushButton("Save as…")
        # "as", weil jede Änderung beim Charakter sofort gespeichert wird —
        # ein bloßes "Save" klänge, als ginge sie sonst verloren.
        self.save_button.setToolTip("Save these lists to a file, as a template or to share them. "
                                    "For this character they are kept anyway.")
        self.save_button.clicked.connect(self._save_as)
        self.load_button = QPushButton("Load…")
        self.load_button.setToolTip("Replace the lists with those from a file.")
        self.load_button.clicked.connect(self._load)
        for knopf in (self.guide_button, self.load_button, self.save_button):
            knopf.setAutoDefault(False)       # Enter gehört der Liste
        unten = QHBoxLayout()
        unten.addWidget(hinweis, stretch=1)
        unten.addWidget(self.guide_button)
        unten.addWidget(self.load_button)
        unten.addWidget(self.save_button)

        outer = QVBoxLayout(self)
        outer.addLayout(raster, stretch=1)
        outer.addLayout(unten)
        self.refresh()

    def _box(self, slot_id: str, label: str) -> QWidget:
        kasten = QWidget()
        liste = _WishList()
        self.lists[slot_id] = liste
        plus = QToolButton()
        plus.setText("+")
        plus.setAutoRaise(True)
        plus.setToolTip(f"Add a priority for {label}")
        plus.clicked.connect(lambda: self.edit(slot_id, None))
        kopf = QHBoxLayout()
        kopf.addWidget(QLabel(label))
        kopf.addStretch()
        kopf.addWidget(plus)
        spalte = QVBoxLayout(kasten)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(2)
        spalte.addLayout(kopf)
        spalte.addWidget(liste)
        liste.order_changed.connect(lambda: self._reorder(slot_id))
        liste.remove_requested.connect(lambda: self.remove_current(slot_id))
        liste.edit_requested.connect(lambda: self._edit_current(slot_id))
        liste.itemDoubleClicked.connect(lambda *_: self._edit_current(slot_id))
        liste.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        liste.customContextMenuRequested.connect(
            lambda pos: self.menu_for(slot_id).exec(liste.viewport().mapToGlobal(pos)))
        return kasten

    # --- Anzeige ---------------------------------------------------------- #

    def refresh(self, only: str | None = None) -> None:
        """Die Listen neu füllen — alle, oder nur die zu diesem Platz
        (bei Ringen beide)."""
        for slot_id, liste in self.lists.items():
            schluessel = slot_priorities.list_slot(slot_id)
            if only is not None and schluessel != slot_priorities.list_slot(only):
                continue
            zeile = liste.currentRow()
            liste.clear()
            for wish in self.priorities.wishes(slot_id):
                eintrag = QListWidgetItem(wish.short_text)
                eintrag.setSizeHint(QSize(0, liste.row_height()))
                eintrag.setData(_KEY_ROLE, wish.stat)
                eintrag.setToolTip(self._tooltip(schluessel, slot_id, wish))
                eintrag.setFlags(eintrag.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
                liste.addItem(eintrag)
            if 0 <= zeile:
                liste.setCurrentRow(min(zeile, liste.count() - 1))
        self.save_button.setEnabled(not self.priorities.is_empty())
        self._show_name()

    def _show_name(self) -> None:
        """"RF-priorities_Leveling", mit Stern nach einer Änderung."""
        p = self.priorities
        zeigen = bool(p.file_name) and not p.is_empty()
        self.name_label.set_full_text(
            f"{p.file_name}{' *' if p.changed else ''}" if zeigen else "")
        self.name_label.setToolTip(
            f"{p.file_name}.json" + ("\nChanged since it was loaded or saved. "
                                     "Save as… writes the changes to a file." if p.changed else "")
            if zeigen else "")

    def _tooltip(self, schluessel: str, slot_id: str, wish: Wish) -> str:
        s = slot_priorities.stat(wish.stat)
        hilfe = slot_priorities.reach_text(s, schluessel, self._level, self._knowledge(),
                                           self._categories.get(slot_id, "")) if s else ""
        return "\n".join(t for t in (wish.text, hilfe) if t)

    def event(self, ereignis: QEvent) -> bool:
        # Dasselbe Fenster kann zweimal offen sein: beim Zurückkehren den
        # gemeinsamen Stand zeigen.
        if ereignis.type() == QEvent.Type.WindowActivate:
            self.refresh()
        return super().event(ereignis)

    # --- Ändern ----------------------------------------------------------- #

    def _changed(self, slot_id: str | None) -> None:
        self.refresh(slot_id)
        self.changed.emit()

    def _reorder(self, slot_id: str) -> None:
        wuensche = self.priorities.wishes(slot_id)
        nach = {w.stat: w for w in wuensche}
        wuensche[:] = [nach[k] for k in self.lists[slot_id].keys() if k in nach]
        self._changed(slot_id)

    def _edit_current(self, slot_id: str) -> None:
        zeile = self.lists[slot_id].currentRow()
        if zeile >= 0:
            self.edit(slot_id, zeile)

    def edit(self, slot_id: str, index: int | None) -> None:
        """Den Eintrag ``index`` ändern, mit ``None`` einen anlegen."""
        wuensche = self.priorities.wishes(slot_id)
        dialog = WishDialog(slot_priorities.list_slot(slot_id), self._level, self._knowledge(),
                            self._categories.get(slot_id, ""),
                            wuensche[index] if index is not None else None,
                            frozenset(w.stat for w in wuensche), parent=self)
        if dialog.exec() != dialog.DialogCode.Accepted or dialog.result_wish is None:
            return
        if index is None:
            wuensche.append(dialog.result_wish)
            index = len(wuensche) - 1
        else:
            wuensche[index] = dialog.result_wish
        self._changed(slot_id)
        self.lists[slot_id].setCurrentRow(index)

    def remove_current(self, slot_id: str) -> None:
        zeile = self.lists[slot_id].currentRow()
        wuensche = self.priorities.wishes(slot_id)
        if 0 <= zeile < len(wuensche):
            del wuensche[zeile]
            self._changed(slot_id)

    def menu_for(self, slot_id: str) -> QMenu:
        liste = self.lists[slot_id]
        zeile = liste.currentRow()
        menu = QMenu(self)
        menu.addAction("Add…", lambda: self.edit(slot_id, None))
        aendern = menu.addAction("Change…", lambda: self._edit_current(slot_id))
        menu.addSeparator()
        hoch = menu.addAction("Move up\tAlt+Up", lambda: liste.move_current(-1))
        runter = menu.addAction("Move down\tAlt+Down", lambda: liste.move_current(1))
        menu.addSeparator()
        weg = menu.addAction("Remove\tDel", lambda: self.remove_current(slot_id))
        for aktion, an in ((aendern, zeile >= 0), (weg, zeile >= 0), (hoch, zeile > 0),
                           (runter, 0 <= zeile < liste.count() - 1)):
            aktion.setEnabled(an)
        return menu

    # --- Build-Guide ------------------------------------------------------ #

    def _ask_guide(self) -> None:
        text, ok = QInputDialog.getText(self, "Fill from build guide",
                                        "pobb.in link or Path of Building code:")
        if ok and text.strip():
            self.fill_from_guide(text.strip())

    def fill_from_guide(self, text: str) -> None:
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            saetze = self._load_guide(text)
        except Exception as exc:  # noqa: BLE001 — jede Ursache wird dem Nutzer gemeldet
            log.warning("Prioritaeten: Guide nicht lesbar: %s", exc)
            saetze, fehler = [], str(exc)
        else:
            fehler = "the build has no item sets"
        finally:
            QGuiApplication.restoreOverrideCursor()
        if not saetze:
            QMessageBox.warning(self, "Fill from build guide",
                                f"Could not read the build: {fehler}.")
            return
        satz = self._choose_set(saetze)
        if satz is None:
            return
        neu = slot_priorities.from_guide(satz, self._knowledge())
        if neu.is_empty():
            QMessageBox.information(self, "Fill from build guide",
                                    f"“{satz.title}” has no rare or magic items to read "
                                    "priorities from.")
            return
        ersetzen = self.priorities.is_empty() or self._ask_replace()
        if ersetzen is None:
            return
        for slot, liste in neu.slots.items():
            if ersetzen or not self.priorities.wishes(slot):
                self.priorities.wishes(slot)[:] = liste
        if ersetzen:
            self.priorities.belongs_to_file("")       # nicht mehr die Liste von vorher
        self._changed(None)

    def _choose_set(self, saetze: list[find_wishes.GuideSet]) -> find_wishes.GuideSet | None:
        """Welches Ausrüstungs-Set — vorgewählt das zum Level passende."""
        passend = find_wishes.choose_set(saetze, self._level)
        if len(saetze) == 1:
            return passend
        namen = [f"{i}. {satz.title}" for i, satz in enumerate(saetze, 1)]
        name, ok = QInputDialog.getItem(self, "Fill from build guide",
                                        f"Item set (your level: {self._level}):", namen,
                                        saetze.index(passend), False)
        return saetze[namen.index(name)] if ok else None

    def _ask_replace(self) -> bool | None:
        """Volle Listen ersetzen (``True``), nur leere Plätze füllen
        (``False``) oder abbrechen (``None``)."""
        frage = QMessageBox(QMessageBox.Icon.Question, "Fill from build guide",
                            "Some slots already have a list.", parent=self)
        alle = frage.addButton("Replace them", QMessageBox.ButtonRole.DestructiveRole)
        leere = frage.addButton("Fill empty slots only", QMessageBox.ButtonRole.AcceptRole)
        frage.addButton(QMessageBox.StandardButton.Cancel)
        frage.setDefaultButton(leere)
        frage.exec()
        return {alle: True, leere: False}.get(frage.clickedButton())

    # --- Laden und Speichern als Datei ---------------------------------------------------- #

    _FILTER = "Slot priorities (*.json)"

    def _save_as(self) -> None:
        ordner = list_folder()
        ordner.mkdir(parents=True, exist_ok=True)
        ziel, _ = QFileDialog.getSaveFileName(
            self, "Save priorities",
            str(ordner / f"{self.priorities.file_name or 'slot-priorities'}.json"),
            self._FILTER)
        if not ziel:
            return
        remember_folder(Path(ziel))
        try:
            slot_priorities.write_export(self.priorities, Path(ziel))
        except OSError as exc:
            QMessageBox.warning(self, "Save priorities",
                                f"Could not write the file: {exc.strerror or exc}")
            return
        self._changed(None)                  # Name und Stern merken

    def _load(self) -> None:
        ordner = list_folder()
        quelle, _ = QFileDialog.getOpenFileName(
            self, "Load priorities", str(ordner if ordner.is_dir() else ordner.parent),
            self._FILTER)
        if not quelle:
            return
        remember_folder(Path(quelle))
        try:
            neu = slot_priorities.read_export(Path(quelle))
        except ValueError as exc:
            QMessageBox.warning(self, "Load priorities", f"Could not load the lists: {exc}.")
            return
        # Nur fragen, wenn etwas verloren ginge: Eine unveränderte Liste aus
        # einer Datei lässt sich jederzeit wieder laden.
        p = self.priorities
        sicher = p.is_empty() or (p.file_name and not p.changed)
        if not sicher and QMessageBox.question(
                self, "Load priorities",
                "Replace all lists of this character with the loaded ones?"
        ) != QMessageBox.StandardButton.Yes:
            return
        self.priorities.slots = neu.slots
        self.priorities.belongs_to_file(neu.file_name)
        self._changed(None)
