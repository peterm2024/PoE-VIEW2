"""Bestenliste und Stoppuhr für Labyrinth-Runs (§services/lab_runs.py).

Peter, 2026-12-18: "Top 10 der letzten Läufe und eine All-Time-TopTen
oder TopThree … am Ende des Labs die Gesamt-Tabelle. Und bitte mit gut
sichtbarer Uhrzeit, weil die Zeit vergeht hier bei solchen runs sehr
schnell." Auf die Rückfrage: "Ich meinte die echte Uhrzeit, eine
laufende Stoppuhr ist eine gute Idee, evtl. optional".

Drei Teile:

- ``BoardContent``: die beiden Listen einer Lab-Stufe — die letzten zehn
  Runs und die drei schnellsten —, der gerade beendete hervorgehoben.
- ``LabBoard``: das Fenster über dem Spiel, wenn Izaro fällt. Gebaut wie
  die /kills-Erinnerung (§kills_reminder): ohne Rahmen, immer oben,
  nimmt dem Spiel den Fokus nicht, schließt nach ``BOARD_MS``, bei einem
  Klick oder mit "Close". Oben rechts groß die echte Uhrzeit.
- ``LabStopwatch``: klein am linken Rand, läuft vom Verlassen der Plaza
  bis zu Izaros Tod, mit der Uhrzeit darunter. Abschaltbar, aus bis man
  sie will.

Das Menü "Labyrinth Best Times…" zeigt dieselben Listen in einem
normalen Fenster (``LabBoardDialog``), mit Auswahl der Stufe.
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QFont, QGuiApplication, QPalette, QScreen
from PySide6.QtWidgets import (QComboBox, QDialog, QGridLayout, QHBoxLayout,
                               QLabel, QPushButton, QVBoxLayout, QWidget)

from poe_view.services import lab_runs as lr
from poe_view.services.duration_text import format_duration
from poe_view.services.lab_runs import LabRun
from poe_view.ui.theme import blend

BOARD_MS = 20_000
RAHMEN_PX = 5
# Gerechnet (theme.contrast) gegen den Fenstergrund palette(window):
# Blau #5fb0ff auf dem dunklen Grund #1e1e1e 7,5:1, #1f6fe0 auf dem hellen
# #f0f0f0 4,4:1 — beide über 4,5 bzw. 3:1, also als Text und als Rahmen
# lesbar. Gold für eine neue Bestzeit wie das Gelb der späten
# Erinnerung (§kills_reminder.SPAET_FARBE_*).
BLAU = {True: "#5fb0ff", False: "#1f6fe0"}
GOLD = {True: "#fbc02d", False: "#b8860b"}
# Die Uhrzeit groß: Peter will sie im Augenwinkel sehen.
UHR_GROESSE = 3.0
ZEIT_GROESSE = 2.6
TITEL_GROESSE = 1.6
LISTE_GROESSE = 1.25
_DIM = 0.3


def _dunkel(widget: QWidget) -> bool:
    return widget.palette().color(QPalette.ColorRole.Window).lightnessF() < 0.5


def _schrift(widget: QWidget, faktor: float, fett: bool = False) -> QFont:
    schrift = QFont(widget.font())
    schrift.setPointSizeF(schrift.pointSizeF() * faktor)
    schrift.setBold(fett)
    return schrift


def _gedimmt(widget: QWidget) -> str:
    palette = widget.palette()
    return blend(palette.color(QPalette.ColorRole.WindowText),
                 palette.color(QPalette.ColorRole.Window), _DIM).name()


def _datum(run: LabRun) -> str:
    return run.started.strftime("%d.%m. %H:%M")


class BoardContent(QWidget):
    """Die zwei Listen nebeneinander. ``highlight``: der Run, der gerade
    endete — fett, farbig und mit Pfeil, in beiden Listen."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._raster = QGridLayout(self)
        self._raster.setContentsMargins(0, 0, 0, 0)
        self._raster.setHorizontalSpacing(18)
        self._raster.setVerticalSpacing(2)
        self.labels: list[QLabel] = []

    def show_runs(self, runs: list[LabRun], difficulty: str,
                  highlight: LabRun | None = None) -> None:
        # Sofort aus dem Fenster nehmen, nicht nur zum Löschen vormerken:
        # deleteLater wirkt erst in der nächsten Ereignisrunde, bis dahin
        # malte Qt die alten Zeilen unter die neuen (nativ gesehen).
        while self._raster.count():
            eintrag = self._raster.takeAt(0)
            if eintrag.widget() is not None:
                eintrag.widget().hide()
                eintrag.widget().setParent(None)
                eintrag.widget().deleteLater()
        self.labels = []
        liste = _schrift(self, LISTE_GROESSE)
        fett = _schrift(self, LISTE_GROESSE, fett=True)
        farbe = BLAU[_dunkel(self)]

        def zelle(text: str, zeile: int, spalte: int, *, kopf: bool = False,
                  markiert: bool = False, rechts: bool = False) -> None:
            label = QLabel(text)
            label.setFont(fett if (kopf or markiert) else liste)
            if markiert:
                label.setStyleSheet(f"color: {farbe};")
            elif kopf:
                label.setStyleSheet(f"color: {_gedimmt(self)};")
            if rechts:
                label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._raster.addWidget(label, zeile, spalte)
            self.labels.append(label)

        # Die letzten zehn, aber nach Zeit sortiert, die schnellste oben
        # (Peter, 2026-12-18: "die Top 10 bitte nach Zeit aufsteigend
        # sortieren").
        letzte = sorted(lr.recent(runs, difficulty, 10), key=lambda r: (r.seconds, r.started))
        beste = lr.best(runs, difficulty, 3)
        zelle("Last 10 runs", 0, 0, kopf=True)
        zelle("Best ever", 0, 3, kopf=True)
        if not letzte:
            zelle("No finished run yet", 1, 0)
        for zeile, run in enumerate(letzte, start=1):
            markiert = highlight is not None and run is highlight
            zelle(_datum(run), zeile, 0, markiert=markiert)
            zelle(format_duration(run.seconds), zeile, 1, markiert=markiert, rechts=True)
            zelle("◀" if markiert else "", zeile, 2, markiert=markiert)
        for platz, run in enumerate(beste, start=1):
            markiert = highlight is not None and run is highlight
            zelle(f"{platz}.", platz, 3, markiert=markiert, rechts=True)
            zelle(format_duration(run.seconds), platz, 4, markiert=markiert, rechts=True)
            zelle(_datum(run) + ("  ◀" if markiert else ""), platz, 5, markiert=markiert)
        self._raster.setColumnStretch(6, 1)


