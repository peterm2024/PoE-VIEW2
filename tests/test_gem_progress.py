"""Tests fuer die Gem-Fortschrittsbalken ueber dem XP-Graphen (Peter,
2026-08-13: "Dadurch sollte man gut erkennen können ob ein Gem fertig auf
Stufe 20 gelevelt ist") — ARCHITEKTUR.md §4.42.

Die Zustaende sind an Peters echtem Bestand abgezaehlt: 449 Sockel-Gems
ueber 16 Charaktere, davon 226 fertig, 65 mit vollem Balken und 157 am
Leveln. Die Rohform der Gem-Eintraege hier ist die von GGG.
"""

from poe_view.api.models import Item
from poe_view.ui.gem_progress import (GemProgressBar, gem_colour,
                                      gem_progress_of)
from poe_view.ui.theme import (GEM_COLORS, GEM_COLOR_OTHER, GEM_MARK_CORRUPTED,
                               GEM_MARK_QUALITY)
import pytest
from PySide6.QtCore import Qt


def _item_with(*gems: dict) -> Item:
    return Item.model_validate({"typeLine": "Vaal Regalia", "socketedItems": list(gems)})


def _gem(name: str, level: str, colour: str = "S",
         progress: float | None = None, gem_id: str = "", quality: int = 0) -> dict:
    # ``frameType`` 4 ist GGGs Kennzeichen fuer ein Gem — ohne das ist
    # es ein Jewel und gehoert nicht in den Streifen.
    gem: dict = {"typeLine": name, "colour": colour, "frameType": 4,
                 "properties": [{"name": "Level", "values": [[level, 0]]}]}
    if gem_id:
        gem["id"] = gem_id
    if quality:
        gem["properties"].append({"name": "Quality", "values": [[f"+{quality}%", 1]]})
    if progress is not None:
        gem["additionalProperties"] = [
            {"name": "Experience", "values": [["1/2", 0]], "progress": progress}]
    return gem


def test_a_maxed_gem_is_recognised_from_the_level_text() -> None:
    """Die schwierigste Frage beantwortet GGG selbst: Die Stufe steht im
    Klartext als "20 (Max)". Ohne das muesste man Gem-Art und Hoechststufe
    kennen — ein Awakened-Gem ist bei 5 fertig, ein korrumpiertes kann bei
    21 stehen. In Peters Bestand fehlt genau diesen 226 Gems zugleich das
    Erfahrungsfeld."""
    fertig, = gem_progress_of([_item_with(_gem("Righteous Fire", "20 (Max)", "I"))])

    assert fertig.maxed is True
    assert fertig.ready is False
    assert fertig.progress == 1.0


def test_awakened_and_corrupted_gems_are_maxed_at_their_own_levels() -> None:
    """Nicht jedes Gem ist bei 20 fertig — in Peters Bestand stehen
    6 Gems bei "5 (Max)" und 23 bei "21 (Max)". Am Zahlenwert allein
    waere das nicht zu erkennen."""
    gems = gem_progress_of([_item_with(
        _gem("Awakened Burning Damage Support", "5 (Max)", "S"),
        _gem("Lifetap Support", "21 (Max)", "S"))])

    assert [g.maxed for g in gems] == [True, True]


def test_a_full_bar_below_max_means_it_waits_for_a_click() -> None:
    """Gems steigen in PoE nicht von selbst auf (poe-verhalten.md §4).
    Ein voller Balken unterhalb der Hoechststufe ist damit
    Charakterstaerke, die nur auf einen Mausklick wartet — 65 Stueck in
    Peters Bestand. Ohne eigene Markierung saehe das aus wie "fertig"."""
    wartend, = gem_progress_of([_item_with(_gem("Blood Rage", "16", "D", progress=1.0))])

    assert wartend.ready is True
    assert wartend.maxed is False
    assert "ready to level up" in wartend.tooltip()


def test_a_levelling_gem_carries_its_progress() -> None:
    gem, = gem_progress_of([_item_with(_gem("Fire Trap", "17", "D", progress=0.93))])

    assert gem.progress == 0.93
    assert (gem.ready, gem.maxed) == (False, False)
    assert "93% to next" in gem.tooltip()


def test_a_gem_without_any_evidence_stays_empty_instead_of_full() -> None:
    """Weder "(Max)" noch ein Erfahrungsfeld: Dann wissen wir nichts. Ein
    voller Balken hiesse "fertig" und waere eine Behauptung ohne
    Grundlage.

    In Peters Bestand tritt der Fall seit dem Jewel-Filter nicht mehr auf
    (448 Gems, keiner ohne Beleg) — der fruehere Einzelfall WAR das
    Abyss-Jewel im Guertel. Die Regel bleibt trotzdem: GGG darf jederzeit
    ein Gem ohne diese Felder liefern."""
    unklar, = gem_progress_of([_item_with(
        {"typeLine": "Seltsames Gem", "colour": "S", "frameType": 4})])

    assert unklar.progress == 0.0
    assert (unklar.ready, unklar.maxed) == (False, False)


