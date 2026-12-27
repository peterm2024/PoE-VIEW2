"""Module benutzen von PoE-VIEW2 nur, was in ``extras/api.py`` steht, und
PoE-VIEW2 kennt kein Modul beim Namen (ARCHITEKTUR §4.87). Beides muss
gelten, bevor ein Modul als eigene Datei außerhalb der .exe liegen kann."""

import ast
import dataclasses
from pathlib import Path

import pytest

import poe_view
from poe_view import extras
from poe_view.extras import api

_PAKET = Path(poe_view.__file__).parent
_MODULE = sorted(p.name for p in (_PAKET / "extras").iterdir() if (p / "__init__.py").is_file())


def _importe(pfad: Path):
    """(Modul, Name oder ``None``) je Import, auch die in Funktionen."""
    baum = ast.parse(pfad.read_text(encoding="utf-8"))
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            yield from ((n.name, None) for n in knoten.names)
        elif isinstance(knoten, ast.ImportFrom):
            assert knoten.level == 0, f"{pfad}: relativer Import"
            yield from ((knoten.module, n.name) for n in knoten.names)


def test_there_are_modules_to_check() -> None:
    assert {"atlas", "client_log", "kingsmarch"} <= set(_MODULE)


@pytest.mark.parametrize("modul", _MODULE)
def test_a_module_only_uses_what_the_interface_offers(modul: str) -> None:
    eigen = f"poe_view.extras.{modul}"
    verstoesse = []
    for pfad in (_PAKET / "extras" / modul).glob("**/*.py"):
        for quelle, name in _importe(pfad):
            if quelle.split(".")[0] != "poe_view" or quelle == eigen or quelle.startswith(eigen + "."):
                continue
            erlaubt = ((quelle, name) == ("poe_view.extras", "api")
                       or quelle == "poe_view.extras.api" and name in api.__all__)
            if not erlaubt:
                verstoesse.append(f"{pfad.name}: {quelle} {name or ''}")
        for knoten in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            if (isinstance(knoten, ast.Attribute) and isinstance(knoten.value, ast.Name)
                    and knoten.value.id == "api" and knoten.attr not in api.__all__):
                verstoesse.append(f"{pfad.name}: api.{knoten.attr}")
    assert verstoesse == [], "gehört in poe_view/extras/api.py"


def test_the_program_knows_no_module_by_name() -> None:
    treffer = []
    for pfad in _PAKET.rglob("*.py"):
        teile = pfad.relative_to(_PAKET).parts
        # Nur die Liste der eingebauten Module darf sie nennen.
        if teile == ("extras", "__init__.py") or teile[0] == "extras" and teile[1] in _MODULE:
            continue
        for quelle, name in _importe(pfad):
            if any(quelle.startswith(f"poe_view.extras.{m}") or (quelle, name) == ("poe_view.extras", m)
                   for m in _MODULE):
                treffer.append(f"{pfad.name}: {quelle} {name or ''}")
    assert treffer == []


def test_the_interface_has_everything_it_promises() -> None:
    assert [n for n in api.__all__ if not hasattr(api, n)] == []
    assert len(set(api.__all__)) == len(api.__all__)


def test_the_data_folder_follows_the_test_setup(tmp_path) -> None:
    assert tmp_path in api.data_dir().parents


def test_the_key_belongs_to_whichever_module_wants_it(monkeypatch) -> None:
    alle = extras.all_extras()
    assert not extras.key_wanted()                          # kein Fenster offen
    fremd = dataclasses.replace(alle[-1], key="other", wants_key=lambda: True)
    monkeypatch.setattr(extras, "all_extras", lambda: [*alle, fremd])
    assert extras.key_wanted()
