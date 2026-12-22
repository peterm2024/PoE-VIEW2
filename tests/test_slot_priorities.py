"""Prioritätenlisten je Ausrüstungsplatz (ARCHITEKTUR §4.69), nach Peters
Skizze vom 2026-12-15: je Platz eine Liste, "sortiert TopDown", mit
Zielwerten wie "> 70 Life" und "> T3 Life"."""

from __future__ import annotations

from pathlib import Path

import json

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFileDialog, QInputDialog, QMessageBox

from poe_view.api.models import Character, Item
from poe_view.services import slot_priorities as sp
from poe_view.services.mod_knowledge import Knowledge, TierStep
from poe_view.services.slot_priorities import SlotPriorities, Wish, parse_goal
from poe_view.ui import slot_priorities as ui
from poe_view.ui.main_window import MainWindow
from poe_view.ui.paperdoll import DOLL_SLOTS, PaperdollDialog
from poe_view.ui.slot_priorities import PriorityGrid, WishDialog

LIFE = [TierStep(1, 10, 19), TierStep(30, 40, 49), TierStep(60, 70, 79), TierStep(80, 90, 99)]
FIRE_DMG = [TierStep(1, 10, 20), TierStep(50, 40, 60)]
WISSEN = Knowledge(
    {("# to maximum Life", k): LIFE for k in ("Ring", "Belt", "Helmet")}
    | {("#% increased Fire Damage", "Sceptre"): FIRE_DMG,
       ("#% increased Fire Damage", "Wand"): [TierStep(1, 70, 90)],
       ("#% increased Flask Effect Duration", "Belt"): [TierStep(1, 10, 20)]},
    {"#% increased Life Recovery rate": [TierStep(1, 5, 7), TierStep(75, 12, 16)]})


# --- Ziele --------------------------------------------------------------------------

@pytest.mark.parametrize("text, erwartet", [
    ("70", (70, None)), ("> 70", (70, None)), ("≥17%", (17, None)), (">= 17 %", (17, None)),
    ("+1", (1, None)), ("1,5", (1.5, None)), ("T3", (None, 3)), ("> t3", (None, 3)),
    ("", (None, None)), ("  ", (None, None))])
def test_goals_are_read_the_way_peter_writes_them(text, erwartet) -> None:
    assert parse_goal(text) == erwartet


@pytest.mark.parametrize("text", ["viel", "T0", "0", "-5", "70 Life", "T3 70", "1e9", "9999999"])
def test_nonsense_goals_are_refused(text) -> None:
    with pytest.raises(ValueError):
        parse_goal(text)


def test_an_entry_reads_like_in_the_sketch() -> None:
    assert Wish("life", 70).text == "≥ 70 Life"
    assert Wish("life", None, 3).short_text == "≥ T3 Life"
    assert Wish("chaos_res").short_text == "Chaos Res"
    assert Wish("regen_pct", 15).short_text == "≥ 15% Life Regen"
    assert Wish("regen_pct").short_text == "% Life Regen"
    assert Wish("regen_pct", None, 2).short_text == "≥ T2 % Life Regen"
    assert Wish("mod:#% increased Flask Effect Duration", 12).text \
        == "≥ 12% increased Flask Effect Duration"


def test_tiers_are_checked_against_the_ladder_of_the_slot() -> None:
    assert sp.check_goal(Wish("life", None, 4), "Belt", WISSEN) == ""
    assert "T1 to T4" in sp.check_goal(Wish("life", None, 5), "Belt", WISSEN)
    assert "no tiers" in sp.check_goal(Wish("recovery", None, 2), "Belt", WISSEN)
    assert "not loaded" in sp.check_goal(Wish("life", None, 1), "Belt", None)
    assert sp.check_goal(Wish("recovery", 10), "Belt", WISSEN) == ""


def test_the_hint_names_what_this_level_can_reach() -> None:
    text = sp.reach_text(sp.stat("life"), "Belt", 73, WISSEN)
    assert text == "Level 73: up to 79 · T1 90–99, T2 70–79, T3 40–49, T4 10–19"
    assert sp.reach_text(sp.stat("recovery"), "Belt", 73, WISSEN).startswith(
        "Level 73: up to 7%. No tiers")
    assert sp.reach_text(sp.stat("armour"), "BodyArmour", 73, WISSEN) == ""


