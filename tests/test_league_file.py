"""Was mehrere Module brauchen: eine Datei je Konto mit Einträgen je Liga, und
die Auswahl der Liga (ARCHITEKTUR §4.98)."""

import pytest
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from poe_view.extras.api import LeagueChoice, league_file

NAME, KONTO = "probe", "TestAccount#1234"


def test_each_league_keeps_what_the_others_do_not_touch() -> None:
    assert league_file.load(NAME, KONTO, "A") == {} and league_file.leagues(NAME, KONTO) == []
    assert league_file.put(NAME, KONTO, "A", {"eins": 1, "zwei": 2})
    assert league_file.put(NAME, KONTO, "B", {"eins": 3})
    assert league_file.put(NAME, KONTO, "A", {"zwei": 4})
    assert league_file.load(NAME, KONTO, "A") == {"eins": 1, "zwei": 4}
    assert league_file.load(NAME, KONTO, "B") == {"eins": 3}
    assert league_file.leagues(NAME, KONTO) == ["A", "B"]
    assert league_file.load(NAME, "Other#1", "A") == {}


@pytest.mark.parametrize("inhalt", ["{halb", "[1]"])
def test_an_unreadable_file_is_never_overwritten(inhalt) -> None:
    league_file.put(NAME, KONTO, "A", {"eins": 1})
    pfad = league_file.path(NAME, KONTO)
    pfad.write_text(inhalt, encoding="utf-8")
    assert league_file.leagues(NAME, KONTO) is None and league_file.load(NAME, KONTO, "A") == {}
    assert not league_file.put(NAME, KONTO, "A", {"eins": 2})
    assert pfad.read_text(encoding="utf-8") == inhalt


def test_a_failed_write_is_reported(monkeypatch) -> None:
    monkeypatch.setattr(league_file, "write_json", lambda *a: (_ for _ in ()).throw(OSError()))
    assert not league_file.put(NAME, KONTO, "A", {"eins": 1})


@pytest.fixture
def auswahl(qapp):
    stand = {"liga": "Covens"}
    fenster, schild = QWidget(), QLabel("League:")
    box = LeagueChoice(lambda: stand["liga"], schild)
    aufbau = QVBoxLayout(fenster)
    aufbau.addWidget(schild)
    aufbau.addWidget(box)
    box.stand, box.fenster, box.schild = stand, fenster, schild
    return box


def _texte(box: LeagueChoice) -> list[str]:
    return [box.itemText(i) for i in range(box.count())]


def test_the_league_being_played_comes_first_and_is_followed(auswahl) -> None:
    gemeldet = []
    auswahl.currentIndexChanged.connect(gemeldet.append)
    auswahl.fill(["Allflame", "Covens", "Allflame", "Standard"])
    assert _texte(auswahl) == ["Covens", "Allflame", "Standard"] and auswahl.league() == "Covens"
    auswahl.stand["liga"] = "Standard"
    assert auswahl.league() == "Standard"
    auswahl.fill(["Allflame", "Covens", "Standard"])
    assert _texte(auswahl) == ["Standard", "Allflame", "Covens"] and gemeldet == []


def test_a_chosen_league_stays_until_it_is_gone(auswahl) -> None:
    auswahl.fill(["Allflame", "Standard"])
    auswahl.setCurrentIndex(2)
    auswahl.stand["liga"] = "Next"
    auswahl.fill(["Allflame", "Covens", "Standard"])
    assert auswahl.league() == "Standard" and auswahl.currentIndex() == 3
    auswahl.fill(["Allflame"])
    assert auswahl.league() == "Next"


def test_with_one_league_there_is_nothing_to_choose(auswahl) -> None:
    auswahl.fill([])
    assert auswahl.isHidden() and auswahl.schild.isHidden()
    auswahl.fill(["Standard"])
    assert not auswahl.isHidden() and not auswahl.schild.isHidden()
    auswahl.stand["liga"] = ""
    auswahl.fill(["?"], "All leagues", {"?": "Unknown league"})
    assert _texte(auswahl) == ["All leagues", "Unknown league"] and auswahl.league() == ""
    auswahl.setCurrentIndex(1)
    assert auswahl.league() == "?"