def test_the_colours_follow_gggs_attribute_letters() -> None:
    """S/D/I sind Staerke/Geschick/Intelligenz. In Peters Bestand kommen
    zusaetzlich 3 Gems mit "G" und eines ganz ohne Farbe vor — die
    duerfen nicht in einer der drei Attributfarben landen."""
    assert gem_colour("S") == GEM_COLORS["S"]
    assert gem_colour("D") == GEM_COLORS["D"]
    assert gem_colour("I") == GEM_COLORS["I"]
    assert gem_colour("G") == GEM_COLOR_OTHER
    assert gem_colour("") == GEM_COLOR_OTHER


def test_the_order_follows_the_items_and_their_sockets() -> None:
    """Dieselbe Reihenfolge wie in der Paperdoll — sonst laesst sich ein
    Balken nicht ohne Suchen zuordnen."""
    gems = gem_progress_of([
        _item_with(_gem("Erstes", "1", "S", progress=0.1),
                   _gem("Zweites", "2", "D", progress=0.2)),
        _item_with(_gem("Drittes", "3", "I", progress=0.3))])

    assert [g.name for g in gems] == ["Erstes", "Zweites", "Drittes"]


def test_items_without_sockets_contribute_nothing() -> None:
    assert gem_progress_of([Item.model_validate({"typeLine": "Amethyst Ring"})]) == []


def test_the_strip_hides_itself_when_there_are_no_gems(qapp) -> None:
    """Ein Charakter ohne Sockel-Gems soll keinen leeren Streifen
    zeigen — der Platz gehoert dann dem Graphen."""
    strip = GemProgressBar()
    strip.set_gems(gem_progress_of([_item_with(_gem("Fire Trap", "17", "D", progress=0.5))]))
    assert not strip.isHidden()

    strip.clear()

    assert strip.isHidden()


def test_the_strip_paints_all_three_states(qapp) -> None:
    """Kein Bildvergleich, nur die Zusicherung, dass jeder Zustand die
    Zeichenroutine durchlaeuft."""
    strip = GemProgressBar()
    strip.resize(200, 60)
    strip.set_gems(gem_progress_of([_item_with(
        _gem("Fertig", "20 (Max)", "I"),
        _gem("Wartet", "16", "D", progress=1.0),
        _gem("Laeuft", "12", "S", progress=0.4))]))

    strip.render(strip.grab())

    assert len(strip._gems) == 3


# --- Breite neben der Favoriten-Tabelle (2026-08-16) -------------------- #

def _n_gems(anzahl: int):
    """``anzahl`` Sockel-Gems, ueber denselben Weg wie im Betrieb."""
    return gem_progress_of([_item_with(
        *[_gem(f"Gem {i}", "17", "D", progress=0.5) for i in range(anzahl)])])


def _zwoelf_gems():
    return _n_gems(12)


def test_die_balken_melden_ihre_breite_an(qapp) -> None:
    """Solange die Balken allein in einer Zeile standen, brauchten sie
    keinen Breitenwunsch. Seit die Favoriten-Tabelle daneben sitzt, schon:
    Ohne ihn fiel das Widget auf 0 px zusammen."""
    from poe_view.ui.gem_progress import GemProgressBar

    bar = GemProgressBar()
    bar.set_gems(_zwoelf_gems())

    assert bar.sizeHint().width() == 12 * 7 - 2
    assert bar.minimumSizeHint().width() == bar.sizeHint().width()


def test_die_breite_waechst_mit_der_zahl_der_gems(qapp) -> None:
    from poe_view.ui.gem_progress import GemProgressBar

    bar = GemProgressBar()
    bar.set_gems(_n_gems(1))
    schmal = bar.sizeHint().width()
    bar.set_gems(_n_gems(20))

    assert bar.sizeHint().width() > schmal


def test_ohne_gems_wird_keine_breite_verlangt(qapp) -> None:
    from poe_view.ui.gem_progress import GemProgressBar

    bar = GemProgressBar()
    bar.set_gems([])

    assert bar.sizeHint().width() == 0


def test_die_balken_ueberleben_die_tabelle_daneben(qapp) -> None:
    """Der eigentliche Regressionstest: Peters Bildschirmfotos vom
    2026-08-16 zeigten das Leveling-Feld ohne jeden Gem-Balken, weil die
    Favoriten-Tabelle im selben Streifen allen Platz bekam."""
    from poe_view.ui.favourites import FavouriteRow
    from poe_view.ui.gem_progress import GemProgressBar
    from poe_view.ui.leveling_panel import LevelingPanel

    panel = LevelingPanel()
    panel._gems.set_gems(_zwoelf_gems())
    panel.resize(560, 320)
    panel.show()
    qapp.processEvents()
    allein = panel._gems.width()

    panel.set_favourites([FavouriteRow("Primal Crystallised Lifeforce", 5017),
                          FavouriteRow("Vivid Crystallised Lifeforce", 5562)])
    qapp.processEvents()

    assert allein > 0
    assert panel._gems.width() == allein
    panel.close()


# --- Nur echte Gems (2026-08-16) --------------------------------------- #

def test_ein_abyss_jewel_im_guertel_ist_kein_gem() -> None:
    """Peter, 2026-08-16: "Belt gibts glaube ich nicht fuer Gems, nur
    fuer Jewels." In seinem Bestand steckte genau ein solches Jewel und
    bekam einen eigenen, ewig leeren Balken — es war jenes vermeintliche
    "Gem, dessen Stufe die API nicht mitliefert"."""
    guertel = Item.model_validate({"typeLine": "Leather Belt", "socketedItems": [
        {"typeLine": "Discharging Hypnotic Eye Jewel of Abuse", "frameType": 1,
         "abyssJewel": True}]})

    assert gem_progress_of([guertel]) == []


