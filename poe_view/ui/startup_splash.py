"""Das Startfenster: zeigt, was beim Start gerade geschieht.

Peter, 2026-12-12: "Mir ist aufgefallen, dass der Start des Programms
relativ lange dauert. Hier könnten wir ein kleines Startfenster öffnen,
welches anzeigt, was gerade im Hintergrund geschieht." Gemessen an seinem
Start der .exe: gut sechs Sekunden vom Doppelklick bis zum Hauptfenster,
davon gut drei für den Daten-Cache (§4.64).

**Das Fenster macht den Start nicht schneller**, es zeigt nur, dass er
läuft. Die Schritte laufen alle im GUI-Thread innerhalb von
``MainWindow.__init__``; dazwischen gibt es keine Ereignisschleife.
Deshalb malt ``step`` das Fenster mit ``repaint()`` sofort neu, statt
``processEvents()`` zu rufen — Letzteres würde auch die Timer abarbeiten,
die ``__init__`` schon gestellt hat (etwa ``_seed_mod_collection_slice``),
und die liefen dann gegen eine halb aufgebaute Oberfläche. Während eines
Schritts steht die Anzeige still; eine Animation gibt es darum nicht.

Farben kommen aus der Palette der Anwendung (hell/dunkel wie Windows);
das Fenster erscheint auf dem Bildschirm unter dem Mauszeiger — dort, wo
gerade doppelgeklickt wurde.

**Der Balken** (Peter, 2026-12-12: "einen Fortschrittsbalken mit
jeweils 10 Abschnitten ... Das schaut dann schneller aus") beginnt bei
jedem Schritt von vorn. Er füllt sich nach echtem Fortschritt, wo es
einen gibt: beim Laden des Caches nach geprüften Items
(``data_cache.load``), beim Start der Zonen-Beobachtung nach den drei
Lesedurchgängen durch die Client.txt. Die kurzen Schritte dazwischen
haben keinen messbaren Fortschritt; bei ihnen steht der Balken gleich
voll (Peter, 2026-12-12: "Mach den Balken bei den kurzen Abschnitten
gleich zu 100% voll, das sieht schneller aus").
Gemalt wird nur, wenn sich die Zahl der vollen Abschnitte ändert.

Nebenbei schreibt es die Dauer jedes Schritts ins Log. Damit lässt sich
eine Rückmeldung "der Start dauert lange" an Peters echtem Log prüfen,
statt neu zu messen.
"""

from __future__ import annotations

import logging
import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from poe_view import __version__, config
from poe_view.ui.theme import blend

log = logging.getLogger(__name__)

BREITE = 380
ICON_PX = 48
# Gedämpfte Zeile ("Step 2 of 5") wie die Legende im Gem-Tooltip: Text zu
# einem Viertel Richtung Grund gemischt: dunkel #c7c7c7 auf #1e1e1e 9,9:1
# (Farben nativ abgelesen), hell #3c3c3c auf #f0f0f0 9,7:1 (§4.64).
_DIM = 0.25

# Der Balken: zehn Abschnitte je Schritt (Peters Wunsch). Volle
# Abschnitte in der Hervorhebungsfarbe der Palette, leere als Grund zu
# ``_LEER`` Richtung Text — sichtbar, aber deutlich zurück (§4.64).
SEGMENTE = 10
BALKEN_HOEHE = 8
_LUECKE = 3
_LEER = 0.15

# Die Schritte in ``MainWindow.__init__``, in dieser Reihenfolge. Nur für
# die Zählung "Step x of N"; ein Text, der hier fehlt, zählt nicht mit.
STEPS = (
    "Loading saved data…",
    "Backing up saved data…",
    "Loading mod collection…",
    "Building window…",
    "Starting zone tracking…",
)
# Die Schritte, die ihren Fortschritt selbst melden (``fraction``). Alle
# anderen sind kurz und zeigen den Balken von Anfang an voll.
STEPS_WITH_PROGRESS = ("Loading saved data…", "Starting zone tracking…")


