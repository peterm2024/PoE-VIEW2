"""Der GO-Knopf für /kills (§go_button).

Peter, 2026-12-21: "...einen grünen Button 'Go' unter dem Mauscursor
platzieren, welcher das kills an PoE sendet" — nur solange die Zone XP
bringt (und im Blood Aqueduct), ab Werk aus, weg,
sobald die Maus ihn verlässt."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from poe_view.ui import go_button, kills_reminder
from poe_view.ui.go_button import GoButton, wanted


# --- Wann er erscheint -------------------------------------------------------------
# Peter: "nach Abschluss der Kampagne werden die Akt-Zonen bis auf Blood
# Aqueduct ignoriert" — erkannt daran, "ob der Char jemals in den Karui
# Shores war".

def test_during_the_campaign_every_act_zone() -> None:
    assert wanted("1_1_2", campaign_done=False)            # The Coast
    assert wanted("2_10_1", campaign_done=False)


def test_after_the_campaign_no_act_zones_but_the_blood_aqueduct() -> None:
    assert not wanted("1_1_2", campaign_done=True)
    assert not wanted("2_10_1", campaign_done=True)
    assert wanted(go_button.BLOOD_AQUEDUCT, campaign_done=True)


def test_maps_and_the_rest_always() -> None:
    """Auch ohne Erfahrung (Stufe 100): die Kills-Statistik gilt trotzdem."""
    for kennung in ("MapWorldsAncientCity", "MapSideAreaX", "Delve_Main",
                    "Labyrinth_1", "HeistMine"):
        assert wanted(kennung, campaign_done=True)


# --- Der Knopf ------------------------------------------------------------------------

@pytest.fixture
def knopf(qapp):
    gesendet: list[bool] = []
    fehler: list[str] = []
    offen = {"gong": True}
    antwort = {"grund": ""}

    def senden() -> str:
        gesendet.append(True)
        return antwort["grund"]

    k = GoButton(senden, lambda: offen["gong"], fehler.append)
    k.gesendet, k.fehler, k.offen, k.antwort = gesendet, fehler, offen, antwort
    yield k
    k.vanish()
    k.close()
    k.deleteLater()


def test_it_sits_centred_under_the_mouse(knopf) -> None:
    knopf.pop(QPoint(1000, 600))
    assert knopf.isVisible()
    assert knopf.geometry().center().x() in (999, 1000, 1001)
    assert knopf.geometry().center().y() in (599, 600, 601)
    assert knopf.height() == go_button.HOEHE


def test_it_stays_inside_the_screen(knopf) -> None:
    assert go_button._inside(QPoint(-50, -50), QRect(0, 0, 1920, 1080)) == QPoint(0, 0)
    ecke = go_button._inside(QPoint(1900, 1070), QRect(0, 0, 1920, 1080))
    assert ecke.x() + go_button.BREITE == 1920 and ecke.y() + go_button.HOEHE == 1080


def test_in_the_loading_screen_it_follows_the_mouse(knopf, monkeypatch) -> None:
    """Er kommt, bevor die Karte zu sehen ist (§zone_watcher); eine
    Bewegung dort ist noch keine Absage."""
    uhr = [1000.0]
    monkeypatch.setattr(go_button.time, "monotonic", lambda: uhr[0])
    knopf.pop(QPoint(1000, 600))
    knopf._pruefen(QPoint(400, 400))
    assert knopf.isVisible() and abs(knopf.geometry().center().x() - 400) <= 1
    knopf._pruefen(QPoint(420, 400))            # auch auf dem Knopf: bleibt mittig
    assert abs(knopf.geometry().center().x() - 420) <= 1
    uhr[0] += go_button.FOLGT_S
    knopf._pruefen(QPoint(430, 400))
    assert knopf.isVisible() and abs(knopf.geometry().center().x() - 420) <= 1
    knopf._pruefen(QPoint(600, 400))
    assert not knopf.isVisible()


def test_the_question_does_not_follow(knopf) -> None:
    knopf._ready = lambda: False
    knopf.pop(QPoint(1000, 600))
    QTest.mouseClick(knopf, Qt.MouseButton.LeftButton)
    assert knopf.text().startswith("No mods visible")
    knopf._pruefen(QPoint(700, 400))
    assert not knopf.isVisible()


def test_without_the_gong_window_it_does_not_follow(knopf) -> None:
    knopf.pop(QPoint(1000, 600))
    knopf.offen["gong"] = False
    knopf._pruefen(QPoint(700, 400))
    assert not knopf.isVisible()


@pytest.fixture
def weiter(knopf):
    gereicht: list[tuple[str, bool]] = []
    knopf._pass_on = lambda taste, unten: gereicht.append((taste, unten))
    knopf.pop(QPoint(1000, 600))
    return gereicht


@pytest.mark.parametrize("taste, name", [(Qt.MouseButton.RightButton, "right"),
                                         (Qt.MouseButton.MiddleButton, "middle"),
                                         (Qt.MouseButton.XButton1, "x1"),
                                         (Qt.MouseButton.XButton2, "x2")])
def test_other_mouse_buttons_reach_the_game(knopf, weiter, taste, name) -> None:
    """Peter, 2026-12-28: "in meinem Fall funktioniert das mit dem Map
    umschalten nicht, da das auf einer Maustaste liegt"."""
    QTest.mousePress(knopf, taste)
    assert weiter == [(name, True)]
    QTest.mouseRelease(knopf, taste)
    assert weiter == [(name, True), (name, False)]
    assert knopf.isVisible() and knopf.gesendet == []
    QTest.mouseDClick(knopf, taste)             # auch schnell hintereinander
    QTest.mouseRelease(knopf, taste)
    assert weiter == [(name, True), (name, False)] * 2