def test_a_weapon_uses_the_ladder_of_the_equipped_kind() -> None:
    """Auf "Weapon" passen 18 Arten: Der Zepter-Träger sieht die des Zepters."""
    s = sp.stat("fire_damage")
    assert "up to 60%" in sp.reach_text(s, "Weapon", 90, WISSEN, "Sceptre")
    assert "up to 90%" in sp.reach_text(s, "Weapon", 90, WISSEN, "")


def test_choices_follow_the_slot() -> None:
    """Life Recovery gibt es auf dem Gürtel (Einfluss-Mod, keine Leiter),
    nicht auf dem Ring; was natürlich rollt, steht hinter dem Katalog."""
    katalog, uebrige = sp.choices("Belt", WISSEN)
    assert {"life", "recovery"} <= {s.key for s in katalog}
    assert "movement" not in {s.key for s in katalog}
    assert [s.label for s in uebrige] == ["increased Flask Effect Duration"]
    assert "recovery" not in {s.key for s in sp.choices("Ring", WISSEN)[0]}
    assert sp.choices("Ring", None) == (list(sp.STATS), [])


# --- Speichern, Export, Import --------------------------------------------------------

def _skizze() -> SlotPriorities:
    return SlotPriorities({"Ring": [Wish("life", 80), Wish("chaos_res", 20), Wish("min_charges")],
                           "Belt": [Wish("life", None, 3)]})


def test_saving_and_loading_keeps_order_and_goals(tmp_path) -> None:
    pfad = tmp_path / "p.json"
    sp.save({"WitchOfPeter": _skizze(), "Demo Ranger": SlotPriorities({"Helm": []})}, pfad)
    assert sp.load(pfad) == {"WitchOfPeter": _skizze()}


def test_both_rings_share_one_list() -> None:
    p = _skizze()
    assert p.wishes("Ring2") is p.wishes("Ring")


def test_broken_entries_drop_out_and_the_rest_stays() -> None:
    p = SlotPriorities.from_payload({
        "Ring": [{"stat": "life", "value": "viel"}, {"stat": "gibtsnicht"}, "Unfug",
                 {"stat": "life", "value": 5}, {"stat": "mana", "value": True},
                 {"stat": "dexterity", "value": 40, "tier": 2}, {"stat": "mod:"}],
        "Nase": [{"stat": "life"}], "Belt": "x"})
    assert p.slots == {"Ring": [Wish("life"), Wish("mana"), Wish("dexterity", None, 2)]}


@pytest.mark.parametrize("inhalt", ["{kaputt", "[]", '{"version": 99, "characters": {}}'])
def test_an_unreadable_file_is_set_aside_not_overwritten(tmp_path, inhalt) -> None:
    """Von Hand angelegte Listen gibt es nur in dieser Datei."""
    pfad = tmp_path / "p.json"
    pfad.write_text(inhalt, encoding="utf-8")
    assert sp.load(pfad) == {}
    sp.save({"WitchOfPeter": _skizze()}, pfad)
    assert (tmp_path / "p.unreadable.json").read_text(encoding="utf-8") == inhalt


def test_the_export_carries_no_names_and_comes_back(tmp_path) -> None:
    pfad = tmp_path / "e.json"
    sp.write_export(_skizze(), pfad)
    assert set(json.loads(pfad.read_text(encoding="utf-8"))) == {"kind", "version", "slots"}
    assert sp.read_export(pfad) == _skizze()


@pytest.mark.parametrize("inhalt, grund", [
    ("{", "not valid JSON"), ('{"kind": "anderes"}', "does not contain"),
    ('{"kind": "%s", "version": 99}' % sp.EXPORT_KIND, "newer"),
    ('{"kind": "%s", "version": 1, "slots": {}}' % sp.EXPORT_KIND, "no priorities")])