class _Uhr(QLabel):
    """Die echte Uhrzeit, jede Sekunde neu."""

    def __init__(self, faktor: float, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFont(_schrift(self, faktor, fett=True))
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.setToolTip("The time of day")
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.tick)
        self.tick()
        self._timer.start()

    def tick(self) -> None:
        self.setText(datetime.now().strftime("%H:%M"))


class _Overlay(QWidget):
    """Gemeinsamer Unterbau: Werkzeugfenster ohne Rahmen über dem Spiel,
    das den Fokus nicht nimmt (§kills_reminder.KillsReminder)."""

    def __init__(self, name: str) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setObjectName(name)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

    def _rahmen(self, farbe: str) -> None:
        self.border_color = farbe
        self.setStyleSheet(
            f"#{self.objectName()} {{ background: palette(window); "
            f"border: {RAHMEN_PX}px solid {farbe}; border-radius: 10px; }}")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()


class LabBoard(_Overlay):
    """Das Fenster am Ende eines Runs."""

    def __init__(self) -> None:
        super().__init__("labBoard")
        self._titel = QLabel()
        self._titel.setFont(_schrift(self, TITEL_GROESSE, fett=True))
        self.uhr = _Uhr(UHR_GROESSE)
        self._zeit = QLabel()
        self._zeit.setFont(_schrift(self, ZEIT_GROESSE, fett=True))
        self._platz = QLabel()
        self._platz.setFont(_schrift(self, TITEL_GROESSE))
        self.content = BoardContent()
        self._hinweis = QLabel(f"Closes by itself after {BOARD_MS // 1000} s")
        self._hinweis.setFont(_schrift(self, LISTE_GROESSE))
        self.close_button = QPushButton("Close")
        self.close_button.setFont(_schrift(self, LISTE_GROESSE))
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.clicked.connect(self.hide)

        kopf = QHBoxLayout()
        links = QVBoxLayout()
        links.addWidget(self._titel)
        zeile = QHBoxLayout()
        zeile.addWidget(self._zeit)
        zeile.addSpacing(16)
        zeile.addWidget(self._platz, stretch=1)
        links.addLayout(zeile)
        kopf.addLayout(links, stretch=1)
        kopf.addWidget(self.uhr, alignment=Qt.AlignmentFlag.AlignTop)
        fuss = QHBoxLayout()
        fuss.addWidget(self._hinweis, stretch=1)
        fuss.addWidget(self.close_button)
        aufbau = QVBoxLayout(self)
        aufbau.setContentsMargins(26, 18, 26, 18)
        aufbau.setSpacing(10)
        aufbau.addLayout(kopf)
        aufbau.addWidget(self.content)
        aufbau.addLayout(fuss)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(BOARD_MS)
        self._timer.timeout.connect(self.hide)

    def show_run(self, runs: list[LabRun], run: LabRun,
                 screen: QScreen | None = None) -> None:
        platz = lr.rank(runs, run)
        anzahl = len([r for r in runs if r.finished and r.difficulty == run.difficulty])
        neu = platz == 1 and anzahl > 1
        self._rahmen((GOLD if neu else BLAU)[_dunkel(self)])
        self._titel.setText(f"{run.difficulty} Labyrinth")
        self._zeit.setText(format_duration(run.seconds))
        self._platz.setText("New best time!" if neu
                            else f"#{platz} of {anzahl}")
        self._hinweis.setStyleSheet(f"color: {_gedimmt(self)};")
        self.content.show_runs(runs, run.difficulty, highlight=run)
        self.uhr.tick()
        self.adjustSize()
        bildschirm = screen or QGuiApplication.primaryScreen()
        if bildschirm is not None:
            self.move(self.position_on(bildschirm.geometry()))
        self.show()
        self.raise_()
        self._timer.start()

    def position_on(self, flaeche: QRect) -> QPoint:
        """Oben links, unter der Buff-Leiste. Zuerst oben mittig wie die
        /kills-Erinnerung; Peter, 2026-12-18: "das Fenster im linken
        oberen Bereich platzieren und nicht in der Mitte, das stört es
        momentan beim Loot einsammeln" — nach Izaros Tod liegt die Beute
        in der Mitte des Raums."""
        return QPoint(flaeche.x() + int(flaeche.width() * 0.01),
                      flaeche.y() + int(flaeche.height() * 0.12))

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt-API)
        self.hide()
        super().mousePressEvent(event)


