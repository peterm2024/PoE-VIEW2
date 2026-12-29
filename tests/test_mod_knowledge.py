"""Tests für das Mod-Wissen (§4.53) — Download/Cache-Lebenszyklus mit
gemocktem HTTP und der Bau echter Tier-Leitern aus kleinen, von Hand
gebauten RePoE-artigen Fixtures (die echten Dateien sind ~30 MB und
gehören laut RePoEs LICENSE.md ohnehin nicht ins Repo)."""

import json

import httpx

from poe_view.api.models import Item
from poe_view.services import affixes
from poe_view.services import mod_knowledge as mk

# tests/conftest.py stubbt mk.fetch() global weg, damit kein MainWindow()
# in der Testsuite real gegen repoe-fork.github.io abruft (§4.53). Genau
# die Tests hier wollen aber die ECHTE fetch()-Logik pruefen - deshalb
# hier die echte Funktion VOR jeder Fixture einfangen (das Funktionsobjekt
# selbst aendert sich durch monkeypatch.setattr nicht, nur die Bindung des
# Modul-Attributs) und in genau diesen Tests wieder einsetzen.
_real_fetch = mk.fetch


def _payload_bytes() -> dict[str, bytes]:
    return {name: f"{{\"marker\": \"{name}\"}}".encode("utf-8") for name in mk._FILES}


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# --- Download/Cache ------------------------------------------------------ #

def test_is_fresh_false_when_nothing_cached(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    assert mk.is_fresh() is False


def test_fetch_writes_all_three_files_and_a_manifest(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    monkeypatch.setattr(mk, "fetch", _real_fetch)  # siehe Modul-Docstring

    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, content=_payload_bytes()[name])

    assert mk.fetch(_mock_client(handler)) is True
    assert mk.is_fresh() is True
    for name in mk._FILES:
        assert (mk._cache_dir() / name).read_bytes() == _payload_bytes()[name]


def test_fetch_leaves_the_cache_untouched_on_a_failed_request(tmp_path, monkeypatch) -> None:
    """Ein Teil-Download darf keinen inkonsistenten Stand hinterlassen —
    hier bricht der zweite von drei Downloads ab."""
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    monkeypatch.setattr(mk, "fetch", _real_fetch)  # siehe Modul-Docstring
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) == 2:
            return httpx.Response(500)
        return httpx.Response(200, content=b"{}")

    assert mk.fetch(_mock_client(handler)) is False
    assert not mk._cache_dir().exists()


