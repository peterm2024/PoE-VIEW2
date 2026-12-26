"""Gute Funde im Inventar (ARCHITEKTUR §4.66).

Peter, 2026-12-13: "... besondere Items mit guten oder gewünschten/
gesuchten Werten im Inventar hervorheben und bei einem besonders gutem
Item sogar einen Ton (einen tiefen Orgel-Bass, was richtig mächtiges)
abspielen." Stufe 1: aus Mod-Tiers und Links, mit Charakter- und
Item-Level. Stufe 2 (§4.67): nach der Wunschliste des Charakters."""

from __future__ import annotations

import wave

from poe_view.api.models import Item, ItemProperty, Socket
from poe_view.services import good_finds
from poe_view.services.find_wishes import ESSENTIAL, NICE, Wishes
from poe_view.services.good_finds import GOOD, GREAT, NOTHING, evaluate, rank_for_item_level
from poe_view.services.mod_knowledge import Knowledge, TierStep
from poe_view.ui import good_find_sound

LIFE = [TierStep(1, 3, 9), TierStep(11, 10, 19), TierStep(18, 20, 29), TierStep(30, 30, 39),
        TierStep(44, 40, 49), TierStep(54, 50, 59), TierStep(64, 60, 69), TierStep(73, 70, 79)]
FIRE = [TierStep(1, 6, 11), TierStep(12, 12, 17), TierStep(24, 18, 23), TierStep(36, 24, 29),
        TierStep(48, 30, 35), TierStep(60, 36, 41), TierStep(72, 42, 45)]
CHAOS = [TierStep(16, 5, 10), TierStep(30, 11, 15), TierStep(44, 16, 20), TierStep(56, 21, 25),
         TierStep(68, 26, 30)]
SPEED = [TierStep(1, 10, 14), TierStep(15, 15, 19), TierStep(30, 20, 24), TierStep(40, 25, 29),
         TierStep(55, 30, 32)]
LEITERN = {}
for kat in ("Body Armour", "Boots", "Ring"):
    LEITERN[("# to maximum Life", kat)] = LIFE
    LEITERN[("#% to Fire Resistance", kat)] = FIRE
    LEITERN[("#% to Cold Resistance", kat)] = FIRE
    LEITERN[("#% to Chaos Resistance", kat)] = CHAOS
LEITERN[("#% increased Movement Speed", "Boots")] = SPEED
# Auch für Ringe, damit die Beschränkung auf Boots wirklich etwas prüft
# (Gegenprobe: ohne diese Leiter war sie gar nicht zu verfehlen).
LEITERN[("#% increased Movement Speed", "Ring")] = SPEED
LEITERN[("#% to Fire and Cold Resistances", "Ring")] = FIRE
for kat in ("Helmet", "Sceptre", "Bow"):
    LEITERN[("# to maximum Life", kat)] = LIFE
    LEITERN[("#% to Fire Resistance", kat)] = FIRE
    LEITERN[("#% to Cold Resistance", kat)] = FIRE
WISSEN = Knowledge(LEITERN)


def _item(mods: list[str], base: str = "Iron Ring", ilvl: int = 50, req: int = 40,
          frame: int = 2, links: int = 0, identified: bool = True,
          inventory: str = "MainInventory") -> Item:
    return Item(id=f"id-{base}-{len(mods)}-{links}", typeLine=base, baseType=base,
                frameType=frame, ilvl=ilvl, identified=identified, inventoryId=inventory,
                explicitMods=mods,
                requirements=[ItemProperty(name="Level", values=[[str(req), 0]])],
                sockets=[Socket(group=0, sColour="R") for _ in range(links)])


# --- Rang relativ zum Item-Level ------------------------------------------------

def test_the_rank_counts_from_the_best_tier_this_item_level_could_roll() -> None:
    """Item-Level 50: erreichbar bis zur Sprosse ab 44 (40–49). Ein 45er
    Life ist dort das Beste, was ging — auch wenn es auf 73 noch mehr gibt."""
    assert rank_for_item_level(LIFE, 45, 50) == (0, 5)
    assert rank_for_item_level(LIFE, 35, 50) == (1, 5)
    assert rank_for_item_level(LIFE, 12, 50) == (3, 5)