def test_foreign_files_are_refused_with_a_reason(tmp_path, inhalt, grund) -> None:
    pfad = tmp_path / "e.json"
    pfad.write_text(inhalt, encoding="utf-8")
    with pytest.raises(ValueError, match=grund):
        sp.read_export(pfad)


# --- Die Listen im Fenster ------------------------------------------------------------

@pytest.fixture(autouse=True)
def _fenster_schliessen():
    """Ein offen gelassenes Fenster fing die Mausbewegung eines späteren
    Tests ab (test_xp_graph, FALLSTRICKE #112)."""
    yield
    for fenster in QApplication.topLevelWidgets() if QApplication.instance() else ():
        fenster.close()


def _grid(p: SlotPriorities | None = None) -> tuple[PriorityGrid, list[int]]:
    grid = PriorityGrid(p if p is not None else _skizze(), DOLL_SLOTS, 73, lambda: WISSEN)
    meldungen: list[int] = []
    grid.changed.connect(lambda: meldungen.append(1))
    return grid, meldungen


def _texte(grid: PriorityGrid, slot: str) -> list[str]:
    liste = grid.lists[slot]
    return [liste.item(i).text() for i in range(liste.count())]


def test_every_slot_has_its_list_and_rings_show_the_same(qapp) -> None:
    grid, _ = _grid()
    assert set(grid.lists) == {s for _, _, s, _ in DOLL_SLOTS}
    assert _texte(grid, "Ring") == _texte(grid, "Ring2") == [
        "≥ 80 Life", "≥ 20% Chaos Res", "Min Charges"]
    assert _texte(grid, "Helm") == []


