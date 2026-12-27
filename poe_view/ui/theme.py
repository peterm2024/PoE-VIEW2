"""Farb-Konstanten der UI: PoE-Rarity-Farben und Dashboard-Ampel.

Quelle Rarity ↔ frameType: docs/ARCHITEKTUR.md §5.
"""

from PySide6.QtGui import QColor, QPalette


def blend(colour: QColor, towards: QColor, factor: float) -> QColor:
    """Mischt ``colour`` zu ``factor`` Anteilen Richtung ``towards`` —
    ergibt "gedimmt" statt eines festen Grautons, der auf hellem wie
    dunklem Theme falsch aussähe. Genutzt für die Alters-Abblendung im
    Stash-Baum (stash_tree.py) und die Value-Spalten-Dimmung
    (item_table.py)."""
    return QColor(
        round(colour.red() * (1 - factor) + towards.red() * factor),
        round(colour.green() * (1 - factor) + towards.green() * factor),
        round(colour.blue() * (1 - factor) + towards.blue() * factor),
    )


def luminance(colour: QColor) -> float:
    """Relative Leuchtdichte nach WCAG."""
    kanal = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
             for v in (colour.redF(), colour.greenF(), colour.blueF())]
    return 0.2126 * kanal[0] + 0.7152 * kanal[1] + 0.0722 * kanal[2]


def contrast(a: QColor, b: QColor) -> float:
    """Kontrast nach WCAG, 1 (gleich) bis 21 (Schwarz auf Weiß)."""
    dunkel, hell = sorted((luminance(a), luminance(b)))
    return (hell + 0.05) / (dunkel + 0.05)


RARITY_COLORS = {
    0: "#e8e6e3",  # Normal
    1: "#8888ff",  # Magic
    2: "#d9d955",  # Rare
    3: "#c96f2e",  # Unique
    4: "#2ecc94",  # Gem: deutlich grüner als Divination Card (
                   # die beiden waren zuvor kaum zu unterscheiden)
    5: "#b3a06a",  # Currency
    6: "#1fa8e0",  # Divination Card — deutlich blauer/cyaniger als Gem
    9: "#82ad6a",  # Relic
}

# Ampel des Rate-Limit-Dashboards. Steht hier oben, weil STACK_COLORS
# weiter unten dasselbe Grün wiederverwendet.
# Merkmale einer Mod-Zeile im Item-Detail (seit 3.29.0 aus GGGs
# ``ItemMod.flags``): Farbtöne wie im Spiel — crafted bläulich, fractured
# golden; die übrigen neutral. Je eine Fassung für dunkle und helle
# Paletten, Kontrast gerechnet (ARCHITEKTUR §4.61): dunkel gegen den
# nativ gemalten Grund #2d2d2d 7,2 / 6,2 / 6,4, hell gegen #f0f0f0
# 6,9 / 5,6 / 5,6.
MOD_FLAG_COLORS = {True: {"crafted": "#b4b4ff", "fractured": "#c9a96e",
                         "legacy": "#e8915a"},
                   False: {"crafted": "#3f3fbf", "fractured": "#7a5a1f",
                           "legacy": "#9c4a12"}}
MOD_FLAG_OTHER = {True: "#b0b0b0", False: "#5f5f5f"}

# Leiste "Spaltenfilter aktiv" über der Item-Liste (Grund, Text), je für
# dunkle und helle Palette (ARCHITEKTUR §4.62): bernsteinfarben wie ein
# Hinweis, nicht rot wie ein Fehler. Text/Grund 8,5 bzw. 7,2; gegen den
# nativ gemessenen Fenstergrund #1e1e1e ΔE 20,2 (hell gegen #f0f0f0
# 13,8) — fällt auf.
FILTER_BAR_COLORS = {True: ("#4d3d12", "#f5e6b8"), False: ("#fff3cd", "#664d03")}

# Leiste "GGG nicht erreichbar" über der Item-Liste (§offline_bar), Grund
# und Text: rot wie ein Fehler, im Unterschied zur bernsteinfarbenen
# Filterleiste. Gerechnet: Text/Grund dunkel 9,7, hell 8,3; gegen den
# nativen Fenstergrund #1e1e1e ΔE 22,6 (hell gegen #f0f0f0 13,4) — mehr
# als die Filterleiste (20,2); gegen die Filterleiste selbst ΔE 24,1
# (hell 22,3), also klar zu unterscheiden, falls beide stehen.
OFFLINE_BAR_COLORS = {True: ("#5c1f1f", "#ffd9d9"), False: ("#f8d7da", "#721c24")}

