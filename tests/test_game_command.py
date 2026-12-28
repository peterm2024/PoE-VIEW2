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


# --- Maustasten weiterreichen ---------------------------------------------------------- #

def test_the_message_is_the_one_windows_would_send() -> None:
    lage = 200 << 16 | 100
    assert gk.mouse_message("right", True, 100, 200) == (0x0204, 0x0002, lage)
    assert gk.mouse_message("right", False, 100, 200) == (0x0205, 0, lage)
    assert gk.mouse_message("middle", True, 100, 200) == (0x0207, 0x0010, lage)
    assert gk.mouse_message("x1", True, 100, 200) == (0x020B, 0x0001_0020, lage)
    assert gk.mouse_message("x2", False, 100, 200) == (0x020C, 0x0002_0000, lage)
    assert gk.mouse_message("x2", True, 100, 200, shift=True, ctrl=True)[1] == 0x0002_004C
    assert gk.mouse_message("middle", True, -5, -1)[2] == 0xFFFF_FFFB


def test_a_button_only_goes_to_the_game(monkeypatch) -> None:
    gepostet = []
    monkeypatch.setattr(gk, "_post_mouse", lambda _fenster, *was: gepostet.append(was) or True)
    monkeypatch.setattr(gk, "game_is_foreground", lambda: False)
    assert not gk.pass_mouse("x1", True) and gepostet == []
    monkeypatch.setattr(gk, "game_is_foreground", lambda: True)
    assert gk.pass_mouse("x1", True) and gepostet == [("x1", True)]


def test_the_structure_has_the_size_windows_expects() -> None:
    """Bei falscher Größe nimmt SendInput nichts an."""
    assert ctypes.sizeof(gk._Input) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