def test_a_value_beside_the_ladder_has_no_rank() -> None:
    assert rank_for_item_level(LIFE, 500, 50) is None


def test_a_roll_above_the_reference_level_counts_as_top() -> None:
    """Item-Level über dem Bezug: liegt der Wert auf einer höheren Sprosse,
    ist es ein Top-Roll, kein negativer Rang."""
    assert rank_for_item_level(LIFE, 75, 50) == (0, 5)


# --- Urteil ------------------------------------------------------------------------

def test_two_near_top_important_mods_are_a_good_find() -> None:
    urteil = evaluate(_item(["+45 to maximum Life", "+28% to Fire Resistance"]), 50, WISSEN)
    assert urteil.worth == GOOD
    # Ring ohne eigene Liste: Life, Fire, Cold je 3, Chaos 2 → Maßstab 11;
    # 3 + 3 × 0,5 = 4,5 → 41 %.
    assert urteil.reasons == ["top: Life · near top: Fire Resistance · 41%"]


def test_three_top_important_mods_are_a_great_find() -> None:
    urteil = evaluate(_item(["+45 to maximum Life", "+32% to Fire Resistance",
                             "+33% to Cold Resistance"]), 50, WISSEN)
    assert urteil.worth == GREAT


def test_one_good_mod_alone_is_nothing() -> None:
    """Und ohne Begründung — eine stehengebliebene Zeile behauptete einen
    Fund, den es nicht gibt."""
    assert evaluate(_item(["+45 to maximum Life"]), 50, WISSEN) == good_finds.Verdict()


def test_low_rolls_are_nothing() -> None:
    urteil = evaluate(_item(["+12 to maximum Life", "+8% to Fire Resistance"]), 50, WISSEN)
    assert urteil == good_finds.Verdict()


def test_an_old_low_item_is_judged_against_the_character_level() -> None:
    """Erste Probe an Peters Daten: Iron Hat mit Item-Level 7 als
    Top-Fund für Level 54. Für Item-Level 8 sind die Rolls top, für einen
    Level-50-Charakter nicht."""
    alt = _item(["+8 to maximum Life", "+11% to Fire Resistance"], ilvl=8, req=4)
    assert evaluate(alt, 8, WISSEN).worth == NOTHING      # zu wenig Sprossen
    assert evaluate(alt, 50, WISSEN).worth == NOTHING
    frisch = _item(["+15 to maximum Life", "+16% to Fire Resistance"], ilvl=16, req=12)
    assert evaluate(frisch, 16, WISSEN).worth == GOOD
    assert evaluate(frisch, 50, WISSEN).worth == NOTHING


def test_near_top_needs_three_reachable_steps() -> None:
    """Item-Level 11: Life hat zwei erreichbare Sprossen — "zweitbestes"
    hieße dort "schlechtestes"."""
    assert rank_for_item_level(LIFE, 5, 12) == (1, 2)
    assert rank_for_item_level(FIRE, 8, 12) == (1, 2)
    # Beide Mods "zweitbestes Tier" — aber bei nur zwei Sprossen.
    urteil = evaluate(_item(["+5 to maximum Life", "+8% to Fire Resistance"],
                            ilvl=12, req=8), 12, WISSEN)
    assert urteil.worth == NOTHING


def test_movement_speed_alone_is_no_longer_a_find() -> None:
    """Peters erster Abend mit Stufe 1: "fast jede Boots mit Movement
    Speed" schlug an. Jetzt zählt es wie jeder andere wichtige Wert — mit
    einem zweiten guten Roll ist es ein Fund, allein nicht. Und nur auf
    Boots."""
    stiefel = _item(["27% increased Movement Speed"], base="Leather Boots", ilvl=45, req=40)
    assert evaluate(stiefel, 45, WISSEN).worth == NOTHING
    mehr = _item(["27% increased Movement Speed", "+42 to maximum Life"],
                 base="Leather Boots", ilvl=45, req=40)
    assert evaluate(mehr, 45, WISSEN).worth == GOOD
    ring = _item(["27% increased Movement Speed", "+42 to maximum Life"], ilvl=45, req=40)
    assert evaluate(ring, 45, WISSEN).worth == NOTHING        # nur auf Boots


