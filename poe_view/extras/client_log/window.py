"""Das Fenster des Client.txt-Viewers (§4.76.1).

Peter, 2026-12-23: "Ich wollte mir gerade die Ereignisse um einen
bestimmten Zeitpunkt in einer Map anschauen, was dort alles passiert ist."
Und zur Form: "Keine Gliederung, eine durchgehende Liste/Tabelle wäre mir
lieber. Das Feld 'Go to time' benötigen wir nicht, dazu haben wir ja die
freie Suche, welche dann zur entsprechenden Zeile springt. Gefiltert wird
lediglich durch die Kästchen." Neue Zeilen stehen oben ("Wir könnten die
neuen Zeilen oben anzeigen").

Kein ``QSortFilterProxyModel``: Das Modell führt die Liste der sichtbaren
Zeilen selbst. Bei 150.000 Zeilen ist das Umschalten eines Kästchens eine
einfache Schleife, und die Suche läuft über vorbereitete Kleinbuchstaben
statt über ``index().data()`` je Zelle.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QByteArray, QModelIndex, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel,
                               QLineEdit, QTableView, QVBoxLayout, QWidget)

from poe_view import extras
from poe_view.extras.client_log.parse import KIND_BY_KEY, KINDS, LogLine, LogTail
from poe_view.ui.taskbar import show_in_taskbar

COLUMNS = ("Time", "Type", "Text")
_TIME_COL, _KIND_COL, _TEXT_COL = range(3)

_HIDDEN_KEY = "extras/client_log/hidden_kinds"
_GEOMETRY_KEY = "extras/client_log/geometry"
# Wie der Zonen-Beobachter: alle zwei Sekunden nachsehen, ob PoE etwas
# angehängt hat — ein stat() und nur die neuen Bytes.
POLL_MS = 2000
# So lange nach dem letzten Tastendruck wird gesucht; jeder Buchstabe
# einzeln liefe bei 20.000 sichtbaren Zeilen spürbar hinterher.
_SEARCH_DELAY_MS = 150


def _is_dark(palette: QPalette) -> bool:
    return palette.color(QPalette.ColorRole.Base).lightnessF() < 0.5


class ClientLogModel(QAbstractTableModel):
    """Alle Zeilen chronologisch, angezeigt neueste zuerst und nur die
    eingeschalteten Arten."""

    def __init__(self, shown: set[str]) -> None:
        super().__init__()
        self._lines: list[LogLine] = []
        self._haystacks: list[str] = []
        self._shown = set(shown)
        self._visible: list[int] = []      # Indizes in _lines, neueste zuerst
        self.counts: Counter[str] = Counter()
        self._bold = QFont()
        self._bold.setBold(True)

    # --- Daten ---------------------------------------------------------- #

    def clear(self) -> None:
        self.beginResetModel()
        self._lines, self._haystacks, self._visible = [], [], []
        self.counts = Counter()
        self.endResetModel()

    def append(self, neu: list[LogLine]) -> int:
        """Neue Zeilen anhängen; die sichtbaren erscheinen oben. Liefert,
        wie viele sichtbare Zeilen dazukamen."""
        if not neu:
            return 0
        anfang = len(self._lines)
        self._lines.extend(neu)
        self._haystacks.extend(f"{z.time} {KIND_BY_KEY[z.kind].label} {z.text}".lower()
                               for z in neu)
        self.counts.update(z.kind for z in neu)
        oben = [i for i in range(len(self._lines) - 1, anfang - 1, -1)
                if self._lines[i].kind in self._shown]
        if oben:
            self.beginInsertRows(QModelIndex(), 0, len(oben) - 1)
            self._visible[:0] = oben
            self.endInsertRows()
        return len(oben)

    def set_shown(self, kind: str, shown: bool) -> None:
        (self._shown.add if shown else self._shown.discard)(kind)
        self.beginResetModel()
        self._visible = [i for i in range(len(self._lines) - 1, -1, -1)
                         if self._lines[i].kind in self._shown]
        self.endResetModel()

    def shown(self) -> set[str]:
        return set(self._shown)

    def line(self, row: int) -> LogLine:
        return self._lines[self._visible[row]]

    def find(self, text: str) -> list[int]:
        """Die sichtbaren Zeilen, deren Zeit, Art oder Text ``text``
        enthält (ohne Groß/klein), von oben nach unten."""
        wort = text.strip().lower()
        if not wort:
            return []
        heu = self._haystacks
        return [zeile for zeile, i in enumerate(self._visible) if wort in heu[i]]

    # --- Qt ------------------------------------------------------------- #

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._visible)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return None

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        zeile = self.line(index.row())
        art = KIND_BY_KEY[zeile.kind]
        if role == Qt.ItemDataRole.DisplayRole:
            return (zeile.time, art.label, zeile.text)[index.column()]
        if role == Qt.ItemDataRole.ToolTipRole and index.column() == _TEXT_COL:
            return zeile.text if len(zeile.text) > 80 else None
        if role == Qt.ItemDataRole.ForegroundRole:
            farbe = art.dark if _is_dark(QApplication.palette()) else art.light
            return QBrush(QColor(farbe)) if farbe else None
        if role == Qt.ItemDataRole.FontRole and art.bold and index.column() == _TEXT_COL:
            return self._bold
        return None


class ClientLogWindow(QDialog):
    def __init__(self, path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Client log")
        # Liegt beim Spielen daneben und ist dann nie aktiv — ohne das
        # Attribut zeigte Qt keinen Tooltip (FALLSTRICKE #117).
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setWindowFlags(self.windowFlags()
                            | Qt.WindowType.WindowMaximizeButtonHint
                            | Qt.WindowType.WindowMinimizeButtonHint)
        show_in_taskbar(self)
        self.resize(1200, 760)
        self.path = path
        self._tail = LogTail(path)

        versteckt = self._load_hidden()
        self.model = ClientLogModel({k.key for k in KINDS
                                     if (k.key not in versteckt if versteckt is not None
                                         else k.shown)})

        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.verticalHeader().setVisible(False)
        self.view.verticalHeader().setDefaultSectionSize(
            self.view.fontMetrics().height() + 6)
        self.view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.view.setAlternatingRowColors(True)
        self.view.setWordWrap(False)
        # Die Bildlaufleiste muss in ZEILEN zählen: ``poll`` rückt sie um
        # die Zahl neuer Zeilen weiter, damit die Ansicht stehen bleibt.
        self.view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerItem)
        kopf = self.view.horizontalHeader()
        # Feste Breiten nach der Schrift: ResizeToContents misst nur, was
        # beim ersten Zeichnen zu sehen ist, und schnitt in der Demo die
        # Uhrzeit ab.
        masse = self.view.fontMetrics()
        kopf.resizeSection(_TIME_COL, masse.horizontalAdvance("2026-12-22 00:00:00") + 24)
        kopf.resizeSection(_KIND_COL, max(masse.horizontalAdvance(k.label) for k in KINDS) + 24)
        kopf.setStretchLastSection(True)

        self.search = QLineEdit()
        self.search.setPlaceholderText(
            "Search — jumps to the newest match; Enter: next (older), Shift+Enter: previous")
        self.search.setClearButtonEnabled(True)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(_SEARCH_DELAY_MS)
        self._search_timer.timeout.connect(lambda: self.find(0))
        self.search.textChanged.connect(lambda _t: self._search_timer.start())
        self.search.returnPressed.connect(lambda: self.find(+1))
        QShortcut(QKeySequence("Shift+Return"), self.search, lambda: self.find(-1))
        self.match_label = QLabel()
        oben = QHBoxLayout()
        oben.addWidget(self.search, 1)
        oben.addWidget(self.match_label)

        kaestchen = QHBoxLayout()
        self.boxes: dict[str, QCheckBox] = {}
        for art in KINDS:
            box = QCheckBox(art.label)
            box.setChecked(art.key in self.model.shown())
            box.toggled.connect(lambda an, k=art.key: self._toggle(k, an))
            kaestchen.addWidget(box)
            self.boxes[art.key] = box
        kaestchen.addStretch(1)

        aufbau = QVBoxLayout(self)
        aufbau.addLayout(oben)
        aufbau.addLayout(kaestchen)
        aufbau.addWidget(self.view, 1)

        self._restore_geometry()
        self.poll()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.poll)
        self._timer.start(POLL_MS)

    # --- Live ------------------------------------------------------------ #

    def poll(self) -> None:
        """Neue Zeilen holen. Liest man gerade weiter unten, bleibt die
        Ansicht auf denselben Zeilen: Die Bildlaufleiste rückt um so viele
        Zeilen weiter, wie oben dazukamen (sie zählt in Zeilen)."""
        neu = self._tail.read_new()
        if self._tail.restarted:
            self.model.clear()
        if not neu:
            return
        leiste = self.view.verticalScrollBar()
        wert = leiste.value()
        dazu = self.model.append(neu)
        if wert > 0 and dazu:
            leiste.setValue(wert + dazu)
        self._update_counts()

    def _update_counts(self) -> None:
        for art in KINDS:
            self.boxes[art.key].setText(f"{art.label} ({self.model.counts[art.key]:,})")

    # --- Kästchen -------------------------------------------------------- #

    def _toggle(self, kind: str, shown: bool) -> None:
        """Umschalten; die markierte Zeile bleibt markiert und sichtbar,
        solange ihre Art eingeschaltet ist."""
        markiert = self._current_line()
        self.model.set_shown(kind, shown)
        extras.settings().setValue(_HIDDEN_KEY, sorted(k.key for k in KINDS
                                                       if k.key not in self.model.shown()))
        if markiert is not None:
            self._select_line(markiert)

    @staticmethod
    def _load_hidden() -> set[str] | None:
        """Die zuletzt ausgeschalteten Arten; ``None`` beim ersten Mal."""
        wert = extras.settings().value(_HIDDEN_KEY)
        if wert is None:
            return None
        if isinstance(wert, str):        # QSettings liefert eine Einzelliste als str
            wert = [wert] if wert else []
        return {str(k) for k in wert if str(k) in KIND_BY_KEY}

    # --- Suche ----------------------------------------------------------- #

    def find(self, step: int) -> None:
        """``step`` 0: zum neuesten Treffer, +1: zum nächsten darunter
        (älter), −1: zum vorigen darüber. Am Ende geht es von vorn los."""
        treffer = self.model.find(self.search.text())
        if not self.search.text().strip():
            self.match_label.setText("")
            return
        if not treffer:
            self.match_label.setText("no match")
            return
        jetzt = self.view.currentIndex().row()
        if step == 0 or jetzt < 0:
            ziel = treffer[0]
        elif step > 0:
            ziel = next((r for r in treffer if r > jetzt), treffer[0])
        else:
            ziel = next((r for r in reversed(treffer) if r < jetzt), treffer[-1])
        self._go_to(ziel)
        self.match_label.setText(f"{treffer.index(ziel) + 1} of {len(treffer)}")

    def _go_to(self, row: int) -> None:
        index = self.model.index(row, 0)
        self.view.setCurrentIndex(index)
        self.view.scrollTo(index, QTableView.ScrollHint.PositionAtCenter)

    def _current_line(self) -> LogLine | None:
        zeile = self.view.currentIndex().row()
        return self.model.line(zeile) if 0 <= zeile < self.model.rowCount() else None

    def _select_line(self, line: LogLine) -> None:
        for zeile in range(self.model.rowCount()):
            if self.model.line(zeile) is line:
                self._go_to(zeile)
                return

    # --- Fenster --------------------------------------------------------- #

    def _restore_geometry(self) -> None:
        wert = extras.settings().value(_GEOMETRY_KEY)
        if isinstance(wert, str) and wert:
            self.restoreGeometry(QByteArray.fromBase64(wert.encode("ascii")))

    def done(self, result: int) -> None:
        """Schließen: nicht mehr nachlesen, Fenster merken."""
        self._timer.stop()
        extras.settings().setValue(_GEOMETRY_KEY,
                                   bytes(self.saveGeometry().toBase64()).decode("ascii"))
        super().done(result)
