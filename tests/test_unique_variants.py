"""Legacy-Uniques aus den Fassungen von Path of Building (ARCHITEKTUR §4.74).

Peter, 2026-12-22: "Mir geht es in erster Linie darum, zu erkennen, ob
ich irgendwo Legacy-Items habe, die ich aufheben sollte."
Die Einträge unten sind nach dem Muster echter PoB-Einträge gebaut
(Kaom's Heart, Prismatic Eclipse), gekürzt."""

from __future__ import annotations

import json

import httpx
import pytest

from poe_view.api.models import Item
from poe_view.services import unique_variants
from poe_view.services.unique_variants import UniqueVariants, now_short, parse

# tests/conftest.py ersetzt fetch() global (kein Netz aus der Testsuite);
# hier das echte, beim Import gemerkt, mit einem MockTransport.
_echtes_fetch = unique_variants.fetch

LUA = """-- Item data (c) Grinding Gear Games

return {
-- Body: Armour
[[
Kaom's Heart
Glorious Plate
Variant: Pre 1.0.0
Variant: Pre 3.25.0
Variant: Current
Implicits: 0
Has no Sockets
{variant:2}(20-40)% increased Fire Damage
{variant:1,3}+1000 to maximum Life
{variant:2}+500 to maximum Life
]],
-- Swords
[[
Prismatic Eclipse
Twilight Blade
Variant: Pre 2.6.0
Variant: Current
League: Somewhere
Implicits: 1
40% increased Global Accuracy Rating
{variant:1}Adds (20-30) to (31-40) Physical Damage
{variant:2}Adds (60-70) to (71-80) Physical Damage
{variant:1}25% increased Global Physical Damage per Red Socket
{variant:2}(25-35)% increased Global Physical Damage per Red Socket
{tags:attack}+8% Chance to Block Attack Damage while Dual Wielding
]],[[
Goldrim
Leather Cap
Requires Level 1
+(30-50) to Evasion Rating
]],
}
"""


def _unique(name: str, mods: list[str], **extra) -> Item:
    return Item.model_validate({"id": f"u-{name}-{len(mods)}", "name": name,
                                "typeLine": "Glorious Plate", "frameType": 3,
                                "identified": True, "explicitMods": mods, **extra})


@pytest.fixture
def daten() -> UniqueVariants:
    return UniqueVariants(parse(LUA))


# --- Einlesen ---------------------------------------------------------------------

def test_only_uniques_with_old_versions_are_kept() -> None:
    uniques = parse(LUA)
    assert set(uniques) == {"Kaom's Heart", "Prismatic Eclipse"}     # Goldrim: nur eine Fassung
    assert uniques["Kaom's Heart"]["variants"] == ["Pre 1.0.0", "Pre 3.25.0", "Current"]


def test_a_comment_between_entries_does_not_swallow_one() -> None:
    """Der Schnellparser der Probe trennte an "]],[[" — mit einem Kommentar
    dazwischen fielen so rund 960 Uniques aus Peters Bestand weg."""
    assert "Prismatic Eclipse" in parse(LUA)


def test_header_and_implicit_lines_are_no_mods() -> None:
    zeilen = [z[2] for z in parse(LUA)["Prismatic Eclipse"]["lines"]]
    assert "40% increased Global Accuracy Rating" not in zeilen      # Implicit
    assert not any(z.startswith(("League", "Variant", "Twilight")) for z in zeilen)
    assert "+8% Chance to Block Attack Damage while Dual Wielding" in zeilen  # Tag entfernt


# --- Urteil -------------------------------------------------------------------------

def test_the_current_version_is_not_legacy(daten) -> None:
    assert daten.judge(_unique("Kaom's Heart", ["Has no Sockets", "+1000 to maximum Life"])) is None


def test_an_old_value_makes_it_legacy_with_todays_value(daten) -> None:
    urteil = daten.judge(_unique("Kaom's Heart", ["+500 to maximum Life",
                                                  "30% increased Fire Damage"]))
    assert urteil is not None
    assert urteil.before == "3.25.0"
    assert {z.line: z.now for z in urteil.lines} == {
        "+500 to maximum Life": "+1000 to maximum Life",
        "30% increased Fire Damage": None}                       # gibt es heute nicht mehr


def test_a_value_inside_both_old_and_new_ranges_counts_as_current(daten) -> None:
    """25 % passt zur alten festen Zahl und in die heutige Spanne 25–35 —
    daraus allein folgt nichts."""
    assert daten.judge(_unique("Prismatic Eclipse", [
        "Adds 65 to 75 Physical Damage",
        "25% increased Global Physical Damage per Red Socket"])) is None


def test_two_numbers_on_one_line(daten) -> None:
    urteil = daten.judge(_unique("Prismatic Eclipse", ["Adds 25 to 35 Physical Damage"]))
    assert urteil.before == "2.6.0"
    assert urteil.lines[0].now == "Adds (60-70) to (71-80) Physical Damage"


def test_the_version_is_the_newest_that_fits_all_old_lines(daten) -> None:
    """+1000 Life gibt es vor 1.0.0 UND heute; erst das Feuer verrät 3.25."""
    urteil = daten.judge(_unique("Kaom's Heart", ["35% increased Fire Damage"]))
    assert urteil.before == "3.25.0"


DREI = """[[
Demo Relic
Iron Ring
Variant: Pre 1.0.0
Variant: Pre 2.6.0
Variant: Current
{variant:1,2}+10 to Strength
{variant:3}+20 to Strength
{variant:1}+5 to Dexterity
{variant:2,3}+8 to Dexterity
]]"""