def test_nice_values_help_but_do_not_make_a_find_alone() -> None:
    """Chaos-Resistanz ist ohne eigene Liste "nett": mit einem Essential-
    Roll zusammen ein Fund, allein nicht."""
    mods = ["+52 to maximum Life", "+24% to Chaos Resistance"]
    assert evaluate(_item(mods, ilvl=60, req=50), 60, WISSEN).worth == GOOD
    assert evaluate(_item(mods[1:], ilvl=60, req=50), 60, WISSEN).worth == NOTHING


def test_a_short_list_is_measured_against_three_essentials() -> None:
    """Untergrenze des Maßstabs: Eine Liste aus zwei Nice-to-have-Werten
    macht zwei Top-Rolls nicht zum Orgelbass (4 von 9 statt 4 von 4)."""
    mods = ["+52 to maximum Life", "+24% to Chaos Resistance"]
    nur_nett = Wishes(weights={"life": NICE, "chaos_res": NICE})
    urteil = evaluate(_item(mods, ilvl=60, req=50), 60, WISSEN, nur_nett)
    assert urteil.worth == GOOD and urteil.reasons[-1].endswith("44%")


def test_links_by_character_level() -> None:
    def weste(links: int, req: int = 15) -> Item:
        return _item([], base="Plate Vest", links=links, req=req)
    assert evaluate(weste(3), 20, WISSEN).worth == GOOD
    assert evaluate(weste(3), 21, WISSEN).worth == NOTHING
    assert evaluate(weste(4), 20, WISSEN).worth == GREAT
    assert evaluate(weste(4), 21, WISSEN).worth == GOOD
    assert evaluate(weste(4), 30, WISSEN).worth == GOOD
    assert evaluate(weste(4), 31, WISSEN).worth == NOTHING    # "Sockel zählen nur am Anfang"
    eigene = Wishes(weights={"life": ESSENTIAL}, three_link_until=10, four_link_until=30)
    assert evaluate(weste(3), 11, WISSEN, eigene).worth == NOTHING
    assert evaluate(weste(4), 11, WISSEN, eigene).worth == GOOD
    assert evaluate(weste(4), 31, WISSEN, eigene).worth == NOTHING
    assert evaluate(_item([], base="Plate Vest", links=5, req=80), 90, WISSEN).worth == GREAT
    urteil = evaluate(_item([], base="Plate Vest", links=6, req=80), 90, WISSEN)
    assert urteil.worth == GREAT and urteil.reasons == ["6-link"]


def _ruestung(mods: list[str], base: str, *verteidigung: str, links: int = 0) -> Item:
    item = _item(mods, base=base, links=links)
    item.properties = [ItemProperty(name=v, values=[["100", 0]]) for v in verteidigung]
    return item


def test_only_wished_defences_count_on_armour_pieces() -> None:
    """Peters Log: Ein Steel Circlet (Energy Shield) schlug bei seinem
    Armour-Chieftain an — reine fremde Arten fallen raus, auch mit Links.
    Ein Hybrid mit EINER gewünschten Art zählt (Peter zu Armour/Evasion-
    Handschuhen: "Die Evasion spielt keine Rolle"). Ohne Auswahl zählt
    alles."""
    armour = Wishes(weights={"life": ESSENTIAL, "fire_res": ESSENTIAL, "cold_res": ESSENTIAL},
                    defences={"Armour"})
    circlet = _ruestung(TOLL, "Steel Circlet", "Energy Shield", links=4)
    assert evaluate(circlet, 20, WISSEN, armour).worth == NOTHING
    hybrid = _ruestung(TOLL, "Reaver Helmet", "Armour", "Evasion Rating")
    assert evaluate(hybrid, 50, WISSEN, armour).worth == GREAT
    fremd = _ruestung(TOLL, "Reaver Helmet", "Evasion Rating", "Energy Shield")
    assert evaluate(fremd, 50, WISSEN, armour).worth == NOTHING
    helm = _ruestung(TOLL, "Reaver Helmet", "Armour")
    assert evaluate(helm, 50, WISSEN, armour).worth == GREAT
    offen = Wishes(weights=armour.weights)
    assert evaluate(circlet, 50, WISSEN, offen).worth == GREAT


