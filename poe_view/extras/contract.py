"""Was PoE-VIEW2 einem Modul zusagt (ARCHITEKTUR §4.88): die Nummer der
Schnittstelle und die Bibliotheken, die sicher in der .exe stecken.

Ohne eigene Importe, damit auch ``PoE-VIEW2.spec`` die Datei lesen kann.
"""

# Die Schnittstelle ``extras/api.py``, unabhängig von der Programmversion.
# Kommt etwas dazu, steigt die zweite Zahl, und alte Module laufen weiter.
# Fällt etwas weg oder ändert sich, steigt die erste: Dann muss jedes Modul
# nachziehen.
API_VERSION = (1, 2)

# PyInstaller packt nur ein, was das Programm selbst importiert. Ein Modul
# von außen sieht es nicht; was hier fehlt, fiele erst beim Nutzer auf.
STDLIB = (
    "abc", "base64", "bisect", "calendar", "collections", "collections.abc", "colorsys",
    "concurrent.futures", "contextlib", "copy", "csv", "ctypes", "ctypes.wintypes", "dataclasses", "datetime",
    "decimal", "difflib", "enum", "fnmatch", "fractions", "functools", "hashlib", "heapq",
    "html", "html.parser", "io", "itertools", "json", "logging", "math", "operator", "os",
    "pathlib", "random", "re", "statistics", "string", "struct", "sys", "textwrap", "threading",
    "time", "types", "typing", "unicodedata", "urllib.parse", "uuid", "weakref", "zlib",
)
QT = ("PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "shiboken6")