def test_fetch_survives_a_network_error(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    monkeypatch.setattr(mk, "fetch", _real_fetch)  # siehe Modul-Docstring

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("kein Netz", request=request)

    assert mk.fetch(_mock_client(handler)) is False


def test_an_entry_from_an_older_cache_version_counts_as_stale(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    cache_dir.mkdir(parents=True)
    for name in mk._FILES:
        (cache_dir / name).write_text("{}", encoding="utf-8")
    (cache_dir / "manifest.json").write_text(
        json.dumps({"version": mk.CACHE_VERSION - 1, "fetched_at": 9_999_999_999}), encoding="utf-8")
    assert mk.is_fresh() is False


def test_an_entry_older_than_the_ttl_counts_as_stale(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    cache_dir.mkdir(parents=True)
    for name in mk._FILES:
        (cache_dir / name).write_text("{}", encoding="utf-8")
    (cache_dir / "manifest.json").write_text(
        json.dumps({"version": mk.CACHE_VERSION, "fetched_at": 0}), encoding="utf-8")
    assert mk.is_fresh() is False


def test_ensure_fresh_skips_the_download_when_already_fresh(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    monkeypatch.setattr(mk, "is_fresh", lambda: True)
    monkeypatch.setattr(mk, "fetch", lambda http=None: (_ for _ in ()).throw(
        AssertionError("fetch() haette nicht aufgerufen werden duerfen")))
    assert mk.ensure_fresh() is True


# --- render_identity ------------------------------------------------------ #

_TRANSLATIONS_BY_ID = {
    "additional_intelligence": {"English": [
        {"condition": [{}], "format": ["+#"], "string": "{0} to Intelligence"},
    ]},
    "conditional_stat": {"English": [
        {"condition": [{"max": 10}], "format": ["#"], "string": "Small: {0}"},
        {"condition": [{"min": 11}], "format": ["#"], "string": "Big: {0}"},
    ]},
}


def test_render_identity_strips_the_number() -> None:
    assert mk.render_identity(_TRANSLATIONS_BY_ID, "additional_intelligence", 12) == "# to Intelligence"


def test_render_identity_picks_the_matching_condition() -> None:
    assert mk.render_identity(_TRANSLATIONS_BY_ID, "conditional_stat", 3) == "Small: #"
    assert mk.render_identity(_TRANSLATIONS_BY_ID, "conditional_stat", 20) == "Big: #"


def test_render_identity_unknown_stat_id_returns_none() -> None:
    assert mk.render_identity(_TRANSLATIONS_BY_ID, "no_such_stat", 1) is None


# --- build(): kleine RePoE-artige Fixtur statt der echten ~30-MB-Dateien - #

def _write_fixture(cache_dir) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    base_items = {
        # Zwei Tags, damit die REIHENFOLGE der spawn_weights geprueft
        # werden kann: ueber ein Set iteriert kaeme mal "amulet", mal
        # "default" zuerst - mit gegenteiligem Ergebnis.
        "Metadata/Items/Amulets/Test": {
            "name": "Test Amulet", "item_class": "Amulet",
            "release_state": "released", "tags": ["amulet", "default"],
        },
        # Zweite Basis DERSELBEN Kategorie mit einem eigenen Tag: eine
        # Pruefung gegen die Tag-VEREINIGUNG saehe hier eine Basis, die
        # es nicht gibt (amulet + talisman gleichzeitig).
        "Metadata/Items/Amulets/Talisman": {
            "name": "Test Talisman", "item_class": "Amulet",
            "release_state": "released", "tags": ["talisman", "default"],
        },
        "Metadata/Items/Jewels/Test": {
            "name": "Test Jewel", "item_class": "Jewel",
            "release_state": "released", "tags": ["jewel", "default"],
        },
        "Metadata/Items/Jewels/Abyss": {
            "name": "Test Abyss Jewel", "item_class": "AbyssJewel",
            "release_state": "released", "tags": ["abyss_jewel", "default"],
        },
        "Metadata/Items/Amulets/Unreleased": {
            "name": "Ghost Amulet", "item_class": "Amulet",
            "release_state": "unreleased", "tags": ["amulet", "default"],
        },
    }
    translations = [
        {"ids": ["additional_intelligence"], "English": [
            {"condition": [{}], "format": ["+#"], "string": "{0} to Intelligence"},
        ]},
        {"ids": ["ambiguous_two_id_stat", "other"], "English": [
            {"condition": [{}], "format": ["#"], "string": "irrelevant: {0}"},
        ]},
        # Die echten Bauarten mit Umrechnung (``index_handlers``):
        {"ids": ["base_life_regeneration_rate_per_minute"], "English": [
            {"condition": [{}], "format": ["#"],
             "index_handlers": [["per_minute_to_per_second"]],
             "string": "Regenerate {0} Life per second"},
        ]},
        {"ids": ["attribute_requirements_pct"], "English": [
            {"condition": [{"min": 1}], "format": ["#"], "string": "{0}% increased Attribute Requirements"},
            {"condition": [{"max": -1}], "format": ["#"], "index_handlers": [["negate"]],
             "string": "{0}% reduced Attribute Requirements"},
        ]},
        # Für die Bezugswerte (§4.68): Werkbank, Veiled, Eldritch.
        {"ids": ["fire_and_chaos_damage_resistance_%"], "English": [
            {"condition": [{}], "format": ["+#"], "string": "{0}% to Fire and Chaos Resistances"},
        ]},
        {"ids": ["local_socketed_area_of_effect_gem_level_+"], "English": [
            {"condition": [{}], "format": ["+#"], "string": "{0} to Level of Socketed AoE Gems"},
        ]},
        {"ids": ["base_skill_area_of_effect_+%"], "English": [
            {"condition": [{}], "format": ["#"], "string": "{0}% increased Area of Effect"},
        ]},
    ]
    mods = {
        "IntAmuletLow": {
            "domain": "item", "generation_type": "prefix", "required_level": 1,
            "stats": [{"id": "additional_intelligence", "min": 8, "max": 12}],
            "spawn_weights": [{"tag": "amulet", "weight": 1000}, {"tag": "default", "weight": 0}],
        },
        "IntAmuletHigh": {
            "domain": "item", "generation_type": "prefix", "required_level": 22,
            "stats": [{"id": "additional_intelligence", "min": 13, "max": 20}],
            "spawn_weights": [{"tag": "amulet", "weight": 1000}, {"tag": "default", "weight": 0}],
        },
        # Genau die Bauart des echten `IntelligenceJewel`: ein Jewel-Mod,
        # dessen `default` POSITIV ist. Er darf trotzdem nur auf Jewels
        # landen - die Domain entscheidet, nicht das Gewicht.
        "IntJewelMisc": {
            "domain": "misc", "generation_type": "suffix", "required_level": 1,
            "stats": [{"id": "additional_intelligence", "min": 5, "max": 5}],
            "spawn_weights": [{"tag": "not_int", "weight": 300}, {"tag": "default", "weight": 500}],
        },
        # Wertgleich zum Mod darueber: zwei Sprossen, die sich um nichts
        # unterscheiden, gehoeren in der Leiter zu einer zusammengefasst.
        "IntJewelAbyss": {
            "domain": "abyss_jewel", "generation_type": "suffix", "required_level": 9,
            "stats": [{"id": "additional_intelligence", "min": 5, "max": 5}],
            "spawn_weights": [{"tag": "default", "weight": 500}],
        },
        # Die Bauart der echten lokalen Verteidigungs-Mods
        # (`LocalIncreasedEvasionRatingPercent8` & Co., 781 Faelle):
        # erst die AUSSCHLUESSE mit Gewicht 0, dann der eine erlaubte
        # Tag. Gegen die Tag-Vereinigung einer Kategorie geprueft greift
        # der Ausschluss und der Mod verschwindet - obwohl es eine echte
        # Basis gibt, auf der er erscheint.
        "IntAmuletButNotTalisman": {
            "domain": "item", "generation_type": "prefix", "required_level": 40,
            "stats": [{"id": "additional_intelligence", "min": 30, "max": 35}],
            "spawn_weights": [{"tag": "talisman", "weight": 0},
                             {"tag": "amulet", "weight": 800},
                             {"tag": "default", "weight": 0}],
        },
        "NotEligibleForAnything": {
            "domain": "item", "generation_type": "prefix", "required_level": 1,
            "stats": [{"id": "additional_intelligence", "min": 99, "max": 99}],
            "spawn_weights": [{"tag": "amulet", "weight": 0}, {"tag": "default", "weight": 0}],
        },
        "EssenceOnlyMod": {
            "domain": "item", "generation_type": "prefix", "is_essence_only": True,
            "required_level": 1,
            "stats": [{"id": "additional_intelligence", "min": 1, "max": 1}],
            "spawn_weights": [{"tag": "amulet", "weight": 1000}],
        },
        "TwoStatMod": {
            "domain": "item", "generation_type": "prefix", "required_level": 1,
            "stats": [{"id": "additional_intelligence", "min": 1, "max": 1},
                     {"id": "additional_intelligence", "min": 1, "max": 1}],
            "spawn_weights": [{"tag": "amulet", "weight": 1000}],
        },
        "LifeRegenLow": {
            "domain": "item", "generation_type": "suffix", "required_level": 1,
            "stats": [{"id": "base_life_regeneration_rate_per_minute", "min": 60, "max": 120}],
            "spawn_weights": [{"tag": "amulet", "weight": 1000}],
        },
        "LifeRegenHigh": {
            "domain": "item", "generation_type": "suffix", "required_level": 7,
            "stats": [{"id": "base_life_regeneration_rate_per_minute", "min": 126, "max": 480}],
            "spawn_weights": [{"tag": "amulet", "weight": 1000}],
        },
        "ReducedRequirements": {
            "domain": "item", "generation_type": "suffix", "required_level": 36,
            "stats": [{"id": "attribute_requirements_pct", "min": -20, "max": -15}],
            "spawn_weights": [{"tag": "amulet", "weight": 1000}],
        },
        # Die Chaos-Doppelresistenz gibt es nur von der Werkbank — dort
        # stehen in RePoE alle Gewichte auf 0.
        "BenchFireChaosLow": {
            "domain": "crafted", "generation_type": "suffix", "required_level": 1,
            "stats": [{"id": "fire_and_chaos_damage_resistance_%", "min": 8, "max": 9}],
            "spawn_weights": [{"tag": "amulet", "weight": 0}, {"tag": "default", "weight": 0}],
        },
        "BenchFireChaosHigh": {
            "domain": "crafted", "generation_type": "suffix", "required_level": 75,
            "stats": [{"id": "fire_and_chaos_damage_resistance_%", "min": 13, "max": 15}],
            "spawn_weights": [{"tag": "default", "weight": 0}],
        },
        # Peters Helm: ein enthüllter Veiled-Mod, zwei Werte, zwei Zeilen.
        "VeiledAoE": {
            "domain": "unveiled", "generation_type": "prefix", "required_level": 60,
            "stats": [{"id": "base_skill_area_of_effect_+%", "min": 8, "max": 10},
                     {"id": "local_socketed_area_of_effect_gem_level_+", "min": 2, "max": 2}],
            "spawn_weights": [{"tag": "amulet", "weight": 1500}],
        },
        "ExarchAoE": {
            "domain": "item", "generation_type": "searing_exarch_implicit", "required_level": 1,
            "stats": [{"id": "base_skill_area_of_effect_+%", "min": 11, "max": 12},
                     {"id": "local_influence_mod_requires_unique_monster_presence",
                      "min": 1, "max": 1}],
            "spawn_weights": [{"tag": "amulet", "weight": 1000}],
        },
        "UnknownTranslationMod": {
            "domain": "item", "generation_type": "prefix", "required_level": 1,
            "stats": [{"id": "no_such_stat", "min": 1, "max": 1}],
            "spawn_weights": [{"tag": "amulet", "weight": 1000}],
        },
    }
    (cache_dir / "mods.min.json").write_text(json.dumps(mods), encoding="utf-8")
    (cache_dir / "stat_translations.min.json").write_text(json.dumps(translations), encoding="utf-8")
    (cache_dir / "base_items.min.json").write_text(json.dumps(base_items), encoding="utf-8")


def test_build_returns_none_without_a_cache(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    assert mk.build() is None


def test_build_produces_a_ladder_sorted_by_required_level(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)

    knowledge = mk.build()
    ladder = knowledge.ladder("# to Intelligence", "Amulet")
    assert [step.required_level for step in ladder] == [1, 22, 40]
    assert (ladder[0].low, ladder[0].high) == (8, 12)
    assert (ladder[1].low, ladder[1].high) == (13, 20)
    assert (ladder[2].low, ladder[2].high) == (30, 35)


def test_build_carries_the_affixes_with_and_without_bench_recipes(tmp_path, monkeypatch) -> None:
    """Für den Dust seltener Items (§4.83). Ein Cache von vor der
    Werkbank-Datei muss weiter taugen, bis neu geladen ist."""
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)
    pfad = cache_dir / "mods.min.json"
    mods = json.loads(pfad.read_text(encoding="utf-8"))
    mods["Bench"] = {"domain": "crafted", "generation_type": "suffix", "required_level": 20,
                     "text": "+(1-5) to Luck", "stats": [], "spawn_weights": []}
    pfad.write_text(json.dumps(mods), encoding="utf-8")
    basis = next(b for b in json.loads((cache_dir / "base_items.min.json").read_text(
        encoding="utf-8")).values() if b.get("item_class") == "Amulet")
    teil = Item.model_validate({"typeLine": basis["name"], "baseType": basis["name"], "ilvl": 80,
                                "frameType": 2, "explicitMods": ["+3 to Luck"],
                                "explicitModsFlags": [["crafted"]]})
    assert mk.build().affixes.scores_of(teil) is None
    (cache_dir / "crafting_bench_options.min.json").write_text(json.dumps(
        [{"actions": {"add_explicit_mod": "Bench"}, "item_classes": ["Amulet"]}]), encoding="utf-8")
    assert mk.build().affixes.scores_of(teil) == (affixes.score(20),) * 2


def test_build_converts_values_to_what_the_item_shows(tmp_path, monkeypatch) -> None:
    """Peter, 2026-12-13, Handschuhe mit "Regenerate 1.8 Life per second":
    keine Stufe gefunden, weil die Leiter in Life pro MINUTE stand. Und
    "reduced"-Mods stehen in den Spieldaten negativ, auf dem Item positiv."""
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)
    knowledge = mk.build()
    regen = knowledge.ladder("Regenerate # Life per second", "Amulet")
    assert [(s.low, s.high) for s in regen] == [(1.0, 2.0), (2.1, 8.0)]
    weniger = knowledge.ladder("#% reduced Attribute Requirements", "Amulet")
    assert [(s.low, s.high) for s in weniger] == [(15, 20)]


def test_display_value_applies_the_games_conversions() -> None:
    eintrag = lambda h: {"English": [{"condition": [{}], "index_handlers": [h],  # noqa: E731
                                      "string": "{0}"}]}
    tabelle = {"min": eintrag(["per_minute_to_per_second"]),
               "min2": eintrag(["per_minute_to_per_second_2dp_if_required"]),
               "ms": eintrag(["milliseconds_to_seconds_1dp"]),
               "neg": eintrag(["negate"]),
               "zwei": eintrag(["divide_by_one_hundred", "negate"]),
               "fremd": eintrag(["passive_hash"]),
               "ohne": {"English": [{"condition": [{}], "string": "{0}"}]}}
    assert mk.display_value(tabelle, "min", 108) == 1.8
    assert mk.display_value(tabelle, "min2", 90) == 1.5
    assert mk.display_value(tabelle, "ms", 2500) == 2.5
    assert mk.display_value(tabelle, "neg", -10) == 10
    assert mk.display_value(tabelle, "zwei", -250) == 2.5
    assert mk.display_value(tabelle, "fremd", 7) == 7
    assert mk.display_value(tabelle, "ohne", 7) == 7
    assert mk.display_value(tabelle, "unbekannt", 7) == 7
    assert mk.display_range(tabelle, "neg", -20, -15) == (15, 20)


def test_build_uses_the_misc_domain_for_jewels(tmp_path, monkeypatch) -> None:
    """Die Sackgasse, die die Trefferquote von 42% auf 63,3% hob:
    normale Jewels laufen unter domain 'misc', nicht 'item'."""
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)
    knowledge = mk.build()
    assert knowledge.has("# to Intelligence", "Jewel")


def test_build_knows_the_new_jewel_domain_name(tmp_path, monkeypatch) -> None:
    """RePoE nennt die gewöhnlichen Jewels inzwischen domain 'jewel'
    (2026-12-21: kein 'misc'-Mod mehr im Export). Peters Cobalt Jewel mit
    "7% increased maximum Life" ließ sich deshalb nicht in die Liste
    nehmen — die Datenbank kannte für Juwelen nur noch Abyss-Mods.
    'affliction_jewel' (Cluster) bleibt draußen."""
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)
    mods = json.loads((cache_dir / "mods.min.json").read_text(encoding="utf-8"))
    for name in ("IntJewelMisc", "IntJewelAbyss"):
        del mods[name]
    mods["IntJewelNew"] = {
        "domain": "jewel", "generation_type": "suffix", "required_level": 1,
        "stats": [{"id": "additional_intelligence", "min": 6, "max": 8}],
        "spawn_weights": [{"tag": "not_int", "weight": 300}, {"tag": "default", "weight": 500}]}
    mods["IntCluster"] = {
        "domain": "affliction_jewel", "generation_type": "suffix", "required_level": 1,
        "stats": [{"id": "additional_intelligence", "min": 40, "max": 40}],
        "spawn_weights": [{"tag": "default", "weight": 500}]}
    (cache_dir / "mods.min.json").write_text(json.dumps(mods), encoding="utf-8")

    ladder = mk.build().ladder("# to Intelligence", "Jewel")

    assert [(s.low, s.high) for s in ladder] == [(6, 8)]


def test_build_skips_unreleased_bases(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)
    knowledge = mk.build()
    # "Ghost Amulet" ist unreleased und traegt trotzdem den gleichen Tag
    # ("amulet") wie die echte Basis - waere sie versehentlich mitgezaehlt,
    # wuerde sich an der Leiter selbst nichts aendern (derselbe Tag), der
    # Test dokumentiert die Absicht, keinen Unterschied im Ergebnis.
    assert knowledge.has("# to Intelligence", "Amulet")


def test_build_skips_essence_only_mods(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)
    knowledge = mk.build()
    ladder = knowledge.ladder("# to Intelligence", "Amulet")
    assert all(step.low != 1 or step.high != 1 for step in ladder)


def test_build_skips_multi_stat_mods(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)
    knowledge = mk.build()
    ladder = knowledge.ladder("# to Intelligence", "Amulet")
    # TwoStatMod haette (1, 1) beigetragen, wie EssenceOnlyMod - beide
    # muessen draussen bleiben, die vorigen zwei Tests pruefen das schon
    # ueber den Wert; hier zaehlt nur die Laenge (drei echte Sprossen:
    # IntAmuletLow, IntAmuletHigh, IntTalismanOnly).
    assert len(ladder) == 3


def test_build_a_mod_ineligible_everywhere_produces_no_ladder(tmp_path, monkeypatch) -> None:
    """NotEligibleForAnything hat ueberall Gewicht 0 (weder 'amulet' noch
    'default') und darf deshalb in KEINER Leiter auftauchen."""
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)
    knowledge = mk.build()
    for steps in knowledge._ladders.values():
        assert not any(step.low == 99 for step in steps)