# "Offline" in der Statuszeile und die Offline-Phasen im XP-Graphen
# (§xp_graph, Peter 2026-12-18: "evtl. besser in unserer offline-Farbe?").
# Im Graphen bewusst nicht Rot: Rot heißt dort Erfahrungsverlust und Tod.
OFFLINE_COLOR = "#d9a441"

# Der Eintrag, dessen Items rechts stehen (Grund, Balken am linken Rand),
# für dunkle und helle Palette (ARCHITEKTUR §4.70). Dunkel gegen den nativ
# gemalten Listengrund #2d2d2d ΔE 22,9, gegen Qts Auswahlgrau #393939 21,2;
# Weiß darauf 8,0:1, das Türkis frisch geladener Fächer 4,9:1, der Balken
# 3,5:1. Hell gegen Weiß ΔE 17,9, Schwarz darauf 14,1:1, Balken 3,2:1.
SHOWN_COLORS = {True: ("#1c5288", "#5fb0ff"), False: ("#b8d6ff", "#1f6fe0")}

DASH_OK = "#6fae5c"
DASH_WARN = "#d3a94e"
DASH_BAD = "#c05b4d"

# GGGs Färbungs-Markup in Mod-Texten (``<currencyitem>{3x Orb of Fusing}``,
# siehe api/models.markup_segments) → unsere Farben. Wo das Tag einer
# Rarity entspricht, wird bewusst DIESELBE Farbe wie in der Item-Tabelle
# genommen: Ein Kartentext, der ein Unique verspricht, soll dieselbe
# Orange-Nuance tragen wie ein Unique in der Liste.
#
# Die Liste stammt nicht aus GGGs Doku, sondern aus echten Daten — es sind
# genau die dreizehn Tags, die in Peters Stash vorkommen (2026-08-06).
# Unbekannte Tags bekommen keine Farbe, keinen Ersatzwert: Eine geratene
# Farbe wäre schlechter als gar keine.
MARKUP_COLORS = {
    "whiteitem": RARITY_COLORS[0],
    "normal": RARITY_COLORS[0],
    "magicitem": RARITY_COLORS[1],
    "rareitem": RARITY_COLORS[2],
    "uniqueitem": RARITY_COLORS[3],
    "gemitem": RARITY_COLORS[4],
    "currencyitem": RARITY_COLORS[5],
    "divination": RARITY_COLORS[6],
    "corrupted": "#d20000",   # PoEs Korruptionsrot
    "augmented": "#8888ff",   # aufgewerteter Wert, wie ein Magic-Affix
    "enchanted": "#b4b4ff",
    "fractured": "#a29162",
    "default": None,          # ausdrücklich "normale Textfarbe"
}

# Satz-Fortschritt einer Divination Card (item_zoom): vorhandene Karten in
# der Kartenfarbe, fehlende gedämpft. Eigene Namen, keine GGG-Tags — der
# Bindestrich schließt eine Verwechslung mit dem Markup oben aus, dessen
# Tags durchweg reine Buchstaben sind.
STACK_COLORS = {
    # Volle Sätze: dasselbe Grün wie die "alles in Ordnung"-Anzeige des
    # Rate-Limit-Dashboards. Ein Grün in der ganzen Anwendung, und es
    # bedeutet an beiden Stellen dasselbe — fertig.
    "stack-complete": DASH_OK,
    "stack-full": RARITY_COLORS[6],
    # Fester mittlerer Grauton statt palette-abhängiger Dimmung: Die
    # Zeile wird als HTML-Text gebaut, dort steht keine Palette zur
    # Verfügung. Auf hellem wie dunklem Untergrund bleibt er sichtbar,
    # ohne mit den gefüllten Rechtecken zu konkurrieren.
    "stack-empty": "#6f6f6f",
}

