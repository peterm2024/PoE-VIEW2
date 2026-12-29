"""Mods, wie das Spiel sie mit Strg+Alt+C nennt (ARCHITEKTUR §4.96). Der Text
ist Peters echtes Beispiel vom 2026-12-29."""

from __future__ import annotations

import json
import re

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

from poe_view.api.models import Item
from poe_view.services import affixes as af
from poe_view.services import copied_mods as cm
from poe_view.services import mod_collection as mc
from poe_view.services.dust import dust_cell, rare_dust
from poe_view.ui import copied_mods_box as box
from poe_view.ui import mod_bar
from poe_view.ui.item_zoom import ItemZoomDialog
from tests.test_affixes import _mod

TEXT = """Item Class: Body Armours
Rarity: Rare
Doom Ward
General's Brigandine
--------
Armour: 640 (augmented)
Evasion Rating: 777 (augmented)
--------
Requirements:
Level: 67
Str: 103
Dex: 103
--------
Sockets: W-G-W 
--------
Item Level: 85
--------
{ Prefix Modifier "Mammoth's" (Tier: 1) — Defences, Armour, Evasion }
41(39-42)% increased Armour and Evasion
17(16-17)% increased Stun and Block Recovery
{ Prefix Modifier "Vigorous" (Tier: 3) — Life }
+157(145-159) to maximum Life
{ Prefix Modifier "Ibex's" (Tier: 1) — Life, Defences, Evasion }
+97(96-120) to Evasion Rating
+38(34-38) to maximum Life
{ Suffix Modifier "of the Leviathan" (Tier: 3) — Attribute }
+41(38-42) to Strength
{ Suffix Modifier "of Tzteosh" (Tier: 1) — Elemental, Fire, Resistance }
+47(46-48)% to Fire Resistance
"""
ZEILEN = ["+41 to Strength", "+97 to Evasion Rating", "41% increased Armour and Evasion",
          "+195 to maximum Life", "+47% to Fire Resistance",
          "17% increased Stun and Block Recovery"]


def _m(art: str, stufe: int, text: str, name: str, **mehr) -> dict:
    return _mod(art, stufe, text, name, name=name, **mehr)


# Name, Stufe und Zeilen aus RePoE (Stand 2026-12-29), dazu Erfundenes mit
# gleichem Namen oder gleicher Spanne und zwei Mods, die das Item ohne den Text
# mehrdeutig machen.
MODS = {
    "Armour6": _m("prefix", 78, "(39-42)% increased Armour and Evasion\n"
                                "(16-17)% increased Stun and Block Recovery", "Mammoth's"),
    "Life10": _m("prefix", 73, "+(145-159) to maximum Life", "Vigorous"),
    "LifeBoots": _m("prefix", 12, "+(145-159) to maximum Life", "Vigorous", tags=("boots",)),
    "LifeSameRange": _m("prefix", 20, "+(145-159) to maximum Life", "Stout"),
    "LifeSameName": _m("prefix", 30, "+(100-110) to maximum Life", "Vigorous"),
    "Life11": _m("prefix", 81, "+(160-174) to maximum Life", "Rapturous"),
    "Hybrid4": _m("prefix", 78, "+(96-120) to Evasion Rating\n+(34-38) to maximum Life", "Ibex's"),
    "Hybrid3": _m("prefix", 60, "+(80-100) to Evasion Rating\n+(21-35) to maximum Life", "Ram's"),
    "Str7": _m("suffix", 66, "+(38-42) to Strength", "of the Leviathan"),
    "Fire8": _m("suffix", 84, "+(46-48)% to Fire Resistance", "of Tzteosh"),
}
STUFEN = (78, 73, 78, 66, 84)
BASEN = {"b": {"name": "General's Brigandine", "tags": ["body_armour"],
               "item_class": "Body Armour"}}


@pytest.fixture(scope="module")
def affixe() -> af.Affixes:
    return af.Affixes(MODS, BASEN, [])