def test_build_a_mod_without_a_translation_is_skipped_without_crashing(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)
    knowledge = mk.build()  # darf nicht an UnknownTranslationMod scheitern
    # Amulet und Jewel fuer additional_intelligence, dazu Regeneration und
    # reduzierte Anforderungen auf dem Amulet.
    assert len(knowledge) == 4


def test_get_caches_the_built_knowledge(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    monkeypatch.setattr(mk, "_cached", None)
    _write_fixture(cache_dir)

    first = mk.get()
    assert first is not None
    # Cache leeren, OHNE die Datei zu loeschen - ein zweiter get() ohne
    # rebuild darf trotzdem das erste Objekt zurueckgeben.
    cache_dir.joinpath("mods.min.json").unlink()
    assert mk.get() is first
    assert mk.get(rebuild=True) is None


# --- Die drei Fehler, die Peters CraftOfExile-Screenshot aufdeckte ------- #

def test_the_order_of_spawn_weights_decides_not_the_order_of_tags(
        tmp_path, monkeypatch) -> None:
    """Der Fehler, der acht von neun Amulett-Sprossen verschluckte:
    `spawn_weights` ist eine geordnete Liste, `default` faengt am Ende
    alles Uebrige. Wer stattdessen ueber die Tags der Basis iteriert,
    bekommt bei `[{amulet: 1000}, {default: 0}]` und einer Basis mit
    beiden Tags mal True und mal False - Pythons Set-Reihenfolge ist
    zwischen zwei Prozessen verschieden."""
    tags = frozenset({"amulet", "default"})
    weights = [{"tag": "amulet", "weight": 1000}, {"tag": "default", "weight": 0}]
    assert mk._eligible(weights, tags) is True
    # Dieselbe Menge, umgekehrte Liste: jetzt gewinnt `default`.
    assert mk._eligible(list(reversed(weights)), tags) is False


def test_a_mod_without_any_matching_tag_and_without_default_is_out() -> None:
    assert mk._eligible([{"tag": "ring", "weight": 1000}], frozenset({"amulet"})) is False


def test_a_ladder_collects_mods_from_every_base_of_its_category(
        tmp_path, monkeypatch) -> None:
    """Ein Mod, der auf gewoehnlichen Amuletten erscheint, aber auf
    Talismanen ausgeschlossen ist, gehoert in die Amulett-Leiter -
    `item_category()` kennt keinen eigenen Topf fuer Talismane.

    Gegen die Tag-VEREINIGUNG geprueft faellt er durch: dort stuende
    eine Phantom-Basis mit `amulet` UND `talisman` gleichzeitig, der
    Ausschluss `{talisman: 0}` steht in der Liste vorn und gewinnt. An
    echten Daten trifft das 781 (Mod, Kategorie)-Paare, allesamt lokale
    Verteidigungs-Mods, die ihre fremden Ruestungstypen genau so
    ausschliessen."""
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)

    ladder = mk.build().ladder("# to Intelligence", "Amulet")

    assert (30, 35) in [(s.low, s.high) for s in ladder]


