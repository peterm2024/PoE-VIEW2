"""Datenmodelle für die GGG-API-Antworten (docs/ARCHITEKTUR.md §4.4).

Alle Modelle erlauben unbekannte Zusatzfelder (``extra="allow"``): die API
liefert weit mehr, als wir anzeigen — nichts bricht bei API-Erweiterungen.

Beobachtetes Verhalten der einzelnen Felder: docs/api-notes/ggg-api.md.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# GGGs Färbungs-Markup in Mod- und Flavour-Texten: ``<tag>{Text}``, wobei
# das Tag die Farbe im Spiel-Tooltip bestimmt (``<currencyitem>`` gold,
# ``<corrupted>`` rot …) und ``<size:26>`` zusätzlich die Schriftgröße.
# Verschachtelung kommt real vor (``<size:26>{<rareitem>{Map}}``), deshalb
# wird von innen nach außen so lange ersetzt, bis sich nichts mehr ändert.
#
# Ausschließlich Divination Cards tragen es in ihren Mods (952 von 975
# Karten in Peters Cache, kein einziges anderes Item), Flavour-Texte auch
# bei Uniques. Ohne Filter stand wörtlich "<currencyitem>{3x Orb of
# Fusing}" im Fenster.
_DISPLAY_MARKUP = re.compile(r"<[a-zA-Z][a-zA-Z0-9]*(?::[^<>{}]*)?>\{([^{}]*)\}")

# Eine zweite, ganz andere Auszeichnung: DOPPELTE spitze Klammern
# verweisen auf Sonderglyphen (``<<HBGAa>><<HBG01>>…`` — die Runen-Schrift
# auf "The Messenger", "The Beachhead", "The Fracturing Spinner"). Die
# Glyphen haben wir nicht, also fällt der Verweis weg; was dann übrig
# bleibt, ist meist gar nichts — siehe ``Item.flavour_text``.
#
# Bewusst NUR die doppelte Form. Eine Regel, die alles in spitzen Klammern
# entfernt, verschluckt auch echten Text ("Bows & <Wands>") — und das
# unbemerkt. Bleibt umgekehrt einmal eine unpaarige Auszeichnung stehen,
# ist sie im Fenster zu sehen und damit zu bemerken. Sichtbar falsch ist
# besser als still gelöscht.
_LEFTOVER_TAG = re.compile(r"<<[^<>]*>>")

# Eine dritte, seit Covens of Umbra (3.30, 2026-11): Verweise auf
# Begriffserklärungen. ``[PlayerItemRarity|Item Rarity]`` zeigt das Spiel
# als "Item Rarity", ``[Blind]`` als "Blind". Davor steht ein interner
# Schlüssel, teils mit Zahl (``[Haste::21|Haste]``). Gezählt in Peters
# Cache: rund 4700 Stellen, jede davon ein solcher Verweis.
LINK_MARKUP = re.compile(r"\[(?:[^\[\]|]*\|)?([^\[\]|]+)\]")


def strip_links(text: str) -> str:
    """``"+21% to [PlayerItemRarity|Item Rarity]"`` → ``"+21% to Item
    Rarity"``."""
    return LINK_MARKUP.sub(r"\1", text) if "[" in text else text


# frameType → Rarity (Textfarbe im UI)
FRAME_TYPE_NAMES = {
    0: "Normal", 1: "Magic", 2: "Rare", 3: "Unique", 4: "Gem",
    5: "Currency", 6: "Divination Card", 7: "Quest", 8: "Prophecy", 9: "Relic",
    # 10 fiel auf Peters Album-Screenshot als rohes "frameType 10" auf.
    # Am echten Cache nachgeschlagen: ausschließlich Valdo Maps und
    # Foil-Uniques aus Valdos Puzzle-Box (29 Items, z. B. ein foil
    # "Wurm's Molt") — der Regenbogen-Rahmen des Spiels.
    10: "Foil",
    15: "Viscera",   # Teile für den Wickerman (3.30), GGGs eigener Name
}


def strip_display_markup(text: str) -> str:
    """GGGs Färbungs-Markup entfernen und nur den lesbaren Text behalten.

    ``"<currencyitem>{3x Orb of Fusing}"`` → ``"3x Orb of Fusing"``.

    Die Zeilenenden kommen als ``\\r\\n`` bzw. als einzelnes ``\\r`` aus der
    API (real geprüft: Flavour-Texte enden zeilenweise auf ``\\r``) — ein
    stehengebliebenes ``\\r`` zeichnet Qt als Ersatzkästchen, deshalb wird
    hier auf ``\\n`` vereinheitlicht."""
    previous = None
    while previous != text:
        previous = text
        text = _DISPLAY_MARKUP.sub(r"\1", text)
    text = strip_links(_LEFTOVER_TAG.sub("", text))
    return text.replace("\r\n", "\n").replace("\r", "\n")