def _item(**mehr) -> Item:
    return Item.model_validate({"name": "Doom Ward", "typeLine": "General's Brigandine",
                                "baseType": "General's Brigandine", "ilvl": 85, "frameType": 2,
                                "identified": True, "explicitMods": ZEILEN, **mehr})


def test_the_games_text_names_every_modifier() -> None:
    teil = cm.parse(TEXT)
    assert teil.names == ("Doom Ward", "General's Brigandine")
    assert teil.ilvl == 85 and teil.detailed
    assert [(m.prefix, m.name, m.tier) for m in teil.mods] == [
        (True, "Mammoth's", 1), (True, "Vigorous", 3), (True, "Ibex's", 1),
        (False, "of the Leviathan", 3), (False, "of Tzteosh", 1)]
    assert teil.mods[2].rolled == {"# to Evasion Rating": ((97, 97),),
                                   "# to maximum Life": ((38, 38),)}
    assert teil.mods[2].ranges["# to maximum Life"] == ((34, 38),)
    assert teil.mods[1].text == "+157 (145–159) to maximum Life"
    assert teil.is_same(_item())                    # 157 + 38 = 195 Life


@pytest.mark.parametrize("anders", [
    {"name": "Doom Wrap"}, {"ilvl": 84}, {"explicitMods": ZEILEN[:-1]},
    {"explicitMods": [*ZEILEN, "+5 to Dexterity"]},
    {"explicitMods": ["+42 to Strength", *ZEILEN[1:]]}])
def test_another_item_or_state_is_not_taken_for_this_one(anders) -> None:
    assert not cm.parse(TEXT).is_same(_item(**anders))


def test_text_that_is_no_item() -> None:
    for text in ("", "hello", "Item Class: Rings", "https://example.org\n--------\nx"):
        assert cm.parse(text) is None


def test_implicit_lines_explanations_and_marks_do_not_count() -> None:
    teil = cm.parse("""Item Class: Rings
Rarity: Rare
Gale Loop
Amethyst Ring
--------
Item Level: 80
--------
{ Implicit Modifier — Chaos, Resistance }
+20(17-23)% to Chaos Resistance
--------
{ Master Crafted Suffix Modifier "of Craft" (Rank: 2) — Life }
-3(-5--2) to maximum Life (crafted)
(Life is what keeps you alive)
""")
    (mod,) = teil.mods
    assert mod.crafted and mod.tier == 2 and mod.lines == ("-3(-5--2) to maximum Life",)
    assert mod.ranges == {"# to maximum Life": ((-5, -2),)}


def test_the_dust_is_exact_once_copied(affixe) -> None:
    teil, speicher = _item(), cm.CopiedMods()
    vorher = rare_dust(teil, affixe, speicher)
    assert vorher.lowest < vorher.highest and not vorher.copied
    speicher.add(teil, TEXT)
    punkte = sum(af.score(s) for s in STUFEN)
    dust = rare_dust(teil, affixe, speicher)
    assert dust.scores == (punkte, punkte) and dust.copied
    assert dust.lowest == dust.highest == 3 * punkte * 5
    zelle = dust_cell(teil, affixe, speicher)
    assert zelle.spread == 0 and "copied from the game" in zelle.tooltip


def test_an_unknown_modifier_leaves_the_estimate(affixe) -> None:
    ohne = af.Affixes({k: v for k, v in MODS.items() if '"Vigorous"' not in repr(v).replace("'", '"')},
                      BASEN, [])
    speicher = cm.CopiedMods()
    speicher.add(_item(), TEXT)
    assert speicher.scores_of(_item(), ohne) is None
    assert rare_dust(_item(), ohne, speicher) == rare_dust(_item(), ohne)


