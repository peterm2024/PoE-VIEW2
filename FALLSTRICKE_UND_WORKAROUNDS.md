# Fallstricke und Workarounds

Dieses Dokument hält die technischen Hürden fest, die bei der Entwicklung
von PoE-VIEW2 aufgetreten sind, samt Ursache und Lösung. Es dient als
Nachschlagewerk und soll verhindern, dass bereits verstandene Probleme ein
zweites Mal analysiert werden müssen.

---

## 1. Rate-Limit-Header: Regel und Verbrauch dürfen nicht per Array-Position gematcht werden

**Problem:** Ein früher Prototyp ordnete `X-Rate-Limit-Account` (Regeln, `Max:Fenster:Sperre`) und `X-Rate-Limit-Account-State` (Verbrauch, `Aktuell:Fenster:RestSperre`) anhand ihrer Position im jeweiligen komma-getrennten Array einander zu. Das führte zu einem falschen Current/Max-Mapping, sobald GGG die Einträge in den beiden Headern unterschiedlich sortiert.
**Ursache:** Die API garantiert keine identische Reihenfolge in beiden Headern. Stabiler gemeinsamer Schlüssel ist allein die Fenstergröße im zweiten Feld.
**Lösung:** In `poe_view/api/rate_limiter.py::_parse_group` wird der State-String zuerst nach Fenstergröße indexiert (`usage_by_window: dict[int, tuple[current, lock_rest]]`), dann werden die Regeln über genau diesen Schlüssel nachgeschlagen — nie über Listenposition. Regressionstest: `tests/test_rate_limiter.py::test_parse_matches_state_by_window` sendet die State-Einträge absichtlich in vertauschter Reihenfolge.

---

## 2. Liga-Namen mit Leerzeichen brechen unkodierte URL-Pfade

**Problem:** Liga-IDs wie `SSF Ruthless` enthalten ein Leerzeichen. Ein roh eingesetzter Pfad (`/stash/SSF Ruthless`) ist eine ungültige bzw. von manchen HTTP-Stacks anders interpretierte URL.
**Ursache:** Der Liganame wurde unkodiert an die URL gehängt. Das funktionierte in vielen Fällen zufällig, war aber fragil.
**Lösung:** `PoeApiClient.get_stashes`/`get_stash` encodieren Liga-Namen und Stash-IDs grundsätzlich per `urllib.parse.quote`, bevor sie in den Pfad eingesetzt werden.

---

## 3. Private Kontakt-E-Mail landete in einer Doku-Datei und wurde gepusht

**Problem:** Beim Dokumentieren der API-Notizen wurde ein User-Agent-String aus dem Quellmaterial übernommen, der eine private E-Mail-Adresse enthielt, und mitsamt Commit gepusht. Erst danach fiel auf, dass die Adresse damit dauerhaft in der öffentlich einsehbaren Git-Historie stand.
**Ursache:** Quellmaterial wurde direkt in eine committete Datei übertragen, ohne vorher personenbezogene Daten durch Platzhalter zu ersetzen.
**Lösung:**
1. Datei bereinigt (E-Mail durch `<kontakt-e-mail>`-Platzhalter ersetzt), der betroffene Commit per `git reset --soft HEAD~1` + Neu-Commit ersetzt und mit `git push --force-with-lease` überschrieben.
2. Verifikation über die komplette Historie: `git log --all -p | grep <lokaler-teil-der-e-mail>` muss null Treffer liefern. Das ist seither fester Schritt vor jedem Push, sobald Personenbezug im Spiel sein könnte.
3. **Regel:** Kontaktdaten (E-Mail etc.) werden nie direkt in Dateien geschrieben, sondern ausschließlich als `<platzhalter>` dokumentiert und zur Laufzeit aus der lokalen, gitignorten `.env` gelesen (`config.CONTACT_EMAIL`, siehe `poe_view/config.py`).

**Nachtrag (Release-Vorbereitung):** Die Regel gilt unverändert für private Adressen. Seit der Veröffentlichung steht in `config.DEFAULT_CONTACT_EMAIL` jedoch eine feste Adresse im Code, ein eigens für dieses Projekt angelegter Alias ohne Personenbezug. Grund: GGG verlangt den Kontakt zur Identifikation der Anwendung, nicht des Endnutzers (siehe ARCHITEKTUR.md §7.1), und Nutzer einer fertigen `.exe` sollen nichts konfigurieren müssen. Präziser formuliert lautet die Regel damit: personenbezogene Kontaktdaten gehören nie ins Repository, eine zweckgebundene Projektadresse dagegen schon.

---

## 4. `QT_QPA_PLATFORM=offscreen` für automatisierte Smoke-Tests unter Windows

**Problem:** Ein Skript, das `MainWindow` instanziiert und ohne sichtbares Fenster wieder beendet (z. B. für CI oder einen schnellen Start-Check), scheitert auf einem System ohne aktive Desktop-Session bzw. würde sonst ein echtes Fenster aufploppen lassen.
**Lösung:** Umgebungsvariable `QT_QPA_PLATFORM=offscreen` vor dem Start setzen (PowerShell: `$env:QT_QPA_PLATFORM = "offscreen"`). Qt rendert dann ohne echtes Display; `QApplication`, Worker-Start/-Stop und Signal-Verdrahtung lassen sich so ohne Klick-Interaktion prüfen. Zusätzlich `PYTHONPATH` auf das Projektverzeichnis setzen, wenn das Test-Skript außerhalb des Projekts liegt (z. B. im Scratchpad-Ordner) — sonst schlägt `import poe_view` mit `ModuleNotFoundError` fehl.

---

## 5. `MainWindow.close()` vor `app.exec()` kann mit ungeprüftem `False` von `QThread.wait()` zu hartem Prozessabsturz führen

**Problem:** Ein Offscreen-Testskript rief `win.close()` auf, bevor die Qt-Event-Loop (`app.exec()`) überhaupt gestartet war, und beendete das Skript danach direkt. Der Python-Prozess endete mit Exit-Code 9 statt 0 — ohne sichtbaren Traceback.
**Ursache:** `closeEvent` ruft `self.worker.stop()` und `self.worker.wait(3000)` auf, ignoriert aber den Rückgabewert. Läuft der `ApiWorker`-Thread zu diesem Zeitpunkt noch (z. B. weil `BootstrapJob` — Zugriff auf den Windows Credential Manager via `keyring` — noch nicht durch war), liefert `wait()` `False`, der Thread lebt beim Prozessende weiter, und Qt beendet den Prozess hart, sobald es einen noch laufenden `QThread` beim Interpreter-Shutdown bemerkt.
**Lösung:** Zwei Ebenen. (1) In Test-/Diagnose-Skripten den Worker explizit stoppen und den Rückgabewert von `wait()` prüfen (`assert win.worker.wait(5000)`), statt sich auf `close()` allein zu verlassen. (2) `MainWindow.closeEvent` (`poe_view/ui/main_window.py`) prüft den Rückgabewert jetzt selbst: liefert `wait(3000)` `False`, wird geloggt und `terminate()` als Fallback aufgerufen, statt den Thread stillschweigend weiterlaufen zu lassen.

---

## 6. Unit-Tests, die `MainWindow()` instanziieren, lösten unbemerkt echte (authentifizierte) API-Calls aus

**Problem:** Ein Offscreen-Smoke-Test, der einen Refresh-Button-Klick simulierte, zeigte im Log einen echten `HTTP 404`-Fehler von `api.pathofexile.com` — obwohl das Skript keinerlei echte Netzwerk-Interaktion beabsichtigte. Bei näherem Hinsehen: **jeder** pytest-Test in `test_main_window_helpers.py`, der `MainWindow()` konstruiert, hatte dasselbe Problem, nur unauffälliger (kein sichtbarer Fehler, da `/profile` normalerweise erfolgreich antwortet).
**Ursache:** `MainWindow.__init__` submitted beim Start unbedingt einen `BootstrapJob`. Dieser ruft `token_store.load_token()` auf — und weil auf der Entwickler-Maschine nach dem echten interaktiven Login ein gültiges Token im Windows Credential Manager liegt, lief der komplette `_bootstrap()`-Pfad durch: `client.set_token(...)` gefolgt von einem echten `client.get_profile()`-Request. Jeder Testlauf verbrauchte damit unbemerkt reales Rate-Limit-Budget des echten Accounts und hing von einer Internetverbindung ab — ein klassisches Test-Isolations-Leck, das nur auffällt, wenn zufällig ein Request fehlschlägt oder man explizit den Netzwerkverkehr beobachtet.
**Lösung:** Autouse-Fixture in `tests/conftest.py` (`_isolated_local_state`), die `token_store.load_token` für die gesamte Testsession auf `lambda: None` patcht (später um denselben Trick für `data_cache._CACHE_FILE` erweitert, siehe unten). Damit bricht `_bootstrap()` immer harmlos mit `login_required` ab, unabhängig davon, ob auf der jeweiligen Maschine ein echtes Token vorliegt. **Regel:** Tests dürfen niemals von echtem lokalem State (Credential Manager, Cache-Dateien) oder echten Netzwerk-Calls abhängen — auch nicht "zufällig, weil gerade ein Token da ist". Bei jeder Komponente, die beim Erzeugen automatisch Hintergrund-Aktionen auslöst (hier: ein QThread, der sofort einen Job submitted), prüfen, ob diese Aktionen in Tests abgeschnitten werden müssen.

---

## 7. API-Farben direkt als Textfarbe verwendet — auf dunklem Grund teilweise unlesbar

**Problem:** Screenshot zeigte mehrere Stash-Tab-Zeilen im Navigationsbaum, deren Text praktisch unsichtbar war (dunkler Text auf dunklem Grund im Windows-Dark-Mode), zusätzlich zu abgeschnittenen Namen ("KRN…", "Cha…").
**Ursache:** Zwei getrennte Bugs, die zusammen das Bild ergaben. (1) `StashTree._build_node` setzte `node.setForeground(0, QBrush(QColor(stash.colour)))` — die von der GGG-API gelieferte, vom User frei wählbare Tab-Farbe wurde ungeprüft als Textfarbe übernommen. Einige User wählen sehr dunkle Farben (z. B. `#000000`, `#1a1a1a`) für ihre Tabs, die im (systemweiten) Dark-Mode praktisch mit dem Zeilenhintergrund verschmelzen. (2) Der Baum hatte `setHeaderHidden(True)` — ohne sichtbaren Header lässt sich die Namensspalte nicht per Maus verbreitern, und ohne explizites `QHeaderView.ResizeMode.Stretch` blieb sie auf einer schmalen Standardbreite.
**Lösung:** (1) Die Tab-Farbe wird jetzt als kleines 12×12-Icon-Quadrat vor dem Namen gezeichnet (`_colour_swatch()`, gerendert per `QPainter` auf ein `QPixmap`), nie mehr als Textfarbe — der Text bleibt immer in der normalen (Theme-abhängig garantiert lesbaren) Vordergrundfarbe. **Regel:** Von einer externen API gelieferte, frei wählbare Farben nie ungeprüft als Textfarbe verwenden — nur als Hintergrund/Icon/Rahmen, wo fehlender Kontrast höchstens unschön, aber nie unlesbar ist. (2) Header eingeblendet (`setHeaderLabels(["Name", "", ""])`) und Namensspalte auf `QHeaderView.ResizeMode.Stretch` gesetzt. **Das war noch nicht die vollständige Lösung** — siehe #9: `Stretch` füllt zwar automatisch den Platz, verhindert aber laut Qt-Doku genau das manuelle Ziehen, das eigentlich das Ziel war.

---

## 8. Genereller Status-Text wurde von einem generischen "Bereit" sofort überschrieben

**Problem:** Nach dem Laden eines Stash-Tabs AUS DEM INTERNET stand der Tab-Name inkl. Item-Anzahl nicht mehr in der Info-Leiste — erst nach erneutem Anklicken (Cache-Treffer) blieb der Text stehen.
**Ursache:** `ApiWorker._dispatch()` emittierte am Ende jedes Jobs unbedingt `self.status.emit("Bereit")` — auch direkt nach `stash_items_loaded`, dessen UI-Handler (`_show_items`) gerade erst die spezifische Meldung "Currency 1: 45 Items" gesetzt hatte. Cross-Thread-Qt-Signale werden FIFO in Absende-Reihenfolge auf dem Main-Thread verarbeitet — das "Bereit" kam garantiert als Letztes an und gewann. Bei einem Cache-Treffer (Klick auf einen bereits geladenen Tab) läuft dagegen gar kein Job, also auch kein nachträgliches "Bereit" — der Text blieb dort korrekt stehen, was die Diagnose zunächst verschleierte ("nur beim ersten Laden kaputt, beim zweiten Klick nicht" wirkte zufällig statt systematisch).
**Lösung:** Zwei Signale statt einem. `busy_changed(bool)` (neu) steuert ausschließlich den Statusleisten-Spinner, emittiert in `run()` per `try/finally` rund um jeden Job — unabhängig vom Ergebnis. `status(str)` bleibt reiner Verlaufstext; das abschließende `"Bereit"` gibt es nur noch in den Fällen, deren Ergebnis-Handler in der UI selbst keinen spezifischeren Text setzt. **Regel:** Ein einzelnes Signal für zwei unterschiedliche Zwecke (hier: "zeig Text an" + "ist noch was am Laufen") führt fast zwangsläufig zu genau dieser Art Race — sobald ein Konsument den generischen Teil ("Bereit"/"idle") als Fallback nutzt, überschreibt er jeden spezifischeren Konsumenten, der dasselbe Signal für Inhalte nutzt.

---

## 9. `QHeaderView.ResizeMode.Stretch` verhindert manuelles Spalten-Resizing

**Problem:** Rückmeldung nach dem Fix aus #7: "Die Spalten lassen sich leider immer noch nicht verbreitern" — obwohl der Header jetzt sichtbar war.
**Ursache:** Laut Qt-Dokumentation zu `QHeaderView::ResizeMode`: Bei `Stretch` "the size cannot be changed by the user or programmatically" — die Spalte füllt zwar automatisch den verfügbaren Platz, lässt sich aber explizit nicht mehr per Maus (oder Code) verbreitern/verschmälern. Das war exakt das Gegenteil dessen, was in #7 beabsichtigt war.
**Lösung:** Namensspalte auf `QHeaderView.ResizeMode.Interactive` umgestellt (das ist der Modus, der Maus-Dragging erlaubt) mit einer großzügigen initialen Breite (`setColumnWidth`). Verzicht auf automatisches Auto-Fill-Verhalten zugunsten von User-Kontrolle — deckt sich mit dem expliziten Nutzerwunsch. **Regel:** `Stretch` und "vom User verbreiterbar" schließen sich in Qt gegenseitig aus — vor der Wahl des Resize-Modes klären, ob Auto-Fill oder manuelle Kontrolle wichtiger ist, beides gleichzeitig geht pro Spalte nicht.

---

## 10. Hintergrund-Auto-Refresh hätte Ergebnisse der FALSCHEN Liga zuordnen können

**Problem:** Beim Bau des Hintergrund-Auto-Refreshers (lädt periodisch einen veralteten Stash-Tab neu, ohne dass der Nutzer etwas tut) fiel auf: `MainWindow._on_stash_items` ordnete das Ergebnis eines `FetchStashItemsJob` bisher immer `self._current_league` zu — also der Liga, die im UI GERADE aktiv ist, nicht der Liga, für die der Job ursprünglich gestartet wurde. Solange jeder Job aus einem direkten Nutzerklick entstand, fiel das nie auf (Klick → Job → Ergebnis, alles quasi synchron, die Liga wechselt dazwischen praktisch nie). Ein Hintergrund-Job kann aber problemlos mehrere Sekunden im Rate-Limit-Warteschlangen hängen — genug Zeit, damit der Nutzer zwischenzeitlich die Liga im Dropdown wechselt. Das Ergebnis wäre dann in den Item-/Zeitstempel-Cache der NEUEN (inzwischen aktiven) Liga geschrieben worden, obwohl es zur ALTEN Liga gehört.
**Ursache:** `FetchStashItemsJob` trug die Ziel-Liga zwar schon immer als Feld (`job.league`), aber das `stash_items_loaded`-Signal reichte sie nie an den Main-Thread durch — der Handler musste sich auf den impliziten, zum Empfangszeitpunkt aktuellen `self._current_league` verlassen.
**Lösung:** Signal-Signatur um `league` erweitert (`stash_items_loaded = Signal(str, str, str, object, bool)` — league, stash_id, name, items, silent). `_on_stash_items` schreibt Items/Zeitstempel jetzt immer unter der aus dem Signal übergebenen `league` in den Cache, aktualisiert die sichtbare Baum-/Tabellen-Anzeige aber nur noch, wenn diese `league` mit der GERADE aktiven übereinstimmt. **Regel:** Ergebnis-Signale, deren zugehöriger Job Zeit im Hintergrund verbringen kann (Queue, Rate-Limit-Wartezeit), dürfen sich beim "wohin gehört das Ergebnis"-Routing nie auf veränderlichen UI-Zustand zum Empfangszeitpunkt verlassen — die Zuordnung muss immer aus dem Job/Signal selbst kommen, der zum Startzeitpunkt eingefroren wurde.

---

## 11. Zwei Spalten für "geladen?" und "neu laden" waren redundant — die Zustände schließen sich aus

**Problem:** "eigentlich benötigen wir im Stash-Tree nur entweder das Download-Symbol oder das Refresh-Symbol." Der Baum hatte bis dahin zwei Spalten: einen ⬇-Marker ("noch nicht geladen") und daneben immer einen ⟳-Button, unabhängig vom Ladezustand.
**Ursache:** Die beiden Spalten waren beim ursprünglichen Bau unabhängig voneinander entstanden (der Marker kam zuerst, der Button wurde später ergänzt), ohne zu bemerken, dass ein Tab nie beide Informationen gleichzeitig braucht: entweder er wurde noch nie geladen (⬇ reicht als Hinweis) oder er wurde geladen (dann ist "neu laden" die einzig sinnvolle Aktion).
**Lösung:** Beide Spalten zu einer verschmolzen (`stash_tree.py::_set_status`). Nie geladen → reiner ⬇-Text. Mindestens einmal geladen → ⟳-Button, dessen Beschriftung zugleich das Alter der Daten trägt ("⟳ heute" / "⟳ vor 3d", `format_age()`) — das war gleichzeitig der Aufhänger für den in #10 beschriebenen Hintergrund-Auto-Refresher, der genau dieses Alter als Auswahlkriterium nutzt.

---

## 12. Neues Persistenz-Feld ohne Migration — Bestandsdaten blieben dauerhaft im "nie passiert"-Zustand

**Problem:** Direkt nach dem Deployment der Alters-Anzeige/des Auto-Refreshs (#10/#11) meldete der Nutzer: Im Stash-Tree erscheint immer nur der ⬇-Pfeil ("nie geladen"), auch bei Tabs, deren Items sichtbar aus dem Cache angezeigt werden. Zusätzlich tat der Auto-Refresher auf der echten Maschine schlicht nichts — obwohl alle 65 Tests grün waren und ein End-to-End-Smoke-Test das Feature bestätigt hatte.
**Ursache:** Das Feature hängte alles an das neue Cache-Feld `last_loaded` (Zeitstempel je Tab), das nur bei einem NEUEN Ladevorgang geschrieben wird. Die bereits existierende `data-cache.json` des Nutzers stammte von vor dem Feature und enthielt das Feld nicht — alle vorhandenen Tabs galten damit als "nie geladen". Fatal daran: Ein Klick auf so einen Tab ist ein Cache-Treffer (`_on_stash_selected` zeigt die Items an, OHNE zu fetchen) — es gab also keinen Weg, auf dem Bestands-Tabs jemals einen Zeitstempel bekommen hätten. Gleiches Loch beim Auto-Refresher: `_pick_auto_refresh_candidate` betrachtet nur Tabs MIT Zeitstempel als Kandidaten → auf Bestandsdaten null Kandidaten → Feature de facto tot. Die Tests haben das nicht erwischt, weil sie ausnahmslos Daten im NEUEN Format konstruierten — der einzige real existierende Altbestand lag auf dem Rechner des Nutzers.
**Lösung:** Migrations-Backfill in `data_cache.load()` (`_backfill_last_loaded`): Tabs mit gecachten Items, aber ohne Zeitstempel, bekommen die mtime der Cache-Datei als Zeitstempel — die Daten sind höchstens so alt wie deren letzter Schreibvorgang, das ist als konservative Schätzung genau richtig. Zusätzlich zeigt jetzt ein Zähler in der Statusleiste ("Auto-Refresh: X von Y Stash-Tabs aktualisiert") sichtbar an, ob und wieviel der Hintergrund-Refresher tatsächlich arbeitet. **Regel:** Wenn ein neues Persistenz-Feld eingeführt wird, dessen FEHLEN die Logik als "ist nie passiert" interpretiert, braucht es zwingend (a) eine Migration für Bestandsdaten und (b) mindestens einen Test, der eine Datei im ALTEN Format lädt — "alte Datei crasht nicht" (das war bereits getestet) reicht nicht, sie muss auch semantisch korrekt interpretiert werden.

---

## 13. Spezial-Tabs blieben leer: alter "0 Items"-Cache-Eintrag blockierte die Kinder-Entdeckung dauerhaft

**Problem:** Nach dem Ausrollen der Spezial-Tab-Unterstützung (MapStash/UniqueStash → Unter-Tabs): "Der Map-Stash funktioniert noch nicht, der Unique-Stash funktioniert bei einigen." Der Nutzer fand selbst heraus, dass ein manueller Klick auf den ⟳-Button des Tabs das Problem behob ("musste erst aktualisieren").
**Ursache:** Dieselbe Klasse Fehler wie #12 — ein neues Feature stolpert über Bestandsdaten aus der Zeit davor. Spezial-Tabs, die vor dem Feature schon einmal angeklickt worden waren, hatten einen Item-Cache-Eintrag mit 0 Items (damals wurden `children` schlicht ignoriert und die leere `items`-Liste gecacht). Ein Klick auf so einen Tab war damit ein permanenter Cache-Treffer (`_on_stash_selected` zeigt "0 Items" und fetcht nie) — der Abruf, der die Kinder überhaupt erst entdecken würde, fand auf normalem Weg nie statt. Nur der Refresh-Button (bewusst am Cache vorbei) durchbrach den Kreis, deshalb "half aktualisieren".
**Lösung:** Dreifach. (1) Klick auf einen Spezial-Tab (`type` in `MainWindow.SPECIAL_TAB_TYPES`) ohne bekannte Kinder ignoriert den Item-Cache grundsätzlich und fetcht immer — es gibt bei diesen Tabs nichts, was ein Item-Cache-Treffer legitim beantworten könnte. Sind die Kinder bereits bekannt, zeigt der Klick nur den Hinweis "N Unter-Tabs" (kein Request). (2) `_on_stash_children` löscht einen evtl. vorhandenen alten Item-Eintrag des Eltern-Tabs aus dem Cache. (3) "Alle Tabs laden" nimmt unentdeckte Spezial-Tabs trotz Cache-Eintrag mit. **Regel:** Verhaltensänderungen, die die BEDEUTUNG bereits gecachter Daten ändern ("leere Item-Liste" hieß früher "Tab ist leer", heute "falsch abgefragt"), brauchen wie Schema-Änderungen (#12) eine Migrations-/Bypass-Strategie für Bestandsdaten — Tests mit jungfräulichem Zustand decken das systematisch nicht ab.

---

## 14. Die echten Spezial-Tab-Strukturen weichen von der API-Doku ab (name-Feld ist unbrauchbar oder ein Suffix)

**Problem:** Die erste Implementierung der Unter-Tab-Anzeigenamen basierte auf der offiziellen GGG-Doku (angenommen: Map-Kinder ohne `name`, dafür `metadata.map.{name, tier}`). Echte Rohdaten (via Rohdaten-Viewer #9 vom Nutzer geliefert!) zeigten dreifach anderes Verhalten: (a) Map-Kinder HABEN ein `name`-Feld, aber es ist wertlos ("1") oder nur ein Suffix mit führendem Leerzeichen (" (Remove-only)"); (b) ein separates `tier`-Feld gibt es nicht — der Tier steckt bereits in `map.name` ("Map (Tier 6)"); (c) Unique-Kinder sind KOMPLETT namenlos (kein `name`, kein `metadata.map`, nur `metadata.items` = Anzahl).
**Ursache:** Doku und Realität der GGG-API driften auseinander; ohne echte Antwortdaten war das nicht zu sehen. Genau dafür war der Rohdaten-Viewer gebaut worden — der erste echte Einsatz hat sofort drei Abweichungen aufgedeckt.
**Lösung:** `StashTab.display_name` an die Realität angepasst: `map.name` gewinnt; das `name`-Feld wird nur angehängt, wenn es ein echtes Suffix ist (erkennbar am führenden Leerzeichen, z. B. " (Remove-only)"); namenlose Unique-Kinder zeigen Typ + Item-Anzahl ("UniqueStash (5 Items)"). Die echten Strukturen sind als Referenz in docs/api-notes/ggg-api.md festgehalten. **Regel:** API-Verhalten, das nur aus Doku (statt aus beobachteten Antworten) implementiert wurde, als solches markieren und beim ersten echten Datenkontakt gegenprüfen — der Rohdaten-Viewer ist dafür das Werkzeug der Wahl.

---

## 15. Icons "luden nicht aus dem Cache" — in Wahrheit stauten sich zigtausend Icon-Jobs in der Worker-Queue

**Problem:** Beobachtung des Nutzers: Grafiken schienen "jedesmal neu aus dem Netz geladen" zu werden (später selbst relativiert: "Ich glaube beim Icon-Cache täusche ich mich"). Der Icon-Datei-Cache arbeitete nachweislich korrekt (2.653 Dateien auf Platte, Cache-Treffer im Log) — die gefühlte Verzögerung war real, hatte aber eine andere Ursache.
**Ursache:** `ItemTableModel.set_items()` forderte beim Setzen der Items EIFRIG für jedes Item mit unbekanntem Icon einen `FetchIconJob` an. In Einzelfach-Ansichten (≤ einige hundert Items) unauffällig — in Aggregat-Ansichten ("Alle Tabs laden", und erst recht die neue liga-weite Suche mit ~15.000 Items) landeten schlagartig tausende Jobs in der SEQUENZIELLEN Worker-Queue. Jeder manuelle Klick (Tab laden, Refresh) reihte sich HINTER diesen Icon-Jobs ein; selbst Cache-Treffer wirkten dadurch zäh, weil das `set_icon` erst ankam, wenn die Queue das Icon abgearbeitet hatte.
**Lösung:** Lazy-Icon-Loading für Aggregate: `set_items(…, request_icons=False)` fordert gar nichts an; stattdessen fordert `data()` ein fehlendes Icon erst an, wenn Qt die Zeile TATSÄCHLICH malt (DecorationRole wird nur für sichtbare Zellen abgefragt — Scrollen lädt nach). Einzelfach-Ansichten bleiben eifrig (dort ist Vorladen erwünscht und billig). **Regel:** Bei Model/View skaliert alles, was `set_items` pro Zeile an Nebenwirkungen auslöst, mit der Zeilenzahl der GRÖSSTEN Ansicht — Nebenwirkungen gehören für große Datenmengen in den Paint-Pfad (`data()`), der von Qt automatisch auf das Sichtbare begrenzt wird.

---

## 16. "*" als Wildcard-Suchtext wäre nie angekommen — Qt escaped den Text vor dem Zurücklesen

**Problem:** Beim Bau des Wunsches "*" im Suchfeld soll den gesamten Inhalt zeigen (für Komplett-Export), fiel auf: Der bestehende Zeilenfilter liest den Suchtext nicht direkt vom `QLineEdit`, sondern über `self.filterRegularExpression().pattern()` zurück — praktisch, weil `QSortFilterProxyModel.setFilterFixedString()` das Pattern intern setzt. `setFilterFixedString()` escaped den übergebenen Text dabei aber für die interne Regex (`QRegularExpression::escape`), bevor es gespeichert wird. Für normalen Text (Buchstaben/Zahlen) ändert das nichts, aber "*" ist ein Regex-Metazeichen — das zurückgelesene Pattern wäre `"\*"` (mit Backslash), nie das rohe `"*"`. Eine Sonderbehandlung "wenn Text == '*'" hätte also nie gegriffen.
**Ursache:** Ein interner Qt-Implementierungsdetail (Escaping für die Wiederverwendung als Regex) wurde stillschweigend als Kanal für den Rohtext missbraucht — funktionierte bisher nur, weil kein bisheriger Suchbegriff ein Regex-Metazeichen enthielt.
**Lösung:** `ItemFilterProxy` überschreibt `setFilterFixedString()` und merkt sich den unescapten Text zusätzlich in einem eigenen Feld (`_search_text`), bevor es an die Basisklasse durchreicht. `filterAcceptsRow()` liest jetzt aus `_search_text`, nicht mehr aus dem Pattern. **Regel:** Wenn eine Qt-Basisklassen-Methode einen Wert intern transformiert (escaped, normalisiert, …), bevor sie ihn speichert, ist der zurückgelesene Wert nicht zwingend der ursprüngliche Eingabewert — für Sonderzeichen-Vergleiche (`==`, `in`) den Rohwert immer selbst zwischenspeichern, statt ihn aus einer Qt-internen Repräsentation zu rekonstruieren.

---

## 17. GGG-Wartung machte die App komplett unbenutzbar — obwohl der Cache alles Nötige hatte

**Problem:** Am Patchday/Liga-Start meldete sich die GGG-API mit "pathofexile.com is currently down for maintenance." Die App war zu diesem Zeitpunkt faktisch leer: kein Eintrag im Liga-Dropdown, kein Stash-Baum, keine Charaktere — obwohl `data-cache.json` von der Session davor längst Stash-Daten für mehrere Ligen enthielt.
**Ursache:** Das Liga-Dropdown (`_league_combo`) wurde AUSSCHLIESSLICH über das Live-Signal `leagues_loaded` befüllt, das nur nach einem erfolgreichen `/account/leagues`-Aufruf feuert. Ohne Netzwerk/bei GGG-Wartung kam dieses Signal nie an — das Dropdown blieb leer, und ohne eine ausgewählte Liga gab es für den Nutzer keinen Weg, an die im Cache liegenden Daten heranzukommen. Der Cache war also technisch vorhanden, aber durch einen fehlenden UI-Pfad unerreichbar — dieselbe Fehlerklasse wie #12/#13 (neues Feature verlässt sich auf einen Erfolgspfad, der bei Bestandsdaten/Sonderfällen nie durchlaufen wird), nur diesmal ausgelöst durch einen Netzwerkausfall statt durch eine Datenmigration.
**Lösung:** Zweiteilig. (1) `MainWindow._populate_cached_leagues()` befüllt das Liga-Dropdown SOFORT nach dem UI-Aufbau aus dem bereits restaurierten `self._stash_trees` — komplett unabhängig davon, ob je ein Netzwerk-Call stattfindet oder gelingt. Trifft später doch noch eine Live-Antwort ein, ersetzt `_on_leagues` das Dropdown wie gehabt vollständig. (2) `ApiWorker` erkennt Konnektivitätsfehler (`_is_connectivity_issue`: `httpx.TransportError`, `ApiError` mit 5xx, `json.JSONDecodeError` für HTML-Wartungsseiten mit HTTP 200) getrennt von echten Anwendungsfehlern und meldet sie über ein eigenes `offline_changed`-Signal — MainWindow zeigt daraufhin ein permanentes Banner und markiert im Stash-Baum jeden geladenen Tab mit 📴 statt ⟳, damit sichtbar ist, dass die Daten garantiert aus dem Cache kommen. **Regel:** Ein Cache, der nur über den Erfolgsfall des Live-Pfads erreichbar ist, ist kein Ausfallschutz — er muss einen EIGENEN, vom Netzwerkzustand unabhängigen Zugriffsweg haben, sonst nützt er im genau dem Moment nichts, für den er gedacht war.

---

## 18. Filter Aus-/Wieder-Einschalten warf sortierte Items ans Ende — Ties hatten keine Totalordnung

**Problem:** "Nach dem Deaktivieren und Reaktivieren der Suchfilter sollte wieder die ursprüngliche Sortierreihenfolge auftauchen. Im Moment werden die reaktivierten Items ans Ende gesetzt." Reproduziert mit einer sortierten Tabelle, in der mehrere Items denselben Sortierwert tragen (z. B. alle ohne iLvl → alle `NUMERIC_SORT_ROLE` = `-inf`, oder mehrere gleichnamige Currency-Stacks) — Rarity-Checkbox abwählen und wieder anwählen ließ die zuvor ausgeblendeten Items nicht an ihre alte Position zurückkehren, sondern hängte sie ans Ende der Gleichstand-Gruppe.
**Ursache:** `ItemFilterProxy` setzte `setSortRole(NUMERIC_SORT_ROLE)`, verließ sich für den eigentlichen Vergleich aber auf Qts eingebautes `lessThan` (Standard-`<`-Vergleich der Rollenwerte). Bei GLEICHEN Werten liefert das für beide Vergleichsrichtungen `False` — aus Sicht des Sortier-Algorithmus sind zwei gleiche Elemente damit in jeder relativen Reihenfolge "korrekt". Das wäre unproblematisch, würde Qt bei jeder Filteränderung komplett neu von den Quelldaten aus sortieren — tut es aber nicht: `QSortFilterProxyModel` fügt bei einer Filteränderung wieder sichtbar werdende Zeilen INKREMENTELL in die bereits bestehende sortierte Liste ein (Performance-Optimierung), und bei Gleichstand landet die neu eingefügte Zeile an der aktuellen Einfügestelle des Algorithmus — typischerweise am Ende der Gleichstand-Gruppe —, nicht an ihrer ursprünglichen Position relativ zu den anderen gleichwertigen Elementen.
**Lösung:** `ItemFilterProxy.lessThan()` überschrieben und um ein zweites Vergleichskriterium ergänzt: Bei gleichem Rollenwert entscheidet `left.row() < right.row()` (die Zeilennummer im QUELLMODELL, also die ursprüngliche Einfügereihenfolge in `ItemTableModel._items`). Das macht den Vergleich zu einer echten Totalordnung — es gibt für jedes Element nur noch EINE korrekte Position, unabhängig davon, ob/wie oft/in welcher Reihenfolge Qt intern neu einsortiert. **Regel:** Ein eigener Sort-Role-Wert, der bei mehreren Elementen gleich ausfallen kann (praktisch jeder Sortierschlüssel mit Duplikaten oder einem gemeinsamen "keine Daten"-Wert wie unser "-inf" für fehlende Zahlen), braucht ein explizites zweites Vergleichskriterium mit GARANTIERTER Eindeutigkeit (z. B. die Quellzeilen-Nummer) — sich auf "der Sortier-Algorithmus wird für Ties schon stabil bleiben" zu verlassen, hält nur so lange, wie nie inkrementell neu sortiert wird, und Model/View-Frameworks tun das aus Performance-Gründen ständig.

---

## 19. Liga-Dropdown landete beim Start zufällig auf einer leeren Liga

**Problem:** "Momentan wird Hardcore als erstes nach dem Start angezeigt, obwohl ich noch keinen Hardcore-Spielstand habe. Dadurch sind alle Felder leer." Zusätzlicher Wunsch: abgelaufene, nur noch im Cache vorhandene Ligen sollen unten, getrennt durch einen Strich, statt vermischt mit den aktuell gültigen erscheinen.
**Ursache:** Das Liga-Dropdown wurde 1:1 in der Reihenfolge befüllt, in der `/account/leagues` die Ligen zurückgibt — GGG legt pro Account automatisch leere Hardcore-/Ruthless-Varianten an, unabhängig davon, ob der Nutzer dort je gespielt hat, und diese können vor der tatsächlich genutzten Liga in der API-Antwort stehen. `QComboBox` wählt nach `addItems()` per Default Index 0 aus — landete dieser zufällig auf einer nie bespielten Liga, wirkten Charakterliste und Stash-Baum komplett leer, obwohl der Account/Cache an anderer Stelle voll war.
**Lösung:** `MainWindow._rebuild_league_combo()` ersetzt die reine Übernahme der API-Reihenfolge durch: (1) `_sort_by_content()` sortiert die gültigen Ligen so, dass welche mit mindestens einem Charakter oder bereits geladenen Items nach vorne rücken (stabiler Sort — die relative API-Reihenfolge bleibt sonst erhalten); (2) abgelaufene, nur im Cache vorhandene Ligen werden separat gesammelt und über `QComboBox.insertSeparator()` unten angehängt; (3) die aktuell ausgewählte Liga bleibt über einen Neuaufbau hinweg erhalten (`findText` auf den alten Text — mit der Ausnahme, einen leeren Vorwert nicht zu suchen, sonst würde er den ebenfalls textleeren Trennstrich treffen). **Regel:** Wenn eine Liste von einer externen API in "irgendeiner" Reihenfolge kommt und das UI daraus per Default den ERSTEN Eintrag auswählt, ist "irgendeine API-Reihenfolge" niemals eine gute Auswahl-Heuristik — es braucht ein explizites Kriterium, das sich am tatsächlichen Nutzungskontext orientiert (hier: "hat der Nutzer hier überhaupt Daten").

---

## 20. Item-Tabelle konnte gleichnamige Truhenfächer nicht unterscheiden

**Problem:** "Ich habe mehrere gleichnamige Truhenfächer (z. B. 'Heist')" — in Aggregat-Ansichten (liga-weite Suche, "Alle Tabs") zeigte die Tab-Spalte für Items aus verschiedenen, aber gleichnamigen Fächern denselben Text. Es gab keine Möglichkeit, zwischen "Heist"-Tab A und "Heist"-Tab B zu unterscheiden, oder herauszufinden, wo genau (welche Gitterzelle) ein gefundenes Item innerhalb seines Tabs liegt.
**Ursache:** Der Anzeigename eines Tabs (`StashTab.display_name`) ist per API nicht global eindeutig — Spieler können beliebig viele Tabs gleich benennen. `Item` selbst trug außerdem trotz `extra="allow"` keine typisierten `x`/`y`-Felder (die GGG-API liefert sie für jedes Item mit fester Position), obwohl sie längst verlustfrei im Cache lagen.
**Lösung:** Neue Position-Spalte ("#3 (4, 7)"): die 1-basierte `StashTab.index` des Herkunfts-Tabs (disambiguiert gleichnamige Tabs, sofern sie nicht zufällig denselben Index und Typ teilen — praktisch nie der Fall bei Tabs mit identischem Namen) kombiniert mit der Gitter-Koordinate des Items (`Item.x`/`Item.y`, jetzt typisiert). `ItemTableModel` führt dafür ein zusätzliches paralleles Array `_tab_indices` (analog zu `_sources` für die Tab-Namen); MainWindow muss den Tab-Index deshalb an jeder Stelle mitgeben, die `set_items()` aufruft (Einzelfach, Spezial-Tab-Aggregat, liga-weite Suche/Aggregat). **Regel:** Ein Anzeigename, den der NUTZER frei vergibt (Tab-Namen, Ordnernamen, …), ist niemals ein zuverlässiger Schlüssel zur Unterscheidung — für UI-Elemente, die Eindeutigkeit brauchen, muss ein von der API vergebenes, garantiert stabiles Feld (hier: `index`) danebengestellt werden.

---

## 21. StashTab.index war keine zuverlässige Tab-Nummer — Fächer behalten ihren Index über das Liga-Ende hinweg

**Problem:** Direkt nach dem Ausrollen der Position-Spalte (#20) korrigierte der Nutzer: "Der Index der Truhenfächer bezieht sich auf die Position der jeweiligen (vergangenen) Liga. D. h. in 'Standard' sammeln sich dann die ganzen Truhenfächer und behalten ihren jeweiligen Index (z. B. 1). Deshalb können wir hier nicht danach gehen." Genau dieses Muster war schon in der Cache-Analyse für FALLSTRICKE #14 aufgefallen (mehrere "Heist"-Tabs mit identischem `index=0`), wurde dort aber als Kuriosität abgetan statt als Ursache erkannt.
**Ursache:** `StashTab.index` spiegelt die Position wider, die ein Tab HATTE, als er ursprünglich in seiner (damaligen) Liga angelegt wurde. Path of Exile führt am Saisonende alle Fächer temporärer Ligen nach "Standard" über — jedes migrierte Fach BEHÄLT dabei seinen alten `index`-Wert. Ein Account, der über Jahre an vielen Ligen teilgenommen hat, sammelt in Standard deshalb zwangsläufig etliche Fächer mit identischem `index` an (z. B. mehrere "Fach Nr. 1" aus verschiedenen toten Ligen). Für die AKTUELLE Liga (kein Migrations-Ziel, frisch gestartet) mag `index` noch stimmen — für Standard/Hardcore als Sammelbecken ist er es strukturell nie.
**Lösung:** `MainWindow._tab_positions()` berechnet die Tab-Nummer stattdessen aus der Position in `_leaf_stashes` — der Reihenfolge, in der die AKTUELLE `/stash/{league}`-Antwort die Fächer zurückliefert (bereits vorhandene, korrekte Flatten-Logik aus `_flatten_stashes`, nur neu für diesen Zweck genutzt). Diese Reihenfolge ist frei von Liga-Historie und entspricht der tatsächlichen, aktuellen Position in der Truhen-Leiste. **Regel:** Ein von der API vergebenes Feld, das wie ein stabiler Positions-/Index-Wert aussieht, kann trotzdem kontextabhängig (hier: liga-lokal statt account-global) und dadurch für den eigentlich beabsichtigten Zweck (globale Eindeutigkeit) untauglich sein — ein Blick auf reale Daten (hier: zwei Tabs mit identischem Index) hätte das früher aufgedeckt, wenn er als Warnsignal statt als Kuriosität gelesen worden wäre.

---

## 22. QMainWindow ließ die gesamte Toolbar per Rechtsklick verschwinden — ohne Weg zurück

**Problem:** "Ich kann durch Rechtsklick und Haken entfernen unsere Menüleiste ausblenden. Das sollten wir deaktivieren." Ein versehentlicher Rechtsklick auf die Toolbar öffnete ein Kontextmenü mit einer abwählbaren Checkbox für die Toolbar — abgewählt verschwand sie komplett. Da die App weder eine klassische Menüleiste noch ein "Ansicht"-Menü hat, gab es DANACH keinen UI-Weg mehr, sie wieder einzublenden (Login, Refresh, Liga-Auswahl, Typ-Filter, Suche — alles unerreichbar, nur noch über Neustart der App behebbar, falls Qt den Zustand nicht sogar persistiert).
**Ursache:** `QMainWindow` bietet dieses Rechtsklick-Menü über Toolbars/Dock-Widgets standardmäßig an (gedacht für Anwendungen mit vielen optionalen Toolbars, wo Ein-/Ausblenden ein Feature ist) — für PoE-VIEW2 mit genau einer, immer benötigten Toolbar ist das nur eine Falle ohne Nutzen.
**Lösung:** `self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)` auf dem `MainWindow` selbst, direkt zu Beginn von `_build_ui()`. **Regel:** Qt-Standardverhalten, das für generische Anwendungen sinnvoll ist (hier: Toolbar-Verwaltung), aber im eigenen, viel spezifischeren Anwendungsfall nur ein Risiko ohne Gegenwert darstellt, sollte aktiv geprüft und ggf. abgeschaltet werden — es meldet sich nicht von selbst, bis ein Nutzer es zufällig auslöst.

---

## 23. Archivierte (beendete) Ligen: präventiv sperren statt "versuchen und Fehler behandeln"

**Problem:** Nach einem echten Liga-Start berichtete der Nutzer: "die aktuelle Liga ist gestartet, d. h. wir haben keinen Online-Zugriff mehr auf den alten Liga-Content." Die zuvor aktive temporäre Liga war beendet und verschwand aus `/account/leagues` — jeder Code-Pfad, der versehentlich noch einen `FetchStashListJob`/`FetchStashItemsJob` für diese Liga abschickte, würde entweder mit einem Fehler enden oder (unklarer, potenziell schlimmerer Fall) eine leere Erfolgsantwort bekommen, die den kompletten gecachten Stand dieser Liga überschreiben und damit unwiederbringlich löschen würde.
**Ursache:** Mehrere Stellen im Code lösen bei Bedarf ungeprüft einen Netzwerk-Request für `self._current_league` aus: Liga-Wechsel (`_on_league_changed`), Tab-Klick/-Refresh (`_on_stash_selected`/`_on_stash_refresh`), "Alle Tabs laden" (`_load_all_items`), der manuelle "⟳ Aktualisieren"-Button (`_refresh`) und der Hintergrund-Auto-Refresher (`_maybe_auto_refresh`) — keine davon wusste bisher, dass eine Liga inzwischen komplett von GGGs Seite verschwunden sein kann.
**Lösung:** `MainWindow._live_leagues` merkt sich die letzte `/account/leagues`-Antwort; `_current_league_is_archived()` erkennt, ob die aktuell angezeigte Liga fehlt (mit der wichtigen Ausnahme: vor der ersten Antwort — `None` — gilt nichts als archiviert, sonst würde der bestehende Offline-Start-Mechanismus (§4.12) jede gecachte Liga fälschlich als tot markieren). `_archived_league_guard()` wird an jeder der oben genannten Stellen vor dem `worker.submit(...)` geprüft und bricht mit einer erklärenden Statusmeldung ab, OHNE es überhaupt zu versuchen. **Regel:** Wenn unklar ist, ob eine fehlschlagende Netzwerk-Operation einen Fehler wirft oder still eine (in diesem Fall destruktive) Erfolgsantwort liefert, und beides ohne Zugriff auf die echte API nicht verifizierbar ist, ist die sicherste Strategie, die Operation gar nicht erst zu versuchen, sobald der Grund für ihr sicheres Scheitern (hier: Liga nicht mehr in der aktuellen Ligen-Liste) bereits bekannt ist — "versuchen und Fehler behandeln" setzt voraus, dass man das Fehlerverhalten kennt, und das war hier nicht der Fall.

---

## 24. Auto-Refresh sollte auch das gerade angezeigte Fach live halten — ohne die Rate-Limit-Rate zu verdoppeln

**Problem:** "Ich hätte gerne das aktuell angezeigte Truhenfach mit in den Auto-Refresh gelegt, so dass zusätzlich mit jedem Auto-Refresh-Tick das ausgewählte Truhenfach aktualisiert wird. Dazu müssen wir, denke ich, auch das Timing anpassen, sonst laufen wir in den Timeout." Bis dahin lud `_maybe_auto_refresh` pro Tick genau EINEN Tab (den ältesten Sweep-Kandidaten) — das aktuell geöffnete Fach wurde dabei nur zufällig mal getroffen, wenn es gerade der älteste war.
**Ursache:** Ein zweiter, unconditioneller Job pro Tick verdoppelt im ungünstigsten Fall die Hintergrund-Anfragerate ans Rate-Limit — ohne Anpassung des Timers hätte das dem Nutzer merklich Budget für eigene, manuelle Klicks weggenommen und `RateLimitManager.check_and_wait()` öfter in seine blockierende Warteschleife (Sperre bis Fensterende) laufen lassen können.
**Lösung:** `_maybe_auto_refresh()` submittet jetzt bis zu zwei Jobs: (1) `self._current_stash_id` (falls gesetzt — in der Aggregat-/Alle-Tabs-Ansicht ist er `None`) immer, unabhängig von seinem Alter — die 1-Tag-Schonfrist des Sweeps gilt hier bewusst nicht, da der Sinn gerade das Live-Halten der offenen Ansicht ist; (2) den normalen `_pick_auto_refresh_candidate()`, aber nur, wenn er nicht identisch mit dem gerade angezeigten Fach ist (sonst doppelte Anfrage). `AUTO_REFRESH_INTERVAL_MS` wurde von 20 s auf 40 s verdoppelt, damit die Gesamt-Anfragerate trotz bis zu zwei Jobs pro Tick unverändert bleibt. Zusätzlich musste die Zählung fürs "X von Y Stash-Tabs aktualisiert"-Label geändert werden (`_on_stash_items`/`_on_stash_children`): gezählt wird nur noch, wenn die `stash_id` vor diesem Aufruf noch nicht in `_last_loaded` stand — sonst hätte das wiederholte Live-Halten desselben offenen Fachs den Zähler pro Tick weiter hochgezählt und ihn weit über die tatsächliche Gesamtzahl Y getrieben. **Regel:** Wird die Häufigkeit/Menge von Hintergrund-Arbeit erhöht, die gegen ein gemeinsames, begrenztes Budget läuft (hier: Rate-Limit-Fenster), muss das Timing/die Dosierung explizit mit angepasst werden — und jeder Zähler, der bisher "ein Event = ein Fortschritts-Schritt" angenommen hat, muss neu geprüft werden, ob dieselbe Ressource jetzt mehrfach zählen kann.

---

## 25. GGG liefert Mod-Einträge manchmal als Objekt statt als String — ganzer Stash-Tab fiel deshalb komplett aus

**Problem:** "Bekomme momentan keine Items aus der 'Allflame'-Liga", dazu ein pydantic-`ValidationError` mit fünf Fehlern der Form `items.N.explicitMods.0 — Input should be a valid string [type=string_type, input_value={'description': '...'}]`. Betroffen waren u. a. Currency-Items mit Beschreibungstexten wie "Identifies an item" (Scroll of Wisdom), "Upgrades a normal item to a random rarity" (Orb of Transmutation).
**Ursache:** `Item.explicitMods`/`implicitMods` waren als `list[str]` typisiert — bisher lieferte GGG jeden Mod-Eintrag als reinen String. Für bestimmte Items liefert die API jetzt stattdessen ein Objekt `{"description": "..."}` (dieselbe Verschachtelungs-Struktur wie schon länger bei `properties`/`requirements`). Da pydantic den gesamten `Stash`-Response-Body auf einmal validiert (die API liefert alle Items eines Tabs in einem Aufruf), ließ EIN einziges betroffenes Item die Validierung für den KOMPLETTEN Tab scheitern — alle anderen, eigentlich unproblematischen Items gingen dadurch ebenfalls verloren (kein Teil-Erfolg möglich).
**Lösung:** `Item` bekam einen `field_validator("explicitMods", "implicitMods", mode="before")`, der jeden Listeneintrag vor der eigentlichen Typprüfung normalisiert: `dict` → `entry.get("description", str(entry))`, `str` → unverändert durchgereicht. Damit akzeptiert das Feld beide von GGG beobachteten Formate, ohne dass sich an der restlichen Verwendung (Mods-Spalte, Suche) etwas ändern muss — dort wird weiterhin eine reine `list[str]` erwartet. **Regel:** Ein einzelnes unerwartetes Element in einer LISTE, die pydantic als Teil eines größeren Response-Objekts validiert, lässt die Validierung für das GESAMTE umgebende Objekt scheitern, nicht nur für das eine Element — bei API-Feldern, die (wie hier `properties`/`requirements`) schon einmal einen Objekt-statt-String-Wandel gezeigt haben, lohnt sich ein defensiver `field_validator(mode="before")`, BEVOR ein weiteres Feld mit demselben Muster überrascht.

---

## 26. Charakter-Ausrüstung: Endpunkt-Schema nicht an echten Rohdaten verifiziert (im Gegensatz zu allem Stash-bezogenen)

**Problem:** "Schau dir mal die Character-Anzeige an, da haben wir noch nichts." Anders als bei JEDEM bisherigen Feature in diesem Projekt (siehe #14, #20, #21 — immer echte, vom Nutzer bereitgestellte Cache-Rohdaten als Ground Truth) gab es beim Bau dieses Features keine echten Rohdaten des `/character/{name}`-Endpunkts zum Nachschauen — Der Endpunkt war bis dahin nie angesprochen worden, entsprechend lag auch nichts im lokalen Cache.
**Ursache/Vorgehen:** `PoeApiClient.get_character_items()` wurde nach der offiziell DOKUMENTIERTEN GGG-Schema-Beschreibung gebaut (Antwort-Key `character`, Item-Listen `equipment`/`inventory`/`jewels`/`rucksack`, Slot-Feld `inventoryId`) — genau die Art von Quelle, die sich in diesem Projekt bereits mehrfach als lückenhaft oder falsch erwiesen hat (FALLSTRICKE #14, #21, #25 — jeweils erst durch echte Daten aufgedeckt). Es ist also ausdrücklich nicht auszuschließen, dass die tatsächlichen Feldnamen abweichen (z. B. andere Schreibweise, zusätzliche/fehlende Listen, ein anderer Wrapper-Key).
**Lösung (vorläufig):** Robuste Falltür statt Vermutung als Tatsache verkaufen — jede der vier Item-Listen wird per `.get(key, [])` gelesen (fehlende Liste → einfach leer, kein Fehler), und der Code/die Doku (ARCHITEKTUR.md §4.13) markieren die Annahme klar als unverifiziert. **Regel/nächster Schritt:** Bei einem ersten echten Test (Klick auf einen Charakter mit Ausrüstung) immer zuerst prüfen, ob überhaupt Items ankommen — kommt eine leere Tabelle trotz Ausrüstung zurück, ist die wahrscheinlichste Ursache ein falscher Feldname in `get_character_items()`, kein Bug in der UI-Anzeige selbst. Der Rohdaten-Mini-Viewer (§4.9) ist hierfür bewusst nicht verdrahtet (er kennt nur Stash-Tabs) — im Zweifel testweise das rohe JSON von `/character/{name}` loggen, um die tatsächlichen Feldnamen zu sehen.

---

## 27. Auto-Refresh des offenen Fachs aktualisierte den Cache, aber nicht die sichtbare Tabelle — "lebt" war es also nicht

**Problem:** Rückfrage nach dem Charakter-Feature brachte ans Licht: Der in #24 gebaute Mechanismus ("das gerade angezeigte Truhenfach bei jedem Auto-Refresh-Tick zusätzlich aktualisieren, damit die Ansicht 'lebt'") aktualisierte zwar zuverlässig `_items`/`_last_loaded`/den Cache und die Alters-Anzeige im Baum — aber nicht die tatsächlich sichtbare Item-Tabelle. Wer 40 Sekunden auf ein offenes Fach schaute, sah also weiterhin den Stand vom Zeitpunkt des letzten Klicks, obwohl im Hintergrund längst neuere Daten geladen wurden.
**Ursache:** `_on_stash_items()` rief `_show_items()` (das die Tabelle neu zeichnet) nur im `elif not self._showing_aggregate`-Zweig auf — und dieser Zweig wurde für jeden `silent=True`-Job komplett übersprungen, unabhängig davon, ob das Ergebnis zufällig genau das gerade offene Fach betraf oder einen ganz anderen Sweep-Kandidaten. `silent` steuerte also zwei eigentlich unabhängige Dinge auf einmal: "Status-Text/Fehlermeldungen unterdrücken" (richtig, das soll bei JEDEM Hintergrund-Job gelten) und "Tabelle nie anfassen" (falsch für genau den einen Fall, den #24 eigentlich lösen sollte).
**Lösung:** Die Bedingung in `_on_stash_items()` prüft jetzt zusätzlich `stash_id == self._current_stash_id`: `not self._showing_aggregate and (not silent or stash_id == self._current_stash_id)`. Ein stiller Treffer für das gerade offene Einzelfach zeichnet die Tabelle jetzt neu; ein stiller Treffer für ein ANDERES Fach (der normale Sweep-Kandidat) oder während einer Aggregat-/Such-Ansicht bleibt weiterhin unangetastet — sonst würde ein Hintergrund-Job die aktuelle Suchansicht des Nutzers wegreißen. Das neue Charakter-Auto-Refresh (§4.13) hatte dieses Problem von Anfang an nicht, weil `_on_character_items()` das Ergebnis schon immer unconditionell anzeigt, sobald `name == self._current_character_name` gilt — als Blaupause für die Korrektur hier verwendet. **Regel:** Ein Boolean-Flag wie `silent`, das ursprünglich nur eine Sache steuern sollte (hier: Status-Text-Unterdrückung), sammelt über die Zeit leicht eine zweite, nicht offensichtliche Bedeutung an (hier: "Tabelle nie neu zeichnen") — bei jeder neuen Verwendungsart eines bestehenden Flags prüfen, ob es wirklich noch für alle Fälle dieselbe Semantik hat, oder ob zwei Fälle (offenes Fach vs. anderes Fach) inzwischen unterschiedliche Antworten brauchen.

---

## 28. Auto-Refresh hämmerte nach abgelaufenem Token minutenlang mit HTTP 401 gegen die API

**Problem:** Rückfrage "das automatische [Auto-Refresh] hat nicht hingehauen (glaube ich)" für ein offenes Fach. Statt zu raten, direkt die echte `poe-view2.log` des Nutzers gelesen (`%LOCALAPPDATA%/PoE-VIEW2/logs/poe-view2.log`) — dort fand sich die Antwort schwarz auf weiß: sieben `GET /stash/Allflame/4b174570cb` mit `HTTP/1.1 401 Unauthorized`, exakt `AUTO_REFRESH_INTERVAL_MS` (40s) auseinander, über gut vier Minuten hinweg, bevor es nach einem manuellen Login wieder mit `200 OK` weiterlief. Kurz davor und danach liefen andere Abrufe für dasselbe Fach nachweislich erfolgreich (vier `200 OK` exakt 40s auseinander) — der Auto-Refresh-Mechanismus selbst funktionierte also einwandfrei; das Problem war die Behandlung eines mitten in der Session abgelaufenen Tokens.
**Ursache:** `ApiWorker.run()` fängt `AuthError` (HTTP 401) ab, löscht den gespeicherten Token und emittiert `login_required` — aber das gilt für jeden Job gleich, ob Nutzerklick oder stiller Hintergrund-Tick. Es gab keinerlei Bremse, die den Auto-Refresh nach einem erkannten Auth-Fehler stoppt: `_maybe_auto_refresh()` (§4.8) wusste nichts vom Login-Zustand und versuchte beim nächsten Tick (40s später) einfach erneut — mit demselben, im Client-Objekt weiterhin gesetzten (nun ungültigen) Access-Token, da `token_store.delete_token()` nur die PERSISTIERTE Datei löscht, nicht den In-Memory-Header des laufenden `httpx.Client`. Ergebnis: garantiertes erneutes Scheitern, alle 40s, bis der Nutzer zufällig den "🔑 Login"-Button bemerkt und sich manuell neu anmeldet — plus unnötige Last auf der GGG-API mit von vornherein zum Scheitern verurteilten Anfragen.
**Lösung:** `MainWindow._logged_in` (Default `True` — der bestehende `_current_league`-Guard blockiert Auto-Refresh ohnehin bis nach dem ersten erfolgreichen Login) wird von `_on_login_required` auf `False` und von `_on_logged_in` wieder auf `True` gesetzt. `_maybe_auto_refresh()` bricht sofort ab, solange `_logged_in` `False` ist — sowohl der "aktuelle Ansicht"-Job als auch der Sweep-Kandidat. Manuelle Klicks sind davon bewusst nicht betroffen: Sie zeigen ihr Scheitern sofort sichtbar und lösen ohnehin denselben `login_required`-Pfad aus, der den Nutzer zum Neu-Login auffordert. **Regel:** Ein Fehlerzustand, der einen WIEDERHOLTEN Hintergrund-Mechanismus (Timer, Sweep, Polling) betrifft, braucht einen EXPLIZITEN Merker, der den Mechanismus pausiert, bis der Zustand behoben ist — sonst wiederholt sich derselbe, bereits bekannte Fehler in einer Schleife, unsichtbar für den Nutzer, bis er zufällig woanders auffällt. Bei Unklarheit über Beobachtungen zum Zeitverhalten: die echte Log-Datei lesen, bevor man rät — hier lieferte sie den exakten Beweis (Zeitstempel-Abstände = `AUTO_REFRESH_INTERVAL_MS`) für "der Mechanismus lief, aber gegen eine Wand".

---

## 29. Der Stash-Baum zeigte pauschal "heute" — Auto-Refresh innerhalb desselben Tages war dadurch unsichtbar

**Problem:** Direkter Auslöser für die Log-Analyse in #28: Der Nutzer konnte nicht erkennen, ob der Auto-Refresh eines offenen Fachs tatsächlich griff, weil `StashTree.format_age()` für alle heute geladenen Daten pauschal `"heute"` anzeigte — ob die letzte Aktualisierung vor 3 Sekunden oder vor 3 Stunden war, machte im UI keinen sichtbaren Unterschied. Ein alle 40s laufender Live-Refresh ist mit einer tages-groben Anzeige schlicht nicht beobachtbar.
**Ursache:** `format_age()` wurde ursprünglich für die "391-Tabs"-Sweep-Übersicht entworfen (Doku §4.8), wo Tages-Genauigkeit ("vor 3d") völlig ausreicht — die spätere Live-Refresh-Funktion (Fach/Charakter, der gerade offen ist, alle 40s) stellt dagegen ganz andere Anforderungen an dieselbe Anzeige, die beim Hinzufügen dieses Features nicht mitbedacht wurden.
**Lösung:** `format_age()` zeigt für heute geladene Daten jetzt die exakte lokale Uhrzeit inkl. Sekunden ("14:32:46") statt "heute"; die Tages-Anzeige ("vor 1d", "vor 12d") für ältere Daten bleibt unverändert. **Regel:** Eine Anzeige-Funktion, die für einen bestimmten Anwendungsfall (grobe Übersicht) gut genug war, muss bei jedem neuen Feature, das dieselbe Anzeige für einen ANDEREN Zweck (hier: Sekunden-genaues Live-Feedback) mitbenutzt, erneut auf ausreichende Auflösung geprüft werden — sonst bleibt eine neue Funktion (der Live-Refresh aus §4.8) für den Nutzer unsichtbar, obwohl sie technisch einwandfrei läuft.

---

## 30. Token wurde selbst zerstört, nicht abgelaufen — Job-Reihenfolge beim Start ließ einen ungeloggten Request vor dem Bootstrap laufen

**Problem:** "Warum wird mein Token zwischendurch invalid? Das sollte doch eigentlich für 24 Stunden gültig sein." Statt zu raten, den echten, gespeicherten Token direkt aus dem Windows Credential Manager gelesen (`token_store.load_token()`, nur `expires_in`/`obtained_at` ausgegeben, nie das Secret selbst): GGG liefert tatsächlich `expires_in: 36000` (genau 10 Stunden — der Kommentar in `token_store.py` war korrekt, "24 Stunden" war eine falsche Annahme). Ein frisch geholter Token hatte zum Zeitpunkt der Prüfung noch ~9,8 Stunden Restlaufzeit. Trotzdem zeigte die Log-Datei `/oauth/token`-Aufrufe (= volle Neu-Logins) alle 20–50 Minuten — WEIT häufiger, als eine 10-Stunden-Gültigkeit erklären könnte.
**Ursache:** `MainWindow.__init__` rief bisher `self._build_ui()` auf, BEVOR `self.worker.submit(BootstrapJob())` in die Job-Queue eingereiht wurde. `_build_ui()` ruft aber als letzten Schritt `_populate_cached_leagues()` auf, das bei vorhandenem Cache sofort `_on_league_changed()` → `self.worker.submit(FetchStashListJob(liga))` auslöst — vor Bootstrap, in derselben (FIFO-)Queue. Der `ApiWorker`-Thread verarbeitet Jobs streng der Reihe nach: Der `FetchStashListJob` lief damit als ERSTER Job, mit einem `PoeApiClient`, dessen `Authorization`-Header noch nie gesetzt wurde (das passiert erst in `_bootstrap()`/`_login()`). GGG antwortete folgerichtig mit HTTP 401 — bestätigt im Log direkt nach jeder "Daten-Cache geladen"-Zeile (App-Start). Der generische `except AuthError`-Handler in `ApiWorker.run()` löschte darauf den gespeicherten Token via `token_store.delete_token()` — obwohl dieser Token zu diesem Zeitpunkt völlig gültig war und schlicht nie verwendet wurde! Der direkt danach laufende `BootstrapJob` fand dann folgerichtig gar keinen Token mehr vor und forderte einen vollständigen Browser-Neu-Login an. Dieses Muster wiederholte sich bei praktisch JEDEM Neustart der App, sobald irgendeine Liga aus einer Vorsitzung im Cache stand — nicht bei natürlichem Token-Ablauf, sondern bei jedem Programmstart.
**Lösung:** `self.worker.submit(BootstrapJob())` wandert vor `self._build_ui()` in `MainWindow.__init__` — `submit()` ist eine reine `queue.Queue.put()`-Operation und funktioniert bereits vor `worker.start()`, Reihenfolge in der Queue ist damit garantiert `BootstrapJob` zuerst, jeder von `_build_ui()` ausgelöste Job danach. `_connect_worker()`/`worker.start()` bleiben unverändert nach `_build_ui()` — Cross-Thread-Signale werden von Qt ohnehin erst verarbeitet, sobald die Event-Loop läuft (nach `__init__`), Verbindungen existieren also längst, bevor ein Ergebnis eintrifft. **Regel:** Bei EINER Job-Queue, die von einem einzelnen Worker-Thread strikt sequenziell abgearbeitet wird, entscheidet die Reihenfolge DER `submit()`-AUFRUFE (nicht die Reihenfolge der umgebenden Methodenaufrufe im Code) darüber, was zuerst läuft — ein Setup-Schritt wie "Token laden und auf den Client setzen", von dem andere Jobs unausgesprochen abhängen, muss EXPLIZIT als erster Eintrag in der Queue landen, sonst genügt ein einziger unglücklich getimter Nebeneffekt (hier: die Cache-Restauration löst selbst einen Job aus), um eine scheinbar unabhängige, spätere Aktion (Bootstrap) kaputtzumachen. Bei einer Beobachtung, die einer dokumentierten Konstante widerspricht ("sollte doch X Stunden gültig sein"): zuerst den echten gespeicherten Wert nachschauen (hier: `expires_in` direkt aus dem Credential Manager, ohne das Secret selbst preiszugeben) statt die Konstante oder die Erwartung blind zu glauben — hier stimmten beide Angaben (10h dokumentiert, "24h" erwartet) nicht exakt, aber die ECHTE Ursache lag ohnehin ganz woanders.

---

## 31. Auto-Refresh-Zähler blieb dauerhaft bei "0 von Y" — obwohl der Sweep sichtbar weiterlief

**Problem:** Bei einer Liga, deren komplette Tabs (391 Stück) bereits in einer früheren Session heruntergeladen worden waren, zeigte die Statuszeile permanent "0 von 94 Stash-Tabs aktualisiert" — obwohl im Stash-Baum die Zeitstempel sichtbar weiterliefen, der Hintergrund-Sweep also nachweislich arbeitete.
**Ursache:** Der Zähler nutzte `already_loaded` (Test: steht die `stash_id` schon in `_last_loaded`?) als Kriterium, um Mehrfachzählung des gerade offenen Fachs bei jedem Tick zu verhindern (siehe #27). Das Kriterium verwechselte aber "schon einmal geladen, irgendwann, auch aus dem Datei-Cache einer Vorsession" mit "in DIESER Session schon gezählt". Bei einer bereits komplett heruntergeladenen Liga ist `already_loaded` für JEDEN Tab von Anfang an `True`, sobald der Cache beim Start geladen wird — der Zähler konnte dadurch nie mehr hochzählen, ganz gleich wie viele Tabs der Sweep im Hintergrund tatsächlich neu lud.
**Lösung:** Ein reines Session-Set (`MainWindow._auto_refresh_counted: dict[str, set[str]]`, NICHT im Datei-Cache persistiert) ersetzt den `already_loaded`-Check: ein `stash_id` zählt genau einmal pro App-Start, unabhängig vom historischen Ladezustand. Das behält den ursprünglichen Schutz aus #27 (dasselbe offene Fach bei jedem Tick zählt nicht doppelt), zählt aber korrekt hoch, sobald der Sweep bereits-bekannte, aber abgelaufene Tabs aus einer alten Session neu lädt. **Regel:** Ein Sitzungs-Fortschrittszähler braucht seinen EIGENEN, flüchtigen Zustand — ein Flag, das gemeinsam mit persistenten Daten aus einer vorigen Session geladen wird, beschreibt eine andere Frage ("schon jemals?") als die, die der Zähler beantworten soll ("schon diese Session?").

---

## 32. Rate-Limit-Dashboard fror während einer Auto-Refresh-Pause ein — und die Pause konnte sich dadurch selbst aufrechterhalten

**Problem:** "Wird die Policy-Statusleiste eigentlich während der Pause aktualisiert? Ich sehe nicht, dass sich dort was ändert." Das Dashboard blieb tatsächlich stehen, sobald der Auto-Refresh wegen knappen Rate-Limit-Budgets pausierte.
**Ursache:** Das Dashboard wird ausschließlich über `rate_limit_changed` gefüttert, das nur bei einem ECHTEN Request emittiert wird (`check_and_wait`/`update_from_headers`). Pausiert der Auto-Refresh, passiert kein Request mehr — also auch kein neuer Header, der die Anzeige antreiben könnte. Schwerwiegender: `headroom_fraction()` selbst litt am selben Problem. Die lokalen Zähler (`RateLimitRule.current`) wurden bislang nur beim NÄCHSTEN echten Request zurückgesetzt, wenn ihr Zeitfenster abgelaufen war (`_required_wait`, aufgerufen aus `check_and_wait`). Ohne Request während einer Pause blieb der Zähler beliebig lange auf dem alten (veralteten) Stand — die Pause konnte sich damit theoretisch selbst aufrechterhalten: pausiert → kein Request → Zähler zerfällt nicht → weiterhin pausiert, obwohl das Fenster bei GGG längst zurückgesetzt war.
**Lösung:** Der Zerfall abgelaufener Fenster wurde aus `_required_wait` in eine eigene Methode `_decay_expired_rules(state)` extrahiert, die jetzt auch von `headroom_fraction()` und einer neuen `snapshot()`-Methode (liefert den Anzeige-Stand ohne Seiteneffekt auf einen echten Request) aufgerufen wird. Der ohnehin laufende 1-Sekunden-UI-Timer ruft `snapshot()` jetzt bei jedem Tick ab und füttert das Dashboard daraus — unabhängig davon, ob gerade ein echter Request läuft. **Regel:** Zustand, der nur bei einem externen Ereignis aktualisiert wird (hier: ein Response-Header), muss auch ohne dieses Ereignis "gealtert" werden können, wenn er die Grundlage einer Entscheidung ist (hier: "dürfen wir gerade einen Request schicken?") — sonst kann das Ausbleiben des Ereignisses selbst zur Ursache dafür werden, dass es weiter ausbleibt.

---

## 33. Gleichmäßiger Refresh-Takt (Single-/Stash-Modus) rechnete zweimal mit der falschen Rate-Limit-Policy

**Problem:** Der neue Single-Refresh-Modus sollte im Takt der jeweils knappsten bekannten Rate-Limit-Regel laufen (bei "30 Treffer/300s" ≈ 10s). Real beobachtet liefen aber erst 75s, nach einem ersten Fix dann 35s statt der erwarteten ~10s.
**Ursache:** Zwei getrennte Bugs in `RateLimitManager.steady_pace_interval_s()`. Erstens mittelte die Methode zunächst über ALLE jemals in der Session gesehenen Policies (Maximum) statt nur über die für den aktuellen Job zutreffende — GGG vergibt pro Endpunkt-Art eine eigene Policy (bestätigt im Log: `character-request-limit` für einen einzelnen Charakter, `character-list-request-limit` für die Charakterliste, jeweils mit unterschiedlichen Limits), und eine strengere, aber gar nicht zutreffende Policy aus einer früheren Anfrage-Art dominierte das Maximum (75s ⇒ eine anderswo gesehene "5 Treffer/300s"-Regel). Nach dem Umstieg auf `_last_policy` (die zuletzt benutzte Policy — exakt das, was `check_and_wait()` ohnehin verwendet, da kein Aufrufer je einen expliziten Policy-Namen übergibt) blieb ein zweiter, subtilerer Bug: `_last_policy` ist GLOBALER, geteilter Zustand. Ein dazwischengefunkter Request an einen ANDEREN Endpunkt (z. B. ein Klick auf den normalen "Refresh"-Button, der die Charakterliste lädt) überschrieb ihn kurzzeitig — der nächste Single-Modus-Tick rechnete dann mit den Zahlen des fremden Endpunkts (35s statt ~10s).
**Lösung:** `steady_pace_interval_s(policy_name=None)` akzeptiert jetzt einen expliziten Policy-Namen (fällt ohne Angabe weiter auf `_last_policy` zurück). `MainWindow` merkt sich in `_refresh_mode_policy`, welche Policy der EIGENE letzte Job des Single-/Stash-Modus gesehen hat (ausgelesen über das neue `RateLimitManager.last_policy`-Property direkt beim Abschluss des eigenen Jobs, bevor irgendein anderer Request dazwischenfunken kann) und übergibt genau diesen Namen. **Regel:** Ein Wert, der "die zuletzt benutzte Ressource" beschreibt, ist nur dann verlässlich, wenn ausschließlich EIN Konsument ihn liest und schreibt — sobald mehrere unabhängige Anfrage-Arten denselben globalen Zeiger aktualisieren, muss jeder Konsument sich seinen eigenen, lokalen Schnappschuss merken, statt sich auf den zuletzt geschriebenen globalen Wert zu verlassen.

---

## 34. Stash-Modus schaukelte sich in eine endlose Kette von 300s-Zwangspausen — Takt lief ab dem Absenden statt ab der Antwort, und traf die Sperrschwelle punktgenau

**Problem:** "Ich bin gerade irgendwie ins 300s-Timeout gerutscht" — und kurz darauf erneut, diesmal ohne das Fenster überhaupt angefasst zu haben. Das Log zeigte zweimal `Rate-Limit: warte 289.2 s (Policy stash-request-limit)`, dazwischen exakt fünf Minuten sauberer Betrieb.
**Ursache:** Die Zwangspause selbst war korrekt berechnet (300s-Fenster minus ~11s seit dem letzten Header). Ein Skript über die echten `httpx`-Logzeilen ergab für beide Fälle exakt **29** Requests im 300s-Fenster vor dem Check — also genau die Schwelle, ab der `_required_wait` bremst (`current >= max_hits - SAFETY_MARGIN` = 30 − 1). Zwei unabhängige Fehler trieben den Zähler dorthin. **Erstens:** `MainWindow._drive_refresh_mode` setzte `_refresh_mode_next_due` beim ABSENDEN eines Jobs. Blockiert der Rate-Limiter diesen Job dann minutenlang in `check_and_wait`, ist die Fälligkeit beim Eintreffen der Antwort längst abgelaufen — der Abschluss-Handler feuerte den nächsten Pick sofort hinterher. Im Log direkt nach der ersten Sperre sichtbar: `21:35:00,850` und `21:35:02,115`, also 1.3s Abstand statt der ~11s Takt. Dieser eine Extra-Request hob die Fensterbelegung von 27 auf 29 und löste damit prompt die nächste Sperre aus — die beim Wiederanlauf wieder burstete, endlos. **Zweitens:** `steady_pace_interval_s()` rechnete `window / (max_hits - SAFETY_MARGIN)` = 300/29 ≈ 10.3s. Dieser Takt erzeugt im Dauerbetrieb exakt 29 Treffer je Fenster — also genau die Schwelle, die er vermeiden soll. Dass es überhaupt 14 Minuten gutging, lag allein daran, dass der Takt vom 1-Sekunden-UI-Tick ausgelöst wird und dadurch faktisch auf ~11s aufrundete. Beigetragen hatte außerdem der damalige Sofort-Kick bei Auswahlwechsel (`_kick_refresh_mode_after_selection`), im Log vor der ersten Sperre als zweiter eingeschobener Request erkennbar (`21:29:01`, `21:29:05`).
**Lösung:** Drei Änderungen. (1) Neu `MainWindow._note_refresh_mode_job_done()` setzt die Fälligkeit beim EINTREFFEN der Antwort (`time.monotonic() + steady_pace_interval_s(...)`), gemeinsam genutzt von allen drei Abschluss-Pfaden (Fach, Charakter, Fehler) — eine lange Rate-Limit-Wartezeit kann dadurch kein Takt-Guthaben mehr ansammeln. (2) `steady_pace_interval_s()` zieht zusätzlich 1 ab (`max_hits - SAFETY_MARGIN - 1`, bei 30/300s also 300/28 ≈ 10.7s), damit der Dauerbetrieb strikt UNTER der Bremsschwelle bleibt statt sie exakt zu treffen. (3) Der Sofort-Kick bei Auswahlwechsel wurde durch `_prioritise_selection_in_refresh_mode()` ersetzt: ein angeklicktes Fach drängelt sich in der Abarbeitungsliste nach vorn (`_refresh_mode_priority_id`, einmalig), löst aber keinen eigenen Request mehr aus. Das kostet bis zu einen Takt Wartezeit, hält die Anfragerate dafür unter allen Umständen konstant. **Regel:** Wer eine Rate begrenzen will, muss den Abstand ab dem ENDE einer Aktion messen, nicht ab ihrem Beginn — sonst wird jede Verzögerung innerhalb der Aktion als Guthaben verbucht und beim Wiederanlauf sofort in einen Burst umgesetzt, was besonders tückisch ist, wenn genau diese Verzögerung die Drosselung selbst war (die Bremse erzeugt dann den nächsten Bremsgrund). Und: ein Taktgeber, der eine Schwelle exakt trifft statt sie zu unterschreiten, hat keinen Sicherheitsabstand — die Schwelle, ab der gebremst wird, und die Zielrate im Dauerbetrieb müssen sich um mindestens eins unterscheiden.

---

## 35. Bei jedem Programmstart ein HTTP 401 — Daten-Jobs liefen los, bevor feststand, ob überhaupt ein Token da ist

**Problem:** "Wird der Token von GGG eigentlich irgendwo zwischengespeichert? Weil ich muss mich bei jedem Programmstart neu authentifizieren." Der Verdacht des Nutzers ("kommt evtl. vom vergessenen Login wenn ich das Tool starte") ließ sich im Log exakt bestätigen: **jeder** 401 lag 0,7 Sekunden hinter der Zeile "Daten-Cache geladen", also im Startvorgang, noch vor jedem Login — und traf ausschließlich `GET /stash/{league}`, nie einzelne Fächer oder Charaktere, obwohl die mit demselben Token weit häufiger laufen. Eine Auswertung über die gesamte Log-Historie: bei **42 von 58** Programmstarts kam zuerst ein 401 statt eines `/profile`-Aufrufs; in 32 dieser Fälle lag der letzte erfolgreiche Login nur Minuten zurück (teils 7 Minuten), das gespeicherte Token hätte also noch ~10 Stunden gegolten.
**Ursache:** `MainWindow.__init__` reiht den `BootstrapJob` korrekt als ersten Job ein (das war die Lehre aus #30), aber `_build_ui()` reiht direkt danach über `_populate_cached_leagues()` → `_on_league_changed()` einen `FetchStashListJob` mit ein. Findet Bootstrap **kein gültiges Token**, emittiert er nur `login_required` und kehrt zurück — ohne ein Token auf dem Client zu setzen. Der bereits eingereihte `FetchStashListJob` läuft trotzdem, geht ohne `Authorization`-Header raus und kassiert einen garantierten 401. Die Reihenfolge-Korrektur aus #30 stellte also sicher, dass Bootstrap zuerst läuft, verhinderte aber nicht, dass die nachfolgenden Daten-Jobs auch dann losfahren, wenn Bootstrap gescheitert ist. Verschärfend: der `except AuthError`-Handler in `ApiWorker.run()` rief bedingungslos `token_store.delete_token()` auf — auch bei einem 401, den wir uns durch das fehlende Token selbst eingehandelt hatten. Dieser 401 ist aber kein Urteil über das gespeicherte Token, sondern nur über den Umstand, dass keines mitgeschickt wurde.
**Lösung:** Drei Dinge. (1) `PoeApiClient.has_token` legt offen, ob überhaupt ein Token gesetzt ist. (2) `ApiWorker._skip_unauthenticated(job)` verwirft Jobs aus `_NEEDS_AUTH` (alle Daten-Endpunkte; Bootstrap/Login stellen die Anmeldung selbst her, Logout und der CDN-Icon-Download brauchen sie nicht), solange kein Token gesetzt ist — der garantierte 401 entfällt damit ersatzlos. (3) Der `AuthError`-Handler löscht das gespeicherte Token nur noch, wenn es tatsächlich mitgeschickt wurde (`self.client.has_token`). Zusätzlich protokolliert `_bootstrap()` jetzt, **warum** ein Token abgelehnt wurde (gar keines gespeichert vs. gespeichert-aber-abgelaufen, mit Alter in Stunden — nie das Token selbst), und `client._get()` loggt bei einem 401 die Antwort-Header und den Body von GGG. **Regel:** Wenn ein Setup-Job feststellt, dass eine Vorbedingung fehlt, genügt es nicht, ihn als ersten in die Queue zu stellen — die bereits eingereihten Folge-Jobs müssen die fehlgeschlagene Vorbedingung auch *prüfen*, sonst laufen sie garantiert ins Leere. Und: eine Fehlerantwort darf nur dann als Urteil über einen gespeicherten Zustand gewertet (und dieser verworfen) werden, wenn dieser Zustand bei der Anfrage überhaupt verwendet wurde — sonst zerstört ein selbstverschuldeter Fehler intakte Daten.
**Noch offen:** Warum das Token in 32 Fällen zwischen zwei Starts überhaupt ungültig/verschwunden war, ist damit noch nicht abschließend geklärt — der Credential Manager meldete keinen Lesefehler, und die Sitzungen dazwischen liefen minutenlang fehlerfrei mit demselben Token. Die neuen Log-Zeilen in `_bootstrap()` unterscheiden beim nächsten Auftreten "kein Token gespeichert" von "abgelaufen" und sollten das entscheiden. Der bedingungslose `delete_token()`-Aufruf (oben behoben) ist der wahrscheinlichste Kandidat.

---

## 36. Auto-Refresh-Zähler zeigte "939 stash tabs updated" — derselbe Zähl-Fehler wie bei der Positions-Spalte, nur an anderer Stelle

**Problem:** "In der Statusanzeige steht noch '939 stash tabs updated'." 939 war weit mehr, als die Truhe tatsächlich Fächer hat.
**Ursache:** `_update_auto_refresh_label()` nutzte `len(self._leaf_stashes)` als "Y" — dieselbe Liste, die `_tab_positions()` bis vor Kurzem ebenfalls fälschlich als Positionsgrundlage verwendet hatte, bevor sie auf `_stash_trees` umgestellt wurde (ARCHITEKTUR.md §4.7.1, dort ausführlich beschrieben, aber ohne eigenen FALLSTRICKE-Eintrag). `_leaf_stashes` beschreibt die ladbaren EINHEITEN: Ein Map-/Unique-Stash fällt als Container heraus, seine Sektionen zählen einzeln. In der Truhen-Leiste ist ein Map-Stash aber EIN Fach — seine Sektionen sind kein zusätzlicher Platz. `_count_silent_refresh()` zählte "X" ebenfalls über die rohe `stash_id`, geriet also in dieselbe Falle: zwei Sektionen desselben Map-Tabs zählten als zwei aktualisierte "Tabs".
**Lösung:** `_tab_positions()` bekam einen optionalen `league`-Parameter (bisher fest an `self._current_league` gebunden — nötig, weil `_count_silent_refresh` mit der Liga AUS DEM SIGNAL rechnet, nicht zwangsläufig der gerade aktiven, siehe FALLSTRICKE #10). `_update_auto_refresh_label()` zählt "Y" jetzt als `len(set(self._tab_positions().values()))` (eindeutige Truhenplätze), `_count_silent_refresh()` dedupliziert "X" über denselben Platz (`_tab_positions(league).get(stash_id, stash_id)`) statt über die rohe `stash_id` — zwei Sektionen desselben Map-Tabs teilen sich jetzt einen Zähl-Slot. **Regel:** Zwei Zahlen, die als Bruch nebeneinander stehen ("X von Y"), müssen dieselbe Zähleinheit verwenden — wird die Grundgesamtheit ("Y") korrigiert, aber der Fortschritts-Zähler ("X") weiterhin in der alten, feineren Einheit geführt, ergibt der Bruch wieder Unsinn, nur mit anderen Zahlen. Bei einer Datenstruktur mit zwei plausiblen "Anzahl"-Interpretationen (hier: ladbare Einheiten vs. Truhenplätze) muss JEDE Stelle, die eine Gesamtzahl bildet, explizit die richtige wählen — ein Fix an einer Stelle (Positions-Spalte) heilt die andere (Auto-Refresh-Zähler) nicht automatisch mit.

## 37. "Load All Tabs" zeigte "58/561 Tabs" statt "58/391" — dieselbe `_leaf_stashes`-Verwechslung, dritte Stelle

**Problem:** Peter meldete live einen Fortschrittsbalken "58/561 Tabs" in seiner Standard-Liga, die tatsächlich 391 Fächer hat. Ein Skript über den echten Daten-Cache bestätigte 561 exakt als Anzahl der noch abzurufenden ladbaren Einheiten (`to_fetch` in `_load_all_items`) — derselbe Fehler wie #36, nur nicht in der Auto-Refresh-Statuszeile, sondern im `QProgressDialog` von "Load All Tabs".
**Ursache:** `_load_all_items()` setzte `QProgressDialog`-Maximum und `FetchAllItemsJob`-Fortschritt direkt auf `len(to_fetch)` — die Anzahl der einzelnen API-Abrufe (jede Map-/Unique-Sektion ein eigener Request), nicht die Anzahl echter Truhenplätze. Nach #36 war bereits klar, dass `_leaf_stashes`-Ableitungen JEDE Stelle einzeln prüfen müssen; diese dritte Stelle wurde beim ersten Durchgang übersehen, weil sie technisch korrekt die Anzahl der ANFRAGEN zählte (das stimmt weiterhin) — nur eben nicht die Anzahl, die dem Nutzer als "Tabs" angezeigt wird.
**Lösung:** `FetchAllItemsJob` bekam ein neues Feld `positions: dict[str, int]` (Fach-ID → echter Truhenplatz, aus `_tab_positions()`). `_fetch_all_items()` gruppiert Fortschritt und Gesamtzahl jetzt über `positions.get(stash.id, stash.id)` statt über die rohe Fach-ID: mehrere Sektionen desselben Map-/Unique-Tabs teilen sich einen Fortschritts-Slot, der Balken bleibt also z. B. bei "1/2" stehen, bis alle Sektionen dieses EINEN Platzes durch sind, statt bei jeder Sektion einzeln hochzuzählen. Die Requests selbst laufen unverändert einzeln (jede Sektion braucht ihren eigenen API-Call) — nur die ANZEIGE zählt jetzt in Truhenplätzen. Fehlt `positions` (z. B. in älteren Tests), fällt jede Fach-ID auf sich selbst zurück — unverändertes altes Verhalten.
**Wie vermeiden:** Nach einem Fix wie #36 nicht nur nach weiteren `len(self._leaf_stashes)`-Aufrufen suchen, sondern nach JEDER Stelle, die aus einer flachen Fach-Liste eine für den Nutzer sichtbare Zahl bildet — Fortschrittsbalken und Dialoge eingeschlossen, nicht nur Status-Labels.

## 38. Baum-Reihenfolge wich von der im Spiel ab — Ordner-Inhalte standen auf oberster Ebene, weil das `folder`-Feld nie ausgewertet wurde

**Problem:** Peter verglich einen Screenshot seiner Standard-Truhe mit dem Stash-Baum: "Die Reihenfolge unterscheidet sich von dem was wir bekommen und dem was wir im Spiel sehen."
**Ursache:** Unsere API-Notiz (`docs/api-notes/ggg-api.md`) zeigte Ordner nur in der verschachtelten Form (`children`-Array im Ordner-Eintrag) — die echte Antwort liefert sie aber FLACH: jedes Fach eines Ordners steht als eigener Eintrag auf oberster Ebene und ist allein am gesetzten `folder`-Feld erkennbar, während das `children`-Feld des Ordners leer bleibt. `StashTree.set_stashes` hängte jeden Listeneintrag per `addTopLevelItem` nach oben und wertete `folder` nirgends aus. In Peters Standard-Liga waren 121 der 165 Einträge solche Ordner-Mitglieder — sie standen also alle oben statt in ihrem Ordner, und die Ordner selbst blieben leer. Verschärft wird das dadurch, dass der `index` eines Mitglieds die Zählung seines Ordners fortsetzt und sich mit denen anderer Ordner überschneidet (Ordner "Special" idx=11 → Mitglieder 12–24, Ordner "M\*" idx=12 → Mitglieder 13–17): in der nach `index` sortierten Liste schiebt sich ein fremder Ordner mitten zwischen die Mitglieder eines anderen. Zweite Folge: `_merge_known_children` behandelte einen (scheinbar kinderlosen) Ordner wie einen noch nicht entdeckten Spezial-Tab und pfropfte ihm die Mitglieder aus dem alten Baum wieder auf — dieselben Fächer standen danach zweimal im Baum, flach oben UND im Ordner. In SSF Ruthless betraf das 47 Fächer (280 Knoten statt 185).
**Beweis:** Filtert man die 121 Ordner-Mitglieder aus dem echten Cache heraus, stimmen die verbleibenden 44 Einträge der obersten Ebene ab Position 15 exakt mit dem Screenshot überein — inklusive der Folge `📁Special, Map (Remove-only), 📁M*, Map, 📁Special, 📁Div, 📁Special, 📁Jwl, 📁Special RO` und aller `metadata.colour`-Werte.
**Lösung:** `MainWindow._nest_folder_members()` formt die flache Liste in die echte Struktur um (Mitglieder unter ihren Ordner, unbekannte `folder`-IDs bleiben defensiv oben stehen) und läuft an beiden Eintrittspunkten: bei jeder frischen Liste in `_on_stash_list` **vor** dem Merge, und beim Laden des Caches, damit bestehende Caches ohne Listen-Refresh geheilt werden. Kennt der Ordner ein Mitglied bereits (aus einem früheren Abruf), ersetzt der frische Eintrag den alten, dessen entdeckte Unter-Tabs aber übernommen werden — dadurch verschwinden die Dubletten. `_merge_known_children` pfropft zusätzlich nicht mehr auf Ordner (`elif not stash.is_folder`): ein leerer Ordner ist jetzt echt leer, sonst tauchten im Spiel herausgezogene Fächer wieder auf. Standard: 165 → 44 Einträge oben, Knotenzahl unverändert 966; SSF Ruthless: 92 → 18 oben, 280 → 185 Knoten (Dubletten weg). Die Zählsemantik bleibt unberührt (391 echte Truhenplätze wie zuvor), es ändert sich nur die Baumform.
**Rest-Abweichung:** Die Positionen 1–14 stimmen weiterhin nicht exakt mit dem Spiel überein — dort ist `index` mehrfach vergeben (idx 0 achtmal, idx 1/2/3 je zweimal), weil bei Liga-Ende migrierte Remove-only-Fächer ihren alten Index behalten (#21). Für die Reihenfolge innerhalb solcher Gruppen liefert die API keinen Ordnungsschlüssel; betroffen sind optisch identische braune "Heist (Remove-only)"-Fächer.
**Wie vermeiden:** Bei Struktur-Feldern der API (`folder`, `parent`) nicht der eigenen Beispiel-Doku vertrauen, sondern gegen den echten Cache prüfen, ob das Feld überhaupt irgendwo ausgewertet wird — hier war es jahrelang im Datenmodell vorhanden und wurde nirgends gelesen.

## 39. Suche bei liga-weiten Aggregaten ruckelig — Filter lief bei jedem Tastendruck sofort, und "Stack total" summierte über verschiedene Item-Typen hinweg

**Problem (1):** "Mit jedem Tastendruck in der Suche ist das sehr langwierig" — bei "All Tabs" mit 19704 Items spürbare Verzögerung bei jedem einzelnen Zeichen.
**Ursache:** `_on_filter_text_changed()` rief `self.proxy.setFilterFixedString(text)` synchron bei jedem `textChanged`-Signal auf. Das löst `invalidateFilter()` aus, was `filterAcceptsRow()` für JEDE Zeile neu aufruft — gemessen ~23-25ms pro kompletten Durchlauf über ~20.000 Zeilen, dominiert vom Python↔Qt-Aufruf-Overhead selbst (ein gecachter statt pro Zeile neu gebauter Such-Haystack brachte im Benchmark keinen messbaren Unterschied). Bei zügigem Tippen lief dieser komplette Durchlauf nach JEDEM Buchstaben.
**Lösung:** `MainWindow._search_debounce` (`QTimer`, `SEARCH_DEBOUNCE_MS`, `setSingleShot(True)`, ursprünglich 200ms, später auf 350ms erhöht — siehe #40) — `_on_filter_text_changed()` startet nur noch diesen Timer neu, `_apply_debounced_search_filter()` wendet den Filter erst nach der Tipppause tatsächlich an. Das Umschalten in/aus dem liga-weiten Aggregat (`_enter_search_all`/`_leave_search_all`) bleibt bewusst SOFORT, da es ohnehin nur einmal pro Such-Session läuft. Zusätzlich (geringerer Effekt, aber sauberer): Such-Haystack (`ItemTableModel._search_haystacks`) und Suchtext (`ItemFilterProxy._search_text_lower`) werden einmal vorgerechnet statt bei jedem Filterdurchlauf neu zusammengebaut — hilft vor allem, wenn `invalidateFilter()` OHNE Textänderung läuft (z. B. Typ-Filter während aktiver Suche).

**Problem (2):** Direkt im Anschluss gemeldet: `"*"` in der Suche zeigte "Stack total: 604.911" — eine auf den ersten Blick unglaubwürdig hohe Zahl.
**Ursache:** Die neue Stack-Summen-Anzeige (§4.7, Statusbar) summierte JEDE stapelbare Zeile zusammen, unabhängig vom Item-Namen. Bei `"*"` (zeigt bewusst die ganze Liga) landeten Chaos Orbs, Portal Scrolls, Divine Orbs usw. alle in derselben Zahl — eine Summe über verschiedene Item-Typen hinweg ist aber bedeutungslos (Äpfel und Birnen). Der ursprüngliche Anwendungsfall ("wie viel Chaos hab ich") funktionierte nur zufällig, weil eine Namens-Suche fast immer auf einen einzigen Item-Typ eingrenzt.
**Lösung:** `_update_stack_sum()` sammelt zusätzlich die Menge der unterschiedlichen `display_name`-Werte unter den stapelbaren Treffern und zeigt die Summe nur, wenn genau EIN Name vorkommt — bei mehreren (oder keinem) bleibt das Label leer statt eine irreführende Zahl zu zeigen.
**Wie vermeiden:** Bei einer neuen "Summe über sichtbare Zeilen"-Anzeige immer mitdenken, ob die Menge der sichtbaren Zeilen bei JEDER möglichen Filter-Kombination (insbesondere "zeig alles") noch eine sinnvolle Grundgesamtheit für eine Summe ist — nicht nur den ursprünglich vorgestellten Anwendungsfall testen.

**Problem (3), der eigentliche Kern:** Trotz Dämpfer (1) weiterhin gemeldet: "dauert immer noch zu lange. Jeder Buchstabe führt zu sehr langen (Minutenlang) Pausen." Der Dämpfer allein konnte das nicht beheben — er reduziert nur, WIE OFT gefiltert wird, nicht was ein einzelner Filterdurchlauf kostet, und schon EIN einziger Tastendruck reichte für die Minuten-Pause.
**Ursache:** `_stack_sum_label` (Problem 2) hing bei seiner Einführung an `self.proxy.layoutChanged`/`rowsInserted`/`rowsRemoved` — nicht nur an `modelReset`. Mit angehängter `QTableView` (immer der Fall) emittiert `QSortFilterProxyModel` bei einer Filteränderung NICHT ein einziges Signal, sondern pro ZUSAMMENHÄNGENDEM Block neu versteckter/wieder sichtbarer Zeilen ein eigenes `rowsRemoved`/`rowsInserted`. Bei einer Textsuche über ein liga-weites Aggregat sind Treffer über die ganze Liste verstreut (Items verschiedener Fächer, nicht nach Namen sortiert) — ein Nachbau mit 19704 Items ("Currency 7" von 50 durchmischten Sorten) erzeugte **395 einzelne Signal-Aufrufe** für einen einzigen Suchtext. Jeder rief `_update_stack_sum()` mit einer erneuten `O(sichtbare Zeilen)`-Schleife (`mapToSource()` je Zeile) auf — zusammen `O(n²)`. Gemessen: **9,5 Sekunden** für einen einzigen simulierten Tastendruck bei diesen Daten; bei Peters realer Größenordnung und Rechnerlast erklärt das die "minutenlangen" Pausen.
**Lösung:** `_stack_sum_label` hängt nur noch an `modelReset` (genau EIN Signal pro `set_items()`-Aufruf, unabhängig von der Zeilenzahl). An jeder Stelle, die den Proxy-Filter sonst ändert, wird `_update_stack_sum()` stattdessen EXPLIZIT und GENAU EINMAL aufgerufen: `_apply_debounced_search_filter()`, `_on_type_toggled()`, `_apply_column_filter()`, `_clear_column_filters()`. Nachweis: derselbe 19704-Items-Testfall lief danach in **29ms** statt 9,5s — Faktor >300.
**Wie vermeiden:** Ein Handler, der intern über `proxy.rowCount()` läuft, darf NIE an `rowsInserted`/`rowsRemoved`/`layoutChanged` eines `QSortFilterProxyModel` hängen, sobald eine View angehängt ist (im Test ohne View feuern diese Signale gar nicht — ein Benchmark ohne echte `QTableView` hätte diesen Bug NICHT gefunden, siehe Problem 1, wo genau das passiert ist). `modelReset` ist das einzige Signal, das garantiert genau einmal pro Datenänderung feuert, unabhängig von der Zeilenzahl oder wie "zerstreut" die Änderung ist — für alles andere lieber explizit an der Änderungsstelle aufrufen statt sich auf Proxy-Signale zu verlassen.

## 40. Suche über sehr große Ligen: "live" filtern skaliert schlecht, egal wie klein der einzelne Filterdurchlauf ist

**Kontext:** Nach #39 lief die Suche bei Peters 19704 Items flüssig. Er meldete zwei weitere Punkte: "andere haben noch viel größere Truhen als ich" (Vorsorge) und ein "leichtes Stottern" bei ihm selbst, trotz des Dämpfers.
**Ursache des Stotterns:** Nicht der Filterdurchlauf selbst (29ms bei seiner Größe), sondern `_enter_search_all()` — die baut beim ALLERERSTEN Zeichen im Suchfeld das komplette ungefilterte Liga-Aggregat als Qt-Modell auf, BEVOR überhaupt gedämpft wird. Bei größeren Truhen skaliert das schlecht: `ItemTableModel.set_items()` selbst kostet ~0,66s bei 19704 Items, ~1,76s bei 50.000, ~3,76s bei 100.000, ~7,93s bei 200.000 — dominiert vom Aufbau der vorgerechneten Zeilen UND Such-Haystacks für JEDES Item, nicht von irgendeiner Filterung.
**Peters Vorschlag (pragmatisch übernommen):** Suche ab einer Schwelle von "live" auf "on demand" umstellen — Liste leeren, Sanduhr, nach Abschluss Ergebnis zeigen.
**Verfeinerung beim Umsetzen:** Der wirksamere Ansatzpunkt ist nicht "danach aufräumen", sondern das teure Qt-Modell für das ungefilterte Aggregat oberhalb der Schwelle **gar nicht erst aufzubauen**. Reine Python-Filterung auf den zwischengespeicherten Rohlisten (ohne jeden Qt-Umweg) kostet bei 200.000 Items nur ~180-300ms — der Rest der Zeit bis zum fertigen Ergebnis geht in Qt's eigene Modell-Reset-/Nachsortier-Maschinerie für die (viel kleinere) Treffermenge.
**Lösung:** `MainWindow.LIVE_SEARCH_ITEM_LIMIT = 50_000`. `_enter_search_all()` prüft `len(items)` aus `_league_wide_items()`: darunter unverändertes Live-Verhalten; darüber wird das Aggregat nur in `self._large_search_items` zwischengespeichert, die Tabelle bleibt leer ("X items in this league — keep typing..."), und `_apply_debounced_search_filter()` ruft stattdessen `_run_large_search()` auf, sobald der (jetzt auf 350ms erhöhte) Dämpfer abläuft. Diese filtert reines Python über die zwischengespeicherten Listen (`ItemTableModel._build_haystack()`, wiederverwendet — kein doppelter Code) und übergibt NUR die Treffer an `table_model.set_items()`. Während der Filterung zeigt `QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)` eine Sanduhr statt eines eigenen Fortschrittsdialogs (die Aktion ist kurz genug, dass ein Dialog überdimensioniert wäre). `"*"` funktioniert weiterhin (zeigt dann alle — bewusst in Kauf genommene Ausnahme, in der doch das komplette, größere Modell aufgebaut wird, aber nur auf explizite Anforderung).
**Gemessen (Echtpfad, mehrere Läufe zum Ausschluss von Kaltstart-Effekten):** 50.000 Items ≈ 82ms, 100.000 ≈ 162ms, 200.000 ≈ 350ms im eingeschwungenen Zustand (der allererste Suchlauf nach Programmstart kann bis ~800ms brauchen — Pydantic-/Qt-Kaltstart, kein wiederkehrender Effekt).
**Wie vermeiden:** Bei einer "je mehr Daten, desto langsamer"-Beschwerde nicht am naheliegendsten Symptom (dem Filterdurchlauf) ansetzen, ohne vorher zu messen, WAS wirklich die Zeit kostet — hier war es der Modell-AUFBAU, nicht das Filtern selbst.

---

## 41. poe.ninja-Preis-Anbindung: externe API brach ohne Vorankündigung um, zwei eigene Zuordnungsfehler vor dem Ausliefern gefangen

**Kontext:** Value-Spalte + Gesamtwert-Anzeige (§ARCHITEKTUR.md §4.14), Umsetzung 2026-07-29.

**Problem 1 — die dokumentierte poe.ninja-API existiert nicht mehr.** Jede kursierende Doku (mehrere GitHub-Repos, Blogposts) beschreibt `https://poe.ninja/api/data/currencyoverview` & Co. — diese Routen liefern inzwischen ausnahmslos 404. Recherche ergab: poe.ninja hat seine komplette Economy-API am **2026-06-28** ohne Vorankündigung umgestellt.
**Lösung:** Aktuelle Routen empirisch ermittelt (drei getrennte Endpunkte: `stash/current/currency/overview`, `stash/current/item/overview`, `exchange/current/overview`, siehe §4.14). Da poe.ninja selbst keine Stabilitätszusage für diese Endpunkte macht, ist `fetch_price_index()` bewusst pro Kategorie fehlertolerant (`_get()` fängt jeden `httpx.HTTPError`, gibt `None` zurück) — eine erneute stille Umstellung soll künftig nur einzelne Preisgruppen leeren lassen, nie die ganze Funktion crashen.
**Wie vermeiden:** Bei EINER externen, nicht offiziell versionierten API (kein SemVer, keine Deprecation-Policy) grundsätzlich mit Breaking Changes rechnen — jeder Kategorie-Abruf einzeln absichern, nie die ganze Preis-Funktion von einem einzelnen Request abhängig machen.

**Problem 2 — Zeilen-Reihenfolge im JSON konnte den Basis-Preis eines link-bewussten Namens unerreichbar machen.** `_merge_item()` verarbeitete Zeilen ursprünglich einzeln: eine Zeile ohne `links`-Feld ging direkt nach `_simple`, eine mit `links` nach `_links`. Stand die Basis-Zeile eines Namens (z. B. "Oni-Goroshi" ohne Link-Angabe) im JSON VOR seiner 6-Link-Zeile, landete der Basis-Preis isoliert in `_simple` — `PriceIndex.price_for()` prüft für einen bekanntermaßen link-bewussten Namen aber NUR noch `_links`, findet den Bucket `None` dort nie und lieferte für ein Item mit 0-4 Links fälschlich `None` (Preis unbekannt) statt des tatsächlichen Basis-Preises.
**Gefangen:** Beim Schreiben selbst, noch vor jedem Live-Test — Gegenprobe (naive Zeilen-für-Zeilen-Version wiederhergestellt) bestätigte den exakten Fehler in `test_merge_item_keeps_base_price_reachable_alongside_link_price`.
**Lösung:** Erst ALLE Zeilen eines Preis-Typs nach Name gruppieren, DANN pro Name entscheiden, ob überhaupt eine Zeile ein `links`-Feld trägt — erst danach in `_links` (mit allen Buckets inkl. Basis) oder `_simple` einsortieren.

**Problem 3 — Chaos Orb fehlt in der Preisliste.** poe.ninja führt Chaos Orb nicht gegen sich selbst (alle `chaosEquivalent`/`chaosValue`-Felder SIND bereits in Chaos) — ohne Sonderbehandlung wäre der am häufigsten gehandhabte Gegenstand im Spiel fälschlich "Preis unbekannt".
**Lösung:** `PriceIndex.__init__` seedet `_simple["Chaos Orb"] = 1.0` fest.

**Grundsatzentscheidung — Gems/Uniques lieber unbepreist als falsch bepreist.** poe.ninja führt pro Gem-Name mehrere Preis-Varianten (Level/Qualität/Corrupted, real bis Faktor 13 Unterschied) und pro Unique-Waffe/Rüstung optional 5-/6-Link-Sonderpreise. `PriceIndex._gem_price` verlangt einen EXAKTEN Treffer auf allen drei Gem-Werten und liefert sonst `None` statt eines Näherungswerts — dieselbe Lehre wie bei der Stack-Summe (#39): ein falscher Wert um eine Größenordnung schadet mehr als ein leeres Feld.

---

## 42. "Load All Tabs" schien eingefroren — der Fortschrittsbalken zählte die falsche Einheit

**Problem:** Peter meldete "Load All Tabs hat irgendwelche Probleme" samt Screenshot: der Dialog stand auf "Loading stash tab 1/362:" bei 0%, ohne sichtbare Bewegung.

**Fehlgeschlagene erste Diagnose (Lehrstück für Log-Auswertung).** Eine Skript-Auswertung des Logs zeigte scheinbar sechs identische Requests hintereinander auf denselben MapStash (`/stash/Solo Self-Found/f7abb332a4`) — Schlussfolgerung damals: der Bulk-Load hängt fest und fragt endlos denselben Tab ab. **Das war falsch.** Die Ausgabezeile des Auswertungsskripts war auf 95 Zeichen gekürzt, und die URL ist bis einschließlich der Eltern-ID exakt 95 Zeichen lang — abgeschnitten wurde genau das Kind-Segment. Es waren sechs VERSCHIEDENE Sektionen (`…/f7abb332a4/bafec616ff`, `…/b098435580`, …), die Anwendung arbeitete völlig korrekt.
**Wie vermeiden:** Bei Log-Auswertungen per Skript nie auf eine feste Zeichenzahl kürzen, wenn daraus auf Gleichheit von URLs/IDs geschlossen wird — entweder ungekürzt ausgeben oder gezielt das unterscheidende Feld extrahieren. Eine "N-mal derselbe Request"-Beobachtung ist erst belastbar, wenn die verglichenen Strings nachweislich vollständig sind.

**Die echte Ursache:** Der Balken lief über TRUHENPLÄTZE, die Arbeit fällt aber pro ABRUF an. Map-/Unique-Sektionen teilen sich definitionsgemäß den Platz ihres Eltern-Tabs (#36, #37) — in Peters SSF-Liga bündelt ein einziger MapStash 365 Sektionen auf einem Platz. Der Zähler stand dadurch **67 Minuten** unverändert auf derselben Zahl, der zweitgrößte Spezial-Tab nochmal 27 Minuten. Zahlen der Liga: 1088 Abrufe gegenüber 519 Truhenplätzen, echte Gesamtdauer ~199 min, angezeigte Erwartung ~95 min.

**Spannung zu #37 — beide Zahlen sind richtig, die BESCHRIFTUNG war das Problem.** #37 hatte den Zähler bewusst von Abrufen auf Truhenplätze umgestellt, weil "58/561 Tabs" bei 391 echten Fächern falsch war. Diese Korrektur bleibt gültig: 561 Abrufe sind keine 561 Tabs. Der Fehler lag darin, daraus zu folgern, der Balken müsse Plätze zählen — ein Fortschrittsbalken muss die Einheit zeigen, in der die Arbeit anfällt.
**Lösung:** `bulk_progress` meldet jetzt BEIDE Einheiten (`done_requests`/`total_requests`, `done_slots`/`total_slots`) plus eine Restzeitschätzung. Der Balken läuft über die Abrufe, das Label nennt zusätzlich den Truhenplatz-Stand — als "tab 3 of 519", nicht als Gesamtzahl des Balkens. Regressionstest `test_load_all_tabs_request_count_advances_on_every_fetch`; der Platz-Test aus #37 bleibt daneben bestehen und prüft weiterhin, dass Sektionen die Fächer-Zahl nicht aufblähen.

**Restzeit: Soll-Takt statt reiner Messung.** Eine Schätzung aus `elapsed / done` ist am Anfang grob zu optimistisch, weil der erste Abruf ohne Taktpause läuft — bei 1088 Abrufen hätte der Dialog "etwa 5 min" für einen tatsächlich dreistündigen Lauf angezeigt (Faktor 40). Gerechnet wird deshalb mit `max(steady_pace_interval_s(), elapsed / done)`: der Soll-Takt trägt die Schätzung ab dem ersten Tick, die Messung übernimmt erst, wenn Rate-Limit-Zwangspausen die Lage tatsächlich verschlechtert haben.

---

## 43. Unique-Stash: die selbst vergebenen Fach-Namen verschwanden beim erneuten Abruf des Eltern-Fachs

**Problem:** Peter meldete mit Screenshot, dass im "Uniq"-Tab fast alle Unterfächer wieder "UniqueStash" hießen — nur eines trug noch seinen richtigen Namen ("Sceptre"). Die restlichen hatten ihn nachweislich schon einmal gehabt.

**Ursache:** Unique-Stash-Kinder sind in der GGG-API völlig namenlos; wir taufen sie nach dem ersten Item-Load selbst über `dominant_category()` und legen das Ergebnis als synthetischen Schlüssel `poeview_category` in den Tab-Metadaten ab (§ARCHITEKTUR.md §4.10). `_on_stash_children` ersetzte bei jedem erneuten Abruf des ELTERN-Fachs aber die komplette Kinderliste durch die frische API-Antwort (`tab.children = children`) — und die kennt den Stempel nicht. Alle Namen fielen zurück, und `_persist_cache()` schrieb den Verlust gleich in den Datei-Cache.

Der Screenshot erklärt sich damit exakt: das Eltern-Fach wurde um 21:28:57 abgerufen (alle Stempel weg), das eine noch benannte Fach um 21:29:37 — also NACH dem Eltern-Abruf, weshalb sein Stempel als einziger überlebte. Ausgelöst hat es ein "Load All Tabs"-Lauf, der Spezial-Tabs grundsätzlich neu abruft (§4.10) und dadurch reihum jedes Eltern-Fach anfasst.

**Warum es lange nicht auffiel:** Im Normalbetrieb kommt ein Eltern-Fach selten dran, und direkt danach lädt der Auto-Refresher nach und nach die Kinder wieder — die Namen kamen also von selbst zurück, nur eben langsam. Erst der Bulk-Lauf machte den Effekt auf einen Schlag über alle Fächer sichtbar.

**Lösung:** `_carry_over_stamps(old, new)` überträgt vor dem Ersetzen alle `poeview_`-Schlüssel anhand der Fach-ID auf die frischen Objekte. Bewusst NUR dieses Präfix: alle echten API-Felder muss die frische Antwort gewinnen, sonst klebte z. B. eine im Spiel geleerte Item-Anzahl am alten Stand (eigener Test dafür). Zusätzlich tauft `_restamp_from_cached_items()` namenlose Fächer neu, deren Items noch im Item-Cache liegen — dadurch heilen bereits beschädigte Cache-Dateien (wie Peters) beim nächsten Eltern-Abruf von selbst, ohne einen zusätzlichen Request.

**Wie vermeiden:** Selbst berechnete Daten, die in fremden Datenstrukturen mitwohnen, überleben kein pauschales Ersetzen dieser Struktur. Wo eine API-Antwort ein Objekt komplett neu liefert, gehört jede eigene Anreicherung explizit mit übernommen — oder sie muss außerhalb des ersetzten Objekts liegen. Das `poeview_`-Präfix macht wenigstens maschinell entscheidbar, was "unser" ist.

---

## 44. Unique-Stash: Remove-only-Kinder zeigten nur "(Remove-only)" statt der Kategorie

**Problem:** Peter meldete mit Screenshot: unter einem Remove-only-Uniq-Tab ("u6 (Remove-only)") hießen alle Kinder nur "(Remove-only)" — ohne die Kategorie ("Ring", "Sceptre", …), die #43 gerade erst repariert hatte.

**Ursache:** GGG liefert einen Zusatz-Hinweis wie " (Remove-only)" nicht als eigenes Feld, sondern im `name`-Feld des Kindes selbst, erkennbar am führenden Leerzeichen — dieselbe Struktur wie bei Map-Kindern (§ARCHITEKTUR.md §4.10, Beispiel "Death and Taxes (Remove-only)"). Für Map-Kinder wird das schon lange richtig behandelt: der Suffix hängt sich an `metadata.map.name` an. Für Unique-Kinder fehlte diese Unterscheidung an drei Stellen (`StashTab.display_name`, `MainWindow._stamp_category`, `_restamp_from_cached_items`) — sie prüften nur `tab.name.strip()`, und "(Remove-only)".strip() ist truthy. Ein reiner Suffix ohne echten Namen zählte damit als "hat schon einen brauchbaren Namen": `display_name` gab ihn direkt zurück (ohne Kategorie davor), und `_stamp_category` stempelte gar nicht erst.

**Lösung:** `models.is_ggg_suffix(name)` erkennt den Fall zentral (führendes Leerzeichen). `display_name` hängt den Suffix jetzt auch bei Unique-Kindern an die (evtl. noch fehlende) Kategorie an, statt ihn als kompletten Namen zu behandeln; `_stamp_category` und `_restamp_from_cached_items` werten ihn nicht mehr als "schon benannt".

**Wie vermeiden:** Als #43 geschrieben wurde, fiel dieser Fall nicht auf, weil kein Testfall einen Unique-Stash-Tab MIT Remove-only-Suffix abdeckte — nur der Suffix bei Map-Kindern und der einfache namenlose Unique-Fall waren getestet. Bei einer Sonderbehandlung, die für EINE Tab-Art (Map-Kinder) schon existiert, lohnt sich die Nachfrage, ob dieselbe Struktur auch bei verwandten Tab-Arten (hier: Unique-Kinder) auftreten kann — GGGs Suffix-Konvention war hier fach-typübergreifend, unsere Behandlung davon nicht.

---

## 45. Rate-Limit-Dashboard zeigte den Verbrauch bis zum vollen Fensterablauf unverändert an

**Problem:** Peter, mit Screenshot ("Policy: stash-request-limit (Paused) — 0/15·10s — 23/30·300s"): "müsste sich das im Laufe der Pausierung nicht verändern? Das sollte doch wieder weniger werden je länger ich pausiere, oder?"

**Ursache:** `RateLimitRule.snapshot()` gab unverändert `self.current` zurück — den zuletzt von GGG gemeldeten Verbrauch. Der einzige Mechanismus, der diesen Wert je änderte, war `_decay_expired_rules()`: ein harter Sprung auf 0, aber erst wenn das GESAMTE Fenster seit dem letzten Header-Update verstrichen ist (bewusst so für die reale Warte-Entscheidung, #32/#34 — konservative Worst-Case-Annahme, dass alle Treffer gleich zu Fensterbeginn lagen). Für die Anzeige hieß das: "23/30" stand bis zu 300 Sekunden lang exakt gleich da und sprang dann abrupt auf "0/30" — obwohl GGGs Fenster gleitend ist und einzelne Treffer laufend herausaltern.

**Erster Versuch war zu grob — Peters Nachfrage deckte es auf.** Die erste Fassung schätzte pauschal linear ab (`current * (1 - elapsed/window_s)`), also eine gleichmäßige Verteilung ALLER Treffer übers Fenster. Peter rechnete nach: "die Anzeige sollte doch genauso schnell wieder runterticken wie rauf, also alle ca. 11s ein Tick down?" Das ist korrekt und die Pauschal-Schätzung traf es nicht: bei 23 Treffern über 300s ergab sie einen Tick alle ~13s, und nach einem Burst (z. B. "Load All Tabs") hätte sie gleichmäßig abgeklungen, obwohl die Treffer real alle zusammen herausfallen. Der Denkfehler: die Zeitpunkte sind gar nicht unbekannt — unsere eigenen Requests laufen alle durch diesen Manager.

**Lösung — zweigeteilt nach dem, was wir wirklich wissen.** `PolicyState.request_times` schreibt bei jedem `update_from_headers` den Zeitpunkt des eigenen Requests mit (beschnitten aufs längste Fenster, bei 30/300s also höchstens ~30 Einträge). `PolicyState.display_snapshot(now)` altert diese exakt: jeder fällt genau `window_s` nach seinem eigenen Zeitpunkt heraus — beim ~11s-Takt des Stash-Modus tickt die Anzeige damit auch mit ~11s herunter, genau wie sie hochgezählt hat. Nur für Treffer, die wir NICHT selbst gemacht haben (zweite Instanz, anderes Tool, alles von vor dem App-Start; erkennbar als Differenz zwischen Header-Summe und eigenen Zeitstempeln), bleibt die gleichmäßige Verteilung die einzig mögliche Annahme und damit das lineare Abklingen.

Betroffen sind ausschließlich die beiden Anzeige-Pfade `RateLimitManager.snapshot()` (Sekunden-Tick-Polling) und `_emit()` (Callback nach jedem echten Update). Die reale Bremse (`_required_wait`, `headroom_fraction()`, `steady_pace_interval_s()`) rechnet unverändert mit dem konservativen `rule.current` weiter — Regressionstest `test_snapshot_decay_does_not_affect_the_real_wait_decision` (mit dem Rückbau in Runde 6 wieder entfernt, siehe unten) stellte sicher, dass ein rechnerisch "entspannter" Anzeigewert die tatsächliche Wartezeit nicht verkürzt.

**Nachtrag — der geschätzte Anteil ließ sich zum Teil doch messen.** Peter beobachtete danach: "'next in 2:42' stand da, aber anschließend gab es schon einen Rutsch von 23/30 auf 19/30. Das heißt doch, dass genau dieser unbekannte (geschätzte) 'next' gerade stattgefunden hat und wir darauf basierend die genauen Werte für die nachfolgenden 'nexts' ermitteln können, oder?" — richtig, und es deckte zwei Fehler auf. Erstens berücksichtigte `next_free_s` nur EIGENE Treffer; Altlast-Treffer sind älter und fallen früher heraus, die Zusage war also systematisch zu lang. Zweitens verteilte die Schätzung die Altlast über das GANZE Fenster, obwohl sie zwingend im Intervall `[letzter Header − Fenster, started_at]` liegt — läuft die App schon 200s, ist das nur noch ein Drittel davon, die Altlast klang dreimal zu langsam ab.

**Lösung:** Jeder Rückgang der Unbekannten-Zahl ist ein beobachteter Ablauf und verrät, dass dort ein Treffer genau `window_s` vorher lag (`RateLimitRule.observe_unknown`). Ab zwei Beobachtungen ist ihr Abstand gemessen (`drain_s`) und ersetzt die Schätzung. Wichtig dabei: von Ablauf zu Ablauf messen, nicht ab Beobachtungsbeginn — die Totzeit bis zum ersten Ablauf verwässerte den Mittelwert auf 29,7s statt der echten 12s (im Test aufgefallen). An Peters realer Sitzung nachgestellt (13 Altlast-Treffer aus einer Vorsitzung im 11s-Takt): ab ~200s Laufzeit misst der Manager 11,2s. Solange nichts gemessen ist, wird der Countdown als Schätzung markiert (`~2:19`) statt als Zusage ausgegeben.

**Wie vermeiden:** Drei Lehren. Erstens: ein und derselbe Zahlenwert kann für zwei Zwecke unterschiedlich genaue Antworten brauchen — eine konservative Schätzung für eine sicherheitskritische Entscheidung (nie zu früh senden) versus eine möglichst realistische für eine reine Information (was ist gerade wirklich los). Beide über denselben Rohwert laufen zu lassen erzwingt den unbequemeren Kompromiss; sie an der Ausgabe zu trennen behält die sichere Grundlage UND macht die Anzeige ehrlich. Zweitens: bevor man etwas schätzt, prüfen, ob man es nicht messen kann. Die Annahme "ohne Einzel-Zeitstempel ist nur eine Pauschalschätzung möglich" stimmte nur für fremden Traffic — der eigene läuft ohnehin komplett durch dieselbe Klasse und war damit die ganze Zeit exakt verfügbar. Drittens, der eigentliche Nachtrag: auch beim echt Unbekannten lohnt der Blick, ob man es wenigstens BEOBACHTEN kann. Die Zeitpunkte der Altlast-Treffer waren unbekannt — aber ihre Abläufe sind sichtbar, und daraus folgt ihr Takt. Eine Schätzung, die nie durch Messung abgelöst wird, obwohl laufend Messwerte anfallen, verschenkt Information.

**Zweiter Nachtrag — Runde 5 (2026-07-30, Neustart nach `bc6b0b5`):** Peter, mit Screenshot einer laufenden "Load All Tabs"-Sitzung kurz nach Programmstart: "18/30" bei "next in 0s" — und beides wirkte falsch ("hinten und vorne nicht"). Nachsimulation mit dem echten Manager-Code und den echten Request-Zeitstempeln aus dem Log (Vorsitzung endete 00:13:17, Neustart 00:13:39, Screenshot ~00:15:55) ergab: **die WAHRE Zahl im Fenster lag zu diesem Zeitpunkt bei ~27/30** (12 eigene + ~13 Altlast-Treffer der Vorsitzung), angezeigt wurden 18. Drei Ursachen identifiziert, aber bewusst noch NICHT behoben:

1. `_next_unknown_free` sagt nur EINEN Takt nach dem letzten beobachteten Ablauf voraus (`unknown_last_expiry + drain`). Bleibt der nächste Header-Rückgang aus, wird die Vorhersage negativ, auf 0 geklemmt — und bleibt dort für immer, bis der nächste Ablauf tatsächlich beobachtet wird. Erklärt das dauerhafte "next in 0s".
2. Ein Ablauf wird erst beim NÄCHSTEN Header bemerkt, also bis zu einen ganzen eigenen Request-Takt zu spät — die Vorhersage hängt dadurch am eigenen Takt statt an der Realität.
3. `drain_s()` teilt die Gesamtspanne einfach durch `unknown_expired - 1` und nimmt damit an, alle beobachteten Abläufe seien gleichmäßig verteilt. Peters früherer Rutsch (23→19, vier auf einmal) widerlegt genau das: mehrere gleichzeitige Abläufe drücken den gemessenen Takt künstlich nach unten, wodurch die geschätzten Altlast-Treffer schneller "wegschmelzen" als real.

Die eigentliche Erkenntnis dieser Runde: In einer Simulation mit IDEALEN, gleitend alternden Headern entsteht die beobachtete 18 gar nicht — dafür bräuchte es Header, die selbst schubweise statt gleitend fallen. Zusammen mit dem alten 23→19-Rutsch spricht einiges dafür, dass **GGGs Zähler intern nicht pro Treffer, sondern in Blöcken altert** — eine Annahme, die sich mit den bisherigen Daten weder beweisen noch widerlegen lässt, weil die rohen Header-Werte bislang NIRGENDS geloggt wurden (nur "dass" ein Request lief, nie "was" der Header meldete).

**Bewusste Entscheidung, noch nicht zu fixen:** Nach mehreren Runden falscher Annahmen in diesem Eintrag (siehe oben) erst Ground Truth sammeln, dann reparieren — nicht wieder raten. Umgesetzt: `RateLimitManager._log_header_detail()` schreibt jetzt bei jedem `update_from_headers` eine Zeile je Regel mit den rohen Werten (`current/max`, `window_s`, `lock_rest`) plus unserer Inferenz (`eigene_im_fenster`, `unbekannt`, `unbekannt_abgelaufen`, `drain`) — bewusst auf INFO-Ebene, damit ein normaler Lauf sie bereits mitschreibt. Nächster Schritt: eine reale Sitzung (idealerweise mit Bulk-Load) laufen lassen und anhand der geloggten Header klären, ob GGG wirklich schubweise altert, bevor die Schätzer-Logik angefasst wird.

**Dritter Nachtrag — Runde 6 (2026-07-30, Auflösung): der Verdacht aus Runde 5 stimmte.** Peter ließ die App mit dem neuen Header-Logging laufen ("ok, habs jetzt laufen lassen, schau mal nach"). Eine komplett frische Session (keinerlei Altlast, jeder Treffer garantiert eigener) zeigte in der 30/300s-Regel: der Zähler stieg im ~11s-Takt sauber von 1 auf 27 — und sprang dann **um 4-5 auf einmal**, 11-mal in Folge, im Abstand von durchschnittlich **59,7 Sekunden** (Schwankung 55–66s durch Aliasing zwischen dem ~11s-Eigentakt und dem ~60s-Server-Takt). Ein einzelner Treffer kann unmöglich nach 65 Sekunden aus einem 300s-Fenster fallen — GGG zählt diese Regel offenbar in **~5 Blöcken à ~60s** (300÷5=60, und 60s÷11s≈5,4 Treffer passen exakt zu den beobachteten Sprunggrößen), nicht gleitend pro Einzeltreffer, wie das gesamte bisherige Modell angenommen hatte.

**Konsequenz — Rückbau statt weiterer Verfeinerung.** Fünf Runden lang wurde ein falsches Modell (gleitendes Pro-Treffer-Altern) immer genauer ausgebaut, statt die Grundannahme infrage zu stellen. Statt einer sechsten Korrekturrunde: `RateLimitRule.current` wird jetzt unverändert als der zuletzt gemeldete Rohwert angezeigt, ohne jede Interpolation. `PolicyState.request_times`, `RateLimitRule.observe_unknown`/`drain_s`, `RateLimitManager.window_coverage()` und der Sync-Balken im Dashboard sind ersatzlos entfernt — sie modellierten alle dasselbe, jetzt widerlegte Gleitfenster-Verhalten. Übrig geblieben ist nur `RateLimitRule.observe()`: merkt sich JEDE beobachtete Absenkung (unabhängig von ihrer Größe) und lernt daraus den groben Abstand zwischen zwei Absenkungen (`drop_interval_s`). `next_free_s` schätzt daraus, wann die nächste fällig ist — keine Zusage für einen bestimmten Treffer mehr, sondern ehrlich der gelernte Rhythmus, im Dashboard konsequent mit `~` markiert. An den echten Header-Logs verifiziert: die Vorhersage läuft sauber auf 0 herunter und trifft den realen Sprung auf die Sekunde genau.

**Wie vermeiden — die vierte Lehre:** Wenn eine Korrektur eine Korrektur einer Korrektur nötig macht, prüfen, ob nicht die ganz ursprüngliche Prämisse falsch ist, statt die nächste Fein-Justierung anzugehen. Fünf Runden lang wurde technisch sauber gearbeitet (jede mit Test, Gegenprobe, Verifikation an realen Daten) — aber alle innerhalb eines Modells, dessen Grundannahme nie mit echten Rohdaten geprüft wurde. Das Header-Logging aus Runde 5 war der Wendepunkt: erst echte Ground-Truth-Daten zeigten, dass die Prämisse selbst falsch war, nicht nur ihre Feinheiten. Eine einfachere, ehrlichere Lösung (roher Wert + grobe Schätzung) schlägt am Ende ein kompliziertes, aber falsches Modell.

## 46. Online-Funktionen blieben ohne gültigen Login anklickbar — "Load All Tabs" hing dadurch für immer bei 0 %

**Problem:** Peter: "Wir müssen verhindern, dass man Online-Funktionen (wie z. B. 'Load All Tabs') ausführen kann, wenn man nicht eingeloggt ist."

**Ursache:** Der Daten-Cache überlebt einen Neustart und macht Liga, Charakterliste und Stash-Baum auch OHNE Login sichtbar (`_restore_cached_data`) — das ist gewollt, damit gecachte Daten offline durchsuchbar bleiben. Die Toolbar-Buttons für echte Online-Funktionen ("⟳ Refresh", "⇊ Load All Tabs", der Refresh-Modus-Umschalter) prüften den Login-Status aber gar nicht selbst: sie blieben unabhängig von `_logged_in` immer anklickbar. Ein Klick auf "Load All Tabs" öffnete den Fortschrittsdialog und reichte den Job an den Worker weiter — der verwarf ihn dort lautlos (`ApiWorker._skip_unauthenticated`, FALLSTRICKE #35), ohne jede Fehlermeldung. Der Dialog blieb dadurch für immer bei 0 % stehen, ohne erkennbaren Grund.

**Lösung:** Neue `MainWindow._update_online_controls_enabled()` koppelt `_refresh_action`, `_load_all_action` und den Refresh-Modus-Umschalter an `self._logged_in` — aufgerufen beim initialen `_build_ui()` sowie in `_on_logged_in`/`_on_login_required`, den beiden einzigen Stellen, die diesen Zustand ändern. Bewusst NICHT gesperrt: Stash-Baum, Charakterliste und Liga-Auswahl, da die dort ausgelösten Fetches ohnehin lautlos verworfen werden und gecachte Inhalte weiter angezeigt werden sollen — nur die Aktionen, die sichtbar (Dialog, Statuszeile) etwas ANKÜNDIGEN, das ohne Login gar nicht stattfinden kann, brauchen die Sperre. "💾 Export CSV" bleibt ebenfalls aktiv — das ist eine rein lokale Operation auf bereits geladenen/gecachten Daten, keine Online-Funktion.

**Wie vermeiden:** Ein bestehender Cache-Mechanismus (hier: Offline-Sichtbarkeit gecachter Daten) kann eine an anderer Stelle getroffene Sicherheitsannahme unbemerkt aushebeln — der Kommentar bei `_logged_in`s Initialisierung ging davon aus, der `_current_league`-Guard allein reiche aus, weil eine aktive Liga einen erfolgreichen Login voraussetze. Das stimmte nicht mehr, sobald `_current_league` auch aus dem Cache gesetzt werden kann. Bei jedem neuen Cache-/Persistenz-Mechanismus lohnt der Rückblick, ob er eine woanders dokumentierte Annahme still unterläuft.

## 47. Erneut 289s Zwangspause — der gleichmäßige Takt rechnete, als wäre er der einzige Verbraucher des Fensters

**Problem:** Peter, direkt nach dem Umbau aus #45 Runde 6: "Dafür sind wir jetzt wieder in den 300s Timeout gerutscht." Log: `21:50:07 Rate-Limit: warte 289.2 s (Policy stash-request-limit)`.

**Ursache:** Das neue Header-Logging (#45) machte den Ablauf lückenlos sichtbar. Die Sitzung startete 21:45:41; in den ersten 55 Sekunden liefen **18 ungetaktete Requests** — Programmstart-Abrufe plus Klicks auf noch nicht geladene Fächer, die bei einem Cache-Miss sofort feuern (kein Takt, per Design). Danach übernahm der Stash-Modus mit seinem gleichmäßigen ~11s-Takt und zählte das Fenster stur weiter hoch: 18 → 29/30 um 21:49:56. Bei 29 greift `_required_wait` (`current >= max_hits - SAFETY_MARGIN`) und sperrt das volle Fenster.

Der Denkfehler steckte in `steady_pace_interval_s`: Der Takt `window / (max_hits - SAFETY_MARGIN - 1)` = 300/28 ≈ 10.7s hält im Dauerbetrieb genau 28 Treffer im Fenster — **eine einzige** unter der Bremsschwelle 29. Diese Rechnung unterstellt aber zweierlei, das real nie stimmt: dass das Fenster leer startet, und dass ausschließlich getaktete Requests darin landen. Tatsächlich teilen sich Takt und ungetaktete Requests (Klicks, Liga-Wechsel, Programmstart) dasselbe Kontingent. Jeder einzelne davon frisst die Restmarge komplett auf. FALLSTRICKE #34 hatte den Nenner schon von 29 auf 28 korrigiert — das verschob das Problem nur um einen Treffer, statt es zu lösen.

Verschärfend: In den ersten `window_s` nach dem Start fällt überhaupt nichts wieder heraus (GGG senkt blockweise, #45 Runde 6). Ein bloß proportionales Ausbremsen bei steigendem Zähler hätte deshalb nicht gereicht — nachgerechnet erreicht der Zähler auch langsam getaktet unweigerlich die Schwelle, weil bis zur ersten Absenkung schlicht kein Platz frei wird.

**Lösung:** Neue harte Obergrenze `RateLimitManager.pacing_blocked()`, abgefragt in `MainWindow._drive_refresh_mode()`. Der Takt darf das Fenster nur bis `PACING_FILL_LIMIT` (0.85) der Bremsschwelle füllen und pausiert darüber, bis GGGs Zähler wieder sinkt. Bei 30/300s: Stopp ab 25 statt Zwangspause ab 29 — vier Treffer Reserve für alles Ungetaktete. Bewusst als ANTEIL statt fester Reserve formuliert, damit knappe Kontingente nutzbar bleiben: bei "5 pro 300s" ergäbe ein fester Abzug von 3 eine Obergrenze von 1, der Takt käme nie zum Zug. Am echten Log der Timeout-Sitzung nachgestellt: der Takt hätte um 21:49:19 bei 25/30 pausiert, also vier Requests vor der Sperre.

Die Pause steht im Countdown-Label (`Refresh mode: Stash — waiting for rate-limit headroom`) statt eines bei 0s hängenden Countdowns — dieselbe Lehre wie bei #42/#45: eine korrekte, aber unerklärte Wartephase ist von einem Hänger nicht zu unterscheiden.

**Wie vermeiden:** Eine Ratenbegrenzung, die aus einem Sollwert rückwärts gerechnet wird ("wie schnell darf ich takten, damit ich das Limit gerade nicht reiße"), ist nur so gut wie die Annahme, dass sie der einzige Verbraucher ist. Sobald es einen zweiten, ungetakteten Pfad auf dasselbe Kontingent gibt, braucht es zusätzlich eine Messung des IST-Zustands mit hartem Stopp — der berechnete Takt allein kann das nicht auffangen, egal wie sorgfältig sein Nenner gewählt ist. Drei Anläufe (#34 zweimal, dann dieser) haben am Nenner geschraubt; nötig war ein anderer Mechanismus.

## 48. Liga-Wechsel trugen weiterhin zur 300s-Zwangspause bei — ungebremster Listen-Abruf plus eine Lücke im frischen pacing_blocked()-Guard

**Problem:** Nächster Punkt aus ToDo.md ("300s-Zwangspausen kommen vom Liga-Wechseln", diagnostiziert 2026-07-29): jeder Liga-Wechsel feuert ungebremst `FetchStashListJob(league)`, und `_on_league_changed` setzt `_refresh_mode_next_due = 0.0`, wodurch der Refresh-Modus fast zeitgleich sein erstes Fach der neuen Liga nachlegt. Vier schnelle Wechsel hintereinander addierten damals ~8 Extra-Requests zum Fenster.

**Ursache, Teil 1 — der Listen-Abruf selbst.** `FetchStashListJob` läuft unter einer eigenen Policy (`stash-list-request-limit`, getrennt von `stash-request-limit` für einzelne Fächer) und wurde bei jedem Wechsel bedingungslos abgeschickt — ohne jede Rücksicht darauf, wie voll dieses Fenster gerade ist.

**Ursache, Teil 2 — eine frische Lücke im gerade erst gebauten `pacing_blocked()` (#47).** `MainWindow._refresh_mode_policy` merkt sich seit FALLSTRICKE #33 die Policy des EIGENEN letzten Refresh-Modus-Jobs, damit `pacing_blocked()`/`steady_pace_interval_s()` nicht auf den globalen, von jedem beliebigen Request überschreibbaren `RateLimitManager._last_policy` zurückfallen müssen. `_on_league_changed` UND `_on_refresh_mode_changed` setzten dieses Feld aber bei jedem Wechsel auf `None` — ohne ersichtlichen Grund, denn die Policy einer Fach-Anfrage ist liga-unabhängig (dasselbe GGG-Endpoint, unabhängig davon, welche Liga gerade offen ist). Bis zum ersten abgeschlossenen Job der neuen Liga fiel `pacing_blocked(None)` dadurch exakt auf den kontaminierbaren globalen Fallback zurück — in genau dem Moment, in dem der vorangehende `FetchStashListJob` (andere Policy!) `_last_policy` zuletzt überschrieben hatte. `pacing_blocked` prüfte dann die Fülle der FALSCHEN Regel (`stash-list-request-limit` statt `stash-request-limit`) und ließ den Refresh-Modus ungebremst durch — der frisch gebaute Schutz aus #47 griff damit ausgerechnet im hier beschriebenen Szenario nicht.

**Lösung:** Zwei Änderungen. (1) `_on_league_changed` prüft vor dem `FetchStashListJob`-Aufruf `rate_limiter.pacing_blocked("stash-list-request-limit")` — bei zu vollem Fenster bleibt der gecachte Baum stehen, der nächste Auto-Sweep oder ein manueller Refresh bestätigt die Liste später nach. (2) `_refresh_mode_policy` wird bei Liga- und Modus-Wechsel NICHT mehr auf `None` zurückgesetzt — der zuletzt bekannte Wert bleibt gültig, bis ein neuer eigener Job ihn ersetzt.

**Wie vermeiden:** Ein lokaler Schnappschuss, der genau deshalb existiert, um einen kontaminierbaren globalen Zustand zu vermeiden (FALLSTRICKE #33), darf nicht routinemäßig bei jedem Kontextwechsel mit-zurückgesetzt werden, "um sauber zu machen" — jeder Reset ist ein Zeitfenster, in dem der Code wieder auf den ursprünglich vermiedenen globalen Zustand zurückfällt. Vor einem Reset lohnt die Frage: Ändert sich der Wert durch DIESEN Wechsel tatsächlich (hier: nein, die Policy hängt am Endpunkt-Typ, nicht an der Liga), oder wird er nur aus Gewohnheit mit den anderen Feldern im selben Block zurückgesetzt?

## 49. Preis-Cache hielt ein leeres poe.ninja-Ergebnis 6 Stunden lang fest — und SSF-Ligen liefern grundsätzlich keine Preise

**Problem:** Peter: "Hab gerade die Standard-Liga angeschaut und nur 3 Items mit Wert gefunden." Der Preis-Cache (`price-cache.json`) enthielt für "Standard" tatsächlich nur einen einzigen Eintrag (`{"Chaos Orb": 1.0}`, die eingebaute Referenzwährung) statt der üblichen tausenden Preise.

**Ursache, Teil 1 — ein leerer Abruf wurde wie ein erfolgreicher behandelt.** Direkt gegen poe.ninja getestet: `fetch_price_index("Standard")` lieferte im selben Moment 2178 Preise, 868 Gem-Varianten, 293 Link-Buckets — die Daten sind da, poe.ninja funktioniert. Der Cache-Eintrag stammte von einem FRÜHEREN Abruf, der aus unbekanntem, vermutlich transientem Grund (kurzzeitig leere Antwort von poe.ninja) mit null Treffern zurückkam. `price_cache.save()` unterschied nie zwischen "erfolgreich abgerufen, Liga hat halt kaum Daten" und "im Grunde nichts angekommen" — beides bekam dieselbe 6-Stunden-TTL. Ein einmaliger Ausrutscher blockierte dadurch bis zu sechs Stunden lang jede erneute Preisanzeige für diese Liga.

**Ursache, Teil 2 — eine echte, dauerhafte Grenze der Datenquelle.** poe.ninjas eigene Liga-Liste (`GET /poe1/api/economy/leagues`) enthielt zum Zeitpunkt der Untersuchung ausschließlich `Allflame`, `Hardcore Allflame`, `Standard`, `Hardcore` — Peters `Solo Self-Found` und `SSF Ruthless` fehlten komplett, live bestätigt mit null Zeilen für JEDEN Preistyp. Poe.ninjas Preise stammen aus beobachteter Handelsaktivität (öffentliche Verkaufs-Stash-Tabs); in SSF kann niemand handeln, also gibt es dort nichts zu beobachten. Für SSF-Ligen wird der Value-Anzeige deshalb PRINZIPIELL nie mehr als vereinzelte Zufallstreffer liefern (z. B. wenn ein Item zufällig denselben Namen wie eine andere, getrackte Liga hat) — das ist keine Fehlfunktion von PoE-VIEW2, sondern eine Eigenschaft der Datenquelle.

**Lösung (nur Teil 1, siehe "Zurückgestellt" unten für Teil 2):** `PriceIndex.is_empty` erkennt "außer der Chaos-Orb-Referenz keine einzige echte Preiszeile". `price_cache.save()` vermerkt dieses Flag im Cache-Eintrag; `load()` wendet ohne explizite TTL-Angabe eine kürzere `EMPTY_TTL_SECONDS` (1h statt 6h) an, wenn das Flag gesetzt ist. Bewusst nicht sofort erneut abrufen (z. B. bei jedem Liga-Wechsel) — eine LEGITIM leere Liga (wie SSF) würde sonst bei jedem Wechsel erneut ~30 unnötige Requests gegen poe.ninja auslösen.

**Zurückgestellt (Peter, 2026-07-30):** Für SSF vorerst nichts weiter unternehmen — Value bleibt dort leer. Zwei Ideen für später vorgemerkt (ToDo.md): (1) für Currency-Items in SSF ersatzweise den Händlerkurs einer getrackten Nicht-SSF-Liga als Näherung anzeigen (Currency-Werte sind zwischen Ligen tendenziell ähnlicher als Equipment-Werte); (2) eine eigene "Power"-artige Bewertung für Items, deren SSF-Wert nicht am Handelspreis hängt (ein Mageblood oder ein 6-Link ist in SSF genauso wertvoll wie überall sonst) — müsste aus mehreren Item-Eigenschaften selbst hergeleitet werden, kein poe.ninja-Datenpunkt.

**Wie vermeiden:** Ein Cache-Eintrag sollte nicht nur "wie alt" wissen, sondern auch "wie vertrauenswürdig" — ein Ergebnis, das verdächtig nach einem Fehlschlag aussieht (hier: fast komplett leer), verdient eine kürzere Gültigkeit als ein Ergebnis, das plausibel echt ist. Und: bevor man ein "die Daten fehlen"-Symptom repariert, lohnt der Blick, ob die Datenquelle die Daten überhaupt jemals hatte — sonst repariert man ewig an einem Symptom, dessen Ursache außerhalb der eigenen Kontrolle liegt.

## 50. Externe-Tools-Rechtsklick: zwei von drei URL-Schemata nicht öffentlich dokumentiert — Craft of Exile am Ende ganz zurückgezogen

**Ausgangslage:** ToDo.md wollte einen Rechtsklick auf ein Item mit Links zu PoEDB, poe.ninja und Craft of Exile. Für PoEDB und das (inzwischen unter poewiki.net laufende) PoE-Wiki ist das URL-Schema ein stabiles, gut bekanntes MediaWiki-Muster (`.../us/<Name_mit_Unterstrichen>` bzw. `.../wiki/<Name_mit_Unterstrichen>`) — live gegenrecherchiert und bestätigt.

**Problem:** Für poe.ninja und Craft of Exile existiert dagegen KEINE öffentlich dokumentierte Möglichkeit, per URL direkt zu einem bestimmten Item zu springen — beide Recherchen (WebSearch + WebFetch gegen die echten Seiten) fanden nur interne numerische IDs (CoE: `?b=<id>&bi=<id>`) bzw. gar keine Doku. Ein geratenes Schema hätte bei jedem Rechtsklick einen kaputten Link geöffnet, ohne dass das im Test auffällt (Tests prüfen String-Bildung, nicht ob die echte Seite dahinter existiert).

**Lösung, Teil 1 (poe.ninja):** Peter kannte aus eigener Nutzung einen echten funktionierenden Link (`https://poe.ninja/poe1/economy/allflame/currency/hinekoras-lock`), der das Schema `economy/<liga-slug>/currency/<item-slug>` verriet — aber nachweislich nur für die Currency-Kategorie. Deshalb bekommt NUR `frameType == 5` (Currency/Fragmente) einen poe.ninja-Link; alles andere lieber ganz ohne Eintrag als mit einem Link ins Leere.

**Versuch, Teil 2 (Craft of Exile) — am Ende zurückgenommen:** Statt eines Deep-Links sollte PoEs eigenes Strg+Alt+C-Textformat aus den vorhandenen Item-Feldern nachgebaut (`item_export_text`), in die Zwischenablage gelegt und CoEs "Import" darauf losgelassen werden. Peters erster Live-Test bestätigte das Grundformat, meldete aber eine fehlende `Item Class:`-Kopfzeile zurück (z. B. "Item Class: Rings") — behoben mit einer festen Zuordnungstabelle (`_ITEM_CLASS_NAMES`) statt einer Pluralisierungsheuristik, weil sich Ausnahmen wie bei Waffen ("One Handed Sword" → "One Hand Swords", NICHT die naive Mehrzahl "One Handed Swords") nicht regelhaft ableiten lassen, nur auswendig hinterlegen.

Der zweite Live-Test (nach dem Item-Class-Fix) zeigte aber: CoEs Import-Dialog lehnt den Text mit einer harten Fehlermeldung komplett ab, wenn die Mods nicht im "Advanced mod descriptions"-Format vorliegen (eine PoE-Client-eigene Option) — einer Tag-Kopfzeile pro Mod (`{ Implicit Modifier — Elemental, Fire, Resistance }`) plus Wertspanne statt Wälzwert (`+20(20-30)%` statt `+29%`). Das ist eine ECHTE, dauerhafte Datenlücke, kein Parsing-Bug unsererseits: gegen Peters realen 47-MB-Stash-Cache geprüft, trägt KEIN einziges Item je ein "extended"-Feld mit Mod-Tags/Tier/Spanne — GGGs OAuth-API liefert für `explicitMods`/`implicitMods` ausschließlich den fertig gerenderten Text. Ohne externe Mod-Datenbank (z. B. RePoE-Dumps, die Wälzwert-Text auf Tier/Tags/Spanne zurückführen) schlägt der Import IMMER fehl, nicht nur ungenau — ein eigenständiges, deutlich größeres Vorhaben.

**Entscheidung (Peter, 2026-07-31):** Craft-of-Exile-Menüpunkt komplett entfernt (`craft_of_exile_supported`, `item_export_text`, `_open_craft_of_exile`, alle zugehörigen Tests) statt einen wissentlich immer fehlschlagenden Import anzubieten. PoEDB/Wiki/poe.ninja bleiben. Zurückgestellt in ToDo.md, bis eine Mod-Datenbank-Anbindung als eigenes Vorhaben ansteht.

**Nachtrag 2026-08-12 — derselbe Export, anderes Ziel, und diesmal trägt er.** Peters Betatester fragte nach Path of Building. Der entscheidende Unterschied steckt in einer einzigen Taste: CoE verlangt **Strg+ALT+C** (das "Advanced"-Format mit Mod-Tags/Tier/Spanne, die GGG nie liefert), PoBs eigener Hilfetext nennt **Strg+C** — das schlichte Item-Textformat, dessen Bestandteile wir vollständig haben. Zusätzlich in PoBs quelloffenem Parser (`Classes/Item.lua`, `Item:ParseRaw`) nachgesehen statt sich auf die Erinnerung ans Format zu verlassen: `Rarity:` schaltet den Spiel-Modus ein, `--------` trennt die Abschnitte, `Item Class:` wird gelesen und verworfen. Umgesetzt als `external_tools.item_export_text` (ARCHITEKTUR.md §4.38). **Die Lehre aus #50 bleibt trotzdem gültig** — sie lautete nie "so einen Export kann man nicht bauen", sondern "ein Feature, dessen Zielanwendung ohne fehlende Daten hart ablehnt, lieber ganz weglassen". Beim nächsten Ziel also wieder zuerst fragen: Welches Format genau, und liefert die API dafür alles?

**Wie vermeiden:** Bei Rechtsklick-Verlinkung zu fremden Websites nicht aus Bequemlichkeit ein plausibel aussehendes URL-Schema raten — lieber die reale Seite/den realen Nutzer-Workflow recherchieren (oder danach fragen) und im Zweifel einen Weg wählen, der ganz ohne unbestätigtes URL-/Format-Wissen auskommt. Und: ein Feature, das nur TEILWEISE funktioniert, weil eine Datenquelle grundlegend fehlt, ist nicht automatisch besser als gar kein Feature — wenn die Zielanwendung ohne die fehlenden Daten hart ablehnt statt nur ungenau zu importieren, ist "ganz weglassen" ehrlicher als "kaputt anbieten".

## 51. Charakter-Paperdoll: GGGs echte `inventoryId`-Werte weichen von der naheliegenden Vermutung ab

**Ausgangslage:** Für die Paperdoll (ToDo.md: "Doppelklick auf einen Char 'beleuchtet' diesen") mussten Ausrüstungs-Items ihrem Doll-Slot zugeordnet werden — über `Item.inventoryId`, das einzige Feld, das GGGs API dafür liefert.

**Problem:** Die naheliegenden Namen ("Helmet", "Shield"/"Shield2") sind FALSCH. Vor dem Bauen der Slot-Zuordnung gegen Peters echten 47-MB-Stash-Cache geprüft (acht Charaktere mit vollständiger Ausrüstung): GGG liefert tatsächlich `"Helm"` (nicht "Helmet") und `"Offhand"`/`"Offhand2"` (nicht "Shield"/"Shield2") — dazu `"Trinket"` (Ritual-/Necropolis-Liga-Sonderslot) und `"PassiveJewels"` (Jewels im Passiv-Baum, potenziell ein Dutzend pro Charakter). Alle fünf Flaschen teilen sich denselben Wert `"Flask"`, unterschieden nur über die `x`-Koordinate (0–4). Ein Slot-Mapping nach Vermutung statt echter Daten hätte den Helm-Slot und beide Zweithand-Slots einfach leer gelassen, obwohl das Item da war — ein stiller Darstellungsfehler, keine Exception.

**Lösung:** Reale Werte direkt aus dem Cache abgelesen statt aus der offiziellen Doku oder Vermutung übernommen (`paperdoll._DOLL_SLOTS`/`_SWAP_SLOTS`/`_TRINKET_SLOT`).

**Wie vermeiden:** Bei jedem neuen Feld, das GGGs API nach einem bestimmten Wertebereich durchsucht (hier: `inventoryId`), lohnt sich VOR dem Schreiben des Codes ein Blick in echte, bereits vorhandene Cache-Daten (`data-cache.json`) statt sich auf Namenskonventionen zu verlassen, die zwar naheliegen, aber nirgends dokumentiert sind. Diese Datei ist ein unterschätzter Fundus: acht real bespielte Charaktere über mehrere Ligen/Jahre decken Sonderfälle ab, die keine synthetische Test-Fixture erfindet.

## 52. Divination-Card-Artwork: GGGs Stash-API liefert für jede Karte dasselbe generische Icon

**Ausgangslage:** ToDo.md wünschte sich für die vergrößerte Item-Ansicht (§4.17) bei Divination Cards das tatsächliche Kartenbild statt eines generischen Icons ("Doppelklick auf eine Divination-Card... tatsächlichen Artwork").

**Problem, bestätigt:** Peters echter Stash-Cache geprüft (acht verschiedene Karten, u. a. "Loyalty", "The Bones", "The Wolf") — ALLE trugen exakt dieselbe `icon`-URL (`.../2DItems/Divination/InventoryIcon.png`). GGGs Stash-API unterscheidet Div-Cards untereinander gar nicht im Icon-Feld; eine vergrößerte Darstellung dieses Icons wäre für jede Karte identisch und damit wertlos.

**Lösung:** poedb.tw bettet für jede Karten-Wiki-Seite das ECHTE Artwork ein, gehostet auf GGGs eigenem CDN (`web.poecdn.com/image/divination-card/<Name>.png`, nicht auf PoEDBs eigenem Server) — live an zehn verschiedenen Kartenseiten per `curl` gegen die rohe HTML geprüft (WebFetchs eigene KI-Zusammenfassung lieferte hier zunächst nur den bereits bekannten, nutzlosen generischen Pfad zurück — erst der Blick in die rohe HTML brachte die echte CDN-URL zutage). Namens-Transformation live verifiziert: Leerzeichen entfernt, JEDES Wort groß geschrieben (auch Füllwörter: "Rain of Chaos" → "RainOfChaos"), Satzzeichen INNERHALB eines Worts fallen weg OHNE das Wort zu trennen ("Hunter's Reward" → "HuntersReward", nicht "HunterSReward"). `external_tools.divination_card_art_url()` baut die URL rein aus dem Item-Namen, ohne selbst bei poedb.tw nachzufragen. Da die Ziel-URL GGGs eigenes CDN ist (nicht PoEDB/Wiki/poe.ninja), gilt die in FALLSTRICKE #50 erwähnte "Seitenbetreiber fragen"-Vorsicht hier nicht — es ist offizielle Erstanbieter-Infrastruktur.

Der Abruf selbst läuft über die bestehende Icon-Infrastruktur (`FetchIconJob`, `icon_cache`, `icon_loaded`-Signal) — kein neuer Job-Typ nötig, da beide nur "URL rein, Bytes raus" sind.

**Wie vermeiden:** Wenn eine Tool-Website (hier PoEDB) dieselben Assets einbettet wie das offizielle Spiel/CDN, lohnt der Blick auf die ROHE Seiten-HTML (`curl`/`grep`, nicht die KI-Zusammenfassung eines Fetch-Tools) nach der tatsächlichen Bild-URL — oft liegt die Original-Ressource direkt beim Hersteller, nicht beim Drittanbieter, und lässt sich dann ohne dessen Erlaubnis nutzen.

## 53. Rechtsklick-Menü von fest verdrahteten Funktionen auf konfigurierbare Einträge umgestellt — poe.ninja passte nicht ins Ein-Platzhalter-Schema

**Ausgangslage:** Die drei (später zwei, siehe #50) externen Tools aus dem Rechtsklick-Menü waren als eigene Funktionen (`poedb_url`, `wiki_url`, `ninja_url`) fest im Code verdrahtet. Peters Idee (2026-08-01): ein Settings-Dialog, über den er das Menü selbst konfiguriert — z. B. um ein eigenes Wiki einzutragen oder einen Eintrag abzuschalten, falls ein Seitenbetreiber der Verlinkung widerspricht (die ToDo.md-Auflage aus #50).

**Entscheidung beim Umbau:** Alle Einträge auf ein gemeinsames Modell reduziert — `ToolEntry(name, url_template, enabled)` mit genau einem Platzhalter `{slug}` (Item-Name, Leerzeichen→Unterstrich). Das deckt PoEDB/Wiki exakt ab, aber NICHT poe.ninja: dessen URL braucht zwei Werte (Liga + Item) in einer eigenen Slug-Konvention (klein, Bindestrich statt Unterstrich) und war zusätzlich schon vorher nur für `frameType == 5` gültig. Peters Entscheidung: poe.ninja für den ersten Ausbau herausnehmen ("Wir nehmen poe.ninja einfach vorerst raus und probieren das so aus") statt das Platzhalter-Schema um einen Sonderfall zu erweitern, bevor sich das Konzept überhaupt bewährt hat.

**Persistenz:** Liste als JSON-Array in derselben `ui-settings.ini` wie die übrigen UI-Einstellungen (`QSettings`, Schlüssel `external_tools/entries`) — `tools_to_json`/`tools_from_json` in `external_tools.py`. Fällt beim ersten Start (noch kein gespeicherter Wert) bzw. bei kaputtem JSON (z. B. von Hand editierte INI) auf `DEFAULT_TOOLS` zurück, statt mit einer Exception abzubrechen.

**Wie vermeiden (für künftige Erweiterungen dieses Menüs):** Bevor poe.ninja oder ein ähnliches Zwei-Werte-Schema wieder aufgenommen wird, das Platzhalter-Modell bewusst erweitern (z. B. ein zweites `{league}`-Feld) statt eine Ausnahme fest im Code zu belassen — sonst bleibt die Konfigurierbarkeit nur für die Hälfte der Einträge tatsächlich nutzbar.

## 54. PoEDB/Wiki-Rechtsklick-Links verlinkten Rares/Magics auf eine nie existierende Seite — der Eigenname ist nur bei Uniques such- und indexierbar

**Ausgangslage:** `build_url()` (siehe #53) nutzte anfangs `item.display_name` (= `name` falls vorhanden, sonst `typeLine`, sonst `baseType`) für den `{slug}`-Platzhalter. Peter probierte das live gegen echte PoEDB-Seiten aus: "PoEdb findet viele Items nicht unter dem Eigennamen (Rare, Magic), das ist verständlich. Hier sollten wir nach dem Base gehen. Uniques können jedoch gezielt gesucht werden."

**Problem, real an Peters Cache bestätigt:** `display_name` ist für Rares und Magics die FALSCHE Wahl.
- Rare (`frameType == 2`): `item.name` ist gesetzt, aber eine zufällig gewürfelte Fantasiebezeichnung ohne eigene Wiki-Seite (Beispiel: ein Rare-Messer trug `name="Vortex Bane"`, `baseType="Gutting Knife"` — nur Letzteres hat eine PoEDB-Seite).
- Magic (`frameType == 1`): `item.name` ist leer, `display_name` fiel deshalb auf `typeLine` zurück — das enthält aber die gewürfelten Präfix-/Suffix-Wörter mit im Text (`"Fleet Citrine Amulet of the Flatworm"`), ebenfalls keine echte Wiki-Seite. `baseType` liefert die bereinigte Fassung (`"Citrine Amulet"`).
- Unique (`frameType == 3`): hier ist `item.name` dagegen genau der gesuchte, indexierte Name (`"Tabula Rasa"`) — für Uniques war `display_name` schon richtig.
- Alle übrigen Rarities (Normal, Gems, Currency, Divination Cards, …): `baseType` ist ohnehin identisch mit dem bisherigen Anzeigenamen, keine Affixe möglich, also unverändert korrekt.

**Lösung:** Neue Hilfsfunktion `_lookup_name(item)` in `external_tools.py`: liefert `item.name` NUR wenn `frameType == 3` (Unique), sonst `item.baseType` (mit `typeLine`/`name` als Sicherheitsnetz für den unwahrscheinlichen Fall eines leeren `baseType`). `build_url()` nutzt jetzt diese Funktion statt `item.display_name`.

**Wie vermeiden:** `item.display_name` ist für die UI-Anzeige (Tabelle, Detail-Panel, Fenstertitel) genau richtig — dort soll ja der volle, spielinterne Anzeigename stehen. Für externe Nachschlage-Tools ist das aber ein anderes Problem: die Frage ist nicht "wie zeigt PoE das Item an", sondern "unter welchem Namen hat eine Wiki-Seite überhaupt einen Eintrag" — und das ist nur für Rarities mit einer festen, nicht zufällig gewürfelten Identität (hier: Uniques) derselbe Name. Bei neuen rarity-abhängigen Features immer prüfen, ob eine bestehende Property (wie `display_name`) wirklich für den NEUEN Zweck gedacht war, statt sie aus Bequemlichkeit wiederzuverwenden.

## 55. Mindestfensterbreite für die Suche: Offscreen-Testrendering mit Ersatzfonts lieferte eine falsche Schwelle

**Ausgangslage:** Nach der Toolbar-Aufteilung in zwei Zeilen (§5, Peter 2026-08-01) sollte die Suche nie mehr hinter dem Toolbar-Overflow-Pfeil "…" verschwinden — Peter schlug `setMinimumWidth(752)` vor, mit einem Fragezeichen ("752px?").

**Erster Messversuch, verworfen:** Ein Skript baute `MainWindow` mit `QT_QPA_PLATFORM=offscreen` (wie in `conftest.py` für Tests) und maß per Screenshot, ab welcher Fensterbreite die zweite Toolbar-Zeile überläuft. Ergebnis: Schwelle ca. 838–842px — deutlich über Peters 752px, scheinbar ein Widerspruch. Grund: Die Offscreen-Plattform hat in dieser Umgebung KEINE echte Schriftart geladen, jedes Zeichen (auch reines ASCII wie "Mode:") wurde als Tofu-Box gerendert. Diese Ersatz-Boxen sind BREITER als echte proportionale Zeichen — die daraus gemessene Schwelle ist damit zu hoch und für die echte App auf Peters System nicht aussagekräftig.

**Zweiter Messversuch, verwendet:** Dasselbe Skript ohne die `QT_QPA_PLATFORM=offscreen`-Umgebungsvariable ausgeführt — läuft dann über das echte Windows-Backend mit echten Fonts (auch ohne sichtbares Fenster nutzbar, `QApplication`/`QMainWindow.grab()` funktionieren unverändert). Damit gemessen: Suchfeld verschwindet unterhalb 740px, ist ab 745px wieder da. Peters vorgeschlagene 752px liegen knapp, aber sicher darüber — sein aus der Nutzung geschätzter Wert war treffender als die synthetische Offscreen-Messung.

**Lösung:** `MainWindow.__init__` setzt zunächst `self.setMinimumWidth(752)`. Kurz darauf pragmatisch auf `self.setMinimumSize(800, 600)` erhöht (Peter, 2026-08-01: "einfach pragmatisch auf die bekannte Größe") — 800px liegt mit mehr Puffer über der gemessenen 740px-Schwelle, 600px Höhe ist der übliche Standard-Wert, ungemessen (kein bekanntes Abschneide-Problem).

**Wie vermeiden:** Für Layout-/Breakpoint-Messungen an echten Pixelwerten (Toolbar-Overflow, Textumbruch, …) NICHT das `QT_QPA_PLATFORM=offscreen`-Test-Setup verwenden, wenn es um exakte Größen geht — das ist für Testlogik gedacht (schnell, kein Display nötig), nicht für Pixel-genaue Maße, weil ohne echte Fontmetriken alle Breiten verzerrt sind. Für solche Fragen das Skript stattdessen ohne die Umgebungsvariable laufen lassen (funktioniert auf einer echten Windows-Session auch ganz ohne sichtbares Fenster on-screen, `grab()` liefert trotzdem einen korrekten Screenshot).

## 56. Item-Spalten konfigurierbar gemacht: Reihenfolge über die VISUELLE Header-Position statt über die logischen Spalten-Indizes

**Ausgangslage:** Peter wollte die angezeigten Item-Spalten (von 16 möglichen Attributen) selbst wählen UND in eine eigene Reihenfolge bringen können ("Wir haben ja alle möglichen Attribute pro Item... die Möglichkeit, die angezeigten Spalten einzustellen"), über einen zweiten Reiter im bestehenden Settings-Dialog (§4.15). Die bisherige Lösung kannte nur eine reine Sichtbarkeits-MENGE (`item_table/hidden_columns`), keine Reihenfolge.

**Entscheidung gegen den naheliegenden Ansatz:** Die logischen Spalten-Indizes (`COLUMNS.index(name)`, z. B. `VALUE_COL = 15`) ziehen sich durch den ganzen restlichen Code — Sortierung (`NUMERIC_SORT_ROLE`), Spalten-Filter, feste Spaltenbreiten (`setColumnWidth`), die automatische Tab-Spalten-Logik. Diese Indizes bei einer Nutzer-Umsortierung zu ÄNDERN hätte bedeutet, jeden dieser Code-Pfade auf eine neue, dynamische Zuordnung umzustellen — hohes Risiko für stille Folgefehler.

**Lösung:** `QHeaderView` trennt ohnehin zwischen logischem Index (fix, Modell-Spalte) und visuellem Index (Position auf dem Bildschirm) — genau das nutzt Qt intern auch für sein eigenes Drag-Umsortieren im Header. `MainWindow._apply_column_config()` verschiebt nur die VISUELLE Position (`header.moveSection(header.visualIndex(col), target_visual)`), die logischen Indizes und damit jeder darauf aufbauende Code bleiben unverändert. Die Tab-Spalte bleibt zusätzlich fix auf visueller Position 0, unabhängig von der Nutzer-Konfiguration — ihre Sichtbarkeit hängt weiterhin an der Einzelfach-/Aggregat-Logik, nicht an Peters Auswahl.

**Migration:** Damit ein bestehender Stand (nur Sichtbarkeit, keine Reihenfolge) beim Umstieg nicht verloren geht, übernimmt `_load_column_config()` eine vorhandene alte `item_table/hidden_columns`-Einstellung automatisch als Startreihenfolge, bevor auf den Standard (alles sichtbar außer "Type") zurückgefallen wird.

**Wie vermeiden:** Bei "Nutzer soll Reihenfolge von X ändern können", wenn X (hier: Spalten-Index) an vielen Stellen im Code als stabiler Bezugspunkt verwendet wird, nicht die zugrundeliegende Nummerierung selbst dynamisch machen — stattdessen eine vom Framework ohnehin vorgesehene Trennung von "stabile Identität" und "Anzeige-Position" suchen (hier: Qt liefert sie mit `QHeaderView` bereits mit).

## 57. PoEDB-Rechtsklick-Link für Map-Items gab einen 404 — Klammern müssen prozent-kodiert sein

**Ausgangslage:** Peter meldete live per Screenshot: Rechtsklick → "PoEDB öffnen" auf einem "Map (Tier 16)"-Item landete auf `poedb.tw/us/Map_(Tier_16)` mit einem 404, während dieselbe Seite über PoEDBs eigene Seitensuche normal aufging.

**Diagnose:** `curl` gegen die exakte generierte URL bestätigte den 404 auch von außerhalb des Browsers — kein Browser-/Cache-Artefakt. PoEDBs Header-JS (`poedb_header.*.js`) lädt für die eingebaute Suche eine eigene Autocomplete-Datei (`cdn.poedb.tw/json/autocomplete_us.*.json`, per jQuery-UI-`autocomplete`, `ui.item.value` ist die Navigationsziel-URL) — direkt abgerufen (mit `Referer: https://poedb.tw/us/`, sonst 403) und nach "Map (Tier 16)" durchsucht: der von PoEDB selbst verwendete Wert ist `Map_%28Tier_16%29`, NICHT `Map_(Tier_16)`. Live verifiziert: `.../Map_(Tier_16)` → 404, `.../Map_%28Tier_16%29` → 200. Gegen Peters echten Cache geprüft: das betrifft ausschließlich `baseType`-Werte nach dem Muster "… Map (Tier N)" (Normal/Magic/Rare, alle 16 Tiers, plus "Blighted Map (Tier N)" — Letzteres hat allerdings ohnehin keine eigene PoEDB-Seite, siehe unten) — kein anderes Item im Cache trägt Klammern.

**Lösung:** `external_tools._underscore_name()` kodiert `(` → `%28` und `)` → `%29` zusätzlich zum bisherigen Leerzeichen→Unterstrich. Gegen poewiki.net geprüft, ob das dort schadet: nein — MediaWiki akzeptiert sowohl `Map_(Tier_16)` als auch `Map_%28Tier_16%29` (beide 200), die Kodierung ist dort also unschädlich.

**Bewusst nicht gelöst:** "Blighted Map (Tier N)" hat auf PoEDB gar keine eigene Item-Seite (nur eine generische "Blighted map"-Wiki-Seite, Kleinschreibung, Mechanik-Konzept statt Item) — auch mit korrekter Klammer-Kodierung bliebe der Link falsch. Dieser Sonderfall ist nicht das, was Peter gemeldet hat (sein Screenshot zeigte die einfache "Map (Tier 16)"), deshalb nicht mitgelöst.

**Wie vermeiden:** Bei einer gemeldeten "Seite X funktioniert über die eigene Suche, aber nicht über eine direkt gebaute URL" nicht raten, sondern die Client-seitige Suche des Ziel-Portals selbst als Quelle nehmen — hier führte der Blick in die Header-JS-Datei zur echten Autocomplete-JSON-Datei, die für JEDES Item den vom Betreiber selbst als korrekt erachteten URL-Wert enthält. Das ist zuverlässiger als eine URL-Konvention aus ein paar Stichproben abzuleiten.

## 58. Stash-Inhalt aktualisiert sich serverseitig erst nach einem Zonenwechsel — Live-Refresh kann das jetzt gezielt nutzen

**Ausgangslage:** Peter hatte den Verdacht, dass GGGs Stash-API neue Truhen-/Charakterdaten erst nach einem Zonenwechsel liefert, egal wie oft man dazwischen pollt ("Ich habe die Vermutung, dass sich der Stash-Inhalt erst aktualisiert, wenn wir die Zone gewechselt haben").

**Untersuchung, bewusst zuerst nur beobachtend (Peter: "Aber zuerst einfach mal beobachten"):** Ein Wegwerf-Skript (nicht im Repo) tailte Peters echte `Client.txt` und meldete jede Zeile im Format `... [INFO Client 18604] : You have entered <Zone>.` live mit Uhrzeit. Peter bewegte parallel Items zwischen Stash und Inventar und beobachtete PoE-VIEW2 dabei. Ergebnis: die Truhen-Ansicht aktualisierte sich tatsächlich erst nach dem nächsten Zonenwechsel, nicht sofort — die Vermutung war korrekt.

**Umsetzung als echtes Feature, per Nutzerentscheidung explizit konfigurierbar (Peter: "Wir werden den User aber explizit über eine Pfadangabe die richtige Datei bzw. lediglich den PoE-Pfad angeben lassen. Er kann das Feature dann aktivieren oder deaktivieren"):** `services/zone_watcher.py` — `ZoneWatcher` beobachtet die vom Nutzer angegebene `Client.txt` und meldet jeden Zonenwechsel per Signal. Datei-Beobachtung ereignisgesteuert statt per Timer/Polling (Peters Vorschlag: "Wir könnten auch den Windows-Watcher benutzen") über `QFileSystemWatcher`. Settings-Dialog, dritter Reiter "Zone Refresh": Checkbox (Default AUS) + Pfadfeld mit Live-Validierung (`resolve_client_log_path()` akzeptiert sowohl die Datei direkt als auch nur den Installationsordner). `MainWindow._on_zone_changed()` lädt daraufhin gezielt nur die gerade offene Ansicht neu (derselbe Job wie im normalen "aktuelle Ansicht live halten"-Pfad, nur ereignisgetriggert statt getaktet) — respektiert Pause-Modus und die Rate-Limit-Obergrenze.

**Wie vermeiden (Testmethodik):** `ZoneWatcher.check_now()` ist bewusst öffentlich statt nur intern über das Datei-Ereignis erreichbar — Tests rufen es direkt nach einem simulierten Datei-Schreibvorgang auf, statt auf ein echtes, zeitlich unvorhersehbares `QFileSystemWatcher`-Ereignis zu warten (schnell, deterministisch, passt zum Rest der Suite, die grundsätzlich keine echten Timer/Waits nutzt).

**Nachtrag nach längerer Beobachtung (Peter, 2026-08-01):** Der Zonenwechsel ist NICHT der einzige Weg, wie GGGs API neue Daten liefert — nach längerem Beobachten zeigte sich, dass sich der Stash-Inhalt auch ohne Zonenwechsel irgendwann aktualisiert, nur deutlich langsamer (Peters Schätzung: "wahrscheinlich nur viel langsamer (alle 5 Minuten?)"), vermutlich ein serverseitiger Cache mit eigener Ablauffrist unabhängig vom Zonenwechsel-Ereignis. Für PoE-VIEW2 ändert das nichts an der Umsetzung: Der Zonenwechsel-Trigger ist rein ADDITIV zum bestehenden getakteten Refresh (Auto/Single/Stash, §4.8) — er beschleunigt den häufigen Fall, ersetzt aber nicht den getakteten Poll-Mechanismus, der ohnehin weiterläuft und genau diesen langsameren, zonenwechsel-unabhängigen Fall abdeckt (z. B. lange Handwerks-Sessions im Hideout ohne Zonenwechsel). Die exakte Ablauffrist (die "5 Minuten" sind eine Schätzung, nicht gemessen) ist für die App nicht weiter relevant, solange der bestehende Takt kürzer als diese Frist bleibt.

**Die geschätzten "5 Minuten" sind jetzt gemessen (2026-08-05).** Peters Log gibt den zonenwechsel-unabhängigen Fall erstmals exakt her. Um 22:54:42 wurde die Zone "Arachnid Nest" betreten, danach bis 23:06 kein weiterer Zonenwechsel. Der getaktete Refresh lief ab 22:59:45 durchgehend alle ~13 s (23 Abrufe) und bekam jedes Mal denselben Stand — bis um **23:04:43**, also zehn Minuten nach dem Zonenwechsel und ohne einen neuen, sieben neue Items auf einmal erschienen. Die Frist ist damit deutlich länger als geschätzt, und sie hängt nicht am Poll-Takt: 23 Anfragen in fünf Minuten haben sie nicht verkürzt. Für die App ändert das nichts (der Takt bleibt kürzer als die Frist), für die ANZEIGE schon — siehe #64.

## 59. Ein Spalten-Filter auf der Tab-Spalte überlebte den Wechsel zu einer Ansicht, in der sein Wert gar nicht vorkommt — alle Items verschwanden lautlos

**Ausgangslage:** Peter, 2026-08-02: "Wir müssen beim Wechseln vom Character Inventory zur Stash aufpassen, dass kein Spaltenfilter aktiv ist, der im neuen View dadurch Items ausblenden kann, z.B. Tab->MainInventory gibt es im Stash nicht und es werden deshalb keine Items angezeigt."

**Ursache:** Spalten-Filter (`ItemFilterProxy._column_filters`) leben auf dem Proxy, nicht auf dem Quell-Model, und werden von `set_items()` nie zurückgesetzt — beabsichtigt, damit ein Filter einen stillen Refresh derselben Ansicht überlebt (z. B. Auto-Refresh alle 40s). Tab- und Position-Spalte sind aber INHALTLICH relativ zur gerade angezeigten Quelle: die Tab-Spalte zeigt Charakter-Slot-Namen ("MainInventory", "Weapon", …) in der Charakter-Ansicht, aber Truhenfach-Namen in der Stash-Ansicht — ein Filterwert aus der einen Domäne kommt in der anderen praktisch nie vor. Verschärfend: die Tab-Spalte wird im Einzelfach-Stash-View automatisch AUSGEBLENDET (redundant, siehe `item_table.py`-Modul-Docstring) — der 🔍-Marker, der sonst auf einen aktiven Filter hinweist, ist dadurch unsichtbar, und die Tabelle zeigt kommentarlos 0 Items.

**Lösung:** `MainWindow._clear_view_relative_column_filters()` löscht gezielt nur die Filter auf `TAB_COL`/`POSITION_COL`, aufgerufen an jeder Stelle, die auf eine ANDERE Quelle umschaltet (`_on_stash_selected`, `_on_stash_refresh`, `_on_character_selected`, `_on_character_refresh`, `_show_aggregate`, `_enter_search_all`) — nicht bei einem stillen Refresh derselben Ansicht (die läuft über `_on_stash_items`/`_on_character_items` und ruft keine dieser Methoden auf). Filter auf item-eigenen Spalten (Name, Base, Value, Mods, …) sind davon bewusst nicht betroffen: sie sollen einen Fach-/Charakter-Wechsel überleben, sonst verliert man sie beim Vergleichen mehrerer Fächer nach jedem Klick (ARCHITEKTUR.md §4.11 dokumentiert genau dieses Nutzungsmuster für die liga-weite Suche).

**Wie vermeiden:** Bei Filterzustand, der auf einem Proxy statt dem Quell-Model lebt und bewusst NICHT bei jedem `set_items()` zurückgesetzt wird (hier: damit stille Refreshes ihn nicht wegwischen), gezielt prüfen, ob einzelne Filter-Spalten inhaltlich an die gerade aktive Quelle gebunden sind — ein pauschales "nie zurücksetzen" ist dann zu grob, ein pauschales "immer zurücksetzen" nimmt dem Nutzer aber ein legitimes Feature (Filter über einen View-Wechsel hinweg behalten). Die Lösung liegt in der Differenzierung nach Spalte, nicht nach Häufigkeit des Zurücksetzens.

## 60. "Der Browser schließt sich, wenn ich das Tool beende" — kein Fehler der Anwendung, sondern ein Artefakt der Entwicklungsumgebung

**Ausgangslage:** Peter, 2026-08-02: "Kann es sein, dass der Browser sich schließt, wenn ich das Tool beende?" — und auf Nachfrage präzisiert: "Fenster-X beendet den Browser wenn er nicht geöffnet war". Also nur ein Browser, den die Anwendung selbst frisch gestartet hatte, verschwand beim Beenden mit; eine bereits laufende Browser-Instanz war nie betroffen.

**Ausschluss der Anwendung als Ursache (drei isolierte Reproduktionsversuche, jeweils mit vorher geschlossenem Browser — Peters exakte Ausgangslage):**

1. `os.startfile(url)` (das ist der Weg, den `webbrowser.open()` hier tatsächlich nimmt — per Monkeypatch nachgewiesen, `subprocess.Popen` kommt nicht zum Zug) aus einem einfachen, kurzlebigen Python-Elternprozess → Browser überlebt.
2. Dieselbe Sequenz in einer echten Qt-App nachgebaut: `QApplication` + `QThread`-Worker öffnet die URL, danach Beenden exakt wie `MainWindow.closeEvent()` inklusive `worker.terminate()` → Browser überlebt.
3. `QDesktopServices.openUrl()` (der abweichende Codepfad der Rechtsklick-Nachschlagewerke, §4.15) → Browser überlebt.

Dazu drei ergänzende Messungen: der Prozess läuft in keinem Job-Object (`IsProcessInJob` → False); das Callback-HTML des OAuth-Flows enthält kein `window.close()`; und beim Rauchtest der gebauten `.exe` überlebte die eigentliche App sogar das Abschießen ihres eigenen PyInstaller-Bootloader-Elternprozesses. Windows koppelt Prozess-Lebensdauern eben nicht automatisch: ein Kindprozess stirbt nur mit, wenn ihn jemand explizit mitnimmt.

**Auflösung (Peters Gegentest mit der gebauten `.exe`):** Per Doppelklick aus dem Explorer gestartet, Firefox über Rechtsklick → Nachschlagewerk geöffnet, App über das Fenster-X beendet — Firefox bleibt stehen. Der Unterschied zum Fehlerfall war also ausschließlich, **wie die Anwendung gestartet wurde**: aus der Entwicklungsumgebung heraus (Terminal/IDE) wird beim Beenden der komplette Prozessbaum abgeräumt, und ein von der Anwendung frisch gestarteter Browser hängt als Kindprozess mit darin. Eine bereits laufende Browser-Instanz ist nie betroffen, weil der Shell-Aufruf die URL dann nur an sie weiterreicht, statt einen neuen Prozess zu starten. Keine Code-Änderung nötig, kein Release-Blocker.

**Wie vermeiden:** Bei "Symptom X tritt bei mir auf" zuerst klären, ob X auch im AUSLIEFERUNGSZUSTAND auftritt (hier: gebaute `.exe` per Doppelklick), bevor Code umgebaut wird. Entwicklungsumgebungen bringen eigene Prozess-Lebenszyklen mit (Job-Objects, Tree-Kill beim Stop-Button, Konsolen-Sitzungen), die es beim Endnutzer schlicht nicht gibt — ein "Fix" dagegen hätte hier Komplexität für ein Problem eingebaut, das ausgeliefert gar nicht existiert. Der zweite Hebel war, den tatsächlich genommenen Codepfad zu MESSEN statt ihn aus der Bibliotheks-Dokumentation abzuleiten: `webbrowser.open()` kann je nach Registrierung `os.startfile` (unabhängig) ODER `subprocess.Popen` (echtes Kind) nutzen — welcher Fall vorliegt, entscheidet über die ganze Fehlersuche und war mit einem Monkeypatch in Sekunden geklärt.

## 61. `QFileSystemWatcher` bemerkt Anhänge an PoEs `Client.txt` nicht — der Zonenwechsel-Trigger lief dadurch monatelang leer

**Symptom (Peter, 2026-08-03):** "Ich habe gerade die Zone gewechselt und das LOG hat es nicht mitbekommen." Aufgefallen war es erst durch die neue Zonenanzeige in der Toolbar (§4.26 ARCHITEKTUR), die dauerhaft leer blieb — der Zonenwechsel-Refresh (#58) hatte also vermutlich seit seiner Einführung nie ausgelöst, ohne dass es jemandem auffiel: er ist rein ADDITIV zum getakteten Refresh, der ja weiterlief und die Daten trotzdem (nur langsamer) aktualisierte. Ein stiller Totalausfall hinter einem funktionierenden Fallback.

**Nachweis in drei Schritten, jeweils gegen Peters echte Dateien statt gegen Vermutungen:**

1. **Läuft die Beobachtung überhaupt?** Dafür gab es bis dahin keinerlei Log-Spur — erst nach Ergänzen von Logging in `ZoneWatcher.__init__` stand fest: `Zonen-Beobachtung gestartet: D:\...\logs\Client.txt (Startposition 7038703 Bytes)`. Pfad korrekt, Datei existiert, Qt hatte den Pfad sogar in seine Watch-Liste aufgenommen (`watcher.files()` enthielt ihn). Die naheliegenden Verdächtigen (Feature aus, falscher Pfad, `addPath()` stillschweigend gescheitert) waren damit alle ausgeschlossen.
2. **Wächst die Datei überhaupt, und sieht `stat()` das?** Elf Minuten nach dem Watcher-Start: 7.042.200 Bytes (statt 7.038.703) und eine mtime aus **derselben Sekunde**, in der die Messung lief. Windows aktualisiert die Größe also in Echtzeit, und Pythons `os.stat()` liest sie frisch — Polling MUSS damit funktionieren.
3. **Stehen in den neuen Bytes wirklich passende Zeilen?** Ab Offset 7.038.703 gelesen und die Produktiv-Regex daraufgeworfen: zwei Treffer, `The Sarn Encampment` und `The Quay`. `check_now()` hätte beide gemeldet — es wurde schlicht nie aufgerufen.

**Ursache:** Qts `fileChanged` feuert für diese Datei nicht. PoE hält die `Client.txt` über die gesamte Sitzung offen und schreibt gepuffert an; Windows aktualisiert den **Verzeichniseintrag** (den `ReadDirectoryChangesW` und damit `QFileSystemWatcher` auswerten) in dieser Konstellation erst beim Flush/Schließen. `os.stat()` umgeht das, weil Python auf Windows die Datei öffnet und die Werte über das **Handle** abfragt statt über den Verzeichniseintrag — genau daher die Diskrepanz "stat sieht es sofort, die Benachrichtigung kommt nie".

**Warum der Vergleich mit dem Schwesterprojekt in die Irre geführt hätte:** Peter merkte an, dass im Dokumenten-Manager (eigenes Projekt) ein Datei-Watcher einwandfrei funktioniert. Dort wird aber (a) `watchdog` statt Qt genutzt und vor allem (b) ein **Verzeichnis** rekursiv überwacht, in dem Dateien angelegt/umbenannt/gelöscht werden. Solche Operationen ändern den Verzeichniseintrag sofort und werden zuverlässig gemeldet. Ein Wechsel auf `watchdog` hätte hier also eine Abhängigkeit hinzugefügt, ohne das Problem zu lösen — es liegt nicht an der Bibliothek, sondern am überwachten Ereignistyp (Anhängen an eine dauerhaft geöffnete Datei).

**Lösung:** Ein `QTimer` (2 s) ruft `check_now()` — dieselbe Methode, in die auch das Datei-Ereignis mündet. Kosten pro Takt: ein `stat()`, und nur bei tatsächlichem Wachstum das Lesen der **neu angehängten** Bytes (nicht der mehrere MB großen Datei). Bei unveränderter Größe kehrt `check_now()` sofort zurück, doppeltes Auslösen ist damit folgenlos. Der `QFileSystemWatcher` bleibt daneben stehen: er kostet nichts und beschleunigt die Reaktion auf Systemen, auf denen er doch feuert.

**Wie vermeiden:** Zwei Lehren. Erstens — **ein Feature ohne jede Beobachtbarkeit kann beliebig lange tot sein**, besonders wenn es nur einen langsameren Weg beschleunigt statt ihn zu ersetzen: hier hätte eine einzige INFO-Zeile pro erkanntem Zonenwechsel den Ausfall sofort sichtbar gemacht. Sichtbarkeit gehört zu jedem Trigger dazu, der im Hintergrund arbeitet. Zweitens — **Betriebssystem-Benachrichtigungen sind eine Optimierung, keine Garantie**; wo Korrektheit davon abhängt, gehört ein billiger Poll-Fallback daneben. Der Grundsatz aus #58 ("erst messen, dann bauen") galt auch hier: nicht die Bibliothek war schuld, und ohne die drei Messungen wäre der naheliegende, aber wirkungslose Bibliothekswechsel die Konsequenz gewesen.

## 62. Ab- und wieder anmelden löschte den gesamten Datenbestand — der leere Speicher überschrieb die gefüllte Cache-Datei

**Symptom (Peter, 2026-08-03, zweiter Datenverlust binnen zweier Tage):** "mir ist gerade aufgefallen, dass ich schon wieder keine Daten von mir mehr sehe". Aus 2295 geladenen Fächern in 10 Ligen war eine einzige Liga mit einem geladenen Fach geworden.

**Ausschluss der naheliegendsten Ursache zuerst.** Verdacht war, dass die Testsuite in die echten Anwendungsdaten schreibt — der Migrationstest greift auf `config.APP_DATA_DIR` zu, und die Suite lief an diesem Tag dutzendfach. Das war falsch: `tests/conftest.py` biegt per autouse-Fixture sowohl `config.APP_DATA_DIR` als auch `data_cache._CACHE_FILE` auf ein `tmp_path`-Verzeichnis um. Die Tests waren nie beteiligt.

**Beweisführung über das Log.** Die Zeile `Daten-Cache geladen: N Charaktere, M Liga(en)` (2026-08-03 wegen FALLSTRICKE #61 ergänzt) datiert den Schaden auf die Sekunde:

```
02:59:42  Daten-Cache geladen: 50 Charaktere, 12 Liga(en)
02:59:43  GET /profile          <- Login beim kalten Start
03:00:16  GET /profile          <- ZWEITER Login, 33 s später
03:00:52  Daten-Cache geladen: 50 Charaktere, 1 Liga(en)
```

Zwei `/profile`-Aufrufe in derselben Sitzung sind die Signatur eines Ab- und Wieder-Anmeldens — Peter testete zu dem Zeitpunkt die neue Logout-Funktion. Zwischen dem 12-Ligen-Start und dem 1-Liga-Start liegen 70 Sekunden.

**Ursache.** `_on_logout_clicked` leert absichtlich den Speicher UND setzt `self._account_name = ""`. Die Weiche in `_on_logged_in` lautete aber `if self._account_name and account_name != self._account_name:` — der führende `self._account_name`-Test macht sie genau dann unwirksam, wenn gar kein Konto aktiv ist. Nach einem Logout wurde also nichts von der Platte nachgeladen; der Speicher blieb leer. Der erste `_persist_cache()` danach (er hängt an jedem `_on_characters`/`_on_stash_items`) schrieb diesen leeren Stand über die gefüllte Datei. Die Bedingung war als Schutz gedacht — "beim allerersten Login gibt es nichts zu verwerfen" — und wurde dadurch zum Auslöser.

**Lösung.** Die Zusatzbedingung entfällt: `if account_name != self._account_name:`. Damit stellt `_switch_active_account_data` den Stand des angemeldeten Kontos in beiden Fällen her, die dieselbe Behandlung brauchen — beim echten Kontowechsel und bei jeder Anmeldung, während kein Konto aktiv ist. Der Normalfall (kalter Start, `_restore_cached_data` hat den Stand bereits geladen) läuft nicht durch den Zweig, weil die Namen übereinstimmen.

**Ein bestehender Test musste dabei angepasst werden — und das war ein eigener Befund.** `test_maybe_auto_refresh_stops_after_token_expires_mid_session` füllte Liga und Fächer, ließ `_account_name` aber leer. Diese Ausgangslage kann es real nicht geben: Ein Token-Ablauf mitten in der Sitzung setzt einen vorherigen Login voraus, und `_on_login_required` lässt `_account_name` ausdrücklich stehen. Unter der alten Bedingung war die Lücke folgenlos, unter der neuen fiel sie auf. Der Test modelliert sein eigenes Szenario jetzt vollständig.

**Präventiver Überschreibschutz (Peters Auftrag im selben Gespräch: "ja bitte").** Die zwei bekannten Löcher sind gestopft, aber die Bauart lädt weitere ein. `_persist_cache()` vergleicht deshalb jetzt den Umfang des Speicherstands mit dem, was für dieses Konto zuletzt auf der Platte lag (`_cache_scale`: geladene Fächer + Charaktere + Charakter-Inventare — die Baumstruktur zählt nicht mit, die kommt mit einem einzigen Listen-Abruf zurück). Bliebe weniger als ein Viertel eines nennenswerten Bestands (ab 20) übrig, unterbleibt das Schreiben und eine Warnung landet im Log. Der Wächter ist bewusst **pfad-unabhängig**: er kennt die Ursache des Einbruchs nicht und muss sie nicht kennen — genau deshalb greift er auch bei Fehlern, die es noch nicht gibt. Die Fehlerrichtung ist einseitig gewählt: Im Zweifel bleibt zu VIEL in der Datei (harmlos, der nächste Abruf korrigiert es) statt zu wenig (Verlust). Ein echter Rückgang um mehr als drei Viertel käme nur zustande, wenn jemand Tausende Truhenfächer im Spiel löscht.

**Wie vermeiden:** Drei Lehren. Erstens — **Zurückschreiben ist gefährlicher als Lesen.** Beide Datenverluste dieser Woche (#62 und der Vorläufer vom 2026-08-02) entstanden nicht beim Laden, sondern dadurch, dass ein magerer Speicherstand einen reichen Dateistand überschrieb. Wo eine Anwendung ihren gesamten Zustand in eine Datei spiegelt, ist jeder Pfad, der den Speicher leert, zugleich ein potenzieller Löschbefehl für die Platte. Zweitens — **eine Bedingung, die einen Sonderfall ausnimmt, muss gegen alle Zustände geprüft werden, die diesen Sonderfall auslösen können.** `if self._account_name and ...` sollte den Erststart abfangen; dass ein Logout denselben Zustand herstellt, wurde übersehen. Drittens, methodisch: Die eine Log-Zeile aus #61 hat den Fehler in Minuten statt Stunden geklärt. Ohne sie hätte man raten müssen, wann der Bestand kippte.

## 63. poe.ninja bewertete jede Währung unter einem Chaos mit genau einem Chaos — die "receive"-Seite hat einen Boden bei 1:1

**Symptom (Peter, 2026-08-05):** "Einzig die Value-Werte stimmen nicht. Ich vermute hier müssen wir bei den niedrig-preisigen nach kompletten Stack-Wert gehen, z.B. 40/40 'Scroll of Wisdom' sind vermutlich 1c Wert und nicht jede einzelne Scroll."

**Die vermutete Ursache war es nicht.** Die Stack-Multiplikation gab es längst (`ItemTableModel.value_at`: Einzelpreis × `stackSize`). Der Einzelpreis selbst war falsch — poe.ninja lieferte für eine Schriftrolle `chaosEquivalent: 1.0`, und mit 40 multipliziert wurden daraus 40 c. Peters Beobachtung war richtig, seine Erklärung nicht; hätte man sie ungeprüft umgesetzt, wäre die Multiplikation entfernt worden und der Fehler geblieben — nur mit vertauschtem Vorzeichen.

**Messung statt Vermutung.** Der Rohdatensatz derselben Zeile aus der Liga Allflame:

```
"pay":     { "value": 246.0, "listing_count":   3 }
"receive": { "value":   1.0, "listing_count": 353 }
"chaosEquivalent": 1.0
```

Die beiden Handelsrichtungen widersprechen sich um den Faktor 246: "ein Chaos für eine Schriftrolle" gegen "246 Schriftrollen für ein Chaos". Die Ursache ist keine Marktschwankung, sondern die Handelsseite — ein Angebot über 0,004 Chaos lässt sich dort nicht formulieren, das kleinste ausdrückbare Verhältnis ist 1:1. Jede Währung unterhalb eines Chaos fällt auf diesen Boden. In Allflame traf das **20 von 67 Währungen**, sämtlich mit glatt `1.0`.

Zwei Kontrollmessungen grenzten den Befund ein. Erstens dieselbe Währung in Standard: dort trägt die receive-Seite Bruchwerte (0,01483) — es ist also kein Fehler einer einzelnen Abfrage, sondern hängt an der Liquidität der Liga. Zweitens die übrigen Routen: `exchange` liefert Werte bis herab zu 0,000137, die Item-Route hat bei 1,0 zwar ebenfalls einen Boden, betrifft dort aber nur nicht stapelbare Uniques. Der Schaden entsteht erst durch das Zusammentreffen von Boden **und** Stack-Multiplikation, und damit ausschließlich in der Currency-Route.

**Nebenbefund im selben Datensatz:** `chaosEquivalent` ist auf zwei Nachkommastellen gerundet. Über die ganze Standard-Route gemessen wird aus 0,01483 eine 0,01 (−33 %), aus 0,006198 eine 0,01 (+61 %). Bei einem Einzelstück gleichgültig, bei einem Currency-Fach mit fünfstelligen Stapeln nicht mehr.

**Lösung** (`api/ninja.currency_chaos_value`, eine Funktion statt einer Zeile im Merge — so ist sie gegen echte aufgezeichnete Antworten testbar): Steht die receive-Seite **genau** auf dem Boden, während die pay-Seite mehr als ein Stück pro Chaos verlangt, zählt die pay-Seite. Der Test ist bewusst eng gehalten — eine Währung, die wirklich ein Chaos wert ist, hat auch `pay.value ≈ 1` und behält ihren Wert; die Regel greift nur dort, wo die beiden Seiten einander widersprechen, und korrigiert nur nach unten. Die weggerundeten Stellen werden zurückgeholt, indem `receive.value` genommen wird, sofern es innerhalb eines halben Rundungsschritts von `chaosEquivalent` liegt — dann ist es derselbe Wert ungerundet. Weicht es weiter ab (Divine Orb in Standard: 626,6 gegen 799,6, weil poe.ninja beide Richtungen verrechnet), bleibt `chaosEquivalent` stehen. Wir gewinnen also nur Genauigkeit zurück und widersprechen der Quelle nie.

**Der Preis-Cache brauchte eine Versionsnummer dazu.** Die TTL von sechs Stunden misst das Alter der Daten, nicht das der Rechenvorschrift — der Cache hätte die alten Werte weiter ausgeliefert und die Behebung wie einen fehlgeschlagenen Fix aussehen lassen. `price_cache.CACHE_VERSION` entwertet Einträge, die mit einer anderen Berechnung entstanden sind. Sie werden ignoriert, nicht gelöscht: Der nächste Abruf überschreibt sie ohnehin, und ein Cache, der von sich aus Daten wegwirft, ist in diesem Projekt schon zweimal teuer geworden (#62).

**Wie vermeiden:** Drei Lehren. Erstens — **eine Zahl, die eine Fremd-API veröffentlicht, ist nicht schon deshalb eine Messung.** `chaosEquivalent` ist hier keine Preisauskunft, sondern das Artefakt einer Eingabemaske, die kleinere Verhältnisse als 1:1 nicht kennt. Ein zweites Feld derselben Zeile widersprach ihr um den Faktor 246 — der Widerspruch war die ganze Zeit mitgeliefert worden, es hatte nur nie jemand beide Seiten verglichen. Zweitens — **ein Multiplikator vergrößert nicht nur Werte, sondern auch Fehler.** Der falsche Einzelpreis fiel erst auf, weil ein voller Stapel ihn vierzigfach sichtbar machte; bei Einzelstücken wäre er unbemerkt geblieben. Wo eine Anzeige eine Fremdzahl skaliert, gehört diese Zahl auf ihre Plausibilität geprüft, bevor sie skaliert wird. Drittens, methodisch: Der Nutzer hatte den Fehler richtig gesehen und falsch erklärt — beides ist der Normalfall, und beides ist wertvoll. Die Beobachtung war der Anlass, die Diagnose kam aus den Rohdaten.

## 64. "unchanged for 9m" zählte fünf Minuten mit, in denen gar nicht abgefragt wurde

**Symptom (Peter, 2026-08-05, einen Tag nachdem die Anzeige gebaut wurde):** ""unchanged" war jetzt 9 Minuten, aber gerade wieder Daten bekommen :-/ Bekomme ich an dieser Stelle wirklich keine Daten momentan?"

**Das Log trennt zwei Vorgänge, die die Anzeige zu einem verschmolzen hatte.** Beide Screenshots sind auf die Sekunde datierbar, die Zeile `Rate-Limit-Header` gibt den Rest:

```
22:54:42  Zonenwechsel erkannt: Arachnid Nest
22:54:42  GET /character/…   current=24/30 window=300s
22:54:44  GET /character/…   current=25/30 window=300s   <- letzter Abruf
          … 5 Minuten kein einziger Request …
22:59:45  GET /character/…   current=1/30  window=300s   <- Fenster gerollt
22:59:45 – 23:04:43   23 Abrufe im ~13-s-Takt, jedes Mal derselbe Inhalt
23:04:43  sieben neue Items, ohne weiteren Zonenwechsel
```

Die fünf Minuten Stille sind kein Fehler, sondern `pacing_blocked()` (#47): Der Takt füllt das Fenster nur bis 85 % der Bremsschwelle, bei 30/300 s also bis 25 — genau da stand der Zähler. Die Statuszeile sagte das auch korrekt an ("Single — waiting for rate-limit headroom"). Von den neun angezeigten Minuten waren also **fünf gar keine Prüfung**, und nur die restlichen vier "geprüft und unverändert".

**Ursache.** Die Anzeige war einen Tag zuvor mit genau dieser Sorge gebaut worden: gemessen wird bis zum letzten Neuaufbau der Tabelle, nicht bis jetzt, damit "unchanged" keine Prüfung behauptet, die nicht stattgefunden hat. Der Gedanke war richtig und die Umsetzung eine Ebene zu hoch angesetzt — er deckt nur den Fall ab, dass der letzte Neuaufbau lange her ist. Zwischen ZWEI Neuaufbauten kann aber ebenfalls eine Pause liegen, und die wurde beim nächsten Neuaufbau in voller Länge als geprüfte Zeit verbucht.

**Lösung.** Ein Sekundenzähler (`_tick_unchanged_accounting`, am ohnehin laufenden 1-s-Takt) schreibt mit, wie lange der Hintergrund-Refresh nicht abgefragt hat; `_unchanged_duration_text` zieht diese Zeit ab. Entscheidend dabei ist nicht der Zähler, sondern die gemeinsame Quelle: `_refresh_idle_reason()` beantwortet "fragt der Refresh gerade gar nicht ab?" für BEIDE Verwerter — die Statuszeilen-Beschriftung und die Buchführung. Vorher steckte diese Bedingung nur in `_refresh_state_text()`, und genau ihr Auseinanderlaufen war der Fehler: Das eine Segment der Statuszeile meldete die Pause, das andere zählte sie als Prüfung mit. Ein Test hält die beiden aneinander.

**Wie vermeiden:** Zwei Lehren. Erstens — **eine Kennzahl, die "wir haben nachgesehen" behauptet, muss aus derselben Quelle stammen wie die Anzeige, die "wir sehen gerade nicht nach" meldet.** Standen beide Aussagen gleichzeitig auf dem Bildschirm und widersprachen sich, war der Nutzer zu Recht misstrauisch — er hat den Widerspruch schneller gesehen als wir. Zweitens, zur Bauart des Vortags: Die Überlegung "nicht bis jetzt messen, sondern bis zum letzten Neuaufbau" war korrekt, aber nur die halbe Konsequenz. Wer eine Zeitspanne als "geprüft" ausweist, muss jede Lücke darin ausschließen, nicht nur die am Ende.

## 65. Zwei gleichzeitig laufende Instanzen — was sie sich teilen, und welche der geteilten Ressourcen tatsächlich gefährdet war

**Ausgangslage (Peter, 2026-08-04, eigene Beobachtung mit drei Ausrufezeichen):** "Hab gerade gesehen, dass ich mehrere Instanzen von PoE-VIEW gleichzeitig offen hatte. Konsequenzen? Log checken!!!"

**Bestätigt:** Das Log zeigt zwei Programmstarts binnen 29 Sekunden (22:43:45 und 22:44:14, beide "Daten-Cache geladen: 50 Charaktere, 10 Liga(en), Umfang 2655"). Drei Ressourcen werden geteilt, und sie sind unterschiedlich gefährlich.

**Rate-Limit: unkritisch.** Naheliegender Verdacht, aber falsch. Der Limiter rechnet nicht selbst mit, wie viel er verbraucht hat, sondern liest `current` aus GGGs Antwort-Headern (`RateLimitRule.current`, "zuletzt gemeldeter Verbrauch"). GGG zählt pro KONTO — in dieser Zahl stecken die Requests beider Instanzen bereits drin. Jede Instanz sieht also den gemeinsamen Verbrauch und bremst korrekt; die Folge ist geringerer Durchsatz pro Instanz, kein Fehlverhalten. Nebenbei erklärt das mit, warum der Zähler am selben Abend zügig auf 25/30 stieg (#64).

**Log-Datei: kosmetisch.** Zwei `RotatingFileHandler` auf derselben Datei kommen sich beim Rotieren in die Quere (unter Windows scheitert das Umbenennen einer offen gehaltenen Datei). Verlorene Log-Zeilen sind ärgerlich, aber kein Datenverlust — und beim Auswerten fiel nichts Auffälliges auf.

**Daten-Cache: das eigentliche Risiko.** `data_cache.save()` schrieb mit `path.write_text(...)` DIREKT in die Zieldatei. Bei 52 MB ist das kein Augenblick, und es gibt keinen Schutz gegen zwei überlappende Schreibvorgänge. Das Ergebnis wäre kein Datenverlust im Sinn von #62, sondern kaputtes JSON. `load()` fängt das ab und liefert `None` — für den Nutzer sieht "Datei unlesbar" aber genauso aus wie "Daten weg". Verschärfend: Der präventive Überschreibschutz aus #62 vergleicht gegen den zuletzt GESCHRIEBENEN Umfang (`_persisted_scale`), und der ist nach einem fehlgeschlagenen Laden 0. Die kaputte Datei hätte den Wächter also stillgelegt statt von ihm aufgefangen zu werden — zwei Schutzmaßnahmen, von denen die eine die andere aushebelt.

Dieselbe Lücke besteht ohne zweite Instanz: Absturz, Stromausfall oder ein beendeter Prozess mitten im Schreiben hinterlassen ebenfalls ein Fragment.

**Lösung** (`services/atomic_json.py`): Erst vollständig in eine Nebendatei schreiben, dann per `os.replace` an ihren Platz schieben — auf einem Laufwerk atomar (unter Windows `MoveFileEx` mit `MOVEFILE_REPLACE_EXISTING`). Es gibt damit keinen Zeitpunkt, zu dem eine halbe Datei sichtbar wäre. Die Nebendatei trägt die Prozess-ID im Namen, sonst wäre das Problem bei zwei Instanzen nur eine Ebene tiefer verschoben. Schlägt das Schreiben fehl, bleibt die bisherige Datei unangetastet und die Nebendatei wird aufgeräumt. Gilt für Daten- und Preis-Cache.

Zwei Instanzen überschreiben sich damit weiterhin gegenseitig (der spätere Schreibvorgang gewinnt), aber das Ergebnis ist immer eine vollständige, lesbare Datei — und dagegen greift dann wieder der Wächter aus #62.

**Nachtrag 2026-08-07 — der Preis der Atomarität: ein bloßer LESER kann das Ersetzen verhindern.** Im Log eines Spielabends standen zwei `PermissionError [WinError 5]` auf `os.replace`. Ursache war kein Fehler der Anwendung, sondern ein zweiter Prozess, der die 67-MB-Cache-Datei zum Lesen geöffnet hatte (in dem Fall ein Auswertungsskript von mir, während Peter spielte). Windows lässt `MoveFileEx` auf eine Datei, die ein anderer Prozess offen hält, nicht zu, solange dieser sie nicht ausdrücklich zum Löschen freigegeben hat — und Pythons `open()` tut das nicht.

Das ist eine echte Nebenwirkung des Umbaus, keine Laborkuriosität: Der frühere direkte `write_text` wäre durchgelaufen (dafür mit dem Risiko einer halben Datei). Ein Virenscanner, der eine gerade geschriebene 67-MB-Datei prüft, verhält sich wie der Leser oben. Wir haben also "kaputte Datei" gegen "Speichern schlägt gelegentlich fehl" getauscht — der bessere Tausch, aber er will bedacht sein.

**Lösung:** `_replace_with_retries` wiederholt NUR das Ersetzen, viermal mit 0,05/0,1/0,2/0,4 s Pause. Zusammen 0,75 s — knapp genug, dass `_persist_cache` (synchron im GUI-Thread) die Oberfläche nicht spürbar anhält, lang genug für einen kurzzeitigen Leser. Die fertige Nebendatei wird dabei nicht neu geschrieben; das wäre verschwendete Zeit und verlängerte jeden Versuch. Der letzte Versuch läuft ohne Netz: Scheitert auch er, fliegt die Ausnahme unverändert nach oben. Ein stillschweigend verschlucktes Scheitern wäre hier das Schlimmste — der Aufrufer glaubte dann, gespeichert zu haben.

**Wie vermeiden:** **Wer eine Operation atomar macht, tauscht eine Fehlerart gegen eine andere — die neue gehört genauso behandelt.** Die Umstellung war richtig und ist es weiterhin; übersehen wurde nur, dass `os.replace` unter Windows an Bedingungen scheitern kann, unter denen ein direkter Schreibvorgang durchgelaufen wäre. Aufgefallen ist es nicht durch Nachdenken, sondern weil zufällig jemand die Datei las, während die Anwendung lief.

**Nachtrag am selben Tag, Peters Entscheidung:** "Zweitstart theoretisch ja, aber nur im Offline-Modus bzw. anderer Account. Ich will nicht, dass beide gleichzeitig Daten refreshen und dann beide versuchen den neuen Inhalt zu schreiben." Umgesetzt als Anspruch PRO KONTO (`services/instance_lock.py`) — genau das ist die Anforderung, nicht "nur ein Fenster": Zwei Instanzen mit verschiedenen Konten schreiben in getrennte Dateien und haben getrennte Rate-Limit-Budgets, sie stören einander nachweislich nicht. Bekommt eine Instanz das Konto nicht, läuft sie nur lesend weiter: Der Cache bleibt vollständig durchsuchbar (Suche, Filter, Item-Details, CSV-Export), aber sie ruft nichts ab und schreibt nichts. Meldet sie sich mit einem anderen Konto an, wird sie vollwertig.

Zwei Entwurfsentscheidungen dabei. Erstens **eine Byte-Bereichs-Sperre (`msvcrt.locking`) statt einer Marker-Datei, deren bloßes Vorhandensein "belegt" bedeutet**: Eine Marker-Datei überlebt einen Absturz und sperrt danach dauerhaft aus — die häufigste Rückmeldung wäre "ich kann das Programm nicht mehr starten", und der Nutzer müsste von Hand aufräumen. Die Byte-Sperre hängt am Prozess; stirbt er, gibt das Betriebssystem sie frei. Verwaiste Sperren kann es damit nicht geben. Zweitens: **Der Schutz sitzt im Worker (`ApiWorker._skip_read_only`), nicht in den Klick-Handlern.** Daten-Jobs entstehen an einem knappen Dutzend Stellen — Auto-Refresh, Single-/Stash-Takt, Zonenwechsel, Klick auf ein ungeladenes Fach, Klick auf einen Charakter, "Load All Tabs", der manuelle Refresh-Knopf. Jede einzeln abzusichern hieße, sich auf Vollständigkeit zu verlassen, und die nächste neue Stelle fiele durch. Dieselbe Überlegung wie beim pfad-unabhängigen Überschreibschutz aus #62. Die gesperrten Knöpfe in der Oberfläche sind nur Höflichkeit gegenüber dem Nutzer, kein Schutz.

**Wie vermeiden:** Zwei Lehren. Erstens — **eine Datei, in die die Anwendung ihren gesamten Zustand spiegelt, muss atomar geschrieben werden, sobald sie groß genug ist, dass "währenddessen" ein Zeitraum ist.** Das gilt unabhängig von zweiten Instanzen; die waren hier nur der Anlass, genauer hinzusehen. Zweitens — **Schutzmaßnahmen gegen dieselbe Gefahr können sich gegenseitig aushebeln.** Der Überschreibschutz aus #62 setzt voraus, dass die vorige Datei LESBAR war; genau das kann der hier beschriebene Fehler verhindern. Beim Bau der zweiten Sicherung wurde die erste als gegeben angenommen, statt zu prüfen, unter welchen Umständen sie ausfällt.

## 66. Zwei Fehler in der Divination-Card-Ansicht, beide mit derselben Ursache: Die API hatte die Antwort mitgeliefert, wir haben sie uns selbst ausgedacht

**Anlass (Peter, 2026-08-06, vor der Veröffentlichung):** "Schau dir auch nochmal die Paperdoll an und den Divination-Card-View. Da bin ich mir nicht sicher, ob wir das so lassen sollen oder überarbeiten." Eine Frage nach dem Aussehen — gefunden wurden zwei Sachfehler.

**Erstens: GGGs Färbungs-Markup stand wörtlich im Fenster.** Statt "3x Orb of Fusing" las man dort:

```
<currencyitem>{3x Orb of Fusing}
```

Die API liefert Mod- und Spruchtexte mit Anweisungen für die Tooltip-Darstellung im Spiel — `<currencyitem>` bestimmt die Farbe, `<size:26>` zusätzlich die Schriftgröße. Wir haben den Text unverändert in ein `QLabel` gegeben. Warum das so lange unbemerkt blieb: Über den ganzen Stash gemessen tragen **952 von 51516 Items** solches Markup, und zwar ausschließlich Divination Cards. Jedes Rare, jedes Unique, jede Währung sieht sauber aus.

Zwei Eigenheiten, die der naheliegende Filter (`<tag>{…}` einmal ersetzen) verfehlt. Die Auszeichnungen sind **verschachtelt** (`<size:26>{<rareitem>{Map}}`), also muss von innen nach außen ersetzt werden, bis sich nichts mehr ändert. Und beim Spruchtext, den die API zeilenweise als Liste liefert, umschließt das Markup die **ganze Liste**: `<size:24>{` steht in der ersten Zeile, die schließende Klammer in der letzten. Wer zeilenweise filtert, behält beide. Erst zusammenfügen, dann filtern.

Rest: Drei Items ("The Messenger", "The Beachhead", "The Fracturing Spinner") tragen statt Text nur Verweise auf eine Runen-Schrift (`<<HBGAa>><<HBG01>>…`), die wir nicht haben. Übrig blieben Leerzeichen — der Spruchtext bleibt in dem Fall ganz weg, eine leere Kursivzeile unter dem Item sähe nach Fehler aus. Zwei weitere Karten ("Humility", "Vanity") liefern von GGG selbst nur ein Leerzeichen; dieselbe Behandlung passt, das ist ein Witz im Spiel.

**Zweitens: Jede vierzehnte Karte blieb ohne Artwork.** GGGs Stash-API liefert für jede Divination Card dasselbe generische Icon, deshalb lädt die vergrößerte Ansicht das echte Kartenbild vom CDN nach (#52). Der Dateiname dafür wurde aus dem Kartennamen konstruiert — PascalCase ohne Trenner, ein Muster, das **an zehn echten Karten verifiziert** worden war. Es gilt für 345 von 373 Kartentypen. Die restlichen 28 heißen auf dem Server anders:

| Karte | konstruiert | tatsächlich |
|---|---|---|
| Mawr Blaidd | `MawrBlaidd` (404) | `RussiaDivinationCard` |
| The Cartographer | `TheCartographer` (404) | `TheMapmaker` |
| Rebirth | `Rebirth` (404) | `BirthOfTheThree` |
| Light and Truth | `LightAndTruth` (404) | `LigthAndTruth` |

Es sind keine Regelabweichungen, sondern Geschichte: frühere Kartennamen, ein Werbe-Codename, ein Tippfehler auf GGGs Seite. Aus einem Kartennamen ist das grundsätzlich nicht ableitbar. **Die API liefert den Dateinamen mit** — Feld `artFilename`, vorhanden an allen 976 Karten in Peters Cache. Er wird jetzt bevorzugt, die Konstruktion bleibt nur als Rückfallebene stehen.

**Gegenprobe.** Alle 51516 Items aus dem echten Cache durch die neuen Modelle geschickt: 0 Texte mit Rest-Markup, 976 von 976 Artwork-URLs stimmen mit `artFilename` überein. Die vier Tabellenzeilen oben sind am 2026-08-06 live gegen das CDN geprüft — konstruierter Pfad 404, `artFilename` 200.

**Nebenbefund:** `flavourText` wurde von unserem Modell gar nicht erst gelesen, obwohl **12226 Items** ihn tragen, davon 9176 Uniques. Bei einer Divination Card ist der Spruchtext das, was die Karte ausmacht — der Kartenrahmen war gebaut, blieb aber stumm. Er steht jetzt kursiv und abgesetzt unter den Mods.

**Nachtrag am selben Abend — der Filter saß an der falschen Stelle, und das kostete den Cache seine Farbangaben.** Peter wollte die Belohnung farbig sehen ("Evtl. noch etwas Farbe einbringen"). Die Farbe steht in genau dem Markup, das ein paar Stunden zuvor entfernt worden war: `<currencyitem>` heißt Währung, `<gemitem>` Gem, `<uniqueitem>` Unique. Aus dem Text allein ist das nicht zurückzugewinnen — "Doomfletch" sieht aus wie jedes andere Wort.

Gefiltert wurde in einem `field_validator`, also im FELD. Damit war die Sache nicht nur für die Anzeige erledigt, sondern für alles, was das Modell weitergibt — und `data_cache.save()` serialisiert die Modelle. Zwischen dem Einbau und dem Umbau lief die Anwendung einmal (Log 21:09, Cache neu geschrieben 21:25). Danach: **976 von 976 Karten ohne Markup, alle sechs betroffenen Fächer.** Kein Datenverlust im engeren Sinn — der Belohnungstext selbst ist vollständig und richtig, verloren ist nur GGGs Farbangabe, und ein erneuter Abruf des Fachs bringt sie zurück. Wer nichts abruft, behält den farblosen Stand.

**Behoben durch eine Trennung, die es im Modell längst gibt.** `explicitMods`/`implicitMods` tragen wieder GENAU die Rohantwort; `explicit_mods`/`implicit_mods` daneben liefern denselben Text ohne Markup. Das ist dieselbe Konvention wie bei `display_name`, `socket_string`, `flavour_text`: camelCase ist, was die API gesagt hat, snake_case ist, was man anzeigt. `markup_segments()` gibt zusätzlich `(Farbname, Text)`-Abschnitte heraus, aus denen die Oberfläche die farbige Zeile baut.

Der Preis der Umstellung ist real und war der ursprüngliche Grund für den Validator: Ein neuer Verwerter, der `explicitMods` direkt liest, schreibt wieder `<currencyitem>{…}` in die Oberfläche. Es gibt sechs solche Stellen (Mods-Spalte, Suchindex, Spalten-Tooltip, Detail-Panel, Zoom-Fenster, CSV-Export), alle umgestellt, alle durch Tests belegt. Die Wahl steht zwischen "kann an einer neuen Stelle hässlich aussehen" und "verliert stillschweigend Daten, die nur ein voller Neuabruf zurückholt" — das ist keine schwere Wahl.

**Wie vermeiden:** Drei Lehren. Erstens — **bevor ein Wert aus einer Fremd-API rekonstruiert wird, gehört ein Blick in die Rohantwort, ob er nicht schon dabei ist.** Die Regel hier war sorgfältig gebaut und an zehn Stichproben belegt, das Feld daneben stand die ganze Zeit im selben JSON. Zehn Stichproben belegen keine Regel, sie belegen zehn Fälle; hier waren es 92,5 % Trefferquote, und der Rest fiel still aus. Verwandt mit #63, wo ebenfalls ein zweites Feld derselben Zeile die Antwort trug. Zweitens — **Text aus einer Fremd-API ist nicht schon deshalb Anzeigetext, weil er lesbar aussieht.** Er ist für die Oberfläche der Quelle formatiert. Auffällig wurde das erst, weil es genau eine Item-Art betrifft; ein Fehler, der 2 % der Daten betrifft, findet sich nicht beim Draufschauen, sondern nur, indem man alle Daten durch den Code laufen lässt und zählt.

Drittens, aus dem Nachtrag — **wo ein Modell persistiert wird, ist jede Umformung IM MODELL eine Umformung des Datenbestands.** Der Filter war als Anzeige-Entscheidung gedacht und wirkte als Migration: einmal die Anwendung gestartet, und der Cache trug den gefilterten Stand. Was eine Anzeige nicht braucht, braucht der Cache trotzdem — spätestens die nächste Funktion. Anzeige-Aufbereitung gehört deshalb in eine Eigenschaft neben das Feld, nicht in einen Validator davor. Verwandt mit #62 und #65: Alle drei Fälle drehen sich darum, dass die Cache-Datei beiläufig überschrieben wird, während man an etwas anderem arbeitet.

**Was das für den vorhandenen Cache heißt:** Die Farbangaben kommen fachweise zurück, sobald ein Fach neu abgerufen wird — im Normalbetrieb also von selbst. Wer sie sofort vollständig will, drückt einmal "Load All Tabs".

**Die eigentliche Konsequenz zog Peter noch am selben Abend:** "Der Cache-Schaden ist momentan egal, wir sollten uns aber eine Backup-Strategie des Cache überlegen." Das ist der richtige Schluss aus drei gleichartigen Vorfällen — #62, #65 und dieser hier. Jeder wurde mit einem gezielten Wächter gegen genau seinen Fehler behoben, und jedes Mal kam der nächste aus einer Richtung, an die vorher niemand gedacht hatte. Eine Sicherung ist die allgemeine Antwort: Sie greift auch gegen den Fehler, den es noch nicht gibt. Umgesetzt als `services/cache_backup.py`, gepackte Sicherung bei jedem Start, 24 Stunden Aufbewahrung — siehe ARCHITEKTUR §4.7.

---

## 67. GGG beantwortet dieselbe Wartung mit 503 ODER mit 400 "League not found" — und der 400 kam häufiger

**Symptom (Peter, 2026-08-13, 01:17 Uhr):** "GGG führt gerade Wartung durch und die Server sind down. Im Terminal war ein schöner Fehler angezeigt" — ein voller Traceback mit `ApiError: HTTP 400 for /stash/Allflame/152a892ed5: {"error":{"code":2,"message":"Invalid query; League not found"}}`.

**Erste Vermutung, geprüft und verworfen:** Die Meldung könnte schlicht stimmen. Eine beendete Liga verschwindet aus GGGs Liga-Liste, und wenn während der Wartung auch `FetchLeaguesJob` scheitert, könnte die Anwendung eine Liga abfragen, die es nicht mehr gibt. Das wäre eine ganz andere Ursache gewesen als die vermutete Wartung, deshalb erst ins Log statt gleich in den Code.

**Was das Log zeigt** (01:03:41 bis 01:17:41, 22 Abruf-Zyklen im 40-Sekunden-Takt, pro Zyklus eine Charakter- und eine Truhen-Anfrage im Abstand von 170 ms):

| Endpunkt | Antworten |
|---|---|
| `/character/<Name>` | 22 × 503 Service Unavailable |
| `/stash/Allflame/<Id>` | **19 × 400 Bad Request**, 3 × 503 |

Und der entscheidende Punkt: **um 01:18:21 lieferte GENAU DIESELBE URL wieder 200** — dieselbe Liga, dasselbe Fach. Die Liga gab es die ganze Zeit. Die Vermutung war widerlegt, die Wartung bestätigt, und zwar aus 22 gepaarten Beobachtungen statt aus einer Zeile.

**Was die Anwendung daraus machte.** `_is_connectivity_issue()` stand auf der Regel "5xx ist der Server, 4xx sind wir" — mit ausdrücklicher Begründung im Kommentar (ein falsch zusammengesetzter Substash-Pfad soll nicht als "offline" durchgehen). Die Regel ist gut, sie war nur nicht vollständig. Folge: Der 503 vom Charakter-Endpunkt setzte das Offline-Banner korrekt, und 170 ms später schrieb der 400 desselben Zyklus einen Traceback ins Log und eine rote Meldung über genau dieses Banner. 19-mal. Ausgerechnet die stillen Hintergrund-Refreshes, für die es die Unterdrückung im Offline-Zweig gibt, waren die Verursacher.

Kein Datenschaden — ein gescheiterter Abruf schreibt nichts in den Cache. Der Schaden war die Diagnose: Die Meldung sprach Peter eine Liga ab, die es gab.

**Behoben** mit einer eng gefassten Ausnahme (`_is_maintenance_bad_request`): HTTP 400 **plus** "league not found" im Begründungstext gilt als Wartung. Dafür trägt `ApiError` jetzt `error_code`/`error_message` als eigene Felder, statt GGGs Umschlag nur als Text in der Meldung mitzuschleifen.

**Warum am Text und nicht am Fehlercode:** Code 2 heißt bei GGG allgemein "Invalid query" und träfe auch einen von uns falsch gebauten Substash-Pfad — also genau den Fall, den die 4xx-Regel schützen soll. Eine Ausnahme auf Code 2 hätte unsere eigenen Fehler verschluckt. Der Text ist die engere Bedingung, und wenn GGG die Formulierung ändert, fällt das Verhalten auf die laute Meldung zurück statt auf ein stilles Verschlucken. Beide Richtungen stehen als Test da.

**Wie vermeiden:** Zwei Lehren. Erstens — **Statuscodes einer Fremd-API sind eine Konvention, keine Zusicherung.** Wer "Server kaputt" am Code festmacht, hat für jeden Endpunkt eine eigene Annahme getroffen, ohne es zu merken; hier widersprachen sich zwei Endpunkte desselben Servers im selben Augenblick. Zweitens — **eine Fehlermeldung der Gegenseite ist ein Zeuge, kein Urteil.** "League not found" klang präzise genug, um sie zu glauben; sie war falsch, und nur der 200er drei Zyklen später hat das gezeigt. Verwandt mit #45 (fünf Runden Verfeinerung auf einer falschen Grundannahme) und #66 (die API lieferte die Antwort mit, wir haben sie uns ausgedacht) — beide Male half dasselbe: erst messen, dann glauben.

---

## 68. Zweimal dieselbe Zeile falsch bepreist, zweimal aus einem anderen Grund — und ein Höhenbudget, das die falsche Einheit zählte

Zwei Fehler eines Abends, beide vom selben Muster: Eine Messung war sauber durchgeführt, zählte aber nicht das, was knapp ist.

### 68a. Scroll of Wisdom, 921 Stück, 4,9 div

**Symptom (Peter, 2026-08-13):** "wir müssen irgendwas gegen das Scroll of Wisdom-Problem machen, notfalls die ignorieren. Die sind nix wert, zumindest keine 4.9 div." Dazu seine Rückfrage: "Das hatten wir doch schon mal, das Problem oder?"

**Ja und nein — dieselbe Währung, dieselbe Liga, eine andere Ursache.** #63 hatte den 1:1-Boden der receive-Seite behoben, indem bei `receive == 1.0` die pay-Seite herangezogen wurde: `1/pay`, wenn `pay > 1`. Die Rohdaten damals und heute, dieselbe Zeile:

| | 2026-08-05 | 2026-08-13 |
|---|---|---|
| `receive.value` | 1.0 | 1.0 |
| `pay.value` | **246.0** | **0.00333** |

Das ist derselbe Preis in umgekehrter Einheit: 246 Rollen pro Chaos gegen 1/300 Chaos pro Rolle. Die Bedingung `pay > 1` traf damit ins Leere, die Zeile fiel auf `chaosEquivalent = 1.0` zurück, und mit 921 multipliziert standen 921 c ≈ 4,9 div in der Tabelle.

**Behoben, ohne die neue Einheit fest einzubauen.** Der Boden sagt nicht "ein Chaos wert", sondern **"höchstens ein Chaos wert"** — mehr kann die Eingabemaske nicht ausdrücken. Von den beiden Lesarten der pay-Seite (`pay` und `1/pay`) passt genau eine zu dieser Obergrenze: die kleinere. Damit rechnen beide Fassungen der Antwort richtig, und die Regel korrigiert weiterhin ausschließlich nach unten.

Gegenprobe über alle 69 Währungen der Liga: 3 Zeilen ändern sich (Scroll of Wisdom, Greater Eldritch Ember/Ichor), keine einzige nach oben, Standard bleibt unberührt. Orb of Transmutation (`pay = 100`) rechnet unverändert.

**Ohne pay-Seite gibt es jetzt gar keinen Preis** statt der Obergrenze — Peters "notfalls die ignorieren". Betrifft in Allflame 3 von 69 Währungen (Orb of Binding, Orb of Unmaking, Lesser Eldritch Ichor). Eine leere Wertspalte ist der ehrlichere Zustand, und Orb of Unmaking stapelt vierstellig; die Obergrenze mal Stapelgröße ist exakt der Fehler, um den es geht.

`price_cache.CACHE_VERSION` auf 3 — dieselbe Lehre wie in #63: Die TTL misst das Alter der Daten, nicht das der Rechenvorschrift.

### 68b. Das Item-Panel schnitt wieder still ab

**Symptom (Peter, direkt danach):** "und eine abgeschnittene Info...." — Screenshot einer Karte, deren letzte Mod-Zeile auf dem Rahmenrand steht.

Das Panel war einen Tag zuvor (§4.39) genau gegen dieses Verhalten umgebaut worden, mit einer an 59.012 Items belegten Höhe: "14 Zeilen decken 96,5 % ab". Gezählt waren **Textzeilen**. Der Umbau hatte im selben Zug Trennlinien zwischen den Blöcken eingeführt, und eine `<hr>` kostet gemessene 16 px — **eine volle Zeilenhöhe**, nicht den Bruchteil, den der Puffer von drei Zeilen unterstellte. Real deckte das Panel 91,8 % ab.

Schlimmer als die Höhe war die Kürzung: Sie zählte ebenfalls nur Textzeilen und schwieg deshalb bei einem block-reichen Item, obwohl es überlief. Das stille Abschneiden, dessen Abschaffung der Anlass des Umbaus war, kam durch eine andere Tür zurück.

Behoben durch ein gemeinsames Budget in Zeilenhöhen für Text UND Linien (17 Einheiten, 316 px, 95,5 %), das die Kürzung ebenso benutzt wie die Höhenrechnung — und aus dem der Kürzungshinweis seine eigene Zeile bezahlt, sonst verlängert die Meldung über das Abschneiden das Problem, das sie meldet.

### Wie vermeiden

**Eine Messung ist erst dann eine Messung, wenn sie das zählt, was knapp ist.** Beide Fälle waren sorgfältig belegt — 59.012 Items hier, echte Rohdaten dort — und beide zählten die falsche Größe: Textzeilen statt vertikaler Pixel, "Stück pro Chaos" als feste Einheit statt als eine von zwei möglichen Lesarten. Die Sorgfalt der Erhebung sagt nichts über die Richtigkeit der Einheit.

**Und: Eine Zahl einer Fremd-API kann ihre Einheit wechseln, ohne dass jemand es ankündigt.** #63 hat den Wert richtig interpretiert und die Interpretation fest verdrahtet. Robuster ist eine Regel, die aus dem ableitet, was man unabhängig WEISS — hier: dass der Boden eine Obergrenze ist.

## 69. Qts `int` ist 32-bittig — ab Stufe 91 kam die Erfahrung nie mehr in der Oberfläche an

Peters Log vom 2026-08-16, 11:06:57, bei jedem Charakter-Abruf:

```
RuntimeWarning: libshiboken: Overflow: Value 2151302311 exceeds limits
of type [signed] "int" (4bytes).
  self.character_snapshot_loaded.emit(name, level, experience)
OverflowError
```

`character_snapshot_loaded` war als `Signal(str, int, int)` deklariert. Qts `int` ist der C++-Typ, also **32 Bit mit Vorzeichen**: Schluss bei 2 147 483 647. PoE überschreitet diesen Wert mitten in Stufe 91; Stufe 100 sind 4 250 334 444. Ab da warf `emit` einen OverflowError, das Signal kam nie an, und `_on_character_snapshot` lief nicht mehr.

Sichtbar war das als **Stillstand ohne Fehlermeldung**: Level, Gesamt-XP und XP/h im Leveling-Feld blieben auf dem letzten Stand unter der Grenze stehen, der Graph bekam keine neuen Abschnitte, und die Statuszeile zeigte alle paar Sekunden `FetchCharacterItemsJob:` — denn die Ausnahme flog aus `_dispatch` heraus in die allgemeine Fehlerbehandlung des Workers. Die Items kamen weiter an, weil `character_items_loaded` (`Signal(str, object, bool)`) vorher und ohne `int` gefeuert wird.

Behoben durch `Signal(str, int, "qlonglong")` — 64 Bit, damit bis 9,2 Trillionen Luft.

### Wie vermeiden

**Ein `int` in einer Qt-Signatur ist nicht Pythons `int`.** Python rechnet beliebig genau, Qt nicht; die Grenze liegt dort, wo in Python noch gar nichts auffällt. Betroffen ist jede Zahl, die aus einer fremden Datenquelle kommt und wachsen kann — Erfahrung, Geldbeträge, Zeitstempel in Millisekunden, Byte-Größen.

**Wo eine Zahl unbegrenzt wachsen kann, gehört `"qlonglong"` oder `object` in die Signatur**, nicht `int`. Die Kosten sind null, der Fehler dagegen fällt erst auf, wenn ein Nutzer die Grenze überschreitet — und dann als etwas, das nach einem hängenden Refresh aussieht, nicht nach einem Zahlenproblem.

**Und: Eine Shiboken-Warnung auf der Konsole ist kein Schönheitsfehler.** Sie stand in Peters Terminal, sichtbar, mit dem exakten Wert und der exakten Zeile daneben — die Fehlersuche danach dauerte Minuten. Ohne den Blick ins Terminal wäre nur "die XP-Anzeige klemmt" übrig geblieben.

## 70. Zwei Widgets in einer Zeile: Wer keine Breite anmeldet, bekommt keine

Peters Bildschirmfotos vom 2026-08-16 zeigten das Leveling-Feld **ohne jeden Gem-Balken**. Der Charakter hatte Gems, die Balken waren am Vortag noch da.

Ursache war der Einbau der Favoriten-Tabelle (§4.45): Sie kam mit `addWidget(self.favourites, stretch=1)` neben die Balken in eine `QHBoxLayout`. `GemProgressBar` hatte bis dahin nie einen Breitenwunsch gebraucht — allein in einer Zeile bekam es ohnehin die volle Breite und malte seine Balken ab x=0. Ohne `sizeHint` fällt ein `QWidget` aber auf seine Mindestgröße zurück, und die ist 0. Gemessen: **536 px allein, 0 px neben der Tabelle.**

Behoben durch einen `sizeHint`, der die tatsächlich gebrauchte Breite meldet (Balkenzahl × 7 px − 2), plus waagerecht `Fixed` statt `Expanding` — mehr Platz nützt den Balken nicht — und ein `updateGeometry()` in `set_gems`, damit eine geänderte Gem-Zahl auch ankommt.

### Wie vermeiden

**Ein Widget, das bisher allein in seiner Zeile stand, ist ungetestet gegen Nachbarn.** Es kam nie in die Lage, seine Breite begründen zu müssen. Wer ihm einen Nachbarn danebenstellt, prüft zuerst, ob es einen `sizeHint` hat.

**Der Regressionstest misst die Breite im zusammengebauten Panel**, nicht am einzelnen Widget: Der Fehler entstand aus dem Zusammenspiel, ein Test des Widgets allein hätte ihn nie gesehen. Genau das ist die Lücke, die die Testabdeckung dieses Projekts sonst hat — die Verdrahtung ist der ungetestete Teil, und hier hat sie zugeschlagen.

## 71. Eine Zeilenhöhe, die nie ankam — und ein Test, der es nicht merken konnte

**Problem:** `favourites.py` setzte `ROW_HEIGHT = 18` und rief für jede
Zeile `setRowHeight(zeile, ROW_HEIGHT)` auf. Auf Peters Windows waren die
Zeilen trotzdem **23 px** hoch. Die Absicht — "je Zeile weniger Platz
heißt hier mehr Zeilen" — kam damit zu einem Fünftel nicht an: Neben dem
Textblock passten sechs Favoriten statt sieben, bei kleinerem Panel drei
statt vier.

**Ursache:** `QHeaderView` erzwingt eine Untergrenze
(`minimumSectionSize`), die es aus Schrift und Stil berechnet.
`setRowHeight` kommt darunter nicht. Dass der Header per
`verticalHeader().hide()` unsichtbar ist, ändert daran nichts — er
begrenzt weiter.

**Lösung:** Die Grenze ausdrücklich senken, bevor Zeilen gesetzt werden:

```python
self.verticalHeader().hide()
self.verticalHeader().setMinimumSectionSize(ROW_HEIGHT)
```

Nachgemessen (nativ): `rowHeight(0)` 23 → 18, und in der obersten wie
untersten Bildzeile eines Eintrags liegt kein Schriftpixel mehr — die
8-pt-Schrift ist 15 px hoch, passt also mit 1,5 px Luft.

**Der eigentliche Fallstrick steckt aber im Test.** Der naheliegende
Test — `assert tabelle.rowHeight(0) == ROW_HEIGHT` — ist wertlos:

| Umgebung | `minimumSectionSize` | Zeilenhöhe ohne den Eingriff |
|---|---|---|
| Windows (Betrieb) | 23 | **23** |
| `QT_QPA_PLATFORM=offscreen` (Tests) | 15 | 18 |

Offscreen liegt die Grenze unter 18, dort kommen die 18 px auch ohne
Eingriff durch. Der Test wäre grün geblieben, während Peter
23-px-Zeilen sieht. Aufgefallen ist es nur an der Gegenprobe: Der
Eingriff wurde herausgenommen, und der Test blieb grün.

**Wie vermeiden:** Wo eine Qt-Größe von Schrift oder Stil abhängt, nicht
das Ergebnis prüfen, sondern **den Mechanismus** — hier
`minimumSectionSize() == ROW_HEIGHT`, was in beiden Umgebungen dieselbe
Antwort gibt. Und den Zahlenwert selbst immer ohne
`QT_QPA_PLATFORM=offscreen` messen. Dieselbe Ursache wie bei der doppelt
so breiten Ersatzschrift (#55) und der hellen Offscreen-Palette (§4.42):
Die Testumgebung sieht anders aus als der Betrieb, und sie sieht
freundlicher aus.

## 72. Eine Konstante, die ihre eigene Begründung überlebt hat — und ein Sweep, der 76 Minuten stillstand

**Problem:** Peter, aus der ToDo-Liste: "Den Auto-Mode beschleunigen? Ich
habe das Gefühl, dass der Auto-Refresh sehr langsam ist, wie war hier der
genaue Ablauf?" Ein Gefühl, kein Fehlerbericht — also gemessen statt
geraten, an der echten `poe-view2.log` (Sitzung vom 2026-08-21,
00:13–02:30, 137 Minuten, durchgehend Auto-Modus).

**Drei Befunde, und keiner davon war ein Bug im engeren Sinn:**

*Erstens: der Sweep stand still.* Zwischen 00:14:27 und 01:30:18 — 76
Minuten — ging kein einziger Sweep-Abruf raus. Danach 49-mal in Folge
dasselbe Fach, im Abstand von exakt 40 s: das gerade geöffnete.
`_pick_auto_refresh_candidate` liefert nur Fächer, die noch nie geladen
wurden oder älter als `AUTO_REFRESH_MIN_AGE` (1 Tag) sind. In einer
durchgeladenen Liga trifft beides auf kein einziges Fach zu — der Sweep
hatte schlicht nichts zu tun. Damit war Auto nicht "Single plus Sweep",
sondern ein Single ohne Sweep.

*Zweitens: die 40 s waren mit dem zweiten Job begründet, den es nicht mehr
gab.* Der Kommentar an `AUTO_REFRESH_INTERVAL_MS` sagte es selbst: von
20 s auf 40 s verdoppelt, "damit die Gesamt-Anfragerate trotz bis zu zwei
Jobs pro Tick unverändert bleibt" (#27). Im Alltag ging aber nur einer
raus. Die Verdoppelung galt weiter, ihr Grund nicht.

*Drittens: Auto war der letzte Modus mit einer festen Zahl.* Single und
Stash rechnen ihren Takt seit Runde 6 (#45) aus GGGs echten Headern
(`steady_pace_interval_s`, bei 30/300 s rund 13 s) und haben mit
`pacing_blocked` (#47) eine eigene Obergrenze. Auto kannte beides nicht.

**Gemessen, was das kostet:**

| | in der Sitzung | unter dem Takt von Single/Stash möglich |
|---|---|---|
| Charakter-Abrufe | 195 | 632 (31 %) |
| Stash-Abrufe | 90 | 632 (14 %) |

Das 300-s-Fenster stand dabei im Median bei **8 von 30** Treffern, für
beide Endpunkte getrennt (GGG vergibt `character-request-limit` und
`stash-request-limit` je einen eigenen Topf). Die Bremsschwelle liegt bei
24,6. Zwei Drittel des Budgets blieben dauerhaft liegen.

**Lösung:** Auto in `STEPPING_REFRESH_MODES` aufgenommen und der eigene
40-s-`QTimer` ersatzlos entfernt — der Modus hängt jetzt an derselben
`_drive_refresh_mode`-Kette wie Single und Stash. Zwei Anpassungen macht
das nötig:

- **Ein Job je Takt, abwechselnd.** Der gerechnete Takt beschreibt den
  Abstand zwischen zwei *Requests*, nicht zwischen zwei Ticks. Beide
  Pflichten in einem Takt wären der doppelte Durchsatz, den die Rechnung
  zulässt — genau die Art Fehler, die schon zweimal in einer
  300-s-Zwangspause endete (#34, #47). Auto wechselt sich deshalb ab:
  offene Ansicht, Sweep, offene Ansicht, … Liefert die Pflicht, die an
  der Reihe ist, nichts, übernimmt die andere noch im selben Takt.
- **Der Sweep fällt auf den Rundlauf des Stash-Modus zurück**
  (`_pick_stash_mode_candidate`), sobald die 1-Tag-Regel nichts mehr
  hergibt. Die Regel bleibt trotzdem vorne, weil sie eine andere Frage
  beantwortet als der Rundlauf: sie holt Unbekanntes nach, er hält
  Bekanntes frisch.

Ergebnis: offene Ansicht alle ~26 s statt 40 s, Sweep alle ~26 s statt
gar nicht, und der Takt passt sich der tatsächlichen Policy an, statt
eine Zahl zu raten.

**Der alte Doppel-Abruf-Schutz konnte dabei entfallen** — und das ist die
Stelle, an der man beim Lesen stutzt. Früher gingen beide Jobs im selben
Tick raus, weshalb der Sweep-Kandidat ausdrücklich gegen
`_current_stash_id` geprüft werden musste. Jetzt liegt ein voller Takt
dazwischen, in dem das offene Fach seinen Zeitstempel bereits aufgefrischt
hat; es ist danach das *jüngste* und wird von beiden Kandidatenauswahlen
("ältester zuerst") von selbst gemieden. Nur in einer Liga mit einem
einzigen Fach fallen beide zusammen, und dann verhält sich Auto dort wie
Single — was richtig ist, nicht doppelt.

**Beim Umbau eine eigene Regression gefunden — durch den Probestart, nicht
durch die Tests.** Nach dem Umbau die App einmal wirklich gestartet; im
Log stand "Konto … wird bereits von einer anderen Instanz bewirtschaftet —
diese läuft nur lesend" (`instance_lock`, #65). Das ist der Fall, in dem
`ApiWorker._skip_read_only` jeden Job **lautlos verwirft** — ohne Antwort,
ohne Signal. Der alte Auto-Modus überlebte das, weil sein Sweep gar kein
`_refresh_mode_pending` setzte; er feuerte nur nutzlos ins Leere. Die neue
Takt-Kette setzt das Flag und hätte für den Rest der Sitzung auf eine
Antwort gewartet, die nie kommt — Hintergrund-Refresh tot, ohne
Fehlermeldung. `_refresh_current_view` schützte sich aus genau diesem
Grund längst selbst; die Modus-Zweige daneben nicht. Der Guard sitzt jetzt
zentral in `_drive_refresh_mode`, was denselben latenten Fehler in
Single und Stash gleich mit erledigt.

**Wie vermeiden:** Eine Konstante, deren Wert in ihrem eigenen Kommentar
aus einer anderen Größe hergeleitet wird ("verdoppelt, weil jetzt zwei
Jobs"), ist eine Wette darauf, dass diese andere Größe so bleibt. Ändert
sich die Bedingung, kippt die Zahl lautlos ins Falsche — sichtbar wird das
nur, wenn jemand nachrechnet. Und: Ein Mechanismus, der aus gutem Grund
eine Schonfrist kennt, braucht eine Antwort auf die Frage, was er tut,
wenn *alles* geschont ist. Hier war die Antwort "nichts", 76 Minuten lang,
ohne jede Spur in der Oberfläche.

Drittens, aus der Regression oben: Wer einen Mechanismus auf eine
Quittungs-Kette umstellt ("Flag setzen, auf Antwort warten"), muss jeden
Pfad kennen, auf dem die Antwort **ausbleiben** darf. Vorher war ein
verworfener Job folgenlos, nachher ist er ein Deadlock. Die Testsuite sah
das nicht, weil kein Test die Zweitinstanz mit dem Takt zusammen dachte —
der Probestart mit Peters echter Umgebung schon.

## 73. Der Level stand seit Stunden falsch da — obwohl er alle paar Sekunden frisch hereinkam

**Problem:** Peter, 2026-08-21: "Die Character-Anzeige hängt bei mir
momentan auf Stufe 13, obwohl mein Char inzwischen Stufe 24 ist."

**Ursache:** Liste und Charakterdaten kommen aus **verschiedenen
Endpunkten**, und nur einer davon lief.

| | Endpunkt | Abrufe im Log |
|---|---|---|
| Charakter-**Liste** (Name, Klasse, Level) | `GET /character` | **4** |
| Charakter-**Daten** (Items, Level, XP) | `GET /character/{name}` | **1301** |

`_all_characters` — die Quelle der Beschriftung "Name (Klasse Level)" —
füllt ausschließlich der erste. Der letzte Listenabruf lag beim
Programmstart, also stand dort für den Rest der Sitzung die Stufe von
damals.

**Der bittere Teil: der richtige Wert lag die ganze Zeit vor.** Jeder der
1301 Einzelabrufe liefert den Level mit, und das Signal
`character_snapshot_loaded` (Name, Level, Erfahrung) trug ihn auch schon
bis in `MainWindow`. Nur war dort genau ein Verwerter angeschlossen:
`_XpWatch` fürs Leveling-Feld. Die Liste zwei Zentimeter daneben bekam
ihn nie zu sehen. Kein fehlender Abruf, keine kaputte Antwort — eine
Zuordnung, die nur zur Hälfte gezogen wurde.

**Lösung:** `_on_character_snapshot` schreibt den Level zusätzlich in den
passenden `Character` in `_all_characters` und zeichnet die Liste neu
(`_apply_level_to_character_list`). Bewusst **nur bei echter Änderung** —
der Snapshot läuft im Auto-Modus alle paar Sekunden, ein Neuaufbau je
Takt wäre Dauerbetrieb für nichts. Und der Aufruf steht **vor** dem
`_XpWatch`-Zweig, weil der allererste Abruf eines Charakters in einer
Sitzung dort früh zurückkehrt — ausgerechnet der Abruf, der kurz nach
dem Programmstart einen veralteten Listenstand geradezieht.

**Nicht gewählt: die Liste häufiger abrufen.**
`character-list-request-limit` ist mit real 2 pro 10 s und 5 pro 300 s
die knappste Policy im ganzen Projekt, und ihre Antwort enthält für
diesen Zweck nichts, was nicht ohnehin schon da ist. Eine Lücke bleibt
dadurch offen, und das ist Absicht: Ein Charakter, der gar nicht
abgerufen wird, altert weiter vor sich hin, und ein im Spiel neu
angelegter taucht erst beim nächsten echten Listenabruf auf
(Programmstart, Liga-Wechsel, "⟳ Refresh"). Beides braucht die Liste,
nicht diesen Wert.

**Ein Folgeproblem, das der Fix selbst erzeugt hat.** Die Liste wird
jetzt mitten im Spielen neu aufgebaut, und `set_characters` beginnt mit
`self.clear()` — der gerade beobachtete Charakter wäre bei jedem
Levelaufstieg plötzlich abgewählt gewesen. Die Auswahl überlebt den
Neuaufbau jetzt, gemerkt wird dabei der **Name**, nicht die
Zeilennummer: Die Liste ist nach Level sortiert, ein Aufstieg kann den
Charakter also nach oben schieben, und an der alten Zeilennummer säße
danach ein anderer. Genau diese Verwechslung gab es hier schon einmal,
beim Umsortieren der Favoritenliste per Drag&Drop (2026-08-16, Befund 2).
Dass die Wiederherstellung keinen Abruf auslöst, hängt daran, dass
`setCurrentItem` kein `itemClicked` emittiert — mit einem Test
festgenagelt, damit es nicht später jemand auf `itemSelectionChanged`
umstellt.

**Wie vermeiden:** Wenn dieselbe Größe aus zwei Quellen kommen kann,
gehört die Frage dazu, wie oft jede davon tatsächlich läuft — nicht nur,
ob sie korrekt ist. Hier waren beide Pfade fehlerfrei; falsch war das
Verhältnis 4 zu 1301. Und ein neu eingeführtes Signal ist erst fertig
verdrahtet, wenn geprüft ist, **welche** Anzeigen von seinem Inhalt leben,
nicht nur die eine, für die es gebaut wurde.

## 74. `palette(mid)` als Textfarbe: 1,13:1 — gedämpft heißt nicht unsichtbar

**Problem:** Die Detailzeile im neuen Ablauf-Popup (§4.47) — der rohe
Grund, z. B. "HTTP 401: token rejected" — sollte sich als Nebeninfo vom
Haupttext abheben. Naheliegender Weg im Stylesheet:

```python
detail.setStyleSheet("color: palette(mid);")
```

Im nativen Probelauf war die Zeile praktisch nicht zu sehen.

**Nachgemessen** (WCAG-Kontrast, weil es um Text auf Grund geht — für
zwei Flächen nebeneinander wäre ΔE das richtige Maß, siehe die
Gem-Balken-Entscheidung vom 2026-08-16):

| Rolle | Farbe | gegen `window` #1e1e1e |
|---|---|---|
| `text` / `windowText` | #ffffff | 16,67:1 |
| **`mid`** | **#282828** | **1,13:1** |
| `dark` | #1e1e1e | 1,00:1 |
| `midlight` | #5a5a5a | 2,42:1 |
| `light` | #787878 | 3,78:1 |

**Ursache:** Die grauen Palettenrollen sind für **3D-Rahmenschattierung**
gedacht, nicht für Text. `mid` liegt bauartbedingt nahe am Hintergrund —
in einem dunklen Design fällt es damit praktisch mit ihm zusammen.
Bemerkenswert: KEINE der grauen Rollen schafft die 4,5:1 für normalen
Text, `light` als hellste kommt auf 3,78:1.

**Warum kein fest eingetipptes Grau:** Das wäre der zweite Fehler in
Folge. Ein Wert, der auf #1e1e1e gut aussieht, ist im hellen
Systemdesign ein Fleck — dieselbe Lehre wie beim Hintergrund der
Gem-Balken (§4.42), wo das dunkle Aussehen von Windows kommt und nicht
von einer eigenen Palette.

**Lösung:** `login_prompts.muted_colour(palette)` mischt die Textfarbe zu
65 % in Richtung Hintergrund. Das dreht sich in einem hellen Design von
selbst um (dort wandert Schwarz Richtung Weiß) und ist damit
theme-sicher:

| Design | Ergebnis | Kontrast |
|---|---|---|
| dunkel (#ffffff auf #1e1e1e) | #b0b0b0 | **7,69:1** |
| hell (#000000 auf #ffffff) | #595959 | **7,00:1** |

Der Faktor 0,65 ist keine geschmackliche Zahl, sondern die, die in
BEIDEN Richtungen über 4,5:1 bleibt — mit einem Test festgehalten, der
genau das nachrechnet, statt eine Farbe zu vergleichen.

**Zwei Tests, nicht einer.** "Lesbar" allein reicht als Bedingung nicht:
Der einfachste Weg, sie zu erfüllen, wäre die normale Textfarbe — und
damit wäre die Dämpfung weg. Der zweite Test hält deshalb fest, dass die
Zeile schwächer ist als der Haupttext. Erst beide zusammen beschreiben,
was gewollt ist.

**Wie vermeiden:** Eine Palettenrolle zu benutzen ist noch keine
Theme-Sicherheit — sie muss auch für den Zweck gedacht sein. Und der
Befund wäre in der Testsuite nie aufgefallen: `QT_QPA_PLATFORM=offscreen`
hat eine HELLE Palette, dort ergibt `mid` einen sichtbaren Grauton.
Dritter Fall derselben Ursache nach der doppelt breiten Ersatzschrift
(#55) und der Zeilenhöhe (#71) — die Testumgebung sieht anders aus als
der Betrieb, und sie sieht freundlicher aus. Farbe und Größe gehören in
einen nativen Probelauf.

## 75. Ein Fach, das es nicht gibt, war für immer der nächste Kandidat

**Ausgangslage (Peter, 2026-08-24, während er die neue Fassung testete):**
"Aktuell kommen Errors." Im Log stand seit 00:23 alle paar Sekunden
derselbe Traceback:

```
HTTP 404 for /stash/Allflame/aa4e0f1249/f8241fb933: {"stash":null}
```

Es ist das Unterfach „1" im Map-Stash „M". GGG führt es in der
Fächerliste, beantwortet den Abruf aber mit 404 und einem leeren Stash —
Map-Stash-Unterfächer entstehen serverseitig offenbar erst, wenn eine
Karte darin liegt. Die Antwort ist also gültig, kein Fehler.

**Der Schaden war nicht der 404, sondern dass er sich nie erledigte.**
`_pick_auto_refresh_candidate()` behandelt ein nie geladenes Fach als
unendlich alt, damit sich eine frische Truhe von selbst füllt. Genau
diese Regel wird hier zur Falle: Der Abruf scheitert → es wird kein
Ladezeitpunkt geschrieben → beim nächsten Takt ist dasselbe Fach wieder
das älteste. Der Rundlauf hing fest und kam an kein anderes Fach mehr
heran.

In fünf Minuten von Peters Log: **neun Abrufe auf das tote Fach, kein
einziger auf ein anderes Fach derselben Liga.** Der Sweep stand, während
das Fenster den Eindruck machte, er liefe.

**Was der Umbau vom 21.08. damit zu tun hat (und was nicht.)** Die
Auswahl ist unverändert, den 404 gibt es in Peters Logs schon seit dem
17.08. Verändert hat sich der Takt: Vorher lief der Sweep alle 40
Sekunden, seit dem Umbau in jedem zweiten Takt der gerechneten Kadenz.
Aus einem gelegentlichen Ärgernis wurde damit ein Dauerlauf. Die
Fehlerursache ist älter als der Umbau — die Sichtbarkeit nicht.

**Der Fix**: Ein 404 auf einen Fach-Abruf ist kein `job_error` mehr,
sondern ein eigenes Signal (`ApiWorker.stash_missing`) mit Liga und
Kennung. `MainWindow._on_stash_missing()` merkt sich das Fach je Liga,
und beide Rundläufe überspringen es. Ein geglückter Abruf hebt den Merker
wieder auf — legt der Nutzer eine Karte hinein, gehört das Fach zurück in
den Rundlauf. Der Merker ist sitzungslokal und steht bewusst nicht im
Cache: Ob es das Fach gibt, entscheidet GGG, nicht unser letzter
Programmlauf.

**Zwei Fallen dabei, die der Fix selbst aufgestellt hätte:**

- **Nicht zusätzlich `job_error` emittieren.** Beide Empfänger geben die
  Kette des taktenden Modus frei (`_note_refresh_mode_job_done`), und
  zweimal freigeben addiert zweimal das Intervall — ein verschluckter
  Takt. Die Statusmeldung für einen bewusst angeklickten Fach reist
  deshalb im selben Signal mit, leer bei einem stillen Abruf.
- **Die Freigabe der Kette nicht vergessen.** Der neue Weg umgeht
  `_on_error`, wo sie bisher stand. Ohne sie stünde der taktende Modus
  für den Rest der Sitzung — derselbe Fehler wie beim Nur-Lese-Fenster
  in #72.

**Lehre, allgemeiner:** Eine Auswahlregel, die „noch nie passiert" als
höchste Priorität behandelt, braucht eine Antwort auf „was, wenn es nie
passieren KANN". Sonst wählt sie den einen Fall, der nicht funktioniert,
gegen alle anderen, die es täten.

Getestet: `tests/test_api_worker.py` (404 auf einen Fach-Abruf meldet
`stash_missing` statt `job_error`, mit Text nur beim bewussten Klick;
Gegenprobe: ein 404 anderswo bleibt ein Fehler mit Traceback),
`tests/test_main_window_helpers.py` (das tote Fach fällt aus dem
Rundlauf und der läuft weiter, der Merker gilt nur in seiner Liga, ein
geglückter Abruf hebt ihn auf, die Kette wird freigegeben).


## 76. `QPalette.Window` sagt #1e1e1e, gemalt wird #2d2d2d

**Ausgangslage:** Für die Balkenspalte vor den Mod-Zeilen (§4.52.2)
mussten zwei Farben gegen den Hintergrund des Detail-Panels gerechnet
werden — die Spur des Balkens soll sichtbar, aber leise sein. Die Farbe
des Grundes kam aus der Palette:

```python
QFrame().palette().color(QPalette.ColorRole.Window)   # -> #1e1e1e
```

Damit gerechnet ergab `#3a3a3a` eine Spur mit CIEDE2000 8,9 gegen den
Grund — leise, aber da.

**Im echten Panel war sie unsichtbar.** Ein gegriffenes Bild des Widgets
zeigte, warum:

```python
QColor(ItemDetail().grab().toImage().pixel(150, 60)).name()   # -> #2d2d2d
```

Der Rahmen (`QFrame.Shape.StyledPanel`) malt nicht die Farbe, die die
Palette für die Rolle `Window` nennt. Gegen den echten Grund hatte die
Spur nur noch ΔE 4,2 — rechnerisch ein Sechstel dessen, was gewollt war,
und praktisch nichts.

**Der Fix**: Gegen `#2d2d2d` gerechnet, Spur auf `#4a4a4a` (ΔE 9,5,
Kontrast 1,55). Die Konstante `mod_bar.PANEL_BG` trägt die gemessene
Farbe und sagt im Kommentar, dass sie gemessen und nicht der Palette
entnommen ist.

**Lehre:** Eine Palette ist eine Absichtserklärung, kein Protokoll. Was
ein Widget wirklich malt, weiß man erst, wenn man es greift und ein Pixel
liest — und für Farbrechnungen ist genau das der Bezugswert. Das ist
dieselbe Regel wie in #55 und #71, nur für Farbe statt für Größe: nicht
die Umgebung fragen, sondern das Ergebnis messen.

## 77. Der Balken stand eine Zeile zu hoch — Qt schneidet Leerraum am Blockanfang weg

**Ausgangslage:** Die Balkenspalte (§4.52.2) ist ein gefärbtes `<span>`,
das nur aus geschützten Leerzeichen besteht, der Mod-Zeile
vorangestellt. Im gegriffenen Bild des echten Panels stand bei der
**ersten Mod-Zeile jedes Blocks** der Balken eine Zeile zu hoch — über
der Trennlinie —, und der Text daneben war überhaupt nicht eingerückt.
Bei allen folgenden Zeilen stimmte es.

Der Unterschied zwischen "erste Zeile" und "folgende": Die erste steht
nach einem `<hr>`, also am Anfang eines neuen Blocks; die folgenden nach
einem `<br>`, also mitten im Block. **Qt schneidet führenden Leerraum am
Blockanfang weg**, und ein Span aus lauter U+00A0 ist für diese Regel
genau das. Die Färbung landete dadurch im Block davor.

Gemessen wurde es nicht am Bild, sondern am geparsten Dokument — dort
steht es unmissverständlich:

```
--- Block 0: 'iLvl 60'
     Fragment 'iLvl 60'   bg=NoBrush
--- Block 2: '​ …30% increased Global Critical Strike Chance'
     Fragment '   …'   bg=SolidPattern #6fae5c
```

**Was nicht geholfen hat:** `&nbsp;`-Entities statt roher Zeichen (bei
einer ungefärbten Lücke half es, beim gefärbten Span nicht), `<hr/>`
statt `<hr>`, die Zeile in ein zusätzliches `<span>` wickeln.

**Der Fix**: Ein Zeichen ohne Breite vor der Spalte
(`mod_bar.BLOCK_START = "​"`). Damit steht der Leerraum nicht mehr
am Blockanfang, sondern in der Mitte, und Qt lässt ihn stehen. Gemessen
von 8 bis 14 pt: Breite 0,00 px in jeder Größe, die Ausrichtung ändert
sich also nicht.

**Lehre, doppelt:**

- Rich-Text-Layout hat Regeln, die man nicht sieht, solange man Höhen
  zählt. Die Höhe war in beiden Fassungen identisch (drei Zeilen), nur
  der Inhalt saß woanders — eine Prüfung auf `heightForWidth` hätte den
  Fehler nie gefunden.
- Für so etwas ist das geparste `QTextDocument` der bessere Prüfstand als
  ein Bild: Es beantwortet "in welchem Block liegt die Färbung" ohne
  Schrift, ohne Palette und damit auch offscreen im Test.

Getestet: `tests/test_mod_bar.py` (der Balken liegt im Block seiner
Mod-Zeile und nicht im davor; Gegenprobe: ohne das Zeichen fällt der
Test).


## 78. `QComboBox.findData()` fand ein Tupel nicht, das nachweislich dort stand

**Ausgangslage:** Für den Raritäts-Filter im Mod-Album (§4.52.3) trug
jeder Eintrag der Combo-Box ein Tupel von `frameType`-Werten als
`itemData`, z. B. `(0, 1, 2)` für "Normal / Magic / Rare". Ein Test rief
anschließend `combo.findData((0, 1, 2))` auf, um genau diesen Eintrag
wiederzufinden — und bekam `-1`.

Nachgemessen an genau dieser Combo-Box:

```python
for i in range(combo.count()):
    print(i, combo.itemText(i), combo.itemData(i))
# 0 All rarities None
# 1 Normal / Magic / Rare (0, 1, 2)
print(combo.findData((0, 1, 2)))
# -1
```

Der Eintrag steht nachweislich drin, `itemData(1)` liefert ihn korrekt
als Python-Tupel zurück — nur `findData()` mit demselben Wert findet ihn
nicht. Ein isolierter Nachbau mit zwei Zeilen (leere Combo-Box, zwei
`addItem`-Aufrufe, sofort `findData`) fand denselben Wert dagegen
anstandslos. Der Unterschied zwischen beiden Fällen ließ sich nicht
weiter eingrenzen — vermutlich ein Artefakt der QVariant-Umwandlung
zusammengesetzter Python-Objekte, aber das ist eine Vermutung, keine
Messung.

**Der Fix**: Nicht das Tupel selbst als `itemData` tragen, sondern einen
eindeutigen STRING-Schlüssel (den Anzeigenamen), und das Tupel separat in
einem Python-`dict` nachschlagen — dieselbe Lösung, die der Art-Filter
(Kind-Combo) schon vorher benutzte, ohne dass dort je ein Problem
auffiel. Strings und einfache Skalare (`int`, `bool`, `""`) hat
`findData()` in dieser Codebasis nie enttäuscht; erst ein zusammengesetztes
Objekt wie ein Tupel wurde zur Falle.

**Lehre:** `QComboBox`-Daten, die später über `findData()` wiedergefunden
werden müssen, tragen einen einfachen Skalar — nie ein zusammengesetztes
Python-Objekt, selbst wenn `itemData()` es korrekt zurückgibt. Ein
zusammengesetzter Wert gehört in eine separate Lookup-Tabelle, nicht in
die Combo-Box selbst.

Getestet: `tests/test_mod_album.py` (jeder Raritäts-Filter wird über
seinen String-Namen gefunden, nicht über sein Tupel).


## 79. Eine Tier-Leiter, die je nach Prozessstart anders aussah — und acht von neun Sprossen verlor

**Ausgangslage:** `services/mod_knowledge.py` (§4.53) übersetzt RePoEs
Mod-Definitionen in Tier-Leitern. Ob ein Mod auf einer Item-Basis
erscheinen kann, entscheidet dort `spawn_weights` — eine Liste aus
`{tag, weight}`-Paaren. Die erste Fassung las sie als Nachschlagetabelle:

```python
gewichte = {w["tag"]: w["weight"] for w in spawn_weights}
for tag in tags:                      # tags ist ein frozenset
    if tag in gewichte:
        return gewichte[tag] > 0
return gewichte.get("default", 0) > 0
```

Das sieht wie dieselbe Frage aus, ist aber eine andere: **Die
Reihenfolge der LISTE entscheidet, nicht die der Tags.** Das Spiel geht
`spawn_weights` von oben nach unten durch und nimmt den ersten Eintrag,
dessen Tag die Basis trägt; `default` steht deshalb am Ende und fängt
alles Übrige.

Bei `Dexterity1` — `[{amulet: 1000}, {default: 0}]` — und einem Amulett
mit den Tags `{amulet, default}` hängt das Ergebnis daran, welchen Tag
die Schleife zuerst zieht. Und weil `tags` ein `frozenset` ist, ist
diese Reihenfolge zwischen zwei PROZESSEN verschieden (Pythons
String-Hash-Randomisierung). Derselbe Cache, dasselbe Programm, zwei
Starts:

```
Lauf A:  '# to Dexterity' / Amulet ->  1 Sprosse
Lauf B:  '# to Dexterity' / Amulet -> 10 Sprossen
```

**Warum kein Test das fand:** Die Testfixture gab jeder Basis genau
EINEN Tag. Bei einem einzigen Tag sind beide Lesarten identisch — die
Fixture konnte den Unterschied gar nicht ausdrücken.

**Gefunden wurde es an Peters Screenshot.** Er hatte für Intelligenz auf
Amuletten bei CraftOfExile nachgesehen: neun Tiers. Unsere Leiter hatte
eine einzige Sprosse, und die stammte nicht einmal von einem Amulett.

**Zwei weitere Fehler in derselben Übersetzung, beide erst durch die
Messung sichtbar:**

*Die Tag-Vereinigung einer Kategorie ist eine Basis, die es nicht gibt.*
Unsere `item_category()` ist gröber als RePoEs Tags ("Boots" gegen
"dex_boots"), also lag es nahe, je Kategorie alle Tags zu vereinigen.
Ein Schild vereinigt dadurch `int_armour`, `str_armour`, `dex_armour` —
und die lokalen Verteidigungs-Mods schließen genau die fremden
Rüstungstypen mit Gewicht 0 aus, VOR ihrem eigenen Tag. Gegen dieses
Phantom geprüft greift der Ausschluss, der Mod verschwindet. An echten
Daten: 781 (Mod, Kategorie)-Paare, ausnahmslos in dieser Richtung.

*Die Domain bestimmt die Kategorie, nicht das Gewicht.*
`IntelligenceJewel` trägt `[{not_int: 300}, {default: 500}]`. Ein
Amulett hat keinen dieser Tags, also greift `default` mit 500 — der
Jewel-Mod war für JEDE Kategorie zugelassen und schob sich als
zusätzliche Sprosse vor die echten. Genau eine Sprosse zu viel
gegenüber Peters Screenshot.

**Der Fix**: Die Liste in ihrer Reihenfolge lesen; je BASIS prüfen und
über die Basen einer Kategorie oderverknüpfen; die Domain auf die
erlaubten Kategorien abbilden (`misc`/`abyss_jewel` nur Jewels, `item`
alles außer Jewels). Danach reproduziert das Modul Peters neun Sprossen
exakt, samt Freischalt-Leveln (1/11/22/33/44/55/66/74/82). Die
Trefferquote gegen seinen Bestand stieg von 68,0 % auf 81,0 % der
Sichtungen — und der Anteil der "Leitern" mit mehr als einer Sprosse
von 3,3 % auf 74,4 %: Vorher waren die meisten gar keine Leitern.

**Lehre:** Eine Liste aus `{schlüssel, wert}`-Paaren in ein `dict`
umzuschreiben wirft die Reihenfolge weg — und wenn die fremde Seite
diese Reihenfolge als Regel benutzt, ist die Umschreibung nicht eine
Optimierung, sondern ein anderer Algorithmus. Bei einer Menge als
Iterationsquelle kommt hinzu, dass der Fehler nicht einmal stabil ist.
Und: Eine Fixture, in der jedes Objekt genau ein Merkmal trägt, kann
Reihenfolge-Fehler grundsätzlich nicht fangen.

Getestet: `tests/test_mod_knowledge.py` — die Fixture bildet jetzt die
echten Muster nach (eine Basis mit zwei Tags, zwei Basen derselben
Kategorie mit Ausschluss-vor-Erlaubnis, ein Jewel-Mod mit positivem
`default`), alle drei Fehler haben einen eigenen Test mit gefahrener
Gegenprobe. Die Gegenprobe zur je-Basis-Prüfung überlebte zunächst,
weil der erste Test das Muster zu harmlos nachbaute — erst die Messung
an echten Daten lieferte das Muster, mit dem sie reißt.

## 80. Der Steckbrief zeigte still die letzte Liga statt der gewählten — eine Schleife überschattete den neuen Parameter

**Symptom:** Beim Anschluss des Album-Liga-Filters an die
Steckbrief-Leitern (§ARCHITEKTUR 4.53.3) zeigte `format_record_detail`
OHNE Liga-Filter plötzlich "1 of 3 tiers collected" statt "3 of 3" —
aber nur, wenn der Eintrag Belege aus mehr als einer Liga trug. Isoliert
nachgestellt war dieselbe Funktion korrekt.

**Ursache:** Die Funktion iterierte ihre Wertspannen schon immer mit
`for league in record.leagues:`. Der neue Parameter hieß ebenfalls
`league` — nach der Schleife stand darin nicht mehr die Auswahl des
Aufrufers, sondern die LETZTE Liga der Spannen-Liste, und genau die
ging an `format_bands` weiter. Kein Fehler, keine Warnung; Python
überschreibt Funktionsparameter durch Schleifenvariablen kommentarlos.

**Lösung:** Schleifenvariable in `liga` umbenannt, mit Kommentar an Ort
und Stelle. Der Test `test_the_detail_ladder_follows_the_league` prüft
seither beide Richtungen (mit und ohne Liga) und riss in der Gegenprobe,
als die Schatten-Variable probeweise wieder eingebaut wurde.

**Lehre:** Bekommt eine bestehende Funktion einen neuen Parameter,
zuerst nach gleichnamigen lokalen Namen (insbesondere
Schleifenvariablen) suchen — die Kollision ist in Python stumm und
zeigt sich nur an Daten, die zufällig mehr als einen Durchlauf haben.

## 81. "T2 71× gesehen" — die Sammlung zählte Abrufe, nicht Items

**Symptom:** Im Mod-Album einer frisch gestarteten Liga stand für EIN
Paar Boots "T2 · 71×", und dieselbe 71 tauchte bei Body Armour, Helm
und Gürtel auf. Peter: "Hier stimmt doch wieder etwas nicht."

**Ursache:** `_on_character_items` und `_on_stash_items` reichten bei
jedem Abruf alle Items erneut an `ModCollection.observe_items`. Der
Charakter wird beim Auto-Refresh alle ~56 s abgeholt — 81 Abrufe seit
dem Tier-Neuaufbau, die vier gleichen Zahlen waren die angelegte
Ausrüstung. Seit dem Bau der Sammlung (24.08.) waren damit ALLE
Sichtungszahlen Bestand × Abrufe; die Schwelle "mindestens fünf
Sichtungen für einen Balken" nahm ein einzelnes Item nach fünf
Refreshes. Vier Tage lang unbemerkt, weil die Zahlen im großen
Altbestand plausibel aussahen — erst die Liga-Sicht war klein genug.

**Lösung:** `mod_collection.fresh_items()` vor jedem `observe_items`:
Verglichen wird gegen den vorigen Stand desselben Fachs/Charakters,
Fingerabdruck = Item-ID + alle Mod-Zeilen. Dazu Aufbau 7 der Datei:
Alte Zählstände werden nicht übernommen, sondern aus dem Cache neu
gezählt (jedes Item einmal), die alte Datei bleibt als
`mod-collection-X.pre-v7.json` liegen. ARCHITEKTUR §4.52.7.

**Lehre:** Ein Zähler, der bei jedem Ereignis hochgeht, misst das
Ereignis — nicht das, was man meint. "Gesehen" muss definiert sein
(Item oder Abruf?), BEVOR die erste Zahl in eine Datei geht; hinterher
lässt sich die Vervielfachung nicht mehr herausrechnen, nur neu zählen.

## 82. "Seit 7 Tagen nicht aktualisiert" — der Unique-Eltern-Tab fiel nach der Kinder-Entdeckung aus jedem Sweep

**Symptom:** Im Stash-Baum stand am Unique-Tab "⟳ 7d ago", obwohl der
Auto-Modus lief. Peter: "der 'Unique'-Folder im Auto-Modus seit 7 Tagen
nicht mehr aktualisiert."

**Ursache:** Spezial-Tabs (UniqueStash/MapStash) liefern beim Abruf
keine Items, sondern ihre Unter-Fächer. Sobald die bekannt sind, nimmt
`_flatten_stashes` nur noch die KINDER als ladbare Einheiten auf — mit
Absicht, dort liegen die Items. Der Eltern-Tab stand damit in keiner
Kandidatenauswahl mehr: Sein Zeitstempel (und die Alters-Anzeige im
Baum) fror auf dem letzten Klick/Load-All ein, und — der eigentliche
Schaden — ein NEU entstandenes Unter-Fach (die erste Unique einer
Kategorie legt eines an) hätte der Sweep nie entdeckt; ebenso wenig,
dass ein geleertes wieder verschwindet. Die Kinder selbst waren dabei
topaktuell: Die Daten stimmten, nur die Tür zu neuen Kategorien war zu.

**Lösung:** Eigener Vorrang-Takt `_pick_due_special_parent()` in beiden
Sweep-Treibern vor der normalen Kandidatenwahl: Spezial-Eltern mit
bekannten Kindern werden wieder abgerufen, sobald ihr letzter Abruf
älter als `SPECIAL_PARENT_REFRESH_AGE` (10 min) ist. Die Antwort ist
winzig (nur die Kinderliste) und läuft über den bestehenden
`_on_stash_children`-Pfad — Zeitstempel, Taufe-Übernahme und
Neu-Abflachung inklusive. ARCHITEKTUR §4.8.

**Lehre:** Wer einen Knoten aus der Lade-Rotation nimmt, muss sagen,
wer ihn stattdessen lädt. "Die Kinder decken den Eltern ab" gilt nur
für die Items — die Mitglieder-LISTE kennt allein der Eltern-Abruf.

## 83. Vier Tode, drei sichtbar, falsch verteilt — XP-Deltas sind Nettowerte

**Symptom:** Peters XP-Graph zeigte an einem Abend mit vier Toden
(Client.txt: 19:25, 19:39, 19:56, 20:48) nur drei rote Balken — und die
erste Analyse aus den Zahlen machte daraus "zwei Tode in 28 Sekunden um
19:25". Beides falsch.

**Ursache:** Jeder Messpunkt des XP-Verlaufs ist das NETTO eines
Fensters zwischen zwei Veröffentlichungen. Der Tod um 19:39 fiel in ein
11,5-Minuten-Fenster mit gutem Fang: netto +1,9 Mio., der Balken war
GRÜN, der Tod unsichtbar. Umgekehrt las sich das saubere −4,55 Mio.
eines kurzen Fensters wie eine doppelte Strafe von 2×2,27 Mio. — dabei
war es EIN Tod, und die Strafe beträgt ~4,5 Mio. Aus Nettowerten lassen
sich Ereignisse grundsätzlich nicht rekonstruieren; jede Deutung, die
das versucht, hat mehrere gleich plausible Lesarten.

**Lösung:** Tode aus der Client.txt zählen (`<Name> has been slain.`,
mit Zeitstempel und Name in der Zeile): `deaths_since()` liest beim
Start die letzten 24 h nach, das `death_seen`-Signal meldet neue live.
Anzeige als "☠ N deaths (24 h)" im Leveling-Feld — rollierendes Fenster
statt Kalendertag, wer über Mitternacht spielt, will keinen Reset
mittendrin — plus rote Zeitmarken im Graphen, gerade auf grünen Balken.
ARCHITEKTUR §4.40.2.

**Lehre:** Ein Integral verrät nicht, was unterwegs passiert ist. Wer
Ereignisse zählen will, braucht die Ereignis-Quelle — nicht die
Summenkurve, durch die sie hindurchgelaufen sind.

## 84. Die XP/h-Rate lag in 13 von 110 Fällen daneben — Zähler und Nenner meinten verschiedene Zeiträume

**Symptom:** Peter, 2026-09-22, mit einem Screenshot: "Schau dir doch
nochmal die XP Berechnung an und vergleiche das mit den Infos aus der
client.txt." Der Abgleich (Tool-Log gegen Client.txt, 110
Veröffentlichungen aus zehn Tagen) traf im Median genau — und wich in
13 Fällen deutlich ab, bis zum Faktor 10 nach unten und Faktor 2 nach
oben.

**Ursache:** Der Zähler war der Zuwachs seit der vorigen
Veröffentlichung, der Nenner die Verweildauer in EINER Zone. Zwei
Zeiträume, die meistens, aber eben nicht immer dasselbe meinen:

- Kam die Veröffentlichung beim Händler statt bei einem Zonenwechsel,
  gab es keinen Zonenbezug, und die Rechnung nahm das volle Intervall —
  inklusive der Minuten im Hideout. 12.09., 16:58: 2,4 Mio./h angezeigt
  für 626 s echte Spielzeit, richtig wären 23,9 gewesen.
- Lagen mehrere Maps zwischen zwei Veröffentlichungen, bekam die zuletzt
  verlassene den Zuwachs aller. 13.09., 20:32: 63,6 statt 31,5 Mio./h.

**Lösung:** Beide Enden auf dasselbe Fenster legen. Der Nenner ist jetzt
die Summe der Zeit in Kampfzonen zwischen den beiden Veröffentlichungen,
die Aufenthalte am Fensterrand zugeschnitten
(`MainWindow._active_seconds`). Ruhezonen erkennt die Gebiets-Kennung
aus der Client.txt (`zone_watcher.is_rest_area`), nicht der lokalisierte
Name. Ohne Kennungen im Spiel-Log bleibt es bei der alten Regel — sie
ist dort das kleinere Übel. ARCHITEKTUR §4.34.

**Lehre:** Eine Rate ist eine Aussage über einen Zeitraum, nicht über
eine Zone. Stammen Zähler und Nenner aus verschiedenen Quellen, gehört
geprüft, ob sie denselben Zeitraum meinen — und zwar an echten Daten,
nicht im Kopf: Die zwei Muster steckten hier in 12 % der Messungen und
fielen im Alltag nie auf, weil die Zahl plausibel aussah.

## 85. Die Mods-Spalte zeigte nur explicitMods — bei jedem vierten Item fehlte die wichtigste Zeile

**Symptom (Peter, 2026-09-23):** "Mir ist gerade aufgefallen, dass in
der Item-Liste die Implicits der Items fehlen."

**Befund an echten Daten:** `ItemTableModel._precompute` baute die Zelle
aus `" · ".join(item.explicit_mods)`, der Tooltip aus
`"\n".join(item.explicit_mods)`. In Peters Bestand (59.499 Items)
tragen 14.004 Items einen impliziten Mod, 2.278 eine Verzauberung und
2.131 einen `utilityMods`-Eintrag. Flaschen traf es doppelt: Ihre
gesamte Wirkung steht in `utilityMods`, ihre Mods-Spalte blieb also
LEER. Nach dem Umbau zeigen 17.647 Zellen mehr, 3.298 davon hatten
vorher gar keinen Inhalt.

**Was den Fehler so zäh machte:** Die Suche kannte die Implicits längst
— `_build_haystack` nahm sie mit, samt Test
(`test_filter_matches_implicit_mods`, "Implicits fehlten bisher im
Suchindex"). Dieselbe Lücke war für die Suche schon einmal geschlossen
worden, ohne dass die Anzeige nachzog. Ein Treffer ohne sichtbaren Grund
sieht nicht nach einem Fehler aus, sondern nach einem seltsamen Item.
Und `models.py` warnt bei `EXTRA_MOD_FIELDS` wörtlich: "Genau EINE davon
zu vergessen ist der Fehler, den es zu verhindern gilt — beide taten es
zunächst." Gemeint waren Detail-Panel und Textexport; die Item-Tabelle
war die dritte Stelle, die genau das tat, und niemand hatte sie beim
Schreiben dieser Warnung mitgezählt.

**Fix:** `models.mod_blocks()` ist jetzt die eine Stelle, an der die
Reihenfolge steht (Verzauberung, implizit, explizit + Rest, als
`(Feld, Zeile)`-Paare). Tabelle, Tooltip, Suchindex und Detail-Panel
holen sie von dort. ARCHITEKTUR §4.55.

**Lehre:** Wird eine Lücke an EINER Stelle geschlossen, gehört die
Gegenfrage dazu, wer dieselben Daten sonst noch anfasst. Hier hätte der
Suchindex-Fix die Anzeige mitnehmen müssen — und ein "die Suche findet
etwas, das die Zeile nicht zeigt" ist ein Widerspruch, den man messen
kann, statt auf ihn zu warten.

## 86. Elf Tage Messdaten, drei brauchbare Punkte — der Mitschrift fehlte die eine Spalte, um die sie gebaut wurde

**Anlass:** Peter fragte nach dem Monsterlevel der aktuellen Zone. Der
steht in der Client.txt und war schnell da. Interessant wird er aber
erst zusammen mit der Erfahrungs-Strafe — und deren Formel stammt aus
der Community, nicht aus eigenen Messungen. Also: nachrechnen.

**Die Methode stand längst bereit** (`poe-verhalten.md` §4): Gems
bekommen 10 % der Monster-Erfahrung OHNE Strafe, der Charakter bekommt
sie MIT. Das Verhältnis der beiden Zuwächse IST die Strafe. Die
Gem-Mitschrift (`services/gem_xp_log.py`) läuft seit August mit, 29 MB,
163 Gem-Zeitreihen. Der Zonenlevel kam jetzt dazu. Alles da.

**Ergebnis: drei verwertbare Vergleichspunkte über elf Tage** — und die
streuten von 25 % bis 221 %, wo die Formel für alle drei "keine Strafe"
sagte. 221 % ist nicht einmal physikalisch möglich.

**Ursache:** Die Mitschrift schreibt alles über die Gems und nichts über
den Charakter, dem sie gehören. Die Charakter-Erfahrung stand nur im
Programmlog (`poe-view2.log`, als Zuwachs je Veröffentlichung). Beide
mussten also über Zeitstempel zweier getrennter Dateien zusammengeführt
werden — und deren Schnappschüsse lagen nur bei **19 von 122**
Veröffentlichungen nah genug beieinander. Was übrig blieb, war ein
Abgleich von Größen, die verschiedene Zeitfenster meinten: derselbe
Fehler wie bei der XP-Rate in #84, nur diesmal zwischen zwei Dateien
statt zwischen Zähler und Nenner.

**Fix:** `gem_xp_log` führt seit 2026-09-26 die Spalten
`character_level` und `character_experience` mit. Damit trägt jede
einzelne Zeile beide Hälften der Rechnung, und jede Veröffentlichung
liefert einen Vergleichspunkt statt jede sechste.

**Lehre:** Eine Mitschrift, die für eine bestimmte Frage angelegt wird,
muss alle Größen dieser Frage enthalten — auch die, die zum Zeitpunkt
des Schreibens anderswo schon dastehen. "Steht ja im Programmlog" heißt
in der Auswertung: über Zeitstempel zusammenfügen, mit Toleranzen,
Zeitzonen und Verlusten. Der Wert kostet beim Schreiben eine Spalte und
beim Auswerten sonst die halbe Messung. Bis genug Daten zusammenkommen,
bleibt die Formel in `poe-verhalten.md` unter *Unconfirmed* und die
Anzeige nennt sie Schätzung — was eine ungeprüfte Zahl ist, soll auch so
dastehen.

## 87. "70–77" war keine Spanne, sondern zwei Seasons — und ein Test ging dabei ins echte Netz

**Anlass (Peter, 2026-09-26):** "bei den Maps musst du bedenken, dass
die Zonen hier auch von der aktuellen Season abhängen. Die
Map-Zuordnung ändert sich hier mit jeder Season."

**Befund an seinen Daten:** Die frisch gebaute Zonen-Tabelle zeigte für
Atoll "70–77", für Chateau "68–76". Beides sah nach einer Karte aus, die
in verschiedenen Tiers vorkommt — tatsächlich war es der Atlas-Umbau am
Season-Wechsel. Über den Wechsel zur Allflame-Season am 24.07. hinweg
trugen **44 von 233** Gebieten danach einen anderen Level. Innerhalb
einer Season sind es bei den Karten **3 von 94** (und die drei liegen
einen Level auseinander). Die Tabelle zeigte also eine Zahl, die es nie
gegeben hat, in einer Form, die wie eine Eigenschaft der Karte aussah.

**Fix:** ``services/season_log.py`` führt die Seasons mit ihren
Startzeiten (aus ``/account/leagues``, Kategorie + ``startAt``), der
Zonen-Katalog sammelt die Level je Season, die Tabelle beginnt bei der
laufenden. ARCHITEKTUR §4.56.3.

**Zwei Sackgassen, beide gemessen statt geraten:**

- **Die Vergangenheit lässt sich nicht aus der API holen.** Beendete
  Ligen verschwinden aus der Antwort, ``endAt`` ist überall ``null``.
  Die Historie kann nur vorwärts wachsen.
- **Und nicht über die eigenen Charaktere.** Naheliegend, weil jeder
  Charakter eine Liga trägt. Von 226 Toden in Peters Log entfallen alle
  170 vor dem Wechsel auf Charaktere, die HEUTE in "SSF Ruthless"
  stehen: Nach Season-Ende wandern sie in die permanente Liga. Die
  Liga-Angabe sagt, wo ein Charakter jetzt ist, nicht wo er gespielt
  wurde.

**Der Nebenbefund, der eigentlich der wichtigere ist:** Damit die
Season-Zeiten ankommen, holt der Liga-Job jetzt ``get_leagues_raw``
statt ``get_leagues``. Ein Test in ``test_api_worker.py`` mockte den
ALTEN Namen — und stellte damit beim nächsten Lauf eine **echte Anfrage
an GGG**, die mit 401 zurückkam. Aufgefallen ist es nur, weil der Test
daran scheiterte. Ein Mock, der auf einen Methodennamen zeigt, hält
einen Umbau nicht auf; er hört einfach auf zu greifen, und der Test
redet ab da mit dem Internet. Dass es hier knallte, war Glück — ein Mock
auf einer Methode, deren Ausfall der Test nicht prüft, wäre still
geblieben.

**Lehre:** Wenn ein Aufruf durch einen anderen ersetzt wird, gehört die
Frage dazu, wer ihn in den Tests ersetzt hatte. Und: Eine Spanne in
einer Anzeige ist eine Behauptung über EINEN Zeitraum. Reicht die
zugrunde liegende Messung über einen Bruch hinweg (Season, Patch,
Liga), ist die Spanne keine Spanne, sondern zwei Zustände in einer
Zelle.


## 88. Die Beute einer Map steht im Hideout — wer sie der aktuellen Zone zurechnet, misst seine Ruhezone

**Symptom (vermieden, nicht erlitten).** Für die Lukrativität je Zone
(Peter, 2026-09-27: "Einfach mal beobachten") lag die naheliegende
Verdrahtung auf der Hand: Kommen neue Items an, gehören sie der Zone,
in der der Charakter gerade steht. Das wäre in Peters Fall zu einer
Tabelle geworden, in der das **Backstreet Hideout** mit weitem Abstand
die ertragreichste Zone ist.

**Ursache.** GGG veröffentlicht das Inventar beim Zonenwechsel — und
zwar, wenn die Map VERLASSEN wird. Zum Zeitpunkt der Veröffentlichung
steht der Charakter also schon woanders. An Peters Programmlog
nachgezählt (287 Inventar-Änderungen über vier Logdateien): 66 % aller
Änderungen fallen mit einem Zonenwechsel zusammen, und von den 108
Zuwächsen unmittelbar danach landeten **95 im Hideout**, sieben in Sarn.

Der Zufall, der das sichtbar gemacht hat, war der Zonenname in der
Log-Zeile. Die Verteilung "66 % fallen mit einem Zonenwechsel zusammen"
allein hätte die Vermutung bestätigt und zur falschen Verdrahtung
geführt; erst die Frage "in WELCHE Zone denn?" drehte die Aussage um.

**Lösung.** Dieselbe Regel, die die XP-Rate schon benutzt (§_XpWatch):
Eine Veröffentlichung kurz nach einem Zonenwechsel berichtet über die
Zone, die gerade verlassen wurde. Sie nimmt die Gegenrichtung gratis
mit — wer aus dem Hideout in die Map portet und dabei einen Zuwachs
veröffentlicht, hat ihn aus der Truhe geholt, und eine Ruhezone droppt
nichts.

**Der zweite Strick daneben.** Items und Erfahrung kommen als ZWEI
Signale derselben Veröffentlichung (`character_items_loaded`, dann
`character_snapshot_loaded`). Die Mitschrift legt den Zuwachs beim
ersten bereit und schreibt ihn beim zweiten weg. Würden die beiden
`emit`-Zeilen im Worker je vertauscht, stünde in jeder Zeile die Beute
des VORIGEN Abrufs neben der Erfahrung dieses — beides plausible
Zahlen, kein Fehler, keine Ausnahme. Deshalb prüft ein eigener Test in
`test_api_worker.py` nur die Reihenfolge.

**Lehre:** Eine Verteilung sagt, WIE OFT etwas zusammenfällt, nicht WAS
zusammenfällt. Solange die Kategorie daneben nicht ausgezählt ist, ist
eine bestätigte Vermutung bloß eine unwidersprochene. Und: Wo zwei
Signale zusammen eine Aussage ergeben, ist ihre Reihenfolge Teil der
Schnittstelle und gehört getestet, nicht kommentiert.


## 89. Der Hook gegen private Namen hat über Wochen nie gegriffen — weil jeder Commit mit `cd … &&` anfing

**Symptom.** Beim Aufräumen für den nächsten Release fanden sich zwei
echte Charakternamen im Quelltext: einer in `services/league_log.py`
(noch ungepusht), einer in `services/zone_watcher.py` — dort seit
v0.13.0 und damit **öffentlich**. Genau das soll der PreToolUse-Hook
verhindern (`.claude/hooks/check_private_strings.py`), und er tut es
auch: von Hand ausgelöst blockiert er sauber.

**Ursache.** Nicht das Skript, sondern sein Filter in
`.claude/settings.json`:

```json
"if": "Bash(git commit*)"
```

Das Muster verankert am Anfang der Befehlszeile. Jeder Commit dieses
Projekts wurde aber als `cd /c/Users/peter/Projekte/PoE-VIEW2 && git
commit …` abgesetzt — die Zeile fängt mit `cd` an, der Filter greift
nicht, der Hook läuft gar nicht erst. Ein Schutz, der still nicht
stattfindet, sieht von außen genauso aus wie einer, der nichts zu
beanstanden hat.

**Lösung.** `"if": "Bash(*git commit*)"` (und dasselbe für PowerShell).
Gegengeprobt statt geglaubt: eine Wegwerfdatei mit einem privaten Muster
staged, dann `cd … && git commit --dry-run` — der Hook blockiert jetzt.

**Der zweite Strick, der dabei sichtbar wurde.** Das Skript prüfte den
gesamten `git diff --cached`, also auch ENTFERNTE Zeilen. Damit ließ
sich ausgerechnet der Commit nicht absetzen, der einen versehentlich
eingecheckten Namen wieder herausnimmt — der Hook blockierte seine
eigene Bereinigung. Seit 2026-09-27 prüft er nur noch hinzugefügte
Zeilen (`+`, ohne die Dateikopfzeile `+++`); eine entfernte Zeile mit
einem Muster ist das Gegenteil eines Lecks.

**Und ein dritter, der fast zu einem Fehlurteil geführt hätte.** Die
Gegenprobe nach dem Umbau schien zu zeigen, dass der Hook nun gar nicht
mehr zuschlägt: Wegwerfdatei anlegen, stagen und committen — alles in
EINEM Befehl —, und der Commit ging durch. Der Hook ist ein
*PreToolUse*-Hook: Er läuft, **bevor** der Befehl ausgeführt wird. Zur
Prüfzeit existierte die Datei noch gar nicht, `git diff --cached` war
leer, also gab es nichts zu beanstanden. Wer den Hook prüfen will, muss
stagen und committen in GETRENNTEN Aufrufen — sonst prüft er einen
Zustand, den es noch nicht gibt. Mit getrenntem Staging blockiert er
zuverlässig (dreimal nachgestellt).

**Lehre:** Ein Schutz, der noch nie ausgelöst hat, ist nicht erprobt,
sondern unerprobt. Zu jedem Hook gehört einmal der Nachweis, dass er im
Ernstfall wirklich zuschlägt — über denselben Weg, auf dem die echten
Befehle laufen, und mit derselben zeitlichen Abfolge. Und wenn eine
Gegenprobe behauptet, ein Schutz greife nicht, ist der nächste
Verdächtige die Gegenprobe selbst: Hier war das Skript von Anfang an in
Ordnung, von Hand aufgerufen lieferte es sauber seine Ablehnung.

---

## 90. Wer die Zonen-Tabelle mitten in einer Map öffnete, verlor deren Zeit und Tode — für immer

**Symptom.** Keins, das jemand bemerkt hätte: Einzelne Karten standen mit
zu wenig Zeit und ohne Tode im Katalog. Aufgefallen beim Umbau auf
Karten statt Eintritte (ARCHITEKTUR §4.56.7), beim Lesen von
`refresh_from_log`.

**Ursache.** Der Katalog arbeitet die Client.txt in Stücken ein: alles,
was nach dem jüngsten bekannten Aufenthalt beginnt. Dazu gehörte auch
der gerade LAUFENDE Aufenthalt — ohne Ende, also mit 0 Sekunden, und
ohne Tode, weil die erst zugeordnet werden, wenn er vorbei ist. Beim
nächsten Öffnen lag sein Beginn vor der Grenze; er wurde nie wieder
angefasst.

**Lösung.** Ein Aufenthalt kommt erst in den Katalog, wenn er beendet
ist (`s.left is not None`). Der laufende wird beim nächsten Auffrischen
nach seinem Ende vollständig gezählt.

**Lehre:** Wer inkrementell einarbeitet, muss sich fragen, ob der
letzte Datensatz schon fertig ist. Eine Grenze "alles nach dem
jüngsten" friert einen halben Datensatz ein, sobald er einmal drin ist.

---

## 91. `horizontalHeader()` an einem QTreeView — der Liga-Wechsel der Zonen-Tabelle brach wochenlang still ab

**Symptom.** Liga-Wechsel in der Zonen-Tabelle: Die Zahlen wechselten,
aber die Sortierung blieb in Katalog-Reihenfolge und der Zähler auf dem
alten Stand. Keine Fehlermeldung — in der .exe gibt es keine Konsole,
und eine Ausnahme in einem Qt-Slot beendet nur diesen Slot.

**Ursache.** Die Tabelle war am 2026-09-27 von einer Liste
(`QTableView`) auf einen Baum (`QTreeView`) umgestellt worden. Die
Methode rief weiter `self._view.horizontalHeader()` — das hat nur die
Tabelle; der Baum heißt `header()`. Das Modell war zu dem Zeitpunkt
schon umgestellt, deshalb sah es halb richtig aus. Kein Test hat die
Liga-Box je bedient.

**Lösung.** `header()`, ausgelagert in `ZoneTableDialog._resort`, das
jetzt auch das Aktualisieren benutzt. Test bedient die Box und prüft
Liga, Zähler und Vorschläge.

**Lehre:** Nach dem Tausch eines Widget-Typs jeden Aufruf auf dessen
alte API durchgehen — Python merkt es erst, wenn die Zeile läuft. Und
ein Bedienelement ohne Test ist nach einem Umbau ungeprüft, egal wie
klein die Änderung aussah.

---

## 92. Zwei Nadeln von 431 und 204 Mio. XP/h — der Beobachter kannte die Zone nicht, in der das Programm startete

**Symptom.** Peter, 2026-10-02, zu seinem Graphen: "die beiden Peaks
sind auffällig, aber ich weiß nicht, was da los war". Zwei einzelne
Striche, der höchste skalierte die y-Achse auf 432 M, der Rest des
Verlaufs (um 1 Mio./h) lag als flache Linie am Boden.

**Ursache.** Beide fielen auf die erste Veröffentlichung nach einem
Programmstart (12:42 Login-Test der neuen Version, 13:25 Umstieg auf
v0.19.0), beide Male stand der Charakter schon im Bergwerk:

```
12:40:41  Azurite Mine betreten (Tiefe 55)
12:42:43  Programmstart, Startwert gelesen
12:50:02  nächster Knoten
12:50:04  +108.725 in 1s in Kampfzonen — 431,7 Mio. XP/h
```

Der Zonen-Beobachter beginnt am Dateiende; die Aufenthaltsliste des
Fensters begann deshalb erst mit dem Knoten von 12:50:02. Der lag nach
dem Startwert, und `_baseline_starts_the_interval` prüft genau das —
"jede Kampfzone des Fensters wurde nach dem Startwert betreten" —,
also galt der Startwert als gültiger Vorgänger. Gezählt wurde die eine
Sekunde im neuen Knoten. Der Test für "Startwert mitten in der Zone"
gab es zwar, er meldete die Zone aber VOR dem Start an — die Lücke, die
es im echten Start gibt, kam darin nicht vor.

**Lösung.** `MainWindow._seed_running_stay`: Beim Einrichten des
Beobachters wird der letzte, noch offene Aufenthalt aus der Client.txt
in die Liste eingetragen (Monotonie-Zeit zurückgerechnet), sofern er
jünger als das Graph-Fenster ist. Die Regel sieht dann eine Kampfzone,
die vor dem Startwert begann, und macht die erste Änderung zur Basis.

**Lehre:** Eine Regel, die prüft "lag etwas davor?", ist nur so gut wie
das Wissen über "davor". Wer am Dateiende zu lesen beginnt, muss den
Zustand, in dem er einsteigt, eigens nachladen.

## 93. Das Fenster kam immer auf dem Hauptmonitor zurück — Lage vor dem ersten Anzeigen gesetzt

**Symptom.** Peter, 2026-10-02, am ersten Abend der gemerkten Ansicht
(§4.58): "der Monitor passt nicht nach dem Neustart." Das Fenster
stand auf einem Monitor links vom Hauptmonitor; nach dem Neustart kam
es auf dem Hauptmonitor wieder, normal wie maximiert.

**Ursache.** `restoreGeometry` lief im Konstruktor, also bevor es ein
natives Fenster gab. Unter Windows verwirft Qt eine solche Lage, wenn
sie auf einem Monitor mit negativen Koordinaten liegt — das Fenster
wird beim Anzeigen auf dem Hauptmonitor angelegt. An Peters vier
Monitoren (Hauptmonitor bei x=0, ein Monitor bei x=-2560, zwei
hochkant bei x=-4000) nativ gemessen: mit dieser Reihenfolge landete
JEDE gemerkte Lage auf dem Hauptmonitor. Offscreen ist das nicht zu
sehen — dort gibt es nur einen Bildschirm.

**Lösung.** Vor dem Wiederherstellen `self.winId()`: Das legt das
native Fenster an, ohne es zu zeigen, und die Lage bleibt. Drei
Varianten gemessen — `winId()` vorab, Wiederherstellen nach `show()`,
Wiederherstellen im `showEvent` —, alle drei richtig auf allen vier
Monitoren; `winId()` gewählt, weil das Fenster dabei nicht sichtbar
springt. Der Zonen-Dialog braucht es nicht: mit und ohne Elternfenster
gemessen, er bleibt auch so auf seinem Monitor.

**Test.** Offscreen lässt sich nur die Reihenfolge prüfen: Ein Spion
auf `restoreGeometry` hält fest, ob das native Fenster schon besteht
(`test_the_native_window_exists_before_the_geometry_is_restored`).
Ohne `winId()` fällt er; nativ fällt in dem Fall auch die Messung
(Fenster auf dem Hauptmonitor statt auf Q27G4).

**Lehre:** Bei Fenstern zählt nicht nur, WAS wiederhergestellt wird,
sondern WANN. Und eine Mehrmonitor-Frage lässt sich nur am echten
Aufbau beantworten.

## 94. Der Item-Verlauf sprang mehrmals pro Sekunde zwischen zwei Zeilen — Autoscroll in einem eine Zeile hohen Bereich

**Symptom.** Peter, 2026-10-02, mit zwei Screenshots (21:23:40
"Pecoraro" und 21:35:13 "Golden Kris"): "Wenn ich auf die History
Zeile klicke, also die Zeile markiere, wechseln die beiden Screenshots
permanent abwechselnd durch." Auf Nachfrage: auch nach dem Loslassen,
mehrmals pro Sekunde, zusammengeklappt wie aufgezogen, und: "Wenn ich
draufklick und ein Pixel nach unten ziehe fängt es an."

**Falsche Spur zuerst:** ein Neuaufbau des Modells bei jedem Abruf.
Der Log widerlegte das — zwischen 21:25 und 21:35 kam kein einziger
Verlaufseintrag hinzu, trotzdem sprang die Zeile.

**Ursache.** Qts Autoscroll in `QAbstractItemView`: Wer beim Markieren
zieht, lässt die Ansicht scrollen, sobald die Maus im Rand von 16 px
oben oder unten steht. Zusammengeklappt ist der Verlauf genau eine
Zeile hoch (30 px) — der GANZE Bereich ist Rand, oben wie unten, und
die Ansicht scrollt abwechselnd in beide Richtungen. Mit einem Pixel
Ziehen nachgestellt, nativ und offscreen gleich: zwölf Wechsel in zwei
Sekunden, und sie liefen nach dem Loslassen weiter. Ohne Autoscroll:
keiner.

**Lösung.** `history_table.setAutoScroll(False)`. Der Verlauf hat
höchstens 120 Zeilen; Mausrad und Scrollbalken reichen.

**Test.** `test_a_click_with_a_tiny_drag_does_not_set_the_history_
scrolling`: Klick, ein Pixel Ziehen, Loslassen, 1,5 s beobachten. Der
Test muss den Verlauf eigens auf eine Zeilenhöhe begrenzen — offscreen
steht er sonst bei 52 px, die Mitte liegt außerhalb des Rands, und der
erste Entwurf blieb auch ohne den Fix grün (Gegenprobe hielt).

**Lehre:** Ein Qt-Verhalten, das für große Ansichten gedacht ist, kann
in einer sehr kleinen kippen. Und "auch nach dem Loslassen" war die
Angabe, die den Neuaufbau als Ursache ausschloss — nachfragen lohnt.


## 95. Der Rahmen blieb rot, obwohl das Stylesheet gelb sagte — zweites `setStyleSheet` ohne neues Polieren

**Symptom.** Die gelbe Kurz-Erinnerung (ARCHITEKTUR §4.59.2) war in
allen Tests gelb — sie prüften das Attribut und das Stylesheet. Das
native `grab()` zeigte am Rand `#e53935`, das alte Rot.

**Ursache.** `KillsReminder` setzt im Konstruktor ein Stylesheet mit
rotem Rahmen, `pop(late=True)` setzt ein zweites mit gelbem. Qt malte
das zweite nicht, solange das Widget nicht neu poliert wurde — auch bei
einem Widget, das noch nie sichtbar war (nativ nachgestellt: Stylesheet
gelb, Pixel rot; nach `unpolish`/`polish` gelb).

**Lösung.** `KillsReminder._rahmen` ruft nach `setStyleSheet`
`style().unpolish(self)`, `style().polish(self)` und `update()`.

**Test.** `test_the_painted_frame_really_changes_colour` liest das
Pixel am Rand aus `grab()`, einmal gelb, danach wieder rot. Ohne das
Polieren fällt er.

**Lehre:** Bei Farbe aus einem Stylesheet das gemalte Pixel prüfen, nicht
den gesetzten Wert — derselbe Fall wie der fehlende Rahmen ohne
`WA_StyledBackground` (§4.59).

## 96. Ein Hover-Test fiel nur im Gesamtlauf — `QTest.mouseMove` an die Stelle, an der die Maus schon stand

**Symptom.** `test_hovering_a_node_rings_it_and_changes_the_cursor`
(ARCHITEKTUR §4.60.6) war einzeln grün, auch zusammen mit den
Nachbardateien, im Gesamtlauf aber rot.

**Ursache.** `QTest.mouseMove` erzeugt kein Bewegungsereignis, wenn die
Maus laut Qt schon an der Zielstelle steht. Diese Stelle merkt sich Qt
über Tests hinweg; ein früherer Test mit gleicher Fenstergröße und
gleichem Knoten hinterlässt sie je nach Reihenfolge. Beim Schreiben des
Tests schon einmal gesehen (zweimal dieselbe Stelle hintereinander),
aber nur innerhalb des Tests behoben.

**Lösung.** Der Test schickt die Bewegung als `QMouseEvent` direkt an
`mouseMoveEvent` des Bildes — unabhängig davon, wo Qt die Maus vermutet.

**Lehre:** Für Hover-Tests `QTest.mouseMove` meiden oder vorher sicher
woandershin bewegen; ein Test, der nur im Gesamtlauf fällt, deutet auf
Zustand, den ein anderer Test hinterlässt.

## 97. Der Hänger beim Abruf blieb trotz Hintergrund-Thread — C-Aufrufe halten die GIL, die Speicherbereinigung hält alle an

**Symptom.** Peter, 2026-10-06: "Am meisten stört mich, dass das
Programm beim Abruf der Daten kurz freezed". Seit 2026-08-12 schrieb ein
eigener Thread den Daten-Cache (ARCHITEKTUR §4.37) — trotzdem standen
bei jedem eintreffenden Fach 600–730 ms Stillstand im Hauptfenster.

**Ursache.** Ein Hintergrund-Thread hilft in Python nur bei Python-Code,
der die GIL regelmäßig abgibt. `json.dumps` über 77 MB läuft in C und
hält sie 380 ms am Stück. Dazu kam die automatische Speicherbereinigung:
Mit 1,9 Mio. bewachten Objekten dauert ein voller Lauf 470 ms und hält
jeden Thread an.

**Lösung.** ARCHITEKTUR §4.37.1: Fach für Fach mit Gedächtnis
speichern, in Stücken schreiben, nach dem Laden und bei jedem Speichern
`gc.collect(0)` + `gc.freeze()`.

**Zwei Folgefallen.** `gc.get_freeze_count()` zählt die eingefrorenen
Objekte einzeln (87 ms bei 1,9 Mio.), ein volles `gc.collect()` vor dem
Einfrieren kostete im laufenden Programm ebenfalls rund 90 ms — beides
hätte die Pause bei jedem Abruf wieder eingebaut. Gefunden erst durch
Einzelmessung im Slot; die Einzelprobe ohne Programm zeigte 0 ms, und
der Profiler ordnete die Zeit dem falschen Schritt zu.

**Lehre:** "Läuft im Hintergrund" heißt in Python nicht "hält die
Oberfläche nicht an". Gemessen wird die Pause der Ereignisschleife im
echten Programm, nicht die Dauer im Thread — und jede Maßnahme
gegen Pausen wird selbst im Slot nachgemessen.

## 98. Der eigene Tooltip verschwand nach einer Sekunde — aber nur im aktiven Fenster

**Symptom.** Peter, 2026-10-07: "Mir ist auch vorhin aufgefallen, dass
der Tooltip lange angezeigt bleibt, wenn das Tree-Fenster nicht aktiv
ist und ich mit der Maus über einen Node geh. Wenn es aktiv ist und ich
geh drüber verschwindet der Tooltip nach 1s." Gefragt hatte er nach
einer längeren Anzeigedauer — die war aber nicht schuld.

**Ursache.** Das Baum-Bild zeigt seine Tooltips selbst (`mouseMoveEvent`
→ `QToolTip.showText`, ARCHITEKTUR §4.60.6), damit sie sofort kommen.
Qt schickt zusätzlich, nur im aktiven Fenster und nach ~0,7 s Ruhe, sein
eigenes `QEvent.ToolTip`. `QGraphicsScene` sucht dafür einen Item-
Tooltip, findet keinen und ruft `QToolTip.showText` mit leerem Text —
das blendet jeden sichtbaren Tooltip aus, also unseren, nach weiteren
0,3 s.

**Lösung.** `TreeGraph.viewportEvent` gibt bei `QEvent.ToolTip` sofort
`True` zurück; die Szene bekommt das Ereignis nicht mehr.

**Test.** `test_qts_own_tooltip_event_does_not_erase_the_node_tooltip`
schickt das Ereignis und prüft den echten QToolTip eine Sekunde später.
Ohne den Fix fällt er.

**Lehre:** Wer Qt-Tooltips selbst zeigt, muss Qts eigenen Weg abschalten
— sonst räumt der hinter einem auf. Und: Peters Unterscheidung "aktiv
gegen inaktiv" war der Schlüssel; die Messung der Anzeigedauer auf dem
Desktop streute nur.

## 99. Eine Gegenprobe hing ewig — eine echte Meldung wartet offscreen auf einen Klick

**Symptom.** Bei der Gegenprobe zum PoB-Import (ARCHITEKTUR §4.60.9)
lief eine Sabotage (falsche pobb.in-Adresse) nicht durch, sondern in den
Zeitablauf von 200 s.

**Ursache.** Der End-to-End-Test ersetzte `QMessageBox.warning` erst für
den zweiten, absichtlich scheiternden Import. Mit der Sabotage scheiterte
schon der erste — und öffnete eine echte, modale Meldung. Offscreen
sieht sie niemand, `exec()` kehrt nie zurück.

**Lösung.** `tests/test_pob_import.py` hat eine Autouse-Fixture, die
`warning`, `question`, `information` und `critical` durch einen
sofortigen `AssertionError` ersetzt; Tests, die eine Meldung erwarten,
setzen ihre eigene. Eine unerwartete Meldung scheitert jetzt in
Millisekunden mit ihrem Text.

**Lehre:** In Dialog-Tests jede modale Meldung von Anfang an abfangen,
nicht erst dort, wo man sie erwartet — gerade die unerwartete hängt.
Und: Gegenproben mit Zeitlimit laufen lassen; ohne `timeout` hätte der
Lauf einfach gestanden.

**Nachtrag, dasselbe mit einem Menü** (Rechtsklick-Menü, ARCHITEKTUR
§4.60.10): Der Testlauf hing zweimal, obwohl `QMenu.exec` per
`monkeypatch.setattr(QMenu, "exec", …)` ersetzt war. Bei PySide6 greift
das nicht — die statische Überladung `QMenu.exec(actions, pos)` geht
vor, der Ersatz wird still übergangen, das echte Menü wartet. (Bei
`QDialog.exec` greift der Ersatz.) Lösung: Menüs über eine eigene
Methode öffnen (`PassiveTreeDialog._exec_menu`), die Tests am Objekt
ersetzen; die Autouse-Fixture in `test_tree_dialog_actions.py` lässt
jedes unerwartete Menü sofort scheitern. Und offscreen erzeugt
`QTest.mouseClick` mit der rechten Taste kein Kontextmenü-Ereignis —
der Test schickt `QContextMenuEvent` selbst.

## 100. Ein sichtbar geschalteter Knopf blieb unsichtbar — und ein altes Fenster schluckte Tastenkürzel

**Symptom 1.** Der Knopf "Mini window" im Leveling-Plan (ARCHITEKTUR
§4.60.14) war nie zu sehen, obwohl `setVisible(True)` lief.

**Ursache.** Er wurde sichtbar geschaltet, bevor er in sein Layout kam.
Beim Einhängen wechselt das Elternwidget, und Qt macht ein Widget dabei
unsichtbar — "even if it was previously visible" (Qt-Doku zu
`setParent`).

**Lösung.** Sichtbarkeit erst nach dem Einhängen setzen. (Und im Test
nicht `isVisibleTo` fragen, wenn der Reiter nicht vorne liegt — Qt
versteckt die Seiten der übrigen Reiter; `isHidden()` sagt, ob das
Widget selbst ausgeblendet ist.)

**Symptom 2.** Ein Test mit echten Tastendrücken (F2 in der Liste) fiel
nur, wenn die neuen Hauptfenster-Tests vorher liefen.

**Ursache.** Offscreen lösen Kürzel nur im aktiven Fenster aus; das
geschlossene, aber nicht gelöschte Hauptfenster der vorigen Tests blieb
das aktive.

**Lösung.** Die Fixture in `test_leveling_main_window.py` schließt
Baum-Fenster, Mini-Fenster und Hauptfenster, ruft `deleteLater()` und
lässt die Ereignisschleife einmal laufen.

**Lehre:** Bei Tests mit Tastendrücken ist "aktiv" globaler Zustand —
wer Fenster baut, räumt sie wirklich ab, nicht nur `close()`.

## 101. Ein Absturz ohne jede Spur

**Symptom.** Peter, 2026-12-11: "ich glaube es ist gerade sang und
klanglos gecrashed". Das Fenster der .exe war weg. Das Log endete mitten
im Ablauf (21:31:44, direkt nach dem Abruf von elf frisch identifizierten
Items), ohne Fehlerzeile. Windows hatte für PoE-VIEW2 nichts vermerkt;
acht Minuten vorher stand dort nur ein Grafiktreiber-Reset
(LiveKernelEvent 141), nach dem das Programm noch weiterlief.

**Ursache — der Diagnose, nicht des Absturzes.** Es gab keinen Weg, auf
dem ein Absturz eine Spur hinterlassen konnte:

- Die .exe hat keine Konsole, `sys.stderr` ist dort `None`. Ein
  ungefangener Python-Fehler (auch aus einem Qt-Slot, PySide meldet sie
  über `sys.excepthook`) ging ins Leere.
- Ein harter Absturz in Qt beendet den Prozess, bevor Python loggen kann.
- Start und Ende standen nicht im Log; ein Absturz sah aus wie ein
  normales Schließen, und wann genau er kam, war nicht zu sagen.

Der Absturz selbst ist ungeklärt; der nächste, mit Spur, siehe #102. Seit #116
landet in `crash.log` nur noch, was nicht sauber endete. Die neuen Item-Felder (§4.61) waren
nicht beteiligt: Keines der elf Items trug Merkmale, Stufe oder
`doubleCorrupted`, und der Cache war um 21:31:44 noch sauber geschrieben.

**Lösung.** `main._install_crash_logging`: `sys.excepthook` und
`threading.excepthook` schreiben ungefangene Fehler mit Traceback ins Log
(CRITICAL), `faulthandler` schreibt bei einem harten Absturz den
Python-Stack aller Threads nach `logs/crash.log` (mit einer Start-Zeile je
Sitzung samt Version). Dazu "gestartet" und "beendet" im Log: Fehlt die
Ende-Zeile, ist das Programm abgestürzt. Getestet mit einem echten
harten Absturz in einem eigenen Prozess (`faulthandler._sigsegv`).

**Lehre:** Ein Programm ohne Konsole braucht eigene Absturz-Spuren — von
Anfang an, nicht erst nach dem ersten unerklärten Absturz.

## 102. Der Absturz ohne Spur: ein Klick in die Filter-Vorschläge

**Symptom.** Peter, 2026-12-11, eine Viertelstunde nach #101: "und
wieder". Diesmal mit Spur: `crash.log` meldete "access violation", der
Python-Stack des Hauptthreads stand aber nur in `app.exec()`. Der Absturz
lag also in Qt selbst, ohne Python-Code im Moment des Fehlers.

**Weg zur Ursache.** Windows hatte einen Absturz-Dump abgelegt
(`%LOCALAPPDATA%\CrashDumps\PoE-VIEW2.exe.<pid>.dmp`, Ereignis 1000:
`Qt6Widgets.dll`, Offset `0x76006`, Lesen an Adresse −1). Ohne Debugger
und ohne Qt-Symbole: Mit dem Paket `minidump` den Stapel des
Ausnahme-Threads lesen und jeden Wert, der in ein Modul zeigt und hinter
einem `call`-Befehl steht, auf den nächsten Export der gleichen DLL aus
dem venv abbilden (gleiche Version, gleicher Zeitstempel). Die Kette von
unten nach oben:
`QListView::mouseReleaseEvent` → `QCompleter` → `QWidget::setVisible`
→ `closePopup` → Fokuswechsel per `SendMessage` → ein Python-Eventfilter
→ ein Signal → zurück in `closePopup`'s Helfer → Absturz.

**Ursache.** `FilterHeader.eventFilter` meldet beim FocusIn eines
Filterfelds `field_focused`, und der Slot holt die Vorschläge der Spalte.
`set_suggestions` legte dafür jedes Mal einen **neuen** `QCompleter` an
und setzte ihn ans Feld. Ein Klick auf einen Vorschlag schließt die
Vorschlagsliste, Qt gibt dem Feld dabei den Fokus zurück, und genau
dieser FocusIn löste den alten Completer samt seiner Liste ab, während
Qt sie noch schloss. Danach griff Qt auf die abgelöste Liste zu.
Nachgestellt in 3 von 3 Läufen, nativ wie offscreen (dort als
Heap-Fehler `0xc0000374`).

Ob der erste Absturz (#101, 21:31) dieselbe Ursache hatte, ist nicht
belegt: Für ihn gibt es keinen Dump.

**Lösung.** Ein Completer je Feld, einmal angelegt; danach tauscht
`set_suggestions` nur dessen Liste (`QStringListModel.setStringList`),
und nur, wenn sie sich geändert hat. Auch leere Werte entfernen den
Completer nicht mehr, denn `setCompleter(None)` löste ihn genauso ab.
Test in `tests/test_column_filter.py`: der Klick als eigener Prozess
(ein Absturz risse sonst die Suite mit), dazu die Regel "derselbe
Completer". Gegenprobe: alter Code, Liste nie aktualisiert, leere Werte
entfernen den Completer — alle drei gefangen.

**Lehre:** In einem Slot, der aus einem Qt-Ereignis heraus läuft (Fokus,
Schließen, Klick), kein Qt-Objekt ersetzen, das an genau diesem Ereignis
beteiligt sein kann — den Inhalt ändern, nicht das Objekt. Und ein
Absturz-Dump lässt sich auch ohne Debugger lesen.

## 103. Die Filterfelder lagen auf den Spaltennamen

**Symptom.** Peter, 2026-12-11, mit Screenshot: „Einzig die Anzeige war
kurz komisch.“ Die Filterfelder der Item-Liste saßen in der Zeile der
Spaltennamen, die Namen schienen durch die Felder hindurch. Bemerkt kurz
nach dem Start, nachdem er nach MainInventory gefiltert hatte.

**Nachgestellt.** Native Probe mit einer Kopie seiner Einstellungen und
seines Caches: Nach `table_model.set_items(...)` (das macht jeder Abruf)
stand das Feld bei y=0 statt y=24. Das Bild glich dem Screenshot. Mit
leeren Einstellungen genauso, an den Einstellungen lag es also nicht.

**Ursache.** `FilterHeader.updateGeometries` platziert die Felder unter
`label_height()` = `QHeaderView::sizeHint().height()`. Nach einem
Neuaufbau setzt Qt in `sizeHint` seinen Zwischenstand auf 0 und ruft
während dieser Berechnung `updateGeometries` auf. Gemessen per Spion:
`_place_edits` mit `label_h 0`, aufgerufen von `updateGeometries`, das
aus unserem `sizeHint` heraus kam. Die Felder landeten bei y=0 und
blieben dort bis zur nächsten Breitenänderung.

Mit einem schlichten Modell, mit Sortier-Proxy und am Hauptfenster mit
Testdaten trat es nicht auf. Es braucht offenbar zusätzlich eine
Neuberechnung des Layouts danach (die Summenzeile verschiebt sich mit
echten Daten).

**Lösung.** `_place_edits` erkennt den Zwischenstand (Höhe 0 bei
vorhandenen Spalten), lässt die Felder stehen und platziert sie per
`QTimer.singleShot(0, self, …)` gleich danach neu, einmal je Durchgang.
Test: Der Zwischenstand wird vorgegeben (`label_height` → 0), und in
diesem Moment ändert sich eine Spaltenbreite. Danach müssen die Felder
unter den Namen UND an den neuen Spalten sitzen. Gegenprobe: ohne Wache
und ohne das Nachholen fällt der Test jeweils.

**Lehre:** Eine Qt-Methode, die man in einer überschriebenen virtuellen
Methode aufruft, kann gerade selbst mitten in der Arbeit sein. Ihr Wert
ist dann ein Zwischenstand. Und ein Fehler, der sich mit Testdaten nicht
zeigt, lässt sich nativ mit einer Kopie der echten Daten nachstellen.

## 104. Ein minimiertes Fenster war nicht mehr zu erreichen

**Symptom.** Peter, 2026-12-12: "Wenn ich mein 'Passive tree' Fenster
minimiere, kann ich es nicht mehr widerherstellen, da es in der
Taskleiste nicht auftaucht und auch nicht mit ALT+Tab erreichbar ist."

**Ursache.** Baum, Zonen-Tabelle und Mod-Album sind `QDialog`s mit dem
Hauptfenster als Eltern, damit sie über ihm stehen und mit ihm
schließen. Unter Windows sind das "owned windows", und die bekommen
weder einen Taskleisten-Knopf noch einen Platz in Alt+Tab. Den
Minimieren-Knopf hatten wir ihnen selbst gegeben (`WindowMinimizeButton
Hint`). Minimiert schrumpft ein owned window zu einer kleinen Titelleiste
unten links auf dem Desktop, meist unter anderen Fenstern verborgen.

**Lösung.** `ui/taskbar.show_in_taskbar` setzt bei jedem `Show` den
erweiterten Stil `WS_EX_APPWINDOW`. Damit bekommt das Fenster einen
eigenen Knopf und Alt+Tab, und es bleibt trotzdem dem Hauptfenster
zugeordnet. Bei jedem Zeigen, weil die Taskleiste den Stil beim Zeigen
liest und Qt das native Fenster bei `setWindowFlag` neu baut. Native
Probe: Stil gesetzt nach dem Zeigen, nach Minimieren/Wiederherstellen und
nach einem `setWindowFlag` samt neuem Zeigen; Eigentümer bleibt das
Hauptfenster. Ohne Helfer fehlt der Stil. Offscreen ist der Helfer ein
No-op; `tests/test_taskbar.py` prüft, dass alle drei Fenster ihn tragen
und dass er bei jedem Zeigen greift (5 Sabotagen gefangen).

Verworfen: ein Fenster ohne Eltern (Taskleiste von selbst, aber es läge
dann hinter dem Hauptfenster und schlösse nicht mit ihm) und den
Minimieren-Knopf wieder wegnehmen.

**Lehre:** Wer einem Dialog einen Minimieren-Knopf gibt, muss ihm unter
Windows auch einen Weg zurück geben.


## 105. Das Bildschirmfoto zeigte das Spiel statt des Startfensters

**Symptom.** Native Probe des Startfensters (§4.64), 2026-12-12: Ein
Bildschirmfoto an der Stelle des Fensters
(`QScreen.grabWindow(0, x, y, w, h)`) zeigte Peters Spiel, nicht das
Startfenster. Das erste Foto zeigte sogar eine ganz andere Stelle.

**Ursache.** Zwei Dinge. Erstens nimmt `grabWindow(0, …)` Koordinaten
relativ zum jeweiligen Bildschirm, das Fenster lag aber auf dem linken
Monitor mit negativen globalen Koordinaten. Zweitens holt Windows das
Fenster eines Prozesses, der aus dem Hintergrund startet (hier aus dem
Terminal), nicht vor ein Vordergrundfenster: Es lag hinter dem Spiel.
Beim Doppelklick auf die .exe ist das anders, dort darf der neue
Prozess nach vorn.

**Lösung.** Das Fenster selbst fotografieren:
`screen.grabWindow(widget.winId())`. Unter Windows mit DWM liefert das
den Inhalt des Fensters, wie es ihn zuletzt gemalt hat, auch wenn es
verdeckt ist. `widget.grab()` wäre kein Beweis, das malt neu.

**Lehre:** Ein Bildschirmfoto beweist nur, was vorne liegt. Für die
Frage „hat das Fenster gemalt?“ das Fenster selbst fotografieren.

## 106. Scroll of Wisdom zum dritten Mal: die verwaiste Currency-Route

**Symptom (Peter, 2026-12-13):** "Hab gerade gesehen dass die Wisdoms
wieder mit 2.6 div drinstehen" — 40 Scrolls of Wisdom im Inventar,
Covens.

**Wieder dieselbe Währung, wieder eine andere Ursache** (nach #63 und
#68a). Diesmal stimmte die Rechenvorschrift; die Quelle war leer
gelaufen. Die ältere Currency-Route von poe.ninja
(`stash/current/currency/overview`) lieferte für Covens nur 27 Zeilen,
jede aus gut einem Dutzend Angeboten:

| | Currency-Route | Exchange-Route |
|---|---|---|
| Zeilen | 27 | 107 |
| Scroll of Wisdom | 10,1 c (13 Angebote, keine pay-Seite) | 0,0245 c |
| Orb of Fusing | 5,06 c | 0,135 c |
| Divine Orb | 160,2 c | 248,1 c |

Die receive-Seite stand nicht auf dem 1:1-Boden, die Regel aus #68a
griff also nicht; 10,1 c ist eine gewöhnliche, nur absurde Zahl. Mal 40
und durch den ebenfalls falschen Divine-Kurs ergab das 2,6 div.

**Behoben:** `type=Currency` steht jetzt auch in `_EXCHANGE_TYPES`. Die
Exchange-Abfrage läuft nach der Currency-Route und überschreibt deren
Werte; die alte Route bleibt Rückfall für Namen, die die Exchange nicht
führt (Covens: Scrying Orb; Standard: 20 Namen, darunter Scroll of
Wisdom mit plausiblen 0,02 c). Dasselbe Muster wie bei den Threads im
November, die nur die Exchange-Kategorie "Fragment" kannte.
`price_cache.CACHE_VERSION` auf 4, sonst hätte der Cache die alten
Werte bis zu sechs Stunden weiter ausgeliefert.

**Nebenwirkung, gewollt:** Der Divine-Kurs ändert sich mit — Covens
160 → 248 c, Standard 433 → 817 c. Alle Divine-Angaben der Tabelle
rechnen damit neu.

**Lehre:** Eine Route, die gestern gute Zahlen lieferte, kann in einer
neuen Liga verwaisen, ohne Fehler und ohne leere Antwort. Bei der
Season-Prüfung (ARCHITEKTUR §4.14) die Zeilenzahl jeder Route zählen
und gleiche Namen über beide Routen vergleichen.

## 107. Life-Regeneration fand keine Tier-Stufe: Rohwerte pro Minute

**Symptom (Peter, 2026-12-13):** Handschuhe mit „+125 to maximum Life“,
„Regenerate 1.8 Life per second“ und „9% increased Life Regeneration
rate“ — für ihn ein Upgrade, für PoE-VIEW2 kein guter Fund.

**Ursache (eine von zweien, die andere war die Rüstungsregel der
Wunschliste, §4.67):** Die Mod-Datenbank (§4.53) baute ihre Leitern aus
den Rohwerten von RePoE. Für `base_life_regeneration_rate_per_minute`
sind das Life pro MINUTE (60–120, 126–480, …); das Spiel zeigt pro
Sekunde (1–2, 2,1–8, …). Die 1,8 auf dem Item lag auf keiner Sprosse,
also gab es weder Tier-Balken noch Rang. Die Identität („Regenerate #
Life per second“) stimmte, weil sie die Zahl ohnehin wegwirft — der
Fehler war nur an den Werten sichtbar.

Die Übersetzungstabelle sagt, wie umzurechnen ist: `index_handlers`
je Variante. In den gecachten Daten gezählt: `negate` 3255×,
`divide_by_one_hundred` 163×, `per_minute_to_per_second` 146×,
`milliseconds_to_seconds` 138×, dazu Varianten mit `_0dp`/`_1dp`/
`_2dp`/`_if_required`, die nur die Nachkommastellen regeln. `negate`
betrifft „reduced“-Mods: in den Spieldaten negativ, auf dem Item
positiv — auch die fanden bisher keine Stufe.

**Behoben:** `mod_knowledge.display_value`/`display_range` wenden die
Handler der passenden Variante an (Faktor-Tabelle, Zusätze
abgeschnitten, unbekannte Handler lassen den Wert stehen); `negate`
dreht die Spanne, deshalb aufsteigend sortiert. Kein Cache-Wechsel
nötig: Die Leitern werden bei jedem Start neu gebaut.

**Lehre:** Eine Identität, die stimmt, beweist nicht, dass die Werte
stimmen. Nach jedem neuen Datenweg einen Mod mit Umrechnung (Regeneration,
Dauer, „reduced“) gegen ein echtes Item halten.

## 108. Mod-Zeilen als Verweise und Editor-Liste: hellblau trotz Palette, Untermenüs „already deleted“, Absturz in einem fremden Test

**Hintergrund:** Für den Rechtsklick in die Wunschliste (§4.67.1) ist jede
explizite Mod-Zeile im Item-Feld und in der Doppelklick-Ansicht ein
`<a href="mod:N">` — so meldet Qt per `linkHovered`, über welcher Zeile
die Maus steht. Die Zeilen sollten dabei aussehen wie vorher.

**Symptom 1:** Nativ unter Windows 11 waren die expliziten Zeilen
hellblau. Gesetzt war `QPalette.Link` = `WindowText` am Label, dazu
`text-decoration:none`. Das Bildschirmfoto desselben Labels mit und ohne
Verweise unterschied sich in 1680 Pixeln.

**Ursache:** Qt nimmt die Palettenrolle Link des Labels für die
Verweisfarbe nicht an (vermutlich, weil das interne Textsteuerelement die
Palette übernimmt, bevor sie gesetzt ist — nicht weiter verfolgt).

**Behoben:** `ModLabel.setText` setzt die Textfarbe der Palette INLINE in
jeden Verweis (`style="color:#…; text-decoration:none"`). Nachgemessen:
0 abweichende Pixel, in beiden Ansichten. Vorsicht bei der Messung: Das
erste Prüfskript entfernte die Verweise mit einem Muster, das die neue
Farbangabe nicht mehr traf — es verglich danach zweimal dasselbe Bild
und meldete „gleich“. Prüfen, dass der Vergleich wirklich zwei
verschiedene Eingaben hat (hier: Assertion „kein `<a` mehr“).

**Symptom 2 (nur Tests):** `menu.actions()[1].menu()` lieferte ein
Untermenü, das beim nächsten Zugriff „Internal C++ object (QMenu) already
deleted“ meldete. Das Menü lebt in Qt weiter (über eine festgehaltene
Aktion erreichbar, sieben Einträge) — nur das Python-Objekt gilt nicht
mehr, sobald die Wegwerf-Aktion abgeräumt ist. Das Programm selbst holt
Untermenüs nie so. Tests halten die Aktion fest (`_unter` in
`tests/test_find_wishes_scale.py`).

**Symptom 3 (nur Tests):** `monkeypatch.setattr(QMenu, "exec", …)` greift
nicht — die echte modale Schleife lief offscreen und brach den Testlauf
mit einer Zugriffsverletzung ab. Wie in `test_main_window_helpers.py`
eine Unterklasse mit eigenem `exec` in `poe_view.ui.main_window.QMenu`
einsetzen.

**Symptom 4 (Testsuite):** Die volle Suite brach bei 89 % mit einer
Zugriffsverletzung ab — in `test_xp_graph.py`, bei `QTest.mouseMove`,
einem Test, der mit der Wunschliste nichts zu tun hat. Allein lief er
grün. Eingegrenzt mit kleinen Varianten eines Editor-Tests davor: Es
reicht, im Editor (nie gezeigt) die Liste eigener Einträge von einem
Eintrag auf LEER umzubauen und Qt die alte Liste abräumen zu lassen.
Von zwei auf einen Eintrag umbauen stürzt nicht ab, ebenso wenig ein
Editor, der leer anfängt. Ob die Zeilen einzeln aus dem Raster genommen
werden (`takeAt`) oder die ganze Fläche ersetzt wird, ändert nichts.

**Umgangen, Ursache nicht geklärt:** Bei leerer Liste bleibt die alte
Fläche versteckt stehen (`custom_combos` ist leer, ihre Auswahlen zählen
nicht) und wird erst beim nächsten Aufbau ersetzt. Danach dreimal
hintereinander grün, die volle Suite auch. Wer `_show_custom` ändert:
die volle Suite laufen lassen, nicht nur die Wunschlisten-Tests — der
Absturz zeigt sich erst in einem späteren Test.

## 109. 14 Rüstungsbasen galten als Body Armour

**Symptom:** Bei der Eichung der Wunschliste (§4.67.1) stand ein „Iron
Hat“ — ein Helm — unter der Kategorie Body Armour.

**Ursache:** `item_category` erkennt Rüstungsteile an der Endung des
Basisnamens („…Helmet“, „…Gloves“, „…Greaves“). Was keine bekannte Endung
hat, aber Rüstungswerte trägt, galt pauschal als Body Armour. Gegen alle
624 Ausrüstungs-Basen der RePoE-Daten geprüft, lagen 14 falsch: Iron Hat,
Leather Cap, Battered/Fencer/Knight/Runic/Secutor Helm, Runic Crest,
Basemetal/Brimstone/Darksteel Treads, Runic Sabatons, Runic Sollerets
(Stiefel) und Runic Gages (Handschuhe). In Peters Cache 137 Items. Ihre
Mods wurden an der Tier-Leiter der Brustrüstungen gemessen — im
Item-Detail, im Mod-Album und bei den guten Funden.

**Behoben:** Eine zweite Endungs-Tabelle (`ARMOUR_SUFFIX_CATEGORIES`),
die nur für Items MIT Rüstungswerten gilt — genau an der Stelle, an der
vorher pauschal Body Armour stand. Nicht in der allgemeinen Tabelle,
weil „Crest“ auch vier Kartenfragmente trifft („Al-Hezmin's Crest“) und
„Helm“ zwei Viscera. Danach: 0 Abweichungen unter den 624 Basen.

**Das Mod-Album (Aufbau 9):** Die Kategorie steht dort im Tier-Kontenbuch
und in den Hauptwert-Zeilen („Body Armour: Armour 40“). Ein Neuaufbau aus
dem Cache hätte an Peters Bestand 13 % der Tier-Belege (55 454 statt
63 456) und rund ein Viertel der Hauptwert-Sichtungen gekostet — verkaufte
Items leben nur im Album. Stattdessen bucht `recategorize` beim ersten
Start einmal die Belege der Items um, die der Cache noch kennt. Die Zähler
stimmen danach. Zwei Grenzen: Min/Max-Spannen lassen sich nicht
verkleinern (wo ein umgebuchtes Teil der Extremwert war, bleibt die
Spanne unter Body Armour etwas zu weit), und verkaufte Teile dieser Basen
bleiben unter Body Armour — sie sind nicht mehr zu erkennen. Damit der
Umbau nicht zweimal läuft (ein zweiter Lauf nähme echten Brustrüstungen
Belege weg), gilt die Sammlung danach immer als geändert und wird als
Aufbau 9 gespeichert; Einträge werden dabei nie gelöscht, sonst lehnte
`save` das Schrumpfen ab und die Datei bliebe auf Aufbau 8.

**Beim Trockenlauf an Peters Daten gefunden:** Die erste Fassung nahm
unter Body Armour 237 Belege weg und buchte nur 114 unter Helmet. Sie
nahm auch für Uniques und korrumpierte Teile zurück, die nie zum
Kontenbuch beigetragen hatten — der Beleg mit ihrem Wert gehörte einer
echten Brustrüstung. Jetzt nur für Tier-fähige Items (`tierable`);
danach 117 Tier-Belege und 207 Hauptwert-Sichtungen, beide Seiten
gleich. Test `test_recategorize_leaves_evidence_an_untierable_item_never_gave`.

**Lehre:** Eine Heuristik mit pauschalem Rückfall („sonst Body Armour“)
versteckt ihre Lücken. Gegen eine vollständige Liste prüfen, wenn es eine
gibt — hier die Basen aus RePoE.

## 110. pytest endete mit Code 127, obwohl alle Tests bestanden

**Symptom:** Die volle Suite meldete „2395 passed“, der Prozess endete
aber mit Code 127 (Git Bash). Auch der unveränderte Stand v0.29.0 tat
das. Peter: „ich habe immer ein ungutes Gefühl, wenn ein Fehlercode
zurückkommt ohne zu wissen woher und warum.“

**Spur:** 127 ist Git Bashs Übersetzung, nicht der echte Code. Über
PowerShell: **0xC0000409** — so beendet die Windows-C-Laufzeit einen
Prozess, der `abort()` aufruft (Git Bash machte vorher aus einer
Zugriffsverletzung 0xC0000005 dagegen 139). Jede Testdatei einzeln:
nur `test_main_window_helpers.py` endete so. Eine Mess-Erweiterung, die
nach jedem Test die laufenden `QThread`s zählt, zeigte EINEN Abruf-Thread
(`ApiWorker`), den `test_load_all_includes_special_tabs_despite_cache_entry`
laufen ließ — allein gestartet, endete genau dieser Test mit 127.

**Ursache:** Jedes `MainWindow` startet beim Aufbau seinen Abruf-Thread.
Die Tests halten ihn am Ende an (`worker.stop()`/`wait()`); dieser eine
nicht. Wird ein noch laufender `QThread` beim Beenden zerstört, bricht Qt
den Prozess hart ab — ohne Meldung, auch mit `-s` war keine zu sehen.

**Behoben:** Der Test hält den Thread an (Gegenprobe: danach Code 0).
Damit es nicht wieder unbemerkt passiert, prüft `tests/conftest.py`
nach jedem Test, ob ein Abruf-Thread weiterläuft, hält ihn an und lässt
den Test mit Namen fehlschlagen.

**Lehre:** Ein Exit-Code ungleich 0 bei grünen Tests ist ein Befund,
keine Eigenheit. Unter Git Bash den echten Code über PowerShell
(`$LASTEXITCODE`) holen, bevor man ihn deutet.

## 111. Mods ohne natürliche Leiter zählten im Vergleich nichts

**Symptom:** Beim Prüfen des Vergleichs mit dem angelegten Teil (§4.68)
an Peters Old-Fächern zählten Mods, auf die es ihm ankommt, gar nicht:
„+19% to Fire and Chaos Resistances“ und an seinem Helm „+2 to Level of
Socketed AoE Gems“ samt „9% increased Area of Effect“.

**Ursache, und eine falsche Annahme vorweg:** Vermutet war, die
Chaos-Doppelresistenz stehe in RePoE mit zwei Werten und falle deshalb
aus den Leitern (die nur Mods mit einem Wert aufnehmen). Nachgesehen: Sie
ist EIN Wert (`fire_and_chaos_damage_resistance_%`), rollt aber nie
natürlich — es gibt sie nur von der Werkbank (Domain `crafted`) und als
enthüllten Veiled-Mod (`unveiled`). Die Leitern kennen beides nicht. Bei
Werkbank-Mods stehen in RePoE alle `spawn_weights` auf 0; auf welchen
Teilen sie gehen, steht erst in den Werkbank-Rezepten. Der AoE-Helm-Mod
ist ein Veiled-Mod mit ZWEI Werten (Area of Effect 8–10 % und +2 AoE-Gem-
Level), den das Spiel als zwei Zeilen zeigt.

**Behoben:** Eine zweite Tabelle neben den Leitern (`Knowledge._extra`),
je Identität ohne Kategorie, nur als Bezugswert für den Vergleich:
Werkbank, Veiled, Eldritch- und Corrupted-Implicits, Essenzen,
Einfluss-Mods; bei mehreren Werten jeder einzeln. Nicht in die Leitern:
Die guten Funde fragen „ist das die oberste natürliche Sprosse?“, und
eine Werkbank-Sprosse darin hätte diese Frage verfälscht. Gegen den alten
Stand an den echten RePoE-Daten geprüft: 872 Leitern, alle gleich.

**Lehre:** Eine Vermutung über die Daten vor dem Umbau an den Daten
nachsehen — hier hätte der geplante Umbau (Mods mit zwei Werten in die
Leitern) das Problem nicht gelöst.

## 112. Ziehen und Ablegen lässt sich offscreen nicht testen

**Symptom:** Ein Test, der einen Listeneintrag mit `QTest` zieht (§4.69),
änderte nichts. `startDrag` lief an, kehrte aber sofort zurück, noch vor
der nächsten Mausbewegung.

**Ursache:** Auf der Plattform `offscreen` bricht jedes Ziehen sofort ab.
Ein selbst gebautes `QDropEvent` hilft nicht: Seine `source()` kommt vom
laufenden Zug und ist dann leer, und Qts eigenes Verschieben in der Liste
(`InternalMove`) verlangt sie.

**Gelöst:** Die Liste verschiebt beim Ablegen selbst (`_WishList.
dropEvent`, `drop_row`, `move_row`), prüfbar mit einem Ersatz-Ereignis.
Zwei Dinge dabei: nicht `MoveAction` melden, sonst löscht Qt nach dem Zug
die gezogene Zeile; und erst nach dem Zug verschieben (`singleShot(0)`),
weil sich die Liste darauf neu füllt. Anfassen und Ziehen selbst bleiben
Handprobe.

**Nebenbei:** Die neuen Tests ließen ein gezeigtes Fenster offen. Im
vollen Lauf fiel danach `test_moving_the_mouse_marks_the_bar_of_the_tooltip`
(XP-Graph): Das Fenster lag darüber und fing die Mausbewegung ab. Tests,
die ein Fenster mit `show()` zeigen, schließen es auch.

## 113. „+21% to [PlayerItemRarity|Item Rarity]“ auf den Items

**Symptom:** Mod-Zeilen zeigten interne Schlüssel in eckigen Klammern.

**Ursache:** Seit Covens of Umbra (3.30) liefert die API Verweise auf
Begriffserklärungen im Text: `[Schlüssel|Anzeige]` oder `[Anzeige]`. In
Peters Cache rund 4700 Stellen, nicht nur Rarity: `[Blind]`,
`[Onslaught]`, `[Thread|Threads]`, `[AtlasDropScaling|Atlas Drops]` (als
Eigenschaft), `[Haste::21|Haste]`. RePoE schreibt sie genauso. Das
Programm kannte bis dahin nur spitze Klammern.

**Folgen über die Anzeige hinaus:** Das Mod-Album führte 188 Mods doppelt,
einmal je Schreibweise. Und bei Schlüsseln mit Zahl (`Haste::21`) zählte
diese als zweiter Wert der Zeile.

**Behoben:** `models.strip_links`, aufgerufen in `strip_display_markup`
(und damit auch in `markup_segments`) und `ItemProperty.display_text`, dazu beim Bau der
Tier-Leitern. Der Cache behält GGGs Fassung. Das Album (Aufbau 10) räumt
beim Laden auf, legt gleichnamige Einträge zusammen und behält den alten
Stand als `.pre-v10.json`. Trockenlauf an Peters Album: 6645 → 6457
Einträge, 268 121 Sichtungen und 63 978 Tier-Belege unverändert; die 872
Leitern bleiben 872. Die Sperre gegen Schrumpfen gilt weiter, nur um die
zusammengelegten Einträge gelockert. Gegenprobe: 9 Sabotagen, gefangen.

## 114. 1,99 Mrd. XP/h nach einem GGG-Ausfall

**Symptom:** Peter, 2026-12-18 16:10: XP/h 1,99 Mrd., ein einzelner
Ausreißer im Graphen. Kurz davor fehlten im Inventar elf Items.

**Ursache:** GGG antwortete ab 16:06:14 mit HTTP 502. Der erste gelungene
Abruf um 16:08:52 trug noch den Stand von etwa 16:06:31 (22 Items statt
33). Das Programm behandelte ihn als "jetzt": +4,8 Mio. über 236 s
Kampfzeit. Der echte Stand kam um 16:10:03. Seine +6,4 Mio. aus
zweieinhalb Minuten in der Mine landeten auf den 12 s Kampfzeit seit
16:08:52. Einem gelieferten Stand sieht man nicht an, dass er veraltet
ist.

**Behoben:** `MainWindow._merge_after_outage`. Meldet der Worker "offline"
(`offline_changed(True)`, jeder 5xx oder Netzfehler), gilt der nächste
XP-Abschnitt als unsicher. Er wird mit dem folgenden zu einem Abschnitt
zusammengelegt: Zuwachs gesamt durch Kampfzeit gesamt. Für dasselbe
Beispiel ergibt das 11,2 Mio. über 251 s, also 160 Mio./h, statt 73,6
Mio./h und 1,99 Mrd./h. War auch der zusammengelegte Abschnitt gestört,
wartet er wieder. Die Zonen-Tabelle bekommt nur sichere Abschnitte
gutgeschrieben, sonst zählte derselbe Zuwachs doppelt. Gegenprobe: 6
Sabotagen, alle gefangen.

## 115. Nach einem 502 fragte der Hintergrund nicht mehr ab

**Symptom:** Peter, 2026-12-18: "sehr lange als Offline da gestanden, bis
ich einen manuellen Refresh gemacht habe". Sein Log: Bis 17:52:25 alle
14 s ein Abruf, um 17:52:38 ein 502 auf den stillen Charakter-Abruf, dann
sechs Minuten lang keine einzige Anfrage, bis zu seinem Klick um
17:58:37. Um 15:33 dasselbe, bis ein Zonenwechsel um 15:37:40 einen
Abruf auslöste.

**Ursache:** Der taktende Modus schickt den nächsten Job erst, wenn der
vorige gemeldet hat, dass er durch ist (`_refresh_mode_pending`). Erfolg
meldet das über die Lade-Signale, ein normaler Fehler über `job_error`.
Ein stiller Job, der an "GGG nicht erreichbar" scheitert, unterdrückt
`job_error` aber absichtlich (§4.12, sonst überschriebe er das Banner) und
meldete damit gar nichts. Die Kette wartete auf eine Antwort, die nie
kam. Am 2026-08-13 lief der Auto-Modus bei einer Wartung noch durch: Er
hatte damals einen eigenen 40-s-Timer. Seit er am 2026-08-21 über
dieselbe Kette taktet wie Single und Stash, fehlte der Weg.

**Behoben:** Neues Worker-Signal `silent_job_failed`, nur für stille Jobs
mit Konnektivitätsfehler. `MainWindow._on_silent_job_failed` gibt die
Kette frei, der nächste Takt zählt ab dem Fehlschlag, also kein
Sofort-Retry. Gegenprobe: ohne Verdrahtung und ohne `emit` fällt je
ein Test.
## 116. crash.log meldete Abstürze, die es nicht gab

**Symptom:** Code-Prüfung 2026-12-19: In Peters `crash.log` standen 59
Starts, 22 davon mit "Windows fatal exception" (16 × `0x8001010d`, 6 ×
`0x80040155`) und dem Stack aller Threads. Das Programm lief danach jedes Mal normal weiter
(die Sitzung von 22:52 lief noch, als die Meldung gelesen wurde). Die
README bittet Nutzer, genau diese Datei an Fehlerberichte zu hängen.

**Ursache:** `faulthandler` (#101) hängt sich unter Windows in die
strukturierte Ausnahmebehandlung und meldet jede Ausnahme mit gesetztem
Fehlerbit, auch eine, die Windows oder COM selbst gleich darauf abfängt.
`0x8001010d` ist `RPC_E_CANTCALLSYNC`, `0x80040155`
`REGDB_E_IIDNOTREG` — beides COM-Meldungen. Abschalten lässt
sich das nur ganz, nicht für einzelne Codes.

**Behoben:** Nicht die Meldung filtern, sondern das saubere Ende
erkennen (`services/crash_log.py`). Jede Sitzung schreibt in eine eigene
Datei `crash-session-<Zeit>-<PID>.log`; ein sauberes Ende schaltet
`faulthandler` ab und löscht sie. Was beim nächsten Start noch liegt, war
kein sauberes Ende und wandert nach `crash.log`; eine Datei mit nur der
Kopfzeile bekommt den Hinweis, dass das Programm von außen beendet wurde
(Task-Manager, Herunterfahren). Eine zweite Instanz hält ihre Datei
offen, und Windows lässt eine fremd geöffnete Datei nicht löschen —
deshalb erst löschen, dann übernehmen: So bleibt die Datei der laufenden
Instanz liegen, ohne Prozessnummern prüfen zu müssen. In Peters Datei
blieb nur der echte Absturz vom 2026-12-11 21:45 (Zugriffsverletzung,
#102); die übrigen 58 Starts sind gelöscht. Gegenprobe: 4 Sabotagen,
alle gefangen.

## 117. Kein Tooltip, während das Spiel den Fokus hat

**Symptom:** Peter, 2026-12-19, beim Spielen: "Ich habe im angefügten
Truhenfach keinen Tooltip bekommen" — der neue Lage-Tooltip (§4.72)
blieb über Icon und Position aus. Das Model lieferte ihn: mit einer
Kopie seines echten Caches in einem echten Hauptfenster erschien er.

**Ursache:** Qt startet den Tooltip-Zeitgeber bei einer Mausbewegung nur,
wenn das Fenster aktiv ist oder `Qt.WA_AlwaysShowToolTips` trägt. Neben
dem Spiel hat PoE den Fokus, PoE-VIEW2 ist fast nie das aktive Fenster —
damit fielen dort ALLE Tooltips aus, nicht nur der neue. Ein von Hand
geschicktes `QHelpEvent` zeigt den Tooltip trotzdem; deshalb fiel es in
den Proben nicht auf. Nachstellen lässt es sich offscreen nur mit
`QTest.mouseMove` (ein selbst geschicktes `QMouseEvent` startet den
Zeitgeber auch im aktiven Fenster nicht).

**Behoben:** `WA_AlwaysShowToolTips` am Hauptfenster. Test: ein zweites
Fenster aktiv, `QTest.mouseMove` über die Position-Zelle, der Tooltip muss
erscheinen. Gegenprobe: ohne das Attribut fällt er. Das Zonen-Fenster
hat das Attribut ebenfalls. Lab und Baum haben es bewusst nicht: Dort
stehen in den Qt-Tooltips nur Erklärungen (Peter, 2026-12-19). Die
Knoten-Infos im Baum zeigt `tree_graph` selbst über `QToolTip.showText`,
sie hängen nicht daran.

Zwei Stolpersteine des Tests, beide nur im vollen Lauf: Frühere Tests
lassen modale Fenster offen (`QProgressDialog`, `WelcomeDialog`), die
die Maus für alle anderen Fenster sperren — der Test blendet sie vorher
aus. Und nach `QTest.mouseDClick` hält QTest die linke Taste intern noch
für gedrückt; mit gedrückter Taste startet Qt keinen Tooltip. Ein
`QTest.mouseClick` ins andere Fenster setzt das zurück. Ein dritter kam
später dazu: ein Zeitgeber eines liegen gelassenen Delve-Fensters, der
mitten im Test ein Fenster öffnet (#122).

## 118. Testpreise in Peters echtem Preis-Cache

**Symptom:** In `%LOCALAPPDATA%\PoE-VIEW2\price-cache.json` standen am
2026-12-19 für "Standard" und "Hardcore" nur zwei Preise, "Exalted Orb"
zu 50,0 Chaos — der Wert aus `test_main_window_helpers.py`, mit der
Uhrzeit des letzten Testlaufs. Wer danach eine dieser Ligen öffnete, sah
bis zu sechs Stunden lang (Haltbarkeit des Caches) fast keine Preise.

**Ursache:** `price_cache._CACHE_FILE` war eine Modul-Konstante, beim
Import aus `config.APP_DATA_DIR` gebaut. Die Fixture in `conftest.py`
biegt `APP_DATA_DIR` erst danach um. Dieselbe Falle wie bei `LOG_DIR` und
`cache_backup`; die Regel stand schon in `CLAUDE.md`, geprüft hat sie
niemand.

**Behoben:** `_cache_file()` als Funktion, `ICON_CACHE_DIR` in der Fixture
mit umgebogen. `tests/test_isolation.py` sucht jetzt in ALLEN Modulen nach
Pfaden in den echten Ordner. Er importiert sie beim Sammeln: Erst im Test
geladen, bekämen sie schon den umgebogenen Ordner, und der Wächter sähe
nichts (bei der Gegenprobe aufgefallen).

## 119. Ein ganzer Testblock fehlte, aber nur manchmal

**Symptom:** `tools/run_tests.py` meldete ab und zu "2929 Tests
aufgezählt, 2872 gelaufen", der nächste Lauf war vollständig. Keine
Ausgabe, nur Rückgabewert 3221226505 (0xC0000409).

**Ursache:** Ein Test in `test_item_zoom.py` baut ein `QPixmap` ohne die
Fixture `qapp`. Ohne `QApplication` bricht Qt den Prozess hart ab. Im
normalen Lauf hat sie längst ein früherer Test angelegt; hier stand er
als ERSTER in seinem Block. Wo die Blöcke anfangen, hängt von der
Prozesszahl ab und die von der CPU-Last — daher "manchmal". Mit demselben
Block stürzte es 400 von 400 Mal ab.

**Behoben:** Eine Autouse-Fixture legt immer eine Anwendung an. Außerdem
nennt `run_tests.py` jetzt den Test, bei dem ein Block abgestürzt ist
(`crashed_at`).

**Lehre:** Bei "manchmal" zuerst genau die fehlgeschlagene Aufteilung
wiederholen, nicht die verdächtigen Tests: 84 Wiederholungen der gerade
geänderten Tests hatten nichts gezeigt.

## 120. `/kills`-Gong in der Stadt, wenn Spiel und Programm zugleich starten

**Symptom:** Peter, 2026-12-21: "Gerade ist der Kills-Gong beim Einloggen
gekommen, Karui Shores. Das ist ne Stadt."

**Ursache:** Der Zonen-Beobachter liest ab dem Dateiende, das er beim
Start vorfindet. Das Spiel schreibt die Gebiets-Kennung
(`Generating level 69 area "2_11_endgame_town"`, Byte 15.164.001) knapp
eine Sekunde vor "You have entered Karui Shores" (Byte 15.164.903). Die
Startposition lag mit Byte 15.164.622 genau dazwischen. Der Beobachter
kannte den Namen, aber keine Kennung, und ohne Kennung gilt eine Zone
absichtlich als Kampfzone (`is_rest_area("")`).

**Behoben:** `ZoneWatcher._read_back` übernimmt beim Start Kennung,
Level, Seed und Instanz aus den letzten 64 KB vor der Startposition
(2,7 ms auf Peters 15-MB-Log). Getestet mit genau dieser Lage und am
Hauptfenster mit echtem Beobachter: kein Gong.

**Lehre:** Ein Wert, der "aus der Zeile davor" kommt, braucht beim
Start ebenfalls die Zeile davor. Wer ab dem Dateiende liest, schneidet
sonst Paare auseinander.

## 121. RePoE benannte die Juwel-Domain um, Juwelen hatten keine Leitern mehr

**Symptom:** Peter, 2026-12-21, mit einem Cobalt Jewel ("7% increased
maximum Life", "3% increased Cast Speed with Cold Skills", "9% increased
Damage", "10% increased Damage over Time"): "das kann ich so in der
Prio-Liste nicht konfigurieren". Keine der vier Zeilen stand in der
Auswahl der neuen Jewel-Liste.

**Ursache:** `mod_knowledge` nahm Juwel-Mods aus den Domains `misc` und
`abyss_jewel`. Der aktuelle RePoE-Export nennt die gewöhnlichen Juwelen
`jewel` (780 Mods), `misc` kommt gar nicht mehr vor. Die Datenbank kannte
für Juwelen nur noch die 76 Abyss-Mods. Aufgefallen ist es erst mit der
Jewel-Liste; die Tier-Balken an normalen Juwelen fielen seit der
Umbenennung still auf eigene Sichtungen zurück.

**Behoben:** `_JEWEL_DOMAINS` enthält `jewel` (und weiter `misc` für ältere
Stände). Danach 194 Juwel-Mods, alle vier Zeilen mit Leitern, die den
Spannen im Tooltip entsprechen (5–7, 3–5, 8–10, 10–12). Cluster
(`affliction_jewel`) bleiben draußen.

**Lehre:** Eine Kategorie, die nach einem Daten-Update plötzlich deutlich
weniger Einträge hat, fällt nirgends auf. Bei Fremddaten nach den Werten
fragen, die man erwartet (gibt es noch "misc"?), nicht nur danach, ob das
Laden klappt.

## 122. Ein liegen gelassenes Delve-Fenster nahm einem späteren Test den Tooltip

**Symptom:** `test_tooltips_show_while_another_window_is_active` (#117) fiel
mit FAILED und einem ERROR im Teardown, wenn `test_zone_watcher.py`,
`test_delve_ocr.py`, `test_delve.py` und `test_main_window_helpers.py` in
EINEM pytest-Prozess liefen. Allein und mit `tools/run_tests.py` war er
grün. Schon auf c90948f so, also älter als die Änderungen vom 2026-12-21.

**Gesucht:** Durch Halbieren. Aus den Delve-Dateien reicht genau ein Test,
`test_the_ring_holds_back_without_full_supplies[vorrat0-…]`. Von den
Helfer-Tests reicht jeder beliebige Block von etwa zehn Tests, einer
allein nicht: Sie dienen nur als Wartezeit. Mit 6 s Pause statt der
Helfer-Tests fällt der Tooltip-Test jedes Mal, mit einem
`processEvents()` am Ende der Pause nie.

**Ursache:** Der Delve-Test klickt den Ring mit eingeschaltetem `/kills`.
Damit startet `_antwort_fehlt` (5 s, „No answer to /kills“). Das Fenster
wird im Test nie gezeigt, also kommt sein `hideEvent` nie, das im
Programm alle Zeitgeber anhält. Es lebt nach dem Test weiter. Die
Helfer-Tests drehen die Ereignisschleife kaum, deshalb feuert der längst
überfällige Zeitgeber erst im Tooltip-Test, der als erster eine Weile
`processEvents()` ruft. Dort öffnet er eine `Notice`. Offscreen wird sie
trotz `WA_ShowWithoutActivating` das aktive Fenster, danach kam kein
Tooltip mehr. Das Ausblenden aller offenen Fenster am Testanfang (#117)
hilft dagegen nicht, weil die Notice erst danach aufgeht. Den genauen
Weg in Qt ließ ich offen: Schon ein App-weiter Event-Filter zum
Mitschreiben verschob die Aktivierungen so, dass der Fehler verschwand.
Nachgestellt mit einem schlichten `QWidget` erschien der Tooltip trotz
aktiver Notice.

**Behoben:** Die Autouse-Fixture `_kein_delve_zeitgeber_bleibt_laufen` in
`tests/conftest.py` hält nach jedem Test alle Zeitgeber von `DelveWindow`,
`CursorRing` und `Notice` an und blendet sie aus. Das ist dasselbe Muster
wie bei den Abruf-Threads (#110), hier aber ohne Fehlschlag: Viele
Delve-Tests bauen ein Fenster nur, um es abzufragen. Am Programm ändert
sich nichts, dort hält `hideEvent` die Zeitgeber beim Schließen
an. Zusätzlich räumt der Tooltip-Test in `finally` auf. Sonst meldete
conftest nach seinem Fehlschlag noch einen weiterlaufenden Abruf-Thread,
und das lenkt von der Ursache ab.

Test: ein Paar in `test_delve.py`. Der erste Test lässt ein Fenster mit
laufendem `/kills`-Zeitgeber liegen, der zweite prüft, dass Zeitgeber und
Notice danach still sind. Läuft der zweite ohne den ersten, überspringt
er sich. Gegenprobe ohne die Fixture: Der zweite fällt, und ebenso die
Reproduktion (Ring-Test, 6 s Pause, Tooltip-Test).

**Lehre:** Ein Zeitgeber eines Fensters, das ein Test nur baut, ist nach
dem Test nicht vorbei. Er feuert beim nächsten Test, der die
Ereignisschleife dreht. Welcher Test das ist, hängt davon ab, wie lange
die Tests dazwischen brauchen, und im parallelen Lauf sind es andere
Tests. Das ist dieselbe Familie wie #112 (offenes Fenster fängt die Maus),
nur zeitversetzt.

## 123. Edge vergisst Fenstergröße und -lage, wenn es schon läuft

**Symptom:** `msedge --app=<Adresse> --window-size=480,900
--window-position=200,100` öffnete auf Peters Rechner ein Fenster mit
1149×1420 an 92,10, also mit Edges eigener gemerkter Größe (Edge 159,
2026-12-23, gemessen mit `GetWindowRect`).

**Ursache:** Edge läuft bei Peter immer (acht Hintergrundprozesse). Ein
neuer Aufruf startet keinen Browser, sondern reicht die Adresse an den
laufenden Prozess weiter, und der wertet die Fensterschalter nicht aus.
Dasselbe passiert im eigenen Profil, sobald dort schon ein Fenster offen
ist: Das zweite Fenster landete auf dem Platz des ersten statt an der
bestellten Stelle.

**Behoben** (`ui/compact_browser.py`, ARCHITEKTUR §4.78): eigenes
`--user-data-dir` unter `APP_DATA_DIR`, damit ein eigener Prozess
startet, der die Schalter einhält. Für jeden neuen Link wird das alte
Fenster geschlossen und das Ende seines Prozesses abgewartet (0,2 s),
erst dann wird neu gestartet. Probe dazu: Fenster öffnen, von Hand
verschieben, nächsten Link öffnen, und das neue Fenster muss an der
verschobenen Stelle stehen. Mit echtem Edge nachgemessen, 0,35 s für den
Wechsel.

## 124. Edge meldete das eigene Profil mit Peters Microsoft-Konto an

**Symptom:** Beim ersten Test des schmalen Edge-Fensters (#123) gingen
neben der Wiki-Seite normale Browserfenster mit den Willkommensseiten von
Peters Add-ons auf (Adblock Plus, Bitwarden). Peter: "Außerdem werden alle
Addons nochmal aktiviert. Ist das normal?"

**Ursache:** Edge meldet ein neues Profil von selbst mit dem Konto an,
mit dem Windows angemeldet ist ("implicit sign-in"), und schaltet die
volle Synchronisierung ein. In `Default/Preferences` des Profils standen
danach `account_info` und `sync.has_setup_completed: true`, mit
Erweiterungen, Passwörtern, Favoriten, Tabs und Verlauf. Die
synchronisierten Add-ons installierten sich und öffneten ihre Seiten.

**Gemessen** (Edge 159, je ein Wegwerf-Profil, 20 s gewartet):
`--disable-sync --disable-extensions` ergab keine Synchronisierung und
keine Add-ons, aber weiter angemeldet. `--guest` und `--inprivate` waren
ebenso angemeldet, nur das Fenster nicht. Mit
`--disable-features=msImplicitSignin` blieb das Profil abgemeldet, auch
nach 45 s. Die ähnlich klingenden Namen `msEdgeImplicitSignIn` und
`EdgeImplicitSignin` wirken nicht.

**Behoben** (`ui/compact_browser.py`, ARCHITEKTUR §4.78): Mit allen drei
Schaltern gestartet. Weil der Feature-Name nicht dokumentiert ist und
sich mit einer Edge-Version ändern kann, wird ein trotzdem angemeldetes
Profil vor dem nächsten Start verworfen (`signed_in`). Probe: Edge über
das Modul starten, 25 s warten, `signed_in()` muss False sein, und
`Default/Extensions` muss fehlen.

**Nachtrag:** Auf Peters Wunsch nach einem Werbeblocker ist
`--disable-extensions` wieder weg (ARCHITEKTUR §4.78). Ohne
Synchronisierung kam trotzdem kein Add-on aus dem Konto (Wegwerf-Profil,
45 s); Add-ons installiert man über *Set up add-ons…* selbst.

## 125. Bild beim Hotkey: der zweite Klick landete auf dem Ring statt im Spiel

**Symptom:** Nach dem Umbau "ein Bild beim Hotkey" (ARCHITEKTUR §Delve, Das
Bild beim Drücken der Taste) startete der Doppelklick keine Delve mehr.
Peter: "Der Doppelklick funktioniert nicht mehr". Im Delve-Speicher stand
um 15:06:53 der Knoten richtig (Tiefe 95, Kosten 358, Vorrat voll), in der
Client.txt danach aber kein neues `Delve_Main`-Gebiet: Der zweite Klick
kam im Spiel nicht an.

**Ursache:** Vorher war das Bild beim Doppelklick noch nicht gelesen und
wurde erst danach eingetragen. Jetzt war es schon fertig, und der erste
Klick trug es in `mousePressEvent` sofort ein — samt `refresh()` des
ganzen Delve-Fensters (Tabelle, Graphen, Karte). Solange das lief, kam das
Loslassen nicht dran, der Ring blieb sichtbar, und der schnelle zweite
Klick traf ihn statt das Spiel. Die Tests sahen es nicht: Offscreen ist
`refresh()` schnell, und `QTest.mouseClick` wartet ohnehin aufeinander.

**Behoben:** Eingetragen wird nur noch nach dem Loslassen
(`_nach_dem_klick`, per `QTimer.singleShot(0)`), wenn der Ring schon weg
ist. Kommt das Bild erst zwischen Drücken und Loslassen an, wartet es
ebenfalls aufs Loslassen (`_Druck.losgelassen`). Test: Beim Eintragen muss
der Ring unsichtbar sein, und im Klick selbst darf nichts eingetragen
werden.

**Lehre:** In einem Maus-Ereignis, das ein Fenster verschwinden lassen
soll, nichts Teures tun. Alles Weitere nach dem Loslassen.

## 126. Flares und Dynamit blieben ungelesen, weil die Zahl am Bildrand stand

**Symptom:** Nach dem Kauf eines vierten Dynamit-Platzes zeigte das Schild
neben dem Ring kein Dynamit mehr (Peter, 2026-12-24: "Habe jetzt 4/4, aber
eine Anzeige neben dem Ring gibt es nicht mehr für Dynamite"). Auf dem
Bild stand "4/4" gut lesbar.

**Ursache:** Die Windows-Texterkennung lieferte für den Ausschnitt in
sieben von acht Versuchen gar nichts, einmal "414". Für die Abstimmung
(zwei Stimmen) reichte das nicht. Die Zahl steht ganz rechts im
70-px-Ausschnitt; Schrift am Bildrand erkennt Windows schlecht (dasselbe
wie bei der Sulphite-Säule, `_mit_rand`). Bei "3/3" ging es knapp gut. An
allen 20 aufgehobenen Bildern nachgezählt: Ohne Rand blieben dort auch
viermal die Flares ungelesen — unbemerkt, weil dann eben keine Warnung
kam.

**Behoben:** `read_supplies` gibt jedem Versuch einen dunklen Rand
(`_mit_rand`). Danach 20 von 20 Bildern vollständig, gleiche Werte, 63 ms
statt 54. Seither hebt der Ring ein Bild auch dann auf, wenn nur eins von
Flares und Dynamit gelesen wurde, und das Schild zeigt "?" statt die
Zeile wegzulassen.

## 127. Liga-Auswahl im Atlas sprang nach "Refresh" auf die erste zurück

**Symptom:** Im neuen Atlas-Fenster (§4.80) eine frühere Liga gewählt,
⟳ Refresh gedrückt — die Auswahl stand wieder auf der laufenden Liga.
Gefunden vom Test, bevor Peter es sah.

**Ursache:** Die Einträge trugen als Daten ein Tupel `(season, liga)`.
PySide6 gibt ein Tupel aus `currentData()` als **Liste** zurück, und
`findData(liste)` findet den Eintrag nicht wieder: `-1`, also Index 0.

**Behoben:** Die Daten sind ein Text `"season\tliga"`, aufgetrennt beim
Zeigen.

**Lehre:** In `QComboBox`-Daten nur einfache Werte (Text, Zahl) ablegen,
wenn man sie mit `findData` wiederfinden will.

## 128. Maximiertes Edge-Fenster kam bildschirmgroß, aber nicht maximiert wieder

**Symptom (Peter, 2026-12-26):** Das Nachschlage-Fenster merkte sich
Größe und Zustand nicht passend. In den Einstellungen stand
`-4008,398,1456,1296`: der ganze Bildschirm samt den 8 Pixeln Rand, die
ein maximiertes Fenster übersteht.

**Ursache:** Gemerkt wurde nur `GetWindowRect`. Maximiert ist das nicht
die Größe des Nutzers, sondern der Bildschirm; der Zustand ging verloren.
Minimiert wäre es sogar -32000 gewesen.

**Behoben:** `IsZoomed` und, wenn maximiert, die normale Größe aus
`GetWindowPlacement` (ARCHITEKTUR §4.78). Drei Fallen, gemessen:

- `rcNormalPosition` zählt ab dem Arbeitsbereich. Mit einer Taskleiste
  links oder oben fehlt deren Breite; ohne Ausgleich wanderte das Fenster
  bei jedem Öffnen um 82 Pixel.
- Der Ausgleich gehört zu dem Bildschirm, auf dem der normale Platz
  liegt, nicht zu dem, auf dem das Fenster maximiert ist.
- `--start-maximized` wirkt nicht neben `--window-size`.

**Lehre:** Fremde Fenster lassen sich messen, ohne jemanden zu stören:
ein eigener Desktop (`CreateDesktopW`, `STARTUPINFO.lpDesktop`,
`SetThreadDesktop`) zeigt nichts und nimmt keinen Fokus weg, hat aber
dieselben Bildschirme.

## 129. Roter Rahmen am Delve-Ring, obwohl alles aufgefüllt war

**Symptom (Peter, 2026-12-26):** "kurz einen roten Rahmen bekommen, obwohl
ich restocked bin, und konnte mich porten". Rot war der Hinweis ("your
Sulphite was not read"), nicht die Sperre.

**Ursache:** Drei verschiedene, gefunden an den aufgehobenen Bildern.

- Bei offenem Inventar hängt die Karte nicht in der Mitte des Fensters,
  sondern 443 Pixel weiter links. Alle festen Stellen gingen daneben. Der
  schlimmere Teil fiel nicht auf: Ohne gelesenen Vorrat warnt der Ring
  auch bei leeren Flares nicht.
- Oben rechts scheint die Spielwelt durch. Vor hellem Gestein las Windows
  das Sulphite nicht, auch bei geschlossenem Inventar (dreimal am
  2026-12-24).
- "Depth:" kam in beiden Größen als "DE" und "TH:" an. Der Hinweis war
  grün und sagte "no node under the mouse", der Knoten fehlte.

**Behoben:** Die Lage kommt aus der Überschrift (`chart_middle`), das
Sulphite notfalls von der Säule auf der Karte, und steht "Sulphite" im
Bild, folgt ein Blick in doppelter Größe. Danach an allen 20 Bildern das
richtige Sulphite (vorher 16); kein vorher gelesener Wert hat sich geändert.

**Lehre:** Ein Hinweis, der nur die Farbe wechselt, wird als Sperre
gelesen. Und eine feste Stelle im Fenster braucht einen Beleg im Bild,
dass dort wirklich das steht, was man erwartet.

## 130. Unerreichbarer Delve-Knoten hieß "already visited"

**Symptom (Peter, 2026-12-26):** "Wenn ich einen Node anklicke, der nicht
direkt erreichbar ist, wird dieser als 'already visited' angezeigt".

**Ursache:** Ein Tooltip mit "Depth" und "Monster Level", aber ohne "Cost"
galt als besuchter Knoten. Ohne Kosten ist aber auch einer, zu dem noch
kein Weg führt. Nebenbei wanderte der Standort auf der Mini-Karte dorthin.

**Behoben:** Es zählt der gelbe Weg am Knoten (`delve_map._verbunden`). An
29 Bildern: alle 16 besuchten erkannt, von 13 unbesuchten 11 als solche,
zwei unklar, keiner falsch. Bei "unklar" nennt der Hinweis beide
Möglichkeiten, und das Bild wird aufgehoben.

**Nachtrag, selber Tag:** Geprüft war das nur an erreichbaren Knoten; von
einem unerreichbaren gab es kein Bild. Peters fünf Klicks darauf kamen alle
als "unklar" heraus: Um einen unerreichbaren Knoten legt das Spiel beim
Zeigen gar keinen Ring, und ohne Ring hatte ich nichts behauptet. Jetzt
genügt es, wenn der Tooltip an seinem Platz steht (nicht am Rand des
Fensters, nicht unter einem besuchten Knoten). Alle fünf richtig, die 16
besuchten unverändert.

**Lehre:** Fehlt ein Merkmal, beweist das nur, was fehlt, nicht den ersten
Grund, der einem dazu einfällt.

## 131. "Haunted Remains, Abyssal Depths" kam als "Remains" in die Delve-Liste

**Symptom (2026-12-24 bis 2026-12-26):** Im Biom Abyssal Depths fehlte
immer das Biom und das erste Wort des Knotens: "Remains", "Vault",
"Cavity". Damit fehlten auch Azurite-Symbol und Boss, und jeder Klick
hob ein Bild von 5 MB auf.

**Ursache:** Der Name steht über "Depth:", gesucht als erstes Wort, das
mit "dept" beginnt. Das war "DEPTHS" im Biom; was links davon oder auf
derselben Höhe steht, zählt nicht zum Namen. Zweiter Fall: Zwischen Biom
und "Depth:" kam eine einzelne "1" an, galt als letzte Zeile und
verdrängte den Knoten ("Fungal Caverns").

**Behoben:** "Depth:" muss seine Zeile beginnen. Zeilen, die kein Name
sein können, fallen weg, bevor die letzten zwei gezählt werden, und ein
vollständiger Name schlägt einen halben. An allen 29 Bildern mit Tooltip
stimmt der Name.

**Lehre:** Ein Suchwort gegen alle Werte prüfen, die daneben stehen
können. Die Biome waren bekannt.

## 132. Hinweis am Delve-Ring zeigte erst den vorigen Text

**Symptom (Peter, 2026-12-26):** "wird zuerst noch der alte dargestellt und
dann sichtbar durch den neuen ersetzt".

**Ursache:** Qt malt ein Fenster erst, wenn die Ereignisschleife wieder
läuft. Nach dem Hinweis baut sich aber das Delve-Fenster neu auf. Stand der
vorige Hinweis noch, sprang er mit altem Text an die neue Stelle und blieb
so lange stehen (gemessen: auch 200 ms später noch das alte Bild).

**Behoben:** Durchsichtig stellen, Text setzen, zeigen, sofort malen
(`delve_ring.paint_now`), dann sichtbar machen; zusammen rund 6 ms.
`repaint()` allein genügt nicht: Nach `show()` malt Qt erst, wenn Windows
WM_PAINT geschickt hat, und das erzwingt `UpdateWindow`.

**Falle beim Messen:** `PrintWindow` stößt selbst ein WM_PAINT an, und das
alte Verhalten sah damit richtig aus. `BitBlt` vom Fenster tut das nicht.

## 133. Eigene Edge-Erweiterung war nur beim ersten Start da

**Symptom (2026-12-26, beim Bauen):** Die mit `--load-extension`
mitgegebenen Menüeinträge erschienen in einem frischen Profil, ab dem
zweiten Start nie wieder.

**Ursache:** Ist im Profil der Entwicklermodus aus, schaltet Edge (159)
Erweiterungen von der Platte beim nächsten Start ab. In `Secure
Preferences` steht dann `disable_reasons: [16777216]`. Es sah nach einem
Fehler im Skript aus; `onStartup`, eine neue Versionsnummer und ein neuer
Ordner je Start änderten aber nichts.

**Behoben:** Die Einstellung legt der Nutzer einmal selbst um, vorher
geben wir die Erweiterung nicht mit. Danach über drei Starts geprüft, mit
echtem Klick auf den Eintrag und ohne Hinweisfenster von Edge.

**Lehre:** Was im frischen Profil klappt, ein zweites und drittes Mal
starten. Und nach der Begründung im Profil sehen, bevor man rät.

## 134. Edge zeigte nach einer Änderung weiter das alte Menü

**Symptom (Peter, 2026-12-26):** "auf PoE-Lab funktioniert es nicht" — im
Menü stand "Back" statt "View picture", obwohl die neue Fassung schon auf
der Platte lag und Edge damit gestartet war.

**Ursache:** Edge führt das Hintergrundskript aus, das es unter dieser
Kennung zuerst gesehen hat; die Kennung folgt aus dem Ordner. Eine neue
Versionsnummer änderte nichts, ein neuer Dateiname für das Skript
machte die Erweiterung ganz unbrauchbar.

**Behoben:** Der Ordner heißt nach dem Inhalt (`edge-menu-<Kennung>`), alte
räumt `write_menu_extension` weg.

**Lehre:** Alle Proben liefen mit frischem Profil. Was ausgeliefert wird,
auch über einen älteren Stand hinweg prüfen.

## 135. Delve-Taste tat nach einem späten Klick nichts mehr

**Symptom (Peter, 2026-12-26):** "gerade funktioniert der Hotkey nicht" —
Taste angemeldet, Spiel vorn, kein Fehler im Log, aber kein Ring.

**Ursache:** Nach einem Klick wartet der Ring mit `_verbraucht` darauf, dass
die Taste losgelassen wird; das prüft sein Takt. Im laufenden Programm
stand `_verbraucht` auf wahr und der Takt aus, und dann beendet `start()`
sich jedes Mal sofort. Dahin führt nur ein Weg: Der Ring war schon
gestoppt, und danach kam noch ein Mausklick bei ihm an. Vermutlich lag der
zweite Klick auf den roten Ring in der Warteschlange, während sich das
Delve-Fenster nach dem ersten neu aufbaute (beobachtet ist nur der
Endzustand).

**Behoben:** Ohne laufenden Takt nimmt der Ring keinen Klick an, und
`stop()` setzt alle Merker zurück.

**Werkzeug:** `sys.remote_exec(pid, skript)` (Python 3.14) führt ein Skript
im laufenden Programm aus. Damit ließ sich der hängende Zustand lesen,
ohne ihn durch einen Neustart zu verlieren. Vorher an einem
Wegwerf-Prozess testen, und das Skript nur lesen lassen.

## 136. Aus 9.702 Sulphite wurden 29.702

**Symptom (Peter, 2026-12-26):** In der Delve-Liste kosteten zwei Knoten
20.000 und 20.323 Sulphite.

**Ursache:** Hinter der Zahl oben rechts scheint die Spielwelt durch. Ein
blauer Kristall links daneben kam als "2" an, dreimal von vier Lesungen
mit Ergebnis. Mehrheit unter Lesungen DERSELBEN Stelle hilft dagegen
nicht, der Untergrund täuscht alle gleich. Die Zahl auf der Karte war
achtmal richtig, wurde aber nur gefragt, wenn oben rechts nichts ankam.

**Behoben:** `delve_ocr._beide_saeulen` vergleicht beide Stellen bei jedem
Bild. Bei Widerspruch gilt, was über beide mindestens doppelt so oft
gelesen wurde, sonst nichts. Von 91 aufgehobenen Bildern änderte sich
genau dieses eine, es kostet rund 50 ms je Bild im Hintergrund.

**Nicht einfach der Karte glauben:** Bei 17.160 verlor sie in fünf von acht
Lesungen die führende 1, und ein "I" eines Knotens davor machte aus 3.925
schon 13.925.

**Dasselbe beim Vorrat:** Hinter Azurite, Flares und Dynamit liegen Knoten
mit "I", "II", "III"; vor 2.504 lasen vier von acht Versuchen 12.504. Eine
zweite Stelle gibt es hier nicht, aber einen Helligkeitsunterschied: Ziffern
254, Durchscheinendes 93 bis 157. `_ohne_durchschein` deckt alles vor der
ersten weißen Ziffer ab. Bleibt die Zahl dann ungelesen, zählt das
unveränderte Bild: Heller Untergrund ohne "I" (98) ist nicht dunkler als
das schwächste "I". 528 nachgestellte Zahlen: vorher 5 falsch und 41
ungelesen, jetzt keine falsch und eine ungelesen; an den 91 echten Bildern
änderte sich nichts.

## 137. "?" statt der Flares: Windows ließ "11/12" aus

**Symptom (Peter, 2026-12-26):** Neben dem Delve-Ring stand manchmal "?"
statt des Vorrats.

**Ursache:** Nicht der Untergrund. Die Schrift ist gestochen scharf, aber
Windows erkennt drei senkrechte Striche und einen Schrägstrich nicht als
Wort: "11/12" und "11/14" fehlten auf fünf von neun Bildern in allen acht
Versuchen. Andere Größen und Schwellen helfen dagegen nicht verlässlich.

**Behoben:** Der eigene Ziffernvergleich, bisher nur für den Tooltip, liest
den Vorrat mit (`delve_digits.read_supply`). Fehlt eine Lesung, gilt die
andere, bei Widerspruch keine. Er ist strenger als im Tooltip: Ein weißer
Fleck, der kein Zeichen ist, macht die Zahl ungültig, sonst würde aus
11/12 mit verschmolzener erster Ziffer 1/12. Eine rote Null liest weiter
nur Windows. 93 Bilder in Originalgröße und noch einmal in 900, 1080, 1600
oder 2160 Zeilen: alle Lücken der Flares zu, keine Zahl anders als vorher,
kein Widerspruch.

**Zeit:** Eine Ziffer zu vergleichen dauert 4 ms, eine Ablesung wäre um 50
ms langsamer geworden. Das Spiel zeichnet Ziffern pixelgleich, deshalb
merkt sich `_digit` die Ergebnisse; gemessen bleiben etwa 2 ms.

**Nebenbei gefunden:** Bei offenem Inventar OHNE Karte rückt die Säule oben
rechts um 886 Pixel nach links (bei 1440 Zeilen). Ob es offen ist, sagt
die Überschrift "Inventory" im selben Streifen, den `chart_middle` ohnehin
liest. Bislang an einem einzigen Bild geprüft.

## 138. Suche nannte das falsche Truhenfach

**Symptom:** In der liga-weiten Suche und unter "All Tabs" stand in der
Spalte Position eine zu hohe Nummer, etwa #145 statt #94. In den
Ansichten einzelner Fächer stimmte sie. Aufgefallen ist es erst beim Bau des
Kingsmarch-Fensters, das dieselben Zahlen zeigt.

**Ursache:** `_league_wide_items` zählte die ladbaren Einheiten durch
(`enumerate(self._leaf_stashes)`). Map- und Unique-Tab bestehen dort aus
vielen Sektionen, in der Truhenleiste sind sie ein Fach. In Covens waren 142
von 145 Einheiten falsch beziffert, in Standard 1227 von 1238. Der Docstring
behauptete, die Zahl komme aus `_tab_positions`.

**Behoben (2026-12-26):** Sie kommt jetzt wirklich von dort, wie überall
sonst. Sektionen tragen die Nummer ihres Fachs.

## 139. Nach "Log out" waren Atlas und Delve leer

**Symptom:** Peter, 2026-12-27, beim Login-Test: "Atlas und Delve
funktionieren noch nicht im Offline-Modus". Der Atlas meldete "No atlas
points yet", Delve zeigte Ausflüge aller Ligen, aber weder Ablesungen noch
XP und keine Mine. Nach einem Start ohne Anmeldung ging beides.

**Ursache:** `_on_logout_clicked` leerte den Speicher und setzte
`_account_name` auf "". Alles, was seine Daten je Konto ablegt, legte still
neue Dateien `…-unknown.json` an, und ohne Charaktere hatte kein Zeitpunkt
eine Liga. Die Zonen-Tabelle traf es genauso, seit es sie gibt.

**Behoben:** "Log out" entfernt nur noch das Token (ARCHITEKTUR §4.24).

**Wie vermeiden:** "Offline" hat vier Wege: Start ohne Anmeldung, Token
abgelaufen, GGG nicht erreichbar, selbst abgemeldet. Ein Fenster, das ohne
API auskommt, muss in allen vieren dasselbe zeigen.

## 140. XP-Verlauf: beim Kontowechsel vermischt, beim Offline-Start gelöscht

**Symptom:** Keins gemeldet, beide beim Bau der Konto-Pfade (ARCHITEKTUR
§4.90) im Code gefunden.

**Ursache:** `_persist_xp_history` schreibt die ganze Datei neu, aber nur mit
dem, was in `_xp_watch` steht.

- Beim Kontowechsel blieb `_xp_watch` stehen. Der erste Abruf des neuen
  Kontos schrieb die Charaktere des alten in dessen Datei. Die eingelesenen
  Kopien (`_restored_xp_history`, `_last_seen`, `_outages`) blieben ebenso.
- War GGG beim Start nicht erreichbar, speicherte schon die Offline-Phase,
  bevor ein Charakter abgerufen war: `_xp_watch` leer, Verlauf weg. Ebenso
  verlor jeder Charakter seinen Verlauf, den man in einer Sitzung nicht
  öffnete.

**Behoben (2026-12-27):** Der Wechsel leert alle vier. Gespeichert wird,
was aus der Datei kam, ergänzt um das, was diese Sitzung weiß.

**Wie vermeiden:** Wer eine Datei ganz neu schreibt, muss vorher wissen, was
darin steht. "Noch nicht gelesen" ist nicht "leer".

## 141. "Zeigen ohne Fokus" gilt unter Windows nicht für maximierte Fenster

**Symptom:** Keins gemeldet, bei der nativen Probe zu §4.95 gefunden. Alle
Tests waren grün.

**Ursache:** `WA_ShowWithoutActivating` wirkt nur auf ein normales Fenster.

- Maximiert zeigt Qt es mit `SW_SHOWMAXIMIZED`, und das aktiviert immer. Einen
  Befehl "maximiert ohne Fokus" hat Windows nicht.
- Zusammen mit "minimiert" gewinnt das Attribut: Das Fenster erschien offen,
  hier also über dem Spiel.

**Behoben (2026-12-27):** Minimiert wird ohne das Attribut gezeigt; Qt nimmt
dann von sich aus `SW_SHOWMINNOACTIVE`. Beim Zeigen lehnt ein CBT-Hook für den
eigenen Thread jedes Aktivieren ab (`auto_open._no_activation`).

**Wie vermeiden:** Offscreen kennt keinen Fokus. Wer dem Spiel nichts
wegnehmen darf, misst nativ mit `GetActiveWindow`, `IsIconic` und `IsZoomed`,
und zwar normal, maximiert und minimiert, jeweils mit einer Gegenprobe, die
den Fokus nehmen soll.

## 142. Eine kaputte Datei konnte den Programmstart verhindern

**Symptom:** Keins gemeldet, bei der Prüfung vor v0.36.0 gefunden: 6000
absichtlich beschädigte `.pvx` und Datendateien in 25 Varianten.

**Ursache:** Drei Annahmen darüber, welche Ausnahme "kaputt" bedeutet.

- `zipfile` reicht bei beschädigtem Inhalt `zlib.error` durch, nicht
  `BadZipFile`. 267 der 6000 `.pvx` beendeten so den Start.
- `read_text(encoding="utf-8")` wirft bei Datenmüll `UnicodeDecodeError`. Das
  ist ein `ValueError`, aber kein `JSONDecodeError`.
- Gültiges JSON kann trotzdem falsch aufgebaut sein: `int("x")` in einer
  einzigen Zeile der Mod-Sammlung.

Dazu kam: Eine unlesbare Datei galt als "nicht da" und wurde beim nächsten
Speichern überschrieben.

**Behoben (2026-12-29):** Der Lader fängt je `.pvx` jede Ausnahme. Datendateien
werden mit `except (OSError, ValueError)` gelesen, Zahlen einzeln geprüft.
`atomic_json` legt eine Datei, die nicht mit `}` oder `]` endet, als
`<name>.unreadable` beiseite, statt sie zu ersetzen.

**Wie vermeiden:** Beim Lesen einer JSON-Datei `ValueError` fangen, nie nur
`JSONDecodeError`. `tests/test_unreadable_files.py` füttert die Leser mit
leeren, halben, genullten und falsch aufgebauten Dateien; ein neuer Leser
gehört dort hinein.

## 143. Basis-Implicits galten als verdorben, der Dust war zu hoch

**Symptom:** Verdorbene Ringe und Amulette wie Gold Ring bekamen 50 % Dust zu
viel. Gefunden, als Peters verdorbene Butcher Axe gar keinen Wert hatte.

**Ursache:** Verdorben ist, was die Basis nicht von Haus aus hat. Der Vergleich
scheiterte aber an der Schreibweise. RePoE liefert Links im Text
(`[ItemRarity|Item Rarity]`), ältere Items schreiben "increased Rarity of Items
found" statt "to Item Rarity", und manche Basis hatte früher ein anderes
Implicit.

**Behoben (2026-12-29):** `make_dust_table.py` entfernt die Links, beide Seiten
gehen durch `affixes.read_line`, das alte und neue Schreibweise gleich liest.
Eine Zeile, die andere Basen von Haus aus haben, zählt nur, wenn eine Vaal Orb
sie geben kann.

**Wie vermeiden:** Mod-Texte aus RePoE und aus der API nie direkt vergleichen,
immer beide mit `read_line` lesen.

## 144. Im Fenstermodus las kein Modul etwas

**Symptom:** Kein Fehler, nur nichts gelesen. Aufgefallen ist es beim Umbau der
Gold-Erkennung für 1920×1080: Peters Bilder zeigten das Spiel mit Titelleiste.

**Ursache:** `GetWindowRect` umfasst Titelleiste und Rahmen. Bei Windowed
Fullscreen, wie Peter spielt, gibt es beides nicht, im Fenstermodus saß alles 31
Pixel zu tief, und der Maßstab stimmte auch nicht (1112 statt 1080 Zeilen).

**Behoben (2026-12-31):** `kills_reminder.content_rect` nimmt den Inhalt
(`GetClientRect`, `ClientToScreen`).

**Wie vermeiden:** Wer Stellen im Bild eines fremden Fensters sucht, braucht den
Inhalt, nie das Fenster. Beides an einem Fenster mit Rahmen prüfen.

## 145. Aus 310 wurde 10: die blasse erste Ziffer

**Symptom:** Beim Umbau der Ziffernerkennung auf kleinere Auflösungen (2026-12-31)
las sie statt 310 eine 10, und mehrere Schwellen waren sich darin einig.

**Ursache:** In kleiner Schrift ist eine Ziffer am Rand blasser als ihre Nachbarn.
Strenge Schwellen sehen sie gar nicht, und dann fehlt sie bei allen gleich:
Übereinstimmung beweist nichts, wenn alle denselben Fehler machen.

**Behoben:** `agreed` (Extras-Repo, `shared/number_reading`) lässt eine Schwelle nur gelten, wenn sie links noch
alles Ziffernhohe sieht, was die weichste dort gesehen hat.

**Wie vermeiden:** Beim Lesen von Zahlen auch prüfen, ob etwas übersehen wurde,
nicht nur, ob das Gelesene einer Ziffer gleicht. Mit gezeichneten Zufallszahlen
gegenprüfen, eigene Bilder enthalten zu wenige Fälle.

## 146. 15 MB je Ring-Druck: was im Kreis hängt, friert ein

**Symptom:** Nach einer Stunde Delve belegte PoE-VIEW2 1,7 GB statt rund 850 MB
(2027-01-02).

**Ursache:** Zwei Dinge zusammen. Im Delve-Modul hielten sich der Tastendruck und sein
Bild gegenseitig fest; so etwas räumt Python erst bei einer vollen Bereinigung weg. Und
`MainWindow._freeze_heap` nimmt bei jedem Abruf alles, was gerade lebt, aus der
Bereinigung heraus, damit die Oberfläche nicht ruckelt. Was in dem Moment im Kreis
hängt, bleibt bis zum Programmende liegen. Gemessen: 14 MB je Druck, danach 0.

**Behoben:** Das Bild kennt seinen Druck nicht mehr, der Druck wird mitgereicht
(Extras-Repo, `pvx_delve/window`).

**Wie vermeiden:** Große Dinge (Bilder, Item-Listen) nie in einen Kreis aus Objekten
hängen. Prüfen mit `weakref` und abgeschalteter Bereinigung (`gc.disable()`): Das
Objekt muss sofort weg sein.

## 147. `monkeypatch.undo()` nahm den Schutz des Datenordners mit

**Symptom:** Im echten Datenordner lag `bucket-list-TestAccount#1234.json`
(2027-01-02), und Lage und Größe des Bucket-list-Fensters waren die aus dem Test.

**Ursache:** `monkeypatch` ist je Test EIN Objekt, auch für die Autouse-Fixture, die
`APP_DATA_DIR` umbiegt. Ein `undo()` im Test nimmt deren Änderungen mit zurück, und der
Rest des Tests schreibt in den echten Ordner.

**Behoben:** `with monkeypatch.context() as …` im Test. Im Extras-Repo setzt
`tests/conftest.py` außerdem `LOCALAPPDATA` auf einen Wegwerf-Ordner, bevor PoE-VIEW2
geladen wird.

**Wie vermeiden:** In einem Test nie `monkeypatch.undo()`, wenn danach noch etwas
läuft. Gegenprobe: die Suite mit `LOCALAPPDATA` auf einen leeren Ordner starten, er
muss leer bleiben.