def test_the_left_button_stays_ours(knopf, weiter) -> None:
    QTest.mouseDClick(knopf, Qt.MouseButton.LeftButton)
    assert weiter == []
    knopf.gesendet.clear()
    knopf.pop(QPoint(1000, 600))
    QTest.mouseClick(knopf, Qt.MouseButton.LeftButton)
    assert weiter == [] and knopf.gesendet == [True]


def test_it_waits_for_the_release_and_never_leaves_a_button_held(knopf, weiter, monkeypatch) -> None:
    knopf._folgt_bis = float("-inf")
    QTest.mousePress(knopf, Qt.MouseButton.XButton1)
    knopf._pruefen(QPoint(1200, 600))
    assert knopf.isVisible()
    knopf.vanish()                              # etwa: Gong-Fenster beantwortet
    assert weiter == [("x1", True), ("x1", False)]
    QTest.mouseRelease(knopf, Qt.MouseButton.XButton1)
    knopf.vanish()
    assert len(weiter) == 2


def test_the_window_hands_the_buttons_to_the_game(qapp, monkeypatch) -> None:
    from poe_view.ui import main_window
    gereicht = []
    monkeypatch.setattr(main_window, "pass_mouse", lambda *was: gereicht.append(was))
    win, _ = _hauptfenster(monkeypatch)
    try:
        win._set_go_on(True)
        win._maybe_pop_go_button("1_1_2")
        QTest.mouseClick(win._go_button, Qt.MouseButton.MiddleButton)
        assert gereicht == [("middle", True), ("middle", False)]
    finally:
        _zu(win)


def test_it_stays_until_the_mouse_leaves_it(knopf, monkeypatch) -> None:
    """Peter, 2026-12-29: "Sobald sich die Maus außerhalb des Buttons
    befindet, verschwindet dieser"."""
    monkeypatch.setattr(go_button, "FOLGT_S", 0.0)
    for drin, draussen in (("topLeft", QPoint(-1, 0)), ("topLeft", QPoint(0, -1)),
                           ("bottomRight", QPoint(1, 0)), ("bottomRight", QPoint(0, 1))):
        knopf.pop(QPoint(1000, 600))
        ecke = getattr(knopf.geometry(), drin)()
        knopf._pruefen(ecke)
        assert knopf.isVisible()
        knopf._pruefen(ecke + draussen)
        assert not knopf.isVisible()
    assert knopf.gesendet == []