def test_the_text_survives_a_restart_and_a_rebuilt_item_forgets_it(affixe) -> None:
    speicher = cm.CopiedMods()
    speicher.add(_item(), TEXT)
    speicher.add(_item(), TEXT)                     # noch einmal kopiert: nicht doppelt
    assert len(json.loads(cm.store_path().read_text(encoding="utf-8"))["items"]) == 1
    neu = cm.CopiedMods()
    assert neu.scores_of(_item(), affixe) is not None
    assert neu.find(_item(explicitMods=ZEILEN[1:])) is None
    neu.add(_item(ilvl=86), TEXT.replace("Level: 85", "Level: 86"))
    assert len(json.loads(cm.store_path().read_text(encoding="utf-8"))["items"]) == 2
    cm.store_path().write_text("{", encoding="utf-8")
    assert cm.CopiedMods().find(_item()) is None    # kaputt: leer, kein Absturz


def test_a_locked_file_is_not_overwritten(monkeypatch) -> None:
    """Hält ein anderes Programm sie gerade fest, gelten neue Texte nur für
    diese Sitzung; die alten bleiben auf der Platte."""
    cm.CopiedMods().add(_item(ilvl=86), TEXT.replace("Level: 85", "Level: 86"))
    vorher = cm.store_path().read_bytes()

    def gesperrt(*_a, **_k):
        raise PermissionError("gesperrt")
    with monkeypatch.context() as m:
        m.setattr("pathlib.Path.read_text", gesperrt)
        speicher = cm.CopiedMods()
        assert speicher.find(_item()) is None
    speicher.add(_item(), TEXT)
    assert speicher.find(_item()) is not None
    assert cm.store_path().read_bytes() == vorher


def _text(html: str) -> str:
    return re.sub("<[^>]*>", "", html).replace("\u00a0", "")


def test_a_line_shows_the_modifiers_behind_it() -> None:
    etikett = mod_bar.tail_for(_item(), None, cm.parse(TEXT))
    assert _text(etikett("explicitMods", "+195 to maximum Life")) == \
        "157 T3 (145–159) + 38 T1 (34–38)"
    assert _text(etikett("explicitMods", "+97 to Evasion Rating")) == "T1 (96–120)"
    assert mod_bar.TIER_COLORS[3] in etikett("explicitMods", "+195 to maximum Life")
    assert etikett("implicitMods", "+195 to maximum Life") == ""
    assert etikett("explicitMods", "+5 to Dexterity") == ""


def test_a_long_line_keeps_the_tier_and_drops_the_range() -> None:
    """Sonst bräche sie um und schöbe das Item-Feld über seine feste Höhe."""
    (teil,) = cm.parse(TEXT).parts("+41 to Strength")
    assert "38–42" in mod_bar.label_html("x" * 40, mod_bar._copied_labels([teil]))
    lang = mod_bar.label_html("x" * 60, mod_bar._copied_labels([teil]))
    assert _text(lang) == "T3"


def test_a_crafted_modifier_has_a_rank_instead_of_a_tier() -> None:
    teil = cm.parse(TEXT.replace('Suffix Modifier "of the Leviathan" (Tier: 3)',
                                 'Master Crafted Suffix Modifier "of Craft" (Rank: 2)'))
    etikett = mod_bar.tail_for(_item(), None, teil)
    assert _text(etikett("explicitMods", "+41 to Strength")) == "rank 2 (38–42)"
    assert teil.rolled_alone("+41 to Strength") == []       # steht auf keiner Tier-Leiter


# --- Mod-Sammlung ----------------------------------------------------------- #


def _ruestung() -> Item:
    return _item(league="Covens", properties=[{"name": "Armour", "values": [["640", 1]]}])


def _konto(sammlung: mc.ModCollection, zeile: str) -> dict:
    return sammlung.get("explicitMods", zeile).ledgers("Covens").get("Body Armour", {})


def test_the_collection_counts_the_rolls_instead_of_their_sum() -> None:
    sammlung, teil = mc.ModCollection(), _ruestung()
    sammlung.observe_item(teil)
    assert list(_konto(sammlung, "+1 to maximum Life")) == [195]
    assert sammlung.split_rolls(teil, cm.parse(TEXT)) == 4
    # Die 38 Life und das Evasion stammen von einem Hybriden, Armour und Stun auch.
    assert _konto(sammlung, "+1 to maximum Life") == {157: [1, 85, 85]}
    assert _konto(sammlung, "+1 to Evasion Rating") == {}
    assert _konto(sammlung, "+1 to Strength") == {41: [1, 85, 85]}
    assert sammlung.get("explicitMods", "+1 to maximum Life").count == 1
    assert sammlung.split_rolls(teil, cm.parse(TEXT)) == 0


