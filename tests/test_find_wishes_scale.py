"""Wunschliste, Teil 2 (ARCHITEKTUR §4.67): die Skala -2..4, eigene
Einträge je Mod, Export/Import und der Rechtsklick auf eine Mod-Zeile.

Peter, 2026-12-13: "Ich kann von einem Item ein Attribut manuell zu einer
Liste in unserem Item-Filter hinzufügen, indem ich auf das Attribut
rechtsklicke ... Und man sollte den Filter exportieren und importieren
können" — und statt Ignore/Nice/Important "eine Prioritäten-Skala ...
-2=Brick, -1=lieber nicht, 0=nicht relevant, 1=OK, 2=Nice to have,
3=Essential, 4=Must have"."""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QFileDialog, QMenu, QMessageBox

from poe_view.api.models import Character, Item
from poe_view.services import find_wishes
from poe_view.services.find_wishes import (AVOID, BRICK, ESSENTIAL, EXPORT_KIND, IGNORE, MUST,
                                           NICE, OK, WEIGHTS, Wishes, read_export,
                                           weight_label, write_export)
from poe_view.services.good_finds import GOOD, GREAT, NOTHING, evaluate
from poe_view.ui.find_wishes_dialog import FindWishesDialog
from poe_view.ui.item_detail import ItemDetail, _blocks_to_html, _item_blocks
from poe_view.ui.item_zoom import ItemZoomDialog
from tests.test_good_finds import GUT, TOLL, WISSEN, _item, _ring

RARITY = "#% increased Rarity of Items found"
ALLE_DREI = {"life": ESSENTIAL, "fire_res": ESSENTIAL, "cold_res": ESSENTIAL}


# --- Skala und Speichern ------------------------------------------------------------

def test_the_scale_has_seven_steps_best_first() -> None:
    assert [weight_label(w) for w in WEIGHTS] == [
        "+4 Must have", "+3 Essential", "+2 Nice to have", "+1 OK", "0 Not relevant",
        "-1 Rather not", "-2 Brick"]
    assert (BRICK, AVOID, IGNORE, OK, NICE, ESSENTIAL, MUST) == (-2, -1, 0, 1, 2, 3, 4)


def test_a_version_1_file_is_converted_to_the_new_scale(tmp_path) -> None:
    """Version 1 kannte 1 = Nice, 2 = Important — Peters gespeicherte
    Liste vom ersten Abend darf beim Umstieg nichts verlieren."""
    pfad = tmp_path / "w.json"
    pfad.write_text('{"version": 1, "characters": {"A": {"weights": {"life": 2, "mana": 1}}}}',
                    encoding="utf-8")
    assert find_wishes.load(pfad)["A"].weights == {"life": ESSENTIAL, "mana": NICE}


def test_version_2_keeps_every_step_and_drops_nonsense(tmp_path) -> None:
    pfad = tmp_path / "w.json"
    pfad.write_text(json.dumps({"version": 2, "characters": {"A": {
        "weights": {"life": 4, "mana": -2, "nonsense": 3, "fire_res": 9, "cold_res": True},
        "custom": {RARITY: -1, "": 2, "x" * 400: 3, "#% to Chaos Resistance": 0,
                   "# to Strength": 7}}}}), encoding="utf-8")
    a = find_wishes.load(pfad)["A"]
    assert a.weights == {"life": MUST, "mana": BRICK}
    assert a.custom == {RARITY: AVOID, "#% to Chaos Resistance": IGNORE}


def test_single_mod_entries_survive_saving(tmp_path) -> None:
    pfad = tmp_path / "w.json"
    eine = Wishes(weights={"life": MUST}, custom={RARITY: BRICK, "#% to Chaos Resistance": 0})
    find_wishes.save({"WitchOfPeter": eine}, pfad)
    assert find_wishes.load(pfad) == {"WitchOfPeter": eine}
    assert json.loads(pfad.read_text(encoding="utf-8"))["version"] == 2


def test_a_single_mod_entry_overrules_its_group() -> None:
    w = Wishes(weights={"life": ESSENTIAL}, custom={"#% increased maximum Life": IGNORE})
    assert w.resolve("# to maximum Life", "Ring") == ("Life", ESSENTIAL)
    assert w.resolve("#% increased maximum Life", "Body Armour") == (
        "#% increased maximum Life", IGNORE)
    assert w.resolve(RARITY, "Ring") == ("", IGNORE)


