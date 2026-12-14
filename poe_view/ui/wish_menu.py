"""Das Rechtsklick-Menü einer Mod-Zeile: den Mod in die Wunschliste
aufnehmen (ARCHITEKTUR §4.67).

Peter, 2026-12-13: "Ich kann von einem Item ein Attribut manuell zu einer
Liste in unserem Item-Filter hinzufügen, indem ich auf das Attribut
rechtsklicke, entweder im Item-Feld unten oder im Character-Viewer-Item-
Feld oder direkt im Doppelclick-Item-View."

Je Gruppe, in die der Mod fällt, ein Untermenü mit den sieben Stufen —
das ändert die ganze Gruppe ("Life" gilt für flaches und prozentuales
Life). Darunter "This mod only": ein eigener Eintrag nur für genau diese
Zeile (ihre Identität, die Zahlen durch # ersetzt), für Mods ohne Gruppe
("#% increased Rarity of Items found") oder um eine Gruppe für einen Mod
zu überstimmen. Die aktuelle Stufe ist angehakt.

Das Menü ändert nichts selbst, es ruft ``apply(kind, key, weight)``:
``kind`` ist ``"group"`` (``key`` = Gruppenschlüssel) oder ``"mod"``
(``key`` = Identität); ``weight`` ``None`` heißt "eigenen Eintrag
entfernen". Speichern und neu bewerten macht das Hauptfenster.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu

from poe_view.services.find_wishes import GROUP_BY_KEY, WEIGHTS, Wishes, groups_of, weight_label

# Längere Identitäten werden im Menütitel gekürzt; das Menü würde sonst
# so breit wie die längste Jewel-Zeile.
_TITEL_ZEICHEN = 60

Apply = Callable[[str, str, "int | None"], None]


def _menu_text(text: str) -> str:
    """"&" wäre in Qt-Menüs ein Tastenkürzel."""
    return text.replace("&", "&&")


def _short(text: str) -> str:
    return text if len(text) <= _TITEL_ZEICHEN else text[:_TITEL_ZEICHEN - 1] + "…"


def _add_weights(menu: QMenu, current: int | None, choose: Callable[[int], None]) -> None:
    gruppe = QActionGroup(menu)
    gruppe.setExclusive(True)
    for stufe in WEIGHTS:
        aktion = QAction(weight_label(stufe), menu)
        aktion.setCheckable(True)
        aktion.setChecked(stufe == current)
        aktion.triggered.connect(lambda _=False, s=stufe: choose(s))
        gruppe.addAction(aktion)
        menu.addAction(aktion)


def fill_wish_menu(menu: QMenu, identity: str, category: str, wishes: Wishes,
                   apply: Apply) -> None:
    """Die Einträge für eine Mod-Zeile in ``menu`` einhängen."""
    for schluessel in groups_of(identity, category):
        unter = menu.addMenu(_menu_text(f"{GROUP_BY_KEY[schluessel].label} (all its mods)"))
        _add_weights(unter, wishes.weight(schluessel),
                     lambda s, k=schluessel: apply("group", k, s))
    eigen = wishes.custom.get(identity)
    unter = menu.addMenu(_menu_text(f"This mod only: {_short(identity)}"))
    unter.setToolTip(identity)
    _add_weights(unter, eigen, lambda s: apply("mod", identity, s))
    if eigen is not None:
        unter.addSeparator()
        weg = unter.addAction("Remove this entry")
        weg.triggered.connect(lambda: apply("mod", identity, None))
