"""Die Spalte "Prio" der Item-Tabelle (ARCHITEKTUR §4.69): ein Farbfeld,
das auf einen kurzen Blick sagt, ob ein Teil etwas taugt.

Peter, 2026-12-15: "Grün: 2 Stats, Blau: 3 Stats, Weiß: 4+ Stats. Und die
Intensität der Farben sagt etwas über die Power der Stats aus" — "bei der
Farbe und Intensität reicht ein kurzer Blick, bei einer Zahl muss ich
diese erst lesen". Die Zahl ("4/6") steht deshalb nur klein dabei.
Gewählt aus drei Entwürfen an seinen echten Items (Farbfeld, sich füllende
Balken, Kästchen je Wert).
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem

from poe_view.services.priority_score import Rating
from poe_view.ui.theme import blend, dimmed_text

RATING_ROLE = Qt.ItemDataRole.UserRole + 1

# Je Trefferzahl, für dunklen und hellen Grund. Weiß wäre auf hellem Grund
# unsichtbar, dort steht Schwarz für "4 oder mehr". Abstände gerechnet,
# siehe §4.69.
_DARK = {2: "#3ecf5a", 3: "#3d8bff", 4: "#ffffff"}
_LIGHT = {2: "#1f9d3a", 3: "#1f6fe0", 4: "#202020"}
# So viel Farbe bleibt auch dem schwächsten Teil — sonst sähe "zwei
# schwache Treffer" aus wie "keine".
_MIN_INK = 0.22
# Ab dieser Stärke beginnt die Farbe zu wachsen: Ein Treffer liegt selten
# darunter, der volle Bereich soll unterscheiden, was vorkommt.
_FLOOR = 0.4


def hit_colour(hits: int, dark: bool = True) -> str | None:
    """Die Farbe zu einer Trefferzahl, ``None`` unter zwei."""
    return (_DARK if dark else _LIGHT)[min(hits, 4)] if hits >= 2 else None


def ink(strength: float) -> float:
    """Stärke der Treffer (0 bis 1) → Deckkraft der Farbe."""
    return _MIN_INK + (1 - _MIN_INK) * max(0.0, min(1.0, (strength - _FLOOR) / (1 - _FLOOR)))


def field_colour(rating: Rating, base: QColor) -> QColor | None:
    farbe = hit_colour(rating.hits, base.lightnessF() < 0.5)
    return blend(QColor(farbe), base, 1 - ink(rating.strength)) if farbe else None


def _luminance(c: QColor) -> float:
    kanal = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
             for v in (c.redF(), c.greenF(), c.blueF())]
    return 0.2126 * kanal[0] + 0.7152 * kanal[1] + 0.0722 * kanal[2]


def text_colour(ground: QColor) -> QColor:
    """Schwarz oder Weiß — was auf diesem Grund den höheren Kontrast hat."""
    hell = _luminance(ground)
    return QColor("#000000") if (hell + 0.05) / 0.05 >= 1.05 / (hell + 0.05) else QColor("#ffffff")


class PriorityDelegate(QStyledItemDelegate):
    """Malt das Farbfeld; darunter bleibt der gewohnte Zeilengrund
    (Auswahl, "geändert", guter Fund) sichtbar."""

    def initStyleOption(self, option: QStyleOptionViewItem, index) -> None:  # noqa: N802
        super().initStyleOption(option, index)
        option.text = ""                       # die Zahl kommt ins Feld

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        super().paint(painter, option, index)
        rating = index.data(RATING_ROLE)
        if rating is None:
            return
        feld = QRectF(option.rect).adjusted(4, 3, -4, -3)
        grund = field_colour(rating, option.palette.color(QPalette.ColorRole.Base))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if grund is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grund)
            painter.drawRoundedRect(feld, 3, 3)
            painter.setPen(text_colour(grund))
        else:
            painter.setPen(dimmed_text(option.palette))
        painter.drawText(feld, Qt.AlignmentFlag.AlignCenter,
                         f"{rating.hits}/{len(rating.parts)}")
        painter.restore()