def test_gems_neben_einem_jewel_bleiben_erhalten() -> None:
    """Der Filter darf nicht die ganze Liste verwerfen."""
    ring = Item.model_validate({"typeLine": "Unset Ring", "socketedItems": [
        {"typeLine": "Hypnotic Eye Jewel", "frameType": 2},
        {"typeLine": "Summon Skitterbots", "frameType": 4, "colour": "I",
         "properties": [{"name": "Level", "values": [["19", 0]]}]}]})

    gems = gem_progress_of([ring])

    assert [g.name for g in gems] == ["Summon Skitterbots"]


def _auf_dunklem_grund(strip):
    """Palette auf einen dunklen Grund setzen: Offscreen laeuft sonst mit
    heller Palette, und die Trennung neben dem Rahmen waere weiss."""
    from PySide6.QtGui import QColor

    pal = strip.palette()
    pal.setColor(pal.ColorRole.Window, QColor("#2b2b2b"))
    strip.setPalette(pal)
    return strip


def _gezeichnet(*gems: dict):
    """Den echten Streifen zeichnen und das Bild zurueckgeben.

    ``render()``/``grab()`` des echten Widgets, nie ein Nachbau: Ein
    nachgebauter Streifen hatte am 2026-08-16 einen Unterschied
    vorgetaeuscht, den es im Programm gar nicht gab."""
    from poe_view.ui.gem_progress import BAR_HEIGHT, GemProgressBar

    strip = _auf_dunklem_grund(GemProgressBar())
    strip.set_gems(gem_progress_of([_item_with(*gems)]))
    strip.resize(20, BAR_HEIGHT)
    return strip.grab().toImage()


def _spalte(bild, x: int = 2) -> list[str]:
    """Eine senkrechte Pixelspalte durch die Mitte eines Balkens, ohne den
    Platz für die Linien darüber und darunter."""
    return _ganze_spalte(bild, x)[3:63]


def _ganze_spalte(bild, x: int = 2) -> list[str]:
    from PySide6.QtGui import QColor

    return [QColor(bild.pixel(x, y)).name() for y in range(bild.height())]


# --- Hoehe = Stufe, Linie = Erfahrung (2026-08-16) --------------------- #

def test_die_balkenhoehe_folgt_der_stufe_und_nicht_dem_fortschritt(qapp) -> None:
    """Peter, 2026-08-16: "Die aktuelle Stufe des Gems ist wichtiger als
    die aktuelle Erfahrung." Vorher fuellte der Fortschritt den Balken,
    jetzt die Stufe — bei Stufe 10 von 20 also die halbe Hoehe, ganz
    gleich, wie weit die naechste Stufe ist.

    Der Test setzt beide Werte bewusst weit auseinander (Stufe 10,
    Fortschritt 90 %): Wuerde noch der Fortschritt zaehlen, waere der
    Balken zu neun Zehnteln hell."""
    from poe_view.ui.gem_progress import gem_colour

    spalte = _spalte(_gezeichnet(_gem("Halb", "10", "D", progress=0.9)))
    hell = gem_colour("D")

    assert spalte[59] == hell           # unten gefuellt
    assert spalte[31] == hell           # bis knapp ueber die Mitte
    assert spalte[28] != hell           # darueber nicht mehr


def test_die_stufe_deckelt_bei_zwanzig_damit_korrupte_gems_nicht_ueberlaufen(qapp) -> None:
    """"21 (Max)" ist eine gueltige Stufe (23 Stueck in Peters Bestand).
    Ungedeckelt kaeme 21/20 heraus und der gefuellte Teil waere hoeher
    als der Balken."""
    from poe_view.ui.gem_progress import GemProgress

    assert GemProgress("x", "S", 1.0, "21 (Max)", True, False).level_fill == 1.0
    assert GemProgress("x", "S", 0.0, "10", False, False).level_fill == 0.5


def test_eine_unlesbare_stufe_gilt_als_null_statt_als_geraten(qapp) -> None:
    """Liefert GGG etwas, das keine Zahl ist, bleibt der Balken leer —
    dieselbe Regel wie beim Fortschritt ohne Beleg."""
    from poe_view.ui.gem_progress import GemProgress

    assert GemProgress("x", "S", 0.0, "?", False, False).level_number == 0


def test_die_erfahrung_steht_als_gelbe_linie_ueber_der_ganzen_hoehe(qapp) -> None:
    """Peter: "eine 1px Linie am jeweiligen Gem in Intensiv-Gelb fuer die
    aktuelle Erfahrung" — und zwar ueber die ganze Balkenhoehe, nicht
    innerhalb der Stufe. Innerhalb waere der Spielraum ein Zwanzigstel,
    bei 60 px also 3 px; die Linie wuerde sich praktisch nicht bewegen.

    Geprueft wird genau das: Zwei Gems gleicher Stufe, verschiedener
    Erfahrung, muessen ihre Linie weit auseinander haben."""
    from poe_view.ui.theme import GEM_XP_LINE

    gelb = GEM_XP_LINE
    frueh = _spalte(_gezeichnet(_gem("Frueh", "10", "D", progress=0.25))).index(gelb)
    spaet = _spalte(_gezeichnet(_gem("Spaet", "10", "D", progress=0.75))).index(gelb)

    assert spaet == 15 and frueh == 45          # 75 % bzw. 25 % von 60 px
    assert frueh - spaet == 30                  # halbe Balkenhoehe Abstand


