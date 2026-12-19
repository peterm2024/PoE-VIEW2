"""Kein Test darf an Peters echte Daten. Die Fixture in ``conftest.py``
biegt ``config.APP_DATA_DIR`` um; ein Pfad, den ein Modul schon beim Import
daraus baut, entgeht ihr (FALLSTRICKE #118)."""

import importlib
import pkgutil
from pathlib import Path

import poe_view
from poe_view import config

# Beim Sammeln der Tests, also bevor die Fixture greift: sowohl der echte
# Pfad als auch der Import ALLER Module. Erst im Test importiert, bekämen sie
# schon den umgebogenen Ordner, und der Wächter sähe nichts.
_ECHT = config.APP_DATA_DIR
_MODULE = [importlib.import_module(m.name)
           for m in pkgutil.walk_packages(poe_view.__path__, "poe_view.")]


def test_no_module_holds_a_path_into_the_real_data_folder() -> None:
    assert config.APP_DATA_DIR != _ECHT, "Die Fixture aus conftest.py fehlt"
    treffer = []
    for modul in _MODULE:
        for name, wert in vars(modul).items():
            if isinstance(wert, Path) and (wert == _ECHT or _ECHT in wert.parents):
                treffer.append(f"{modul.__name__}.{name}")
    assert treffer == [], "als Funktion bilden statt als Modul-Konstante"