def test_it_goes_with_the_gong_window(knopf) -> None:
    knopf.pop(QPoint(1000, 600))
    knopf.offen["gong"] = False
    knopf._pruefen(QPoint(1000, 600))
    assert not knopf.isVisible()


def test_a_click_sends_on_press_and_vanishes_on_release(knopf) -> None:
    """Wie der Delve-Ring: Weg beim Drücken hieße, das Spiel bekommt das
    Loslassen — einen halben Klick."""
    knopf.pop(QPoint(1000, 600))
    QTest.mousePress(knopf, Qt.MouseButton.LeftButton)
    assert knopf.gesendet == [True]
    assert knopf.isVisible()
    knopf._folgt_bis = float("-inf")
    knopf._pruefen(QPoint(1300, 600))                # beim Drücken hinausgerutscht: bleibt
    assert knopf.isVisible()
    QTest.mouseRelease(knopf, Qt.MouseButton.LeftButton)
    assert not knopf.isVisible()
    assert knopf.gesendet == [True]                  # genau ein /kills


# --- "No mods visible, go anyway?" (Peter, 2026-12-28) ------------------------------

@pytest.fixture
def fragend(knopf):
    """In einer Karte: ``sichtbar`` sagt, ob das Bild Mods zeigt."""
    knopf.sichtbar, knopf.bilder = [False], []

    def bereit() -> bool:
        knopf.bilder.append(len(knopf.gesendet))
        return knopf.sichtbar[0]

    knopf._ready = bereit
    knopf.pop(QPoint(1000, 600))
    return knopf