def test_die_linie_bleibt_an_beiden_enden_im_balken(qapp) -> None:
    """Bei 0 % laege sie rechnerisch eine Zeile UNTER dem Balken, bei
    100 % genau auf der Oberkante. Beide Male soll man sie sehen."""
    from poe_view.ui.theme import GEM_XP_LINE

    leer = _spalte(_gezeichnet(_gem("Frisch", "10", "D", progress=0.0)))
    voll = _spalte(_gezeichnet(_gem("Gleich", "10", "D", progress=0.999)))

    assert leer[59] == GEM_XP_LINE
    assert voll[0] == GEM_XP_LINE


def test_ein_fertiges_gem_ist_ein_voller_balken_in_der_satten_farbe(qapp) -> None:
    """Peter: "Fertig gelevelte Gems werden einfach als intensiver 5px
    Balken dargestellt." Das loest zugleich, woran der gelbe Rahmen vom
    selben Tag gescheitert war: Auf 5 px Breite traegt eine Farbflaeche,
    keine Kontur (gemessen 1,13:1 gegen Gruen, 1,01:1 gegen Grau)."""
    from poe_view.ui.theme import GEM_COLORS_DONE

    spalte = _spalte(_gezeichnet(_gem("Fertig", "20 (Max)", "I")))

    assert set(spalte) == {GEM_COLORS_DONE["I"]}    # von oben bis unten


def test_ein_fertiges_gem_bekommt_keine_erfahrungslinie(qapp) -> None:
    """Es hat kein Erfahrungsfeld mehr — eine Linie waere eine erfundene
    Angabe. Deckt zugleich ab, dass der ``continue``-Zweig nicht
    versehentlich weiterzeichnet."""
    from poe_view.ui.theme import GEM_XP_LINE

    assert GEM_XP_LINE not in _spalte(_gezeichnet(_gem("Fertig", "20 (Max)", "I")))


def test_fertig_und_stufe_zwanzig_sind_klar_zu_unterscheiden(qapp) -> None:
    """Der Fall, an dem die ganze Markierung haengt: Ein Gem auf Stufe 20
    OHNE "(Max)" wartet auf einen Klick und ist voll — es darf nicht
    aussehen wie ein fertiges. Satte Farbe gegen gedaempfte Farbe plus
    goldene Kappe."""
    fertig = _spalte(_gezeichnet(_gem("Fertig", "20 (Max)", "D")))
    wartet = _spalte(_gezeichnet(_gem("Wartet", "20", "D", progress=1.0)))

    assert fertig[30] != wartet[30]


def test_die_goldene_kappe_bleibt_dem_wartenden_gem_erhalten(qapp) -> None:
    """Peter, 2026-08-16: "Das mit der goldenen Kappe bei levelbaren Gems
    behalten wir bei.\""""
    from poe_view.ui.theme import DASH_WARN

    spalte = _spalte(_gezeichnet(_gem("Wartet", "20", "D", progress=1.0)))

    assert spalte[0] == DASH_WARN and spalte[2] == DASH_WARN
    assert spalte[59] != DASH_WARN


def test_die_satten_farben_folgen_denselben_attributen(qapp) -> None:
    """Vier Farben, nicht eine: Ein einheitliches Rot fuer alles Fertige
    wuerde bei 227 von 448 Gems die Attribut-Zuordnung wegwerfen. Gelbe
    Gems, die es seit kurzem gibt, fallen wie alles Unbekannte auf Weiss
    (Peter: "die nehmen wir vorerst zu den weissen Gems dazu")."""
    from poe_view.ui.gem_progress import gem_colour_done
    from poe_view.ui.theme import GEM_COLOR_DONE_OTHER, GEM_COLORS_DONE

    assert gem_colour_done("S") == GEM_COLORS_DONE["S"]
    assert gem_colour_done("D") == GEM_COLORS_DONE["D"]
    assert gem_colour_done("I") == GEM_COLORS_DONE["I"]
    assert gem_colour_done("G") == GEM_COLOR_DONE_OTHER
    assert gem_colour_done("") == GEM_COLOR_DONE_OTHER
    assert len(set(GEM_COLORS_DONE.values()) | {GEM_COLOR_DONE_OTHER}) == 4


def test_ein_leerer_balken_bleibt_sichtbar(qapp) -> None:
    """Peters Bildschirmfoto vom 2026-08-16: Gems mit wenig Fortschritt
    sahen aus wie LUECKEN im Streifen. Gemessen hatte der dunkle Teil
    1,02-1,21:1 gegen den Hintergrund, war also unsichtbar; jetzt sind
    es 1,44-2,29:1.

    Geprueft wird, dass sich der dunkle Teil ueberhaupt vom Hintergrund
    unterscheidet — nicht ein bestimmter Farbwert."""
    from PySide6.QtGui import QColor
    from poe_view.ui.gem_progress import GemProgressBar

    strip = _auf_dunklem_grund(GemProgressBar())
    strip.set_gems(gem_progress_of([_item_with(
        _gem("Kaum gelevelt", "3", "D", progress=0.03))]))
    strip.resize(20, 60)
    bild = strip.grab().toImage()

    oben = QColor(bild.pixel(2, 5))          # der leere Teil
    assert oben.name() != "#2b2b2b", "leerer Balken verschwindet im Hintergrund"
    unten = QColor(bild.pixel(2, 59))        # der gefuellte Teil
    assert unten.name() != oben.name()       # und beide sind unterscheidbar


