"""Modul-Fenster öffnen sich von selbst (ARCHITEKTUR §4.95). Dass es die
echten Module tun, prüft das Extras-Repo (``tests/test_windows.py``)."""

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QDialog, QMessageBox, QWidget

from poe_view import extras
from poe_view.extras import Extra, ExtraArea, ExtraContext, ZoneChange, auto_open, loader
from poe_view.extras.auto_open import AutoOpen, covers_game, show_window

HEIM, HIDEOUT, MAP = "ProbeTown", "HideoutBackstreet", "MapWorldsPort"


@pytest.fixture
def spiel(monkeypatch):
    """``spiel(QRect)``: Dort liegt das Spielfenster, ``None`` = keins."""
    def setzen(rect: QRect | None) -> None:
        monkeypatch.setattr(auto_open, "game_window_rect", lambda: rect)
    setzen(None)
    return setzen


class _Probe:
    """Ein Modul mit Gebiet, das nur mitschreibt."""

    def __init__(self, monkeypatch, key: str = "probe", an: bool = True, **mehr) -> None:
        self.geoeffnet: list[ExtraContext] = []
        self.fenster = None
        self.extra = Extra(key=key, title=key, tooltip="", description="", close=lambda: None,
                           open=mehr.pop("open", self.geoeffnet.append),
                           area=ExtraArea("Probe Town", mehr.pop("area_id", HEIM), **mehr), window=lambda: self.fenster)
        monkeypatch.setattr(loader, "loaded", lambda: [self.extra])
        if an:
            extras.set_switch(auto_open.switch_of(self.extra).key, True)
        self.auto = AutoOpen()

    def geh(self, *zonen: str) -> int:
        for zone in zonen:
            self.auto.entered(ExtraContext(parent=None, client_log_path=lambda: None),
                              ZoneChange(zone, zone, "", 70))
        return len(self.geoeffnet)


def test_it_opens_quietly_and_only_when_switched_on(monkeypatch) -> None:
    probe = _Probe(monkeypatch, an=False)
    assert probe.geh(HEIM) == 0
    # Eingeschaltet, während man da ist: Die nächste Ankunft zählt.
    extras.set_switch(auto_open.switch_of(probe.extra).key, True)
    assert probe.geh(HIDEOUT) == 0 and probe.geh(HEIM.upper()) == 1
    assert probe.geoeffnet[0].quiet and not ExtraContext(None, lambda: None).quiet
    extras.set_enabled("probe", False)
    assert probe.geh(MAP, HEIM) == 1


def test_commuting_is_no_new_arrival_but_playing_elsewhere_is(monkeypatch) -> None:
    probe = _Probe(monkeypatch, includes=lambda area_id: area_id == "probe_cellar")
    assert probe.geh(HEIM, HIDEOUT, HEIM, "Probe_Cellar", HEIM, "", HEIM) == 1
    assert probe.geh(MAP, HIDEOUT, HEIM) == 2


def test_an_area_can_be_many_places(monkeypatch) -> None:
    """Wie beim Atlas: Von Karte zu Karte ist man schon da."""
    probe = _Probe(monkeypatch, area_id=lambda area_id: area_id.startswith("mapworlds"))
    assert probe.geh(HEIM, HIDEOUT) == 0
    assert probe.geh(MAP, HIDEOUT, "MapWorldsCage", MAP) == 1
    assert probe.geh(HEIM, MAP) == 2


def test_an_open_window_is_left_alone(monkeypatch, qapp) -> None:
    probe = _Probe(monkeypatch)
    probe.fenster = QWidget()
    probe.fenster.show()
    assert probe.geh(HEIM) == 0
    probe.fenster.close()
    assert probe.geh(HIDEOUT, HEIM) == 0 and probe.geh(MAP, HEIM) == 1


def test_a_crash_stops_nobody_and_asks_nothing(monkeypatch, caplog) -> None:
    def kaputt(context) -> None:
        raise RuntimeError("kaputt")
    probe = _Probe(monkeypatch, open=kaputt)
    probe.geh(HEIM)
    assert "Extra probe: von selbst öffnen" in caplog.text


def test_a_crash_while_naming_its_area_stops_nobody_either(monkeypatch, caplog) -> None:
    def kaputt(area_id: str) -> bool:
        raise RuntimeError("kaputt")
    probe = _Probe(monkeypatch, includes=kaputt)
    assert probe.geh(MAP, HEIM) == 1
    assert "Extra probe: von selbst öffnen" in caplog.text


def test_a_failed_quiet_opening_shows_no_message(monkeypatch, tmp_path) -> None:
    gesagt = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: gesagt.append(a))

    def kaputt(context) -> None:
        raise RuntimeError("kaputt")
    datei = loader.ExtraFile(**{**{n: "" for n in loader.ExtraFile._fields}, "key": "probe",
                                "path": tmp_path / "probe.pvx"})
    extra = loader._geschuetzt(Extra(key="probe", title="", tooltip="", description="",
                                     open=kaputt, close=lambda: None), datei)
    extra.open(ExtraContext(None, lambda: None, quiet=True))
    assert gesagt == []
    extra.open(ExtraContext(None, lambda: None))
    assert len(gesagt) == 1


def _fenster(rect: QRect | None, parent=None) -> QDialog:
    dialog = QDialog(parent)
    dialog.resize(300, 200)
    if rect is not None:
        dialog.setGeometry(rect)
    return dialog


def test_a_window_over_the_game_only_goes_to_the_taskbar(qapp, spiel) -> None:
    spiel(QRect(0, 0, 400, 600))
    leise, laut = (ExtraContext(None, lambda: None, quiet=q) for q in (True, False))
    for rect, minimiert in ((QRect(100, 100, 300, 200), True), (QRect(390, 100, 300, 200), False)):
        dialog = _fenster(rect)
        show_window(dialog, leise)
        assert dialog.isVisible() and dialog.isMinimized() == minimiert
        # Beides zusammen zeigt Windows nicht minimiert (FALLSTRICKE #141).
        assert dialog.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating) != minimiert
        # Aus dem Menü gerufen kommt es immer nach vorn.
        show_window(dialog, laut)
        assert not dialog.isMinimized()
        dialog.close()
    spiel(None)
    assert not covers_game(_fenster(QRect(100, 100, 300, 200)))


def test_the_place_is_known_before_the_window_is_shown(qapp, spiel) -> None:
    spiel(QRect(0, 0, 400, 600))
    # Ohne gemerkten Platz kommt es mitten auf das Hauptfenster.
    haupt = QWidget()
    haupt.setGeometry(450, 100, 300, 300)
    assert not covers_game(_fenster(None, haupt))
    haupt.move(20, 100)
    assert covers_game(_fenster(None, haupt))
    # Maximiert zählt der ganze Bildschirm, nicht die Größe dahinter.
    gross = _fenster(QRect(450, 100, 300, 200))
    assert not covers_game(gross)
    gross.setWindowState(Qt.WindowState.WindowMaximized)
    assert covers_game(gross)


def test_the_settings_offer_it_first(monkeypatch, qapp) -> None:
    from poe_view.ui.main_window import MainWindow
    probe = _Probe(monkeypatch)
    win = MainWindow()
    try:
        assert win._extra_rows()[0].switches[0] == (
            "extras/probe/open_on_enter", "Open its window when I enter Probe Town", True)
    finally:
        win.close()
    assert probe.geoeffnet == []
