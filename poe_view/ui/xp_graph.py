"""XP/h-Verlauf im Leveling-Feld: ein Balken je abgeschlossenem Abschnitt.

Peter, 2026-08-13: "Wir zeichnen einen Graph über die letzten 3 Stunden,
das sollte eigentlich reichen. Die meisten Gamer schließen eine Map
innerhalb von 5 Minuten ab. Die berechnete XP/h des letzten Abschnitts
schreiben wir einfach in den Graph."

Damit ist die Frage beantwortet, an der der Graph seit dem 2026-08-12
hing (ToDo: "Was kommt auf die x-Achse?"). GGG veröffentlicht die
Erfahrung nur beim Zonenwechsel, rund achtmal pro Stunde (gemessen,
`poe-verhalten.md` §3) — eine Kurve über Momentanwerte gibt es also gar
nicht zu zeichnen. Was es gibt, ist **pro Abschnitt eine fertig
gemessene Rate**, und die hat neben ihrem Wert auch eine Dauer.

Deshalb Balken statt Linie, und zwar über die tatsächlich gemessene
Zeitspanne: Ein Balken beginnt beim Betreten der Zone und endet bei der
Veröffentlichung. Das hat zwei Vorteile gegenüber einem Punkt je
Veröffentlichung:

- Die Breite zeigt, wie lange der Abschnitt gedauert hat. Eine
  Zehn-Minuten-Map und ein Zwei-Minuten-Trial sehen verschieden aus,
  obwohl beide einen Wert liefern.
- **Die Lücken sind echt.** Wo nichts gezeichnet ist, wurde keine
  Erfahrung gemacht — Pause, Stadt, Truhen sortieren. Eine durchgezogene
  Linie müsste dort etwas behaupten.

Die gestrichelte Linie auf dem Schnitt hat seit dem 2026-08-23 einen
begrenzten Zeitraum (`average_window`): Sie mittelte zuvor über alles
Sichtbare und wurde trotzdem über die volle Breite gezeichnet — die Zahl
stimmte, die Aussage über ihren Geltungsbereich nicht. Über der Strecke,
für die sie wirklich gerechnet ist, ist sie jetzt dick und durchgezogen.

Die Rechnung (`graph_layout`) steht bewusst als reine Funktion neben dem
Widget: Sie lässt sich ohne Fenster und ohne Bildvergleich prüfen, und
Fehler in einer Zeichenroutine findet man sonst nur mit dem Auge.
"""

from __future__ import annotations

import html
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import NamedTuple, Sequence

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from poe_view.services.experience import experience_multiplier, level_span
from poe_view.services.zone_catalog import (TIER_CATEGORIES, categorise,
                                            map_tier_from_level)
from poe_view.ui.theme import DASH_BAD, DASH_OK, OFFLINE_COLOR, blend, dimmed_text

# Die Fläche hinter den Balken einer zusammengehörenden Map: dasselbe
# Grün, nur dunkel (Peter, 2026-08-13: "muss nicht unbedingt schraffiert
# sein, kann auch nur dunkelgrün sein"). Dunkel genug, dass die Balken
# darauf lesbar bleiben, hell genug, um vom Hintergrund abzustechen.
_GROUP_COLOR = blend(QColor(DASH_OK), QColor("#000000"), 0.55)

# Maße des Todes-Markers (§paintEvent): breit genug, um auf 520 px
# Graphbreite ins Auge zu fallen, flach genug, um keinen Balken zu
# verdecken.
_DEATH_MARK_W = 9.0
_DEATH_MARK_H = 6.0

# Die Markierung des Balkens unter der Maus (Peter, 2026-10-02: "Können
# wir den Bereich markieren der für den Tooltip verwendet wird?"): ein
# heller Streifen über die volle Höhe seiner Zeitspanne — so ist auch ein
# flacher Balken auszumachen, der nur zwei Pixel hoch ist — und ein
# Rahmen um den Balken selbst. Beides in der TEXTFARBE des Systems, nicht
# in festem Weiß: Im hellen Windows-Design wäre ein weißer Streifen auf
# weißem Grund unsichtbar (der Test unter der hellen Offscreen-Palette hat
# genau das gezeigt). Der Streifen ist durchscheinend, damit Flächen und
# Balken darunter ihre Farbe behalten; nativ gemessen auf Peters dunklem
# Grund #1e1e1e → #3c3c3c.
_HOVER_BAND_ALPHA = 34

# Die gestrichelte Gesamtrate. Bewusst nicht grün: Sie ist eine
# Bezugslinie, kein weiterer Messwert.
_AVERAGE_COLOR = "#c9c9c9"

# Über dem Zeitraum, für den der Schnitt WIRKLICH gerechnet ist, wird
# dieselbe Linie dick und durchgezogen (Peters Vorgabe, 2026-08-23).
# Dunkelgrün, aber heller als die Map-Flächen — gemessen (CIEDE2000)
# gegen alles, worauf sie zu liegen kommt: Hintergrund ΔE 32,5,
# Gruppenfläche 11,9, Balken 21,4. Ein Schritt dunkler (Faktor 0,45)
# verschwände auf der Gruppenfläche (ΔE 6,0).
_AVERAGE_SPAN_COLOR = blend(QColor(DASH_OK), QColor("#000000"), 0.35)
_AVERAGE_SPAN_W = 3

# Ab welcher Lücke gilt das Spielen als unterbrochen? GGG veröffentlicht
# die Erfahrung im laufenden Betrieb mit Abständen von anderthalb bis
# SIEBZEHN Minuten (gemessen, §4.35) — jede Schwelle in dieser
# Größenordnung würde mitten im Spielen trennen. Dreißig Minuten lassen
# davon fast das Doppelte Luft und erkennen trotzdem jede Pause, die
# diesen Namen verdient.
AVERAGE_PAUSE_S = 30 * 60.0

# Peters Vorgabe: drei Stunden. Ein Spielabend passt damit größtenteils
# ins Bild, und ein Balken einer Fünf-Minuten-Map ist bei üblichen
# Panelbreiten noch ein paar Pixel breit (bei 300 px Panelbreite rund
# acht Pixel für fünf Minuten).
GRAPH_SPAN_S = 3 * 3600.0

# Deckkraft der geschätzten Balken (§XpPoint.estimated). Peters Wahl,
# 2026-09-22: "blasser, sonst gleich" — gleiche Farbe und Form wie eine
# Messung, nur halb so kräftig. Echte Transparenz statt einer gemischten
# Farbe, weil ein Balken auch über einer Gruppenfläche liegen kann.
_ESTIMATED_ALPHA = 0.45

# Mindestmaße, damit ein sehr kurzer Abschnitt oder eine sehr kleine Rate
# nicht auf null Pixel zusammenfällt und dadurch unsichtbar wird.
_MIN_BAR_W = 2.0
_MIN_BAR_H = 1.0