def test_keyboard_sorting_reaches_both_rings_and_reports(qapp) -> None:
    grid, meldungen = _grid()
    liste = grid.lists["Ring2"]
    liste.setCurrentRow(2)
    QTest.keyClick(liste, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    assert [w.stat for w in grid.priorities.wishes("Ring")] == ["life", "min_charges", "chaos_res"]
    assert _texte(grid, "Ring")[1] == "Min Charges"
    assert liste.currentRow() == 1
    assert meldungen == [1]
    liste.setCurrentRow(0)
    QTest.keyClick(liste, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)     # schon oben
    assert meldungen == [1]


class _Ablegen:
    """Das Ende eines Zugs. Qts Testumgebung bricht jedes Ziehen sofort ab,
    ein echtes QDropEvent hätte deshalb keine Quelle."""

    def __init__(self, quelle, pos: QPoint) -> None:
        self._quelle, self._pos = quelle, pos
        self.aktion, self.angenommen = None, None

    def source(self):
        return self._quelle

    def position(self) -> QPointF:
        return QPointF(self._pos)

    def setDropAction(self, aktion) -> None:  # noqa: N802 — Qt-Name
        self.aktion = aktion

    def accept(self) -> None:
        self.angenommen = True

    def ignore(self) -> None:
        self.angenommen = False


@pytest.mark.parametrize("von, ueber, dy, erwartet", [
    (2, 0, -6, ["min_charges", "life", "chaos_res"]),       # ganz nach oben
    (0, 1, 6, ["chaos_res", "life", "min_charges"]),        # unter die zweite
    (0, 1, -6, ["life", "chaos_res", "min_charges"]),       # bleibt, wo es war
    (0, None, 0, ["chaos_res", "min_charges", "life"])])    # ins Leere: ans Ende
def test_dropping_a_dragged_entry_sorts(qapp, von, ueber, dy, erwartet) -> None:
    grid, meldungen = _grid()
    grid.resize(900, 600)
    grid.show()
    qapp.processEvents()
    liste = grid.lists["Ring"]
    liste.setCurrentRow(von)
    pos = (liste.visualItemRect(liste.item(ueber)).center() + QPoint(0, dy)
           if ueber is not None else QPoint(20, liste.viewport().height() - 3))
    ereignis = _Ablegen(liste, pos)
    liste.dropEvent(ereignis)
    qapp.processEvents()
    assert [w.stat for w in grid.priorities.wishes("Ring")] == erwartet
    assert liste.keys() == grid.lists["Ring2"].keys() == erwartet
    assert meldungen == ([] if erwartet[0] == "life" else [1])
    assert ereignis.angenommen and ereignis.aktion == Qt.DropAction.IgnoreAction


def test_an_entry_from_another_slot_is_not_taken(qapp) -> None:
    grid, meldungen = _grid()
    ereignis = _Ablegen(grid.lists["Belt"], QPoint(5, 5))
    grid.lists["Ring"].setCurrentRow(2)
    grid.lists["Ring"].dropEvent(ereignis)
    qapp.processEvents()
    assert ereignis.angenommen is False and meldungen == []


def test_delete_removes_the_selected_entry_only(qapp) -> None:
    grid, meldungen = _grid()
    QTest.keyClick(grid.lists["Ring"], Qt.Key.Key_Delete)       # nichts gewählt
    assert meldungen == []
    grid.lists["Ring"].setCurrentRow(1)
    QTest.keyClick(grid.lists["Ring"], Qt.Key.Key_Delete)
    assert _texte(grid, "Ring2") == ["≥ 80 Life", "Min Charges"]
    assert meldungen == [1]


def test_adding_and_changing_through_the_dialog(qapp, monkeypatch) -> None:
    grid, meldungen = _grid()
    gesehen = []

    def antwort(wish):
        def exec_(dialog):
            gesehen.append((dialog.windowTitle(), dialog.goal.text()))
            dialog.result_wish = wish
            return dialog.DialogCode.Accepted if wish else dialog.DialogCode.Rejected
        return exec_

    monkeypatch.setattr(WishDialog, "exec", antwort(Wish("recovery", 10)))
    grid.edit("Belt", None)
    assert _texte(grid, "Belt") == ["≥ T3 Life", "≥ 10% Life Recovery"]
    monkeypatch.setattr(WishDialog, "exec", antwort(Wish("life", 100)))
    grid.edit("Belt", 0)
    assert _texte(grid, "Belt") == ["≥ 100 Life", "≥ 10% Life Recovery"]
    monkeypatch.setattr(WishDialog, "exec", antwort(None))
    grid.edit("Belt", 0)
    assert gesehen == [("Belt — add priority", ""), ("Belt — change priority", "T3"),
                       ("Belt — change priority", "100")]
    assert meldungen == [1, 1]


def test_the_menu_offers_only_what_is_possible(qapp) -> None:
    grid, _ = _grid()
    an = lambda slot: {a.text().split("\t")[0]: a.isEnabled()  # noqa: E731
                       for a in grid.menu_for(slot).actions() if not a.isSeparator()}
    assert an("Helm") == {"Add…": True, "Change…": False, "Move up": False,
                          "Move down": False, "Remove": False}
    grid.lists["Ring"].setCurrentRow(0)
    assert an("Ring") == {"Add…": True, "Change…": True, "Move up": False,
                          "Move down": True, "Remove": True}


def test_a_second_window_catches_up_when_activated(qapp) -> None:
    """Dasselbe Objekt in zwei Fenstern: beim Zurückkehren der neue Stand."""
    p = _skizze()
    erstes, zweites = _grid(p)[0], _grid(p)[0]
    erstes.lists["Ring"].setCurrentRow(0)
    erstes.remove_current("Ring")
    qapp.sendEvent(zweites, QEvent(QEvent.Type.WindowActivate))
    assert _texte(zweites, "Ring") == ["≥ 20% Chaos Res", "Min Charges"]


def test_import_replaces_after_asking_and_reports_errors(qapp, monkeypatch, tmp_path) -> None:
    grid, meldungen = _grid()
    datei = tmp_path / "neu.json"
    sp.write_export(SlotPriorities({"Boots": [Wish("movement", 20)]}), datei)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(datei), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
    grid._load()
    assert _texte(grid, "Ring") and meldungen == []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    grid._load()
    assert _texte(grid, "Ring") == [] and _texte(grid, "Boots") == ["≥ 20% Movement"]
    assert meldungen == [1]
    warnungen = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: warnungen.append(a[2]))
    datei.write_text("{", encoding="utf-8")
    grid._load()
    assert warnungen == ["Could not load the lists: the file is not valid JSON."]
    assert meldungen == [1]