def test_rather_not_is_not_hidden_by_not_relevant() -> None:
    """ "Fire and Cold Resistances" mit Fire = lieber nicht, Cold = egal:
    das "lieber nicht" zählt. Ist Cold gewünscht, gewinnt Cold."""
    zeile = "#% to Fire and Cold Resistances"
    assert Wishes(weights={"fire_res": AVOID}).resolve(zeile, "Ring") == (
        "Fire Resistance", AVOID)
    assert Wishes(weights={"fire_res": AVOID, "cold_res": NICE}).resolve(zeile, "Ring") == (
        "Cold Resistance", NICE)


# --- Bewertung -------------------------------------------------------------------------

def _weste(mods: list[str], links: int = 0) -> Item:
    return _item(mods, base="Plate Vest", links=links)


def test_a_brick_mod_rules_the_piece_out_even_with_six_links() -> None:
    liste = Wishes(weights=dict(ALLE_DREI), custom={RARITY: BRICK})
    assert evaluate(_weste(TOLL, links=6), 50, WISSEN, liste).worth == GREAT
    assert evaluate(_weste(TOLL + ["12% increased Rarity of Items found"], links=6),
                    50, WISSEN, liste).worth == NOTHING
    # Auch ohne Mod-Datenbank: ein Brick braucht keine Leiter.
    assert evaluate(_weste(["12% increased Rarity of Items found"], links=6),
                    50, None, liste).worth == NOTHING


def test_a_must_have_rules_out_only_where_it_can_roll() -> None:
    """Chaos-Resistenz rollt (in der Test-Datenbank) auf Ringen, nicht auf
    Helmen: Ein Ring ohne sie fällt raus, ein Helm nicht (Peter:
    "Handschuhe müssen anders behandelt werden als Stiefel oder Ringe")."""
    muss = Wishes(weights={**ALLE_DREI, "chaos_res": MUST})
    assert evaluate(_item(TOLL), 50, WISSEN, muss).worth == NOTHING
    assert evaluate(_item(TOLL + ["+24% to Chaos Resistance"]), 50, WISSEN,
                    muss).worth == GREAT
    helm = _item(TOLL, base="Reaver Helmet")
    assert evaluate(helm, 50, WISSEN, muss).worth == GREAT


def test_a_must_have_single_mod_works_the_same() -> None:
    muss = Wishes(weights=dict(ALLE_DREI), custom={"#% increased Movement Speed": MUST})
    assert evaluate(_item(TOLL), 50, WISSEN, muss).worth == NOTHING        # Ring kann es
    assert evaluate(_item(TOLL, base="Reaver Helmet"), 50, WISSEN, muss).worth == GREAT


def test_without_knowledge_a_must_have_is_not_enforced() -> None:
    """Ob ein Wert auf dem Teil rollen kann, weiß nur die Mod-Datenbank —
    ohne sie zählen nur die Links, und die bleiben."""
    muss = Wishes(weights={"chaos_res": MUST})
    assert evaluate(_weste([], links=5), 50, None, muss).worth == GREAT


def test_rather_not_costs_a_point_whatever_its_roll() -> None:
    liste = Wishes(weights=dict(ALLE_DREI), custom={RARITY: AVOID})
    assert evaluate(_item(GUT), 50, WISSEN, liste).worth == GOOD               # 4,5 von 9
    mit = _item(GUT + ["5% increased Rarity of Items found"])
    assert evaluate(mit, 50, WISSEN, liste).worth == NOTHING                   # 3,5 von 9
    urteil = evaluate(_item(TOLL + ["5% increased Rarity of Items found"]), 50, WISSEN, liste)
    assert urteil.worth == GREAT
    assert urteil.reasons == [
        f"top: Life, Fire Resistance, Cold Resistance · minus: {RARITY} · 89%"]


def test_a_single_mod_entry_brings_points_under_its_own_name() -> None:
    liste = Wishes(weights={"life": ESSENTIAL}, custom={"#% to Chaos Resistance": ESSENTIAL})
    urteil = evaluate(_item(["+52 to maximum Life", "+24% to Chaos Resistance"], ilvl=60,
                            req=50), 60, WISSEN, liste)
    assert urteil.worth == GREAT
    assert urteil.reasons == ["top: Life, #% to Chaos Resistance · 67%"]


