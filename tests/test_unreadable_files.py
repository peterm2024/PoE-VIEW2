"""Unlesbare Dateien dürfen den Start nicht verhindern: abgeschnitten,
Datenmüll statt Text, gültiges JSON mit falschem Aufbau (FALLSTRICKE #142)."""
from __future__ import annotations

import pytest

from poe_view.services import (
    map_mods, map_runs, mod_collection, mod_knowledge, passive_tree, price_cache, tree_history, xp_history,
)

KAPUTT = {
    "leer": b"",
    "halb": b'{"version": 1, "mo',
    "nullen": b"\x00" * 300,
    "kein Text": bytes(range(128, 256)) * 3,
    "liste": b"[]",
    "null": b"null",
}
_UHR = {"now_mono": 0.0, "now_wall": 0.0}


@pytest.mark.parametrize("inhalt", KAPUTT.values(), ids=KAPUTT)
def test_an_unreadable_file_reads_as_empty(tmp_path, inhalt) -> None:
    datei = tmp_path / "x.json"
    datei.write_bytes(inhalt)
    assert mod_collection.load(datei).counts_by_kind() == {}
    assert not mod_collection._count_in_file(datei)
    assert tree_history.load(datei) == {}
    # ``None``: da, aber unlesbar — dann überschreibt sie niemand.
    assert map_runs.load(datei) is None and map_mods.load(datei) is None
    assert xp_history.load(datei, span_s=60, **_UHR) == {}
    assert xp_history.load_outages(datei, span_s=60, **_UHR) == []
    assert xp_history.load_last_seen(datei, max_age_s=60, now_wall=0.0) == {}


@pytest.mark.parametrize("inhalt", KAPUTT.values(), ids=KAPUTT)
def test_an_unreadable_cache_counts_as_missing(inhalt) -> None:
    preise = price_cache._cache_file()
    wissen = mod_knowledge._manifest_path()
    baum = passive_tree._manifest_path()
    for pfad in (preise, wissen, baum):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(inhalt)
    assert price_cache.load("Covens") is None
    assert not mod_knowledge._read_manifest()
    assert passive_tree._read_manifest(baum.parent) == {}