class SegmentBar(QWidget):
    """Zehn Abschnitte nebeneinander, die ersten ``filled`` voll."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.filled = 0
        self.setFixedHeight(BALKEN_HOEHE)

    def full_color(self) -> QColor:
        return self.palette().color(QPalette.ColorRole.Highlight)

    def empty_color(self) -> QColor:
        pal = self.palette()
        return blend(pal.color(QPalette.ColorRole.Window),
                     pal.color(QPalette.ColorRole.WindowText), _LEER)

    def set_filled(self, anzahl: int) -> bool:
        """True, wenn sich etwas geändert hat (dann lohnt Neumalen)."""
        anzahl = max(0, min(SEGMENTE, anzahl))
        if anzahl == self.filled:
            return False
        self.filled = anzahl
        return True

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt-Name)
        maler = QPainter(self)
        breite = (self.width() - _LUECKE * (SEGMENTE - 1)) / SEGMENTE
        voll, leer = self.full_color(), self.empty_color()
        for i in range(SEGMENTE):
            maler.fillRect(QRectF(i * (breite + _LUECKE), 0, breite, self.height()),
                           voll if i < self.filled else leer)
        maler.end()


class StartupSplash(QFrame):
    """Kleines rahmenloses Fenster mit Programmname, Schritt, Balken
    und Zähler."""

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.SplashScreen
                         | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("startupSplash")
        self.setFrameShape(QFrame.Shape.Box)
        self.setLineWidth(1)
        self.setFixedWidth(BREITE)

        icon = QLabel()
        bild = QPixmap(str(config.APP_ICON_PNG))
        if not bild.isNull():
            icon.setPixmap(bild.scaled(ICON_PX, ICON_PX,
                                       Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation))
        icon.setFixedSize(ICON_PX, ICON_PX)

        self.title_label = QLabel(f"PoE-VIEW2 v{__version__}")
        schrift = self.title_label.font()
        schrift.setBold(True)
        schrift.setPointSizeF(schrift.pointSizeF() * 1.2)
        self.title_label.setFont(schrift)
        self.status_label = QLabel("Starting…")
        self.count_label = QLabel("")
        pal = self.count_label.palette()
        pal.setColor(QPalette.ColorRole.WindowText, self.dim_color())
        self.count_label.setPalette(pal)

        texte = QVBoxLayout()
        texte.setSpacing(4)
        texte.addWidget(self.title_label)
        texte.addWidget(self.status_label)
        self.bar = SegmentBar()
        texte.addWidget(self.bar)
        texte.addWidget(self.count_label)
        zeile = QHBoxLayout(self)
        zeile.setContentsMargins(16, 14, 16, 14)
        zeile.setSpacing(14)
        zeile.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        zeile.addLayout(texte, 1)

        self._start = time.perf_counter()
        self._step_start = self._start
        self._current: str | None = None
        self._durations: list[tuple[str, float]] = []

    def dim_color(self):
        pal = self.palette()
        return blend(pal.color(QPalette.ColorRole.WindowText),
                     pal.color(QPalette.ColorRole.Window), _DIM)

    def show_centered(self) -> None:
        """Zeigen, mittig auf dem Bildschirm unter dem Mauszeiger, und
        einmal die Ereignisse abarbeiten, damit Windows das Fenster
        wirklich darstellt — danach reicht ``repaint()``. Hier ist das
        ungefährlich: Das Hauptfenster gibt es noch nicht."""
        self.adjustSize()
        bildschirm = (QGuiApplication.screenAt(QCursor.pos())
                      or QGuiApplication.primaryScreen())
        if bildschirm is not None:
            flaeche = bildschirm.availableGeometry()
            self.move(flaeche.center() - self.rect().center())
        self.show()
        QGuiApplication.processEvents()

    def step(self, text: str) -> None:
        """Nächsten Schritt anzeigen und den vorigen ausmessen."""
        self._close_step()
        self._current = text
        self.status_label.setText(text)
        self.bar.set_filled(0 if text in STEPS_WITH_PROGRESS else SEGMENTE)
        if text in STEPS:
            self.count_label.setText(f"Step {STEPS.index(text) + 1} of {len(STEPS)}")
        if self.isVisible():
            self.repaint()

    def fraction(self, anteil: float) -> None:
        """Fortschritt innerhalb des laufenden Schritts, 0..1. Malt nur
        den Balken neu und nur, wenn ein Abschnitt dazukommt."""
        if self.bar.set_filled(int(anteil * SEGMENTE)) and self.isVisible():
            self.bar.repaint()

    def _close_step(self) -> None:
        jetzt = time.perf_counter()
        if self._current is not None:
            self._durations.append((self._current, jetzt - self._step_start))
        self._step_start = jetzt

    def finish(self) -> None:
        """Schließen und die Dauer der Schritte ins Log schreiben."""
        self._close_step()
        self._current = None
        gesamt = time.perf_counter() - self._start
        teile = ", ".join(f"{t.rstrip('…')} {d:.1f} s" for t, d in self._durations)
        log.info("Start: Hauptfenster nach %.1f s (%s)", gesamt, teile)
        self.close()
