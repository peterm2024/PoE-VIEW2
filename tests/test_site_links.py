"""Schnellknöpfe der Nachschlage-Seiten (poe_view/ui/site_links.py).

Die Edge-Symbolablage wird als kleine SQLite-Datei mit denselben drei
Tabellen nachgebaut, wie sie Edge 159 bei Peter anlegt."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from poe_view.ui import compact_browser, site_links
from poe_view.ui.external_tools import ToolEntry
from poe_view.ui.site_links import Site

WIKI = ToolEntry("PoE Wiki", "https://www.poewiki.net/wiki/{slug}")
NINJA_A = ToolEntry("poe.ninja Currency", "https://poe.ninja/poe1/economy/x/currency/{slug}", separator="-")
NINJA_B = ToolEntry("poe.ninja Search", "https://poe.ninja/poe1/economy/x/unique-armours?name={slug}",
                    separator="+")
POEDB = ToolEntry("PoEDB", "https://poedb.tw/us/{slug}", enabled=False)


def test_the_homepage_is_the_root_of_the_entry_s_site() -> None:
    assert site_links.homepage_of("https://poe.ninja/poe1/economy/x/currency/{slug}") == "https://poe.ninja/"
    assert site_links.homepage_of("http://localhost:8080/wiki/{slug}") == "http://localhost:8080/"
    assert site_links.homepage_of("ftp://example.test/{slug}") is None
    assert site_links.homepage_of("https://") is None


def test_only_visited_sites_with_an_active_entry_get_a_button() -> None:
    """Peter: "sobald man das erste mal per Rechtsklick auf der Seite
    gesucht hat" — und ein abgeschalteter Eintrag zählt nicht."""
    entries = [WIKI, NINJA_A, POEDB]
    assert site_links.sites(entries, set()) == []
    assert [s.host for s in site_links.sites(entries, {"poe.ninja", "poedb.tw"})] == ["poe.ninja"]


def test_two_entries_of_one_site_share_one_button() -> None:
    gefunden = site_links.sites([NINJA_A, WIKI, NINJA_B], {"poe.ninja", "poewiki.net"})
    assert [s.host for s in gefunden] == ["poe.ninja", "poewiki.net"]
    assert gefunden[0].names == ("poe.ninja Currency", "poe.ninja Search")
    assert gefunden[1].label == "poewiki.net"


def test_the_icon_cache_lives_under_the_app_data_dir() -> None:
    assert "appdata" in str(site_links.icon_dir())
    assert site_links.icon_path("poe.ninja").name == "poe.ninja.png"


# --- Edge-Symbolablage ----------------------------------------------------- #

def _edge_profile(tmp_path: Path, zeilen: list[tuple[str, int, bytes]]) -> Path:
    profil = tmp_path / "edge"
    (profil / "Default").mkdir(parents=True)
    db = sqlite3.connect(profil / "Default" / "Favicons")
    db.executescript("""
        CREATE TABLE favicons (id INTEGER PRIMARY KEY, url LONGVARCHAR, icon_type INTEGER);
        CREATE TABLE favicon_bitmaps (id INTEGER PRIMARY KEY, icon_id INTEGER, width INTEGER,
                                      height INTEGER, image_data BLOB);
        CREATE TABLE icon_mapping (id INTEGER PRIMARY KEY, page_url LONGVARCHAR, icon_id INTEGER);
    """)
    for nummer, (seite, breite, daten) in enumerate(zeilen, start=1):
        db.execute("INSERT INTO favicons VALUES (?, ?, 1)", (nummer, seite + "favicon"))
        db.execute("INSERT INTO favicon_bitmaps VALUES (?, ?, ?, ?, ?)",
                   (nummer, nummer, breite, breite, daten))
        db.execute("INSERT INTO icon_mapping VALUES (?, ?, ?)", (nummer, seite, nummer))
    db.commit()
    db.close()
    return profil


def test_icons_come_from_edge_s_own_store_closest_to_32_px(tmp_path) -> None:
    profil = _edge_profile(tmp_path, [
        ("https://poe.ninja/poe1/economy/x/currency/chaos-orb", 16, b"klein"),
        ("https://poe.ninja/poe1/economy/x/currency/chaos-orb", 32, b"passt"),
        ("https://poe.ninja/", 192, b"riesig"),
        ("https://poedb.tw/us/Chaos_Orb", 32, b"poedb"),
    ])
    assert site_links.icons_from_edge_profile(profil, {"poe.ninja"}) == {"poe.ninja": b"passt"}
    # Die Kopie wird wieder weggeräumt.
    assert not (site_links.icon_dir() / "Favicons.copy").exists()


def test_an_unreadable_store_gives_no_icons(tmp_path) -> None:
    profil = tmp_path / "edge"
    (profil / "Default").mkdir(parents=True)
    (profil / "Default" / "Favicons").write_bytes(b"kein sqlite")
    assert site_links.icons_from_edge_profile(profil, {"poe.ninja"}) == {}
    assert site_links.icons_from_edge_profile(tmp_path / "fehlt", {"poe.ninja"}) == {}


