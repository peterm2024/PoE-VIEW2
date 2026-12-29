"""Item-Detail-Panel: großes Icon, Name in Rarity-Farbe, Eigenschaften
und Mods — nach Blöcken getrennt wie PoEs eigener Tooltip.

Peter, 2026-08-12: "Wir sollten unsere Item-Darstellung etwas
überarbeiten... Zumindest etwas übersichtlicher, den grafischen
Schnickschnack brauchen wir vorerst nicht." Vorher lief alles als eine
flache Liste untereinander — Eigenschaften, Anforderungen, impliziter und
explizite Mods ohne jede Trennung. Am auffälligsten daran: **welcher Mod
der implizite ist, war überhaupt nicht zu erkennen.** Im Spiel trennt
eine Linie ihn ab, hier stand er einfach als erste Zeile zwischen den
übrigen.

Deshalb dieselbe Gliederung wie im Spiel, aber ohne dessen Rahmen,
Schriftbild und Verzierung: dünne Linien (``<hr>``) zwischen den
Blöcken, sonst nichts. Der Preis dafür sind ein paar Pixel Höhe pro
Linie, und die gehen dem Tabellenbereich darüber verloren — deshalb das
Zeilenbudget unten.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import Callable, Sequence

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QContextMenuEvent, QPalette, QPixmap, QResizeEvent
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout,
                               QWidget)

from poe_view.api.models import (Item, item_category, mod_blocks,
                                 req_attribute, req_level)
from poe_view.services.mod_collection import BASE_STAT_KIND, base_stat_line
from poe_view.services.unique_variants import Legacy, now_short
from poe_view.ui import mod_bar
from poe_view.ui.theme import MOD_FLAG_COLORS, MOD_FLAG_OTHER, RARITY_COLORS


def _no_mark(kind: str, line: str) -> str:
    """Die Vorgabe: keine Marke. Steht hier oben, weil sie als
    Vorgabewert zweier Signaturen beim Definieren gebraucht wird — nicht
    erst beim Aufruf."""
    return ""


@dataclass(frozen=True)
class Line:
    """Eine Zeile des Panels, in ihren zwei sehr verschiedenen Hälften.

    ``text`` ist roher Text und wird beim Zusammensetzen **escaped** —
    Item- und Mod-Texte kommen von GGGs Server, nicht von uns.

    ``mark`` ist dagegen **fertiges HTML und wird NICHT escaped**. Genau
    deshalb steht es in einem eigenen Feld und nicht vorne im Text: Die
    Balkenspalte der Mod-Sammlung (``ui/mod_bar.py``) besteht aus
    gefärbten ``<span>``-Elementen, und wären Marke und Text ein String,
    müsste hier jemand entscheiden, welcher Teil escaped wird. Diese
    Entscheidung ist der Weg, auf dem fremder Text irgendwann als Markup
    durchrutscht."""

    text: str
    mark: str = ""
    # Ebenfalls fertiges HTML, HINTER dem Text: das Tier-Etikett der
    # Mod-Datenbank (``mod_bar.tail_for``, §4.53.4). Kurz genug, dass es
    # die Umbruch-Warnung von ``_item_blocks`` praktisch nicht trifft —
    # gemessen sind 0,4 % der Tier-faehigen Zeilen laenger als 66 Zeichen.
    tail: str = ""
    # Verweis für den Rechtsklick (``MOD_LINK`` + Nummer der Zeile in
    # ``explicit_mods``): Der Text wird dann ein ``<a>``, damit
    # ``ModLabel`` weiß, über welcher Zeile die Maus steht.
    link: str = ""


# Verweise auf explizite Mod-Zeilen: "mod:3" ist ``item.explicit_mods[3]``.
MOD_LINK = "mod:"


def mod_link_index(href: str) -> int | None:
    if not href.startswith(MOD_LINK):
        return None
    try:
        return int(href[len(MOD_LINK):])
    except ValueError:
        return None


_LINK_STYLE = 'style="text-decoration:none"'


def link_html(href: str, inner: str) -> str:
    """Ein Verweis ohne Unterstreichung. Die Farbe setzt ``ModLabel`` beim
    Anzeigen ein (die Textfarbe seiner Palette); innere Farben bleiben."""
    return f'<a href="{escape(href)}" {_LINK_STYLE}>{inner}</a>'


class ModLabel(QLabel):
    """Ein Rich-Text-Label, dessen explizite Mod-Zeilen per Rechtsklick ein
    Menü anbieten (Peter, 2026-12-13: "Ich kann von einem Item ein Attribut
    manuell zu einer Liste in unserem Item-Filter hinzufügen, indem ich auf
    das Attribut rechtsklicke").

    Woher das Label weiß, welche Zeile unter der Maus liegt: Jede Zeile ist
    ein ``<a href="mod:N">``, und Qt meldet beim Überfahren ``linkHovered``.
    Eine eigene Trefferrechnung über das Textlayout müsste Ränder, Umbruch
    und Ausrichtung des Labels nachbauen. Die Verweise sehen aus wie
    normaler Text (Textfarbe, keine Unterstreichung); den Handzeiger, den Qt
    über Verweisen setzt, nimmt ``_on_hovered`` zurück — ein Linksklick
    tut nichts, der Zeiger soll es nicht versprechen. Außerhalb einer
    Mod-Zeile bleibt das gewohnte Kontextmenü (Kopieren in der
    Doppelklick-Ansicht)."""

    mod_menu_requested = Signal(int, QPoint)      # Index in explicit_mods, globale Position

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self._hovered = ""
        self.linkHovered.connect(self._on_hovered)

    def setTextInteractionFlags(self, flags) -> None:  # noqa: N802 — Qt-Name
        """Verweise bleiben immer erreichbar, auch wenn ein Aufrufer
        Markieren dazuschaltet."""
        super().setTextInteractionFlags(flags | Qt.TextInteractionFlag.LinksAccessibleByMouse)

    def _on_hovered(self, href: str) -> None:
        self._hovered = href
        if href:
            markierbar = bool(self.textInteractionFlags()
                              & Qt.TextInteractionFlag.TextSelectableByMouse)
            self.setCursor(Qt.CursorShape.IBeamCursor if markierbar
                           else Qt.CursorShape.ArrowCursor)

    def hovered_mod(self) -> int | None:
        return mod_link_index(self._hovered)

    def setText(self, text: str) -> None:  # noqa: N802 — Qt-Name
        """Die Verweise bekommen hier die Textfarbe. Über die Palette
        (Rolle ``Link``) ging es nicht: Unter Windows 11 zeichnete Qt die
        Zeilen trotzdem hellblau (nativ gemessen am 2026-12-13, 1680
        abweichende Pixel gegenüber derselben Zeile ohne Verweis)."""
        self._hovered = ""
        farbe = self.palette().color(QPalette.ColorRole.WindowText).name()
        super().setText(text.replace(_LINK_STYLE,
                                     f'style="color:{farbe}; text-decoration:none"'))

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        index = self.hovered_mod()
        if index is None:
            super().contextMenuEvent(event)
            return
        event.accept()
        self.mod_menu_requested.emit(index, event.globalPos())


class ElidedLabel(QLabel):
    """Einzeilig, am Ende mit "…" gekürzt, wenn der Platz nicht reicht —
    der volle Text steht im Tooltip. Für die Vergleichszeile neben dem
    Item-Namen (§4.68): Ein Umbruch würde das Panel über seine feste Höhe
    schieben (§_blocks_to_html), und die Breite soll das Panel nicht
    aufweiten."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def full_text(self) -> str:
        return self._full

    def set_full_text(self, text: str) -> None:
        self._full = text
        self._elide()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 — Qt-Name
        super().resizeEvent(event)
        self._elide()

    def _elide(self) -> None:
        super().setText(self.fontMetrics().elidedText(
            self._full, Qt.TextElideMode.ElideRight, max(0, self.width())))


def _as_line(zeile: "Line | str") -> Line:
    """Ein blanker String ist eine Zeile ohne Marke. Das halten die Tests
    des Höhenbudgets lesbar, die mit ``[["Mod 1", "Mod 2"]]`` arbeiten."""
    return zeile if isinstance(zeile, Line) else Line(zeile)


# Das Höhenbudget des Panels, gezählt in ZEILENHÖHEN — und zwar für
# Textzeilen UND Trennlinien gemeinsam. Der gemeinsame Zähler ist der
# Kern der Sache: Eine ``<hr>`` kostet gemessene 16 px, also **exakt eine
# volle Zeilenhöhe**, keinen Bruchteil davon.
#
# Peter, 2026-08-13, mit einem Screenshot einer Karte: "und eine
# abgeschnittene Info...." — die letzte Mod-Zeile stand auf dem
# Rahmenrand. Die Fassung davor zählte nur Textzeilen (14) und schlug für
# die fünf möglichen Linien plus die Namenszeile pauschal drei Zeilen
# drauf. Für ein Item mit sechs Blöcken fehlten damit drei Zeilenhöhen,
# und weil die Kürzung ebenfalls nur Textzeilen zählte, MELDETE sie es
# nicht einmal — genau das stille Abschneiden, das dieser Umbau
# abschaffen sollte, nur durch eine andere Tür.
#
# Neu gemessen über 59.043 Items aus Peters Bestand, in der Einheit, auf
# die es ankommt (Textzeilen + Trennlinien):
#
#   Einheiten | Panelhöhe | abgedeckt
#          14 |   268 px  |  84,1 %
#          16 |   300 px  |  91,8 %   ← die bisherige Höhe
#          17 |   316 px  |  95,5 %   ← jetzt
#          18 |   332 px  |  97,6 %
#          20 |   364 px  |  99,3 %
#
# 17 kostet die Tabelle 16 Pixel gegenüber vorher und holt die Abdeckung
# auf den Stand, der die ganze Zeit behauptet war. Die nächsten zwei
# Prozent kosten nochmal so viel; das längste Item braucht 29 Einheiten,
# dafür Platz vorzuhalten wäre absurd.
_MAX_UNITS = 17

# Was eine Trennlinie kostet, in Zeilenhöhen. Gemessen (Qt rendert
# ``<hr>`` mit eigenem Abstand), nicht geschätzt — die Schätzung war der
# Fehler oben.
_SEPARATOR_UNITS = 1

# Breite in Zeichen, auf die das Panel ausgelegt ist. Gemessen, nicht
# gegriffen: Über alle 201.426 Mod-Zeilen in Peters echtem Bestand liegt
# der Median bei 34 Zeichen, 90 % passen in 58, **95 % in 68**. Die
# restlichen 5 % brechen um (das Label hat Wortumbruch), sie werden nicht
# abgeschnitten — bis hinauf zu einer 381 Zeichen langen Jewel-Zeile,
# für die keine sinnvolle Panelbreite existiert.
#
# Peter, 2026-08-13: "Die Trennlinienposition können wir ja anhand der
# Zeilenbreite berechnen." Genau das passiert hier, statt wie zuvor
# 900/300 Pixel zu raten.
_TYPICAL_LINE_CHARS = 68

# Die Namenszeile über dem Text. Sie steht in einem eigenen Label und
# gehört deshalb nicht ins Budget, wohl aber in die Höhe.
_NAME_LINE_UNITS = 1


class ItemDetail(QFrame):
    # Rechtsklick auf eine explizite Mod-Zeile: Item, die Zeile, globale
    # Position — das Menü baut das Hauptfenster (es kennt die Charaktere
    # und ihre Prioritätenlisten).
    mod_menu_requested = Signal(object, str, QPoint)

    def __init__(self) -> None:
        super().__init__()
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._item: Item | None = None
        self._icon = QLabel()
        self._icon.setFixedSize(64, 64)
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._name = QLabel("No item selected")
        self._name.setStyleSheet("font-weight: 600; font-size: 13px;")
        self._props = ModLabel()
        self._props.setWordWrap(True)
        self._props.mod_menu_requested.connect(self._on_mod_menu)
        # Vergleich mit dem angelegten Teil (§4.68), rechts neben dem Namen.
        self._compare = ElidedLabel()

        name_row = QHBoxLayout()
        name_row.addWidget(self._name)
        name_row.addWidget(self._compare, stretch=1)
        text_col = QVBoxLayout()
        text_col.addLayout(name_row)
        text_col.addWidget(self._props)
        text_col.addStretch()

        layout = QHBoxLayout(self)
        layout.addWidget(self._icon)
        layout.addLayout(text_col, stretch=1)

        # Feste Höhe statt einer, die am Inhalt hängt (Peter, 2026-08-13:
        # "Können wir den XP-Bereich unten ausrichten/fixieren? Dann
        # wackelt das beim Item-Wechsel nicht so rum"). Ein Ring mit zwei
        # Mods und ein Unique mit acht ließen das Panel sonst bei jedem
        # Klick springen — und mit ihm das Leveling-Feld daneben und den
        # unteren Rand der Tabelle darüber. Bemessen auf den Vollausbau
        # (_MAX_LINES), damit auch das längste Item nichts verschiebt.
        self.setFixedHeight(self._full_height())

    def _full_height(self) -> int:
        """Höhe für den größtmöglichen Inhalt. Mindestens so hoch wie das
        Icon, sonst wäre das Panel bei einem Currency-Item ohne Mods
        kleiner als sein eigenes Bild."""
        line = self._props.fontMetrics().lineSpacing()
        margins = self.layout().contentsMargins()
        rand = margins.top() + margins.bottom() + self.layout().spacing()
        text = (_MAX_UNITS + _NAME_LINE_UNITS) * line
        return max(self._icon.height(), text) + rand

    def preferred_width(self) -> int:
        """Breite, bei der eine typische Mod-Zeile (§_TYPICAL_LINE_CHARS)
        ohne Umbruch hineinpasst — die Grundlage für die Position des
        Splitters darunter. ``averageCharWidth`` statt einer gemessenen
        Beispielzeile: Der Wert hängt sonst daran, welchen Satz man
        zufällig als Vorlage nimmt.

        Die Balkenspalte kommt dazu, statt vom Text abgezogen zu werden:
        Sie steht VOR der Mod-Zeile, also braucht dieselbe Zeile jetzt
        entsprechend mehr Platz. Ohne diesen Summanden würde die Spalte
        die 68 Zeichen anknabbern, für die das Panel bemessen ist."""
        metrics = self._props.fontMetrics()
        margins = self.layout().contentsMargins()
        return (self._icon.width() + self.layout().spacing()
                + _TYPICAL_LINE_CHARS * metrics.averageCharWidth()
                + metrics.horizontalAdvance(mod_bar.CELL * (mod_bar.BAR_CELLS + 2))
                + margins.left() + margins.right())

    def _on_mod_menu(self, index: int, pos: QPoint) -> None:
        if self._item is not None and 0 <= index < len(self._item.explicit_mods):
            self.mod_menu_requested.emit(self._item, self._item.explicit_mods[index], pos)

    def show_item(self, item: Item, pixmap: QPixmap | None,
                  mark: Callable[[str, str], str] = _no_mark,
                  tail: Callable[[str, str], str] = _no_mark,
                  price: str = "", dust: str = "", legacy: Legacy | None = None) -> None:
        """``price`` ist der fertige Text aus ``item_table.price_text``,
        ``dust`` der für die Dust-Spalte ("Dust 17040");
        ``legacy`` das Urteil aus ``unique_variants`` (§4.74)."""
        self._item = item
        colour = RARITY_COLORS.get(item.frameType, "#e8e6e3")
        tags = [tag for tag, present in
                ((f"Tier {item.unidentified_tier}", item.unidentified_tier is not None),
                 ("Unidentified", not item.identified),
                 ("Double corrupted" if item.double_corrupted else "Corrupted",
                  item.corrupted or item.double_corrupted))
                if present]
        suffix = f"  [{', '.join(tags)}]" if tags else ""
        self._name.setText(item.display_name + suffix)
        self._name.setStyleSheet(f"font-weight:600; font-size:13px; color:{colour};")
        dunkel = self.palette().color(self.backgroundRole()).lightnessF() < 0.5
        self._props.setText(_blocks_to_html(
            _item_blocks(item, mark, tail, dark=dunkel, price=price, dust=dust, legacy=legacy)))
        self.set_comparison("", "")

        if pixmap:
            self._icon.setPixmap(pixmap.scaled(
                64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        else:
            self._icon.clear()

    def set_comparison(self, text: str, tooltip: str) -> None:
        """Die Vergleichszeile (§4.68) — leer blendet sie aus. Nach
        ``show_item`` aufzurufen, das sie zurücksetzt."""
        self._compare.set_full_text(text)
        self._compare.setToolTip(tooltip)

    def comparison_text(self) -> str:
        return self._compare.full_text()

    def current_item(self) -> Item | None:
        return self._item


def _item_blocks(item: Item,
                 mark: Callable[[str, str], str] = _no_mark,
                 tail: Callable[[str, str], str] = _no_mark,
                 dark: bool = True, price: str = "", dust: str = "",
                 legacy: Legacy | None = None) -> list[list[Line]]:
    """Die Textblöcke eines Items in der Reihenfolge des Spiels. Reine
    Datenaufbereitung ohne Qt — dadurch ohne Fenster testbar.

    Leere Blöcke bleiben drin und werden erst beim Zusammensetzen
    verworfen; das hält die Reihenfolge hier lesbar.

    ``mark`` liefert zu jeder Mod-Zeile die Balkenspalte der
    Mod-Sammlung (``ui/mod_bar.py``, §4.52.2) als fertiges HTML.
    **Vorangestellt und von fester Breite**, und das ist keine
    Geschmacksfrage: Das Panel bricht lange Zeilen um (``setWordWrap``),
    sein Höhenbudget zählt aber Zeilen, nicht umgebrochene Zeilen. Ein
    angehängter Text wie "deine 41–96" würde genau die längsten
    Mod-Zeilen umbrechen lassen und das Panel still über seine feste Höhe
    schieben — derselbe Fehler, der die Anzeige schon zweimal gekostet
    hat (§_blocks_to_html). Die feste Breite ist der zweite Teil davon:
    Eine Spalte, die je nach Inhalt schmaler wird, verschöbe den
    Textanfang von Zeile zu Zeile.

    ``tail`` liefert das Tier-Etikett HINTER der Zeile (§4.53.4) — die
    eine, bewusst eingegangene Ausnahme von der Regel oben: zwei bis
    fünf Zeichen, und gemessen an Peters Bestand sind nur 0,4 % der
    Tier-faehigen Zeilen ueberhaupt laenger als 66 Zeichen.

    ``price`` und ``dust`` hängen an der ersten Zeile statt eigene zu bekommen: Die
    Höhe des Panels ist fest, eine Zeile mehr kostete eine Mod-Zeile."""
    kind = [item.rarity + (f" · {item.typeLine}" if item.name else "")]

    # Die Hauptwerte (Armour, Physical Damage, …) bekommen dieselbe
    # Balkenspalte wie die Mod-Zeilen (§4.52.8); die übrigen Eigenschaften
    # (Quality, Weapon Range) eine leere Spalte derselben Breite, damit
    # der Block bündig bleibt. Mit ``_no_mark`` bleibt beides leer.
    kategorie = item_category(item) or ""
    properties = [Line(prop.display_text,
                       mark(BASE_STAT_KIND, base_stat_line(kategorie, prop) or ""))
                  for prop in item.properties if prop.display_value]

    requirements = []
    if item.ilvl:
        requirements.append(f"iLvl {item.ilvl}")
    if req_level(item):
        requirements.append(f"Req. Lvl {req_level(item)}")
    for label in ("Str", "Dex", "Int"):
        value = req_attribute(item, label)
        if value:
            requirements.append(f"Req. {label} {value}")

    # Verzauberung über den impliziten Mods, die übrigen Zusatzlisten bei
    # den expliziten: ``models.mod_blocks`` — dieselbe Aufteilung wie im
    # Item-Textexport (§4.38) und in der Mods-Spalte der Item-Tabelle,
    # damit Anzeige, Tabelle und Zwischenablage nicht auseinanderlaufen.
    # Merkmale je Mod (crafted, fractured, … — GGGs ``ItemMod.flags``):
    # hinter der Zeile, in der Reihenfolge von ``explicit_mods`` bzw.
    # ``implicit_mods``. Die Zusatzlisten (utilityMods …) tragen keine.
    merkmale = {feld: iter(item.mod_flags(feld)) for feld in ("explicitMods", "implicitMods")}
    # Die expliziten Zeilen in der Reihenfolge von ``explicit_mods`` —
    # ihre Nummer ist der Verweis für den Rechtsklick.
    explizit = iter(range(len(item.explicit_mods)))

    def verweis(feld: str) -> str:
        return f"{MOD_LINK}{next(explizit)}" if feld == "explicitMods" else ""

    # Legacy (§4.74): hinter der ersten Zeile, aus welcher Zeit das Unique
    # stammt, hinter jeder alten Zeile das Merkmal wie "(crafted)" — mit
    # dem heutigen Wert, damit man sieht, ob die alte Fassung besser ist.
    alt = {z.line: z.now for z in legacy.lines} if legacy else {}
    kopf = f" · <b>{escape(price)}</b>" if price else ""
    if dust:
        kopf += f" · {escape(dust)}"
    if legacy:
        kopf += _flag_html([f"legacy, before {legacy.before}"], dark)

    def zusatz(feld: str, zeile: str) -> list[str]:
        if feld != "explicitMods" or zeile not in alt:
            return []
        return [f"legacy, {now_short(alt[zeile])}"]

    return [
        [Line(zeile, tail=kopf) for zeile in kind],
        properties,
        [Line(" · ".join(requirements))] if requirements else [],
        *[[Line(zeile, mark(feld, zeile), tail(feld, zeile)
                + _flag_html((next(merkmale[feld], []) if feld in merkmale else [])
                             + zusatz(feld, zeile), dark),
                verweis(feld))
           for feld, zeile in block] for block in mod_blocks(item)],
    ]


def full_html(item: Item, mark: Callable[[str, str], str] = _no_mark,
              tail: Callable[[str, str], str] = _no_mark, dark: bool = True) -> str:
    """Alle Blöcke ohne Kürzung und ohne Verweise — für Ansichten ohne
    festes Höhenbudget und ohne Rechtsklick-Menü (Fund-Fenster über dem
    Spiel, §good_find_overlay). Escaped wie ``_blocks_to_html``."""
    return "<hr>".join(
        "<br>".join(z.mark + escape(z.text) + z.tail for z in map(_as_line, block))
        for block in _item_blocks(item, mark, tail, dark=dark) if block)


def _flag_html(flags: Sequence[str], dark: bool = True) -> str:
    """" (crafted)" hinter einer Mod-Zeile, eingefärbt wie im Spiel."""
    farben, sonst = MOD_FLAG_COLORS[dark], MOD_FLAG_OTHER[dark]
    return "".join(
        f' <span style="color:{farben.get(f.split(",")[0], sonst)}">({escape(f)})</span>'
        for f in flags)


def _blocks_to_html(blocks: Sequence[Sequence[Line | str]]) -> str:
    """Blöcke zu HTML, getrennt durch ``<hr>``. Kürzt auf ``_MAX_UNITS``
    und sagt es dann auch — stilles Abschneiden war der eigentliche
    Mangel der Fassung davor, und danach noch einmal der Grund, warum
    Peters Karte über den Rand lief: Gezählt werden muss das, was Platz
    KOSTET, und das sind Textzeilen und Trennlinien zusammen."""
    gefuellt = [block for block in blocks if block]
    noetig = (sum(len(block) for block in gefuellt)
              + max(0, len(gefuellt) - 1) * _SEPARATOR_UNITS)
    # Passt nicht alles, braucht der Hinweis selbst eine Zeile — sonst
    # schiebt ausgerechnet er das Panel über seine feste Höhe. Vorher
    # entschieden, weil es sich hinterher nicht mehr sauber nachrechnen
    # lässt.
    budget = _MAX_UNITS if noetig <= _MAX_UNITS else _MAX_UNITS - 1

    kept: list[list[str]] = []
    weggelassen = 0
    for block in gefuellt:
        trenner = _SEPARATOR_UNITS if kept else 0
        frei = budget - trenner
        if frei <= 0:
            weggelassen += len(block)
            continue
        genommen = block[:frei]
        kept.append([zeile.mark + (link_html(zeile.link, escape(zeile.text)) if zeile.link
                                   else escape(zeile.text)) + zeile.tail
                     for zeile in map(_as_line, genommen)])
        weggelassen += len(block) - len(genommen)
        budget -= trenner + len(genommen)
    html = "<hr>".join("<br>".join(block) for block in kept)
    if weggelassen:
        html += (f"<br><i>… {weggelassen} more "
                 f"(double-click the item for the full view)</i>")
    return html