# Dasselbe Markup, aber offen für den Blick hinein: Tag und Inhalt
# getrennt. ``<size:26>`` interessiert dabei nicht — die Schriftgröße
# bestimmt unsere Oberfläche selbst —, wohl aber der Farbname.
_MARKUP_SEGMENT = re.compile(r"<([a-zA-Z][a-zA-Z0-9]*)(?::[^<>{}]*)?>\{([^{}]*)\}")


def markup_segments(text: str) -> list[tuple[str | None, str]]:
    """Text in ``(Farbname, Inhalt)``-Abschnitte zerlegen.

    ``"<default>{Item Level:} <normal>{100}"`` →
    ``[("default", "Item Level:"), (None, " "), ("normal", "100")]``.

    Gegenstück zu ``strip_display_markup``: Statt die Auszeichnung
    wegzuwerfen, wird sie zugänglich gemacht. GGG sagt darin, in welcher
    Farbe das Spiel den Abschnitt zeigt — bei einer Divination Card also,
    ob die Belohnung eine Währung, ein Gem oder ein Unique ist. Diese
    Auskunft ist maßgeblich und lässt sich aus dem Text selbst nicht
    zurückgewinnen; ``<currencyitem>{3x Orb of Fusing}`` und
    ``<uniqueitem>{Doomfletch}`` unterscheiden sich sonst in nichts.

    ``None`` als Farbname heißt "keine Angabe" — der Abschnitt bekommt die
    normale Textfarbe. Verschachtelung wird vorher aufgelöst, sodass
    ``<size:26>{<rareitem>{Map}}`` als ``[("rareitem", "Map")]``
    herauskommt; ausschlaggebend ist immer die INNERSTE Angabe, denn sie
    steht dem Text am nächsten."""
    # Erst die äußeren Hüllen abtragen: Solange ein Tag nur ein einzelnes
    # weiteres Tag umschließt, ist die äußere Angabe für die Farbe ohne
    # Belang (in der Praxis ist es die Schriftgröße).
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"<[a-zA-Z][a-zA-Z0-9]*(?::[^<>{}]*)?>\{((?:[^{}]*\{[^{}]*\})+[^{}]*)\}",
                      r"\1", text)

    segments: list[tuple[str | None, str]] = []
    position = 0
    for match in _MARKUP_SEGMENT.finditer(text):
        if match.start() > position:
            segments.append((None, text[position:match.start()]))
        segments.append((match.group(1), match.group(2)))
        position = match.end()
    if position < len(text):
        segments.append((None, text[position:]))
    return [(tag, strip_display_markup(content)) for tag, content in segments if content]


# Je Satz vorhandener Felder EIN Set für alle (§_Sparsam).
_FELDSAETZE: dict[frozenset[str], set[str]] = {}


class _Sparsam(BaseModel):
    """Basis der Klassen, von denen es Hunderttausende gibt.

    Pydantic merkt sich je Objekt in einem eigenen Set, welche Felder in der
    Antwort standen. Bei Peters 62.000 Items waren das 270.000 Sets mit 176 MB,
    aber nur 127 verschiedene (gemessen 2027-01-02). Gleiche teilen sich
    jetzt eins: 426 statt 615 MB, und das Laden dauert nicht länger.

    Wer ein Feld setzt, bekommt vorher sein eigenes Set zurück, sonst änderte
    er es bei allen anderen mit. ``model_copy`` kopiert es von selbst."""

    def model_post_init(self, _context) -> None:
        felder = self.__pydantic_fields_set__
        object.__setattr__(self, "__pydantic_fields_set__",
                           _FELDSAETZE.setdefault(frozenset(felder), felder))

    def __setattr__(self, name: str, wert) -> None:
        object.__setattr__(self, "__pydantic_fields_set__", set(self.__pydantic_fields_set__))
        super().__setattr__(name, wert)


class ItemProperty(_Sparsam):
    """Ein Eintrag im properties-Array. values ist extrem verschachtelt:
    ``values[0][0]`` ist der Anzeigewert (z. B. "20 (Max)" oder "+20%")."""

    model_config = ConfigDict(extra="allow")

    name: str = ""
    values: list = Field(default_factory=list)

    @property
    def display_value(self) -> str | None:
        try:
            return str(self.values[0][0])
        except (IndexError, TypeError):
            return None

    @property
    def display_text(self) -> str:
        """Fertige Zeile, wie sie das Spiel zeigt.

        Viele Eigenschaften tragen ihre Werte NICHT hinten dran, sondern
        als Platzhalter mitten im Namen: ``"Consumes {0} of {1} Charges
        on use"`` mit ``values=[['35', 0], ['65', 0]]`` ergibt "Consumes
        35 of 65 Charges on use". Wer nur ``display_value`` anhängt,
        bekommt "Consumes {0} of {1} Charges on use: 35" — die
        Platzhalter bleiben stehen und der zweite Wert fehlt ganz (Peter,
        2026-08-04, per Screenshot an einer Divine Life Flask).

        Drei Fälle, alle aus echten Daten belegt:

        * Platzhalter im Namen → jeder ``{i}`` wird durch ``values[i][0]``
          ersetzt.
        * Name ohne Platzhalter, aber mit Wert ("Quality", "+20%") →
          "Name: Wert", wie bisher.
        * Gar kein Wert (Waffenklasse als wertlose erste Eigenschaft,
          z. B. "Sceptre") → nur der Name, ohne Doppelpunkt.

        Der zweite Eintrag je Wert (``['35', 0]``) ist ein Formathinweis
        des Spiels (0 = normal, 1 = hervorgehoben) und für den reinen
        Text ohne Belang.
        """
        name = strip_links(self.name)
        if "{" in name:
            text = name
            for index, entry in enumerate(self.values):
                try:
                    text = text.replace("{%d}" % index, str(entry[0]))
                except (IndexError, TypeError):
                    continue
            return text
        value = self.display_value
        return f"{name}: {value}" if value else name