# --- Linien für Quality und Level 21 (2026-12-27) ---------------------- #

@pytest.mark.parametrize(("stufe", "quality", "oben", "unten"), [
    ("19", 0, None, None), ("20 (Max)", 19, None, None),
    ("17", 20, None, GEM_MARK_QUALITY), ("20 (Max)", 22, None, GEM_MARK_QUALITY),
    ("20 (Max)", 23, None, GEM_MARK_CORRUPTED), ("21 (Max)", 0, GEM_MARK_CORRUPTED, None),
    ("21 (Max)", 20, GEM_MARK_CORRUPTED, GEM_MARK_QUALITY),
])
def test_lines_above_and_below_name_level_and_quality(qapp, stufe, quality, oben, unten) -> None:
    """Peter, 2026-12-27. Gemalte Pixel: je 2 hoch, 1 Abstand, der Balken
    selbst bleibt 60 hoch und unberührt."""
    gem = _gem("Zealotry", stufe, "D", None if "Max" in stufe else 0.5, quality=quality)
    spalte = _ganze_spalte(_gezeichnet(gem))
    leer = "#2b2b2b"
    assert len(spalte) == 66
    assert spalte[:3] == [oben or leer] * 2 + [leer]
    assert spalte[63:] == [leer] + [unten or leer] * 2
    ohne = _gem("Zealotry", stufe, "D", None if "Max" in stufe else 0.5)
    assert spalte[3:63] == _spalte(_gezeichnet(ohne))


def test_a_line_is_as_wide_as_its_bar(qapp) -> None:
    bild = _gezeichnet(_gem("Haste", "20 (Max)", "D", quality=20), _gem("Grace", "20 (Max)", "D"))
    unten = [_ganze_spalte(bild, x)[64] == GEM_MARK_QUALITY for x in range(14)]
    assert unten == [True] * 5 + [False] * 9


def test_the_table_names_the_quality(qapp) -> None:
    html = _strip_mit(_gem("Haste", "20 (Max)", "D", quality=16),
                      _gem("Grace", "20 (Max)", "D")).table_html(None)
    haste, grace = html.split("<tr>")[1:]
    assert "Q&nbsp;16%" in haste and "Q&nbsp;" not in grace


# --- Gewinn-Rechteck seit Sitzungsbeginn (2026-09-16) ------------------ #

def _progress(level: str, progress: float, gem_id: str = "g1"):
    gem, = gem_progress_of([_item_with(_gem("Fire Trap", level, "I", progress, gem_id))])
    return gem


def test_gain_span_reaches_from_the_old_to_the_new_progress() -> None:
    """Peter, 2026-09-16: "gelbe Rechtecke, welche die Erfahrung seit
    dem letzten Refresh widerspiegeln". Anker ist der Sitzungsbeginn —
    je Abruf waere der Sprung im Median 0,6 px (gemessen)."""
    from poe_view.ui.gem_progress import gain_span

    assert gain_span((10, 0.2), _progress("10", 0.6)) == (0.2, 0.6)


def test_gain_span_fills_from_the_bottom_after_a_level_up() -> None:
    """Peter: "Falls es ueber ein Level rausgeht, einfach dann von unten
    ganz auffuellen." Der alte Stand liegt in einer anderen Stufe."""
    from poe_view.ui.gem_progress import gain_span

    assert gain_span((10, 0.9), _progress("11", 0.08)) == (0.0, 0.08)
    assert gain_span((10, 0.9), _progress("11", 0.0)) is None


def test_gain_span_is_none_without_growth_anchor_or_experience() -> None:
    from poe_view.ui.gem_progress import gain_span

    assert gain_span(None, _progress("10", 0.6)) is None
    assert gain_span((10, 0.6), _progress("10", 0.6)) is None
    assert gain_span((19, 0.9), _progress("20 (Max)", 1.0)) is None


def test_the_strip_anchors_each_gem_on_first_sight(qapp) -> None:
    """Der Anker entsteht beim ersten set_gems dieser Sitzung und bleibt
    bei jedem weiteren stehen — auch ueber einen Charakterwechsel, die
    Gem-ID ist kontoweit eindeutig."""
    strip = GemProgressBar()
    strip.set_gems([_progress("10", 0.2, "a"), _progress("5", 0.5, "b")])
    strip.set_gems([_progress("10", 0.6, "a")])          # anderer Charakter, b fehlt
    strip.set_gems([_progress("10", 0.7, "a"), _progress("5", 0.5, "b")])

    assert strip.gain_of(_progress("10", 0.7, "a")) == (0.2, 0.7)
    assert strip.gain_of(_progress("5", 0.5, "b")) is None   # nicht gewachsen