SPLIT_MS = 6_000


def _abstand(sekunden: float) -> str:
    """"+0:11" / "−0:05" — mit echtem Minuszeichen, wie eine Stoppuhr."""
    vorzeichen = "−" if sekunden < 0 else "+"
    return vorzeichen + format_duration(abs(sekunden))


class ChamberSplit(_Overlay):
    """Beim Wechsel in die nächste Kammer: wie lange die letzte gedauert
    hat, gegen die eigene Bestzeit in genau dieser Kammer (§lab_runs.
    chamber_times). Peter, 2026-12-18: "Die Tabelle jeweils für die
    jeweilige Zone, beim wechsle kurz einblenden".

    Oben links wie die Bestenliste (die Mitte gehört dem Kampf und der
    Beute), schmal genug, um über der Stoppuhr zu enden. Nach
    ``SPLIT_MS`` oder bei einem Klick wieder weg."""

    def __init__(self) -> None:
        super().__init__("chamberSplit")
        self._titel = QLabel()
        self._titel.setFont(_schrift(self, TITEL_GROESSE, fett=True))
        self.zeit = QLabel()
        self.zeit.setFont(_schrift(self, ZEIT_GROESSE, fett=True))
        self.vergleich = QLabel()
        self.vergleich.setFont(_schrift(self, TITEL_GROESSE))
        self.platz = QLabel()
        self.platz.setFont(_schrift(self, LISTE_GROESSE))
        zeile = QHBoxLayout()
        zeile.addWidget(self.zeit)
        zeile.addSpacing(14)
        zeile.addWidget(self.vergleich, stretch=1)
        aufbau = QVBoxLayout(self)
        aufbau.setContentsMargins(20, 10, 20, 10)
        aufbau.setSpacing(2)
        aufbau.addWidget(self._titel)
        aufbau.addLayout(zeile)
        aufbau.addWidget(self.platz)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SPLIT_MS)
        self._timer.timeout.connect(self.hide)

    def show_split(self, name: str, seconds: float, times: list[float],
                   screen: QScreen | None = None) -> None:
        """``times``: alle Zeiten dieser Kammer auf dieser Stufe, DIESE
        eingeschlossen (sie steht schon in der Client.txt)."""
        andere = list(times)
        if seconds in andere:
            andere.remove(seconds)
        dunkel = _dunkel(self)
        self._titel.setText(name)
        self.zeit.setText(format_duration(seconds))
        if not andere:
            self.vergleich.setText("first time here")
            self.vergleich.setStyleSheet("")
            self._rahmen(BLAU[dunkel])
        elif seconds < min(andere):
            self.vergleich.setText(f"New best! {_abstand(seconds - min(andere))}")
            self.vergleich.setStyleSheet(f"color: {GOLD[dunkel]};")
            self._rahmen(GOLD[dunkel])
        else:
            self.vergleich.setText(f"best {format_duration(min(andere))} · "
                                   f"{_abstand(seconds - min(andere))}")
            self.vergleich.setStyleSheet("")
            self._rahmen(BLAU[dunkel])
        platz = 1 + sum(1 for t in andere if t < seconds)
        self.platz.setText(f"#{platz} of {len(andere) + 1} times in this chamber")
        self.platz.setStyleSheet(f"color: {_gedimmt(self)};")
        self.adjustSize()
        bildschirm = screen or QGuiApplication.primaryScreen()
        if bildschirm is not None:
            flaeche = bildschirm.geometry()
            self.move(flaeche.x() + int(flaeche.width() * 0.01),
                      flaeche.y() + int(flaeche.height() * 0.12))
        self.show()
        self.raise_()
        self._timer.start()

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt-API)
        self.hide()
        super().mousePressEvent(event)


