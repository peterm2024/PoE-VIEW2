"""Reiter "Your workers" des Kingsmarch-Fensters: alle eigenen Arbeiter in
einer Tabelle (§4.85). Bewertet wird wie auf den Schildern."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from poe_view.extras.kingsmarch import advice, crew, output, recruit_log
from poe_view.extras.kingsmarch.recruits import RANKS

COLUMNS = ("Name", "Jobs", "Wage/h", "Seen at", "Best for", "Makes/h",
           "Gold/1,000", "Value/gold", "Use")
(NAME_COL, JOBS_COL, WAGE_COL, WORKS_COL, BEST_COL, MAKES_COL, THOUSAND_COL, VALUE_COL,
 VERDICT_COL) = range(len(COLUMNS))
_NAME = QSize(147, 28)
_PLAYING = "playing"


class _Zelle(QTableWidgetItem):
    """Sortiert nach dem Wert, nicht nach dem Text: "1,094" käme vor "366"."""

    def __init__(self, text: str, wert: float | str) -> None:
        super().__init__(text)
        self.wert = wert

    def __lt__(self, andere: QTableWidgetItem) -> bool:
        return self.wert < andere.wert


class CrewPanel(QWidget):
    def __init__(self, league: Callable[[], str], idle_from: Callable[[], int],
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._league, self._idle_from = league, idle_from
        self.league_label = QLabel("League:")
        self.league_combo = QComboBox()
        self.league_combo.setToolTip("The first entry is the league you are playing in. Below it: "
                                     "every other league you have read workers in.")
        self.league_combo.currentIndexChanged.connect(lambda _i: self.refresh())
        self.summary = QLabel()
        oben = QHBoxLayout()
        oben.addWidget(self.league_label)
        oben.addWidget(self.league_combo)
        oben.addWidget(self.summary, 1)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        for col, text in (
                (THOUSAND_COL, "Wage for 1,000 bars, ore or crops, whatever this worker makes.\n"
                               "Miners and smelters: with Verisium. The lower the better."),
                (VALUE_COL, "Shipment value the work adds for each gold of wage."),
                (VERDICT_COL, "Who does the same work for the least gold? How long it takes does\n"
                              "not count. Shipping and Mapping: compared by wage with workers of\n"
                              "at least the same rank. Hover over a cell for the other jobs.")):
            self.table.horizontalHeaderItem(col).setToolTip(text)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(_NAME.height() + 4)
        self.table.setIconSize(_NAME)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.sortByColumn(BEST_COL, Qt.SortOrder.AscendingOrder)
        self.table.setSortingEnabled(True)
        aufbau = QVBoxLayout(self)
        aufbau.addLayout(oben)
        aufbau.addWidget(self.hint)
        aufbau.addWidget(self.table, 1)
        self.refresh()

    def shown_league(self) -> str:
        wahl = self.league_combo.currentData()
        return self._league() if wahl in (None, _PLAYING) else wahl

    def _ligen_fuellen(self) -> None:
        jetzt, box = self._league(), self.league_combo
        gewaehlt = box.currentData() or _PLAYING
        box.blockSignals(True)
        box.clear()
        box.addItem(jetzt or "No league", _PLAYING)
        for name in crew.leagues():
            if name != jetzt:
                box.addItem(name, name)
        box.setCurrentIndex(max(0, box.findData(gewaehlt)))
        box.blockSignals(False)
        for teil in (box, self.league_label):
            teil.setVisible(box.count() > 1)

    def refresh(self) -> None:
        self._ligen_fuellen()
        liga = self.shown_league()
        stand = crew.load(liga)
        gelesen = [w for name, w in recruit_log.load() if name == liga]
        self._texte(stand)
        self.table.setSortingEnabled(False)         # sonst wandern Zeilen beim Füllen
        self.table.setRowCount(len(stand.workers))
        for zeile, w in enumerate(stand.workers):
            self._zeile(zeile, w, gelesen, stand.workers)
        self.table.setSortingEnabled(True)
        self.table.resizeColumnsToContents()
        for col in range(len(COLUMNS) - 1):
            self.table.setColumnWidth(col, self.table.columnWidth(col) + (9 if col in (JOBS_COL, MAKES_COL) else 5))
        self.table.setColumnWidth(NAME_COL, _NAME.width() + 12)

    def _texte(self, stand: crew.Crew) -> None:
        da, soll = len(stand.workers), stand.total
        lohn = sum(w.wage for w in stand.workers)
        self.summary.setText(
            f"{da:,} of your {max(soll or 0, da):,} workers read, {lohn:,} gold per hour if all of "
            "them work" if da else "No workers read in this league yet.")
        lesen = ("In Kingsmarch, open Raulf's Recruitment window, untick \"Show Idle Only\" and press "
                 "the key from the Recruits tab, once per page of your list.")
        if not da or (soll and da < soll):
            self.hint.setText(lesen + " A station's Workers window adds where they work.")
        elif soll and da > soll:
            self.hint.setText(f"Kingsmarch says you have {soll:,}. Read your whole list once, and "
                              "those who left disappear here. " + lesen)
        else:
            self.hint.setText("")
        self.hint.setVisible(bool(self.hint.text()))

    def _zeile(self, zeile: int, w: crew.Worker, gelesen: list,
               alle: tuple[crew.Worker, ...]) -> None:
        urteil = recruit_log.judge(w.recruit, gelesen, dict.fromkeys(
            (s.job for s in w.skills), 1))
        assert urteil is not None               # gespeichert wird nur vollständig Gelesenes
        best = urteil.skill
        ertrag = output.output(best.job, best.rank)
        je_gold = round(ertrag.per_gold(w.wage)) if ertrag else None
        je_tausend = ertrag.per_thousand(w.wage) if ertrag else None
        platz = {s: advice.place(w.recruit, s, alle) for s in w.skills}
        rat = {s: advice.advise(s, p, self._idle_from())[0]
               + (f" (now {p.best.works})" if p.best and p.best.works not in ("", crew.IDLE, s.job)
                  else "") for s, p in platz.items()}
        werte: list[tuple[str, float | str]] = [
            ("", w.name),
            (", ".join(f"{s.job} {RANKS[s.rank - 1]}" for s in w.skills), w.skills[0].job),
            (f"{w.wage:,}", w.wage),
            (w.works, w.works),
            (f"{best.job} {RANKS[best.rank - 1]}", f"{best.job} {platz[best].position:02}"),
            (f"{ertrag.per_hour:,.0f} {ertrag.what}" if ertrag else "",
             ertrag.per_hour if ertrag else -1),
            ("" if je_tausend is None else f"{je_tausend:,.0f}",
             float("inf") if je_tausend is None else je_tausend),
            (str(je_gold) if je_gold is not None else "", -1 if je_gold is None else je_gold),
            (rat[best], platz[best].cheaper),
        ]
        for col, (text, wert) in enumerate(werte):
            zelle = _Zelle(text, wert)
            if col in (WAGE_COL, MAKES_COL, THOUSAND_COL, VALUE_COL):
                zelle.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if col == VERDICT_COL:
                zelle.setToolTip("\n".join(f"{s.job} {RANKS[s.rank - 1]}: {t}" for s, t in rat.items()))
            if col in (NAME_COL, WORKS_COL):
                zelle.setToolTip(f"Last read {w.seen:%Y-%m-%d %H:%M}")
            if col == NAME_COL:
                zelle.setData(Qt.ItemDataRole.DecorationRole, QPixmap.fromImage(w.name_image().scaled(
                    _NAME, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)))
            self.table.setItem(zeile, col, zelle)
