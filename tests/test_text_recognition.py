"""Tests für ``services/text_recognition``, ohne echte Erkennung."""

import sys

from PySide6.QtGui import QColor, QImage

from poe_view import config
from poe_view.services import text_recognition as o


def _bild() -> QImage:
    bild = QImage(64, 36, QImage.Format.Format_RGB32)
    bild.fill(QColor("#101010"))
    return bild


def test_the_exe_offers_it_too(monkeypatch) -> None:
    """Seit v0.32.0 (Peter: "Ja, als 'experimental'"). Es hängt nur an den
    Paketen, nicht daran, ob es die .exe ist."""
    monkeypatch.setattr(o.importlib.util, "find_spec", lambda name: object())
    for als_exe in (True, False):
        monkeypatch.setattr(config, "RUNNING_AS_EXE", als_exe)
        assert o.available() is (sys.platform == "win32")
    monkeypatch.setattr(o.importlib.util, "find_spec", lambda name: None)
    assert o.available() is False


def test_only_unread_pictures_are_kept_and_only_the_last_ones(qapp, monkeypatch) -> None:
    """Nur im Log-Ordner, den conftest umbiegt."""
    monkeypatch.setattr(o, "KEEP", 3)
    assert o.keep_image(_bild(), [], "mine") is None
    assert not o.unread_dir().exists()
    erstes = o.keep_image(_bild(), ["sulphite"], "mine")
    assert QImage(str(erstes)).width() == 64
    fremd = o.unread_dir() / "notiz.png"
    fremd.write_bytes(b"")
    neue = [o.keep_image(_bild(), ["map"], "mine") for _ in range(3)]
    assert not erstes.exists() and all(p.exists() for p in neue) and fremd.exists()


def test_a_picture_that_cannot_be_saved_costs_nothing(qapp, monkeypatch) -> None:
    monkeypatch.setattr(QImage, "save", lambda self, ziel: False)
    assert o.keep_image(_bild(), ["sulphite"], "mine") is None


def test_every_module_has_its_own_last_pictures(qapp, monkeypatch) -> None:
    monkeypatch.setattr(o, "KEEP", 1)
    bleibt = o.keep_image(_bild(), ["wage"], "recruits")
    for _ in range(3):
        letztes = o.keep_image(_bild(), ["map"], "mine")
    assert bleibt.exists() and letztes.exists() and len(list(o.unread_dir().iterdir())) == 2


def test_a_margin_and_a_new_size_keep_the_picture_in_the_middle(qapp) -> None:
    gross = o.with_margin(_bild())
    assert (gross.width(), gross.height()) == (64 + 80, 36 + 80)
    assert o.scaled(gross, 1) is gross and o.scaled(gross, 2).width() == 288