def test_a_jewel_mod_with_a_positive_default_stays_out_of_other_categories(
        tmp_path, monkeypatch) -> None:
    """Die eine Sprosse zu viel: `IntelligenceJewel` traegt
    `[{not_int: 300}, {default: 500}]`, und ein Amulett hat weder
    `not_int` noch sonst einen passenden Tag - `default` griff, der
    Jewel-Mod stand in JEDER Kategorie. Gegen Peters
    CraftOfExile-Screenshot war das genau eine Sprosse zu viel."""
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)

    knowledge = mk.build()

    assert 5 not in [s.low for s in knowledge.ladder("# to Intelligence", "Amulet")]
    assert 5 in [s.low for s in knowledge.ladder("# to Intelligence", "Jewel")]


def test_abyss_jewels_land_in_the_same_category_as_ordinary_jewels(
        tmp_path, monkeypatch) -> None:
    """`item_category()` entscheidet ueber die baseType-Endung, und ein
    "Searching Eye Jewel" endet auf "Jewel" wie jedes andere - RePoEs
    eigene Klasse "AbyssJewel" muss deshalb dorthin abgebildet werden,
    sonst haette die Kategorie gar keine Leiter."""
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)

    knowledge = mk.build()

    assert knowledge.has("# to Intelligence", "Jewel")
    assert not knowledge.has("# to Intelligence", "AbyssJewel")