class Socket(_Sparsam):
    """Ein Socket-Eintrag. Items mit gleichem ``group`` sind miteinander
    verlinkt — die Link-Zahl eines Items ist die Größe seiner größten
    Gruppe (siehe ``Item.max_links``)."""

    model_config = ConfigDict(extra="allow")

    group: int = 0
    attr: str = ""
    sColour: str = ""


class Item(_Sparsam):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    name: str = ""                 # bei Currency/Gems oft leer …
    typeLine: str = ""             # … dann ist typeLine der Anzeigename
    baseType: str = ""
    icon: str = ""                 # CDN-URL, wird lokal gecacht
    frameType: int = 0
    ilvl: int | None = None
    stackSize: int | None = None
    x: int | None = None    # Gitter-Koordinate innerhalb des Stash-Tabs
    y: int | None = None
    inventoryId: str = ""  # bei Charakter-Items der Slot ("Weapon", "BodyArmour", "MainInventory", …)
    corrupted: bool = False
    identified: bool = True  # API liefert das Feld immer explizit, Default nur zur Sicherheit
    properties: list[ItemProperty] = Field(default_factory=list)
    requirements: list[ItemProperty] = Field(default_factory=list)
    # Mod-Texte SO, WIE GGG SIE LIEFERT — mit Färbungs-Markup. Für die
    # Anzeige nie direkt nehmen, sondern ``explicit_mods``/``implicit_mods``
    # (Text ohne Markup) oder ``markup_segments`` (Text MIT Farbangabe).
    # Die Rohfassung bleibt stehen, weil der Daten-Cache die Modelle
    # serialisiert: Würde hier schon gefiltert, wäre GGGs Farbangabe nach
    # dem ersten Speichern dauerhaft verloren.
    explicitMods: list[str] = Field(default_factory=list)
    implicitMods: list[str] = Field(default_factory=list)
    sockets: list[Socket] = Field(default_factory=list)
    # Der Spruchtext unter dem Item. Zeilenweise geliefert, aber das
    # Färbungs-Markup umschließt die GANZE Liste (``["<size:24>{Dread and
    # danger \\r", …, "can never wait.}"]``) — deshalb nie einzeln
    # auswerten, sondern über ``flavour_text``.
    flavourText: list[str] = Field(default_factory=list)
    # Dateiname des Divination-Card-Artworks, von GGG mitgeliefert. Nur
    # Karten haben ihn (real geprüft: 976 von 976).
    artFilename: str = ""
    # Wie viele Stück auf einen Stapel gehen. Bei einer Divination Card
    # ist das die SATZGRÖSSE (1 bis 27, real geprüft) — so viele muss man
    # sammeln, um sie einzulösen. Bei Währung dagegen reine Lagerkapazität
    # und bis 50000 groß; wer daraus etwas Grafisches baut, muss die
    # beiden Fälle trennen.
    maxStackSize: int | None = None

    @property
    def max_links(self) -> int:
        """Größe der größten Socket-Gruppe, 0 ohne Sockets."""
        if not self.sockets:
            return 0
        counts: dict[int, int] = {}
        for s in self.sockets:
            counts[s.group] = counts.get(s.group, 0) + 1
        return max(counts.values())

    @property
    def socket_string(self) -> str:
        """Sockets in derselben Schreibweise, die PoEs eigene Truhen-/
        Händlersuche durchsucht: Farben einer Link-Gruppe mit ``-``
        verbunden, Gruppen durch Leerzeichen getrennt ("R-R-R-R-R-R",
        "B B-B-B-B-B"). Damit greifen die auf poe.re zusammengeklickten
        Regex-Muster (``r-r-g|r-g-r|g-r-r``, ``-\\w-.-``, ``(-\\w){5}``)
        unverändert auch hier.

        Neben R/G/B liefert die API auch ``A`` (Abyss), ``W`` (weiß) und
        ``DV`` (Resonator) — unverändert übernommen, sonst verschöbe sich
        die Link-Zählung gegenüber dem, was im Spiel steht."""
        if not self.sockets:
            return ""
        groups: dict[int, list[str]] = {}
        for s in self.sockets:
            groups.setdefault(s.group, []).append(s.sColour)
        return " ".join("-".join(colours) for _, colours in sorted(groups.items()))

    @model_validator(mode="before")
    @classmethod
    def _keep_mod_flags(cls, data: object) -> object:
        """Seit 3.29.0 liefert GGG Mods als ``{"description", "flags"}`` —
        ``flags`` sagt fractured, crafted, mutated, vestigial, rareonly
        (GGGs Entwickler-Changelog; ``craftedMods``/``fracturedMods`` sind
        dafür entfallen). ``_normalize_mods`` macht daraus Text; die
        Merkmale wandern vorher in ``explicitModsFlags`` bzw.
        ``implicitModsFlags`` (eine Liste je Mod, gleiche Reihenfolge). Als
        Zusatzfeld überstehen sie den Daten-Cache, der ``model_dump``
        speichert — beim Wiedereinlesen stehen die Mods schon als Text da,
        die Merkmale daneben."""
        if not isinstance(data, dict):
            return data
        neu = None
        for feld in ("explicitMods", "implicitMods"):
            werte = data.get(feld)
            if not isinstance(werte, list) or not any(
                    isinstance(w, dict) and w.get("flags") for w in werte):
                continue
            neu = neu if neu is not None else dict(data)
            neu[f"{feld}Flags"] = [
                sorted(k for k, v in (w.get("flags") or {}).items() if v)
                if isinstance(w, dict) else [] for w in werte]
        return neu if neu is not None else data

    def mod_flags(self, field: str) -> list[list[str]]:
        """Die Merkmale je Mod von ``field`` ("explicitMods",
        "implicitMods") — leer, wenn GGG keine geliefert hat."""
        werte = (self.model_extra or {}).get(f"{field}Flags")
        return werte if isinstance(werte, list) else []

    @property
    def unidentified_tier(self) -> int | None:
        """Die Stufe eines unidentifizierten Items (gestufte Drops, seit
        Covens of Umbra 3.30.0 auch in PoE1)."""
        wert = (self.model_extra or {}).get("unidentifiedTier")
        return wert if isinstance(wert, int) and not isinstance(wert, bool) else None

    @property
    def double_corrupted(self) -> bool:
        return (self.model_extra or {}).get("doubleCorrupted") is True

    @field_validator("explicitMods", "implicitMods", mode="before")
    @classmethod
    def _normalize_mods(cls, value: object) -> object:
        """GGG liefert einzelne Mod-Einträge mancher Items, etwa
        Currency-Beschreibungstexte, nicht als reinen String, sondern als
        ``{"description": "..."}``-Objekt. Das Format entspricht den ohnehin
        verschachtelten properties- und requirements-Werten. Auf den
        Anzeigetext reduzieren,
        bevor pydantic validiert, sonst schlägt der ganze Stash-Tab fehl."""
        if not isinstance(value, list):
            return value
        return [entry.get("description", str(entry)) if isinstance(entry, dict) else str(entry)
                for entry in value]

    @property
    def explicit_mods(self) -> list[str]:
        """``explicitMods`` als Anzeigetext, ohne GGGs Färbungs-Markup.

        Die camelCase-Felder tragen, was die API geliefert hat; die
        snake_case-Eigenschaften daneben sind das, was man anzeigt (wie
        ``display_name``, ``socket_string``, ``flavour_text``). Jede
        Anzeige, jeder Export und der Suchindex nehmen diese hier —
        ``explicitMods`` direkt zu lesen bedeutet, ``<currencyitem>{…}``
        in die Oberfläche zu schreiben."""
        return [strip_display_markup(mod) for mod in self.explicitMods]

    @property
    def implicit_mods(self) -> list[str]:
        """``implicitMods`` als Anzeigetext — siehe ``explicit_mods``."""
        return [strip_display_markup(mod) for mod in self.implicitMods]

    @property
    def flavour_text(self) -> str:
        """Der Spruchtext als fertiger Block, Markup entfernt.

        Erst zusammenfügen, dann filtern: Das Markup öffnet in der ersten
        und schließt in der letzten Zeile, zeilenweise gefiltert bliebe
        vorne ein ``<size:24>{`` und hinten ein ``}`` stehen.

        Leer, wenn nach dem Filtern nichts Lesbares übrig ist — bei den
        drei Items mit Runen-Schrift (siehe ``_LEFTOVER_TAG``) besteht der
        Text ausschließlich aus Glyphen-Verweisen, und eine Handvoll
        übriggebliebener Leerzeichen ist schlechter als gar keine Zeile."""
        joined = strip_display_markup("\n".join(self.flavourText)).strip()
        return joined if any(ch.isalnum() for ch in joined) else ""

    @property
    def display_name(self) -> str:
        return self.name or self.typeLine or self.baseType or "?"

    @property
    def lookup_name(self) -> str:
        """Der Name, unter dem ein Mensch dieses Item wiedererkennt.

        Anders als ``display_name``, das nimmt, was die API zuerst
        anbietet: Nur Uniques (frameType 3) haben einen Eigennamen, der
        etwas aussagt. Rares TRAGEN zwar auch einen ``name``, aber der ist
        eine zufällig gewürfelte Fantasiebezeichnung — real an Peters
        Cache geprüft: "Vortex Bane" für ein Rare-Messer, während
        ``baseType`` zuverlässig "Gutting Knife" trägt. Magic-Items haben
        gar keinen ``name``, ihr ``typeLine`` enthält aber die gewürfelten
        Präfix-/Suffix-Wörter mit im Text ("Fleet Citrine Amulet of the
        Flatworm") — auch hier ist ``baseType`` die bereinigte Fassung.
        Für alle übrigen Rarities ist ``baseType`` ohnehin schon der
        Anzeigename.

        Zwei Verwerter, eine Regel: die Rechtsklick-Verlinkung zu
        Nachschlagewerken (``ui/external_tools.py``, wo die Regel entstand
        — FALLSTRICKE #54, PoEDB fand Rares unter ihrem Fantasienamen
        nicht) und die Beschriftung der Ausrüstungsplätze in der
        Paperdoll, wo der Platz für "Flagellant's Quicksilver Flask of the
        Kaleidoscope" ohnehin nicht reicht."""
        if self.frameType == 3 and self.name:
            return self.name
        return self.baseType or self.typeLine or self.name or "?"

    @property
    def rarity(self) -> str:
        return FRAME_TYPE_NAMES.get(self.frameType, f"frameType {self.frameType}")


