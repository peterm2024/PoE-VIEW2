"""Einen Charakter fürs Leveling-Feld anpinnen (ARCHITEKTUR §4.65).

Peter, 2026-12-12: "Wir könnten einen Character 'anpinnen' welcher dann
beobachtet wird und für das Feld rechts unten zählt. Dann kann ich
theoretisch auch andere Fächer und Charactere anwählen, ohne dass die
Fixierung auf diesen Character verloren geht. Dazu müsste aber trotzdem
der Character regelmäßig abgefragt werden." """

from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QMenu

from poe_view import config
from poe_view.api.models import Character, Item
from poe_view.services.api_worker import ApiWorker, FetchCharacterItemsJob
from poe_view.ui.character_list import CharacterList
from poe_view.ui.main_window import MainWindow

PINNED = "WitchOfPeter"
OTHER = "Demo Ranger"


def _char(name: str, level: int = 50) -> Character:
    return Character.model_validate({"name": name, "class": "Witch", "level": level,
                                     "league": "Standard"})


def _fenster(monkeypatch=None, konto: str = "PeterM"):
    win = MainWindow()
    win._account_name = konto
    win._current_league = "Standard"
    win._live_leagues = {"Standard"}
    win._logged_in = True
    win._on_characters([_char(PINNED), _char(OTHER)])
    gesendet: list = []
    if monkeypatch is not None:
        monkeypatch.setattr(win.worker, "submit", gesendet.append)
    return win, gesendet


def _zu(win) -> None:
    win.worker.stop()
    win.worker.wait(5000)


def _settings() -> QSettings:
    return QSettings(str(config.APP_DATA_DIR / "ui-settings.ini"), QSettings.Format.IniFormat)


# --- Liste --------------------------------------------------------------------

def test_the_list_marks_the_pinned_character_and_keeps_it_on_rebuild(qapp) -> None:
    liste = CharacterList()
    liste.set_characters([_char(PINNED, 52), _char(OTHER, 40)])
    liste.set_pinned(PINNED)
    texte = [liste.item(i).text() for i in range(liste.count())]
    assert texte == [f"📌 {PINNED} (Witch 52)", f"{OTHER} (Witch 40)"]
    liste.set_characters([_char(PINNED, 53), _char(OTHER, 40)])   # Levelaufstieg
    assert liste.item(0).text() == f"📌 {PINNED} (Witch 53)"
    liste.set_pinned(None)
    assert liste.item(0).text() == f"{PINNED} (Witch 53)"


# --- Feld ---------------------------------------------------------------------

