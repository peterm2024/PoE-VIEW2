"""Reiter "Recruits" des Kingsmarch-Fensters und die Anzeige im Spiel (§4.84).

Ablauf: Raulfs Fenster ist offen, die Taste wird gedrückt, PoE-VIEW2 liest
ein Bild und schreibt neben jeden Arbeiter, wofür er sich am ehesten lohnt,
links die angebotenen, rechts die eigenen (Peter, 2026-12-27: "Da könntest du
ja auch ein Overlay für schreiben"). Dieselbe Taste liest das Workers-Fenster
einer Station; dort sagt das Schild, ob jemand an DIESE Station gehört.
Die Taste gehört uns nur in Kingsmarch, solange das Fenster offen ist und
das Spiel vorn; überall sonst bleibt sie beim Delve-Ring (dieselbe
Vorgabe "^").

Die Anzeige beschreibt die Liste von eben. Ein Klick (neu würfeln,
anheuern) kann sie ändern, und nachsehen dürfen wir nicht von selbst
(GGG: ein Tastendruck, ein Bild) — also verschwindet sie beim ersten
Klick, spätestens nach ``SHOW_MS``.
"""

from __future__ import annotations

import html
import logging
import statistics
import sys
from collections.abc import Callable

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QGridLayout, QHBoxLayout,
                               QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from poe_view import extras
from poe_view.extras.kingsmarch import recruit_log
from poe_view.extras.kingsmarch.recruits import (JOBS, RANKS, Recruit, Sheet, Skill, read_recruits)
from poe_view.extras.kingsmarch.workers import Workers, read_workers
from poe_view.services import delve_ocr
from poe_view.ui import game_capture
from poe_view.ui.delve_ring import hide_from_capture
from poe_view.ui.game_capture import LEFT_OF_ONE, GlobalHotkey, KeyDialog, key_label
from poe_view.ui.theme import DASH_OK

log = logging.getLogger(__name__)

AREA_ID = "KalguuranSettlersLeague"         # Kingsmarch in der Client.txt
SHOW_MS = 30_000
_HOTKEY_ID = 0xD32
_WAEHLEN = "choose"
_KEY = "extras/kingsmarch/recruit_key"
_RANK_KEY = "extras/kingsmarch/min_rank/"
_NICHT = 9                                  # gespeicherter Mindestrang für "nicht gesucht"
_SPALTEN = ("Jobs", "Cost", "Wage per hour", "Best used for", "Gold per work-hour", "Compared")


def _name(skill: Skill) -> str:
    return f"{skill.job or '?'} {RANKS[skill.rank - 1] if skill.rank else '?'}"


def compared(urteil: recruit_log.Verdict, kurz: bool = False) -> str:
    """``kurz`` fürs Schild, dort steht der Beruf schon darüber."""
    beruf = "" if kurz else f" with {urteil.skill.job}"
    if urteil.share is None:
        return (f"only {urteil.seen} other{'' if urteil.seen == 1 else 's'}{beruf} seen so far"
                if urteil.seen else f"first one{beruf} seen")
    return f"cheaper than {urteil.cheaper_than} of {urteil.seen}{beruf}" + ("" if kurz else " seen")


def _gold(zahl: float | None) -> str:
    return "?" if zahl is None else f"{zahl:,.0f}"


class RecruitOverlay(QWidget):
    """Ein Schild je Arbeiter. Lässt jeden Klick durch und fehlt auf unseren
    eigenen Bildern."""

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.labels: list[QLabel] = []
        self._ende = QTimer(self)
        self._ende.setSingleShot(True)
        self._ende.timeout.connect(self.hide)
        self._klick = QTimer(self)
        self._klick.setInterval(40)
        self._klick.timeout.connect(self._geklickt)

    def pop(self, schilder: list[tuple[QRect, str, bool]]) -> None:
        """``(Platz auf dem Bildschirm, Text, lohnt sich)`` je Schild."""
        for label in self.labels:
            label.deleteLater()
        self.labels = []
        if not schilder:
            self.hide()
            return
        ganz = QRect(schilder[0][0])
        for platz, _text, _gut in schilder:
            ganz = ganz.united(platz)
        self.setGeometry(ganz)
        for platz, text, gut in schilder:
            label = QLabel(text, self)
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setStyleSheet(
                f"background: #14181d; color: #ffffff; padding: 1px 6px;"
                f" font-size: {max(9, round(platz.height() * 0.193))}px;"
                f" border: 2px solid {DASH_OK if gut else '#5b6470'}; border-radius: 3px;")
            label.setGeometry(platz.translated(-ganz.topLeft()))
            label.show()
            self.labels.append(label)
        self.show()
        hide_from_capture(self)
        self._ende.start(SHOW_MS)
        self._klick.start()

    def _geklickt(self) -> None:
        if left_button_down() or not game_capture.game_is_foreground():
            self.hide()

    def hideEvent(self, event) -> None:  # noqa: N802 — Qt-Name
        self._ende.stop()
        self._klick.stop()
        super().hideEvent(event)