# Sentinel (kein echter frameType) für den Typ-Filter (MainWindow, item_table):
# alles ohne eigene Checkbox (Quest, Prophecy, Relic, Unbekanntes) landet
# hier — Pink, weil in RARITY_COLORS noch frei.
OTHER_TYPE = -1
# Ebenfalls kein frameType: Maps tragen den ihrer Seltenheit (Peter,
# 2026-12-19: "wir bräuchten hier auch einen Filter für Maps").
MAP_TYPE = -2
# Farben der Typ-Kästchen. Maps sind grau wie ihre Symbole im Spiel (Peter,
# 2026-12-19). Der Ton ist gerechnet: Abstand zur nächsten Nachbarfarbe
# (Currency) ΔE 22,6, mehr als zwischen den bisherigen Kästchen (kleinster
# 18,4), Kontrast gegen den gemalten Grund #1e1e1e 3,9:1. Heller rückt er
# an Normal und Currency heran, dunkler an den Grund.
TYPE_FILTER_COLORS = {**RARITY_COLORS, MAP_TYPE: "#7a7a7a", OTHER_TYPE: "#e05fae"}

# Zeilen-Hervorhebung beim Beobachten des Charakter-Inventars (Peter
# 2026-08-01: "die Zeilen hervorgehoben (Türkis), welche sich geändert
# haben" seit dem vorigen Refresh) — item_table.py.
ROW_CHANGED_COLOR = "#1fa8a8"

# Dieselbe Zeilen-Hervorhebung, aber für den einen Fall, den Peter auf
# einen Blick vom Rest unterscheiden wollte (2026-08-11): In dem Item ist
# ein Sockel-Gem eine Stufe aufgestiegen. Grün statt Türkis, und zwar
# DASSELBE Grün wie DASH_OK — die Anwendung hat genau ein Grün, und es
# bedeutet überall "hier ist etwas fertig geworden".
#
# Bewusst KEINE Färbung nach Gem-Farbe (Peters Alternativvorschlag): In
# einem Item können mehrere Gems verschiedener Farben gleichzeitig
# aufsteigen — am 2026-08-11 im Schild ein blaues und ein rotes —, dann
# gäbe es keine richtige Antwort. Dazu kollidierten Blau und Rot mit der
# Rarity-Färbung (Magic ist blau) und dem Korruptionsrot des Markups.
ROW_GEM_LEVELED_COLOR = DASH_OK

# Gute Funde im Inventar (§4.66, Peter 2026-12-13: "besondere Items mit
# guten oder gewünschten/gesuchten Werten im Inventar hervorheben").
# Magenta, weil es sich am weitesten von Türkis (geändert, ΔE 38) und
# Grün (Gem aufgestiegen, ΔE 47) abhebt. Zwei Stärken des Zeilengrunds:
# GOOD schwächer gemischt, GREAT (Orgelbass) kräftiger. Gerechnet gegen
# den nativen Tabellengrund #2d2d2d: GOOD #5e334b — Magic-Schrift
# 3,4:1, Rare 6,8:1; GREAT #76365a — 2,9:1 bzw. 5,7:1. Das Türkis der
# geänderten Zeilen schafft bei Magic nur 2,3:1.
ROW_FIND_COLOR = "#d04090"
ROW_FIND_GOOD_MIX = 0.7
ROW_FIND_GREAT_MIX = 0.55

# Verbindungs-LED in der Statuszeile (Peter, 2026-08-13: "wir könnten
# während der Wartungsdauer eine LED rot leuchten lassen und wenn die
# Wartung vorbei ist, diese wieder auf grün setzen"). Dieselbe Ampel wie
# das Rate-Limit-Dashboard — grün heißt in dieser Anwendung überall "in
# Ordnung", rot überall "hier geht gerade nichts".
#
# Der dritte Zustand ist NICHT Zierde: Vor dem ersten Abruf wissen wir
# nichts über die Erreichbarkeit. Eine grüne LED wäre dann eine
# Behauptung, für die es keinen einzigen erfolgreichen Request gibt —
# und ausgerechnet beim Offline-Start (Cache durchsuchen ohne Login) die
# falsche.
LED_UNKNOWN = "#6f6f6f"
LED_ONLINE = DASH_OK
LED_OFFLINE = DASH_BAD