# Höchstens dieser Anteil der Plothöhe gehört den Verlusten. Peter,
# 2026-09-16, zu seinem Bild: "Durch die Länge dieser Striche wird der
# Graph ganz nach oben gedrückt und unleserlich." Ein Tod in einem
# 28-Sekunden-Fenster ergab −584 M/h gegen 86 M/h Spitze — der eine
# rote Balken nahm 87 % der Höhe, der ganze Verlauf saß auf einem
# schmalen Streifen darüber. Eine Verlust-RATE aus einem kurzen Fenster
# ist ohnehin ein Artefakt der Messung (die Strafe ist ein fester Betrag,
# die Rate hängt nur davon ab, wie kurz das Fenster war); mehr als ein
# Viertel der Höhe muss sie nicht bekommen. Was nicht hineinpasst, wird
# gekappt und trägt eine Bruchmarke (``Layout.clipped``).
NEGATIVE_SHARE = 0.25
# Der herausgerechnete Verlust eines Todes (§XpPoint.lost) bekommt weniger:
# Er kommt bei JEDEM Tod in einer Map, nicht nur, wenn ein Abschnitt unterm
# Strich ins Minus rutscht. Peter, 2026-12-20: "pass auf dass das nicht
# wieder ausufert, da hatten wir ja schonmal Probleme."
LOSS_SHARE = 0.15

# Die Bruchmarke eines gekappten Balkens: ein Spalt in Hintergrundfarbe
# kurz über dem unteren Rand — das übliche Zeichen für "hier geht es
# weiter, als gezeigt".
_CLIP_GAP_Y = 4.0
_CLIP_GAP_H = 2.0

# Untergrenze für die Höhe des Graphen. Darunter lohnt die Zeichnung
# nicht mehr — das Leveling-Feld gibt bei der festen Panelhöhe aus §4.39
# rund 180 px her, der Text darüber nimmt vier Zeilen.
_MIN_HEIGHT = 60

# Offline-Phasen (§graph_layout, ``outages``): ein orangefarbener Streifen
# direkt unter der Zeichenfläche, auf der Zeitachse. Peter, 2026-12-18:
# "Wir könnten die ermittelten Offline-Zeitpunkte in unserem
# Leveling-Graph mit einfügen" — dann sieht man auch im Nachhinein, warum
# ein Balken breiter ist (§MainWindow._merge_after_outage) oder Daten
# fehlen. Unten statt als Fläche hinter den Balken: Die Fläche ist schon
# für die Map-Gruppen vergeben (§groups).
_OUTAGE_H = 4.0


class XpPoint(NamedTuple):
    """Ein abgeschlossener Abschnitt: ``at`` ist der Zeitpunkt der
    Veröffentlichung (``time.monotonic()``), ``seconds`` die Dauer, auf
    die sich die Rate bezieht (in der Regel die Verweildauer in der
    verlassenen Zone, siehe ``_XpWatch``), ``rate`` die daraus errechnete
    XP/h — genau die Zahl, die auch im Leveling-Feld steht.

    ``instance`` ist die Kennung der Gebiets-Instanz aus der Client.txt.
    Gleiche Kennung = derselbe Map-Durchgang, auch wenn man
    zwischendurch draußen war.

    ``level`` ist die Stufe, die der Charakter bei dieser
    Veröffentlichung hatte — sie begrenzt den Zeitraum des Schnitts
    (``average_window``). 0 heißt "unbekannt" und trennt nie.

    ``estimated`` markiert einen Abschnitt, den PoE-VIEW2 nicht selbst
    gemessen, sondern aus der Client.txt REKONSTRUIERT hat: die Maps, die
    zwischen dem letzten bekannten Erfahrungsstand und dem Programmstart
    liefen (``MainWindow._estimated_points``). Ihre Dauer ist exakt, die
    Verteilung der Erfahrung auf sie ist eine Annahme — deshalb werden
    sie blasser gezeichnet.

    ``zones`` und ``deaths`` sind nur für den Tooltip da (Peter,
    2026-10-02: "für jede Area ein Mouseover ... mit Erklärungen, z.B.
    welche Map oder Zone, wieviel XP/h, wieviel XP-Malus"). ``zones``
    sind die Kampfzonen des Abschnitts als ``(Name, Gebiets-Kennung,
    Gebietslevel, Sekunden)``, längste zuerst; ``deaths`` die Tode des
    Charakters im Abschnitt. Beides fehlt bei Punkten, die vor dem
    2026-10-02 gespeichert wurden — der Tooltip sagt dann weniger.

    ``lost`` ist, was die Tode gekostet haben, aus der festen Strafe
    GERECHNET (§experience.death_loss) und in ``rate`` schon abgezogen.
    Peter, 2026-12-20: "Stimmt der Graph? ich meine, es gäbe einen
    negativen Ausschlag beim Tod." Fünf Minuten Map hatten 10,0 Mio.
    gebracht, der Tod 10,1 gekostet; zu sehen war ein Strich von einem
    Pixel. 0 heißt: kein Tod, oder nicht sicher zu sagen."""

    at: float
    seconds: float
    rate: float
    instance: str = ""
    level: int = 0
    estimated: bool = False
    zones: tuple = ()
    deaths: int = 0
    lost: float = 0.0

    @property
    def earned_rate(self) -> float:
        """Die Rate ohne den Verlust durch Tode."""
        return self.rate + self.lost_rate

    @property
    def lost_rate(self) -> float:
        return self.lost * 3600 / self.seconds if self.seconds > 0 else 0.0

    @property
    def gain(self) -> float:
        """Die Erfahrung dieses Abschnitts. Der Graph rechnet in Raten,
        zum Zusammenfassen mehrerer Abschnitte braucht es aber die
        Summanden — ein Mittel ÜBER Raten wäre falsch, sobald die
        Abschnitte verschieden lang sind."""
        return self.rate * self.seconds / 3600