def test_each_kind_of_piece_is_measured_against_what_it_can_roll() -> None:
    """Movement Speed rollt nur auf Boots: Boots werden an vier Werten
    gemessen (12), ein Ring an dreien (9). Dieselben zwei Top-Rolls sind
    auf dem Ring ein Orgelbass, auf Boots nur hervorgehoben."""
    liste = Wishes(weights={**ALLE_DREI, "movement": ESSENTIAL})
    assert liste.potential("Boots", WISSEN, 4) == 12
    assert liste.potential("Ring", WISSEN, 4) == 9
    zwei = ["+45 to maximum Life", "+32% to Fire Resistance"]
    assert evaluate(_item(zwei), 50, WISSEN, liste).worth == GREAT
    assert evaluate(_item(zwei, base="Leather Boots"), 50, WISSEN, liste).worth == GOOD
    # Eigene Einträge zählen mit — aber nur, wo ihr Mod rollen kann:
    # Chaos-Resistenz auf Ringen ja, auf Helmen (Test-Datenbank) nein.
    mit_eigenem = Wishes(weights=dict(ALLE_DREI), custom={"#% to Chaos Resistance": ESSENTIAL})
    assert mit_eigenem.potential("Ring", WISSEN, 4) == 12
    assert mit_eigenem.potential("Helmet", WISSEN, 4) == 9


# --- Export/Import -------------------------------------------------------------------------

def test_a_list_exports_and_imports_unchanged(tmp_path) -> None:
    eine = Wishes(weights={"life": MUST, "mana": AVOID}, custom={RARITY: BRICK},
                  defences={"Armour"}, weapons={"Sceptre"}, three_link_until=12,
                  four_link_until=25, source="guide", guide="https://pobb.in/x",
                  guide_set="Level 41-60")
    pfad = tmp_path / "liste.json"
    write_export(eine, pfad)
    assert read_export(pfad) == eine
    roh = json.loads(pfad.read_text(encoding="utf-8"))
    # Nur die Liste — kein Konto, kein Charakter: Die Datei soll sich
    # weitergeben lassen.
    assert set(roh) == {"kind", "version", "wishes"} and roh["kind"] == EXPORT_KIND


@pytest.mark.parametrize("inhalt, grund", [
    ("kaputt", "not valid JSON"),
    ('{"kind": "something else", "version": 2, "wishes": {}}', "not a PoE-VIEW2"),
    (json.dumps({"kind": EXPORT_KIND, "version": 99, "wishes": {}}), "newer PoE-VIEW2"),
    (json.dumps({"kind": EXPORT_KIND, "version": 2, "wishes": 3}), "contains no wish list"),
    ('{"characters": {}}', "not a PoE-VIEW2"),          # die Konto-Datei ist keine Liste
])
def test_a_foreign_file_is_refused_with_a_reason(tmp_path, inhalt, grund) -> None:
    pfad = tmp_path / "x.json"
    pfad.write_text(inhalt, encoding="utf-8")
    with pytest.raises(ValueError, match=grund):
        read_export(pfad)


def test_a_missing_file_is_refused(tmp_path) -> None:
    with pytest.raises(ValueError, match="could not be read"):
        read_export(tmp_path / "fehlt.json")


# --- Editor -------------------------------------------------------------------------------

def _dialog(qapp, wishes: Wishes) -> FindWishesDialog:
    from tests.test_find_wishes import BASEN, _guide_xml
    return FindWishesDialog(
        "WitchOfPeter", 50, wishes,
        from_character=lambda: Wishes(weights={"energy_shield": ESSENTIAL}),
        load_guide=lambda text: find_wishes.guide_sets(_guide_xml(), BASEN))


def test_the_editor_lists_single_mods_and_removes_them(qapp) -> None:
    d = _dialog(qapp, Wishes(weights={"life": ESSENTIAL},
                             custom={RARITY: AVOID, "#% to Chaos Resistance": MUST}))
    assert list(d.custom_combos) == [RARITY, "#% to Chaos Resistance"]    # sortiert
    assert d.custom_combos["#% to Chaos Resistance"].currentData() == MUST
    assert d.custom_hint.isHidden()
    chaos = d.custom_combos["#% to Chaos Resistance"]
    chaos.setCurrentIndex(chaos.findData(NICE))
    d._remove_custom(RARITY)
    assert d.current_wishes().custom == {"#% to Chaos Resistance": NICE}
    d._remove_custom("#% to Chaos Resistance")
    assert d.current_wishes().custom == {} and not d.custom_hint.isHidden()
    d.close()