def get_property_value(item: Item, prop_name: str) -> str | None:
    """Property per Name suchen — es gibt keine festen JSON-Keys dafür.
    Seit Covens tragen Map-Eigenschaften Markierungen
    ("[AtlasDropScaling|Atlas Drops]"); gefunden wird auch der lesbare Name."""
    for prop in item.properties:
        if prop.name == prop_name or strip_links(prop.name) == prop_name:
            return prop.display_value
    return None


def gem_level(item: Item) -> str | None:
    """Gem-Level, z. B. "5" — API liefert u. U. "5 (Max)", wir kürzen."""
    value = get_property_value(item, "Level")
    return value.split(" ")[0] if value else None


def gem_quality(item: Item) -> str | None:
    """Quality, normalisiert: API liefert "+20%"."""
    return get_property_value(item, "Quality")


# Die API nennt Attribut-Anforderungen mal kurz ("Str"), mal lang
# ("Strength") — beides real beobachtet (Cache-Analyse 2026-07-10).
_REQUIREMENT_ALIASES = {
    "Str": ("Str", "Strength"),
    "Dex": ("Dex", "Dexterity"),
    "Int": ("Int", "Intelligence"),
}


def req_level(item: Item) -> str | None:
    """Benötigter Charakter-Level aus dem requirements-Array.

    Exakter Namensvergleich, kein startswith: Heist-Ausrüstung trägt
    "Level {0} in {1}" ("Level 2 in Any Job") — das ist ein Job-Level,
    kein Charakter-Level, und würde die Spalte verfälschen."""
    for req in item.requirements:
        if req.name == "Level":
            value = req.display_value
            return value.split(" ")[0] if value else None
    return None