def test_the_gain_is_painted_between_the_old_and_the_new_height(qapp) -> None:
    """Gezeichnet wird das echte Widget: Zwischen alter und neuer Hoehe
    unterscheidet sich die Pixelspalte von der eines Streifens OHNE
    Anker, ausserhalb ist sie identisch — das Rechteck sitzt genau dort,
    wo der Gewinn liegt, und nirgends sonst."""
    from poe_view.ui.gem_progress import BAR_HEIGHT

    def spalte(strip):
        strip.resize(20, BAR_HEIGHT)
        return _spalte(strip.grab().toImage())

    mit = _auf_dunklem_grund(GemProgressBar())
    mit.set_gems([_progress("10", 0.2)])
    mit.set_gems([_progress("10", 0.6)])
    ohne = _auf_dunklem_grund(GemProgressBar())
    ohne.set_gems([_progress("10", 0.6)])

    a, b = spalte(mit), spalte(ohne)
    oben, unten = BAR_HEIGHT - round(BAR_HEIGHT * 0.6), BAR_HEIGHT - round(BAR_HEIGHT * 0.2)
    assert a[oben + 1:unten] != b[oben + 1:unten]      # das Rechteck
    assert a[:oben] == b[:oben] and a[unten:] == b[unten:]   # sonst nichts


def test_the_tooltip_names_the_session_gain() -> None:
    gem = _progress("10", 0.6)

    assert "(+40% this session)" in gem.tooltip(0.4)
    assert "session" not in gem.tooltip(None)


# --- Tooltip als Tabelle aller Gems (2026-09-16) ------------------------ #

def _strip_mit(*gems: dict) -> GemProgressBar:
    strip = GemProgressBar()
    strip.set_gems(gem_progress_of([_item_with(*gems)]))
    return strip


def test_the_table_lists_every_gem_with_its_level_bar(qapp) -> None:
    """Peter, 2026-09-16: "die Gems mit Namen als Tabelle und
    Level-Completeness-Balken". Zehn Bloecke je Gem, gefuellt nach
    Stufe/20 — Stufe 10 sind fuenf volle."""
    from poe_view.ui.gem_progress import _TIP_EMPTY, _TIP_FULL

    html = _strip_mit(_gem("Fire Trap", "10", "I", 0.5),
                      _gem("Empower", "20 (Max)", "S")).table_html(None)

    assert "Fire&nbsp;Trap" in html and "Empower" in html   # geschuetzte Leerzeichen
    assert _TIP_FULL * 5 + "</span>" in html and _TIP_EMPTY * 5 in html   # Stufe 10
    assert _TIP_FULL * 10 in html                                        # fertig
    assert "50%&nbsp;to&nbsp;next" in html and "max" in html


def test_the_hovered_row_is_bold_and_highlighted(qapp) -> None:
    """Peter: "wenn ich mich mit der Maus ueber die einzelnen vertikalen
    Balken bewege, wird der entsprechende Gem auch im Tool-Tip
    hervorgehoben"."""
    strip = _strip_mit(_gem("Fire Trap", "10", "I", 0.5),
                       _gem("Zealotry", "14", "D", 0.2))

    ohne = strip.table_html(None)
    mit = strip.table_html(1)

    assert "<b>" not in ohne and "bgcolor" not in ohne
    fire_trap, zealotry = mit.split("<tr>")[1:]
    assert "<b>" not in fire_trap and "bgcolor" not in fire_trap
    assert "<b>" in zealotry and zealotry.count("bgcolor") == 6   # alle Zellen


def test_the_table_names_the_session_gain(qapp) -> None:
    strip = GemProgressBar()
    strip.set_gems([_progress("10", 0.2, "a")])
    strip.set_gems([_progress("10", 0.6, "a")])

    assert "+40%&nbsp;this&nbsp;session" in strip.table_html(None)


def test_gem_names_are_html_escaped(qapp) -> None:
    html = _strip_mit(_gem("Herald of <Ash>", "10", "I", 0.5)).table_html(None)

    assert "Herald&nbsp;of&nbsp;&lt;Ash&gt;" in html


def test_the_colour_dot_keeps_its_span_intact(qapp) -> None:
    """Im Bild gefunden: Die geschuetzten Leerzeichen hatten auch das
    Leerzeichen IM span-Tag ersetzt, der Farbpunkt blieb grau."""
    html = _strip_mit(_gem("Fire Trap", "10", "I", 0.5)).table_html(None)

    assert f'<span style="color:{gem_colour("I")}">&#9632;</span>' in html
    assert "<span&nbsp;" not in html