def test_filling_from_character_or_guide_keeps_the_single_mods(qapp) -> None:
    """Die eigenen Einträge hat der Nutzer angelegt — keine Quelle liefert
    sie, also überschreibt auch keine sie."""
    d = _dialog(qapp, Wishes(custom={RARITY: BRICK}))
    d._fill_from_character()
    assert d.current_wishes().custom == {RARITY: BRICK}
    assert d.current_wishes().weights == {"energy_shield": ESSENTIAL}
    assert d.fill_from_guide("code")
    assert d.current_wishes().custom == {RARITY: BRICK}
    d.close()


def test_export_and_import_in_the_editor(qapp, monkeypatch, tmp_path) -> None:
    pfad = tmp_path / "liste.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pfad), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(pfad), ""))
    quelle = _dialog(qapp, Wishes(weights={"life": MUST}, custom={RARITY: AVOID},
                                  three_link_until=7))
    quelle._export()
    assert read_export(pfad) == quelle.current_wishes()

    ziel = _dialog(qapp, Wishes(weights={"mana": NICE}))
    ziel._import()
    w = ziel.current_wishes()
    assert w.weights == {"life": MUST} and w.custom == {RARITY: AVOID}
    assert w.three_link_until == 7
    # Gespeichert wird erst mit "Save".
    assert ziel.result_wishes == Wishes(weights={"mana": NICE})
    quelle.close()
    ziel.close()


def test_a_bad_import_is_reported_and_changes_nothing(qapp, monkeypatch, tmp_path) -> None:
    pfad = tmp_path / "x.json"
    pfad.write_text("kaputt", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(pfad), ""))
    meldungen: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: meldungen.append(a[2]))
    d = _dialog(qapp, Wishes(weights={"mana": NICE}))
    d._import()
    assert meldungen == ["Could not import: the file is not valid JSON."]
    assert d.current_wishes().weights == {"mana": NICE}
    d.close()


# --- Mod-Zeilen als Verweise -----------------------------------------------------------

RING = Item.model_validate({"id": "r1", "typeLine": "Gold Ring", "baseType": "Gold Ring",
                            "frameType": 2, "identified": True,
                            "implicitMods": ["+20 to Strength"],
                            "explicitMods": ["+45 to maximum Life", "+32% to Fire Resistance"]})


def _rechtsklick(label, global_pos: QPoint) -> None:
    label.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse,
                                             QPoint(3, 3), global_pos))


def test_only_explicit_mod_lines_are_links() -> None:
    html = _blocks_to_html(_item_blocks(RING))
    assert html.count("<a ") == 2
    assert 'href="mod:0" style="text-decoration:none">+45 to maximum Life</a>' in html
    assert 'href="mod:1"' in html and "+20 to Strength</a>" not in html


def test_a_right_click_on_a_mod_line_names_that_line(qapp) -> None:
    detail = ItemDetail()
    detail.show_item(RING, None)
    gemeldet = []
    detail.mod_menu_requested.connect(lambda it, zeile, pos: gemeldet.append((it, zeile, pos)))
    detail._props._on_hovered("mod:1")
    _rechtsklick(detail._props, QPoint(105, 205))
    assert gemeldet == [(RING, "+32% to Fire Resistance", QPoint(105, 205))]
    # Neuer Text: die alte Zeile unter der Maus gilt nicht mehr.
    detail.show_item(RING, None)
    _rechtsklick(detail._props, QPoint(1, 1))
    assert len(gemeldet) == 1


def test_the_zoom_view_links_explicit_mods_and_stays_selectable(qapp) -> None:
    dialog = ItemZoomDialog(RING, None)
    html = dialog._build_html(RING)
    assert html.count("<a ") == 2 and 'href="mod:1"' in html
    flags = dialog._text.textInteractionFlags()
    assert flags & Qt.TextInteractionFlag.TextSelectableByMouse
    assert flags & Qt.TextInteractionFlag.LinksAccessibleByMouse
    gemeldet = []
    dialog.mod_menu_requested.connect(lambda it, zeile, pos: gemeldet.append(zeile))
    dialog._text._on_hovered("mod:0")
    _rechtsklick(dialog._text, QPoint(1, 1))
    assert gemeldet == ["+45 to maximum Life"]
    dialog.close()


def test_a_multi_line_mod_links_every_line_and_the_rest_keeps_its_place() -> None:
    karte = Item.model_validate({"typeLine": "Some Card", "frameType": 2,
                                 "explicitMods": ["Line one\nLine two", "+5 to Dexterity"]})
    links: dict[int, str] = {}
    zeilen = ItemZoomDialog._text_lines(karte, links)
    texte = {nr: "".join(t for _, t in zeilen[nr]) for nr in links}
    assert sorted((t, links[nr]) for nr, t in texte.items()) == [
        ("+5 to Dexterity", "mod:1"), ("Line one", "mod:0"), ("Line two", "mod:0")]