# --- Der Dialog für einen Eintrag -------------------------------------------------------

def _ok(dialog: WishDialog):
    return dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)


def test_the_dialog_filters_checks_and_returns_the_wish(qapp) -> None:
    dialog = WishDialog("Belt", 73, WISSEN, taken=frozenset({"life"}))
    texte = [dialog.stats.item(i).text() for i in range(dialog.stats.count())]
    assert "Life" not in texte and "Life Recovery rate" in texte
    assert not _ok(dialog).isEnabled()
    dialog.search.setText("recov")
    assert dialog.stats.currentItem().text() == "Life Recovery rate"
    assert "up to 7%" in dialog.hint.text()
    dialog.goal.setText("T2")
    assert "has no tiers here" in dialog.hint.text() and not _ok(dialog).isEnabled()
    dialog.goal.setText("> 10")
    _ok(dialog).click()
    assert dialog.result_wish == Wish("recovery", 10)


def test_the_dialog_opens_on_the_entry_to_change(qapp) -> None:
    """Auch auf einem Eintrag, den es auf diesem Platz nicht zur Auswahl
    gibt (aus einem Import)."""
    dialog = WishDialog("Belt", 73, WISSEN, wish=Wish("movement", 20),
                        taken=frozenset({"movement", "life"}))
    assert dialog.stats.currentItem().text() == "Movement Speed"
    assert dialog.goal.text() == "20" and _ok(dialog).isEnabled()


# --- Character-Viewer und Hauptfenster ------------------------------------------------

def _char() -> Character:
    return Character.model_validate(
        {"name": "WitchOfPeter", "class": "Witch", "level": 73, "league": "Standard"})


def test_the_viewer_has_the_tab_only_with_lists(qapp) -> None:
    ohne = PaperdollDialog(_char(), [], lambda i: None)
    assert ohne.tabs.count() == 1 and ohne.priority_grid is None
    zepter = Item.model_validate({"typeLine": "Void Sceptre", "baseType": "Void Sceptre",
                                  "inventoryId": "Weapon", "properties": [
                                      {"name": "Sceptre", "values": []}]})
    mit = PaperdollDialog(_char(), [zepter], lambda i: None,
                          priorities=SlotPriorities({"Weapon": [Wish("fire_damage", 50)]}),
                          knowledge=lambda: WISSEN)
    assert [mit.tabs.tabText(i) for i in range(2)] == ["Items", "Priorities"]
    assert "up to 60%" in mit.priority_grid.lists["Weapon"].item(0).toolTip()


def test_changes_in_the_viewer_are_saved_for_the_account_that_opened_it(
        qapp, monkeypatch) -> None:
    win = MainWindow()
    monkeypatch.setattr(win.worker, "submit", lambda job: None)
    try:
        win._account_name = "TestAccount#1234"
        win._all_characters = [_char()]
        win._open_paperdoll("WitchOfPeter", [])
        grid = win._paperdoll_dialog.priority_grid
        monkeypatch.setattr(WishDialog, "exec", lambda d: (
            setattr(d, "result_wish", Wish("life", 80)), d.DialogCode.Accepted)[1])
        grid.edit("Ring", None)
        pfad = sp.path_for("TestAccount#1234")
        assert sp.load(pfad)["WitchOfPeter"].slots == {"Ring": [Wish("life", 80)]}

        # Kontowechsel bei offenem Fenster: Es speichert weiter beim alten.
        win._account_name = "PeterM#0001"
        assert win._priorities_for("WitchOfPeter").is_empty()
        grid.lists["Ring"].setCurrentRow(0)
        grid.remove_current("Ring")
        grid.edit("Belt", None)
        assert set(sp.load(pfad)["WitchOfPeter"].slots) == {"Belt"}
        assert not sp.path_for("PeterM#0001").exists()
    finally:
        win.worker.stop()
        win.worker.wait(5000)


def test_the_list_boxes_show_seven_rows_like_the_sketch(qapp) -> None:
    grid, _ = _grid()
    liste = grid.lists["Ring"]
    assert liste.minimumHeight() >= 7 * liste.item(0).sizeHint().height()
    assert liste.sizeHint() == liste.minimumSize()
    assert ui._VISIBLE_ROWS == 7