def test_the_panel_keeps_the_pinned_character_while_a_tab_is_shown(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    try:
        win._set_pinned_character(PINNED)
        win._show_items("t1", [], "Tab 1")
        assert win.leveling._title.text() == PINNED
        assert not win.leveling.pin_button.isHidden()
        assert PINNED in win.leveling.pin_button.toolTip()
    finally:
        _zu(win)


def test_without_a_pin_a_tab_still_clears_the_panel(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    try:
        win._on_character_selected(_char(OTHER))
        win._on_character_items(OTHER, [], False)
        assert win.leveling._title.text() == OTHER
        assert win.leveling.pin_button.isHidden()
        win._show_items("t1", [], "Tab 1")
        assert win.leveling._title.text() == "Leveling"
    finally:
        _zu(win)


def test_another_character_in_the_table_does_not_take_over_the_panel(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    try:
        win._set_pinned_character(PINNED)
        win._on_character_selected(_char(OTHER))
        win._on_character_items(OTHER, [], False)
        assert win._current_character_name == OTHER          # die Tabelle zeigt ihn
        assert win.leveling._title.text() == PINNED           # das Feld nicht
    finally:
        _zu(win)


def test_a_fetch_of_the_pinned_character_updates_the_panel_with_its_experience(
        qapp, monkeypatch) -> None:
    """Der Worker schickt erst die Items, dann die Erfahrung. Das Feld muss
    den Stand NACH der Erfahrung zeigen, sonst hinge ein nur beim
    Zonenwechsel abgefragter Charakter eine Zone hinterher."""
    win, _ = _fenster(monkeypatch)
    try:
        win._set_pinned_character(PINNED)
        win._show_items("t1", [], "Tab 1")
        win._on_character_items(PINNED, [], False)
        win._on_character_snapshot(PINNED, 53, 72_239_803)
        text = win.leveling._body.text()
        assert "Level 53" in text and "72\u2009239\u2009803 XP total" in text
    finally:
        _zu(win)


def test_a_death_of_the_pinned_character_updates_the_panel(qapp, monkeypatch) -> None:
    from datetime import datetime
    win, _ = _fenster(monkeypatch)
    try:
        win._zone_watcher = object()           # sonst fehlt die Todes-Zeile ganz
        win._set_pinned_character(PINNED)
        win._show_items("t1", [], "Tab 1")
        win._on_death_seen(PINNED, datetime.now())
        assert "☠ 1 death (24 h)" in win.leveling._body.text()
    finally:
        win._zone_watcher = None
        _zu(win)


def test_unpin_from_the_panel(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    try:
        win._set_pinned_character(PINNED)
        win._show_items("t1", [], "Tab 1")
        win.leveling.pin_button.click()
        assert win._pinned_character is None
        assert win.leveling._title.text() == "Leveling"
        assert not _settings().contains(MainWindow._PIN_CHARACTER_KEY)
        assert not any(win.character_list.item(i).text().startswith("📌")
                       for i in range(win.character_list.count()))
    finally:
        _zu(win)


def test_toggling_from_the_list_pins_and_unpins(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    try:
        win._toggle_pinned_character(_char(PINNED))
        assert win._pinned_character == PINNED
        win._toggle_pinned_character(_char(OTHER))
        assert win._pinned_character == OTHER
        win._toggle_pinned_character(_char(OTHER))
        assert win._pinned_character is None
    finally:
        _zu(win)


# --- Gemerkt ------------------------------------------------------------------

def test_the_pin_survives_a_restart_for_the_same_account_only(qapp, monkeypatch) -> None:
    win, _ = _fenster(monkeypatch)
    win._set_pinned_character(PINNED)
    _zu(win)

    neu = MainWindow()
    try:
        neu._account_name = "PeterM"
        neu._load_pinned_character()
        assert neu._pinned_character == PINNED
        neu._account_name = "TestAccount#1234"
        neu._load_pinned_character()
        assert neu._pinned_character is None
    finally:
        _zu(neu)


# --- Abruf --------------------------------------------------------------------

def test_a_zone_change_fetches_the_pinned_character_besides_the_open_tab(
        qapp, monkeypatch) -> None:
    win, gesendet = _fenster(monkeypatch)
    try:
        win._set_pinned_character(PINNED)
        win._current_stash_id = "t1"
        win._current_tab_name = "Tab 1"
        gesendet.clear()
        win._on_zone_changed("The Coast")
        fach = [j for j in gesendet if hasattr(j, "stash_id")]
        charakter = [j for j in gesendet if isinstance(j, FetchCharacterItemsJob)]
        assert len(fach) == 1
        assert [(j.name, j.pinned, j.silent) for j in charakter] == [(PINNED, True, False)]
    finally:
        _zu(win)


def test_no_second_fetch_when_the_pinned_character_is_the_open_view(qapp, monkeypatch) -> None:
    win, gesendet = _fenster(monkeypatch)
    try:
        win._set_pinned_character(PINNED)
        win._on_character_selected(_char(PINNED))
        gesendet.clear()
        win._on_zone_changed("The Coast")
        assert [j.name for j in gesendet if isinstance(j, FetchCharacterItemsJob)] == [PINNED]
        assert all(not j.pinned for j in gesendet if isinstance(j, FetchCharacterItemsJob))
    finally:
        _zu(win)


def test_pinning_fetches_once_and_a_read_only_instance_does_not(qapp, monkeypatch) -> None:
    win, gesendet = _fenster(monkeypatch)
    try:
        win._set_pinned_character(PINNED)
        assert [j.name for j in gesendet if getattr(j, "pinned", False)] == [PINNED]
        gesendet.clear()
        win._read_only = True
        win._on_zone_changed("The Coast")
        assert not any(getattr(j, "pinned", False) for j in gesendet)
    finally:
        _zu(win)


def test_the_pinned_fetch_does_not_count_as_a_refresh_mode_tick(qapp, monkeypatch) -> None:
    """Der Takt gehört der offenen Ansicht (§_note_refresh_mode_job_done)."""
    win, _ = _fenster(monkeypatch)
    try:
        win._set_pinned_character(PINNED)
        gezaehlt: list[bool] = []
        monkeypatch.setattr(win, "_note_refresh_mode_job_done", lambda: gezaehlt.append(True))
        win._on_character_items(PINNED, [], False)      # pinned-Job: silent=False
        assert gezaehlt == []
    finally:
        _zu(win)


def test_the_worker_keeps_the_status_line_quiet_for_a_pinned_fetch(qapp, monkeypatch) -> None:
    worker = ApiWorker()
    item = Item.model_validate({"typeLine": "Chaos Orb", "frameType": 5})
    monkeypatch.setattr(worker.client, "get_character_items", lambda name: (52, 1, [item]))
    status: list[str] = []
    worker.status.connect(status.append)
    ergebnis: list = []
    worker.character_items_loaded.connect(lambda name, items, silent: ergebnis.append(silent))
    worker._dispatch(FetchCharacterItemsJob(PINNED, pinned=True))
    assert status == []
    assert ergebnis == [False]          # zählt nicht als Takt (§4.65)
    worker.client.close()


def test_login_loads_the_pin_of_that_account_and_fetches_it(qapp, monkeypatch) -> None:
    """Beim Login steht das Konto fest: Fixierung laden und einmal abrufen,
    damit die XP-Basis vor dem ersten Zonenwechsel steht."""
    einstellungen = _settings()
    einstellungen.setValue(MainWindow._PIN_CHARACTER_KEY, PINNED)
    einstellungen.setValue(MainWindow._PIN_ACCOUNT_KEY, "PeterM")
    einstellungen.sync()
    win = MainWindow()
    gesendet: list = []
    monkeypatch.setattr(win.worker, "submit", gesendet.append)
    try:
        win._on_logged_in("PeterM")
        assert win._pinned_character == PINNED
        assert [j.name for j in gesendet if getattr(j, "pinned", False)] == [PINNED]
    finally:
        _zu(win)


# --- Watchlist in der Liga des Angepinnten (Peter, 2026-12-13) ---------------

def _orbs(anzahl: int) -> list[Item]:
    return [Item(typeLine="Orb of Alchemy", stackSize=anzahl)]


def test_the_watchlist_counts_in_the_league_of_the_pinned_character(qapp, monkeypatch) -> None:
    """Bild vom 2026-12-13: 3 461 Alchemy aus Standard neben dem
    Covens-Charakter, weil oben Standard gewählt war."""
    win, _ = _fenster(monkeypatch)
    try:
        covens = Character.model_validate({"name": PINNED, "class": "Witch", "level": 54,
                                           "league": "Covens"})
        win._all_characters = [covens, _char(OTHER)]
        win._items = {"Standard": {"t1": _orbs(3461)}, "Covens": {"c1": _orbs(34)}}
        win._stash_trees = {"Covens": [], "Standard": []}
        win._current_league = "Standard"
        win._toggle_favourite("Orb of Alchemy")
        assert [z.total for z in win.leveling.favourites.rows()] == [3461]
        assert win.leveling.favourites_league.isHidden()

        win._set_pinned_character(PINNED)
        assert [z.total for z in win.leveling.favourites.rows()] == [34]
        assert not win.leveling.favourites_league.isHidden()
        assert win.leveling.favourites_league.text() == "League: Covens"
        # Aufgenommen wird in die gezeigte Liste, das Menü nennt ihre Liga.
        menu = QMenu()
        win._add_favourite_action(menu, _orbs(1)[0])
        assert menu.actions()[0].text().endswith('"Orb of Alchemy" in Covens')

        win._current_league = "Covens"                 # oben dieselbe Liga
        win._update_favourites()
        assert win.leveling.favourites_league.isHidden()

        win._current_league = "Standard"
        win._set_pinned_character(None)               # zurück zur Auswahl
        assert [z.total for z in win.leveling.favourites.rows()] == [3461]
        assert win.leveling.favourites_league.isHidden()
    finally:
        _zu(win)


def test_completeness_is_judged_by_the_tabs_of_that_league(qapp, monkeypatch) -> None:
    """Das ≥ hängt an den Fächern der gezählten Liga, nicht der gewählten."""
    from poe_view.api.models import StashTab
    win, _ = _fenster(monkeypatch)
    try:
        covens = Character.model_validate({"name": PINNED, "class": "Witch", "level": 54,
                                           "league": "Covens"})
        win._all_characters = [covens]
        fach = StashTab.model_validate({"id": "c1", "name": "Loot", "type": "NormalStash"})
        fach2 = StashTab.model_validate({"id": "c2", "name": "More", "type": "NormalStash"})
        win._stash_trees = {"Covens": [fach, fach2]}
        win._items = {"Covens": {"c1": _orbs(34)}}
        win._current_league = "Standard"
        win._leaf_stashes = []                        # Standard: nichts bekannt
        assert win._league_fully_loaded("Covens") is False
        win._items["Covens"]["c2"] = []
        assert win._league_fully_loaded("Covens") is True
    finally:
        _zu(win)
