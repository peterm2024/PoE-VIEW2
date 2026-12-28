# Notizen zur GGG-API

Diese Datei hält fest, wie sich die offizielle Path-of-Exile-API in der
Praxis verhält. Wo die offizielle Dokumentation von den tatsächlich
beobachteten Antworten abweicht, gilt das hier Dokumentierte: Alle
JSON-Strukturen unten stammen aus echten API-Antworten, nicht aus der
Doku.

Hier steht die **Form** der API. Wie sich Spiel und Server über die Zeit
verhalten — wann neue Daten überhaupt erscheinen, wie Erfahrung anfällt,
was die `Client.txt` hergibt — steht daneben in
[poe-verhalten.md](poe-verhalten.md). Die ist als einzige Datei des
Projekts auf Englisch (Peter, 2026-08-12): Sie richtet sich nicht nur an
uns, sondern an jeden, der gegen GGGs API entwickelt, und der
Forumsbeitrag verlinkt sie.

Basis-URL: `https://api.pathofexile.com`

## OAuth2 mit PKCE

| Parameter | Wert |
|---|---|
| Client-ID | `poeview` (registrierte public App, kein Client-Secret) |
| Redirect-URI | `http://localhost:64338/callback` (fester Port **64338**) |
| Scopes | `account:profile account:stashes account:characters account:leagues` |
| Authorize-URL | `https://www.pathofexile.com/oauth/authorize` |
| Token-URL | `https://www.pathofexile.com/oauth/token` |

**Authorize-Request** (Query-Parameter):

```
?client_id=<id>&response_type=code&scope=<scopes>&state=<hex16>
&redirect_uri=<uri>&code_challenge=<challenge>&code_challenge_method=S256
```

- `code_challenge` = Base64URL(SHA-256(code_verifier)).
- `state` = 64-Bit-Zufallszahl als `%016x`. Der Callback wird auf
  Gleichheit geprüft (CSRF-Schutz).

**Token-Request:** POST, `Content-Type: application/x-www-form-urlencoded`:

```
client_id=<id>&grant_type=authorization_code&code=<code>
&redirect_uri=<uri>&scope=<scopes>&code_verifier=<verifier>
```

Die Antwort enthält `expires_in: 36000`, das Access-Token gilt also
10 Stunden. Ein Refresh-Token liefert GGG für public clients nicht.

**Callback-Server:** lokaler `http.server` auf Port 64338, der eine
statische Erfolgsseite ausliefert und sich danach beendet. Browser fragen
oft zusätzlich `/favicon.ico` an, der Server muss also mehrere Requests
verkraften, bevor der eigentliche Callback eintrifft.

