"""Kingsmarch (ARCHITEKTUR §4.82), das dritte Modul unter ``poe_view/extras``.

Peter, 2026-12-21: "für Kingsmarch benötige ich unbedingt ein Tool";
2026-12-26: "fang mit dem Dust-Wert an. Lass uns Kingsmarch gemeinsam
erforschen". Der erste Teil: Was bringen meine Uniques bei Rog an
Thaumaturgic Dust, und was kostet mich das? Rekrutierung, Uhr und
Lieferplaner sind vorgeschlagen, nicht gebaut.
"""

from __future__ import annotations

from shiboken6 import isValid

from poe_view.extras import Extra, ExtraContext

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
                         context.leagues, context.is_legacy, context.parent)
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


EXTRA = Extra(
    key="kingsmarch",
    title="⚓ Kingsmarch",
    tooltip="How much Thaumaturgic Dust your uniques are worth at Rog in Kingsmarch, "
            "next to their price",
    description="⚓ Kingsmarch — how much Thaumaturgic Dust each of your uniques gives "
                "when disenchanted, next to its price",
    open=open_window,
    close=close_window,
)