def test_only_wished_weapon_types_count() -> None:
    def waffe(klasse: str) -> Item:
        item = _item(TOLL, base=f"Some {klasse}")
        item.properties = [ItemProperty(name=klasse, values=[])]
        return item
    rf = Wishes(weights={"life": ESSENTIAL, "fire_res": ESSENTIAL, "cold_res": ESSENTIAL},
                weapons={"Sceptre", "Shield"})
    assert evaluate(waffe("Sceptre"), 50, WISSEN, rf).worth == GREAT
    assert evaluate(waffe("Bow"), 50, WISSEN, rf).worth == NOTHING
    assert evaluate(_item(TOLL), 50, WISSEN, rf).worth == GREAT    # Ringe sind keine Waffen


def test_ignored_values_do_not_count() -> None:
    ohne_life = Wishes(weights={"fire_res": ESSENTIAL, "cold_res": ESSENTIAL})
    assert evaluate(_item(GUT), 50, WISSEN).worth == GOOD
    assert evaluate(_item(GUT), 50, WISSEN, ohne_life).worth == NOTHING    # nur Fire, halb


def test_a_mod_in_two_groups_counts_once_with_the_heavier_weight() -> None:
    """ "Fire and Cold Resistances" gehört zu beiden Resistenzen — es zählt
    EINMAL, mit dem Namen der gewichtigeren Gruppe."""
    nur_kalt = Wishes(weights={"life": ESSENTIAL, "fire_res": NICE, "cold_res": ESSENTIAL})
    urteil = evaluate(_item(["+45 to maximum Life", "+32% to Fire and Cold Resistances"]),
                      50, WISSEN, nur_kalt)
    # 3 + 3 von 9 (Maßstab 3+2+3 = 8, Untergrenze 9). Mit dem leichteren
    # Gewicht wären es 5 von 9 (nur GOOD), doppelt gezählt 8 von 9.
    assert urteil.worth == GREAT
    assert urteil.reasons == ["top: Life, Cold Resistance · 67%"]


def test_without_own_list_a_bare_witch_counts_energy_shield_first() -> None:
    """Ohne Ausrüstung nimmt die Vorbelegung die Verteidigung der Klasse:
    Witch → Energy Shield, Life nur nett. Top-Life mit fast-Top-Fire
    reicht dann nicht mehr (3,5 von 10), beim Chieftain schon (4,5 von 11)."""
    from poe_view.services.find_wishes import from_character
    hexe = from_character("Necromancer", [])
    assert evaluate(_item(GUT), 50, WISSEN, hexe).worth == NOTHING
    assert evaluate(_item(GUT), 50, WISSEN, from_character("Chieftain", [])).worth == GOOD


def test_items_far_above_the_character_level_are_not_judged() -> None:
    """Anforderung höchstens Level + 5 (Peters Vorgabe)."""
    mods = ["+45 to maximum Life", "+32% to Fire Resistance", "+33% to Cold Resistance"]
    assert evaluate(_item(mods, req=45), 40, WISSEN).worth == GREAT
    assert evaluate(_item(mods, req=46), 40, WISSEN).worth == NOTHING


def test_unidentified_normal_and_unique_items_are_not_judged() -> None:
    mods = ["+45 to maximum Life", "+32% to Fire Resistance", "+33% to Cold Resistance"]
    assert evaluate(_item(mods, identified=False), 50, WISSEN).worth == NOTHING
    assert evaluate(_item(mods, frame=3), 50, WISSEN).worth == NOTHING
    assert evaluate(_item(mods, frame=0), 50, WISSEN).worth == NOTHING
    assert evaluate(_item(mods, frame=1), 50, WISSEN).worth == GREAT


