"""Was die nächste Gem-Stufe bringt (``services/gem_knowledge.py``, §4.63)."""

from __future__ import annotations

import json

import httpx

from poe_view import config
from poe_view.services import gem_knowledge as gk

# tests/conftest.py stubbt gk.fetch() global weg (kein Netz aus der
# Testsuite); die Download-Tests hier brauchen die echte Funktion.
_real_fetch = gk.fetch


def _eintrag(name: str, stufen: dict, item_id: str = "Metadata/Items/Gems/SkillGemX",
             state: str = "released") -> dict:
    return {"display_name": name, "base_item": {"id": item_id, "release_state": state,
                                                "display_name": name},
            "per_level": stufen}


_FROSTBLINK = _eintrag("Frostblink", {
    "2": {"costs": {"Mana": 12}, "cooldown": 3000, "damage_effectiveness": 80,
          "required_level": 6, "stat_requirements": {"int": 20}, "experience": 1,
          "stat_text": {"dmg": "Deals 12 to 17 Cold Damage",
                        "dist": "2% increased maximum travel distance"}},
    "3": {"costs": {"Mana": 13}, "cooldown": 2950, "damage_effectiveness": 90,
          "required_level": 9, "stat_requirements": {"int": 27}, "experience": 2,
          "stat_text": {"dmg": "Deals 16 to 24 Cold Damage",
                        "dist": "4% increased maximum travel distance"}},
})


def _wissen(*eintraege: dict) -> gk.GemKnowledge:
    return gk.GemKnowledge(gk.slim({str(i): e for i, e in enumerate(eintraege)}))


# --- Aufbereitung --------------------------------------------------------- #

def test_slim_keeps_real_gems_and_drops_the_rest() -> None:
    roh = {
        "a": _FROSTBLINK,
        "b": {"display_name": "Granted Only", "per_level": {"1": {}}},          # kein Gem-Item
        "c": _eintrag("Unreleased", {"1": {}}, state="unreleased"),
        "d": _eintrag("Frostblink", {"1": {}}, item_id="Metadata/Items/Gems/SkillGemXRoyale"),
        # Nur als Royale-Fassung vorhanden (in RePoE: "Sweep", "Increased
        # Duration Support") — darf nicht als echtes Gem gelten.
        "f": _eintrag("Sweep", {"1": {}, "2": {}}, item_id="Metadata/Items/Gems/SkillGemSweepRoyale"),
        "e": _eintrag("Big", {str(n): {"required_level": n} for n in range(1, 41)}),
    }
    daten = gk.slim(roh)
    assert set(daten) == {"Frostblink", "Big"}
    assert set(daten["Frostblink"]) == {"2", "3"}           # nicht die Royale-Fassung
    assert "experience" not in daten["Frostblink"]["2"]     # nur gebrauchte Felder
    assert max(int(s) for s in daten["Big"]) == gk.MAX_LEVEL


def test_with_duplicate_names_the_entry_with_more_levels_wins() -> None:
    kurz = _eintrag("Leap Slam", {"1": {"required_level": 1}})
    lang = _eintrag("Leap Slam", {"1": {"required_level": 10}, "2": {"required_level": 11}})
    assert set(gk.slim({"x": lang, "y": kurz})["Leap Slam"]) == {"1", "2"}
    assert set(gk.slim({"x": kurz, "y": lang})["Leap Slam"]) == {"1", "2"}


# --- Unterschied zweier Stufen -------------------------------------------- #

def test_frostblink_two_to_three_reads_like_the_game() -> None:
    assert _wissen(_FROSTBLINK).next_step("Frostblink", 2) == [
        "Mana cost 12 → 13",
        "Cooldown 3.00 → 2.95 s",
        "Effectiveness of Added Damage 80% → 90%",
        "Deals 12–17 → 16–24 Cold Damage",
        "2% → 4% increased maximum travel distance",
        "Requires level 9, Int 27",
    ]


def test_unchanged_values_are_left_out() -> None:
    gleich = {"costs": {"Mana": 5}, "cooldown": 1000,
              "stat_text": {"s": "Base duration is 2 seconds"}}
    assert gk.step_lines(gleich, dict(gleich)) == []


def test_sign_and_percent_belong_to_the_value() -> None:
    assert gk.merge_line("+0.1 metres to radius", "+0.2 metres to radius") \
        == "+0.1 → +0.2 metres to radius"
    assert gk.merge_line("81% increased Cooldown", "82% increased Cooldown") \
        == "81% → 82% increased Cooldown"