# --- Aus einem Build-Guide, und der Weg auf die Seite -----------------------------------

def _guide(*saetze):
    from poe_view.services.find_wishes import GuideItem, GuideSet
    return [GuideSet(t, lo, hi, [GuideItem("x", "x", k, [("# to maximum Life", [w])])
                                 for k, w in teile]) for t, lo, hi, teile in saetze]


LEVELING = ("Level 41-80", 41, 80, (("Ring", 50.0), ("Belt", 60.0)))
ENDGAME = ("Lvl 90", 90, 100, (("Ring", 90.0),))


def _mit_guide(saetze, p: SlotPriorities) -> tuple[PriorityGrid, list[int]]:
    grid = PriorityGrid(p, DOLL_SLOTS, 73, lambda: WISSEN, load_guide=lambda text: saetze)
    meldungen: list[int] = []
    grid.changed.connect(lambda: meldungen.append(1))
    return grid, meldungen


def test_the_guide_fills_the_lists_with_the_set_for_the_level(qapp, monkeypatch) -> None:
    grid, meldungen = _mit_guide(_guide(ENDGAME, LEVELING), SlotPriorities())
    gefragt = []

    def waehle(eltern, titel, text, namen, vorgabe, editierbar):
        gefragt.append((namen, vorgabe))
        return namen[vorgabe], True
    monkeypatch.setattr(QInputDialog, "getItem", waehle)
    grid.fill_from_guide("https://pobb.in/x")
    assert gefragt == [(["1. Lvl 90", "2. Level 41-80"], 1)]
    assert grid.priorities.to_payload() == {"Ring": [{"stat": "life", "value": 50}],
                                            "Belt": [{"stat": "life", "value": 60}]}
    assert meldungen == [1]
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: ("", False))      # abgebrochen
    grid.fill_from_guide("https://pobb.in/x")
    assert meldungen == [1]


@pytest.mark.parametrize("antwort, ring", [(True, 50), (False, 80), (None, 80)])
def test_existing_lists_are_only_replaced_when_asked(qapp, monkeypatch, antwort, ring) -> None:
    grid, meldungen = _mit_guide(_guide(LEVELING), SlotPriorities({"Ring": [Wish("life", 80)]}))
    monkeypatch.setattr(PriorityGrid, "_ask_replace", lambda self: antwort)
    grid.fill_from_guide("x")
    assert grid.priorities.wishes("Ring") == [Wish("life", ring)]
    assert grid.priorities.wishes("Belt") == ([] if antwort is None else [Wish("life", 60)])
    assert meldungen == ([] if antwort is None else [1])


def test_an_unreadable_guide_is_reported(qapp, monkeypatch) -> None:
    warnungen = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: warnungen.append(a[2]))

    def kaputt(text):
        raise ValueError("no such paste")
    for laden in (kaputt, lambda text: []):
        grid = PriorityGrid(_skizze(), DOLL_SLOTS, 73, lambda: WISSEN, load_guide=laden)
        grid.fill_from_guide("x")
        assert grid.priorities.to_payload() == _skizze().to_payload()
    assert warnungen == ["Could not read the build: no such paste.",
                         "Could not read the build: the build has no item sets."]


def test_the_guide_button_only_shows_with_a_loader(qapp) -> None:
    assert _grid()[0].guide_button.isHidden()
    assert not _mit_guide([], SlotPriorities())[0].guide_button.isHidden()