# Farben der Sockel-Gems nach dem Attribut, das sie verlangen — GGGs
# ``colour``-Feld: S = Stärke (rot), D = Geschicklichkeit (grün),
# I = Intelligenz (blau), alles andere (G, fehlend) weiß/grau.
#
# **Hier sind Gem-Farben richtig, anders als bei der Zeilen-Markierung**
# (§ROW_GEM_LEVELED_COLOR): Dort ging es um EIN Item, in dem mehrere
# verschiedenfarbige Gems gleichzeitig aufsteigen können — da gäbe es
# keine richtige Antwort. Hier hat jedes Gem seinen eigenen Balken, und
# die Farbe ist die Zuordnung zum Gem im Spiel.
GEM_COLORS = {"S": "#c15c5c", "D": "#5cb85c", "I": "#5c8fc1"}
GEM_COLOR_OTHER = "#b0b0b0"

# Dieselben vier Farben in ihrer gesättigten Fassung — für FERTIGE Gems
# (Peter, 2026-08-16: "Fertig gelevelte Gems werden einfach als
# intensiver 5px Balken dargestellt, z.B. 0xff0000").
#
# Vier Farben, nicht eine: Ein einheitliches Rot für alles Fertige würde
# ausgerechnet bei den 227 fertigen Gems die Attribut-Zuordnung
# wegwerfen, also bei der Hälfte des Streifens. Zu Grau gibt es keine
# gesättigte Fassung, dort ist Weiß die Entsprechung (Peter: "bei weißen
# Gems benutzen wir Grau <-> Weiß").
#
# Diese Markierung ersetzt den gelben Rahmen vom selben Tag. Der war
# gebaut und getestet und trotzdem unsichtbar: 1,13:1 gegen Grün,
# 1,01:1 gegen Grau. Auf 5 px Breite trägt eine Farbfläche, keine Kontur.
GEM_COLORS_DONE = {"S": "#ff0000", "D": "#00ff00", "I": "#0000ff"}
GEM_COLOR_DONE_OTHER = "#ffffff"

# Die Erfahrungslinie im Gem-Balken. Intensives Gelb, weil es gegen alle
# acht Gem-Farben UND gegen den Hintergrund steht: 2,0-2,4:1 gegen die
# gedämpften Farben, 6,4:1 gegen Dunkelgrau.
#
# Dass daneben mit DASH_WARN ein zweites, mattes Gelb im selben Balken
# vorkommt (die Kappe für "wartet auf einen Klick"), ist bewusst in Kauf
# genommen — Peter, 2026-08-16: "Die beiden Gelbtöne nebeneinander
# spielen keine Rolle".
GEM_XP_LINE = "#ffff00"

# Die Linien über und unter dem Gem-Balken (§gem_progress.GemProgress.marks).
# Unten das Blau, in dem das Spiel die Quality schreibt. Das Lila (Peter:
# "machen wir die Lila") hat einen Stich ins Magenta, weil 2 × 5 Pixel wenig
# Fläche sind: ΔE 23 zum Blau, ein reines #c040ff käme auf 18. Gegen den
# Fenstergrund #2d2d2d 5,1:1, das Blau 4,6:1; Braun, Peters andere Idee,
# schaffte 2,8:1 und läge nah am Rot der Stärke-Gems.
GEM_MARK_QUALITY = "#8888ff"
GEM_MARK_CORRUPTED = "#ff50ff"

# Die Änderung in Klammern im Gem-Block "nächste Stufe" (§4.63): "Mana
# cost 13 (+1)". Peter, 2026-12-12: "dezent farblich hervorheben
# gegenüber dem Namen". Ein gedämpftes Blau, je Tooltip-Grund (dunkel,
# hell): gegen den nativ gemalten Tooltip-Grund #3c3c3c 6,0:1, das helle
# gegen #f0f0f0 5,9:1. Bewusst nicht Grün/Rot: Mehr Manakosten sind
# schlechter, mehr Schaden besser — eine Wertung behauptete mehr, als
# der Block weiß.
GEM_STEP_DELTA = {True: "#9cc3e6", False: "#2e5f8a"}


def dimmed_text(palette: QPalette) -> QColor:
    """Textfarbe zu 50% Richtung Hintergrund gemischt — "wahrscheinlich
    Schrott" (Value-Spalte) bzw. "aus dem Inventar verschwunden" (Zeilen im
    Charakter-Refresh-Diff, item_table.py) statt eines festen Grautons, der
    auf hellem wie dunklem Theme falsch aussähe."""
    return blend(palette.color(QPalette.ColorRole.Text),
                palette.color(QPalette.ColorRole.Base), 0.5)
