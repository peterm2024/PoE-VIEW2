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
import math
import statistics
import sys
from collections.abc import Callable

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QGridLayout, QHBoxLayout,
                               QLabel, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from poe_view import extras
from poe_view.extras.kingsmarch import advice, crew, output, recruit_log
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
_IDLE_KEY = "extras/kingsmarch/idle_from"
_NICHT = 9                                  # gespeicherter Mindestrang für "nicht gesucht"
_SPALTEN = ("Jobs", "Cost", "Wage/h", "Best used for", "Makes/h", "Gold per 1,000",
            "Value/gold", "Gold per work-hour", "All seen so far", "Your own workers")


def _name(skill: Skill) -> str:
    return f"{skill.job or '?'} {RANKS[skill.rank - 1] if skill.rank else '?'}"


def compared(urteil: recruit_log.Verdict) -> str:
    if urteil.share is None:
        return (f"only {urteil.seen} other{'' if urteil.seen == 1 else 's'} seen so far"
                if urteil.seen else "first one seen")
    return f"cheaper than {urteil.cheaper_than} of {urteil.seen}"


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

    def pop(self, schilder: list[tuple[QRect, str, bool]], zeilen: int = 3) -> None:
        """``(Platz auf dem Bildschirm, Text, lohnt sich)`` je Schild;
        ``zeilen``: so viele Textzeilen müssen hineinpassen."""
        for label in self.labels:
            label.hide()                    # gelöscht wird erst später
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
                f" font-size: {max(9, round(platz.height() * (0.193 if zeilen < 4 else 0.157)))}px;"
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
                 parent: QWidget | None = None,
                 on_read: Callable[[], None] = lambda: None) -> None:
        super().__init__(parent)
        self._league, self._area, self._grab = league, area, grab
        self._on_read = on_read             # die eigenen können sich geändert haben
        self.recruits: tuple[Recruit, ...] = ()
        self._station = ""                  # Beruf der gelesenen Station
        self._ores: dict[Recruit, int] = {} # und woran dort jeder arbeitet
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
            "means a cheap worker. For Shipping and Mapping the rank also lowers the risk.\n"
            "Workers without work cost nothing, and the amount stays the same however long it takes. "
            "So your own are ranked by what the same work costs with them, and whoever is clearly "
            "dearer than your cheapest is better left idle. A new worker is measured against your "
            "cheapest too: green means the cost of hiring is back within "
            f"{advice.PAYBACK_HOURS} hours of work.")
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
        self.idle_spin = QSpinBox()
        self.idle_spin.setRange(1, 99)
        self.idle_spin.setSuffix("% cheaper")
        wert = str(extras.settings().value(_IDLE_KEY, advice.IDLE_FROM))
        self.idle_spin.setValue(int(wert) if wert.isdigit() else advice.IDLE_FROM)
        self.idle_spin.setToolTip(
            "Your own workers: from this difference on, the note says to leave a worker idle\n"
            "and let the cheaper one do the work. A lower number saves more gold, a higher\n"
            "one gets the work done sooner.")
        self.idle_spin.valueChanged.connect(self._schwelle_geaendert)
        raster.addWidget(QLabel("Leave idle if another is"), 0, len(JOBS) + 1)
        raster.addWidget(self.idle_spin, 1, len(JOBS) + 1)
        raster.setColumnStretch(len(JOBS) + 2, 1)
        return raster

    def wanted(self) -> dict[str, int]:
        return {job: box.currentData() for job, box in self.rank_combos.items()
                if box.currentData() != _NICHT}

    def _gesucht_geaendert(self, job: str) -> None:
        extras.settings().setValue(_RANK_KEY + job, self.rank_combos[job].currentData())
        self.overlay.hide()                 # beschreibt noch die alte Auswahl
        self._zeigen()

    def _schwelle_geaendert(self) -> None:
        extras.settings().setValue(_IDLE_KEY, self.idle_spin.value())
        self.overlay.hide()
        self._zeigen()
        self._on_read()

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
        self._station, self._ores = "", {}
        if isinstance(blatt, Workers):
            self._station, self._ores = blatt.job, dict(zip(blatt.recruits, blatt.ores))
        self.recruits = blatt.recruits
        recruit_log.add(self._league(), self.recruits)
        if any(r.own for r in self.recruits):
            crew.add(self._league(), crew.from_picture(bild, blatt), blatt.total)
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
                           *self._schild(r)) for r in self.recruits],
                         zeilen=4 if isinstance(blatt, Workers) else 3)
        self._on_read()

    @staticmethod
    def _aufheben(bild: QImage, blatt: Sheet | Workers) -> None:
        """Was nicht zu lesen war, und jeden neuen Arbeiter mit Rang V: Dessen
        Ring war bisher nur an zwei Symbolen zu messen."""
        fehlt = [f"{'worker' if r.own else 'recruit'} {r.row + 1}"
                 for r in blatt.recruits if not r.complete]
        fehlt += [f"{_name(s)} ({r.row + 1})" for r in blatt.recruits for s in r.skills
                  if s.rank == 5 and not r.own]
        titel = 0
        if isinstance(blatt, Workers) and output.UNKNOWN in blatt.ores:
            # Von Amber und Bismuth fehlen die Namen noch als Vorlage.
            fehlt, titel = [*fehlt, "ore"], round(110 * blatt.scale)
        if fehlt:
            ganz = QRect()
            for r in blatt.recruits:
                ganz = ganz.united(blatt.row_rect(r))
            delve_ocr.keep_image(bild.copy(ganz.adjusted(-12, -12 - titel, 12, 12)),
                                 fehlt, prefix="recruits")

    def _urteil(self, r: Recruit) -> recruit_log.Verdict | None:
        """Der Mindestrang gilt fürs Anheuern. Wer schon da ist, soll etwas tun."""
        gesucht = self.wanted()
        return recruit_log.judge(r, self._gesehen, dict.fromkeys(gesucht, 1) if r.own else gesucht)

    def _ertrag(self, r: Recruit, skill: Skill) -> output.Output | None:
        """An der Station mit dem Erz, an dem der Arbeiter dort arbeitet, sonst
        mit Verisium."""
        if skill.job == self._station and r in self._ores:
            return output.output(skill.job, skill.rank, self._ores[r])
        return output.output(skill.job, skill.rank)

    def _menge(self, r: Recruit, skill: Skill, preis: float) -> str:
        """Was er schafft und was das kostet. Wo es keine zählbare Menge gibt,
        steht der Lohn je Arbeitsstunde."""
        ertrag = self._ertrag(r, skill)
        if ertrag is None:
            return "" if r.own and skill.job in advice.RISK else f"{_gold(preis)} gold per work-hour"
        if not ertrag.what:
            return f"about {_gold(round(ertrag.value, -3))} value/h"
        gold = f"{_gold(ertrag.per_thousand(r.wage))} gold/1k"
        if r.own and not self._station:     # das schmale Schild bei Raulf
            return f"{gold} {ertrag.what}"
        return f"{_gold(ertrag.per_hour)} {ertrag.what}/h, {gold}"

    def _einsatz(self, r: Recruit, skill: Skill, kurz: bool = False) -> tuple[str, bool]:
        """Für einen eigenen: arbeiten lassen oder nicht, verglichen mit den
        anderen eigenen (Peter, 2026-12-27: "lieber weniger Gold ausgeben und
        dafür länger im Hintergrund arbeiten lassen")."""
        if skill.job == self._station and self._ores.get(r) == output.NOTHING:
            return "no ore left, costs nothing", True
        return advice.advise(skill, advice.place(r, skill, self._eigene), self.idle_spin.value(),
                             kurz)

    def _angebot(self, r: Recruit) -> tuple[recruit_log.Verdict, str, bool] | None:
        """Für einen von Raulf: Beruf, Vergleich mit dem billigsten eigenen und ob
        er sich lohnt. Es zählt der Beruf, bei dem die Kosten zuerst wieder drin
        sind; bringt keiner etwas, der nach den Preisen übliche."""
        urteil = self._urteil(r)
        if urteil is None:
            return None
        gesucht = self.wanted()
        schnellste = None
        for s in r.skills:
            einzeln = recruit_log.judge(r, self._gesehen, {s.job: gesucht.get(s.job, _NICHT)})
            spart = einzeln and advice.saving(r, s, self._eigene)
            if (spart and spart[0] >= 0.5 and r.cost is not None
                    and not advice.riskier(s, spart[1])):
                stunden = r.cost / spart[0]
                if schnellste is None or stunden < schnellste[0]:
                    schnellste = stunden, spart[0], einzeln
        if schnellste and (schnellste[0] <= advice.PAYBACK_HOURS or schnellste[2].skill == urteil.skill):
            stunden, gold, einzeln = schnellste
            return (einzeln, f"saves {_gold(gold)}/h, cost back after {_gold(math.ceil(stunden))} h",
                    stunden <= advice.PAYBACK_HOURS)
        spart = advice.saving(r, urteil.skill, self._eigene)
        if spart is None:
            return urteil, compared(urteil), urteil.good
        if spart[0] >= 0.5:
            return urteil, f"saves {_gold(spart[0])}/h, but more risk", False
        return urteil, f"no better than yours at {_gold(spart[1].wage)}/h", False

    def _schild(self, r: Recruit) -> tuple[str, bool]:
        """Text und ob der Rahmen grün wird: bei Raulf für einen, der Gold spart,
        bei den eigenen für einen, der arbeiten soll. Der gelesene Lohn steht
        immer da, daran sieht man, ob richtig gelesen wurde (Peter, 2026-12-27)."""
        if r.wage is None:
            return "the wage could not be read", False
        lohn = f"{_gold(r.wage)}/h"
        urteil = self._urteil(r)
        hier = (recruit_log.judge(r, self._gesehen, {self._station: 1})
                if self._station else None)
        if self._station and hier is None and r.complete:
            return (f"{lohn}<br>cannot do {self._station}"
                    + (f"<br>best used for {_name(urteil.skill)}" if urteil else ""), False)
        if r.own and (hier or urteil):
            gemeint = hier or urteil
            text, gut = self._einsatz(r, gemeint.skill, kurz=not self._station)
            zeilen = [f"<b>{_name(gemeint.skill)}</b> · {lohn}",
                      self._menge(r, gemeint.skill, gemeint.price), text]
            if not gut and urteil and urteil.skill.job != gemeint.skill.job:
                zeilen.append(f"better used for {_name(urteil.skill)}")
            return "<br>".join(filter(None, zeilen)), gut
        if angebot := self._angebot(r):
            gemeint, text, gut = angebot
            return (f"<b>{_name(gemeint.skill)}</b> · {lohn}<br>"
                    f"{self._menge(r, gemeint.skill, gemeint.price)}<br>{html.escape(text)}", gut)
        if not r.complete:
            return f"{lohn}<br>a job symbol could not be read", False
        return (f"{lohn}<br>" + ("none of the jobs you need" if r.own
                                 else "not what you are looking for"), False)

    # --- Anzeige ---------------------------------------------------------------- #

    def _zeigen(self) -> None:
        liga = self._league()
        self._gesehen = [r for name, r in recruit_log.load() if name == liga]
        self._eigene = crew.load(liga).workers
        self.table.setRowCount(len(self.recruits))
        for i, r in enumerate(self.recruits):
            angebot = None if r.own else self._angebot(r)
            urteil = angebot[0] if angebot else self._urteil(r)
            ertrag = self._ertrag(r, urteil.skill) if urteil else None
            neben = angebot[1:] if angebot else self._einsatz(r, urteil.skill) if urteil else ("", False)
            texte = (", ".join(map(_name, r.skills)), "yours" if r.own else _gold(r.cost),
                     _gold(r.wage),
                     _name(urteil.skill) if urteil else "",
                     f"{_gold(ertrag.per_hour)} {ertrag.what}" if ertrag and ertrag.what else "",
                     _gold(ertrag.per_thousand(r.wage)) if ertrag and ertrag.what else "",
                     f"{ertrag.per_gold(r.wage):.0f}" if ertrag else "",
                     _gold(urteil.price) if urteil else "",
                     compared(urteil) if urteil else self._schild(r)[0].split("<br>")[-1],
                     neben[0])
            for col, text in enumerate(texte):
                self._zelle(self.table, i, col, text, rechts=col in (1, 2, 4, 5, 6, 7),
                            fett=neben[1])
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
