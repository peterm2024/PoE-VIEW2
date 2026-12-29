"""Der Fuß des Item-Fensters: die Mods, wie das Spiel sie nennt (§4.96).

Peter, 2026-12-29: "Was hältst du davon sobald ich ein Item doppelgeklickt,
also geöffnet habe, die Zwischenablage überwacht wird und wenn ich mit
STRG+ALT+C im Spiel ein Item kopiere, die echten Werte geholt werden.
natürlich muss die Zwischenablagenüberwachung in den Settings schaltbar sein
und sie darf nur im offenen Item stattfinden und muss dort auch deaktiverbar
sein."

GGG: "Reading from the screen or clipboard may only be performed once per
manual key press". Windows meldet, dass sich die Zwischenablage geändert hat;
ihr Inhalt wird genau dann einmal gelesen, wenn dabei das Spiel im Vordergrund
steht — also nur, was gerade dort kopiert wurde. Nichts fragt sie regelmäßig ab.
"""

from __future__ import annotations

import html
import logging
from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from poe_view.api.models import Item, is_map
from poe_view.services.copied_mods import CopiedItem, CopiedMods, parse
from poe_view.ui import game_capture
from poe_view.ui.tiles import TILE_BAD, TILE_GOOD, tone_color

log = logging.getLogger(__name__)

# Das Spiel leert die Zwischenablage erst und füllt sie dann: zwei Meldungen
# für einen Tastendruck, gelesen wird einmal danach.
_WARTEN_MS = 80
# Wie oft nachgesehen wird, ob das Spiel im Vordergrund ist. Nur das
# Fenster, nie die Zwischenablage.
_VORN_MS = 250
HINT = "Press Ctrl+Alt+C on this item in the game to take over its exact modifiers."
OTHER = ("That was another item, or this one has changed since PoE-VIEW2 "
         "last loaded it. Nothing taken over.")
PLAIN = "Copied without modifier names. Use Ctrl+Alt+C instead of Ctrl+C."


def fits(item: Item) -> bool:
    """Nur bei magischen und seltenen Items nennt das Spiel Affixe."""
    return item.frameType in (1, 2) and item.identified and not is_map(item)


class CopiedModsBox(QWidget):
    taken_over = Signal()
    _ist_vorn: bool | None = None       # zuletzt gezeigt; Qt ruft changeEvent früh

    def __init__(self, item: Item, store: CopiedMods, watch: bool,
                 dust_text: Callable[[Item], str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._item, self._store, self._dust_text = item, store, dust_text
        self._schalter = QCheckBox("Watch the clipboard for this item")
        self._schalter.setToolTip(
            "PoE-VIEW2 reads the clipboard once each time you copy something in\n"
            "Path of Exile, only while this window is open. What you copy in other\n"
            "programs is never read.")
        self._schalter.setChecked(watch)
        self._schalter.setVisible(watch)
        self._schalter.toggled.connect(lambda _an: self._zeigen())
        self._text = QLabel()
        self._text.setTextFormat(Qt.TextFormat.RichText)
        self._text.setWordWrap(True)
        self._text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._text)
        # Peter, 2026-12-29: "füge bitte einen grünen Haken bzw rotes Kreuz in
        # das Fenster, wenn STRG+ALT+C dort abgefangen wird". Nach dem Klick auf
        # dieses Fenster steht das Spiel nicht mehr vorn, und die Tasten gehen
        # ins Leere.
        self._vorn = QLabel()
        self._vorn.setToolTip(
            "✓: Path of Exile is the active window, Ctrl+Alt+C is taken over.\n"
            "✗: another window is active. Click into the game first.")
        zeile = QHBoxLayout()
        zeile.addWidget(self._schalter)
        zeile.addStretch(1)
        zeile.addWidget(self._vorn)
        layout.addLayout(zeile)
        self._vorn_uhr = QTimer(self)
        self._vorn_uhr.setInterval(_VORN_MS)
        self._vorn_uhr.timeout.connect(self._vorn_zeigen)
        self._schalter.toggled.connect(lambda _an: self._vorn_schalten())
        self._uhr = QTimer(self)
        self._uhr.setSingleShot(True)
        self._uhr.setInterval(_WARTEN_MS)
        self._uhr.timeout.connect(self._lesen)
        self._hoert = False
        self._zeigen()
        self._vorn_schalten()

    # Ein geschlossenes Fenster lebt weiter, bis das nächste Item kommt:
    # Gehört wird deshalb nur, solange es zu sehen ist.
    def showEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        super().showEvent(event)
        if not self._hoert:
            QGuiApplication.clipboard().dataChanged.connect(self._geaendert)
            self._hoert = True
        self._vorn_schalten()

    def hideEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        super().hideEvent(event)
        # Minimiert ist das Fenster noch offen.
        if self._hoert and not event.spontaneous():
            QGuiApplication.clipboard().dataChanged.disconnect(self._geaendert)
            self._hoert = False
            self._uhr.stop()
        self._vorn_schalten()

    def changeEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and self._ist_vorn is not None:
            self._ist_vorn = None               # hell oder dunkel: neu färben
            self._vorn_zeigen()

    def _vorn_schalten(self) -> None:
        an = self._schalter.isChecked()
        self._vorn.setVisible(an)
        if an and self.isVisible():
            self._vorn_zeigen()
            self._vorn_uhr.start()
        else:
            self._vorn_uhr.stop()

    def _vorn_zeigen(self) -> None:
        vorn = game_capture.game_is_foreground()
        if vorn == self._ist_vorn:
            return
        self._ist_vorn = vorn
        self._vorn.setText("✓ PoE active" if vorn else "✗ PoE not active")
        self._vorn.setStyleSheet(
            f"color: {tone_color(self, TILE_GOOD if vorn else TILE_BAD)}; font-weight: 600;")

    def _geaendert(self) -> None:
        if self._schalter.isChecked() and game_capture.game_is_foreground():
            self._uhr.start()

    def _lesen(self) -> None:
        self.take(QGuiApplication.clipboard().text())

    def take(self, text: str) -> None:
        kopiert = parse(text)
        if kopiert is None:
            return                              # im Spiel kopierter Chat oder Ähnliches
        if not kopiert.detailed:
            self._zeigen(PLAIN)
        elif not kopiert.is_same(self._item):
            self._zeigen(OTHER)
        else:
            self._store.add(self._item, text)
            log.info("Mods aus dem Spiel übernommen: %d", len(kopiert.mods))
            self._zeigen()
            self.taken_over.emit()

    def _zeigen(self, meldung: str = "") -> None:
        kopiert = self._store.find(self._item)
        teile = [_als_html(kopiert, self._dust_text(self._item))] if kopiert is not None else []
        if meldung or (kopiert is None and self._schalter.isChecked()):
            teile.append(f"<p>{html.escape(meldung or HINT)}</p>")
        self._text.setText("".join(teile))
        self._text.setVisible(bool(teile))


def _als_html(kopiert: CopiedItem, dust: str) -> str:
    zeilen = []
    for mod in kopiert.mods:
        art = ("Crafted " if mod.crafted else "") + ("Prefix" if mod.prefix else "Suffix")
        stufe = f"{'rank' if mod.crafted else 'tier'} {mod.tier}" if mod.tier else ""
        zeilen.append(f"<tr><td>{art}&nbsp;</td><td>{stufe}&nbsp;</td>"
                      f"<td><b>{html.escape(mod.name)}</b>: {html.escape(mod.text)}</td></tr>")
    return ("<b>From the game</b>" + (f" · {html.escape(dust)}" if dust else "")
            + f"<table cellspacing='2'>{''.join(zeilen)}</table>")