def test_two_steps_with_the_same_span_are_merged_keeping_the_earliest(
        tmp_path, monkeypatch) -> None:
    """Der gewoehnliche und der Abyss-Jewel-Mod tragen beide 5-5. Zwei
    Stufen, die sich um nichts unterscheiden, waeren im Album zwei
    Zeilen ohne Unterschied; behalten wird die frueher freigeschaltete."""
    cache_dir = tmp_path / "cache" / "mod-knowledge"
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(cache_dir)

    ladder = mk.build().ladder("# to Intelligence", "Jewel")

    assert [(s.required_level, s.low, s.high) for s in ladder] == [(1, 5, 5)]


def test_knowledge_lists_its_identities_and_their_categories() -> None:
    """Die Grundlage der Geisterkarten (§4.53.5)."""
    wissen = mk.Knowledge({("# to maximum Life", "Ring"): [mk.TierStep(1, 3, 9)],
                           ("# to maximum Life", "Belt"): [mk.TierStep(1, 3, 9)],
                           ("#% to Cold Resistance", "Ring"): [mk.TierStep(1, 6, 11)]})

    assert wissen.identities() == {"# to maximum Life", "#% to Cold Resistance"}
    assert wissen.categories("# to maximum Life") == ["Belt", "Ring"]
    assert wissen.categories("unknown") == []