def req_attribute(item: Item, short: str) -> str | None:
    """Attribut-Anforderung ("Str"/"Dex"/"Int"), Langformen inklusive."""
    names = _REQUIREMENT_ALIASES.get(short, (short,))
    for req in item.requirements:
        if req.name in names:
            return req.display_value
    return None


# Mod-Listen, die GGG neben ``explicitMods``/``implicitMods`` führt und
# die das Modell NICHT als eigenes Feld deklariert — sie kommen über
# ``extra="allow"`` roh mit. Wer sie übersieht, verliert echte Daten:
# gezählt in einem Bestand von 59.005 Items trägt jedes zwanzigste
# mindestens eine (``enchantMods`` 2274, ``utilityMods`` 2083,
# ``logbookMods`` 46, ``scourgeMods`` 11, ``crucibleMods`` 8,
# ``veiledMods`` 6, ``ultimatumMods`` 5). ``craftedMods`` steht in GGGs
# Doku, kam in diesem Bestand aber nicht vor.
#
# Hier und nicht in der Oberfläche, weil zwei Stellen dieselbe Frage
# stellen: das Detail-Panel zeigt sie an, der Item-Textexport schreibt
# sie mit. Genau EINE davon zu vergessen ist der Fehler, den es zu
# verhindern gilt — beide taten es zunächst.
ENCHANT_MOD_FIELD = "enchantMods"
EXTRA_MOD_FIELDS = ("utilityMods", "craftedMods", "fracturedMods",
                    "veiledMods", "scourgeMods", "crucibleMods",
                    "logbookMods", "ultimatumMods")