class LabStopwatch(_Overlay):
    """Die mitlaufende Zeit des Runs, darunter die Uhrzeit.

    Links am Rand im oberen Drittel: Oben mittig steht im Kampf Izaros
    Lebensleiste, oben links die Buff-Leiste, oben rechts die Minikarte."""

    def __init__(self) -> None:
        super().__init__("labStopwatch")
        self.zeit = QLabel("0:00")
        self.zeit.setFont(_schrift(self, ZEIT_GROESSE, fett=True))
        self.uhr = _Uhr(TITEL_GROESSE)
        self.uhr.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        aufbau = QVBoxLayout(self)
        aufbau.setContentsMargins(16, 8, 16, 8)
        aufbau.setSpacing(0)
        aufbau.addWidget(self.zeit)
        aufbau.addWidget(self.uhr)
        self.setToolTip("Labyrinth run time and the time of day")
        self._start: datetime | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.tick)

    @property
    def running(self) -> bool:
        return self._timer.isActive()

    def start(self, at: datetime, screen: QScreen | None = None) -> None:
        self._start = at
        self._rahmen(BLAU[_dunkel(self)])
        self.tick()
        self.adjustSize()
        bildschirm = screen or QGuiApplication.primaryScreen()
        if bildschirm is not None:
            flaeche = bildschirm.geometry()
            self.move(flaeche.x() + int(flaeche.width() * 0.01),
                      flaeche.y() + int(flaeche.height() * 0.25))
        self.show()
        self._timer.start()

    def stop(self, at: datetime) -> None:
        """Anhalten bei Izaros Tod: die Endzeit bleibt kurz stehen, gold."""
        if self._start is None:
            return
        self._timer.stop()
        self.zeit.setText(format_duration((at - self._start).total_seconds()))
        self._rahmen(GOLD[_dunkel(self)])
        QTimer.singleShot(BOARD_MS, self.cancel)

    def cancel(self) -> None:
        """Run abgebrochen oder vorbei: weg damit."""
        self._timer.stop()
        self._start = None
        self.hide()

    def tick(self) -> None:
        if self._start is not None:
            self.zeit.setText(format_duration(
                max(0.0, (datetime.now() - self._start).total_seconds())))
        self.uhr.tick()


class LabBoardDialog(QDialog):
    """Dieselben Listen in einem normalen Fenster, mit Auswahl der Stufe."""

    def __init__(self, runs: list[LabRun], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Labyrinth Best Times")
        self._runs = runs
        self.difficulty_combo = QComboBox()
        gespielt = [d for d in lr.DIFFICULTIES
                    if any(r.finished and r.difficulty == d for r in runs)]
        for stufe in gespielt or list(lr.DIFFICULTIES):
            anzahl = len([r for r in runs if r.finished and r.difficulty == stufe])
            self.difficulty_combo.addItem(f"{stufe} ({anzahl} runs)", stufe)
        # Vorwahl: die Stufe des jüngsten beendeten Runs.
        juengster = max((r for r in runs if r.finished), key=lambda r: r.started, default=None)
        if juengster is not None:
            self.difficulty_combo.setCurrentIndex(
                max(0, self.difficulty_combo.findData(juengster.difficulty)))
        self.difficulty_combo.currentIndexChanged.connect(self._zeigen)
        self.uhr = _Uhr(TITEL_GROESSE)
        self.content = BoardContent()
        kopf = QHBoxLayout()
        kopf.addWidget(self.difficulty_combo)
        kopf.addStretch(1)
        kopf.addWidget(self.uhr)
        aufbau = QVBoxLayout(self)
        aufbau.addLayout(kopf)
        aufbau.addWidget(self.content)
        aufbau.addStretch(1)
        self._zeigen()

    def _zeigen(self) -> None:
        stufe = self.difficulty_combo.currentData()
        self.content.show_runs(self._runs, stufe)