def test_the_character_menu_opens_the_priorities(qapp, monkeypatch) -> None:
    """"Priorities…" öffnet den Viewer gleich auf dem Reiter — und holt die
    Ausrüstung selbst, wenn sie noch fehlt: Dem Rechtsklick geht anders als
    dem Doppelklick keine Auswahl voraus."""
    from poe_view.ui import character_list as modul
    from tests.test_character_list import _FakeMenu
    liste = modul.CharacterList()
    liste.set_characters([_char()])
    monkeypatch.setattr(modul, "QMenu", _FakeMenu)
    angefragt = []
    liste.character_priorities_requested.connect(angefragt.append)
    liste._on_context_menu(liste.visualItemRect(liste.item(0)).center())
    assert [c.name for c in angefragt] == ["WitchOfPeter"]
    liste.close()

    win = MainWindow()
    auftraege = []
    monkeypatch.setattr(win.worker, "submit", auftraege.append)
    try:
        win._account_name = "TestAccount#1234"
        win._all_characters = [_char()]
        win._open_priorities(_char())
        assert [j.name for j in auftraege] == ["WitchOfPeter"]
        win._on_character_items("WitchOfPeter", [], False)
        viewer = win._paperdoll_dialog
        assert viewer.tabs.currentWidget() is viewer.priority_grid
        win._open_paperdoll("WitchOfPeter", [])            # Doppelklick: wieder "Items"
        assert win._paperdoll_dialog.tabs.currentIndex() == 0
        win._open_priorities(_char())                      # jetzt aus dem Cache
        assert win._paperdoll_dialog.tabs.currentIndex() == 1
        assert len([j for j in auftraege if type(j).__name__ == "FetchCharacterItemsJob"]) == 1
    finally:
        win.worker.stop()
        win.worker.wait(5000)


# --- Name der Liste, mit Stern nach einer Änderung (Peter, 2026-12-16) -------------------

def _mit_datei(monkeypatch, tmp_path, p: SlotPriorities | None = None):
    datei = tmp_path / "RF-Leveling.json"
    sp.write_export(_skizze(), datei)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(datei), ""))
    grid, meldungen = _grid(p if p is not None else SlotPriorities())
    return grid, meldungen


def test_an_imported_list_shows_its_name_and_a_star_once_changed(
        qapp, monkeypatch, tmp_path) -> None:
    grid, _ = _mit_datei(monkeypatch, tmp_path)
    assert grid.name_label.full_text() == ""
    grid._load()
    assert grid.name_label.full_text() == "RF-Leveling"
    grid.lists["Ring"].setCurrentRow(0)
    grid.lists["Ring"].move_current(1)
    assert grid.name_label.full_text() == "RF-Leveling *"
    assert "Changed since" in grid.name_label.toolTip()
    # Zurückgenommen ist es wieder die Liste aus der Datei.
    grid.lists["Ring"].move_current(-1)
    assert grid.name_label.full_text() == "RF-Leveling"


def test_a_changed_goal_is_a_change_too() -> None:
    p = _skizze()
    p.belongs_to_file("x")
    p.wishes("Boots")                       # ein leerer Platz ist keine Änderung
    assert not p.changed
    p.wishes("Ring")[0] = Wish("life", 81)
    assert p.changed


def test_name_and_star_survive_a_restart(tmp_path) -> None:
    pfad = tmp_path / "p.json"
    gleich, geaendert = _skizze(), _skizze()
    for p in (gleich, geaendert):
        p.belongs_to_file("RF-Leveling")
    del geaendert.wishes("Ring")[0]
    sp.save({"WitchOfPeter": gleich, "Demo Ranger": geaendert, "PeterM": _skizze()}, pfad)
    neu = sp.load(pfad)
    assert [(n, p.file_name, p.changed) for n, p in sorted(neu.items())] == [
        ("Demo Ranger", "RF-Leveling", True), ("PeterM", "", False),
        ("WitchOfPeter", "RF-Leveling", False)]


def test_the_export_is_a_save_as_and_carries_no_name_inside(qapp, monkeypatch, tmp_path) -> None:
    grid, meldungen = _mit_datei(monkeypatch, tmp_path)
    grid._load()
    grid.lists["Ring"].setCurrentRow(0)
    grid.remove_current("Ring")
    vorschlag = []

    def speichern(eltern, titel, name, filter_):
        vorschlag.append(name)
        return str(tmp_path / "Meine Liste.json"), ""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", speichern)
    grid._save_as()
    assert [Path(v).name for v in vorschlag] == ["RF-Leveling.json"]
    assert grid.name_label.full_text() == "Meine Liste"
    assert "RF-Leveling" not in (tmp_path / "Meine Liste.json").read_text(encoding="utf-8")
    assert len(meldungen) == 3                              # der neue Name wird gespeichert