# Woher die Map-Tier kommt. **Gemessen, nicht angenommen:** Über alle
# 59.042 Items in Peters Bestand trägt KEIN EINZIGES eine Property namens
# "Map Tier" — 13.417 tragen die Tier stattdessen im ``typeLine``, als
# "Map (Tier 6)". Die erste Fassung im Suchindex las die Property und fand
# deshalb auf echten Daten nichts; aufgefallen ist das nur, weil die
# Gegenprobe am echten Cache lief. Gegen die eigenen Demo-Daten, in denen
# die Property erfunden war, sah alles richtig aus.
_MAP_TIER_RE = re.compile(r"\(tier (\d+)\)", re.IGNORECASE)


def map_tier(item: "Item") -> int | None:
    """Die Map-Tier eines Items, oder ``None`` — dann ist es keine Map.

    Steht hier und nicht in einer der beiden Anzeigen, die sie brauchen:
    Der Suchindex baut daraus seine ``tier:6``-Marke, die Mod-Sammlung
    unterscheidet damit Map-Mods von Ausrüstungs-Affixen (§4.52). Zweimal
    dieselbe Messung abzuschreiben ist zweimal die Gelegenheit, sie
    falsch abzuschreiben."""
    treffer = _MAP_TIER_RE.search(item.typeLine or "")
    return int(treffer.group(1)) if treffer else None


# "Map (Tier 6)", "Blighted Map (Tier 12)", aber auch die Maps ohne Tier im
# Namen: "Shaper Guardian Map", "Vaal Temple Map", "Nightmare Map", "Valdo
# Map". Gemessen am 2026-12-19 an 62.155 Items in Peters Bestand: trifft
# alle 13.954 Maps mit Tier und rund 110 ohne, aber weder Logbooks noch
# Fragmente, deren Icons teils ebenfalls unter "Maps" liegen.
_MAP_BASE_RE = re.compile(r"\bMap(?: \(Tier \d+\))?$")


def is_map(item: "Item") -> bool:
    """Ob das Item eine Map ist. ``map_tier`` reicht dafür nicht: Guardian-,
    Nightmare- und Valdo-Maps tragen keine Tier im Namen.

    Geprüft wird die Basis, weil magische Maps im ``typeLine`` noch ein
    Suffix haben ("Map (Tier 5) of Venom")."""
    return _MAP_BASE_RE.search(item.baseType or item.typeLine or "") is not None


def extra_mod_lines(item: "Item", field: str) -> list[str]:
    """Eine der Listen aus ``ENCHANT_MOD_FIELD``/``EXTRA_MOD_FIELDS`` als
    Klartext. Das Färbungs-Markup muss hier eigens weg — die aufbereiteten
    Eigenschaften ``explicit_mods``/``implicit_mods`` gibt es nur für die
    beiden deklarierten Felder, alles Übrige kommt roh durch."""
    value = getattr(item, field, None)
    if not isinstance(value, list):
        return []
    return [strip_display_markup(str(entry)) for entry in value if entry]


def all_extra_mod_pairs(item: "Item") -> list[tuple[str, str]]:
    """Alle Zusatz-Mods AUSSER der Verzauberung, als ``(Feld, Zeile)``.

    Das Feld muss mitreisen, seit die Mod-Sammlung (§4.52) danach fragt:
    Dieselbe Zeile bedeutet als Flaschen-Mod etwas anderes als als
    Affix. Wer nur den Text hat, kann sie nicht mehr auseinanderhalten."""
    return [(field, line) for field in EXTRA_MOD_FIELDS
            for line in extra_mod_lines(item, field)]


def mod_blocks(item: "Item") -> list[list[tuple[str, str]]]:
    """Alle Mod-Zeilen eines Items als drei Blöcke, jede Zeile als
    ``(Feld, Text)``: Verzauberung — implizite — explizite samt allen
    übrigen Zusatzlisten. Leere Blöcke bleiben leer, sie fliegen erst
    bei der Anzeige raus.

    Das ist die Reihenfolge, in der das Spiel selbst ein Item anschreibt,
    und sie stand bis hierher dreimal getrennt im Code (Detail-Panel,
    Textexport, Charakterbogen). Die Item-Tabelle war die vierte Stelle,
    die dieselbe Frage stellte — und die einzige, die sie falsch
    beantwortete: Sie zeigte NUR ``explicitMods``, also bei knapp einem
    Viertel aller Items nicht die wichtigste Zeile und bei Flaschen
    (deren Wirkung komplett in ``utilityMods`` steht) gar nichts. Seither
    steht die Aufteilung hier, einmal."""
    return [
        [(ENCHANT_MOD_FIELD, line)
         for line in extra_mod_lines(item, ENCHANT_MOD_FIELD)],
        [("implicitMods", line) for line in item.implicit_mods],
        [("explicitMods", line) for line in item.explicit_mods]
        + all_extra_mod_pairs(item),
    ]