def test_a_line_with_other_words_shows_the_new_line() -> None:
    assert gk.merge_line("+0.9 metres to radius", "+1 metre to radius") == "+1 metre to radius"


def test_a_sentence_wrapped_by_repoe_stays_whole() -> None:
    """Ruthless Support: RePoE bricht "…more Damage with" / "Ailments
    caused by Melee Hits" um. Getrennt verglichen fiel die zweite,
    unveränderte Hälfte weg — die Zeile endete mitten im Satz."""
    def text(n: int) -> dict:
        return {"stat_text": {"k": f"Ruthless Blows deal {n}% more Damage with\n"
                                   "Ailments caused by Melee Hits"}}
    assert gk.step_lines(text(76), text(77)) == [
        "Ruthless Blows deal 76% → 77% more Damage with Ailments caused by Melee Hits"]


def test_two_stats_under_one_key_stay_separate() -> None:
    """Steelskin: zwei Werte unter einem Schlüssel, nur einer ändert sich."""
    def text(n: int) -> dict:
        return {"stat_text": {"k": "70% of Damage from Hits is taken from the Buff\n"
                                   f"Buff can take {n} Damage"}}
    assert gk.step_lines(text(66), text(86)) == ["Buff can take 66 → 86 Damage"]


def test_a_new_value_is_marked_new() -> None:
    assert gk.step_lines({"stat_text": {}}, {"stat_text": {"k": "Maximum 2 Raised Spectres"}}) \
        == ["New: Maximum 2 Raised Spectres"]


def test_reservation_multiplier_uses_and_attack_damage() -> None:
    jetzt = {"reservations": {"mana_flat": 40}, "cost_multiplier": 219, "stored_uses": 1,
             "damage_multiplier": 5620, "costs": {"ManaPerMinute": 100}}
    danach = {"reservations": {"mana_flat": 51}, "cost_multiplier": 218, "stored_uses": 2,
              "damage_multiplier": 6340, "costs": {"ManaPerMinute": 110}}
    assert gk.step_lines(jetzt, danach) == [
        "Mana per minute 100 → 110",
        "Reserves 40 → 51 Mana",
        "Cost & Reservation Multiplier 219% → 218%",
        "Uses 1 → 2",
        "Attack Damage 56.2% → 63.4% of base",
    ]


def test_no_step_without_data_for_both_levels() -> None:
    wissen = _wissen(_FROSTBLINK)
    assert wissen.next_step("Frostblink", 3) is None      # keine Stufe 4
    assert wissen.next_step("Unknown Gem", 2) is None
    assert wissen.required_level("Frostblink", 3) == 9


# --- Download und Speicher ------------------------------------------------- #

def _client(antwort: httpx.Response) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda request: antwort))


def test_fetch_stores_the_slim_data_and_load_reads_it(monkeypatch) -> None:
    monkeypatch.setattr(gk, "fetch", _real_fetch)
    assert gk.load() is None and not gk.is_fresh()
    assert gk.fetch(_client(httpx.Response(200, json={"a": _FROSTBLINK}))) is True
    assert gk.is_fresh()
    assert gk._cache_dir().parent == config.APP_DATA_DIR        # umgebogen, nicht echt
    wissen = gk.load()
    assert wissen is not None and len(wissen) == 1
    assert wissen.next_step("Frostblink", 2)[0] == "Mana cost 12 → 13"


def test_a_failed_download_keeps_the_old_data(monkeypatch) -> None:
    monkeypatch.setattr(gk, "fetch", _real_fetch)
    assert gk.fetch(_client(httpx.Response(200, json={"a": _FROSTBLINK}))) is True
    assert gk.fetch(_client(httpx.Response(503))) is False
    assert gk.fetch(_client(httpx.Response(200, json={}))) is False      # leer: nichts ersetzen
    assert len(gk.load()) == 1


def test_an_old_format_is_not_fresh(monkeypatch) -> None:
    monkeypatch.setattr(gk, "fetch", _real_fetch)
    gk.fetch(_client(httpx.Response(200, json={"a": _FROSTBLINK})))
    gk._manifest_path().write_text(json.dumps({"version": gk.CACHE_VERSION - 1,
                                               "fetched_at": 9e12}), encoding="utf-8")
    assert not gk.is_fresh()