def test_an_item_already_copied_is_counted_right_from_the_start() -> None:
    teil = _ruestung()
    gezaehlt, nachgetragen = mc.ModCollection(), mc.ModCollection()
    gezaehlt.copied = lambda _item: cm.parse(TEXT)
    gezaehlt.observe_item(teil)
    assert list(_konto(gezaehlt, "+1 to maximum Life")) == [157]
    nachgetragen.observe_item(teil)
    for eintrag in nachgetragen._records.values():
        eintrag.tier_ledger.clear()
    nachgetragen.copied = gezaehlt.copied
    nachgetragen.backfill_tiers([teil])
    assert list(_konto(nachgetragen, "+1 to maximum Life")) == [157]
    assert _konto(nachgetragen, "+1 to Evasion Rating") == {}


def test_every_text_is_booked_once_even_after_a_restart() -> None:
    speicher = cm.CopiedMods()
    speicher.add(_item(), TEXT)
    speicher.add(_item(), TEXT)
    assert speicher.has_unbooked() and speicher.take_unbooked(_item(ilvl=84)) is None
    assert speicher.take_unbooked(_item()) is not None
    assert not speicher.has_unbooked() and speicher.take_unbooked(_item()) is None
    assert not cm.CopiedMods().has_unbooked()
    speicher.add(_item(), TEXT)                     # noch einmal kopiert
    assert not speicher.has_unbooked() and not cm.CopiedMods().has_unbooked()


# --- Fenster --------------------------------------------------------------- #


@pytest.fixture
def ablage(qapp, monkeypatch):
    """Eine Zwischenablage, die zählt, wie oft sie gelesen wird, und nicht die
    echte des Rechners ist."""
    from PySide6.QtCore import QObject, Signal

    class Ablage(QObject):
        dataChanged = Signal()
        inhalt, gelesen = "", 0

        def text(self) -> str:
            self.gelesen += 1
            return self.inhalt

        def kopieren(self, text: str) -> None:
            self.inhalt = text
            self.dataChanged.emit()
            self.dataChanged.emit()                 # leeren und füllen

    ablage = Ablage()
    monkeypatch.setattr(box, "QGuiApplication",
                        type("Q", (), {"clipboard": staticmethod(lambda: ablage)}))
    monkeypatch.setattr(box, "_WARTEN_MS", 0)
    monkeypatch.setattr(box.game_capture, "game_is_foreground", lambda: True)
    return ablage


def _fenster(watch: bool = True) -> tuple[ItemZoomDialog, box.CopiedModsBox, cm.CopiedMods]:
    speicher = cm.CopiedMods()
    dialog = ItemZoomDialog(_item(), None)
    fuss = box.CopiedModsBox(_item(), speicher, watch, lambda _item: "Dust 17415")
    dialog.add_footer(fuss)
    dialog.show()
    return dialog, fuss, speicher


def _kopieren(ablage, text: str) -> None:
    ablage.kopieren(text)
    for _ in range(5):
        QGuiApplication.processEvents()


def test_copying_the_item_in_the_game_takes_its_modifiers_over(ablage) -> None:
    _dialog, fuss, speicher = _fenster()
    gemeldet = []
    fuss.taken_over.connect(lambda: gemeldet.append(1))
    assert box.HINT in fuss._text.text()
    _kopieren(ablage, TEXT)
    assert speicher.find(_item()) is not None and gemeldet == [1]
    assert ablage.gelesen == 1                      # einmal je Tastendruck
    text = fuss._text.text()
    assert "Dust 17415" in text and "Vigorous" in text and "tier 3" in text
    assert box.HINT not in text


