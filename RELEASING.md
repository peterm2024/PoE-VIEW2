# Release-Prozess

Diese Anleitung richtet sich an Maintainer. Die Versionierung folgt
[SemVer](https://semver.org/lang/de/) (`MAJOR.MINOR.PATCH`); der
Versionsstand in `CHANGELOG.md` und in `poe_view/__init__.py`
(`__version__`) muss übereinstimmen.

## 1. Version festlegen

1. `poe_view/__init__.py` → `__version__` auf die neue Version setzen
   (dabei fällt der `+dev`-Anhang aus Schritt 4 unten weg — das Release
   trägt die saubere Nummer).
2. `CHANGELOG.md`: Abschnitt `[Unveröffentlicht]` in `## [X.Y.Z] - JJJJ-MM-TT`
   umbenennen, neuen leeren `[Unveröffentlicht]`-Abschnitt darüber anlegen.
   Hat sich `poe_view/extras/api.py` geändert, `API_VERSION` in
   `extras/contract.py` anpassen: etwas dazu = zweite Zahl, etwas weg oder
   anders = erste Zahl (ARCHITEKTUR §4.88).
   Danach im Extras-Repo daneben (`../PoE-VIEW2-extras`) dessen Tests
   laufen lassen: Sie laden jedes Modul in genau diese Fassung.
3. Tests ausführen (`python tools/run_tests.py`). Nur bei vollständig grüner Suite weitermachen.
4. Hat sich die Oberfläche seit dem letzten Release sichtbar geändert:
   `python tools/make_screenshots.py`. Das Skript erzeugt die neun
   README-Bilder neu (das Baum-Bild lädt dafür GGGs Baumdaten, braucht
   also Netz), aus erfundenen Daten und ohne Zugriff auf den
   echten Cache — von Hand aufgenommene Bilder sind dagegen genau der
   Weg, auf dem versehentlich echte Konto- oder Charakternamen in die
   README geraten. Es läuft NICHT headless, das Fenster erscheint kurz.
   Danach jedes Bild ansehen: Beim Release v0.36.0 war die Mini-Karte im
   Delve-Bild leer, weil das Skript die neue Liga-Auswahl nicht kannte.
5. Changelog-Abschnitt gegen die **Hilfe im Programm**
   (`ui/help_dialog.py`) lesen: Ist jedes neue Feature dort erklärt, und
   steht nichts mehr darin, was es nicht mehr gibt? Danach gegen die
   `README.md`: Sie ist seit dem 2026-12-29 absichtlich kurz und nennt nur,
   was jemand vor dem Download wissen will. Ein neues Feature bekommt dort
   höchstens einen Stichpunkt, Einzelheiten nie. Immer prüfen: die Liste der
   Server, "Privacy" und die Tabelle "Off until you switch them on". In
   v0.8.0 und v0.9.0 fehlte dort je ein fertiges Feature; vor v0.36.0 stand
   noch "never looks at the game's screen", als GO es längst tat. Die Feature-Liste im Forumsbeitrag
   (`PoE-VIEW2-Forumbeitrag.txt` außerhalb des Repos) ist derselbe Fall,
   lässt sich aber nur von Hand im Forum nachziehen.
6. Geänderte Dateien committen (z. B. `Release vX.Y.Z vorbereiten`).

## 2. Windows-.exe bauen

Gebaut wird aus einer Umgebung, die GENAU `requirements-lock.txt`
entspricht (ARCHITEKTUR §7.2):

```bash
python -m venv .venv-build
.venv-build\Scripts\python -m pip install -r requirements-lock.txt
.venv-build\Scripts\python tools/check_deps.py   # muss "In Ordnung" melden
```

`check_deps.py` vergleicht die Umgebung mit der Sperrdatei und fragt die
Datenbank OSV nach bekannten Lücken. Meldet es etwas, wird nicht gebaut,
sondern erst die Sperrdatei aktualisiert (unten). Vorher kurz prüfen, ob
Python selbst eine neuere Patch-Version hat (endoflife.date/python) — es
steckt in der .exe.

**Sperrdatei aktualisieren** (bei einer Lücke, einem Dependabot-Vorschlag
oder vor einem Release): frische venv, `pip install -r requirements.txt -r
requirements-build.txt`, `pip freeze --exclude-editable` unter den Kopf von
`requirements-lock.txt` schreiben, volle Testsuite mit DIESER venv,
`check_deps.py`. Die tägliche GitHub-Prüfung und Dependabot laufen gegen
dieselbe Datei.

Danach bei jedem Release:

```bash
.venv-build\Scripts\pyinstaller PoE-VIEW2.spec
```

Ergebnis ist `dist/PoE-VIEW2.exe`, eine eigenständige Datei von rund
60 MB. Sie enthält Python und Qt und setzt auf dem Zielrechner nichts
weiter voraus.

Seit v0.32.0 steckt die Texterkennung für den Delve-Ring mit drin
(winrt, über `requirements-build.txt` → `requirements-ocr.txt`). Fehlen
die Pakete in der Build-.venv, baut PyInstaller trotzdem, nur ohne Ring:
Mit `delve.pvx` in der fertigen .exe muss deshalb im Delve-Fenster "Read
from game" und die Zeile "Ring key" zu sehen sein.

**Extras:** Gehören zum Release auch neue Module, sie im Extras-Repo bauen
(`tools/build.py`), in den Extras-Ordner der fertigen .exe legen und jedes
einmal öffnen: PyInstaller sieht die Module nicht, eine fehlende
Bibliothek fällt erst dort auf. Deren Ablauf steht in der `CLAUDE.md` des
Extras-Repos. Brauchen neue Module ausnahmsweise diese PoE-VIEW2-Fassung,
erscheint PoE-VIEW2 zuerst.

Die Gem-XP-Mitschrift (`services/gem_xp_log`, ein Messwerkzeug für die
Entwicklung) ist überall aus und muss nicht angefasst werden
(ARCHITEKTUR.md §4.35). `POEVIEW_GEM_XP_LOG=1` vor dem Start schaltet sie
für einen Testlauf ein.

Das Anwendungssymbol steckt fertig als `assets/PoE-VIEW2.ico` im Repo
und muss für einen Release nicht angefasst werden. Nur wenn sich die
Grafik ändert, die Vorlagen in `assets/icon/` austauschen und einmal
`python tools/make_icon.py` laufen lassen — das baut die sieben
Größenstufen neu zusammen.

**Vor dem Hochladen manuell testen.** Die `.exe` nach `C:\Users\peter\
PoE-VIEW2\PoE-VIEW2.exe` kopieren (vorhandene Datei überschreiben) —
ein fester Ordner außerhalb des Repos, auf den eine Verknüpfung zeigen
kann, ohne sie nach jedem Release neu zu setzen. Er liegt bewusst
außerhalb von `Projekte\PoE-VIEW2`, damit ihn `git clean`,
Branch-Wechsel oder ein `dist/`-Rebuild nie berühren, und enthält
absichtlich nichts außer der `.exe` — insbesondere kein `.env`, da
Nutzer die Datei genau so erhalten. Anschließend von dort starten und
den vollständigen Login-Flow durchspielen: Browser öffnet sich,
Anmeldung bei GGG, Rückkehr in die Anwendung, Liga und Stash laden.
PyInstaller-Builds können an Stellen brechen, die im Betrieb über
`python main.py` nie auffallen, etwa bei fehlenden Hidden Imports oder
bei Pfaden relativ zu `__file__` statt zur `.exe` (siehe
`poe_view/config.py`).

**Bekannter Stolperstein:** Windows SmartScreen und Virenscanner warnen
bei unsignierten Anwendungen vor einem unbekannten Herausgeber. Das ist
bei nicht codesignierten PyInstaller-Builds normal.

Der Hinweis darauf gehört **nicht** in den Release-Text, sondern steht
dauerhaft in der README unter "Download" — also dort, wo jemand liest,
BEVOR er die Datei holt. Hier stand früher die Empfehlung, ihn in jedes
Release zu schreiben; nachgesehen hat es kein Release je getan (v0.7.0
bis v0.9.0 alle ohne), und richtig war das auch: In jeder Fassung
wiederholt wäre er Rauschen vor dem eigentlichen Änderungstext.

## 3. Tag + GitHub Release

```bash
git tag -a vX.Y.Z -m "vX.Y.Z"
git push origin vX.Y.Z
gh release create vX.Y.Z dist/PoE-VIEW2.exe \
  --title "vX.Y.Z" \
  --notes-file <(sed -n "/## \[X.Y.Z\]/,/## \[/p" CHANGELOG.md | sed '$d')
```

Der `--notes-file`-Ausdruck schneidet den passenden Abschnitt aus dem
Changelog heraus. Alternativ lässt sich der Text manuell einfügen;
`gh release create` fragt sonst interaktiv danach. (In der Praxis
werden die Notes bisher auf Englisch neu formuliert — der Changelog ist
deutsch, der Release-Text gehört laut Sprachkonvention zur englischen
Außenseite.)

4. **Direkt nach dem Release:** `__version__` auf `X.Y.Z+dev` setzen
   (die eben veröffentlichte Nummer plus Anhang) und committen. Ein
   zwischen zwei Releases gebauter Stand zeigt sich damit im
   Fenstertitel selbst als "neuer als das letzte Release" — ohne den
   Anhang ist einem Zwischen-Build nicht anzusehen, ob ein Fix schon
   drinsteckt (Peter, 2026-09-09: frische .exe zeigte "v0.12.0", war
   aber neuer). Der Anhang wandert auch in den OAuth-User-Agent
   (`config.user_agent`), was gewollt ist: GGG sieht dann, dass ein
   Entwicklungsstand unterwegs war. SemVer wertet `+dev` als reine
   Build-Metadaten, die Nummer selbst bleibt die des letzten Releases.

## 4. Einmalig: Repo-Metadaten für Auffindbarkeit

**Die Repo-Beschreibung ("About") gehört auf Englisch** — sie steht
neben der README und im GitHub-Suchergebnis, richtet sich also an
dieselbe Leserschaft. Damit gilt hier dieselbe Grenze wie im ganzen
Projekt: Oberfläche und alles nach außen Sichtbare englisch,
Projektdoku und Code-Kommentare deutsch. Sie ist die einzige
nutzersichtbare Stelle, die außerhalb des Repos liegt und deshalb von
keinem Test erfasst wird (Peter fand sie am 2026-08-07 auf Deutsch,
nachdem v0.6.0 schon veröffentlicht war).

Für die Auffindbarkeit entscheidend: Die
GitHub-Topics (Repo-Seite, Zahnrad neben "About") steuern die
GitHub-interne Suche und die Indexierung durch Suchmaschinen. Git-Tags
tun das nicht. Gesetzt sind (Stand 2026-08-10, GitHub erlaubt bis zu 20):

```
path-of-exile, pathofexile, poe, poe1, poe-tools, ggg-api, poeview,
stash, stash-tabs, exile, game-tools, pyside6, qt, python, desktop-app,
windows
```

Die Auswahl beruht auf den tatsächlichen Nutzungszahlen, abgefragt über
`gh api "search/repositories?q=topic:<name>&per_page=1" --jq .total_count`.
Drei Erkenntnisse daraus, die man ohne Messung nicht hätte:

- **Die kleinen Topics sind der eigentliche Fundweg.** Unter `python`
  liegen über 800.000 Repos — dort taucht ein Projekt ohne Sterne nie
  auf. `poe-tools` hat 7 Einträge; dort steht man sofort auf Seite 1.
  Die großen Topics sind Etikett, nicht Fundweg.
- **`pathofexile` (323 Repos) ist verbreiteter als `path-of-exile`
  (200).** Beide Schreibweisen mitzunehmen kostet nichts.
- **Mehrdeutige Topics ziehen das falsche Publikum an.** `inventory`
  (3122) gehört zur Warenwirtschaft und wurde deshalb gestrichen.

**Nachtrag 2026-08-10: `poe-api` gegen `poe1` getauscht.** Die
Mehrdeutigkeits-Regel oben hat einen Fall übersehen, den man nicht
erraten kann — "Poe" heißt auch **Quoras KI-Plattform**, und die
beherrscht das Topic: unter den 13 Einträgen von `poe-api` stehen
`poe-api-wrapper` (1099★), `poe-openai-proxy` (456★) und ein
Claude-Telegram-Bot, PoE-VIEW2 lag auf dem letzten Platz. Bei `poe`
dasselbe Bild, dort führt ein chinesischer Chatbot mit 18.908★ vor Path
of Building. `poe` bleibt trotzdem drin (Etikett, kein Fundweg), `poe-api`
nicht — es kostet einen Platz und liefert das falsche Publikum.

`poe1` (11 Repos, alle echtes Path of Exile 1) ist der Ersatz: klein
genug für Seite 1 und inhaltlich richtig, seit PoE 2 die Unterscheidung
für Suchende überhaupt erst nötig macht. Dazu kamen `stash-tabs` (jetzt
4 Repos — die wörtlichste Beschreibung dessen, was das Programm zeigt,
und eine Seite, die man vollständig liest) und `exile`, das Insider-Wort
der Spielerschaft (NeverSinks Lootfilter, Exilence, PAL2). Bei `exile`
ohne Illusionen: Platz 30 von rund 34, also das Ende der ersten Seite.
Es kostet nichts und das Publikum stimmt, ein Fundweg ist es vorerst
nicht. Null Treffer und damit von vornherein wertlos:
`pathofexile-api`, `path-of-exile-api`, `poe-stash`,
`path-of-exile-tools`, `poe-tool`.

Damit sind 16 der 20 Plätze belegt. Die verbleibenden vier bewusst frei
gelassen: Ein Topic, das man nur nimmt, um die Liste zu füllen, ist
genau der Fall, den die Mehrdeutigkeits-Regel oben verhindern soll.

`ggg-api` und `poeview` haben null Treffer und bringen als Fundweg
zunächst nichts. Sie bleiben trotzdem drin: `poeview` ist die bei GGG
registrierte Client-ID aus dem User-Agent (siehe `poe_view/config.py`) —
wer sie in einem Log sieht und danach sucht, soll hier landen.

**Nachtrag 2026-10-04: `poeview2` dazu (17 von 20).** Eine Google-Suche
nach dem Programmnamen in einem Wort fand nur `CLAUDE.md` — das Wort
stand im Repo sonst nirgends, `PoE-VIEW2` zerlegt Google in "poe" und
"view2". Seither steht die Schreibweise `PoEView2` im ersten Absatz der
README und am Anfang der Repo-Beschreibung, und das Topic `poeview2`
ist gesetzt. Die Repo-Beschreibung ist meist der Text, den Google unter
dem Treffer der Repo-Seite zeigt.