def test_without_mods_the_first_click_asks_instead_of_sending(fragend) -> None:
    QTest.mouseClick(fragend, Qt.MouseButton.LeftButton)
    assert fragend.isVisible() and fragend.gesendet == []
    assert fragend.text() == "No mods visible,\ngo anyway?"
    from PySide6.QtGui import QColor
    bild = fragend.grab().toImage()
    assert bild.pixelColor(1, go_button.HOEHE // 2) == QColor(go_button.FARBE_FRAGE)


def test_the_second_click_sends_with_a_new_picture(fragend) -> None:
    """Ein Bild je Klick, und erst das Bild, dann ``/kills``."""
    QTest.mouseClick(fragend, Qt.MouseButton.LeftButton)
    fragend.sichtbar[0] = True                       # Übersichtskarte eingeblendet
    QTest.mouseClick(fragend, Qt.MouseButton.LeftButton)
    assert fragend.bilder == [0, 0] and fragend.gesendet == [True]
    assert not fragend.isVisible()


def test_go_anyway_sends_without_mods(fragend) -> None:
    QTest.mouseClick(fragend, Qt.MouseButton.LeftButton)
    QTest.mouseClick(fragend, Qt.MouseButton.LeftButton)
    assert fragend.gesendet == [True] and not fragend.isVisible()


def test_a_double_click_does_not_answer_the_question(fragend) -> None:
    QTest.mousePress(fragend, Qt.MouseButton.LeftButton)
    QTest.mouseRelease(fragend, Qt.MouseButton.LeftButton)
    ereignis = QMouseEvent(QEvent.Type.MouseButtonDblClick, QPointF(5, 5), QPointF(1000, 600),
                           Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(fragend, ereignis)
    QTest.mouseRelease(fragend, Qt.MouseButton.LeftButton)
    assert fragend.gesendet == [] and fragend.isVisible()


def test_the_question_stays_under_the_mouse_and_goes_with_it(fragend) -> None:
    druck = fragend.mapFromGlobal(QPoint(1060, 600))          # am Rand geklickt
    QTest.mouseClick(fragend, Qt.MouseButton.LeftButton, pos=druck)
    assert fragend.width() == go_button.BREITE_FRAGE
    assert abs(fragend.geometry().center().x() - 1060) <= 1
    fragend._pruefen(QPoint(1180, 600))
    assert fragend.isVisible()
    fragend._pruefen(QPoint(1200, 600))
    assert not fragend.isVisible()


def test_the_next_map_starts_green_again(fragend) -> None:
    QTest.mouseClick(fragend, Qt.MouseButton.LeftButton)
    fragend.vanish()
    fragend.pop(QPoint(1000, 600))
    assert fragend.text() == "GO >>" and fragend.width() == go_button.BREITE


def test_after_a_sent_map_the_question_stays_again(fragend) -> None:
    fragend.sichtbar[0] = True
    QTest.mouseClick(fragend, Qt.MouseButton.LeftButton)
    fragend.sichtbar[0] = False
    fragend.pop(QPoint(1000, 600))
    QTest.mouseClick(fragend, Qt.MouseButton.LeftButton)
    assert fragend.isVisible() and fragend.gesendet == [True]


def test_a_refused_send_is_reported(knopf) -> None:
    knopf.antwort["grund"] = "Path of Exile is not in front"
    knopf.pop(QPoint(1000, 600))
    QTest.mouseClick(knopf, Qt.MouseButton.LeftButton)
    assert knopf.fehler == ["Path of Exile is not in front"]


def test_it_never_takes_the_focus_from_the_game(knopf) -> None:
    assert knopf.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    assert knopf.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert knopf.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


def test_it_reads_go(knopf) -> None:
    from PySide6.QtGui import QColor
    knopf.pop(QPoint(1000, 600))
    bild = knopf.grab().toImage()
    assert bild.pixelColor(1, go_button.HOEHE // 2) == QColor(go_button.FARBE)
    assert bild.pixelColor(go_button.RAHMEN_PX + 3, go_button.RAHMEN_PX + 3) == QColor("#000000")


# --- Im Gong-Fenster und im Hauptfenster ------------------------------------------------

def test_the_gong_window_offers_it(qapp) -> None:
    fenster = kills_reminder.KillsReminder()
    try:
        gemeldet: list[bool] = []
        fenster.go_toggled.connect(gemeldet.append)
        fenster.pop("The Coast", go=False)
        assert not fenster.go_check.isHidden()
        fenster.go_check.setChecked(True)
        assert gemeldet == [True]
        fenster.pop("The Coast", late=True, go=True)
        assert fenster.go_check.isHidden()            # gelb: man entscheidet selbst
        fenster.pop("The Coast")
        assert fenster.go_check.isHidden()            # ohne Angabe nicht
    finally:
        fenster.close()


def _hauptfenster(monkeypatch):
    from poe_view.ui.main_window import MainWindow
    win = MainWindow()
    monkeypatch.setattr(win.worker, "submit", lambda job: None)
    monkeypatch.setattr(kills_reminder, "game_window_rect", lambda: QRect(0, 0, 2560, 1440))
    gesendet: list[bool] = []
    monkeypatch.setattr("poe_view.ui.main_window.send_kills",
                        lambda: gesendet.append(True) or "")
    win._kills_reminder_popup().pop("The Coast", go=win._go_on)
    return win, gesendet


def _zu(win) -> None:
    if win._kills_popup is not None:
        win._kills_popup.close()
    win.worker.stop()
    win.worker.wait(5000)
    win.close()


def test_off_until_switched_on_and_then_remembered(qapp, monkeypatch) -> None:
    """Peter, 2026-12-28: "doch besser, sich den Zustand des Go-Häkchens zu
    merken". Mit ihm läuft auch die Taste für Karten wieder an."""
    win, _ = _hauptfenster(monkeypatch)
    try:
        win._maybe_pop_go_button("1_1_2")
        assert win._go_button is None
        win._kills_popup.go_check.setChecked(True)        # im Gong-Fenster eingeschaltet
        win._maybe_pop_go_button("1_1_2")
        assert win._go_button is not None and win._go_button.isVisible()
    finally:
        _zu(win)
    neu, _ = _hauptfenster(monkeypatch)
    try:
        assert neu._go_on and neu._map_key._takt.isActive() and neu._map_key._key == "^"
        neu._maybe_pop_go_button("1_1_2")
        assert neu._go_button.isVisible()
        neu._set_go_on(False)
    finally:
        _zu(neu)
    aus, _ = _hauptfenster(monkeypatch)
    try:
        assert not aus._go_on and not aus._map_key._takt.isActive()
    finally:
        _zu(aus)


def test_after_karui_shores_act_zones_get_no_button(qapp, monkeypatch) -> None:
    win, _ = _hauptfenster(monkeypatch)
    try:
        win._current_character_name = "WitchOfPeter"
        win._set_go_on(True)
        win._maybe_pop_go_button("2_10_1")
        assert win._go_button.isVisible()                    # noch in der Kampagne
        win._go_button.vanish()
        win._note_campaign_done(go_button.KARUI_SHORES)
        win._maybe_pop_go_button("2_10_1")
        assert not win._go_button.isVisible()
        win._maybe_pop_go_button(go_button.BLOOD_AQUEDUCT)
        assert win._go_button.isVisible()
        win._go_button.vanish()
        win._maybe_pop_go_button("MapWorldsAncientCity")
        assert win._go_button.isVisible()
    finally:
        _zu(win)


def test_the_campaign_is_remembered_per_character(qapp, monkeypatch) -> None:
    """Über einen Neustart, und nur für den, der in den Karui Shores war."""
    win, _ = _hauptfenster(monkeypatch)
    try:
        win._current_character_name = "WitchOfPeter"
        win._note_campaign_done("2_8_town")                  # andere Stadt: nichts
        assert win._campaign_done() == set()
        win._note_campaign_done(go_button.KARUI_SHORES)
    finally:
        _zu(win)
    neu, _ = _hauptfenster(monkeypatch)
    try:
        assert neu._campaign_done() == {"WitchOfPeter"}
        neu._current_character_name = "Demo Ranger"
        neu._set_go_on(True)
        neu._maybe_pop_go_button("2_10_1")
        assert neu._go_button.isVisible()                    # Demo Ranger: noch Kampagne
    finally:
        _zu(neu)


def test_entering_karui_shores_is_noted_on_the_zone_change(qapp, monkeypatch) -> None:
    import types
    win, _ = _hauptfenster(monkeypatch)
    try:
        win._current_character_name = "WitchOfPeter"
        win._zone_watcher = types.SimpleNamespace(
            last_area_id=go_button.KARUI_SHORES, last_area_level=69, last_area_seed="1",
            last_instance_id="")
        monkeypatch.setattr(win, "_refresh_open_zone_table", lambda: None)
        win._on_zone_changed("Karui Shores")
        assert win._campaign_done() == {"WitchOfPeter"}
    finally:
        win._zone_watcher = None
        _zu(win)


def test_no_character_no_note(qapp, monkeypatch) -> None:
    win, _ = _hauptfenster(monkeypatch)
    try:
        win._note_campaign_done(go_button.KARUI_SHORES)
        assert win._campaign_done() == set()
    finally:
        _zu(win)


def test_no_button_without_a_running_game(qapp, monkeypatch) -> None:
    win, _ = _hauptfenster(monkeypatch)
    monkeypatch.setattr(kills_reminder, "game_window_rect", lambda: None)
    try:
        win._set_go_on(True)
        win._maybe_pop_go_button("1_1_2")
        assert win._go_button is None
    finally:
        _zu(win)


def test_the_click_sends_kills_to_the_game(qapp, monkeypatch) -> None:
    win, gesendet = _hauptfenster(monkeypatch)
    try:
        win._set_go_on(True)
        win._maybe_pop_go_button("1_1_2")
        QTest.mouseClick(win._go_button, Qt.MouseButton.LeftButton)
        assert gesendet == [True]
        assert not win._go_button.isVisible()
    finally:
        _zu(win)


def test_switching_it_off_removes_a_shown_button(qapp, monkeypatch) -> None:
    win, _ = _hauptfenster(monkeypatch)
    try:
        win._set_go_on(True)
        win._maybe_pop_go_button("1_1_2")
        win._set_go_on(False)
        assert not win._go_button.isVisible()
    finally:
        _zu(win)


def test_the_settings_dialog_offers_it(qapp) -> None:
    from poe_view.ui.settings_dialog import SettingsDialog
    dialog = SettingsDialog([], [], False, "", go_on=True)
    assert dialog.result_go_on()
    dialog._go_check.setChecked(False)
    assert not dialog.result_go_on()
    dialog.deleteLater()
