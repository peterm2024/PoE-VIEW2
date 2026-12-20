"""Tests für ``ui/game_command``: genau ein ``/kills``, und nur ans Spiel.
Gesendet wird hier nie etwas, ``_send`` ist ersetzt (conftest)."""

import ctypes
import sys

import pytest

from poe_view.ui import game_command as gk

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="nur Windows")


@pytest.fixture
def gesendet(monkeypatch) -> list:
    folgen = []
    monkeypatch.setattr(gk, "_send", lambda folge: folgen.append(folge) or True)
    monkeypatch.setattr(gk, "game_is_foreground", lambda: True)
    monkeypatch.setattr(gk, "_held_modifier", lambda: "")
    return folgen


def test_one_call_types_the_command_once(gesendet) -> None:
    assert gk.send_kills() == ""
    folge, = gesendet
    gedrueckt = [(taste, zeichen) for taste, zeichen, merkmale in folge if not merkmale & gk._UP]
    assert "".join("\n" if taste == 0x0D else chr(z) for taste, z in gedrueckt) == "\n/kills\n"
    # Jede Taste wird auch wieder losgelassen, sofort nach dem Drücken.
    for runter, rauf in zip(folge[::2], folge[1::2], strict=True):
        assert rauf == (runter[0], runter[1], runter[2] | gk._UP)


def test_nothing_is_typed_into_another_window(gesendet, monkeypatch) -> None:
    monkeypatch.setattr(gk, "game_is_foreground", lambda: False)
    assert "not in front" in gk.send_kills() and gesendet == []


def test_nothing_is_typed_with_a_modifier_held(gesendet, monkeypatch) -> None:
    """Alt+Enter schaltet das Vollbild um."""
    monkeypatch.setattr(gk, "_held_modifier", lambda: "Alt")
    assert gk.send_kills() == "Alt is held down" and gesendet == []


def test_a_refused_input_is_reported(gesendet, monkeypatch) -> None:
    monkeypatch.setattr(gk, "_send", lambda folge: False)
    assert "refused" in gk.send_kills()


def test_the_structure_has_the_size_windows_expects() -> None:
    """Bei falscher Größe nimmt SendInput nichts an."""
    assert ctypes.sizeof(gk._Input) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