def test_crafted_mods_do_not_count() -> None:
    item = _item(["+45 to maximum Life", "+32% to Fire Resistance"])
    assert evaluate(item, 50, WISSEN).worth == GOOD
    gecraftet = Item.model_validate({
        **item.model_dump(), "explicitMods": [
            {"description": "+45 to maximum Life", "flags": {}},
            {"description": "+32% to Fire Resistance", "flags": {"crafted": True}}]})
    assert evaluate(gecraftet, 50, WISSEN).worth == NOTHING


def test_without_knowledge_only_links_count() -> None:
    assert evaluate(_item(["+45 to maximum Life", "+32% to Fire Resistance"]), 50,
                    None).worth == NOTHING
    assert evaluate(_item([], base="Plate Vest", links=5), 50, None).worth == GREAT


# --- Orgelbass -----------------------------------------------------------------------

def test_the_organ_sound_is_a_proper_wav(tmp_path) -> None:
    pfad = tmp_path / "orgel.wav"
    good_find_sound.write_sound(pfad)
    with wave.open(str(pfad)) as datei:
        assert datei.getnchannels() == 1 and datei.getsampwidth() == 2
        assert datei.getnframes() == int(44_100 * good_find_sound.DAUER_S)
    werte = good_find_sound.samples()
    assert max(abs(w) for w in werte) == 1.0                  # normiert
    assert abs(werte[0]) < 0.01 and abs(werte[-1]) < 0.01     # kein Knacken
    assert good_find_sound.PFEIFEN[0][0] < 40                 # wirklich tief


def test_the_organ_file_lives_in_the_app_data_dir() -> None:
    from poe_view import config
    assert good_find_sound.sound_path().parent == config.APP_DATA_DIR
    assert f"v{good_find_sound.VERSION}" in good_find_sound.sound_path().name


# --- Im Hauptfenster -------------------------------------------------------------------

from poe_view.api.models import Character  # noqa: E402
from poe_view.ui.main_window import MainWindow  # noqa: E402

TOLL = ["+45 to maximum Life", "+32% to Fire Resistance", "+33% to Cold Resistance"]
GUT = ["+45 to maximum Life", "+28% to Fire Resistance"]


def _fenster(monkeypatch, level: int = 50):
    win = MainWindow()
    win._mod_knowledge = WISSEN
    win._all_characters = [Character.model_validate(
        {"name": "WitchOfPeter", "class": "Marauder", "level": level, "league": "Standard"})]
    monkeypatch.setattr(win.worker, "submit", lambda job: None)
    orgel: list[bool] = []
    monkeypatch.setattr(good_find_sound, "play", lambda: orgel.append(True))
    return win, orgel


def _zu(win) -> None:
    win.worker.stop()
    win.worker.wait(5000)


def _ring(kennung: str, mods: list[str], **kw) -> Item:
    item = _item(mods, **kw)
    item.id = kennung
    return item


def test_a_freshly_identified_great_find_is_announced_with_the_organ(qapp, monkeypatch) -> None:
    win, orgel = _fenster(monkeypatch)
    try:
        unid = _ring("r1", [], identified=False)
        win._on_character_items("WitchOfPeter", [unid], False)        # erster Abruf
        assert orgel == []
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        assert orgel == [True]
        assert win._good_finds["WitchOfPeter"]["r1"].worth == GREAT
        assert win._status_msg.text().startswith("★★ Good find: Iron Ring — top:")
    finally:
        _zu(win)