def test_a_saved_icon_is_kept_and_not_overwritten() -> None:
    assert site_links.save_icons({"poe.ninja": b"eins"}) == ["poe.ninja"]
    assert site_links.save_icons({"poe.ninja": b"zwei"}) == []
    assert site_links.icon_path("poe.ninja").read_bytes() == b"eins"


def test_without_a_stored_icon_the_button_shows_the_first_letter(qapp) -> None:
    from PySide6.QtGui import QPalette
    icon = site_links.site_icon(Site("poe.ninja", "https://poe.ninja/", ("x",)), QPalette())
    assert not icon.isNull()


# --- Verdrahtung im Hauptfenster --------------------------------------------- #

@pytest.fixture
def win(qapp, monkeypatch):
    from poe_view.ui.main_window import MainWindow
    monkeypatch.setattr("poe_view.ui.main_window.QDesktopServices.openUrl", lambda url: None)
    w = MainWindow()
    w._save_tool_entries([WIKI, NINJA_A, NINJA_B, POEDB])
    w._refresh_site_links()
    yield w
    w.worker.stop()
    w.worker.wait(5000)


def _labels(win) -> list[str]:
    return [a.text() for a in win._site_link_actions]


def test_no_button_before_the_first_right_click_visit(win) -> None:
    assert _labels(win) == []


def test_the_first_visit_adds_the_button_and_a_reload_keeps_it(win) -> None:
    win._open_tool_url("https://poe.ninja/poe1/economy/x/currency/chaos-orb")
    assert _labels(win) == ["poe.ninja"]
    win._open_tool_url("https://poe.ninja/poe1/economy/x/unique-armours?name=Kaom")
    assert _labels(win) == ["poe.ninja"]
    # Rechts in der Leiste, direkt links neben der Uhr (Peter, 2026-12-23).
    aktionen = win._toolbar.actions()
    uhr = next(a for a in aktionen if win._toolbar.widgetForAction(a) is win._clock_label)
    zone = next(a for a in aktionen if win._toolbar.widgetForAction(a) is win._zone_label)
    knopf = aktionen.index(win._site_link_actions[0])
    assert aktionen.index(zone) < knopf
    assert aktionen[knopf + 1] is win._site_links_anchor and aktionen[knopf + 2] is uhr
    win._refresh_site_links()
    assert _labels(win) == ["poe.ninja"]


def test_a_click_opens_the_homepage_the_same_way_as_a_link(win, monkeypatch) -> None:
    geoeffnet = []
    win._open_tool_url("https://www.poewiki.net/wiki/Chaos_Orb")
    monkeypatch.setattr(win, "_open_tool_url", lambda url: geoeffnet.append(url))
    win._site_link_actions[0].trigger()
    assert geoeffnet == ["https://www.poewiki.net/"]


def test_switching_the_entry_off_removes_the_button(win) -> None:
    win._open_tool_url("https://www.poewiki.net/wiki/Chaos_Orb")
    win._save_tool_entries([ToolEntry(WIKI.name, WIKI.url_template, enabled=False)])
    win._refresh_site_links()
    assert _labels(win) == []


def test_icons_are_taken_from_the_compact_window_s_profile(win, tmp_path, monkeypatch) -> None:
    profil = _edge_profile(tmp_path, [("https://www.poewiki.net/wiki/Chaos_Orb", 32, b"wiki-png")])
    monkeypatch.setattr(compact_browser, "profile_dir", lambda: profil)
    win._open_tool_url("https://www.poewiki.net/wiki/Chaos_Orb")
    win._harvest_site_icons()
    assert site_links.icon_path("poewiki.net").read_bytes() == b"wiki-png"


def test_the_settings_dialog_refreshes_the_buttons(win, monkeypatch) -> None:
    from PySide6.QtWidgets import QDialog
    win._open_tool_url("https://www.poewiki.net/wiki/Chaos_Orb")

    class _Fake:
        def __init__(self, *args, **kwargs):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def __getattr__(self, name):
            werte = {"result_entries": [], "result_column_config": win._load_column_config(),
                     "result_zone_watcher_config": win._load_zone_watcher_config(),
                     "result_extras_enabled": {}, "result_extra_switches": {}}
            return lambda: werte.get(name, False)

    monkeypatch.setattr("poe_view.ui.main_window.SettingsDialog", _Fake)
    win._open_settings_dialog()
    assert _labels(win) == []


def test_a_visit_without_an_icon_looks_again_after_edge_has_stored_it(win, monkeypatch) -> None:
    """Edge legt das Symbol nach etwa 13 s ab (gemessen) — also 20 s und
    60 s danach nachsehen, und nicht mehr, sobald es da ist."""
    geplant = []
    monkeypatch.setattr("poe_view.ui.main_window.QTimer.singleShot",
                        lambda ms, ziel, fn: geplant.append((ms, fn)))
    win._open_tool_url("https://www.poewiki.net/wiki/Chaos_Orb")
    assert [ms for ms, _ in geplant] == [20_000, 60_000]
    assert all(fn == win._harvest_site_icons for _, fn in geplant)
    site_links.save_icons({"poewiki.net": b"png"})
    geplant.clear()
    win._open_tool_url("https://www.poewiki.net/wiki/Exalted_Orb")
    assert geplant == []


