"""Nebenfenster merken sich Größe, Lage, Vollbild und Trennbalken
(§window_memory; Peter, 2026-12-27: "Atlas, Delve und Passiv-Tree merken
sich die Fensterwerte nicht")."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QSplitter

from poe_view.extras import settings
from poe_view.services.mod_collection import ModCollection
from poe_view.ui.main_window import MainWindow
from poe_view.ui.mod_album import ModAlbumDialog
from poe_view.ui.passive_tree_dialog import PassiveTreeDialog
from poe_view.ui.window_memory import remember_window


def _baum(parent=None):
    return PassiveTreeDialog("WitchOfPeter", "Marauder", {}, None, on_change=lambda: None,
                             parent=parent)


def _album(parent=None):
    return ModAlbumDialog(ModCollection(), parent)


def _hoehe(rechteck) -> tuple[int, int]:
    """Oberkante und Höhe. Die Breite taugt hier nicht: Der Offscreen-
    Bildschirm ist 800 breit, die Fenster sind es mindestens auch, und Qt
    rückt so ein Fenster beim Wiederherstellen zurecht. Lage und Breite sind
    nativ gemessen (ARCHITEKTUR §4.91)."""
    return rechteck.y(), rechteck.height()


FENSTER = pytest.mark.parametrize("bauen", [_baum, _album], ids=["baum", "album"])


@FENSTER
def test_size_and_place_come_back(qapp, bauen) -> None:
    eins = bauen()
    eins.show()
    eins.setGeometry(0, 60, 740, 610)
    eins.close()
    zwei = bauen()
    assert _hoehe(zwei.geometry()) == (60, 610) and not zwei.isMaximized()


@FENSTER
def test_maximized_comes_back_and_so_does_the_size_behind_it(qapp, bauen) -> None:
    eins = bauen()
    eins.show()
    eins.setGeometry(0, 60, 740, 610)
    qapp.processEvents()
    eins.showMaximized()
    qapp.processEvents()
    eins.close()
    zwei = bauen()
    assert zwei.isMaximized()
    assert _hoehe(zwei.normalGeometry()) == (60, 610)


def _mit_teiler() -> tuple[QDialog, QSplitter]:
    fenster, teiler = QDialog(), QSplitter()
    teiler.addWidget(QLabel("a"))
    teiler.addWidget(QLabel("b"))
    QHBoxLayout(fenster).addWidget(teiler)
    fenster.resize(600, 300)
    remember_window(fenster, "probe", teiler)
    fenster.show()
    return fenster, teiler


def test_the_splitter_comes_back(qapp) -> None:
    eins, teiler = _mit_teiler()
    teiler.setSizes([100, 460])
    gemerkt = teiler.sizes()
    assert gemerkt[0] < 200
    eins.close()
    zwei, teiler = _mit_teiler()
    assert teiler.sizes() == gemerkt
    zwei.close()


@pytest.mark.parametrize("bauen, name", [(_baum, "passive_tree"), (_album, "mod_album")])
def test_tree_and_album_keep_their_splitter(qapp, bauen, name) -> None:
    bauen_, fenster = bauen, bauen()
    fenster.show()
    teiler = fenster.findChild(QSplitter)
    vorher = teiler.sizes()
    teiler.setSizes([vorher[0] + 90, vorher[1] - 90])
    gemerkt = teiler.sizes()
    assert gemerkt != vorher
    fenster.close()
    assert settings().value(f"{name}/splitter")
    neu = bauen_()
    neu.show()
    assert neu.findChild(QSplitter).sizes() == gemerkt
    neu.close()


def test_quitting_with_the_window_open_remembers_it_too(qapp) -> None:
    """Mit dem Hauptfenster geht es zu, ohne ``finished`` zu senden."""
    win = MainWindow()
    offen, zu = _baum(win), _album(win)
    offen.show()
    offen.setGeometry(0, 60, 740, 610)
    zu.setGeometry(1, 2, 640, 520)                 # nie gezeigt: nichts zu merken
    win.close()
    assert _hoehe(_baum().geometry()) == (60, 610)
    assert settings().value("mod_album/geometry") is None


@pytest.mark.parametrize("unsinn", ["", "kein base64 äöü", "AAAA", 7])
def test_a_broken_entry_leaves_the_first_size(qapp, unsinn) -> None:
    settings().setValue("passive_tree/geometry", unsinn)
    settings().setValue("passive_tree/splitter", unsinn)
    fenster = _baum()
    assert (fenster.width(), fenster.height()) == (1000, 700)
    assert fenster.windowState() == Qt.WindowState.WindowNoState
