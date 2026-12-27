"""Das Fenster des Kingsmarch-Moduls: alle Uniques einer Liga mit
Dust, Preis und Dust je Chaos (§4.82).

Voreingestellt steht oben, was am meisten Dust je Chaos gibt, nicht am
meisten Dust: Sonst stünde Headhunter mit 2,2 Millionen an der Spitze.
"""

from __future__ import annotations

import html
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import (QAbstractTableModel, QByteArray, QModelIndex,
                            QSortFilterProxyModel, Qt, QTimer)
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog,
                               QHBoxLayout, QLabel, QMenu, QPushButton, QTableView, QTabWidget,
                               QVBoxLayout, QWidget)

from poe_view import extras
from poe_view.api.models import Item
from poe_view.api.ninja import PriceIndex
from poe_view.extras import ItemPlace
from poe_view.extras.kingsmarch.crew_panel import CrewPanel
from poe_view.extras.kingsmarch.dust import Dust, dust_for, explain
from poe_view.extras.kingsmarch.recruit_panel import RecruitPanel
from poe_view.ui import item_location
from poe_view.ui.column_filter import PLACEHOLDER, FilterHeader, expression_matches
from poe_view.ui.item_table import format_chaos_value
from poe_view.ui.taskbar import show_in_taskbar
from poe_view.ui.theme import RARITY_COLORS

COLUMNS = ("Name", "Base", "iLvl", "Qual.", "Dust", "Value", "Dust per c", "Dust per slot",
           "Copies", "Place")
(NAME_COL, BASE_COL, LEVEL_COL, QUALITY_COL, DUST_COL, VALUE_COL, PER_CHAOS_COL, PER_SLOT_COL,
 COPIES_COL, PLACE_COL) = range(len(COLUMNS))
_ERKLAERUNG = {
    DUST_COL: "Thaumaturgic Dust you get for disenchanting it at Rog",
    VALUE_COL: "Price on poe.ninja; empty when unknown. The filter counts in chaos.",
    PER_CHAOS_COL: "Dust for each chaos the unique is worth — the higher, the less you give away",
    PER_SLOT_COL: "Dust for each inventory slot; Rog's window has 120",
    COPIES_COL: "How many of this unique are in the list",
}
SORT_ROLE = Qt.ItemDataRole.UserRole
# Rogs Fenster: 12 x 10 Felder (poewiki.net, "Disenchanting").
ROG_SLOTS = 120
_GEOMETRY_KEY = "extras/kingsmarch/geometry"
_TAB_KEY = "extras/kingsmarch/tab"
# So oft wird nachgesehen, ob in einer anderen Liga gespielt wird oder die
# Preise inzwischen da sind. Neu gelesen wird nur dann.
FOLLOW_MS = 2000
_PLAYING = "playing"               # Liga-Auswahl: die, in der gespielt wird


@dataclass(frozen=True)
class Row:
    place: ItemPlace
    dust: Dust
    price: float | None
    slots: int
    copies: int = 1
    legacy: bool = False

    @property
    def item(self) -> Item:
        return self.place.item

    @property
    def per_chaos(self) -> float | None:
        return self.dust.total / self.price if self.price else None


def _felder(item: Item) -> int:
    extra = item.model_extra or {}
    return max(1, int(extra.get("w") or 1)) * max(1, int(extra.get("h") or 1))


def build_rows(places: list[ItemPlace], prices: PriceIndex | None,
               is_legacy: Callable[[Item], bool] = lambda item: False) -> list[Row]:
    """Alle Uniques mit bekanntem Dust, ohne das, was jemand trägt."""
    zeilen = []
    for ort in places:
        if ort.stash_type is None and ort.item.inventoryId != "MainInventory":
            continue
        dust = dust_for(ort.item)
        if dust is not None:
            preis = prices.price_for(ort.item) if prices is not None else None
            zeilen.append((ort, dust, preis))
    anzahl = Counter(ort.item.name for ort, _d, _p in zeilen)
    return [Row(ort, dust, preis, _felder(ort.item), anzahl[ort.item.name],
                is_legacy(ort.item))
            for ort, dust, preis in zeilen]


