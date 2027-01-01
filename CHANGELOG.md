# Changelog

Alle nennenswerten Änderungen an PoE-VIEW2. Format angelehnt an
[Keep a Changelog](https://keepachangelog.com/de/1.0.0/), Versionierung
nach [SemVer](https://semver.org/lang/de/).

## [Unveröffentlicht]

### Neu

- **Zonen: Reiter "Runs"** (Peter: "die sind ja für jede gelaufene Map
  unterschiedlich"). Eine Zeile je gelaufener Karte mit Dauer, Toden, Monstern
  und XP/h, dazu Quantity, Rarity, Pack size und Atlas drops als Spalten und
  die übrigen Mods zum Filtern. Dauer, Tode und Monster reichen so weit zurück
  wie die Client.txt, XP/h zählt ab jetzt.

- **Monster auch für die letzte Karte vor dem Beenden** (Peter: "sessionübergreifend,
  das müsste aus der Client.txt doch eindeutig heraus sichtbar sein"). Die
  Ablesung in der ersten Karte der nächsten Sitzung zählt jetzt für sie, in
  beiden Reitern und auch rückwirkend.

- **Karten-Mods ohne Lesefehler** (Peter: "Der Mod-Fundus der Karten ist ja ein
  riesiger Pool"). Verlesene Zeilen rasten auf den echten Mod ein, auch die
  schon gespeicherten.

### Behoben

- **Das Spiel im Fenster mit Titelleiste** (Peters Bilder in 1920×1080): Das Bild
  fürs Lesen enthielt Titelleiste und Rahmen, und die Module fanden darin
  nichts. Jetzt zählt nur der Inhalt des Fensters.

### Geändert

- **Zahlen im Spielbild** für die Module: Ziffern, die sich berühren, werden getrennt, die
  Schwellen richten sich nach der Schrift, und der Vergleich ist achtmal so schnell
  (Schnittstelle 1.2). Dazu kommen die Ablage je Liga und die Liga-Auswahl, die bisher
  jedes Modul selbst mitbrachte.
- Die Karten-Mods stehen nicht mehr im Tooltip und in der CSV der Zonen,
  sondern im Reiter "Runs", der seine eigene CSV hat.

## [0.37.0] - 2026-12-31

### Neu

- **Hinweis auf neue Fassungen der Extras** (Peter: "Bekommt der User dann auch
  eine Update-Benachrichtigung für das jeweilige Modul?"). Rechts unten steht
  neben dem Hinweis auf ein neues PoE-VIEW2 jetzt auch "🧭 Atlas 1.1 available",
  nur für Module, die man benutzt, und mit dem Zusatz, wenn zuerst PoE-VIEW2
  an der Reihe ist. Geladen wird weiterhin nichts von selbst.

- **Item-Fenster zeigt, ob Ctrl+Alt+C ankommt** (Peter: "einen grünen Haken bzw
  rotes Kreuz in das Fenster"): "✓ PoE active", solange das Spiel im
  Vordergrund ist, sonst "✗ PoE not active".

- **Schnittstelle der Extras 1.1**, für das neue Modul "Gold": die Tastenauswahl aus
  den Einstellungen, der Tastencode dazu und ein Ereignis "das Programm läuft". Module
  für 1.0 laufen unverändert weiter.

## [0.36.0] - 2026-12-29

### Neu

- **Zonen: Spalte "Played at"** (Peter: "Mir ist gerade aufgefallen, dass
  Pen als T12 Map zählt, obwohl es eine T11 Map ist"). "Tier" zeigt jetzt
  die Stufe der Karte auf dem laufenden Atlas, "Played at" die gespielte
  (Monsterlevel − 67); beide lassen sich filtern und sortieren.

- **Karten-Mods beim Klick auf GO** (Peter: "Wenn die Map dann die Infos
  rechts oben anzeigt, können wir das zur Zone-Info hinzufügen"). In einer
  Karte liest der Klick neben `/kills` die Mods vom Bildschirm und hebt sie
  je Durchgang auf. Zu sehen im Tooltip der Zonen-Tabelle und in der CSV.
  Zur Bestätigung folgt der Maus zwei Sekunden lang "✓ 10 map mods".
  Sind keine zu sehen, wird der Knopf orange und fragt "No mods visible, go
  anyway?", bevor er `/kills` schickt.

- **Taste statt GO-Knopf** (Peter: "falls man den Go Button verpasst hat,
  mit unserem Hotkey die Mods manuell holen und den /kills senden"). In
  einer Karte tut "^" dasselbe wie der Klick, bis Mods und `/kills` dort
  gelesen sind; danach gehört die Taste wieder dem Spiel. Gilt, solange GO
  an ist; wählbar unter Settings → Zone Refresh.

- **Extras zum Dazulegen** (Peter: "Ich möchte, dass PV die Basis ist …
  schlicht, ohne andere Tools", andere Tools soll jeder selbst hinzunehmen
  können). Eine `.pvx`-Datei in den Ordner legen, den Settings → Extras →
  „Open extras folder“ öffnet, PoE-VIEW2 neu starten und die Frage mit Ja
  beantworten: Das Extra steht im Extras-Menü und in den Einstellungen,
  mit Version und Datei. Ohne das Ja läuft nichts daraus, und eine
  geänderte Datei fragt neu. Passt ein Extra nicht zur Programmversion,
  sagt das Menü warum. PoE-VIEW2 lädt Extras nie selbst herunter.

- **Extras erfahren mehr:** neue Items eines Charakters, jede neue Zeile der
  Client.txt und den spielenden Charakter. Künftige Extras brauchen dafür
  kein neues PoE-VIEW2.

- **Extras öffnen ihr Fenster von selbst** (Peter: "automatisch öffnen,
  falls gewünscht, wenn man in ein 'Fenstergebiet' portet"). Je Extra ein
  Häkchen unter Settings → Extras, ab Werk aus; der Atlas öffnet sich bei der
  ersten Map. Das Spiel behält Tastatur
  und Maus; läge das Fenster über dem Spiel, kommt es nur in die Taskleiste.
  Selbst geschlossen bleibt es zu, bis man woanders gekämpft hat.

- **Spalte "Dust" in der Item-Liste** (Peter: "Wir könnten den Dustwert ja
  dann eigentlich auch für alle Items bestimmen"). Uniques und alle
  magischen und seltenen Items. Welche Mods auf dem Item sind, erschließt
  PoE-VIEW2 aus dessen Zeilen; passen mehrere Möglichkeiten, steht dort die
  Mitte und die mögliche Abweichung ("6234 ±2k"). Der Tooltip zeigt die Rechnung,
  abschaltbar unter Settings → Columns. Der Item-Verlauf hat sie auch.
  Ein verdorbenes Implicit zählt 50 % mehr, auch bei magischen und seltenen
  Items (bei Rog bestätigt: 5.393 für eine magische Butcher Axe).

- **Tier-Etiketten bei Hybrid-Mods richtig.** "+97 to Evasion Rating" hieß
  T7, obwohl es ein T1-Hybrid war: Verglichen wurde nur mit den einfachen
  Mods. Jetzt zählt, welche Mods hinter allen Zeilen zusammen stehen. Eine
  Zeile aus zwei Mods zeigt beide ("T3 (145–159) + T1 (34–38)"), "T?" heißt,
  dass mehrere Aufteilungen passen. Der Balken richtet sich danach.

- **Dust im Item-Feld** (Peter: "Aktuell wird der Wert nur beim Doppelklick
  angezeigt"). Er steht in der ersten Zeile neben dem Preis.

- **Genaue Mods aus dem Spiel** (Peter: "wenn ich mit STRG+ALT+C im Spiel
  ein Item kopiere, die echten Werte geholt werden"). Ist das Fenster eines
  magischen oder seltenen Items offen, übernimmt PoE-VIEW2 Name, Stufe und
  Spanne jedes Mods aus dem kopierten Text; aus "16162 ±2.2k" Dust wird
  17040 (von Rog bestätigt). Im Item-Feld stehen hinter jeder Zeile ihre
  Mods, etwa "+195 to maximum Life 157 T3 (145–159) + 38 T1 (34–38)", und
  das Mod-Album zählt die einzelnen Würfe statt ihrer Summe. Ab Werk aus
  (Settings → Item Window), auch im Fenster selbst
  abschaltbar. Gelesen wird einmal je Kopieren und nur, wenn das Spiel
  vorn ist.

- **Watchlist je Liga** (Peter: "In Ruthless will ich andere Währung
  beobachten als in einer Trade-League"). Jede Liga hat ihre eigene Liste
  beobachteter Stapelgrößen. Die bisherige gilt überall als Anfang; eine
  neue Liga beginnt mit der zuletzt geänderten, Ruthless und die übrigen
  getrennt.

- **Quality und Level 21 an den Gem-Balken** (Peter: "eine kleine Linie mit
  Balkenbreite in 'Quality'-Blau"). Blau unter dem Balken heißt mindestens
  20 % Quality, Lila 23 %, Lila darüber Level 21. Die Tabelle beim
  Überfahren nennt die Quality jedes Gems.

- **Seasons werden aufgehoben** (Peter: "Ja, Seasons aufheben"). Jeder
  Atlas-Punkt wird mit seiner Liga gespeichert und übersteht so das
  Kürzen der Client.txt und das Ende der Season; im Extra Atlas ist
  jede frühere Liga wählbar. Die Atlas-Spalte der Zonen-Tabelle liest
  dieselben Punkte.

- **Edge-Fenster: Links im selben Fenster öffnen** (Peter: "Ich würde
  gerne aber per Rechtsklick auch im selben Fenster öffnen"). Im
  Rechtsklick-Menü steht auf Links "Open link in this window", auf
  Bildern "View picture", auf markiertem Text und einem so geöffneten
  Bild "Back" (sonst hat Edge selbst eins). Dafür muss im Profil des Fensters einmal der Entwicklermodus an sein; die
  Schritte stehen in Settings → External Tools.

### Behoben

- **Handschuhe, Stiefel und Helme, die nur Ward haben,** (etwa Runic Sabatons)
  hatten keine Item-Klasse. Jetzt werden sie erkannt.

- **Nach „Log out“ waren Zonen, Atlas und Delve leer** (Peter: "Atlas und
  Delve funktionieren noch nicht im Offline-Modus"). Abmelden entfernt
  jetzt nur noch die Anmeldung; alles Geladene bleibt sichtbar, wie nach
  einem Neustart ohne Anmeldung. Meldet sich ein anderes Konto an, sieht es
  weiterhin nur seine eigenen Daten.

- **Leveling-Feld ohne Anmeldung** (Peter: "Solange keine Exp dastehen,
  sieht der Leveling-Bereich unfertig aus"). Level, Erfahrung und der
  Verlauf der letzten drei Stunden stehen jetzt sofort da, nicht erst nach
  dem ersten Abruf. Gibt es keinen Verlauf, sagt der Graph das.

- **Beobachtete Mengen ab 1.000 waren abgeschnitten** (Peter: "die Breite
  der Mengen-Spalte ist zu klein"). In der Liste neben dem Leveling-Feld
  stand "2 …" statt "2 779".

- **Passive tree und Mods merken sich ihr Fenster** (Peter: "Atlas, Delve
  und Passiv-Tree merken sich die Fensterwerte nicht"): Größe, Lage,
  Vollbild und den Trennbalken, auch wenn PoE-VIEW2 bei offenem Fenster
  beendet wird. Dasselbe tun die Extras Atlas und Delve.

- **XP-Verlauf ging verloren oder geriet ins falsche Konto.** War GGG beim
  Start nicht erreichbar, war er danach leer; wechselte man das Konto bei
  laufendem Programm, landeten die Charaktere des alten in der Datei des
  neuen.

- **Falsche Fachnummer in der Suche.** Die Spalte Position zählte in der
  liga-weiten Suche und unter "All Tabs" jede Sektion von Map- und
  Unique-Tab als eigenes Fach; aus #94 wurde #145. Jetzt steht dort
  überall der Platz in der Truhenleiste.

- **Edge-Fenster merkt sich Größe und Zustand getrennt** (Peter: "Die
  Größe sollte natürlich die nicht maximierte Größe sein und der Zustand
  unabhängig davon"). War es maximiert, ging es beim nächsten Mal so groß
  wie der Bildschirm auf, aber nicht maximiert, und die eigene Größe war
  verloren. Jetzt kommt es maximiert auf demselben Bildschirm wieder, und
  „Verkleinern“ führt zur eigenen Größe zurück.

- **Hinweis ohne Client.txt nannte den falschen Grund.** Zones, Lab,
  Delve und Client log sagten „the zone watcher is currently off“, auch
  wenn er an war und nur der Pfad nicht stimmte. Jetzt steht dort, dass
  unter dem eingestellten Pfad keine Client.txt liegt.

- **Beschädigte Dateien verhindern den Start nicht mehr** und werden nicht
  überschrieben: Der alte Stand bleibt als `<Name>.unreadable` daneben liegen
  (FALLSTRICKE #142).

### Verbessert

- **Gute Funde: eigene Ausrüstung meldet sich nicht mehr** (Peter: "wenn
  ich Gegenstände, die ich angezogen habe, ins Inventar lege, der
  Good-Find-Event kommt"). Was in dieser Sitzung getragen wurde, ist kein
  Fund mehr, und ein schon gemeldeter Fund meldet sich nicht erneut, wenn
  er aus der Truhe oder von der Werkbank zurückkommt.

- **/kills: Häkchen "Speedrun" auch im Blood Aqueduct** (Peter: "Ich level
  gerne Gems am Anfang im Blood-Aqueduct mit dem Controller … Momentan
  erscheint jetzt immer das Kills-Fenster"). Das Fenster kommt nur noch in
  der ersten Instanz, vorbelegt mit dem Häkchen; still bleibt es bis zur
  ersten anderen Kampfzone. Die Kills dazwischen verteilt das
  Zonen-Fenster gleichmäßig auf die Runden.

- **Leveling-Plan: "complete" sagt, ob der Baum das Ziel ist** (Peter, mit
  Level 91, fertigem Plan und rot-grünem Bild: "das passt doch nicht,
  oder?"). Der Plan zählt nur Punkte vom Klassenstart; wer genug hat, ist
  "fertig", auch wenn der echte Baum anders vergeben ist. Jetzt nennen
  Mini-Fenster, Statusleiste und Baum-Fenster am Ende, was den Baum noch
  vom Ziel trennt („your tree differs from the goal: 6 to take, 1 to
  refund (see Respec)“), oder „your tree matches the goal“. Gezählt wird
  wie im Respec-Reiter, nur der Hauptbaum. Im Mini-Fenster steht der Text
  oben unter dem Kopf statt mittig mit einer Lücke darüber.

### Geändert

- **GO bleibt, solange die Maus darauf steht** (Peter: "Sobald sich die Maus
  außerhalb des Buttons befindet, verschwindet dieser"). Bisher
  verschwand er schon nach drei Pixeln.

- **GO nimmt nur noch die linke Maustaste** (Peter: "in meinem Fall
  funktioniert das mit dem Map umschalten nicht, da das auf einer Maustaste
  liegt"). Jede andere geht ans Spiel weiter.

- **GO bleibt eingeschaltet** (Peter: "doch besser, sich den Zustand des
  Go-Häkchens zu merken"). Bisher galt das Häkchen nur bis zum Schließen,
  danach tat auch die Taste für Karten nichts. Ab Werk bleibt es aus.

- **Gong-Fenster und GO kommen sofort** (Peter: "dass ich die immer wieder
  vergesse und ich schon losrenne"). PoE-VIEW2 bemerkt einen Zonenwechsel
  jetzt nach einer Zehntelsekunde statt nach bis zu zwei Sekunden, meist
  noch im Ladebildschirm. GO folgt dort kurz der Maus.

- **Delve, Lab und Client log sind jetzt Downloads für sich**
  ([PoE-VIEW2-extras](https://github.com/peterm2024/PoE-VIEW2-extras/releases)),
  dazu neu Atlas und Kingsmarch. PoE-VIEW2 allein bleibt dadurch schlicht
  (Peter). Wer eins davon aus v0.35.0 behalten will, holt sich die Datei
  und legt sie in den Extras-Ordner; Daten und Einstellungen gelten weiter.
  Wer Delve oder Lab schon benutzt hat, findet im Extras-Menü einen Eintrag,
  der zur Download-Seite führt. Die XP in der Mine wird nur
  mitgeschrieben, solange das Extra Delve geladen ist. Was sich an Delve
  geändert hat, steht im
  [Changelog der Extras](https://github.com/peterm2024/PoE-VIEW2-extras/blob/main/CHANGELOG.md).

- **Alles Wiederherstellbare liegt im Unterordner `cache`** (Peter: "Gibt
  es sinnvolle Möglichkeiten die temporären Dateien vom PoE-VIEW-Ordner
  zu trennen?"). Item-Bilder, Mod-, Gem- und Unique-Daten, der aktuelle
  Passiv-Baum, Preise und das Edge-Profil der Nachschlage-Links lassen
  sich so gemeinsam löschen oder aus einer Sicherung auslassen. Beim
  ersten Start ziehen die vorhandenen Ordner einmal um. Mit dem
  Edge-Profil gehen beim Löschen auch dessen Anmeldungen und Add-ons.
  Ältere Passiv-Bäume bleiben außerhalb; vom aktuellen liegt dort jetzt
  sofort eine Kopie statt erst beim nächsten Baum.

## [0.35.0] - 2026-12-24

### Neu

- **Nachschlage-Vorlagen mit mehreren Platzhaltern** (Peter: "eine Art
  Expression, mit der ich universell jede Seitenabfrage nachbilden
  kann"). Neben `{slug}` gibt es `{name}`, `{unique}`, `{base}`,
  `{class}`, `{group}` und `{league}`, jeweils mit Schreibweise hinter
  einem Doppelpunkt (`_`, `-`, `+`, `lower`, `json`). Damit
  öffnet ein Eintrag zum Beispiel die eigene poe.ninja-Seite eines
  Uniques statt der Ergebnisliste. Fehlt einem Platzhalter der Wert
  (`{unique}` bei einem Rare), steht der Eintrag bei diesem Item nicht im
  Menü.

- **Schnellknöpfe für die eigenen Nachschlage-Seiten** (Peter: "Deren
  Seiten-Symbole könnten wir automatisch in die Menüleiste oben einfügen
  und als Quicklink zu deren Hauptseite benutzen"). Sobald eine Seite
  einmal per Rechtsklick geöffnet wurde, steht ihr Symbol rechts in der
  Leiste links neben der Uhr
  und öffnet ihre Startseite, im Edge-Fenster, wenn es eingeschaltet
  ist. Ein Knopf je Seite; das Symbol stammt aus der Ablage des eigenen
  Edge-Profils, ohne eigene Anfrage, sonst der Anfangsbuchstabe.
  Einträge ohne Platzhalter sind Favoriten (Peter: "Hab die Suche-Settings
  als Favoriten misbraucht ;)"): Knopf sofort, öffnet genau ihre Adresse,
  nicht im Rechtsklick-Menü.

- **Nachschlage-Links im eigenen Edge-Fenster** (Peter: "so eine Art
  Mini-Browser … um ohne viel außenrum Infos im Wiki oder poe.ninja
  anzuzeigen"). Unter Settings → External Tools einschaltbar, ab Werk
  aus; beim Einschalten wird geprüft, ob Edge da ist. Die Links im
  Rechtsklick-Menü öffnen dann ein Fenster ohne Adressleiste und Tabs
  neben PoE-VIEW2, 1202 px breit (von Peter ausprobiert). Es gibt nur ein Fenster: Ein
  neuer Link ersetzt die Seite, das Fenster bleibt, wo und wie groß man
  es zieht, auch beim nächsten Start, und geht mit PoE-VIEW2 zu. Eigenes
  Edge-Profil ohne Microsoft-Konto und Synchronisierung (Edge hatte es
  beim ersten Versuch von selbst angemeldet); Add-ons wie ein
  Werbeblocker lassen sich über „Set up add-ons…“ einmal selbst darin
  installieren. Die Seite bleibt unverändert.

- **Gute Funde nebeneinander über dem Spiel** (Peter: "Somit reicht ein
  kurzer Blick um zu wissen welche Items man sich im Inventar näher
  anschauen sollte"). Schlägt die Funde-Prüfung an, zeigt ein Fenster
  rechts neben der Lebenskugel und über den Flaschen die neuen Funde als
  Karten: Name, Grund, alle Mods mit Tier-Balken wie im Detailbereich,
  größer, die stärksten zuerst; was rechts der Kugel nicht mehr passt,
  nennt eine Zeile. Es nimmt dem Spiel nie den Fokus, geht per Klick oder
  beim nächsten Zonenwechsel zu und nur auf, wenn das Spiel läuft.
  Abschaltbar unter Settings → Zone Refresh.

- **GO >> für `/kills`** (Peter: "einen grünen Button 'Go' unter dem
  Mauscursor platzieren, welcher das kills an PoE sendet"). Mit dem Gong
  erscheint unter dem Mauszeiger ein schwarzer, hellgrün umrandeter
  Knopf "GO >>", so hoch wie der Delve-Ring; ein Klick schickt genau ein
  `/kills` ans Spiel. In Akt-Zonen nur, bis der Charakter die Kampagne
  beendet hat (Peter: erkennbar daran, "ob der Char jemals in den Karui
  Shores war"), außer im Blood Aqueduct; in Maps und allem anderen
  immer. Weg, sobald die Maus mehr als 3 Pixel wandert.
  Je Sitzung bewusst einzuschalten (im Gong-Fenster oder unter Settings →
  Zone Refresh), gespeichert wird es nie.

- **Client.txt-Viewer, das erste abschaltbare Extra** (Peter: "Ich wollte
  mir gerade die Ereignisse um einen bestimmten Zeitpunkt in einer Map
  anschauen"). Unter Extras → Client log steht die Client.txt als eine
  Tabelle, neueste Zeile oben: Zonen, Tode, Level-ups, /kills,
  Atlas-Punkte, Handel, Whisper, NPC-Sätze und Systemmeldungen, je in
  eigener Farbe. Kästchen blenden jede Art ein und aus (Technisches
  anfangs aus), die Suche springt zur Zeile, Enter zur nächsten älteren.
  Läuft live mit, ohne die Ansicht zu verschieben. Speichert nichts vom
  Inhalt. Neu dazu: Settings → Extras, ein Häkchen je Modul — aus heißt
  kein Menüeintrag und nichts läuft.

- **Welche Atlas-Karten fehlen noch?** (Peter: "Mich würden die Karten
  interessieren, welche noch fehlen.") Die Zonen-Tabelle hat eine Spalte
  "Atlas": `done` für jede Karte, in der ein Atlas-Punkt kam (steht in
  der Client.txt), sonst `open`. Karten des Atlas, die in der Liga nie
  betreten wurden, stehen als graue Zeilen dabei (Peter: "als
  dunkelgraue Zeilen bereits unter 'Map'"), schon mit ihrer Stufe
  (außer in Ruthless, das eigene Stufen hat), und der Zähler oben nennt
  den Stand, z. B. "atlas 64/100" — genau die Zahl des Atlas im Spiel.
  Filter `open` in der Spalte zeigt nur die fehlenden. Je Liga und nur
  für die laufende Season; die Kartenliste stammt von poedb.tw und steht
  fest im Programm.

- **Legacy-Uniques erkennen** (Peter: "Mir geht es in erster Linie
  darum, zu erkennen, ob ich irgendwo Legacy-Items habe, die ich
  aufheben sollte"). Das Suchwort `legacy` findet jedes Unique, das
  einer älteren Fassung entspricht als der heutigen. Der Detailbereich
  nennt die Fassung ("legacy, before 3.25.0") und hinter jeder alten
  Zeile den heutigen Wert ("legacy, now (60-80)") oder dass es sie nicht
  mehr gibt. Quelle sind die Unique-Daten von Path of Building, einmal
  je Woche von GitHub geladen; GGGs API kennt kein Legacy-Merkmal, und
  außerhalb der Wikis gibt es keine andere Liste. An Peters Bestand: von
  157 Uniques aus Covens keines, aus Standard und SSF-Standard gut 2.900.
  Einen Preis gibt es dafür nicht, poe.ninja unterscheidet die Fassungen
  nicht.

### Verbessert

- **Delve: der Hinweis "nicht aufgefüllt" auf einen Blick** (Peter: "nicht
  schnell erfassbar ... bring evtl etwas Farbe da rein"). Groß und rot
  „NOT RESTOCKED“, darunter Flares und Dynamit je in einer Zeile mit
  Symbol und Zahl, gefärbt wie die Vorratskacheln (voll grün, fehlt etwas
  gelb, unter der Hälfte rot), klein und grau „Click the node again to go
  anyway“, darunter das Gelesene mit grünem ✓ und rotem ✗.

- **Delve: wie voll der Vorrat sein muss, hängt von der Strecke ab**
  (Peter: "Bei kleinen Strecken ist es ja OK wenn ich 10/11 Flares habe,
  aber wenn ich was größeres laufen will, will ich die voll haben"). Nach
  der Länge der Fahrt dürfen fehlen: kurz zwei Flares und ein Dynamit,
  mittel je eins, lang nichts. Die Länge ist Kosten ÷ Grundpreis der Tiefe
  (Peter: "Wir müssen die Sulphitegrenze dynamisch in Abhängigkeit der
  Tiefe machen"); an seinen Knoten gemessen kommen nur 1,0×, 1,9× und 2,7×
  vor — die gestrichelte Linie vom Startpunkt zum Ziel. Fehlt etwas, wartet der
  Ring knapp eine Sekunde, bis die Kosten gelesen sind; nicht gelesene
  Kosten heißen voll. Der Hinweis nennt die Strecke („Long trip (2.7× the
  depth's base cost) — needs full supplies“).

- **Delve: das Bild entsteht beim Drücken der Ring-Taste, rechts neben dem
  Ring steht der Vorrat** (Peter: "Wir könnten den Sulphite Check
  ausführen, sobald ich den Hotkey drücke und rechts neben dem Ring das
  Ergebnis anzeigen ... Dadurch müssen wir nicht 1s nach dem ersten Klick
  warten"). Das eine Bild je Tastendruck kommt jetzt beim Drücken, der
  Klick nimmt keins mehr. Neben dem Ring steht 🔥 und 🧨 mit ✓ oder ✗
  (… solange die Kosten noch gelesen werden); reicht es nicht, ist der
  Ring schon vor dem Klick rot. Eingetragen wird erst mit dem Klick;
  Taste ohne Klick losgelassen heißt kein Knoten. Hat der Ring einen
  Doppelklick genommen, während er noch las, ist der Hinweis rot und sagt,
  was fehlt oder dass noch einmal geklickt werden muss.

- **Delve: Flares und Dynamit werden zuverlässiger gelesen** (Peter, mit
  einem vierten Dynamit-Platz: "eine Anzeige neben dem Ring gibt es nicht
  mehr für Dynamite"). Die Zahl stand am Rand des Ausschnitts, und die
  Windows-Erkennung lieferte für "4/4" fast nie etwas; an seinen 20
  aufgehobenen Bildern blieben ohne Rand auch viermal die Flares
  ungelesen. Mit Rand: 20 von 20. Fehlt doch eins, steht neben dem Ring
  ein "?", und das Bild wird zur Prüfung aufgehoben.

- **Gute Funde: das Item-Bild kommt nach** (Peter: "Hatten wir hier nicht
  mal ein Item-Bild drin?"). Das Fund-Fenster nahm nur schon geladene
  Bilder, und für frische Funde war fast nie eins geladen. Jetzt fordert
  es fehlende an und setzt sie ein, sobald sie da sind; das Fenster
  wandert dabei nach oben, nicht über die Flaschen.

- **XP/h in der Zonen-Tabelle öfter und verlässlicher** (Peter: "Warum
  fehlen eigentlich in der Tabelle XP/h-Werte?"). Ein kurzer Abstecher
  in eine andere Karte (zusammen unter 30 Sekunden) verdirbt die Messung
  nicht mehr — vorher blieb z. B. Carcass leer, weil fünf Sekunden
  Caldera im selben Abschnitt lagen. Und ein Wert erscheint erst, wenn
  mindestens die Hälfte der Zeit in der Karte gemessen ist: Caldera
  zeigte 3,2 M, gemessen waren nur die 60 Sekunden Einsammeln nach dem
  Boss. Der Tooltip nennt dann den gemessenen Anteil.

- **Prioritätenlisten landen in Dokumente\PoE-VIEW2.** "Save as…" schlug
  nur einen Dateinamen vor, und Windows öffnete im Arbeitsordner des
  Programms — bei Peter lag eine Liste so im Projektordner neben dem
  Code. Jetzt schlagen "Save as…" und "Load…" Dokumente\PoE-VIEW2 vor,
  danach den zuletzt benutzten Ordner.

- **Charakter und Truhe haben eigene Filter** (Peter: "Wenn ich kurz in
  die Truhe schalte und zurück, sind die Filter bisher immer gelöscht").
  Spaltenfilter und Typ-Kästchen gelten je Seite: Im Charakter
  `MainInventory` ohne Currency, Maps, Div. Cards und Gems, kurz in ein
  Fach und zurück — beide Seiten stehen wieder so da, wie man sie
  verlassen hat. Die liga-weite Suche zählt zur Truhe. Beide Seiten
  überdauern einen Neustart, jetzt auch die Typ-Kästchen (vorher standen
  sie nach jedem Start wieder auf "alle an").

## [0.34.0] - 2026-12-21

### Sicherheit

- **certifi und anyio aktualisiert.** Die erste Prüfung der Abhängigkeiten
  (Peter: "mindestens einmal täglich überprüfen") fand sechs bekannte
  Lücken. Die ernste: certifi 2026.6.17 in jeder bisherigen .exe vertraute
  einer Zertifizierungsstelle mit kompromittierten Schlüsseln — ein
  Angreifer in der Leitung hätte sich als GGG-Server ausgeben können.
  Jetzt certifi 2026.11.20, anyio 4.16.0, setuptools 84.2.1; dazu alle
  übrigen Pakete auf dem neuesten Stand (PySide6 6.12, httpx 0.29,
  PyInstaller 6.22).
- **Versionen festgeschrieben und täglich geprüft:** `requirements-lock.txt`
  hält fest, was in die .exe geht; GitHub prüft sie täglich mit pip-audit,
  Dependabot schlägt Updates vor, `tools/check_deps.py` prüft vor jedem
  Bauen. Statt des Gesamtpakets PySide6 (mit Chromium) nur noch
  PySide6-Essentials.

### Neu

- **Prioritätenlisten für Flaschen, Juwelen und Maps** (Peter). Flaschen:
  eine Liste für alle Arten; die Mod-Datenbank kennt dafür jetzt die
  Flaschen-Mods (vorher gar nicht, nebenbei haben Flaschen-Mods damit
  Tier-Balken). Juwelen: normale und Abyss, keine Cluster. Maps: eine
  reine Wunschliste aus Item Quantity, Item Rarity, Monster Pack Size und
  Atlas Drops. Die drei Kästen stehen im Character-Viewer in freien
  Feldern neben der Puppe.
- **"Elemental Resistance" und "Total Elemental Resistance"** als
  Einträge: der stärkste Resistenz-Mod gleich welchen Elements (Peter:
  per Harvest umwandelbar, nur im selben Tier) bzw. die Summe aller
  Element-Resistenzen.

### Verbessert

- **Delve: Die Zahlen im Knoten-Tooltip werden ein zweites Mal gelesen**,
  mit einem eigenen Ziffernvergleich statt der Windows-Texterkennung
  (Peters Idee: feste Stelle, feste Schrift, Schwarzweiß). Verglichen wird
  mit den Ziffern der Spielschrift Fontin (SmallCaps und Bold), aus denen
  `tools/make_digit_patterns.py` kleine Bitmuster erzeugt; die Schrift
  selbst kommt nicht ins Repo. Fehlt der Windows-Erkennung eine Zahl, gilt
  der Vergleich; widersprechen sich beide, gilt die Zahl als nicht
  gelesen. An Peters 9 Tooltip-Bildern: vorher 4 fehlende Tiefen und ein
  falsches Level (97 statt 77), jetzt eine fehlende Tiefe und nichts
  Falsches.

### Behoben

- **Juwelen-Mods fehlten in der Mod-Datenbank.** RePoE nennt die Domain
  gewöhnlicher Juwelen inzwischen "jewel" statt "misc"; die Datenbank
  kannte deshalb nur noch Abyss-Mods. Peters Cobalt Jewel ließ sich nicht
  in die Jewel-Liste nehmen, und die Tier-Balken an Juwelen hatten keine
  echte Leiter (FALLSTRICKE #121).

- **Kein `/kills`-Gong mehr in der Stadt beim Einloggen.** Startete
  PoE-VIEW2 in derselben Sekunde, in der das Spiel einen in eine Zone
  lud, kannte es die Zone nur dem Namen nach und hielt sie für eine
  Kampfzone (Peter: Gong in Karui Shores). Beim Start liest der
  Zonen-Beobachter jetzt die letzte Gebiets-Kennung vor seiner
  Startposition nach.

- **Delve: Ein falsch gelesenes Monsterlevel kostet nicht mehr die Tiefe.**
  Der Ring las "Depth: 74" viermal richtig, "Monster Level: 77" aber als
  97, 97, 77 und gar nicht. Die Prüfung, die eine verstümmelte Tiefe
  ("38" als "8") erkennen soll, hielt deshalb die Tiefe für falsch und
  strich sie. Passt eine der Level-Lesungen zur Tiefe, gilt jetzt die Tiefe.

## [0.33.0] - 2026-12-21

### Geändert

- **Mods, Zones, Lab und Delve stehen jetzt unter "🧰 Extras"** in der
  Werkzeugleiste statt als vier eigene Knöpfe. Sie sind zum Nachschlagen
  da bzw. nur für den, der Lab oder Delve läuft; die Leiste zeigt so
  zuerst, was über die API kommt. Die README stellt sie ebenso in einen
  eigenen Abschnitt "Extras" hinter die API-Funktionen.

### Behoben

- **Delve: Kein Bild mehr beim Heimweg.** Ein Ring-Klick auf "Visit: Mine
  Encampment" legte jedes Mal ein Bild von 5 MB als "nicht gelesen" ab,
  obwohl dort planmäßig kein Knoten steht. Bringt die Mini-Karte einen
  Klick auf einen Knoten nicht unter, bleibt dagegen jetzt das Bild liegen
  und das Log sagt, warum (Peters Lauf mit der v0.32.0-.exe: Die Karte
  zeigte den Standort noch bei Tiefe 72 statt 2).

## [0.32.0] - 2026-12-21

### Neu

- **Wo liegt das Item im Spiel?** Fährt die Maus über eine
  Zeile, zeigt ein Tooltip das Fach und ein kleines Bild seines Rasters mit
  dem Item darin (Mods und Prio behalten ihre eigenen Tooltips), bei
  Charakter-Items den Platz im Inventar, am Körper, im Flaschengürtel oder
  im Passiv-Baum. Rechtsklick → *Copy search text for
  the game (Ctrl+F)* legt einen Suchtext in die Zwischenablage, der mit
  der Truhensuche des Spiels genau dieses Item trifft; die Statuszeile
  nennt dazu das Fach. Ein Fach im Spiel öffnen kann kein fremdes
  Programm, das bleibt ein Klick (Peters Idee).
- **Suche nur in der Auswahl:** Das Häkchen "Selection only" neben dem
  Suchfeld begrenzt die Suche auf das gewählte Fach, den Ordner, mehrere
  Fächer oder den Charakter. Der Suchtext bleibt beim Wechsel der Auswahl
  stehen (Peters Idee).
- **Typ-Filter für Maps:** ein neuntes Kästchen (grau) neben dem
  Liga-Feld. Maps jeder Seltenheit laufen nur noch darunter, "nur Rare"
  zeigt damit Ausrüstung statt der Map-Truhe. Logbooks und Fragmente
  zählen nicht als Map (Peters Wunsch).
- **Zonen-Tabelle: Spalte "XP %"** neben dem Monsterlevel. Sie zeigt,
  wie viel Prozent der Erfahrung der Charakter dort mit seinem jetzigen
  Level bekommt, zugeklappt für die beste Stufe der Zone (Peters Wunsch).

- **Wickerman (Covens):** Die vier eingesetzten Teile stehen in der
  Item-Liste des Charakters, mit "Wickerman: Head" usw. als Platz — samt
  Suche, Details und Hervorhebung beim Wechsel.
- **Preis je Stück:** Tooltip und Item-Feld nennen bei Items mit Preis den
  Einzelpreis und die Summe des Stapels, z. B. "Price: 3.21c each × 48 =
  154c", ab einem Divine zusätzlich in Chaos: "2.1div (500c)" (Peters
  Idee).

- **Delve-Fenster (⛏ Delve in der Werkzeugleiste):** die Rohdaten jedes
  Ausflugs in die Mine — geladene Abschnitte, Monsterlevel, Dauer, Tode,
  Händler, `/kills` und XP —, auch rückwirkend aus der Client.txt. Sulphite
  und Tiefe verrät das Spiel keinem Programm; wer sie zweimal je Ausflug
  einträgt, bekommt XP pro Sulphite. Dazu ein Graph (XP/h, XP pro Sulphite,
  Abschnitte pro Stunde, Minuten je Abschnitt, Tiefe pro Stunde) und
  CSV-Export (Peters Idee).
- **Delve: Sulphite, Tiefe und Knotenkosten vom Bildschirm lesen**, per
  Knopf oder im Spiel: `^` halten zeigt einen Ring um den Mauszeiger, der
  erste Klick liest, der zweite startet die Delve (Peters Idee). Ein Druck
  ist ein Bild, so erlaubt es GGG. Auch in der .exe, vorerst als
  "experimental": erprobt nur bei 2560×1440 mit englischem Client
  (ARCHITEKTUR §4.73).
- **Delve: Kills, Minuten und XP je Knoten.** Ein Knoten reicht von einem
  Klick auf den Ring zum nächsten. Mit "Also send /kills" schickt der Klick
  auch einmal `/kills` (ab Werk aus), die Erinnerung daran bleibt in der
  Mine dann still; die XP werden dann nach Kills auf die
  Knoten verteilt statt nach Zeit (Peters Ideen).
- **Delve: die beste Tiefe.** Ein Graph zeigt die Tiefe jedes Knotens mit
  dem Bereich, der sich für den eigenen Level am meisten lohnt, ein zweiter
  die XP pro Stunde je Tiefe aus den eigenen Knoten (Peters Ideen).
- **Delve: Azurite, Flares und Dynamit** liest der Ring mit. Ist der Vorrat
  nicht aufgefüllt, wird er rot und hält den zweiten Klick auf.
  Das Fenster zeigt oben den zuletzt gelesenen Stand (Peters Ideen).
- **Delve: eine Mini-Karte der eigenen Mine** am rechten Rand des Fensters,
  mit Tiefe und Monsterlevel. Je grüner der Grund, desto mehr XP verspricht
  die Tiefe für den eigenen Level. Jeder Klick auf den Ring liest die
  gegangenen Wege mit und setzt sie maßstabsgetreu an, je Liga eine Karte
  (Peters Idee).
- **Delve: Tabelle und Graph-Tooltips nennen Knoten, Tiefe und Boss.** Nicht
  vollständig gelesene Bilder bleiben für die Fehlersuche im Log-Ordner
  (die letzten 20, nie verschickt). Ein Tooltip, von dessen grauer Schrift
  Windows nur "D" und "C" erkennt, wird trotzdem gelesen, und bei besuchten
  Knoten steht "already visited" statt einer Fehlermeldung. Behoben: Sulphite
  kam manchmal mit einer Ziffer zu viel an (567 statt 56), zweistellige
  Werte wie 99 manchmal gar nicht.

### Geändert

- **Delve-Fenster: Symbole und Eingabe hinter einem Knopf.** Vor dem Namen
  eines Knotens steht, was der Name verrät: ♛ Stadtboss (gold), ⚔ Boss
  (rot), ◆ Azurite (blau), ✦ Fossilien (orange); der Tooltip nennt den Boss, der Spaltenkopf erklärt die
  Zeichen. Sulphite und Tiefe von Hand gibt es jetzt über "Add reading…" in
  einem kleinen Fenster statt oben im Kopf, seit der Ring beides liest,
  braucht man sie selten (Peters Wünsche).
- **Delve: Ring-Taste frei wählbar** über "Choose a key…", auch mit Ctrl,
  Shift oder Alt; die feste Liste der F-Tasten entfällt. Das "?" daneben
  erklärt den Ablauf Schritt für Schritt. Im Tiefen-Graphen werden die
  Balken umso grüner, je mehr XP die Tiefe damals versprach, und die Achse
  beginnt knapp unter dem flachsten Knoten. Das Level eines Knotens kommt
  aus den Levelaufstiegen der Client.txt; ist es unbekannt, steht kein
  geratenes Band mehr daneben (Peters Wünsche).
- **Delve-Fenster nur für die laufende Liga:** Jede Liga hat ihre eigene
  Mine, bisher standen alle Ausflüge seit April zusammen. Neue Spalte
  *Azurite* mit dem, was ein Knoten gebracht hat. XP-Einträge merken sich
  ab jetzt den Charakter (Peters Wünsche).
- **Delve-Fenster: Kacheln statt Textzeilen** oben: Zeit in der Mine, XP/h,
  Sulphite, Tode und beste Tiefe, rechts der zuletzt gelesene Vorrat.
  Fehlen Flares oder Dynamit, wird die Zahl gelb, unter der Hälfte rot
  (Peters Wunsch).
- **Delve-Fenster: eine Zeile je Knoten** mit Tiefe, Level, Dauer, Kills,
  XP, XP/h und Sulphite; der Knoten, in dem man steckt, steht als
  "running" da. Die bisherigen Rohdaten zeigt das Häkchen "All events".
  Der Graph der Tiefen zeigt zu jedem Knoten den besten Bereich seines
  damaligen Levels, nicht den heutigen (Peters Wünsche).
- **Levelaufstieg sofort:** Delve-Fenster, Zonen-Tabelle und die Zone in der
  Werkzeugleiste rechnen ab der Meldung in der Client.txt mit dem neuen
  Level, nicht erst nach dem nächsten Abruf (Peters Wunsch).
- **Balken vor den Mods sind nie mehr ganz leer.** Der schlechteste Roll
  behält einen Strich links, bei Werten der Prioritätenliste in deren Farbe.
  Feste Stufen wie +2/+3/+4 zu Gem-Leveln füllen den Balken stufenweise;
  +2 sah bisher aus wie nicht vorhanden (Peters Meldung).
- **XP-Graph: ein Tod in einer Map ist jetzt zu sehen.** Der Balken zeigt
  grün, was verdient wurde, und rot darunter, was der Tod gekostet hat
  (10 % der Stufe). Vorher stand dort nur die Differenz, und fünf gute
  Minuten mit einem Tod am Ende ergaben einen Strich. "gross" rechnet den
  Verlust ebenfalls heraus (Peters Meldung).
- **Zonen-Tabelle: ein Tooltip für die ganze Zeile.** Level, XP, Monster und
  Zeit stehen zusammen darin, egal über welcher Spalte die Maus ruht. Bisher
  hatten vier Spalten je einen eigenen und die übrigen keinen (Peters Wunsch).

### Behoben

- **Die Suche findet Items nach ihrem Zustand:** `corrupted`,
  `unidentified`, `mirrored`, `split`, `fractured` und Einflüsse wie
  `shaper` — wie im Spiel. Bisher fehlten diese Zeilen im Suchtext.
- **Suche verlassen:** Leeren des Suchfelds führt jetzt auch zu dem
  Charakter zurück, der vorher zu sehen war. In sehr großen Ligen blieb
  die Trefferliste leer, wenn mitten in der Suche eine frische
  Fächerliste eintraf.
- **Tooltips im Hauptfenster und im Zonen-Fenster erscheinen auch, während
  das Spiel den Fokus hat.** Bisher zeigte Qt sie nur im aktiven Fenster —
  neben dem Spiel also praktisch nie (FALLSTRICKE #117).
- **Das offene Zonen-Fenster folgt dem Charakterlevel.** XP/h und die Tönung
  rechneten nach einem Aufstieg mit dem Level vom Öffnen weiter.

## [0.31.0] - 2026-12-19

### Neu

- **Name der Prioritätenliste:** Die Priorities-Seite zeigt, aus welcher
  Datei die Listen stammen, mit einem * nach einer Änderung. So lassen
  sich eigene Vorlagen als Dateien anlegen und wechseln; gefragt wird beim
  Laden nur noch, wenn Änderungen verloren gingen (Peters Idee).

- **Trennzeichen für eigene Nachschlageseiten:** In den Settings unter
  „External Tools“ lässt sich je Seite wählen, wie sie Namen schreibt:
  `Jeweller's_Orb` (Wikis), `jewellers-orb` (z. B. poe.ninja) oder
  `Jeweller's+Orb` (Suchen). Bestehende Einträge behalten den Unterstrich
  (Peters Wunsch).

- **Man sieht, was gerade angezeigt wird:** Der Charakter oder das
  Truhenfach, dessen Items rechts stehen, ist kräftig blau markiert, mit
  einem Balken am linken Rand — immer nur in einer der beiden Listen.
  Vorher blieb der Charakter genauso markiert, wenn längst ein Fach offen
  war. Die Statuszeile nennt, was der Refresh-Modus „Single“ oder „Auto“
  aktuell hält (von Peter bemerkt).

- **Zonen-Tabelle zeigt aktive Filter an:** Solange ein Spaltenfilter
  greift, steht darüber dieselbe auffällige Leiste wie über der
  Item-Liste, mit „Clear filters“ (Peters Wunsch; ein gemerkter Filter war
  leicht zu übersehen).

- **/kills bei Lab- und Delve-Speedruns:** In der Aspirants' Plaza und in
  der Basis des Azurite Mine erinnert das Fenster einmal, mit einem
  Häkchen „Speedrun“ (vorbelegt, gemerkt bis zum Programmende). Ist es
  gesetzt, bleibt es in den Kammern bzw. Knoten still; erst die erste
  Zone danach gongt wieder. Die Kills dazwischen verteilt die
  Zonen-Tabelle auf die Lab-Runs (eigene Zeile „Labyrinth runs“, je
  Lab-Stufe getrennt) bzw. gleichmäßig auf die Delve-Knoten (Zeile der
  jeweiligen Tiefe). Ein Tod im Lab zählt als
  eigener Run. Der CSV-Export hat zwei neue Spalten „Runs counted“ und
  „Kills per run“ (Peters Idee).

- **Labyrinth-Bestenliste:** Fällt Izaro, zeigt ein Fenster oben links
  über dem Spiel die Zeit des Runs, die letzten 10 Runs (nach Zeit
  sortiert) und die drei schnellsten
  dieser Lab-Stufe, dazu groß die Uhrzeit. Ein Run zählt vom Verlassen der
  Aspirants' Plaza bis zu Izaros Tod. Gelesen aus der Client.txt, also mit
  allen früheren Runs, und gespeichert, falls die Datei geleert wird. Der
  Knopf „🏆 Lab“ öffnet die Liste jederzeit. Auf Wunsch läuft während des
  Runs eine Stoppuhr am linken Bildschirmrand (Settings > Zone Refresh;
  Peters Idee).

- **Kammer-Zeiten im Labyrinth:** Beim Wechsel in die nächste Kammer
  blendet oben links für sechs Sekunden die Zeit der eben verlassenen ein,
  gegen die eigene Bestzeit in genau dieser Kammer („best 0:27 · +0:02“,
  gold bei neuer Bestzeit) und mit dem Platz unter allen Durchgängen.
  Verglichen wird je Kammer-Kennung, denn gleichnamige Kammern („Estate
  Path“) sind verschiedene Grundrisse; der im Spiel unsichtbare Zusatz
  steht deshalb dabei („Sepulchre Halls (bottleneck 2)“). Eine falsche
  Tür (hinein und gleich zurück) ist keine Kammer-Zeit, die Kammer davor
  zählt mit allen Besuchen. Abschaltbar unter Settings > Zone Refresh
  (Peters Idee).

- **Rote Leiste, wenn GGG nicht erreichbar ist:** Über der Item-Liste
  steht, seit wann GGG nicht antwortet und von wann die angezeigten Daten
  sind. Nach der Rückkehr bleibt sie bis zum nächsten Abruf stehen, weil
  der erste danach noch einen alten Stand tragen kann (Peters Wunsch,
  nach einem Ausfall mit fehlenden Items).

- **Offline-Phasen im XP-Graphen:** Ein orangefarbener Streifen unter der
  Zeitachse zeigt, wann GGG nicht erreichbar war, mit Uhrzeit und Dauer
  im Tooltip. Damit ist auch im Nachhinein zu sehen, warum ein Balken
  breiter ist oder Daten fehlen. Die Phasen überstehen einen Neustart.
  Orange wie „Offline“ in der Statuszeile, nicht Rot: Rot heißt im
  Graphen Erfahrungsverlust und Tod (Peters Idee und Farbwahl).

### Behoben

- **XP-Spitzen nach einem GGG-Ausfall:** Lieferte GGG nach Serverfehlern
  zuerst einen veralteten Stand, fiel der Zuwachs danach auf wenige
  Sekunden (bei Peter 1,99 Mrd. XP/h). Abschnitte rund um einen Ausfall
  werden jetzt zu einem zusammengelegt.

- **Nach einem GGG-Fehler stand die Aktualisierung still:** Scheiterte ein
  Hintergrund-Abruf an einem Serverfehler, kam keiner mehr nach, bis ein
  Zonenwechsel oder ein Klick etwas holte. Bei Peter blieb das Programm
  so sechs Minuten auf "Offline", obwohl GGG längst zurück war. Jetzt
  geht es nach einem Takt weiter.

- **Mehrere Fächer ausgewählt:** War vorher ein Charakter offen, sprang
  die Tabelle beim nächsten Aktualisieren zu ihm zurück.

- **Programmstart in der Aspirants' Plaza:** Es gab dort keinen Gong und
  kein Häkchen „Speedrun“. Der erste Gong kam erst in der ersten Kammer,
  und eine Ablesung dort ließ den Run in „Labyrinth runs“ fehlen.

- **Lab-Run mit nur einer Kammer** (Tod in der ersten Kammer, dann
  raus): Die Kills landeten bei der Kammer statt als Run in
  „Labyrinth runs“. Ablesungen je Kammer ohne Speedrun-Häkchen zählen
  weiterhin für die Kammer.

- **`crash.log` meldete Abstürze, die es nicht gab:** Fast jeder Start
  hinterließ eine „Windows fatal exception“, obwohl das Programm normal
  weiterlief (eine Windows-Meldung, die Windows selbst abfängt). Jetzt
  steht dort nur noch eine Sitzung, die nicht sauber endete.

### Geändert

- **Priorities-Seite:** „Import…“ und „Export…“ heißen jetzt „Load…“ und
  „Save as…“.
- **Rechtsklick auf ein Item:** „Open in <Name>“ statt des deutschen
  „<Name> öffnen“.
- **Hilfe:** neue Kapitel „Characters“ (Rechtsklick-Menü, Paperdoll,
  Charakterbogen) und „Passive tree“ (das Baum-Fenster fehlte bisher
  ganz); die Mod-Sammlung hat ein eigenes Kapitel statt eines
  Listenpunkts im XP-Graphen. Update-Hinweis und `crash.log` sind
  erklärt.
- **README:** Die Liste der Server, die PoE-VIEW2 anspricht, war
  unvollständig. Es fehlten `www.pathofexile.com` (Anmeldung),
  `raw.githubusercontent.com` (Baumdaten) sowie `pobb.in` und
  `pastebin.com` (nur beim Einfügen eines Build-Links).

## [0.30.0] - 2026-12-16

### Neu

- **Prioritätenlisten je Ausrüstungsplatz:** Der
  Character-Viewer hat einen zweiten Reiter „Priorities“ mit einer Liste
  je Platz, das Wichtigste oben, mit Zielwerten („≥ 70 Life“, „≥ T3
  Life“) — nach Peters Skizze. Ziehen sortiert, Doppelklick ändert;
  Export und Import je Charakter. Hat ein Platz eine Liste, gilt sie für
  gute Funde und Vergleich; ohne Liste leitet das Programm weiter aus dem
  Charakter ab, was zählt. „Fill from build guide…“ füllt die Listen aus
  einem pobb.in-Link, mit den Werten des Guides als Zielen.
- **Mods per Rechtsklick auf die Liste:** Rechtsklick auf eine Mod-Zeile
  im Item-Feld, im Character-Viewer oder in der Doppelklick-Ansicht →
  „Add Life to Ring priorities…“ (Peters Idee).
- **Spalte „Prio“ in der Item-Tabelle:** ein Farbfeld je Teil — Grün 2
  erfüllte Prioritäten, Blau 3, Weiß 4 und mehr, kräftiger je besser die
  Werte. Sortierbar, filterbar („>=3“), der Tooltip nennt, was fehlt. Im
  Item-Feld tragen die Balken der gewünschten Mods dieselbe Farbe, der
  Rest ist grau (Peters Ideen; an seinen Old-Fächern geprüft: 288
  richtig, 26 ähnlich, 1 falsch).
- **Vergleich mit dem angelegten Teil:** Neben dem Item-Namen im
  Item-Feld steht für Magic- und Rare-Teile, ob sie ein Upgrade wären —
  „★ Upgrade +19% vs equipped Eternal Burgonet · Life +28, Fire
  Resistance +41 … · Int −11“, der Tooltip rechnet beide Teile Mod für
  Mod vor. Verglichen wird mit dem angezeigten Charakter, sonst dem
  angepinnten (nur in seiner Liga); bei zwei Ringen mit dem schwächeren.
  Gemessen wird an der Prioritätenliste des Platzes; Crafts und
  Implicits zählen mit, Attribute stehen nur als Differenz da. Links zählen nicht, Uniques
  werden nicht verglichen und sind auch kein Gegner (Peters Idee und
  Vorgaben).

### Entfernt

- **Das Fenster „Good-find wishes…“ aus v0.29.0:** ersetzt durch die
  Priorities-Seite, die je Platz statt für alle Teile gleich gilt
  (Peters Vorschlag). Dort gespeicherte Listen werden nicht mehr benutzt,
  die Datei `find-wishes-<Konto>.json` bleibt liegen.

### Behoben

- **Interne Schlüssel in Mod-Zeilen:** Seit Covens stand dort z. B.
  „+21% to [PlayerItemRarity|Item Rarity]“ oder „[Blind]“; jetzt „+21% to
  Item Rarity“. Das Mod-Album führte solche Mods teils doppelt und legt
  sie beim ersten Start zusammen (der alte Stand bleibt als Kopie liegen).
- **Angepinnter Filter verschwand beim Klick auf den Charakter:** Ein
  Filter auf „Tab“ (z. B. MainInventory) bleibt jetzt, solange man von
  Charakter zu Charakter geht; nur von der Truhe kommend fällt er weg
  (von Peter gemeldet).
- **14 Rüstungsbasen in der falschen Kategorie:** Iron Hat, Leather Cap,
  Battered/Fencer/Knight/Runic/Secutor Helm und Runic Crest galten als
  Body Armour, ebenso die Stiefel Basemetal/Brimstone/Darksteel Treads,
  Runic Sabatons und Runic Sollerets und die Handschuhe Runic Gages.
  Ihre Mods wurden an der Tier-Leiter der Brustrüstungen gemessen — im
  Item-Detail, im Mod-Album und bei den guten Funden. Das Mod-Album bucht
  ihre Belege beim ersten Start einmal um, soweit die Items noch im Cache
  sind (bei Peter 137); verkaufte bleiben, wo sie waren.

## [0.29.0] - 2026-12-13

### Neu

- **Startfenster:** Während des Starts zeigt ein kleines Fenster, was
  gerade geladen wird („Loading saved data…“, „Building window…“,
  „Step 2 of 5“), mit einem Balken aus zehn Abschnitten: Beim Laden der
  Daten und beim Start der Zonen-Beobachtung füllt er sich nach echtem
  Fortschritt, bei den kurzen Schritten steht er gleich voll. Der Start
  dauert mit großem Cache gut sechs Sekunden, vorher war in dieser Zeit
  nichts zu sehen (Peters Wunsch). Die Dauer jedes Schritts steht im Log.
- **Charakter anpinnen:** Rechtsklick auf einen Charakter → „Pin for
  leveling panel“. Das Leveling-Feld zeigt dann diesen Charakter, auch
  wenn ein Fach oder ein anderer Charakter ausgewählt ist, und das
  Programm fragt ihn bei jedem Zonenwechsel ab — Rate und Graph laufen
  weiter. 📌 in der Liste und im Feld, Klick darauf löst die Fixierung;
  sie übersteht einen Neustart (Peters Idee). Die Watchlist zählt dann
  in der Liga des angepinnten Charakters; weicht sie von der oben
  gewählten ab, steht ihr Name darüber. Nebenbei zeigt das Feld die
  Erfahrung jetzt gleich nach dem Abruf statt erst beim nächsten.
- **Gute Funde:** Kommt ein identifiziertes Magic- oder Rare-Item ins
  Inventar, das für das Charakter-Level etwas taugt, färbt sich seine
  Zeile magenta und die Statusleiste meldet „★ Good find“. Gezählt werden
  die Werte, die der Charakter will (siehe Wunschliste) — gemessen am
  besten Tier, das bei diesem Item- bzw. Charakter-Level möglich war —
  sowie Links. Bei einem besonders guten Fund (drei Top-Rolls wichtiger
  Werte, frühe 4-Links, 5-/6-Links) spielt ein tiefer Orgelbass (Peters
  Wunsch).
- **Wunschliste für gute Funde:** Rechtsklick auf einen Charakter →
  „Good-find wishes…“. Je Wert (Life, jede Resistenz einzeln, Spell
  Damage, …) Ignore/Nice/Important, dazu erlaubte Verteidigungs- und
  Waffenarten und bis zu welchem Level 3- und 4-Links zählen. Ohne
  eigene Liste entscheidet die Ausrüstung des Charakters. „Fill from
  build guide…“ liest einen pobb.in-Link oder PoB-Code und nimmt das
  Ausrüstungs-Set des Guides für das aktuelle Level (Peters Wunsch nach
  dem ersten Abend: „sinnvoll ist das noch nicht wirklich“ — ein
  ES-Circlet schlug bei seinem Armour-Chieftain an, jeder 4-Link bis
  Level 60). Ohne eigene Liste zählen 3-Links bis Level 20, 4-Links bis
  30 (Peter: "Die Sockel zählen nur am Anfang"); ein Fund braucht zwei
  gute Rolls, davon einer wichtig. Ein Rüstungsteil zählt, wenn es
  mindestens eine gewünschte Verteidigungsart hat — Armour/Evasion also
  auch bei einer Armour-Liste.
- **Stufe unidentifizierter Drops in der Liste:** Ein gestufter Drop
  (Covens of Umbra) trägt die Stufe jetzt am Namen, „Karui Sceptre (T2)“
  — vorher stand sie nur im Detailfeld. Der Spaltenfilter „T2“ findet
  sie. Beim Identifizieren verschwindet die Stufe im Spiel und damit
  auch hier.

### Behoben

- **Tier-Stufen für Regeneration und „reduced“-Mods:** „Regenerate 1.8
  Life per second“ fand keine Stufe, weil die Mod-Datenbank die Werte aus
  den Spieldaten nicht in Anzeige-Einheiten umrechnete (Life pro Minute
  statt pro Sekunde, „reduced“ negativ, Millisekunden statt Sekunden).
  Betraf die Tier-Balken im Item-Detail, das Mod-Album und die guten
  Funde (Peters Hinweis an Handschuhen mit Life-Regeneration).
- **Keine /kills-Erinnerung mehr im Monastery of the Keepers:** Das
  Monastery zählt jetzt als Ruhezone wie Hideout und Stadt — keine
  Erinnerung, keine Zeit im Nenner der XP-Rate, in der Zonen-Tabelle
  unter „Rest“ (Peters Hinweis).
- **Währungspreise wieder richtig, Scroll of Wisdom nicht mehr 2,6 div:**
  Die ältere Währungs-Abfrage bei poe.ninja war für Covens verwaist
  (Scroll of Wisdom 10,1 c aus 13 Angeboten, Divine 160 c). Währungen
  kommen jetzt aus der Exchange-Abfrage mit dem echten Handel (Wisdom
  0,025 c, Divine 248 c); die alte bleibt Rückfall für Namen, die dort
  fehlen. Der Divine-Kurs ändert sich damit mit, alle Divine-Angaben
  rechnen neu (Peters Hinweis).

## [0.28.0] - 2026-12-12

### Neu

- **Item-Detail:** Gecraftete, fractured und andere besonders markierte
  Mods tragen wieder ihr Merkmal hinter der Zeile, eingefärbt wie im
  Spiel — GGG liefert die Merkmale seit 3.29.0 anders, das Programm
  hatte sie seitdem verloren (wirkt bei einem Fach nach dem nächsten
  Laden). Unidentifizierte Items zeigen ihre Stufe („Tier 3“), doppelt
  korrumpierte „Double corrupted“ (beides neu in Covens of Umbra).
- **Tipp in README und Hilfe:** Nach dem Identifizieren in der Stadt eine
  neue Instanz betreten — der Zonenwechsel veröffentlicht die Items, und
  PoE-VIEW2 zeigt sie sofort (Peters Beobachtung).
- **Absturz-Spuren:** Ungefangene Fehler stehen jetzt mit Traceback im Log,
  ein harter Absturz hinterlässt den Programmstand in `logs/crash.log`,
  und Start und Ende stehen im Log — vorher verschwand die .exe bei einem
  Absturz spurlos.
- **Hinweisleiste für Spaltenfilter:** Solange in der Item-Liste ein
  Spaltenfilter greift, steht darüber eine Leiste mit den Filtern, der
  Zahl der sichtbaren Items und einem Knopf „Clear filters“. Nach einem
  Neustart sagt sie dazu, dass die Filter aus der letzten Sitzung stammen —
  vorher konnten gemerkte Filter Items ausblenden, ohne dass es auffiel
  (Peters Wunsch).
- **Gem-Tooltip erklärt die Gelbtöne:** Unter der Gem-Tabelle stehen drei
  gedämpfte Zeilen: gelbe Linie = Fortschritt zur nächsten Stufe,
  gelb schattiert = Gewinn seit dem Programmstart, gelbe Kappe = bereit
  zum Aufstufen. Anlass: der „Gelbstich“ nach einem langen Abend (Peter).
- **/kills-Erinnerung mit „Skip“:** Das Fenster sagt, wann es von selbst
  verschwindet (nach 30 s, beim späten Start nach 3 s), und hat einen
  Knopf **Skip** — für einen kurzen Besuch oder eine aus Versehen
  betretene Map (Peters Wunsch). Der Klick nimmt dem Spiel den Fokus
  nicht.
- **Was die nächste Gem-Stufe bringt:** Im Gem-Tooltip steht unter der
  Tabelle für das Gem unter der Maus, was sich mit der nächsten Stufe
  ändert — Schaden, Manakosten, Cooldown, die übrigen Werte und die
  Anforderung („Frostblink 2 → 3: Mana cost 13 (+1), Deals 16–24
  (+4–7) Cold Damage, Requires level 9, Int 27“) — die Änderung in
  Klammern hinter dem neuen Wert, dezent blau. Steht ein Gem bereit,
  aber das Charakter-Level reicht nicht, sagt es das. Daten von RePoE,
  einmal pro Woche geladen (Peters Wunsch).

### Behoben

- **Minimierte Fenster wiederfinden:** Passive tree, Zones und Mod
  Collection haben jetzt einen eigenen Knopf in der Taskleiste und
  erscheinen in Alt+Tab. Minimiert waren sie vorher nicht mehr zu
  erreichen (Peters Meldung).
- **Filterfelder auf den Spaltennamen:** Nach einem Abruf lagen die
  Filterfelder der Item-Liste manchmal über den Spaltennamen statt
  darunter, bis sich eine Spaltenbreite änderte.
- **Absturz beim Klick auf einen Filter-Vorschlag:** Ein Klick in die
  Vorschlagsliste eines Filterfelds im Spaltenkopf (Item-Liste,
  Zonen-Tabelle) konnte das Programm ohne Meldung beenden — seit v0.21.0.
  Gefunden über die neuen Absturz-Spuren und den Windows-Absturz-Dump.

## [0.27.0] - 2026-11-15

### Neu

- **Ältere Passiv-Bäume bleiben ansehbar:** Bringt GGG einen neuen Baum
  (etwa zu Covens of Umbra), bleiben Verlauf und Konfigurationen vom
  alten Baum auf diesem zu sehen — schreibgeschützt und in der Liste mit
  „· 3.29.1“ gekennzeichnet. Bearbeiten, Planer-Link, Leveling-Plan und
  Vergleiche mit dem neuen Baum gibt es für sie nicht.
- **Neuer Baum sofort:** Trägt ein Charakter Knoten, die der gespeicherte
  Baum nicht kennt, lädt das Programm die Baumdaten gleich neu statt
  nach bis zu einer Woche.
- **Preise für Covens of Umbra:** Threads (Ersatz der Scarabs),
  Astrolabes und Runegrafts haben jetzt Preise von poe.ninja. Die
  leeren Kategorien Scarab und Helmet Enchant werden nicht mehr
  abgefragt.

## [0.26.0] - 2026-10-09

### Neu

- **Die Aszendenzen im Baum-Bild:** alle 21 der Klassen als Inseln
  außen vor dem Bereich ihrer Klasse, mit Tooltips und Suche. Die
  eigene ist golden umrandet und zeigt die vergebenen Knoten und beim
  Umbau grün und rot wie der Hauptbaum. Planen lassen sie sich (noch)
  nicht.
- **Bäume aus Path-of-Building-Builds importieren:** „Import…“ nimmt
  jetzt auch einen PoB-Code oder einen pobb.in-/pastebin-Link. Hat der
  Build mehrere Bäume (Pohx' Guide: neun Levelabschnitte und ein
  Info-Baum), wählt man sie per Häkchen aus; jeder wird eine
  Konfiguration mit dem Titel aus PoB.
- **Baum-Fenster: Rechtsklick-Menü und Tastenkürzel** — Ctrl+S
  speichern, Ctrl+Z Undo, F2 umbenennen, Entf löschen, Ctrl+D
  duplizieren (auch einen Stand aus dem Verlauf), Ctrl+I importieren,
  Ctrl+V in der Liste importiert aus der Zwischenablage, Ctrl+L/Ctrl+O
  Link/Planer, Ctrl+F Suche, Ctrl+1–4 Reiter, Doppelklick zum Bild.
  Steht im Import-Feld schon, was in der Zwischenablage liegt.
  Ein Rechtsklick wählt nicht aus: Das Menü wirkt auf den Eintrag
  unter der Maus, das Bild rechts bleibt.
- **Mehrere Konfigurationen auf einmal löschen** (Strg-/Umschalt-Klick,
  dann Entf), etwa die Bäume eines importierten Builds.
- **Zwei Bäume vergleichen:** „Compare with:“ über den Reitern — etwa
  „Lvl 81-90“ gegen „Lvl 61-80“ statt gegen den aktuellen Baum, mit
  Respec-Liste, Goldpreis, Grün/Rot im Bild und Punkten. Auch per
  Rechtsklick „Compare with this“.
- **Leveling-Plan:** Rechtsklick auf eine Konfiguration → „Level towards
  this“: Sie ist das Endziel, der Plan führt vom Klassenstart Punkt für
  Punkt dorthin — jeder neben einem früheren, zuerst Schaden, dann
  abwechselnd Schutz und Schaden, Masteries sobald möglich; „Set order“
  stellt die Reihenfolge per Klick um. Ein Punkt je Level ab Stufe 2
  (live aus der Client.txt), Quest-Punkte per „+1 quest“/„−1 quest“. Das
  Bild nummeriert die nächsten zehn Punkte, die Statusleiste nennt beim
  Levelaufstieg den jetzigen, und ein kleines, immer obenliegendes
  Fenster („Mini window“) zeigt die nächsten sechs samt Quest-Knöpfen.
  Ein Regler unter der Plan-Zeile zeigt, wie der Baum Punkt für Punkt
  von 0 bis zum Ziel wächst.
- **Notizen je Konfiguration:** Reiter „Notes“ (speichert von selbst),
  Tooltip in der Liste. Beim Import eines Builds kommen seine PoB-Notizen
  mit (ohne Farbcodes).
- **Gruppen:** Ein importierter Build landet unter einer aufklappbaren
  Überschrift („▾ Pohx RF (9)“); Konfigurationen lassen sich per
  Rechtsklick in Gruppen verschieben, Gruppen umbenennen, auflösen
  oder samt Inhalt löschen.

### Behoben

- Konfigurationen sortieren nach Zahlen („Lvl 31-40“ vor „Lvl 100“).
- Respec-Liste: kein „— —“ mehr bei Jewel-Sockeln, kein „(ascendancy )“.

## [0.25.0] - 2026-10-08

### Neu

- **Verbrauchte Punkte im Tree-Reiter** über dem Bild: „Points used:
  101 (3 in cluster jewels) · max 113 at level 90 · ascendancy 8", bei
  Konfiguration und Entwurf mit dem aktuellen Baum zum Vergleich. Der
  Höchstwert rechnet alle Quest-Punkte ein: 24, wenn alle Banditen
  getötet wurden, sonst 23.

### Behoben

- **Baum-Fenster: Undo nach dem ersten Klick.** Undo war nach dem ersten
  Klick gesperrt; jetzt nimmt es auch den zurück und kehrt zum
  Ausgangsbaum zurück.
- **Baum-Fenster: Ausschnitt und Zoom bleiben.** Der erste Klick
  (sichtbar beim Rechtsklick) passte das Bild neu ein. Eingepasst wird
  jetzt nur beim ersten Zeigen; beim Wechsel zwischen Konfigurationen
  bleibt der Ausschnitt, so sieht man sofort, was hinzukommt und
  wegfällt.
- **Baum-Fenster: der Reiter bleibt beim Wechsel der Auswahl** — die
  Wahl einer Konfiguration sprang zum Reiter Respec.

## [0.24.0] - 2026-10-07

### Neu

- **Goldpreis eines Respecs:** Die Respec-Liste einer Konfiguration und
  die Zeile unter einem Entwurf nennen, was das Zurücknehmen auf dem
  aktuellen Level kostet („3 points to refund · about 11,256 gold at
  level 81"). Tabelle aus GGGs Spieldaten (über Path of Building),
  Aszendenz-Punkte kosten das Fünffache. Was ein Mastery-Wechsel kostet,
  ist nicht belegt und steht dann dabei.
- **Masteries zeigen ihre Effekte im Tooltip**, mit ✓ am gewählten und
  „taken in another mastery", wenn ein Effekt schon anderswo steckt.
- **Tooltips im Baum-Bild bleiben stehen**, solange die Maus auf dem
  Knoten ruht. Im aktiven Fenster verschwanden sie nach einer Sekunde
  (Qts eigener Tooltip-Weg räumte sie weg), sonst nach rund zehn.

### Behoben

- **Kurzer Hänger bei jedem Abruf:** Das Fenster stand bei jedem
  eintreffenden Fach rund 0,6–0,7 s still (gemessen an einem Bestand
  von 59.000 Items). Jetzt sind es meist um 35 ms. Gespeichert wird nur
  noch das geänderte Fach neu, in Stücken, und die geladenen Daten sind
  von Pythons Speicherbereinigung ausgenommen. Nebenbei räumt das
  Programm liegengebliebene Zwischendateien des Caches auf (bei einem
  Tester 310 MB).

## [0.23.0] - 2026-10-05

### Neu

- **`/kills`-Erinnerung auch beim Programmstart mitten in einer Map:**
  Steht der Charakter beim Start schon in einer Kampfzone (das Spiel
  läuft, der Eintritt ist höchstens eine Stunde her), kommen Gong und
  Fenster trotzdem — mit gelbem Rahmen, und nach drei Sekunden ist es
  wieder weg. Ob man für diese Runde abliest, entscheidet man selbst;
  eine Ablesung mitten in der Map zählt richtig, weil die Spalte
  „Monsters" ein Tempo rechnet.
- **Passiv-Baum im Charakterbogen** (Rechtsklick auf den Charakter >
  Export Character Sheet): vergebene Punkte, Aszendenz, Keystones,
  Notables und Masteries mit ihren Werten, die kleinen Knoten
  zusammengezählt, die Jewels — und „Within reach": jedes Notable,
  jeder Keystone und Jewel-Sockel, der mit höchstens vier weiteren
  Punkten erreichbar ist, samt Weg. Gedacht, um sich eine Einschätzung
  zur Punktvergabe zu holen. Ruthless-Charaktere bekommen GGGs
  Ruthless-Baum mit seinen eigenen Werten. Die Baumdaten lädt das
  Programm von GGGs GitHub und hält sie eine Woche vor.
- **Der Baum wird mitgeschrieben:** Jede Änderung (neue Punkte,
  Respec) landet mit Zeit und Level in `passive-trees-<Konto>.json`
  — die Grundlage für eine spätere Zeitleiste und für mehrere
  benannte Baum-Konfigurationen je Charakter.
- **Fenster „Passive tree"** (Rechtsklick auf den Charakter): aktueller
  Baum, Verlauf jeder Änderung (+/− Knoten, mit Level und Zeit) und
  **benannte Konfigurationen** — etwa „Max fire res" für einen Boss.
  Anlegen aus dem aktuellen Baum oder aus einem Link des offiziellen
  Planers bzw. von Path of Building. Zu jeder Konfiguration die
  Respec-Liste gegenüber dem aktuellen Baum (zurücknehmen, nehmen,
  Mastery wechseln, Zahl der Punkte) und was sich an Werten ändert,
  getrennt nach Gewinnen und Verlusten. „Open in planner" zeigt jeden
  Baum grafisch im offiziellen Planer, „Copy as text" kopiert ihn für
  eine Einschätzung.
- **Baum nach Themen gegliedert** (Defence, Minions, Offence, Utility,
  Other): Notables, die zusammengezählten kleinen Knoten und „Within
  reach" — mit Zählung vorweg („10 Defence, 11 Minions, 2 Offence").
  Im Fenster drei Reiter: „Respec" (nur bei Konfiguration und
  Verlauf), „Overview" und „Within reach" als aufklappbare Tabelle mit
  Punkten, Werten, Weg und einem Suchfeld („fire res").
- **Baum: Gesamtwerte oben, Farbe und Symbole.** „Totals" zählt alle
  vergebenen Knoten zusammen (kleine, Notables, Keystones, Aszendenz,
  gewählte Masteries) — je Thema, die wichtigsten Werte vorn (Life,
  Energy Shield, Resistenzen; bei Minions Damage und Life). Themen mit
  Symbol und Farbe (🛡 Defence, 💀 Minions, ⚔ Offence, ✦ Utility), dazu
  👑 Aszendenz, 🔑 Keystones, ✪ Masteries, 💎 Jewels; im Respec Gewinne
  grün ▲, Verluste rot ▼, die wichtigsten zuerst. Die Summen ersetzen
  den Abschnitt „Small passives, summed".
- **Reiter „Tree": der Baum als Bild** — schematisch (Kreise und
  Linien in der echten Lage, Bögen auf den Kreisbahnen), vergebene
  Knoten gefüllt in der Farbe ihres Themas, Ringe für „in Reichweite"
  und Suchtreffer, Zoom mit dem Mausrad, Verschieben mit der Maus,
  Tooltip mit den (Ruthless-)Werten. Bei einer Konfiguration oder
  einem Verlaufseintrag zeigt das Bild den Umbau: grün nehmen, rot
  zurücknehmen, Unverändertes neutral.
- **Baum-Bild: Klassenbereiche** — der Hintergrund zeigt, wessen Teil
  des Baums man gerade ansieht: Stärke dunkelrot, Geschick grün,
  Intelligenz blau, die Hybridklassen (Templar, Duelist, Shadow)
  gestreift aus beiden. Außen am Rand Klasse und Aszendenzen, die
  eigene in Gold.
- **Konfigurationen im Baum-Bild bauen** — Klick nimmt einen Knoten
  samt kürzestem Weg, Rechtsklick nimmt ihn zurück samt allem, was
  danach abgeschnitten wäre (wie im offiziellen Planer). Klick auf eine
  Mastery bietet ihre Effekte an. Der Tooltip sagt vorher, was ein Klick
  kostet. Die Änderungen stehen als „✎ Unsaved changes" oben in der
  Liste — mit Respec, Overview, Planer-Link wie jede Konfiguration —,
  mit Undo, „Save as…", „Save to …" und „Discard changes"; Punkte und
  Respec-Kosten in der Zeile darunter. Über einem Knoten zeigt der
  Mauszeiger eine Hand (oder „verboten", wenn ein Klick nichts tut),
  ein Ring markiert den Knoten. Lange Tooltips werden umbrochen und
  nennen die Knoten-ID (GGGs Nummer, wie im Planer-Link); Strg+C
  kopiert Name und ID des Knotens unter der Maus, Strg+Umschalt+C dazu
  die Werte. Die Suche im Bild findet auch eine Knoten-ID und springt
  dorthin.
- **Charakterbogen: Gems nach Link-Gruppen** — welche Gems wirklich
  miteinander verlinkt sind und welche allein stecken, dazu die Sockel
  in der Schreibweise des Spiels („B-B W").

## [0.22.0] - 2026-10-03

### Neu

- **Zonen-Tabelle: Spalte „XP/h"** — was der Charakter dort *jetzt*
  bekäme: das Tempo vor der Level-Strafe, gemessen an jeder
  Veröffentlichung aus genau einer Zone ohne Tod, mal die heutige
  Strafe. Bleibt beim Aufstieg richtig; füllt sich ab jetzt.
- **Zonen-Tabelle: Tönung der Monsterlevel-Zelle** nach der
  XP-Ausbeute für den Charakter — grün 100 %, gelb ab 50 %, rot
  darunter. Eine zugeklappte Zone zeigt ihre beste Stufe; Hideout und
  Städte bleiben ungefärbt.

### Geändert

- **Level-Strafe über Monsterlevel 70** mit dem wirksamen Monsterlevel
  laut Wiki (72 wirkt wie 71,8, 83 wie 77,5). Betrifft Charaktere, die
  deutlich unter hohen Maps liegen; vorher zeigte die Anzeige dort zu
  viel Strafe.

## [0.21.0] - 2026-10-03

### Neu

- **Das Programm merkt sich die Ansicht:** Fensterlage und -größe
  (auch maximiert), die Trennbalken zwischen Baum, Tabelle, Verlauf,
  Item-Detail und Leveling-Feld, den zuletzt gewählten Charakter oder
  das zuletzt gewählte Fach (je Liga, angewählt, sobald die Daten da
  sind; ein Klick vorher gewinnt), die Sortierung der Item-Tabelle und
  die Spaltenfilter samt Pins. In der Zonen-Tabelle: Gruppe, Suche,
  Spaltenfilter, Sortierung, aufgeklappte Gebiete und Fenstergröße —
  die Liga nicht, sie folgt weiter der zuletzt gespielten.
- **Erinnerung an `/kills`** (Settings > Zone Refresh, standardmäßig
  aus): Beim Betreten einer neuen Kampfzone ein kurzer Gong und ein
  kleines Fenster oben mittig auf dem Monitor des Spiels, das zur Eingabe von `/kills` auffordert.
  Es nimmt dem Spiel die Tastatur nicht weg und schließt sich, sobald die
  Antwort in der Client.txt steht. Jede Antwort landet in
  `kills-log.csv` im Log-Ordner, mit dem Unterschied zur vorigen und den
  Kampfzonen dazwischen — Rohdaten für eine spätere Auswertung.
- **Spalte „Monsters" in der Zonen-Tabelle:** getötete Monster je
  Besuch, aus den `/kills`-Antworten in der Client.txt — das Tempo
  zwischen zwei Ablesungen mit genau einer Karte dazwischen, mal die
  Durchschnittszeit je Besuch. Rückwirkend auch für ältere Ablesungen;
  der Tooltip nennt Tempo und gemessene Zeit, der CSV-Export die
  Rohwerte. Zwei Karten zwischen zwei Ablesungen lassen sich nicht
  aufteilen und fallen weg, ebenso Ablesungen über eine Anmeldung hinweg
  und Aufenthalte über einer Stunde.
- **Filterzeile in der Item-Tabelle** wie in der Zonen-Tabelle: ein
  Feld je Spalte direkt unter den Namen, mit derselben
  Vervollständigung. Ein Pin steht danach in seinem Feld. Das
  Filterfeld im Rechtsklick-Menü des Spaltenkopfs entfällt; dort
  bleiben die Spaltenauswahl und „Clear All Column Filters".

### Behoben

- **Der Item-Verlauf sprang zwischen Zeilen hin und her**, mehrmals pro
  Sekunde und auch nach dem Loslassen, sobald man beim Anklicken einer
  Zeile die Maus um ein Pixel bewegte. Ursache war das automatische
  Scrollen beim Ziehen, das in einem Bereich von einer Zeile Höhe in
  beide Richtungen zugleich anschlug; es ist für den Verlauf jetzt aus.

## [0.20.0] - 2026-10-02

### Neu

- **Zeit bis zur nächsten Stufe** im Leveling-Feld: „⏱ Level 80 in
  ~2 h 34 min". Hochgerechnet aus dem Tempo in der Zone, in der der
  Charakter steht (im Hideout oder in der Stadt: die letzte Kampfzone),
  und zwar nur aus Abschnitten auf demselben Gebietslevel — die Strafe
  hängt daran. Ohne solche Abschnitte gilt der Schnitt. Welche Rate es
  war, sagt der Tooltip. Dafür steht die Erfahrungstabelle der 100
  Stufen jetzt im Programm; im Tooltip eines Balkens steht damit auch,
  wie viel Prozent der Stufe der Abschnitt gebracht hat.

- **Tooltip je Balken im XP-Graphen:** Zone (bei Maps mit Tier und
  Gebietslevel, bei mehreren Zonen jede mit ihrer Zeit), Zeitraum,
  Kampfzeit, XP-Zuwachs und Rate, die Level-Strafe bei diesem
  Gebietslevel, Tode im Abschnitt und bei einer unterbrochenen Map die
  Summe für die ganze Map. Geschätzte Balken sagen, dass sie geschätzt
  sind. Ohne Beute — die wäre die einzige unzuverlässige Zahl darin.
  Balken von vor dieser Version zeigen nur Zeit und Rate.
  Der Balken, von dem der Tooltip spricht, wird markiert: ein heller
  Streifen über die volle Höhe seiner Zeitspanne und ein Rahmen.

### Behoben

- **Die Schnitt-Linie im XP-Graphen lief nach einer langen Pause bis
  zum Jetzt weiter.** Ein einziger 2,5-Minuten-Balken von vor drei
  Stunden stand als „⌀ 5M · 2 h 58 min" mit dicker Linie über die volle
  Breite da. Liegt der letzte Abschnitt mehr als eine halbe Stunde
  zurück, endet der Zeitraum jetzt mit ihm (dieselbe Pausenregel wie am
  Anfang); danach ist die Linie nur noch gestrichelt.

- **Nadeln im XP-Graphen nach einem Programmstart mitten in einer
  Kampfzone.** Der Zonen-Beobachter kannte den Aufenthalt nicht, in dem
  der Charakter beim Start schon stand, und die erste Veröffentlichung
  danach wurde durch eine Sekunde geteilt — an Peters Log 431,7 und
  204 Mio. XP/h statt rund 1 Mio. Der laufende Aufenthalt wird jetzt
  beim Start aus der Client.txt nachgetragen; die erste Änderung danach
  wird Basis statt Rate.

## [0.19.0] - 2026-10-02

### Geändert

- **Zonen-Tabelle: „Visits" zählt jetzt Karten, nicht Eintritte.** Wer
  aus der Map zum Händler und durchs Portal zurück ging, hatte bisher
  zwei Besuche — erkannt wird dieselbe Karte jetzt an ihrem Seed aus der
  Client.txt. Eine neue Spalte **„Entries"** zeigt weiterhin jeden
  Eintritt. „Avg. time" ist damit die Zeit pro Karte statt pro Eintritt
  (an Peters Log: Port 19 Karten à 10,3 min statt 72 Besuche à 2,7 min).
  Der Katalog baut sich dafür einmal neu aus der Client.txt auf.
- **Spalten-Filter direkt im Spaltenkopf:** Unter jedem Spaltennamen
  steht ein Eingabefeld, das beim Tippen filtert — mit derselben
  Vervollständigung wie bisher im Kopfmenü. Die Spaltenbreiten bleiben
  dabei stehen.
- **Das Zonen-Fenster richtet seine Größe nach den Spalten:** so breit,
  wie die Spalten nach ihrem Inhalt brauchen, so hoch wie die Zeilen —
  höchstens 90 % der Bildschirmbreite und 70 % der Höhe. Bisher füllte
  die gestreckte Zone-Spalte jeden freien Pixel.

### Neu

- **Zonen-Tabelle aktualisiert sich selbst**, bei jedem Zonenwechsel,
  solange sie offen ist — Filter, Aufgeklapptes und Scrollposition
  bleiben. Dazu ein Knopf „⟳ Refresh".

### Behoben

- Öffnete man die Zonen-Tabelle mitten in einer Map, wurde diese mit
  0 Sekunden und ohne Tode eingetragen und nie korrigiert.
- Der Liga-Wechsel in der Zonen-Tabelle brach nach dem Umstellen der
  Zahlen ab: Sortierung und Zähler blieben auf dem alten Stand.
- Der Zähler „2 of 4 zones" rechnete Zonen anderer Ligen mit, als
  verstecke ein Filter sie.

## [0.18.0] - 2026-09-28

### Neu

- **Hinweis auf neue Versionen.** Die .exe fragt beim Start einmal bei
  GitHub nach dem neuesten Release; ist es neuer, erscheint rechts in
  der Statusleiste ein Link auf die Release-Seite. Kein Auto-Update —
  heruntergeladen wird nichts. Die Antwort wird sechs Stunden
  vorgehalten, ohne Netz erscheint schlicht nichts. Abschaltbar unter
  Settings → Updates; aus dem Quellcode gestartet wird nie gefragt.
  `api.github.com` steht dafür jetzt in der Liste der kontaktierten
  Hosts in der README.

## [0.17.0] - 2026-09-28

### Neu

- **Spalten-Filter in der Zonen-Tabelle**, wie in der Item-Liste:
  Rechtsklick auf einen Spaltenkopf, dann ein Ausdruck wie `>=70`,
  `<45`, `=Cells` oder einfach ein Textstück. Das Eingabefeld
  vervollständigt über die Werte, die in dieser Spalte tatsächlich
  vorkommen; eine gefilterte Spalte trägt 🔍 im Kopf.

### Geändert

- **Die Zonen-Tabelle ist ein Baum.** Jede Zone lässt sich aufklappen
  und zeigt dann eine Zeile je Gebietslevel — mit eigenen Besuchen,
  Toden und Verweildauer. Der Grund ist eine Messung: Die Karten sind
  nummerierte Items ("Map (Tier 4)") mit dem Text *"Travel to a Map of
  this tier or lower"*, der Gebietslevel kommt also vom Karten-Item und
  nicht von der Zone. Dieselbe Karte erscheint dadurch auf mehreren
  Stufen, und ein Schnitt darüber mischt eine Tier-1-Runde mit einer
  Tier-9-Runde. Die Tier-Spalte zeigt entsprechend die Spanne
  ("4–5") statt einer einzelnen Zahl, und der CSV-Export schreibt eine
  Zeile je Stufe.
- **Die Minen-Basis zählt nicht mehr als Kampfzone.** Sie teilt sich die
  Gebiets-Kennung mit dem ganzen Bergwerk und ließ sich deshalb nicht am
  Namen erkennen — wohl aber am Monsterlevel: Das Spiel zeigt dort
  `Delve Depth: 0`, und dort stehen Niko, die Karte und der einzige
  Wegpunkt des Bergwerks. In 44 Besuchen ist dort nie jemand gestorben.
  Ihre Zeit zählt damit nicht mehr im Nenner der Erfahrungs-Rate.

## [0.16.0] - 2026-09-27

### Neu

- **Der Monsterlevel der aktuellen Zone steht in der Kopfzeile**
  (`Chateau (Lv 68)`). Path of Exile schreibt ihn bei jedem Zonenwechsel
  in seine `Client.txt` — an allen 5.000 Eintritten im Testlog war er
  vorhanden. Er gehört zur Instanz, nicht zum Gebiet: Dieselbe Map-Zone
  erscheint je nach eingelegter Karte mit verschiedenen Leveln.
- **Die Erfahrungs-Strafe daneben**, sobald sie zubeißt
  (`Chateau (Lv 68 · 14% XP)`). Das ist der Anteil der Erfahrung, der
  bei diesem Abstand zwischen Charakter- und Gebietslevel noch ankommt.
  Die zugrunde liegende Formel stammt aus der Community, nicht aus
  eigenen Messungen — sie ist als Schätzung gekennzeichnet, und die
  Gem-Mitschrift führt jetzt die Charakter-Erfahrung mit, damit sich die
  Strafe künftig nachrechnen lässt.
- **Zonen-Tabelle** (Werkzeugleiste "🗺 Zones"): alle je betretenen
  Gebiete mit Monsterlevel, Kartenstufe, Besuchen, Toden und
  durchschnittlicher Verweildauer — durchsuchbar und als CSV
  exportierbar. Das Testlog lieferte dafür auf Anhieb 381 Gebiete.
  Gruppiert wird in Story, Map, Side Area, Labyrinth, Delve, Special
  und die Orte ohne Monster; Vaal-Side-Areas sind keine Karten und
  verfälschten sonst die Kartenliste, und das Labyrinth ist mit 82
  Kennungen zu groß für "Special". Der Katalog behält die Gebiete auch
  dann, wenn das Spiel seine Logdatei kürzt.
- **Liga-Filter in der Zonen-Tabelle.** Zwei Gründe, beide gemessen:
  Path of Exile baut den Atlas mit jeder Season um (über den Wechsel am
  24.07. hinweg trugen 44 von 233 Gebieten danach einen anderen Level,
  Chateau 76 → 68, Atoll 70 → 77; innerhalb einer Season schwankten nur
  3 von 94 Karten). Und die Ligen *einer* Season unterscheiden sich im
  Inhalt: Von zehn besuchten Vaal-Side-Areas lagen alle in der normalen
  Liga, keine in Ruthless. Wer wann gespielt hat, verrät die
  `Client.txt` über Aufstiege und Tode (92 % der Zonen-Eintritte lassen
  sich so zuordnen); ab jetzt schreibt das Programm es bei jeder
  Erfahrungs-Veröffentlichung genau mit. Zeiten vor der laufenden
  Season tragen ein "(earlier)", weil Charaktere nach Season-Ende in
  die permanente Liga wandern — die Spielart bleibt lesbar, die Zahlen
  bleiben getrennt.

## [0.15.1] - 2026-09-23

### Behoben

- **Die Mods-Spalte der Item-Liste zeigt alle Mod-Listen statt nur der
  expliziten.** Implizite Mods fehlten bisher ganz (in Peters Bestand
  14.004 von 59.499 Items), ebenso Verzauberungen und die Wirkung der
  Flaschen — deren Zelle blieb dadurch komplett leer. Die Blöcke stehen
  in der Reihenfolge des Spiels und sind durch `|` getrennt
  (`Verzauberung | implizit | explizit`), der Tooltip trennt sie durch
  eine Leerzeile. Die Suche findet jetzt ebenfalls Verzauberungen und
  Flaschen-Mods; Implicits kannte sie schon.

## [0.15.0] - 2026-09-23

### Geändert

- **Die XP/h-Rate rechnet jetzt mit der Zeit in Kampfzonen statt mit der
  Verweildauer in einer einzelnen Zone.** Hideout, Stadt und die Hubs
  zählen nicht mehr in den Nenner, dafür jede Map seit der vorigen
  Veröffentlichung. Ein Abgleich über 110 Veröffentlichungen aus zehn
  Tagen gegen die Client.txt zeigte zwei Muster, in denen die alte Regel
  danebenlag: Kam die Veröffentlichung beim Händler statt bei einem
  Zonenwechsel, teilte sie durch das volle Intervall inklusive Standzeit
  (2,4 statt 23,9 Mio./h am 12.09.); lagen mehrere Maps dazwischen,
  bekam die letzte den ganzen Zuwachs (63,6 statt 31,5 Mio./h am
  13.09.). Die übrigen 97 von 110 Fällen ändern sich nicht.
- **Die Schnitt-Linie im XP-Graphen nennt Netto und Brutto**, sobald im
  Zeitraum Erfahrung verloren ging: "⌀ 85K net · 34M gross · 22 min". Der
  Abstand der beiden Zahlen ist der Preis des Sterbens. Anlass war ein
  Abend mit vier Toden, an dem der Schnitt auf 89K/h stand (richtig
  gerechnet: netto 28.647 XP in 23 Minuten) und dadurch wie ein Defekt
  aussah. Ein negativer Schnitt wird jetzt ebenfalls gezeichnet — vorher
  verschwand die Linie ausgerechnet dann, wenn unterm Strich Erfahrung
  verloren ging.
- **Ruhezonen erkennt PoE-VIEW2 an der Gebiets-Kennung der Client.txt**
  (`HideoutSlum`, `2_8_town`, …), nicht am angezeigten Namen. Führt ein
  Spiel-Log diese Zeilen nicht, bleibt es bei der bisherigen Rechnung.

### Neu

- **Der Graph zeigt die Maps, die vor dem Programmstart liefen.** Aus dem
  zuletzt gespeicherten Erfahrungsstand, dem ersten Stand der neuen
  Sitzung und den Map-Zeiten der Client.txt rekonstruiert PoE-VIEW2 die
  Runden der Programmpause und verteilt den Zuwachs auf sie. Diese Balken
  werden blasser gezeichnet: Ihre Dauer ist exakt, die Aufteilung der
  Erfahrung auf sie ist eine Annahme. Geschätzt wird nur, wenn der
  gespeicherte Stand noch im Drei-Stunden-Fenster liegt — sonst bliebe es
  Raterei.

### Hinweis

- Der gespeicherte XP-Verlauf bekommt einen neuen Dateiaufbau (Version 3,
  er führt jetzt den Erfahrungsstand mit). Der alte Stand wird beim
  ersten Start verworfen: Der Graph beginnt einmalig leer, ab der
  zweiten Sitzung ist alles wie gewohnt.

## [0.14.0] - 2026-09-16

### Geändert

- **Verluste im XP-Graphen bekommen höchstens ein Viertel der Höhe.**
  Ein Tod in einem kurzen Messfenster ergibt eine riesige
  Verlust-*Rate* (−584 M/h aus 28 Sekunden gegen 86 M/h Spitze) und
  drückte den ganzen Verlauf auf einen schmalen Streifen oben zusammen.
  Der Maßstab folgt jetzt dem Gewinn; ein Verlust-Balken, der tiefer
  reichte, endet am unteren Rand mit einer kleinen Bruchmarke.
- **Todes-Marker im XP-Graphen sind jetzt kleine rote Dreiecke an der
  Oberkante** statt Linien über die volle Höhe.
- **Gem-Balken zeigen den Gewinn der Sitzung als gelbes Rechteck** unter
  der Fortschrittslinie: von dem Stand, den das Gem beim Start von
  PoE-VIEW2 hatte, bis zum aktuellen. Steigt ein Gem eine Stufe, füllt
  das Rechteck von unten bis zum neuen Stand. Der Tooltip nennt den
  Gewinn mit ("+12% this session"). Bewusst seit Sitzungsbeginn statt
  seit dem letzten Abruf: Je Abruf wäre der Sprung im Median ein
  Prozent, also unsichtbar.
- **Der Tooltip der Gem-Balken ist jetzt eine Tabelle aller Gems** —
  Name, Stufe, Stufen-Balken, Fortschritt, Sitzungsgewinn —, in der die
  Zeile des Balkens unter der Maus hervorgehoben ist; beim Wandern über
  die Balken wandert die Hervorhebung mit.

## [0.13.0] - 2026-09-14

### Neu

- **Death Counter.** Wird die Client.txt beobachtet (Settings > Zone
  Refresh), zählt das Leveling-Feld die Tode des angezeigten
  Charakters in den letzten 24 Stunden ("☠ 4 deaths (24 h)") und der
  XP-Graph markiert jeden Todeszeitpunkt mit einer dünnen roten Linie
  — auch mitten in einem grünen Balken. Denn aus den XP-Balken allein
  sind Tode nicht ablesbar: Jeder Balken ist das Netto seines
  Zeitfensters, ein Tod in einem langen Fenster mit gutem Fang
  verschwindet darin spurlos (real passiert: vier Tode, nur drei
  erkennbar). Die Client.txt führt jeden Tod einzeln auf; der Zähler
  übersteht App-Neustarts, weil er beim Start aus der Datei nachgeladen
  wird. Bewusst ein rollierendes Fenster statt "heute": Wer über
  Mitternacht hinaus spielt, will keinen Reset mitten in der Sitzung.

## [0.12.1] - 2026-09-09

### Behoben

- **Der Unique-/Map-Eltern-Tab wurde vom Auto-Sweep nie wieder
  abgerufen**, sobald seine Unter-Fächer einmal entdeckt waren — der
  Sweep lud nur noch die Unter-Fächer. Die Daten darunter blieben
  dadurch zwar frisch, aber die Alters-Anzeige des Eltern-Knotens fror
  ein ("⟳ 7d ago" bei laufendem Auto-Modus), und ein NEUES Unter-Fach —
  die erste Unique einer Kategorie legt eines an — wäre erst beim
  nächsten Klick aufgetaucht. Jetzt ruft der Sweep solche Eltern-Tabs
  alle ~10 Minuten mit Vorrang ab; die Antwort ist winzig (nur die
  Liste der Unter-Fächer) und kostet ~2 von ~128 Abrufen pro Stunde.

## [0.12.0] - 2026-08-29

### Neu

- **Mod-Sammlung**: Jede Mod-Zeile, die durch die Truhe geht, wird
  aufgeschrieben — wie oft gesehen, wie hoch und wie niedrig gerollt, auf
  welchen Item-Stufen, getrennt nach Rarität. Die Sammlung füllt sich beim
  ersten Start aus dem vorhandenen Cache (bei einem gewachsenen Bestand
  rund 6000 verschiedene Mods) und wächst danach nebenbei weiter, ohne
  einen einzigen zusätzlichen Abruf. Eine Sichtung ist ein Item, das
  durch deine Hände geht — dasselbe Item beim nächsten Abruf noch einmal
  zu sehen zählt nicht. Sie sagt, was DU gesehen hast — nicht,
  was das Spiel erlaubt. Weil sich Mod-Werte von Liga zu Liga ändern,
  bekommt jede temporäre Liga ihren eigenen Topf; Standard und die übrigen
  dauerhaften Ligen teilen sich einen, denn dort liegen Items aus jeder je
  gespielten Liga nebeneinander.

- **Ein Balken vor jeder Mod-Zeile** zeigt, wo dieser Roll zwischen dem
  schlechtesten und dem besten liegt, den du von diesem Mod je gesehen
  hast. Voll heißt "der beste, den ich kenne", leer "der schlechteste" —
  und beide Enden sind genau: Ein Roll knapp unter dem Rekord füllt den
  Balken nicht ganz. Gedämpft bedeutet, dass für den Vergleich der
  Altbestand herhalten musste, weil die Liga des Items noch zu wenige
  Sichtungen hat. Kein Balken heißt, dass es nichts zu vergleichen gibt:
  Der Mod hat bisher nur einen einzigen Wert gezeigt oder weniger als fünf
  Sichtungen. ✦ steht weiterhin vor einem Mod, der zum ersten Mal
  auftaucht.

- **Tier-Bänder als Tabelle mit Zählungen**: Der Steckbrief eines Mods
  zeigt je abgeleitetem Band eine Zeile — wie oft gesehen, Wert-Spanne,
  Item-Stufen. Die Bänder heißen vorerst Prozent der gesehenen Spanne
  (z. B. "0–14 %") statt Tier-Nummern: Nummern wären mit den
  Ingame-Tiers verwechselbar, solange die Leiter unvollständig ist.
  Dafür führt die Sammlung jetzt je Mod-Wert Buch (Sichtungen und
  Item-Stufen je Wert statt nur der besten Belege); der Umbau trägt
  sich beim nächsten Start selbst aus dem Cache nach, ohne einen
  Zählstand anzufassen (Datei wächst um ~0,7 MB).

- **Das Album öffnet jetzt als Kartenansicht**: jede Mod-Identität eine
  Sammelkarte mit Name, Range und Sichtungszahl. Ein goldener Rand
  markiert Einzelstücke (nur einmal je gesehen), ✦ die Funde dieser
  Sitzung. Sortierbar nach Name, Neuzugängen, Häufigkeit oder
  "Einzelstücke zuerst" — Neuzugänge tragen dafür ab jetzt ihr
  Eintragsdatum (der Altbestand bleibt undatiert, ein erfundenes Datum
  wäre schlimmer als keines). Solange nichts gewählt ist, zeigt das
  Detail-Feld den Stand der Sammlung: Gesamtzahl, Einzelstücke, Funde
  der Sitzung, jüngster Fund. "Show table" schaltet zur bisherigen
  sortierbaren Tabelle um; Suche und Filter wirken in beiden Ansichten.

- **Ein Album zum Durchblättern der Mod-Sammlung** (neuer
  Werkzeugleisten-Knopf "📚 Mods"): durchsuchbar nach Text, Art (Explicit,
  Implicit, Enchant, Flask, …), Liga und Rarität, mit einer eigenen
  Range-Spalte (kleinster bis größter je gesehener Wert über die gerade
  ausgewählten Ligen/Raritäten) und dem vollen Steckbrief eines
  markierten Eintrags — jede Liga und Rarität, in der er je auftauchte,
  mit Sichtungszahl, Wertspanne und Item-Stufen. Die Rarität lässt sich
  zusätzlich auf "Corrupted" eingrenzen: Ein corrupted Item zählt jetzt
  in einem eigenen Topf, getrennt von einem gewöhnlichen derselben
  Rarität — manche Corruption-Ergebnisse rollen aus einer ganz anderen
  Tabelle (nur für neu hinzukommende Beobachtungen, Altbestand bleibt
  gemischt).

- **Vermutete Tier-Bänder** im Steckbrief des Albums, abgeleitet aus dem
  Item-Level: Ein Tier kann unterhalb seiner Freischaltung nicht
  auftreten, also verrät das niedrigste Item-Level, auf dem ein Wert je
  auftauchte, wo die Grenzen liegen. Obergrenzen sind belegt,
  Untergrenzen erschlossen — beides steht so im Fenster. Wo die Belege
  nichts hergeben, steht der Grund statt einer geratenen Leiter; bei
  einem reinen Endgame-Bestand ist das der Normalfall, weil ab
  Item-Level 75 fast alle Tiers verfügbar sind und sich nichts mehr
  trennen lässt. Scharf werden die Bänder, wenn man eine Liga von unten
  hochspielt.

- **Fundament einer echten Mod-Datenbank** (noch ohne sichtbare
  Auswertung): PoE-VIEW2 lädt jetzt bei jedem Start im Hintergrund
  öffentliche Spieldaten (RePoE) und baut daraus echte Tier-Leitern,
  statt sie nur aus dem Item-Level zu schätzen. Gegen einen echten,
  gewachsenen Bestand geprüft: 81 % aller bisher aufgezeichneten,
  tier-fähigen Sichtungen haben bereits eine belegte Leiter, und für
  Intelligenz auf Amuletten stimmen alle neun Stufen samt ihrer
  Freischalt-Level mit den bekannten Tabellen überein. Die Spieldaten selbst
  gehören GGG und werden deshalb nicht mit der App ausgeliefert,
  sondern bei Bedarf heruntergeladen und lokal vorgehalten, ähnlich dem
  bestehenden Preis-Cache — unabhängig vom Login, unauffällig, ohne
  eigene Anzeige.

- **Echte Tier-Leitern im Album.** Der Steckbrief eines Mods zeigt jetzt
  jede Stufe, die das Spiel für ihn kennt: T1 oben, mit dem Item-Level,
  ab dem sie überhaupt fallen kann, wie oft du sie gesehen hast und
  deinem besten Roll. **Die Stufen, die du noch nie gerollt hast, stehen
  mit da und bleiben leer** — das sind die Lücken im Album, und darunter
  steht, wie viele es sind ("6 of 8 tiers collected"). Ein Roll, der zu
  keiner Stufe gehört, bekommt eine eigene Zeile: Gecraftetes, mit
  Essenz Gerolltes und Beeinflusstes würfelt aus eigenen Tabellen. Für
  Mods, deren Leiter (noch) nicht bekannt ist, bleibt es bei den aus dem
  Item-Level geschätzten Prozent-Bändern, ausdrücklich als solche
  beschriftet. Die Range-Spalte in Tabelle und Karten zeigt den Zähler
  gleich mit; er tritt zurück, sobald nach Rarität gefiltert wird, weil
  der Tier-Stand Raritäten nicht unterscheidet.

- **Das Album sieht jetzt nach Sammelalbum aus.** Jede Karte trägt einen
  Farbstreifen und ein Symbol für ihr Thema — Feuer rot, Blitz gelb,
  Kälte blau, Chaos grün, wie im Spiel. Unter der Wertspanne sitzt eine
  Reihe kleiner Kästchen, eines je Tier: gefüllt heißt gerollt, ein
  leerer Umriss ist eine Lücke im Album. Komplette Sets bekommen einen
  goldenen Rahmen mit Häkchen; der Rahmen der Einzelstücke ist dafür von
  Gold auf Silber gewechselt, damit Gold eindeutig "vollständig" heißt.
  Über den Karten steht der Stand der Sammlung — wie viele Mods, wie
  viele komplette Sets, wie weit alle Tiers zusammen sind. Und im
  Steckbrief ist die Tier-Leiter jetzt eine gezeichnete Tabelle statt
  einer Textwand: T1 bis T3 in Gold, Silber und Bronze, Sichtungen als
  kleiner Balken, nie gerollte Stufen gedämpft. Nebenbei haben Valdos
  Foil-Uniques einen Namen bekommen, wo vorher ein rohes "frameType 10"
  stand.

- **Der Liga-Filter des Albums greift jetzt bis in die Sammlung durch.**
  Slot-Kästchen, goldene Rahmen, Tier-Zähler, Steckbrief-Leitern und
  die Kopfzeile zählen mit gewählter Liga nur noch, was in DIESER Liga
  gerollt wurde — vorher rechneten sie stets über alle Ligen, und eine
  frische Liga sah fälschlich nach voller Sammlung aus. Die aktuelle
  Liga auszuwählen zeigt also die echten Lücken des laufenden Albums;
  ohne Filter bleibt alles beim alten Gesamtbild. Auch die Liste der
  Wertspannen im Steckbrief zeigt nur noch die gewählte Liga und
  Rarität — die Zeilen der alten Ligen irritieren beim Start einer
  neuen nur; die Gesamtzahl der Sichtungen steht als Nebensatz
  daneben. Das Album öffnet gleich in der Liga, die im Viewer gewählt
  ist, und auf "Normal / Magic / Rare" — beide Boxen bleiben
  umschaltbar. Dafür führt die
  Sammlung ihr Tier-Kontenbuch jetzt je Liga (dieselben Töpfe wie die
  Wertspannen); der Umbau trägt sich beim nächsten Start selbst aus dem
  Cache nach, kein Zählstand geht verloren.

- **Hauptwerte in der Sammlung.** Rüstung, Ausweichen, Energieschild,
  Ward und Block je Rüstungsart, physischer und elementarer Schaden,
  Crit und Angriffe pro Sekunde je Waffenart werden jetzt wie Mod-Zeilen
  gesammelt: Im Album stehen sie als eigene Karten ("Body Armour: Armour
  #", "Bow: Physical Damage # to #") mit der je gesehenen Spanne, und im
  Item-Detail bekommt die Armour- oder Schadenszeile denselben Balken
  wie die Mods — wo dieser Wert zwischen dem schlechtesten und besten
  liegt, den du auf dieser Art Item je gesehen hast. Elementarschaden
  zählt als Summe über die Elemente. Ein bestehender Bestand trägt die
  Hauptwerte beim nächsten Start aus dem Cache nach.

- **Album maximierbar, zwei neue Sortierungen.** Das Album-Fenster hat
  jetzt Maximieren-/Minimieren-Knöpfe. Die Sortier-Box kennt "Most
  complete first" (volle Sets zuerst, nach Anteil gesammelter Tiers)
  und "Most missing first" (die größten Lücken zuerst — die Karten, an
  denen sich Arbeit am meisten lohnt); Mods ohne bekannte Leiter stehen
  in beiden am Ende.

- **Ein ⟳-Knopf im Album** holt den inzwischen gewachsenen Stand der
  Sammlung, ohne das Fenster zu schließen — Suche, Filter, Sortierung
  und die markierte Karte bleiben, wie sie sind. Das Album selbst ist
  weiterhin ein Schnappschuss vom Öffnen; ohne den Knopf ändert sich
  unter der Hand nichts. Trifft das Spieldaten-Paket erst nach dem
  Öffnen ein (der Download läuft beim Start im Hintergrund), füllen
  sich Leitern, Tier-Kästchen und Geisterkarten von selbst nach.

- **Geisterkarten: das Album zeigt, was noch fehlt.** Jeder Mod, den
  das Spiel rollen kann und den du in der gewählten Liga noch nie
  gesehen hast, steht als leere Karte im Album — gestrichelter Rand,
  gedämpfter Name, alle Tier-Kästchen leer, "not collected yet". Die
  Kopfzeile sagt dann "73 of 313 mods collected", und der Tier-Balken
  zählt die leeren Leitern als Lücken mit. Der Steckbrief einer
  Geisterkarte zeigt jede Leiter, die der Mod rollen könnte; bei einem
  gesehenen Mod steht darunter, auf welchen Basen er noch nie gerollt
  wurde ("Not rolled yet on: Amulet, Belt"). Geister erscheinen nur,
  solange die Raritäts-Auswahl gerollte Items meint — unter "Unique"
  wäre jeder Mod ohne Unique-Sichtung ein Geist, und das ist keine
  Lücke.

- **Tier-Nummern am Item.** Im Detail-Panel und in der Paperdoll steht
  hinter jeder Mod-Zeile, deren Leiter das Spiel kennt, ihr Tier —
  "T1" in Gold, "T2" in Silber, "T3" in Bronze, wie im Album. Der
  Balken davor misst dann gegen die echte Spanne dieser Leiter: voll
  heißt "der beste Roll, den es gibt", nicht mehr nur "der beste, den du
  je gesehen hast". Zeilen ohne Etikett haben keine bekannte Leiter (oder
  einen Wert daneben — gecraftet, Essenz, beeinflusst); dort bleibt der
  Vergleich mit deiner eigenen Sammlung. Fällt ein Wert in zwei sich
  überlappende Tiers, steht "T2/T3" — das Item-Level schließt aus, was
  das Item noch gar nicht rollen konnte. Uniques und Corrupted bekommen
  keine Nummer.

### Behoben

- Die Beschriftung des Schnitts im XP-Graphen war unlesbar, wenn der
  Schnitt dicht unter der Spitze lag: Sie stand dann halb außerhalb des
  Bildes und in der Achsenbeschriftung. Jetzt weicht sie unter die Linie
  aus.

## [0.11.2] - 2026-08-24

### Behoben

- Ein Truhenfach, das es bei GGG nicht gibt (Map-Stash-Unterfächer, in
  die noch nie etwas gelegt wurde), brachte den automatischen Rundlauf
  zum Stillstand: Es galt als nie geladen und damit dauerhaft als
  ältester Kandidat, der Abruf scheiterte mit HTTP 404, und beim
  nächsten Takt war es wieder an der Reihe. Kein anderes Fach der Liga
  kam noch dran, und das Log füllte sich alle paar Sekunden mit
  Tracebacks. Solche Fächer fallen jetzt aus dem Rundlauf, mit einer
  erklärenden Zeile statt eines Fehlers; ein Klick versucht es
  weiterhin, und sobald das Fach wirklich existiert, ist es wieder
  dabei.

### Geändert

- Die zuletzt gewählte Liga kommt nach einem Neustart wieder. Vorher
  startete das Programm in der Liga mit dem meisten Inhalt — eine gute
  Vorgabe beim allerersten Start, aber nicht danach.
- Der Schnitt im XP-Graphen gilt jetzt für einen benannten Zeitraum und
  zeigt ihn auch: Er beginnt beim letzten Levelaufstieg, spätestens nach
  einer Spielpause von mehr als einer halben Stunde, und reicht nie über
  die drei Stunden des Graphen hinaus. Über dieser Strecke ist die Linie
  dick und durchgezogen, davor bleibt sie dünn gestrichelt; neben der
  Zahl steht, wie lang die Strecke ist ("⌀ 2M · 34 min"). Vorher mittelte
  sie über alles Sichtbare und wurde trotzdem über die volle Breite
  gezeichnet — die Zahl stimmte, ihr Geltungsbereich war erfunden.
- Das Log schreibt einmal je Sitzung mit, welche Felder GGGs Antwort auf
  einen Charakter-Abruf enthält und welche davon ungenutzt bleiben. Kostet
  keinen zusätzlichen Abruf und beantwortet Fragen der Art "liefert die
  API eigentlich X?" mit Daten statt mit Vermutungen. Taucht ein Feld auf,
  das wir noch nie gesehen haben — etwa nach einem GGG-Patch —, sagt das
  Log das gesondert und eine Stufe lauter.
- Hilfe und README nehmen die GGG-Anmeldeseite vorweg: dass dort
  „PoE-VIEW" ohne die 2 steht (der bei GGG registrierte Client-Name),
  dass der rote Kasten jede App ohne Client-Secret trifft und nichts
  über die eigene Anmeldung aussagt, und dass alle dort aufgezählten
  Rechte reine Leserechte sind.
- Die README sagt gleich zu Anfang, woher die 2 im Namen kommt:
  PoE-VIEW war ein LabVIEW-Programm, dieses hier ist die Neufassung in
  Python, und die GGG-Registrierung stammt noch vom Vorgänger — daher
  der ältere Name auf der Anmeldeseite.

## [0.11.1] - 2026-08-22

### Behoben

- Das Anmelde- und das Ablauf-Fenster ließen sich vom Hauptfenster
  verdecken. Beide liegen jetzt dauerhaft darüber, bleiben aber
  weiterhin nicht-modal — das Hauptfenster ist unterdessen bedienbar,
  und über andere Programme (Path of Exile, den Browser) legen sie sich
  bewusst nicht.

## [0.11.0] - 2026-08-22

### Hinzugefügt

- Häkchen "Hide empty" über dem Stash-Baum: Fächer, von denen bekannt
  ist, dass nichts darin liegt, verschwinden aus der Ansicht. Nie
  geladene Fächer bleiben stehen — eine leere Anzahl-Spalte heißt
  "unbekannt", nicht "leer". Reine Anzeige: Im Hintergrund werden
  weiterhin alle Fächer abgerufen, ein ausgeblendetes taucht also
  wieder auf, sobald etwas darin liegt.
- Die Statuszeile nennt neben der Wertsumme, wie alt die
  poe.ninja-Preise der aktuellen Liga sind ("poe.ninja 2 h ago"), mit
  dem genauen Abrufzeitpunkt im Tooltip. So ist ein tatsächlich
  billiges Item von einem veralteten Preis zu unterscheiden.
- Ein Willkommensfenster beim Start, wenn keine gültige Anmeldung
  vorliegt: Es nennt den Stand der lokal gespeicherten Daten und bietet
  Anmelden oder Weiterarbeiten ohne Anmeldung an. Beim allerersten Start
  kommt ein kurzer "Getting started"-Teil dazu. Abschaltbar über ein
  Häkchen im Fenster selbst.
- Läuft die Anmeldung mitten in der Sitzung ab, sagt das jetzt ein
  eigenes Fenster statt nur der Statuszeile. Beide Fenster blockieren
  nichts — die lokal gespeicherten Daten bleiben durchsuchbar. Nach einem
  selbst ausgelösten Abmelden erscheint bewusst keins von beiden.
- Rechtsklick auf einen Charakter, "Export character sheet…", erzeugt
  einen Charakterbogen als Markdown-Datei: Ausrüstung nach Körperslot
  (im Stile alter Pen&Paper-Rollenspiele) und die eingesetzten Gems
  samt Stufe, gruppiert nach dem Ausrüstungsteil, in dem sie stecken.
  Keine berechneten Werte wie Leben oder Resistenzen — GGGs API liefert
  sie nicht, sie entstehen im Spielclient aus dem vollen Passivbaum.

### Behoben

- Der Level in der Charakterliste blieb während einer Sitzung auf dem
  Stand vom Programmstart stehen — ein Charakter, der von Stufe 13 auf
  24 stieg, wurde stundenlang als "13" geführt. Liste und
  Charakterdaten kommen aus verschiedenen Endpunkten von GGG, und nur
  die Liste war stehengeblieben; der richtige Level lag bei jedem
  einzelnen Charakter-Abruf bereits vor und landete bisher nur im
  Leveling-Feld. Die Auswahl in der Liste überlebt das Aktualisieren.

### Geändert

- Der Auto-Modus taktet jetzt nach dem tatsächlichen Rate-Limit von GGG
  statt nach festen 40 Sekunden — demselben gerechneten Takt, den
  "Single" und "Stash" schon fahren. Zusätzlich frischt sein
  Hintergrund-Durchlauf die Truhe auch dann weiter auf, wenn jedes Fach
  jünger als einen Tag ist; bis dahin stand er in diesem Fall still, was
  im Alltag der Normalfall war. An einem echten Log gemessen: Die offene
  Ansicht wurde 195-mal aktualisiert, wo unter dem neuen Takt 632
  möglich gewesen wären, und das Rate-Limit-Fenster war dabei im Median
  nur zu gut einem Viertel ausgelastet.

## [0.10.0] - 2026-08-17

### Behoben

- Ein Abyss-Jewel im Gürtel oder Ring wurde als Gem gezählt und bekam im
  Leveling-Feld einen eigenen, dauerhaft leeren Balken. Jewels leveln
  nicht und gehören nicht in den Streifen.
- Ab etwa Stufe 91 blieben Level, Gesamterfahrung und XP/h im
  Leveling-Feld stehen und der Graph bekam keine neuen Abschnitte mehr.
  Ursache war die 32-Bit-Grenze von Qts `int` (2 147 483 647), die PoE
  mitten in Stufe 91 überschreitet — die Erfahrung kam dadurch nie in
  der Oberfläche an. Betroffen war jeder Charakter darüber; Stufe 100
  sind 4 250 334 444 Erfahrungspunkte.
- Die Gem-Balken waren verschwunden, seit die Favoriten-Tabelle neben
  sie gesetzt wurde: Sie meldeten keine eigene Breite an und bekamen
  deshalb keine.

### Hinzugefügt

- In die Beobachtungsliste passen jetzt mehr Zeilen: Sie sind 18 statt
  23 px hoch, wie ursprünglich vorgesehen — neben einem dreizeiligen
  Textblock sind das sieben Einträge ohne Scrollen statt fünf.
- Die Zeilen der Beobachtungsliste lassen sich per Ziehen umsortieren.
  Ein Strich zeigt beim Ziehen, wo der Eintrag landet; unter die letzte
  Zeile ziehen heißt ans Ende. Die Reihenfolge wird sofort gespeichert
  und steht beim nächsten Start wieder so da.
- Die Gem-Balken zeigen jetzt die **Stufe** als Höhe statt des
  Fortschritts zur nächsten Stufe — der Streifen ist damit ein Profil
  des Charakters und zeigt auf einen Blick, welches Gem zurückhängt. Der
  Fortschritt steht weiterhin darin, als schmale gelbe Linie über die
  ganze Balkenhöhe.
- Fertig gelevelte Gems (Stufe 20, korrumpiert 21, Awakened 5) sind
  jetzt ein voller Balken in der kräftigen Fassung ihrer Farbe — rot,
  grün, blau oder weiß. Vorher sahen sie aus wie ein Gem, das gerade
  eben die nächste Stufe erreicht hat.
- Gems mit wenig Fortschritt sahen im Balkenstreifen aus wie Lücken:
  Der leere Teil eines Balkens war gegen den dunklen Hintergrund
  praktisch unsichtbar. Er ist jetzt heller und damit als Balken
  erkennbar.
- Rechtsklick auf ein Item, "Watch stack size", und es steht mit seiner
  Gesamtmenge in einer Tabelle an der rechten Seite des Leveling-Felds,
  neben Stufe, Rate und Gem-Balken (sieben Zeilen ohne Scrollen). Gezählt
  wird über alle geladenen Fächer und Charaktere der Liga, sodass ein
  Blick genügt, um zu sehen, wie viel Lifeforce oder Währung
  zusammengekommen ist. Ein `≥` weist darauf hin, solange noch nicht
  jedes Fach geladen ist.
- Der XP-Graph ist nach einem Programmstart nicht mehr leer: Die
  gemessenen Abschnitte der letzten drei Stunden werden je Konto
  gespeichert und beim nächsten Start wieder eingezeichnet. Die
  Beobachtungsbasis wird bewusst nicht mitgenommen — sonst würde ein
  Levelaufstieg während der Programmpause als absurd hohe Rate
  erscheinen. Die erste neue Rate kommt also weiterhin mit der zweiten
  Veröffentlichung, aber der Verlauf davor bleibt sichtbar.
- Das Konto-Menü hat einen Eintrag "PoE2 raw data", der GGGs API nach
  dem PoE2-Realm fragt und die Antwort als Rohtext zeigt. Er stellt
  dieselbe Frage dreimal — ohne Realm, mit `poe2` und mit einem
  erfundenen Wert — und schreibt das Ergebnis des Vergleichs in
  Klartext über die Rohdaten. Das Programm liest weiterhin nur Path of
  Exile 1. Der Abzug landet zusätzlich als `poe2-probe.txt` im
  Profilordner.
- Erste Messung damit: GGG wertet den `realm`-Parameter nicht aus. Alle
  drei Varianten liefern bytegleich dieselben PoE1-Daten, auch die mit
  dem erfundenen Realm. Ob ein Konto PoE2-Charaktere hat, ist über
  diesen Weg also nicht feststellbar — unabhängig davon, dass die
  Truhen-Endpunkte für PoE2 ohnehin nicht vorgesehen sind.

### Geändert

- Fehlermeldungen der API nennen jetzt die Query mit, nicht nur den
  Pfad. Ohne sie wäre ein Fehlschlag mit `?realm=poe2` nicht von einem
  gewöhnlichen zu unterscheiden.

## [0.9.0] - 2026-08-13

### Behoben

- Veröffentlicht GGG die Erfahrung ausnahmsweise mitten in einer Karte
  statt beim Verlassen, war die darauf folgende XP/h-Angabe viel zu
  niedrig — im gemessenen Fall 38 statt 187 Millionen. Sie rechnete mit
  der ganzen Zeit in der Karte, obwohl der größere Teil davon schon
  abgerechnet war. Ein Abschnitt reicht jetzt höchstens bis zur vorigen
  Veröffentlichung zurück; im Graphen überlappen sich dadurch auch keine
  Balken mehr.

### Hinzugefügt

- Über dem XP-Graphen zeigt jetzt ein schmaler Balken je eingesetztem
  Gem, wie weit es zur nächsten Stufe ist — in der Farbe des Attributs,
  das es verlangt. Ein voller Balken heißt fertig; wartet das Gem nur
  auf einen Klick, sitzt eine gelbe Kappe darauf. Damit ist auf einen
  Blick zu sehen, welche Gems durch sind und welche noch Aufmerksamkeit
  brauchen.
- Verlässt man eine Map zwischendurch (Items verkaufen) und kommt
  zurück, erkennt der XP-Graph das jetzt als EINE Map: Hinter den
  einzelnen Aufenthalten liegt eine dunkelgrüne Fläche auf Höhe der
  Rate für die ganze Map. Die Lücke bleibt sichtbar — man sieht also,
  was der Ausflug gekostet hat.
- Eine gestrichelte Linie im Graphen zeigt die Gesamtrate über die
  angezeigten drei Stunden.

### Geändert

- Die Suche versteht jetzt mehrere Begriffe, so wie die Suche im Spiel:
  Durch Leerzeichen getrennte Wörter müssen ALLE zutreffen. `life
  resistance` findet damit Items mit beidem, auch wenn die zwei Wörter
  im Text nie nebeneinander stehen — vorher fand diese Eingabe nichts.
  Mehrere Wörter in Anführungszeichen bleiben ein Begriff (`"maximum
  life"`).
  Wer reguläre Ausdrücke benutzt: Jedes Wort ist ein eigenes Muster.
  Socket-Muster von poe.re enthalten keine Leerzeichen und funktionieren
  unverändert; ein Muster mit Leerzeichen gehört in Anführungszeichen.
- Mitgesucht werden jetzt auch die Namen der eingesetzten Gems — "wo
  steckt eigentlich meine Determination?" beantwortet die Suche selbst.
- Zwei Kurzformen aus dem Spiel funktionieren jetzt auch hier:
  `ilvl:84` findet Itemlevel genau 84, `tier:16` Map-Tier genau 16 —
  beides kombinierbar mit allem anderen (`ilvl:84 ring`). Für Bereiche
  bleibt der Spalten-Filter (`>=84`) der bessere Weg.
- **Strg+F** springt ins Suchfeld und markiert den bisherigen Text.

## [0.8.0] - 2026-08-13

### Hinzugefügt

- Rechtsklick auf ein Item bietet jetzt "Copy item text (for Path of
  Building)" an: Das Item landet im Textformat des Spiels in der
  Zwischenablage und lässt sich in Path of Building einfügen. Gedacht
  vor allem für Truhen-Items — Charaktere holt sich PoB selbst von GGGs
  Seite, an die Truhe kommt es nicht heran. Verzauberungen und
  Flaschen-Effekte sind dabei, ebenso Sockel, Qualität und Item-Level.
- Das Item-Detail unten ist nach Blöcken gegliedert — Eigenschaften,
  Anforderungen, impliziter und explizite Mods durch dünne Linien
  getrennt, wie im Spiel. Vorher lief alles als eine Liste
  untereinander, und welcher Mod der implizite ist, war gar nicht zu
  erkennen. Verzauberungen und Flaschen-Effekte werden jetzt überhaupt
  angezeigt; passt der Text nicht ins Panel, steht das dort, statt still
  abgeschnitten zu werden.
- Neben dem Item-Detail sitzt ein Leveling-Feld mit Stufe,
  Gesamterfahrung und XP/h des zuletzt abgeschlossenen Gebiets. Die
  Trennlinie zwischen beiden lässt sich verschieben.
- Eine Verbindungs-LED am rechten Ende der Statuszeile: grün, solange
  GGG antwortet, rot während einer Wartung, grau bevor überhaupt etwas
  abgefragt wurde. Sie geht von selbst wieder auf grün, sobald ein
  Abruf gelingt — ohne Neustart. Die Bedeutung der drei Farben steht im
  Hilfe-Fenster unter "Getting started".
- Darunter zeichnet ein Graph die letzten drei Stunden: ein Balken je
  abgeschlossenem Gebiet, so breit wie das Gebiet gedauert hat. Wo
  nichts steht, wurde keine Erfahrung gemacht — Pausen bleiben als
  Lücken sichtbar. Ein Gebiet, in dem unterm Strich Erfahrung verloren
  ging, hängt rot unter der Null-Linie.

### Behoben

- Billige Währung wurde teils viel zu hoch bewertet — ein Stapel von 921
  Wisdom Scrolls stand mit 4,9 Divine in der Tabelle. poe.ninja kann
  Kurse unter einem Chaos in einer Handelsrichtung nicht ausdrücken und
  meldet dort glatt „1 Chaos"; die Gegenrichtung wird jetzt zuverlässig
  ausgewertet, auch seit poe.ninja sie in umgekehrter Einheit angibt.
  Fehlt die Gegenrichtung ganz, bleibt die Wertspalte leer, statt eine
  Obergrenze als Preis auszugeben.
- Das Item-Detail schnitt lange Items wieder ab, ohne es zu sagen: Die
  Trennlinien zwischen den Blöcken brauchen selbst Platz, was bei der
  Höhe nicht mitgerechnet war. Das Feld ist 16 Pixel höher und zeigt
  jetzt 95 % aller Items vollständig; was darüber hinausgeht, wird wie
  vorgesehen gemeldet.
- Während einer GGG-Wartung meldete die Anwendung im Sekundentakt
  "League not found" und verdeckte damit ihren eigenen Offline-Hinweis.
  Der Truhen-Endpunkt beantwortet eine laufende Wartung nicht mit einem
  Serverfehler, sondern mit einer abgelehnten Anfrage — gemessen an
  einer echten Wartung in 19 von 22 Fällen, während der
  Charakter-Endpunkt gleichzeitig sauber "Server nicht verfügbar"
  meldete. Die Liga existierte dabei durchgehend. Solche Antworten
  zählen jetzt als Wartung: Es erscheint der normale Offline-Hinweis,
  und die zwischengespeicherten Daten bleiben durchsuchbar.
- Nach der ersten Karte einer Sitzung blieb die XP/h-Anzeige leer,
  obwohl alles Nötige gemessen war: Der Weg ins Hideout ändert die
  Erfahrung nicht, es gab also nur eine Veröffentlichung, und die
  Rechnung verlangte zwei. Sie nimmt jetzt den Stand beim
  Programmstart als Vergleichspunkt — allerdings nur, wenn dieser
  nachweislich vor dem Betreten des gemessenen Gebiets liegt,
  andernfalls wäre die Rate erfunden.

## [0.7.0] - 2026-08-12

### Hinzugefügt

- Das Anwendungssymbol erscheint jetzt auch in der README und im
  Hilfe-Fenster unter "About". Dafür legt `tools/make_icon.py` neben der
  mehrstufigen `.ico` eine einzelne `assets/PoE-VIEW2.png` an — weder
  GitHubs Markdown noch Qts Rich Text kommen mit einer mehrstufigen
  Icondatei zurecht.
- Charakter-XP/h in der Statuszeile, sobald ein Charakter offen ist —
  ohne zusätzlichen API-Request (Level und Erfahrung stecken bereits in
  der Antwort, die für die Ausrüstung ohnehin geladen wird). Gezeigt wird
  die Rate der zuletzt abgeschlossenen Zone, gerechnet über die Zeit, die
  der Charakter dort verbracht hat — Wartezeit im Hideout verwässert sie
  also nicht, und eine Pause lässt sie nicht absacken, sondern einfach
  stehen. Ab einer Minute steht dahinter, wie alt der Wert ist
  (`24.1M XP/h (3m ago)`), denn neue Erfahrung liefert die API von GGG
  erst, wenn eine Map verlassen wird. Erster Schritt einer größeren,
  noch offenen Idee (Gem-XP/h, ein echter Graph).
- Der Live-Refresh reagiert jetzt nicht mehr nur auf Zonenwechsel,
  sondern auch auf Händler-Verkäufe und das Identifizieren von Items —
  beides steht in PoEs eigener `Client.txt`, die für den Zonenwechsel
  ohnehin schon gelesen wird. Damit die zusätzlichen Anlässe kein
  Rate-Limit-Budget verbrennen, verschiebt jeder vorgezogene Abruf den
  nächsten regulären Takt um die eingesparte Zeit; eine Serie von
  Ereignissen ist auf vier Abrufe begrenzt, danach wird gewartet, bis
  der Takt wieder aufgeholt hat. Ob GGG zu diesen Anlässen tatsächlich
  neue Daten bereitstellt, ist unterschiedlich — verlässlich ist nach wie
  vor nur der Zonenwechsel. Der vorgezogene Abruf kostet aber nichts
  extra, weil er den nächsten regulären um dieselbe Zeit verschiebt.
- Ist in einem Item ein Sockel-Gem eine Stufe aufgestiegen, leuchtet die
  Zeile grün statt türkis. Damit ist der häufigste Grund, aus dem
  angelegte Ausrüstung überhaupt aufleuchtet, auf einen Blick von einem
  echten Neuzugang zu unterscheiden. Ein frisch eingesockeltes Gem bringt
  seine Stufe nur mit und bleibt türkis.

### Behoben

- Die kurzen Hänger beim Aktualisieren der Fächer sind weg. Ursache: Bei
  jedem eintreffenden Fach wurde der komplette Datenbestand neu in die
  Cache-Datei geschrieben — bei einer großen Truhe 1,4 Sekunden lang,
  und zwar im Vordergrund. Das Schreiben läuft jetzt in einem eigenen
  Thread, und mehrere Anforderungen kurz hintereinander fallen zu einer
  zusammen. In der Oberfläche bleiben davon 0,009 Sekunden übrig; beim
  Beenden wird auf den letzten Speichervorgang gewartet.
- Beim Spielen leuchtete ständig die halbe Ausrüstung türkis auf, als
  wäre gerade etwas Neues passiert, obwohl nichts geschehen war.
  Ursache: Die Erfahrung der Sockel-Gems zählt permanent hoch und ist
  Teil der Item-Daten — damit galt jedes sockelbare Ausrüstungsteil bei
  fast jedem Refresh als "geändertes Item" (in Peters Spielrunde
  gemessen: 25 von 29 Gems mit neuen Erfahrungswerten binnen zwölf
  Sekunden). Der Erfahrungsstand zählt für die Hervorhebung jetzt nicht
  mehr mit; ein Gem, das tatsächlich eine Stufe aufsteigt, wird
  weiterhin angezeigt.
- Aus demselben Grund leuchteten Flaschen regelmäßig auf: Ihre aktuelle
  Ladungszahl steht in den Item-Daten und schwankt beim Spielen
  ununterbrochen. Sie zählt für die Hervorhebung nicht mehr mit — die
  maximale Ladungszahl, die sich tatsächlich ändern kann, dagegen schon.

## [0.6.0] - 2026-08-07

### Hinzugefügt

- Hilfe-Fenster (Fragezeichen-Knopf in der Toolbar) mit elf Themen: was
  die Spalten bedeuten, wofür die Farbfilter stehen, wie Suche und
  Refresh-Modi arbeiten, warum die beiden Zähler in "Load All Tabs"
  auseinanderlaufen, was die Symbole im Item-Verlauf heißen, warum die
  Wertspalte in SSF-Ligen leer bleibt, und wo die eigenen Daten liegen.
  Das Fenster ist nicht modal — es kann offen bleiben, während man das
  Erklärte ausprobiert.
- Statuszeile zeigt jetzt "Updated HH:MM:SS" — wann der Inhalt der
  Tabelle zuletzt neu aufgebaut wurde. Damit ist auf einen Blick
  erkennbar, wie frisch das Angezeigte ist.
- Datum und Uhrzeit rechts oben in der Toolbar. Zusammen mit dem
  "Updated"-Zeitstempel der Statuszeile ist damit auch auf einem
  Screenshot allein erkennbar, wie aktuell die angezeigten Daten sind.
- Neben dem "Updated"-Zeitstempel erscheint "unchanged for 12m", wenn
  die Daten zwar weiter eintreffen, aber unverändert bleiben. Damit ist
  "wir holen nichts mehr" von "wir holen, die API liefert denselben
  Stand" zu unterscheiden — letzteres ist der Normalfall, solange im
  Spiel kein Zonenwechsel stattgefunden hat. Zeiten, in denen wegen des
  Rate-Limits gar nicht abgefragt wurde, zählen dabei nicht mit — die
  Angabe nennt nur geprüfte Zeit.
- Der Spaltenfilter (Rechtsklick auf einen Spaltenkopf) vervollständigt
  jetzt schon beim Tippen: Der passende Rest steht markiert hinter dem
  Cursor und wird mit Return oder Tab übernommen. Die bisherige
  Vorschlagsliste bleibt daneben bestehen — sie findet auch Werte, bei
  denen man nur einen Teil aus der Mitte kennt.
- Der Fortschrittsdialog von "Load All Tabs" erklärt jetzt seine
  Zahlen: Der Fach-Zähler steht vorn, die Abrufe heißen "requests"
  statt "Section" (ein Wort, das es in der Truhen-Oberfläche gar
  nicht gibt), eine kleine Tabelle rechnet vor, woraus sich die
  Gesamtzahl zusammensetzt, und die Restzeit nennt das Rate-Limit
  von GGG als Grund. Die Zahlen selbst waren immer richtig — sie
  sahen nur nach einem Widerspruch aus.
- "📌 Pin" im Rechtsklick-Menü der Item-Liste: setzt den Spaltenfilter
  auf genau den Wert der angeklickten Zelle. Rechtsklick auf
  "MainInventory" in der Tab-Spalte zeigt also nur noch Items von
  dort. Der Wert, nach dem man filtern will, steht meistens schon
  unter dem Mauszeiger — bisher musste man ihn im Header-Menü
  abtippen.
- Das Hilfe-Fenster ist auf dem Stand der Oberfläche: Es beschrieb
  noch den alten "Load All Tabs"-Dialog mit einem Zähler namens
  "Section", den es nicht mehr gibt, und kannte weder den
  Nur-Lese-Modus eines zweiten Fensters noch "Pin" und die
  Vervollständigung im Spaltenfilter.
- Die Symbole im Item-Verlauf (↑ ↓ ±) erklären sich jetzt per Tooltip.
- In Ligen, für die poe.ninja keine Preise führt, steht in der
  Statuszeile "No prices for this league" statt einer wortlos leeren
  Wertspalte. Der Tooltip nennt den Grund: Solo Self-Found hat keinen
  Handel, aus dem sich Preise ableiten ließen.
- **Der Daten-Cache wird bei jedem Programmstart gesichert**, bevor die
  neue Sitzung etwas daran ändern kann — nach
  `%LOCALAPPDATA%\PoE-VIEW2\backups`, gepackt auf etwa ein Zehntel
  (67 MB werden zu 7,5 MB, in einer Drittelsekunde). Der Dateiname nennt
  den Zeitpunkt. Sicherungen werden 24 Stunden aufbewahrt; die neueste
  bleibt immer erhalten, egal wie alt sie ist. Hat sich seit der letzten
  Sicherung nichts geändert, wird keine neue angelegt. Zurückgespielt
  wird von Hand über den Explorer — das Hilfe-Fenster beschreibt den Weg.
- Die vergrößerte Item-Ansicht (Doppelklick auf eine Zeile) zeigt jetzt
  den Spruchtext des Items — bei einer Divination Card das, was die Karte
  ausmacht, bei Uniques die Hintergrundgeschichte. Er steht zwischen Bild
  und Zahlen, kursiv in einer Serifenschrift und etwas größer; bei Karten
  innerhalb des Kartenrahmens, durch eine Zierlinie vom Artwork getrennt.
- Die Belohnung einer Divination Card erscheint in der Farbe, die GGG ihr
  selbst gibt: Währung gold, Gems grün, Uniques orange, "Corrupted" rot.
  Die Angabe steckt in denselben Auszeichnungen, die aus dem Text
  entfernt werden — statt sie wegzuwerfen, wird sie jetzt ausgewertet.
- Alle Texte in der vergrößerten Ansicht sind zentriert, wie in den
  Item-Tooltips des Spiels.
- Bei einer Divination Card steht statt "Stack Size: 7/5" der Fortschritt
  zum nächsten Satz: `1 ▮  +  ▮ ▮ ▯ ▯ ▯` — ein voller Satz (grün), und vom
  nächsten sind zwei von fünf Karten da. Damit ist ohne Kopfrechnen zu
  sehen, wie weit man ist. Die genauen Zahlen stehen im Tooltip. Nur bei
  Karten — bei Währung ist die Stapelgröße keine Satzgröße, sondern
  Lagerkapazität und reicht bis 50 000.
- Karten, von denen eine einzelne schon ein voller Satz ist ("Society's
  Remorse", "The Cartographer" und fünf weitere), zeigten bisher gar
  keine Stückzahl an — die API liefert für sie kein Stack-Size-Feld.
  Jetzt steht dort die Anzahl mit einem grünen Rechteck (`16 ▮`).

### Geändert

- Das Charakter-Fenster (Doppelklick auf einen Charakter) zeigt die
  Ausrüstung endlich lesbar: Die Hälfte der Namen war abgeschnitten — an
  einem echten Charaktersatz gemessen 87 von 171 Teilen, vier Flaschen
  lasen sich allesamt als "Flagell…" und waren nicht auseinanderzuhalten.
  Die Plätze sind jetzt breiter, brechen lange Namen auf zwei Zeilen um
  und zeigen die Basis statt des gewürfelten Fantasienamens eines Rares
  ("Gutting Knife" statt "Vortex Bane"); der vollständige Name steht im
  Tooltip. Ergebnis: kein einziger gekürzter Name mehr.
- Die Ausrüstungsplätze tragen jetzt die Rarity-Farben der Item-Tabelle —
  vorher war alles weiß, und man sah der Puppe nicht an, welches Teil das
  Unique ist.
- Die Juwelen aus dem Passiv-Baum sind anklickbar wie jeder andere Platz,
  mit Icon und Farbe. Vorher waren sie eine reine Textliste in einem
  Rollbereich, die einzigen Items im Fenster ohne Reaktion auf einen
  Klick, und die Liste schnitt regelmäßig mitten in einer Zeile ab.
- Die Ausrüstungsplätze liegen jetzt so wie in PoEs eigenem
  Inventar-Fenster: Ringe links und rechts der Rüstung, Amulett rechts
  neben dem Helm, Handschuhe/Gürtel/Stiefel auf einer Höhe. Bisher stand
  das Amulett zwischen den Waffen und die Ringe flankierten den Gürtel.
- Statuszeile aufgeräumt: Die beiden Refresh-Angaben sind zu einer
  zusammengefasst ("Single — next update in 1s · 0/94 tabs"), und der
  Hinweis zur fehlenden Zugehörigkeit zu Grinding Gear Games steht jetzt
  im Hilfe-Fenster unter "About" statt dauerhaft in der Statuszeile.
- Settings-Dialog und Charakter-Fenster sind jetzt durchgehend englisch
  wie die übrige Oberfläche. Vorher waren im Settings-Dialog nur die
  Reiter englisch und alle Beschriftungen deutsch; im Charakter-Fenster
  standen die Ausrüstungsplätze, "Ausrüstung", "Flasche" und "Jewels im
  Passiv-Baum" auf Deutsch.

- Der Hintergrund-Refresh taktet in den Modi "Single" und "Stash" etwas
  langsamer (bei GGGs üblichem Kontingent 13 statt 11 Sekunden).
  Grund: Der bisherige Takt schöpfte das Abruf-Kontingent so weit
  aus, dass schon wenige zusätzliche Abrufe — etwa durch mehrere
  Zonenwechsel kurz hintereinander — die Notbremse auslösten und
  der Refresh dann minutenlang ganz aussetzte. Etwas langsamer,
  dafür ohne diese Aussetzer.

### Behoben

- Markierte man im Fach-Baum einen Spezial-Tab ("Unique Items", "Map
  Stash") zusammen mit anderen Fächern, blieben seine Items in der
  Tabelle aus — und damit auch im CSV-Export. Ordner lösten sich richtig
  in ihre Fächer auf, Spezial-Tabs nicht: Sie sind technisch keine
  Ordner und galten deshalb als einzelnes Fach, unter dessen ID es aber
  gar keine Items gibt (die stecken in den Unter-Fächern). Maßgeblich
  ist jetzt allein, ob ein Knoten Unter-Knoten hat.
- Item-Eigenschaften mit Platzhaltern wurden falsch dargestellt: Statt
  "Consumes 35 of 65 Charges on use" stand dort "Consumes {0} of {1}
  Charges on use: 35" — die Platzhalter blieben stehen und der zweite
  Wert fehlte ganz. Betraf das Detail-Panel, die vergrößerte Item-
  Ansicht, den CSV-Export und den Suchindex.
- Item-Verlauf: Nach einem Programmstart tauchten dort Ereignisse auf,
  die längst vergangen waren — mit der aktuellen Uhrzeit versehen. Der
  Verlauf selbst wird nicht gespeichert, der Inventarstand der
  Charaktere schon; der erste Abruf nach dem Start verglich deshalb
  gegen einen womöglich wochenalten Stand. Protokolliert wird jetzt erst
  ab dem zweiten Abruf eines Charakters, der erste setzt nur die
  Vergleichsbasis.
- Währungen unter einem Chaos wurden alle mit genau einem Chaos
  bewertet — ein voller Stapel Scrolls of Wisdom stand dadurch mit 40c
  in der Value-Spalte statt mit 0,2c. Ursache war poe.ninjas
  "receive"-Seite, die kein kleineres Verhältnis als 1:1 ausdrücken
  kann; die Gegenrichtung derselben Zeile kennt den echten Kurs und wird
  jetzt verwendet. Betraf in der Liga Allflame 20 von 67 Währungen.
  Nebenbei behoben: poe.ninja rundet auf zwei Nachkommastellen, was sich
  bei großen Stapeln aufsummierte.
- Ein zweites PoE-VIEW2-Fenster mit demselben Konto läuft jetzt nur
  lesend: Der Cache bleibt vollständig durchsuchbar (Suche, Filter,
  Item-Details, CSV-Export), aber es ruft nichts ab und speichert nichts.
  Vorher hätten sich zwei Fenster gegenseitig die Daten überschrieben und
  sich obendrein das Abruf-Kontingent geteilt. Mit einem anderen Konto
  angemeldet, ist das zweite Fenster uneingeschränkt nutzbar. Die
  Statuszeile sagt, welcher Fall gerade gilt.
- Die lokalen Cache-Dateien werden jetzt vollständig oder gar nicht
  geschrieben. Vorher ging der Schreibvorgang direkt in die Zieldatei —
  bei über 50 MB dauert das lange genug, dass ein Absturz oder eine
  zweite gleichzeitig laufende Programminstanz eine unlesbare Datei
  hinterlassen konnte. Beobachtet wurde ein solcher Schaden nie; die
  Lücke gab es trotzdem.
- Gleiche Ursache, zweite Anzeige: Beim ersten Abruf nach dem
  Programmstart wurden Inventarzeilen türkis hervorgehoben und
  verschwundene Items grau angehängt, obwohl die Änderungen Tage
  zurücklagen. Auch die Hervorhebung vergleicht jetzt erst ab dem
  zweiten Abruf eines Charakters.
- Das Speichern der Cache-Dateien scheiterte gelegentlich, wenn ein
  anderes Programm die Datei gerade zum Lesen geöffnet hatte — Windows
  lässt das Ersetzen dann nicht zu, und ein Virenscanner auf einer frisch
  geschriebenen 67-MB-Datei tut genau das. Der Vorgang wird jetzt
  viermal in kurzem Abstand wiederholt (zusammen unter einer Sekunde),
  statt beim ersten Versuch aufzugeben. Verloren ging dabei nie etwas,
  der nächste Speichervorgang holte es nach; im Log stand aber ein
  Fehler, der wie ein Defekt aussah.
- Bei Divination Cards stand die Belohnung mit GGGs Färbungs-Anweisungen
  im Text: `<currencyitem>{3x Orb of Fusing}` statt "3x Orb of Fusing".
  Betraf 952 der 975 Karten in einem echten Stash und ausschließlich
  Karten — kein anderes Item trägt dieses Markup.
- Rund jede vierzehnte Divination Card blieb ohne Artwork und zeigte den
  generischen Kartenrücken. Der Dateiname wurde aus dem Kartennamen
  gebaut, obwohl die API ihn mitliefert; bei 28 von 373 Kartentypen
  weichen beide voneinander ab ("The Cartographer" heißt auf dem Server
  "TheMapmaker"). Jetzt zählt die Angabe der API.

## [0.5.1] - 2026-08-04

### Behoben

- Datenverlust beim Ab- und Wieder-Anmelden: Wer sich abmeldete und
  danach erneut mit demselben Konto anmeldete, bekam seine gespeicherten
  Truhen- und Charakterdaten nicht zurück — der leere Zustand wurde
  stattdessen über die vorhandene Datei geschrieben. Beim nächsten Start
  wirkte es, als müsse alles neu geladen werden. Die Daten kommen jetzt
  nach dem erneuten Anmelden wieder von der Platte.
- Zusätzlicher Schutz gegen Datenverlust: Die lokale Datendatei wird
  nicht mehr überschrieben, wenn dabei der allergrößte Teil des
  gespeicherten Bestands verlorenginge. Im Zweifel bleibt lieber zu viel
  gespeichert — beide bisherigen Datenverluste entstanden genau so, und
  der Schutz greift unabhängig davon, welcher Programmteil das
  Speichern auslöst.

## [0.5.0] - 2026-08-03

### Hinzugefügt

- Logout: der Konto-Button in der Toolbar öffnet nach dem Login jetzt ein
  Menü mit "Log out", statt einfach nur deaktiviert zu sein. Vorher gab
  es keinen Weg, sich mit einem anderen GGG-Konto anzumelden, ohne den
  gespeicherten Eintrag von Hand aus dem Windows-Anmeldeinformations-
  manager zu löschen. Ein Logout widerruft nur lokal die Anmeldung bei
  PoE-VIEW2 — die Freigabe auf der GGG-Kontoseite bleibt davon
  unberührt, dort lässt sie sich bei Bedarf separat entziehen.
- Cache-Trennung pro Konto: jedes GGG-Konto bekommt jetzt seine eigene
  lokale Datendatei statt einer gemeinsamen. Vorher blieben Stash-Baum,
  Items und Charaktere eines vorherigen Kontos nach einem Kontowechsel
  im Speicher stehen und vermischten sich mit dem neuen. Nichts wird
  dabei gelöscht — jedes Konto behält seinen eigenen Stand, auch beim
  Zurückwechseln. Existiert die kontospezifische Datei noch nicht (z. B.
  gleich nach der Umstellung), wird die alte gemeinsame Datei automatisch
  übernommen, sofern sie zum selben Konto gehört — die alte Datei bleibt
  dabei unverändert erhalten.
- Item-Verlauf: reine Mengenänderungen (z. B. Currency-Stacks) tauchen
  jetzt als eigenes Ereignis auf und wandern dabei ganz nach oben, mit
  Vermerk, wie viel sich geändert hat (z. B. "53 (+3)"). Vorher wurden
  solche Änderungen komplett ignoriert — nur echte Neuzugänge und
  verschwundene Items landeten im Verlauf. Gilt nur für das
  Charakter-Inventar, nicht für Stash-Fächer.
- Eigenes Anwendungssymbol: PoE-VIEW2 hat jetzt ein eigenes Icon in
  Explorer, Taskleiste und Fenstertitel statt des allgemeinen
  Standardsymbols. Es steckt in sieben Größenstufen in der Datei, wobei
  die kleinen Stufen eine bewusst vereinfachte Fassung der Grafik
  verwenden — sonst würde der Runenring bei 16 Pixeln unkenntlich.
- Live-Zonenanzeige in der Toolbar: zeigt die zuletzt aus der Client.txt
  erkannte Zone an — unabhängig davon, ob danach tatsächlich ein Refresh
  folgt (Pause-Modus/Rate-Limit können das weiterhin verhindern). Auch
  eine Diagnose-Anzeige nebenbei: bleibt sie leer, war der Zonen-
  Beobachter entweder deaktiviert oder hat nichts erkannt.

### Behoben

- Der Zonenwechsel-Refresh löste in Wirklichkeit nie aus: die
  Datei-Überwachung von Qt bemerkt neue Zeilen in PoEs Client.txt nicht,
  solange das Spiel läuft. Aufgefallen ist das erst durch die neue
  Zonenanzeige, die dauerhaft leer blieb; die Daten waren trotzdem nie
  veraltet, weil der reguläre getaktete Refresh unabhängig davon
  weiterlief — der Zonenwechsel beschleunigt ihn nur. Die Erkennung
  prüft die Datei jetzt selbst im 2-Sekunden-Takt.
- Ein Liga-Wechsel im Dropdown leerte die Itemliste bisher nicht — der
  zuletzt angezeigte Fach- oder Charakterinhalt der vorherigen Liga blieb
  sichtbar stehen, obwohl keine Auswahl mehr dazu passte. Die Liste wird
  jetzt beim Liga-Wechsel geleert, bis erneut ein Tab oder Charakter
  ausgewählt wird.

## [0.4.0] - 2026-08-03

### Hinzugefügt

- CSV-Export: deutlich breiterer Spaltensatz statt bisher 10 fester
  Spalten — jetzt u. a. Position (Tab/X/Y), Kategorie, alle
  Anforderungen (Level/Str/Dex/Int), Sockets/Links, sämtliche Mod-Arten
  (Implicit/Explicit/Crafted/Enchant/Fractured/Veiled/Utility),
  Influences, Merkmale (Mirrored/Fractured/Synthesised/Veiled/Replica/
  Searing/Tangled), Notiz, Chaos-Wert und Item-ID. Optional zusätzlich
  eine `RawJSON`-Spalte mit dem vollständigen, unveränderten API-Objekt
  je Item — über einen zweiten Dateityp im Speichern-Dialog wählbar,
  bewusst nicht die Voreinstellung (Dateigröße bei großen Exporten).
- Export per Rechtsklick auf ein Item: "Export selected items" (die
  markierten Zeilen, Mehrfachauswahl per Strg-/Umschalt-Klick möglich)
  und "Export visible items" (identisch zum bisherigen Toolbar-Knopf),
  jeweils mit der Anzahl im Menütext. "Export visible items" steht jetzt
  auch im Rechtsklick-Menü des Stash-Baums (auf einem Fach, einem Ordner
  oder im leeren Bereich) und der Charakterliste (mit oder ohne
  Charakter unter dem Cursor) zur Verfügung.
- Der vorgeschlagene CSV-Dateiname nennt jetzt zusätzlich die
  exportierte Item-Anzahl und einen Zeitstempel (z. B.
  `poe-view2-Settlers-Chaos-Orb-12items-2026-08-03_1542.csv`) — vorher
  schlugen "Export selected items" und "Export visible items" aus
  derselben Ansicht denselben Namen vor.
- Mehrfachauswahl im Stash-Baum: Strg-/Umschalt-Klick auf mehrere Fächer
  oder einen Ordner (auch die "Tier N"-Gruppen im Map-Stash) zeigt deren
  Items zusammen an. Zeigt ausschließlich bereits gecachte Items — löst
  nie selbst einen Abruf aus, nicht gecachte Fächer werden in der
  Statuszeile genannt ("3 tabs selected: 2 loaded, 1 never loaded").
  Einzelauswahl eines Fachs verhält sich unverändert, inklusive
  automatischem Nachladen bei Cache-Miss.
- Das Suchfeld wird beim Auswählen eines Stash-Tabs, Ordners oder
  Charakters jetzt automatisch geleert und die globale Suche beendet —
  vorher blieb ein Suchtext stehen und filterte unbemerkt weiter, sobald
  man in eine andere Ansicht wechselte. Die globale Suche selbst bleibt
  von jeder Ansicht aus uneingeschränkt nutzbar.

## [0.3.0] - 2026-08-02

### Behoben

- Ein Spalten-Filter auf der Tab-Spalte (Header-Rechtsklick) überlebte
  bisher den Wechsel von der Charakter- zur Truhen-Ansicht (oder zwischen
  zwei Truhenfächern) — passte der Filterwert dort auf keinen einzigen
  Fach-/Slot-Namen, verschwanden alle Items kommentarlos, ohne sichtbaren
  Hinweis (die Tab-Spalte ist im Einzelfach-View automatisch ausgeblendet,
  der 🔍-Marker also unsichtbar). Ein solcher Filter wird jetzt beim
  tatsächlichen Wechsel der angezeigten Quelle automatisch entfernt.
  Filter auf anderen Spalten (Name, Base, Value, …) bleiben unverändert
  über einen View-Wechsel hinweg erhalten.
- Refresh-Modus "Stash": bereits geladene Remove-only-Fächer (können nur
  schrumpfen, nie wachsen) wurden im Rundlauf wie jedes andere gefüllte
  Fach behandelt und damit unnötig oft neu geladen. Sie kommen jetzt nur
  noch dran, wenn es sonst kein anderes gefülltes Fach gibt — die gleiche
  Nachrangigkeit, die der Auto-Refresh-Modus schon hatte.
- Preis-Anzeige: Ein poe.ninja-Abruf ohne eine einzige Preiszeile (z. B.
  ein transienter Ausrutscher) wurde bislang wie ein normaler Erfolg 6
  Stunden lang gecacht — eine Liga konnte dadurch stundenlang ohne jeden
  Preis dastehen, obwohl poe.ninja längst wieder normal antwortete. Ein
  solches Ergebnis läuft jetzt nach 1 Stunde statt 6 Stunden ab.
  Hinweis: SSF-Ligen (z. B. "Solo Self-Found") werden von poe.ninja
  grundsätzlich nicht getrackt — ohne Spieler-Handel gibt es dort keine
  Handelsaktivität, aus der sich Preise ableiten ließen. Das ist eine
  Grenze der Datenquelle, kein Fehler in PoE-VIEW2.
- "Load All Tabs" wirkte bei großen Truhen eingefroren: Der
  Fortschrittsbalken zählte Truhenfächer, die Arbeit fällt aber pro Abruf
  an. Ein Map-Stash bündelt hunderte Sektionen in einem einzigen Fach —
  die Anzeige stand dadurch über eine Stunde auf derselben Zahl. Der
  Balken läuft jetzt über die tatsächlichen Abrufe, das Label nennt
  zusätzlich das Fach ("Section 128 of 1088 · tab 3 of 519") und eine
  geschätzte Restzeit.
- Unique-Stash: Die selbst vergebenen Fach-Namen ("Ring", "Sceptre", …)
  gingen verloren, sobald das Eltern-Fach erneut geladen wurde — nach
  einem "Load All Tabs"-Lauf hießen dadurch fast alle Unterfächer wieder
  "UniqueStash". Die Namen bleiben jetzt erhalten; bereits betroffene
  Caches füllen sich beim nächsten Laden des Eltern-Fachs wieder auf,
  soweit die Items noch zwischengespeichert sind.
- Unique-Stash: Kinder eines Remove-only-Tabs zeigten nur noch
  "(Remove-only)" statt der Kategorie ("Ring (Remove-only)") — der
  GGG-Suffix im Namensfeld wurde fälschlich als vollständiger Name
  gewertet.
- Rate-Limit-Dashboard zeigt jetzt sofort "(Paused)" neben dem
  Policy-Namen, sobald der Refresh-Modus "Pause" aktiv ist.
- Rate-Limit-Dashboard: der angezeigte Verbrauch je Regel zeigt jetzt immer
  den zuletzt von GGG gemeldeten Rohwert. Reale Header-Logs zeigten, dass
  GGGs Zähler nicht gleitend pro Treffer altert, sondern in Blöcken von
  ~60 Sekunden auf einmal sinkt — die vorherige, feiner gedachte
  Interpolation traf dadurch systematisch daneben. Die tatsächliche
  Warte-Entscheidung war davon nie betroffen und bleibt unverändert
  konservativ.
- Die Refresh-Modi "Single" und "Stash" liefen nach einiger Zeit in eine
  fünfminütige Zwangspause. Ihr gleichmäßiger Takt war so berechnet, dass
  er das Rate-Limit gerade eben nicht reißt — er unterstellte dabei aber,
  der einzige Verbraucher zu sein. Klicks auf noch nicht geladene Fächer,
  Liga-Wechsel und die Abrufe direkt nach dem Programmstart füllen dasselbe
  Kontingent jedoch mit, wodurch die verbleibende Marge von einer einzigen
  Anfrage sofort aufgebraucht war. Der Takt pausiert jetzt selbsttätig,
  sobald das Fenster zu voll ist, und nennt den Grund in der Statuszeile.
- Liga-Wechsel trugen weiterhin zur 300s-Zwangspause bei: der Abruf der
  Fach-LISTE der neu gewählten Liga lief ungebremst, und eine Lücke im
  gerade erst gebauten Rate-Limit-Schutz ließ auch den Refresh-Modus-Takt
  direkt danach ungebremst durch. Beides behoben — der Listen-Abruf
  entfällt jetzt bei zu vollem Fenster (der gecachte Baum bleibt sichtbar),
  und der Refresh-Modus-Schutz greift jetzt auch unmittelbar nach einem
  Liga- oder Modus-Wechsel zuverlässig.
- "Load All Tabs", "Refresh" und der Refresh-Modus-Umschalter blieben ohne
  gültigen Login anklickbar, solange noch ein Daten-Cache aus einer
  früheren Sitzung sichtbar war — der Fortschrittsdialog von "Load All
  Tabs" öffnete sich dann, hing aber für immer bei 0 %, weil der Job vom
  Worker lautlos verworfen wurde. Diese drei Online-Funktionen sind jetzt
  gesperrt, solange kein Login besteht; Stash-Baum, Charakterliste und
  Liga-Auswahl bleiben zum Durchsuchen des Caches weiter nutzbar.

### Hinzugefügt

- Frei konfigurierbare Item-Nachschlagewerke: Über den Settings-Dialog
  (Reiter "External Tools") lassen sich eigene Seiten mit Name und
  URL-Vorlage eintragen, in der `{slug}` durch den Item-Namen ersetzt
  wird. Ein Rechtsklick auf ein Item öffnet die so hinterlegten Seiten.
  Die Liste ist **ab Werk leer** — PoE-VIEW2 bringt bewusst keine fremde
  Seite mit und kontaktiert von sich aus keine; wer einen Eintrag anlegt,
  trifft diese Entscheidung selbst. Der Slug berücksichtigt dabei, dass
  nur Uniques einen eigenständig auffindbaren Namen haben: bei allen
  anderen Seltenheiten wird der Basis-Typ verlinkt statt eines zufällig
  gewürfelten Namens.
- Charakter-Item-Verlauf: ein neues, aufziehbares Panel unterhalb der
  Item-Tabelle protokolliert die letzten 120 Items, die neu im
  Charakter-Inventar aufgetaucht oder daraus verschwunden sind (↑/↓) —
  über alle Charaktere hinweg, unabhängig davon, welcher gerade angezeigt
  wird. Damit lässt sich kurz nachschauen, was man gerade in die Truhe
  gelegt, verkauft oder gehandelt hat. Eigenes, kompaktes Spaltenformat
  (Zeit, Charakter, Ereignis, Icon, Name, Base, Stack, Value);
  standardmäßig auf eine Zeile eingeklappt, per Ziehen am Splitter
  aufziehbar. Rechtsklick/Doppelklick funktionieren wie in der
  Haupttabelle (externe Tools, vergrößerte Ansicht).
- Charakter-Ansicht: Beim Beobachten eines Charakter-Inventars (z. B. per
  Zonenwechsel-Trigger, siehe unten) werden Zeilen, die sich seit dem
  letzten Refresh geändert haben oder neu hinzugekommen sind, türkis
  hervorgehoben. Aus dem Inventar verschwundene Items werden nicht
  sofort entfernt, sondern für einen Refresh-Zyklus grau und
  durchgestrichen angezeigt.
- Optionaler Zonenwechsel-Trigger für den Live-Refresh (Settings-Dialog,
  Reiter "Zone Refresh", standardmäßig AUS): PoE-VIEW2 kann die lokale
  Client.txt des Spiels beobachten (rein lesend, Pfad muss selbst
  eingetragen werden) und lädt die offene Truhe/den Charakter sofort neu,
  sobald PoE einen Zonenwechsel meldet — GGGs Stash-API liefert neue
  Daten offenbar ohnehin erst danach, gezieltes Nachladen spart also
  Rate-Limit-Budget gegenüber reinem Zeit-Takt.
- Neuer Settings-Dialog (⚙-Button in der Toolbar) mit einem Reiter
  "Columns": welche Item-Tabellen-Spalten sichtbar sind und in welcher
  Reihenfolge lässt sich dort per Häkchen und Drag & Drop einstellen,
  zusätzlich zum bisherigen schnellen Ein/Aus-Schalter im
  Header-Rechtsklickmenü. Beide Wege teilen sich denselben gespeicherten
  Stand.
- Fenster lässt sich nicht mehr kleiner als 800x600 ziehen — darunter
  wurden Bedienelemente in der Toolbar (u. a. das Suchfeld) hinter einem
  Overflow-Pfeil versteckt.
- Doppelklick auf ein Item öffnet eine vergrößerte Ansicht: großes Icon
  und der vollständige Property-/Mod-Text ohne die Zeilen-Kürzung des
  kompakten Detail-Panels. Bei Divination Cards zeigt sie das echte
  Karten-Artwork (GGGs eigenes CDN) statt des für jede Karte identischen
  generischen Icons aus der Stash-API, mit einem dekorativen
  Pergament-Rahmen angelehnt an die bekannte Karten-Optik.
- Doppelklick auf einen Charakter öffnet eine Paperdoll: Ausrüstung als
  Puppenlayout (Helm, Waffen, Rüstung, Ringe, Gürtel, Handschuhe, Stiefel,
  Flaschen, ggf. Waffentausch-Set/Trinket) statt flacher Tabellenzeilen,
  inklusive Liste der Jewels im Passiv-Baum. Klick auf einen Slot zeigt das
  Item im Detail-Panel.
- Item-Tabelle startet jetzt voreingestellt aufsteigend nach Wert sortiert
  statt in roher API-Reihenfolge — Items mit unbekanntem oder geringem
  Preis ("wahrscheinlich Schrott") gruppieren sich dadurch von selbst oben.
  Ein Klick auf eine andere Spalte überschreibt die Voreinstellung wie
  jede normale Sortierung.
- Rate-Limit-Dashboard: jede Regel zeigt jetzt zusätzlich eine grobe
  Schätzung, wann der Zähler das nächste Mal sinkt ("12/30 · 300 s · next
  in ~2:19", immer mit "~" — GGGs Zähler sinkt blockweise statt gleitend
  pro Treffer, sobald zwei Absenkungen beobachtet wurden, ist ihr
  ungefährer Rhythmus gelernt). Kurz nach dem Start kann bauartbedingt
  minutenlang nichts sinken — ohne diese Angabe sah der stillstehende
  Zähler wie ein Hänger aus.
- "Load All Tabs" zeigt im Fortschrittsdialog einen Sekunden-Countdown bis
  zum nächsten Abruf ("Next tab in 8s") und, falls das Rate-Limit gerade
  bremst, dessen Restzeit statt scheinbaren Stillstands. Zusätzlich springt
  der Stash-Baum jeweils auf das gerade abgerufene Fach und klappt es auf.
- Neuer Refresh-Modus **Pause**: keinerlei Hintergrund-Anfragen. Manuelle
  Klicks, die ⟳-Buttons im Baum und "Load All Tabs" funktionieren
  unverändert und bekommen das volle Rate-Limit-Budget.
- Log: jede Rate-Limit-Antwort schreibt jetzt zusätzlich eine Zeile mit den
  rohen X-Rate-Limit-Werten je Regel plus dem gelernten Absenkungs-Takt.
  Diese Rohdaten haben belegt, dass GGGs Zähler blockweise statt gleitend
  sinkt, siehe FALLSTRICKE_UND_WORKAROUNDS.md #45.
- Preis-Anzeige über poe.ninja: neue **Value**-Spalte in der Item-Tabelle
  (Chaos-Wert × Stack, Anzeige in Chaos oder Divine je nach Höhe) sowie
  Gesamtwert der sichtbaren Items in der Statuszeile. Umfasst Currency,
  Fragmente, Uniques (inkl. 5-/6-Link-Preise), Gems (exakt nach
  Level/Qualität/Corrupted), Divination Cards, Scarabs, Essences, Fossils
  u. a. — bewusst ohne Rare-Item-Basispreise. Unbekannte Preise bleiben
  leer statt 0; Items unter einem Chaos werden dezent abgeblendet. Preise
  werden pro Liga bis zu 6 Stunden gecacht.
- `Item.sockets`/`Item.max_links` im Datenmodell (Grundlage der
  Link-genauen Unique-Preis-Zuordnung).
- Neue **Base**-Spalte in der Item-Tabelle (`item.baseType`, z. B. "Sun
  Plate", "Crimson Jewel") — anders als Name bei Uniques/Rares immer die
  reine Item-Basis statt eines Fantasienamens.
- Item-Detail-Panel zeigt jetzt Itemlevel, Charakter-Levelanforderung und
  Attributs-Anforderungen (Str/Dex/Int) sowie eine "Unidentified"-Markierung
  für unidentifizierte Items (neben "Corrupted").
- **Regex-Suche** (Umschalter ".*" neben dem Suchfeld, standardmäßig an):
  Die Suche versteht jetzt reguläre Ausdrücke wie PoEs eigene Truhensuche.
  Sockets stehen dafür in derselben Schreibweise im Suchindex wie im Spiel
  ("R-R-G"), sodass auf poe.re zusammengeklickte Muster unverändert
  funktionieren — etwa `r-r-g|r-g-r|g-r-r` für einen 3-Link mit zwei roten
  und einem grünen Socket oder `(-\w){5}` für 6-Links. Ein unfertiges
  Muster fällt still auf die normale Textsuche zurück.

## [0.2.0] - 2026-07-29

### Hinzugefügt

- Refresh-Modus-Dropdown (Auto / Single / Stash) in der Toolbar: Single
  hält gezielt die aktuell gewählte Zeile aktuell, Stash zyklisiert durch
  die ganze Truhe — beide in einem gleichmäßigen, aus den echten
  Rate-Limit-Regeln abgeleiteten Takt statt eines Bursts. Stash bevorzugt
  gefüllte Fächer, hängt aber nach jeder vollständigen Runde durch diese
  automatisch einen Check für das nächste noch leere Fach an (Häufigkeit
  passt sich an die Truhengröße an) — reihum der Fächerreihenfolge nach,
  sodass ein im Spiel nach vorne verschobenes Fach automatisch schneller
  wieder drankommt.
- Sichtbarer Countdown bis zum nächsten Auto-Refresh-Tick bzw. der Grund,
  warum er gerade pausiert (Rate-Limit, Token, archivierte Liga, …).
- Stash-Baum: Name-Spalte skaliert automatisch mit dem Panel, Anzahl- und
  Status-Spalte bleiben dadurch immer sichtbar.
- Stash-Baum: Kontextmenü bietet jetzt "Expand All"/"Collapse All" für
  den ganzen Baum, unabhängig vom angeklickten Fach.
- Stash-Baum: neue Pos.-Spalte zeigt die tatsächliche Position eines
  Fachs in der Truhen-Reihenfolge (leer bei Ordnern/Gruppen) — ein
  Zeilenheader-Äquivalent für Bäume, die (anders als die ItemList) keinen
  eigenen vertikalen Header kennen.
- Stash-Baum: Name-Spalte geladener Fächer wird nach Datenalter
  abgeblendet (aktuell < 1h normal, < 3h leicht, älter deutlicher),
  damit veraltete Fächer sofort auffallen. Das zuletzt aktualisierte Fach
  ist zusätzlich türkis markiert, bis das nächste Fach an der Reihe ist.
- Der Stash-Modus lädt nach jeder vollständigen Runde durch die Truhe
  zusätzlich einmal die Fach-**Liste** still nach — Umsortierungen, neue
  oder entfernte Fächer im Spiel werden dadurch automatisch erkannt, ohne
  auf einen manuellen Refresh oder Liga-Wechsel zu warten.
- Typ-Filter-Symbole (Toolbar) reagieren jetzt auf drei Gesten statt nur
  simplem An/Aus: ein Klick zeigt nur diesen einen Typ, Strg+Klick
  schaltet gezielt einen weiteren Typ dazu oder wieder raus, und
  Strg+Umschalt+Klick sowie Doppelklick zeigen wieder alle Typen.
- Summe der Stack-Größe der gerade sichtbaren (gefilterten) Items in der
  Statuszeile — reagiert live auf Suche, Spalten- und Typ-Filter. Erscheint
  nur, wenn genau ein Item-Name sichtbar ist (sonst wäre die Summe über
  verschiedene Item-Typen hinweg bedeutungslos).

### Geändert

- Oberfläche und README vollständig auf Englisch umgestellt (internationale
  Zielgruppe). Code-Kommentare und interne Doku bleiben Deutsch.
- Auto-Refresh reserviert nur noch 10 % statt 50 % des Rate-Limit-Budgets
  für manuelle Klicks.
- Ein Klick auf ein Fach im Single-/Stash-Modus löst keinen sofortigen
  Extra-Request mehr aus, sondern stellt das Fach an den Anfang der
  Abarbeitungsliste — es ist damit beim nächsten regulären Takt dran.
  Das kostet ein paar Sekunden, hält die Anfragerate aber konstant.
- "Load All Tabs" beginnt jetzt mit den ältesten bzw. noch nie geladenen
  Fächern statt mit der zufälligen Truhen-Reihenfolge — bricht man vorzeitig
  ab, sind die dringendsten Fächer schon durch.
- Stash-Baum standardmäßig breiter (340 statt 260px), damit Name-, Anzahl-,
  Status- und Pos.-Spalte ohne manuelles Nachziehen sichtbar sind;
  Fensterbreite entsprechend erhöht, damit die Toolbar-Suche nicht hinter
  "…" verschwindet.

### Behoben

- Rate-Limit-Dashboard und der Auto-Refresh-Zähler ("X von Y Stash-Tabs")
  konnten dauerhaft veraltet bzw. bei 0 hängen bleiben, obwohl im
  Hintergrund weiter aktualisiert wurde.
- Der gleichmäßige Refresh-Takt konnte kurzzeitig mit der Rate-Limit-Policy
  eines fremden Endpunkts statt der eigenen rechnen.
- Beim Programmstart lief ohne gültiges Token trotzdem eine Stash-Abfrage
  los und scheiterte mit HTTP 401. Ein solcher selbstverschuldeter 401
  verwarf zudem das gespeicherte Token, was einen erneuten Browser-Login
  erzwingen konnte.
- "Load All Tabs" lief nach rund 29 Fächern in die 300-Sekunden-
  Zwangspause. Es lädt jetzt im gleichmäßigen Takt (~11s pro Fach) einmal
  durch die ganze Truhe; der Refresh-Modus pausiert solange.
- Map- und Unique-Stash-Tabs wurden bei der Positionsnummer übergangen:
  sie selbst bekamen keine, während jede ihrer internen Sektionen eine
  eigene verbrauchte und alle folgenden Fächer verschob (in einer echten
  Truhe 923 statt 391 Positionen). Gezählt wird jetzt, was in der
  Truhen-Leiste tatsächlich einen Platz belegt.
- Derselbe Zähl-Fehler betraf auch den Auto-Refresh-Zähler in der
  Statuszeile ("X of Y stash tabs updated") — Y zeigte die aufgeblähte
  Zahl ladbarer Einheiten (939) statt der tatsächlichen Fächer-Anzahl.
- Die Reihenfolge im Stash-Baum wich sichtbar von der im Spiel ab: Fächer,
  die im Spiel in einem Ordner liegen, standen auf der obersten Ebene und
  schoben sich zwischen die echten Fächer, während die Ordner leer blieben
  (in einer echten Truhe 165 statt 44 Einträge oben). Ordner-Inhalte hängen
  jetzt in ihrem Ordner, auch ohne ihn vorher anzuklicken.
- Nach dem Öffnen eines Ordners konnten dessen Fächer doppelt im Baum
  stehen — einmal oben, einmal im Ordner (in einer Liga 47 Fächer).
- Und ein drittes Mal denselben Fehler: der Fortschrittsbalken von
  "Load All Tabs" zeigte z. B. "58/561" statt "58/391" — mehrere
  Map-/Unique-Sektionen desselben Fachs zählten als mehrere Tabs statt
  als einer.
- Der Stash-Modus konnte sich in eine endlose Kette von 300-Sekunden-
  Zwangspausen aufschaukeln: nach einer Pause feuerten zwei Requests
  direkt hintereinander, was die nächste Pause auslöste. Der Takt zählt
  jetzt ab dem Eintreffen der Antwort statt ab dem Absenden und hält
  zusätzlich einen Request Sicherheitsabstand zur Sperrschwelle.
- Die Suche fand Implicit-Mods nicht — nur explicitMods flossen in den
  Suchindex ein, obwohl implicitMods im Datenmodell längst vorhanden war.
- Die Suche filterte bei jedem Tastendruck sofort — bei einem liga-weiten
  Aggregat mit mehreren zehntausend Items (z. B. "All Tabs" oder "*")
  spürbar langsam. Der Zeilen-Filter läuft jetzt gedämpft (350ms nach dem
  letzten Tastendruck).
- Die neue Stack-Summen-Anzeige (siehe oben) konnte bei einer Suche über
  ein liga-weites Aggregat mit stark verstreuten Treffern eine
  Zwangspause von mehreren Minuten auslösen — pro betroffener Zeile lief
  eine eigene Neuberechnung über die komplette sichtbare Menge statt
  einmal pro Sucheingabe.
- Bei sehr großen Ligen (deutlich mehr Fächer/Items als üblich) baute die
  Suche beim ersten Tastendruck das komplette ungefilterte Aggregat auf,
  bevor überhaupt gefiltert wurde — je nach Größe mehrere Sekunden
  Verzögerung, die kein Dämpfer beheben konnte. Oberhalb von 50.000 Items
  läuft die Suche jetzt "on demand": Sanduhr statt Live-Filterung, das
  Ergebnis erscheint, sobald man kurz aufhört zu tippen.

## [0.1.0] - 2026-07-25

Erste veröffentlichte Version.

### Hinzugefügt

- Login per OAuth2 (PKCE) direkt gegen die offizielle GGG-API, Access-
  Token im Windows Credential Manager.
- Rate-Limit-Manager mit Live-Dashboard (Regeln, Auslastung, Sperren).
- Stash-Baum mit Ordnern, Spezial-Tabs (Map-/Unique-Stash) automatisch
  nach Sektion bzw. Kategorie gruppiert.
- Item-Tabelle mit Icon, Herkunfts-Fach, Position (Tab-Nummer und
  Gitter-Koordinate), Name, Typ, Level, Qualität, Stack-Größe, iLvl,
  Anforderungen (Level, Str, Dex, Int) und Mods.
- Spalten-Filter mit Vergleichsausdrücken per Rechtsklick auf den
  Spaltenkopf.
- Liga-weite Suche über alle geladenen Fächer und Charaktere, mit `*` als
  Platzhalter für den vollständigen Export.
- Typ-Filter für Normal, Magic, Rare, Unique, Gem, Currency, Divination
  Card und Sonstige als farbige Checkboxen.
- Charakter-Ansicht: Ausrüstung und Inventar in derselben Tabelle wie
  Stash-Items, mit eigenem Auto-Refresh und manuellem Aktualisieren.
- CSV-Export der aktuell sichtbaren, gefilterten Items.
- Automatischer Hintergrund-Refresh für das geöffnete Fach oder den
  angezeigten Charakter, ergänzt um einen langsamen Durchlauf über die
  übrigen Fächer, ohne das Rate-Limit-Budget für manuelle Abfragen
  aufzubrauchen.
- Offline-Betrieb: zeigt bei GGG-Wartung oder fehlender Verbindung den
  zuletzt bekannten Cache-Stand, sichtbar als solcher markiert.
- Erkennung archivierter Ligen, um Datenverlust durch Abrufversuche gegen
  nicht mehr erreichbare Liga-Endpunkte zu vermeiden.
- Persistenter Daten-Cache über Neustarts hinweg sowie Icon-Cache.
- Rohdaten-Viewer je Stash-Tab.

Die technischen Hintergründe einzelner Entscheidungen stehen in
[FALLSTRICKE_UND_WORKAROUNDS.md](FALLSTRICKE_UND_WORKAROUNDS.md).

[Unveröffentlicht]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.15.1...HEAD
[0.15.1]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.12.1...v0.13.0
[0.12.1]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.12.0...v0.12.1
[0.12.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.11.2...v0.12.0
[0.11.2]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.11.1...v0.11.2
[0.11.1]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.11.0...v0.11.1
[0.11.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/peterm2024/PoE-VIEW2/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/peterm2024/PoE-VIEW2/releases/tag/v0.1.0