def all_extra_mod_lines(item: "Item") -> list[str]:
    """Alle Zusatz-Mods AUSSER der Verzauberung, in der Reihenfolge von
    ``EXTRA_MOD_FIELDS``. Die Verzauberung bleibt bewusst außen vor: Sie
    gehört im Spiel über die impliziten Mods, die übrigen zu den
    expliziten."""
    return [line for _, line in all_extra_mod_pairs(item)]


# Waffen tragen ihre Item-Klasse als ERSTE Property (ohne Werte) — das ist
# der einzige Ort, an dem die API die Klasse direkt nennt.
#
# Öffentlich, weil zwei Stellen dieselbe Frage stellen: ``item_category``
# LIEST die Klasse hier heraus, der Item-Textexport
# (``external_tools.item_export_text``) muss dieselbe Zeile dagegen
# ÜBERSPRINGEN — im Spieltext steht die Klasse in der Kopfzeile und nicht
# noch einmal zwischen den Eigenschaften.
WEAPON_CLASSES = frozenset({
    "Bow", "Claw", "Dagger", "Rune Dagger", "One Handed Axe", "One Handed Mace",
    "One Handed Sword", "Thrusting One Handed Sword", "Sceptre", "Staff",
    "Warstaff", "Two Handed Axe", "Two Handed Mace", "Two Handed Sword",
    "Wand", "Fishing Rod",
})

# baseType-ENDUNG → Kategorie (endswith, nicht substring: "Ringmail Coat"
# ist ein Body Armour, kein Ring!). Reihenfolge = Priorität.
_BASETYPE_CATEGORIES = (
    ("Flask", "Flask"), ("Jewel", "Jewel"), ("Quiver", "Quiver"), ("Ring", "Ring"),
    ("Talisman", "Amulet"), ("Amulet", "Amulet"),
    ("Sash", "Belt"), ("Vise", "Belt"), ("Belt", "Belt"),
    ("Greaves", "Boots"), ("Slippers", "Boots"), ("Boots", "Boots"), ("Shoes", "Boots"),
    ("Gauntlets", "Gloves"), ("Mitts", "Gloves"), ("Gloves", "Gloves"),
    ("Bascinet", "Helmet"), ("Burgonet", "Helmet"), ("Cage", "Helmet"),
    ("Casque", "Helmet"), ("Circlet", "Helmet"), ("Coif", "Helmet"),
    ("Crown", "Helmet"), ("Hood", "Helmet"), ("Helmet", "Helmet"),
    ("Mask", "Helmet"), ("Pelt", "Helmet"), ("Sallet", "Helmet"), ("Tricorne", "Helmet"),
    ("Buckler", "Shield"), ("Bundle", "Shield"), ("Shield", "Shield"),
)


# Endungen, die NUR bei Items mit Rüstungswerten gelten — geprüft wird
# sie dort, wo vorher pauschal "Body Armour" stand. Sie fehlten bis
# 2026-12-13: 14 Basen (Iron Hat, Leather Cap, Secutor Helm, Runic Crest,
# Brimstone Treads, Runic Gages, …) galten als Body Armour, ihre Mods
# wurden an der falschen Tier-Leiter gemessen (FALLSTRICKE #109). Nicht in
# der allgemeinen Tabelle oben, weil "Crest" auch vier Kartenfragmente
# trifft ("Al-Hezmin's Crest") und "Helm" zwei Viscera — beides ohne
# Rüstungswerte. Gegen alle Basen der RePoE-Daten geprüft.
ARMOUR_SUFFIX_CATEGORIES = (
    ("Helm", "Helmet"), ("Hat", "Helmet"), ("Cap", "Helmet"), ("Crest", "Helmet"),
    ("Treads", "Boots"), ("Sabatons", "Boots"), ("Sollerets", "Boots"),
    ("Gages", "Gloves"),
)
DEFENCE_PROPERTIES = ("Armour", "Energy Shield", "Evasion Rating")


def item_category(item: Item) -> str | None:
    """Item-Klasse/-Kategorie ("Two Handed Axe", "Ring", "Flask", …) — die API
    nennt sie nur bei Waffen direkt (erste Property), sonst Heuristik über
    die baseType-Endung, zuletzt Rüstungs-Properties → "Body Armour"."""
    if (item.properties and not item.properties[0].values
            and item.properties[0].name in WEAPON_CLASSES):
        return item.properties[0].name
    base = item.baseType or item.typeLine
    for suffix, category in _BASETYPE_CATEGORIES:
        if base.endswith(suffix):
            return category
    # "Ward" nur hier: Nach ``DEFENCE_PROPERTIES`` fragt auch die Umstellung
    # alter Mod-Sammlungen (§legacy_category), und die kannte es nie.
    if any(p.name in DEFENCE_PROPERTIES or p.name == "Ward" for p in item.properties):
        for suffix, category in ARMOUR_SUFFIX_CATEGORIES:
            if base.endswith(suffix):
                return category
        return "Body Armour"
    return None