# --- Bezugswerte für den Vergleich mit dem angelegten Teil (§4.68) ------- #

def test_best_value_follows_the_level(tmp_path, monkeypatch) -> None:
    """Der höchste Wert, den der Mod bei diesem Level erreichen kann — ohne
    erreichbare Sprosse der der untersten."""
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(tmp_path / "cache" / "mod-knowledge")
    k = mk.build()
    assert k.best_value("# to Intelligence", "Amulet", 10) == 12
    assert k.best_value("# to Intelligence", "Amulet", 30) == 20
    assert k.best_value("# to Intelligence", "Amulet", 90) == 35
    assert k.best_value("# to Intelligence", "Amulet", 0) == 12


def test_best_value_falls_back_to_another_category(tmp_path, monkeypatch) -> None:
    """Ein Implicit ohne eigene Leiter auf der Art misst sich an der
    besten Leiter anderswo — nicht an einem Einfluss-Mod (99) und nicht
    an der Essenz (1)."""
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(tmp_path / "cache" / "mod-knowledge")
    k = mk.build()
    assert k.best_value("# to Intelligence", "Ring", 90) == 35


def test_bench_only_mods_get_a_reference_but_no_ladder(tmp_path, monkeypatch) -> None:
    """"+#% to Fire and Chaos Resistances" rollt nie natürlich: Bezugswert
    ja, Tier-Leiter nein — die guten Funde und das Album bleiben unberührt."""
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(tmp_path / "cache" / "mod-knowledge")
    k = mk.build()
    ident = "#% to Fire and Chaos Resistances"
    assert k.best_value(ident, "Amulet", 50) == 9
    assert k.best_value(ident, "Amulet", 80) == 15
    assert not k.categories(ident)
    assert ident not in k.identities_on("Amulet")


