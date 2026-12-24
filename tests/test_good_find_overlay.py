"""Das Fund-Fenster über dem Spiel (ARCHITEKTUR §4.66.1).

Peter, 2026-12-21: "...ein Fenster öffnen lassen, wo die entsprechenden
Items nebeneinander mit den Stats darunter wie im Detailbereich
vergrößert angezeigt werden" — "links unten, rechts neben der
Lebenskugel und oberhalb der Flaschen"."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QPixmap

from poe_view.api.models import Item
from poe_view.services import good_finds
from poe_view.ui import good_find_overlay
from poe_view.ui.good_find_overlay import Find, GoodFindOverlay, ordered, position_in
from poe_view.ui.item_detail import full_html


def _rare(kennung: str, mods: list[str] | None = None) -> Item:
    return Item(id=kennung, name=f"Demo {kennung}", typeLine="Iron Ring", baseType="Iron Ring",
                frameType=2, ilvl=70, identified=True, inventoryId="MainInventory",
                explicitMods=mods if mods is not None
                else ["+45 to maximum Life", "+32% to Fire Resistance"])


def _fund(kennung: str, worth: int = good_finds.GOOD, grund: str = "top: Life · 55%") -> Find:
    return Find(_rare(kennung), good_finds.Verdict(worth, [grund]))


@pytest.fixture
def fenster(qapp):
    win = GoodFindOverlay()
    yield win
    win.close()
    win.deleteLater()


# --- Lage ------------------------------------------------------------------------

def test_the_window_sits_right_of_the_life_globe_above_the_flasks() -> None:
    """Gemessen an Peters 2560×1440: Kugel endet bei x≈305, der Rahmen
    über den Flaschen beginnt bei y≈1240 — dazu je 8 px Luft."""
    spiel = QRect(0, 0, 2560, 1440)
    ecke = position_in(spiel, QSize(1100, 300), spiel)
    assert ecke == QPoint(305 + 8, 1240 - 8 - 300)


def test_the_position_scales_with_the_game_height_not_its_width() -> None:
    """PoE skaliert seine Oberfläche mit der Höhe; ein breiteres Fenster
    schiebt die Kugel nicht nach rechts. Ein Spiel auf dem Monitor links
    vom Hauptmonitor hat negative Koordinaten (Peter, 2026-10-03)."""
    schmal = position_in(QRect(-2560, 0, 1920, 1080), QSize(400, 200), QRect(-2560, 0, 2560, 1440))
    breit = position_in(QRect(-2560, 0, 2560, 1080), QSize(400, 200), QRect(-2560, 0, 2560, 1440))
    assert schmal == breit
    assert schmal == QPoint(-2560 + 229 + 6, 930 - 6 - 200)


def test_the_window_never_leaves_the_screen() -> None:
    flaeche = QRect(0, 0, 1280, 720)
    ecke = position_in(QRect(0, 0, 1280, 720), QSize(1200, 900), flaeche)
    assert ecke.x() + 1200 <= flaeche.right() + 1
    assert ecke.y() == 0


# --- Inhalt ----------------------------------------------------------------------

def test_great_finds_come_first_otherwise_inventory_order() -> None:
    funde = [_fund("a"), _fund("b", good_finds.GREAT), _fund("c")]
    assert [f.item.id for f in ordered(funde)] == ["b", "a", "c"]


def test_each_card_shows_name_reason_and_all_mods(fenster) -> None:
    mods = [f"+{10 + i}% to Cold Resistance" for i in range(14)]
    fenster.show_finds("WitchOfPeter", [Find(_rare("a", mods),
                                             good_finds.Verdict(good_finds.GREAT, ["4/5 priorities"]))],
                       QRect(0, 0, 2560, 1440), QRect(0, 0, 2560, 1440))
    karte = fenster.cards[0]
    assert karte.name.text() == "★★ Demo a"
    assert karte.reasons.text() == "4/5 priorities"
    assert all(m in karte.text.text() for m in mods)          # ohne Kürzung
    assert "more" not in karte.text.text()
    assert "1 good find — WitchOfPeter" in fenster._titel.text()


def test_cards_beyond_the_space_right_of_the_globe_become_a_line(fenster) -> None:
    funde = [_fund(str(i)) for i in range(7)]
    fenster.show_finds("WitchOfPeter", funde, QRect(0, 0, 2560, 1440), QRect(0, 0, 2560, 1440))
    gross = len(fenster.cards)
    assert 1 <= gross <= good_find_overlay.MAX_KARTEN
    assert fenster._mehr.text().startswith(f"+{7 - gross} more")
    fenster.show_finds("WitchOfPeter", funde, QRect(0, 0, 1280, 720), QRect(0, 0, 1280, 720))
    assert 1 <= len(fenster.cards) < gross                  # kleineres Spiel, weniger Platz
    assert fenster.width() <= 1280


def test_a_second_batch_replaces_the_first(fenster) -> None:
    spiel = QRect(0, 0, 2560, 1440)
    fenster.show_finds("WitchOfPeter", [_fund("a"), _fund("b")], spiel, spiel)
    fenster.show_finds("WitchOfPeter", [_fund("c")], spiel, spiel)
    assert [k.name.text() for k in fenster.cards] == ["★ Demo c"]
    assert not fenster._mehr.isVisible()


def test_a_missing_picture_leaves_no_empty_space(fenster) -> None:
    spiel = QRect(0, 0, 2560, 1440)
    bild = QPixmap(47, 47)
    bild.fill(Qt.GlobalColor.red)
    fenster.show_finds("WitchOfPeter", [_fund("a"), Find(_rare("b"), _fund("b").verdict, bild)],
                       spiel, spiel)
    assert fenster.cards[0].icon.isHidden()
    assert not fenster.cards[1].icon.isHidden()


def test_item_text_from_the_server_is_escaped() -> None:
    """Mod-Texte kommen von GGGs Server (§item_detail.Line)."""
    html = full_html(_rare("a", ["<b>+1 to <i>Everything</i>"]))
    assert "<b>+1" not in html and "&lt;b&gt;+1" in html


# --- Fokus -----------------------------------------------------------------------

def test_the_window_never_takes_the_focus_from_the_game(fenster) -> None:
    """Wie die /kills-Erinnerung: Ein Fenster, das die Tastatur an sich
    zieht, schluckte den nächsten Tastendruck im Spiel."""
    flags = fenster.windowFlags()
    assert flags & Qt.WindowType.WindowDoesNotAcceptFocus
    assert flags & Qt.WindowType.WindowStaysOnTopHint
    assert flags & Qt.WindowType.FramelessWindowHint
    assert fenster.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


def test_a_click_closes_it(fenster) -> None:
    from PySide6.QtTest import QTest
    spiel = QRect(0, 0, 2560, 1440)
    fenster.show_finds("WitchOfPeter", [_fund("a")], spiel, spiel)
    assert fenster.isVisible()
    QTest.mouseClick(fenster, Qt.MouseButton.LeftButton)
    assert not fenster.isVisible()


def test_a_single_card_leaves_no_empty_space_on_the_right(fenster) -> None:
    """Peter, 2026-12-21: "im rechten Bereich ist viel freier Platz" — der
    Kopf mit Hinweis war breiter als eine Karte."""
    spiel = QRect(0, 0, 2560, 1440)
    fenster.show_finds("WitchOfPeter", [_fund("a")], spiel, spiel)
    rand = fenster.contentsMargins()
    innen = fenster.layout().contentsMargins()
    karte = fenster.cards[0].sizeHint().width()
    assert fenster.width() <= karte + innen.left() + innen.right() + rand.left() + rand.right()


def test_a_long_mod_line_fits_on_one_line() -> None:
    """"37% increased Critical Strike Chance with Bows" plus Tier-Etikett
    brach bei Peters erstem Fund um."""
    zeile = "37% increased Critical Strike Chance with Bows  T2"
    assert len(zeile) <= good_find_overlay.KARTEN_ZEICHEN


def _bild() -> QPixmap:
    bild = QPixmap(78, 78)
    bild.fill(Qt.GlobalColor.darkCyan)
    return bild


def test_a_picture_that_arrives_later_is_filled_in(fenster) -> None:
    """Peter, 2026-12-24: "Hatten wir hier nicht mal ein Item-Bild drin?" —
    für frische Funde war das Bild beim Öffnen fast nie geladen."""
    ring = _rare("A")
    ring.icon = "https://web.poecdn.com/demo/ring.png"
    fenster.show_finds("Demo Ranger", [Find(ring, good_finds.Verdict(good_finds.GOOD, ["x"]))],
                       QRect(0, 0, 2560, 1440), QRect(0, 0, 2560, 1440))
    karte = fenster.cards[0]
    assert karte.icon.isHidden()
    assert fenster.missing_icons() == {"https://web.poecdn.com/demo/ring.png"}
    fenster.set_icon("https://web.poecdn.com/other.png", _bild())       # fremdes Bild
    assert karte.icon.isHidden()
    fenster.set_icon("https://web.poecdn.com/demo/ring.png", _bild())
    assert not karte.icon.isHidden() and karte.icon.pixmap().width() == good_find_overlay.ICON_PX
    assert fenster.missing_icons() == set()
    # Größer geworden (das Bild ist höher als Name und Grund): Das Fenster
    # hängt unten über den Flaschen und muss nach oben wandern, nicht
    # über sie hinaus wachsen.
    assert fenster.pos() == position_in(QRect(0, 0, 2560, 1440), fenster.size(),
                                        QRect(0, 0, 2560, 1440))


def test_a_picture_already_loaded_is_there_at_once(fenster) -> None:
    ring = _rare("B")
    ring.icon = "https://web.poecdn.com/demo/ring.png"
    fenster.show_finds("Demo Ranger", [Find(ring, good_finds.Verdict(good_finds.GOOD, ["x"]), _bild())],
                       None, None)
    assert not fenster.cards[0].icon.isHidden()
    assert fenster.missing_icons() == set()


def test_the_main_window_asks_for_missing_pictures_and_passes_them_on(qapp, monkeypatch) -> None:
    from poe_view.services.api_worker import FetchIconJob
    from poe_view.ui.main_window import MainWindow
    win = MainWindow()
    try:
        auftraege = []
        monkeypatch.setattr(win.worker, "submit", lambda job: auftraege.append(job))
        monkeypatch.setattr("poe_view.ui.main_window.kills_reminder.game_window_rect",
                            lambda: QRect(0, 0, 2560, 1440))
        ring = _rare("C")
        ring.icon = "https://web.poecdn.com/demo/ring.png"
        win._show_good_find_overlay("Demo Ranger", [(ring, good_finds.Verdict(good_finds.GOOD, ["x"]))])
        assert FetchIconJob("https://web.poecdn.com/demo/ring.png") in auftraege
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        daten = QByteArray(); puffer = QBuffer(daten); puffer.open(QIODevice.OpenModeFlag.WriteOnly)
        _bild().save(puffer, "PNG")
        win._on_icon("https://web.poecdn.com/demo/ring.png", bytes(daten))
        assert not win._find_overlay.cards[0].icon.isHidden()
    finally:
        if win._find_overlay is not None:
            win._find_overlay.close()
        win.worker.stop()
        win.worker.wait(5000)