# --- Menü im Hauptfenster -------------------------------------------------------------

from poe_view.ui.main_window import MainWindow  # noqa: E402


def _fenster(monkeypatch, *namen: tuple[str, str]):
    win = MainWindow()
    win._mod_knowledge = WISSEN
    win._account_name = "TestAccount#1234"
    win._current_league = "Standard"
    win._all_characters = [Character.model_validate(
        {"name": n, "class": "Marauder", "level": 50, "league": liga})
        for n, liga in (namen or (("WitchOfPeter", "Standard"),))]
    monkeypatch.setattr(win.worker, "submit", lambda job: None)
    monkeypatch.setattr("poe_view.ui.good_find_sound.play", lambda: None)
    return win


def _zu(win) -> None:
    win.worker.stop()
    win.worker.wait(5000)


def _texte(menu: QMenu) -> list[str]:
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def _aktion(menu: QMenu, text: str):
    return next(a for a in menu.actions() if a.text() == text)


# PySide-Eigenheit: Das Untermenü, das ``QAction.menu()`` liefert, ist als
# Python-Objekt nur gültig, solange die Aktion es auch ist — über eine
# Wegwerf-Aktion geholt meldet es "already deleted", obwohl das Menü in Qt
# weiterlebt (im Programm selbst holt niemand es so). Die Tests halten die
# Aktionen deshalb fest.
_FESTHALTEN: list = []


def _unter(menu: QMenu, wahl: int | str) -> QMenu:
    aktionen = menu.actions()
    aktion = aktionen[wahl] if isinstance(wahl, int) else next(
        a for a in aktionen if a.text() == wahl)
    _FESTHALTEN.append(aktion)
    return aktion.menu()


def test_the_mod_menu_offers_each_group_and_the_single_mod(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch)
    try:
        win._current_character_name = "WitchOfPeter"
        zeile = "+32% to Fire and Cold Resistances"
        menu = win._show_mod_wish_menu(_ring("r1", [zeile]), zeile, None)
        assert _texte(menu) == ["Good-find wishes — WitchOfPeter",
                                "Add Fire Resistance to Ring priorities…",
                                "Add Cold Resistance to Ring priorities…",
                                "Fire Resistance (all its mods)",
                                "Cold Resistance (all its mods)",
                                "This mod only: #% to Fire and Cold Resistances"]
        assert not menu.actions()[0].isEnabled()
        feuer = _unter(menu, "Fire Resistance (all its mods)")
        assert _texte(feuer) == [weight_label(w) for w in WEIGHTS]
        assert [a.text() for a in feuer.actions() if a.isChecked()] == ["+3 Essential"]
        eigen = _unter(menu, "This mod only: #% to Fire and Cold Resistances")
        assert not any(a.isChecked() for a in eigen.actions())
        assert "Remove this entry" not in _texte(eigen)

        _aktion(eigen, "-2 Brick").trigger()
        gespeichert = find_wishes.load(find_wishes.path_for("TestAccount#1234"))["WitchOfPeter"]
        assert gespeichert.custom == {"#% to Fire and Cold Resistances": BRICK}
        assert gespeichert.weight("life") == ESSENTIAL      # die abgeleitete Liste bleibt
        assert win._status_msg.text() == ("Good-find wishes for WitchOfPeter: "
                                          "#% to Fire and Cold Resistances → -2 Brick")

        eigen = _unter(win._show_mod_wish_menu(_ring("r1", [zeile]), zeile, None),
                       "This mod only: #% to Fire and Cold Resistances")
        assert [a.text() for a in eigen.actions() if a.isChecked()] == ["-2 Brick"]
        _aktion(eigen, "Remove this entry").trigger()
        assert find_wishes.load(find_wishes.path_for("TestAccount#1234"))[
            "WitchOfPeter"].custom == {}
    finally:
        _zu(win)


