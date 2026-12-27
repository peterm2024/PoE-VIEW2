# -*- mode: python ; coding: utf-8 -*-
"""Build-Rezept für die eigenständige Windows-.exe (siehe RELEASING.md).

Aufruf: pyinstaller PoE-VIEW2.spec
Ergebnis: dist/PoE-VIEW2.exe (Single-File, kein Python nötig).

`collect_all('keyring')` ist nötig, weil keyring seine Backends (hier:
Windows Credential Manager) über einen dynamischen Plugin-Mechanismus
lädt, den PyInstallers statische Analyse allein nicht findet — ohne das
würde die gepackte .exe zur Laufzeit keinen Token speichern können.

Das Icon wird dreifach gebraucht: `icon=` unten brennt die .ico fest in
die .exe (das ist es, was Explorer und Taskleiste anzeigen), der Eintrag
in `datas` legt dieselbe Datei zusätzlich ins Bundle, weil `main.py` sie
zur Laufzeit als Fenster-Icon setzt, und die .png daneben zeigt das
Hilfe-Fenster unter "About" an (Qts Rich Text kommt mit einer
mehrstufigen .ico nicht zurecht). **Fehlt die .png im Bundle, bleibt in
der gepackten .exe ein leerer Rahmen stehen, während sie ungepackt
sauber erscheint** — genau die Sorte Unterschied, die erst beim
manuellen Test der .exe auffällt (RELEASING.md §2). Beide Dateien
erzeugt `python tools/make_icon.py`.

Die Texterkennung für den Ring im Delve-Fenster (winrt, seit v0.32.0 auch
in der .exe) kommt über ihre eigenen PyInstaller-Hooks mit
(`winrt/__pyinstaller`); dafür müssen die Pakete aus `requirements-ocr.txt`
in der Build-.venv liegen. Die Modulnamen stehen zusätzlich als
hiddenimports da: `delve_ocr` importiert sie erst beim ersten Lesen und
fragt vorher nur `find_spec`.
"""
import os
import runpy

from PyInstaller.utils.hooks import collect_all

datas = [('assets/PoE-VIEW2.ico', 'assets'), ('assets/PoE-VIEW2.png', 'assets')]
binaries = []
hiddenimports = ['keyring.backends.Windows',
                 'winrt.windows.media.ocr', 'winrt.windows.graphics.imaging',
                 'winrt.windows.storage.streams', 'winrt.windows.foundation',
                 'winrt.windows.foundation.collections', 'winrt.windows.globalization']
# Was ein Modul von außen (.pvx, §4.88) importieren darf, sieht PyInstaller
# nirgends. Die Schnittstelle selbst benutzt das Programm nur über Module.
zusagen = runpy.run_path(os.path.join(SPECPATH, 'poe_view', 'extras', 'contract.py'))
hiddenimports += [*zusagen['STDLIB'], *zusagen['QT'], 'poe_view.extras.api']
tmp_ret = collect_all('keyring')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PoE-VIEW2',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets/PoE-VIEW2.ico',
)