def left_button_down() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)


class RecruitPanel(QWidget):
    def __init__(self, league: Callable[[], str], area: Callable[[], str],
                 grab: Callable[[], QImage | None] = game_capture.grab_game_window,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._league, self._area, self._grab = league, area, grab
        self.recruits: tuple[Recruit, ...] = ()
        self._station = ""                  # Beruf der gelesenen Station
        self.overlay = RecruitOverlay()
        self._hotkey = GlobalHotkey(self.read_now, _HOTKEY_ID)
        self._wache = QTimer(self)
        self._wache.setInterval(300)
        self._wache.timeout.connect(self._taste_abgleichen)

        self.help = QLabel(
            "Open Raulf's Recruitment window in Kingsmarch and press the key: PoE-VIEW2 takes one "
            "picture, reads both lists and writes next to each worker, on offer or already yours, "
            "what they are best used for. Scroll your own list and press again for the rest. "
            "It works the same in the Workers window of a station on the Kingsmarch map: there a "
            "green note marks who belongs at this station. "
            "The notes disappear with your next click, because the list may change with it.\n"
            "A work-hour is what a rank I worker does in one hour; a higher rank does "
            "1.5, 2.05, 2.72 or 3.5 times as much (poewiki.net). A low price per work-hour "
            "means a cheap worker. For Shipping and Mapping the rank also lowers the risk.")
        self.help.setWordWrap(True)
        aufbau = QVBoxLayout(self)
        aufbau.addWidget(self.help)
        aufbau.addLayout(self._tasten_zeile())
        aufbau.addLayout(self._gesucht())

        self.table = QTableWidget(0, len(_SPALTEN))
        self.table.setHorizontalHeaderLabels(_SPALTEN)
        self.seen_table = QTableWidget(len(JOBS), 5)
        self.seen_table.setHorizontalHeaderLabels(
            ("Job", "Workers seen", "Cheapest work-hour", "Middle work-hour", ""))
        for tabelle in (self.table, self.seen_table):
            tabelle.verticalHeader().setVisible(False)
            tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            tabelle.setAlternatingRowColors(True)
            tabelle.setWordWrap(False)
            tabelle.horizontalHeader().setStretchLastSection(True)
        aufbau.addWidget(QLabel("Last list"))
        aufbau.addWidget(self.table, 3)
        aufbau.addWidget(QLabel("What such workers cost, from the lists you have read"))
        aufbau.addWidget(self.seen_table, 3)
        self._zeigen()

    # --- Einstellungen ---------------------------------------------------- #

    def _tasten_zeile(self) -> QHBoxLayout:
        gespeichert = str(extras.settings().value(_KEY, LEFT_OF_ONE))
        self.key_combo = QComboBox()
        self.key_combo.addItem("No key", "")
        self.key_combo.addItem(key_label(LEFT_OF_ONE), LEFT_OF_ONE)
        if gespeichert not in ("", LEFT_OF_ONE):
            self.key_combo.addItem(key_label(gespeichert), gespeichert)
        self.key_combo.addItem("Choose a key…", _WAEHLEN)
        self.key_combo.setCurrentIndex(max(0, self.key_combo.findData(gespeichert)))
        self._vorige = self.key_combo.currentIndex()
        self.key_combo.setToolTip(
            "Works in Kingsmarch while this window is open and Path of Exile is in front;\n"
            "the game does not see the key then. It may be the same one as for the Delve ring.\n"
            "The picture is never sent anywhere. Only if something on it could not be read is\n"
            "the list kept on this PC, in the log folder.")
        self.key_combo.currentIndexChanged.connect(self._taste_gewaehlt)
        self.status = QLabel()
        zeile = QHBoxLayout()
        zeile.addWidget(QLabel("Key:"))
        zeile.addWidget(self.key_combo)
        zeile.addWidget(self.status, 1)
        return zeile

    def _gesucht(self) -> QGridLayout:
        """Je Beruf der Mindestrang. Die Plätze sind begrenzt (12 Miner, 6 je
        Schiff), deshalb zählt nicht nur der Preis."""
        raster = QGridLayout()
        raster.addWidget(QLabel("Looking for:"), 0, 0)
        self.rank_combos: dict[str, QComboBox] = {}
        for i, job in enumerate(JOBS):
            box = QComboBox()
            box.addItem("any rank", 1)
            for rang in range(2, 6):
                box.addItem(f"rank {RANKS[rang - 1]}" + (" or higher" if rang < 5 else ""), rang)
            box.addItem("not needed", _NICHT)
            wert = extras.settings().value(_RANK_KEY + job, 1)
            box.setCurrentIndex(max(0, box.findData(int(wert) if str(wert).isdigit() else 1)))
            box.currentIndexChanged.connect(lambda _i, job=job: self._gesucht_geaendert(job))
            self.rank_combos[job] = box
            raster.addWidget(QLabel(job), 0, i + 1)
            raster.addWidget(box, 1, i + 1)
        raster.setColumnStretch(len(JOBS) + 1, 1)
        return raster

    def wanted(self) -> dict[str, int]:
        return {job: box.currentData() for job, box in self.rank_combos.items()
                if box.currentData() != _NICHT}

    def _gesucht_geaendert(self, job: str) -> None:
        extras.settings().setValue(_RANK_KEY + job, self.rank_combos[job].currentData())
        self.overlay.hide()                 # beschreibt noch die alte Auswahl
        self._zeigen()

    # --- Taste -------------------------------------------------------------- #

    def _taste_fragen(self) -> str:
        """Eigene Methode, damit Tests nicht auf einen Tastendruck warten."""
        dialog = KeyDialog(self)
        return dialog.chosen if dialog.exec() else ""

    def _taste_gewaehlt(self) -> None:
        box = self.key_combo
        if box.currentData() == _WAEHLEN:
            neu = self._taste_fragen()
            box.blockSignals(True)
            if neu:
                if box.count() > 3:         # höchstens eine frei gewählte
                    box.removeItem(2)
                box.insertItem(2, key_label(neu), neu)
                box.setCurrentIndex(2)
            else:
                box.setCurrentIndex(self._vorige)
            box.blockSignals(False)
        self._vorige = box.currentIndex()
        extras.settings().setValue(_KEY, box.currentData())
        self._hotkey.unregister()
        self._taste_abgleichen()

    def wants_key(self) -> bool:
        """Ob die Taste gerade uns gehören soll. Ohne Client.txt ist das
        Gebiet unbekannt (""), dann gilt nur: Fenster offen, Spiel vorn."""
        return (bool(self.key_combo.currentData()) and not self.window().isHidden()
                and self._area() in ("", AREA_ID) and game_capture.game_is_foreground())

    def _taste_abgleichen(self) -> None:
        soll = self.wants_key()
        if soll and not self._hotkey.active:
            name = self.key_combo.currentData()
            self.status.setText("" if self._hotkey.register(name) else
                                f"{key_label(name)} is in use by the Delve ring or another program.")
        elif not soll and self._hotkey.active:
            self._hotkey.unregister()

    def start(self) -> None:
        self._taste_abgleichen()
        self._wache.start()

    def stop(self) -> None:
        self._wache.stop()
        self._hotkey.unregister()
        self.overlay.hide()

    # --- Lesen ---------------------------------------------------------------- #

    def read_now(self) -> None:
        """Ein Tastendruck, ein Bild."""
        self.overlay.hide()
        bild = self._grab()
        # Das Workers-Fenster zuerst: Es steht fest in der Mitte und ist
        # schnell ausgeschlossen.
        blatt = (read_workers(bild) or read_recruits(bild)) if bild is not None else None
        if blatt is None:
            self.status.setText("No list of workers found. Is the Recruitment or a Workers "
                                "window open?")
            return
        self._station = blatt.job if isinstance(blatt, Workers) else ""
        self.recruits = blatt.recruits
        recruit_log.add(self._league(), self.recruits)
        self._aufheben(bild, blatt)
        unklar = sum(not r.complete for r in self.recruits)
        eigene = sum(r.own for r in self.recruits)
        self.status.setText(f"{len(self.recruits)} workers read"
                            + (f", {eigene} of them yours"
                               if eigene and not isinstance(blatt, Workers) else "")
                            + (f" for {self._station}" if self._station else "")
                            + (f", {unklar} not completely" if unklar else ""))
        self._zeigen()
        self.overlay.pop([(game_capture.game_to_screen(blatt.label_rect(r)),
                           *self._schild(r)) for r in self.recruits])

    @staticmethod
    def _aufheben(bild: QImage, blatt: Sheet | Workers) -> None:
        """Was nicht zu lesen war, und jeden neuen Arbeiter mit Rang V: Dessen
        Ring war bisher nur an zwei Symbolen zu messen."""
        fehlt = [f"{'worker' if r.own else 'recruit'} {r.row + 1}"
                 for r in blatt.recruits if not r.complete]
        fehlt += [f"{_name(s)} ({r.row + 1})" for r in blatt.recruits for s in r.skills
                  if s.rank == 5 and not r.own]
        if fehlt:
            ganz = QRect()
            for r in blatt.recruits:
                ganz = ganz.united(blatt.row_rect(r))
            delve_ocr.keep_image(bild.copy(ganz.adjusted(-12, -12, 12, 12)),
                                 fehlt, prefix="recruits")

    def _urteil(self, r: Recruit) -> recruit_log.Verdict | None:
        """Der Mindestrang gilt fürs Anheuern. Wer schon da ist, soll etwas tun."""
        gesucht = self.wanted()
        return recruit_log.judge(r, self._gesehen, dict.fromkeys(gesucht, 1) if r.own else gesucht)

    def _schild(self, r: Recruit) -> tuple[str, bool]:
        """Text und ob der Rahmen grün wird: bei Raulf für einen günstigen
        Arbeiter, an einer Station für einen, der hierher gehört."""
        urteil = self._urteil(r)
        hier = (recruit_log.judge(r, self._gesehen, {self._station: 1})
                if self._station else None)
        if hier is not None:
            passt = urteil is None or urteil.skill.job == self._station
            return (f"<b>{_name(hier.skill)}</b><br>{_gold(hier.price)} gold per work-hour<br>"
                    + ("best used here" if passt else
                       f"better used for {_name(urteil.skill)}"), passt)
        if self._station and r.complete:
            return (f"cannot do {self._station}"
                    + (f"<br>best used for {_name(urteil.skill)}" if urteil else ""), False)
        if urteil is not None:
            return (f"<b>{_name(urteil.skill)}</b><br>{_gold(urteil.price)} gold per work-hour<br>"
                    f"{html.escape(compared(urteil, kurz=True))}", urteil.good)
        if r.wage is None:
            return "the wage could not be read", False
        if not r.complete:
            return "a job symbol could not be read", False
        return "none of the jobs you need" if r.own else "not what you are looking for", False

    # --- Anzeige ---------------------------------------------------------------- #

    def _zeigen(self) -> None:
        liga = self._league()
        self._gesehen = [r for name, r in recruit_log.load() if name == liga]
        self.table.setRowCount(len(self.recruits))
        for i, r in enumerate(self.recruits):
            urteil = self._urteil(r)
            texte = (", ".join(map(_name, r.skills)), "yours" if r.own else _gold(r.cost),
                     _gold(r.wage),
                     _name(urteil.skill) if urteil else "",
                     _gold(urteil.price) if urteil else "",
                     compared(urteil) if urteil else self._schild(r)[0])
            for col, text in enumerate(texte):
                self._zelle(self.table, i, col, text, rechts=col in (1, 2, 4),
                            fett=bool(urteil and urteil.good))
        for i, job in enumerate(JOBS):
            preise = recruit_log.prices(self._gesehen, job)
            texte = (job, str(len(preise)), _gold(preise[0]) if preise else "",
                     _gold(statistics.median(preise)) if preise else "")
            for col, text in enumerate(texte):
                self._zelle(self.seen_table, i, col, text, rechts=col > 0)

        for tabelle in (self.table, self.seen_table):
            tabelle.resizeColumnsToContents()
            for col in range(tabelle.columnCount() - 1):    # samt Fettschrift und Innenabstand
                tabelle.setColumnWidth(col, tabelle.columnWidth(col) + 20)

    @staticmethod
    def _zelle(tabelle: QTableWidget, zeile: int, col: int, text: str, rechts: bool,
               fett: bool = False) -> None:
        zelle = QTableWidgetItem(text)
        zelle.setTextAlignment((Qt.AlignmentFlag.AlignRight if rechts else Qt.AlignmentFlag.AlignLeft)
                               | Qt.AlignmentFlag.AlignVCenter)
        if fett:
            schrift = zelle.font()
            schrift.setBold(True)
            zelle.setFont(schrift)
        tabelle.setItem(zeile, col, zelle)

    def refresh(self) -> None:
        self._zeigen()