**User-Agent:** GGG schreibt das Format vor
(<https://www.pathofexile.com/developer/docs>):

```
OAuth {clientId}/{version} (contact: {contact})
```

Der Kontakt identifiziert die Anwendung, nicht den einzelnen Nutzer.
Details zur Handhabung im Projekt: ARCHITEKTUR.md §7.1.

## Endpunkte

| Endpunkt | Zweck | Methode im Client |
|---|---|---|
| `/profile` | Account-Profil | `get_profile()` |
| `/account/leagues` | Liga-Liste | `get_leagues_raw()` |
| `/character` | Charakter-Liste (name, class, league, level) | `get_characters()` |
| `/character/<name>` | Ausrüstung + Inventar eines Charakters | `get_character_items(name)` |
| `/stash/<league>` | Stash-Tab-Liste einer Liga (ohne Items) | `get_stashes(league)` |
| `/stash/<league>/<stash_id>` | Items eines Tabs | `get_stash(league, stash_id)` |
| `/stash/<league>/<stash_id>/<substash_id>` | Items eines Spezial-Tab-Kinds | `get_stash(league, substash_id, parent_id=stash_id)` |

Liga-Namen enthalten Leerzeichen (`SSF Ruthless`), Pfadsegmente müssen
daher URL-encodiert werden (`urllib.parse.quote`).

**`ruthless` in `/character/<name>` steht nur da, wenn es wahr ist.**
GGGs Referenz: "PoE1 only; always true if present". Am 2026-11-15 fehlte
es bei einem Standard-Charakter, am 2026-12-10 war es bei einem
Ruthless-Charakter da — kein Wegfall mit Covens, wie hier zuerst stand.
Fehlt es, fällt der Code auf den Liga-Namen zurück
(`passive_tree.is_ruthless`, Muster "Ruthless"/"R" als Wort); ein
fehlendes Feld heißt also "nicht Ruthless" und wird richtig gelesen.

**GGGs Entwickler-Changelog** (https://www.pathofexile.com/developer/docs/changelog,
anders als das Forum per curl abrufbar) — gelesen 2026-12-11:

- 3.29.0: `explicitMods`/`implicitMods` sind Listen von `ItemMod`
  (`description` + `flags`: fractured, crafted, mutated, vestigial,
  rareonly); `craftedMods`, `fracturedMods`, `mutatedMods` entfallen.
  Abgefangen seit d9d9490 (2026-07-25, `Item._normalize_mods`): reduziert
  auf den Text — die Flags gehen dabei verloren. Der Daten-Cache speichert
  `model_dump`, also schon bereinigt; das Rohformat zeigt nur eine frische
  API-Antwort.
- 3.30.0: `unidentifiedTier` (gestufte Drops) und `doubleCorrupted` jetzt
  auch in PoE1, `Character.wickerman`, `PassiveNode.variantEffects`/
  `connections` (im `skilltree-export` 3.30.0 preview noch nirgends;
  `isMultipleChoice` gab es schon in 3.29.1).
  Gemessen am 2026-12-19: `Character.wickerman` ist eine Liste normaler
  Items, eins je belegtem Platz, mit `inventoryId` `VisceraHead`,
  `VisceraBody`, `VisceraArm` oder `VisceraLeg` und `x`/`y` 0. Dieselben
  Teile in der Truhe tragen ihre gewöhnliche `inventoryId`. Beide:
  `frameType` 15, `frameTypeId` "Viscera", 2×2 Felder, der Platz als erste
  Property ohne Wert ("Head", "Torso", "Upper Limb", "Lower Limb"), die
  Wirkung in `implicitMods`. Die Grim Fates (der Knopf unter den Plätzen)
  kommen in der Charakter-Antwort nicht als eigenes Feld vor.

**Knoten, die kein Baum kennt.** Ein lange nicht gespielter
Standard-Charakter (Level 80) trug am 2026-11-15 den Knoten 19140, der
weder im 3.29.1- noch im 3.30-Baum noch in `alternate.json` steht —
vermutlich ein Überbleibsel eines älteren Baums. Folge im Programm: Die
Prüfung auf unbekannte Knoten (ARCHITEKTUR §4.60.15) lädt einmal je
Sitzung die Baumdaten neu, ohne Ergebnis. Harmlos, deshalb so belassen.

### GGGs Regeln für Programme neben dem Spiel

Abschnitt "API Policies and Third-Party Requirements" auf
https://www.pathofexile.com/developer/docs#policy, gelesen am 2026-12-20
(Peter hat ihn gefunden). "Executable apps that run independently from the
game" — das sind wir — sind erlaubt, wenn auch "not encouraged". Verstöße
"can result in account termination for you as well as your users". Im
Wortlaut, was uns betrifft:

- "Apps that use information sourced from the screen, the clipboard, or the
  game's logs must follow our overlay rules:"
  - "You may only read this information as long as the user is aware of what
    you are doing with that data."
  - "Reading from the screen or clipboard may only be performed **once per
    manual key press**."
- Makros (Eingaben ans Spiel): nur von Hand ausgelöst, "automated
  invocations such as but not limited to: timers, reacting to file changes,
  or from reading the screen are not allowed"; "each macro invocation must
  have one set function", und sie "may only perform one action that
  interacts with the game (sending a single chat message or command counts
  as one action)". PoE-VIEW2 sendet genau eine: `/kills` nach dem Klick auf
  den Ring, ab Werk aus (ARCHITEKTUR §4.73), oder auf den GO-Knopf unter
  dem Mauszeiger, ebenfalls ab Werk aus (§4.59.1). Eine andere Maustaste
  auf diesem Knopf reicht es ans Spiel weiter, Druck für Druck; das ist die
  Eingabe des Spielers, keine zweite. Dass derselbe Klick auch ein
  Bild aufnimmt, erwähnen die Regeln nicht; Lesen ist keine Aktion im Spiel.
- Programme, die das Spiel oder seine Dateien verändern, führen zur
  sofortigen Kündigung des Kontos.

Für das Log gilt nur die erste Regel, es darf laufend gelesen werden.

### Realm (PoE2, Konsolen)

Welches Spiel und welche Plattform gemeint ist, steuert ein
`realm`-Query-Parameter — kein eigener Pfad und kein eigener
OAuth-Scope. Ohne ihn gilt PoE1 auf dem PC. Aus GGGs Referenz gelesen
am 2026-08-15:

| Endpunkt | erlaubte Werte |
|---|---|
| `/account/leagues` | `pc`, `xbox`, `sony`, `poe2` |
| `/character`, `/character/<name>` | `xbox`, `sony`, `poe2` |
| `/stash/...` | `xbox`, `sony` — **kein `poe2`** |

GGG dazu auf derselben Seite: "There are currently limited APIs that
return PoE2 game information." Truhenfächer sind für PoE2 also
überhaupt nicht abrufbar; nur Charaktere und Ligen.

Als PoE2 markierte Item-/Charakterfelder in der Referenz: `gemSockets`
("string is always `W`"), `runeMods`, `doubleCorrupted`, `sanctified`.
Unter "File Formats" steht ein "Build Planner (PoE2 only)".

**Gemessen am 2026-08-15: Der Parameter wird nicht ausgewertet.**

Vier Varianten von `GET /character` mit Peters Token — ohne `realm`, mit
`poe2`, mit `xbox` und mit dem frei erfundenen `quatschrealm` — lieferten
**bytegleiche Antworten**:

```
realm=None            ->  50 Charaktere, realm-Feld=['pc'], sha256=6770989cfab50f31
realm='poe2'          ->  50 Charaktere, realm-Feld=['pc'], sha256=6770989cfab50f31
realm='xbox'          ->  50 Charaktere, realm-Feld=['pc'], sha256=6770989cfab50f31
realm='quatschrealm'  ->  50 Charaktere, realm-Feld=['pc'], sha256=6770989cfab50f31
```

Auf `/account/leagues` dasselbe Bild (16 Ligen, alle `realm: pc`, eine
Prüfsumme für alle vier Varianten). Alle Antworten kamen mit HTTP 200,
und im Log steht die vollständige URL samt `?realm=poe2` — gesendet
wurde er also.

Der erfundene Wert ist der entscheidende Abruf: Käme dort ein Fehler,
wäre `poe2` ein anerkannter Wert ohne Daten für dieses Konto. Da auch er
dieselben Bytes liefert, ignoriert GGG den Parameter. Ob das an der
OAuth-Anbindung liegt (Konto-Scopes sind an den PC-Realm gebunden), an
einer noch nicht ausgelieferten Funktion oder an etwas anderem, ist von
außen nicht zu entscheiden.

Praktische Folge: Über diesen Weg ist nicht feststellbar, ob ein Konto
PoE2-Charaktere hat. Die Tabelle oben bleibt als Referenzstand stehen,
gilt aber als **widerlegt, nicht als offen**. Nachprüfen lässt sich das
jederzeit über den Rohdaten-Abzug im Konto-Menü (ARCHITEKTUR.md §4.43),
der die Kontrollabrufe automatisch mitmacht und sein Urteil oben in den
Text schreibt.

## Was die API nicht liefert

**Das Map Device.** Peter, 2026-09-23: "Mir ist gerade aufgefallen, dass
das Inventar direkt am Map-Device nicht berücksichtigt wird." Es gibt
dafür keine Daten, und zwar dreifach belegt (2026-09-23):

- Über 17 abgerufene Charaktere kommen genau diese `inventoryId`-Werte
  vor: `MainInventory`, `Stash1`, `Flask`, `PassiveJewels`, `Trinket`
  und die Ausrüstungsplätze (`Weapon`, `Weapon2`, `Offhand`, `Offhand2`,
  `Helm`, `BodyArmour`, `Gloves`, `Boots`, `Belt`, `Amulet`, `Ring`,
  `Ring2`). Kein Platz für das Map Device.
- Über sechs Ligen und rund 3.500 Fächer kommen 16 Fach-Typen vor
  (`NormalStash`, `PremiumStash`, `QuadStash`, `CurrencyStash`,
  `MapStash`, `UniqueStash`, `FragmentStash`, `DivinationCardStash`,
  `EssenceStash`, `DelveStash`, `BlightStash`, `DeliriumStash`,
  `UltimatumStash`, `FlaskStash`, `GemStash`, `Folder`). Keiner davon
  ist das Map Device.
- GGGs eigene Referenz nennt keinen Endpunkt dafür.

Praktische Folge: Karten und Fragmente, die im Map Device liegen, fehlen
in jeder Summe, die PoE-VIEW2 bildet (z. B. den beobachteten
Stapelgrößen). Das ist keine Lücke im Programm, sondern in der
Schnittstelle — und von außen nicht zu schließen.

**Zwei Endpunkte, die es gibt und die wir nicht nutzen** (Stand
2026-09-23, beide brauchen einen Scope, den unsere Client-Registrierung
nicht hat — `SCOPES` in `config.py` führt nur `account:profile`,
`account:stashes`, `account:characters`, `account:leagues`):

| Endpunkt | Inhalt | Scope |
|---|---|---|
| `/league-account/<league>` | Atlas-Passivbäume, Söldner samt ihren Items | `account:league_accounts` |
| `/guild/stash/<league>[/<id>]` | Gilden-Truhe | eigener Gilden-Scope |

Beides wäre ein neuer Antrag bei GGG, kein reines Programmierthema.

## Spezial-Tabs: MapStash und UniqueStash

Diese Tabs antworten am Einzel-Tab-Endpunkt mit `children` statt `items`
(ein Unter-Tab pro Map-Sektion bzw. Unique-Kategorie). Items gibt es nur
über den Substash-Endpunkt mit beiden IDs im Pfad. Die Kinder erscheinen
nicht in der Liga-Stash-Liste, sondern existieren erst nach dem
Einzel-Abruf des Spezial-Tabs.

Beobachtete Kind-Strukturen:

```jsonc
// MapStash-Kind (aktive Liga): name="1" ist wertlos, der echte Name steht
// in metadata.map.name, der Tier ist Teil des Namens (kein tier-Feld).
{ "id": "4917132724", "name": "1", "type": "MapStash", "index": null,
  "parent": "911e88f182", "folder": null,
  "metadata": { "items": 8,
                "map": { "section": "tier6", "name": "Map (Tier 6)", "index": 0 } },
  "children": [], "items": [] }

// MapStash-Kind einer Remove-only-Liga: name ist nur das Suffix
// " (Remove-only)" mit führendem Leerzeichen, gehört an map.name angehängt.
// map.section: "tier1"…"tier16", "unique", "special".
{ "name": " (Remove-only)",
  "metadata": { "items": 2,
                "map": { "section": "unique", "name": "Death and Taxes", "index": 0 } } }

// UniqueStash-Kind: namenlos, nur die Item-Anzahl.
{ "id": "deecbe452b", "name": "", "type": "UniqueStash", "index": null,
  "parent": "5859dab84a", "folder": null,
  "metadata": { "items": 5 }, "children": [], "items": [] }
```

Weitere Beobachtungen: `metadata.items` nennt die Item-Anzahl je Kind,
ersetzt aber keinen Substash-Abruf. Der MapStash-Eltern-Tab trägt
`metadata.map.series` (Stash-Serie der Liga). `parent` ist bei Kindern
zuverlässig gefüllt.

## Stash-Liste

```jsonc
{ "stashes": [
    { "id": "34e9c51d50", "name": "#", "type": "QuadStash", "index": 0,
      "metadata": { "colour": "cc009a" } },
    { "id": "7dd8293e2a", "name": "Map", "type": "Folder", "index": 1,
      "metadata": { "folder": true, "colour": "7c5436" },
      "children": [
        { "id": "5980220058", "folder": "7dd8293e2a", "name": "$",
          "type": "CurrencyStash", "index": 2, "metadata": { "colour": "ffaa00" } },
        { "id": "911e88f182", "folder": "7dd8293e2a", "name": "M",
          "type": "MapStash", "index": 3, "metadata": { "colour": "888888" } }
      ] }
] }
```

- `metadata.colour` ist Hex **ohne** `#`-Präfix.
- Kind-Tabs tragen ein `folder`-Feld mit der ID des Eltern-Ordners.
- **Ordner-Inhalte kommen in der Praxis FLACH**, nicht wie oben verschachtelt:
  jedes Mitglied steht als eigener Eintrag auf oberster Ebene, erkennbar nur
  am gesetzten `folder`, während das `children`-Feld des Ordners leer bleibt.
  In der echten Standard-Liga (2026-07) waren 121 der 165 Einträge der
  obersten Ebene solche Ordner-Mitglieder. Beide Formen müssen unterstützt
  werden, siehe `MainWindow._nest_folder_members` und FALLSTRICKE #38.
- Der `index` eines Ordner-Mitglieds setzt die Zählung seines Ordners fort
  (Ordner "Special" idx=11 → Mitglieder 12–24) und **überschneidet sich mit
  denen anderer Ordner** ("M\*" idx=12 → Mitglieder 13–17). Ordnet man die
  flache Liste nach `index`, landen fremde Ordner mitten in den Mitgliedern
  eines anderen.
- Beobachtete Typen: `Folder`, `QuadStash`, `CurrencyStash`, `MapStash`,
  `UniqueStash`, `GemStash`. Das Datenmodell hält `type` bewusst als
  freien String, nicht als Enum.
- `index` ist **nicht** als stabile Tab-Nummer verwendbar, siehe
  FALLSTRICKE_UND_WORKAROUNDS.md #21.

## Einzel-Tab

Antwort-Key ist `stash` (Singular). Spezial-Tabs tragen zusätzlich
`metadata.layout`, das für die Anzeige ohne Bedeutung ist.

```jsonc
{ "stash": { "id": "bc9b09a3d3", "folder": "14a377d1b7", "name": "Gems",
             "type": "GemStash", "index": 11,
             "metadata": { "colour": "590000", "layout": { "...": "..." } },
             "items": [ "..." ] } }
```

## Items

Mehrere Felder verhalten sich anders, als die Doku nahelegt:

- **Level und Quality** haben keine festen Keys, sondern liegen als
  Einträge im `properties`-Array. Der Wert steckt in `values[0][0]`.
- **Map-Attribute** (Item Quantity, Item Rarity, Pack Size, Map Drop
  Chance) stehen ebenfalls in `properties`, nicht in `explicitMods`.
- **Anforderungen** (Level, Str, Dex, Int) liegen im `requirements`-Array.
  Attributnamen kommen sowohl kurz (`Str`) als auch lang (`Strength`) vor.
  Heist-Ausrüstung trägt zusätzlich einen Eintrag `Level {0} in {1}`, der
  ein Job-Level meint und kein Charakter-Level.
- **`explicitMods`/`implicitMods`** enthalten überwiegend Strings, bei
  manchen Items aber Objekte der Form `{"description": "..."}`, siehe
  FALLSTRICKE_UND_WORKAROUNDS.md #25.
- **Verweise im Text** (seit 3.30.0, gesehen 2026-12-15): Mod-Zeilen und
  Eigenschaftsnamen enthalten `[Schlüssel|Anzeige]` oder `[Anzeige]` —
  `+21% to [PlayerItemRarity|Item Rarity]`, `[Blind]`,
  `[Haste::21|Haste]`. Das Spiel zeigt nur den Teil hinter dem Strich.
  Entfernt in `models.strip_links`, siehe FALLSTRICKE_UND_WORKAROUNDS.md
  #113.
- **`x`/`y`** geben die Gitterposition innerhalb des Tabs an.
- **`inventoryId`** nennt bei Charakter-Items den Ausrüstungsslot
  (`Weapon`, `BodyArmour`, `MainInventory`, …).