def test_a_good_find_is_announced_without_the_organ(qapp, monkeypatch) -> None:
    win, orgel = _fenster(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", GUT)], False)
        assert orgel == []
        assert win._status_msg.text().startswith("★ Good find: Iron Ring")
    finally:
        _zu(win)


def test_the_announcement_survives_the_inventory_display(qapp, monkeypatch) -> None:
    """Die Anzeige des Inventars setzt ihre eigene Statuszeile — die
    Meldung muss danach kommen."""
    win, _ = _fenster(monkeypatch)
    try:
        win._current_character_name = "WitchOfPeter"
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", GUT)], False)
        assert "Good find" in win._status_msg.text()
        assert win.table_model._find_worth == {"r1": GOOD}
    finally:
        _zu(win)


def test_nothing_on_the_first_fetch_of_a_session(qapp, monkeypatch) -> None:
    """Sonst schlüge beim Start alles an, was schon im Inventar lag."""
    win, orgel = _fenster(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        assert orgel == [] and not win._good_finds.get("WitchOfPeter")
    finally:
        _zu(win)


def test_equipped_items_are_no_finds(qapp, monkeypatch) -> None:
    win, orgel = _fenster(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL, inventory="Ring")], False)
        assert orgel == [] and not win._good_finds["WitchOfPeter"]
    finally:
        _zu(win)


def test_a_sold_find_is_forgotten_and_a_known_one_does_not_ring_again(qapp, monkeypatch) -> None:
    win, orgel = _fenster(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        fund = _ring("r1", TOLL)
        win._on_character_items("WitchOfPeter", [fund], False)
        win._on_character_items("WitchOfPeter", [fund], False)       # nächster Abruf
        assert orgel == [True]                                       # nur einmal
        assert "r1" in win._good_finds["WitchOfPeter"]
        win._on_character_items("WitchOfPeter", [], False)           # verkauft
        assert "r1" not in win._good_finds["WitchOfPeter"]
    finally:
        _zu(win)


def test_taking_off_your_own_gear_is_no_find(qapp, monkeypatch) -> None:
    """Peter, 2026-12-26: "wenn ich Gegenstände, die ich angezogen habe, ins
    Inventar lege, der Good-Find-Event kommt". Im Log fehlten die Handschuhe
    in einem Abruf, 28 Sekunden später waren sie "neu"."""
    win, orgel = _fenster(monkeypatch)
    try:
        # Schon der gespeicherte Stand vom letzten Mal zählt als getragen.
        win._character_items["WitchOfPeter"] = [_ring("r0", TOLL, inventory="Ring")]
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL, inventory="Ring")], False)
        win._on_character_items("WitchOfPeter", [], False)            # am Mauszeiger
        # Unterwegs an der Werkbank gewesen: andere Mods, selbe Kennung.
        zurueck = [_ring("r0", TOLL), _ring("r1", [*TOLL, "+20 to Dexterity"])]
        win._on_character_items("WitchOfPeter", zurueck, False)
        assert orgel == [] and not win._good_finds["WitchOfPeter"]
    finally:
        _zu(win)


def test_a_find_coming_back_keeps_its_colour_but_does_not_ring_again(qapp, monkeypatch) -> None:
    win, orgel = _fenster(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        win._on_character_items("WitchOfPeter", [], False)            # in der Truhe
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        assert orgel == [True] and "r1" in win._good_finds["WitchOfPeter"]
        # Bleibt er liegen und bekommt neue Mods, ist das eine neue Nachricht.
        win._on_character_items("WitchOfPeter", [_ring("r1", [*TOLL, "+20 to Dexterity"])], False)
        assert orgel == [True, True]
    finally:
        _zu(win)


def test_the_character_level_decides(qapp, monkeypatch) -> None:
    win, orgel = _fenster(monkeypatch, level=20)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL, req=40)], False)
        assert orgel == [] and not win._good_finds["WitchOfPeter"]   # Anforderung zu hoch
    finally:
        _zu(win)


# --- Item-Tabelle ------------------------------------------------------------------------

def test_find_rows_are_tinted_and_win_over_changed(qapp) -> None:
    from PySide6.QtCore import Qt

    from poe_view.ui.item_table import ItemTableModel
    modell = ItemTableModel()
    a, b, c = _ring("a", GUT), _ring("b", TOLL), _ring("c", [])
    modell.set_items([a, b, c], request_icons=False, changed_ids=frozenset({"a", "b", "c"}),
                     find_worth={"a": GOOD, "b": GREAT})
    farbe = [modell.data(modell.index(z, 0), Qt.ItemDataRole.BackgroundRole).color().name()
             for z in range(3)]
    assert len(set(farbe)) == 3                     # gut, sehr gut, nur geändert