@dataclass(frozen=True)
class Layout:
    """Fertige Geometrie für ``paintEvent``. ``bars`` sind
    ``(x, y, w, h, rate)`` in Widget-Koordinaten, ``zero_y`` die Höhe der
    Null-Linie (bei ausschließlich positiven Raten der untere Rand).

    ``groups`` sind die Flächen hinter den Balken: je ein Rechteck über
    alle Abschnitte EINER Map, auf Höhe ihrer gemeinsamen Rate.
    ``average_y`` ist die Höhe der Schnitt-Linie.

    ``average_x`` ist der linke Rand des Zeitraums, über den der Schnitt
    gerechnet ist (``average_window``), ``average_span_s`` seine Länge in
    Sekunden. Beides braucht die Zeichnung, um den Zeitraum kenntlich zu
    machen, statt ihn nur zu behaupten.

    ``gross`` ist die Rate OHNE die verlustbehafteten Abschnitte
    (§gross_rate) — nur gesetzt, wenn im Zeitraum überhaupt etwas
    verloren ging. 0.0 heißt: nichts Zusätzliches zu sagen."""

    bars: list[tuple[float, float, float, float, float]]
    zero_y: float
    peak: float
    trough: float
    groups: list[tuple[float, float, float, float]] = field(default_factory=list)
    average_y: float | None = None
    average: float = 0.0
    average_x: float = 0.0
    average_span_s: float = 0.0
    gross: float = 0.0
    # x-Positionen der Todes-Marker (§marks in ``graph_layout``): kleine
    # rote Dreiecke an der Oberkante. Eigene Achsen-Ereignisse statt
    # aus den Balken abgeleitet, denn aus den Balken sind Tode nicht
    # ablesbar — ein Tod in einem langen Abschnitt verschwindet im Netto
    # (real: Tod 19:39:09 in einem GRÜNEN 11,5-Minuten-Balken, 2026-09-13).
    marks: list[float] = field(default_factory=list)
    # Indizes in ``bars``, deren Verlust länger wäre, als der Verlust-
    # Bereich hergibt (§NEGATIVE_SHARE) — sie enden am unteren Rand und
    # bekommen eine Bruchmarke.
    clipped: list[int] = field(default_factory=list)
    # Die roten Teile zu Toden in Maps (§XpPoint.lost): Index in ``bars``,
    # Höhe unter der Null-Linie, gekappt? Der Balken selbst zeigt dann das
    # VERDIENTE.
    losses: list[tuple[int, float, bool]] = field(default_factory=list)
    # Indizes in ``bars``, deren errechneter Verdienst über die Oberkante
    # reichte — Gerechnetes ändert den Maßstab nicht.
    clipped_top: list[int] = field(default_factory=list)
    # Indizes in ``bars``, die aus der Client.txt rekonstruiert sind
    # (§XpPoint.estimated) — sie werden blasser gezeichnet.
    estimated: list[int] = field(default_factory=list)
    # Rechter Rand des Zeitraums (§average_end): das Jetzt, solange
    # gespielt wird, sonst das Ende des letzten Abschnitts. ``None`` =
    # rechter Rand des Graphen (für Aufrufer, die Layout selbst bauen).
    average_end_x: float | None = None
    # Offline-Phasen als (x-Anfang, x-Ende), §_OUTAGE_H.
    outages: list[tuple[float, float]] = field(default_factory=list)


def combined_rate(points: Sequence[XpPoint]) -> float:
    """Gemeinsame Rate mehrerer Abschnitte: Summe der Erfahrung geteilt
    durch die Summe der GESPIELTEN Zeit. Die Pause dazwischen zählt
    bewusst nicht mit — sie hat keine Erfahrung gekostet, sie hat nur
    keine gebracht."""
    sekunden = sum(p.seconds for p in points)
    return sum(p.gain for p in points) / (sekunden / 3600) if sekunden > 0 else 0.0


def gross_rate(points: Sequence[XpPoint]) -> float:
    """Die Rate der Abschnitte OHNE Verlust — was hereinkäme, wenn nichts
    verloren ginge.

    Peter, 2026-09-23, vor einem Bild mit vier Toden: "Ich bin mir nicht
    sicher, ob das was ich hier sehe, sinnvoll ist oder nützlich." Sein
    Schnitt stand auf 89K/h bei 39 Mio. Spitze — rechnerisch richtig (in
    23 Minuten blieben netto 28.647 XP übrig), aber ohne Bezug sieht es
    nach einem Defekt aus. Neben dem Netto steht deshalb das Brutto: Der
    Abstand der beiden Zahlen IST der Preis des Sterbens, und damit die
    Antwort auf die Frage, die man sich vor dem Graphen wirklich stellt.

    Ist der Verlust eines Todes bekannt (§XpPoint.lost), zählt der
    Abschnitt mit dem, was er ohne ihn gebracht hätte. Sonst wird nach dem
    Vorzeichen abgegrenzt: Ein Abschnitt im Minus bleibt ganz draußen, ein
    Tod in einem Abschnitt mit Gewinn bleibt drin — das Brutto ist dann
    eher zu klein als zu groß."""
    gewinne = [p for p in points if p.earned_rate > 0]
    sekunden = sum(p.seconds for p in gewinne)
    return sum(p.gain + p.lost for p in gewinne) / (sekunden / 3600) if sekunden > 0 else 0.0


def average_caption(average: float, gross: float, span_s: float) -> str:
    """Die Zeile an der Schnitt-Linie. Als reine Funktion neben dem
    Widget, damit sich der Wortlaut ohne Bildvergleich prüfen lässt."""
    if gross > 0:
        return (f"⌀ {axis_label(average)} net · {axis_label(gross)} gross"
                f" · {span_label(span_s)}")
    return f"⌀ {axis_label(average)} · {span_label(span_s)}"


def group_by_instance(points: Sequence[XpPoint]) -> list[list[XpPoint]]:
    """Aufeinanderfolgende Abschnitte derselben Gebiets-Instanz
    zusammenfassen.

    Peter, 2026-08-13, nach einer Map mit Verkaufspause: "Zusammenfassen
    will ich die beiden Balken nicht, weil hier sieht man wirklich schön
    wann man raus und wieder rein ist und was das gekostet hat." Die
    Balken bleiben deshalb einzeln — gruppiert wird nur für die Fläche
    dahinter.

    Ohne Kennung (leerer String) steht jeder Abschnitt für sich: Zwei
    Maps gleichen Namens hintereinander sind zwei Maps, und ohne die
    Instanz-Zeile in der Client.txt lässt sich das nicht unterscheiden.
    Lieber nicht gruppieren als falsch gruppieren."""
    gruppen: list[list[XpPoint]] = []
    for point in points:
        if point.instance and gruppen and gruppen[-1][-1].instance == point.instance:
            gruppen[-1].append(point)
        else:
            gruppen.append([point])
    return gruppen


def visible_points(points: Sequence[XpPoint], now: float,
                   span_s: float = GRAPH_SPAN_S) -> list[XpPoint]:
    """Die Abschnitte, die noch ins Fenster fallen. Maßgeblich ist das
    ENDE eines Abschnitts: Ein Balken, der links aus dem Bild
    hinauswandert, wird beschnitten statt verworfen — sonst verschwände
    eine lange Map schlagartig, statt langsam hinauszulaufen."""
    return [p for p in points if p.at > now - span_s]