def dominant_category(items: list[Item]) -> str | None:
    """Häufigste Kategorie einer Item-Liste — benennt Unique-Stash-Fächer,
    die von der API völlig namenlos geliefert werden."""
    counts: dict[str, int] = {}
    for item in items:
        category = item_category(item)
        if category:
            counts[category] = counts.get(category, 0) + 1
    return max(counts, key=counts.get) if counts else None


def is_ggg_suffix(name: str) -> bool:
    """Erkennt einen GGG-Zusatz-Hinweis im ``name``-Feld eines Kind-Tabs
    (" (Remove-only)" u. ä.) an seinem führenden Leerzeichen — GGG liefert
    ihn so statt eines separaten Feldes. So ein Suffix ist KEIN echter,
    eigenständiger Name: an einer Stelle definiert, weil sowohl
    ``StashTab.display_name`` (hier anhängen) als auch
    ``MainWindow._stamp_category``/``_restamp_from_cached_items`` (dort
    NICHT als "hat schon einen brauchbaren Namen" werten) sie brauchen —
    ein Unique-Stash-Kind mit reinem Suffix-Namen sah sonst nie seinen
    Kategorie-Stempel und zeigte nur noch "(Remove-only)" statt z. B.
    "Ring (Remove-only)" (real bei Peter beobachtet, 2026-07-30)."""
    return bool(name) and name != name.lstrip()


class StashTab(BaseModel):
    """Stash-Tab; Ordner haben ``children`` (rekursiv) und metadata.folder=true.

    ``metadata.colour`` ist Hex ohne '#'-Präfix.
    Spezial-Tabs (MapStash, UniqueStash) liefern beim Einzel-Abruf ebenfalls
    ``children`` (ein Unter-Tab pro Map-Typ bzw. Unique-Kategorie) statt
    ``items``; deren Items kommen vom Substash-Endpunkt und die Kinder tragen
    ``parent`` (ID des Spezial-Tabs) — nötig für den 3-Segment-URL-Pfad.
    """

    model_config = ConfigDict(extra="allow")

    id: str
    name: str = ""
    type: str = ""                 # Folder, QuadStash, CurrencyStash, MapStash, …
    index: int | None = None
    parent: str | None = None      # ID des Eltern-SPEZIAL-Tabs (nur bei Substashes)
    folder: str | None = None      # ID des Eltern-Ordners (nur bei Ordner-Kindern)
    metadata: dict = Field(default_factory=dict)
    children: list["StashTab"] = Field(default_factory=list)
    items: list[Item] = Field(default_factory=list)

    @property
    def colour(self) -> str | None:
        c = self.metadata.get("colour")
        return f"#{c}" if c else None

    @property
    def is_folder(self) -> bool:
        return bool(self.metadata.get("folder")) or self.type == "Folder"

    @property
    def display_name(self) -> str:
        """Anzeigename aus den real beobachteten Spezial-Tab-Strukturen (echte
        Rohdaten, siehe docs/api-notes/ggg-api.md):

        - Map-Kinder: metadata.map.name ("Map (Tier 6)" — der Tier steckt IM
          Namen, es gibt kein separates tier-Feld). Das name-Feld der Kinder
          ist daneben wertlos ("1"), AUSSER es ist ein GGG-Suffix mit
          führendem Leerzeichen (" (Remove-only)") — das hängen wir an.
        - Unique-Kinder: völlig namenlos (nur metadata.items = Anzahl) →
          von UNS gestempelte Kategorie (§_stamp_category). Ein GGG-Suffix
          (§is_ggg_suffix) hängt sich dabei ebenso an wie bei Map-Kindern,
          zählt aber NICHT als "schon echt benannt".
        """
        suffix = self.name if is_ggg_suffix(self.name) else ""
        map_name = (self.metadata.get("map") or {}).get("name")
        if map_name:
            return f"{map_name}{suffix}"
        if self.name.strip() and not suffix:
            return self.name.strip()
        # Von UNS gestempelte Kategorie (dominant_category nach dem ersten
        # Item-Load, Präfix "poeview_" = synthetisch) — namenlose Unique-
        # Stash-Fächer heißen damit "Ring" statt "UniqueStash". Die
        # Item-Anzahl steht in der eigenen Baum-Spalte,
        # nicht mehr im Namen.
        base = self.metadata.get("poeview_category") or self.type or self.id[:8]
        return f"{base}{suffix}"


class Character(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    name: str
    class_: str = Field("", alias="class")
    league: str | None = None
    level: int = 0