def test_lists_are_saved_to_documents_then_to_the_last_folder(qapp, monkeypatch, tmp_path) -> None:
    """Vorher schlug der Dialog nur einen Namen vor und öffnete im
    Arbeitsordner — bei der Quellfassung der Projektordner, wo Peters
    Liste am 2026-12-22 neben dem Code lag."""
    from poe_view.ui import slot_priorities as ui
    grid, _ = _mit_datei(monkeypatch, tmp_path)
    vorschlaege: list[tuple[str, str]] = []

    def speichern(eltern, titel, vorschlag, filter_):
        vorschlaege.append(("save", vorschlag))
        return str(tmp_path / "eigen" / "Liste.json"), ""

    def laden(eltern, titel, vorschlag, filter_):
        vorschlaege.append(("load", vorschlag))
        return "", ""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", speichern)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", laden)
    dokumente = ui._documents_dir() / "PoE-VIEW2"
    assert dokumente.parent == tmp_path / "Documents"         # nie die echten Dokumente
    grid._load()
    assert vorschlaege[-1] == ("load", str(dokumente.parent))  # Ordner gibt es noch nicht
    (tmp_path / "eigen").mkdir()
    grid._save_as()
    assert vorschlaege[-1] == ("save", str(dokumente / "slot-priorities.json"))
    assert dokumente.is_dir()                                  # angelegt, sonst Arbeitsordner
    grid._save_as()
    assert Path(vorschlaege[-1][1]).parent == tmp_path / "eigen"
    grid._load()
    assert vorschlaege[-1] == ("load", str(tmp_path / "eigen"))


def test_the_folder_of_a_loaded_list_is_remembered_too(qapp, monkeypatch, tmp_path) -> None:
    grid, _ = _mit_datei(monkeypatch, tmp_path)               # Datei liegt in tmp_path
    grid._load()
    vorschlaege = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda e, t, vorschlag, f: (vorschlaege.append(vorschlag), ("", ""))[1])
    grid._save_as()
    assert Path(vorschlaege[0]).parent == tmp_path


def test_switching_between_files_only_asks_when_something_would_be_lost(
        qapp, monkeypatch, tmp_path) -> None:
    fragen = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: (
        fragen.append(1), QMessageBox.StandardButton.Yes)[1])
    grid, _ = _mit_datei(monkeypatch, tmp_path)
    grid._load()
    grid._load()
    assert fragen == []                                     # unverändert aus einer Datei
    grid.lists["Ring"].setCurrentRow(0)
    grid.remove_current("Ring")
    grid._load()
    assert fragen == [1] and not grid.priorities.changed
    von_hand, _ = _mit_datei(monkeypatch, tmp_path, SlotPriorities({"Belt": [Wish("life")]}))
    von_hand._load()
    assert fragen == [1, 1]


def test_filling_from_a_guide_ends_the_link_to_the_file(qapp, monkeypatch, tmp_path) -> None:
    p = _skizze()
    p.belongs_to_file("RF-Leveling")
    grid, _ = _mit_guide(_guide(LEVELING), p)
    monkeypatch.setattr(PriorityGrid, "_ask_replace", lambda self: True)
    grid.fill_from_guide("x")
    assert grid.name_label.full_text() == ""


def test_a_long_name_does_not_widen_the_window(qapp) -> None:
    grid, _ = _grid()
    breite = grid.minimumSizeHint().width()
    grid.priorities.belongs_to_file("x" * 300)
    grid.refresh()
    assert grid.minimumSizeHint().width() == breite


def test_the_buttons_are_called_like_what_they_do(qapp) -> None:
    """"Save as…", nicht "Save": Beim Charakter wird ohnehin sofort
    gespeichert."""
    grid, _ = _grid()
    assert (grid.load_button.text(), grid.save_button.text()) == ("Load…", "Save as…")
    assert grid.save_button.isEnabled() and not _grid(SlotPriorities())[0].save_button.isEnabled()