def average_window(points: Sequence[XpPoint], now: float,
                   span_s: float = GRAPH_SPAN_S,
                   pause_s: float = AVERAGE_PAUSE_S) -> list[XpPoint]:
    """Die Abschnitte, über die der Schnitt gerechnet wird.

    Peter, 2026-08-23, vor dieser zweiten Fassung: "Wir müssen auf alle
    Fälle irgendwie kenntlich machen, für welchen Bereich die gelten.
    Auch sollten wir überlegen, für welchen Zeitraum wir die maximal
    berechnen, wahrscheinlich am sinnvollsten der Zeitpunkt seit dem
    letzten Level zusammen mit der aktuellen Sessionlänge (hier aber
    maximal 3 h)."

    Der Zeitraum beginnt also beim JÜNGSTEN dieser drei Ereignisse:

    - drei Stunden zurück (die Breite des Graphen),
    - der letzte Levelaufstieg,
    - das Ende der letzten Pause von mehr als ``pause_s``.

    Vorher hatte die Linie kein Ende: Sie mittelte über alles Sichtbare
    und wurde über die volle Breite gezeichnet, auch wenn sie — wie in
    Peters Bild vom 2026-08-23 — aus zwei Balken der letzten zehn
    Minuten stammte. Die Zahl war richtig, die Aussage über ihren
    Geltungsbereich falsch.

    **Der Abschnitt MIT dem Levelaufstieg zählt noch dazu.** Der Aufstieg
    fällt mitten in eine Zone, die Veröffentlichung danach trägt schon
    die neue Stufe. Ihn auszuschließen hieße, direkt nach einem Aufstieg
    gar keinen Schnitt zu haben; ihn mitzunehmen kostet den Teil der Zone
    vor dem Aufstieg — das ist die kleinere Ungenauigkeit."""
    shown = visible_points(points, now, span_s)
    if not shown:
        return []
    level = shown[-1].level
    fenster = [shown[-1]]
    for punkt in reversed(shown[:-1]):
        if punkt.level != level:
            break
        # Die Lücke geht vom Ende des älteren Abschnitts bis zum ANFANG
        # des jüngeren — nicht bis zu dessen Veröffentlichung, sonst
        # zählte die Zeit in der Zone selbst als Pause mit.
        if fenster[0].at - max(fenster[0].seconds, 0.0) - punkt.at > pause_s:
            break
        fenster.insert(0, punkt)
    return fenster


def label_top(average_y: float, line_h: float, plot_h: float) -> float:
    """Wo die Beschriftung der Schnitt-Linie hingehört (obere Kante).

    Normalerweise ÜBER die Linie. Liegt die aber weit oben, fiele der Text
    aus dem Bild — Peter, 2026-08-24, mit einem Bild seines Leveling-
    Felds: "ich kann die XP/h hier nicht lesen". Bei ihm lag der Schnitt
    dicht unter der Spitze, der Text landete oberhalb des Widgets und
    obendrein in der Spitzen-Beschriftung.

    Dann also UNTER die Linie, aber nie in die erste Zeile: Dort steht die
    Spitze (``axis_label(peak)``), und zwei Beschriftungen übereinander
    sind schlechter als eine verschobene. Und nie unter den unteren Rand,
    sonst verschwände sie in der Zeitachse."""
    oben = average_y - line_h
    if oben >= line_h:
        return oben
    return max(line_h, min(average_y, plot_h - line_h))


def span_label(seconds: float) -> str:
    """"34 min" / "1 h 34 min" — die Länge des Zeitraums neben dem
    Schnitt. Ohne sie müsste man die Länge der Linie gegen eine x-Achse
    schätzen, die nur ihre beiden Enden beschriftet."""
    minuten = max(1, round(seconds / 60))
    if minuten < 60:
        return f"{minuten} min"
    return f"{minuten // 60} h {minuten % 60:02d} min"


def outage_spans(outages: Sequence[tuple[float, float | None]], now: float,
                 width: float, span_s: float = GRAPH_SPAN_S) -> list[tuple[float, float]]:
    """Offline-Phasen (Anfang, Ende auf der Uhr ``now``; Ende ``None`` =
    läuft noch) als x-Strecken im Fenster. Auch eine einzelne verpasste
    Antwort (wenige Sekunden) bleibt als schmaler Strich sichtbar."""
    strecken = []
    for anfang, ende in outages:
        if ende is None:
            ende = now
        if ende <= now - span_s:
            continue
        x0 = max(0.0, width - (now - anfang) / span_s * width)
        x1 = min(width, width - (now - ende) / span_s * width)
        if x1 - x0 < _MIN_BAR_W:
            x1 = min(width, x0 + _MIN_BAR_W)
            x0 = x1 - _MIN_BAR_W
        strecken.append((x0, x1))
    return strecken


def outage_at(spans: Sequence[tuple[float, float]], x: float,
              slack: float = 3.0) -> int | None:
    for index, (x0, x1) in enumerate(spans):
        if x0 - slack <= x <= x1 + slack:
            return index
    return None


def outage_tooltip(anfang: float, ende: float | None, now: float, now_wall: float) -> str:
    """"GGG not reachable 16:06:14 – 16:08:52 (2 min 38 s)"."""
    def uhr(mono: float) -> str:
        return datetime.fromtimestamp(now_wall - (now - mono)).strftime("%H:%M:%S")
    if ende is None:
        return (f"<b>GGG not reachable</b> since {uhr(anfang)} "
                f"({_dauer(now - anfang)} so far)")
    return (f"<b>GGG not reachable</b> {uhr(anfang)} – {uhr(ende)} "
            f"({_dauer(ende - anfang)}).<br>A section around it may be merged "
            "with the next one.")


