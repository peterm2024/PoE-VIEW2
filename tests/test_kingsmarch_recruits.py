"""Raulfs Arbeiterliste lesen und bewerten (§4.84).

Peters Bildschirmfotos liegen nicht im Repo. Die Bilder hier zeichnet
``_bild`` aus denselben Vorlagen, mit denen verglichen wird: Geprüft wird
der Weg vom Bild zum Ergebnis, nicht, ob die Vorlagen dem Spiel gleichen
(das tut ``tools/make_worker_patterns.py`` an den echten Bildern).
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from poe_view import config, extras
from poe_view.extras import kingsmarch
from poe_view.extras.kingsmarch import recruit_log as rl
from poe_view.extras.kingsmarch import recruit_panel as rp
from poe_view.extras.kingsmarch import recruits as r
from poe_view.extras.kingsmarch import workers as w
from poe_view.extras.kingsmarch.recruits import Recruit, Skill
from poe_view.extras.kingsmarch.worker_patterns import (JOB_PATTERNS, RANK_PATTERNS,
                                                               STATION_PATTERNS)
from poe_view.services import delve_digits, delve_ocr
from poe_view.ui import game_capture as gc
from poe_view.ui.theme import DASH_OK

PAPIER, TINTE = 150, 20
LINKS = 605


def _muster(ziffer: str):
    """13 Zeilen hoch, die 1 wie im Spiel niedriger."""
    hoch = 12 if ziffer == "1" else 13
    return next(m for m in delve_digits.PATTERNS[ziffer] if len(m[1]) == hoch)


def _ziffer(maler, ziffer: str, x: int, y: int) -> int:
    breite, zeilen = _muster(ziffer)
    for j, bits in enumerate(zeilen):
        for i in range(breite):
            if bits >> (breite - 1 - i) & 1:
                maler.fillRect(x + i, y + j, 1, 1, _grau(TINTE))
    return x + breite


def _grau(wert: int) -> QColor:
    return QColor(wert, wert, wert)


def _zahl(maler, zahl: int, rechts: int, y: int) -> None:
    """Rechtsbündig, mit einem Punkt vor den letzten drei Ziffern."""
    text = str(zahl)
    x = rechts - sum(_muster(z)[0] + 1 for z in text) - (3 if len(text) > 3 else 0)
    for i, z in enumerate(text):
        x = _ziffer(maler, z, x, y) + 1
        if len(text) - i == 4:
            maler.fillRect(x, y + 11, 2, 2, _grau(TINTE))
            x += 3


def _bild(zeilen, links: int = LINKS, breite: int = 2560, eigene=()) -> QImage:
    """``zeilen``: Raulfs Angebot, ``eigene``: (Berufe, Lohn) der rechten Liste."""
    bild = QImage(breite, 1440, QImage.Format.Format_RGB32)
    bild.fill(_grau(30))
    maler = QPainter(bild)
    maler.fillRect(links - 20, 250, 640, 840, _grau(PAPIER))
    if eigene:
        maler.fillRect(links + 736, 250, 640, 840, _grau(PAPIER))
    alle = [(links, 0, i, *z) for i, z in enumerate(zeilen)]
    alle += [(links + 756, 40, i, skills, None, lohn) for i, (skills, lohn) in enumerate(eigene)]
    for rand, strich_ab, nummer, skills, kosten, lohn in alle:
        y = r._oben(nummer)
        maler.fillRect(rand + 423, y + strich_ab, 1, 80 - strich_ab, _grau(70))
        for i, (job, rang) in enumerate(skills):
            _symbol(maler, rand + 16 + round(i * 37.3), y, job, rang)
        if kosten is not None:
            _zahl(maler, kosten, rand + 545, y + 13)
        _zahl(maler, lohn, rand + 530, y + 52)
        maler.fillRect(rand + 533, y + 49, 2, 20, _grau(TINTE))       # der Schrägstrich
    maler.end()
    return bild


def _symbol(maler, x: int, y: int, job: str, rang: int) -> None:
    """Rang V bekommt den Ring und absichtlich die Zahl von IV: So las sich
    am Schiff der Rumpf neben dem "V"."""
    if rang == 5:
        maler.setPen(QPen(QColor(230, 170, 40), 5))
        maler.drawEllipse(QPointF(x + 19.3, y + 60), 15.5, 15.5)
    felder = [(i, j) for j in range(12) for i in range(12) if not (i >= 7 and j >= 6)]
    for (i, j), wert in zip(felder, JOB_PATTERNS[job]):
        for k in range(int(wert)):                              # so viele der neun Pixel
            maler.fillRect(x + 1 + 3 * i + k % 3, y + 42 + 3 * j + k // 3, 1, 1, _grau(TINTE))
    for k, wert in enumerate(RANK_PATTERNS[min(rang, 4)]):
        maler.fillRect(x + 22 + k % 13, y + 64 + k // 13, 1, 1, _grau(wert))


ZEILEN = [
    ((("Mining", 5), ("Smelting", 3)), 3842, 840),
    ((("Mapping", 2), ("Disenchanting", 1)), 2490, 1310),
    ((("Shipping", 4), ("Farming", 2), ("Mining", 1)), 504, 73),
]


EIGENE = [
    ((("Shipping", 5), ("Smelting", 4), ("Mining", 4)), 957),
    ((("Farming", 1),), 117),
]


def _als_recruits(zeilen) -> tuple[Recruit, ...]:
    return tuple(Recruit(i, tuple(Skill(*s) for s in skills), kosten, lohn)
                 for i, (skills, kosten, lohn) in enumerate(zeilen))


def test_every_job_rank_and_number_is_read() -> None:
    blatt = r.read_recruits(_bild(ZEILEN))
    assert blatt.recruits == _als_recruits(ZEILEN)
    assert blatt.row_rect(blatt.recruits[1]).topLeft().toTuple() == (LINKS, 487)


@pytest.mark.parametrize("zeilen", [ZEILEN, []])
def test_the_own_workers_beside_it_are_read_too(zeilen) -> None:
    """Auch, wenn Raulf niemanden mehr anbietet."""
    blatt = r.read_recruits(_bild(zeilen, eigene=EIGENE))
    eigene = tuple(Recruit(i, tuple(Skill(*s) for s in skills), None, lohn, own=True)
                   for i, (skills, lohn) in enumerate(EIGENE))
    assert blatt.recruits == _als_recruits(zeilen) + eigene
    assert blatt.row_rect(eigene[1]).topLeft().toTuple() == (LINKS + 756, 487)


def test_the_list_is_found_wherever_the_window_stands() -> None:
    assert r.read_recruits(_bild(ZEILEN, links=162)).left == 162


def test_another_window_height_only_changes_the_place() -> None:
    bild = _bild(ZEILEN).scaledToHeight(2880, Qt.TransformationMode.FastTransformation)
    blatt = r.read_recruits(bild)
    assert blatt.scale == 2 and blatt.recruits == _als_recruits(ZEILEN)
    assert blatt.row_rect(blatt.recruits[0]) == QRect(2 * LINKS, 780, 1166, 166)


def test_without_the_window_there_is_nothing() -> None:
    leer = QImage(2560, 1440, QImage.Format.Format_RGB32)
    leer.fill(_grau(PAPIER))
    assert r.read_recruits(leer) is None
    maler = QPainter(leer)
    maler.fillRect(900, 300, 1, 300, _grau(60))         # irgendein Strich
    maler.end()
    assert r.read_recruits(leer) is None


def test_a_damaged_digit_gives_no_number_instead_of_a_shorter_one() -> None:
    """Beim Bau wurde aus 3.842, dessen letzte Ziffern zusammenhingen, eine 3."""
    bild = _bild([((("Mining", 1),), 3842, 1310)])
    maler = QPainter(bild)
    maler.fillRect(LINKS + 525, r._oben(0) + 18, 20, 2, _grau(TINTE))       # verbindet 4 und 2
    maler.fillRect(LINKS + 533, r._oben(0) + 45, 2, 30, _grau(PAPIER))      # kein "/"
    maler.end()
    gelesen = r.read_recruits(bild).recruits[0]
    assert gelesen == Recruit(0, (Skill("Mining", 1),), None, None) and not gelesen.complete


def test_a_digit_touching_the_slash_or_a_pale_one_spoils_the_wage() -> None:
    """Umgerechnet auf 1200 Zeilen wurde aus 581 eine 58, auf 1080 aus 319 eine 119."""
    bild = _bild([((("Mining", 1),), 347, 581), ((("Mining", 1),), 347, 310)])
    maler = QPainter(bild)
    maler.fillRect(LINKS + 526, r._oben(0) + 58, 8, 2, _grau(TINTE))        # 1 hängt am "/"
    maler.end()
    y = r._oben(1)
    for x in range(LINKS + 485, LINKS + 514):               # die 3 nur noch blass
        for yy in range(y + 50, y + 68):
            if bild.pixelColor(x, yy) == _grau(TINTE) and x < _erste_luecke(bild, y + 52):
                bild.setPixelColor(x, yy, _grau(85))
    assert [w.wage for w in r.read_recruits(bild).recruits] == [None, None]


def test_a_one_as_tall_as_a_three_is_none() -> None:
    """Umgerechnet blieb von einer blassen 3 nur der senkrechte Teil."""
    bild = _bild([((("Mining", 1),), 347, 119)])
    assert r.read_recruits(bild).recruits[0].wage == 119
    maler = QPainter(bild)
    for x in range(LINKS + 485, LINKS + 530):           # jede 1 eine Zeile höher
        if bild.pixelColor(x, r._oben(0) + 52) == _grau(TINTE):
            maler.fillRect(x, r._oben(0) + 51, 1, 1, _grau(TINTE))
    maler.end()
    assert r.read_recruits(bild).recruits[0].wage is None


def _erste_luecke(bild: QImage, y: int) -> int:
    """Rechts neben der ersten Ziffer des Lohns."""
    spalten = [any(bild.pixelColor(x, yy).red() < 100 for yy in range(y, y + 13))
               for x in range(LINKS + 485, LINKS + 530)]
    return LINKS + 485 + spalten.index(False, spalten.index(True))


def test_an_unknown_symbol_is_a_question_mark_not_a_guess() -> None:
    bild = _bild([((("Mining", 1),), 347, 102)])
    maler = QPainter(bild)
    maler.fillRect(LINKS + 17, r._oben(0) + 42, 36, 36, _grau(TINTE))
    maler.end()
    assert r.read_recruits(bild).recruits[0].skills == (Skill("", None),)


def test_a_glow_around_the_symbol_does_not_hide_the_job() -> None:
    """Peter, 2026-12-27: "could not be read completely" stand an jedem Schiff
    und jeder Schaufel mit Rang IV und an der Spitzhacke mit Rang V."""
    bild = _bild([((("Farming", 4),), 1730, 319)])
    maler = QPainter(bild)
    maler.fillRect(LINKS + 17, r._oben(0) + 42, 21, 2, _grau(TINTE))        # Stück vom Ring
    maler.end()
    g = r._Grau(bild)
    abstand = r.job_distances(g, LINKS + 16, r._oben(0))[0][0]
    assert 0.12 < abstand < 0.2                         # so viel wie auf den echten Bildern
    assert r.read_recruits(bild).recruits[0].skills == (Skill("Farming", 4),)


# --- Das Workers-Fenster einer Station ---------------------------------------- #

FREI = [
    ((("Shipping", 5), ("Smelting", 4), ("Mining", 4)), 957),
    ((("Smelting", 3), ("Farming", 2), ("Shipping", 1), ("Mining", 1)), 592),
    ((("Mining", 5), ("Shipping", 3)), 366),
    ((("Farming", 4),), 319),
]
HIER = [((("Smelting", 4), ("Shipping", 2), ("Mining", 2)), 840),
        ((("Smelting", 3), ("Farming", 1)), 581)]


def _fenster(titel: str, frei=(), hier=(), versatz: int = 0) -> QImage:
    """``titel``: Beruf der Station; was es nicht gibt, wird ein fremdes Wort."""
    bild = QImage(2560, 1440, QImage.Format.Format_RGB32)
    bild.fill(_grau(30))
    maler = QPainter(bild)
    maler.fillRect(860, 230, 840, 940, _grau(PAPIER))
    muster = STATION_PATTERNS.get(titel) or STATION_PATTERNS["Disenchanting"][::-1]
    spalten = len(muster) // 9
    for k, wert in enumerate(muster):
        for n in range(int(wert)):
            maler.fillRect(1000 + k % spalten * 3 + n % 3, 247 + k // spalten * 3 + n // 3, 1, 1,
                           _grau(TINTE))
    for strich, mitte, karten in ((1470, 63.0, frei), (1054, 62.3, hier)):
        for zeile, (skills, lohn) in enumerate(karten):
            y = 349 + round(zeile * 136.75)
            maler.fillRect(strich, y + 2, 1, 38, _grau(70))
            for i, (job, rang) in enumerate(skills):
                x = strich + mitte + (i - (len(skills) - 1) / 2) * 37.3
                _symbol(maler, round(x) + versatz, y - 40, job, rang)
            _zahl(maler, lohn, strich - 59, y + 96)
            maler.fillRect(strich - 56, y + 93, 2, 20, _grau(TINTE))
    maler.end()
    return bild


def _eigene(karten, assigned: bool) -> tuple[Recruit, ...]:
    return tuple(Recruit(i, tuple(Skill(*s) for s in skills), None, lohn, True, assigned)
                 for i, (skills, lohn) in enumerate(karten))


@pytest.mark.parametrize("job", STATION_PATTERNS)
def test_the_workers_of_a_station_are_read(job) -> None:
    fenster = w.read_workers(_fenster(job, FREI, HIER))
    assert fenster.job == job
    assert fenster.recruits == _eigene(FREI, False) + _eigene(HIER, True)


@pytest.mark.parametrize("versatz", [-2, 2])
def test_a_symbol_two_pixels_beside_its_place_is_still_read(versatz) -> None:
    """Peter, 2026-12-27: Zwei an der Schmelze waren grau umrandet, ihr Rang
    III blieb ungelesen. Die Symbole sitzen nicht alle genau am Platz, und
    aus einem verschobenen III wurde sonst eine II."""
    fenster = w.read_workers(_fenster("Smelting", FREI, HIER, versatz))
    assert fenster.recruits == _eigene(FREI, False) + _eigene(HIER, True)


def test_a_ship_has_a_name_of_its_own() -> None:
    assert w.read_workers(_fenster("Seavalour", FREI)).job == "Shipping"
    assert w.read_workers(_fenster("Seavalour", FREI[3:])).job == ""        # niemand fährt zur See
    assert w.read_workers(_fenster("Seavalour", FREI, FREI[3:])).job == ""


def test_the_notes_stand_beside_the_workers_window() -> None:
    bild = _fenster("Smelting", FREI, HIER)
    fenster = w.read_workers(bild.scaledToHeight(2880, Qt.TransformationMode.FastTransformation))
    assert fenster.scale == 2 and fenster.job == "Smelting"
    rechts, links = (fenster.label_rect(fenster.recruits[i]) for i in (1, 4))
    assert rechts.left() > 2 * 1700 and links.right() < 2 * 855
    zeile = fenster.row_rect(fenster.recruits[1])
    assert zeile.top() < rechts.top() and rechts.bottom() < zeile.bottom()


def test_an_unknown_symbol_on_a_card_hides_none_of_the_others() -> None:
    """Sonst gälte bei drei Symbolen nur das mittlere."""
    bild = _fenster("Smelting", FREI[:1])
    maler = QPainter(bild)
    maler.fillRect(1498, 351, 34, 34, _grau(TINTE))
    maler.end()
    assert w.read_workers(bild) is None                 # sonst steht nichts darauf
    bild = _fenster("Smelting", FREI[:1], HIER)
    maler = QPainter(bild)
    maler.fillRect(1498, 351, 34, 34, _grau(TINTE))
    maler.end()
    assert w.read_workers(bild).recruits[0].skills == (Skill("", None),)


def test_neither_window_is_taken_for_the_other() -> None:
    assert w.read_workers(_bild(ZEILEN, eigene=EIGENE)) is None
    assert r.read_recruits(_fenster("Smelting", FREI, HIER)) is None


# --- Merken und bewerten ---------------------------------------------------- #

def _miner(lohn: int, rang: int = 1, kosten: int = 300) -> Recruit:
    return Recruit(0, (Skill("Mining", rang),), kosten, lohn)


ALLE = dict.fromkeys(r.JOBS, 1)


def test_each_worker_is_remembered_once_and_per_league() -> None:
    assert rl.load() == []
    unklar = _miner(5)._replace(skills=(Skill("Mining", None),))
    assert rl.add("Covens", [_miner(100), _miner(120)._replace(row=1), unklar]) == 2
    assert rl.add("Covens", [_miner(100)._replace(row=4)]) == 0
    assert rl.add("Standard", [_miner(100)]) == 1
    assert rl.load() == [("Covens", _miner(100)), ("Covens", _miner(120)), ("Standard", _miner(100))]
    assert rl.log_path().parent == config.APP_DATA_DIR
    with rl.log_path().open("a", encoding="utf-8") as datei:
        datei.write("kaputt\n")
    assert len(rl.load()) == 3


def test_a_higher_rank_is_compared_by_its_work() -> None:
    """Rang IV für 272 kostet so viel wie Rang I für 100."""
    seen = [_miner(lohn) for lohn in (90, 101, 110, 120, 130)]
    urteil = rl.judge(_miner(272, 4), seen, ALLE)
    assert urteil.price == pytest.approx(100) and (urteil.cheaper_than, urteil.seen) == (4, 5)
    assert urteil.good
    assert not rl.judge(_miner(110), [*seen, _miner(95)], ALLE).good


def test_few_workers_give_a_number_but_no_verdict() -> None:
    urteil = rl.judge(_miner(1), [_miner(100)] * 4, ALLE)
    assert urteil.share is None and not urteil.good
    assert "only 4 others" in rp.compared(urteil)


def test_a_worker_is_not_compared_with_itself() -> None:
    assert rl.judge(_miner(100)._replace(row=3), [_miner(100), _miner(200)], ALLE).seen == 1


def test_an_own_worker_is_neither_remembered_nor_compared_with_itself() -> None:
    eigen = _miner(100)._replace(cost=None, own=True)       # seine Kosten stehen nicht mehr da
    assert rl.add("Covens", [eigen]) == 0
    assert rl.judge(eigen, [_miner(100), _miner(200)], ALLE).seen == 1


def test_the_best_wanted_job_counts() -> None:
    seen = [_miner(500) for _ in range(5)]
    beide = Recruit(0, (Skill("Shipping", 3), Skill("Mining", 1)), 300, 100)
    assert rl.judge(beide, seen, ALLE).skill == Skill("Mining", 1)
    assert rl.judge(beide, seen, {"Shipping": 3}).skill == Skill("Shipping", 3)
    assert rl.judge(beide, seen, {"Shipping": 4}) is None
    assert rl.judge(beide._replace(wage=None), seen, ALLE) is None


def test_with_few_seen_the_wage_tells_the_job() -> None:
    """Willem Rosholt, Shipping I, Farming I und Mapping I für 907: Beim ersten
    Bild stand "best used for Shipping" da."""
    def einer(job: str, lohn: int) -> Recruit:
        return Recruit(0, (Skill(job, 1),), 300, lohn)
    seen = [einer("Shipping", 384), einer("Farming", 73), einer("Mapping", 663)]
    willem = Recruit(0, tuple(Skill(j, 1) for j in ("Shipping", "Farming", "Mapping")), 2412, 907)
    assert rl.judge(willem, seen, ALLE).skill.job == "Mapping"


# --- Reiter und Anzeige ------------------------------------------------------- #

class _Taste:
    """Statt einer echten Anmeldung bei Windows."""
    belegt: list[str] = []
    fremd = ""

    def __init__(self, callback, hotkey_id=0) -> None:
        self.active = False

    def register(self, name) -> bool:
        if name == _Taste.fremd:
            return False
        self.active = True
        _Taste.belegt.append(name)
        return True

    def unregister(self) -> None:
        self.active = False


@pytest.fixture
def welt(qapp, monkeypatch):
    """Gebiet, Vordergrund, Maus und Bild von Hand."""
    stand = {"area": rp.AREA_ID, "vorn": True, "maus": False, "bild": _bild(ZEILEN)}
    _Taste.belegt, _Taste.fremd = [], ""
    monkeypatch.setattr(rp, "GlobalHotkey", _Taste)
    monkeypatch.setattr(gc, "game_is_foreground", lambda: stand["vorn"])
    monkeypatch.setattr(gc, "game_to_screen", lambda rechteck: rechteck)
    monkeypatch.setattr(rp, "left_button_down", lambda: stand["maus"])
    monkeypatch.setattr(gc, "grab_game_window", lambda bereich=None: stand["bild"])
    return stand


@pytest.fixture
def panel(welt):
    p = rp.RecruitPanel(lambda: "Covens", lambda: welt["area"], lambda: welt["bild"])
    p.show()
    yield p
    p.stop()
    p.close()


def test_one_press_reads_remembers_and_labels_the_rows(panel) -> None:
    panel.read_now()
    assert panel.table.rowCount() == 3 and "3 workers read" in panel.status.text()
    assert len(rl.load()) == 3
    assert not panel.overlay.isHidden() and len(panel.overlay.labels) == 3
    assert "<b>Mining V</b><br>240 gold per work-hour" in panel.overlay.labels[0].text()
    # Das Schild liegt rechts neben den Symbolen und vor den Kosten.
    schild = panel.overlay.labels[1].geometry().translated(panel.overlay.geometry().topLeft())
    assert LINKS + 130 < schild.left() and schild.right() < LINKS + 423
    assert 487 < schild.top() and schild.bottom() < 487 + 83
    panel.read_now()                                    # dieselbe Liste noch einmal
    assert len(rl.load()) == 3


def test_own_workers_get_labels_whatever_rank_is_wanted(panel, welt) -> None:
    welt["bild"] = _bild(ZEILEN, eigene=EIGENE)
    box = panel.rank_combos["Farming"]
    box.setCurrentIndex(box.findText("rank V"))             # gilt nur fürs Anheuern
    panel.read_now()
    assert "5 workers read, 2 of them yours" in panel.status.text()
    assert len(rl.load()) == 3 and panel.table.item(4, 1).text() == "yours"
    assert "<b>Farming I</b>" in panel.overlay.labels[4].text()
    # Es endet vor dem "Idling" der rechten Liste.
    schild = panel.overlay.labels[4].geometry().translated(panel.overlay.geometry().topLeft())
    assert LINKS + 756 + 130 < schild.left() and schild.right() < LINKS + 756 + 355
    box.setCurrentIndex(box.findText("not needed"))
    panel.read_now()
    assert "none of the jobs you need" in panel.overlay.labels[4].text()


def test_at_a_station_green_marks_who_belongs_there(panel, welt) -> None:
    welt["bild"] = _fenster("Smelting", FREI, HIER)
    panel.read_now()
    assert "6 workers read for Smelting" in panel.status.text()
    emelie, stefaan, adam, barnaby, sebire, arjan = panel.overlay.labels
    assert "better used for Shipping V" in emelie.text() and DASH_OK not in emelie.styleSheet()
    assert "<b>Smelting IV</b>" in emelie.text()        # was der Einsatz HIER kostet
    for passt in (stefaan, sebire, arjan):
        assert "best used here" in passt.text() and DASH_OK in passt.styleSheet()
    assert "cannot do Smelting<br>best used for Mining V" in adam.text()
    assert "cannot do Smelting" in barnaby.text()
    assert rl.load() == []                              # die eigenen werden nicht gemerkt
    welt["bild"] = _bild(ZEILEN)                        # danach wieder bei Raulf
    panel.read_now()
    assert "cannot do" not in panel.overlay.labels[1].text()


def test_a_click_takes_the_labels_away(panel, welt) -> None:
    panel.read_now()
    panel.overlay._geklickt()
    assert not panel.overlay.isHidden()
    welt["maus"] = True
    panel.overlay._geklickt()
    assert panel.overlay.isHidden() and not panel.overlay._klick.isActive()


def test_labels_do_not_stay_over_other_programs(panel, welt) -> None:
    panel.read_now()
    welt["vorn"] = False
    panel.overlay._geklickt()
    assert panel.overlay.isHidden()


def test_no_list_says_so_and_keeps_the_last_one(panel, welt) -> None:
    panel.read_now()
    for nichts in (None, QImage(2560, 1440, QImage.Format.Format_RGB32)):
        welt["bild"] = nichts
        panel.read_now()
        assert "No list of workers found" in panel.status.text() and panel.overlay.isHidden()
        assert panel.table.rowCount() == 3


def test_what_is_not_needed_is_said_and_remembered(panel, welt) -> None:
    panel.read_now()
    for job in ("Mining", "Smelting"):
        box = panel.rank_combos[job]
        box.setCurrentIndex(box.findText("not needed"))
    assert panel.overlay.isHidden()                     # die Schilder galten der alten Auswahl
    panel.read_now()
    assert "not what you are looking for" in panel.overlay.labels[0].text()
    box = panel.rank_combos["Shipping"]
    box.setCurrentIndex(box.findText("rank V"))
    zweites = rp.RecruitPanel(lambda: "Covens", lambda: "", lambda: None)
    assert zweites.wanted() == {"Shipping": 5, "Farming": 1, "Disenchanting": 1, "Mapping": 1}


def test_a_row_says_what_could_not_be_read(panel) -> None:
    assert panel._schild(_miner(5)._replace(wage=None))[0] == "the wage could not be read"
    unklar = Recruit(0, (Skill("", 4),), 300, 100)
    assert panel._schild(unklar)[0] == "a job symbol could not be read"


def test_pictures_are_kept_only_when_they_teach_something(panel, welt) -> None:
    welt["bild"] = _bild(ZEILEN[1:2])
    panel.read_now()
    assert not delve_ocr.unread_dir().exists()
    welt["bild"] = _bild(ZEILEN)                        # Rang V
    panel.read_now()
    [bild] = delve_ocr.unread_dir().glob("*.png")
    assert bild.name.startswith("recruits-")
    assert QImage(str(bild)).width() < 700              # nur die Liste


@pytest.mark.parametrize(("area", "vorn", "gehoert_uns"), [
    (rp.AREA_ID, True, True), ("", True, True), ("Delve_Main", True, False),
    (rp.AREA_ID, False, False)])
def test_the_key_is_ours_only_in_kingsmarch(panel, welt, area, vorn, gehoert_uns) -> None:
    welt["area"], welt["vorn"] = area, vorn
    panel._taste_abgleichen()
    assert panel._hotkey.active is gehoert_uns


def test_a_taken_key_is_named(panel) -> None:
    _Taste.fremd = "^"
    panel._taste_abgleichen()
    assert "in use" in panel.status.text()


def test_the_key_can_be_chosen_and_is_kept(panel) -> None:
    f8 = gc.custom_key(0, 0x77, "F8")
    panel._taste_fragen = lambda: f8
    panel.key_combo.setCurrentText("Choose a key…")
    assert panel.key_combo.currentData() == f8 and _Taste.belegt == [f8]
    panel._taste_fragen = lambda: ""                    # abgebrochen
    panel.key_combo.setCurrentText("Choose a key…")
    assert panel.key_combo.currentData() == f8
    assert extras.settings().value("extras/kingsmarch/recruit_key") == f8


def test_the_delve_ring_gives_way_only_while_the_window_is_open(welt, qapp) -> None:
    kontext = extras.ExtraContext(parent=None, client_log_path=lambda: None,
                                  current_area=lambda: welt["area"])
    assert not kingsmarch.wants_key()
    try:
        kingsmarch.open_window(kontext)
        fenster = kingsmarch.current_window()
        assert kingsmarch.wants_key()
        welt["area"] = "Delve_Main"
        assert not kingsmarch.wants_key()
        welt["area"] = rp.AREA_ID
        fenster.recruits._taste_abgleichen()
        fenster.tabs.setCurrentIndex(1)
        fenster.close()
        assert not kingsmarch.wants_key() and not fenster.recruits._hotkey.active
        kingsmarch.open_window(kontext)                 # der zuletzt gezeigte Reiter
        assert kingsmarch.current_window().tabs.currentIndex() == 1
    finally:
        kingsmarch.close_window()