def test_each_kind_of_piece_is_measured_against_what_it_can_roll() -> None:
    """Movement Speed rollt nur auf Boots: Boots werden an vier Werten
    gemessen (12), ein Ring an dreien (9). Dieselben zwei Top-Rolls sind
    auf dem Ring ein Orgelbass, auf Boots nur hervorgehoben."""
    liste = Wishes(weights={k: ESSENTIAL for k in ("life", "fire_res", "cold_res", "movement")})
    assert liste.potential("Boots", WISSEN, 4) == 12
    assert liste.potential("Ring", WISSEN, 4) == 9
    zwei = ["+45 to maximum Life", "+32% to Fire Resistance"]
    assert evaluate(_item(zwei), 50, WISSEN, liste).worth == GREAT
    assert evaluate(_item(zwei, base="Leather Boots"), 50, WISSEN, liste).worth == GOOD


# --- Fund-Fenster über dem Spiel (§4.66.1) ------------------------------------------------

def _mit_spiel(monkeypatch):
    from PySide6.QtCore import QRect
    from poe_view.ui import kills_reminder
    monkeypatch.setattr(kills_reminder, "game_window_rect", lambda: QRect(0, 0, 2560, 1440))


def test_new_finds_appear_side_by_side_over_the_game(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    _mit_spiel(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", GUT), _ring("r2", TOLL),
                                                 _ring("r3", ["+5 to maximum Life"])], False)
        fenster = win._find_overlay
        assert fenster is not None and fenster.isVisible()
        assert [k.reasons.text() for k in fenster.cards] == [
            "; ".join(win._good_finds["WitchOfPeter"][k].reasons) for k in ("r2", "r1")]
        assert "2 good finds — WitchOfPeter" in fenster._titel.text()
    finally:
        _zu(win)
        win.close()


def test_no_window_without_a_running_game(qapp, monkeypatch) -> None:
    """Abruf von Hand bei geschlossenem Spiel: Die Statusleiste reicht."""
    win, _ = _fenster(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        assert "Good find" in win._status_msg.text()
        assert win._find_overlay is None
    finally:
        _zu(win)
        win.close()


def test_no_window_when_switched_off(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    _mit_spiel(monkeypatch)
    try:
        assert win._load_find_overlay_enabled()                 # an, bis man es abschaltet
        win._save_find_overlay_enabled(False)
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        assert win._find_overlay is None
    finally:
        _zu(win)
        win.close()


def test_switching_it_off_closes_an_open_window(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    _mit_spiel(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        win._save_find_overlay_enabled(False)
        assert not win._find_overlay.isVisible()
    finally:
        _zu(win)
        win.close()


def test_the_next_zone_change_closes_it(qapp, monkeypatch) -> None:
    """Peters Ablauf: Funde kommen beim Wechsel in die Stadt, er verkauft
    und geht weiter — dann ist das Fenster erledigt."""
    win, _ = _fenster(monkeypatch)
    _mit_spiel(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        assert win._find_overlay.isVisible()
        win._on_zone_changed("The Twilight Strand")
        assert not win._find_overlay.isVisible()
    finally:
        _zu(win)
        win.close()


def test_known_finds_do_not_open_it_again(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    _mit_spiel(monkeypatch)
    try:
        win._on_character_items("WitchOfPeter", [], False)
        fund = _ring("r1", TOLL)
        win._on_character_items("WitchOfPeter", [fund], False)
        win._find_overlay.hide()
        win._on_character_items("WitchOfPeter", [fund], False)     # nächster Abruf
        assert not win._find_overlay.isVisible()
    finally:
        _zu(win)
        win.close()


def test_the_settings_dialog_offers_the_switch(qapp) -> None:
    from poe_view.ui.settings_dialog import SettingsDialog
    dialog = SettingsDialog([], [], False, "", find_overlay_enabled=False)
    assert not dialog.result_find_overlay_enabled()
    dialog._find_overlay_check.setChecked(True)
    assert dialog.result_find_overlay_enabled()
    dialog.deleteLater()
