"""Der Ordner ``cache`` (Peter, 2026-12-25: "Ja, richte den cache-Ordner so
ein"): Was darin liegt, darf man löschen, ohne etwas zu verlieren."""

import json
import logging
import shutil

import pytest

from poe_view import config
from poe_view.services import (
    atlas, cache_backup, cache_folder, data_cache, delve_map, gem_knowledge, icon_cache,
    mod_collection, mod_knowledge, passive_tree as pt, price_cache, unique_variants, update_check)
from poe_view.ui import compact_browser, site_links

_BAUM = ("data.json", "ruthless.json", "manifest.json")
# Ausgeschrieben statt ``cache_folder.MOVED``: Fehlt dort etwas, soll es auffallen.
_ALT = ("edge-window", "icon-cache", "mod-knowledge", "gem-knowledge", "unique-variants",
        "site-icons", "price-cache.json", "update-check.json")


def _alter_ort():
    """Ein Datenordner von vor dem Umzug, dazu Daten, die nicht mitdürfen."""
    wurzel = config.APP_DATA_DIR
    for name in _ALT:
        ziel = wurzel / name
        if name.endswith(".json"):
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text(name, encoding="utf-8")
        else:
            (ziel / "tief").mkdir(parents=True)
            (ziel / "tief" / "inhalt").write_text(name, encoding="utf-8")
    baum = wurzel / "passive-tree"
    (baum / "archive" / "altalt").mkdir(parents=True)
    (baum / "archive" / "altalt" / "manifest.json").write_text('{"label": "3.29.1"}', encoding="utf-8")
    for name in _BAUM[:2]:
        (baum / name).write_text(json.dumps({"datei": name}), encoding="utf-8")
    (baum / "manifest.json").write_text(
        json.dumps({"version": 1, "fetched_at": 1.0, "id": "jetzt", "label": "3.30.0"}), encoding="utf-8")
    for name in ("data-cache-TestAccount#1234.json", "ui-settings.ini"):
        (wurzel / name).write_text("bleibt", encoding="utf-8")
    return wurzel


def test_what_can_be_fetched_again_lies_in_the_cache_folder_and_nothing_else() -> None:
    cache = config.cache_dir()
    assert cache == config.APP_DATA_DIR / "cache"
    for pfad in (icon_cache._path_for("https://example.test/a.png"), mod_knowledge._cache_dir(),
                 gem_knowledge._cache_dir(), unique_variants._cache_dir(), pt.tree_dir(),
                 price_cache._cache_file(), update_check._cache_path(), site_links.icon_dir(),
                 compact_browser.profile_dir()):
        assert cache in pfad.parents
    for pfad in (data_cache.path_for("TestAccount#1234"), pt._archive_dir("x"),
                 cache_backup.directory(), mod_collection.path_for("TestAccount#1234"),
                 atlas.store_path("TestAccount#1234"), delve_map.map_path("TestAccount#1234", "Covens")):
        assert cache not in pfad.parents


def test_the_first_start_moves_the_old_folders_and_leaves_the_data() -> None:
    wurzel = _alter_ort()
    cache_folder.move_old_caches()
    for name in _ALT:
        assert not (wurzel / name).exists()
        neu = config.cache_dir() / name
        assert (neu if neu.is_file() else neu / "tief" / "inhalt").read_text(encoding="utf-8") == name
    assert sorted(p.name for p in pt.tree_dir().iterdir()) == sorted(_BAUM)
    assert [p.name for p in (wurzel / "passive-tree").iterdir()] == ["archive"]
    assert pt.current_id() == "jetzt" and pt.archived_ids() == ["altalt"]
    for name in ("data-cache-TestAccount#1234.json", "ui-settings.ini"):
        assert (wurzel / name).read_text(encoding="utf-8") == "bleibt"
    # Der zweite Start findet nichts mehr zu tun.
    vorher = sorted(wurzel.rglob("*"))
    cache_folder.move_old_caches()
    assert sorted(wurzel.rglob("*")) == vorher


def test_a_fresh_install_gets_no_empty_folders() -> None:
    cache_folder.move_old_caches()
    assert not config.cache_dir().exists()


def test_an_existing_target_wins(caplog) -> None:
    """Etwa wenn zwischendurch eine ältere Version lief und ihre Ordner neu
    angelegt hat: nichts überschreiben, nichts löschen."""
    wurzel = _alter_ort()
    neu = config.cache_dir() / "edge-window"
    neu.mkdir(parents=True)
    (neu / "neu").write_text("neu", encoding="utf-8")
    with caplog.at_level(logging.INFO):
        cache_folder.move_old_caches()
    assert (neu / "neu").read_text(encoding="utf-8") == "neu"
    assert (wurzel / "edge-window" / "tief" / "inhalt").is_file()
    assert "bleibt liegen" in caplog.text
    assert compact_browser.profile_dir() == neu


def test_a_profile_still_in_use_stays_where_it_is_until_the_next_start(monkeypatch) -> None:
    """Hält noch ein Edge-Fenster das Profil, scheitert das Umbenennen. Dann
    gilt der alte Ort weiter; alles andere zieht trotzdem um."""
    wurzel = _alter_ort()
    echt = type(wurzel).rename

    def gesperrt(self, ziel):
        if self.name == "edge-window":
            raise PermissionError(13, "wird verwendet")
        return echt(self, ziel)

    monkeypatch.setattr(type(wurzel), "rename", gesperrt)
    cache_folder.move_old_caches()
    assert compact_browser.profile_dir() == wurzel / "edge-window"
    assert (config.cache_dir() / "icon-cache").is_dir()
    monkeypatch.setattr(type(wurzel), "rename", echt)
    cache_folder.move_old_caches()
    assert compact_browser.profile_dir() == config.cache_dir() / "edge-window"
    assert not (wurzel / "edge-window").exists()


def test_a_tree_that_cannot_move_loses_nothing(monkeypatch) -> None:
    wurzel = _alter_ort()

    def voll(*_):
        raise OSError(28, "kein Platz")

    monkeypatch.setattr(pt.shutil, "copy2", voll)
    cache_folder.move_old_caches()
    assert all((wurzel / "passive-tree" / name).is_file() for name in _BAUM)
    assert not pt.tree_dir().exists()


@pytest.mark.parametrize("mit_kennung", [True, False])
def test_deleting_the_cache_keeps_the_tree_of_the_season(mit_kennung) -> None:
    """Bringt GGG nach dem Löschen einen neuen Baum, wäre der bisherige ohne
    die Kopie im Archiv verloren."""
    wurzel = _alter_ort()
    if not mit_kennung:                         # Bestand von vor den Kennungen
        (wurzel / "passive-tree" / "manifest.json").write_text('{"fetched_at": 1.0}', encoding="utf-8")
    cache_folder.move_old_caches()
    kennung = pt.current_id()
    assert kennung and kennung not in pt.archived_ids()
    shutil.rmtree(config.cache_dir())
    assert pt.current_id() is None and kennung in pt.archived_ids()
    assert (pt._archive_dir(kennung) / "ruthless.json").is_file()


def test_every_cache_can_be_written_again_after_deleting_the_folder() -> None:
    from poe_view.api.ninja import PriceIndex
    assert not config.cache_dir().exists()
    icon_cache.save("https://example.test/a.png", b"bild")
    assert icon_cache.load("https://example.test/a.png") == b"bild"
    shutil.rmtree(config.cache_dir())
    price_cache.save("Covens", PriceIndex())
    assert price_cache._cache_file().is_file()