def graph_layout(points: Sequence[XpPoint], now: float, width: float, height: float,
                 span_s: float = GRAPH_SPAN_S,
                 deaths: Sequence[float] = (),
                 outages: Sequence[tuple[float, float | None]] = ()) -> Layout:
    """Balken für das Zeitfenster ``span_s``, rechts endend beim Jetzt.

    Die y-Achse skaliert auf die höchste sichtbare Rate — eine feste
    Obergrenze gibt es nicht, weil die sinnvolle Größenordnung zwischen
    einem Charakter in Akt 2 und einem in den Maps um Zehnerpotenzen
    auseinanderliegt. Negative Raten (ab Akt 5 kostet der Tod Erfahrung)
    hängen unter der Null-Linie, statt herausgefiltert zu werden — aber
    höchstens ``NEGATIVE_SHARE`` der Höhe tief: Der Maßstab kommt vom
    Gewinn, ein Verlust, der tiefer reichte, wird gekappt (``clipped``).

    Ein Abschnitt mit bekanntem Todesverlust (§XpPoint.lost) wird geteilt:
    das Verdiente nach oben, der Verlust nach unten. Beides ist gerechnet
    und richtet sich deshalb nach dem Maßstab der Messungen, statt ihn zu
    setzen; sonst machte ein Tod nach zehn Sekunden aus allen anderen
    Balken Striche.

    ``deaths`` sind Todes-Zeitpunkte auf derselben Uhr wie ``now``
    (``time.monotonic()``, der Aufrufer rechnet die Wanduhr-Zeiten aus der
    Client.txt um). Sie werden unabhängig von den Balken platziert — auch
    ein Graph ohne einen einzigen Abschnitt zeigt seine Tode."""
    if width <= 0 or height <= 0:
        return Layout([], height, 0.0, 0.0)
    marks = [width - (now - tod) / span_s * width
             for tod in deaths if now - span_s < tod <= now]
    phasen = outage_spans(outages, now, width, span_s)
    shown = visible_points(points, now, span_s)
    if not shown:
        return Layout([], height, 0.0, 0.0, marks=marks, outages=phasen)

    tiefster = max(p.lost_rate for p in shown)
    peak = max(0.0, max(p.rate for p in shown))
    if not any(p.rate > 0 and not p.lost for p in shown):
        # Keine Messung ohne Tod: dann eben das Gerechnete.
        peak = max(peak, max(p.earned_rate for p in shown))
    trough = min(0.0, min((p.rate for p in shown if not p.lost), default=0.0))
    if peak == 0:
        trough = min(trough, -tiefster)
    spread = (peak - trough) or 1.0
    # Pixel je Rate. Normalfall: Spitze bis Tal füllen die Höhe. Nimmt
    # der Verlust dabei mehr als NEGATIVE_SHARE, bekommt er genau diesen
    # Anteil, der Gewinn den Rest — und der Maßstab folgt dem Gewinn.
    scale = height / spread
    zero_y = height * peak / spread
    if peak > 0 and height - zero_y > height * NEGATIVE_SHARE:
        zero_y = height * (1.0 - NEGATIVE_SHARE)
        scale = zero_y / peak
    if peak > 0 and tiefster > 0:
        wunsch = min(height * tiefster / (peak + tiefster), height * LOSS_SHARE)
        zero_y = min(zero_y, height - wunsch)
        scale = zero_y / peak
    verlust_tiefe = height - zero_y

    def spanne(point: XpPoint) -> tuple[float, float]:
        """Anfang und Ende eines Abschnitts in Widget-Koordinaten."""
        ende = min(width, width - (now - point.at) / span_s * width)
        anfang = min(ende - max(point.seconds, 0.0) / span_s * width, ende - _MIN_BAR_W)
        return max(0.0, anfang), ende

    bars: list[tuple[float, float, float, float, float]] = []
    clipped: list[int] = []
    estimated: list[int] = []
    losses: list[tuple[int, float, bool]] = []
    clipped_top: list[int] = []
    for point in shown:
        x, end = spanne(point)
        w = max(end - x, _MIN_BAR_W)
        if point.lost:
            tiefe = max(point.lost_rate * scale, _MIN_BAR_H)
            losses.append((len(bars), min(tiefe, verlust_tiefe), tiefe > verlust_tiefe + 0.5))
            h = max(point.earned_rate * scale, _MIN_BAR_H)
            if h > zero_y + 0.5:
                h = zero_y
                clipped_top.append(len(bars))
            bars.append((x, zero_y - h, w, h, point.earned_rate))
            continue
        h = max(abs(point.rate) * scale, _MIN_BAR_H)
        # Mit einem halben Pixel Luft: Ohne Kappung endet das tiefste Tal
        # rechnerisch GENAU am Rand, und ein Rundungsrest darf daraus
        # keine Bruchmarke machen.
        if point.rate < 0 and h > verlust_tiefe + 0.5:
            h = verlust_tiefe
            clipped.append(len(bars))
        if point.estimated:
            estimated.append(len(bars))
        bars.append((x, zero_y - h if point.rate >= 0 else zero_y, w, h, point.rate))

    # Flächen hinter den Balken: nur, wo wirklich mehrere Abschnitte zu
    # EINER Map gehören. Bei einem einzelnen Abschnitt läge das Rechteck
    # deckungsgleich hinter seinem Balken und wäre reine Verdopplung.
    groups: list[tuple[float, float, float, float]] = []
    for gruppe in group_by_instance(shown):
        if len(gruppe) < 2:
            continue
        rate = combined_rate(gruppe)
        x, _ = spanne(gruppe[0])
        _, end = spanne(gruppe[-1])
        h = max(abs(rate) * scale, _MIN_BAR_H)
        if rate < 0:
            h = min(h, verlust_tiefe)
        groups.append((x, zero_y - h if rate >= 0 else zero_y, max(end - x, _MIN_BAR_W), h))

    fenster = average_window(shown, now, span_s)
    average = combined_rate(fenster)
    # Das Brutto nur dann, wenn es etwas zu erklären gibt: Ohne Verlust im
    # Zeitraum wäre es dieselbe Zahl zweimal.
    gross = gross_rate(fenster) if any(p.rate < 0 or p.lost for p in fenster) else 0.0
    # Der Zeitraum beginnt beim ANFANG des ersten Abschnitts, nicht bei
    # seiner Veröffentlichung: Gezeichnet werden soll die Strecke, die der
    # Schnitt abdeckt, und der erste Balken gehört ganz dazu.
    beginn = fenster[0].at - max(fenster[0].seconds, 0.0) if fenster else now
    ende = average_end(fenster, now)
    average_x = max(0.0, min(width, width - (now - beginn) / span_s * width))
    average_end_x = max(average_x, min(width, width - (now - ende) / span_s * width))
    return Layout(bars, zero_y, peak, trough, groups,
                  zero_y - average * scale, average,
                  average_x, max(0.0, ende - beginn), gross,
                  average_end_x=average_end_x, marks=marks,
                  clipped=clipped, estimated=estimated, outages=phasen,
                  losses=losses, clipped_top=clipped_top)


def bar_at(layout: Layout, x: float, slack: float = 3.0) -> int | None:
    """Der Balken unter der Maus — Index in ``layout.bars``.

    Nur die x-Lage zählt: Ein Balken ist oft nur ein paar Pixel hoch, ihn
    auch in der Höhe treffen zu müssen machte den Tooltip zur
    Geschicklichkeitsübung. Liegt die Maus in keiner Spanne, gilt der
    nächste Balken innerhalb von ``slack`` Pixeln — ein Zwei-Pixel-Balken
    wäre sonst kaum zu erwischen."""
    bester, abstand = None, slack
    for index, (bx, _y, bw, _h, _rate) in enumerate(layout.bars):
        if bx <= x <= bx + bw:
            return index
        weg = min(abs(x - bx), abs(x - (bx + bw)))
        if weg <= abstand:
            bester, abstand = index, weg
    return bester


