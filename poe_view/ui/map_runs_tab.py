"""Der Reiter "Runs" im Zonen-Fenster: eine Zeile je gelaufener Karte
(ARCHITEKTUR §4.97, Daten: ``services/map_runs`` und ``services/map_mods``).

Die vier Boni der Karte sind eigene Spalten, weil man danach sortiert. Die
übrigen Mods stehen in einer: Es gibt Hunderte, und jeder kommt für sich zu
selten vor. Dafür findet der Filter jeden Teil davon.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTreeView, QVBoxLayout, QWidget)

from poe_view.services import map_mods
from poe_view.services.csv_export import sanitize_filename
from poe_view.services.experience import experience_multiplier
from poe_view.services.map_runs import MapRun
from poe_view.services.zone_catalog import map_tier_from_level
from poe_view.ui.column_filter import (PLACEHOLDER, FilterBar, FilterHeader,
                                       apply_table_state, expression_matches, table_state)
from poe_view.ui.zone_texts import (MIN_COVERAGE, NUMERIC_SORT_ROLE, duration_text,
                                    tooltip_text, xp_text)

COLUMNS = ("Time", "Map", "Tier", "Duration", "Deaths", "Monsters", "XP/h",
           *map_mods.BONUS, "Mods")
(_TIME_COL, _MAP_COL, _TIER_COL, _DURATION_COL, _DEATHS_COL, _MONSTERS_COL,
 _XP_COL) = range(7)
_BONUS_COL = 7
_MODS_COL = _BONUS_COL + len(map_mods.BONUS)

_MODS_HINT = ("Read when you click GO >> or press the map key while the overlay map is "
              "open.\nEmpty when nothing was read in that map.")
_HEADER_TOOLTIPS = {
    _TIME_COL: "When you first entered the map. Coming back through a portal is the same run.",
    _TIER_COL: "The tier you played at: monster level minus 67.",
    _DURATION_COL: "Time inside the map, all entries added up. An entry longer than an hour\n"
                   "counts as a break and is left out.",
    _MONSTERS_COL: "Monsters killed, from two /kills readings with only this map in between.\n"
                   "Needs at least half of the run measured.",
    _XP_COL: "What this pace would give your character now, as in the Zones tab.\n"
             "Recorded per run since this tab exists; needs at least half of the run measured.",
    **{_BONUS_COL + i: _MODS_HINT for i in range(len(map_mods.BONUS))},
    _MODS_COL: "The other mods of the map. The filter finds any part of them, e.g. "
               "\"exposure\".\n" + _MODS_HINT,
}


@dataclass
class _Row:
    run: MapRun
    mods: list[str]
    bonus: list[float | None] = field(default_factory=list)
    rest: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.bonus, self.rest = map_mods.split(self.mods)

    @property
    def tier(self) -> int | None:
        return map_tier_from_level(self.run.level)

    @property
    def monsters(self) -> float | None:
        """Hochgerechnet auf den ganzen Lauf: Wer erst drin abliest, dem
        fehlen die ersten Sekunden."""
        run = self.run
        if not run.kill_seconds or not run.seconds:
            return None
        if run.kill_seconds < MIN_COVERAGE * run.seconds:
            return None
        return run.kills * run.seconds / run.kill_seconds

    def xp_per_hour(self, character_level: int) -> float | None:
        run = self.run
        if not run.xp_seconds or run.xp_seconds < MIN_COVERAGE * run.seconds:
            return None
        return (run.xp_base * experience_multiplier(character_level, run.level)
                * 3600 / run.xp_seconds)


class RunsModel(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self._rows: list[_Row] = []
        self.league: str | None = None
        self.character_level = 0

    def set_rows(self, rows: list[_Row]) -> None:
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802, B008
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802, B008
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section: int, orientation, role):  # noqa: N802
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return _HEADER_TOOLTIPS.get(section) if role == Qt.ItemDataRole.ToolTipRole else None

    def row(self, zeile: int) -> _Row:
        return self._rows[zeile]

    def data(self, index: QModelIndex, role):
        if not index.isValid():
            return None
        zeile = self._rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return self.text(index.row(), index.column())
        if role == NUMERIC_SORT_ROLE:
            return self._sort_value(zeile, index.column())
        if role == Qt.ItemDataRole.ToolTipRole:
            return self._tooltip(zeile)
        return None

    def text(self, zeile: int, spalte: int) -> str:
        row = self._rows[zeile]
        run = row.run
        if spalte >= _BONUS_COL and spalte != _MODS_COL:
            bonus = row.bonus[spalte - _BONUS_COL]
            return "" if bonus is None else f"{bonus:g}%"
        if spalte == _MONSTERS_COL:
            return "" if row.monsters is None else str(round(row.monsters))
        if spalte == _XP_COL:
            rate = row.xp_per_hour(self.character_level)
            return "" if rate is None else xp_text(rate, run.xp_seconds)
        return {_TIME_COL: run.at[:16].replace("T", " "), _MAP_COL: run.zone,
                _TIER_COL: str(row.tier or ""), _DURATION_COL: duration_text(run.seconds),
                _DEATHS_COL: str(run.deaths or ""), _MODS_COL: " · ".join(row.rest)}[spalte]

    def _sort_value(self, row: _Row, spalte: int):
        if spalte in (_MAP_COL, _MODS_COL):
            return (row.run.zone if spalte == _MAP_COL else " · ".join(row.rest)).lower()
        if spalte == _TIME_COL:
            return row.run.at
        if spalte >= _BONUS_COL:
            wert = row.bonus[spalte - _BONUS_COL]
        else:
            wert = {_TIER_COL: row.tier, _DURATION_COL: row.run.seconds or None,
                    _DEATHS_COL: row.run.deaths, _MONSTERS_COL: row.monsters,
                    _XP_COL: row.xp_per_hour(self.character_level)}[spalte]
        return -1.0 if wert is None else float(wert)

    def _tooltip(self, row: _Row) -> str | None:
        """Derselbe über jeder Spalte, wie im Reiter daneben."""
        run = row.run
        kopf = f"{run.zone}, monster level {run.level}, {run.at[:16].replace('T', ' ')}"
        if self.league is None:
            kopf += f", {run.league}"
        dauer = duration_text(run.seconds)
        eintritte = f"{run.entries} {'entry' if run.entries == 1 else 'entries'}"
        tode = f", {run.deaths} {'death' if run.deaths == 1 else 'deaths'}" if run.deaths else ""
        gezaehlt = (f"{run.kills} kills counted over {duration_text(run.kill_seconds)}"
                    if run.kill_seconds else "")
        rate = row.xp_per_hour(self.character_level)
        gemessen = duration_text(run.xp_seconds)
        xp = ("" if not run.xp_seconds else f"XP measured over only {gemessen}, too little for a rate"
              if rate is None else f"{rate / 1e6:.2f} M XP per hour, measured over {gemessen}")
        mods = ("Map mods:\n" + "\n".join(f"  {m}" for m in row.mods) if row.mods
                else "No map mods read in this run.")
        return tooltip_text((kopf, (f"{dauer} in {eintritte}" if dauer else eintritte) + tode,
                             gezaehlt, xp, mods))

    def suggestions(self, spalte: int) -> list[str]:
        """Für das Filterfeld. Bei den Mods das längste Stück ohne Zahl:
        Damit findet der Filter jeden Lauf mit diesem Mod, egal wie hoch."""
        if spalte != _MODS_COL:
            return sorted({t for z in range(len(self._rows)) if (t := self.text(z, spalte))})
        return sorted({max(re.split(r"[-+]?[\d.?]+%?", mod), key=len).strip()
                       for row in self._rows for mod in row.rest})


class _RunsProxy(QSortFilterProxyModel):
    def __init__(self) -> None:
        super().__init__()
        self.setSortRole(NUMERIC_SORT_ROLE)
        self.words: list[str] = []
        self.filters: dict[int, str] = {}

    def refilter(self) -> None:
        self.beginFilterChange()
        self.endFilterChange()

    def filterAcceptsRow(self, zeile: int, parent: QModelIndex) -> bool:  # noqa: N802
        model = self.sourceModel()
        if not all(expression_matches(ausdruck, model.text(zeile, spalte))
                   for spalte, ausdruck in self.filters.items()):
            return False
        if not self.words:
            return True
        row = model.row(zeile)
        heuhaufen = " ".join((row.run.zone, row.run.at[:16].replace("T", " "), *row.mods)).lower()
        return all(wort in heuhaufen for wort in self.words)


class MapRunsTab(QWidget):
    def __init__(self, account_name: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._account_name = account_name
        self._alle: list[_Row] = []
        self._filters_kept = False
        self._model = RunsModel()
        self._proxy = _RunsProxy()
        self._proxy.setSourceModel(self._model)

        self._search = QLineEdit()
        self._search.setPlaceholderText("Search maps and mods…")
        self._search.textChanged.connect(self._on_search)
        self._count_label = QLabel()
        self._export_button = QPushButton("💾 Export CSV")
        self._export_button.setToolTip("Save the runs currently shown (filtered) as CSV")
        self._export_button.setAutoDefault(False)
        self._export_button.clicked.connect(self._export)
        kopf = QHBoxLayout()
        kopf.addWidget(self._search, 1)
        kopf.addWidget(self._count_label)
        kopf.addWidget(self._export_button)

        self._filter_bar = FilterBar("runs")
        self._view = QTreeView()
        self._header = FilterHeader(self._view)       # vor setModel (§zone_table)
        self._view.setHeader(self._header)
        self._view.setModel(self._proxy)
        self._view.setRootIsDecorated(False)
        self._view.setUniformRowHeights(True)
        self._view.setAlternatingRowColors(True)
        self._view.setSelectionBehavior(QTreeView.SelectionBehavior.SelectRows)
        self._view.setSortingEnabled(True)
        self._view.sortByColumn(_TIME_COL, Qt.SortOrder.DescendingOrder)
        self._header.set_column_count(len(COLUMNS), f"Filter this column: {PLACEHOLDER}")
        self._header.filter_changed.connect(self._on_column_filter)
        self._filter_bar.clear_requested.connect(self._header.clear_filters)
        for spalte in range(len(COLUMNS)):
            self._header.setSectionResizeMode(spalte, QHeaderView.ResizeMode.Interactive)
        self._header.setStretchLastSection(True)      # die Mods nehmen den Rest
        self._widths_set = False

        aufbau = QVBoxLayout(self)
        aufbau.addLayout(kopf)
        aufbau.addWidget(self._filter_bar)
        aufbau.addWidget(self._view, 1)
        self._update_count()

    # --- Daten -------------------------------------------------------------- #

    def set_runs(self, runs: list[tuple[MapRun, list[str]]]) -> None:
        """Alle Läufe mit ihren Mods. Auswahl, Filter, Sortierung und
        Scrollposition bleiben (§zone_table.set_records)."""
        self._alle = [_Row(run, mods) for run, mods in runs]
        self._show()

    def set_league(self, league: str | None) -> None:
        if league != self._model.league:
            self._model.league = league
            self._show()

    def set_character_level(self, level: int) -> None:
        if level != self._model.character_level:
            self._model.character_level = level
            self._show()

    def _show(self) -> None:
        aktuell = self._view.currentIndex()
        gewaehlt = (self._model.row(self._proxy.mapToSource(aktuell).row()).run.key
                    if aktuell.isValid() else None)
        scroll = self._view.verticalScrollBar().value()
        liga = self._model.league
        self._model.set_rows([r for r in self._alle if liga in (None, r.run.league)])
        for zeile in range(self._proxy.rowCount() if gewaehlt else 0):
            index = self._proxy.index(zeile, 0)
            if self._model.row(self._proxy.mapToSource(index).row()).run.key == gewaehlt:
                self._view.setCurrentIndex(index)
                break
        self._view.verticalScrollBar().setValue(scroll)
        for spalte in range(len(COLUMNS)):
            self._header.set_suggestions(spalte, self._model.suggestions(spalte))
        if self._model.rowCount() and not self._widths_set:
            # Einmal nach dem Inhalt, dann stehen sie still: Sonst rutscht
            # beim Filtern das Feld unter dem Cursor weg (§zone_table).
            self._widths_set = True
            for spalte in range(_MODS_COL):
                self._view.resizeColumnToContents(spalte)
        self._update_count()

    # --- Filter --------------------------------------------------------------- #

    def _on_search(self, text: str) -> None:
        self._proxy.words = text.lower().split()
        self._proxy.refilter()
        self._update_count()

    def _on_column_filter(self, spalte: int, ausdruck: str) -> None:
        self._filters_kept = False
        if ausdruck.strip():
            self._proxy.filters[spalte] = ausdruck.strip()
        else:
            self._proxy.filters.pop(spalte, None)
        self._proxy.refilter()
        self._update_count()

    def _update_count(self) -> None:
        sichtbar, gesamt = self._proxy.rowCount(), self._model.rowCount()
        text = f"{sichtbar} runs" if sichtbar == gesamt else f"{sichtbar} of {gesamt} runs"
        gelesen = sum(1 for row in self.visible_rows() if row.mods)
        self._count_label.setText(f"{text} · {gelesen} with mods")
        self._filter_bar.update_filters(
            [(COLUMNS[c], a) for c, a in sorted(self._proxy.filters.items())],
            sichtbar, gesamt, "last time" if self._filters_kept else "")

    def view_state(self) -> dict:
        return {"search": self._search.text(), **table_state(self._header, COLUMNS)}

    def apply_view_state(self, state: object) -> None:
        if not isinstance(state, dict):
            return
        if isinstance(state.get("search"), str):
            self._search.setText(state["search"])
        apply_table_state(self._view, self._header, COLUMNS, state)
        self._filters_kept = bool(self._proxy.filters)
        self._update_count()

    # --- Export ----------------------------------------------------------------- #

    def visible_rows(self) -> list[_Row]:
        return [self._model.row(self._proxy.mapToSource(self._proxy.index(z, 0)).row())
                for z in range(self._proxy.rowCount())]

    def _export(self) -> None:
        teile = ["runs", self._account_name, self._model.league or "all-leagues"]
        vorschlag = sanitize_filename("-".join(t for t in teile if t), "runs")
        pfad, _ = QFileDialog.getSaveFileName(
            self, "Export runs as CSV", str(Path.home() / f"{vorschlag}.csv"),
            "CSV files (*.csv)")
        if not pfad:
            return
        try:
            export_runs(pfad, self.visible_rows())
        except OSError as fehler:
            QMessageBox.warning(self, "Export failed", str(fehler))


def export_runs(path: str, rows: list[_Row]) -> None:
    """Als CSV wie die Zonen (§zone_table.export_zones): gemessene Werte in
    Sekunden und vor der Strafe, damit eine Tabelle damit rechnen kann."""
    with open(path, "w", encoding="utf-8-sig", newline="") as datei:
        schreiber = csv.writer(datei, delimiter=";")
        schreiber.writerow(["Time", "League", "Map", "Area id", "Monster level", "Tier",
                            "Entries", "Seconds", "Deaths", "Kills counted", "Kill seconds",
                            "Base XP", "XP seconds", *map_mods.BONUS, "Mods"])
        for row in rows:
            r = row.run
            schreiber.writerow([
                r.at.replace("T", " "), r.league, r.zone, r.area_id, r.level, row.tier or "",
                r.entries, round(r.seconds) or "", r.deaths,
                r.kills if r.kill_seconds else "", round(r.kill_seconds) or "",
                round(r.xp_base) if r.xp_seconds else "", round(r.xp_seconds) or "",
                *("" if b is None else f"{b:g}" for b in row.bonus), " | ".join(row.rest)])
