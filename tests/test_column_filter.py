"""Filterfelder im Spaltenkopf (``column_filter.FilterHeader``): die
Vorschlagsliste darf beim Fokus nicht ersetzt werden (FALLSTRICKE #102)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from poe_view.ui.column_filter import FilterHeader

REPO = Path(__file__).resolve().parent.parent

# Der Ablauf aus Peters Absturz vom 2026-12-11, als eigener Prozess — ein
# Absturz hier risse sonst die ganze Testsuite mit. Ins Feld tippen, die
# Vorschlagsliste erscheint, ein Klick auf einen Vorschlag schließt sie;
# Qt gibt dem Feld dabei den Fokus zurück, und der Fokus-Slot holt die
# Vorschläge neu (wie ``MainWindow._build_column_filter_edit``).
_SKRIPT = """
import sys
sys.path.insert(0, {repo!r})
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTableView
from poe_view.ui.column_filter import FilterHeader

app = QApplication(sys.argv)
werte = ["MainInventory", "Helm", "Weapon", "Main Hand", "Ring"]
model = QStandardItemModel(len(werte), 2)
for r, w in enumerate(werte):
    model.setItem(r, 0, QStandardItem(w))
view = QTableView()
kopf = FilterHeader(view)
view.setHorizontalHeader(kopf)
view.setModel(model)
kopf.set_column_count(2)
fokus = [0]

def beim_fokus(col):
    fokus[0] += 1
    # Mal dieselben, mal neue Werte — ein Abruf kann sie gerade ändern.
    kopf.set_suggestions(col, werte + ["Extra %d" % (fokus[0] % 2)])

kopf.field_focused.connect(beim_fokus)
view.resize(500, 300)
view.show()
QTest.qWaitForWindowExposed(view)
edit = kopf.filter_edit(0)

def ablauf():
    edit.setFocus()
    QTest.qWait(100)
    QTest.keyClicks(edit, "ma")
    QTest.qWait(200)
    popup = edit.completer().popup()
    assert popup.isVisible(), "Vorschlagsliste nicht offen"
    vorher = fokus[0]
    rect = popup.visualRect(popup.model().index(0, 0))
    QTest.mouseClick(popup.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    QTest.qWait(300)
    assert fokus[0] > vorher, "der Fokus kam nicht zurück — Ablauf nicht nachgestellt"
    print("UEBERLEBT", edit.text(), flush=True)
    app.quit()

QTimer.singleShot(200, ablauf)
app.exec()
"""


def test_clicking_a_suggestion_does_not_crash(tmp_path) -> None:
    """Peter, 2026-12-11: "ich glaube es ist gerade sang und klanglos
    gecrashed" — zweimal am Abend. Ursache war ein neuer Completer beim
    Fokus, während Qt den alten samt Liste noch schloss."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", _SKRIPT.format(repo=str(REPO))],
                       cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "UEBERLEBT MainInventory" in r.stdout


def test_new_suggestions_keep_the_same_completer(qapp) -> None:
    """Neue Werte tauschen nur die Liste, nie den Completer — auch eine
    leere Liste nicht, denn auch ein ``setCompleter(None)`` beim Fokus löst
    den alten ab, während seine Liste womöglich gerade schließt."""
    kopf = FilterHeader()
    kopf.set_column_count(1)
    kopf.set_suggestions(0, ["Helm", "Ring"])
    completer = kopf.filter_edit(0).completer()
    assert completer is not None

    kopf.set_suggestions(0, ["Amulet"])
    assert kopf.filter_edit(0).completer() is completer
    assert completer.model().stringList() == ["Amulet"]
    assert kopf.filter_edit(0)._suggestions == ["Amulet"]

    kopf.set_suggestions(0, [])
    assert kopf.filter_edit(0).completer() is completer
    assert completer.model().stringList() == []


def test_no_completer_before_there_are_values(qapp) -> None:
    kopf = FilterHeader()
    kopf.set_column_count(1)
    kopf.set_suggestions(0, [])
    assert kopf.filter_edit(0).completer() is None




def test_the_fields_stay_below_the_names_when_qt_asks_mid_calculation(qapp) -> None:
    """Peters Screenshot vom 2026-12-11: Nach einem Abruf lagen die
    Filterfelder auf den Spaltennamen (FALLSTRICKE #103). Qt ruft
    ``updateGeometries`` dabei aus der eigenen Höhenberechnung heraus, in
    der ``QHeaderView::sizeHint`` vorübergehend 0 liefert. Nachgestellt im
    echten Fenster nur mit echten Daten (die Summenzeile muss sich
    verschieben); hier wird genau dieser Zwischenstand vorgegeben."""
    from PySide6.QtGui import QStandardItemModel
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QTableView

    view = QTableView()
    kopf = FilterHeader(view)
    view.setHorizontalHeader(kopf)
    view.setModel(QStandardItemModel(2, 3))
    kopf.set_column_count(3)
    view.resize(400, 200)
    view.show()
    try:
        QTest.qWait(50)
        richtig = kopf.label_height()
        assert richtig > 0 and kopf.filter_edit(1).y() == richtig

        echt = kopf.label_height
        kopf.label_height = lambda: 0          # der Zwischenstand mitten in sizeHint
        kopf.updateGeometries()
        # ... und in diesem Moment ändert sich eine Breite: Die Felder
        # müssen danach trotzdem an der neuen Stelle sitzen.
        kopf.resizeSection(0, kopf.sectionSize(0) + 40)
        kopf.label_height = echt
        QTest.qWait(50)

        assert [kopf.filter_edit(c).y() for c in range(3)] == [richtig] * 3
        assert [kopf.filter_edit(c).x() for c in range(3)] == [
            kopf.sectionViewportPosition(c) + 1 for c in range(3)]
    finally:
        view.close()
        view.deleteLater()
