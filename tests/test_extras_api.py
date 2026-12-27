"""Die Schnittstelle für Module (ARCHITEKTUR §4.87). Dass ein Modul nur sie
benutzt, prüft das Extras-Repo."""

import ast
from pathlib import Path

import poe_view
from poe_view import extras
from poe_view.extras import Extra, api, loader


def test_the_program_knows_no_module_by_name() -> None:
    """``pvx_…`` ist der Name jedes Modul-Pakets (§loader)."""
    treffer = []
    for pfad in Path(poe_view.__file__).parent.rglob("*.py"):
        for knoten in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            namen = ([n.name for n in knoten.names] if isinstance(knoten, ast.Import)
                     else [knoten.module or ""] if isinstance(knoten, ast.ImportFrom) else [])
            treffer += [f"{pfad.name}: {n}" for n in namen if n.startswith("pvx_")]
    assert treffer == []


def test_the_interface_has_everything_it_promises() -> None:
    assert [n for n in api.__all__ if not hasattr(api, n)] == []
    assert len(set(api.__all__)) == len(api.__all__)


def test_the_data_folder_follows_the_test_setup(tmp_path) -> None:
    assert tmp_path in api.data_dir().parents


def _modul(key: str, **mehr) -> Extra:
    return Extra(key=key, title=key, tooltip="", description="", open=lambda c: None,
                 close=lambda: None, **mehr)


def test_the_key_belongs_to_whichever_module_wants_it(monkeypatch) -> None:
    assert not extras.key_wanted()                          # kein Modul da
    monkeypatch.setattr(loader, "loaded", lambda: [_modul("a")])
    assert not extras.key_wanted()
    monkeypatch.setattr(loader, "loaded", lambda: [_modul("a"), _modul("b", wants_key=lambda: True)])
    assert extras.key_wanted()


def test_an_extra_is_on_until_switched_off() -> None:
    assert extras.is_enabled("a")
    extras.set_enabled("a", False)
    assert not extras.is_enabled("a") and extras.is_enabled("b")