# --- Favoriten: Einträge ohne {slug} ----------------------------------------- #

POHX = ToolEntry("Pohx", "https://pohx.net/builds/rf")


def test_a_favourite_gets_its_button_at_once_and_opens_its_own_address() -> None:
    """Peter: "Hab die Suche-Settings als Favoriten misbraucht ;)"."""
    gefunden = site_links.sites([POHX], set())
    assert [(s.host, s.url) for s in gefunden] == [("pohx.net", "https://pohx.net/builds/rf")]


def test_a_favourite_s_address_wins_over_a_search_entry_of_the_same_site() -> None:
    favorit = ToolEntry("ninja builds", "https://poe.ninja/poe1/builds")
    for reihenfolge in ([NINJA_A, favorit], [favorit, NINJA_A]):
        gefunden = site_links.sites(reihenfolge, {"poe.ninja"})
        assert [s.url for s in gefunden] == ["https://poe.ninja/poe1/builds"]
        assert set(gefunden[0].names) == {"ninja builds", "poe.ninja Currency"}


def test_a_switched_off_favourite_has_no_button() -> None:
    assert site_links.sites([ToolEntry("Pohx", "https://pohx.net/", enabled=False)], set()) == []


def test_a_favourite_is_not_in_the_right_click_menu(win) -> None:
    from poe_view.api.models import Item
    win._save_tool_entries([WIKI, POHX])
    item = Item.model_validate({"typeLine": "Chaos Orb", "baseType": "Chaos Orb", "frameType": 5})
    texte = [a.text() for a in win._build_item_tools_menu(item).actions()]
    assert "Open in PoE Wiki" in texte
    assert not any("Pohx" in t for t in texte)


def test_a_favourite_button_is_there_without_a_visit_and_opens_its_address(win, monkeypatch) -> None:
    win._save_tool_entries([POHX])
    win._refresh_site_links()
    assert _labels(win) == ["pohx.net"]
    geoeffnet = []
    monkeypatch.setattr(win, "_open_tool_url", lambda url: geoeffnet.append(url))
    win._site_link_actions[0].trigger()
    assert geoeffnet == ["https://pohx.net/builds/rf"]


def test_the_menu_fills_in_the_viewer_s_league_and_skips_empty_entries(win) -> None:
    from poe_view.api.models import Item
    win._current_league = "Covens"
    win._save_tool_entries([
        ToolEntry("ninja uniques", "https://poe.ninja/poe1/economy/{league:lower}/unique-{group}/{unique:-}-{base:-}"),
        ToolEntry("PoEDB", "https://poedb.tw/us/{name:_}"),
    ])
    rare = Item.model_validate({"name": "Vortex Bane", "typeLine": "Gutting Knife",
                                "baseType": "Gutting Knife", "frameType": 2})
    ring = Item.model_validate({"name": "Kalandra's Touch", "typeLine": "Iron Ring",
                                "baseType": "Iron Ring", "frameType": 3})
    assert [a.text() for a in win._build_item_tools_menu(rare).actions() if "Open in" in a.text()] \
        == ["Open in PoEDB"]
    geoeffnet = []
    win._open_tool_url = lambda url: geoeffnet.append(url)
    next(a for a in win._build_item_tools_menu(ring).actions()
         if a.text() == "Open in ninja uniques").trigger()
    assert geoeffnet == ["https://poe.ninja/poe1/economy/covens/unique-accessories/kalandras-touch-iron-ring"]



def test_www_and_the_bare_name_are_one_site() -> None:
    """Peter, 2026-12-24: "Wir haben hier zweimal das gleiche Symbol" —
    Favorit pathofexile.com, Trade-Eintrag www.pathofexile.com."""
    favorit = ToolEntry("PoE", "https://pathofexile.com/")
    trade = ToolEntry("Trade", "https://www.pathofexile.com/trade/search/{league}?q={\"query\":{\"name\":\"{unique:json}\"}}")
    gefunden = site_links.sites([favorit, trade], {"pathofexile.com"})
    assert [(s.host, s.url) for s in gefunden] == [("pathofexile.com", "https://pathofexile.com/")]
    # Die Startseite behält den Namen aus dem Eintrag.
    assert site_links.homepage_of("https://www.poewiki.net/wiki/{slug}") == "https://www.poewiki.net/"


def test_an_older_visit_with_www_still_counts(win) -> None:
    win._settings().setValue(win._VISITED_HOSTS_KEY, "www.poewiki.net")
    win._refresh_site_links()
    assert _labels(win) == ["poewiki.net"]