class DustModel(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[Row] = []
        self.prices: PriceIndex | None = None

    def set_rows(self, rows: list[Row], prices: PriceIndex | None) -> None:
        self.beginResetModel()
        self.rows, self.prices = rows, prices
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return _ERKLAERUNG.get(section) if role == Qt.ItemDataRole.ToolTipRole else None

    def number(self, zeile: Row, col: int) -> float | None:
        """Die Zahl hinter der Zelle, zum Sortieren und Filtern."""
        return {LEVEL_COL: zeile.item.ilvl, QUALITY_COL: zeile.dust.quality,
                DUST_COL: zeile.dust.total, VALUE_COL: zeile.price,
                PER_CHAOS_COL: zeile.per_chaos, PER_SLOT_COL: zeile.dust.total / zeile.slots,
                COPIES_COL: zeile.copies}.get(col)

    def text(self, zeile: Row, col: int) -> str:
        if col == NAME_COL:
            # Zerlegen lässt sich nicht zurücknehmen, und poe.ninja nennt nur
            # den Preis der heutigen Fassung.
            return zeile.item.name + (" (legacy)" if zeile.legacy else "")
        if col == BASE_COL:
            return zeile.item.baseType
        if col == PLACE_COL:
            ort = zeile.place
            return item_location.place_text(ort.item, ort.tab_name, ort.tab_index, ort.stash_type)
        zahl = self.number(zeile, col)
        if zahl is None or (col == QUALITY_COL and not zahl):
            return ""
        if col == VALUE_COL:
            return format_chaos_value(zahl, self.prices)
        return f"{zahl:,.0f}"

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        zeile, col = self.rows[index.row()], index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return self.text(zeile, col)
        if role == SORT_ROLE:
            if col in (NAME_COL, BASE_COL, PLACE_COL):
                return self.text(zeile, col).lower()
            zahl = self.number(zeile, col)
            return float("-inf") if zahl is None else float(zahl)
        if role == Qt.ItemDataRole.TextAlignmentRole and col not in (NAME_COL, BASE_COL, PLACE_COL):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.ForegroundRole and col == NAME_COL:
            return QBrush(QColor(RARITY_COLORS[3]))
        if role == Qt.ItemDataRole.ToolTipRole:
            ort = zeile.place
            teile = [html.escape(explain(zeile.dust, zeile.item.ilvl)),
                     item_location.tooltip_html(ort.item, ort.tab_name, ort.tab_index,
                                                ort.stash_type)]
            return "<br>".join(t for t in teile if t)
        return None


class DustProxy(QSortFilterProxyModel):
    """Ein Ausdruck je Spalte, wie in der Item-Liste. Zahlen vergleicht er
    mit dem Wert, nicht mit der Anzeige: "40,180" läse der Filter als 40,18."""

    def __init__(self) -> None:
        super().__init__()
        self.setSortRole(SORT_ROLE)
        self._filter: dict[int, str] = {}

    def set_column_filter(self, col: int, ausdruck: str) -> None:
        self.beginFilterChange()
        self._filter[col] = re.sub(r"(?<=\d),(?=\d{3}\b)", "", ausdruck.strip())
        self.endFilterChange()

    def filterAcceptsRow(self, row: int, parent: QModelIndex) -> bool:  # noqa: N802
        modell: DustModel = self.sourceModel()
        zeile = modell.rows[row]
        for col, ausdruck in self._filter.items():
            if not ausdruck:
                continue
            if col in (NAME_COL, BASE_COL, PLACE_COL):
                zelle = modell.text(zeile, col)
            else:
                zahl = modell.number(zeile, col)
                zelle = "" if zahl is None else f"{zahl:.2f}".rstrip("0").rstrip(".")
            if not expression_matches(ausdruck, zelle):
                return False
        return True


def _anzahl(zeilen: list[Row]) -> str:
    return f"{len(zeilen):,} unique{'' if len(zeilen) == 1 else 's'}"


class DustWindow(QDialog):
    def __init__(self, league_items: Callable[[str], list[ItemPlace]],
                 price_index: Callable[[str], PriceIndex | None],
                 league: Callable[[], str],
                 leagues: Callable[[], list[str]] = lambda: [],
                 is_legacy: Callable[[Item], bool] = lambda item: False,
                 parent: QWidget | None = None,
                 area: Callable[[], str] = lambda: "") -> None:
        super().__init__(parent)
        self._league_items, self._price_index = league_items, price_index
        self._league, self._leagues, self._is_legacy = league, leagues, is_legacy
        self._sortierung: tuple | None = None       # die zuletzt von selbst gesetzte
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)    # FALLSTRICKE #117
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMaximizeButtonHint
                            | Qt.WindowType.WindowMinimizeButtonHint)
        show_in_taskbar(self)
        self.resize(1250, 760)

        self.model = DustModel()
        self.proxy = DustProxy()
        self.proxy.setSourceModel(self.model)
        self.view = QTableView()
        kopf = FilterHeader(self.view)
        self.view.setHorizontalHeader(kopf)
        self.view.setModel(self.proxy)
        self.view.setSortingEnabled(True)
        kopf.set_column_count(len(COLUMNS), f"Filter this column: {PLACEHOLDER}")
        kopf.filter_changed.connect(self._filtern)
        self.header = kopf
        self.view.verticalHeader().setVisible(False)
        self.view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.view.setAlternatingRowColors(True)
        self.view.setWordWrap(False)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menue)
        self.view.selectionModel().selectionChanged.connect(lambda *_: self._summe())
        masse = self.view.fontMetrics()
        muster = {NAME_COL: "Replica Shroud of the Lightless", BASE_COL: "Penetrating Arrow Quiver",
                  DUST_COL: "2,822,225 00", VALUE_COL: "1,234c 000", PER_CHAOS_COL: "Dust per c 000",
                  PER_SLOT_COL: "Dust per slot 000"}
        for col in range(len(COLUMNS)):
            kopf.resizeSection(col, masse.horizontalAdvance(muster.get(col, "Copies 000")) + 28)
        kopf.setStretchLastSection(True)

        self.summary = QLabel()
        self.selection = QLabel()
        # Wie im Delve-Fenster: oben die Liga, in der gespielt wird, darunter
        # die übrigen mit geladenen Items; mit nur einer keine Auswahl.
        self.league_label = QLabel("League:")
        self.league_combo = QComboBox()
        self.league_combo.setToolTip("The first entry is the league you are playing in. Below it: "
                                     "every other league PoE-VIEW2 has loaded items from.")
        self.league_combo.currentIndexChanged.connect(lambda _i: self.refresh())
        neu = QPushButton("Refresh")
        neu.setToolTip("Read the items PoE-VIEW2 has loaded again")
        neu.setAutoDefault(False)
        neu.clicked.connect(self.refresh)
        oben = QHBoxLayout()
        oben.addWidget(self.league_label)
        oben.addWidget(self.league_combo)
        oben.addWidget(self.summary, 1)
        oben.addWidget(neu)
        dust = QWidget()
        seite = QVBoxLayout(dust)
        seite.addLayout(oben)
        seite.addWidget(self.view, 1)
        seite.addWidget(self.selection)
        self.recruits = RecruitPanel(league, area, on_read=lambda: self.crew.refresh())
        self.crew = CrewPanel(league, self.recruits.idle_spin.value)
        self.tabs = QTabWidget()
        self.tabs.addTab(dust, "Dust from uniques")
        self.tabs.addTab(self.recruits, "Recruits")
        self.tabs.addTab(self.crew, "Your workers")
        aufbau = QVBoxLayout(self)
        aufbau.addWidget(self.tabs)

        self.refresh()
        wert = extras.settings().value(_GEOMETRY_KEY)
        if isinstance(wert, str) and wert:
            self.restoreGeometry(QByteArray.fromBase64(wert.encode("ascii")))
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.follow)
        self._timer.start(FOLLOW_MS)
        self.tabs.setCurrentIndex(int(extras.settings().value(_TAB_KEY, 0) or 0))
        self.recruits.start()

    def shown_league(self) -> str:
        wahl = self.league_combo.currentData()
        return self._league() if wahl in (None, _PLAYING) else wahl

    def follow(self) -> None:
        """Mit der gespielten Liga mitgehen, solange keine andere gewählt ist,
        und Preise nachtragen."""
        if (self._league(), self._price_index(self.shown_league())) != self._stand:
            self.refresh()

    def refresh(self) -> None:
        self._ligen_fuellen()
        liga = self.shown_league()
        preise = self._price_index(liga)
        self._stand = (self._league(), preise)
        self.model.set_rows(build_rows(self._league_items(liga), preise, self._is_legacy), preise)
        self.setWindowTitle(f"Kingsmarch — {liga}")
        self._sortieren()
        self._summe()
        self.recruits.refresh()
        self.crew.refresh()

    def _ligen_fuellen(self) -> None:
        jetzt = self._league()
        box = self.league_combo
        gewaehlt = box.currentData() or _PLAYING
        box.blockSignals(True)
        box.clear()
        box.addItem(jetzt or "No league", _PLAYING)
        for name in self._leagues():
            if name != jetzt:
                box.addItem(name, name)
        box.setCurrentIndex(max(0, box.findData(gewaehlt)))
        box.blockSignals(False)
        for teil in (box, self.league_label):
            teil.setVisible(box.count() > 1)

    def _sortieren(self) -> None:
        """Der günstigste Dust oben, ohne Preise (SSF, noch nicht geladen) der
        meiste. Wer selbst sortiert hat, behält seine Sortierung."""
        kopf = self.header
        if self._sortierung not in (None, (kopf.sortIndicatorSection(), kopf.sortIndicatorOrder())):
            return
        spalte = PER_CHAOS_COL if any(z.price for z in self.model.rows) else DUST_COL
        self._sortierung = (spalte, Qt.SortOrder.DescendingOrder)
        self.view.sortByColumn(*self._sortierung)

    def _filtern(self, col: int, ausdruck: str) -> None:
        self.proxy.set_column_filter(col, ausdruck)
        self._summe()

    def selected_rows(self) -> list[Row]:
        return [self.model.rows[self.proxy.mapToSource(i).row()]
                for i in self.view.selectionModel().selectedRows()]

    def _summe(self) -> None:
        alle = self.model.rows
        gezeigt = [alle[self.proxy.mapToSource(self.proxy.index(z, 0)).row()]
                   for z in range(self.proxy.rowCount())]
        text = f"{_anzahl(gezeigt)}, {sum(z.dust.total for z in gezeigt):,} dust"
        if len(gezeigt) != len(alle):
            text += f" (of {len(alle):,}, filtered)"
        if not alle:
            text = ("No identified uniques loaded for this league — load its stash tabs "
                    "in the main window, then press Refresh.")
        self.summary.setText(text)
        wahl = self.selected_rows()
        if not wahl:
            self.selection.setText("Select rows to add them up; Rog's window holds "
                                   f"{ROG_SLOTS} slots.")
            return
        felder = sum(z.slots for z in wahl)
        text = (f"Selected: {_anzahl(wahl)}, {sum(z.dust.total for z in wahl):,} dust, "
                f"{felder} of {ROG_SLOTS} slots")
        if legacy := sum(z.legacy for z in wahl):
            text += f", {legacy} legacy!"
        if any(z.price for z in wahl):
            text += f", worth {format_chaos_value(sum(z.price or 0 for z in wahl), self.model.prices)}"
        ohne = sum(z.price is None for z in wahl)
        self.selection.setText(text + (f" ({ohne} without a price)" if ohne else ""))

    def _menue(self, punkt) -> None:
        index = self.view.indexAt(punkt)
        if not index.isValid():
            return
        item = self.model.rows[self.proxy.mapToSource(index).row()].item
        text = item_location.search_text(item)
        menue = QMenu(self)
        menue.addAction(f"Copy search text for the game (Ctrl+F): {text}",
                        lambda: QApplication.clipboard().setText(text))
        menue.exec(self.view.viewport().mapToGlobal(punkt))

    def done(self, result: int) -> None:
        self._timer.stop()
        self.recruits.stop()
        extras.settings().setValue(_TAB_KEY, self.tabs.currentIndex())
        extras.settings().setValue(_GEOMETRY_KEY,
                                   bytes(self.saveGeometry().toBase64()).decode("ascii"))
        super().done(result)