def test_a_group_changed_in_the_menu_rejudges_the_marked_finds(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch)
    try:
        win._current_character_name = "WitchOfPeter"
        win._on_character_items("WitchOfPeter", [], False)
        win._on_character_items("WitchOfPeter", [_ring("r1", TOLL)], False)
        assert win._good_finds["WitchOfPeter"]["r1"].worth == GREAT
        menu = win._show_mod_wish_menu(_ring("r1", TOLL), TOLL[0], None)
        _aktion(_unter(menu, "Life (all its mods)"), "-2 Brick").trigger()
        assert "r1" not in win._good_finds["WitchOfPeter"]
        assert win.table_model._find_worth == {}
        assert win._wishes_for("WitchOfPeter").weight("life") == BRICK
        _aktion(_unter(win._show_mod_wish_menu(_ring("r1", TOLL), TOLL[0], None),
                       "Life (all its mods)"), "0 Not relevant").trigger()
        assert "life" not in win._wishes_for("WitchOfPeter").weights
    finally:
        _zu(win)


def test_the_menu_goes_to_the_owner_the_shown_or_the_pinned_character(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch, ("WitchOfPeter", "Standard"), ("Demo Ranger", "Standard"),
                   ("PeterM", "Hardcore"))
    try:
        win._current_character_name = None
        win._pinned_character = None
        assert win._wish_targets("PeterM") == ["PeterM"]
        assert win._wish_targets(None) == ["WitchOfPeter", "Demo Ranger"]   # Liga zur Wahl
        menu = win._show_mod_wish_menu(RING, RING.explicit_mods[0], None)
        assert _texte(menu) == ["Good-find wishes for", "WitchOfPeter", "Demo Ranger"]
        assert "Life (all its mods)" in _texte(_unter(menu, 2))
        win._pinned_character = "Demo Ranger"
        assert win._wish_targets(None) == ["Demo Ranger"]
        win._current_character_name = "WitchOfPeter"
        assert win._wish_targets(None) == ["WitchOfPeter"]
        assert win._wish_targets("PeterM") == ["PeterM"]
    finally:
        _zu(win)


def test_all_three_item_views_open_the_menu(qapp, monkeypatch) -> None:
    """Item-Feld unten, Character-Viewer, Doppelklick-Ansicht (Peters drei
    Orte). Im Character-Viewer gilt das Menü dessen Charakter, auch wenn
    gerade ein Fach angezeigt wird."""
    gezeigt: list[QMenu] = []

    class _Mitschrift(QMenu):
        """QMenu.exec() öffnet eine modale Schleife — hier nur notieren."""
        def exec(self, *args, **kwargs):  # noqa: A003 (Qt-API)
            gezeigt.append(self)

    monkeypatch.setattr("poe_view.ui.main_window.QMenu", _Mitschrift)
    win = _fenster(monkeypatch, ("WitchOfPeter", "Standard"), ("Demo Ranger", "Standard"))
    try:
        win._current_character_name = None
        win._pinned_character = None
        win.detail.mod_menu_requested.emit(RING, RING.explicit_mods[0], QPoint(1, 1))
        assert _texte(gezeigt[-1])[0] == "Good-find wishes for"

        angelegt = Item.model_validate({**RING.model_dump(), "inventoryId": "Ring"})
        win._open_paperdoll("Demo Ranger", [angelegt])
        win._paperdoll_dialog.detail.mod_menu_requested.emit(
            angelegt, angelegt.explicit_mods[0], QPoint(1, 1))
        assert _texte(gezeigt[-1])[0] == "Good-find wishes — Demo Ranger"
        win._paperdoll_dialog.close()

        win.table_model.set_items([RING], request_icons=False)
        win._on_table_row_double_clicked(win.proxy.index(0, 0))
        win._item_zoom_dialog.mod_menu_requested.emit(RING, RING.explicit_mods[1], QPoint(1, 1))
        assert len(gezeigt) == 3
        win._item_zoom_dialog.close()
    finally:
        _zu(win)


def test_an_ampersand_in_a_mod_is_no_shortcut(qapp, monkeypatch) -> None:
    win = _fenster(monkeypatch)
    try:
        win._current_character_name = "WitchOfPeter"
        menu = win._show_mod_wish_menu(RING, "Fire & Ice", None)
        assert _texte(menu)[-1] == "This mod only: Fire && Ice"
    finally:
        _zu(win)


def test_mod_links_take_the_text_colour(qapp) -> None:
    """Über die Palette (Rolle Link) zeichnete Qt die Zeilen unter Windows
    11 hellblau; die Farbe steht deshalb im Verweis selbst."""
    from PySide6.QtGui import QPalette

    from poe_view.ui.item_detail import ModLabel, link_html
    label = ModLabel()
    label.setText(link_html("mod:0", "+45 to maximum Life"))
    farbe = label.palette().color(QPalette.ColorRole.WindowText).name()
    assert f'style="color:{farbe}; text-decoration:none"' in label.text()