def test_a_line_old_in_two_versions_names_the_newer() -> None:
    """+10 Strength war vor 1.0 und vor 2.6 so — das Dex passt zu 2.6 und
    heute. Also stammt das Ring aus der Zeit vor 2.6, nicht vor 1.0."""
    daten = UniqueVariants(parse(DREI))
    urteil = daten.judge(_unique("Demo Relic", ["+10 to Strength", "+8 to Dexterity"]))
    assert urteil.before == "2.6.0"


def test_all_old_lines_together_narrow_the_version() -> None:
    """+5 Dexterity gab es nur vor 1.0 — zusammen mit +10 Strength (vor 1.0
    und vor 2.6) bleibt nur die Fassung vor 1.0."""
    daten = UniqueVariants(parse(DREI))
    urteil = daten.judge(_unique("Demo Relic", ["+10 to Strength", "+5 to Dexterity"]))
    assert urteil.before == "1.0.0"
    assert len(urteil.lines) == 2


def test_what_is_not_a_known_unique_is_never_legacy(daten) -> None:
    assert daten.judge(_unique("Goldrim", ["+10 to Evasion Rating"])) is None
    assert daten.judge(_unique("Unknown Thing", ["+500 to maximum Life"])) is None
    rare = _unique("Kaom's Heart", ["+500 to maximum Life"])
    rare.frameType = 2
    assert daten.judge(rare) is None


def test_foulborn_uniques_are_left_alone(daten) -> None:
    """Mutierte Zeilen sind Absicht, keine alte Fassung."""
    assert daten.judge(_unique("Kaom's Heart", ["+500 to maximum Life"], mutated=True)) is None


def test_the_short_now_text() -> None:
    assert now_short("+(60-80) to maximum Life") == "now (60-80)"
    assert now_short("Adds (60-70) to (71-80) Physical Damage") == "now (60-70) / (71-80)"
    assert now_short("+1000 to maximum Life") == "now 1000"
    assert now_short(None) == "removed since"
    assert now_short("Has no Sockets") == "changed since"


# --- Download und Cache ---------------------------------------------------------------

def _transport(fehlt: str | None = None):
    def antwort(request: httpx.Request) -> httpx.Response:
        if fehlt and request.url.path.endswith(f"/{fehlt}.lua"):
            return httpx.Response(404)
        return httpx.Response(200, text=LUA if request.url.path.endswith("/body.lua")
                              else "return {\n}\n")
    return httpx.MockTransport(antwort)


def test_fetch_stores_and_load_reads_back() -> None:
    assert _echtes_fetch(httpx.Client(transport=_transport()))
    assert unique_variants.is_fresh()
    geladen = unique_variants.load()
    assert geladen is not None and len(geladen) == 2


def test_a_missing_file_keeps_the_old_state() -> None:
    assert _echtes_fetch(httpx.Client(transport=_transport()))
    vorher = (unique_variants._cache_dir() / unique_variants._FILE).read_text(encoding="utf-8")
    assert not _echtes_fetch(httpx.Client(transport=_transport(fehlt="ring")))
    assert (unique_variants._cache_dir() / unique_variants._FILE).read_text(
        encoding="utf-8") == vorher


def test_the_cache_lives_in_the_app_data_dir() -> None:
    from poe_view import config
    assert unique_variants._cache_dir().parent == config.APP_DATA_DIR


def test_an_old_cache_version_is_not_fresh() -> None:
    assert _echtes_fetch(httpx.Client(transport=_transport()))
    unique_variants._manifest_path().write_text(json.dumps({"version": 0, "fetched_at": 9e12}),
                                                encoding="utf-8")
    assert not unique_variants.is_fresh()


def test_without_cache_nothing_is_loaded() -> None:
    assert unique_variants.load() is None


# --- Anzeige und Suche ------------------------------------------------------------------

def test_the_detail_panel_names_the_version_and_todays_value(qapp, daten) -> None:
    from poe_view.ui.item_detail import ItemDetail
    item = _unique("Kaom's Heart", ["+500 to maximum Life", "30% increased Fire Damage"])
    panel = ItemDetail()
    panel.show_item(item, None, legacy=daten.judge(item))
    text = panel._props.text()
    assert "(legacy, before 3.25.0)" in text
    assert "(legacy, now 1000)" in text
    assert "(legacy, removed since)" in text


def test_without_judgement_no_legacy_mark(qapp) -> None:
    from poe_view.ui.item_detail import ItemDetail
    panel = ItemDetail()
    panel.show_item(_unique("Kaom's Heart", ["+500 to maximum Life"]), None)
    assert "legacy" not in panel._props.text()


def test_the_search_finds_legacy(qapp, daten) -> None:
    from poe_view.ui.main_window import MainWindow
    win = MainWindow()
    try:
        alt = _unique("Kaom's Heart", ["+500 to maximum Life"])
        neu = _unique("Kaom's Heart", ["+1000 to maximum Life"])
        win.table_model.set_items([alt, neu])
        assert "legacy" not in win.table_model.search_haystack_at(0)   # noch nicht geladen
        win._on_unique_variants_loaded(daten)
        assert win.table_model.search_haystack_at(0).endswith(" legacy")
        assert "legacy" not in win.table_model.search_haystack_at(1)
        win.table_model.set_items([neu, alt])                          # neu geladen: bleibt
        assert win.table_model.search_haystack_at(1).endswith(" legacy")
    finally:
        win.worker.stop()
        win.worker.wait(5000)


def test_the_main_window_passes_the_judgement_to_the_detail_panel(qapp, daten) -> None:
    from poe_view.ui.main_window import MainWindow
    win = MainWindow()
    try:
        win._on_unique_variants_loaded(daten)
        win._show_in_detail(_unique("Kaom's Heart", ["+500 to maximum Life"]))
        assert "(legacy, before 3.25.0)" in win.detail._props.text()
    finally:
        win.worker.stop()
        win.worker.wait(5000)
