"""Ein Widget als PNG speichern (§ui/image_export) — Peter, 2026-12-25:
"die Delve-Grafik/Mine per Rechtsklick als Grafik speicherbar machen"."""

from __future__ import annotations

from datetime import date

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QLabel

from poe_view.ui import image_export as ie


def test_the_file_name_is_safe_and_dated() -> None:
    heute = date.today().isoformat()
    assert ie.file_name("delve", "XP per hour", "Keepers") == f"delve-XP-per-hour-Keepers-{heute}.png"
    assert ie.file_name("delve-mine", "SSF: a/b") == f"delve-mine-SSF-a-b-{heute}.png"
    assert ie.file_name("delve-mine", "") == f"delve-mine-{heute}.png"


def test_saving_starts_in_documents_and_remembers_the_folder(qapp, tmp_path) -> None:
    bild = QLabel("Mine")
    bild.resize(120, 40)
    gefragt = []

    def frage(_eltern, _titel, vorschlag, _filter):
        gefragt.append(vorschlag)
        return str(tmp_path / "out" / "mine"), ""          # ohne Endung
    (tmp_path / "out").mkdir()
    pfad = ie.save_widget_image(bild, "x.png", ask=frage)
    assert gefragt[0].replace("\\", "/").endswith("Documents/PoE-VIEW2/x.png")
    assert pfad == tmp_path / "out" / "mine.png" and not QImage(str(pfad)).isNull()
    assert QImage(str(pfad)).width() == bild.grab().width()
    ie.save_widget_image(bild, "y.png", ask=frage)
    assert gefragt[1].replace("\\", "/").endswith("out/y.png")
    # Abgebrochen: nichts.
    assert ie.save_widget_image(bild, "z.png", ask=lambda *a: ("", "")) is None
