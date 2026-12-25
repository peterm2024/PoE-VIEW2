"""Ein Widget als PNG speichern (§ui/image_export) — Peter, 2026-12-25:
"die Delve-Grafik/Mine per Rechtsklick als Grafik speicherbar machen"."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QLabel, QWidget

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
    # Größer als das Widget, gleiches Seitenverhältnis (Peter, 2026-12-25:
    # "in optimaler Auflösung").
    gespeichert = QImage(str(pfad))
    assert (gespeichert.width(), gespeichert.height()) == (ie.LONG_SIDE, round(ie.LONG_SIDE / 3))
    ie.save_widget_image(bild, "y.png", ask=frage)
    assert gefragt[1].replace("\\", "/").endswith("out/y.png")
    # Das Widget weiß es selbst besser: sein eigenes Bild.
    eigenes = QImage(7, 5, QImage.Format.Format_RGB32)
    pfad = ie.save_widget_image(bild, "e.png", lambda: eigenes, ask=frage)
    assert QImage(str(pfad)).width() == 7
    # Abgebrochen: nichts.
    assert ie.save_widget_image(bild, "z.png", ask=lambda *a: ("", "")) is None


class _Rand(QWidget):
    """Ein Strich von 1 Pixel, um Zeichnen von Hochrechnen zu unterscheiden."""

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt-Name
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("black"))
        p.fillRect(QRectF(10.25, 0, 0.5, 40), QColor("white"))


def test_the_picture_is_drawn_anew_not_enlarged(qapp) -> None:
    w = _Rand()
    w.resize(100, 40)
    bild = ie.render_widget(w)
    assert (bild.width(), bild.height()) == (4000, 1600)
    # Ein halber Pixel im Fenster wäre dort nur grau; neu gezeichnet ist er
    # 20 Pixel breit und ganz weiß.
    weiss = [x for x in range(300, 600) if bild.pixelColor(x, 800).lightness() > 250]
    assert weiss[0] == 410 and len(weiss) == 20
    assert bild.pixelColor(3999, 1599) == QColor("black")          # füllt das ganze Bild
