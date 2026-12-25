"""Die Namen im Atlas-Bild überdecken sich nicht, und die Bilddatei hat die
volle Auflösung (ARCHITEKTUR §4.80). Peter, 2026-12-25: "Bitte die
exportierten Images in optimaler Auflösung exportieren. Teilweise ist die
Beschriftung auch überlappend"."""

from __future__ import annotations

from itertools import combinations

import pytest
from PySide6.QtCore import QPointF

from poe_view.extras.atlas import labels, model
from poe_view.extras.atlas.labels import Mark, inside_length, overlap, place
from poe_view.extras.atlas.layouts import LAYOUTS, MAP, SLOT
from poe_view.extras.atlas.window import GRUND, AtlasView
from poe_view.ui import image_export


def _mass(text: str, _art: str) -> tuple[float, float]:
    """Wie Segoe UI in 11 Pixeln, unabhängig von der Schrift des Testsystems."""
    return len(text) * 5.6, 14.6


def _echte_lage() -> tuple[list[Mark], list]:
    lage = LAYOUTS["Coven"]
    knoten = [Mark(n.x * 1.6, n.y * 1.6, {MAP: 11, SLOT: 4}.get(n.kind, 6),
                   "" if n.kind == SLOT else n.name, n.kind) for n in lage.nodes]
    ort = {m.name or n.name: (m.x, m.y) for m, n in zip(knoten, lage.nodes, strict=True)}
    return knoten, [(ort[a], ort[b]) for a, b in lage.edges]


def _kasten(m: Mark, luft: float = 0) -> labels.Box:
    r = m.radius + luft
    return m.x - r, m.y - r, m.x + r, m.y + r


def test_no_name_of_the_real_atlas_covers_another_name_or_node() -> None:
    knoten, linien = _echte_lage()
    namen = place(knoten, linien, _mass)
    for a, b in combinations(namen, 2):
        assert overlap(a.box, b.box) == 0, (a.lines, b.lines)
        if min(a.box[3], b.box[3]) - max(a.box[1], b.box[1]) > 1:   # nebeneinander
            assert max(a.box[0], b.box[0]) - min(a.box[2], b.box[2]) >= 9, (a.lines, b.lines)
    for name in namen:
        for i, m in enumerate(knoten):
            if i not in name.marks:
                assert overlap(name.box, _kasten(m)) == 0, (name.lines, m.name)
                if name.leader is not None:
                    assert inside_length(_kasten(m), *name.leader) == 0, (name.lines, m.name)
    # Jeder Knoten außer den Watchstone-Plätzen hat genau einen Namen.
    benannt = sorted(i for name in namen for i in name.marks)
    assert benannt == [i for i, m in enumerate(knoten) if m.name]


def test_neighbours_with_the_same_name_share_one_label() -> None:
    knoten, linien = _echte_lage()
    texte = [" ".join(n.lines) for n in place(knoten, linien, _mass)]
    assert texte.count("Syndicate Hideout ×4") == 1 and "Syndicate Hideout" not in texte
    assert texte.count("Forgotten Shrine ×3") == 1
    # Weit auseinander: jeder seinen eigenen.
    fern = [Mark(0, 0, 6, "Forgotten Shrine", "league"), Mark(500, 0, 6, "Forgotten Shrine", "league")]
    assert [n.lines for n in place(fern, [], _mass)] == [("Forgotten Shrine",)] * 2


def test_a_lone_name_stands_below_and_moves_away_from_a_line() -> None:
    allein = place([Mark(0, 0, 10, "Cage", MAP)], [], _mass)[0]
    assert allein.box[1] == 10 and allein.leader is None
    # Eine Linie nach unten schnitte ihn durch: dann woanders hin.
    linie = ((0, 0), (0, 100))
    daneben = place([Mark(0, 0, 10, "Cage", MAP)], [linie], _mass)[0]
    assert inside_length(daneben.box, *linie) == 0


def test_a_name_without_room_gets_a_leader_that_misses_other_nodes() -> None:
    # Ringsum alles voll: Der Name muss weiter weg, mit Strich.
    ring = [Mark(x, y, 9, "", SLOT) for x in (-26, 0, 26) for y in (-26, 0, 26) if (x, y) != (0, 0)
            and (x, y) != (0, -26)]
    name = place([Mark(0, 0, 6, "Twisted", "unique"), *ring], [], _mass)[0]
    assert name.leader is not None
    assert all(overlap(name.box, _kasten(m)) == 0 for m in ring)
    assert all(inside_length(_kasten(m), *name.leader) == 0 for m in ring)


def test_wrapping_and_line_length_in_a_box() -> None:
    assert labels.wrapped("Absence of Mercy and Empathy") == ("Absence of Mercy", "and Empathy")
    assert labels.wrapped("Phantasmagoria") is None and labels.wrapped("Dry Sea") is None
    box = (0.0, 0.0, 10.0, 10.0)
    assert inside_length(box, (-5, 5), (15, 5)) == pytest.approx(10)
    assert inside_length(box, (-5, 20), (15, 20)) == 0 and inside_length(box, (2, 2), (4, 2)) == 2


def _ansicht(breite: int = 700, hoehe: int = 450) -> AtlasView:
    lage = LAYOUTS["Coven"]
    v = AtlasView()
    v.resize(breite, hoehe)
    v.set_states(lage, model.states(lage, "Covens", [], [], []))
    return v


def test_the_saved_atlas_is_whole_and_large_whatever_the_window_shows(qapp) -> None:
    v = _ansicht()
    bild = v.image()
    assert max(bild.width(), bild.height()) == image_export.LONG_SIDE == 4000
    v.zoom_at(QPointF(600, 50), 4.0)
    v.resize(900, 500)
    assert v.image() == bild
    # Nichts abgeschnitten: Der Rand ist leer, darin steht etwas.
    rand = {bild.pixel(x, y) for x in range(0, bild.width(), 3) for y in (0, 10, bild.height() - 1)}
    rand |= {bild.pixel(x, y) for y in range(0, bild.height(), 3) for x in (0, 10, bild.width() - 1)}
    assert rand == {GRUND.rgb()}
    for name in v._namen:
        assert v._rahmen.contains(QPointF(*name.box[:2])) and v._rahmen.contains(QPointF(*name.box[2:]))


def test_the_menu_saves_the_whole_atlas(qapp, monkeypatch) -> None:
    v = _ansicht()
    gerufen = []
    monkeypatch.setattr("poe_view.extras.atlas.window.save_widget_image",
                        lambda *a: gerufen.append(a))
    v.save_image()
    assert gerufen[0][0] is v and gerufen[0][2] == v.image


def test_names_are_placed_once_per_atlas(qapp, monkeypatch) -> None:
    v = _ansicht()
    monkeypatch.setattr(labels, "place", lambda *a: pytest.fail("neu gesetzt"))
    vorher = v._namen
    lage = LAYOUTS["Coven"]
    v.set_states(lage, model.states(lage, "Standard", [], [], []))
    assert v._namen is vorher
    v.set_states(None, [])
    assert v._namen == [] and not v.grab().isNull()
