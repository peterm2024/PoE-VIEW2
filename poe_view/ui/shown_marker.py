"""Markierung des angezeigten Eintrags in Charakterliste und Truhenbaum
(ARCHITEKTUR §4.70): Wessen Items stehen rechts in der Tabelle?

Peter, 2026-12-16: "Mir ist gerade aufgefallen, dass ich aus Versehen mein
Truhenfach markiert hatte und mich gewundert habe, warum sich mein
Inventar nicht aktualisiert."

BEWUSST getrennt von Qts Auswahl: Die folgt dem letzten Klick (auch wenn
das Fach noch lädt) und im Baum dem Herkunfts-Fach der gewählten Zeile
(§StashTree.highlight_stash). Die Markierung hier folgt allein der Tabelle.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from poe_view.ui.theme import SHOWN_COLORS, contrast

BAR_WIDTH = 4
_MIN_CONTRAST = 4.5                # WCAG AA für normale Schrift


def shown_colours(palette: QPalette) -> tuple[QColor, QColor]:
    """(Grund, Balken) passend zur dunklen oder hellen Palette."""
    dunkel = palette.color(QPalette.ColorRole.Base).lightnessF() < 0.5
    grund, balken = SHOWN_COLORS[dunkel]
    return QColor(grund), QColor(balken)


def paint_ground(painter: QPainter, rect: QRect, palette: QPalette, *, bar: bool) -> None:
    grund, balken = shown_colours(palette)
    painter.fillRect(rect, grund)
    if bar:
        painter.fillRect(QRect(rect.left(), rect.top(), BAR_WIDTH, rect.height()), balken)


class ShownDelegate(QStyledItemDelegate):
    """Malt angezeigte Zeilen auf kräftigem Grund. ``bar``: den Balken
    gleich mitmalen (Liste) — im Baum sitzt er vor der Einrückung und
    kommt deshalb aus ``StashTree.drawBranches``."""

    def __init__(self, is_shown: Callable[[object], bool], parent=None, *,
                 bar: bool = False) -> None:
        super().__init__(parent)
        self._is_shown = is_shown
        self._bar = bar

    def initStyleOption(self, option: QStyleOptionViewItem, index) -> None:  # noqa: N802
        super().initStyleOption(option, index)
        if not self._is_shown(index):
            return
        # Qts graue Auswahlfläche läge sonst über dem Grund.
        option.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_HasFocus)
        # Alters-Abblendung und Türkis (§4.7.2) sind für den normalen
        # Grund gemacht; was hier nicht mehr lesbar wäre, wird Textfarbe.
        grund, _ = shown_colours(option.palette)
        schrift = option.palette.color(QPalette.ColorRole.Text)
        if contrast(schrift, grund) < _MIN_CONTRAST:
            dunkel = grund.lightnessF() < 0.5
            option.palette.setColor(QPalette.ColorRole.Text,
                                    QColor("#ffffff" if dunkel else "#000000"))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        if self._is_shown(index):
            paint_ground(painter, option.rect, option.palette, bar=self._bar)
        super().paint(painter, option, index)