def _dauer(seconds: float) -> str:
    seconds = max(0, round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    stunden, rest = divmod(seconds, 3600)
    minuten, sekunden = divmod(rest, 60)
    return (f"{stunden}:{minuten:02d}:{sekunden:02d}" if stunden
            else f"{minuten}:{sekunden:02d}")


def _rate_text(rate: float) -> str:
    if abs(rate) >= 1_000_000:
        return f"{rate / 1_000_000:.2f} M XP/h"
    return f"{rate / 1_000:.0f} K XP/h"


def _zone_line(name: str, area_id: str, level: int) -> str:
    """"Port (map tier 3, level 70)" — die Tier nur, wo es eine gibt
    (§zone_catalog.TIER_CATEGORIES); "Azurite Mine (level 55)"."""
    teile = []
    tier = (map_tier_from_level(level)
            if area_id and categorise(area_id) in TIER_CATEGORIES else None)
    if tier:
        teile.append(f"tier {tier}")
    if level:
        teile.append(f"level {level}")
    return f"{name or area_id or 'Unknown zone'}" + (f" ({', '.join(teile)})" if teile else "")


def pace_for_next_level(points: Sequence[XpPoint], now: float,
                        zone: tuple[str, str, int] | None) -> tuple[float, str] | None:
    """Welche Rate die Zeit bis zur nächsten Stufe hochrechnet, und wie
    sie heißt.

    Peter, 2026-10-02: "Time to next Level (anhand der aktuellen Zone)".
    Die Strafe hängt am Gebietslevel — eine Rate aus Tier-3-Maps sagt
    nichts darüber, wie lange es im Blood Aqueduct dauert. Deshalb zuerst
    die Abschnitte DIESER Zone auf DIESEM Level (``zone`` ist
    ``(Name, Kennung, Level)``; bei mehreren Zonen in einem Abschnitt
    zählt die längste). Gibt es keine, der Schnitt über den Zeitraum der
    Schnitt-Linie (§average_window) — dieselbe Zahl, die am Graphen
    steht."""
    gezeigt = visible_points(points, now)
    if zone is not None:
        _name, area_id, level = zone
        hier = [p for p in gezeigt
                if p.zones and (p.zones[0][1], p.zones[0][2]) == (area_id, level)]
        rate = combined_rate(hier)
        if hier and rate > 0:
            return rate, zone[0] or area_id
    fenster = average_window(gezeigt, now)
    rate = combined_rate(fenster)
    return (rate, "") if fenster and rate > 0 else None


def point_tooltip(point: XpPoint, group: Sequence[XpPoint],
                  now: float, now_wall: float) -> str:
    """Der Text zu einem Balken (Peter, 2026-10-02). Bewusst ohne Beute:
    Die wäre die einzige Zahl darin, die nicht stimmt — unidentifizierte
    Items tragen keine Mods, Delve-Händlergänge sind unsichtbar, und was
    in der Map aufgehoben wird, erscheint erst im Hideout (§4.56.6).

    ``group`` sind alle Abschnitte derselben Map (§group_by_instance);
    bei mehr als einem steht die Summe darunter. ``now``/``now_wall``
    sind dieselbe Gegenwart auf beiden Uhren — die Punkte laufen auf
    ``time.monotonic()``, angezeigt wird Wanduhrzeit."""
    def uhr(mono: float) -> str:
        return datetime.fromtimestamp(now_wall - (now - mono)).strftime("%H:%M")

    zeilen = []
    zonen = list(point.zones)
    if len(zonen) == 1:
        name, area_id, level, _sek = zonen[0]
        zeilen.append(f"<b>{html.escape(_zone_line(name, area_id, level))}</b>")
    elif zonen:
        zeilen.append("<b>" + html.escape(" + ".join(z[0] or z[1] for z in zonen)) + "</b>")
        # Eingerückt mit festen Leerzeichen — gewöhnliche fasst HTML zu
        # einem zusammen, und die Zeilen stünden bündig unter dem Titel.
        zeilen += ["&nbsp;&nbsp;&nbsp;" + html.escape(f"{_zone_line(n, a, lv)}: {_dauer(s)}")
                   for n, a, lv, s in zonen]
    zeilen.append(f"{uhr(point.at - point.seconds)} – {uhr(point.at)} · "
                  f"{_dauer(point.seconds)} in combat")
    gewinn = round(point.gain)
    stufe_xp = level_span(point.level) if point.level else None
    anteil = f" ({gewinn / stufe_xp:.1%} of level {point.level})" if stufe_xp else ""
    zeilen.append(f"{gewinn:+,} XP{anteil} · {_rate_text(point.rate)}".replace(",", " "))
    stufen = {z[2] for z in zonen if z[2]}
    if point.level and stufen:
        for stufe in sorted(stufen):
            anteil = experience_multiplier(point.level, stufe)
            wirkung = ("no penalty" if anteil >= 0.995
                       else f"{anteil:.1%} XP" if anteil < 0.1 else f"{anteil:.0%} XP")
            zeilen.append(f"Character level {point.level} in area level {stufe}: {wirkung}")
    if point.deaths:
        zeile = f"☠ {point.deaths} {'death' if point.deaths == 1 else 'deaths'}"
        if point.lost:
            zeile += (f": ≈ -{round(point.lost):,} XP ({point.lost / stufe_xp:.0%} of the level)"
                      if stufe_xp else f": ≈ -{round(point.lost):,} XP").replace(",", " ")
        zeilen.append(zeile)
        if point.lost:
            zeilen.append(f"Earned without it: ≈ {round(gewinn + point.lost):+,} XP · "
                          f"{_rate_text(point.earned_rate)}".replace(",", " "))
    if len(group) > 1:
        gesamt = sum(p.seconds for p in group)
        zeilen.append(f"<br>Whole map, {len(group)} sections: {_dauer(gesamt)} · "
                      f"{_rate_text(combined_rate(group))}")
    if point.estimated:
        zeilen.append("<br><i>Estimated: played before the program started. The "
                      "time comes from Client.txt,<br>the experience of that "
                      "stretch is spread evenly over its maps.</i>")
    return "<br>".join(zeilen)


def average_end(window: Sequence[XpPoint], now: float,
                pause_s: float = AVERAGE_PAUSE_S) -> float:
    """Wo der Zeitraum des Schnitts ENDET.

    Peter, 2026-10-02, mit einem Bild um 17:17: ein einziger Balken ganz
    links (14:18–14:21, Blood Aqueduct), darüber eine dicke grüne Linie
    über die volle Breite und "⌀ 5M · 2 h 58 min". Gespielt hatte er
    zweieinhalb Minuten; danach stand das Spiel drei Stunden im Hideout.
    Der Anfang des Zeitraums kannte die Pausenregel schon
    (``average_window``), das Ende nicht: Es lag immer beim Jetzt.

    Jetzt gilt dieselbe Regel auch hinten: Liegt der letzte Abschnitt
    länger als ``pause_s`` zurück, endet der Zeitraum mit ihm. Solange
    weniger vergangen ist, reicht er bis jetzt — dann läuft vermutlich
    gerade die nächste Map, und die gehört dazu."""
    if not window:
        return now
    letzter = window[-1].at
    return letzter if now - letzter > pause_s else now


def axis_label(rate: float) -> str:
    """Beschriftung der Spitze — bewusst gröber als
    ``MainWindow._format_xp_rate``: An einer Achse steht die
    Größenordnung, die genaue Zahl steht als Text daneben im selben
    Feld. Zwei verschieden genaue Angaben derselben Zahl nebeneinander
    lesen sich sonst wie ein Widerspruch."""
    sign = "-" if rate < 0 else ""
    magnitude = abs(rate)
    if magnitude >= 1_000_000_000:
        return f"{sign}{magnitude / 1_000_000_000:.1f}B"
    if magnitude >= 1_000_000:
        return f"{sign}{magnitude / 1_000_000:.0f}M"
    if magnitude >= 1_000:
        return f"{sign}{magnitude / 1_000:.0f}K"
    return f"{sign}{magnitude:.0f}"


NO_POINTS = "No XP measured in the last 3 hours"


class XpGraph(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._points: list[XpPoint] = []
        self._now = 0.0
        self._now_wall = 0.0
        self._deaths: list[float] = []
        self._outages: list[tuple[float, float | None]] = []
        # Wo die Maus steht (x), nicht welcher Balken: Die Punkte wechseln
        # bei jedem Abruf, ein gemerkter Index zeigte danach auf den
        # falschen. Aus der Lage wird er beim Zeichnen neu bestimmt — mit
        # derselben Regel wie für den Tooltip (§bar_at).
        self._hover_x: float | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(_MIN_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_points(self, points: Sequence[XpPoint], now: float,
                   deaths: Sequence[float] = (),
                   now_wall: float | None = None,
                   outages: Sequence[tuple[float, float | None]] = ()) -> None:
        """``now`` kommt von außen mit, statt hier ``time.monotonic()`` zu
        rufen: Der Aufrufer hat es ohnehin gerade gelesen, und ein Widget,
        das seine eigene Uhr befragt, lässt sich nicht ohne Warten
        prüfen. ``deaths`` sind Todes-Zeitpunkte auf derselben Uhr
        (§graph_layout)."""
        self._points = list(points)
        self._now = now
        # Die Wanduhr zum selben Augenblick, für die Uhrzeiten im Tooltip.
        # Ohne Angabe die eigene — der Fehler ist dann der Abstand
        # zwischen zwei Aufrufen, also Millisekunden.
        self._now_wall = time.time() if now_wall is None else now_wall
        self._deaths = list(deaths)
        self._outages = list(outages)
        self.update()

    def clear(self) -> None:
        self.set_points([], 0.0)

    def _plot_height(self) -> float:
        """Dieselbe Rechnung wie in ``paintEvent`` — der Tooltip muss
        dieselben Balken treffen, die gezeichnet wurden."""
        font = self.font()
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
        from PySide6.QtGui import QFontMetrics
        return max(0.0, self.height() - QFontMetrics(font).height())

    def tooltip_at(self, x: float) -> str | None:
        """Der Tooltip-Text für die Mausposition ``x`` oder ``None``: der
        Balken darunter, eine Offline-Phase darunter — oder beides."""
        layout = graph_layout(self._points, self._now, self.width(),
                              self._plot_height(), deaths=self._deaths,
                              outages=self._outages)
        teile = []
        index = bar_at(layout, x)
        if index is not None:
            gezeigt = visible_points(self._points, self._now)
            punkt = gezeigt[index]
            gruppe = next((g for g in group_by_instance(gezeigt) if punkt in g), [punkt])
            teile.append(point_tooltip(punkt, gruppe, self._now, self._now_wall))
        phase = outage_at(layout.outages, x)
        if phase is not None:
            sichtbar = [o for o in self._outages
                        if (self._now if o[1] is None else o[1]) > self._now - GRAPH_SPAN_S]
            anfang, ende = sichtbar[phase]
            teile.append(outage_tooltip(anfang, ende, self._now, self._now_wall))
        return "<br><br>".join(teile) or None

    def hovered_bar(self, layout: Layout) -> int | None:
        return None if self._hover_x is None else bar_at(layout, self._hover_x)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt-API)
        self._hover_x = event.position().x()
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 (Qt-API)
        self._hover_x = None
        self.update()
        super().leaveEvent(event)

    def event(self, event) -> bool:  # noqa: N802 (Qt-API)
        if event.type() == QEvent.Type.ToolTip:
            text = self.tooltip_at(event.position().x()
                                   if hasattr(event, "position") else event.pos().x())
            if text:
                QToolTip.showText(event.globalPos(), text, self)
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt-Namensschema)
        painter = QPainter(self)
        try:
            font = painter.font()
            font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
            painter.setFont(font)
            metrics = painter.fontMetrics()
            caption_h = metrics.height()
            width = self.width()
            plot_h = max(0.0, self.height() - caption_h)
            layout = graph_layout(self._points, self._now, width, plot_h,
                                  deaths=self._deaths, outages=self._outages)

            faint = dimmed_text(self.palette())
            painter.setPen(faint)
            painter.drawLine(0, round(layout.zero_y), width, round(layout.zero_y))

            # ZUERST die Flächen, damit die Balken darauf liegen: Eine Map
            # mit Unterbrechung bekommt ihre gemeinsame Rate als
            # dunkelgrünen Grund, über den die einzelnen Aufenthalte
            # hinaus- oder in den sie hineinragen. Die Lücke bleibt dabei
            # sichtbar — Peter, 2026-08-13: "hier sieht man wirklich schön
            # wann man raus und wieder rein ist und was das gekostet hat."
            for x, y, w, h in layout.groups:
                painter.fillRect(QRectF(x, y, w, h), QColor(_GROUP_COLOR))

            markiert = self.hovered_bar(layout)
            if markiert is not None:
                x, _y, w, _h, _rate = layout.bars[markiert]
                band = QColor(self.palette().windowText().color())
                band.setAlpha(_HOVER_BAND_ALPHA)
                painter.fillRect(QRectF(x, 0.0, w, plot_h), band)

            for index, (x, y, w, h, rate) in enumerate(layout.bars):
                # Grün nach oben, Rot nach unten: Ein Abschnitt, in dem
                # unterm Strich Erfahrung verloren ging (Tod ab Akt 5),
                # soll nicht wie ein magerer Gewinn aussehen.
                farbe = QColor(DASH_OK if rate >= 0 else DASH_BAD)
                if index in layout.estimated:
                    # Aus der Client.txt rekonstruiert, nicht gemessen
                    # (§_ESTIMATED_ALPHA): dieselbe Form, halbe Kraft.
                    farbe.setAlphaF(_ESTIMATED_ALPHA)
                painter.fillRect(QRectF(x, y, w, h), farbe)
            for index, tiefe, _gekappt in layout.losses:
                x, _y, w, _h, _rate = layout.bars[index]
                painter.fillRect(QRectF(x, layout.zero_y, w, tiefe), QColor(DASH_BAD))

            if markiert is not None:
                x, y, w, h, _rate = layout.bars[markiert]
                h += next((t for i, t, _g in layout.losses if i == markiert), 0.0)
                painter.setPen(QPen(self.palette().windowText().color(), 1))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(QRectF(x - 0.5, y - 0.5, w + 1, h + 1))

            # Die Gesamtrate über alles Sichtbare als gestrichelte Linie.
            # Sie steht ruhig, während die einzelnen Abschnitte springen,
            # und beantwortet damit die Frage, die ein einzelner Balken
            # nicht kann: liege ich über oder unter meinem Schnitt?
            # Auch ein NEGATIVER Schnitt wird gezeichnet: Dass unterm
            # Strich Erfahrung verloren geht, ist die wichtigste Auskunft,
            # die der Graph geben kann — sie darf nicht dadurch
            # verschwinden, dass die Linie unter die Null-Linie rutscht.
            if layout.average_y is not None and layout.average != 0:
                y = round(layout.average_y)
                beginn = round(layout.average_x)
                ende = round(width if layout.average_end_x is None
                             else layout.average_end_x)
                # Ein stark negativer Schnitt liegt tiefer, als der
                # gekappte Verlust-Bereich hergibt (§NEGATIVE_SHARE).
                # Dann bleibt die LINIE weg — am Rand geklemmt zerschnitte
                # sie den gekappten Balken und behauptete obendrein eine
                # Höhe, die nicht stimmt. Die Zahl daneben sagt trotzdem,
                # woran man ist; sie ist hier das Eigentliche.
                im_bild = 0.0 <= layout.average_y <= plot_h
                # Links vom Zeitraum bleibt es bei der dünnen gestrichelten
                # Linie: Dort GILT der Schnitt nicht, dort ist er nur noch
                # Vergleichsmaß für die älteren Balken.
                if beginn > 0 and im_bild:
                    stift = QPen(QColor(_AVERAGE_COLOR))
                    stift.setStyle(Qt.PenStyle.DashLine)
                    painter.setPen(stift)
                    painter.drawLine(0, y, beginn, y)
                # Nach dem Zeitraum ebenso nur gestrichelt: Dort wurde
                # nicht gespielt, die Linie ist nur noch Maßstab.
                if ende < width and im_bild:
                    stift = QPen(QColor(_AVERAGE_COLOR))
                    stift.setStyle(Qt.PenStyle.DashLine)
                    painter.setPen(stift)
                    painter.drawLine(ende, y, width, y)
                # Über seinem Zeitraum dick und durchgezogen — das ist die
                # Strecke, für die die Zahl gerechnet ist.
                if im_bild:
                    spanne = QPen(QColor(_AVERAGE_SPAN_COLOR))
                    spanne.setWidth(_AVERAGE_SPAN_W)
                    painter.setPen(spanne)
                    painter.drawLine(beginn, y, ende, y)
                painter.setPen(QColor(_AVERAGE_COLOR))
                # Beschriftung AN der Linie, nicht in der Ecke: Dort
                # stand sie zuerst und verschwand prompt auf einem hohen
                # Balken, weil ein gedämpftes Grau auf Grün nichts mehr
                # hergibt. An der Linie ist sie ohnehin besser aufgehoben
                # — sie erklärt genau diese eine Linie.
                painter.drawText(QRectF(2, label_top(min(max(layout.average_y, 0.0),
                                                         plot_h),
                                                     metrics.height(), plot_h),
                                        width - 4, metrics.height()),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                                 average_caption(layout.average, layout.gross,
                                                 layout.average_span_s))

            # Offline-Phasen als Streifen direkt unter der Zeichenfläche
            # (§_OUTAGE_H) — auf der Zeitachse, nicht zwischen den Balken.
            for x0, x1 in layout.outages:
                painter.fillRect(QRectF(x0, plot_h, x1 - x0, _OUTAGE_H),
                                 QColor(OFFLINE_COLOR))

            # Die Bruchmarken NACH der Schnitt-Linie (§NEGATIVE_SHARE): ein
            # Spalt in Grundfarbe kurz über dem Ende sagt "reicht weiter
            # als gezeigt". Seit ein negativer Schnitt ebenfalls unter der
            # Null-Linie liegen kann, käme die Linie dort sonst darüber zu
            # liegen und machte aus dem gekappten Balken wieder einen
            # ganzen — derselbe Grund, aus dem die Todes-Dreiecke zuletzt
            # gezeichnet werden.
            for index in layout.clipped:
                x, y, w, h, _ = layout.bars[index]
                painter.fillRect(QRectF(x, y + h - _CLIP_GAP_Y, w, _CLIP_GAP_H),
                                 self.palette().window().color())
            for index, tiefe, gekappt in layout.losses:
                if gekappt:
                    x, _y, w, _h, _rate = layout.bars[index]
                    painter.fillRect(QRectF(x, layout.zero_y + tiefe - _CLIP_GAP_Y, w,
                                            _CLIP_GAP_H), self.palette().window().color())
            for index in layout.clipped_top:
                x, y, w, _h, _rate = layout.bars[index]
                painter.fillRect(QRectF(x, y + _CLIP_GAP_Y - _CLIP_GAP_H, w, _CLIP_GAP_H),
                                 self.palette().window().color())

            painter.setPen(faint)
            if layout.peak > 0:
                painter.drawText(2, metrics.ascent(), axis_label(layout.peak))
            # Die x-Achse braucht keine Skala, nur ihre beiden Enden —
            # dazwischen liegt gleichmäßige Zeit.
            strip = QRectF(2, plot_h, width - 4, caption_h)
            painter.drawText(strip, Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter, "3 h ago")
            painter.drawText(strip, Qt.AlignmentFlag.AlignRight
                             | Qt.AlignmentFlag.AlignVCenter, "now")
            if not layout.bars:
                painter.drawText(QRectF(2, 0, width - 4, layout.zero_y),
                                 Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                                 NO_POINTS)

            # Todes-Marker ZULETZT: ein kleines rotes Dreieck, das von der
            # Oberkante herabhängt — wie eine Ereignismarke auf einer
            # Zeitleiste. Die erste Fassung (v0.13.0) zog eine Linie über
            # die volle Plothöhe; Peter, 2026-09-16: "das versaut die ganze
            # Anzeige" — vier senkrechte Striche schnitten den Graphen in
            # Stücke. Nach allem anderen gezeichnet, damit weder ein
            # grüner Balken (in dessen Netto der Tod verschwunden ist)
            # noch die Schnitt-Linie, die bei einem einzigen Balken genau
            # an der Oberkante liegt, das Dreieck verdeckt.
            if layout.marks:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(DASH_BAD))
                for x in layout.marks:
                    painter.drawPolygon(QPolygonF([
                        QPointF(x - _DEATH_MARK_W / 2, 0.0),
                        QPointF(x + _DEATH_MARK_W / 2, 0.0),
                        QPointF(x, _DEATH_MARK_H)]))
                painter.setBrush(Qt.BrushStyle.NoBrush)
        finally:
            painter.end()
