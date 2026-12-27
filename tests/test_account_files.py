"""Wo die Dateien eines Kontos liegen (§account_files).

Die Namen stehen hier ausgeschrieben: Wer einen ändert, nimmt jemandem
seine Daten weg."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import poe_view
from poe_view import config
from poe_view.extras import api
from poe_view.services import (account_files, atlas, data_cache, instance_lock, mod_collection,
                               slot_priorities, tree_history, xp_history, zone_catalog)

KONTEN = ("TestAccount#1234", "Jäger Test#1", "")


@pytest.mark.parametrize(("pfad", "namen"), [
    (atlas.store_path, ("atlas-TestAccount#1234", "atlas-J_ger_Test#1", "atlas-unknown")),
    (slot_priorities.path_for, ("slot-priorities-TestAccount#1234", "slot-priorities-J_ger_Test#1",
                                "slot-priorities-unknown")),
    (zone_catalog.catalog_path, ("zone-catalog-TestAccount#1234", "zone-catalog-J_ger_Test#1",
                                 "zone-catalog-unknown")),
    (data_cache.path_for, ("data-cache-TestAccount#1234", "data-cache-Jäger-Test#1",
                           "data-cache-account")),
    (mod_collection.path_for, ("mod-collection-TestAccount#1234", "mod-collection-Jäger-Test#1",
                               "mod-collection-account")),
    (tree_history.path_for, ("passive-trees-TestAccount#1234", "passive-trees-Jäger-Test#1",
                             "passive-trees-account")),
    (xp_history.path_for, ("xp-history-TestAccount#1234", "xp-history-Jäger-Test#1",
                           "xp-history-account")),
])
def test_no_file_has_a_new_name(pfad, namen) -> None:
    for konto, name in zip(KONTEN, namen, strict=True):
        assert pfad(konto) == config.APP_DATA_DIR / f"{name}.json"


def test_the_lock_stays_next_to_the_cache() -> None:
    assert instance_lock.path_for("TestAccount#1234").name == "data-cache-TestAccount#1234.json.lock"


def test_the_extras_get_the_same_names() -> None:
    def namen(kind: str, *teil: str) -> list[str]:
        return [api.account_file(kind, konto, *teil).name for konto in KONTEN]
    assert namen("delve") == ["delve-TestAccount#1234.json", "delve-J_ger_Test#1.json",
                              "delve-unknown.json"]
    assert namen("lab-runs") == ["lab-runs-TestAccount#1234.json", "lab-runs-J_ger_Test#1.json",
                                 "lab-runs-unknown.json"]
    assert namen("delve-map", "SSF Covens") == ["delve-map-TestAccount#1234-SSF_Covens.json",
                                                "delve-map-J_ger_Test#1-SSF_Covens.json",
                                                "delve-map-unknown-SSF_Covens.json"]
    assert namen("delve-map", "")[0] == "delve-map-TestAccount#1234-unknown.json"


def test_a_new_kind_keeps_foreign_names_apart() -> None:
    """Koreanisch, beide drei Zeichen: nur ASCII, wären sie dieselbe Datei."""
    a, b = (account_files.path("kingsmarch-workers", n) for n in ("김철수#1234", "박영희#1234"))
    assert a != b and a.parent == config.APP_DATA_DIR


def test_exists_finds_the_kind_for_any_account() -> None:
    config.APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    assert not account_files.exists("lab-runs")
    account_files.path("lab-runs", "TestAccount#1234").write_text("{}")
    assert account_files.exists("lab-runs") and not account_files.exists("delve")


def test_nobody_else_builds_such_a_path() -> None:
    """Sonst zieht beim Umzug in Ordner eine Datei nicht mit um."""
    for datei in Path(poe_view.__file__).parent.rglob("*.py"):
        if datei.name == "account_files.py":
            continue
        for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if isinstance(knoten, ast.BinOp) and isinstance(knoten.right, ast.JoinedStr) \
                    and ast.unparse(knoten.right).endswith(".json'"):
                assert "APP_DATA_DIR" not in ast.unparse(knoten.left), f"{datei}:{knoten.lineno}"
