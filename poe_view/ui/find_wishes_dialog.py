"""Editor für die Wunschliste eines Charakters (ARCHITEKTUR §4.67).

Peter, 2026-12-13: "wir brauchen einen Editor für die individuellen
Prioritäten" — und: "ja, bau den Editor mit Vorbelegung. ... Evtl. können
wir auch aus einem Build-Guide mehr lesen."

Je Wertegruppe eine Auswahl Ignore / Nice / Important, darunter die
Verteidigungsarten der Rüstungsteile, die Waffenarten und die Link-
Grenzen. Zwei Knöpfe belegen alles vor: aus dem Charakter (was er trägt)
oder aus einem Build-Guide (pobb.in-Link oder PoB-Code; das Set für das
aktuelle Level wird gewählt, eine Auswahl darunter erlaubt ein anderes).
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel,
                               QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from poe_view.services import find_wishes
from poe_view.services.find_wishes import (DEFENCES, GROUPS, SECTIONS, WEAPON_CHOICES,
                                           WEIGHT_LABELS, GuideSet, Wishes)

log = logging.getLogger(__name__)

# Spalten der Waffenauswahl.
_WAFFEN_SPALTEN = 4


class FindWishesDialog(QDialog):
    """Ergebnis nach ``exec()``: ``result_wishes`` — die neue Liste, oder
    ``None`` nach "Reset to automatic" (dann gilt wieder die Ableitung aus
    dem Charakter)."""

    def __init__(self, name: str, level: int, wishes: Wishes,
                 from_character: Callable[[], Wishes],
                 load_guide: Callable[[str], list[GuideSet]],
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Good finds — {name}")
        self._level = level
        self._from_character = from_character
        self._load_guide = load_guide
        self._guide_text = wishes.guide
        self._guide_sets: list[GuideSet] = []
        self._guide_set = wishes.guide_set
        self._source = wishes.source
        self.result_wishes: Wishes | None = wishes

        layout = QVBoxLayout(self)
        einleitung = QLabel(
            "What should a drop have to count as a good find for this character? "
            "Fill the list from the character or from a build guide, then adjust.")
        einleitung.setWordWrap(True)
        layout.addWidget(einleitung)

        knoepfe = QHBoxLayout()
        self.character_button = QPushButton("Fill from character")
        self.character_button.setToolTip(
            "Defences from the equipped armour, damage from the main skill's tags, "
            "weapon types from the equipped weapons.")
        self.character_button.clicked.connect(self._fill_from_character)
        self.guide_button = QPushButton("Fill from build guide…")
        self.guide_button.setToolTip(
            "Paste a pobb.in link or a Path of Building code. The item set for the "
            "character's level is used: what several of its items have counts as "
            "important, what one has as nice.")
        self.guide_button.clicked.connect(self._ask_guide)
        knoepfe.addWidget(self.character_button)
        knoepfe.addWidget(self.guide_button)
        knoepfe.addStretch(1)
        layout.addLayout(knoepfe)

        satz_zeile = QHBoxLayout()
        self.source_label = QLabel()
        self.set_combo = QComboBox()
        self.set_combo.setToolTip("Item set of the guide the list was filled from.")
        self.set_combo.activated.connect(self._on_set_chosen)
        self.set_combo.hide()
        satz_zeile.addWidget(self.source_label)
        satz_zeile.addWidget(self.set_combo)
        satz_zeile.addStretch(1)
        layout.addLayout(satz_zeile)

        self.weight_combos: dict[str, QComboBox] = {}
        spalten = QHBoxLayout()
        for abschnitt in SECTIONS:
            box = QGroupBox(abschnitt.replace("&", "&&"))      # sonst ein Tastenkürzel
            form = QFormLayout(box)
            for gruppe in GROUPS:
                if gruppe.section != abschnitt:
                    continue
                combo = QComboBox()
                combo.addItems(WEIGHT_LABELS)
                self.weight_combos[gruppe.key] = combo
                form.addRow(gruppe.label, combo)
            spalten.addWidget(box)
        layout.addLayout(spalten)

        unten = QHBoxLayout()
        vbox = QGroupBox("Armour pieces (helmet, body, gloves, boots)")
        vbox.setToolTip("A piece needs at least one of the ticked defence types "
                        "(Armour/Evasion counts for Armour). None ticked: all do.")
        vzeile = QHBoxLayout(vbox)
        self.defence_boxes = {art: QCheckBox(art) for art in DEFENCES}
        for box in self.defence_boxes.values():
            vzeile.addWidget(box)
        unten.addWidget(vbox)

        lbox = QGroupBox("Links count up to character level")
        lform = QFormLayout(lbox)
        self.three_link_spin = QSpinBox()
        self.four_link_spin = QSpinBox()
        for spin in (self.three_link_spin, self.four_link_spin):
            spin.setRange(0, 100)
        self.three_link_spin.setToolTip("Up to this level a 3-link is a good find and a "
                                        "4-link a great one.")
        self.four_link_spin.setToolTip("Up to this level a 4-link is a good find. "
                                       "5- and 6-links always count.")
        lform.addRow("3-link", self.three_link_spin)
        lform.addRow("4-link", self.four_link_spin)
        unten.addWidget(lbox)
        layout.addLayout(unten)

        wbox = QGroupBox("Weapons and off-hands")
        wbox.setToolTip("Only these weapon types count. None ticked: all do.")
        wgitter = QGridLayout(wbox)
        self.weapon_boxes = {art: QCheckBox(art) for art in WEAPON_CHOICES}
        for i, box in enumerate(self.weapon_boxes.values()):
            wgitter.addWidget(box, i // _WAFFEN_SPALTEN, i % _WAFFEN_SPALTEN)
        layout.addWidget(wbox)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        self.reset_button = buttons.addButton("Reset to automatic",
                                              QDialogButtonBox.ButtonRole.ResetRole)
        self.reset_button.setToolTip("Forget this list; the character's equipment decides "
                                     "again, and follows it when it changes.")
        self.reset_button.clicked.connect(self._reset)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._show(wishes)

    # --- Anzeige <-> Liste ---------------------------------------------- #

    def _show(self, wishes: Wishes) -> None:
        for schluessel, combo in self.weight_combos.items():
            combo.setCurrentIndex(wishes.weight(schluessel))
        for art, box in self.defence_boxes.items():
            box.setChecked(art in wishes.defences)
        for art, box in self.weapon_boxes.items():
            box.setChecked(art in wishes.weapons)
        self.three_link_spin.setValue(wishes.three_link_until)
        self.four_link_spin.setValue(wishes.four_link_until)
        self._source = wishes.source
        self._guide_text = wishes.guide
        self._guide_set = wishes.guide_set
        self._show_source()

    def _show_source(self) -> None:
        if self._source != "guide":
            text = "Filled from the character's equipment"
        elif self._guide_sets:
            text = "Filled from build guide, set:"
        else:
            text = f"Filled from build guide: {self._guide_set}"
        self.source_label.setText(text)
        self.set_combo.setVisible(bool(self._guide_sets))

    def current_wishes(self) -> Wishes:
        aus_guide = self._source == "guide"
        return Wishes(
            weights={k: c.currentIndex() for k, c in self.weight_combos.items()
                     if c.currentIndex()},
            defences={a for a, b in self.defence_boxes.items() if b.isChecked()},
            weapons={a for a, b in self.weapon_boxes.items() if b.isChecked()},
            three_link_until=self.three_link_spin.value(),
            four_link_until=self.four_link_spin.value(),
            source=self._source, guide=self._guide_text if aus_guide else "",
            guide_set=self._guide_set if aus_guide else "")

    # --- Knöpfe --------------------------------------------------------- #

    def _keep_links(self, wishes: Wishes) -> Wishes:
        """Die Link-Grenzen stellt der Nutzer ein, keine Quelle liefert sie."""
        wishes.three_link_until = self.three_link_spin.value()
        wishes.four_link_until = self.four_link_spin.value()
        return wishes

    def _fill_from_character(self) -> None:
        self._guide_sets = []
        self.set_combo.clear()
        self._show(self._keep_links(self._from_character()))

    def _ask_guide(self) -> None:
        text, ok = QInputDialog.getText(
            self, "Fill from build guide", "pobb.in link or Path of Building code:",
            text=self._guide_text)
        if ok and text.strip():
            self.fill_from_guide(text.strip())

    def fill_from_guide(self, text: str) -> bool:
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            saetze = self._load_guide(text)
        except Exception as exc:  # noqa: BLE001 — jede Ursache wird dem Nutzer gemeldet
            log.warning("Wunschliste: Guide nicht lesbar: %s", exc)
            saetze, fehler = [], str(exc)
        else:
            fehler = "" if saetze else "the build has no item sets"
        finally:
            QGuiApplication.restoreOverrideCursor()
        if not saetze:
            QMessageBox.warning(self, "Fill from build guide",
                                f"Could not read the build: {fehler}.")
            return False
        self._guide_sets = saetze
        self._guide_text = text
        self.set_combo.clear()
        for satz in saetze:
            # Die Spanne nur, wenn der Titel sie nicht schon nennt.
            spanne = (f"  (level {satz.low}–{satz.high})"
                      if satz.low and str(satz.low) not in satz.title else "")
            self.set_combo.addItem(f"{satz.title}{spanne}")
        gewaehlt = find_wishes.choose_set(saetze, self._level)
        index = saetze.index(gewaehlt) if gewaehlt in saetze else 0
        self.set_combo.setCurrentIndex(index)
        self._apply_set(index)
        return True

    def _on_set_chosen(self, index: int) -> None:
        self._apply_set(index)

    def _apply_set(self, index: int) -> None:
        if not 0 <= index < len(self._guide_sets):
            return
        satz = self._guide_sets[index]
        self._show(self._keep_links(find_wishes.from_guide(satz, self._guide_text)))

    def _reset(self) -> None:
        self.result_wishes = None
        self.accept()

    def _save(self) -> None:
        self.result_wishes = self.current_wishes()
        self.accept()
