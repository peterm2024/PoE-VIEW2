"""Kingsmarch (ARCHITEKTUR §4.82), das dritte Modul unter ``poe_view/extras``.

Peter, 2026-12-21: "für Kingsmarch benötige ich unbedingt ein Tool";
2026-12-26: "fang mit dem Dust-Wert an. Lass uns Kingsmarch gemeinsam
erforschen". Zwei Reiter: Was bringen meine Uniques bei Rog an
Thaumaturgic Dust, und was kostet mich das? Und welcher Arbeiter bei Raulf
ist seinen Lohn wert (§4.84)? Uhr und Lieferplaner sind vorgeschlagen,
nicht gebaut.
"""

from __future__ import annotations

from shiboken6 import isValid

from poe_view.extras.api import Extra, ExtraContext

_window = None


def open_window(context: ExtraContext) -> None:
    """Öffnen oder nach vorn holen, beides mit dem Stand von jetzt."""
    global _window
    if _alive() and _window.isVisible():
        _window.refresh()
        _window.raise_()
        _window.activateWindow()
        return
    from poe_view.extras.kingsmarch.window import DustWindow
    close_window()
    _window = DustWindow(context.league_items, context.price_index, context.current_league,
                         context.leagues, context.is_legacy, context.parent, context.current_area)
    _window.show()


def _alive() -> bool:
    return _window is not None and isValid(_window)


def close_window() -> None:
    global _window
    if _alive():
        _window.close()
        _window.deleteLater()
    _window = None


def current_window():
    return _window if _alive() else None


def wants_key() -> bool:
    """Ob die Lese-Taste gerade Raulfs Liste gehört, nicht dem Delve-Ring."""
    return _alive() and _window.recruits.wants_key()


EXTRA = Extra(
    key="kingsmarch",
    title="⚓ Kingsmarch",
    tooltip="How much Thaumaturgic Dust your uniques are worth at Rog in Kingsmarch, "
            "and which of Raulf's workers are worth their wage",
    description="⚓ Kingsmarch — how much Thaumaturgic Dust each of your uniques gives "
                "when disenchanted, next to its price, and which recruits are worth their wage",
    open=open_window,
    close=close_window,
    wants_key=wants_key,
)