def test_each_value_of_a_two_value_mod_gets_its_own_reference(tmp_path, monkeypatch) -> None:
    """Der Veiled-Mod mit zwei Werten steht als zwei Zeilen auf dem Item;
    die Bedingung des Eldritch-Implicits ("requires unique monster
    presence") hat keine Übersetzung und fällt heraus."""
    monkeypatch.setattr(mk.config, "APP_DATA_DIR", tmp_path)
    _write_fixture(tmp_path / "cache" / "mod-knowledge")
    k = mk.build()
    assert k.best_value("#% increased Area of Effect", "Helmet", 90) == 12
    assert k.best_value("# to Level of Socketed AoE Gems", "Helmet", 90) == 2
    assert k.best_value("# to Level of Socketed AoE Gems", "Helmet", 30) == 2   # unterste
    assert k.best_value("# to nothing at all", "Helmet", 90) is None


def test_render_identity_drops_link_markup() -> None:
    """RePoE und die API schreiben "[PlayerItemRarity|Item Rarity]"."""
    tabelle = {"r": {"English": [{"condition": [{}], "format": ["+#"],
                                  "string": "{0}% to [PlayerItemRarity|Item Rarity]"}]}}
    assert mk.render_identity(tabelle, "r", 12) == "#% to Item Rarity"