def test_the_clipboard_is_left_alone_unless_the_game_is_in_front(ablage, monkeypatch) -> None:
    monkeypatch.setattr(box.game_capture, "game_is_foreground", lambda: False)
    _dialog, _fuss, speicher = _fenster()
    _kopieren(ablage, TEXT)
    assert ablage.gelesen == 0 and speicher.find(_item()) is None


def test_a_tick_or_cross_says_whether_the_game_would_be_heard(ablage, monkeypatch) -> None:
    """Peter: "einen grünen Haken bzw rotes Kreuz ... "PoE active?"". Nach
    einem Klick auf das Fenster selbst steht das Spiel nicht mehr vorn."""
    vorn = [False]
    monkeypatch.setattr(box.game_capture, "game_is_foreground", lambda: vorn[0])
    monkeypatch.setattr(box, "_VORN_MS", 1)
    dialog, fuss, _speicher = _fenster()
    farbe = fuss._vorn.styleSheet()
    assert fuss._vorn.isVisible() and fuss._vorn.text() == "✗ PoE not active"
    vorn[0] = True
    QTest.qWait(30)
    assert fuss._vorn.text() == "✓ PoE active" and fuss._vorn.styleSheet() != farbe
    vorn[0] = False
    QTest.qWait(30)
    assert fuss._vorn.text() == "✗ PoE not active" and fuss._vorn.styleSheet() == farbe
    assert ablage.gelesen == 0                      # nur das Fenster, nie die Ablage
    fuss._schalter.setChecked(False)                # hört nicht zu: nichts zu melden
    assert fuss._vorn.isHidden() and not fuss._vorn_uhr.isActive()
    fuss._schalter.setChecked(True)
    assert fuss._vorn.isVisible() and fuss._vorn_uhr.isActive()
    dialog.close()
    assert not fuss._vorn_uhr.isActive()
    dialog.show()
    assert fuss._vorn_uhr.isActive()


def test_the_clipboard_is_left_alone_when_switched_off_or_closed(ablage) -> None:
    dialog, fuss, _speicher = _fenster()
    fuss._schalter.setChecked(False)
    _kopieren(ablage, TEXT)
    assert ablage.gelesen == 0 and fuss._text.isHidden()
    fuss._schalter.setChecked(True)
    dialog.close()
    _kopieren(ablage, TEXT)
    assert ablage.gelesen == 0
    dialog.show()
    _kopieren(ablage, TEXT)
    assert ablage.gelesen == 1


def test_without_the_setting_nothing_listens(ablage) -> None:
    _dialog, fuss, speicher = _fenster(watch=False)
    _kopieren(ablage, TEXT)
    assert ablage.gelesen == 0 and fuss._schalter.isHidden() and fuss._text.isHidden()
    assert fuss._vorn.isHidden() and not fuss._vorn_uhr.isActive()
    speicher.add(_item(), TEXT)                     # früher übernommen: bleibt zu sehen
    fuss._zeigen()
    assert "Vigorous" in fuss._text.text()


def test_the_wrong_copy_says_why(ablage) -> None:
    _dialog, fuss, speicher = _fenster()
    _kopieren(ablage, TEXT.replace("Doom Ward", "Doom Wrap"))
    assert box.OTHER in fuss._text.text()
    einfach = "\n".join(z for z in TEXT.splitlines() if not z.startswith("{"))
    _kopieren(ablage, einfach)
    assert box.html.escape(box.PLAIN) in fuss._text.text()
    _kopieren(ablage, "@someone hi")
    assert box.html.escape(box.PLAIN) in fuss._text.text()      # kein Item: nichts ändert sich
    assert speicher.find(_item()) is None


def test_only_magic_and_rare_items_have_affixes() -> None:
    assert box.fits(_item()) and box.fits(_item(frameType=1))
    assert not box.fits(_item(frameType=3)) and not box.fits(_item(identified=False))
    assert not box.fits(_item(typeLine="Map (Tier 16)", baseType="Map (Tier 16)",
                              icon="https://x/maps/y.png", properties=[
                                  {"name": "Map Tier", "values": [["16", 0]]}]))