def test_the_table_stays_while_the_mouse_walks_along_the_bars(qapp) -> None:
    """Peters Fund (2026-09-16): "Die Tooltip-Tabelle verschwindet
    leider sofort wieder" — QToolTip schob die 500-px-Tabelle ueber den
    Streifen unter die Maus, Leave, weg. Jetzt ein eigenes, fuer
    Eingaben durchsichtiges Fenster: Erscheint beim Tooltip-Anlass,
    folgt der Maus, geht erst beim Verlassen des Streifens."""
    from PySide6.QtCore import QEvent, QPoint, QPointF
    from PySide6.QtGui import QHelpEvent, QMouseEvent

    strip = _strip_mit(_gem("Fire Trap", "10", "I", 0.5), _gem("Zealotry", "14", "D", 0.2))
    strip.show()
    assert not strip.table_visible()

    qapp.sendEvent(strip, QHelpEvent(QEvent.Type.ToolTip, QPoint(2, 30), strip.mapToGlobal(QPoint(2, 30))))
    assert strip.table_visible() and strip._hovered == 0

    zug = QMouseEvent(QEvent.Type.MouseMove, QPointF(9, 30), QPointF(9, 30),
                      Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    qapp.sendEvent(strip, zug)
    assert strip.table_visible() and strip._hovered == 1

    qapp.sendEvent(strip, QEvent(QEvent.Type.Leave))
    assert not strip.table_visible()


def test_the_table_explains_the_three_yellows(qapp) -> None:
    """Peter, 2026-12-12: Nach einem langen Abend hatte der Streifen einen
    "deutlichen Gelbstich" — der Sitzungsgewinn. Die Erklärung steht
    unter der Tabelle, immer, auch ohne Gewinn (sonst spränge die Höhe),
    und jede Angabe in eigener Zeile (in einer Zeile wurde die Tabelle
    nativ fast halb so breit wieder)."""
    html = _strip_mit(_gem("Fire Trap", "10", "I", 0.5)).table_html(None)

    legende = html[html.index("</table>"):]
    assert "Yellow line: progress to the next level<br>" in legende
    assert "Yellow shading: gained since PoE-VIEW2 started<br>" in legende
    assert "Yellow cap: ready to level up<br>" in legende
    assert "Blue line below: quality 20% or more<br>" in legende
    assert "Purple line: level 21 (above), quality 23% (below)</p>" in legende


def test_the_explanation_stays_readable_on_the_tooltip_ground(qapp) -> None:
    """Gedämpft, aber lesbar: mindestens 4,5:1 gegen den Tooltip-Grund der
    Palette (nativ gemessen 5,0:1 gegen den gemalten Grund, §_LEGEND_DIM)."""
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QToolTip

    from poe_view.ui.gem_progress import _legend_html

    def luminanz(farbe: QColor) -> float:
        def kanal(c: float) -> float:
            return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        return (0.2126 * kanal(farbe.redF()) + 0.7152 * kanal(farbe.greenF())
                + 0.0722 * kanal(farbe.blueF()))

    farbe = QColor(_legend_html().split("color:")[1].split('"')[0])
    grund = QToolTip.palette().color(QPalette.ColorRole.ToolTipBase)
    hell, dunkel = sorted((luminanz(farbe), luminanz(grund)), reverse=True)
    assert (hell + 0.05) / (dunkel + 0.05) >= 4.5


# --- Was die nächste Stufe bringt (§4.63) ---------------------------------- #

def _gem_wissen():
    from poe_view.services.gem_knowledge import GemKnowledge
    return GemKnowledge({"Frostblink": {
        "2": {"costs": {"Mana": 12}, "required_level": 6},
        "3": {"costs": {"Mana": 13}, "required_level": 9,
              "stat_text": {"k": "81% increased Cooldown Recovery Rate for each Rare or "
                                 "Unique Enemy in Area"}}}})


def _frostblink_strip(progress: float, *weitere: dict) -> GemProgressBar:
    strip = _strip_mit(_gem("Fire Trap", "10", "I", 0.5),
                       _gem("Frostblink", "2", "I", progress), *weitere)
    strip.set_knowledge(_gem_wissen())
    return strip


def test_the_hovered_gem_shows_what_its_next_level_brings(qapp) -> None:
    """Peter, 2026-12-12: "was ein Level-Up des Gems bringt (mehr Schaden,
    Cooldown-Reduction, mehr Manakosten,...)" — ohne die Oberfläche zu
    überladen: nur für das Gem unter der Maus, unter der Tabelle."""
    strip = _frostblink_strip(0.5)

    html = strip.table_html(1)

    block = html[html.index("</table>"):]
    assert "<b>Frostblink&nbsp;2&nbsp;→&nbsp;3</b>" in block
    assert "Mana cost 13 <span" in block and "(+1)</span>" in block
    assert "Requires level 9" in block
    assert block.index("Frostblink") < block.index("Yellow line")   # vor der Legende


def test_no_block_without_hover_data_or_next_level(qapp) -> None:
    from poe_view.services.gem_knowledge import GemKnowledge
    strip = _frostblink_strip(0.5, _gem("Empower", "3 (Max)", "I"))
    # Empower hat Daten auch für Stufe 4 (nur per Corruption) — ein
    # fertiges Gem bekommt trotzdem keinen Block.
    strip.set_knowledge(GemKnowledge({**_gem_wissen()._gems, "Empower": {
        "3": {"required_level": 72}, "4": {"required_level": 80}}}))
    assert "&nbsp;→&nbsp;" not in strip.table_html(None)     # keine Maus
    assert "&nbsp;→&nbsp;" not in strip.table_html(0)        # Fire Trap: keine Daten
    assert strip.step_html(strip._gems[2]) == ""             # fertig
    strip.set_knowledge(None)
    assert "&nbsp;→&nbsp;" not in strip.table_html(1)        # Daten noch nicht geladen


def test_the_block_never_makes_the_tooltip_wider(qapp) -> None:
    """Umgebrochen wird nach der Breite, die Tabelle und Legende ohnehin
    haben (§_wrap_px) — der Block selbst verbreitert nichts. Nativ mit
    Peters 13 Gems: bei jedem Gem 0 px Unterschied."""
    from poe_view.ui.gem_progress import _ideal_width, _legend_html
    strip = _frostblink_strip(0.5)
    ohne = _ideal_width(strip._table_core(1) + _legend_html())
    mit = _ideal_width(strip.table_html(1))
    assert mit <= ohne + 0.5
    assert "<br>\u00a0\u00a0" in strip.table_html(1)     # die lange Zeile brach um


def test_a_wider_table_leaves_room_for_the_whole_line(qapp) -> None:
    """Peter, 2026-12-12, mit Screenshot: "…against Burning / Enemies" brach
    ohne Not um — die feste Grenze von 52 Zeichen passte zu 13 Gems, nicht
    zu seinen 24 mit breiterer Tabelle."""
    from PySide6.QtGui import QFontMetricsF
    from PySide6.QtWidgets import QToolTip

    from poe_view.ui.gem_progress import _wrap_px
    metrik = QFontMetricsF(QToolTip.font())
    zeile = "45–68 (+9–14) added Fire Damage against Burning Enemies"
    breit = metrik.horizontalAdvance(zeile) + 1
    assert _wrap_px(zeile, breit, metrik) == [zeile]
    schmal = _wrap_px(zeile, breit * 0.6, metrik)
    assert len(schmal) == 2 and schmal[1].startswith("\u00a0\u00a0")
    assert " ".join(z.strip("\u00a0") for z in schmal) == zeile


def test_wrapping_measures_the_visible_text(qapp) -> None:
    """Die Markierung der Änderung zählt nicht mit — sie wird nie gezeigt."""
    from PySide6.QtGui import QFontMetricsF
    from PySide6.QtWidgets import QToolTip

    from poe_view.services.gem_knowledge import DELTA_END, DELTA_START
    from poe_view.ui.gem_progress import _wrap_px
    metrik = QFontMetricsF(QToolTip.font())
    sichtbar = "Mana cost 13 (+1) and some more words here"
    markiert = sichtbar.replace("(+1)", f"{DELTA_START}(+1){DELTA_END}")
    breite = metrik.horizontalAdvance(sichtbar) + 0.5
    assert _wrap_px(markiert, breite, metrik) == [markiert]


def test_a_ready_gem_says_when_the_character_is_too_low(qapp) -> None:
    """Steht ein Gem auf "ready to level up", steigt es im Spiel trotzdem
    nicht, solange das Charakter-Level unter der Anforderung liegt."""
    strip = _frostblink_strip(1.0)
    gem = strip._gems[1]
    assert gem.ready

    strip.set_character_level(8)
    assert "Needs character level 9 to level up" in strip.step_html(gem)
    strip.set_character_level(9)
    assert "Needs character level" not in strip.step_html(gem)
    strip.set_character_level(None)
    assert "Needs character level" not in strip.step_html(gem)


def test_not_ready_means_no_level_warning(qapp) -> None:
    strip = _frostblink_strip(0.5)
    strip.set_character_level(1)
    assert "Needs character level" not in strip.step_html(strip._gems[1])


def test_the_main_window_hands_the_gem_data_and_level_to_the_strip(qapp) -> None:
    """Verdrahtung: geladene Gem-Daten und das Charakter-Level (auch ohne
    Erfahrungs-Beobachtung, §_level_of) kommen beim Streifen an."""
    from poe_view.api.models import Character
    from poe_view.ui.main_window import MainWindow
    win = MainWindow()
    try:
        wissen = _gem_wissen()
        win._on_gem_knowledge_loaded(wissen)
        assert win.leveling._gems._knowledge is wissen

        win._all_characters = [Character.model_validate(
            {"name": "WitchOfPeter", "class": "Witch", "level": 23, "league": "Standard"})]
        win._show_leveling("WitchOfPeter", [])
        assert win.leveling._gems._character_level == 23
    finally:
        win.worker.stop()
        win.worker.wait(5000)


def test_the_change_is_coloured_and_readable(qapp) -> None:
    """Peter, 2026-12-12: "die Wertänderung in Klammern dahinter setzen
    und dezent farblich hervorheben gegenüber dem Namen". Die Farbe passt
    zum Tooltip-Grund und hat mindestens 4,5:1 dagegen (nativ gegen den
    gemalten Grund #3c3c3c: 6,0:1)."""
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QToolTip

    from poe_view.ui.theme import GEM_STEP_DELTA

    def luminanz(farbe: QColor) -> float:
        def kanal(c: float) -> float:
            return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        return (0.2126 * kanal(farbe.redF()) + 0.7152 * kanal(farbe.greenF())
                + 0.0722 * kanal(farbe.blueF()))

    strip = _frostblink_strip(0.5)
    block = strip.step_html(strip._gems[1])
    grund = QToolTip.palette().color(QPalette.ColorRole.ToolTipBase)
    farbe = GEM_STEP_DELTA[grund.lightnessF() < 0.5]
    assert f'Mana cost 13 <span style="color:{farbe}">(+1)</span>' in block
    assert "\ue000" not in block and "\ue001" not in block      # keine Markierung übrig
    def kontrast(a: QColor, b: QColor) -> float:
        hell, dunkel = sorted((luminanz(a), luminanz(b)), reverse=True)
        return (hell + 0.05) / (dunkel + 0.05)

    assert kontrast(QColor(farbe), grund) >= 4.5
    # Beide Fassungen gegen den nativ gemessenen Grund ihrer Palette.
    assert kontrast(QColor(GEM_STEP_DELTA[True]), QColor("#3c3c3c")) >= 4.5
    assert kontrast(QColor(GEM_STEP_DELTA[False]), QColor("#f0f0f0")) >= 4.5
