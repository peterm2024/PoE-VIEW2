# PoE-VIEW2 — Architektur

PoE-VIEW2 ist eine Desktop-Anwendung, die über die offizielle GGG-API
Accounts, Charaktere und Stash-Tabs ausliest, filtert und darstellt.

Dieses Dokument beschreibt den Aufbau der Anwendung und begründet die
getroffenen Entscheidungen. Es richtet sich an Entwickler, die am Code
arbeiten oder ihn nachvollziehen wollen.

---

## 1. Ziele & Nicht-Ziele

**Ziele**

- Account-Login via OAuth2 (PKCE), Token-Verwaltung
- Charaktere und Stash-Tabs (inkl. verschachtelter Ordner) anzeigen
- Items mit ihren Eigenschaften tabellarisch darstellen, sortier- und filterbar
- Item-Icons anzeigen, mit lokalem Cache
- Striktes, für den Nutzer sichtbares Rate-Limit-Management (kein 429, kein Bann)
- Open-Source-tauglich: keine Secrets im Code, Disclaimer vorhanden

**Nicht-Ziele**

- Trade- und Preis-Funktionen, Markt-Anbindung
- Schreibende API-Zugriffe
- Mehrbenutzer- oder Serverbetrieb; PoE-VIEW2 ist eine lokale Desktop-App

---

## 2. Tech-Stack

| Bereich | Wahl | Begründung |
|---|---|---|
| GUI | **PySide6** (Qt 6) | Ausgereifte Tree-Views und Tabellen, Signale/Slots für die Thread-Kommunikation. LGPL-lizenziert und damit Open-Source-kompatibel. |
| HTTP | **httpx** (synchron) | Persistente Session mit festen Headern, Connection-Pooling. |
| Datenmodelle | **pydantic v2** | Validiertes JSON-Parsing mit `extra="allow"` für unbekannte API-Felder. |
| Nebenläufigkeit | **QThread-Worker + Qt-Signale** | Siehe 2.1. |
| Konfiguration | `.env` (optional, in `.gitignore`) | Überschreibt die Standardwerte in `config.py`. |
| Token-Speicherung | `keyring` (Windows Credential Manager) | Kein Klartext-Token auf der Platte. |

### 2.1 Threads statt asyncio

Die Entscheidung fiel bewusst gegen `asyncio`:

- Qt bringt einen eigenen Event-Loop mit. `asyncio` parallel zu betreiben
  erfordert eine Brücke wie `qasync` und damit eine zusätzliche
  Abhängigkeit samt Fehlerquelle.
- Die Anwendung setzt wenige, streng sequenzielle API-Calls ab.
  Parallelität ist wegen des Rate-Limits ohnehin nicht erwünscht, `asyncio`
  brächte also keinen praktischen Vorteil.

Daraus folgt: Die UI läuft im Main-Thread. Sämtliche API-Calls laufen in
einem einzigen Worker-Thread, der Aufträge aus einer Queue sequenziell
abarbeitet. Ergebnisse gehen per Qt-Signal zurück an die UI. Die
Oberfläche blockiert deshalb auch dann nicht, wenn der Rate-Limiter 60
Sekunden wartet.

---

## 3. Schichtenarchitektur

Strikte Trennung in drei Schichten. **Abhängigkeiten zeigen nur nach unten**;
die API-Schicht weiß nichts von Qt, die UI weiß nichts von HTTP.

```
┌─────────────────────────────────────────────────────────┐
│  UI-Schicht (PySide6)                                   │
│  MainWindow · StashTree · ItemTable · ItemDetail        │
│  RateLimitDashboard · LoginDialog                       │
└───────────────▲─────────────────────┬───────────────────┘
                │ Qt-Signale          │ Jobs (Queue)
┌───────────────┴─────────────────────▼───────────────────┐
│  Service-/Worker-Schicht                                │
│  ApiWorker (QThread) · IconCache · TokenStore           │
└───────────────▲─────────────────────┬───────────────────┘
                │ pydantic-Modelle    │ Aufrufe
┌───────────────┴─────────────────────▼───────────────────┐
│  API-Schicht (reines Python, kein Qt!)                  │
│  OAuthPkceFlow · PoeApiClient · RateLimitManager        │
│  models (Character, StashTab, Item, …)                  │
└─────────────────────────────────────────────────────────┘
```

Die API-Schicht ist dadurch ohne GUI testbar, auch offline mit
gespeicherten JSON-Antworten.

### 3.1 Projektstruktur

```
PoE-VIEW2/
├── docs/
│   ├── ARCHITEKTUR.md          ← dieses Dokument
│   ├── api-notes/
│   │   ├── ggg-api.md          ← Form der API: Endpunkte, JSON, OAuth
│   │   └── poe-verhalten.md    ← Verhalten von Spiel und Server über die Zeit
│   │                             (englisch, siehe Kopf der Datei)
│   └── ui-mockup.html          ← erster Oberflächenentwurf (§5)
├── poe_view/
│   ├── __init__.py             # __version__
│   ├── config.py               # Pfade, Client-ID, User-Agent, .env-Laden
│   ├── api/                    # alles, was mit GGG/poe.ninja spricht
│   │   ├── oauth.py            # OAuth2 PKCE + lokaler Callback-Server (§4.1)
│   │   ├── client.py           # PoeApiClient: httpx.Client, Header, Endpunkte (§4.2)
│   │   ├── rate_limiter.py     # RateLimitManager (§4.3)
│   │   ├── models.py           # pydantic: Character, StashTab, Item; Mod-Listen (§4.4, §4.55)
│   │   └── ninja.py            # poe.ninja-Preise (§4.14)
│   ├── services/               # Logik ohne Widgets
│   │   ├── api_worker.py       # EIN Thread für alle API-Zugriffe, Job-Queue (§4.5)
│   │   ├── atomic_json.py      # JSON schreiben, ohne je halb fertig zu sein
│   │   ├── data_cache.py       # Charaktere/Stash/Items überleben einen Neustart (§4.7)
│   │   ├── cache_writer.py     # schreibt ihn im Hintergrund (§4.37)
│   │   ├── cache_backup.py     # zeitgestempelte Sicherungen des Caches
│   │   ├── cache_folder.py     # Umzug des Wiederherstellbaren nach cache/ (§4.81)
│   │   ├── instance_lock.py    # nur eine Instanz je Konto
│   │   ├── crash_log.py        # crash.log nur für Sitzungen ohne sauberes Ende
│   │   ├── token_store.py      # keyring-Wrapper
│   │   ├── icon_cache.py       # Icon-Download + Datei-Cache (§4.6)
│   │   ├── price_cache.py      # Preis-Cache mit TTL (§4.14)
│   │   ├── csv_export.py       # Item-Export als CSV (§4.22)
│   │   ├── update_check.py     # neueres Release auf GitHub? (§4.57)
│   │   ├── poe2_probe.py       # PoE2-Rohdaten-Abzug (§4.43)
│   │   ├── zone_watcher.py     # liest die Client.txt mit (§4.19)
│   │   ├── zone_catalog.py     # jede Zone mit Monsterlevel, Besuchen, Kills (§4.56)
│   │   ├── atlas.py            # Atlas der Season: fertige und fehlende Karten (§4.75)
│   │   ├── league_log.py       # wer hat wann in welcher Liga gespielt (§4.56.4)
│   │   ├── season_log.py       # welche Season lief wann (§4.56.3)
│   │   ├── experience.py       # Strafformel: was eine Zone noch an XP bringt (§4.56)
│   │   ├── xp_history.py       # XP-Verlauf über den Neustart (§4.44)
│   │   ├── kills_log.py        # /kills-Antworten (§4.59)
│   │   ├── lab_runs.py         # Labyrinth-Runs und Kammerzeiten (§4.71)
│   │   ├── delve_bosses.py     # Boss zum Namen eines Delve-Knotens (§4.73)
│   │   ├── delve_depth.py      # Welche Tiefe sich lohnt (§4.73)
│   │   ├── delve_log.py        # Delve-Ausflüge, XP, Ablesungen (§4.73)
│   │   ├── delve_map.py        # Gegangene Wege von der Minenkarte (§4.73)
│   │   ├── delve_ocr.py        # Sulphite/Tiefe aus einem Bild lesen (§4.73)
│   │   ├── delve_digits.py     # eigener Ziffernvergleich im Tooltip (§4.73)
│   │   ├── delve_digit_patterns.py  # Ziffernmuster aus Fontin, ERZEUGT (§4.73)
│   │   ├── zone_loot_log.py    # Beute je Zone, nur Entwicklung (§4.56.6)
│   │   ├── gem_xp_log.py       # Gem-XP-Mitschrift, nur Entwicklung (§4.35)
│   │   ├── gem_knowledge.py    # was die nächste Gem-Stufe bringt (§4.63)
│   │   ├── mod_collection.py   # die Mod-Sammlung (§4.52)
│   │   ├── mod_knowledge.py    # echte Tier-Leitern aus RePoE (§4.53)
│   │   ├── affixes.py          # Affixe eines Items erschließen (§4.83)
│   │   ├── mod_tiers.py        # Tier-Bänder aus eigenen Belegen (§4.52.4)
│   │   ├── passive_tree.py     # GGGs Baumdaten, vergebener Baum, Archiv (§4.60)
│   │   ├── tree_history.py     # Baum je Charakter mit Verlauf (§4.60)
│   │   ├── leveling.py         # Leveling-Plan: der nächste Punkt (§4.60.14)
│   │   ├── pob_import.py       # Bäume/Items aus PoB-Code, pobb.in, pastebin (§4.60.9)
│   │   ├── good_finds.py       # gute Funde erkennen (§4.66)
│   │   ├── unique_variants.py  # Legacy-Uniques aus den PoB-Daten (§4.74)
│   │   ├── find_wishes.py      # was ein Charakter will, aus ihm abgeleitet (§4.67)
│   │   ├── slot_priorities.py  # Prioritätenlisten je Platz (§4.69)
│   │   ├── priority_score.py   # ein Teil an der Liste messen (§4.69.1)
│   │   └── item_compare.py     # Vergleich mit dem angelegten Teil (§4.68)
│   ├── extras/                 # abschaltbare Module (§4.76)
│   │   ├── __init__.py         # Extra, ExtraContext, an/aus in den Einstellungen
│   │   ├── kingsmarch/         # Dust-Wert der Uniques (§4.82), Arbeiter (§4.84–4.86)
│   │   └── client_log/         # Client.txt-Viewer (§4.76.1)
│   │       ├── parse.py        # Zeilen einordnen, Datei nachlesen
│   │       └── window.py       # Tabelle, Kästchen, Suche
│   └── ui/                     # Widgets und Fenster
│       ├── main_window.py      # Hauptfenster: verdrahtet Worker und Widgets
│       ├── theme.py            # Farbkonstanten
│       ├── character_list.py   # flache Charakterliste (kein Tree)
│       ├── stash_tree.py       # Stash-Baum (Tabs = Top-Level-Items, kein Wrapper)
│       ├── shown_marker.py     # blaue Markierung des angezeigten Eintrags (§4.70)
│       ├── item_table.py       # TableModel + SortFilterProxy (§4.11, §4.18)
│       ├── column_filter.py    # Filterzeile im Spaltenkopf, für jede Tabelle (§4.11)
│       ├── priority_column.py  # Spalte "Prio" (§4.69.1)
│       ├── item_detail.py      # Item-Detail-Panel (§4.39)
│       ├── mod_bar.py          # Balken vor den Mod-Zeilen (§4.52.2)
│       ├── item_zoom.py        # vergrößerte Item-Ansicht (§4.17)
│       ├── item_history.py     # Item-Verlauf unter der Tabelle (§4.21, §4.26)
│       ├── item_location.py    # Suchtext fürs Spiel, Fach mit Mini-Raster (§4.72)
│       ├── offline_bar.py      # rote Leiste, solange GGG nicht antwortet (§4.12)
│       ├── leveling_panel.py   # Leveling-Feld rechts (§4.39)
│       ├── xp_graph.py         # XP/h-Verlauf (§4.40)
│       ├── gem_progress.py     # Gem-Balken (§4.42)
│       ├── favourites.py       # beobachtete Stapelgrößen (§4.45)
│       ├── good_find_sound.py  # Orgelton für einen guten Fund (§4.66)
│       ├── good_find_overlay.py # Fund-Fenster über dem Spiel (§4.66.1)
│       ├── paperdoll.py        # Charakter-Paperdoll (§4.16)
│       ├── character_sheet.py  # Charakterbogen-Export (§4.46)
│       ├── slot_priorities.py  # Prioritätenseite im Character-Viewer (§4.69)
│       ├── passive_tree_dialog.py # Fenster "Passive tree" (§4.60.1)
│       ├── tree_graph.py       # der Baum als Bild (§4.60.4)
│       ├── tree_report.py      # der Baum als Bericht (§4.60.3)
│       ├── leveling_view.py    # Leveling-Plan für die Anzeige (§4.60.14)
│       ├── mod_album.py        # das Album (§4.52.3)
│       ├── zone_table.py       # Zonen-Tabelle (§4.56.2)
│       ├── kills_reminder.py   # Gong und Fenster für /kills (§4.59)
│       ├── go_button.py        # GO-Knopf für /kills unter der Maus (§4.59.1)
│       ├── lab_board.py        # Lab-Bestenliste und Stoppuhr (§4.71)
│       ├── delve_minimap.py    # Mini-Karte am Rand des Delve-Fensters (§4.73)
│       ├── delve_ring.py       # Ring um den Mauszeiger, Rückmeldung im Spiel (§4.73)
│       ├── delve_tiles.py      # Kacheln oben im Delve-Fenster (§4.73)
│       ├── delve_window.py     # Delve-Fenster: Rohdaten und Graph (§4.73)
│       ├── game_capture.py     # Bild des Spielfensters, globale Taste (§4.73)
│       ├── game_command.py     # /kills ans Spiel, nach einem Klick (§4.73)
│       ├── settings_dialog.py  # Settings-Dialog
│       ├── external_tools.py   # eigene Nachschlageseiten (§4.15)
│       ├── compact_browser.py  # schmales Edge-Fenster für deren Links (§4.78)
│       ├── site_links.py       # Schnellknöpfe dieser Seiten in der Leiste (§4.79)
│       ├── help_dialog.py      # Hilfe-Fenster (§4.28)
│       ├── login_prompts.py    # Login sichtbar machen (§4.47)
│       ├── startup_splash.py   # Startfenster (§4.64)
│       ├── taskbar.py          # eigener Taskleisten-Knopf für Nebenfenster
│       ├── raw_data_viewer.py  # Rohdaten-Mini-Viewer (§4.9)
│       └── rate_limit_dashboard.py # Rate-Limit-Balken (§4.3)
├── tests/                      # pytest, eine Datei je Modul; conftest.py
│                                 schützt das echte %LOCALAPPDATA%
├── tools/
│   ├── run_tests.py            # Testsuite auf mehrere Prozesse verteilt
│   ├── make_screenshots.py     # README-Bilder aus erfundenen Daten
│   └── make_icon.py            # Anwendungssymbol aus assets/icon/
├── assets/                     # Symbol (.ico/.png) und seine Vorlagen
├── main.py                     # Einstiegspunkt
├── PoE-VIEW2.spec              # PyInstaller-Bauplan der .exe (RELEASING.md)
├── requirements.txt, requirements-build.txt
├── .env.example                # Vorlage: POE_CLIENT_ID, POE_CONTACT_EMAIL
├── README.md, CHANGELOG.md, RELEASING.md, CLAUDE.md, LICENSE
└── FALLSTRICKE_UND_WORKAROUNDS.md
```

---

## 4. Kernkomponenten

### 4.1 OAuth2 mit PKCE (`api/oauth.py`)

Ablauf (erprobte Parameter siehe
[api-notes/ggg-api.md](api-notes/ggg-api.md)):

1. `code_verifier` (Zufallsstring), `code_challenge` (SHA-256, base64url) und
   `state` (64-Bit-Zufall, `%016x`) erzeugen.
2. Lokalen HTTP-Server auf `http://localhost:64338` starten (Standardbibliothek
   `http.server`, ein einziger Request) — Port 64338 ist als Redirect-URI der
   Client-Registrierung fest hinterlegt.
3. Browser mit der GGG-Authorize-URL öffnen (`webbrowser.open`).
4. Callback abfangen, `state` prüfen (CSRF-Schutz), `code` extrahieren,
   Erfolgsseite ausliefern, Server beenden.
5. `code` + `code_verifier` gegen Access-Token tauschen (gültig ~10 h).
6. Token im Windows Credential Manager speichern (`keyring`); beim App-Start
   prüfen, ob ein gültiges Token existiert → Login-Schritt überspringen.

*Client-ID:* `poeview` (registrierte public App, kein Secret — PKCE genügt)
*Scopes:* `account:profile account:stashes account:characters account:leagues`

### 4.2 API-Client (`api/client.py`)

- Eine `httpx.Client`-Instanz für die gesamte Laufzeit (Connection-Pooling,
  minimale SSL-Handshakes) mit festen Headern:
  - `Authorization: Bearer <token>`
  - `User-Agent: OAuth poe-view2/<version> (contact: <email>)` — **Pflicht** laut GGG.
- Jeder Request läuft durch eine zentrale Methode `_get(path, policy)`:

```python
def _get(self, path: str, policy_hint: str) -> httpx.Response:
    """Zentraler GET: erzwingt den Rate-Limit-Check vor und das
    State-Update nach jedem Request. Kein Endpunkt kann das umgehen."""
    self.rate_limiter.check_and_wait(policy_hint)
    resp = self._http.get(self.BASE_URL + path)
    self.rate_limiter.update_from_headers(resp.headers)
    if resp.status_code == 429:
        # Retry-After respektieren, genau einmal wiederholen
        ...
    resp.raise_for_status()
    return resp
```

- Endpunkte (v1): `get_profile()`, `get_leagues_raw()`, `get_characters()`,
  `get_character_items(name)`, `get_stashes(league)`, `get_stash(league, stash_id)`.
- Liga-Namen können Leerzeichen enthalten (`SSF Ruthless`) → Pfadsegmente
  immer per `urllib.parse.quote` encoden.

**Was die Charakter-Antwort sonst noch trägt, steht seit dem 2026-08-24
im Log.** Anlass war Peters Frage "Bekommen wir eigentlich die aktuelle
Goldmenge angezeigt?", die sich nicht beantworten ließ: Die Rohantwort
wird nirgends aufgehoben, `get_character_items()` liest gezielt die
bekannten Schlüssel heraus, und das Rohdaten-Fenster (§4.9) gibt es nur
für Truhenfächer. Alles Übrige war damit unsichtbar.

`_log_character_fields()` schreibt deshalb **einmal je Sitzung** eine
Zeile mit allen Feldern der Antwort und nennt getrennt, welche davon
ungenutzt bleiben. Nur die Form, keine Werte (`inventory[12]`,
`metadata{version}`, `level`) — ein voller Charakter wären jedes Mal
einige hundert Kilobyte Log, die alles andere verdecken. Eine leere
Antwort verbraucht den einen Schuss nicht, sonst hätte ein
fehlgeschlagener erster Abruf die Frage für die ganze Sitzung
unbeantwortbar gemacht. Ausnahme sind Felder, die noch nicht in
`_KNOWN_CHARACTER_FIELDS` stehen: Von ihnen kommt seit 2026-12-19 auch der
Inhalt ins Log (gekürzt auf 8000 Zeichen, ohne Bildadressen) —
`wickerman` stand vorher wochenlang nur als `[4]` da.

Das kostet **keinen zusätzlichen Request**: Der Abruf läuft ohnehin alle
paar Sekunden, solange ein Charakter offen ist. Genau so ist die
XP/h-Anzeige entstanden (§4.33) — `level` und `experience` lagen längst
in jeder Antwort und wurden stillschweigend verworfen. Die Zeile ist die
Verallgemeinerung dieser Lehre: nicht raten, was mitkommt, sondern es
einmal aufschreiben.

### 4.3 Rate-Limit-Manager (`api/rate_limiter.py`)

Die zentrale Komponente der Anwendung: Sie verhindert HTTP 429 und die
daraus folgenden temporären Sperren. Threadsicher über `threading.Lock`
(aktuell greift nur ein API-Thread darauf zu, der Lock hält die
Anforderung dennoch fest).

**Datenmodell:**

```python
@dataclass
class RateLimitRule:
    max_hits: int        # MaxRequests   (aus X-Rate-Limit-Account,  Feld 1)
    window_s: int        # WindowSize    (Feld 2)
    lock_s: int          # LockTime      (Feld 3)
    current: int = 0     # CurrentCount  (aus ...-Account-State, Feld 1)
    active_lock_s: int = 0  # laufende Sperre (State, Feld 3)

@dataclass
class PolicyState:
    policy_name: str            # aus X-Rate-Limit-Policy
    rules: list[RateLimitRule]  # mehrere Regeln, z. B. "10:15:60,30:300:1800"
    last_update: float          # Timestamp des letzten Header-Updates
```

**Header-Parsing.** Das Format ist hier explizit festgehalten, weil die
Zuordnung von Regel zu Verbrauch eine bekannte Fehlerquelle ist:

- `X-Rate-Limit-Account` = Regeln: `Max:Window:LockTime[,Max:Window:LockTime…]`
- `X-Rate-Limit-Account-State` = Verbrauch: `Current:Window:AktiveSperre[,…]`
- Die Zuordnung Regel ↔ State erfolgt **über die Window-Größe (Feld 2)**,
  nicht über die Array-Position.
- Es kann zusätzlich `X-Rate-Limit-Ip` / `-Ip-State` geben → gleiche Logik,
  eigener Policy-Eintrag.

**Verhalten:**

- `check_and_wait(policy)` — vor jedem Request. Berechnet über *alle* Regeln
  der Policy die maximal nötige Wartezeit und blockiert per `time.sleep()`
  (im Worker-Thread). Konservative Strategie: Warten, sobald
  `current >= max_hits - safety_margin` (Marge: 1), statt erst bei Erreichen.
- `update_from_headers(headers)` — nach jedem Request: Header parsen,
  State + Timestamp aktualisieren.
- **Status-Callback:** Der Manager meldet jede Zustandsänderung und jeden
  Warte-Countdown über einen Callback nach außen. Der `ApiWorker`
  verbindet diesen Callback mit dem Qt-Signal
  `rate_limit_changed(policy, rules, wait_remaining_s)`, das wiederum das
  Dashboard speist. So bleibt der Manager selbst frei von Qt-Abhängigkeiten.
- `headroom_fraction()` — wie viel Budget ist über alle bekannten Policies
  hinweg noch frei (Minimum, konservativ)? Genutzt vom Auto-Refresh-Guard.
- `steady_pace_interval_s(policy_name=None)` — empfohlener Mindestabstand
  zwischen Requests für einen gleichmäßigen Dauerbetrieb (Single-/Stash-
  Refresh-Modus, §4.8): die knappste Regel der angegebenen (oder sonst
  zuletzt benutzten) Policy, geteilt auf ihr Fenster. Bewusst NICHT über
  alle Policies gemittelt — GGG vergibt pro Endpunkt-Art eine eigene
  Policy, siehe FALLSTRICKE #33. Der Nenner kommt aus `_pacing_budget()`,
  abgerundet und um eins verringert: ein Takt, der seine Schwelle exakt
  trifft, löst im Dauerbetrieb genau die Sperre aus, die er verhindern
  soll (FALLSTRICKE #34). Bei 30/300s ergibt das 300/23 ≈ 13,0s.
- `_pacing_budget(rule)` — **die eine Zahl, aus der sowohl der Takt als
  auch die Notbremse abgeleitet werden** (`(max_hits - SAFETY_MARGIN) *
  PACING_FILL_LIMIT`, bei 30/300s also 24,65). Bis 2026-08-05 hatten die
  beiden getrennte Vorstellungen davon: Der Takt rechnete mit 28 Treffern,
  die Bremse stoppte bei 24,65 — der Takt zielte also auf ein Budget, das
  die Bremse gar nicht zuließ, und lief im Dauerbetrieb zwangsläufig
  hinein. An Peters Log vom 2026-08-04 nachgerechnet: 26 Abrufe im
  Fenster vor der Bremse, davon 23 allein vom Takt; drei
  Zonenwechsel-Refreshs kippten es, Ergebnis war eine fünfminütige
  Zwangspause (FALLSTRICKE #64). Peters Entscheidung am 2026-08-06:
  "machen wir 15% langsamer" — seltenere Zwangspausen sind ihm den
  längeren Takt wert. Die Bremsschwelle selbst blieb dabei unverändert;
  nur der Takt leitet sich neu ab. Ein Eigenschafts-Test über mehrere
  Kontingente hält beide aneinander, damit sie nicht wieder auseinander
  laufen.
- `_log_header_detail(policy, state)` — schreibt bei jedem
  `update_from_headers` eine INFO-Zeile JE Regel mit den rohen Header-Werten
  (`current/max`, `window_s`, `lock_rest`) und dem gelernten Absenkungs-Takt
  (`letzte_absenkung_vor`, `takt`). Vorher stand im Log nur, DASS ein
  Request lief (httpx-Zeile), nie WAS der Header meldete — erst mit dieser
  Zeile ließ sich beweisen, dass GGGs Zähler blockweise statt gleitend
  sinkt (§4.8, FALLSTRICKE #45, Runde 6).
- `pacing_blocked(policy_name=None)` — harte Obergrenze für den
  gleichmäßigen Takt (Single-/Stash-Modus): `True`, sobald eine Regel
  schon voller ist als `PACING_FILL_LIMIT` (0.85) ihrer Bremsschwelle.
  Ergänzt `steady_pace_interval_s()`, das für sich genommen nicht reicht:
  der berechnete Takt unterstellt ein leeres Fenster und sich selbst als
  einzigen Verbraucher, während ungetaktete Requests (Klicks,
  Liga-Wechsel, Programmstart) dasselbe Kontingent mitfüllen
  (FALLSTRICKE #47).
- `snapshot()` — aktueller Anzeige-Stand ohne Seiteneffekt auf einen
  echten Request, fürs periodische UI-Polling (siehe unten).
- `_decay_expired_rules(state)` — setzt abgelaufene Fenster lokal zurück,
  auch OHNE dass ein neuer Request das anstößt. Wird von `check_and_wait`,
  `headroom_fraction` und `snapshot` gleichermaßen genutzt — sonst könnte
  eine Auto-Refresh-Pause sich über veraltete Zähler selbst
  aufrechterhalten (FALLSTRICKE #32). Der 1-Sekunden-UI-Timer in
  `MainWindow` ruft `snapshot()` bei jedem Tick ab, damit das Dashboard
  auch ohne laufende Requests sichtbar mitläuft.

### 4.4 Datenmodelle (`api/models.py`)

pydantic-Modelle mit `extra="allow"` (die API liefert mehr Felder, als wir
modellieren — nichts geht verloren, nichts bricht bei API-Erweiterungen):

- `Character`: name, class_, level, league, experience, …
- `StashTab`: id, name, type, index, colour (`#rrggbb` → via `QColor` in der UI),
  `children: list[StashTab]` (rekursiv — Ordner!), `items: list[Item]`
- `Item`: id, name, typeLine, baseType, icon (URL), frameType (Rarity),
  `properties: list[ItemProperty]`, sockets, `flavourText: list[str]`,
  `artFilename` (nur Divination Cards), …
- `ItemProperty`: name, `values: list[tuple[str, int]]`

**`explicitMods`/`implicitMods`: Einträge können String oder Objekt sein.**
GGG liefert für manche Items, etwa Currency-Beschreibungstexte, einzelne
Mod-Einträge als `{"description": "..."}`-Objekt statt als String. Ohne
Gegenmaßnahme scheitert die pydantic-Validierung für den gesamten
Stash-Tab, nicht nur für das betroffene Item. Ein
`field_validator(mode="before")` auf `Item` reduziert jeden dict-Eintrag
vor der Typprüfung auf sein `description`-Feld; Strings bleiben
unverändert (siehe FALLSTRICKE_UND_WORKAROUNDS.md #25).

**GGGs Färbungs-Markup: camelCase roh, snake_case fertig.** Mod-Texte sind
für den Tooltip des Spiels formatiert: `<currencyitem>{3x Orb of Fusing}`
bestimmt die Farbe, `<size:26>{…}` zusätzlich die Schriftgröße, und beides
kann ineinander verschachtelt sein.

Das Feld `explicitMods` trägt deshalb weiterhin GENAU DAS, was die API
geliefert hat; die Eigenschaften `explicit_mods`/`implicit_mods` daneben
liefern denselben Text ohne Markup. Dieselbe Trennung wie bei
`display_name`, `socket_string`, `flavour_text` — camelCase ist die
Rohantwort, snake_case das, was man anzeigt. Jede Anzeige, der CSV-Export
und der Suchindex nehmen die snake_case-Fassung.

Warum nicht schon im Validator filtern (so war es einen Tag lang): Der
Daten-Cache serialisiert die Modelle. Was das Feld verliert, verliert die
Cache-Datei beim nächsten Speichern dauerhaft — und mit der Farbangabe
verschwände die einzige Auskunft darüber, ob eine Karte eine Währung oder
ein Unique verspricht. Genau das ist am 2026-08-06 einmal passiert, siehe
FALLSTRICKE #66.

`strip_display_markup()` ersetzt von innen nach außen, bis sich nichts
mehr ändert, und vereinheitlicht die Zeilenenden (`\r\n` und einzelnes
`\r` → `\n`; ein stehengebliebenes `\r` zeichnet Qt als Ersatzkästchen).
`markup_segments()` ist das Gegenstück: Es wirft die Auszeichnung nicht
weg, sondern gibt `(Farbname, Text)`-Abschnitte zurück — die Grundlage der
farbigen Belohnungszeile in §4.17.

Eine zweite, ganz andere Auszeichnung sind DOPPELTE spitze Klammern
(`<<HBGAa>><<HBG01>>`): Verweise auf eine Runen-Schrift, die wir nicht
haben. Sie fallen weg. Nur die doppelte Form — eine Regel, die alles in
spitzen Klammern entfernt, verschluckt auch echten Text ("Bows &
&lt;Wands&gt;"), und zwar unbemerkt. Bleibt umgekehrt eine unpaarige
Auszeichnung stehen, ist sie im Fenster zu sehen und damit zu bemerken.

**`flavourText` ist eine Liste, deren Markup die ganze Liste umschließt.**
Die API liefert den Spruchtext zeilenweise, aber `<size:24>{` steht in der
ersten und die schließende Klammer in der letzten Zeile. Deshalb gibt es
dafür keinen Validator, sondern die Eigenschaft `Item.flavour_text`: erst
zusammenfügen, dann filtern. Bleibt nichts Lesbares übrig — drei Items
tragen statt Text nur Verweise auf eine Runen-Schrift, zwei Karten
liefern von GGG selbst nur ein Leerzeichen —, ist das Ergebnis leer, und
die Anzeige lässt die Zeile ganz weg.

**Gem-Level und Quality** haben keine festen JSON-Keys, sondern liegen im
`properties`-Array. Dafür gibt es dokumentierte Helper:

```python
def get_property(item: Item, prop_name: str) -> str | None:
    """Sucht eine Property per Name; der Wert steckt in values[0][0].

    Die API hat keine festen Keys für Level oder Quality, beide liegen
    als Einträge im 'properties'-Array. Quality kommt als '+20%'.
    """
```

### 4.5 API-Worker (`services/api_worker.py`)

Ein `QThread` mit Job-Queue:

- Jobs sind kleine Objekte: `FetchCharacters`, `FetchStashList(league)`,
  `FetchStashItems(league, stash_id)`, `FetchIcon(url)`, `Login` und weitere.
- Der Worker arbeitet die Queue **sequenziell** ab. Ein Request nach dem
  anderen hält den Rate-Limiter einfach und deterministisch.
- Ergebnisse/Fehler per Signal: `characters_loaded`, `stash_list_loaded`,
  `stash_items_loaded(league, stash_id, name, items, silent)` (die Liga
  reist explizit im Signal mit, siehe FALLSTRICKE_UND_WORKAROUNDS.md #10),
  `icon_loaded(url, bytes)`, `error(job, message)`, `rate_limit_changed(...)`.
- Icon-Downloads bekommen **niedrige Priorität** (eigene Queue oder
  Prioritäts-Queue): Erst Daten, dann Bilder.
- **Daten-Jobs laufen nur mit gesetztem Token.** `_skip_unauthenticated()`
  verwirft alles aus `_NEEDS_AUTH`, solange `client.has_token` False ist
  (Bootstrap/Login stellen die Anmeldung selbst her, Logout und der
  CDN-Icon-Download brauchen keine). Grund: `_build_ui()` reiht beim Start
  einen `FetchStashListJob` mit ein, noch bevor feststeht, ob überhaupt
  ein gültiges Token existiert — ohne diesen Guard ging der ohne
  `Authorization`-Header raus und kassierte einen garantierten 401
  (FALLSTRICKE #35). Passend dazu verwirft der `AuthError`-Handler das
  gespeicherte Token nur, wenn es auch mitgeschickt wurde: ein 401 ohne
  Token ist selbstverschuldet und sagt nichts über dessen Gültigkeit aus.

#### 4.5.1 Status-Text vs. Busy-Zustand — zwei getrennte Signale

`status(str)` trägt den Verlaufstext ("Lade Items: Currency 1 …"),
`busy_changed(bool)` steuert ausschließlich den Spinner. Die Trennung hat
einen konkreten Grund.

*Ursprünglicher Fehler:* `_dispatch()` sendete am Ende jedes Jobs
`status.emit("Bereit")`. Qt verarbeitet Cross-Thread-Signale auf dem
Main-Thread in der Reihenfolge des Absendens, deshalb traf dieses "Bereit"
stets nach `stash_items_loaded` ein und überschrieb die spezifischere
Meldung "Currency 1: 45 Items" sofort wieder. Auffällig war das nur bei
Tabs aus dem Netz; bei einem Cache-Treffer folgte kein "Bereit", das den
Text hätte verdrängen können.

*Lösung:* `run()` sendet `busy_changed(True/False)` per `try/finally` um
jeden Job, unabhängig von dessen Inhalt. `status.emit("Bereit")` bleibt
den Jobs vorbehalten, deren Ergebnis-Signal in der UI keinen eigenen
Abschlusstext setzt (Ligen, Charaktere, Stash-Liste). Jobs mit eigenem
Abschlusstext (`FetchStashItemsJob`, `FetchAllItemsJob`) senden es nicht.

#### 4.5.2 Job-Reihenfolge beim Start

`MainWindow.__init__` reiht `BootstrapJob()` vor dem Aufruf von
`self._build_ui()` ein, nicht danach. Der Grund (FALLSTRICKE #30):
`_build_ui()` ruft zuletzt `_populate_cached_leagues()` auf, das bei
vorhandenem Cache sofort `_on_league_changed()` und damit
`worker.submit(FetchStashListJob(liga))` auslöst.

Da der `ApiWorker` seine Queue strikt nach FIFO abarbeitet, liefe dieser
Job vor dem Bootstrap, wenn der Bootstrap erst danach eingereiht würde,
und zwar mit einem `PoeApiClient` ohne gesetztes Token. GGG antwortet mit
HTTP 401, woraufhin der `AuthError`-Handler das gespeicherte, tatsächlich
noch stundenlang gültige Token löscht. Der unmittelbar folgende Bootstrap
findet dann kein Token mehr vor. Ergebnis wäre ein überflüssiger Neu-Login
bei praktisch jedem Start mit gecachter Liga.

`submit()` ist reine Queue-Einreihung und funktioniert bereits vor
`worker.start()`. Maßgeblich ist die Reihenfolge der `submit()`-Aufrufe,
nicht die der umgebenden Funktionsaufrufe.

### 4.6 Icon-Cache (`services/icon_cache.py`)

- Cache-Ordner: `%LOCALAPPDATA%/PoE-VIEW2/cache/icon-cache/` (§4.81)
- Dateiname = Hash der URL (URLs enthalten Query-Parameter/Sonderzeichen).
- Ablauf: Cache-Hit → sofort `QPixmap`; Miss → `FetchIcon`-Job → Signal → Anzeige.
- Icon-CDN-Downloads laufen ebenfalls über den Rate-Limiter (eigene, milde Policy).

### 4.7 Persistenter Daten-Cache (`services/data_cache.py`)

Charaktere, Stash-Struktur und bereits geladene Items überstehen einen
Neustart. Als Speicher dient eine JSON-Datei
(`%LOCALAPPDATA%/PoE-VIEW2/data-cache.json`) statt einer Datenbank; der
Datenumfang von einigen hundert Items rechtfertigt keine.

- **Struktur:** `stash_trees: {Liga: [StashTab, …]}` (Baum OHNE Items — die
  Stash-LISTE der API liefert nie Items, die kommen ausschließlich vom
  Einzel-Tab-Endpunkt) getrennt von `items_by_league: {Liga: {stash_id:
  [Item, …]}}`, plus `last_loaded: {Liga: {stash_id: ISO-Zeitstempel}}`
  (wann ein Tab zuletzt erfolgreich geladen wurde — Basis für die
  Alters-Anzeige im Baum und den Hintergrund-Auto-Refresher, siehe §4.8) und
  `characters` (ligenübergreifend) sowie `account_name`.
- **In-Memory-Pendant:** `MainWindow` hält dieselbe Form bereits zur
  Laufzeit (`self._stash_trees`, `self._items`) — der Datei-Cache ist
  einfach ein Snapshot davon. Ein Liga-Wechsel prüft zuerst, ob die Liga
  schon bekannt ist (aus dieser Session ODER vom letzten Programmstart
  wiederhergestellt) und zeigt sie dann **sofort** an, während im
  Hintergrund trotzdem ein `FetchStashListJob` zur Bestätigung/Aktualisierung
  läuft (`_activate_stash_tree`) — der Aufrufer kann Live- und Cache-Daten
  nicht unterscheiden, dieselbe Rendering-Logik bedient beide.
- **Schreiben:** bei jeder relevanten Änderung (`_on_stash_list`,
  `_on_stash_items`, `_on_characters`) wird der volle Snapshot synchron neu
  geschrieben — bewusst keine Debounce-/Thread-Komplexität für diesen
  Datenumfang (siehe FALLSTRICKE_UND_WORKAROUNDS.md #9 falls das je zum
  Performance-Problem wird).
- **Vollständig oder gar nicht** (`services/atomic_json.py`, seit
  2026-08-05): geschrieben wird erst in eine Nebendatei mit Prozess-ID im
  Namen, dann per `os.replace` an ihren Platz geschoben — auf einem
  Laufwerk atomar. Vorher ging der Schreibvorgang direkt in die Zieldatei,
  und bei 52 MB dauert das lange genug, dass ein Absturz oder eine zweite
  Programminstanz ein Fragment hinterlassen könnte (FALLSTRICKE #65).
  Wichtig ist dabei das Zusammenspiel mit dem Überschreibschutz aus §4.24:
  Der vergleicht gegen den zuletzt GESCHRIEBENEN Umfang, und der ist nach
  einer unlesbaren Datei 0 — die kaputte Datei hätte ihn also stillgelegt,
  statt von ihm aufgefangen zu werden. Derselbe Weg schützt den
  Preis-Cache (§4.14).
- **Nur eine Instanz je Konto bewirtschaftet die Datei**
  (`services/instance_lock.py`, Peter 2026-08-05: "Zweitstart theoretisch
  ja, aber nur im Offline-Modus bzw. anderer Account"). Der Anspruch gilt
  PRO KONTO, nicht pro Programm: Zwei Fenster mit verschiedenen Konten
  schreiben in getrennte Dateien und verbrauchen getrennte
  Rate-Limit-Budgets (GGG zählt pro Konto, FALLSTRICKE #65). Bekommt eine
  Instanz das Konto nicht, läuft sie nur lesend — der Cache bleibt
  vollständig durchsuchbar, aber sie ruft nichts ab und schreibt nichts.
  Meldet sie sich mit einem anderen Konto an, wird sie vollwertig.
  Umgesetzt als Byte-Bereichs-Sperre (`msvcrt.locking`) statt einer
  Marker-Datei: Die Sperre hängt am Prozess und verschwindet mit ihm, es
  kann also keine verwaiste Sperre geben, die jemand aufräumen müsste.
  **Der Schutz sitzt im Worker** (`ApiWorker._skip_read_only`), nicht in
  den Klick-Handlern: Daten-Jobs entstehen an einem knappen Dutzend
  Stellen, und die nächste neue fiele sonst durch — dieselbe Überlegung
  wie beim pfad-unabhängigen Überschreibschutz (§4.24). Die gesperrten
  Knöpfe in der Oberfläche sind nur Höflichkeit, damit niemand ins Leere
  klickt.
- **Sicherung bei jedem Start** (`services/cache_backup.py`, Peter
  2026-08-06: "ein Backup mit Timestamp, das erst nach 24h gelöscht werden
  darf"). `MainWindow._backup_cached_data` läuft direkt nach
  `_restore_cached_data` und lange vor dem ersten `_persist_cache` — dem
  einzigen Zeitpunkt, an dem die Datei garantiert den Stand der VORIGEN
  Sitzung trägt.

  Die drei vorigen Cache-Schäden (#62 Datenverlust beim Ab- und
  Wieder-Anmelden, #65 zwei Instanzen, #66 ein Filter im Datenmodell, der
  sich beim Speichern durchschrieb) wurden je mit einem gezielten Wächter
  gegen genau ihren Fehler behoben. Die Sicherung ist die allgemeine
  Antwort: Sie greift auch gegen den Fehler, den noch niemand
  vorhergesehen hat.

  **gzip -6, an der echten Datei gemessen** (67,5 MB, 2026-08-06):
  kopieren 0,02 s / 67,5 MB · gzip -1 0,12 s / 12,4 MB · **gzip -6 0,33 s
  / 7,5 MB** · gzip -9 0,51 s / 7,7 MB. `-9` ist hier langsamer UND
  größer, kein Tippfehler. Erst durch die Kompression wird die
  24-Stunden-Regel bezahlbar: ein Tag voller Sicherungen kostet Megabytes
  statt Gigabytes. Bewusst synchron — eine Sicherung, die nebenher
  entsteht, könnte mit dem ersten Schreibvorgang um dieselbe Datei rennen,
  also mit genau dem, wogegen sie schützt.

  Vier Regeln, jede aus einem konkreten Versagen heraus: **Anlegen vor
  Aufräumen** (bräche das Anlegen ab, wären sonst die alten weg und die
  neue nicht da). **Die neueste bleibt immer** (sonst stünde man nach zwei
  Wochen Pause ganz ohne Sicherung da). **Unverändert wird nicht
  gesichert** — verglichen wird die mtime der Quelle mit dem Zeitstempel
  der neuesten Sicherung; ohne das verdrängten drei Neustarts hintereinander
  ältere, tatsächlich verschiedene Stände. **Fremde Dateien werden nie
  angefasst**: Der Zeitpunkt wird aus dem Dateinamen gelesen, was sich
  nicht als unsere Sicherung ausweist, bleibt liegen.

  `MAX_COUNT` ist nur eine Rückfallgrenze für den Fall, den die
  Altersregel nicht abdeckt (Neustart im Minutentakt mit Abrufen
  dazwischen). Zurückgespielt wird von Hand über den Explorer — kein
  Knopf, dieselbe Überlegung wie beim fehlenden Löschen-Knopf (Peter,
  2026-08-04: "zu gefährlich"). Das Hilfe-Fenster beschreibt den Weg.
- **"Aktualisieren" räumt den Item-Cache NICHT mehr leer:** Seit es
  Refresh-Buttons je Tab gibt, ist ein globales Verwerfen aller Items
  unnötig — der globale Refresh aktualisiert nur noch Stash-Liste und
  Charaktere.

#### 4.7.1 Status-/Alters-Symbol UND Item-Anzahl je eine eigene Spalte

`StashTree` hat vier Spalten: Name, **# (Item-Anzahl)**, Status und
**Pos.**

Die Status-Spalte zeigt genau einen von zwei sich gegenseitig
ausschließenden Zuständen: entweder "⬇" als reinen Text, solange der Tab
nie geladen wurde, oder, sobald er mindestens einmal geladen wurde, einen
Refresh-Button, dessen Beschriftung zugleich das Alter der Daten trägt.
Heute geladene Tabs erscheinen mit exakter lokaler Uhrzeit
("⟳ 14:32:46"), ältere mit Tagesangabe ("⟳ vor 3d",
`stash_tree.format_age()`). Ursprünglich stand dort pauschal "heute", was
jeden Auto-Refresh innerhalb desselben Tages unsichtbar machte
(FALLSTRICKE #29); die sekundengenaue Uhrzeit macht jeden 40-Sekunden-Tick
des Live-Refresh (§4.8) nachvollziehbar.

Die **#-Spalte** trägt die Item-Anzahl. Zuvor stand die Zahl als
"(N Items)" im Namen, was die Namensspalte unübersichtlich machte. Als
Quelle dient entweder die tatsächlich geladene Anzahl (`len(items)`, die
alles andere überschreibt) oder bei noch nicht geladenen Map- und
Unique-Kindern der API-Hinweis `metadata.items`, den GGG bereits vor dem
Laden mitschickt. Gruppen- und Ordner-Knoten zeigen die Summe ihrer
bekannten Kind-Anzahlen (`StashTree._refresh_ancestor_totals`, rekursiv
nach oben durchgereicht, sobald sich eine Zahl ändert).

Die **Pos.-Spalte** (2026-07-26) zeigt die 1-basierte Position eines Fachs
in der echten Truhen-Reihenfolge, geliefert von
`MainWindow._tab_positions()`. Peter fehlte ein Zeilenheader zum
"Durchzählen der echten Truhenfächer", wie ihn `QTableView` (ItemList) mit
seinem `verticalHeader()` hat — `QTreeView` kennt dieses Konzept nicht,
die Pos.-Spalte ist das Äquivalent dafür. `MainWindow` übergibt die
Positionen bei jedem Rendern (`set_stashes`, `set_children`) explizit mit;
`_stash_trees` muss dabei schon den neuen Stand tragen. Ordner- und
Gruppenknoten belegen keinen eigenen Truhenplatz und bleiben leer.

**Gezählt wird die Truhen-Leiste, nicht `_leaf_stashes`.** Die beiden
Listen beantworten verschiedene Fragen, und die Verwechslung war ein
echter Fehler: `_leaf_stashes` sind die ladbaren EINHEITEN, dort fällt ein
Map-/Unique-Eltern-Tab heraus (Container) und seine Sektionen sind die
Einträge. Direkt daraus nummeriert bekamen genau diese Spezial-Tabs gar
keine Position, während jede ihrer Sektionen eine verbrauchte und alle
folgenden Fächer verschob. In Peters echtem Cache ergab das für Standard
923 statt der tatsächlichen 391 Positionen — ein einziger Map-Stash belegte
dort 271 davon. `_tab_positions()` läuft deshalb über `_stash_trees` und
zählt, was in der Leiste einen Platz belegt; die Sektionen eines
Spezial-Tabs erben dessen Nummer, damit auch Items aus ihnen den richtigen
Truhenplatz anzeigen.

#### 4.7.2 Namensspalte nach Datenalter abgeblendet

Zusätzlich zum Alters-Text im Status-Button färbt `StashTree._apply_age_color`
die Namensspalte jedes geladenen Fachs ein: unter 1 Stunde normale
Textfarbe ("aktuell"), unter 3 Stunden leicht Richtung Hintergrund
gemischt, älter deutlicher (`_blend`, Faktoren 0.35 / 0.6). Bewusst kein
fest codierter Grauton (Peters ursprüngliche Idee war "Weiß/Hellgrau/
Dunkelgrau") — stattdessen wird die tatsächliche Theme-Textfarbe
(`QPalette.ColorRole.Text`) zur tatsächlichen Hintergrundfarbe
(`QPalette.ColorRole.Base`) hin gemischt, damit es auf hellem wie dunklem
Theme lesbar bleibt. Nie geladene Fächer sowie reine Ordner-/
Gruppenknoten (kein Zeitstempel) bleiben unangetastet.

Da das Alter auch ohne neue Daten weiterwandert, ruft
`MainWindow._update_auto_refresh_countdown` (der ohnehin laufende
Sekunden-Tick, §4.8) zusätzlich `StashTree.refresh_age_colors()` auf —
kein eigener Timer nötig.

Zusätzlich bekommt das zuletzt per `StashTree.mark_loaded()`
aktualisierte Fach Türkis statt der normalen Alters-Farbe
(`_mark_just_updated`) — sichtbar, welches Fach ein automatischer Sweep
(Refresh-Modus Single/Stash, §4.8) gerade angefasst hat, ohne im
40-Sekunden-Countdown danach suchen zu müssen. Es gibt immer höchstens
eine Türkis-Markierung; ein weiterer `mark_loaded()`-Aufruf lässt sie zum
neuen Fach wandern, das vorherige fällt auf seine reguläre Alters-Farbe
zurück. `set_stashes()` (Liga-Wechsel/Neustart) setzt die Markierung
zurück, da ein Fach aus der vorherigen Liga sonst irreführend wäre.

### 4.8 Hintergrund-Auto-Refresh (`MainWindow._maybe_auto_refresh`)

Der Auto-Modus hat zwei Pflichten und erledigt je Takt genau **eine**,
abwechselnd:

1. **Das gerade angezeigte Fach ODER der gerade angezeigte Charakter**
   (`MainWindow._current_stash_id` bzw. `_current_character_name`, beide
   schließen sich gegenseitig aus — siehe §4.13) — IMMER, unabhängig vom
   Alter (die 1-Tag-Schonfrist des Sweeps unten gilt hier nicht), damit
   die aktuell geöffnete Ansicht "lebt". Ist die
   Aggregat-/Alle-Tabs-Ansicht aktiv, sind beide `None` und dieser Schritt
   entfällt. Charaktere haben KEINEN eigenen Sweep (siehe §4.13) — nur
   das gerade offene Fach ODER der gerade offene Charakter wird hier
   behandelt, nie beide gleichzeitig.
2. **Der Sweep** (`_drive_auto_sweep`) — frischt nach und nach den Rest
   der Truhe auf.

Liefert die Pflicht, die gerade an der Reihe ist, nichts (nichts
geöffnet bzw. kein Sweep-Kandidat), übernimmt die andere noch im SELBEN
Takt, statt ihn verfallen zu lassen.

**Korrektur (FALLSTRICKE #27):** Ein stiller (`silent=True`) Treffer für
GENAU das gerade offene Einzelfach zeichnet inzwischen auch die sichtbare
Tabelle neu (`MainWindow._on_stash_items` prüft zusätzlich
`stash_id == self._current_stash_id`) — ursprünglich aktualisierte der
Live-Refresh nur den Cache/die Alters-Anzeige im Baum, nicht die Tabelle
selbst, "lebte" also gar nicht sichtbar. Ein stiller Treffer für ein
ANDERES Fach (der Sweep-Kandidat) oder während einer Aggregat-/Such-
Ansicht bleibt weiterhin unangetastet.

**Der Takt kommt vom Rate-Limiter, nicht aus einer Konstante**
(FALLSTRICKE #72). Bis 2026-08-21 hing Auto an einem eigenen `QTimer` mit
festen `AUTO_REFRESH_INTERVAL_MS` (40 s) und war damit der einzige Modus,
der GGGs tatsächliches Budget nicht las. An Peters echtem Log gemessen
(Sitzung 2026-08-21, 00:13–02:30): 195 Charakter-Abrufe, wo unter dem
Takt, den Single/Stash längst fahren, 632 hineingepasst hätten; das
300-s-Fenster stand im Median bei 8 von 30 Treffern. Auto steht deshalb
jetzt mit in `STEPPING_REFRESH_MODES` und hängt an derselben
`_drive_refresh_mode`-Kette (unten) — der eigene Timer ist entfallen.

Dass es bei EINEM Job je Takt bleibt, ist dabei kein Detail: Der
gerechnete Takt beschreibt den Abstand zwischen zwei *Requests*, nicht
zwischen zwei Ticks. Beide Pflichten in einem Takt wären der doppelte
Durchsatz, den die Rechnung zulässt — genau der Fehler hinter FALLSTRICKE
#34 und #47. Der frühere Schutz gegen einen Doppel-Abruf (Sweep-Kandidat
gegen `_current_stash_id` prüfen) ist dafür entfallen: Zwischen beiden
Pflichten liegt jetzt ein voller Takt, in dem das offene Fach seinen
Zeitstempel bereits aufgefrischt hat — es ist danach das jüngste und wird
von beiden Kandidatenauswahlen ("ältester zuerst") von selbst gemieden.

**Auswahl (`_pick_auto_refresh_candidate`):**

1. Kandidaten sind alle Tabs der **aktuell angezeigten Liga**, die entweder
   **noch nie geladen wurden** ODER deren letzter Ladezeitpunkt
   **mindestens `AUTO_REFRESH_MIN_AGE` (1 Tag)** zurückliegt — jüngere,
   bereits bekannte Daten fasst der Hintergrund-Worker nicht an ("man weiß
   ja, was man getan hat"). Noch nie geladene Tabs gelten
   als "unendlich alt" (`MainWindow._NEVER_LOADED`) und sind IMMER
   Kandidaten — die 1-Tag-Schonfrist gilt nur für bereits bekannte Daten,
   bei einem leeren Tab gibt es nichts zu schonen. So füllt sich der
   gesamte Stash über die Zeit von selbst, ohne dass jeder Tab einzeln
   angeklickt werden muss (z. B. bei 391 Tabs).
2. Tabs, deren Name `"Remove-only"` enthält, werden **nachrangig**
   behandelt — sie kommen nur dran, wenn es sonst keinen anderen
   Kandidaten gibt.
3. Aus den verbleibenden Kandidaten gewinnt der mit dem **ältesten**
   Ladezeitpunkt (noch nie geladene Tabs gewinnen dabei immer gegen jeden
   bereits bekannten, auch sehr alten Tab).

**Rückfall auf den Stash-Rundlauf (`_drive_auto_sweep`).** Die 1-Tag-Regel
oben lässt in einer durchgeladenen Liga — dem Normalfall — irgendwann
KEINEN Kandidaten mehr übrig, und dann tat der Sweep früher schlicht
nichts: In Peters Log vom 2026-08-21 ging zwischen 00:14 und 01:30, also
76 Minuten lang, kein einziger Sweep-Abruf raus, ohne jede Spur in der
Oberfläche (FALLSTRICKE #72). Liefert `_pick_auto_refresh_candidate`
nichts, übernimmt deshalb `_pick_stash_mode_candidate` — derselbe
Rundlauf, den der Stash-Modus fährt (gefüllte Fächer vor leeren,
Remove-only zuletzt, Fach-Liste am Rundenende). Die 1-Tag-Regel bleibt
trotzdem vorne: Sie beantwortet eine andere Frage als der Rundlauf — sie
holt Unbekanntes nach, er hält Bekanntes frisch. Weil Auto damit auch
`_stash_mode_list_refresh_due` erbt, wertet `_drive_auto_sweep` das Flag
mit aus; sonst bliebe es für immer stehen (nur der Stash-Modus setzt es
sonst zurück) und eine im Spiel umsortierte Truhe unentdeckt.

**Vorrang-Takt der Spezial-Eltern (`_pick_due_special_parent`).** Ein
Spezial-Tab (UniqueStash/MapStash), dessen Unter-Fächer einmal entdeckt
sind, ist keine ladbare Einheit mehr (`_flatten_stashes` überspringt
ihn) — und stand damit in KEINER Kandidatenauswahl mehr: Sein
Zeitstempel fror ein (Peters Unique-Tab zeigte "⟳ 7d ago" bei laufendem
Auto-Modus), und ein neu entstandenes Unter-Fach — die erste Unique
einer Kategorie legt eines an — hätte der Sweep nie entdeckt, ebenso
wenig das Verschwinden eines geleerten (FALLSTRICKE #82). Deshalb prüfen
BEIDE Sweep-Treiber (`_drive_auto_sweep` und der Stash-Zweig von
`_drive_refresh_mode`) vor der normalen Kandidatenwahl, ob ein
Spezial-Eltern-Tab der aktuellen Liga älter als
`SPECIAL_PARENT_REFRESH_AGE` (10 min) ist, der älteste zuerst;
404-Fächer bleiben außen vor (§4.50). Der feste, bewusst flotte Takt
statt der normalen Rotation (~100 min bei Peters Truhengröße) ist
Peters Entscheidung (2026-09-08): Die Antwort ist winzig (nur die
Kinderliste, keine Items, ~2 der ~128 Sweep-Abrufe pro Stunde), ein
"alle Kategorien vorhanden"-Kriterium gibt die API nicht her (GGG
liefert nur GEFÜLLTE Kategorien, die Gesamtzahl bliebe geraten), und
in der Liga-Stash-Liste trägt der Eltern-Tab auch keine Item-Zahl, an
deren Änderung man den Abruf hängen könnte (im echten Cache geprüft:
`metadata` enthält nur die Farbe). Die Antwort läuft über den normalen
`_on_stash_children`-Pfad — Zeitstempel, Übernahme der getauften
Kategorien (`_carry_over_stamps`) und Neu-Abflachung inklusive —, womit
nebenbei die Alters-Anzeige des Eltern-Knotens im Baum wieder stimmt.

**Budget-Schutz:** Vor jedem Auto-Refresh-Versuch prüft
`RateLimitManager.headroom_fraction()` (Minimum der "noch frei"-Anteile
über alle bekannten Policies/Regeln), ob mindestens
`AUTO_REFRESH_MIN_HEADROOM` (10 %) des Rate-Limit-Fensters frei sind —
sonst wird der Tick übersprungen. Nur eine kleine Notreserve, kein
50/50-Splitting: Auto- und manuelle Jobs laufen ohnehin durch dieselbe
FIFO-Queue und werden vom Rate-Limiter gleich gedrosselt, die Reserve
verhindert lediglich, dass ein manueller Klick ausgerechnet den letzten
freien Request vor einer 429-Sperre wegschnappt. Zusätzlich pausiert der Auto-Refresher
komplett, während der Worker gerade mit etwas anderem beschäftigt ist
(`_worker_busy`) oder ein Bulk-Load ("Alle Tabs laden") läuft — und
solange `MainWindow._logged_in` `False` ist (FALLSTRICKE #28: ein mitten
in der Session abgelaufener Token führte sonst dazu, dass JEDER Tick
erneut mit dem bereits als ungültig bekannten Token gegen die API lief —
real im Log beobachtet über mehrere Minuten alle 40s in Folge HTTP 401,
bis der Nutzer den Login-Button von Hand bemerkte). `_on_login_required`
setzt das Flag auf `False`, `_on_logged_in` wieder auf `True`.

Dasselbe Flag sperrt über `_update_online_controls_enabled()` auch die
Toolbar-Aktionen "⟳ Refresh", "⇊ Load All Tabs" und den
Refresh-Modus-Umschalter, solange kein Login besteht (FALLSTRICKE #46).
Ohne dieses Gate blieben sie anklickbar, weil der Daten-Cache Liga,
Charakterliste und Stash-Baum auch ohne Login sichtbar hält
(`_restore_cached_data`, §4.7) — ein Klick auf "Load All Tabs" öffnete
dann den Fortschrittsdialog, der zugehörige Job wurde vom Worker aber
lautlos verworfen (`ApiWorker._skip_unauthenticated`) und der Dialog hing
für immer bei 0 %. Bewusst NICHT gesperrt: Stash-Baum, Charakterliste,
Liga-Auswahl und "💾 Export CSV" — sie arbeiten mit bereits geladenen bzw.
gecachten Daten und sollen offline durchsuchbar bleiben.

**Job läuft "silent":** `FetchStashItemsJob(..., silent=True)` unterdrückt
sowohl den Status-Text (`ApiWorker._dispatch`) als auch das Umschalten der
sichtbaren Item-Tabelle (`MainWindow._on_stash_items`) — der Nutzer merkt
vom Hintergrund-Refresh nichts außer der aktualisierten Alters-Anzeige im
Baum. Das Ergebnis-Signal `stash_items_loaded` trägt seit diesem Feature
die Liga explizit mit (nicht mehr implizit über `self._current_league`
zum Zeitpunkt des Eintreffens) — sonst könnte ein spät eintreffender
Hintergrund-Job Daten einer inzwischen verlassenen Liga in die aktuell
angezeigte Liga einsickern lassen.

**Sichtbarer Nachweis:** Der Sweep-Zähler rechts in der Statusleiste
("Single — next update in 1s · X/Y tabs"; `MainWindow._update_refresh_status`
setzt Zustand und Zähler in EINE Anzeige, den Zähler liefert
`_sweep_counter_text`; bis 2026-08-04 ein eigenes Segment "Auto-refresh:
X of Y stash tabs updated") zählt die in dieser Session
still aktualisierten Tabs der aktuellen Liga gegen die Gesamtzahl der
Tabs — der Nutzer kann so jederzeit prüfen, dass der Hintergrund-Refresher
tatsächlich arbeitet. Gezählt wird pro Fach nur der **erste** stille
Ladevorgang DIESER SESSION (`_count_silent_refresh` führt ein eigenes,
NICHT persistiertes Session-Set `_auto_refresh_counted` je Liga) — bewusst
nicht anhand von `_last_loaded` (das überlebt Neustarts über den
Datei-Cache): Bei einer bereits vollständig heruntergeladenen Liga wäre
`already_loaded` für jeden Tab von Anfang an wahr, der Zähler bliebe dann
für immer bei 0 stehen, obwohl der Sweep sichtbar weiterläuft
(FALLSTRICKE #31).

**"Y" ist die Zahl echter Truhenplätze, nicht `len(_leaf_stashes)`.**
`_leaf_stashes` beschreibt die ladbaren EINHEITEN (§4.7.1) — für Map-/
Unique-Stashs zählt das jede Sektion einzeln, obwohl sie in der
Truhen-Leiste EIN Fach sind. `_sweep_counter_text` zählt "Y"
deshalb als `len(set(self._tab_positions().values()))` (eindeutige
Truhenplätze), und `_count_silent_refresh` dedupliziert "X" über
denselben Platz (`_tab_positions(league).get(stash_id, stash_id)`) statt
über die rohe `stash_id` — sonst zählen zwei Sektionen desselben Map-Tabs
als zwei aktualisierte "Tabs" (real beobachtet: "939" statt 391
tatsächlicher Fächer, FALLSTRICKE #36). `_tab_positions()` akzeptiert dafür
einen optionalen `league`-Parameter, da `_count_silent_refresh` mit der
Liga AUS DEM SIGNAL rechnet, nicht zwangsläufig der aktiven (FALLSTRICKE #10).

**Sekündliche Countdown-Anzeige** (`MainWindow._update_auto_refresh_countdown`,
per `QTimer`) zeigt zusätzlich entweder "&lt;Modus&gt; — next update in Xs"
(aus `_refresh_mode_next_due`) oder den Grund, warum der nächste Takt
nichts täte (`_refresh_idle_reason()`; im Auto-Modus zusätzlich
`_auto_refresh_blocked_reason()` — no league, busy, not logged in, league
ended, rate limit budget) — Anzeige und tatsächliches Verhalten
teilen sich dieselbe Guard-Methode, damit sie nie auseinanderlaufen.
Derselbe Sekunden-Tick treibt auch die Takt-Kette aller Modi an
(`_drive_refresh_mode`, unten) und ruft `RateLimitManager.snapshot()` ab und füttert
damit das Rate-Limit-Dashboard, unabhängig von echten Requests (siehe
§4.3, FALLSTRICKE #32).

**Refresh-Modus (`MainWindow._drive_refresh_mode`):** Ein Dropdown in der
Toolbar ("Mode: Auto / Single / Stash / Pause", additiv neben dem normalen
"Refresh"-Button) schaltet zwischen vier Strategien um:

- **Auto** — das oben beschriebene Verhalten (Standard): abwechselnd
  offene Ansicht und Sweep, im selben Takt wie die beiden folgenden Modi,
  aber mit der zusätzlichen Notreserve `AUTO_REFRESH_MIN_HEADROOM` für
  manuelle Klicks. Rechnerisch kommt damit jede der beiden Pflichten auf
  den doppelten Takt-Abstand (bei 30/300 s also rund 26 s) — mehr als die
  40 s von früher, und der Sweep läuft überhaupt erst wieder.
- **Single** — hält ausschließlich die aktuell gewählte Zeile (Fach oder
  Charakter, `_pick_single_target`) aktuell, im Takt von
  `steady_pace_interval_s()`. Weiterhin der schnellste Weg für EINE
  Ansicht: Ohne zweite Pflicht bekommt sie jeden Takt (rund 13 s).
- **Stash** — zyklisiert endlos durch die ganze Truhe der aktuellen Liga,
  gefüllte Fächer (Items > 0) vor leeren (`_pick_stash_mode_candidate`), im
  selben Takt. Sonst würde ein einmal als leer bekanntes Fach nie wieder
  geprüft, selbst wenn es inzwischen gefüllt wurde: sobald eine
  vollständige Runde durch alle AKTUELL gefüllten Fächer durch ist
  (`_stash_mode_round_picks` erreicht deren Anzahl), hängt sich EIN
  zusätzlicher Pick für das nächste noch leere Fach an, danach beginnt die
  Zählung neu. Bewusst kein fester Anteil (z. B. "jeder 10. Pick") —
  die Häufigkeit passt sich automatisch an die Truhengröße an (bei 5
  gefüllten Fächern alle 5 Picks eins, bei 80 gefüllten alle 80). Der
  Rundlauf durch die leeren Fächer (`_stash_mode_coverage_cursor`, ein
  Listen-Index) folgt dabei der FÄCHERREIHENFOLGE, nicht dem Alter:
  verschiebt der Nutzer im Spiel ein Fach weiter nach vorne, rückt es in
  `_leaf_stashes` ebenso weiter nach vorne und ist dadurch schneller wieder
  dran — mit Alter als Kriterium hätte diese Absicht keine Wirkung gehabt.
  Keine Sonderbehandlung nach Position (z. B. "die vordersten 10 immer
  frisch") — das soll später über eine Favoriten-Markierung gelöst werden,
  nicht über einen festen Index (Peter: stört sich an starren Positionen).

  Derselbe Rundenabschluss löst zusätzlich `_stash_mode_list_refresh_due`
  aus: der nächste Tick lädt (`_drive_refresh_mode`) statt eines weiteren
  Item-Picks einmalig die Fach-**Liste** still nach (`FetchStashListJob(...,
  silent=True)`, ausgewertet in `_on_stash_list`). Grund: Auto/Single/Stash
  aktualisieren sonst ausschließlich Items einzelner Fächer — verschiebt,
  benennt oder entfernt der Nutzer ein Fach im Spiel, bliebe das unsichtbar,
  bis er manuell auf "⟳ Refresh" klickt oder die Liga wechselt (Peters
  Rückfrage "Bekommen wir das mit?"). Läuft auch dann mit, wenn gerade kein
  einziges Fach leer ist — sonst bliebe eine komplett bekannte, aber
  umsortierte Truhe für immer unentdeckt. Kein fester Zeit-Takt: derselbe
  Rundenmechanismus wie beim Leer-Fach-Coverage-Pick, damit die Häufigkeit
  ebenso mit der Truhengröße skaliert, und dieselbe Rate-Limit-Policy wie
  Item-Abrufe (`stash-request-limit`, real bestätigt — anders als bei
  Charakteren gibt es hier KEINE getrennte Listen-Policy), also derselbe
  Budget-Topf.

  **Remove-only-Fächer** (`MainWindow._is_remove_only_tab`, Namensmuster
  wie bei §4.10) fallen, sobald einmal geladen, aus dem normalen Rundlauf
  der gefüllten Fächer raus (Peter, 2026-08-02: "da hier niemals neue
  Items hinzukommen und nur herausgenommen werden können") — sie kommen
  nur noch dran, wenn es sonst KEIN anderes gefülltes Fach gibt. Das
  bestimmt auch die Rundenlänge: sie zählen nicht mehr zu den Picks, nach
  denen der Coverage-/Listen-Refresh-Tick fällig wird. Vor dem ersten
  Laden sind sie von einem normalen leeren Fach nicht zu unterscheiden
  (`item_counts` kennt sie noch nicht) und laufen ganz regulär im
  Leer-Fach-Rundlauf mit — dieselbe Nachrangigkeit gilt schon länger für
  `_pick_auto_refresh_candidate` im Auto-Modus (oben), war für den
  Stash-Modus aber ein offener ToDo-Punkt.

- **Pause** — gar keine Hintergrund-Anfragen (Peter, 2026-07-30). Weder die
  Takt-Kette (Single/Stash) noch der 40s-Timer (Auto) feuern; manuelle
  Klicks, die ⟳-Buttons im Baum und "Load All Tabs" funktionieren
  unverändert und bekommen das volle Rate-Limit-Budget. Gedacht für den
  Fall, dass jemand das Budget bewusst freihalten will — etwa während
  parallel ein anderes PoE-Tool läuft oder nach einer Zwangspause. Die
  Umsetzung ist bewusst ein zusätzlicher Modus im vorhandenen Dropdown
  statt eines eigenen An/Aus-Schalters: die vier Zustände schließen sich
  gegenseitig aus, ein separater Schalter hätte widersprüchliche
  Kombinationen ("Stash-Modus AN, aber pausiert") möglich gemacht.
  `STEPPING_REFRESH_MODES` (= Single/Stash) hält die Unterscheidung
  "treibt sich selbst im Takt weiter" an einer Stelle; alle Guards, die
  vorher `!= "auto"` prüften, fragen jetzt diese Menge ab.

  Das Rate-Limit-Dashboard bekommt beim Umschalten in "Pause" sofort ein
  `(Paused)` neben dem Policy-Namen (`RateLimitDashboard.set_paused`,
  Peter 2026-07-30: "Wenn ich den Pause-Mode aktiviere verbleibt der
  Policy-Status unverändert"). Der Hinweis ist ein dauerhaft gemerkter
  Zustand in `RateLimitDashboard`, kein einmaliges `setText`: der ohnehin
  laufende Sekunden-Tick ruft `update_state` unabhängig vom Refresh-Modus
  auf (§_update_auto_refresh_countdown) und würde einen einmaligen Text
  sofort wieder überschreiben.

  **Die Verbrauchszahl ist der rohe, zuletzt gemeldete GGG-Wert — ohne
  Glättung.** Das war nicht immer so: fünf Runden lang (2026-07-30,
  FALLSTRICKE #45) wurde versucht, den Verbrauch zwischen zwei Requests
  gleitend "herunterzurechnen", zuerst pauschal-linear, dann exakt pro
  eigenem Treffer plus gemessenem Takt für den Rest. Auslöser war die
  berechtigte Beobachtung, dass der Wert bis zum vollen Fensterablauf
  stehen blieb und dann abrupt auf 0 sprang (`_decay_expired_rules`,
  weiterhin bewusst konservativ für die reale Warte-Entscheidung,
  FALLSTRICKE #34/#32). Die Annahme dahinter — GGGs Fenster altere
  gleitend, jeder Treffer falle genau `window_s` nach SEINEM Zeitpunkt
  einzeln heraus — erwies sich anhand echter Header-Logs
  (`RateLimitManager._log_header_detail`, siehe unten) als **falsch**:

  > Frische Session, 30/300s-Regel, keinerlei Altlast: der Zähler stieg im
  > ~11s-Takt sauber von 1 bis 27, blieb dann stehen und sprang **um 4-5 auf
  > einmal** — 11 solcher Sprünge im Abstand von durchschnittlich **59,7s**.
  > Ein einzelner Treffer kann unmöglich nach 65 Sekunden aus einem
  > 300s-Fenster fallen; GGG zählt diese Regel offenbar in **~5 Blöcken à
  > ~60s** (300 ÷ 5 = 60, und 60s ÷ 11s ≈ 5,4 Treffer passen exakt zu den
  > beobachteten Sprunggrößen), nicht gleitend pro Einzeltreffer.

  Die Konsequenz: `RateLimitRule.current` wird jetzt unverändert
  weitergereicht, kein Interpolieren mehr zwischen zwei Headern. Das ist
  nicht nur einfacher, sondern auch ehrlicher — der alte Ansatz hat ein
  falsches Modell fünf Runden lang immer genauer ausgebaut, statt die
  Grundannahme infrage zu stellen. `PolicyState.request_times`,
  `RateLimitRule.observe_unknown`/`drain_s`, `RateLimitManager.
  window_coverage()` und der Sync-Balken im Dashboard sind ersatzlos
  entfernt — sie modellierten alle dasselbe, jetzt widerlegte
  Gleitfenster-Verhalten.

  **`next_free_s` schätzt stattdessen den gelernten Block-Rhythmus.**
  `RateLimitRule.observe()` merkt sich JEDE beobachtete Absenkung
  (unabhängig von ihrer Größe) und lernt daraus den Abstand zwischen zwei
  Absenkungen (`drop_interval_s`). Ab der zweiten Beobachtung ergibt sich
  eine grobe Vorhersage: letzte Absenkung + gelernter Abstand − jetzt. Das
  ist explizit KEINE Zusage für einen bestimmten Treffer (das war die
  falsche Prämisse der Vorgänger-Rundem), sondern der Durchschnittstakt der
  Absenkungen selbst — im Dashboard deshalb immer mit `~` markiert
  (`12/30 · 300 s · next in ~0:52`). Ohne zwei beobachtete Absenkungen
  bleibt der Wert `None`, statt geraten zu werden — genau wie die
  ursprüngliche Motivation für dieses Feld: eine völlig normale Ruhephase
  soll nicht wie ein Hänger aussehen (Peter, 2026-07-30). An echten
  Header-Logs verifiziert: die Vorhersage läuft sauber auf 0 herunter und
  trifft den realen Sprung auf die Sekunde genau.

Single/Stash reservieren kein FESTES Budget für manuelle Klicks (anders
als Auto) — der Nutzer hat den Modus bewusst gewählt, um den Pool für
genau dieses Ziel einzusetzen. Eine Obergrenze gibt es trotzdem:
`rate_limiter.pacing_blocked()` stoppt den Takt, sobald das Fenster
ohnehin schon zu voll ist (§4.3, FALLSTRICKE #47). Ohne sie taktete der
Modus stur weiter, während ungetaktete Requests (Klicks auf ungeladene
Fächer, Liga-Wechsel, Programmstart) dasselbe Kontingent mitfüllten — die
Restmarge des berechneten Takts beträgt genau EINEN Treffer und war damit
sofort weg; real endete das in 289s Zwangspause. Die Pause steht im
Countdown-Label ("waiting for rate-limit headroom") statt eines bei 0s
hängenden Countdowns. Beide takten GLEICHMÄSSIG statt in
einem Burst, ausgelöst vom selben 1-Sekunden-Timer wie der Countdown
(`_refresh_mode_next_due`, ein `time.monotonic()`-Zeitstempel) — ein
Burst-dann-Warten hätte denselben Gesamtdurchsatz, sähe aber minutenlang
aus wie "nichts passiert" (für einen einmaligen Sofort-Burst gibt es
bereits "Load All Tabs"). Der Takt selbst kommt aus
`RateLimitManager.steady_pace_interval_s(self._refresh_mode_policy)` —
`_refresh_mode_policy` ist der beim EIGENEN letzten Job gemerkte
Policy-Name, nicht der globale `rate_limiter.last_policy`, der von jedem
beliebigen (auch fremden) Request überschrieben werden kann
(FALLSTRICKE #33). **Wird bei Liga- und Modus-Wechsel bewusst NICHT
zurückgesetzt** (FALLSTRICKE #48): die Policy einer Fach-Anfrage hängt am
Endpunkt-Typ, nicht an der Liga, ein Reset würfe `pacing_blocked()`/
`steady_pace_interval_s()` bis zum ersten Job der neuen Liga wieder auf
den kontaminierbaren globalen Fallback zurück — real beobachtet direkt
neben einem `FetchStashListJob` mit ANDERER Policy, der `_last_policy`
kurz zuvor überschrieben hatte.

Ein Liga-Wechsel selbst kann ebenfalls zur Fensterfülle beitragen:
`_on_league_changed` löst neben dem sofortigen Refresh-Modus-Tick auch
`FetchStashListJob(league)` aus, um die (evtl. veraltete) gecachte
Fach-Liste zu bestätigen. Bei mehreren schnellen Wechseln hintereinander
entfällt dieser Abruf, sobald `pacing_blocked("stash-list-request-limit")`
meldet, dass auch DIESES (von `stash-request-limit` getrennte) Fenster
schon zu voll ist — der gecachte Baum bleibt trotzdem sofort sichtbar, ein
späterer Auto-Sweep oder manueller Refresh bestätigt die Liste nach.

Die Fälligkeit des nächsten Takts setzt `_note_refresh_mode_job_done()`
beim EINTREFFEN der Antwort, nicht `_drive_refresh_mode()` beim Absenden.
Wartet der Rate-Limiter mitten im Job minutenlang (`check_and_wait`), wäre
eine beim Absenden gesetzte Fälligkeit längst abgelaufen und der nächste
Pick feuerte sofort hinterher — real hat sich daraus eine endlose Kette
aus 300s-Sperren aufgeschaukelt (FALLSTRICKE #34). Derselbe Handler
bedient alle drei Abschluss-Pfade (Fach, Charakter, Fehler), damit auch
ein Fehlschlag keinen Sofort-Retry auslöst.

Ein bewusster Auswahlwechsel bei einem Cache-Treffer löst KEINEN eigenen
Request aus. Das angeklickte Fach wird stattdessen als nächstes Ziel
vorgemerkt (`_prioritise_selection_in_refresh_mode` →
`_refresh_mode_priority_id`, einmalig) und beim nächsten regulären Takt
zuerst geladen. Eine frühere Fassung übersprang den Takt und lud sofort;
das war ein Extra-Request neben dem gleichmäßigen Takt und hat mit dazu
beigetragen, das Rate-Limit-Fenster auf die Sperrschwelle zu treiben
(FALLSTRICKE #34). Der konservative Weg kostet bis zu einen Takt
Wartezeit (~11s bei 30/300s), hält die Anfragerate dafür unabhängig vom
Klickverhalten konstant. Für Charaktere braucht es gar keine Vormerkung:
der Single-Modus zielt ohnehin immer auf die aktuelle Auswahl
(`_pick_single_target`).

**Migration von Bestandsdaten:** Cache-Dateien von vor dem
`last_loaded`-Feature enthalten keine Zeitstempel — ohne Gegenmaßnahme
blieben alle bereits geladenen Tabs für immer als "nie geladen" (⬇)
markiert und für den Auto-Refresher unsichtbar (Cache-Treffer lösen keinen
Fetch aus und würden daher nie einen Zeitstempel nachtragen).
`data_cache._backfill_last_loaded()` vergibt beim Laden die mtime der
Cache-Datei als konservativen Ersatz-Zeitstempel (siehe
FALLSTRICKE_UND_WORKAROUNDS.md #12).

#### 4.7.3 Kontextmenü: Alle öffnen/schließen

Dasselbe Kontextmenü trägt zusätzlich "▸ Expand All"/"▾ Collapse All"
(`StashTree._on_context_menu`, `QTreeWidget.expandAll`/`collapseAll`) —
anders als "🔍 View Raw Data" nicht an ein bestimmtes Fach gebunden,
sondern gilt für den ganzen Baum und steht deshalb IMMER zur Verfügung,
auch bei Rechtsklick auf einen Ordner oder in den leeren Bereich
unterhalb der letzten Zeile. Bei über 100 Fächern in tief verschachtelten
Ordnern (Map-/Unique-Sektionen, §4.10) wäre Knoten-für-Knoten-Aufklappen
sonst mühsam.

### 4.9 Rohdaten-Mini-Viewer (`ui/raw_data_viewer.py`)

Debug-/Inspektions-Werkzeug: Rechtsklick auf einen Stash-Tab
im Baum → Kontextmenü "🔍 Rohdaten anzeigen" → ein eigenständiges,
NICHT-modales Fenster (`RawDataViewer`, `Qt.WindowType.Window`) zeigt die
Tab-Daten als eingerücktes JSON.

- **Läuft parallel:** Da das Fenster nicht-modal ist, bleibt das
  Hauptfenster voll bedienbar — der Viewer blockiert nichts.
- **Folgt der Auswahl:** Einmal geöffnet, aktualisiert sich der Viewer bei
  JEDEM weiteren Tab-Wechsel automatisch (`MainWindow._update_raw_viewer`,
  aufgerufen aus `_show_items`) — ohne erneuten Rechtsklick. Das gilt
  sowohl für Klicks auf andere Tabs als auch für einen Refresh des gerade
  angezeigten Tabs. Nur `silent`-Hintergrund-Refreshs (§4.8) lösen bewusst
  KEIN Viewer-Update aus (dieselbe "silent lässt die Anzeige in Ruhe"-Regel
  wie bei Status-Text und Item-Tabelle).
- **Keine echten Rohdaten nötig:** Statt die HTTP-Response-Bytes gesondert
  zwischenzuspeichern, setzt `MainWindow._build_raw_stash_payload` die
  Tab-Metadaten (aus der bereits geladenen Stash-Liste) und die Items (aus
  dem Item-Cache) wieder zu einem Objekt zusammen. Das ist dank
  `extra="allow"` in allen pydantic-Modellen (`api/models.py`) verlustfrei
  — jedes Feld, das die API sendet (auch unbekannte/zukünftige), übersteht
  den Pydantic-Roundtrip. Spart einen weiteren Persistenz-Layer, der nur
  für diesen Debug-Viewer existieren würde.

### 4.10 Spezial-Tabs: MapStash & UniqueStash

Spezial-Tabs verhalten sich am Einzel-Tab-Endpunkt grundlegend anders als
normale Tabs: Die Antwort enthält **`children` statt `items`** — ein
Unter-Tab pro Map-Typ (MapStash) bzw. pro Unique-Kategorie (UniqueStash).
Die Items eines Unter-Tabs kommen ausschließlich vom
**Substash-Endpunkt** `/stash/<liga>/<eltern_id>/<kind_id>`
(`PoeApiClient.get_stash(league, stash_id, parent_id=...)`).

**Entdeckungs-Fluss (selbstorganisierend):**

1. In der Liga-Stash-LISTE sieht ein MapStash wie ein normaler Tab aus
   (keine children) → er zählt als Leaf und ist klick-/auto-refreshbar.
2. Sein erster Abruf liefert children → der Worker erkennt das
   (`_emit_stash_result`: children und keine items) und emittiert
   `stash_children_loaded` statt `stash_items_loaded`; jedes Kind bekommt
   dabei `parent` gesetzt (die API füllt das Feld nicht immer).
3. `MainWindow._on_stash_children` verankert die Kinder im Liga-Baum
   (`_stash_trees`), hängt sie per `StashTree.set_children()` unter den
   Knoten (OHNE Baum-Neuaufbau — Aufklapp-Zustand bleibt) und berechnet
   `_leaf_stashes` neu: Der Spezial-Tab ist jetzt Container (wie ein
   Ordner), seine **Kinder sind die ladbaren Einheiten** — mit eigenen
   ⬇/⟳-Markern, Refresh-Buttons, Cache-Einträgen und Zeitstempeln, exakt
   wie normale Tabs. Auto-Refresh (§4.8) und "Alle Tabs laden" arbeiten
   dadurch automatisch auch die Unter-Tabs ab (via `stash.parent`).
4. Klick auf ein Kind → `FetchStashItemsJob(..., parent_id=...)` →
   Substash-Endpunkt → Items wie gewohnt.
5. Klick auf den ELTERN-Knoten (Struktur bekannt) →
   `MainWindow._show_special_parent_aggregate()`: zeigt die Items ALLER
   bereits geladenen Unter-Fächer zusammen, mit dem Fach-Namen
   ("Map (Tier 1)") in der automatisch eingeblendeten Tab-Spalte
  ; Statuszeile nennt "X Items aus N von M geladenen
   Unter-Fächern". Kein API-Call — was fehlt, holt der Auto-Refresher
   oder ein Klick aufs jeweilige Fach.

**Merge-Pflicht beim Listen-Refresh:** Die Liga-LISTE kennt die Kinder von
Spezial-Tabs NICHT. Ohne Gegenmaßnahme würde jeder Listen-Refresh (Liga-
Wechsel, "Aktualisieren") die bereits entdeckten Kinder wieder verwerfen —
`MainWindow._merge_known_children()` überträgt sie deshalb in jede frisch
geladene Liste, bevor sie den alten Baum ersetzt. Auf **Ordner** wird dabei
nicht gepfropft (`elif not stash.is_folder`): die füllt `_nest_folder_members`
aus der Liste selbst, ein leerer Ordner ist also echt leer — sonst kämen im
Spiel herausgezogene Fächer wieder zurück.

**Ordner kommen flach (§`_nest_folder_members`, FALLSTRICKE #38):** Anders als
das Beispiel in `docs/api-notes/ggg-api.md` nahelegt, liefert GGG die Fächer
eines Ordners nicht im `children`-Array des Ordners, sondern als eigene
Einträge auf oberster Ebene, erkennbar allein am gesetzten `folder`-Feld
(echte Standard-Liga: 121 von 165 Einträgen). Ohne Umformung stünden sie im
Baum oben statt im Ordner und schöben sich zwischen die echten Fächer — die
Reihenfolge wich dadurch sichtbar von der im Spiel ab. `_nest_folder_members()`
hängt sie unter ihren Ordner und läuft an **beiden** Eintrittspunkten: in
`_on_stash_list` vor dem Merge und beim Cache-Laden
(`_restore_cached_data`), damit
bestehende Caches ohne Listen-Refresh geheilt werden. Kennt ein Ordner ein
Mitglied bereits, ersetzt der frische Eintrag den alten und übernimmt dessen
entdeckte Unter-Tabs — das beseitigt Dubletten, die vorher entstanden, wenn
ein Ordner sowohl flach als auch gepfropft im Baum hing. Die Zählsemantik
(§4.7.1, `_tab_positions()`) bleibt unberührt: jedes echte Fach behält genau
eine Nummer, Ordner selbst bekommen keine.

**Sektions-Gruppierung im Baum (nur Anzeige):** Ein Map-Stash kann 100+
Fächer haben — flach war das "uferlos". Der `StashTree`
gruppiert Map-Fächer deshalb nach `metadata.map.section` unter synthetische
Zwischenknoten: "Tier 1"–"Tier 16" (numerisch sortiert!), dann
"Unique Maps", dann "Special Maps" — jeweils mit Summen-Item-Zahl in der
**#-Spalte** (§4.7.1), nicht mehr im Namen (`group_map_children()` /
`grouped_leaf_label()`; Tier-Fächer heißen dort "Fach N" nach `map.index`,
Unique-/Special-Fächer nach `map.name`). Die Gruppenknoten tragen KEIN
`_DATA_ROLE` — nicht klick-/refreshbar, reine Ordnungshilfe. Die
Datenschicht (`_stash_trees`, `_leaf_stashes`, Cache, Auto-Refresh, Bulk)
bleibt bewusst flach; UniqueStash-Fächer (keine Sektions-Info) bleiben
auch in der Anzeige flach.

**Unique-Fächer werden nach dem ersten Item-Load "getauft":** Die API
liefert UniqueStash-Fächer völlig namenlos (nur `metadata.items` = Anzahl).
Sobald die Items eines Fachs erstmals geladen sind, bestimmt
`models.dominant_category()` per Mehrheitsentscheid die Item-Kategorie
("Two Handed Axe", "Ring", "Flask", …) und `MainWindow._stamp_category()`
schreibt sie als synthetischen Schlüssel `poeview_category` in die
Tab-Metadaten — damit landet sie im Datei-Cache und überlebt Neustarts;
der Baum-Knoten wird sofort umbenannt ("UniqueStash" → "Ring", Anzahl
steht separat in der #-Spalte). Der Auto-Refresher (§4.8) füllt die Namen
so über die Zeit von selbst auf.
Kategoriequelle (`models.item_category()`): Waffen nennen ihre Klasse als
erste Property (einziger Ort, wo die API sie direkt ausspricht), der Rest
läuft über die baseType-ENDUNG (endswith, nicht Substring — "Full
Ringmail" ist kein Ring!), Rüstungs-Properties als letzter Fallback →
"Body Armour". Der Rohdaten-Viewer (§4.9) filtert alle `poeview_*`-
Schlüssel heraus — er verspricht, die echte API-Antwort zu zeigen.

**GGG-Suffixe im `name`-Feld gelten NICHT als "schon echt benannt"**
(`models.is_ggg_suffix`, Peter 2026-07-30, Screenshot). Ein Zusatz-Hinweis
wie " (Remove-only)" steckt bei GGG im `name`-Feld des Kindes selbst statt
in einem eigenen Feld, erkennbar am führenden Leerzeichen — bislang nur
für Map-Kinder ausgewertet (Suffix an `metadata.map.name` anhängen). Bei
Unique-Kindern eines Remove-only-Tabs prüfte sowohl `display_name` als
auch `_stamp_category`/`_restamp_from_cached_items` bloß `tab.name.strip()`
— ein reiner Suffix ist damit truthy und wurde fälschlich als vollständiger
Name gewertet. Ergebnis: JEDES Kind eines Remove-only-Uniq-Tabs zeigte nur
noch "(Remove-only)" statt z. B. "Ring (Remove-only)", und die
Kategorie-Stempelung lief nie an, weil der Guard sie für "schon benannt"
hielt. `is_ggg_suffix()` bündelt die Erkennung an einer Stelle für alle
drei Verwendungen.

**Der Stempel muss einen erneuten Abruf des ELTERN-Fachs überleben**
(`_carry_over_stamps`, Peter 2026-07-30). `_on_stash_children` ersetzt die
Kind-Objekte komplett durch die frische API-Antwort — und dort sind
Unique-Kinder wieder namenlos. Ohne Übernahme fiel jedes bereits getaufte
Fach auf "UniqueStash" zurück, sobald das Eltern-Fach nochmal geladen
wurde; besonders auffällig nach "Load All Tabs", das Spezial-Tabs
grundsätzlich neu abruft (§4.10). Über `_persist_cache` wanderte der
Verlust gleich in den Datei-Cache. Übertragen werden ausschließlich
`poeview_`-Schlüssel, zugeordnet über die Fach-ID; alle echten API-Felder
gewinnt die frische Antwort (eine im Spiel geleerte Item-Anzahl darf nicht
am alten Stand kleben bleiben). Zusätzlich tauft
`_restamp_from_cached_items` namenlose Fächer neu, deren Items noch im
Cache liegen — damit heilen bereits beschädigte Cache-Dateien beim
nächsten Eltern-Abruf von selbst, ohne einen zusätzlichen Request.

### 4.11 Anforderungs-Spalten, Spalten-Filter, liga-weite Suche

**Anf.Lvl / Str / Dex / Int kommen direkt von GGG — kein PoEDB nötig.**
Die Stash-API liefert bei ausrüstbaren Items ein `requirements`-Array
(gleiche Struktur wie `properties`); Cache-Analyse 2026-07-10: 17.449 von
28.138 gecachten Items tragen es. Dank `extra="allow"` lag es längst
verlustfrei im Datei-Cache — es musste nur angezeigt werden. Fallstricke
bei den Namen (`models.req_level()` / `req_attribute()`):

- Attribute erscheinen mal kurz ("Str"), mal lang ("Strength") — beide
  Varianten real beobachtet, werden normalisiert.
- Heist-Ausrüstung trägt `"Level {0} in {1}"` ("Level 2 in Any Job") —
  das ist ein **Job**-Level; `req_level()` vergleicht deshalb exakt auf
  `"Level"` statt per startswith.

**Numerische Sortierung (`NUMERIC_SORT_ROLE`):** Der Proxy sortiert über
eine UserRole, die für Zahlenspalten echte Floats liefert (erste Zahl im
Anzeigetext, "+20%" → 20.0; "–" → -inf, landet also ganz unten) und für
Textspalten den kleingeschriebenen Text. Vorher verglich Qt die
Anzeige-Strings: "113" < "56". `ItemFilterProxy.lessThan()` bricht
Gleichstände (z. B. mehrere "-inf" ohne iLvl, oder mehrere gleichnamige
Items) zusätzlich über die Zeilennummer im Quellmodell auf — sonst würde
ein Filter-Toggle (Typ-Checkbox, Spalten-Filter) zuvor ausgeblendete,
gleichwertige Items ans Ende werfen statt an ihre alte Position
zurückzuholen (FALLSTRICKE #18).

**Spalten-Filter (Excel-artig):**
Header-Rechtsklick zeigt oben ein Eingabefeld für die angeklickte Spalte
(`QWidgetAction`), Enter übernimmt. Ausdrücke: `>=20`, `<45`, `=Text`,
`!=…`, sonst Teilstring; numerisch wird verglichen, sobald Operand UND
Zelle eine Zahl hergeben. Aktive Filter markieren den Header mit 🔍
(`ItemFilterProxy.headerData`-Override), sind UND-verknüpft untereinander
und mit dem globalen Suchfeld, und die Statuszeile nennt Treffer/Gesamt.
Bewusst NICHT persistiert (wie in Excel: Filter sind Arbeitszustand). Das
Eingabefeld trägt zusätzlich einen `QCompleter` über
`ItemTableModel.distinct_values(col)` — sortierte, eindeutige
Anzeigewerte der Spalte über alle geladenen Zeilen, contains-Matching
(passend zum Filter selbst) — Peter, 2026-08-02: "eine Art
Autovervollständigen mit Combobox über die Items in der Spalte"
(`MainWindow._build_column_filter_edit`).

**Zwei Vervollständigungen nebeneinander** (2026-08-06): Peter meldete
den Wunsch erneut an und präzisierte ihn: "direkt hinter dem Cursor
erscheint schon der passende Text, den ich nur noch durch Tab oder
return bestätigen muss." Gemeint war also die INLINE-Ergänzung, nicht die
Popup-Liste — die gab es seit dem 02.08., er hatte sie beim Arbeiten
schlicht nicht als das wahrgenommen, was er suchte. Beide bleiben
nebeneinander, weil sie Verschiedenes können: Die Inline-Ergänzung
(`column_filter.InlineCompleteLineEdit`) braucht einen PRÄFIX ("Main" →
"MainInventory") und setzt den Rest markiert hinter den Cursor; die
Popup-Liste sucht per Teilstring und findet "MainInventory" auch bei der
Eingabe "inv". Ergänzt wird ausschließlich beim WACHSEN der Eingabe —
sonst löscht die Rücktaste nur die Markierung, der Vorschlag steht sofort
wieder da, und man kommt nie mehr heraus. Eingesetzt wird der komplette
Treffer statt "Getipptes + Rest", damit im Feld am Ende genau die
Schreibweise steht, die in der Spalte vorkommt.

**View-relative Filter (Tab/Position) werden beim View-Wechsel gelöscht.**
Tab- und Position-Spalte sind relativ zur gerade angezeigten Quelle
(Charakter-Slot- vs. Truhenfach-Namen; Fach-Position vs. gar keine) — ein
Filter darauf verliert beim Wechsel zu einer anderen Quelle seinen Sinn
und kann dort ALLE Items unsichtbar machen, ohne erkennbaren Grund, wenn
die Spalte in der neuen Ansicht sogar automatisch ausgeblendet ist (Peter,
2026-08-02: "Tab->MainInventory gibt es im Stash nicht und es werden
deshalb keine Items angezeigt"). `MainWindow._clear_view_relative_column_
filters()` löscht deshalb genau diese zwei Filter an jeder Stelle, die auf
eine ANDERE Quelle umschaltet (Baum-Klick, Charakter-Klick, Aggregat/Suche
betreten) — nicht bei einem stillen Refresh derselben Ansicht. Filter auf
item-eigenen Spalten (Name, Base, Value, …) bleiben davon unberührt und
überleben einen View-Wechsel bewusst, sonst ginge der "mehrere Fächer
vergleichen"-Workflow bei jedem Klick verloren. Von Charakter zu
Charakter bleiben auch Tab- und Position-Filter stehen (seit 2026-12-15,
von Peter gemeldet: MainInventory angepinnt, denselben Charakter
angeklickt, Filter weg) — die Plätze heißen bei jedem gleich
(`_use_character_filters`).

**Eigene Filter je Seite (seit 2026-12-21).** Charakter- und
Truhenansicht haben je einen eigenen Satz aus Spaltenfiltern UND
Typ-Kästchen (Peter: "Meistens filter ich im Character-View nach
MainInventory und deaktiviere Currency, Maps, Div. Cards und Gems. Wenn
ich kurz in die Truhe schalte und zurück, sind die Filter bisher immer
gelöscht"). `MainWindow._use_filter_set(side)` merkt beim Seitenwechsel
den bisherigen Satz und setzt den der neuen Seite in einem einzigen
Filterdurchgang (`ItemFilterProxy.replace_filters`) — Fach, Auswahl,
"All Tabs" und die liga-weite Suche zählen zur Truhenseite; der Einstieg
ist `_clear_view_relative_column_filters`, der danach wie bisher den
Tab-/Position-Filter zwischen Fächern abräumt. Ein noch gedämpft
getippter Filter wird vorher angewandt und gehört damit zur alten Seite.
Gespeichert: die Spaltenfilter der gezeigten Seite wie bisher unter
`item_table/column_filters`, die der anderen unter
`item_table/column_filters_other_side` (mit Seitenname — daraus folgt
beim Start, welche Seite die gezeigten meinen; ohne Eintrag die Seite der
gemerkten Ansicht). Die Typ-Kästchen der gezeigten Seite stehen unter
`item_table/hidden_types` (Liste der ausgeblendeten Typ-Nummern), die der
anderen im selben Eintrag wie ihre Spaltenfilter. Bewusst ohne Hinweis in
der Filterleiste: Ein leeres Kästchen ist selbst sichtbar, ein
Spaltenfilter im schmalen Feld war es nicht (Peter, 2026-12-21).

**Liga-weite Suche:** Tippen ins
Suchfeld schaltet die Tabelle auf ALLE gecachten Items der aktuellen Liga
um (Tab-Spalte = Herkunfts-Fach), Leeren des Felds kehrt zur vorher
gewählten Ansicht zurück (`_current_stash_id` als Rückkehrziel; Baum-Klick
während der Suche beendet sie ebenfalls). Liga-Wechsel zieht eine aktive
Suche auf die neue Liga um. Eingrenzen auf ein Fach: Baum-Klick oder
Spalten-Filter auf der Tab-Spalte. Ein eingebauter Clear-Button
(`setClearButtonEnabled`) leert das Feld per Klick auf das "x" am rechten
Rand. `_league_wide_items()` (§4.13) liefert zusätzlich Ausrüstung und
Inventar aller bereits geladenen Charaktere derselben Liga mit; als
Herkunft steht dann "Charaktername: Slot" statt eines Fach-Namens,
Position und Baum-Hervorhebung entfallen mangels Truhenfach. Das gilt
gleichermaßen für "Alle Tabs laden" (`_show_aggregate`), da beide
dieselbe Aggregationsfunktion nutzen. Kam die Suche von einem Charakter,
führt Leeren des Felds seit 2026-12-20 auch dorthin zurück
(`_search_return_character`), vorher landete man bei "All Tabs".

**Häkchen "Selection only" (Peter, 2026-12-20):** begrenzt die Suche auf
das, was links ausgewählt ist — Fach, Ordner, mehrere Fächer oder
Charakter. Die Ansicht bleibt dabei stehen und wird nur gefiltert, es gibt
also kein Aggregat und keinen Rückweg. Drei Regeln:

- Der Suchtext bleibt beim Wechsel der Auswahl stehen und gilt dort weiter.
  Ohne Häkchen leert ihn die Auswahl, weil er sonst unbemerkt filterte;
  mit Häkchen ist genau das gewollt, und die Statuszeile sagt es dazu
  ("Searching only Currency: 1 of 3 items match …", samt nie geladener
  Fächer).
- Ist nichts ausgewählt ("All Tabs", frisch gewechselte Liga), sucht auch
  das Häkchen liga-weit. Eine leere Liste hülfe niemandem.
- Umschalten während einer Suche zieht sie sofort um, in beide Richtungen.

Ab Werk aus, gemerkt unter `item_table/search_selection_only`. Damit das
Häkchen nicht ins "»"-Menü der Werkzeugleiste rutscht, gibt das Suchfeld bei
schmalem Fenster nach (`_SearchField`, 150–260 px): Eine eingeschaltete
Begrenzung muss man sehen können.

Die globale Suche durchsucht Name, Typ, Tab, `explicitMods`,
`implicitMods` **und Properties**. Properties sind notwendig, weil
Map-Attribute wie Item Quantity, Item Rarity, Pack Size und Map Drop
Chance nicht in `explicitMods` stehen, sondern als eigene
`properties`-Einträge (`{"name": "Item Quantity", "values": [["+23%",
1]]}`). Ohne deren Text im durchsuchten Bereich waren betroffene Maps
über die Suche nicht auffindbar. `implicitMods` fehlte lange im
Suchindex, obwohl im Datenmodell längst vorhanden — eine Suche nach
einem Implicit (z. B. einem Ring-Widerstand) fand entsprechend nichts.

Seit 2026-12-20 gehören auch die **Zustandszeilen** dazu (`_state_text`):
(Double) Corrupted, Unidentified, Mirrored, Split, Fractured/Synthesised Item und
die Einflüsse ("Shaper Item"). Die API liefert sie als Merkmal statt als
Text, deshalb fehlten sie. Gemessen an Peters Bestand: 4632 von 4714
korrumpierten und alle 798 unidentifizierten Items waren mit dem Wort
nicht zu finden. Wie im Spiel trifft "corrupted" auch Items, deren Mods
oder Beschreibung das Wort enthalten (335 Stück).

**Regex-Suche und Socket-Muster (Umschalter ".*", standardmäßig AN).**
PoE hat keinen eigenen Socket-Filter: Spieler suchen im Spiel per
regulärem Ausdruck über den Item-Text und klicken sich diese Muster
üblicherweise auf [poe.re](https://poe.re) zusammen
([veiset/poe-vendor-string](https://github.com/veiset/poe-vendor-string)).
Ein 3-Link aus zwei roten und einem grünen Socket ist dort
`r-r-g|r-g-r|g-r-r` (alle Permutationen), "irgendein 4-Link" ist
`-\w-.-`, "irgendein 6-Link" `(-\w){5}`; mehrere Kriterien verknüpft der
Generator per `|` zu einer einzigen Alternation.

Damit dieselben Strings hier unverändert funktionieren, steht
`Item.socket_string` mit im Suchindex — Farben einer Link-Gruppe mit `-`
verbunden, Gruppen durch Leerzeichen getrennt ("R-R-R-R-R-R",
"B B-B-B-B-B"), exakt die Schreibweise, die PoE selbst durchsucht.
Neben R/G/B liefert die API auch `A` (Abyss), `W` (weiß) und `DV`
(Resonator); sie werden unverändert übernommen, sonst verschöbe sich die
Link-Zählung gegenüber der Anzeige im Spiel. **Gegen echte Daten
kreuzgeprüft:** über 6639 Items mit Sockets stimmen die Treffermengen von
`-\w-.-`, `(-\w){4}` und `(-\w){5}` exakt mit `max_links >= 4/5/6`
überein (405/123/82 Items, keine einzige Abweichung).

**Mehrere Begriffe, UND-verknüpft (2026-08-13).** Peter, mit dem
Hilfe-Fenster der Spiel-eigenen Truhensuche als Vorlage: "Bin mit der
Suche bei uns noch nicht zu 100% zufrieden." Bis dahin war der Suchtext
EIN Muster — `life resistance` fand nur Items, bei denen die beiden
Wörter buchstäblich nebeneinander stehen, und das kommt in Mod-Texten
praktisch nie vor. **38.128 der 59.042 Items in Peters Bestand (64,6 %)
tragen zwei oder mehr Mod-Zeilen**, und genau dort will man kombinieren.

Jetzt dieselbe Regel wie im Spiel: Leerzeichen trennen Begriffe, ALLE
müssen zutreffen, Anführungszeichen fassen einen mehrwortigen Begriff
zusammen. An Peters echten 715 Allflame-Items: `life resistance` 60
Treffer, `chaos resistance life` grenzt auf 4 ein, `"maximum life"`
schneidet gegenüber `maximum life` drei falsche weg.

Dass am Leerzeichen getrennt werden DARF, hängt an einer Eigenschaft der
poe.re-Muster: Sie enthalten keine Leerzeichen und bleiben deshalb ein
einziger Begriff. Ein Muster MIT Leerzeichen gehört ab jetzt in
Anführungszeichen — die einzige bewusste Verhaltensänderung, mit eigenem
Test festgehalten statt verschwiegen.

`compile_search()` (item_table.py) liefert die `SearchQuery` und wird von
BEIDEN Suchpfaden genutzt — dem Proxy und der On-Demand-Suche für große
Ligen (`_run_large_search`, §FALLSTRICKE #40) —, damit der Umschalter
überall identisch wirkt. Ein ungültiges Muster (beim Tippen praktisch
immer kurz der Fall, etwa nach einer offenen Klammer) fällt für SEINEN
Begriff still auf die Teilstring-Suche zurück, statt die Liste leerlaufen
zu lassen; dasselbe gilt für ein noch offenes Anführungszeichen, das bis
zum Zeilenende gilt.

**Sockel-Gems stehen mit im Suchindex**, wie im Spiel ("The Gems and
Microtransactions of those items are also searched"). Betrifft nur 125
Items in Peters Bestand — aber das sind die angelegten, und "wo steckt
eigentlich meine Determination?" ist genau die Frage, für die man sonst
jedes Teil einzeln anklickt.

**Feld-Suchen `ilvl:84` und `tier:16`**, ebenfalls aus der Spielsuche
("Search for item level by typing ilvl:X"). Peter: "Wir haben das zwar
schon über die Spalten gelöst, aber wenn jemand das genauso sucht, STRG+F
und dann ilvl:84, dann freut man sich wenn es funktioniert." **Exakt,
nicht "mindestens"** — von Peter bestätigt statt geraten; für Bereiche
bleiben die Spalten-Filter.

Umgesetzt als Marke IM Suchindex (`_field_tokens`: das Item bringt
"ilvl:84" als eigenes Wort mit) plus ein auf Wortgrenzen festgenageltes
Muster für den Begriff. Dadurch funktioniert es in beiden Suchpfaden ohne
Extralogik, und `ilvl:8` findet nicht alles von 80 bis 89. `ilvl:>=84`
bleibt bewusst ein gewöhnlicher Begriff und findet nichts, statt
stillschweigend etwas anderes zu tun, als dort steht.

**Woher die Tier kommt, war eine Messung wert.** Die erste Fassung las
eine Property "Map Tier" — und fand auf echten Daten nichts: Über 59.042
Items trägt KEIN EINZIGES diese Property, 13.417 tragen die Tier im
`typeLine` ("Map (Tier 6)", "Valdo's Map (Tier 11)"). Gegen die eigenen
Demo-Daten, in denen die Property erfunden war, sah alles richtig aus;
sichtbar wurde es erst bei der Gegenprobe am echten Cache. An allen
58.607 Items: `tier:6` 786 Treffer, `tier:16` 1362, `ilvl:84` 4510.

**Strg+F** (`MainWindow._focus_search_field`) springt ins Suchfeld und
MARKIERT den vorhandenen Text: Ein zweites Strg+F überschreibt die alte
Suche durch bloßes Tippen, lässt sie aber stehen, wenn man doch nur etwas
anhängen will. Der Modus wird in `ui-settings.ini`
gespeichert. **Kosten gemessen** bei 50.000 Items (die
`LIVE_SEARCH_ITEM_LIMIT`-Schwelle): 43ms für das komplexeste
poe.re-Muster, 10ms für eine gewöhnliche Klartextsuche (gegenüber 7,5ms
im Teilstring-Modus) — beides weit unter dem 350ms-Dämpfer und damit
nicht spürbar.

**Zeilen-Filter läuft gedämpft, nicht bei jedem Tastendruck sofort**
(`MainWindow._search_debounce`, `SEARCH_DEBOUNCE_MS = 350`, FALLSTRICKE
#39). Bei liga-weiten Aggregaten mit mehreren zehntausend Items (Peter,
2026-07-28: "All Tabs liefert mir 19704 Items") kostet
`ItemFilterProxy.setFilterFixedString()` → `invalidateFilter()` →
`filterAcceptsRow()` je Zeile spürbar Zeit — gemessen ~23-25ms pro
kompletten Durchlauf über ~20.000 Zeilen, dominiert vom Python↔Qt-
Aufruf-Overhead selbst, nicht vom String-Aufbau innerhalb der Zeile
(Caching des Haystacks brachte im Benchmark keinen messbaren Unterschied,
23 vs. 25ms). Bei jedem Tastendruck sofort angewendet, ruckelte das
merklich. `_on_filter_text_changed()` startet deshalb nur noch einen
Single-Shot-Timer neu (`QTimer.start()` auf einem bereits laufenden Timer
setzt ihn zurück); erst nach 350ms Tipppause wendet
`_apply_debounced_search_filter()` den Filter tatsächlich an. Das
Umschalten in/aus dem Aggregat (`_enter_search_all`/`_leave_search_all`)
bleibt bewusst SOFORT, da es ohnehin nur einmal pro Such-Session läuft,
nicht pro Tastendruck.

**Suchtext und Item-Haystack sind vorgerechnet, nicht pro Filterdurchlauf
neu gebaut** (`ItemFilterProxy._search_text_lower`,
`ItemTableModel._search_haystacks`/`_build_haystack()`). Bringt für den
oben gemessenen Fall selbst kaum etwas (der Aufruf-Overhead dominiert),
vermeidet aber unnötige Arbeit, wenn `invalidateFilter()` OHNE
Textänderung läuft — z. B. beim Umschalten eines Typ-Filters während eine
Suche aktiv ist.

**Der Dämpfer allein reichte nicht — der eigentliche Showstopper war eine
`O(n²)`-Falle in `_update_stack_sum()` (FALLSTRICKE #39, Problem 3).**
Peters Rückmeldung nach dem Dämpfer: "Jeder Buchstabe führt zu sehr langen
(Minutenlang) Pausen" — ein einziger Tastendruck reichte bereits. Ursache:
`_stack_sum_label` (§4.7) hing zunächst zusätzlich an `layoutChanged`/
`rowsInserted`/`rowsRemoved`. Mit angehängter `QTableView` (immer der
Fall) emittiert `QSortFilterProxyModel` bei einer Filteränderung NICHT
ein Signal, sondern eines PRO ZUSAMMENHÄNGENDEM BLOCK neu versteckter/
sichtbarer Zeilen — bei einer Textsuche über ein Aggregat mit über die
ganze Liste verstreuten Treffern (19704 Items, jede 50. passend) waren
das 395 einzelne `rowsRemoved`-Aufrufe für EINEN Suchtext. Jeder rief
`_update_stack_sum()` mit einer erneuten `O(sichtbare Zeilen)`-Schleife
auf — zusammen `O(n²)`, gemessen 9,5 Sekunden für einen simulierten
Tastendruck. Ein Benchmark OHNE angehängte `QTableView` (wie der erste
Benchmark oben) findet diesen Bug nicht: ohne View feuern diese Signale
gar nicht synchron.

`_stack_sum_label` hängt seither NUR an `modelReset` (garantiert genau
ein Signal pro `set_items()`-Aufruf, unabhängig von Zeilenzahl oder
Streuung). Überall sonst, wo sich der Proxy-Filter ändert, ruft der
jeweilige Aufrufer `_update_stack_sum()` stattdessen explizit und genau
einmal auf: `_apply_debounced_search_filter()`, `_on_type_toggled()`,
`_apply_column_filter()`, `_clear_column_filters()`. Derselbe
19704-Items-Testfall lief danach in 29ms statt 9,5s. **Regel:** Ein
Handler, der selbst über `proxy.rowCount()` iteriert, darf nie an
`rowsInserted`/`rowsRemoved`/`layoutChanged` eines
`QSortFilterProxyModel` hängen — nur `modelReset` feuert garantiert genau
einmal pro Änderung.

**"On demand" statt live oberhalb `LIVE_SEARCH_ITEM_LIMIT = 50_000`
Items** (FALLSTRICKE #40). Auch mit gedämpftem, günstigem Filterdurchlauf
bleibt ein Problem: `_enter_search_all()` baut beim ALLERERSTEN Zeichen im
Suchfeld das komplette ungefilterte Liga-Aggregat als Qt-Modell auf, bevor
überhaupt gefiltert wird — `ItemTableModel.set_items()` kostet dafür
gemessen ~0,66s bei 19704 Items, ~1,76s bei 50.000, ~3,76s bei 100.000,
~7,93s bei 200.000 (Peter, 2026-07-28: "andere haben noch viel größere
Truhen"). Das skaliert linear mit der Item-Zahl, unabhängig vom
Suchtext — ein Dämpfer allein kann das nicht beheben, weil schon der
ERSTE Tastendruck den vollen Aufbau auslöst.

Oberhalb der Schwelle wird das ungefilterte Aggregat deshalb NIE als
Qt-Modell aufgebaut. `_enter_search_all()` speichert `items`/`sources`/
`tab_indices`/`stash_ids` nur roh in `self._large_search_items`, leert die
Tabelle und zeigt "X items in this league — keep typing…". Läuft der
Dämpfer ab, übernimmt `_run_large_search()`: reine Python-Filterung direkt
auf den zwischengespeicherten Listen (`ItemTableModel._build_haystack()`
wiederverwendet, kein doppelter Code — kein Qt-Modell, kein
Python↔Qt-Aufruf-Overhead pro Zeile), danach bekommen NUR die Treffer via
`table_model.set_items()` eine Tabellenzeile. Während der Filterung zeigt
`QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)` eine Sanduhr
statt eines eigenen `QProgressDialog` — die Aktion ist kurz genug, dass
ein Dialog überdimensioniert wäre. `proxy.setFilterFixedString("")`
danach lässt Typ- und Spalten-Filter unverändert über die (jetzt kleine)
Ergebnismenge laufen. `"*"` bleibt bewusst die Ausnahme: zeigt weiterhin
buchstäblich alles, auch oberhalb der Schwelle — dafür nimmt der Klick
einmalig den vollen Modell-Aufbau in Kauf, da explizit angefordert.

Gemessen über den echten Code-Pfad, mehrere Läufe (der jeweils erste in
einem frischen Prozess ist durch Pydantic-/Qt-Kaltstart langsamer, kein
wiederkehrender Effekt): 50.000 Items ≈ 82ms, 100.000 ≈ 162ms, 200.000 ≈
350ms im eingeschwungenen Zustand, bis zu ~800ms beim allerersten
Suchlauf der Sitzung.

**`*` als Suchtext zeigt alles an**, gedacht für den Komplett-Export
einer Truhe oder Liga über den CSV-Export (`_visible_rows` exportiert
ohnehin die aktuell sichtbaren Zeilen). Technischer Haken:
`QSortFilterProxyModel.setFilterFixedString` escaped den Text intern für
die Regex (`"*"` wird zu `"\*"`), das zurückgelesene
`filterRegularExpression().pattern()` ist also nie der Rohtext.
`ItemFilterProxy` überschreibt `setFilterFixedString` deshalb und merkt
sich den unescapten Suchtext selbst.

**Lazy-Icon-Loading:** Aggregat-Ansichten (Suche, "Alle Tabs",
Spezial-Eltern) rufen `set_items(…, request_icons=False)` auf — Icons
werden erst angefordert, wenn Qt die Zeile tatsächlich malt
(`data()`/DecorationRole). Eifriges Anfordern würde bei ~15.000 Items
ebenso viele Icon-Jobs in die sequenzielle Worker-Queue schieben und
manuelle Klicks minutenlang hinter CDN-Fetches einreihen.

**Position-Spalte ("#3 (4, 7)").** Der Tab-Name allein unterscheidet
gleichnamige Fächer nicht, wie sie in der Praxis häufig vorkommen (etwa
mehrere Heist-Fächer). Die Position-Spalte zeigt deshalb zusätzlich die
1-basierte Position des Herkunfts-Tabs sowie die Gitter-Koordinate des
Items darin (`x`/`y` am Item).

`StashTab.index` ist als Tab-Nummer **nicht** geeignet: Der Wert bezieht
sich auf die Position innerhalb der Liga, in der ein Tab ursprünglich
angelegt wurde. Beim Liga-Ende wandern Fächer nach Standard und behalten
ihren alten `index`, sodass dort mehrere Fächer denselben Wert tragen
(FALLSTRICKE #21). `MainWindow._tab_positions()` leitet die Nummer
stattdessen aus der aktuellen Reihenfolge der API-Antwort ab (1-basierter
Platz in der Truhen-Leiste, siehe §4.7.1). Nur diese ist frei von
Liga-Historie. Items aus einer Map-/Unique-Sektion tragen dabei die Nummer
ihres Eltern-Tabs — das ist der Truhenplatz, an dem sie physisch liegen.

Anders als die Tab-Spalte verwaltet die Anwendung diese Spalte nicht
selbst: Sie bleibt auch im Einzelfach sichtbar, wo sie die Koordinate
innerhalb des geöffneten Tabs zeigt, und lässt sich über das Header-Menü
ein- und ausblenden. Die Tab-Nummer wird an jeder `set_items()`-Aufrufstelle
mitgegeben; `ItemTableModel` führt dafür `_tab_indices` parallel zu
`_sources`. Sortiert wird über `NUMERIC_SORT_ROLE` mit dem Tupel-Schlüssel
`(Tab-Nr., x, y)`, unbekannte Werte als `-inf`. Ohne diesen Schlüssel
sortierte die Spalte alphabetisch, "#10" landete also vor "#2".

**Baum-Hervorhebung bei Zeilenauswahl.** `ItemTableModel` führt
zusätzlich `_stash_ids` parallel zu `_sources` und `_tab_indices`.
`MainWindow._on_row_selected` ruft damit `StashTree.highlight_stash(stash_id)`
auf, was die nötigen Eltern-Ordner aufklappt, den Fokus auf den Knoten
setzt und ihn ins Bild scrollt. Besonders nützlich ist das in der
`*`-Ansicht, wo Items aus vielen Fächern gemischt erscheinen.

Entscheidend dabei: `highlight_stash` verwendet `QTreeWidget.setCurrentItem`
statt eines simulierten Klicks. Qt löst `itemClicked` (das Signal, an dem
`stash_selected` hängt) ausschließlich bei echten Mausklicks aus, nicht
bei programmatischen Selektionsänderungen. Die laufende Suche oder
Aggregat-Ansicht in der Item-Tabelle bleibt dadurch unverändert.

**Typ-Filter** (9 Checkboxen neben dem Liga-Feld,
`MainWindow.TYPE_FILTER_ENTRIES`; ursprünglich ein "Rarity-Filter" mit
vier Checkboxen, später um Gem, Currency, Divination Card und eine
Sammel-Kategorie erweitert): Normal/Magic/Rare/Unique/Gem/Currency/Div Card
(frameType 0–6) sowie **"Sonstige"** (`theme.OTHER_TYPE = -1`, pink) für
alles ohne eigene Kategorie, also Quest, Prophecy, Relic und unbekannte
frameTypes (`item_table._type_key()` ordnet jedem Item genau eine
Kategorie zu). Seit 2026-12-19 gibt es dazu **Map** (`theme.MAP_TYPE = -2`,
grau wie die Map-Symbole im Spiel; Peter: "wir bräuchten hier auch einen Filter für Maps"). Maps
haben keinen eigenen frameType, sondern den ihrer Seltenheit. Sie zählen
NUR als Map und nicht zusätzlich als Normal/Magic/Rare/Unique, sonst zeigte
"nur Rare" weiter die Map-Truhe. `models.is_map()` erkennt sie an der
Basis ("… Map" oder "… Map (Tier N)"), weil Guardian-, Vaal-Temple-,
Nightmare- und Valdo-Maps keine Tier tragen; gemessen an 62.155 Items in
Peters Cache. Die Checkboxen tragen keine Textlabel,
da die Typnamen dafür zu lang wären; stattdessen ist die Rand- und
Füllfarbe der Checkbox die Typ-Farbe (`theme.TYPE_FILTER_COLORS`), der
Name steht im Tooltip. Alle
neun sind standardmäßig aktiv. Abwählen blendet ausschließlich die
betreffende Kategorie aus (`ItemFilterProxy.set_type_visible`),
UND-verknüpft mit Text- und Spalten-Filtern.

### 4.12 Offline-Modus

Fällt die GGG-API aus, etwa an einem Patchday, war die Anwendung früher
praktisch unbenutzbar, obwohl der Datei-Cache (`data_cache.json`) längst
Stash-Daten enthielt. Ursache war, dass das Liga-Dropdown ausschließlich
über das Live-Signal `leagues_loaded` befüllt wurde. Ohne Netzwerk traf
dieses Signal nie ein, das Dropdown blieb leer, und ohne ausgewählte Liga
führte kein UI-Pfad zu den vorhandenen Cache-Daten.

**Erkennung (`api_worker._is_connectivity_issue`):** Unterscheidet
"wir sind offline" von echten Anwendungsfehlern, damit z. B. ein simpler
404 (falsch zusammengesetzter Substash-Pfad) NICHT fälschlich das
Offline-Banner auslöst:
- `httpx.TransportError` (DNS/Verbindung/Timeout) → immer Konnektivität.
- `ApiError` mit `status_code >= 500` → Server-/Wartungsfehler (502/503).
- `json.JSONDecodeError` → GGG liefert bei Wartung mitunter eine
  HTML-Seite mit HTTP 200 statt JSON; `resp.json()` scheitert dann.
- **`ApiError` mit 400 und der Begründung "League not found"** → ebenfalls
  Wartung, siehe unten. Die einzige gemessene 4xx-Ausnahme.
- Alles andere (4xx, `AuthError`, …) bleibt ein normaler Fehler.

**Die 4xx-Ausnahme, und warum sie so eng gefasst ist.** Die Regel "5xx ist
der Server, 4xx sind wir" hielt bis zum 2026-08-13. Peters Log jener
Nacht zeigt eine Wartung von 01:03:41 bis 01:17:41, 22 Abruf-Zyklen im
40-Sekunden-Takt, pro Zyklus eine Charakter- und eine Truhen-Anfrage im
Abstand von 170 ms:

| Endpunkt | Antworten während der Wartung |
|---|---|
| `/character/<Name>` | 22 × 503 |
| `/stash/<Liga>/<Id>` | **19 × 400**, 3 × 503 |

Der 400 trägt GGGs Umschlag `{"error": {"code": 2, "message": "Invalid
query; League not found"}}` — **und die Liga gab es die ganze Zeit**: Um
01:18:21 lieferte dieselbe URL wieder 200. Der Truhen-Endpunkt schiebt
die Schuld also auf die Anfrage, und zwar mit einer Begründung, die auf
die Liga des Nutzers zeigt.

Die Folge war kein Datenschaden, aber die Anwendung stellte sich vor die
eigene Diagnose: 19 Tracebacks im Log und 19 rote Meldungen über dem
Offline-Banner, das der 503 vom Charakter-Endpunkt korrekt gesetzt hatte.
Ausgerechnet die stillen Hintergrund-Refreshes, für die es die
Unterdrückung unten gibt, überschrieben es im 40-Sekunden-Takt.

Festgemacht ist die Ausnahme am **Text**, nicht am Fehlercode:
`_is_maintenance_bad_request()` prüft `status_code == 400` und
"league not found" in `ApiError.error_message`. Code 2 heißt bei GGG
allgemein "Invalid query" und träfe auch einen von UNS falsch gebauten
Substash-Pfad — genau den Fall, den die 4xx-Regel schützen soll. Ändert
GGG die Formulierung, fällt das Verhalten auf die laute Fehlermeldung
zurück statt auf ein verschlucktes Problem. Damit das überhaupt geht,
trägt `ApiError` seit demselben Tag `error_code`/`error_message` als
eigene Felder statt nur als Text in der Meldung (`client._ggg_error_
fields`, wegwerfend gegenüber Antworten ohne JSON).

`ApiWorker.run()` fängt jede Job-Exception zentral ab: Konnektivitätsfehler
setzen `self._offline` und emittieren `offline_changed(bool)` — aber NUR
bei einer tatsächlichen Zustandsänderung (kein Signal-Spam bei mehreren
aufeinanderfolgenden Fehlversuchen). Jeder erfolgreiche Job setzt
`_offline` automatisch wieder zurück (`else`-Zweig von try/except) — der
Zustand heilt sich selbst, sobald GGG wieder erreichbar ist, ohne dass der
Nutzer etwas zurücksetzen müsste. **Silent-Jobs** (Hintergrund-Auto-Refresh,
§4.8) unterdrücken bei einem Konnektivitätsfehler bewusst das
`job_error`-Signal — bei stundenlanger Wartung würde sonst alle 20 s eine
Fehlermeldung den Status-Text (und damit gefühlt das Offline-Banner)
überschreiben; manuelle Klicks bekommen die Meldung weiterhin. Statt
dessen melden sie `silent_job_failed`, und `MainWindow._on_silent_job_
failed` gibt die Kette des taktenden Modus frei wie ein Erfolg
(§_note_refresh_mode_job_done, Takt ab dem Fehlschlag). Ohne dieses
Signal blieb `_refresh_mode_pending` nach dem ersten stillen 502 stehen,
und der Hintergrund fragte nicht mehr ab, bis ein Zonenwechsel oder ein
Klick etwas holte (FALLSTRICKE #115). Erst diese weiterlaufenden Abrufe
bemerken die Rückkehr von GGG.

**Cache-first beim Start (`MainWindow._populate_cached_leagues`):** Das
Liga-Dropdown wird JETZT sofort nach dem Bau der UI aus
`self._stash_trees` (bereits aus dem Cache restauriert) befüllt —
komplett unabhängig davon, ob `BootstrapJob`/`FetchLeaguesJob` je eine
Antwort bekommen. Trifft später die LIVE-Ligenliste ein, ersetzt
`_on_leagues` das Dropdown wie bisher vollständig. Nebeneffekt: Gecachte
Stash-Daten sind jetzt sogar ohne gültiges Token durchsuch-/exportierbar
— ein Klick auf einen bereits geladenen Tab zeigt ihn aus
`self._items`, ganz ohne Netzwerk-Zugriff.

**Sichtbare Markierung:** Ein permanentes Banner in der Statusleiste
("📴 Offline — GGG nicht erreichbar, zeige zwischengespeicherte Daten",
`MainWindow._on_offline_changed`) — bewusst ein EIGENES Label, nicht der
transiente `_status_msg`, sonst würde die nächste "Lade …"-Meldung es
sofort wieder verdecken. Zusätzlich markiert `StashTree.set_offline(True)`
jeden bereits geladenen Tab im Baum: aus dem Refresh-Button "⟳ vor 3d"
wird "📴 vor 3d" (Tooltip erklärt, dass es Cache-Daten sind) — genau die
vom Nutzer gewünschte Kennzeichnung "dass das Truhenfach aus dem
Offline-Cache kommt". Nie geladene (⬇) Tabs bleiben unverändert, für sie
gibt es online wie offline nichts zu zeigen. Der Button bleibt klickbar —
ein Klick versucht trotzdem ein Neuladen und ist damit der Weg, wie die
App die Rückkehr aus der Wartung überhaupt bemerkt.

**Rote Leiste über der Item-Liste (`ui/offline_bar.py`, 2026-12-18):**
Peter hatte bei einem 502-Ausfall Statuszeile und LED übersehen und sich
über fehlende Items gewundert ("so dass man sofort sieht, dass was
falsch läuft"). Statt kursiver Schrift — fällt in einer dichten Liste
kaum auf und sagt nicht, wie alt die Daten sind — eine Leiste in der
Form der Filterleiste (§4.62), rot statt bernsteinfarben: "GGG is not
reachable since 16:06:14 — the list shows the state of 16:04:56". Die
zweite Zeit ist der letzte Abruf mit Daten (`_note_api_data`, an
`character_items_loaded` und `stash_items_loaded`). Nach der Rückkehr
bleibt sie als "GGG is back — the next update may still be behind"
stehen, bis der NÄCHSTE Abruf mit Daten kommt: Der erste nach einem
Ausfall kann einen älteren Stand tragen (FALLSTRICKE #114). Der Abruf,
der GGG wieder erreicht, zählt dafür nicht — der Worker meldet "online"
erst nach ihm. Farben gerechnet (`theme.OFFLINE_BAR_COLORS`): Text/Grund
9,7 bzw. 8,3; gegen den Fenstergrund ΔE 22,6, gegen die Filterleiste
24,1.

---

### 4.13 Charakter-Ausrüstung (`MainWindow._on_character_selected`)

Klick auf einen Charakter zeigt Ausrüstung + Inventar in derselben
Item-Tabelle wie Stash-Fächer — bewusst KEINE eigene Paperdoll-Ansicht,
um die gesamte vorhandene Infrastruktur (Spalten, Filter, Suche
innerhalb der Ansicht, Icon-Lazy-Loading, CSV-Export) wiederzuverwenden.

**Endpunkt:** `GET /character/{name}` (`PoeApiClient.get_character_items`)
liefert ein `character`-Objekt (Singular, wie `stash` beim Einzel-Tab)
mit den Item-Listen `equipment`/`inventory`/`jewels`/`rucksack` — der
Client fasst alle vier zu einer einzigen `list[Item]` zusammen. Diese
Feldnamen stammen aus der offiziell dokumentierten GGG-Schema-Beschreibung;
anders als sämtliche Stash-Strukturen in diesem Projekt sind sie **NICHT**
an echten Rohdaten verifiziert (kein Zugriff auf einen echten
Charakter-Endpunkt-Response beim Bau dieses Features) — siehe
FALLSTRICKE_UND_WORKAROUNDS.md #26. Fehlende Listen werden als leer
behandelt statt einen Fehler zu werfen.

**Slot statt Tab:** `Item.inventoryId` (neues typisiertes Feld, z. B.
`"Weapon"`, `"BodyArmour"`, `"MainInventory"`) übernimmt die Rolle der
Tab-Spalte — exakt dasselbe Muster wie bei den Stash-Aggregat-Ansichten
(§4.10/§4.11), nur dass hier der Ausrüstungs-Slot statt des Tab-Namens
steht. Kein Truhenfach ist beteiligt: `_current_stash_id` wird auf `None`
gesetzt (keine Baum-Hervorhebung), die Position-Spalte zeigt nur die
Item-Koordinate, falls die API eine liefert (bei ausgerüsteten Items
vermutlich nicht, bei Inventar-Items evtl. schon).

**Cache-Verhalten identisch zu Stash-Fächern:** `MainWindow._character_items`
(Charaktername → Items) + `_character_items_loaded` (→ ISO-Zeitstempel)
werden wie `_items`/`_last_loaded` in `data_cache.CachedData` persistiert
(überlebt einen Neustart) und überleben ohne Login/Netzwerk (analog
§4.12 Offline-Modus — cache-first, kein Zwang zum erneuten Abruf).
Ein Klick auf einen bereits geladenen Charakter zeigt sofort den Cache,
kein automatisches Neuladen. `_on_character_items` prüft
`name == self._current_character_name` (analog
`_on_stash_items`/`league != self._current_league`), damit ein spät
eintreffendes Ergebnis eines inzwischen abgewählten Charakters nur noch
gecacht, aber nicht mehr angezeigt wird.

**Aktuell halten: zwei Wege, analog zu den Stash-Tabs.** Wie oft GGG das
Charakter-Inventar serverseitig aktualisiert, ist nicht dokumentiert und
ließ sich nicht verlässlich ermitteln. Die Anwendung macht deshalb
stattdessen ihre eigene Aktualität kontrollierbar:

1. **Automatisch, nur der gerade angezeigte Charakter:** Ist
   `_current_character_name` gesetzt, nimmt `_maybe_auto_refresh` (§4.8)
   ihn statt des Stash-Fachs als "aktuelle Ansicht"-Job (`silent=True`,
   `FetchCharacterItemsJob`) — beide schließen sich gegenseitig aus, pro
   Tick geht höchstens einer der beiden raus. Anders als Stash-Tabs haben
   Charaktere KEINEN eigenen Sweep-Mechanismus: Die Charakterliste ist
   klein genug, dass "andere Charaktere irgendwann von selbst auffrischen"
   keinen Mehrwert hätte — nicht angezeigte Charaktere bleiben unverändert,
   bis sie angeklickt oder manuell aktualisiert werden.
2. **Manuell, für JEDEN Charakter:** Rechtsklick in der Charakterliste →
   "⟳ Aktualisieren" (`CharacterList.character_refresh_requested` →
   `MainWindow._on_character_refresh`) — bewusst AM Cache vorbei, analog
   `_on_stash_refresh`, und schaltet die Ansicht auf diesen Charakter um
   (wie ein Klick, nur mit erzwungenem Neuladen statt Cache-Treffer).

**Der Level in der LISTE kommt aus einem anderen Endpunkt als die
Charakterdaten** (`MainWindow._apply_level_to_character_list`,
FALLSTRICKE #73). `_all_characters` — und damit die Beschriftung "Name
(Klasse Level)" — füllt ausschließlich `GET /character` (Plural). Der
läuft praktisch nie: in Peters Log 4 Listenabrufe gegen 1301
Einzelabrufe, der letzte beim Programmstart. Ein Charakter, der während
der Sitzung von Stufe 13 auf 24 stieg, stand deshalb stundenlang mit
"13" in der Liste. Der richtige Wert lag dabei die ganze Zeit vor:
`GET /character/{name}` liefert ihn mit, das Signal
`character_snapshot_loaded` trägt ihn — er landete nur ausschließlich im
Leveling-Feld (`_XpWatch`), nie in der Liste daneben.
`_on_character_snapshot` schreibt ihn jetzt zusätzlich in den passenden
`Character` und zeichnet die Liste neu, aber nur bei echter Änderung.

Die Listenabrufe zu häufen wäre der falsche Hebel gewesen:
`character-list-request-limit` ist mit real 2 pro 10 s und 5 pro 300 s
die knappste Policy überhaupt, und die Antwort enthält nichts, was hier
nicht schon vorliegt. Was der Weg NICHT abdeckt und auch nicht abdecken
kann: ein Charakter, der gar nicht abgerufen wird, altert weiter vor
sich hin, und ein im Spiel neu angelegter taucht erst beim nächsten
echten Listenabruf auf (Programmstart, Liga-Wechsel, "⟳ Refresh").

Weil die Liste dadurch mitten im Spielen neu gezeichnet wird, stellt
`CharacterList.set_characters` die Auswahl wieder her — über den
**Namen**, nicht die Zeilennummer: Die Liste ist nach Level sortiert,
ein Aufstieg kann den Charakter also verschieben. `setCurrentItem` löst
kein `itemClicked` aus, die Wiederherstellung kann somit keinen Abruf
nach sich ziehen.

---

### 4.14 Preis-Anzeige (`api/ninja.py`, `services/price_cache.py`)

Value-Spalte in der Item-Tabelle + Gesamtwert in der Statuszeile, auf
Basis der öffentlichen poe.ninja-Economy-API. Umfang bewusst begrenzt
(Entscheidung siehe ToDo.md): alle Preis-Kategorien AUSSER `BaseType`
(Rare-Item-Basen — mit Abstand die teuerste Kategorie beim Abruf, und
ohne iLvl-/Influence-Bewertung ohnehin unzuverlässig). Rare-Items ohne
Basis-Preis bleiben deshalb grundsätzlich ohne Wertangabe.

Die Spalte zeigt den Wert des ganzen Stapels, den Einzelpreis nennen seit
2026-12-19 der Zeilen-Tooltip und das Item-Feld (`item_table.price_text`,
"Price: 3.21c each × 48 = 154c"). Unter 10 Chaos rechnet
`format_unit_price` genauer als die Spalte: Ein Scroll of Wisdom kostet
0,019c und stünde sonst als "0.0c" da. Ab einem Divine steht der Betrag in
Chaos dahinter ("2.1div (500c)"). Im Item-Feld hängt der Preis an der
ersten Zeile, eine eigene kostete bei fester Höhe eine Mod-Zeile. Treffen
die Preise erst nach der Auswahl ein, baut `_refresh_detail` das Feld neu.

**API-Instabilität als Designvorgabe:** poe.ninja hat seine komplette
Preis-API am 2026-06-28 ohne Vorankündigung umgestellt — jede zu diesem
Zeitpunkt kursierende Doku (inkl. mehrerer GitHub-Repos) war schlagartig
falsch (`/api/data/currencyoverview` liefert seither 404). Die aktuellen
Routen wurden empirisch ermittelt:

- `/poe1/api/economy/stash/current/currency/overview?league=X&type=Currency|Fragment`
  → `lines[].currencyTypeName`/`chaosEquivalent`
- `/poe1/api/economy/stash/current/item/overview?league=X&type=…`
  → `lines[].name`/`chaosValue` (+ `gemLevel`/`gemQuality`/`corrupted`
  bei Gems, `links` bei Weapons/Armour)
- `/poe1/api/economy/exchange/current/overview?league=X&type=…`
  → `items[].id→name` getrennt von `lines[].id`/`primaryValue`

`fetch_price_index()` behandelt jede Kategorie einzeln als best-effort:
schlägt eine fehl (Netzwerk, eine erneute stille API-Umstellung), fehlt
nur diese eine Preisgruppe — kein Abbruch, keine Exception nach außen.
Traffic ist gering: alle ~30 Requests zusammen ≈ 1,2 MB komprimiert pro
Liga (real gemessen), da jede Anfrage eine ganze Kategorie statt eines
Einzel-Items liefert.

**Die Kategorien wandern mit den Seasons.** Covens of Umbra (3.30.0,
gemessen 2026-11-15): Scarabs gibt es nicht mehr, "Scarab" und
"HelmetEnchant" waren in Covens und Standard leer und fielen heraus. Die
Threads, die die Scarabs ersetzen, stehen in der EXCHANGE-Kategorie
"Fragment" (76 Einträge); die Stash-Route mit `type=Fragment` kennt nur
10 Fragmente ohne Threads. "Astrolabe" und "Runegraft" gab es schon
länger und fehlten. "AllflameEmber" hat auch nach Allflame noch
Einträge und bleibt. **Falle:** Eine unbekannte Kategorie liefert 200
mit leerer Liste, keinen Fehler — geratene Namen fallen nicht auf. Die
Threads fanden sich erst über die Exchange-Route mit `type=Fragment`;
die Seite selbst lädt ihre Kategorien per Skript, im HTML stehen sie
nicht. Nach jedem Season-Start: jede Kategorie gegen die neue Liga
zählen (Einträge je `type`), leere prüfen, neue Item-Arten der Season
über die Exchange-Route suchen.

**Währungen kommen seit 2026-12-13 aus der Exchange-Route**
(FALLSTRICKE #106): Die ältere Currency-Route war für Covens verwaist
(27 Zeilen aus je gut einem Dutzend Angeboten, Scroll of Wisdom 10,1 c).
Die Exchange-Abfrage `type=Currency` läuft nach ihr und überschreibt;
die alte Route bleibt Rückfall für Namen, die die Exchange nicht führt.
Bei der Season-Prüfung also auch die Zeilenzahl der Currency-Route
gegen die Exchange-Route halten.

**Drei Fälle, in denen der Item-Name allein nicht zum richtigen Preis
führt** (`PriceIndex`, drei getrennte interne Dicts: `_simple`/`_gems`/
`_links`):

1. **Gems** tragen bei poe.ninja mehrere Preis-Varianten pro Name
   (Level/Qualität/Corrupted) — real beobachtet bis Faktor 13 Unterschied
   zwischen benachbarten Varianten. `PriceIndex._gem_price` verlangt einen
   EXAKTEN Treffer auf allen drei Werten; ohne exakte Übereinstimmung gibt
   es keinen Näherungswert, sondern `None` (unbekannt) — ein falscher Preis
   um eine Größenordnung wäre schlimmer als gar keiner.
2. **Unique Weapons/Armour** werden ab 5-/6-Link separat bepreist (alles
   darunter bzw. ohne Sockets läuft unter einem Basis-Preis, Bucket
   `None`) — dafür trägt `Item` seit diesem Feature `sockets: list[Socket]`
   und `max_links` (größte Socket-Gruppe). `PriceIndex._link_price`
   matcht auf den passenden Bucket, mit Fallback auf den nächst niedrigeren
   bekannten (ein Item mit 6 Links, für das kein 6-Link-Preis gelistet
   ist, bekommt den 5-Link- bzw. sonst den Basis-Preis statt gar keinen).
3. **Chaos Orb** ist ein eigener Sonderfall: poe.ninja listet die
   Referenzwährung nicht gegen sich selbst (kein `chaosEquivalent`-Eintrag
   für "Chaos Orb"). `PriceIndex` seedet ihn deshalb fest mit `1.0`.

**Und ein Fall, in dem poe.ninjas eigene Zahl nicht stimmt.** Die
Currency-Route veröffentlicht `chaosEquivalent` aus der "receive"-Seite
des Handels, und die hat einen Boden: Das kleinste Verhältnis, das die
Handelsseite ausdrücken kann, ist 1:1. Jede Währung unterhalb eines
Chaos bekommt dadurch glatt 1 c — in der Liga Allflame real 20 von 67
Währungen, aus einem vollen Stapel Schriftrollen wurden so 40 c
(FALLSTRICKE #63, Peter 2026-08-05). Die "pay"-Seite derselben Zeile
trägt den echten Kurs (246 Rollen pro Chaos). `currency_chaos_value()`
rechnet deshalb aus der pay-Seite, wenn die receive-Seite genau auf dem
Boden steht und die pay-Seite ihr widerspricht — und holt nebenbei die
Stellen zurück, die `chaosEquivalent` durch Rundung auf zwei
Nachkommastellen verliert (0,01483 → 0,01, bei fünfstelligen Stapeln
nicht mehr gleichgültig). Beides greift nur dort, wo die Quelle sich
selbst widerspricht; eine eigenständige Aussage von poe.ninja bleibt
unangetastet.

**Cache mit TTL** (`services/price_cache.py`): JSON-Datei analog
`data_cache.py`, 6 Stunden TTL (Preise bewegen sich über Stunden, nicht
Minuten). `MainWindow._ensure_prices_loaded()` prüft den Disk-Cache
zuerst und stößt nur bei einem Miss einen `FetchPricesJob` im
`ApiWorker` an — eigener, persistenter `httpx`-Client, unabhängig von
Rate-Limiter/Auth-Zustand der GGG-API (poe.ninja braucht keinen
Login). Bei archivierten Ligen (§4.12) wird kein Preis-Job abgeschickt,
dieselbe Regel wie beim Stash-Request.

**Kürzere TTL für ein leeres Ergebnis** (FALLSTRICKE #49): `PriceIndex.
is_empty` erkennt "außer der Chaos-Orb-Referenz keine einzige echte
Preiszeile". `price_cache.save()` vermerkt das als `empty`-Flag im
Cache-Eintrag; `load()` wendet dafür `EMPTY_TTL_SECONDS` (1h) statt der
vollen `TTL_SECONDS` (6h) an, sofern der Aufrufer keine explizite TTL
übergibt. Zwei Ursachen sehen für den Aufrufer gleich aus: ein
transienter Abruf-Fehler (real beobachtet: "Standard" bekam einmal eine
leere Antwort, obwohl poe.ninja Sekunden später wieder normal
antwortete) ODER eine Liga, die poe.ninja PRINZIPIELL nicht führt — reale
Prüfung gegen poe.ninjas `/economy/leagues` ergab, dass SSF-/private
Ligen wie Peters "Solo Self-Found" dort gar nicht gelistet sind: ohne
Spieler-Handel gibt es keine Handelsaktivität, aus der sich Preise
ableiten ließen. Für SSF bleibt die Value-Spalte deshalb dauerhaft
weitgehend leer — bewusst nicht bei jedem Liga-Wechsel neu versucht
(würde ~30 nutzlose Requests pro Wechsel gegen poe.ninja auslösen),
sondern höchstens einmal pro Stunde.

**Und die leere Spalte sagt es auch.** Bis dahin stand dort schlicht
nichts, was im Spielertest (2026-08-03) wie ein Defekt aussah. Ist der
Index der aktuellen Liga `is_empty`, steht in der Statuszeile jetzt "No
prices for this league", die Begründung im Tooltip. Der Kurztext nennt
SSF bewusst NICHT: Ein vorübergehender Ausfall von poe.ninja sieht von
hier aus identisch aus (siehe oben), und eine falsche
Ursachenbehauptung wäre schlechter als gar keine — der Tooltip nennt
beide Möglichkeiten. Der Hinweis ersetzt die Summe auch dann, wenn
zufällig doch ein Wert zustande käme: In einem leeren Index bepreist
nur die fest eingebaute Chaos-Orb-Referenz überhaupt etwas, und "Value:
20c" neben lauter wertlos aussehenden Zeilen wäre irreführender als der
Hinweis. `_on_league_changed` ruft `_update_value_sum()` nach dem Setzen
des neuen Index explizit auf — der beim Leeren der Liste ausgelöste
`modelReset` lief noch gegen den Index der VORIGEN Liga.

**Versionsnummer neben der TTL** (`price_cache.CACHE_VERSION`): Die TTL
misst das Alter der DATEN, nicht das der Rechenvorschrift. Als die
Boden-Korrektur oben eingebaut wurde, hätte der Cache bis zu sechs
Stunden weiter die alten, um Faktor 246 zu hohen Werte ausgeliefert —
die Behebung wäre unsichtbar geblieben und hätte wie ein
fehlgeschlagener Fix ausgesehen. Einträge mit einer anderen Nummer
gelten deshalb als abgelaufen. Sie werden ignoriert, nicht gelöscht: Der
nächste Abruf derselben Liga überschreibt sie ohnehin, und ein Cache,
der von sich aus Daten wegwirft, ist in diesem Projekt schon zweimal
teuer geworden (§4.24, FALLSTRICKE #62).

**Anzeige** (`item_table.py`): `format_chaos_value()` wählt Chaos für
kleine Beträge, Divine sobald der Gegenwert mindestens einen Divine Orb
erreicht (Divine-Kurs kommt aus `PriceIndex.divine_rate`, keine feste
Konstante). Unbekannt bleibt immer LEER, nie `0` — dieselbe Lehre wie bei
der Stack-Summe (FALLSTRICKE #39): ein unbekannter Preis ist etwas
anderes als ein wertloses Item. Werte unter einem Chaos werden dezent
Richtung Hintergrund abgeblendet (`theme.dimmed_text()`, seit §4.20 aus
dieser Stelle herausgezogen — dieselbe Mischung wie die
Alters-Abblendung im Stash-Baum, §4.7) — ein optischer Hinweis auf
wahrscheinlichen Schrott, ohne eine feste Grautönung, die auf hellem wie
dunklem Theme falsch aussähe.

Die Tabelle startet voreingestellt aufsteigend nach Value sortiert
(`self.table.sortByColumn(VALUE_COL, ...)` in `_build_ui()`) statt in
roher API-Reihenfolge — Peters Entscheidung 2026-07-30 für "Schrott-Items
finden" (ToDo.md): unbekannte Preise landen dank `NUMERIC_SORT_ROLE`s
`float("-inf")`-Fallback zusammen mit den geringsten bekannten Werten ganz
oben. Nur der Startzustand; ein Klick auf eine andere Spalte überschreibt
ihn wie jede normale Sortierung (`setSortingEnabled(True)` lässt Qt sie
danach eigenständig verwalten). Die numerische Sortierbarkeit der
Value-Spalte selbst gab es schon vorher — neu ist nur, dass sie von
Anfang an aktiv ist.

Die Gesamtwert-Anzeige in der Statuszeile (`_update_value_sum`) folgt
strikt derselben Update-Disziplin wie die Stack-Summe: nur über
`_update_summaries()` an `proxy.modelReset` gehängt bzw. explizit nach
jeder Filteränderung aufgerufen, nie an `rowsInserted`/`rowsRemoved`
(FALLSTRICKE #39 — genau dort saß der O(n²)-Bug). Anders als die
Stack-Summe ist eine Wert-Summe über verschiedene Item-Typen hinweg
sinnvoll (Chaos-Werte lassen sich aufaddieren, Stack-Größen
unterschiedlicher Items nicht) — sie erscheint deshalb auch bei
gemischten Treffern, nicht nur bei einheitlichem Item-Namen.

### 4.15 Eigene Item-Nachschlagewerke per Rechtsklick (`ui/external_tools.py`, `ui/settings_dialog.py`)

Rechtsklick auf eine Item-Zeile öffnet ein Kontextmenü mit Links zu
Nachschlagewerken, die der Nutzer selbst einträgt. Die reine
URL-Erzeugung sitzt bewusst in einem eigenen, Qt-freien Modul
(`external_tools.py`) — `MainWindow._build_item_tools_menu(item)`
verkabelt sie nur noch an `QDesktopServices.openUrl`. Diese Trennung war
auch für die Tests nötig: `QMenu.exec()` öffnet eine blockierende
Nested-Event-Loop und lässt sich nicht sinnvoll direkt aufrufen,
`_build_item_tools_menu()` dagegen liefert das fertige `QMenu`-Objekt
ohne es anzuzeigen.
Wohin ein Link aufgeht (normaler Browser oder schmales Edge-Fenster):
§4.78.

**Platzhalter mit Schreibweise** (2026-12-23). Peter wollte bei
poe.ninja direkt auf die Seite eines Uniques statt auf die Ergebnisliste
("Ist es möglich auf poe.ninja direkt zu suchen?") und dann allgemein
"eine Art Expression, mit der ich universell jede Seitenabfrage
nachbilden kann". Entschieden: keine Ausdruckssprache mit Bedingungen
(für Nicht-Programmierer zu fehleranfällig), sondern `{feld}` bzw.
`{feld:schreibweise}`:

- Felder (`FIELDS`): `name` (wie bisher `{slug}`: Unique-Name, sonst
  Basis), `unique` (nur frameType 3/9/10), `base`, `class`
  (`item_category`), `group` (poe.ninjas Gruppen weapons/armours/
  accessories/flasks/jewels, Köcher bei armours) und `league` (die im
  Viewer gewählte Liga).
- Schreibweisen (`FORMATS`): `_`, `-`, `+` wie die Separatoren, `lower`,
  `json` (für `…?q={"query":…}`; JSON-maskiert, dann URL-kodiert). Ohne
  Angabe nur URL-kodiert. **Keine Schreibweise für eine einzelne Seite**
  (Peter: "Ich möchte ungern für spezielle Seiten Ausnahmen machen"): Ein
  `ninja` für poe.ninjas Liga-Schreibweise (`Hardcore Covens` →
  `covenshc`, an seinen Seiten gemessen; Ruthless führt poe.ninja nicht)
  war kurz drin und flog wieder raus. `{league:lower}` trifft dort die
  Softcore-Ligen (`covens`, `standard`); Hardcore schreibt man von Hand
  in die Vorlage.
- Hat ein Feld keinen Wert, liefert `build_url` None und der Eintrag
  fehlt im Menü dieses Items — so ist "nur bei Uniques" ohne eigene
  Bedingung erledigt. Unbekannte Platzhalter bleiben stehen (man sieht
  den Tippfehler im Browser). Die Regex kennt nur Kleinbuchstaben-Namen,
  damit JSON-Klammern nie als Platzhalter gelten. `{slug}` bleibt mit
  der Separator-Spalte gültig.
- Gemessen gegen poe.ninjas Preis-Schnittstelle (`detailsId`, Covens):
  "Name Basis" in `-`-Schreibweise trifft 641/641 Waffen, 370/370
  Schmuck, 173/173 Juwelen, 929/937 Rüstungen (Ausnahme: Atziri's
  Splendour mit poe.ninjas eigenen Varianten), aber 0/39 Flaschen —
  deren Kennung ist nur der Name. Eine Spalte "Nur für" bräuchte es erst,
  wenn das stört. Seitenaufbau `unique-<gruppe>/<kennung>` an den
  Seitentiteln geprüft. Das ist ein Link, keine Datenabfrage; poe.ninjas
  Regeln (docs/api) betreffen nur die Schnittstelle.
- **Offizielle Trade-Seite:** `…/trade/search/{league}?q={"query":{"name":
  "{unique:json}","type":"{base:json}"}}` übernimmt die Suche aus der
  Adresse — von Peter nach Anmeldung bestätigt (2026-12-24). Ohne
  Anmeldung zeigt die Seite nur "You must sign in to your Path of Exile
  account to access this page"; deshalb konnte ich es nicht selbst
  prüfen. Die Anmeldung bei pathofexile.com ist ein Website-Cookie im
  eigenen Edge-Profil, kein Edge-Konto — der Wächter aus §4.78
  (`signed_in`) bleibt davon unberührt.

**Ab Werk ist die Liste LEER** (Peter, 2026-08-02: "Wir nehmen das
komplett raus und verallgemeinern die Benutzung in der Anleitung, ohne
Bezug auf die Wiki und PoEDB. Damit sind wir hier komplett unabhängig von
Internetseiten und jeder Benutzer hat individuell die Möglichkeit, eine
Seite einzubinden"). Vorher waren zwei konkrete Nachschlagewerke
vorbelegt; ob deren Betreiber damit einverstanden sind, aus einer fremden
Anwendung heraus direkt geöffnet zu werden, war nie geklärt (ToDo.md:
"Seitenbetreiber unbedingt fragen") und hätte den Release blockiert. Mit
leerer Vorbelegung entfällt die Frage: die Anwendung kontaktiert von sich
aus keine Drittanbieter-Seite, und wer einen Eintrag anlegt, trifft diese
Entscheidung bewusst selbst. Zeigt das Menü dadurch gar keinen Eintrag,
steht dort statt eines leeren Popups (sähe wie ein Fehler aus) ein
deaktivierter Hinweis auf den Settings-Dialog.

Jeder Menüeintrag ist ein `ToolEntry(name, url_template, enabled,
separator)`;
`url_template` enthält genau einen Platzhalter `{slug}`, den `build_url()`
in der Vorgabe mit Leerzeichen→Unterstrich ersetzt (MediaWiki-Konvention,
Original-Schreibweise inkl. Apostrophe bleibt erhalten). Persistiert wird
als JSON-Array (`tools_to_json`/`tools_from_json`) unter
`external_tools/entries` in derselben `ui-settings.ini` wie die übrigen
**Sprachgrenze auch hier** (2026-08-05): Der Settings-Dialog war bis
dahin die einzige Stelle, an der die Trennung "Oberfläche englisch,
Kommentare und Projektdoku deutsch" verrutscht war — Reiter englisch,
Fenstertitel und sämtliche Beschriftungen deutsch. Beim Nachsehen fand
sich eine zweite: die Paperdoll (§4.16) mit deutschen Slot-Namen,
"Ausrüstung", "Flasche" und "Jewels im Passiv-Baum". Beide jetzt
englisch, beide mit einem Test abgesichert, der die sichtbaren Texte
einsammelt (Titel, Reiter, Labels, Knöpfe, Tabellenköpfe,
Platzhaltertexte) und auf Umlaute sowie typische deutsche Wörter prüft.
Ohne den Test verrutscht die Grenze beim nächsten neuen Feld wieder —
genau so ist sie ja entstanden.

UI-Einstellungen (§ *_settings()*). Der Toolbar-Button "⚙ Settings" öffnet
`SettingsDialog` (Tabelle mit "Active"/"Name"/"URL template"/"Separator"-Spalten,
"Add"/"Remove"-Buttons) — bei OK schreibt
`MainWindow._open_settings_dialog()` die bearbeitete Liste zurück, bei
Abbrechen bleibt der alte Stand unangetastet. Eine bewusst geleerte Liste
wird als `"[]"` gespeichert und bleibt leer; nur ein fehlender oder
kaputter Wert fällt auf `DEFAULT_TOOLS` zurück.

**Trennzeichen je Eintrag** (`SEPARATORS`, Peter 2026-12-16: „das
Trennzeichen ist hier kein "_" sondern ein "-" bzw. "+" bei der Suche“).
Jedes bringt die Schreibweise mit, die auf solchen Seiten dazugehört: `_`
wie bisher (Wikis); `-` klein und nur Buchstaben, Ziffern, Bindestriche
(`jewellers-orb`) — gegen poe.ninjas eigene Kennungen geprüft, alle 171
Currencies und Fragments stimmen, Uniques nicht (dort hängt die Basis
dran: `stranglegasp-onyx-amulet`); `+` für Suchen hinter dem `?`, mit
kodiertem `&` und `'`. Im Dialog steht je Auswahl ein Beispiel statt nur
des Zeichens. Einträge ohne Angabe behalten `_`.

**Welcher Name für `{slug}` eingesetzt wird, hängt von der Rarity ab**
(`_lookup_name()`, Peter 2026-08-01: "Hier sollten wir nach dem Base
gehen. Uniques können jedoch gezielt gesucht werden"). Nur Uniques
(`frameType == 3`) haben einen Eigennamen, unter dem sich ein Item
überhaupt gezielt nachschlagen lässt. Bei Rares trägt `item.name` zwar
auch einen Namen, der ist aber zufällig gewürfelt und hat nirgends eine
eigene Seite (real geprüft: "Vortex Bane" für ein Rare-Messer, dessen
`baseType` zuverlässig "Gutting Knife" liefert). Magic-Items haben gar
keinen `name`, aber ihr `typeLine` enthält die gewürfelten
Präfix-/Suffix-Wörter mit im Text ("Fleet Citrine Amulet of the
Flatworm") — auch hier ist `baseType` die bereinigte Fassung ("Citrine
Amulet"). Für alle übrigen Rarities (Normal, Gems, Currency, Divination
Cards, …) ist `baseType` ohnehin schon der Anzeigename (keine Affixe
möglich). `_lookup_name()` liefert daher `item.name` nur für Uniques,
sonst `item.baseType` (mit `typeLine`/`name` als Sicherheitsnetz, falls
`baseType` einmal leer sein sollte).

**Klammern im `{slug}` werden prozent-kodiert** (`_underscore_name()`,
FALLSTRICKE #57): Map-Items tragen als `baseType` z. B. "Map (Tier 16)".
Mindestens ein real getestetes Nachschlagewerk lehnt literale Klammern im
Pfad mit 404 ab und verlangt `%28`/`%29`; MediaWiki akzeptiert beide
Schreibweisen, die Kodierung ist dort also unschädlich und deshalb
generell aktiv.

**Ein Zwei-Werte-Schema passt bewusst nicht hinein.** Ein zwischenzeitlich
gebauter Deep-Link auf eine Preis-Seite brauchte Liga UND Item in einer
eigenen Slug-Konvention (klein, Satzzeichen entfernt, Bindestrich statt
Unterstrich) und war zudem auf Currency/Fragmente (`frameType == 5`)
beschränkt, weil das Schema für andere Kategorien unbestätigt blieb. Das
Ein-Platzhalter-Modell dafür zu verkomplizieren war Peters bewusste
Entscheidung dagegen — bliebe ein eigenes Vorhaben (z. B. ein zweites
`{league}`-Feld in der Vorlage).

Ein weiterer, geplanter Sonderfall (Item als Text in die Zwischenablage
statt eines Links) wurde probeweise gebaut und wieder entfernt: das
Zielwerkzeug lehnt einen Import ohne "Advanced mod descriptions"
(Tag-Kopfzeile pro Mod plus Wertspanne statt Wälzwert, z. B.
`+20(20-30)%` statt `+29%`) komplett ab, live bestätigt. Diese Daten
(Mod-ID/Tier/Spannen) liefert GGGs API nachweislich nie — echte
Stash-Cache-Dumps geprüft, kein Item trägt je ein "extended"-Feld dafür.
Ohne externe Mod-Datenbank (z. B. RePoE) wäre der Import dauerhaft kaputt,
nicht nur ungenau; deshalb komplett entfernt statt einen wissentlich
fehlschlagenden Weg anzubieten. Siehe FALLSTRICKE #50.

### 4.16 Charakter-Paperdoll (`ui/paperdoll.py`)

Doppelklick auf einen Charakter (`CharacterList.character_paperdoll_requested`)
öffnet ein separates, nicht-modales Fenster mit der Ausrüstung als
Puppenlayout statt als flache Tabellenzeilen (ToDo.md: "Doppelklick auf
einen Char 'beleuchtet' diesen", Peter 2026-07-31). Reine Anzeige bereits
geladener Daten — `PaperdollDialog` bekommt Items direkt übergeben, kein
eigener Netzzugriff, kein Wissen über Worker/Icon-Cache (Icons kommen über
einen injizierten `pixmap_for`-Callback, üblicherweise
`MainWindow.table_model.pixmap_for`).

Zehn feste Kern-Slots (Helm, Waffe, Amulett, Zweithand, Rüstung, 2× Ring,
Gürtel, Handschuhe, Stiefel) nach GGGs realen `inventoryId`-Werten
(Peters Stash-Cache geprüft, 2026-07-31 — **"Helm" nicht "Helmet"**,
**"Offhand"/"Offhand2" nicht "Shield"**). Leere Slots bleiben als
deaktivierter Platzhalter-Button sichtbar (kein leeres Loch im Layout).
Zusätzlich, nur wenn tatsächlich vorhanden:

- **Flaschen** (`inventoryId == "Flask"`, alle fünf tragen denselben Wert
  — die Reihenfolge kommt aus der `x`-Koordinate, 0–4).
- **Waffentausch-Set** (`Weapon2`/`Offhand2`) und **Trinket** (Ritual-/
  Necropolis-Liga-Feature) — nicht jeder Charakter hat beides.
- **Jewels im Passiv-Baum** (`PassiveJewels`) als reine Namensliste, nicht
  als Doll-Slot: es sind potenziell Dutzende, ihre `x`-Koordinate ist eine
  Position im Passiv-Baum, keine sinnvolle Sortierung fürs Layout.

Klick auf einen belegten Slot zeigt das Item im eingebetteten `ItemDetail`
(demselben Widget, das auch die Haupttabelle nutzt) — kein Duplikat der
Detail-Darstellung.

Doppelklick-Timing: `_on_character_paperdoll_requested` öffnet sofort bei
Cache-Treffer. Ohne Cache-Treffer merkt sich `MainWindow` den Charakter in
`_paperdoll_pending_char` — der vorangehende Einzelklick derselben
Doppelklick-Sequenz hat über `_on_character_selected` bereits einen
`FetchCharacterItemsJob` ausgelöst, `_on_character_items` öffnet die
Paperdoll nach, sobald das Ergebnis eintrifft. Dieser Check läuft bewusst
VOR dem `name != self._current_character_name`-Ausstieg: der Doppelklick
galt dem angeklickten Charakter, unabhängig davon, ob die Auswahl bis zum
Eintreffen der Daten weitergesprungen ist.

Bewusst NICHT im Doll: `MainInventory`-Items (der Rucksack) — die zeigt
die Haupttabelle bereits beim einfachen Klick auf den Charakter, ein
Duplikat in der Paperdoll hätte keinen Mehrwert. "Beleuchten" heißt hier
nur die AUSRÜSTUNG.

### 4.17 Vergrößerte Item-Ansicht (`ui/item_zoom.py`)

Doppelklick auf eine Zeile der Item-Tabelle (`table.doubleClicked`, Qt-
eigenes Signal, keine eigene Mouse-Event-Behandlung nötig) öffnet
`ItemZoomDialog`: großes Icon statt der 64px im kompakten `ItemDetail`,
und der VOLLSTÄNDIGE Mod-/Property-Text ohne dessen `lines[:12]`-Kürzung —
genau das ist der Zweck des Fensters, eine erneute Kürzung wäre sinnlos
(ToDo.md: "Doppelklick auf ein Item 'beleuchtet' dies", Peter 2026-07-31).

Das Icon skaliert um einen FESTEN Faktor (`_ZOOM_FACTOR = 2`, also 200 %
der Originalgröße) statt auf eine feste Box ODER die Fensterbreite — Peter
probierte die Fensterbreiten-Variante zuerst live aus ("das ging schief"):
normale, kleine Item-Icons wurden dabei auf hunderte Pixel aufgeblasen und
wirkten verpixelt. Der erste feste Faktor (300 %) war Peter dann beim
Live-Test noch zu groß, 200 % ist der aktuelle Stand (Peter, 2026-07-31).
Ein fester Faktor auf die tatsächliche Originalgröße bleibt für jedes
Icon proportional maßvoll — bei Divination-Card-Artwork (~237×170px)
ergibt das ~474×340px, deutlich größer als das generische 64px-Icon, ohne
zu verzerren (`Qt.AspectRatioMode.KeepAspectRatio` sichert das zusätzlich
ab). Reagiert bewusst NICHT mehr auf Fenstergrößenänderungen.

Zwei Teile der ursprünglichen Idee sind NICHT enthalten, aus denselben
Datengründen wie beim Craft-of-Exile-Rückzug (FALLSTRICKE #50):

- **Tier-Level/Stat-Wertebereiche** ("Range der Stats (Balken)", T0/T1/T2)
  bräuchten Mod-ID/Tier/Spannen-Rohdaten, die GGGs API nachweislich nie
  liefert.
- **Beliebtheit als Crafting-Basis / Build-Nutzung** bräuchte eine neue,
  eigenständige Anbindung an poe.ninjas Build-Suche — der bestehende
  `api/ninja.py`-Client holt ausschließlich Preise, keine Build-Daten.

Beide bleiben als zurückgestellte Ideen in ToDo.md vermerkt.

**Divination Cards (frameType 6):** GGGs Stash-API liefert für JEDE
Div-Card dasselbe generische Icon (`2DItems/Divination/InventoryIcon.png`
— real geprüft an Peters Stash-Cache, alle acht dort vorkommenden Karten
trugen identisch dieselbe URL), das wäre in dieser vergrößerten Ansicht
wertlos. `_on_table_row_double_clicked` fordert deshalb zusätzlich das
echte Artwork an (`external_tools.divination_card_art_url`, GGGs eigenes
CDN `web.poecdn.com/image/divination-card/<artFilename>.png`).
Cache-Treffer (`icon_cache.load`) aktualisieren das Icon sofort synchron,
sonst läuft der Download wie jedes andere Item-Icon über
`FetchIconJob`/`icon_loaded` — `MainWindow._pending_card_art` merkt sich
dafür (URL, Ziel-Dialog), `_on_icon` löst es beim Eintreffen auf. Da
`web.poecdn.com` GGGs eigenes CDN ist (nicht PoEDB/Wiki/poe.ninja selbst),
gilt die "Seitenbetreiber fragen"-Vorsicht der anderen drei Rechtsklick-
Tools hier nicht.

Der Dateiname kommt aus dem API-Feld `artFilename` und wird NICHT mehr aus
dem Kartennamen konstruiert. Die frühere Konstruktionsregel (PascalCase
ohne Trenner, an zehn Karten verifiziert) stimmt für 345 von 373
Kartentypen; die übrigen 28 heißen auf dem Server historisch anders
("The Cartographer" → `TheMapmaker`) und blieben ohne Artwork. Die Regel
steht nur noch als Rückfallebene für den Fall, dass die API das Feld
einmal weglässt — siehe FALLSTRICKE #66.

**Wichtig, von Peter am echten Ergebnis geprüft (2026-07-31):** Diese URL
liefert NUR das bloße Illustrations-Panel (querformatig, ~237×170px) —
KEINEN vollständigen Karten-Look mit Pergament-Rahmen, Titel-Schriftrolle,
Tier-Box oder Flavour-Text (das ist eine eigene, von Wikis komponierte
Darstellung, kein einzelnes GGG-Asset). Peter fand über die Wiki-Seite
eine solche Voll-Karten-Ansicht als optische Referenz; umgesetzt wurde
davon ein rein dekorativer Rahmen (`ItemZoomDialog._build_card_frame`,
Qt-Stylesheet: Pergament-farbenes Titel-Banner um `self._name`, dunkler
umrandeter Rahmen um Titel+Icon). Reine Optik, keine neuen Daten — nur bei
`frameType == 6` aktiv.

**Korrektur vom 2026-08-06:** Hier stand, der Text der Karte (Flavour,
Tier, Stack) "käme ohnehin nicht von GGG". Für Tier stimmt das, für die
beiden anderen nicht — Stack Size steht in `properties`, und den
Spruchtext liefert das Feld `flavourText` (12226 Items in Peters Cache,
davon 976 Karten und 9176 Uniques). Er wird jetzt angezeigt
(`ItemZoomDialog._flavour`, gespeist aus `Item.flavour_text`). Bei einer
Divination Card ist er der eigentliche Inhalt: Der Rahmen war gebaut, die
Karte blieb stumm. Im kompakten `ItemDetail` steht er bewusst nicht —
dort sind die Zeilen auf zwölf begrenzt, und die gehören den Mods.

**Gestaltung (Peter, 2026-08-06: "mit einer 'schöneren' Schrift in kursiv
und größer … sämtliche Texte mittig … evtl. noch etwas Farbe … vielleicht
ein paar Symbole"):**

- Der Spruchtext sitzt ZWISCHEN Bild und Zahlen; bei einer Karte innerhalb
  des Pergamentrahmens, denn er gehört zur Karte und ist keine Bemerkung
  darunter. Getrennt vom Artwork durch eine Zierlinie (`—— ◆ ——`).
- Kursive Serifenschrift, 130 % der normalen Größe, über
  `QFont.setFamilies` mit Ersatzkette. NICHT über ein Qt-Stylesheet:
  `font-family` nimmt dort nur den ersten Namen, eine Ersatzkette gäbe es
  damit nicht. Eine Schrift mitzuliefern wäre eine Lizenz- und
  Paketgrößenfrage für eine reine Geschmacksverbesserung.
- Die naheliegenden Zierzeichen ❦ (U+2766) und ❧ (U+2767) sind
  unbrauchbar: Windows zeichnet sie aus einer Farb-Emoji-Schrift, sie
  erscheinen als buntes Bildchen statt in der Rahmenfarbe — auch mit
  Variantenselektor U+FE0E und auch mit ausdrücklich gesetzter
  Serifenschrift (alle drei gerendert und angesehen). ◆ (U+25C6) und
  ❖ (U+2756) bleiben Text und nehmen die Farbe an.
- Der Textblock ist Rich Text (`_build_html`), alles zentriert wie in den
  Item-Tooltips des Spiels. **Farbig ist nur, was GGG selbst eingefärbt
  hat** (`theme.MARKUP_COLORS`): die Belohnungszeile einer Karte, in
  Währungsgold, Gem-Grün, Unique-Orange oder Korruptionsrot. Unsere
  eigenen Beschriftungen ("Class: …", "Sockets: …") bleiben schlicht,
  sonst sähe das Fenster wie ein Farbkasten aus und die Belohnung ginge
  in der Buntheit unter. Unbekannte Auszeichnungen bekommen KEINE
  Ersatzfarbe — eine geratene Farbe wäre schlechter als gar keine.
- `_text_lines` ist die gemeinsame Quelle für Klartext (`_build_text`,
  für Tooltips und Tests) und HTML (`_build_html`). Zwei getrennte
  Aufbauten wären auf Dauer zwei verschiedene Fenster.

**Satz-Fortschritt bei Divination Cards** (`_stack_line`, Peters Entwurf
2026-08-06): Statt "Stack Size: 7/5" steht dort `1 ▮  +  ▮ ▮ ▯ ▯ ▯` — ein
voller Satz (grün), und vom nächsten sind zwei von fünf Karten da. Die
Frage, die man an eine Karte hat, ist "wie weit bin ich?", und die
beantwortet "7/5" erst nach Kopfrechnen.

Warum die Aufteilung in Zahl UND Rechtecke, und nicht eins von beidem —
die Antwort steht in den Daten (alle 976 Karten aus Peters Cache
ausgewertet): Die **Satzgröße** liegt zwischen 1 und 27, die lässt sich
zeichnen. Die **Zahl der vollen Sätze** geht bis 116 (467 × "The Carrion
Crow" bei Satzgröße 4), die lässt sich nicht zeichnen. Bei 0 vollen Sätzen
entfällt die Zahl — das ist mit 495 von 976 Karten der häufigste Fall.

**Grün heißt an dieser Stelle immer und nur "vollständig".** Der erste
Entwurf schrieb `3×  ▯ ▯ ▯ ▯ ▯` für einen genau aufgehenden Satz — sachlich
richtig, liest sich aber wie "du hast nichts". Das grüne Rechteck hinter
der Zahl sagt, wovon sie spricht, und macht daraus `3 ▮  +  ▯ ▯ ▯ ▯ ▯`:
drei fertige Sätze und ein noch leerer vierter.

**Die Zeile hängt NICHT an der `Stack Size`-Property**, sondern rechnet
aus `stackSize`/`maxStackSize`. Grund ist ein Loch in den Daten, das Peter
an "Society's Remorse" fand: Karten mit Satzgröße 1 liefern gar keine
Property (real geprüft — alle 16 solchen Karten haben `properties: []`,
alle 960 übrigen eine). Bei ihnen stand dadurch überhaupt nichts, weder
Stückzahl noch Satzgröße, und "gar nichts" ist von einem Fehler nicht zu
unterscheiden. Sie zeigen jetzt nur die Anzahl mit grünem Rechteck
(`16 ▮`) — einen angefangenen Satz gibt es bei ihnen nicht.

Den Zahlentext behalten nur noch zwei Fälle: **alles außer Divination
Cards** (Peter: "die Rechtecke meine ich nur bei den Divination Cards" —
bei Währung ist `maxStackSize` keine Satzgröße, sondern Lagerkapazität,
real bis 50000) und Karten, bei denen eine der beiden Zahlen fehlt.

Die genauen Zahlen wandern in den Tooltip (`_stack_tooltip`) — 467 Karten
und 116 Sätze lassen sich nicht abzählen, die Auskunft darf aus der Zeile
verschwinden, nicht aus dem Fenster. Zwischen den Rechtecken steht ein
schmales Leerzeichen (U+2009): Aneinandergesetzt verschmelzen sie zu einem
Balken, und abzählen kann man den nicht mehr. Qts Rich-Text kennt
`letter-spacing` nicht, deshalb ein echtes Zeichen statt CSS.

### 4.18 Konfigurierbare Item-Spalten (`ui/item_table.py`, `ui/settings_dialog.py`)

Peter, 2026-08-01: "Wir haben ja alle möglichen Attribute pro Item. Daher
benötigen wir jetzt die Möglichkeit, die angezeigten Spalten
einzustellen." Der Settings-Dialog (§4.15) bekam dafür einen zweiten
Reiter "Columns" (`QTabWidget`, `SettingsDialog._build_columns_tab`):
eine `QListWidget` mit einer Checkbox-Zeile pro konfigurierbarer Spalte
(`item_table.CONFIGURABLE_COLUMNS` — alle `COLUMNS` außer "Tab", siehe
unten), Reihenfolge per Drag&Drop (`setDragDropMode(InternalMove)`).
`SettingsDialog.result_column_config()` liefert die editierte Liste als
`list[tuple[name, visible]]` in der gewählten Reihenfolge zurück.

**Reihenfolge über die VISUELLE Header-Position, nicht über die
logischen Spalten-Indizes.** `MainWindow._apply_column_config()` ruft für
jede Spalte `header.moveSection(header.visualIndex(col), target_visual)`
auf — die logischen Indizes (`COLUMNS.index(name)`, worüber Sortierung,
Spalten-Filter und `setColumnWidth` weiterhin arbeiten) bleiben dabei
unverändert. Das entkoppelt "wo steht die Spalte" komplett von "welchen
Index hat sie im Code" — genau wie Qt das eigene Drag-Umsortieren im
Header selbst umsetzen würde (hier aber bewusst NICHT per Header-Drag,
sondern nur über den Settings-Dialog, siehe unten).

**Tab-Spalte bleibt fix an visueller Position 0** und ist nicht Teil der
konfigurierbaren Liste — ihre Sichtbarkeit steuert weiterhin allein die
Einzelfach-/Aggregat-Logik (§4.7.1 u. a.), unabhängig von Peters
Spalten-Auswahl.

**Persistenz + Migration:** Sichtbarkeit UND Reihenfolge zusammen als
JSON-Array (`{"name":..., "visible":...}`) unter
`item_table/column_config` in `ui-settings.ini` — dieselbe Datei wie die
übrigen UI-Einstellungen. Ersetzt die alte, reine Sichtbarkeits-Menge
(`item_table/hidden_columns`, ";"-getrennte Namen ohne Reihenfolge):
`MainWindow._load_column_config()` übernimmt eine noch vorhandene alte
Einstellung automatisch als Startreihenfolge, damit eine bestehende
Auswahl beim Umstieg nicht verloren geht. Fehlt eine konfigurierbare
Spalte im gespeicherten JSON (z. B. weil sie erst später hinzukam), wird
sie sichtbar ans Ende angehängt statt zu verschwinden. Das
Header-Rechtsklick-Menü (§4.11) bleibt als schneller Ein/Aus-Schalter für
eine einzelne Spalte erhalten (`_toggle_column`) — beide Wege schreiben
denselben JSON-Stand.

**Bewusst nicht umgesetzt (Peters Idee, gemeinsam auf später vertagt):**
je Stash-Tab-TYP eine eigene Standard-Spaltenauswahl/-Reihenfolge (z. B.
Waffen-Tabs mit Sockets/Qualität vorn, Karten-Tabs mit Tier vorn), später
sogar pro einzelnem Truhenfach — ursprünglich als Baum-Struktur im
Settings-Dialog gedacht. Offene Frage dafür, noch ungeklärt: Die
Item-Tabelle zeigt meist Items aus mehreren/allen Tabs gleichzeitig
(liga-weite Suche, "Alle Tabs laden", §4.11) statt nur eines einzelnen
Tabs — bei typ-abhängigen Spalten müsste erst geklärt werden, was in
so einer gemischten Ansicht gilt. Diese globale, typ-unabhängige
Konfiguration ist bewusst der erste, einfachere Ausbauschritt.

### 4.19 Zonenwechsel-Trigger für den Live-Refresh (`services/zone_watcher.py`)

Peter, 2026-08-01: "Ich habe die Vermutung, dass sich der Stash-Inhalt
erst aktualisiert, wenn wir die Zone gewechselt haben." Live beobachtet
bestätigt: nach einem Zonenwechsel zeigt sich eine Änderung praktisch
sofort. Ein LÄNGERER Beobachtungszeitraum zeigte aber (FALLSTRICKE #58,
Nachtrag): der Zonenwechsel ist nicht der EINZIGE Auslöser — GGGs
Stash-API liefert neue Daten offenbar auch unabhängig davon irgendwann,
nur deutlich langsamer (Peters Schätzung: "alle 5 Minuten?", nicht exakt
gemessen), vermutlich ein serverseitiger Cache mit eigener, vom
Zonenwechsel unabhängiger Ablauffrist. Der Zonenwechsel-Trigger ist daher
als BESCHLEUNIGER für den häufigen Fall zu verstehen, nicht als Ersatz
für den bestehenden getakteten Refresh (§4.8) — der bleibt unverändert
aktiv und deckt weiterhin Sessions ohne Zonenwechsel ab (z. B. lange
Handwerks-Sessions im Hideout). `ZoneWatcher` (`services/zone_watcher.py`)
beobachtet dafür Peters eigene, lokale `Client.txt` (PoE schreibt dort
bei jedem Zonenwechsel eine Zeile `... : You have entered <Zone>.`) und
meldet jeden erkannten Wechsel über ein Qt-Signal — reines LESEN einer
Text-Logdatei, von GGG ausdrücklich erlaubt (anders als Speicherzugriffe
auf den laufenden Client-Prozess, die ein Bann-Risiko wären).

**Ereignisgesteuert statt Polling** (Peters Vorschlag, 2026-08-01: "Wir
könnten auch den Windows-Watcher benutzen"): `QFileSystemWatcher` nutzt
die betriebssystem-eigene Änderungsbenachrichtigung und meldet sich erst,
wenn PoE tatsächlich neue Zeilen anhängt — kein eigener Timer, kein
Sekundentakt-Polling. `ZoneWatcher.check_now()` liest dann nur die seit
dem letzten Aufruf neu angehängten Bytes (Byte-Offset gemerkt, nicht die
ganze Datei neu eingelesen) und meldet jede erkannte Zonenwechsel-Zeile
darin einzeln über `zone_changed(zone_name)`. Startet am AKTUELLEN
Dateiende — frühere Zeilen (vor Programmstart) interessieren nicht, ein
mehrere MB großes Log von Beginn an einzulesen wäre unnötig teuer. Wird
die Datei kleiner als der zuletzt gemerkte Stand (PoE-Neustart mit
frischer Client.txt), beobachtet `check_now()` wieder ab Position 0,
statt hängen zu bleiben.

**Peter gibt den Pfad explizit an, kein Rätselraten** (Peter, 2026-08-01:
"Wir werden den User aber explizit über eine Pfadangabe die richtige
Datei bzw. lediglich den PoE-Pfad angeben lassen"): Settings-Dialog (§4.15),
dritter Reiter "Zone Refresh" — eine Checkbox (Feature standardmäßig AUS)
und ein Pfadfeld samt "Browse…"-Button. `resolve_client_log_path()`
akzeptiert entweder direkt die Client.txt oder nur den
PoE-Installationsordner (probiert dann `<Ordner>/logs/Client.txt`, dann
`<Ordner>/Client.txt`) und zeigt sofort eine Live-Rückmeldung
("✓ Found: …" / "✗ No Client.txt found at this path"), damit
Peter nicht blind einen Pfad einträgt und hofft. Persistiert als
`zone_watcher/enabled` + `zone_watcher/log_path` in `ui-settings.ini`.
`MainWindow._apply_zone_watcher_config()` baut den `ZoneWatcher` bei
aktivierter Funktion und gültigem Pfad komplett neu auf (einfacher als
ein Update-Codepfad, läuft nur beim Programmstart bzw. nach dem
Settings-Dialog) — ungültiger/leerer Pfad lässt das Feature bewusst
inaktiv, ohne separate Fehlermeldung (der Dialog zeigt das ja schon live).

**`_on_zone_changed()` lädt NUR die gerade offene Ansicht neu** — den
gleichen gezielten Job wie der erste Teil von `_maybe_auto_refresh`
(jetzt als gemeinsames `_refresh_current_view()` herausgezogen), kein
Sweep, kein Burst, ein einzelner Request pro Zonenwechsel. Respektiert
den Pause-Refresh-Modus (explizite Nutzerwahl "keine
Hintergrund-Anfragen") und `rate_limiter.pacing_blocked()` als harte
Obergrenze, sonst identisch zu jedem anderen stillen Refresh
(`silent=True`).

### 4.20 Charakter-Refresh-Diff: geänderte/verschwundene Items hervorheben

Peter, 2026-08-01: "Wenn ich das Character-Inventar beobachte hätte ich
gerne die Zeilen hervorgehoben (Türkis), welche sich geändert haben. Die
Items die seit dem letzten Mal verschwunden sind, könnten wir in Grau und
durchgestrichen darstellen." Direkte Ergänzung zum Zonenwechsel-Trigger
(§4.19) — der sorgt für häufigere Charakter-Refreshes, aber ohne
Hervorhebung ließe sich das kaum ablesen: die Tabelle sortiert bei jedem
`set_items()` neu auf, ein neu hinzugekommenes/verändertes Item geht in
20+ unveränderten Zeilen unter.

**Identität über `item.id`, nicht Objektgleichheit** — GGGs Item-ID ist
über Refreshes hinweg stabil (real geprüft, Peters Cache), auch wenn sich
z. B. die Stack-Größe eines Currency-Stacks ändert. `MainWindow.
_diff_character_items(previous_items, items)` (statische Methode, pures
Set-basiertes Vergleichen, keine Model-Abhängigkeit — leicht isoliert
testbar) vergleicht den Item-Stand VOR dem gerade eingetroffenen Refresh
mit dem neuen und liefert `(added_ids, changed_ids, removed_items)`:

- **Neu** (`added_ids`): `item.id` gab es in `previous_items` gar nicht —
  ein echter Neuzugang (Loot, Handel).
- **Geändert** (`changed_ids`): `item.id` existierte schon, aber der
  komplette Item-Wert (Pydantic-Gleichheit, erfasst auch
  `extra="allow"`-Zusatzfelder) unterscheidet sich vom vorigen Stand mit
  derselben id — deckt Stack-Größen-, Mod- oder Property-Änderungen ab,
  ohne Feld für Feld selbst zu vergleichen. Bewusst GETRENNT von
  `added_ids` (Peter, 2026-08-02, §4.21): die Türkis-Hervorhebung hier
  behandelt beide gleich (`added_ids | changed_ids`), der Charakter-Item-
  Verlauf dagegen NUR `added_ids` — eine reine Stack-Größen-Änderung soll
  dort nicht als "neues Item" auftauchen.
- **Verschwunden** (`removed_items`): `item.id` gab es vorher, taucht im
  neuen Stand aber nicht mehr auf.
- Items ganz ohne `id` (im echten Cache bislang nie beobachtet, laut
  Pydantic-Modell aber möglich) bleiben unberücksichtigt — ohne stabile
  Kennung ist "gleiches Item, neuer Zustand" von "verschwunden + neues
  Item zufällig an derselben Stelle" nicht unterscheidbar.
- `previous_items=None` (erstes Anzeigen dieses Charakters, kein
  Vergleichswert vorhanden — auch ein Cache-Treffer in
  `_on_character_selected` zeigt ohne Diff an) liefert bewusst leere
  Ergebnisse, sonst wäre beim allerersten Öffnen sofort die komplette
  Ausrüstung "neu".

**Verschwundene Items bleiben für GENAU EINEN Refresh-Zyklus sichtbar**
statt sofort aus der Tabelle zu fallen — `_show_character_items()` hängt
sie ans Ende der angezeigten Liste an (`items + removed_items`), OHNE sie
in `self._character_items[name]` (der eigentlichen Diff-Basis fürs
nächste Mal) mit zu speichern. Sie fallen beim übernächsten Refresh
deshalb von selbst wieder raus, ohne eigene Aufräum-Logik.

**Rendering in `ItemTableModel`** (`item_table.py`): `set_items()` nimmt
zusätzlich `changed_ids`/`removed_ids` entgegen (Default: leere Menge —
Stash-Ansichten kennen kein Refresh-Diff und färben dadurch nie versehentlich
nach). Geänderte Zeilen bekommen einen türkis getönten Zeilenhintergrund
(`theme.ROW_CHANGED_COLOR`, zur Palette-Hintergrundfarbe gemischt —
hell wie dunkel lesbar). Verschwundene Zeilen bekommen für ALLE Spalten
eine gedimmte Textfarbe (`theme.dimmed_text()`, derselbe Mischalgorithmus
wie die "wahrscheinlich Schrott"-Dimmung der Value-Spalte, §4.14 — jetzt
aus dieser Stelle herausgezogen und geteilt) sowie durchgestrichenen Text
(`QFont.setStrikeOut`) statt der sonstigen Rarity-Färbung.

### 4.21 Charakter-Item-Verlauf: die letzten 120 Items, die durchs Inventar gewandert sind

Peter, 2026-08-02: "Ich überlege gerade, ob es sinnvoll ist, eine Liste
mit den letzten 120 Items zu pflegen, die durchs Inventar gewandert sind.
Intension dahinter ist, dass du nochmal kurz nachschauen kannst, was du
gerade in die Truhe getan hast oder verkauft hast oder gehandelt hast."
Baut direkt auf §4.20 auf: dieselbe Diff-Erkennung (`_diff_character_
items`) liefert schon "neu"/"verschwunden" pro Charakter-Refresh — hier
wird daraus zusätzlich ein rollierendes Protokoll statt nur einer
Zeilen-Hervorhebung.

**Global statt an die aktuell offene Ansicht gebunden** (Peter: "Wenn wir
das Global machen") — `MainWindow._log_character_item_history()` läuft in
`_on_character_items()` für JEDEN Charakter, dessen Daten eintreffen,
unabhängig davon, ob er gerade angezeigt wird (anders als die Türkis-/
Grau-Hervorhebung aus §4.20, die nur die offene Ansicht betrifft). Nur
`added_ids` (echte Neuzugänge) und `removed_items` werden geloggt,
NICHT `changed_ids` — eine reine Stack-Größen-Änderung ist kein
"Item ist durchs Inventar gewandert". `previous_items=None` (erster
Ladevorgang eines Charakters) loggt nichts, aus demselben Grund wie bei
der Türkis-Hervorhebung: sonst wäre der komplette Startbestand beim
ersten Laden fälschlich "neu".

**Eigenes Spaltenformat statt Wiederverwendung der Item-Tabelle**
(`ui/item_history.py`, `ItemHistoryModel`) — ursprünglich als "Header ist
der gleiche wie oben, deshalb nicht angezeigt" angedacht, aber ein
Log-Eintrag hat andere Bedürfnisse als eine Bestandsanzeige: Zeitpunkt und
Ereignistyp (↑ neu / ↓ verschwunden) sind Pflicht, welcher Charakter
betroffen war wird bei einem GLOBALEN Verlauf über mehrere Charaktere
hinweg ebenfalls relevant, während Tab/Position (siehe FALLSTRICKE #59)
hier komplett bedeutungslos wären. Spalten: Time, Character, Event, Icon,
Name, Base, Stack, Value — bewusst ohne Mods/Req-Stats/Type, das bläht die
kompakte Zeile unnötig auf (ein Doppelklick öffnet bei Bedarf die normale
vergrößerte Item-Ansicht, §4.17). `HistoryEntry` (Zeitstempel, Ereignis,
Charaktername, `Item`) ist eine eigene, unabhängige Datenklasse — das
Model kennt nur fertige Einträge, keine Diff-Logik.

Die Ereignis-Spalte ist genau ein Zeichen breit; der Tooltip ist deshalb
die einzige Stelle, an der sie sich erklären kann (Spielertest
2026-08-03: "was bedeuten die Pfeile" war eine der Rückfragen).
`_EVENT_TOOLTIPS` deckt bewusst ALLE Ereignisarten ab und trägt das
Zeichen selbst im Text — sonst fiele beim nächsten neuen Symbol genau
das eine durch, und die Zuordnung Zeichen → Bedeutung wäre im Tooltip
nicht verankert. In allen anderen Spalten bleibt der Herkunftshinweis
("WitchOfPeter: Chaos Orb"), der bei einem Verlauf über ALLE Charaktere
hinweg die eigentliche Frage beantwortet.

**Rollierendes Log, 120 Einträge, neueste zuerst** — `MainWindow.
_item_history: deque[HistoryEntry] = deque(maxlen=120)`. Neue Einträge
kommen per `appendleft()` rein: `maxlen` verdrängt dadurch automatisch das
ÄLTESTE Ende, ganz ohne eigene Aufräum-Logik, und Zeile 0 ist immer das
jüngste Ereignis — wichtig für die standardmäßig kollabierte Anzeige (nur
eine Zeile sichtbar, siehe unten). Icons und Preise teilen sich dieselbe
Infrastruktur wie die Haupttabelle: `_on_icon()` reicht jedes geladene
Icon zusätzlich an `history_model.set_icon()` weiter, `set_price_index()`
wird an jeder Stelle mitgerufen, die auch `table_model.set_price_index()`
aufruft.

**UI: vertikaler `QSplitter` statt fixer Höhe** — `self.table` und
`self.history_table` liegen übereinander in einem
`QSplitter(Qt.Orientation.Vertical)`; die Starthöhe des Verlaufs
entspricht Header + einer Datenzeile (`horizontalHeader().sizeHint().
height() + verticalHeader().defaultSectionSize() + 2×frameWidth()`),
kann per Ziehen am Splitter-Griff aber beliebig aufgezogen werden (Peter:
"kann aufgezogen werden") — ganz ohne eigene Resize-Logik, das bringt
`QSplitter` von Haus aus mit. Rechtsklick (externe Tools) und Doppelklick
(vergrößerte Ansicht) funktionieren wie in der Haupttabelle, jeweils über
eigene, parallele Handler (`_on_history_row_menu`/`_on_history_row_
double_clicked`) — der Verlauf hat weder Proxy noch Sortierung/Filter,
die bestehenden Handler der Haupttabelle sind zu eng an `self.proxy`/
`self.table_model` gebunden, um sie direkt wiederzuverwenden.

### 4.22 Erweiterter CSV-Export (`services/csv_export.py`)

Peter, 2026-08-02: "Im CSV hätte ich gerne alle Eigenschaften eines Items
gehabt. Auch hätte ich gerne den Export ins Rechtsklick-Menü übernommen."
Der bisherige Export (§4.11-Umgebung, `MainWindow._export_csv`) schrieb
nur 10 feste Spalten (Name, Rarity, TypeLine, BaseType, Level, Quality,
StackSize, ItemLevel, Corrupted) — Value, Anforderungen, Sockets/Links,
Mods, Influences, Position und die meisten Merkmale fehlten.

**Fester, breiter Spaltensatz statt Vereinigung aller Felder** — `Item`
erlaubt beliebige Zusatzfelder von GGG (`extra="allow"`), und Items sind
je nach Typ höchst ungleich aufgebaut (ein Gem hat andere Properties als
ein Rüstungsteil). Eine Vereinigung aller real vorkommenden Felder ergäbe
eine über 100 Spalten breite, zu 90 % leere Tabelle. `FIELDNAMES` in
`csv_export.py` listet stattdessen einen festen Satz — alles, was die App
auch selbst anzeigt oder intern kennt: Position (`Tab`/`InventoryId`/`X`/
`Y`), `Category` (`item_category()`), Anforderungen (`ReqLevel`/`ReqStr`/
`ReqDex`/`ReqInt`), `Sockets`/`Links`, `Identified`/`Corrupted` sowie
sieben Ja/Nein-Merkmale ohne eigenes Modellfeld (`Mirrored` — GGG nennt
das Feld intern `duplicated` — `Fractured`, `Synthesised`, `Veiled`,
`Replica`, `Searing`, `Tangled`), `Influences`, `Properties`, sieben
Mod-Arten (`ImplicitMods`/`ExplicitMods`/`CraftedMods`/`EnchantMods`/
`FracturedMods`/`VeiledMods`/`UtilityMods`), `Note`, `ValueChaos` und
`ItemId`. Mehrwertige Felder (Mod-Listen, Properties) landen zusammen-
gefasst in EINER Zelle, getrennt durch `" | "` — pro Eintrag eine eigene
Spalte wäre nicht vorhersagbar breit.

Zugriff auf Felder ohne Modell-Attribut (die sieben Merkmale, `note`,
`influences`, sowie Mod-Arten jenseits von `explicitMods`/`implicitMods`)
läuft über `item.model_extra` (`_extra()`/`_joined_list()`) — pydantics
Sammelstelle für `extra="allow"`-Felder, die die API liefert, aber die
niemand als eigenes Attribut deklariert hat.

**`ValueChaos` ist eine reine Zahl ohne Einheit** — anders als die
Value-Spalte im UI (`format_chaos_value`, Chaos/Divine je nach Höhe):
"2.3div" ist in einer Tabellenkalkulation nicht weiterverarbeitbar, eine
einheitliche Chaos-Zahl schon. `export_items()` bekommt dafür optional
den `PriceIndex` der aktuellen Liga übergeben (`MainWindow._export_rows`
reicht `self._price_indexes.get(self._current_league)` durch); fehlt er
(SSF-Liga ohne poe.ninja-Daten) oder kennt er das Item nicht, bleibt die
Zelle leer statt 0 — dieselbe Regel wie bei der Value-Spalte
(FALLSTRICKE #39: unbekannter Preis ≠ wertloses Item).

**`RawJSON`-Spalte: restlos alles, aber Opt-in.** Wer wirklich jedes
Feld braucht (auch eins ohne eigene Spalte), bekommt es über einen
zweiten Dateityp im Speichern-Dialog (`_CSV_RAW_FILTER` neben
`_CSV_FILTER`, `QFileDialog.getSaveFileName` liefert den gewählten Filter
als zweiten Rückgabewert). Dann hängt `export_items(..., raw_json=True)`
`item.model_dump(mode="json")` als zusätzliche letzte Spalte an. Bewusst
NICHT die Voreinstellung: ein einzelnes Item-JSON ist mehrere Kilobyte
groß, ein liga-weiter Export über zehntausende Items würde damit
dreistellige Megabyte erreichen.

**Export per Rechtsklick, zwei Bereiche.** `_on_table_row_menu` hängt
über `_add_export_actions()` zwei Einträge ans Item-Kontextmenü:
"Export selected items (n)" (`_selected_rows()`, aus
`selectionModel().selectedRows()`, nach sichtbarer Zeilenposition
sortiert statt nach Klick-Reihenfolge) und "Export visible items (n)"
(identisch zum bisherigen Toolbar-Weg, `_visible_rows()`). Beide teilen
sich `_rows_for()` als gemeinsamen Kern. Die Anzahl steht im Menütext,
damit vor dem Speichern-Dialog klar ist, was gleich in der Datei landet.

Dabei repariert: `_on_table_row_menu` rief bislang bedingungslos
`self.table.selectRow(index.row())` auf — ein Rechtsklick INNERHALB
einer bestehenden Mehrfachauswahl hätte diese auf die angeklickte Zeile
zusammengestrichen, noch bevor das Menü überhaupt erscheint. Mehrere
markierte Zeilen wären dadurch nie exportierbar gewesen. Jetzt nur noch,
wenn die geklickte Zeile NICHT schon Teil der Auswahl ist
(`selectionModel().isRowSelected`); ein Rechtsklick außerhalb wählt wie
gewohnt die angeklickte Zeile.

**Export auch im Stash-Baum-Kontextmenü** (Peter, 2026-08-03: "im
Stash-Tree das 'Export visible Items'-Rechtsklick menu auch aufnehmen") —
`StashTree.export_visible_requested` (parameterloses Signal, `ui/
stash_tree.py`) ist an `MainWindow._export_csv` verdrahtet, exakt
dieselbe Methode wie der Toolbar-Button. Der Eintrag steht überall im
Kontextmenü zur Verfügung (Fach, Ordner, leerer Bereich) — er bezieht
sich auf das, was gerade in der Item-Tabelle sichtbar ist, unabhängig
vom angeklickten Knoten, genau wie "Alle öffnen"/"Alle schließen" sich
auf den ganzen Baum statt auf einen einzelnen Knoten beziehen. Bewusst
OHNE Item-Anzahl im Menütext (anders als die beiden Export-Einträge im
Item-Tabellen-Kontextmenü, §oben) — das würde `StashTree` an
`MainWindow.proxy.rowCount()` koppeln, für eine rein kosmetische Zahl.

Dieselbe Ergänzung folgt direkt danach für die Charakterliste (Peter,
2026-08-03: "Sollen wir das in der Character-Liste auch in den
Rechtsklick mit aufnehmen?") — `CharacterList.export_visible_requested`
(`ui/character_list.py`), ebenfalls an `MainWindow._export_csv`
verdrahtet. Dabei eine bewusste Verhaltensänderung: Das Kontextmenü der
Charakterliste zeigte bislang GAR NICHTS ohne einen Charakter unter dem
Cursor (`_on_context_menu` brach mit `if item is None: return` sofort
ab, da "⟳ Refresh" ohne Charakter-Bezug sinnlos ist). "Export visible
items" hat aber gar keinen Charakter-Bezug — es exportiert das, was
gerade in der Item-Tabelle sichtbar ist — und steht deshalb jetzt analog
zum Stash-Baum auch im leeren Bereich der Liste zur Verfügung. Die
zugehörige alte Regression-Sicherung
(`test_context_menu_does_nothing_without_an_item_under_cursor`) prüfte
genau das alte, jetzt bewusst aufgehobene Verhalten und wurde durch zwei
neue Tests ersetzt (mit/ohne Charakter unter dem Cursor).

### 4.23 Stash-Baum-Mehrfachauswahl + Suchfeld-Verhalten

Peter, 2026-08-02, im Anschluss an den CSV-Export: "Wenn ich im
Stash-Tree ein oder mehrere Stashs bzw. Überordner auswähle, soll die
Itemliste dies wiederspiegeln und nur Items aus diesen Ordnern/Tabs
anzeigen. Die Suche sollte meiner Meinung nach Global weiter
funktionieren und beim Auswählen eines Stash-Tabs oder Ordners oder
Characters evtl. sogar gelöscht werden."

**Suchfeld-Teil zuerst umgesetzt, unabhängig von der Mehrfachauswahl.**
`MainWindow._clear_search_field_on_selection()` leert das Suchfeld und
beendet `_search_all_active`, aufgerufen von `_on_stash_selected` und
`_on_character_selected` (nach dem Setzen von `_search_all_active =
False`, NIE davor — sonst würde `.clear()` über
`_on_filter_text_changed` einen Re-Entry in `_leave_search_all()`
auslösen, die selbst wieder eine Ansicht aufbaut, mitten im Aufruf, der
diese Ansicht gerade erst festlegt). Nur bei vorhandenem Text geleert,
sonst löst jeder Klick unnötig den Such-Debounce aus. Bewusst NICHT an
den Refresh-Buttons (Rechtsklick → "Aktualisieren") verdrahtet — Peter
sprach ausdrücklich von "Auswählen", nicht "Aktualisieren".

**Ordner-Klicks waren zuvor komplett wirkungslos** — `_build_node`
(§Modul-Docstring `stash_tree.py`) setzt `_DATA_ROLE` nur auf
Blatt-Knoten, ein Ordner-Klick löste also gar kein `stash_selected`-Signal
aus. Das erklärte einen scheinbar zweiten Bug ("Suchfeld leert sich beim
Special-Ordner nicht") — es war derselbe fehlende Anschluss, nicht ein
zusätzlicher Fehler im Suchfeld-Fix.

**Mehrfachauswahl, `ui/stash_tree.py`:** `ExtendedSelection` statt
`SingleSelection`. `_on_click` liest die AKTUELLE Auswahl
(`selectedItems()`), nicht nur den angeklickten Knoten — bei
Strg-/Umschalt-Klick-Sequenzen hat Qt die Auswahl bereits aktualisiert,
bevor der Slot läuft. Der alte Einzelpfad (`stash_selected`, inklusive
automatischem Nachladen bei Cache-Miss) gilt NUR, wenn genau EIN Knoten
ausgewählt ist UND er selbst ein Blatt-Fach ist — eine STRUKTURELLE,
keine inhaltliche Unterscheidung: ein Ordner mit zufällig nur einem Kind
zählt trotzdem als Mehrfachauswahl (neues Signal `selection_changed`),
sonst wäre für den Nutzer nicht vorhersehbar, ob ein Ordner-Klick einen
Abruf auslöst oder nicht. Ein Strg-Klick, der eine Mehrfachauswahl auf
ein einzelnes Fach zurückstutzt, fällt dagegen zurecht auf den alten Pfad
zurück — der verbleibende Knoten IST dann wieder ein direkt
ausgewähltes Blatt.

`_leaf_ids_under(item)` fragt allein: **hat dieser Knoten Kinder?** Hat
er welche, ist er die Summe seiner Kinder; hat er keine, ist er selbst
das Blatt. Damit lösen sich Ordner, die synthetischen
Map-Sektionsgruppen ("Tier 6", §`group_map_children`) und die
Spezial-Tabs (§4.10) gleich auf, obwohl sie im Widget-Baum
unterschiedlich aussehen. `_collect_leaf_ids` dedupliziert (Strg-Klick
auf einen Ordner UND eines seiner eigenen Kinder würde dessen ID sonst
doppelt liefern).

Ursprünglich fragte die Methode stattdessen "hat dieser Knoten eigene
Daten?" (`_DATA_ROLE` gesetzt) und stieg nur bei Knoten ohne Daten ab.
Für Ordner und Gruppen stimmt das, für Spezial-Tabs nicht: Ein
UniqueStash/MapStash ist kein Ordner (`StashTab.is_folder` ist False)
und trägt deshalb sehr wohl eine eigene `_DATA_ROLE` — er galt als Blatt
und die Auswahl löste sich auf seine ID auf. Unter dieser ID liegen aber
keine Items; Spezial-Tabs liefern am Einzel-Endpunkt `children` statt
`items` (§4.10). Peter, 2026-08-07: Fach "1" und den Überordner "Unique
Items" markiert, im CSV-Export landeten nur die Items aus Fach "1". Ein
Spezial-Tab, dessen Unter-Fächer noch nicht entdeckt sind, bleibt
weiterhin sein eigenes Blatt — es gibt nichts, wohin abgestiegen werden
könnte, und die Statuszeile zählt ihn wahrheitsgemäß als noch nicht
geladen.

**`MainWindow._show_stash_selection(stash_ids)`, verdrahtet an
`selection_changed`:** zeigt NUR bereits gecachte Items der übergebenen
Fächer — löst NIE selbst einen API-Abruf aus. Kritisch: ein Shift-Klick
über 20 nie geladene Fächer würde sonst 20 Requests auf einmal
abfeuern und das Rate-Limit sprengen (§2, Policy-Fenster). Nicht
gecachte Fächer werden gezählt und in der Statuszeile genannt ("3 tabs
selected: 2 loaded, 1 never loaded … — 142 items"), nicht automatisch
nachgeladen; Laden bleibt eine ausdrückliche Handlung (⟳ oder "Load All
Tabs"). `_showing_aggregate = True` verhindert wie bei den bestehenden
Aggregat-Ansichten, dass ein stiller Hintergrund-Refresh eines EINZELNEN
Fachs (§4.8) die Mehrfachauswahl-Ansicht überschreibt.

**`_current_stash_id`/`_current_character_name`/`_current_tab_name`
bleiben beim Aufruf ABSICHTLICH unverändert** — sie zeigen weiter auf
das zuletzt EINZELN angeklickte Fach bzw. den zuletzt angeklickten
Charakter. Die Refresh-Modi "Single"/"Stash", "Auto" (§_refresh_
current_view) und der Zonenwechsel-Trigger (§4.19) hängen an genau
diesen Feldern und laufen dadurch unbeeinflusst von einer
Mehrfachauswahl im Hintergrund weiter — bewusste Entscheidung
("Mehrfachauswahl ändert daran nichts"), keine Lücke: der zuletzt
individuell gewählte Kontext bleibt so lange "aktuell", bis der Nutzer
wieder etwas EINZELN auswählt. Ein neues Feld
`_current_stash_selection: list[str] | None` trägt stattdessen die
WAS-WIRD-GERADE-ANGEZEIGT-Information für zwei Stellen, die sie
brauchen:

- `_leave_search_all()` prüft `_current_stash_selection` VOR
  `_current_stash_id` — sonst würde das Verlassen einer globalen Suche
  fälschlich zum zuletzt einzeln angeklickten Fach zurückspringen statt
  zur Mehrfachauswahl. Die globale Suche selbst (Peter: "sollte …
  Global weiter funktionieren") bleibt davon unberührt, sie arbeitet
  ohnehin auf `_league_wide_items()` unabhängig von der aktuellen
  Ansicht.
- `_default_export_filename()` leitet daraus einen Dateinamen ab
  ("poe-view2-Standard-3-tabs-selected-142items-2026-08-03_1542.csv")
  statt des irreführenden `_current_tab_name`, das ja weiterhin das
  zuletzt einzeln gewählte Fach nennt.

`_current_stash_selection` wird bei jedem anderen View-Wechsel auf
`None` zurückgesetzt (`_on_stash_selected`, `_on_stash_refresh`,
`_show_items`, `_show_special_parent_aggregate`, `_show_aggregate`,
`_show_character_items`, `_on_character_selected`,
`_on_character_refresh`, `_on_league_changed`) — symmetrisch zum
bestehenden Muster bei `_current_stash_id`/`_current_character_name`.

**Bewusst nicht gelöst:** Der Zonenwechsel-Trigger und der gezielte Teil
von "Auto" refreshen weiterhin nur das zuletzt einzeln gewählte Fach im
Hintergrund, nicht alle Fächer einer aktiven Mehrfachauswahl — das wäre
zusätzliche Komplexität für einen Randfall, den Peter nicht angefragt
hat, und die Auswirkung ist harmlos (`_showing_aggregate` verhindert ein
sichtbares Überschreiben, das Fach wird nur im Hintergrund/Cache
aktueller).

### 4.24 Logout + Konto-Trennung

Zwei zusammengehörige Themen aus demselben Gespräch (Peter, 2026-08-02):
(1) fehlender Logout ("Wer sich mit einem ANDEREN GGG-Konto anmelden
will, muss den Eintrag 'PoE-VIEW2' im Windows-Anmeldeinformations-
manager von Hand löschen ... für ein öffentliches Werkzeug eine
Sackgasse"), und (2) seine Rückfrage "Wenn ich den Account wechsle,
habe ich dann meine eigenen Daten?", die einen echten, bis dahin
unbemerkten Fehler aufdeckte.

**Logout-UI: derselbe Button, jetzt ein `QToolButton` mit Menü.** Vorher
war der nach dem Login auf `⚷ Kontoname` gesetzte Button (`QAction`)
schlicht DEAKTIVIERT — nach dem Login gab es keine Interaktion mehr.
Jetzt ein `QToolButton` (`self._login_button`): ausgeloggt verhält er
sich exakt wie die alte `QAction` (ein Klick löst direkt `LoginJob` aus,
kein Menü im Weg, da `self._login_button.menu()` dann `None` ist).
Eingeloggt hängt `_on_logged_in` das vorgefertigte `self._account_menu`
("🚪 Log out") an und schaltet `ToolButtonPopupMode.InstantPopup` ein —
derselbe Klick öffnet jetzt das Menü statt `clicked` auszulösen. Ein
einziger Button, ein einziger `clicked`-Handler für beide Zustände;
`_on_login_required` hängt das Menü wieder ab (`setMenu(None)`,
`DelayedPopup`) und setzt den Text zurück auf "🔑 Log in".

**Logout ist bewusst ein ANDERER Codepfad als ein unfreiwilliger
Token-Ablauf**, obwohl beide am Ende `_on_login_required` durchlaufen
(über `LogoutJob` → `token_store.delete_token()` → `login_required`-
Signal — dieser Worker-seitige Teil existierte als totes, nie
ausgelöstes Gerüst schon vor diesem Feature, siehe `api_worker.py`
`LogoutJob`/`_dispatch`). Ein Token-Ablauf MITTEN in der Session (z. B.
ein stiller Auto-Refresh-Tick, der auf einmal 401 bekommt) darf die
sichtbare Ansicht NICHT wegreißen — der Nutzer hat ja nichts getan, der
Cache-Stand bleibt so lange gültig, bis er sich aktiv neu anmeldet.
Ein bewusster Klick auf "Log out" ist dagegen ein Session-SCHNITT: der
Nutzer will explizit weg von diesem Konto, potenziell um sich mit einem
anderen anzumelden. `_on_logout_clicked` submitted `LogoutJob` (Token
weg) UND ruft sofort, synchron, `_reset_session_data()` (siehe unten) —
nicht erst wenn das `login_required`-Signal vom Worker-Thread
zurückkommt, sonst wäre die sichtbare Ansicht für einen Wimpernschlag
noch die alte.

**Cache-Trennung: eine Datei je Konto statt einer gemeinsamen**
(`services/data_cache.py`, `path_for(account_name)` —
`data-cache-<konto>.json`). Vorher gab es nur die eine `data-cache.json`
für alle Konten; `CachedData.account_name` wurde zwar gespeichert und
geladen, aber NIRGENDS verglichen (Peters Rückfrage deckte das auf).
Nach einem Kontowechsel blieben Stash-Baum, Items und Charaktere des
ALTEN Kontos im Speicher stehen — GGG antwortet dem neuen Konto mit
eigenen Fach-IDs, die alten Einträge wurden nie überschrieben, nur
ergänzt. `save()`/`load()` bleiben absichtlich auf den alten,
kontounabhängigen `_CACHE_FILE`-Pfad voreingestellt (optionaler `path`-
Parameter, `None` → alter Pfad) — bestehende Aufrufer/Tests
funktionieren unverändert weiter, nur `MainWindow` übergibt seit diesem
Feature immer explizit `path_for(...)`. Die alte gemeinsame Datei wird
dadurch nie gelöscht (Peters Entscheidung: "zu gefährlich, das kann der
Nutzer über den Explorer erledigen" — siehe unten), nur nicht mehr
beschrieben.

**Welches Konto beim kalten Start laden?** Ein echtes Henne-Ei-Problem:
`_restore_cached_data()` läuft in `MainWindow.__init__`, BEVOR der
Worker startet — der Kontoname kommt aber erst aus einem `/profile`-
Aufruf (`ApiWorker._after_auth`), der Netzwerk braucht. Ein Warten
darauf würde die Offline-Ansicht kaputt machen, die ja gerade OHNE jedes
Netzwerk funktionieren soll (Kernfeature, §4.12). Die Lösung: eine
zweite, rein lokale Gedächtnisstütze in `ui-settings.ini`
(`MainWindow._ACCOUNT_SETTING_KEY = "account/last_active"`), geschrieben
bei jedem erfolgreichen `_on_logged_in`. Beim kalten Start liest
`_restore_cached_data()` diesen Hinweis und lädt `path_for(hinweis)`
spekulativ — der Normalfall (dieselbe Person startet neu) trifft damit
sofort ins Schwarze.

**Realer Bug, noch am selben Tag gefunden (Peter: "er zeigt mir
momentan an, dass alles neu runtergeladen werden muss"):** der Fallback
auf den ALTEN gemeinsamen Pfad griff ursprünglich NUR, wenn der Hinweis
komplett FEHLTE. Sobald aber irgendeine — auch nur kurze — Sitzung
erfolgreich eingeloggt hatte, schrieb `_on_logged_in` den Hinweis sofort
(jeder Login tut das), UNABHÄNGIG davon, ob in dieser Sitzung je ein
vollständiger `_persist_cache()` gelaufen war. Peters Fall exakt: eine
kurze erste Sitzung mit dem neuen Code schrieb `account/last_active=
<Konto>`, ohne dass die 52 MB große alte `data-cache.json` je unter
dem neuen, kontospezifischen Pfad gesichert wurde. Jeder weitere Start
versuchte danach NUR NOCH die (fehlende) kontospezifische Datei, gab
auf und zeigte eine leere App — die reiche alte Datei lag unangetastet,
aber unsichtbar daneben. Ein bisschen Browsen in der leeren Sitzung
erzeugte dann sogar eine neue, aber winzige kontospezifische Datei (2
von 10 Ligen, 1 von 2295 Fächern) — real beobachtet.

**Fix:** Existiert die kontospezifische Datei nicht, wird zusätzlich die
alte gemeinsame Datei versucht — aber NUR übernommen, wenn ihr eigener
gespeicherter `account_name` zum Hinweis passt (oder gar kein Hinweis
existiert). Diese Bedingung ist kein Detail: ohne sie würde ein ECHTER
Kontowechsel, dessen neue Datei aus einer kurzen Sitzung noch fehlt,
fälschlich wieder die Daten des VORHERIGEN Kontos zeigen — accountname-
Gleichheit unterscheidet "meine eigene Migration" von "ein fremdes
Konto überschreiben". Eine Migration ergibt sich dadurch von selbst,
ganz ohne Kopier-/Umbenennungscode: der nächste `_persist_cache()`-
Aufruf schreibt bereits unter dem neuen, kontospezifischen Pfad.
Getestet: `test_restore_cached_data_falls_back_to_legacy_when_account_
file_is_missing` (der reale Fall) und `test_restore_cached_data_does_
not_leak_a_different_accounts_legacy_file` (die Schutzbedingung).

**Mismatch-Erkennung in `_on_logged_in`.** Die Spekulation beim kalten
Start kann danebenliegen — realistisches Beispiel, kein Konstrukt: das
gespeicherte Token ist über Nacht abgelaufen (10h Gültigkeit), der
Nutzer meldet sich am nächsten Tag über den "🔑 Log in"-Button neu an,
diesmal aber mit einem ANDEREN Konto (z. B. einem Zweitaccount). Dieser
Weg läuft NICHT über `_on_logout_clicked` (kein Logout fand statt), muss
den Kontowechsel also selbst erkennen: weicht das gerade bestätigte
Konto vom Konto ab, dessen Daten im Speicher stehen
(`self._account_name`, gesetzt entweder spekulativ beim kalten Start
oder von einem vorherigen Login in dieser Session), verwirft
`_switch_active_account_data` den alten Stand (`_reset_session_data`)
und lädt stattdessen den eigenen Cache-Stand des neuen Kontos (falls
vorhanden, sonst leer). Der ÜBERWIEGEND häufige Fall — dieselbe Person,
dasselbe Konto — durchläuft diesen Zweig gar nicht, `account_name`
stimmt schon überein.

**`_reset_session_data()`** ist der gemeinsame Kern für Logout UND
Mismatch-Kontowechsel: leert alle konto-/liga-gebundenen Felder
(`_stash_trees`, `_items`, `_last_loaded`, `_all_characters`,
`_character_items`, `_character_items_loaded`, `_leaf_stashes`,
`_current_league`/`_current_stash_id`/`_current_character_name`/
`_current_stash_selection`, Such- und Aggregat-Zustand, den
Item-Verlauf) UND die sichtbaren Widgets (Baum, Charakterliste,
Item-Tabelle, Verlaufs-Tabelle). Absichtlich NICHT betroffen:
`_price_indexes` (poe.ninja-Preise gelten pro LIGA, nicht pro Konto —
ein Neuabruf nur wegen des Kontowechsels wäre verschwendetes
Rate-Limit-Budget) sowie `_offline`/`_live_leagues` (Spielzustand ohne
Konto-Bezug).

**`_persist_cache()` schreibt nichts ohne aktives Konto** (`if not
self._account_name: return`). Ohne dieses Gate könnte ein spät
eintreffender Job — eine Antwort, die kurz nach einem Logout eintrifft,
weil sie schon vor dem Logout-Klick unterwegs war — eine FAST LEERE
`CachedData` über einen bestehenden, guten Kontostand schreiben und ihn
damit zerstören. Da `_account_name` nach einem Logout sofort auf `""`
steht, wird so ein verspäteter Persist-Versuch zuverlässig übersprungen.

**Nachtrag 2026-08-03 — der Logout löschte indirekt doch Daten.**
`_on_logout_clicked` leert den Speicher und setzt `_account_name` auf
leer. Die Weiche in `_on_logged_in` prüfte zusätzlich auf einen
gesetzten `_account_name` und griff deshalb ausgerechnet dann nicht,
wenn keiner gesetzt war: Nach einem Logout wurde beim erneuten Anmelden
nichts von der Platte nachgeladen, und der nächste `_persist_cache()`
schrieb den leeren Stand über die gefüllte Datei. Die Zusatzbedingung
ist entfallen; `_switch_active_account_data` stellt den Kontostand jetzt
bei jeder Anmeldung her, bei der er nicht schon im Speicher steht.
Vollständige Herleitung samt Log-Beweis: FALLSTRICKE #62.

Weil damit binnen zweier Tage zum zweiten Mal ein magerer Speicherstand
einen reichen Dateistand überschrieben hatte, kam auf Peters Wunsch ein
**pfad-unabhängiger Überschreibschutz** dazu: `_persist_cache()`
vergleicht den Umfang des Speicherstands (`_cache_scale`) mit dem des
zuletzt geladenen bzw. geschriebenen Stands und verweigert das Schreiben,
wenn davon weniger als ein Viertel übrig bliebe. Der Wächter kennt die
Ursache eines Einbruchs bewusst nicht — er soll auch Fehler abfangen,
die es noch nicht gibt. Details und die gewählte Fehlerrichtung: ebenda.

**Bewusst keine Löschfunktion für lokale Daten aus dem Tool heraus** —
Peters Entscheidung: "zu gefährlich. Wer seine Daten löschen will, kann
das über den Explorer erledigen." Kein Häkchen "auch die Items löschen"
im Logout, keine "alte Konten aufräumen"-Funktion. Cache-Dateien
verwaister Konten bleiben liegen, bis der Nutzer sie selbst entfernt.

**Bewusst nicht gelöst:** Der Zonenwechsel-Trigger/"Auto"-Modus
refreshen weiterhin nur das zuletzt einzeln gewählte Fach im
Hintergrund (`_current_stash_id`) — das bleibt nach einem Logout
`None`, nach einem Kontowechsel ebenfalls (`_reset_session_data`), sie
laufen also einfach ins Leere, bis der Nutzer wieder etwas auswählt.
Kein Sonderfall nötig.

### 4.25 Liga-Wechsel leert die Itemliste

Peter, 2026-08-03, direkt nach dem 0.4.0-Release: "Wenn ich die League
wechsle bleibt der aktuelle Inhalt der Itemliste erhalten. Das sollte
denke ich nicht sein."

`_on_league_changed` setzte bereits `_current_stash_id`,
`_current_character_name` und `_current_stash_selection` auf `None` und
löste bei vorhandenem Baum-Cache sogar `_activate_stash_tree` aus —
aber `table_model`/`history_model` selbst blieben unangetastet. Die
zuvor gezeigten Items einer anderen Liga standen also weiter in der
Tabelle, obwohl keine der zurückgesetzten Auswahl-Variablen mehr dazu
passte. Fix: `table_model.set_items([])` und
`history_model.set_entries([])` direkt beim Zurücksetzen der
Auswahl-Variablen, plus ein Platzhalter-Statustext ("select a tab or
character to view items") — Wert- und Stack-Summe leeren sich darüber
automatisch mit (`modelReset` → `_update_summaries`, siehe FALLSTRICKE
#39). Gegenprobe: Fix entfernt, `test_league_change_clears_the_visible_
item_list` schlägt fehl, restauriert wieder grün.

### 4.26 Item-Verlauf: Mengenänderungen (Currency) + Live-Zonenanzeige

Zwei kleine, unabhängige Anschlüsse aus demselben Gespräch (Peter,
2026-08-03).

**Mengenänderungen im Item-Verlauf.** Peter: "In unserer Item-History-
Liste berücksichtigen wir keine Items die sich ändern, wie Currency ...
sobald sich Currency ändert, wandert diese wieder ganz oben auf die
Liste mit Vermerk, wieviel sich geändert hat." Auf Nachfrage bewusst nur
Charakter-Inventar ("Nur die im Charakter-Inventar") — Stash-Fächer
laufen gar nicht durch diese Diff-Logik und blieben unangetastet.

Die Grundlage stand schon halb: `_diff_character_items` (§4.21) liefert
bereits `changed_ids`, die aber bislang bewusst verworfen wurden ("um
reine Stack-Größen-Änderungen nicht als 'neues Item' zu loggen"). Neu
ist `MainWindow._stack_size_changes()`, eine EIGENE, engere Prüfung als
`changed_ids`: nur eine tatsächliche `stackSize`-Differenz zählt, nicht
jede beliebige Feldänderung (`changed_ids` schlägt z. B. auch bei einem
gerade identifizierten Item an — das wäre fälschlich als
Mengenänderung geloggt worden). `HistoryEntry` bekam ein neues Feld
`stack_delta` (vorzeichenbehaftet) und `HistoryEventType` ein drittes
Mitglied `"changed"` (Symbol `±`); `ItemHistoryModel` hängt die Differenz
in der Stack-Spalte an, z. B. `53 (+3)`. Da neue Einträge per
`appendleft` vorne einsortiert werden (§Modul-Docstring
`item_history.py`), "wandert" ein sich änderndes Item automatisch ganz
nach oben — kein Sonderfall nötig. Gegenprobe: `_stack_size_changes()`
kurzgeschlossen, `test_a_stack_size_change_is_logged_as_a_changed_
history_entry_with_the_delta` und die Abnahme-Variante schlagen fehl,
restauriert wieder grün.

**Live-Zonenanzeige.** Peter zunächst: "Kannst du so eine Art LED oben
in die 'Menü'-Zeile einbauen, die kurz aufblinkt, wenn wir auf ein
Change-Ereignis der Client.txt reagieren? Momentan bin ich mir nicht
sicher ob wir das überhaupt machen." — beim Live-Test blinkte nichts
sichtbar (vermutlich lief noch der alte Prozess von vor dem Fix, Qt-Apps
laden Code nicht zur Laufzeit nach). Statt die Blink-LED zu debuggen,
Kurswechsel auf Peters eigenen, besseren Vorschlag: "Wir machen das
nicht mit einer LED, sondern geben dort Live die aktuelle Position des
Characters wieder, das ist denke ich noch besser."

Ein `QLabel` (`self._zone_label`, Startwert "–") in der Toolbar zeigt
IMMER die zuletzt aus der Client.txt erkannte Zone an — kein Blinken,
kein Timer, `_on_zone_changed` schreibt den Zonennamen direkt hinein.
Bewusst VOR den frühen Rückgaben der Methode platziert (Pause-Modus,
kein Login, archivierte Liga, Rate-Limit) — die Anzeige bestätigt "wir
haben einen Zonenwechsel in der Client.txt erkannt", nicht "wir haben
deswegen auch tatsächlich neu geladen". Genau diese Trennung ist der
Zweck: bleibt die Anzeige dauerhaft bei "–", weiß Peter, dass entweder
der Zonen-Beobachter deaktiviert ist oder die Client.txt keine
erkennbaren Zonenwechsel-Zeilen liefert — unabhängig davon, ob ein
Refresh geblockt wäre. Tooltip verweist auf "Settings > Zone Refresh".
Gegenprobe: Zuweisung entfernt, `test_zone_changed_updates_the_zone_
label_even_while_paused` schlägt fehl, restauriert wieder grün.

**Und genau das deckte sofort einen echten Fehler auf:** die Anzeige
blieb bei Peter dauerhaft leer. Der Zonenwechsel-Trigger (§4.8,
FALLSTRICKE #58) hatte in Wahrheit nie ausgelöst — Qts
`QFileSystemWatcher` meldet Anhänge an PoEs dauerhaft geöffnete
`Client.txt` auf Windows nicht. Aufgefallen war es vorher niemandem,
weil der Trigger rein additiv zum getakteten Refresh ist: der lief
weiter und aktualisierte die Daten trotzdem, nur langsamer. Seitdem
trägt ein Poll-Timer (2 s) die Erkennung, der Watcher bleibt als
beschleunigende Zugabe daneben. Vollständige Herleitung mit den drei
Messungen gegen Peters echte Dateien: FALLSTRICKE #61.

### 4.27 Anwendungssymbol

Peter hat die Grafik selbst erstellen lassen und in Paint.NET
nachbearbeitet (2026-08-03) — freigestellt, ohne Wasserzeichen, und vor
allem in **vier Detailgraden**: nur Zahnrad mit Auge, runde Fassung mit
Runenkranz, abgerundetes Quadrat mittlerer Dichte und die volle
Ausführung. Genau diese Staffelung ist der Grund für den ganzen Aufwand
hier: würde man nur die große Fassung einbetten, rechnet Windows sie für
die Taskleiste selbst auf 16 px herunter und der Runenring wird
unkenntlich. `tools/make_icon.py` ordnet deshalb jeder der sieben Stufen
(16/24/32/48/64/128/256) die passende Vorlage zu.

**Warum ein eigener ICO-Generator.** Qt kann `.ico` schreiben, aber nur
ein Bild pro Datei — für eine mehrstufige Icondatei reicht das nicht.
Statt dafür ein Bildbearbeitungspaket als Abhängigkeit aufzunehmen,
schreibt das Skript den ICO-Container selbst (Kopf, Verzeichnis,
Bilddaten); Laden, Skalieren und PNG-Kodierung übernimmt das ohnehin
vorhandene PySide6. Stufen bis 48 px liegen als klassisches DIB darin,
ab 64 px PNG-komprimiert — 256×256 unkomprimiert wären allein 256 KB.

Zwei Fallen, die dabei auffielen: `QBuffer(QByteArray())` stürzt ab,
weil Python den temporären Puffer sofort wieder freigibt (der
parameterlose Konstruktor tut es), und DIB-Einträge speichern ihre
Zeilen von UNTEN nach oben, bei doppelt eingetragener Höhe im Header.
Gegen den Zeilendreher — den klassischen Fehler dabei — sichert
`test_the_small_sizes_are_not_upside_down` ab: Gegenprobe mit
absichtlich nicht umgedrehten Zeilen schlägt fehl, zurückgedreht grün.
Die weiteren Tests in `tests/test_app_icon.py` prüfen den Container
strukturell (lückenlose Offsets bis exakt ans Dateiende), weil die
`.ico` als fertige Datei versioniert wird und sonst niemandem auffiele,
wenn sie beim Regenerieren kaputtginge.

**Zweifach eingebunden:** `icon=` in der Spec brennt das Symbol in die
`.exe` (das sieht Explorer), zusätzlich liegt dieselbe Datei über
`datas` im Bundle, weil `main.py` sie als Fenster-Icon setzt — nur so
trägt auch der Start aus der Quelle heraus nicht das Python-Symbol.
Dafür brauchte `config.py` einen zweiten Pfad: `PROJECT_ROOT` zeigt in
der gepackten Anwendung neben die `.exe` (dorthin legt der Nutzer seine
`.env`), Mitgeliefertes entpackt PyInstaller aber nach `sys._MEIPASS` —
dafür jetzt `BUNDLE_DIR`. Verifiziert wurde die fertige `.exe`, indem
die Nutzdaten aller sieben Stufen im Binary wiedergefunden wurden.

### 4.28 Hilfe-Fenster

Peter, 2026-08-03, im Anschluss an einen Spielertest: "Punkt 5 wäre eine
kleine Hilfe-Funktion". Auslöser war die Beobachtung, dass die
Oberfläche sich an mehreren Stellen nicht selbst erklärt — acht
unbeschriftete Farbkästchen als Typ-Filter, `#2 (0, 0)` in der
Positionsspalte, die Pfeile im Item-Verlauf, die in SSF-Ligen dauerhaft
leere Wertspalte (die wie ein Defekt aussieht, aber eine Grenze der
Datenquelle ist) und die beiden auseinanderlaufenden Zähler in
"Load All Tabs".

`ui/help_dialog.py`: Themenliste links, Text rechts, Inhalte als HTML in
einer Modul-Konstante `TOPICS` — an einer Stelle pflegbar, ohne
Widget-Code anzufassen. Die Legende der Typ-Filter zieht ihre Farben aus
`theme.RARITY_COLORS` statt aus eingetippten Werten, sonst liefe sie beim
nächsten Farbwechsel aus dem Ruder.

**Bewusst nicht modal** (`show()` statt `exec()`): Man soll nachschlagen
und das Erklärte gleichzeitig ausprobieren können. Das Fenster wird
einmal gebaut und wiederverwendet; die Referenz hängt am Hauptfenster,
ohne sie sammelte Python es sofort wieder ein.

**Texte auf Englisch**, wie die übrige Oberfläche und die README —
Kommentare und Projektdoku bleiben deutsch. Ein Test hält diese Grenze
(`test_the_help_is_written_in_english_like_the_rest_of_the_ui`), weil
sie sich beim Nachpflegen sonst leicht verwischt. Die weiteren Tests
prüfen nicht die Formulierung, sondern dass genau die Stellen abgedeckt
bleiben, an denen der Spielertest hängen geblieben ist.

**Dabei aufgefallen:** Der Settings-Dialog war sprachlich gemischt —
Reiter englisch, Fenstertitel und Fließtext deutsch. Seit 2026-08-05
ist er durchgehend englisch, ein eigener Test hält das
(`test_the_settings_dialog_is_written_in_english_like_the_rest_of_the_ui`).

**Die Hilfe altert mit der Oberfläche mit — dagegen Tests.** Am
2026-08-06 fiel bei Peters Rückfrage ("Muss die Hilfe aktualisiert
werden?") auf, dass sie den Fortschrittsdialog noch mit einem Zähler
namens "Section" beschrieb, den §4.32 gerade abgeschafft hatte. Eine
Hilfe, die Beschriftungen nennt, die es nicht mehr gibt, ist schlimmer
als gar keine: Sie schickt den Nutzer nach etwas suchen, das er nie
finden wird. Seither sichern drei Tests das ab — einer prüft, dass die
abgeschaffte Beschriftung NICHT mehr vorkommt, einer, dass die nach dem
Bau der Hilfe hinzugekommenen Anzeigen (Nur-Lese-Modus, "Pin",
"unchanged for", "No prices for this league") vorkommen, und einer hält
die Sprachgrenze. Sie prüfen bewusst Stichworte, nicht Formulierungen:
Die Hilfe soll umformuliert werden dürfen, ohne dass Tests brechen —
aber nicht stillschweigend hinter der Oberfläche zurückbleiben.

**Doku-Prüfung vor v0.31.0 (2026-12-19):** Trotzdem fehlte das
Baum-Fenster, eines der größten Features seit v0.22, ganz; ebenso das
Rechtsklick-Menü der Charakterliste (Paperdoll, Charakterbogen), der
Update-Hinweis und `crash.log`. Die Stichwort-Tests fangen nur, was
jemand als Stichwort eingetragen hat. Seither gibt es die Themen
"Characters" und "Passive tree" (Update-Hinweis unter "About",
`crash.log` unter "Your data"), und ein Test prüft die sichtbaren
Beschriftungen von Menü, Reitern und Knöpfen. Der Text zur
Mod-Sammlung stand bis dahin als Listenpunkt mitten in der Erklärung
des XP-Graphen im Thema "Levelling"; er ist jetzt ein eigenes Thema
"Mod collection", inhaltlich unverändert.

### 4.29 "Updated HH:MM:SS" + Verlauf ohne gecachte Vergleichsbasis

Zwei Beobachtungen Peters vom 2026-08-04, beide aus dem laufenden Spiel
heraus.

**"Im Single-Modus tat sich nichts."** Peter beobachtete sein Inventar
während des Spielens; die Tabelle blieb stehen, erst ein Klick ins
Fenster brachte sie auf Stand. Das Log widerlegte die naheliegende
Erklärung sofort: `GET /character/...` lief durchgehend alle ~13 s mit
`200 OK`. Auch der Anzeige-Pfad hat keine versteckte Abbruchbedingung —
`_show_character_items` setzt das Modell bedingungslos neu, sobald der
aktualisierte Charakter der ausgewählte ist. Damit blieben zwei
Möglichkeiten übrig, die sich von außen nicht unterscheiden ließen:
Ansicht wird nicht neu GESETZT oder nur nicht neu GEZEICHNET.

Statt zu raten wieder erst Sichtbarkeit (dieselbe Lehre wie FALLSTRICKE
#61): `_note_view_updated` schreibt bei jedem Neuaufbau der Tabelle die
Uhrzeit in die Statuszeile. Angehängt an `proxy.modelReset` — dasselbe
Signal wie die Summen, es feuert genau einmal pro `set_items()` und
damit aus JEDER Ansicht heraus, ohne dass ein Aufrufer daran denken
muss. Läuft die Zeit weiter, während die Tabelle unverändert aussieht,
ist es ein Zeichenproblem; steht sie still, ist es Logik. Unabhängig von
der Diagnose beantwortet sie dauerhaft die Frage "wie frisch ist das?".

**Uhr in der Toolbar.** Peter, direkt im Anschluss: "Füge doch oben
rechts außen in der ersten Zeile noch das aktuelle Datum und die Uhrzeit
ein, dann sieht man im gleichen Screenshot was Sache ist." Der Zweck ist
nicht, die Uhrzeit zu kennen — die steht in der Taskleiste —, sondern
dass ein Screenshot für sich allein auswertbar wird: Erst im Vergleich
mit dieser Uhr sagt das "Updated HH:MM:SS" der Statuszeile, ob die
Ansicht frisch ist oder seit zehn Minuten steht. Genau dieser Vergleich
ist bei der offenen Single-Modus-Frage der entscheidende. Datum bewusst
in fester, ISO-naher Schreibweise: Ein Tage später auftauchender
Screenshot soll eindeutig bleiben, und 04.08. gegen 08.04. wäre genau
die Mehrdeutigkeit, die man dabei nicht gebrauchen kann. Die Uhr hängt
am bereits laufenden Sekundentakt des Refresh-Countdowns — ein zweiter
Timer für dieselbe Frequenz wäre Verschwendung.

**Statuszeile aufgeräumt.** Peter, als die "unchanged for"-Ergänzung
zur Sprache kam: "Ich glaube für Punkt 2 geht uns langsam der Platz
aus." Zwei Maßnahmen, beide ohne Informationsverlust.

Erstens standen dort zwei Refresh-Angaben nebeneinander, die sich
teilweise dasselbe sagten: "Auto-refresh: 0 of 94 stash tabs updated |
Refresh mode: Single — next update in 1s". Daraus wurde eine Anzeige,
zusammengesetzt aus `_refresh_state_text()` (was der Hintergrund-Refresh
gerade tut) und `_sweep_counter_text()` (wie weit der Rundlauf ist):
"Single — next update in 1s · 0/94 tabs". Das halbiert den Platzbedarf.

Zweitens ist der GGG-Disclaimer aus der Statuszeile ins Hilfe-Fenster
gewandert, in ein eigenes Thema "About". Peters Begründung war eine
empirische: "Hab gerade in PoB nachgeschaut, da gibts gar keinen
Disclaimer" — Path of Building ist das bekannteste Werkzeug dieser
Community. Der Wortlaut bleibt unangetastet, weil er GGGs vorgegebene
Formulierung ist und kein selbstgewählter Text; er steht weiterhin auch
in der README. Zwei Tests sichern beides ab: dass er im About-Thema
steht UND dass er nicht mehr in der Statuszeile auftaucht — sonst wäre
die Platzersparnis beim nächsten Nachpflegen wieder dahin.

Nebenwirkung des Zusammenlegens: Die gemeinsame Anzeige liest jetzt auch
den Countdown des Auto-Refresh-Timers. Der wurde bisher NACH `_build_ui()`
angelegt, das aber schon den Cache-Baum rendert und dabei die Anzeige
aktualisiert — der Timer musste deshalb vor den UI-Aufbau wandern.

**Verlauf zeigte längst Vergangenes.** Peter: "in meiner History war
noch Kishara's Star drin. Ein Item, das ich schon lange nicht mehr
habe." Ursache ist eine Asymmetrie, die beim Bau nicht auffiel: Der
Verlauf (`_item_history`, reines `deque` im Speicher) überlebt keinen
Neustart — der Inventarstand der Charaktere (`character_items`) aber
schon. Der erste Abruf eines Charakters nach dem Start verglich deshalb
den frischen Stand gegen einen womöglich wochenalten und schrieb
sämtliche zwischenzeitlichen Änderungen mit `datetime.now()` ins
Protokoll. Für einen Verlauf, der zeigen soll, was gerade durchs
Inventar wandert, ist das schlicht falsch.

Behoben über `_session_fetched_chars`: Der erste Abruf eines Charakters
IN DIESER SITZUNG setzt nur die Vergleichsbasis und protokolliert
nichts — dieselbe Regel, die für den allerersten Abruf überhaupt schon
galt (`previous_items=None`), nur konsequent auf "aus der Datei geladen"
ausgeweitet. Beim Logout wird die Menge geleert, sonst gälte der Stand
des abgemeldeten Kontos als Basis für das nächste.

Nachtrag vom 2026-08-05: Derselbe Vergleich speist eine zweite Anzeige,
die Türkis-/Grau-Hervorhebung (§4.20) — und die war zunächst nicht
mitgefixt. Beim ersten Abruf nach dem Programmstart leuchtete deshalb
weiter auf, was sich seit Tagen geändert hatte, und verschwundene Items
hingen als graue Zeilen darunter. Die Ursache war dieselbe, nur eine
Ebene weiter vorn: `_show_character_items` ruft `_diff_character_items`
selbst auf und lief an der Sperre vorbei. Konsequenz für den Aufbau: Ob
die Vergleichsbasis taugt, entscheidet jetzt `_on_character_items` EINMAL
(`stale_baseline`) und reicht die Auskunft an beide Verwerter weiter,
statt dass jeder für sich in der Menge nachsieht. Der Vergleich ist
entweder gültig oder nicht; wohin sein Ergebnis fließt, ändert daran
nichts. Die vorige Bauweise hätte sonst auch beim dritten Verwerter
wieder versagt — und sie war reihenfolgeabhängig: Wer zuerst nachsah,
trug den Namen ein und nahm dem Zweiten die Antwort weg.

### 4.30 Eigenschaften mit Platzhaltern im Namen

Peter, 2026-08-04, per Screenshot einer Divine Life Flask: Im
Detail-Panel stand "Consumes {0} of {1} Charges on use: 15".

GGGs `properties`-Array trägt seine Werte nicht immer hinten an, sondern
oft als Platzhalter MITTEN im Namen. An echten Daten aus dem Cache
belegt: `{"name": "Consumes {0} of {1} Charges on use", "values":
[["35", 0], ["65", 0]]}`. Der bisherige `display_value` griff nur
`values[0][0]` ab und hängte es hinten an — die Platzhalter blieben
stehen, der zweite Wert verschwand spurlos.

Neu ist `ItemProperty.display_text`, das die fertige Zeile liefert und
drei Fälle abdeckt, alle aus echten Daten belegt: Platzhalter im Namen
werden der Reihe nach durch `values[i][0]` ersetzt; ein Name ohne
Platzhalter behält die Form "Name: Wert" ("Quality: +20%"); eine
Eigenschaft ganz ohne Wert bleibt nackt stehen (die Waffenklasse als
wertlose erste Eigenschaft, "Sceptre" statt "Sceptre: ").

Bewusst an der Wurzel im Datenmodell behoben statt in der Anzeige: Die
Formatierung war an VIER Stellen dupliziert — Detail-Panel, vergrößerte
Ansicht, CSV-Export und der Suchindex der Tabelle. Letzterer ist der
unauffälligste, aber nicht der unwichtigste Fall: Wer nach dem sucht,
was er auf dem Bildschirm liest, hätte einen Treffer sonst verfehlt.

Wenn weniger Werte als Platzhalter geliefert werden, bleibt der
überzählige Platzhalter stehen, statt eine Ausnahme auszulösen — ein
sichtbarer Schönheitsfehler ist besser als ein leeres Detail-Panel.

### 4.31 "unchanged for X": abgeholt ist nicht neu

Der Zeitstempel aus §4.29 beantwortet, wann die Tabelle zuletzt neu
aufgebaut wurde — nicht, ob dabei etwas Neues ankam. Genau diese Lücke
war bei Peters Single-Modus-Frage der offene Rest: Die Anzeige lief
sichtbar mit, die Zahlen blieben trotzdem stehen. Aufgelöst hat das erst
ein Screenshot-Vergleich von Hand (Portal Scroll 26 → 29 im Spiel, in
PoE-VIEW2 eine Minute lang 26): GGG veröffentlicht neue Fach-Inhalte
oft erst nach einem Zonenwechsel (FALLSTRICKE #58). Das Werkzeug
arbeitete korrekt, die Quelle lieferte Altes.

Der Zusatz macht diese Unterscheidung ablesbar, ohne dass jemand
Screenshots vergleichen muss. Drei Fälle, sauber getrennt:

| Anzeige | Bedeutung |
|---|---|
| Zeitstempel steht still | Wir holen nichts mehr (Pause, Rate-Limit, Token) |
| Zeitstempel läuft, "unchanged for 12m" | Wir holen, GGG liefert denselben Stand |
| Zeitstempel läuft, kein Zusatz | Alles in Ordnung |

Zwei Entwurfsentscheidungen tragen das:

**Verglichen wird, was der Spieler sieht.** `ItemTableModel.
content_signature()` bildet die Kennzahl aus den vorgerechneten
Anzeigewerten (`_rows`) und den Tab-Namen, nicht aus den Item-Objekten.
Ein API-Feld, das in keiner Spalte auftaucht, soll die Anzeige nicht als
"geändert" gelten lassen — sonst widerspräche die Statuszeile dem
Bildschirm. Die Werte liegen aus `set_items()` ohnehin fertig vor, der
Vergleich kostet also nichts obendrauf, auch bei liga-weiten Aggregaten
mit zehntausenden Zeilen.

**Gemessen wird bis zum letzten Neuaufbau, nicht bis jetzt.** Ohne
Neuaufbau haben wir nicht nachgesehen, und "unchanged" würde eine
Prüfung behaupten, die nicht stattgefunden hat. Dadurch friert im
Pause-Modus die ganze Anzeige gemeinsam ein, statt dass der Zusatz
munter weiterzählt, während der Zeitstempel steht. Unterhalb einer
Minute bleibt er ganz weg: Im Single-Modus liegen ~13 s zwischen zwei
Abrufen, und dass sich dazwischen nichts geändert hat, ist der
Normalfall und keine Meldung wert. Der Zusatz soll auffallen, wenn er
auftaucht.

**Und Pausen zwischen zwei Neuaufbauten zählen ebenfalls nicht mit**
(Nachtrag 2026-08-05, FALLSTRICKE #64). Der Absatz oben war einen Tag
lang nur die halbe Konsequenz: Er deckt den Fall ab, dass der letzte
Neuaufbau lange her ist — aber zwischen ZWEI Neuaufbauten kann ebenfalls
eine Pause liegen, und die wurde beim nächsten in voller Länge als
geprüfte Zeit verbucht. Real gemessen: Von einer 9-Minuten-Anzeige waren
fünf Minuten eine Rate-Limit-Pause. `_tick_unchanged_accounting` schreibt
am ohnehin laufenden Sekundentakt mit, wie lange nicht abgefragt wurde,
und `_unchanged_duration_text` zieht das ab.

Entscheidend ist dabei nicht der Zähler, sondern die gemeinsame Quelle:
`_refresh_idle_reason()` beantwortet "fragt der Hintergrund-Refresh
gerade gar nicht ab?" für BEIDE Verwerter — die Statuszeilen-
Beschriftung (`_refresh_state_text`) und die Buchführung. Vorher steckte
die Bedingung nur in der Beschriftung, und genau ihr Auseinanderlaufen
war der Fehler: Das eine Segment der Statuszeile meldete "waiting for
rate-limit headroom", das andere zählte dieselbe Pause als Prüfung mit.
Dieselbe Bauform wie beim `stale_baseline` in §4.29 — eine Frage, eine
Antwort, zwei Verwerter.

---

### 4.32 "Load All Tabs": der Dialog erklärt seine eigenen Zahlen

Letzter offener Punkt aus dem Spielertest (Peter, 2026-08-03, anhand
eines Screenshots: "Loaded: (Remove-only) / Section 42 of 1456 · tab 1 of
362 / about 4 h 12 min remaining" — "Ich denke, dass die meisten User mit
den Zahlen nicht klar kommen"). Die Zahlen selbst waren nie falsch
(FALLSTRICKE #37/#42), sie erklärten sich nur nicht.

Vier Eingriffe, alle rein an der Vermittlung:

**Der Fach-Zähler steht vorn.** "tab 3 of 362 — 42 of 1456 requests"
statt umgekehrt: Ein Spieler kennt Truhenfächer, Abrufe sind die
technische Größe dahinter. Der Balken hängt weiterhin an den Abrufen —
das ist die tatsächlich anfallende Arbeit, und ein Balken über
Truhenplätze stünde bei einem großen Map-Stash über eine Stunde still.

**"Section" ist verschwunden.** Das Wort hat in PoEs Truhen-Oberfläche
keine Entsprechung und tauchte für den Nutzer aus dem Nichts auf. Jetzt
heißt es schlicht "requests".

**Die Aufschlüsselung als kleine Tabelle mit Summe**
(`_bulk_breakdown` / `_bulk_breakdown_html`, Peters Vorschlag am
2026-08-06: "noch eine Zeile für die Erklärung der Berechnung … oder als
mini Tabelle und anschließend als Summe"):

```
      289  plain tabs
     1017  sections in one map tab
      145  sections in one unique tab
        5  sections in one unique tab
     ----
     1456  requests in total
```

Damit löst sich der scheinbare Widerspruch der beiden Zähler in eine
Rechnung auf, die man nachvollziehen kann. Zahlen rechtsbündig, damit
die Summe unter ihren Summanden steht — als Fließtext ließe sich das
nicht auf einen Blick prüfen. Umgesetzt als Rich Text im Dialog-Label
(eigenes `QLabel` mit ausdrücklichem `RichText`-Format, statt sich auf
Qts Auto-Erkennung zu verlassen); eine Monospace-Schrift für den ganzen
Dialog hätte auch "Loading: …" und die Restzeit nach Konsole aussehen
lassen. Berechnet wird die Aufschlüsselung EINMAL beim Öffnen: Die
Zusammensetzung steht mit `to_fetch` fest, `total_requests` wächst
während des Laufs nicht. Ohne Spezial-Fach entfällt die Tabelle ganz —
dann sind beide Zähler gleich und es gibt nichts zu erklären. Mehr als
sechs Zeilen werden zusammengefasst, damit die Erklärung nicht länger
wird als der Dialog. Die Sammelzeile nennt dabei die Art mit, sofern es
nur eine gibt ("192 sections in 12 further unique tabs"): Die erste
Fassung sagte neutral "special tabs" und ließ damit genau die Frage
offen, die Peter nach dem ersten echten Lauf stellen musste — es waren
zwölf Unique-Fächer, und das hätte dastehen können. Bei gemischten Arten
bleibt das neutrale Wort, weil dann nichts Genaueres stimmt.

**Remove-only-Fächer lädt "Load All Tabs" bewusst mit.** In Peters
SSF-Liga stecken 572 der 1110 Sektionen in Fächern, die nur noch
schrumpfen können — über die Hälfte der Ladezeit. Ein Überspringen wurde
erwogen und verworfen (Peter, 2026-08-06): "Den Button drückt man eh nur
wenn man mal alles haben will, der Rest geht dann über die verschiedenen
Modi." Der Hintergrund-Refresh behandelt sie ohnehin nachrangig (§4.8);
der Komplett-Lauf soll komplett sein.

**Die Restzeit nennt ihren Grund.** "about 4 h 12 min remaining (GGG rate
limit)" — ohne den Zusatz liest sich die Zahl wie ein Defekt, obwohl sie
allein an GGGs Kontingent hängt und einmalig anfällt.

Nicht angefasst: die Zahlen selbst und der Bezugspunkt des Balkens. Beide
waren korrekt und sind es geblieben.

### 4.33 Ausrüstung "als frisch erkannt" nach einem Zonenwechsel: mitzählende Gem-Erfahrung

Peter, 2026-08-10 (ToDo.md): "Beim Refresh der Itemliste nach dem
Zonenwechsel aus einer Map ins Hideout werden auch die angelegten Items
als frisch erkannt." Betrifft die Türkis-Hervorhebung aus §4.20 — sie
soll geänderte/neue Items zeigen, meldete nach Peters Beobachtung aber
auch bereits getragene Ausrüstung, mit der nichts geschehen war.

**Erste Vermutung (GGG vergibt Ausrüstung bei Zonenwechseln neue
Item-IDs) widerlegt, bevor irgendetwas geändert wurde.** Gegen Peters
echte Logs geprüft: `_log_publish_interval` (§_PublishWatch, 2026-08-05)
protokolliert für jede Inventaränderung Zu-/Abgänge in einer Zeile. Eine
ID-Neuvergabe müsste dort als GLEICHZEITIGER Zu- UND Abgang derselben
Größenordnung direkt nach einem Zonenwechsel auftauchen. Das Muster kam
in den Logs nicht vor — was dort steht (`+N/-0` während einer Map, ein
späterer `+0/-N`-Sprung auf die Grundausstattung), erklärt sich
vollständig durch normales Loot-Sammeln und den Truhen-Abwurf im
Hideout. Die reine Zähl-Statistik konnte aber nicht zeigen, ob
stattdessen ein FELD eines bereits getragenen Items zwischen zwei
Abrufen kippt — dafür fehlte das Feld selbst.

**Deshalb zunächst instrumentiert statt geraten gefixt** — dieselbe
Reihenfolge wie bei der Zonenwechsel-Frage in §_PublishWatch: erst
Sichtbarkeit schaffen, dann urteilen. `MainWindow._log_character_item_
diff()` protokolliert seither eine INFO-Zeile, wenn ein Item (anfangs nur
auf einem Ausrüstungs-Slot, `paperdoll.EQUIPPED_SLOTS` — dieselbe
Liste, die auch die Puppe aus §4.16 befüllt) innerhalb von
`_ZONE_EQUIP_DIFF_LOG_WINDOW_S = 5s` nach dem letzten Zonenwechsel als
neu oder geändert auffällt, im zweiten Fall mit den tatsächlich
abweichenden Feldnamen (`_differing_fields`), nie mit den Werten.

**Noch am selben Tag geliefert: 8 von 8 sockelbaren Ausrüstungsteilen,
alle im selben Feld.** Peters nächster Spielabend zeigte beim Zonenwechsel
"The Sarn Encampment" acht INFO-Zeilen binnen 2 Millisekunden, jede mit
demselben Befund: `abweichende Felder: socketedItems`. Betroffen waren
ausschließlich die Slots, die überhaupt Sockel haben können (Weapon,
Weapon2, Offhand, Offhand2, Gloves, Boots, Helm, BodyArmour) —
Amulett, Ringe, Gürtel und Flaschen (nicht sockelbar) blieben unauffällig.
Acht verschiedene Sockel-Gems hätten nicht im selben Sekundenbruchteil
zufällig gleichzeitig eine echte inhaltliche Änderung erfahren; das
Muster zeigt stattdessen etwas Strukturelles.

**Erste Erklärung (instabile Listen-Reihenfolge) war naheliegend — und
falsch.** Dass zwei identische Gems in vertauschter Reihenfolge über
Pydantics Listenvergleich (`Item.__eq__`, feldweise über alle Attribute
inkl. `extra="allow"`) als "verschieden" gelten, ließ sich zwar in einem
Minimaltest zeigen; dass GGG tatsächlich umsortiert, aber nicht. Der
erste Versuch normalisierte deshalb nur die Reihenfolge — und Peter
meldete beim nächsten Spielabend: "Meine angelegten Gegenstände werden
immer noch markiert."

**Nachgemessen statt nachgebessert.** Die inzwischen laufende
Gem-XP-Mitschrift (§4.35) hatte 47 aufeinanderfolgende Messpunkte aus
Peters echter Spielrunde aufgezeichnet, samt der Reihenfolge, in der die
Gems je Slot ankamen. Auswertung: **null** reine
Reihenfolge-Änderungen über alle 47 Punkte — die Vermutung war
widerlegt. Dieselben Daten zeigten dafür die echte Ursache: Zwischen
zwei nur zwölf Sekunden auseinanderliegenden Abrufen hatten **25 von 29
Sockel-Gems neue Erfahrungswerte**. Die Erfahrung zählt beim Spielen
schlicht permanent hoch, steckt in `socketedItems` — und macht damit
jedes sockelbare Ausrüstungsteil bei praktisch jedem Refresh zu einem
"geänderten" Item. Genau acht Slots, genau die sockelbaren, genau das
beobachtete Muster.

**Fix:** `_stable_item_dump(item)` (Modulebene, `main_window.py`) ersetzt
in `_diff_character_items` den rohen Pydantic-Vergleich. Sie ruft
`item.model_dump()` und entfernt darin über `_gem_without_experience()`
aus jedem Sockel-Gem die Einträge aus
`_VOLATILE_GEM_PROPERTIES = ("Experience",)`; zusätzlich sortiert sie
`_VOLATILE_LIST_ORDER_FIELDS = ("socketedItems",)` nach der `id` jedes
Eintrags. Die Sortierung bleibt als kostenlose Vorsichtsmaßnahme
bestehen, ist aber ausdrücklich als **unbelegt** gekennzeichnet, damit
sie niemand später als gemessene Tatsache weiterträgt.

Beides kann eine ECHTE Änderung nicht verstecken: Die Gem-STUFE bleibt
im Vergleich (ein Gem, das aufsteigt, soll sichtbar sein — nur sein
Erfahrungsbalken fliegt raus), ein ausgetauschtes Gem unterscheidet sich
weiter in seiner `id`. `_gem_without_experience()` gibt bewusst eine neue
Dict-Ebene zurück, statt zu filtern und zurückzuschreiben: `model_dump()`
reicht die über `extra="allow"` mitgeführten Rohfelder unkopiert durch,
eine Änderung an Ort und Stelle verstümmelte also den
zwischengespeicherten Item-Zustand — und damit ausgerechnet die
Grundlage der Mitschrift aus §4.35.

`_differing_fields` (die Diagnose-Zeile von oben) nutzt dieselbe
Normalisierung, sonst würde sie nach dem Fix weiterhin "geändert"
behaupten, obwohl der eigentliche Vergleich das längst nicht mehr so
sieht.

**Zwischenschritt, der sich als Fehlspur erwies — und trotzdem bleibt.**
Auf Peters Screenshot schien die ganze Tabelle türkis, auch Ringe und
Flaschen, also Slots ohne Sockel, für die die Gem-Erfahrung als Erklärung
ausscheidet. Ein feldweiser Vergleich seines echten Caches über zwanzig
Minuten Spielzeit fand an genau diesen Items **kein einziges**
abweichendes Feld — ein Widerspruch, der sich auflöste, als Peter selbst
klarstellte: "Schau dir den Screenshot nochmal genau an, die Ringe und Co.
leuchten gar nicht." Betroffen war nur die Ausrüstung, der Fix greift also
vollständig.

Die daraufhin gebaute Erweiterung der Diagnose bleibt trotzdem bestehen:
Sie deckt jetzt ALLE Slots ab statt nur `EQUIPPED_SLOTS` (die Zeile
benennt die Ausrüstung weiterhin als solche) und schreibt bei jedem
Refresh eine Zusammenfassung "Hervorhebung *Charakter*: N von M
angezeigten Zeilen (X neu, Y geändert, davon Z mit Gem-Aufstieg)". Die
alte Beschränkung war eine
Wette darauf, WO der Fehler steckt; liegt sie daneben, kostet das einen
ganzen Spielabend Wartezeit. Und die Zusammenfassung hätte den
Widerspruch oben in einer Zeile aufgelöst, statt ihn über einen
Cache-Vergleich und eine Rückfrage zu klären: Weicht ihr N von dem ab,
was auf dem Bildschirm zu sehen ist, liegt der Fehler in der Darstellung
statt im Vergleich.

**Dritte Meldung, 2026-08-11 — diesmal war die Anzeige im Recht.** Peter:
"komischerweise wurde auch Weapon und Offhand markiert, aber als einzige
der angelegten Items." Genau dafür war die Diagnose gebaut, und sie hat
den Fall in einem Durchgang geklärt: Die Zusammenfassungszeile
(22:59:13, 7 von 23 Zeilen) und die Gem-Mitschrift zeigen für dieselbe
Sekunde `Increased Area of Effect Support 3 → 5` in `Weapon2` und
`Minion Life Support 5 → 8` in `Offhand`. Beide Gems hatte Peter zwölf
Minuten vorher frisch eingesockelt (davor steckten dort Armageddon Brand
und Elemental Army Support); auf niedriger Stufe steigen sie im
Minutentakt auf. Der Abgleich JEDER Ausrüstungs-Markierung des Abends
gegen die Mitschrift ließ keinen unerklärten Fall übrig — alle gingen
auf einen Stufenaufstieg oder einen Sockelwechsel zurück, also auf
genau die Änderungen, die die Hervorhebung zeigen SOLL. Nebenbefund
derselben Auswertung, in `docs/api-notes/poe-verhalten.md` festgehalten:
Die `requirements` eines Items sind das Maximum über das Item und seine
Gems (Gem-Anteile tragen `"suffix": "(gem)"`), weshalb ein
Gem-Aufstieg zusätzlich das Feld `requirements` kippen lässt.

**Zwei Folgeentscheidungen, beide von Peter am selben Abend.**

*Flaschen-Ladungen fallen aus dem Vergleich.* Sie stehen in
`properties` als `Currently has {0} Charges` und schwanken beim Spielen
dauernd — dieselbe Sorte Rauschen wie die Gem-Erfahrung, an einem Abend
viermal grundlos aufgeleuchtet. Peter: "Flaschen-Ladungen spielen
generell keine Rolle, da sich die maximale Anzahl nicht ändert und beim
Spielen die aktuellen Ladungen ständig schwanken." Umgesetzt als
`_VOLATILE_ITEM_PROPERTIES` in `_stable_item_dump` — bewusst nur diese
eine Eigenschaft und nicht `properties` als Ganzes, denn dort steht auch
die Stapelgröße von Währung, und die ist eine echte Änderung.

*Ein Gem-Aufstieg wird grün statt türkis.* Peter: "die Markierungsfarbe
für gelevelte Gems auf Grün ändern, dann erkennt man sofort dass ein Gem
eine Stufe aufgestiegen ist." `MainWindow._gem_leveled_ids()` vergleicht
je Item die Stufe jedes Sockel-Gems mit dem vorigen Stand und reicht die
betroffenen `item.id` als `leveled_ids` ans Tabellenmodell weiter, das
dort `ROW_GEM_LEVELED_COLOR` statt `ROW_CHANGED_COLOR` mischt. Nur Gems,
die in BEIDEN Ständen stecken, zählen: Ein frisch eingesockeltes Gem
bringt seine Stufe mit, ohne aufgestiegen zu sein — das ist ein
Sockelwechsel und bleibt türkis.

Die Berechnung sitzt bewusst NEBEN `_diff_character_items` statt darin:
Sie ist eine zusätzliche Aussage ÜBER eine bereits erkannte Änderung,
keine weitere Art von Änderung. `leveled_ids` ist deshalb immer eine
Teilmenge von `changed_ids`, und im Model gewinnt die speziellere
Aussage.

Peters Alternativvorschlag — die Zeile in der Farbe des aufgestiegenen
Gems (Rot/Grün/Blau) — wurde verworfen, mit Begründung im Theme
hinterlegt: In einem Item können mehrere Gems verschiedener Farben
gleichzeitig aufsteigen (am 2026-08-11 im Schild ein blaues und ein
rotes), dann gäbe es keine richtige Antwort; außerdem kollidierten Blau
und Rot mit der Rarity-Färbung und dem Korruptionsrot des Markups. Grün
ist dasselbe `DASH_OK` wie überall sonst in der Anwendung.

Die Zusammenfassungszeile nennt seither beide Farben ("*N* neu, *M*
geändert, davon *K* mit Gem-Aufstieg") — sonst ließe sich der Bildschirm
nicht mehr gegen sie prüfen, und genau dafür ist sie da.

Getestet: `tests/test_main_window_helpers.py` — mitzählende Gem-Erfahrung
zählt nicht als Änderung, Gegenprobe Stufenaufstieg zählt weiterhin, die
Normalisierung lässt den zwischengespeicherten Item-Zustand unberührt,
Mechanismus und Zeitfenster der Diagnose-Zeile, Rucksack-Items werden
mitgeloggt aber nicht als Ausrüstung benannt, Zusammenfassung mit
Gegenprobe (ohne Hervorhebung keine Zeile).

---

### 4.34 Charakter-XP/h (erster Schritt einer größeren Idee)

Peter, 2026-08-10, direkt aus der §4.33-Diagnose entstanden: Beim
Aufräumen von `socketedItems` fiel auf, dass jedes Sockel-Gem sein
eigenes `additionalProperties`-"Experience"-Feld mitbringt
(`{"name": "Experience", "values": [["66921722/212046017", 0]],
"progress": 0.32}`, real geprüft an Peters Cache) — und dass GGGs
`/character/{name}`-Antwort denselben Gedanken auch eine Ebene höher
trägt: `level`/`experience` DES CHARAKTERS liegen direkt neben den
Item-Listen (`equipment`/`inventory`/`jewels`/`rucksack`), wurden von
`PoeApiClient.get_character_items()` aber bislang komplett verworfen.
Peters Idee daraufhin: ein kleiner Graph für Gem-XP/h und Charakter-
XP/h, dazu eine Benachrichtigung bei Stufe 20 und eine Anzeige, ob ein
Gem gerade pausiert ist (EP-Zuwachs lässt sich in PoE gezielt
abschalten).

**Peters Ausgangsannahme war richtig — die Zwischenkorrektur hier war
falsch.** Peters Vermutung: "die Gems bekommen ja eh alle die gleiche
XP, einer reicht als Stellvertreter". Aus einem einzelnen Snapshot
seines Charakters schien das widerlegt: Mehrere Gems teilten sich exakt
denselben XP-STAND, andere lagen weit zurück, einige standen auf Stufe
1 — woraus hier zunächst geschlossen wurde, ein Gem bekomme XP nur für
das, was der Skill selbst bewirkt.

Die Messung über eine volle Spielstunde (§4.35, 231 Messpunkte) zeigt
das Gegenteil: **Jedes gesockelte Gem bekam in jedem einzelnen Schritt
exakt denselben Zuwachs** — über acht XP-Sprünge hinweg zusammen
12.187.472 XP, bei allen 25 aktiven Gems auf die Einheit gleich. Der
unterschiedliche STAND kommt allein aus der Vorgeschichte (wann ein Gem
gesockelt wurde, wie oft es zwischendurch draußen war), nicht aus einer
unterschiedlichen Zuteilung. Genau das ließ sich aus einem einzelnen
Snapshot nicht sehen: Er zeigt Bestände, die Frage war aber eine nach
Zuwächsen.

Die beiden Abweichungen im Datensatz bestätigen die Regel, statt sie zu
brechen:

- `Summon Skitterbots` fehlt zwischen 21:04 und 21:14 komplett aus den
  Daten (Peter hatte es kurz ausgesockelt) und verpasste dadurch genau
  den einen Sprung von 1.066.352 XP, der in dieser Zeit lag — sein
  Rückstand am Ende beträgt exakt diesen Betrag.
- `Ice Nova` wurde um 21:04 frisch gesockelt und bekam beim nächsten
  Sprung nicht die vollen 1.066.352, sondern 147.967 — genau so viel,
  wie bis zu seiner Obergrenze noch hineinpasste.

Für die Anzeige heißt das: Ein einzelnes Gem TAUGT als Stellvertreter,
solange es durchgehend gesockelt und nicht am Anschlag ist.

**Umgesetzt, ausdrücklich nur der erste, kleinste Schritt: Charakter-
XP/h als Zahl, kein Graph, keine Gems.** Drei Gründe für diese
Reihenfolge: (1) Charakter-`experience` ist ein einzelner Wert ohne
Peters Fehleinschätzung, die erst noch aufgeklärt werden musste. (2)
Ein Graph braucht eine Zeitreihe — die gibt es noch nicht, nur den
jeweils letzten Stand (wie beim Cache generell). (3) Eine Zahl lässt
sich in einem Zug bauen UND testen, ein neues Diagramm-Widget wäre ein
eigener Entwurfsschritt.

**Kein zusätzlicher Request.** `PoeApiClient.get_character_items()`
liefert jetzt `tuple[level, experience, items]` statt nur `items` —
dieselbe Antwort, nur nicht mehr teilweise verworfen. Der Worker emittiert
dafür ein neues, EIGENES Signal `character_snapshot_loaded(name, level,
experience)` neben dem unveränderten `character_items_loaded` — bewusst
nicht das bestehende Signal erweitert, damit dessen etablierte
Verwerter (u. a. `_on_character_items`, in Dutzenden Tests direkt
aufgerufen) unangetastet bleiben.

**`_XpWatch` (Dataclass) hält pro Charakter EINEN Session-Durchschnitt**
— bewusst keine gleitende Rate der letzten Minuten, das wäre die
naheliegende Verfeinerung, sobald der eigentliche Graph gebaut wird
(dafür reicht ein Wert pro Charakter nicht mehr, dann braucht es eine
echte Zeitreihe).

**Gemessen wird von Veröffentlichung zu Veröffentlichung, nicht bis
"jetzt".** Peter, 2026-08-10: "Wir müssen die XP-Berechnung pausieren,
sobald sie sich nicht mehr ändert." Die erste Fassung teilte den Zuwachs
durch die verstrichene Uhrzeit seit dem ersten Abruf — steht der
Charakter still, wächst dabei nur der Nenner und die Anzeige sinkt,
obwohl gar nichts passiert ist.

**Zweiter Anlauf nötig: nur das letzte Intervall, und darin nur die
aktive Zeit.** Peter, 2026-08-11: "Ingame wird mir meine momentane XP/h
bei 182.3M angezeigt, im Tool bei 14.1M." Die Fassung von gestern
verhinderte zwar, dass Zeit NACH der letzten Veröffentlichung
verwässert — nicht aber die Pausen DAZWISCHEN. An seiner Sitzung
nachgerechnet: vier Veröffentlichungen in 114 Minuten, darunter eine
Lücke von 87 Minuten ohne Spiel. Über die ganze Spanne 2,3 Mio./h, über
das letzte Intervall 23,8 Mio./h — Faktor 10,4, genau die Größenordnung
seiner Abweichung.

Der Rest steckte im Nenner, und dafür brauchte es zwei Anläufe.

**Erster Anlauf, falsch:** die Uhr beim ersten Zonenwechsel NACH einer
Veröffentlichung starten — unter der Annahme, der Charakter stehe beim
Veröffentlichen immer in der Zone, in die er gerade zurückgekehrt ist.
Peter entlarvte das binnen einer Runde ("Hatte gerade 1.53B XP/h"). Sein
Protokoll zeigt, warum:

| Zeit | Ereignis |
|---|---|
| 22:07:37 | Zonenwechsel → Trial of Lingering Pain |
| 22:07:40 | Veröffentlichung +9.677.329 |
| 22:10:01 | Zonenwechsel → Plaza |
| 22:10:04 | Veröffentlichung +2.192.450 |

Die Veröffentlichung um 22:07:40 kam, als er längst in der nächsten Zone
war. Der "erste Zonenwechsel danach" war deshalb nicht der Aufbruch,
sondern schon wieder der Ausgang — drei Sekunden vor der nächsten
Veröffentlichung. 2.192.450 XP auf 3 Sekunden ergeben 2,99 Mrd. XP/h.

**Richtig ist die Verweildauer in der zuletzt verlassenen Zone**
(`_zone_dwell_seconds`, gespeist aus dem ZoneWatcher, der ohnehin läuft):
Eine Veröffentlichung folgt 1–3 Sekunden auf einen Zonenwechsel und
trägt die Erfahrung, die in der gerade verlassenen Zone verdient wurde.
Der Nenner ist damit der Abstand der letzten beiden Zonenwechsel — für
die 22:10:04-Zeile die 144 Sekunden im Trial statt drei, also 54,8
Mio./h.

Auch das kommt ohne eine Liste von Städten und Hideouts aus, aber aus
einem anderen Grund als zunächst gedacht: **Eine Zone, in der nichts
verdient wurde, erzeugt beim Verlassen gar keine Veröffentlichung** — die
Erfahrung hat sich ja nicht geändert. Jede Veröffentlichung gehört damit
von selbst zu einer Zone, in der etwas passiert ist. Ist die
Zonen-Beobachtung aus (Standard) oder folgt eine Veröffentlichung
ausnahmsweise nicht auf einen Zonenwechsel (Händler, §4.36 — dort liegen
17 bis 57 Sekunden dazwischen, `_XP_ZONE_TRIGGER_WINDOW_S` fängt das ab),
fällt die Rechnung auf das volle Intervall zurück.

**Nie länger als seit der vorigen Veröffentlichung** (`_interval_seconds`,
ergänzt 2026-08-13 aus Peters Live-Daten). Sein Log jenes Abends:

```
18:29:07  Zone betreten (Burial Chambers)
18:36:53  +14.550.145 in 485s (volles Intervall)   <- MITTEN in der Map
18:38:52  +6.167.471 in 582s in der verlassenen Zone -> 38,1 Mio./h
```

GGG veröffentlicht meist beim Zonenwechsel, aber rund 5 % kommen als
Nachzügler mittendrin (`poe-verhalten.md` §1). Passiert das, sind bei der
nächsten Veröffentlichung große Teile der Verweildauer längst
abgerechnet — hier 466 der 582 Sekunden. Die übrigen 6,17 Mio. wurden in
119 Sekunden verdient: **186,6 Mio./h, nicht 38,1**.

Dieselbe Erfahrung lässt sich nicht zweimal verdienen. Ein Abschnitt
beginnt deshalb beim SPÄTEREN von Zonenbetreten und voriger
Veröffentlichung. Im Normalfall liegt die Veröffentlichung vor dem
Betreten (sie fiel beim Verlassen der vorigen Zone an), dann ändert die
Grenze nichts — alle bisherigen Messungen bleiben unverändert.

Ebenso wichtig ist die Nebenwirkung im Graphen (§4.40): Ohne diese
Grenze überlappen sich zwei Balken zeitlich und beanspruchen dieselben
Minuten doppelt.

Gegen Peters echte Runde gerechnet, alte gegen neue Regel:

| Veröffentlichung | Zuwachs | erster Anlauf | Verweildauer | Zone |
|---|---|---|---|---|
| 22:02:48 | 9.136.411 | 147,7 Mio./h | 149,5 Mio./h | Mineral Pools (220 s) |
| 22:07:40 | 9.677.329 | 160,8 Mio./h | 162,8 Mio./h | Plaza (214 s) |
| 22:10:04 | 2.192.450 | **2.988,6 Mio./h** | 54,8 Mio./h | Trial of Lingering Pain (144 s) |
| 22:11:36 | 1.025.082 | **1.528,1 Mio./h** | 40,1 Mio./h | Plaza (92 s) |
| 22:15:04 | 2.668.286 | 103,7 Mio./h | 106,9 Mio./h | Dark Forest (90 s) |

Die niedrigen Werte in der Mitte sind kein Rest des Fehlers, sondern das
Ergebnis: Ein Trial und ein kurzer Plaza-Lauf bringen tatsächlich weniger
als eine volle Map. Peters Anzeige im Spiel stand in derselben Runde bei
182,3 Mio./h — dieselbe Größenordnung wie die 147 bis 163 der
Map-Zeilen.

**Schneller geht es nicht.** In Peters Protokoll fiel JEDE
Veröffentlichung mit der Rückkehr ins Hideout zusammen; die Erfahrung
einer Map erscheint erst, wenn er sie verlässt. Peters Wunsch "XP/h erst
am Ende der Map ist sehr unschön" beschreibt damit GGGs Verhalten, nicht
unseres — außerhalb des Spiels existiert die Zahl vorher nirgends, und
im Spiel läse man sie nur über einen Speicherzugriff aus, der ein
Bann-Risiko wäre. Was bleibt, ist die Rate ehrlich zu datieren: Die
Statuszeile hängt ab einer Minute " (7m ago)" an, sonst sähe eine alte
Zahl aus wie eine frische.

**Jede Veröffentlichung steht jetzt im Log.** Über die Charakter-XP gab
es bis dahin keine einzige Zeile — als Peters Anzeige um Faktor 13
danebenlag, musste die Ursache über die Gem-Mitschrift ERSCHLOSSEN
werden, weil die eigentlichen Zahlen nirgends standen. Das ist der
Fehler, den man genau einmal macht (`_log_xp_publication`, ein paar
Zeilen pro Spielstunde).

Die Messung aus §4.35 zeigt, warum eine Pausenerkennung über eine
Schwelle ("seit N Sekunden keine Änderung") der falsche Weg gewesen
wäre: GGG veröffentlicht die Erfahrung in Schüben, in einer Spielstunde
nur achtmal, mit Abständen von anderthalb bis **siebzehn** Minuten. Jede
Schwelle unter zwanzig Minuten hätte mitten im Spielen pausiert, jede
darüber die echte Pause zu spät bemerkt.

Deshalb ohne Schwelle: Der Zeitzähler läuft nur von Veröffentlichung zu
Veröffentlichung. Hört die Erfahrung auf zu kommen, hört auch die
gemessene Spanne auf zu wachsen — die Anzeige friert von selbst ein,
ohne dass irgendwo "pausiert" entschieden werden müsste. Nebeneffekt,
der die Zahl zusätzlich ehrlicher macht: Die erste beobachtete
Veröffentlichung enthält Erfahrung, die teils VOR dem Sitzungsstart
verdient wurde; als Startpunkt statt als Zuwachs verwendet, fällt sie
sauber heraus. Ein Rückgang zählt wie jede andere Änderung — ab Akt 5
kostet der Tod Erfahrung, und ein Intervall, in dem mehr gestorben als
verdient wurde, ist eine Aussage.

Dieselbe
Session-lokal-Regel wie überall sonst in diesem Bereich (`_PublishWatch`,
`stale_baseline`): ein aus der Datei geladener alter Stand taugt nicht
als Basis, sonst würde ein Levelaufstieg während einer Pause vor dem
heutigen Sitzungsstart als absurd hohe Rate ausgewiesen. `_on_character_
snapshot()` läuft bei JEDEM Abruf mit, auch beim stillen Hintergrund-
Refresh eines nicht angezeigten Charakters — mehr Messpunkte für eine
stabilere Rate, unabhängig davon, was gerade sichtbar ist.

An Peters nächster Runde nachgerechnet, wie groß allein dieser erste
Schritt ausmachte: Im Abschnitt 22:30–23:10 kamen 3.140.232 Gem-XP in
drei Schüben zwischen 22:45 und 23:00 an. Über die Uhrzeit gerechnet
ergibt das 4,8 Mio. XP/h, über die Spanne der Veröffentlichungen 11,0
Mio. — die ersten fünfzehn Minuten hatte er in der Stadt identifiziert
und verkauft.

Angezeigt (erst ab der zweiten beobachteten Änderung, vorher `None`,
keine Falschbehauptung wie "0 XP/h"): in der Statuszeile neben der
Item-Anzahl, sobald ein Charakter offen ist — `_format_xp_rate()` wählt
automatisch K/M/B passend zur Größenordnung von PoEs kumulierter
Erfahrung (typischerweise zweistellige Millionen pro Stunde).

Getestet: `tests/test_client.py`, `tests/test_api_worker.py` (die neue
Signal-Emission), `tests/test_main_window_helpers.py` (Baseline ohne
Rate, eine einzelne Änderung reicht noch nicht, Intervall zwischen zwei
Veröffentlichungen mit unveränderten Abrufen dazwischen, Einfrieren nach
drei Stunden Stillstand, Peters Zahlenbeispiel mit der 87-Minuten-Lücke,
eine frühere Pause zieht die Rate nicht herunter, Verweildauer der
verlassenen Zone als Nenner, eine mitten in der nächsten Zone
eintreffende Veröffentlichung sprengt die Rate nicht, Rückfall aufs volle
Intervall ohne nahen Zonenwechsel, Altersvermerk in der Statuszeile, jede
Veröffentlichung im Log, ein Rückgang durch Tod, Formatierung).
Gegenproben gefahren: Mit der Spannen-Rechnung schlägt Peters
Zahlenbeispiel fehl, ohne die Verweildauer-Regel sein 1,53-Mrd.-Fall.

**Dritter Anlauf, 2026-09-22: die Zeit in KAMPFZONEN seit der vorigen
Veröffentlichung** (`MainWindow._active_seconds`). Anlass war Peters
Bitte, die Rechnung einmal gegen die Client.txt zu halten. Der Abgleich
über 110 Veröffentlichungen aus zehn Tagen (Tool-Log gegen Client.txt,
Nenner gegen die tatsächlich in Kampfzonen verbrachte Zeit im selben
Fenster) fiel im Kern gut aus — Median 1,00, 97 von 110 zwischen 0,8 und
1,25 — und zeigte genau zwei Muster, in denen die Verweildauer-Regel
danebenlag:

| Fall | Datum | angezeigt | gespielt | richtig |
|---|---|---|---|---|
| Veröffentlichung beim Händler, nicht bei einem Zonenwechsel | 12.09. 16:58 | 2,4 Mio./h | 626 s | 23,9 Mio./h |
| dasselbe, kürzer | 13.09. 21:09 | 5,1 Mio./h | 89 s | 39,3 Mio./h |
| zwei Maps zwischen zwei Veröffentlichungen | 13.09. 20:32 | 63,6 Mio./h | 691 s | 31,5 Mio./h |

Beide Muster stammen aus derselben Verengung auf EINE Zone: Fehlt der
Zonenbezug, fiel die Rechnung auf das volle Intervall inklusive
Standzeit zurück (Rate zu niedrig); lagen mehrere Maps dazwischen, bekam
die letzte den ganzen Zuwachs (Rate zu hoch). Der Nenner ist deshalb
jetzt die Summe der Zeit in Kampfzonen im Fenster *(vorige
Veröffentlichung, jetzt]*, die Aufenthalte am Fensterrand zugeschnitten.
Die Kappung von oben (`_interval_seconds`) wird dadurch überflüssig —
außerhalb des Fensters wird gar nichts mehr gezählt.

**Ruhezonen erkennt die Gebiets-Kennung**, nicht der Name: Die
Client.txt schreibt vor jedem Zonenwechsel `Generating level 70 area
"MapWorldsCage"`, und daran hängt `zone_watcher.is_rest_area` —
`Hideout*`, `*_town`, `*Hub`, `Labyrinth_Airlock`,
`KalguuranSettlersLeague`, `ChayulaLeague` (Monastery of the Keepers,
nachgetragen 2026-12-12 nach Peters Hinweis, dort keine /kills-Erinnerung;
der gespeicherte Zonen-Katalog bestimmt die Gruppe seither beim Laden neu,
damit eine nachgetragene Ruhezone auch für schon gesehene Zonen gilt). Ausgezählt an Peters Client.txt: 514 von 514
Eintritten seit dem 01.09. hatten eine frische Kennung. Der angezeigte
Name taugt dafür nicht — er ist lokalisiert und bei Hideouts frei
gewählt.

Es ist eine DEBUG-Zeile. Führt ein Log sie nicht, bleibt die Kennung
leer, und die Rechnung fällt auf die Verweildauer-Regel von oben zurück
(mitsamt Kappung): Ohne Kennungen ließe sich Ruhezeit nicht von
Spielzeit trennen, und Hideout-Zeit im Nenner wäre schlechter als die
alte Verengung. Beide Wege stehen weiter unter Test.

**Kennung beim Start** (`ZoneWatcher._read_back`, 2026-12-21): Der
Beobachter liest ab dem Dateiende beim Start. Fällt der Start zwischen
die Kennungs-Zeile und "You have entered", fehlte bisher die Kennung, und
die Zone galt als Kampfzone. So gongte die `/kills`-Erinnerung beim
Einloggen in Karui Shores (FALLSTRICKE #120). Deshalb liest der
Konstruktor die letzten 64 KB vor der Startposition und übernimmt
Kennung, Level, Seed und Instanz der letzten Zeile dort. Das ist
ohnehin die Zone, in der man steht. Eine am Anfang des Stücks
angeschnittene Zeile passt auf keines der Muster mehr, muss also nicht
eigens übersprungen werden.

**Offen für eine Fortsetzung:** Gem-XP/h pro Gem (kein Stellvertreter),
ein echter Zeitreihen-Speicher fürs Diagramm selbst, die Stufe-20-
Benachrichtigung, sowie die von Peter zusätzlich
vorgeschlagene, aber vorerst zurückgestellte "reduzierte/angepasste"
Charakter-XP/h nach Level und Zone (PoEs Erfahrungs-Straf-Formel — nicht
zuverlässig genug bekannt, um sie ungeprüft zu implementieren, siehe
ToDo.md).

---

### 4.35 Gem-XP-Mitschrift für die Messung (`services/gem_xp_log.py`)

Peter, 2026-08-10, noch am selben Abend: "Ich werde demnächst eine Runde
spielen, da können wir mal die XP/h pro Gem messen. Die genauen Werte
bzw. der Verlauf würde mich interessieren." Vorbereitung auf genau die
Messung, die §4.34 als Voraussetzung für eine PRO-GEM-Anzeige nennt —
ohne echte Zeitreihe lässt sich die dort widerlegte "ein Gem reicht"-
Annahme nicht weiter auswerten.

**Zwei Fälle sollten unterscheidbar sein, die Peter ausdrücklich nannte:**
ein Gem, das absichtlich nicht weitergelevelt wird, und eines, das gerade
NICHT weiterleveln KANN, weil eine Voraussetzung (meist ein Attribut)
fehlt. Vor der Messung sah es so aus, als trenne das Feld
`nextLevelRequirements` beide sauber: Genau die Level-1-Gems tragen es
und stehen mit `progress: 1` auf ihrer Experience. Die Spalte hieß
deshalb zunächst `capped_by_requirement`.

**Die Messung hat das korrigiert** (eine Spielstunde, 231 Messpunkte).
`nextLevelRequirements` nennt schlicht die Anforderungen der NÄCHSTEN
Stufe — unabhängig davon, ob sie erfüllt sind. Nachgerechnet an Peters
eigener Ausrüstung: `Blood Rage` verlangt 50 Dex, sein Charakter hat
nachweislich mindestens 108; `Lifetap Support` verlangt 21 Str bei
mindestens 151. (Die frühere Angabe "Peters Charakter hat nur 41 Dex"
in einer vorigen Fassung dieses Abschnitts war falsch.) Kein einziges
seiner Gems war blockiert.

Die eigentliche Mechanik dahinter, aus dem Verlauf abgelesen und von
Peter bestätigt: **Gems steigen in PoE nicht von selbst auf.** Solange
nicht geklickt wird, bleibt der Balken voll und die Erfahrung
eingefroren. `Ice Nova`, um 21:04 frisch gesockelt, ging in einem
einzigen Erfahrungsschub von Stufe 1 auf 4 (Peter levelte es gezielt) und
stand danach still, obwohl alle Anforderungen erfüllt waren. Genau so
hält er auch `Blood Rage`, `Frostblink` und `Lifetap Support` absichtlich
auf Stufe 1.

Damit sind es drei Zustände statt zwei, alle drei aus der Mitschrift
ablesbar: **levelt normal** (kein `nextLevelRequirements`), **wartet auf
Level-Up** (`waiting_for_levelup`) und **pausiert** — Peters drittes
Wort dafür, dass ein Gem ausgesockelt ist. Es taucht dann gar nicht auf
und verpasst jeden Erfahrungsschub in der Zeit; an `Summon Skitterbots`
nachgewiesen, dem nach zehn Minuten draußen exakt der eine Schub von
1.066.352 XP fehlte, der in dieses Fenster fiel.

Peters ursprünglicher zweiter Fall bleibt trotzdem darstellbar, nur
braucht er einen Abgleich statt eines Feldes: `_attribute_floor()` leitet
aus der GETRAGENEN Ausrüstung eine sichere Untergrenze für Level, Str,
Dex und Int ab (was der Charakter trägt, erfüllt er zwingend), und
`requirement_met` hält die Gem-Anforderung dagegen.

**Diese Spalte kennt nur `True` und leer, und das ist der Punkt.** Die
erste Fassung hieß `requirement_unmet` und meldete `True`, sobald eine
Anforderung die Untergrenze übersteigt — ein Fehlschluss: Über einer
UNTERgrenze zu liegen sagt nichts darüber aus, ob der Charakter den Wert
erreicht. Peters echte Attribute liegen weit über dem, was seine
Ausrüstung verlangt (Passivbaum, Juwelen), die Spalte hätte also
reihenweise Gems fälschlich als festhängend gemeldet. Beweisbar ist nur
die andere Richtung: Liegt die Anforderung UNTER etwas, das der Charakter
ohnehin trägt, ist sie sicher erfüllt. Für alles andere steht die
Untergrenze selbst in der Zeile (`attribute_floor`) — damit lässt sich
beim Auswerten gegen den tatsächlichen Attributwert rechnen, den nur der
Charakterbogen im Spiel kennt.

Peter hat seine echten Werte anschließend genannt, womit die Ableitung
einmal gegengeprüft ist: Str 280 gegen eine Untergrenze von 151, Int 145
gegen 131, Dex 114 gegen 108. Alle drei Grenzen halten, und der Abstand
zeigt zugleich, warum die Gegenrichtung nicht funktioniert — bei Str
liegen 129 Punkte zwischen Beleg und Wirklichkeit. Nur bei seinem
schwächsten Attribut ist die Grenze fast exakt. Die Slot-Liste
dafür (`_WORN_SLOTS`) ist bewusst eine eigene, knappe — nicht
`paperdoll.EQUIPPED_SLOTS`: Ein Import aus dem UI-Paket zöge Qt-Widgets
in einen reinen Service, und die beiden Listen haben gegenläufige
Ansprüche (die dort muss vollständig sein, diese hier sicher).

**Läuft nur beim Entwickeln, nicht im ausgelieferten Programm.** Peter,
2026-08-10: "Den Gem-Log lassen wir nicht in der Release drin, das ist
dort unnütz." Trifft zu — die Mitschrift ist ein Messwerkzeug für die
Fragen aus §4.34, kein Feature: rund 1,8 MB pro Spielstunde, die nur
jemand auswertet, der weiß, wonach er sucht. `enabled()` macht das an
der Auslieferungsform fest (`config.RUNNING_AS_EXE`, dieselbe
`sys.frozen`-Erkennung, die dort schon die Pfade auflöst) statt an einer
Einstellung: Aus dem Quellcode heraus läuft sie von selbst mit, in der
gepackten .exe bleibt sie still. Niemand muss daran denken, sie vor
einem Release abzuschalten, und beim Weiterentwickeln ist sie ohne Zutun
da. `POEVIEW_GEM_XP_LOG=1` überstimmt das für den einen absehbaren Fall,
der sonst durchs Raster fiele: eine fertig gebaute .exe vor dem Release
noch einmal mit Mitschrift durchspielen.

**Seit 2026-12-25 auch aus dem Quellcode aus.** Peter fragte nach den
Dateigrößen: Die Mitschrift war mit gut 76 MB (sechs Dateien) der
einzige Posten im Datenordner ohne Obergrenze, und ausgewertet wurde sie
nicht mehr — die Erfahrungs-Strafe ist bestätigt, das Gem-XP-Meter
zurückgestellt. `enabled()` hängt deshalb nur noch an
`POEVIEW_GEM_XP_LOG=1`, in der .exe wie im Quellcode; die Kopplung an
`config.RUNNING_AS_EXE` ist für sie entfallen (die Beute-Mitschrift
behält sie, die hat eine Obergrenze von 5 MB).

Die Prüfung sitzt in `append()` selbst, nicht an der Aufrufstelle in
`_on_character_items` — wer die Mitschrift abschalten will, soll das an
EINER Stelle finden, und ein künftiger zweiter Aufrufer erbt die
Entscheidung, ohne sie zu kennen. Abgeschaltet heißt dabei wirklich
nichts anfassen, auch nicht das Beiseitelegen einer älteren Datei
(sonst benennt ein ausgeliefertes Programm ungefragt Dateien um). Und
weil sie nie bei einem Nutzer ankommt, steht sie auch nicht im
CHANGELOG.

**Eine Zeile pro Sockel-Gem, bei jedem Charakter-Abruf** (`gem_xp_log.
append()`, verdrahtet in `_on_character_items`) — auch im stillen
Hintergrund-Refresh, unabhängig davon, welcher Charakter gerade angezeigt
wird (mehr Messpunkte für den Verlauf). Spalten: Zeitstempel, Charakter,
Slot, Gem-ID/-Name, Support-Flag, Level, Qualität, Erfahrung (aktuell/
Maximum/Anteil), `waiting_for_levelup`, `requirement_met`, die lesbare
Fassung von `nextLevelRequirements` und die belegte Attribut-Untergrenze
`attribute_floor`. Ändern sich die Spalten,
legt `_retire_foreign_header()` eine vorhandene Mitschrift unter ihrem
Zeitstempel beiseite, statt Zeilen unter fremde Überschriften zu
schreiben — sonst wäre die Datei stillschweigend unbrauchbar, und zwar
rückwirkend auch für den Teil, der vorher gestimmt hat (Peters erste
Messstunde steckt in einer Datei mit der alten Spalte).
Reine CSV statt eines eigenen Zeitreihen-Formats
— für eine Handvoll Spielstunden zieht man das genauso gut in jede
Tabellenkalkulation, und es ist in einer Zeile erklärt. Ohne Sockel-Gems
(Ringe, Amulett, Rucksack) wird nichts geschrieben, auch keine leere
Zeile.

**`log_path()` ist eine Funktion, keine Konstante** — dieselbe Falle wie
bei `cache_backup.directory()`: `config.LOG_DIR` wird beim Import von
`config.py` EINMAL aus dem damaligen `APP_DATA_DIR` berechnet und ändert
sich nicht mehr mit, wenn ein Test später `APP_DATA_DIR` umbiegt. Das fiel
erst beim Testen selbst auf: Der bestehende, seit §_isolated_local_state
laufende Test-Schutz patcht `APP_DATA_DIR`, aber `LOG_DIR` blieb davon
unberührt — jeder Test, der eine Charakter-Aktualisierung simuliert
(Dutzende in `test_main_window_helpers.py`), hätte sonst in Peters ECHTEN
Log-Ordner geschrieben. `tests/conftest.py`s Autouse-Fixture patcht
`config.LOG_DIR` deshalb jetzt zusätzlich und direkt, nicht nur
`APP_DATA_DIR` — ein systemischer Fix, der jeden künftigen Code vor
demselben Fehler schützt, nicht nur diesen einen.

**Was die erste Messung ergeben hat** (2026-08-10, 21:00–22:00, 231
Messpunkte, keine Lücke) — die Grundlage für jede weitere Arbeit an §4.34:

- **Alle gesockelten Gems bekommen exakt denselben Zuwachs.** Peters
  Ausgangsannahme war richtig, siehe die Richtigstellung in §4.34.
- **Die Erfahrung kommt in Schüben, nicht kontinuierlich.** In 230
  Messschritten gab es NUR ACHT mit Zuwachs; sieben davon 1–3 Sekunden
  nach einem Zonenwechsel, der achte nach einer Händler-Interaktion
  (§4.36). Über die Stunde ergibt das 12.187.472 XP, also rund 12,2 Mio.
  XP/h — die Fünf-Minuten-Werte schwanken dabei zwischen 0 und 38 Mio.
  **Für die geplante Anzeige heißt das: Alle 16 Sekunden zu messen bringt
  nichts.** Ein Graph braucht einen Punkt je Veröffentlichung (Treppe)
  oder eine Glättung über mindestens 10–15 Minuten; eine Momentanrate
  zwischen zwei Abrufen wäre fast immer null.

**Der Blockade-Fall, erstmals beobachtet (2026-08-10, 23:21:58).** Peter
hat ihn eigens erzeugt: "Ich werde jetzt einfach mal einen Gem leveln,
dessen Bedingungen ich irgendwann nicht mehr erfülle." Ein Vaal Blade
Vortex, über eine knappe Stunde von Stufe 5 auf 12 hochgeklickt, steht
seither mit vollem Balken und `nextLevelRequirements: Level 53; Dex 119`
— bei tatsächlichen 114 Dex. Zum ersten Mal hängt ein Gem wirklich fest
statt nur zu warten.

Die Spalten verhalten sich dabei genau wie entworfen: Bei den drei
absichtlich auf Stufe 1 gehaltenen Gems steht `requirement_met = True`
(50 Dex, 21 Str, 20 Int liegen unter der belegten Untergrenze, sie
warten also nachweislich freiwillig), beim Blade Vortex bleibt die
Spalte leer — 119 Dex liegt über der Untergrenze von 108, und mehr gibt
die Ausrüstung nicht her. Zusammen mit `attribute_floor` in derselben
Zeile ist der Fall mit einer einzigen Zahl von außen entschieden.

Nebenbefund für eine mögliche Verfeinerung: Ein Sockel-Gem trägt auch
seine EIGENEN `requirements` (der Blade Vortex auf Stufe 12: Dex 113).
Steigt ein Gem beobachtet eine Stufe auf, sind dessen Anforderungen in
diesem Moment zwingend erfüllt — daraus ließe sich eine deutlich engere
Untergrenze gewinnen als aus der Ausrüstung. Im vorliegenden Fall wären
das 113 statt 108 gewesen, was den Blade Vortex mit seinen geforderten
119 aber immer noch nicht entschieden hätte. Deshalb vorerst nicht
gebaut.

Getestet: `tests/test_gem_xp_log.py` (still in der .exe, von selbst
aktiv aus dem Quellcode, Umgebungsvariable in beide Richtungen,
abgeschaltet wird keine vorhandene Datei angefasst, Header nur einmal, normal
levelndes Gem vs. wartendes, nachweislich erfüllte Anforderung, der
offene Fall über der Untergrenze, ein Attribut ohne jeden Beleg, nur
getragene Teile zählen für die Untergrenze, ältere Mitschrift mit anderen Spalten wird beiseitegelegt,
mehrere Charaktere in einer Datei, keine Zeile ohne Sockel-Gems),
`tests/test_main_window_helpers.py` (Ende-zu-Ende-Verdrahtung über
`_on_character_items`).

---

### 4.36 Händler-Trigger und das Burst-Budget der Ereignis-Refreshes

Peter, 2026-08-10, aus der Beobachtung heraus: "Die Interaktion mit einem
Händler, Verkaufen, Identifizieren, ... triggert auch das Senden der
neuesten Items von GGG-Seite. Gibt es dabei einen Clients.txt-Eintrag?"
Derselbe Gedanke wie beim Zonenwechsel (§ZoneWatcher, FALLSTRICKE #58):
nicht öfter fragen, sondern **zu den Zeitpunkten fragen, an denen GGG
überhaupt etwas Neues zu liefern hat**.

**Die Frage war beantwortbar, ohne zu raten.** Peters echte Client.txt
(81.639 Zeilen) durchgezählt:

| Zeile | Häufigkeit | Verwendet |
|---|---|---|
| `: Trade accepted.` | 1028× | ja — Verkauf an NPC *und* Spielerhandel |
| `: N Items identified` | 821× | ja |
| `: 1 Item identified` | 78× | ja (eigene Schreibweise!) |
| `: Trade cancelled.` | 60× | **nein** — dabei ändert sich nichts |

`_INVENTORY_LINES` im `ZoneWatcher` erkennt die drei oberen und meldet sie
über ein eigenes Signal `inventory_event(beschreibung)`. Getrennt von
`zone_changed`, weil der Zonenwechsel zusätzlich die Zonen-Anzeige und die
Messungen aus §_PublishWatch füttert — ein Händler-Verkauf hat dort nichts
verloren. Der Refresh selbst ist für beide derselbe
(`_refresh_current_view`). Kosten: null zusätzliche Datei-Zugriffe, die
Client.txt wird ohnehin alle 2 s auf neue Bytes geprüft.

**Das Rate-Limit-Problem und Peters Lösung dafür.** Mehr Trigger heißt
mehr Requests in genau dem 300s-Fenster, das der gleichmäßige Takt
(§_drive_refresh_mode) sorgfältig freihält — und "Trade accepted" kommt
beim Ausräumen des Rucksacks in schneller Folge. Peters Vorschlag:

> "Die dadurch gesparte Zeit auf den Timer zum nächsten Trigger addieren.
> Dann haben wir meinetwegen 4 Trigger kurz hintereinander, aber der 5.
> Trigger kommt dann trotzdem erst nach 60 Sekunden und ab dann wieder
> alle 15 Sekunden oder so."

Zwei Teile, beide umgesetzt:

1. **Schuldenrechnung.** `_note_refresh_mode_job_done` setzt die
   Fälligkeit auf `max(jetzt, bisheriger Termin) + Intervall` statt auf
   `jetzt + Intervall`. Im gewöhnlichen Fall ändert das nichts (der Job
   lief ja, WEIL er fällig war, dann liegt der alte Termin bereits in der
   Vergangenheit). Ein vorgezogener Abruf zahlt dagegen seine Ersparnis
   zurück, statt die Uhr auf null zu stellen — der Gesamtdurchsatz bleibt
   damit exakt der des ungetriggerten Takts, nur anders verteilt.
2. **Burst-Grenze.** Die Schuldenrechnung allein hält keinen einzigen
   Trigger auf; sie verschiebt nur den nächsten Takt. Zwanzig Verkäufe in
   Folge wären zwanzig Requests in wenigen Sekunden und damit sofort
   GGGs 5-pro-10s-Regel. `_trigger_budget_spent()` lässt einen Trigger
   deshalb nur durch, solange der Takt weniger als
   `_TRIGGER_BURST_INTERVALS = 4` Intervalle voraus ist.

Die Grenze steht in **Intervallen**, nicht in festen 60 Sekunden: Das
Takt-Intervall berechnet der Rate-Limiter live aus GGGs tatsächlich
gemeldeten Regeln (`steady_pace_interval_s`, bei "30 Treffer/300s" rund
10-15 s). Peters Verhältnis bleibt damit auch dann erhalten, wenn GGG die
Regel ändert, während eine fest verdrahtete Minute stillschweigend zu
großzügig oder zu knapp würde. Verglichen wird gegen ein **halbes**
Intervall vor dem vollen Vielfachen — nach vier Triggern steht die Schuld
exakt auf vier Intervallen, und ein Vergleich genau auf diesen Wert
entschiede über Mikrosekunden Uhrdrift, ob der fünfte noch durchrutscht.

**Der Zonenwechsel teilt sich dasselbe Budget.** Er war bis dahin
ungedeckelt; seit beide Trigger dieselbe Schuldenrechnung füttern, wäre
eine Ausnahme für ihn ein Loch in genau der Grenze, die sie zieht — wer
zwischen Hideout und Map hin- und herportet, löste sonst beliebig viele
Abrufe aus. Die gemeinsamen Abbruchgründe (Pause-Modus, laufendes "Load
All Tabs", kein Login, `pacing_blocked()`) stehen dafür jetzt in
`_event_refresh_blocked()` statt zweimal ausgeschrieben.

**Nachtrag aus der Messstunde: Wo der Zonenwechsel als Auslöser komplett
ausfällt.** Peter, 2026-08-10: "Wenn ich aus der Mine zurück zum Händler
dort porte, wird die Itemliste nicht aktualisiert, d. h. ich kann dort
identifizieren und handeln, ohne dass unser Tool das mitbekommt. Erst
wenn ich diesen Händler-Bereich wieder verlasse und in die Mine gehe,
wird das Tool aktualisiert." Gegen seine Client.txt geprüft und
bestätigt: Zwischen 21:21:41 und 21:49:26 steht dort **27 Minuten lang
keine einzige `You have entered`-Zeile**, obwohl in dieser Zeit acht
Händler-Ereignisse anfielen (zweimal identifizieren + verkaufen, dann
noch einmal dasselbe). Die Fahrt zum Händler im Delve erzeugt keinen
Zonenwechsel — für den Zonen-Auslöser ist dieser Bereich unsichtbar.

Wichtig für die Einordnung des Triggers oben: Die App hat in diesen 27
Minuten trotzdem rund hundertmal gefragt (der Charakter wird im
Single-Modus alle ~16 s abgerufen, die Mitschrift aus §4.35 belegt es
lückenlos) und dabei **ein einziges Mal** neue Daten bekommen. Das
Problem ist also nicht, dass zu selten gefragt würde, sondern dass GGG
dort nichts veröffentlicht. Der Händler-Trigger kann das nicht heilen —
er hilft dort, wo GGG tatsächlich veröffentlicht und nur der Auslöser
fehlte (in einer normalen Stadt lagen zwischen "Trade accepted" und der
neuen Antwort gemessene 9 bis 30 Sekunden), und in den Modi, die
seltener als das fragen (Auto: 40 s).

**Eine feste Verzögerung wäre trotzdem falsch.** Der erste Blick auf die
Daten legte sie nahe (9–57 Sekunden zwischen "Trade accepted" und den
neuen Daten, also feuert ein Trigger nach 1–3 Sekunden zu früh). Eine
Stunde später widersprach Peter: "Jetzt gerade habe ich Items
identifiziert, nachdem ich aus der Mine gekommen bin, und konnte sie
sofort im Tool sehen." Nachgesehen — und beides stimmt, die Spanne ist
nur viel größer als gedacht:

| Ereignis | Neue Daten sichtbar | Abstand |
|---|---|---|
| 22:21:35 `Trade accepted` | 22:25:18 | 3 min 43 s |
| 22:26:04 `11 Items identified` | 22:26:07 | 3 s |

Bei einer Streuung von drei Sekunden bis knapp vier Minuten trifft keine
feste Wartezeit. Der Trigger bleibt deshalb bei "sofort": billig,
gelegentlich genau richtig, und die Fälle, die er verpasst, holt der
reguläre Takt ohnehin ein. (Peters Beobachtung kam übrigens NICHT vom
neuen Trigger — sein laufendes Programm stammt von vor diesem Commit, im
Log steht keine einzige `Inventar-Ereignis erkannt`-Zeile. Was er sah,
war der gewöhnliche 16-Sekunden-Takt.)

**In Peters Spielrunde bestätigt (2026-08-10, 22:30–23:24).** Zwölf
erkannte Ereignisse, davon **zwei Volltreffer**: Bei `12 Items
identified` (22:54:30) und `4 Items identified` (23:00:04) lagen die
neuen Daten **0,4 Sekunden später** vor. Beide fielen in genau die
Lücke, die Peter beschrieben hatte — die App hatte davor 35 bzw. 9 Mal
vergeblich gefragt, und ein Zonenwechsel war nicht in Sicht (das Log
vermerkt "kein Zonenwechsel bekannt"). Ohne den Trigger hätte er auf den
nächsten Zonenwechsel warten müssen, im ersten Fall neun Minuten lang.

Daraus schien ein Unterschied zwischen den beiden Zeilenarten zu folgen —
"Identifizieren veröffentlicht sofort, ein Verkauf nicht". **Diese
Aussage hat der größere Datensatz nicht gehalten**, siehe den nächsten
Absatz. Kein einziges `Trade accepted` lieferte unmittelbar Daten
(gemessen 17 s, 32 s oder erst mit dem nächsten Zonenwechsel); dieser
Teil steht weiterhin.

**Nachgemessen an 30 Ereignissen — der Trigger ist nicht nachweisbar
wirksam.** Peter, 2026-08-12: "Mir ist gerade aufgefallen, dass ich beim
Händler meine Gegenstände identifiziert habe, diese aber in der Itemliste
noch als unidentifiziert angezeigt werden. Evtl. triggert hier nur das
Zurückkehren in die Basis, und was wir bisher gesehen haben, war Zufall
bzw. ein günstiger Zeitpunkt." Über beide Spielabende ausgewertet:

| | |
|---|---|
| Identifizier-Ereignisse | 30 |
| davon lösten sofort einen Abruf aus | 30 (0,4 s später) |
| davon lieferten binnen 6 s neue Daten | 7 |
| davon **ohne** Zonenwechsel in den 30 s davor | **2** |

Fünf der sieben Treffer lagen 2–4 Sekunden nach einem Zonenwechsel ins
Hideout — dort ist der Zonen-Auslöser die mindestens ebenso gute
Erklärung, die beiden Ursachen sind in diesen Fällen nicht trennbar. Die
zwei sauberen Treffer sind genau die beiden aus dem Absatz oben; sie
liegen sechs Minuten auseinander am selben Abend. 2 von 30 ist keine
Wirkung, sondern liegt in dem Bereich, den GGGs ohnehin auftretende
Spätveröffentlichungen erzeugen (§4.19: 5 % der Änderungen kommen später
als zehn Minuten, 20 % nach zwei bis zehn). Gegenprobe, damit die
Fehlschläge überhaupt etwas beweisen: Alle 30 Ereignisse haben
tatsächlich einen Abruf ausgelöst, keines wurde vom Burst-Budget
geschluckt.

**Der Trigger bleibt trotzdem drin, und zwar aus einem anderen Grund als
bisher angenommen: Er ist gratis.** Durch die Schuldenrechnung (Punkt 1
oben) verschiebt ein vorgezogener Abruf den nächsten regulären um genau
dieselbe Zeit — die Anzahl der Requests bleibt gleich, nur ihre Lage
ändert sich. Einen Abruf auf einen Moment zu legen, in dem sich im Spiel
etwas getan hat, ist nie schlechter als ihn auf die Uhr zu legen, selbst
wenn er meistens ins Leere greift. Was NICHT bleiben darf, ist die
Behauptung, er wirke: Sie stand hier und in `poe-verhalten.md`, beruhte
auf zwei Fällen und hat Peter zu Recht stutzig gemacht.

Getestet: `tests/test_zone_watcher.py` (beide Schreibweisen des
Identifizierens, abgebrochener Handel löst nichts aus, getrennte
Signale), `tests/test_main_window_helpers.py` (Trigger löst Refresh aus,
Pause blockiert, vorgezogener Abruf verschiebt statt zurückzusetzen,
regulärer Takt zählt weiterhin ab jetzt, Peters Zahlenbeispiel mit vier
durchgelassenen und dem fünften geblockten Trigger, Erholung des Budgets,
Zonenwechsel im selben Budget, volle Kette über den Watcher).

---

### 4.37 Die Freezes beim Aktualisieren der Fächer: der Cache-Schreiber

Peter, 2026-08-12: "Gibt es eine Möglichkeit, die kurzzeitigen Freezes
beim Updaten der Fächer zu umgehen? Evtl. in den Hintergrund auslagern."

**Erst gemessen, dann gebaut.** Der Verdacht fiel sofort auf
`_persist_cache()` — es lief bei JEDEM eintreffenden Fach
(`_on_stash_items`) und schrieb dabei den KOMPLETTEN Bestand neu, nicht
etwa nur das geänderte Fach. An Peters echtem Cache (58.432 Stash-Items,
76 MB) nachgemessen:

| Teil eines Speichervorgangs | Dauer |
|---|---|
| Charaktere, Stash-Bäume, Charakter-Items umwandeln | 0,009 s |
| äußere Dicts flach kopieren | < 0,001 s |
| **58.432 Stash-Items umwandeln (`model_dump`)** | **0,981 s** |
| JSON erzeugen | 0,40 s |
| Datei schreiben | 0,08 s |
| **gesamt** | **≈ 1,4 s** |

1,4 Sekunden Stillstand pro Fach. Bei "Load All Tabs" über ein paar
hundert Abschnitte summiert sich das zu Minuten.

**Die Trennlinie folgt der Messung.** `data_cache.Snapshot` teilt den
Vorgang genau dort, wo die Tabelle es nahelegt: Alles unter 0,01 s
passiert weiterhin sofort im GUI-Thread, der Rest wandert in
`services/cache_writer.py`. Gemessen bleiben davon **0,009 s** im
GUI-Thread übrig statt 1,4 s.

**Warum das ohne tiefe Kopie sicher ist.** Ein Hintergrund-Thread, der
Daten serialisiert, die der GUI-Thread weiter verändert, ist ein
klassischer Fehler. Hier trägt es, weil die Item-Listen im Betrieb immer
als GANZES ersetzt werden (`self._items[league][stash_id] = items`) und
nie an Ort und Stelle wachsen — über alle Schreibstellen in
`main_window.py` geprüft, inklusive der `extend`-Aufrufe (die bauen
Aggregat-Listen auf, sie verändern keine zwischengespeicherten). Eine
flache Kopie der äußeren Dicts genügt damit. Die Stash-BÄUME dagegen
werden sehr wohl in place verändert (`_stamp_category` schreibt in
`tab.metadata`), deshalb werden genau sie sofort umgewandelt — sie kosten
mit 0,004 s ohnehin nichts. Ein Test hält das fest: Nach dem Snapshot
werden Item-Liste, Liga und Kontoname geändert, und in der Datei steht
trotzdem der Stand von vorher.

**Zusammenfassen statt takten.** Der Schreiber hält genau einen
wartenden Snapshot; trifft ein neuer ein, während noch geschrieben wird,
ersetzt er den wartenden. Damit fällt eine Serie von Anforderungen von
selbst auf "die gerade laufende plus die neueste" zusammen — ohne
Verzögerungs-Timer, für den man eine Wartezeit erfinden müsste, die
niemand begründen kann. Gegengemessen: 50 Anforderungen in Folge kosten
den GUI-Thread 3,6 s statt 73 s.

**Was die GIL davon übrig lässt.** Das Umwandeln ist reines Python und
gibt die GIL nur alle paar Millisekunden ab. Der GUI-Thread kommt
dadurch regelmäßig zum Zug, statt 1,4 s am Stück zu stehen — aus einem
harten Einfrieren wird eine kurze zähere Phase. Die verbleibenden 3,6 s
oben sind genau diese Konkurrenz. Ganz weg wäre sie nur mit einem
eigenen Prozess, durch den dieselben 76 MB müssten; das kostete mehr als
es spart.

**Beim Beenden wird gewartet.** Der Thread ist ein Daemon und stürbe mit
dem Prozess. `closeEvent` ruft deshalb `flush()`, bevor die Konto-Sperre
fällt, und protokolliert eine Zeitüberschreitung, statt sie zu
verschweigen — sonst hieße "geschlossen" stillschweigend "letzte
Änderung verloren".

**Der Überschreibschutz bleibt unverändert.** `_persisted_scale` wird
weiterhin sofort gesetzt, nicht erst nach dem tatsächlichen Schreiben —
genau wie in der synchronen Fassung, die den Wert auch dann setzte, wenn
das Schreiben scheiterte. Er beschreibt den zuletzt BEABSICHTIGTEN
Umfang; hinge er am Erfolg, hielte er nach dem ersten asynchronen
Speichervorgang jeden weiteren für einen Rückgang.

Ein Fehler im Hintergrund-Thread wird gefangen und protokolliert, statt
den Thread mitzunehmen: Ohne ihn würde ab da still nichts mehr
gespeichert, während die Anwendung weiterläuft. Dieser Fall kam nicht
aus dem Kopf, sondern aus dem ersten Testlauf — er hat den Thread
tatsächlich gekillt.

Getestet: `tests/test_cache_writer.py` (Snapshot schreibt dieselbe Datei
wie der synchrone Weg, Entkopplung von späteren Änderungen, `request()`
blockiert nicht, Zusammenfassen auf den neuesten Stand, `flush()` meldet
eine Zeitüberschreitung statt Erfolg, ein Fehler tötet den Schreiber
nicht und steht im Log), `tests/test_main_window_helpers.py` (Anforderung
statt Schreibvorgang beobachtet, Konto-Trennung, Überschreibschutz).

#### 4.37.1 Der Hänger blieb — GIL am Stück und die Speicherbereinigung

Peter, 2026-10-06: "Am meisten stört mich, dass das Programm beim Abruf
der Daten kurz freezed und man mitten in der Bewegung verharren muss."
Der Hintergrund-Thread von §4.37 hatte das Problem nur halb gelöst. Im
Hauptfenster ohne Login auf einer Kopie von Peters Daten (59.220 Items,
77 MB) gemessen, längste Pausen der Ereignisschleife bei eintreffenden
Fächern: **600–730 ms**. Drei Ursachen, alle gemessen:

1. **`json.dumps` über 77 MB** läuft in C und gibt die GIL in der
   ganzen Zeit nicht ab — 380 ms, in denen der GUI-Thread nichts tun
   konnte, obwohl er "nur" auf einen anderen Thread wartete. Dasselbe
   gilt für das Zusammenkleben eines 77-MB-Texts und sein Umwandeln in
   Bytes. Die Annahme in §4.37 ("gibt die GIL alle paar Millisekunden
   ab") stimmt nur für Python-Code, nicht für einen langen C-Aufruf.
2. **Die Speicherbereinigung.** Nach dem Laden bewacht Python 1,9 Mio.
   Objekte; eine volle Bereinigung dauert 470 ms und hält JEDEN Thread
   an. Sie springt von selbst an, sobald genug neue Objekte entstanden
   sind — beim Speichern und beim Verarbeiten eines Abrufs entstehen
   viele.
3. Jedes Speichern verwandelte **alle 59.220 Items** neu in Text (1,6 s
   Rechenarbeit im Hintergrund), obwohl sich je Abruf ein Fach ändert.

**Lösung:**

- `Snapshot.write` arbeitet **Fach für Fach mit Gedächtnis**
  (`data_cache._FRAGMENTE`): Je Datei und Fach merkt es sich die
  Item-Liste und ihren JSON-Text. Ist die Liste beim nächsten Speichern
  dasselbe Objekt (Listen werden nur als Ganzes ersetzt, §4.37), kommt
  der Text aus dem Gedächtnis. Gelöschte Fächer fallen beim nächsten
  Speichern heraus. Preis: Arbeitsspeicher in Höhe der Datei (bei Peter
  rund 75 MB).
- `atomic_json.write_chunks` schreibt die Stücke nacheinander in die
  Nebendatei, statt 77 MB erst zusammenzukleben. Die Datei ist
  zeichengenau dieselbe wie vorher (Test).
- `MainWindow._freeze_heap` nach dem Laden und bei jedem Speichern:
  `gc.collect(0)` für die jüngste Generation, dann `gc.freeze()` — alles
  Lebende wandert in eine Generation, die die Bereinigung nicht mehr
  durchsucht. Freigegeben wird trotzdem per Referenzzählung; nur Kreise
  unter Eingefrorenen räumt niemand mehr auf (vertretbar: Items bilden
  keine Kreise).

**Zwei Fallen beim Einfrieren**, beide nur im laufenden Programm
sichtbar, in der Einzelprobe nicht: Ein volles `gc.collect()` davor und
`gc.get_freeze_count()` danach kosteten **je rund 90 ms** — die Zählung
geht jedes eingefrorene Objekt einzeln durch. Beides hätte bei jedem
Abruf genau die Pause eingebaut, die das Einfrieren vermeiden soll. Der
Profiler half dabei wenig: Er schrieb die 90 ms erst dem falschen
Schritt zu und mischte unter Python 3.14 auch den Schreib-Thread ins
Profil; erst Einzelmessungen der Schritte im Slot fanden die Zählung.

**Ergebnis**, gleiche Probe vorher/nachher (sechs Fächer im Abstand von
1,5 s): längste Pausen 729, 658, 648, 615 … ms → 194, 107, 51, 37, 35
… ms. Der erste Abruf nach dem Start bleibt länger, weil dann das
Gedächtnis aufgebaut wird. Ein Speichervorgang dauert im Hintergrund
0,06 s statt 1,5 s.

Nebenbei: `data_cache.load` räumt liegengebliebene Nebendateien auf
(`atomic_json.remove_stale_temp`; nur mit Prozess-ID im Namen und älter
als eine Stunde, weil eine zweite Instanz gerade schreiben könnte). Bei
Peter lagen vier davon, zusammen 310 MB.

Getestet: zeichengleicher Text, unveränderte Fächer werden nicht neu
umgewandelt, ein neues schon, das Gedächtnis vergisst gelöschte Fächer,
Schreiben in Stücken samt Fehler mittendrin, Aufräumen der Reste
(Alter, Muster, beim Laden), Einfrieren nach dem Laden und beim
Speichern, kein volles `collect`, keine Zählung. Gegenprobe mit 11
Sabotagen, alle gefangen.

---

### 4.38 Item-Textexport für Path of Building

Peters Betatester, 2026-08-12: "Kann man eigentlich von da in den Path of
Building rein copypasten?" Rechtsklick auf ein Item bietet seither
"📋 Copy item text (for Path of Building)" an — PoEs eigenes
Item-Textformat in der Zwischenablage.

**Der Nutzen liegt bei TRUHEN-Items.** Charaktere holt sich PoB selbst
von GGGs Seite; an die Truhe kommt es nicht heran. "Wäre dieser Ring ein
Upgrade?" ist genau die Lücke, und PoE-VIEW2 hat die Ringe schon
geladen.

**Warum das trägt, obwohl derselbe Export 2026-07-31 wieder ausgebaut
wurde** (FALLSTRICKE #50): Damals war das Ziel Craft of Exile, und CoE
verlangt das **Strg+ALT+C**-Format ("Advanced mod descriptions") mit
Mod-Tags, Tier und Wertspanne je Zeile. Diese Daten liefert GGGs API
nachweislich nie — gegen einen echten 47-MB-Stash-Cache geprüft, kein
Item trägt je ein "extended"-Feld —, weshalb der Import dort IMMER
scheiterte und das Feature zu Recht verschwand. PoBs eigener Hilfetext
nennt dagegen **Strg+C**, das schlichte Item-Textformat. Dessen
Bestandteile haben wir vollständig. Der Unterschied steckt in einer
einzigen Taste, und er entscheidet zwischen "geht gar nicht" und "geht".

Gegengeprüft wurde außerdem PoBs Parser selbst (`Classes/Item.lua`,
`Item:ParseRaw`, quelloffen) statt sich auf das Format zu verlassen, wie
man es in Erinnerung hat: `Rarity:` schaltet den Parser in den
Spiel-Modus, `--------` trennt die Abschnitte, `Item Class:` wird
**gelesen und verworfen** (die Klasse leitet PoB aus dem Basistyp ab).

**Aufbau** (`external_tools.item_export_text`), Abschnitte durch
`--------` getrennt, in der Reihenfolge des Spiels: Klasse und Rarität,
Name, Eigenschaften, Anforderungen, Sockel, Item-Level, implizite Mods,
explizite Mods, Zustandszeilen. Drei Stellen, an denen es nicht beim
Abschreiben der Felder bleibt:

- **Die Waffenklasse fällt aus den Eigenschaften heraus.** GGG führt sie
  als wertlose erste Property (`{"name": "Sceptre", "values": []}`) —
  das ist der einzige Ort, an dem die API sie überhaupt nennt, weshalb
  `item_category` sie von dort liest. Im Spieltext steht sie
  ausschließlich in der Kopfzeile; bliebe sie stehen, bekäme PoBs Parser
  ein nacktes "Sceptre" als Mod-Zeile vorgesetzt. `WEAPON_CLASSES` ist
  deshalb jetzt öffentlich: dieselbe Liste, einmal zum Lesen, einmal zum
  Überspringen.
- **`_ITEM_CLASS_NAMES` ist eine feste Tabelle, keine
  Pluralisierungsregel.** "One Handed Sword" heißt als Klasse "One Hand
  Swords", "Staff" wird zu "Staves", "Helmet" zu "Helmets" — drei
  Muster in drei Zeilen, das lässt sich nicht ableiten. Dieselbe
  Erkenntnis hatte schon der verworfene erste Anlauf. Was fehlt, bleibt
  WEG statt geraten: Flaschen bekommen gar keine Klassenzeile, weil PoE
  dort vier Klassen unterscheidet (Life/Mana/Hybrid/Utility) und unsere
  Kategorie nur "Flask" kennt. Da PoB die Zeile ohnehin überliest,
  kostet das nichts.
- **" (augmented)" hinter aufgewerteten Werten** — der zweite Eintrag je
  Wert ist GGGs Formathinweis. Dass die 1 genau "aufgewertet" bedeutet,
  ist an echten Daten abgelesen und nicht angenommen: An einem Sceptre
  trugen Qualität und per Affix erhöhter Schaden die 1, die unveränderte
  kritische Trefferchance die 0.

**Nachtrag aus der ersten Probe in echtem PoB (2026-08-12) — es fehlten
Mod-Listen.** Der Import lief auf Anhieb, und der Vergleich zwischen
unserem Text und PoBs Innenansicht deckte einen Fehler auf, den kein
Test gefunden hätte: Exportiert wurden nur `explicitMods` und
`implicitMods`. GGG führt aber mehr Listen, und im echten Bestand sind
sie alles andere als selten — gezählt über 59.005 Items:
`enchantMods` 2274 (Labyrinth-Weihe, Cluster-Jewel-Notables),
`utilityMods` 2083 (der Effekt jeder Utility-Flasche), `logbookMods` 46,
`scourgeMods` 11, `crucibleMods` 8, `veiledMods` 6, `ultimatumMods` 5.
Ein verzauberter Helm und jede Utility-Flasche verloren beim Export also
genau das, was sie ausmacht.

Sie kommen über `extra="allow"` roh mit, brauchen deshalb eigenes
Entfernen des Färbungs-Markups (`models.extra_mod_lines`) — die aufbereiteten
Eigenschaften `explicit_mods`/`implicit_mods` gibt es nur für die zwei
deklarierten Felder. Die Verzauberung bekommt einen eigenen Abschnitt
VOR den impliziten Mods (so zeigt es das Spiel, und PoB zählt sie zu den
Implicits); alle übrigen hängen an den expliziten, statt jeweils einen
eigenen Abschnitt zu erfinden — wo genau das Spiel eine Utility-Flasche
oder einen Logbuch-Mod abtrennt, ist nicht nachgeprüft, und eine
geratene Abschnittsgrenze wäre schlechter als eine Zeile im
benachbarten Block. Verlorengehen darf keine.

Leere Abschnitte fallen weg, sonst stünden zwei Trenner hintereinander
und PoB bekäme eine leere Mod-Zeile. Der Menüeintrag steht FEST im
Kontextmenü und nicht in der konfigurierbaren Tool-Liste: Deren leere
Vorbelegung begründet sich damit, niemanden ungefragt zu kontaktieren
(§4.15) — ein Zwischenablage-Export kontaktiert niemanden.

**Was ein Test hier nicht leisten kann:** ob PoB den Text am Ende
akzeptiert. Das entscheidet nur ein echtes Einfügen; der Parser-Blick
oben senkt das Risiko, ersetzt die Probe aber nicht — und genau die
Probe hat dann auch die fehlenden Mod-Listen zutage gefördert, nicht
einer der Tests.

**Gegen das Original geprüft (2026-08-12).** Peter hat dasselbe Item im
Spiel mit Strg+C kopiert und beide Texte nebeneinandergelegt. Sie
stimmen in JEDEM Kopf-Abschnitt überein: Klasse, Rarität, beide
Namenszeilen, Eigenschaften samt `(augmented)`, Anforderungen, Sockel,
Item-Level. Auch die Anforderungen, die durch die gesockelten Gems
hochgezogen sind (§4.33), stehen im Original genauso drin — die
Entscheidung, sie unverändert zu übernehmen, war also richtig.

Der einzige Unterschied liegt bei den Mods: In Peters Client ist
**"Advanced mod descriptions"** eingeschaltet, sein Text trägt deshalb
Affix-Namen, Tier und Wertspanne je Zeile (`35(33-38)% increased Armour
and Energy Shield`). Das ist dieselbe Zusatzinformation, an der Craft of
Exile gescheitert ist — sie kommt aus dem Client, nicht aus der API, und
kein noch so sorgfältiger Nachbau kann sie herbeischaffen. Für PoB
genügt der Wälzwert.

Nebenbei geklärt: Ein erster Versuch zeigte in PoB zwei
Eldritch-Implicits, die weder in unserem Text noch in GGGs Daten für
dieses Item stehen (`implicitMods: []`, während drei andere Handschuhe
desselben Kontos ihre Eldritch-Implicits sehr wohl dort tragen). Ein
zweiter Versuch in einem frisch angelegten Charakter zeigte sie nicht —
PoB hatte sie aus dem vorher geladenen Item behalten. Das Original aus
dem Spiel hat ebenfalls keinen Implicit-Abschnitt.

Getestet: `tests/test_external_tools.py` (Format im Ganzen, Waffenklasse
wird nicht zur Mod-Zeile, aufgewertete Werte, keine leeren Abschnitte,
eine Namenszeile bei Magic statt zweier, Zustandszeilen zuletzt, keine
geratene Klasse bei Flaschen), `tests/test_main_window_helpers.py`
(Menüeintrag schreibt in die Zwischenablage, die vorhandenen
Tool-Menü-Tests zählen ihn nicht mit).

---

### 4.39 Item-Detail nach Blöcken, Leveling-Panel daneben

Peter, 2026-08-12: "Wir sollten unsere Item-Darstellung etwas
überarbeiten... Zumindest etwas übersichtlicher, den grafischen
Schnickschnack brauchen wir vorerst nicht."

**Was daran wirklich fehlte, war nicht Schönheit.** Das Panel warf alles
in eine flache Liste: Rarität, Anforderungen, Eigenschaften, impliziter
und explizite Mods untereinander ohne jede Trennung. Damit war **nicht
zu erkennen, welcher Mod der implizite ist** — im Spiel trennt ihn eine
Linie ab, hier stand er einfach als erste Zeile zwischen den anderen.

Umgesetzt mit derselben Gliederung wie im Spiel, aber ohne dessen
Rahmen und Schriftbild: dünne `<hr>`-Linien zwischen den Blöcken
(Peters Wahl unter drei vorgelegten Entwürfen), sonst nichts.
`_item_blocks()` liefert die Blöcke als reine Daten ohne Qt und ist
dadurch ohne Fenster prüfbar; `_blocks_to_html()` setzt sie zusammen.

**Zwei inhaltliche Mängel kamen beim Umbau mit ans Licht:**

- *Stilles Abschneiden.* Die alte Grenze von zwölf Zeilen schnitt ohne
  Hinweis ab, und Peters "Pain Crusher" lag mit exakt zwölf Zeilen auf
  der Kante — ein Mod mehr wäre wortlos verschwunden. Die Grenze bleibt,
  sagt jetzt aber Bescheid und verweist auf die vergrößerte Ansicht.
- *Fehlende Mod-Listen.* Dieselbe Lücke wie im Item-Textexport (§4.38):
  angezeigt wurden nur `explicitMods` und `implicitMods`. Ein
  verzauberter Helm und jede Utility-Flasche zeigten damit gerade das
  nicht, was sie ausmacht. Die Feldliste steht seither EINMAL in
  `models` (`ENCHANT_MOD_FIELD`, `EXTRA_MOD_FIELDS`,
  `all_extra_mod_lines`) statt zweimal in der Oberfläche — genau eine
  der beiden Stellen zu vergessen war der Fehler, und beide taten es
  zunächst.

**Der Splitter unten.** Peter, direkt nach dem Umbau: "Kannst du das
Item-Feld unten in der Breite begrenzen durch splitten? Sonst ziehen
sich die horizontalen Linien über die ganze Breite. Ich hätte den
rechten (freien) Bereich hier gerne für unsere Leveling-Infos
(XP/h-Graph) benutzt." Ein waagerechter `QSplitter` trägt jetzt links
`ItemDetail` und rechts `LevelingPanel`, verschiebbar, Startverhältnis
3:1.

**Beide Maße sind gemessen, nicht gegriffen** (Peter, 2026-08-13: "Die
Trennlinienposition können wir ja anhand der Zeilenbreite berechnen.
Können wir den XP-Bereich unten ausrichten/fixieren? Dann wackelt das
beim Item-Wechsel nicht so rum"). Vorher standen dort 900/300 Pixel aus
der Luft.

*Breite* (`ItemDetail.preferred_width`): Über alle 201.426 Mod-Zeilen in
Peters Bestand liegt der Median bei 34 Zeichen, 90 % passen in 58,
**95 % in 68**. Auf 68 Zeichen ist das Panel ausgelegt; der Rest bricht
um, abgeschnitten wird nichts. Die längste gefundene Zeile hat 381
Zeichen (eine Jewel-Beschreibung) — dafür gibt es keine sinnvolle
Panelbreite. Beim Vergrößern des Fensters wächst das Leveling-Feld, das
Item-Detail behält seine Breite: Ein Text, der breiter wird, gewinnt
nichts, die Fläche für den späteren Graphen schon.

*Höhe*: fest, sonst sprang das Panel bei jedem Klick — ein Ring mit zwei
Mods gegen ein Unique mit acht — und mit ihm das Leveling-Feld daneben
und der untere Rand der Tabelle darüber. Da die Höhe dauerhaft reserviert
ist, kostet jede Zeile doppelt, also auch hier gezählt.

**Korrigiert am 2026-08-13, weil die erste Messung die falsche Einheit
zählte.** Sie ergab "14 Zeilen decken 96,5 %" und daraus 300 px. Gezählt
waren aber nur TEXTZEILEN; die Trennlinien zwischen den Blöcken kosten
ebenfalls Platz, und zwar gemessene 16 px — **eine volle Zeilenhöhe je
Linie**, nicht den Bruchteil, der pauschal eingeplant war. Real deckte
das 300-px-Panel damit 91,8 % ab, nicht 96,5 %. Aufgefallen ist es Peter
an einer Karte, deren letzte Mod-Zeile auf dem Rahmenrand stand.

Neu gemessen über 59.043 Items, in der Einheit, auf die es ankommt
(Textzeilen + Trennlinien):

| Einheiten | Panelhöhe | abgedeckt |
|---|---|---|
| 14 | 268 px | 84,1 % |
| 16 | 300 px | 91,8 % ← bisher |
| **17** | **316 px** | **95,5 % ← jetzt** |
| 18 | 332 px | 97,6 % |
| 20 | 364 px | 99,3 % |

`_MAX_UNITS` steht auf 17. Das kostet die Tabelle 16 Pixel und holt die
Abdeckung auf den Stand, der die ganze Zeit behauptet war; die nächsten
zwei Prozent kosten nochmal so viel. Das längste Item braucht 29
Einheiten — dafür Platz vorzuhalten wäre absurd.

**Die Kürzung zählt jetzt dieselbe Einheit.** Sie zählte vorher ebenfalls
nur Textzeilen und meldete deshalb bei einem block-reichen Item gar
nichts, obwohl es überlief — genau das stille Abschneiden, das dieser
Umbau abschaffen sollte, nur durch eine andere Tür. Ein Item mit vielen
kleinen Blöcken zeigt seither weniger Text als eines mit einem großen,
was der Wirklichkeit entspricht. Und der Hinweis selbst wird aus dem
Budget bezahlt: Wird gekürzt, sinkt das Budget vorab um eine Zeile —
sonst schöbe ausgerechnet die Meldung über das Abschneiden das Panel über
seine feste Höhe.

`LevelingPanel` (`ui/leveling_panel.py`) zeigt Stufe, Gesamterfahrung
und die Rate aus §4.34 — dieselben Zahlen wie die Statuszeile, nur
größer und dauerhaft. Der Graph darunter kam einen Tag später dazu
(§4.40); beim Umbau des Detail-Panels blieb die Fläche bewusst leer,
weil er einen Zeitreihen-Speicher braucht und damit ein eigenes
Vorhaben ist.

Fehlt die Rate noch, steht dort *warum* ("Rate follows after the next
zone change") statt eines leeren Feldes — GGG veröffentlicht Erfahrung
erst beim Verlassen einer Zone (§1 in `poe-verhalten.md`), und ein
leeres Feld sähe nach einem Fehler aus. Beim Wechsel auf ein Truhenfach
wird das Panel geleert: Die Anzeige gehört zu EINEM Charakter, eine
stehengebliebene Rate neben einem Fach behauptete einen Zusammenhang,
den es nicht gibt.

Getestet: `tests/test_item_detail.py` (impliziter Mod als eigener Block,
Blockfolge im Ganzen, Verzauberung und Flaschen-Effekt überhaupt
sichtbar, Kürzung sagt es und schweigt sonst, HTML-Maskierung der
Mod-Texte, Höhe bleibt über drei sehr verschiedene Items gleich, Panel
nie kleiner als sein Icon, Breite fasst eine typische Mod-Zeile),
`tests/test_leveling_panel.py` (Anzeige der Werte, Begründung statt
leerem Feld, Leeren beim Fach-Wechsel).

---

### 4.40 Der XP/h-Verlauf: ein Balken je Abschnitt (`ui/xp_graph.py`)

Zwei Sachen an einem Tag, beide von Peter angestoßen (2026-08-13) und
beide am selben Punkt: Die Rate maß nur von Veröffentlichung zu
Veröffentlichung und warf alles davor weg.

**Erstens: die erste Map einer Sitzung lieferte keine Rate.** Peter:
"Ich habe eine Anfangs-XP im Tool gehabt und bin vom Hideout in eine
Map gegangen. Nach der Map (ca. 10 Minuten) zurück ins Hideout und da
habe ich eine End-XP bekommen, aber noch keine Rate, was theoretisch
jetzt möglich wäre."

Er hatte recht, und der Grund ist eine Kette, die sich erst im
Zusammenhang zeigt: Der Weg INS Hideout ändert die Erfahrung nicht (dort
wird nichts verdient), also erzeugt er auch keine beobachtete Änderung.
Nach der Map gab es damit genau EINE, und `_xp_per_hour` verlangte zwei.
Der Nenner — die zehn Minuten in der Map — lag längst gemessen vor
(§4.34), es fehlte nur der Vorgänger im Zähler.

Der stand die ganze Zeit daneben: `_XpWatch.since_experience`, der
Sitzungs-Startwert. Warum er trotzdem nicht allgemein taugt, ist seit
dem 2026-08-10 als Test festgehalten — was in der ersten Änderung
steckt, wurde teils schon VOR dem Programmstart verdient, und gegen die
Zeit seit dem Start gerechnet ergäbe das eine erfundene Rate. Genau so
kam am 2026-08-11 die 1,53-Mrd.-Anzeige zustande.

`_baseline_starts_the_interval()` grenzt deshalb eng ein. Der Startwert
zählt nur, wenn **alle drei** Bedingungen halten:

1. Der Nenner kommt aus der Verweildauer in der verlassenen Zone, nicht
   aus dem vollen Intervall. Ohne eingeschaltete Zonen-Beobachtung
   bleibt es beim alten, vorsichtigen Verhalten.
2. Die Zone wurde erst betreten, nachdem die Sitzung ihren Startwert
   gelesen hatte. Alles seither Dazugekommene gehört damit in diese
   Zone — die Zone davor hätte beim Verlassen eine eigene
   Veröffentlichung ausgelöst, und die wäre eine beobachtete Änderung
   gewesen.
3. Dazu ein Sicherheitsabstand in Höhe des Auslöse-Fensters (10 s):
   Fällt der Programmstart in die ein bis drei Sekunden zwischen einem
   Zonenwechsel und seiner Veröffentlichung, ist der Startwert noch der
   Stand VOR der letzten Zone.

**Zweitens: der Graph.** Peter beantwortete damit auch die Frage, die
seit dem Vortag offen war ("Was kommt auf die x-Achse?"): "Wir zeichnen
einen Graph über die letzten 3 Stunden, das sollte eigentlich reichen.
Die meisten Gamer schließen eine Map innerhalb von 5 Minuten ab. Die
berechnete XP/h des letzten Abschnitts schreiben wir einfach in den
Graph."

Das löst den Einwand auf, an dem die Idee hing. Eine Kurve über
Momentanwerte gibt es gar nicht zu zeichnen — GGG veröffentlicht die
Erfahrung nur beim Zonenwechsel, rund achtmal pro Stunde. Was es gibt,
ist pro Abschnitt eine fertig gemessene Rate, und die hat neben ihrem
Wert auch eine **Dauer**. Also Balken statt Linie, gezeichnet über die
tatsächlich gemessene Zeitspanne:

- Die Breite zeigt, wie lange der Abschnitt gedauert hat. Eine
  Zehn-Minuten-Map und ein Zwei-Minuten-Trial sehen verschieden aus,
  obwohl beide einen Wert liefern.
- **Die Lücken sind echt.** Wo nichts gezeichnet ist, wurde keine
  Erfahrung gemacht — Pause, Stadt, Truhe sortieren. Eine durchgezogene
  Linie müsste dort etwas behaupten.
- Ein Abschnitt mit Verlust (Tod ab Akt 5) hängt rot unter der
  Null-Linie, statt herausgefiltert zu werden — dieselbe Entscheidung
  wie bei `_format_xp_rate`, das das Vorzeichen ebenfalls stehen lässt.

Der Speicher dafür ist `_XpWatch.history`, session-lokal wie alles
andere dort: ein aus der Datei geladener Verlauf zeigte nach einer Nacht
Pause Balken, die mit dem heutigen Abend nichts zu tun haben. Er bleibt
klein — bei acht Veröffentlichungen pro Stunde sind drei Stunden zwei
Dutzend Einträge, und was aus dem Fenster fällt, wird beim Anfügen
verworfen. Die **Anzeige** benutzt ihn ausdrücklich nicht: Sie bleibt
bei der zuletzt gemessenen Rate, weil ein Mittelwert über drei Stunden
etwas anderes beantwortet als "wie schnell komme ich gerade voran".

`MainWindow._watch_rate()` ist seither die einzige Stelle, an der aus
einem Beobachtungsstand eine Rate wird — Anzeige und Graph teilen sie
sich, damit die Kurve nicht etwas anderes behaupten kann als die Zahl
darüber. Die y-Achse skaliert auf die höchste sichtbare Rate; eine feste
Obergrenze gäbe es nicht sinnvoll, weil die Größenordnung zwischen einem
Charakter in Akt 2 und einem in den Maps um Zehnerpotenzen auseinander
liegt. Das Zeitfenster wandert bei jedem Refresh weiter, ein eigener
Timer wäre Aufwand für nichts: Solange ein Charakter offen ist, läuft
ohnehin alle paar Sekunden ein Abruf.

**Eine Map mit Unterbrechung (2026-08-13, am selben Abend).** Peter war
in einer Map, ging kurz Items verkaufen und danach zurück, um sie fertig
zu clearen. Aus dem Log: 6:02 in der Map (+14.643.224 → 145,6 Mio./h),
56 s im Hideout, 1:52 in der Map (+686.080 → 22,1 Mio./h). Beide Werte
sind richtig, aber die Kennzahl nannte danach 22,1 — die Rate des
Aufräumens, nicht die der Map.

Zusammenfassen liegt nahe und war ausdrücklich NICHT gewollt. Peter:
"Zusammenfassen will ich die beiden Balken nicht, weil hier sieht man
wirklich schön wann man raus und wieder rein ist und was das gekostet
hat." Stattdessen eine **dunkelgrüne Fläche hinter den Balken**, über
beide Aufenthalte hinweg, auf Höhe der gemeinsamen Rate (116,4 Mio./h) —
die Lücke bleibt dabei sichtbar und zeigt genau, was der Ausflug gekostet
hat. Dazu eine **gestrichelte Linie** auf der Gesamtrate über alles
Sichtbare; sie steht ruhig, während die Abschnitte springen. Über
*alles* Sichtbare rechnete sie bis zum 2026-08-23 — seither über einen
begrenzten Zeitraum, siehe §4.40.1.

Die gemeinsame Rate ist Erfahrung durch GESPIELTE Zeit, nicht das Mittel
der beiden Raten: (145,6 + 22,1) / 2 wären 83,9 Mio./h, richtig sind
116,4 — der erste Abschnitt war dreimal so lang.

**Dass sich das überhaupt gruppieren lässt, hing an einem Fund in der
Client.txt.** Am Zonennamen ist "zurück in dieselbe Map" nicht von
"nächste Map gleichen Namens" zu unterscheiden, beide schreiben `You have
entered Bramble Valley`. Ein paar Zeilen davor steht aber
`Client-Safe Instance ID = 2308728564`, und die war bei Peters beiden
Betreten IDENTISCH (die des Hideouts dazwischen nicht). `ZoneWatcher`
liest sie seither mit (`last_instance_id`), `_XpWatch.interval_instance`
trägt sie bis in den `XpPoint`.

Die Kennung gehört dabei der Zone, die VERLASSEN wurde — dieselbe
Verschiebung wie beim Zeitstempel, und die Stelle, an der man sich
vertut. Es ist eine DEBUG-Zeile: Fehlt sie, bleibt die Kennung leer und
nichts wird gruppiert. Lieber nicht gruppieren als falsch gruppieren.

**Verluste bekommen höchstens ein Viertel der Höhe (`NEGATIVE_SHARE`,
2026-09-16).** Peter zu seinem Bild: "Durch die Länge dieser Striche
wird der Graph ganz nach oben gedrückt und unleserlich." Ein Tod in
einem 28-Sekunden-Fenster ergab −584 M/h gegen 86 M/h Spitze — der eine
rote Balken nahm 87 % der Höhe, der ganze Verlauf saß auf einem
schmalen Streifen darüber. Eine Verlust-RATE aus einem kurzen Fenster
ist ohnehin ein Messartefakt: Die Strafe ist ein fester Betrag, die Rate
hängt nur davon ab, wie kurz das Fenster war. Der Maßstab folgt deshalb
dem Gewinn (Spitze = oberer Rand des Gewinn-Teils); passt das Tal in
sein Viertel, bleibt alles wie zuvor, sonst endet der Balken am unteren
Rand und trägt eine Bruchmarke (`Layout.clipped`, ein Spalt in
Grundfarbe 4 px über dem Ende — das übliche Zeichen für "reicht weiter
als gezeigt"). Die Schnitt-Linie rechnet mit demselben Maßstab. Mit
einem halben Pixel Toleranz beim Kappen: Ohne Kappung endet das tiefste
Tal rechnerisch GENAU am Rand, ein Rundungsrest machte daraus in der
Gegenprobe eine falsche Bruchmarke.

**Ein Tod in einer Map wird aufgeteilt (2026-12-20).** Peter: "Stimmt der
Graph? ich meine, es gäbe einen negative Ausschlag beim Tod." Er stimmte,
zeigte aber nur das Netto: Fünf Minuten hatten rund 10,0 Mio. gebracht,
der Tod 10,1 Mio. gekostet, übrig blieb ein Strich von einem Pixel. Jetzt
steht das Verdiente grün nach oben und der Verlust rot nach unten
(`XpPoint.lost`, `Layout.losses`). Beides ist gerechnet, der Tooltip
schreibt "≈" davor.

- Die Strafe ist 10 % der Stufe (Wiki). Gegen die Gem-Mitschrift seit
  August geprüft: fünf Verluste, der größte 7,66 %, keiner über 10.
- `experience.death_loss` rechnet nur, wo es eindeutig ist: nur Maps, kein
  Aufstieg im Abschnitt, vorher mindestens 10 % Fortschritt je Tod. Unter
  den Stufenanfang fällt niemand (real: 3,8 % → genau 0,0 %). Sonst bleibt
  es beim Netto wie bisher.
- Peter dazu: "pass auf dass das nicht wieder ausufert". Der Verlust
  bekommt höchstens 15 % der Höhe (`LOSS_SHARE`), und **Gerechnetes setzt
  nie den Maßstab**: Ein Tod nach zehn Sekunden ergäbe 3,6 Mrd./h
  "verdient" und machte aus allen anderen Balken Striche. Was oben
  hinausragt, wird gekappt und trägt die Bruchmarke (`clipped_top`).
- Das Brutto (§4.40.1) zählt den Abschnitt mit dem, was er ohne Tod
  gebracht hätte.
- Verläufe von vor der Änderung haben kein `lost` und bleiben, wie sie
  waren. Zonen-Tabelle und Level-Prognose rechnen unverändert.

#### 4.40.1 Der Zeitraum, für den der Schnitt gilt (2026-08-23)

Peter, mit einem Bild seines Leveling-Feldes: "Wenn ich mir den
XP-Bereich anschaue, sollten wir die durchschnittlich 2M XP/h unbedingt
ändern. Wir müssen auf alle Fälle irgendwie kenntlich machen, für
welchen Bereich die gelten."

Auf dem Bild standen zwei Balken ganz rechts, zusammen keine zehn
Minuten — und quer über die volle Breite die gestrichelte Linie mit
"⌀ 2M". **Die Zahl war richtig, die Aussage über ihren Geltungsbereich
falsch.** Der Schnitt rechnete über alles Sichtbare, die Achse darunter
sagte "3 h ago → now", und beides zusammen behauptete drei Stunden, die
nie gemessen wurden. Ein Fehler ohne Rechenfehler: Jeder Wert stimmte,
die Zeichnung log.

**Der Zeitraum** (`average_window`) beginnt seither beim JÜNGSTEN dieser
drei Ereignisse — Peters Vorgabe, "der Zeitpunkt seit dem letzten Level
zusammen mit der aktuellen Sessionlänge (hier aber maximal 3 h)":

1. drei Stunden zurück, die Breite des Graphen,
2. der letzte Levelaufstieg,
3. das Ende der letzten Pause von mehr als 30 Minuten.

Die **30 Minuten** sind nicht gegriffen: GGG veröffentlicht die
Erfahrung im laufenden Betrieb mit Abständen von anderthalb bis
siebzehn Minuten (gemessen, §4.35). Jede Schwelle in dieser
Größenordnung würde mitten im Spielen trennen — derselbe Grund, aus dem
`_XpWatch` für die Rate ganz ohne Pausenerkennung auskommt. Dreißig
Minuten lassen fast das Doppelte Luft und erkennen trotzdem jede Pause,
die den Namen verdient.

**Der Abschnitt MIT dem Levelaufstieg zählt noch dazu.** Der Aufstieg
fällt mitten in eine Zone, die Veröffentlichung danach trägt schon die
neue Stufe. Ihn auszuschließen hieße, direkt nach einem Aufstieg gar
keinen Schnitt zu haben; ihn mitzunehmen kostet den Teil der Zone vor
dem Aufstieg. Die kleinere Ungenauigkeit gewinnt.

**Gezeichnet** wird der Zeitraum, statt ihn zu behaupten (Peters
Vorgabe): Über seiner Strecke ist die Linie dick (3 px) und
durchgezogen, davor bleibt sie dünn und gestrichelt — dort GILT der
Schnitt nicht, dort ist er nur noch Vergleichsmaß für die älteren
Balken. Dazu steht die Länge der Strecke neben der Zahl
("⌀ 2M · 34 min"), weil die x-Achse nur ihre beiden Enden beschriftet
und man die Länge sonst schätzen müsste.

**Wo die Beschriftung steht, ist eine eigene Entscheidung** (Peter,
2026-08-24, mit einem Bild: "ich kann die XP/h hier nicht lesen"). Sie
stand über der Linie — bei einem Schnitt dicht unter der Spitze landete
sie dadurch oberhalb des Widgets und obendrein in der Spitzen-
Beschriftung. `label_top()` weicht seither unter die Linie aus, hält aber
die erste Zeile frei (dort steht die Spitze) und bleibt im Bild. Als
reine Funktion neben dem Widget, weil sich eine Platzierung sonst nur
mit dem Auge prüfen lässt.

Das Dunkelgrün ist gemessen, nicht gewählt (CIEDE2000 gegen alles,
worauf die Linie zu liegen kommt): Hintergrund ΔE 32,5, Map-Fläche 11,9,
Balken 21,4. Ein Schritt dunkler (Mischfaktor 0,45 statt 0,35)
verschwände auf der Map-Fläche — ΔE 6,0.

#### 4.40.3 Netto neben Brutto (2026-09-23)

Peter, vor einem Bild mit vier Toden: "Ich bin mir nicht sicher, ob das
was ich hier sehe, sinnvoll ist oder nützlich." Sein Schnitt stand auf
89K/h bei 39 Mio. Spitze. Nachgerechnet war das richtig: Sein
Erfahrungsstand war in 23 Minuten Spielzeit von 760.801.967 auf
760.830.614 gestiegen — **28.647 XP, netto fast nichts**, weil drei Tode
alles wieder auffraßen.

Die Zahl war also die wertvollste im ganzen Feld und sah trotzdem nach
einem Defekt aus, weil in derselben Anzeige oben fett "17.7M XP/h" stand
(die Momentanrate des letzten 106-Sekunden-Abschnitts). Zwei richtige
Zahlen, die sich zu widersprechen scheinen.

Neben dem Netto steht deshalb das Brutto: die Rate über die Abschnitte
OHNE Verlust (`gross_rate`), also "so schnell kam Erfahrung herein, wenn
nichts schiefging". Der ABSTAND der beiden ist der Preis des Sterbens —
und damit die Antwort auf die Frage, die man sich vor dem Graphen
wirklich stellt: Lohnt die Map-Strategie noch, oder sterbe ich zu oft?
Aus "⌀ 89K · 23 min" wird "⌀ 85K net · 34M gross · 22 min".

Seit 2026-12-20 wird der Verlust eines Todes in einer Map
herausgerechnet (§4.40, `lost`). Wo er nicht bekannt ist, wird weiter nach
dem VORZEICHEN des Abschnitts abgegrenzt, nicht nach den Toden:
Ein Tod in einem Abschnitt, der unterm Strich noch Gewinn brachte, bleibt
im Brutto. Das ist die vorsichtigere Seite (das Brutto fällt eher zu
klein aus).

Das Brutto erscheint nur, wenn im Zeitraum überhaupt etwas verloren ging
— sonst stünde dieselbe Zahl zweimal in einer Zeile, die ohnehin knapp
ist (nativ gemessen: der längste mögliche Wortlaut passt in Peters
520 px).

**Ein negativer Schnitt wird jetzt ebenfalls gezeichnet.** Vorher hing
die Linie an `average > 0` und verschwand genau dann, wenn sie am
meisten zu sagen hatte: Wer unterm Strich Erfahrung verliert, soll das
sehen — die Linie rutscht dann unter die Null-Linie in den Verlust-
Bereich.

Passt sie dort nicht mehr hinein, bleibt die LINIE weg und nur die Zahl
steht da. Der Verlust-Bereich hat ein Viertel der Höhe (§NEGATIVE_SHARE),
ein Schnitt jenseits von einem Drittel der Spitze liegt darunter. Zuerst
war sie am unteren Rand geklemmt — sie zerschnitt dann den gekappten
Balken wie eine zweite Bruchmarke und behauptete obendrein eine Höhe, die
nicht stimmt. Aus demselben Anlass werden die Bruchmarken jetzt NACH der
Schnitt-Linie gezeichnet (wie die Todes-Dreiecke): Eine Linie, die über
der Marke liegt, macht aus dem gekappten Balken wieder einen ganzen.

Was bleibt: Bei einem Schnitt nahe null liegen Schnitt- und Null-Linie
praktisch aufeinander, was wie ein Zeichenfehler aussieht. Mit der
Beschriftung daneben ist wenigstens erklärt, warum die Linie dort liegt;
sie zu versetzen wäre eine Lüge über ihre Höhe.

**Was dafür an Daten dazukam:** `XpPoint.level`, die Stufe zum Zeitpunkt
der Veröffentlichung. Ohne sie ließe sich der letzte Aufstieg im Verlauf
nicht finden. Stufe 0 heißt "unbekannt" und trennt nie — lieber gar
nicht trennen als an einer erfundenen Stelle. Der gespeicherte Verlauf
(§4.44) steht deshalb auf `VERSION = 2`; ein Stand ohne Stufe wird
verworfen statt über einen Aufstieg hinweggerechnet.

Die Geometrie steht als reine Funktion (`graph_layout`) neben dem
Widget. Fehler in einer Zeichenroutine findet man sonst nur mit dem
Auge, und das skaliert schlecht auf Fälle wie "Abschnitt von zwei
Sekunden" (Mindestbreite, sonst unsichtbar — und ausgerechnet die
kurzen Abschnitte tragen die höchsten Raten).

Getestet: `tests/test_xp_graph.py` (rechter Rand ist das Jetzt, Breite
folgt der Dauer, Lücken bleiben Lücken, Ausscheiden nach drei Stunden,
Verlust unter der Null-Linie, Mindestmaße, leere Achse,
Achsenbeschriftung gröber als die Zahl daneben; für §4.40.1: der
Aufstieg und die Pause beenden den Zeitraum, siebzehn Minuten Lücke
dagegen nicht, unbekannte Stufen trennen nie, die Strecke beginnt am
Anfang ihres ersten Abschnitts und läuft nicht aus dem Bild),
`tests/test_main_window_helpers.py` (Peters Ablauf Hideout → Map →
Hideout liefert jetzt eine Rate; die drei Gegenproben zu den
Bedingungen oben; Verlauf wächst je Abschnitt, vergisst nach drei
Stunden und kommt im Widget an).

#### 4.40.2 Death Counter und Todes-Marker (Client.txt)

Anlass (Peter, 2026-09-13): Vier Tode an einem Abend, aber aus den
XP-Balken waren nur drei zu erahnen — und selbst die falsch verteilt.
Die XP-Deltas sind NETTOWERTE je Messfenster: Ein Tod in einem
11,5-Minuten-Fenster mit gutem Fang verschwand komplett im Grün (netto
+1,9 Mio.), während das Minus eines anderen Fensters wie ein Doppel-Tod
aussah (FALLSTRICKE #83). Tode werden deshalb NICHT aus der Erfahrung
abgeleitet, sondern aus der Client.txt gelesen — dort steht jede
"`<Name> has been slain.`"-Zeile mit Zeitstempel und Charakternamen,
zu 100 % zählbar.

Bausteine:

- **`zone_watcher._DEATH_LINE` + Signal `death_seen(name, datetime)`:**
  Der laufende Watcher meldet jeden neuen Tod sofort (gleicher
  Tail-Mechanismus wie Zonenwechsel). Der Zeitpunkt kommt aus der
  Log-Zeile selbst, nicht von der Ankunft des Ereignisses.
- **`zone_watcher.deaths_since(path, cutoff)`:** Volle Durchsicht der
  Datei ab einem Zeitpunkt (typisch: jetzt minus 24 h), Name →
  Zeitpunkte. Läuft beim Anlegen des Watchers
  (`_apply_zone_watcher_config`), damit der Zähler einen App-Neustart
  übersteht — der Watcher selbst beginnt am Dateiende. ~10 MB mit
  Substring-Vorfilter, einmalig, unkritisch.
- **`MainWindow._deaths`** (Name → Zeitpunkte) mit
  `_recent_deaths(name)`: ROLLIERENDE 24 h (`DEATH_WINDOW`) statt
  Kalendertag — Peter, 2026-09-14: "Die meisten Gamer zocken über
  Mitternacht hinaus und das ist dann blöd, wenn das zurückgesetzt
  wird." Gefiltert wird beim ANZEIGEN, nicht beim Sammeln; alte
  Einträge fallen von selbst heraus. In einer Gruppe landen auch
  fremde Namen im Wörterbuch; sie stören nicht, die Anzeige fragt nur
  nach dem gezeigten Charakter.
- **Kopfzeile im Leveling-Feld:** "☠ 4 deaths (24 h)" unter der Rate.
  `recent_deaths=None` (keine Client.txt beobachtet) lässt die Zeile
  ganz weg — eine "0" wäre eine Behauptung ohne Beleg.
- **Marker im Graphen:** `graph_layout(..., deaths=...)` →
  `Layout.marks`, gezeichnet als kleine rote Dreiecke (9 × 6 px,
  DASH_BAD), die von der Oberkante herabhängen — als LETZTES im
  `paintEvent`, damit weder ein grüner Balken (in dessen Netto der Tod
  verschwunden ist) noch die Schnitt-Linie das Dreieck verdeckt; bei
  einem einzigen Balken liegt die Schnitt-Linie genau an der Oberkante.
  Die erste Fassung (v0.13.0) zog Linien über die volle Plothöhe;
  Peter, 2026-09-16: "das versaut die ganze Anzeige" — vier senkrechte
  Striche schnitten den Graphen in Stücke. Die Wanduhr-Zeiten der
  Client.txt rechnet `_show_leveling` auf die monotone Uhr des Graphen
  um (`now_mono - (now_wall - t)`); Marker erscheinen auch ohne einen
  einzigen Balken.

Getestet: `tests/test_zone_watcher.py` (Fenster- und Namens-Zuordnung,
fehlende Datei, Live-Ereignis mit Zeit aus der Zeile, kein Übersprechen
auf Zonen-/Inventar-Signale), `tests/test_xp_graph.py` (Marker-Position,
Fenster-Grenze, Marker ohne Balken), `tests/test_leveling_panel.py`
(Zeile mit Singular/Plural, ohne Client.txt keine Zeile),
`tests/test_main_window_helpers.py` (rollierendes 24-h-Fenster, Ereignis
landet im Zähler).

---

**Geschätzte Abschnitte werden blasser gezeichnet** (`XpPoint.estimated`,
`_ESTIMATED_ALPHA = 0.45`). Sie stammen nicht aus einer eigenen Messung,
sondern aus dem Rückblick in die Client.txt (§4.54). Peters Wahl unter
drei Vorschlägen (2026-09-22): "blasser, sonst gleich" — eine Schraffur
wird bei drei Pixel schmalen Balken unruhig, ein Umriss frisst den
Balken ganz auf. Echte Transparenz statt einer vorgemischten Farbe, weil
ein Balken auch über einer Gruppenfläche liegen kann.

Nativ nachgemessen (CIEDE2000, nicht offscreen): Der blasse Balken
(`#425e39`) steht mit ΔE 29,8 gegen den gemessenen und mit ΔE 26,3 gegen
den Hintergrund — beides eindeutig. Liegt er auf einer Gruppenfläche,
hebt er sich mit ΔE 14,8 davon ab. Der einzige knappe Abstand ist der zur
Gruppenfläche NEBEN ihm (ΔE 5,4): Zwei abgeschwächte Grüntöne, die
Verschiedenes bedeuten. Das ist hinnehmbar, weil eine Gruppenfläche nur
bei mehreren Abschnitten derselben Map entsteht und dann ohnehin einen
Balken trägt.

Im Schnitt zählen sie mit: Die gespielte Zeit ist exakt, der Zuwachs
gemessen — geschätzt ist allein die Aufteilung. Eine Linie über Balken
zu ziehen, die nicht mitzählen, wäre die unehrlichere Variante.

**Abschnitte rund um einen GGG-Ausfall (2026-12-18):** Nach 502-Antworten
kann der erste gelungene Abruf einen älteren Stand tragen. Ein Abschnitt,
in dessen Verlauf der Worker "offline" meldete, wartet deshalb auf den
nächsten und wird mit ihm zu einem Balken zusammengelegt
(`_merge_after_outage`). Das ist gröber, aber nicht falsch. Ein
veralteter Stand ist an der Antwort selbst nicht zu erkennen;
zusammenzulegen ist die einzige Rechnung, die ihn nicht braucht.
Einzelheiten: FALLSTRICKE #114.

**Offline-Phasen im Graphen (2026-12-18):** Peter: "Wir könnten die
ermittelten Offline-Zeitpunkte in unserem Leveling-Graph mit einfügen",
und zur Farbe: "evtl. besser in unserer offline-Farbe?". Ein 4 px hoher
Streifen in `theme.OFFLINE_COLOR` (#d9a441, das "Offline" der
Statuszeile) direkt unter der Zeichenfläche, auf der Zeitachse — nicht
als Fläche hinter den Balken, die ist für die Map-Gruppen vergeben, und
nicht rot, Rot heißt hier Verlust und Tod. Einzelne verpasste Antworten
(ein 502 zwischen zwei gelungenen Abrufen) bleiben als 2-px-Strich
sichtbar. Der Tooltip nennt Anfang, Ende und Dauer, bei einer laufenden
Phase "since …"; liegt ein Balken darüber, stehen beide Texte
untereinander. Quelle ist `offline_changed` des Workers
(`MainWindow._note_outage`); gespeichert in der XP-Verlaufsdatei unter
`outages` (Wanduhr, ohne Versionssprung). Eine beim Speichern laufende
Phase endet dort beim Speichern, nach einem Neustart ist ihr Ende
unbekannt. An Peters Log vom 2026-12-18: 39 einzelne 502/503 zwischen
15:04 und 17:24 — vorher sechs Tage ohne einen.

---

### 4.41 Verbindungs-LED in der Statuszeile

Peter, 2026-08-13, unmittelbar nach der Wartungs-Auswertung (§4.12):
"Wir könnten während der Wartungsdauer eine LED rot leuchten lassen und
wenn die Wartung vorbei ist, diese wieder auf grün setzen."

Ein farbiger Punkt links vom Offline-Banner, in derselben Ampel wie das
Rate-Limit-Dashboard. **Kein neuer Zustand und keine neue Erkennung** —
die LED hängt an `offline_changed`, das es seit §4.12 gibt und das genau
an den beiden gewünschten Flanken feuert.

**Warum drei Zustände und nicht zwei.** Das Offline-Banner kann nur
"kaputt" sagen: Im Normalfall ist es leer, und leer heißt sowohl "alles
in Ordnung" als auch "noch nichts versucht". Genau diese Lücke soll die
LED schließen, also darf sie sie nicht selbst wieder aufreißen.

| Farbe | Bedeutung | Ausgelöst von |
|---|---|---|
| Grau | Noch kein Abruf — nicht angemeldet, oder nichts gelaufen | Start, `_on_login_required` |
| Grün | Letzter Abruf erfolgreich | `_on_logged_in`, `offline_changed(False)` |
| Rot | GGG nicht erreichbar (Wartung/kein Netz) | `offline_changed(True)` |

Zwei Anschlüsse daran sind nicht offensichtlich:

- **Der Login färbt grün.** Ohne ihn bliebe die LED eine ganze
  störungsfreie Sitzung lang grau: `offline_changed` meldet nur
  ZUSTANDSWECHSEL, und wer nie offline war, bekommt nie ein Signal. Der
  Login ist selbst ein geglückter Abruf (`/profile`) und damit der
  Beleg, der für Grün fehlt.
- **Ein abgelaufenes Token färbt GRAU, nicht rot.** Ohne Token fragen wir
  gar nicht erst (§`_skip_unauthenticated`). Über GGGs Erreichbarkeit
  sagt das nichts — Rot hieße "GGG ist weg", obwohl der Server
  einwandfrei laufen kann. Der Logout läuft über denselben Weg
  (`LogoutJob` → `login_required`) und braucht deshalb keinen eigenen
  Anschluss.

Farben in `theme.py` (`LED_UNKNOWN`/`LED_ONLINE`/`LED_OFFLINE`), Zustände
als Tabelle `MainWindow._LED_STATES` mit Farbe UND Tooltip nebeneinander:
Die LED allein sagt "rot", der Tooltip sagt, was das für die angezeigten
Daten bedeutet. Dieselbe Legende steht im Hilfe-Fenster unter "Getting
started", gebaut aus denselben Konstanten.

Getestet: `tests/test_main_window_helpers.py` (Startfarbe grau, beide
Flanken der Wartung, Login färbt ohne Störung grün, Token-Ablauf grau
statt rot).

---

### 4.42 Gem-Fortschritt über dem XP-Graphen (`ui/gem_progress.py`)

Peter, 2026-08-13: "Oberhalb des XP-Graphen machen wir einen Bereich in
dem die XP als vertikale Linie je Gem zur nächsten Stufe prozentual
angegeben sind und einen dunklen Bereich mit hellem Bereich füllen ...
Dadurch sollte man gut erkennen können ob ein Gem fertig auf Stufe 20
gelevelt ist."

Ein schmaler Balken je Sockel-Gem (5 px breit, 60 hoch), in der Farbe des
Attributs, das es verlangt; der helle Teil ist der Fortschritt zur
nächsten Stufe, der dunkle der Rest. Reihenfolge wie in der Paperdoll,
Tooltip je Balken mit Name, Stufe und Prozentwert.

**Die schwierigste Frage daran beantwortet GGG selbst.** "Ist das Gem
fertig?" wäre aus Stufe und Gem-Art herzuleiten — ein Awakened-Gem ist
bei 5 fertig, ein normales bei 20, ein korrumpiertes kann bei 21 stehen.
Nichts davon ist nötig: Über Peters 449 Sockel-Gems (16 Charaktere)
steht die Stufe im Klartext als `"20 (Max)"`, `"5 (Max)"`, `"21 (Max)"`,
und genau diesen 226 Gems fehlt zugleich das `Experience`-Feld. Zwei
unabhängige Merkmale, beide ohne Rechnerei.

Daraus drei Zustände, jeder an echten Daten abgezählt:

| Zustand | Merkmal | Anzahl | Darstellung |
|---|---|---|---|
| Fertig | "(Max)" in der Stufe, kein Erfahrungsfeld | 226 | voller Balken in der gesättigten Gem-Farbe |
| **Wartet auf einen Klick** | Balken voll, aber nicht Max | **65** | Füllung + gelbe Kappe |
| Am Leveln | Fortschritt < 1 | 157 | Füllung + gelbe Erfahrungslinie |

**Der mittlere Zustand ist nicht kosmetisch.** Gems steigen in PoE nicht
von selbst auf (`poe-verhalten.md` §4); ein voller Balken unterhalb der
Höchststufe ist Charakterstärke, die auf einen Mausklick wartet — 65
Stück allein in Peters Bestand. Ohne eigene Markierung sähe das aus wie
"fertig", und genau das ist die Frage, die der Streifen beantworten soll.
Die Kappe trägt die Warnfarbe des Rate-Limit-Dashboards, mit derselben
Bedeutung: hier passiert nichts von allein.

Fehlen BEIDE Merkmale (weder "(Max)" noch Erfahrung), bleibt der Balken
leer statt voll: Ein voller Balken hieße "fertig", und das wäre eine
Behauptung ohne Grundlage. In Peters Bestand tritt der Fall seit dem
Jewel-Filter (s. u.) nicht mehr auf — der frühere Einzelfall WAR das
Jewel —, aber GGG darf jederzeit ein Gem ohne diese Felder liefern.

#### Die Höhe ist die Stufe, nicht der Fortschritt

Peter, 2026-08-16: "Die aktuelle Stufe des Gems ist wichtiger als die
aktuelle Erfahrung." Die erste Fassung füllte den Balken mit dem
Fortschritt zur nächsten Stufe. Damit standen bis zu 33 Balken auf
zufälligen Prozentwerten und sahen alle gleich wichtig aus — man konnte
dem Streifen ansehen, wie weit einzelne Gems im Moment sind, aber nicht,
wie weit der Charakter ist. Mit der Stufe als Höhe wird er zu einem
Profil: Welches Gem hängt zurück, sieht man ohne einen einzigen Tooltip.

Drei Dinge stehen jetzt gleichzeitig im Balken:

| Element | Bedeutung | Warum so |
|---|---|---|
| Füllhöhe, Gem-Farbe | Stufe / 20 | die Hauptaussage, deshalb die Fläche |
| 1 px Linie, `GEM_XP_LINE` (#ffff00) | Fortschritt zur nächsten Stufe | nachgeordnet, deshalb eine Linie |
| Voller Balken, gesättigte Farbe (`GEM_COLORS_DONE`) | fertig | keine Kontur, sondern Farbe (s. u.) |
| Gelbe Kappe, `DASH_WARN` | wartet auf einen Klick | unverändert |

**Die Erfahrungslinie läuft über die ganze Balkenhöhe, nicht innerhalb
der Stufe.** Innerhalb wäre ihr Spielraum eine Zwanzigstel-Höhe, bei
60 px also 3 px — eine Linie, die sich nicht bewegt, ist Zierde. Über
die volle Höhe gelesen sagt sie dasselbe (Fortschritt in Prozent) und
ist ablesbar. Bei 0 % und 100 % hält ein Anschlag sie im Balken, statt
sie unten heraus- oder oben wegfallen zu lassen.

**Unter der Linie: ein halbdurchsichtiges gelbes Rechteck für den
Gewinn dieser Sitzung** (Peter, 2026-09-16: "gelbe Rechtecke, welche
die Erfahrung seit dem letzten Refresh der Anzeige widerspiegeln; falls
es über ein Level rausgeht, einfach dann von unten ganz auffüllen").
Anker ist der SITZUNGSBEGINN, nicht der letzte Abruf: An Peters
Gem-XP-Mitschrift vom 2026-09-13 gemessen ist der Sprung je
Veröffentlichung im Median 1 % (0,6 px im 60-px-Balken), neun von zehn
liegen unter 3,6 px, und 592 von 630 Abrufen ändern gar nichts — ein
Rechteck je Abruf wäre unsichtbar oder würde flackern. Seit
Sitzungsbeginn wächst es dagegen über den Abend auf lesbare Höhe. Der
Anker (`GemProgressBar._baseline`, Gem-ID → (Stufe, Fortschritt)) wird
beim ersten `set_gems` gesetzt, das ein Gem zeigt, und überdauert
Charakterwechsel — die Gem-ID ist kontoweit eindeutig. `gain_span`
liefert die Kanten: alter bis neuer Stand, oder vom Boden bis zum
neuen Stand, wenn die Stufe gestiegen ist (der alte Stand liegt dann
in einer anderen Stufe). Alpha 110, damit die Stufenfüllung darunter
lesbar bleibt; die Linie darüber bleibt voll gesättigt als scharfe
Kante des aktuellen Stands. Der Tooltip nennt den Gewinn mit
("+12% this session").

**Der Tooltip ist eine Tabelle ALLER Gems, die Zeile des Balkens unter
der Maus hervorgehoben** (Peter, 2026-09-16: "die Gems mit Namen als
Tabelle und Level-Completeness-Balken ... wenn ich mich mit der Maus
über die einzelnen vertikalen Balken bewege, wird der entsprechende
Gem auch im Tool-Tip hervorgehoben"). Bei dreißig Balken beantwortet
ein Einzel-Tooltip "welches Gem ist das?" nur balkenweise; die Tabelle
auf einen Blick. Je Zeile: Farbpunkt und Name, Stufe, Stufen-Balken
(zehn Blockzeichen █░ nach Stufe/20 in der Gem-Farbe — echte Rechtecke
zeichnet Qts Rich Text im Tooltip unsauber, Zeichen in fester Schrift
sitzen zuverlässig), Fortschritt zur nächsten Stufe, Sitzungsgewinn
(`GemProgressBar.table_html`). Die hervorgehobene Zeile ist fett und in
der Palette-Highlight-Farbe hinterlegt.

**Kein `QToolTip`, sondern ein eigenes Fenster (`_GemTable`).** Die
erste Fassung lief über `QToolTip.showText` und verschwand bei Peter
sofort wieder: Bei dreißig Gems ist die Tabelle rund 500 px hoch,
passt nicht mehr UNTER den Streifen, und Qt schiebt sie darüber —
genau unter die Maus. Der Streifen bekommt ein Leave, Qts
Tooltip-Mechanik blendet aus. Mit sechs Gems im Test passte sie
darunter, dort fiel es nicht auf. `_GemTable` ist ein
`Qt.ToolTip`-Fenster mit `WindowTransparentForInput`: Es kann unter
der Maus liegen, ohne dem Streifen die Maus zu nehmen. Sichtbarkeit
steuert allein der Streifen — Erscheinen beim `QEvent.ToolTip` (Qts
Verweil-Verzögerung bleibt), Textwechsel in `mouseMoveEvent` (mit
`setMouseTracking`), Verschwinden bei `leaveEvent`/`hideEvent` und
über einen Anwendungs-Eventfilter bei Klick, Rad und Fensterwechsel
(dieselben Anlässe wie bei Qts Tooltips). Platziert wird nur beim
Erscheinen, bündig mit dem linken Rand des Streifens, darunter oder —
wenn dort kein Platz ist — darüber; beim Wandern der Hervorhebung
bleibt die Tabelle stehen. Aussehen wie ein Tooltip: Palette und
Schrift von `QToolTip`, Rahmen per `PE_PanelTipLabel`.

Zwei Dinge nur nativ zu sehen: Rich-Text-Tooltips und -Labels
brechen um — deshalb geschützte Leerzeichen in allen Textzellen, sonst
standen "Raise Zombie" und "34% to next" zweizeilig (und NUR im Text:
Die erste Ersetzung traf auch das Leerzeichen im `<span style`-Tag des
Farbpunkts, der dann grau blieb). Und die Highlight-Farbe der Palette
(blau) trägt fetten Text gut.

**Stufe/20 gilt stur, auch für Gems mit kleinerer Höchststufe.** Über
Peters 6248 Gems gezählt gibt es solche zuhauf (Portal, Quickstep,
Convocation, Detonate Mines = 1; Empower/Enhance/Enlighten = 3; Brand
Recall = 6), und ihre Höchststufe steht in keinem API-Feld — sie wäre
nur über eine gepflegte Namensliste zu erraten, die mit jeder Liga
veralten würde. Nötig ist das nicht: Sobald so ein Gem fertig ist, trägt
es "(Max)" und wird voll gezeichnet. Nur ein *unfertiges* Enlighten
steht zu tief im Balken — und das ist der Zustand, in dem "hier fehlt
noch etwas" ohnehin stimmt.

**Fertige Gems sind ein voller Balken in der gesättigten Gem-Farbe**
(Peter: "Fertig gelevelte Gems werden einfach als intensiver 5px Balken
dargestellt, z.B. 0xff0000"). Vier Farben, nicht eine: Ein einheitliches
Rot für alles Fertige würde bei 226 von 449 Gems die Attribut-Zuordnung
wegwerfen, also bei der Hälfte des Streifens. Zu Grau gibt es keine
gesättigte Fassung, dort ist Weiß die Entsprechung (Peter: "bei weißen
Gems benutzen wir Grau ↔ Weiß"). Die gelben Gems, die es seit kurzem
gibt, fallen über denselben Weg wie jedes unbekannte Farbkürzel dorthin,
ohne dass wir das Kürzel kennen müssten — in Peters Bestand kommt keines
vor (S 179, I 170, D 120, G 4).

Gemessen, weil eine Farbentscheidung ohne Zahl geraten ist: fertig gegen
levelnd liegt bei ΔE2000 = 16,6 (rot) bis 31,4 (blau), in derselben
Größenordnung wie der hell/dunkel-Unterschied im Balken selbst (21–30),
der nachweislich lesbar ist. Die vier fertigen Farben liegen 33–87
auseinander, die Attributfarbe bleibt also erkennbar. **Für Flächen ist
ΔE2000 das richtige Maß, nicht WCAG-Kontrast**: Der misst Helligkeit und
gilt für Text auf Grund; nach ihm hätten reines Rot und das gedämpfte
Rot nur 1,06:1, obwohl sie sofort zu unterscheiden sind.

#### Warum es kein gelber Rahmen wurde

Der erste Anlauf am selben Tag war genau das: ein gelber Rahmen um
fertige Gems. Er war gebaut, gemessen und gemeldet — und Peter konnte
ihn auf seinem Schirm nicht finden. Der Grund: Ein fertiges Gem hat
einen VOLLEN Balken, der Rahmen lag also auf der hellen Gem-Farbe, mit
1,13:1 gegen Grün und 1,01:1 gegen Grau. Physisch vorhanden, optisch
nicht existent. Mein erster Reparaturversuch — die Füllung um einen
Pixel einrücken — war sogar pixelgleich wirkungslos, weil der Rahmen
zuletzt gezeichnet wird und die Füllung darunter ohnehin überdeckt
(nachgemessen: 0 von 300 Pixeln verschieden). Was dann half, war ein
dunkler Nachbar: die Gem-Farbe nur noch als 1 px Kern, links und rechts
Hintergrund, dann der Rahmen.

Das funktionierte, aber der Preis war die Gem-Farbe selbst — von 5 px
Balken blieb 1 px Farbe übrig. Peters Neuentwurf löst dasselbe Problem
ohne diesen Preis, und daraus die Regel: **Auf 5 px Breite trägt eine
Farbfläche, keine Kontur.** Der Rahmen samt `_MAXED_CORE_W` ist wieder
entfernt.

**Der leere Teil eines Balkens war ebenfalls unsichtbar**, aus demselben
Grund und im selben Bildschirmfoto: 1,02–1,21:1 gegen den Hintergrund.
Balken mit wenig Füllung sahen dadurch aus wie Lücken im Streifen, und
"hier steckt kein Gem" ließ sich nicht von "Gem auf Stufe 3"
unterscheiden. `_EMPTY_DIM` von 0,68 auf 0,45 gesenkt: jetzt 1,44–2,29:1.

Beides zusammen ist eine Lehre über das Vorgehen: **Farben gehören
gemessen, nicht begutachtet** — und zwar gegen den Hintergrund, auf dem
sie wirklich liegen. Der Offscreen-Betrieb der Tests hat eine HELLE
Palette (das dunkle Aussehen kommt von Windows, nicht von einer eigenen
Palette), deshalb setzen die Tests die Fensterfarbe selbst auf ein
Dunkelgrau, bevor sie Pixel vergleichen.

**Nicht jedes ``socketedItems`` ist ein Gem.** Peter, 2026-08-16: "Belt
gibts glaube ich nicht für Gems, nur für Jewels." Er hat damit einen
Fehler aufgedeckt: Ein Abyss-Jewel sitzt in derselben Liste wie die
Gems, levelt aber nicht — und bekam einen eigenen, ewig leeren Balken.
Genau dieses eine Jewel war jener vermeintliche Sonderfall "ein Gem,
dessen Stufe die API nicht mitliefert", der hier und im Modul-Docstring
als bekannte Ausnahme vermerkt stand. Seit der Filter auf ``frameType
== 4`` steht, bleibt in seinem Bestand kein Balken ohne Beleg
(448 Gems: 227 fertig, 65 wartend, 156 am Leveln).

Nebenwirkung des Filters, die zweimal zugeschlagen hat: Testhilfen und
die Demo-Daten für die README-Bilder bauten Gems **ohne**
``frameType``. Beide mussten nachziehen — wer Daten nachbaut, muss
nachbauen, was der Code prüft.

**Gem-Farben sind hier richtig**, anders als bei der Zeilen-Markierung
(§4.33): Dort ging es um EIN Item, in dem mehrere verschiedenfarbige Gems
gleichzeitig aufsteigen können, weshalb Grün gewählt wurde. Hier hat
jedes Gem seinen eigenen Balken.

Getestet: `tests/test_gem_progress.py` (alle drei Zustände, Awakened und
korrumpierte Höchststufen, fehlende Belege, Farbzuordnung samt "G" und
leer, Reihenfolge, Ausblenden ohne Gems, Zeichnen aller Zustände). Die
Darstellung wird an Pixelspalten des ECHTEN Widgets geprüft, auf einer
selbst gesetzten dunklen Palette: Höhe folgt der Stufe und nicht dem
Fortschritt (Stufe 10 bei 90 % Fortschritt füllt halb), Deckel bei
Stufe 21, Erfahrungslinie über die ganze Höhe (25 % und 75 % liegen
30 px auseinander) und an beiden Enden im Balken, fertiges Gem
einfarbig satt und ohne Linie, fertig gegen Stufe 20 unterscheidbar,
Kappe erhalten. Jede dieser Aussagen ist gegengeprüft — die Änderung
zurückgenommen, der Test muss fallen; sieben von sieben tun es.

### 4.43 PoE2-Rohdaten-Abzug (`services/poe2_probe.py`)

Peter, 2026-08-15: "Evtl. könnten wir einen Button PoE2-Info einbauen,
der einfach mal die Rohdaten in einem extra Fenster zurückgibt, was wir
bekommen. Evtl. können wir dann anhand dieser Informationen weiter
sehen."

Ein Eintrag im Konto-Menü fragt die PoE2-Endpunkte ab und zeigt das
Ergebnis als Text. Kein Betriebsmittel: nichts davon geht in Tabelle,
Cache oder Preisrechnung, und das Programm liest weiterhin PoE1.

**Was GGGs Referenz sagt.** Die Spiele werden über einen
`realm`-Query-Parameter unterschieden, nicht über eigene Pfade und nicht
über einen eigenen OAuth-Scope — das bestehende Token deckt die Abfrage
also mit ab. Gelesen am 2026-08-15:

| Endpunkt | erlaubte `realm`-Werte |
|---|---|
| `/account/leagues` | `pc`, `xbox`, `sony`, `poe2` |
| `/character`, `/character/<name>` | `xbox`, `sony`, `poe2` |
| `/stash/...` | nur `xbox`, `sony` |

Dazu GGGs eigener Hinweis auf derselben Seite: "There are currently
limited APIs that return PoE2 game information."

**Was gemessen dabei herauskommt: nichts.** Der erste Abzug lief am
2026-08-15 gegen Peters Konto, und Peter sah sofort, was mir entgangen
war — "das sind anscheinend alles Daten von PoE1". Die Nachmessung
bestätigt es und geht weiter: Vier Varianten desselben Aufrufs (ohne
Realm, `poe2`, `xbox`, ein frei erfundener Wert) liefern **bytegleiche
Antworten** — dieselbe Prüfsumme, 50 PoE1-Charaktere, Feld `realm`
überall `pc`. Auf dem Liga-Endpunkt dasselbe Bild.

Der erfundene Realm ist der entscheidende Abruf. Käme dort ein Fehler,
wäre `poe2` ein anerkannter Wert ohne Daten. Da auch er dieselben Bytes
liefert, wertet GGG den Parameter schlicht nicht aus. Die Frage "hat
dieses Konto PoE2-Charaktere?" ist über diesen Endpunkt gar nicht
stellbar.

**Die fehlende Truhen-Zeile bleibt trotzdem die wichtigste.** Selbst
wenn der Parameter wirkte: Ohne Truhen-Endpunkt gibt es für PoE2 keine
Fächer, keine liga-weite Suche und keine Gesamtsumme — also genau die
Funktion, für die es dieses Programm gibt. Ein PoE2-Modus wäre eine
halbe Anwendung. Deshalb der Abzug statt eines Features.

**Kontrollabrufe sind der Inhalt, nicht die Zugabe.** Die erste Fassung
fragte nur nach `poe2` und zeigte dann PoE1-Daten unter einer
PoE2-Überschrift — ein Abzug, der die eigene Frage nicht beantworten
kann und den Leser aktiv in die Irre führt. Jetzt läuft derselbe Aufruf
dreimal (ohne Realm, mit `poe2`, mit dem erfundenen Wert), und der
Vergleich der Prüfsummen steht als Urteil in Klartext über den
Rohdaten. Das Charakter-Detail wird nur geholt, wenn der Realm die
Antwort tatsächlich verändert hat; sonst wäre es ein PoE1-Charakter im
PoE2-Abzug. Bytegleiche Antworten werden nur einmal ausgeschrieben —
dreimal dieselbe 50-Charakter-Liste verdeckt das Wenige, worauf es
ankommt.

**Rohabrufe neben den typisierten Endpunkten** (`get_leagues_raw`,
`get_characters_raw`, `get_character_raw`). Die pydantic-Modelle sind an
PoE1 gemessen; ob PoE2 dieselben Felder liefert, ist gerade die offene
Frage. Ein `model_validate` dazwischen ließe unbekannte Felder zwar dank
`extra="allow"` durch, brächte aber bei einem fehlenden Pflichtfeld den
Abruf zum Absturz — und verschluckte damit das Messergebnis.

**Fehlschläge sind Ergebnisse, keine Abbrüche.** Jeder Abruf wird
einzeln aufgefangen und mit seinem Fehlertext in den Abzug geschrieben;
ein 403 auf die Charakterliste ist hier die Antwort auf die Frage. Nur
`AuthError` fliegt weiter, damit ein wirklich totes Token wie überall
sonst den Login anstößt. Aus demselben Grund trägt die Fehlermeldung
seit diesem Feature die Query mit (`_target`): ohne sie stünde dort nur
`/character`, und ein PoE2-Fehlschlag wäre von einem gewöhnlichen
PoE1-Fehler nicht zu unterscheiden.

**Nur der erste gefundene Charakter** wird im Detail geholt. Die Frage
ist strukturell — wo PoE2 seine Skill-Gems ablegt, wie `runeMods`
aussieht, welche Felder es überhaupt gibt —, und die beantwortet ein
Charakter genauso wie zehn. Jeder weitere kostete nur
Rate-Limit-Kontingent.

**Anzeige im vorhandenen `RawDataViewer`**, um eine eigene Instanz
erweitert. Ein zweites Monospace-Textfenster daneben wäre dieselbe
Anzeige mit anderem Namen; eine gemeinsame Instanz ginge nicht, weil der
Stash-Betrachter bei jedem Tab-Wechsel überschrieben wird und den Abzug
beim ersten Klick im Baum mitnähme. Der Abzug landet zusätzlich als
`poe2-probe.txt` im Profilordner: Ein vollständiges Charakter-JSON ist
zu lang für einen Bildschirmfoto-Ausschnitt, weitergeben lässt sich nur
die Datei. Der Pfad wird bei jedem Aufruf neu aus `config.APP_DATA_DIR`
gebildet und ist deshalb vom Testschutz erreichbar (dieselbe Falle wie
bei `cache_backup` und `LOG_DIR`).

Der Text nennt die Konto- und Charakternamen, die er enthält, und die
nicht abgefragten Truhen-Endpunkte samt Grund — sonst liest sich ein
Abzug ohne Fächer wie ein Fehler des Programms statt wie eine Grenze der
API.

Getestet: `tests/test_poe2_probe.py` (Prüfsumme unabhängig von der
Schlüsselreihenfolge, Wirkungserkennung samt Fehlschlägen, Urteilstext
in allen drei Ausgängen, Namensauslese nur aus der PoE2-Antwort,
Deduplizierung gleicher Antworten, Spaltenausrichtung, Ablagepfad gegen
den Testschutz, Abrufreihenfolge mit Kontrollen, Detail nur bei
Wirkung, `AuthError` weitergereicht, Token- und Read-only-Sperre), dazu
`tests/test_client.py` (Realm als Query, Encoding, Query in der
Fehlermeldung, 429-Retry behält sie) und
`tests/test_main_window_helpers.py` (Menüeintrag, Fenster beim Klick,
Read-only-Absage, Anzeige und Ablage, eigenes Fenster).

### 4.44 XP-Verlauf über den Programmstart hinweg (`services/xp_history.py`)

Peter, 2026-08-15: "Mit jeder neuen Version die ich teste beginnen die
XP-Daten wieder von vorne. Könnten wir uns das nicht merken?"

**Der Verlauf wird aufgehoben, die Basis ausdrücklich nicht.** Das ist
die ganze Entscheidung. Die Punkte im Graphen sind abgeschlossene
Messungen — Zeitpunkt, Dauer, Rate —, sie wieder anzuzeigen erfindet
nichts. Der Beobachtungsstand des `_XpWatch` (seit wann, mit welchem
Erfahrungswert) bleibt dagegen sitzungslokal, aus dem Grund, der dort
schon vor diesem Feature im Docstring stand: Ein Levelaufstieg während
einer Pause vor dem Sitzungsstart käme sonst als absurd hohe Rate
heraus. Vergangenheit lässt sich speichern, eine Behauptung über die
Gegenwart nicht.

Für Peter heißt das: Der Graph ist nach dem Start sofort wieder gefüllt,
aber die erste neue Rate kommt weiterhin erst mit der zweiten
beobachteten Veröffentlichung (oder mit der ersten, wenn
`_baseline_starts_the_interval` greift). Die Lücke zwischen altem und
neuem Balken ist die Programmpause und wird als solche gezeichnet — wie
jede andere Pause im Graphen auch (§4.40).

**Seit dem 2026-09-22 steht der zuletzt gesehene Erfahrungsstand
daneben** (`last_seen`, Dateiversion 3: Erfahrung plus der Zeitpunkt, zu
dem sie galt — nicht der des Speicherns). Er ist keine Anzeige, sondern
der Anker des Rückblicks (§4.54): Die Differenz zum ersten Stand der
nächsten Sitzung ist der Zuwachs der Programmpause, und die Client.txt
weiß, in welchen Maps er verdient wurde. Geschrieben wird er bei jeder
beobachteten Änderung und beim ersten Abruf eines Charakters — Letzteres
ausdrücklich, damit ein Absturz kurz nach dem Start nicht dazu führt,
dass der nächste Start denselben Zeitraum ein zweites Mal verteilt.

**Die Zeitstempel müssen umgerechnet werden.** Die Punkte laufen intern
auf `time.monotonic()`, einer Uhr ohne festen Nullpunkt: Nach einem
Neustart bedeutet derselbe Zahlenwert einen völlig anderen Augenblick.
Gespeichert wird deshalb Wanduhrzeit, geladen wird zurückgerechnet.
Beide Richtungen bekommen `now_mono` und `now_wall` als Parameter statt
selbst auf die Uhr zu sehen — nur so ist die Umrechnung ohne laufende
Zeit prüfbar, und genau sie ist die Stelle, an der ein Fehler nicht
auffiele: Ein falscher Nullpunkt setzt Balken an die falsche Stelle,
ohne dass irgendetwas abstürzt.

Beim Laden fällt weg, was älter ist als das Graph-Fenster (drei
Stunden), und ebenso alles, was in der Zukunft liegt — gestellte Uhr,
Sommerzeit, eine von einem anderen Rechner kopierte Datei. Sechzig
Sekunden Toleranz, damit die beiden Uhrabfragen sich nicht in die Quere
kommen.

**Je Konto eine Datei** (`xp-history-<Konto>.json`), wie beim
Daten-Cache und aus demselben Grund. Geschrieben wird nach jedem neuen
Abschnitt statt beim Beenden: Ein Absturz ist genau der Fall, nach dem
man den Verlauf vermisst. Das kostet nichts — bei rund acht
Veröffentlichungen pro Stunde (§4.35) sind drei Stunden zwei Dutzend
Zeilen, ein Bruchteil dessen, wofür sich beim Daten-Cache der
`cache_writer` lohnt. Ein Schreibfehler wird protokolliert und sonst
ignoriert; der Verlauf ist Komfort und darf die laufende Messung nicht
stören. Ein unlesbarer oder versionsfremder Stand ist kein Fehlerfall,
sondern einfach kein Verlauf.

Das Modul kennt `XpPoint` nicht, sondern nur ein Protokoll mit seinen
Feldern — die Dienstschicht soll die Oberfläche nicht importieren, und
zu speichern sind ohnehin nur Zahlen.

**`VERSION = 2` seit dem 2026-08-23**: Jede Zeile trägt seither die
Stufe mit, ohne die der Schnitt im Graphen nicht beim letzten
Levelaufstieg enden kann (§4.40.1). Ein Stand ohne sie wird verworfen —
er würde den Zeitraum über einen Aufstieg hinwegziehen, und der Verlauf
ist Komfort, kein Datenbestand, für den sich eine Migration lohnte.

Getestet: `tests/test_xp_history.py` (Alter übersteht den Neustart,
Programmpause zählt mit, Kürzen auf das Fenster, Punkte aus der Zukunft,
Uhr-Toleranz, Sortierung, Konto-Trennung, Versionswechsel, kaputte
Nutzlast und kaputte Einzelzeilen, Datei fehlt/unlesbar) und
`tests/test_main_window_helpers.py` (Verlauf übersteht einen echten
zweiten `MainWindow`, Basis wird nicht wiederhergestellt, ohne
Kontonamen keine Datei, zwei Konten getrennt, Schreibfehler stört die
Messung nicht).

### 4.45 Beobachtete Stapelgrößen (`ui/favourites.py`)

Peter, 2026-08-15: "Oft gibt es Items, deren Stapelgröße ich gerne
beobachten würde, z.B. Lifeforce. ... So weiß ich auf einen Blick,
wieviel ich von z.B. 'Wild Crystallised Lifeforce' besitze."

Eine schmale zweispaltige Tabelle rechts neben dem Textblock des
Leveling-Felds: Name links, Menge rechts. Gezählt wird über alle
geladenen Fächer **und** Charaktere der aktuellen Liga — Währung liegt
oft im Rucksack.

**Die Anordnung entstand in zwei Schritten** (Peter, 2026-08-16). Zuerst
saß die Tabelle unten im Streifen neben den Gem-Balken, dann kam sie
nach oben rechts neben den Textblock — und schließlich: "Können wir den
Platz neben den Gem-Balken nicht auch noch für die Fav-Tabelle nutzen?"
Jetzt stehen Titel, Zahlen und Balken links untereinander, die Tabelle
rechts daneben über die ganze Höhe.

Der Platz reicht auch im Extremfall. **38 Sockel-Gems sind das Maximum,
das ein Charakter tragen kann** — 6 Rüstung + 6 Waffe + 6 Zweitwaffe +
4 Helm + 4 Handschuhe + 4 Stiefel + 3 + 3 Schildhand + je 1 Sockel in
den beiden Ringen. Peter hat die Zahl vorgerechnet und anschließend
meine Herleitung berichtigt: Der Gürtel nimmt keine Gems, nur Jewels,
dafür zählen beide Ringe (§4.42). Die Summe bleibt 38; sein eigener
Höchstwert liegt bei 33 Gems, Median 30 über 16 Charaktere. 38 Balken
sind 264 px, bei 554 px Innenbreite bleiben 284 px für die Tabelle.

Dabei entscheidet ein Detail über die Aufteilung: Die Tabelle **verlangt**
senkrecht nur eine Zeile (`sizeHint`) und **füllt** den Rest über
`Expanding`. Mit dem Vorgabewert einer `QTableWidget` — gemessen 164 px —
hätte sie den Graphen darunter auf 60 px zusammengedrückt. Was nicht in
die Höhe des Textblocks passt, wird gescrollt.

Gemessen an einem 578×325-Panel: Die Tabelle wuchs von 38 über 61 auf
141 px — sieben Zeilen statt zwei (mit den 18-px-Zeilen von unten; mit
den 23 px, die der Header vorher erzwang, waren es nur fünf) —, Graph
und Gem-Balken blieben bei 154 bzw. 60 px.
Der Graph gewinnt also **nichts**, anders als von mir
zunächst vorhergesagt: Die Gem-Balken sind mit 60 px ohnehin höher, als
die Tabelle je war. Gewonnen ist Platz für die Tabelle selbst, aus einer
Fläche, die vorher leer stand.

**Der Textblock braucht dabei eine Mindestbreite**, aus der Schrift
abgeleitet (`QFontMetrics` über "2 000 000 000 XP total") statt in
Pixeln geraten. Ohne sie zog die Tabelle bei WENIGEN Gems so viel Breite
an sich, dass die Zahlenzeile umbrach — und jede zusätzliche Textzeile
ging direkt vom Graphen ab: 126 statt 154 px, ausgerechnet beim
schmaleren Balkenstreifen der kleinere Graph. Der Fließtext ("Rate
follows after the next zone change") darf weiterhin umbrechen.

Zur Messung selbst: Alle Pixelwerte hier stammen aus dem
Offscreen-Betrieb, dessen Ersatzschrift **gut doppelt so breit** ist wie
eine echte Windows-Schrift. Für Verhältnisse und Regressionen taugen
sie, als absolute Vorgabe nicht — deshalb steht in den Tests kein
einziger Pixelwert, sondern nur Vergleiche (gleiche Graph-Höhe bei 12
und 38 Gems).

**Aufgenommen wird per Rechtsklick** in der Item-Tabelle (Peters
Entscheidung gegen eine Eingabeliste im Settings-Dialog). Derselbe
Eintrag entlässt wieder. Beobachtet wird der Anzeigename, nicht das
angeklickte Exemplar. Der Vorteil gegenüber dem Abtippen ist nicht die
Bequemlichkeit, sondern dass ein Tippfehler unmöglich wird: Eine Zeile,
die wegen eines falschen Buchstabens ewig 0 zeigt, sieht aus wie ein
leeres Fach.

**Die Tabelle hängt nicht am gewählten Charakter.** `clear()` im
Leveling-Panel lässt sie ausdrücklich stehen — Stapelgrößen will man
auch beim Stöbern in den Fächern sehen, und das Panel ist ohnehin immer
sichtbar.

**Ein `≥` vor der Zahl, solange nicht jedes Fach der Liga geladen ist.**
Ohne dieses Zeichen sähe eine frisch gestartete Sitzung mit halbem Cache
wie ein Bestandsverlust aus. Ein beobachtetes Item ohne Bestand zeigt
`0` statt zu verschwinden: Null ist eine Aussage.

**Ein Durchlauf für alle Namen.** An Peters echtem Bestand gemessen
(58.621 Items): zwölf Namen einzeln zu zählen kostete 81 ms, in einem
Durchlauf 11 ms — und gezählt wird nach jedem eintreffenden Fach, bei
"Load All Tabs" also über tausendmal hintereinander. Dieselbe Falle wie
beim Modellaufbau der Großsuche: Was einzeln billig aussieht, wird durch
die Wiederholung teuer. Aus demselben Grund liefert
`_items_of_league` einen Generator, statt `_league_wide_items`
zu benutzen — Letzteres baut zusätzlich drei parallele Listen mit
Fachname, Position und Fach-ID auf, die hier niemand braucht.

Der Testbeweis dafür zählt **Zugriffe, nicht Millisekunden**: Ein
Item-Doppelgänger merkt sich, wie oft nach seinem Anzeigenamen gefragt
wurde. Eine Zeitmessung wäre auf einem langsameren Rechner unzuverlässig,
die Zahl der Durchläufe ist es nie. Der erste Anlauf prüfte stattdessen,
ob ein Generator durchläuft — das fiel bei einer Sabotage mit
vorgeschaltetem `list(items)` nicht auf und bewies damit nichts über die
Laufzeit.

**Je Liga eine eigene Liste** (Peter, 2026-12-27: "In Ruthless will ich
andere Währung beobachten als in einer Trade-League"), gespeichert unter
`favourites/by_league`. Welche gilt, sagt `_favourites_league()`, dieselbe
Liga, in der gezählt wird; aufgenommen wird also in die sichtbare Liste, und
das Rechtsklick-Menü nennt die Liga, wenn oben eine andere gewählt ist. Eine
Liga ohne eigene Liste übernimmt die zuletzt geänderte ihrer Art (Ruthless
oder nicht), sonst die frühere gemeinsame (`favourites/names`, bleibt
stehen): Zum Seasonstart ist so nichts neu einzugeben. Übernommen heißt
kopiert, beim ersten Anzeigen — danach ändert sich die eine nicht mehr mit
der anderen.

Höchstens zwölf Beobachtungen je Liga (`_MAX_FAVOURITES`); wie viele davon ohne
Scrollen sichtbar sind, ergibt sich aus der Höhe des Textblocks daneben.
Die Zeilen sind mit 18 px flacher als in der Haupttabelle, damit mehr
hineinpassen — **das musste dem senkrechten Header abgerungen werden**.
Er erzwingt eine aus Schrift und Stil berechnete Untergrenze, unter die
`setRowHeight` nicht kommt; auf Peters Windows waren das 23 px, die
Zeilen also ein Fünftel höher als vorgesehen (bei 141 px Panelhöhe sechs
Einträge statt sieben). Dass der Header versteckt ist, ändert daran
nichts. `verticalHeader().setMinimumSectionSize(ROW_HEIGHT)` senkt die
Grenze; nachgemessen liegt danach weder in der obersten noch in der
untersten Bildzeile eines Eintrags ein Schriftpixel — die 8-pt-Schrift
ist 15 px hoch. Warum der naheliegende Test dafür nichts taugt, steht in
FALLSTRICKE #71: Offscreen liegt dieselbe Untergrenze bei 15, dort kommt
die Zeilenhöhe auch ohne den Eingriff durch. Wer mehr will, führt Inventar —
dafür ist die Haupttabelle da. Gespeichert wird als JSON-Liste in `ui-settings.ini`,
bewusst nicht als QSettings-Stringliste: Die zerlegt einen einzelnen
Eintrag beim Zurücklesen je nach Plattform wieder in Zeichen.

Gegen Peters echten Cache geprüft, bevor irgendetwas gebaut wurde: Die
vier Lifeforce-Sorten heißen dort genau so, wie er sie genannt hat
(81.352 Wild, 79.773 Primal, 69.751 Vivid, 2 Sacred). 94 % aller Items
tragen gar kein `stackSize` — die zählen als eines, damit sich auch
Karten und Uniques beobachten lassen.

#### Umsortieren per Ziehen

Peter, 2026-08-16: "Könnten wir die Fav-Item-Liste per Drag&Drop
umsortieren?" Die Konsequenz aus der Entscheidung darüber: Wenn die
Reihenfolge bewusst nicht nach Menge sortiert wird, damit jede Zeile
ihren Platz behält, dann muss der Platz auch wählbar sein — sonst bleibt
nur, die halbe Liste zu entlassen und neu anzulegen.

Qts `InternalMove` wird eingeschaltet, aber nicht benutzt: Bei einer
Tabelle schiebt es ZELLEN und lässt leere Zeilen zurück. `dropEvent`
behandelt das Ereignis deshalb abschließend, rechnet die neue
Reihenfolge selbst aus (`reordered`, eine reine Funktion — die
Off-by-one-Fälle lassen sich so ohne echtes Drag&Drop prüfen) und ruft
`super()` nicht auf. Die Tabelle hängt die Zeilen sofort selbst um und
meldet erst danach: Wer nur meldete, überließe die Anzeige dem Empfänger
des Signals, und bis zur nächsten Zählung sähe das Ziehen aus, als hätte
es nicht funktioniert.

**Der erste Anlauf funktionierte und fühlte sich trotzdem falsch an.**
Peter, direkt nach dem Ausprobieren: "Fühlt sich nicht richtig an, da
stimmt was nicht." Nachgemessen waren es drei Dinge, keines davon in
den bestehenden Tests sichtbar:

1. **Es gab überhaupt keine Rückmeldung, wohin der Eintrag fällt.** Qts
   Einfügestrich entsteht in `QAbstractItemView::dragMoveEvent` — der
   hier überschrieben und nicht aufgerufen wurde. Und selbst mit Aufruf
   käme nichts Brauchbares: Qt meldet an JEDER Position einer 23-px-Zeile
   `OnItem` (an allen y-Werten durchgemessen), zeichnet also einen Rahmen
   um eine Zeile statt einer Linie dazwischen. Die 2-px-Ränder, in denen
   Qt `AboveItem`/`BelowItem` melden würde, sind mit der Maus praktisch
   nicht zu treffen. Der Strich wird deshalb selbst gezeichnet, an
   genau der Stelle, an der auch eingefügt wird.
2. **Nach dem Zug stand die Markierung auf der falschen Zeile.** Die
   Auswahl hängt an der Zeilennummer; die zeigt nach dem Umhängen auf
   einen anderen Eintrag. Man zog etwas nach unten, und oben leuchtete
   ein fremder Name auf. Jetzt wandert die Auswahl mit.
3. **Der Drop meldete `MoveAction`** — und darauf ruft Qts `startDrag`
   `clearOrRemove()` auf und löscht die noch ausgewählten Zeilen aus dem
   Modell. Gedacht ist das für den Fall, dass die Zeilen woanders neu
   entstanden sind; hier haben wir sie selbst umgehängt. Nachgemessen ist
   die Bedingung erfüllt: Nach `move_row` umfasst die Auswahl weiterhin
   eine volle Zeile über beide Spalten. Beobachten ließ sich die Löschung
   nicht — dafür bräuchte es einen echten Drag-Lauf, und `QDrag::exec`
   öffnet unter Windows eine native Schleife, die sich nicht
   nachstellen lässt. `IgnoreAction` nimmt Qt den Anlass; angenommen ist
   das Ereignis trotzdem.

Drei Feinheiten, jede aus einem gemessenen Befund:

- **`setDragDropMode(InternalMove)` genügt.** Es setzt `dragEnabled` und
  `acceptDrops` von sich aus, auf dem Widget wie auf dem Viewport. Die
  drei einzeln nachzuziehen sah gründlich aus, war aber wirkungslos —
  aufgefallen, weil eine Gegenprobe (`setDragEnabled(False)`) den Test
  nicht zum Fallen brachte.
- **`NoSelection` musste weichen.** Qts `startDrag` zieht, was ausgewählt
  IST; mit der bisherigen Einstellung wäre die Auswahl immer leer
  geblieben und kein Zug zustande gekommen. `NoFocus` bleibt: Die
  Auswahl wird dadurch in der gedämpften Inaktiv-Farbe gezeichnet.
- **Gemerkt wird der NAME, nicht die Zeilennummer.** Qts Drag läuft in
  einer eigenen Ereignisschleife, in der die Mengen-Zählung durchkommt
  und `set_rows` aufruft. Nachgemessen überlebt die Zeilennummer das
  zwar (nur bei leerer Liste wird sie -1) — sie zeigt danach aber auf
  einen ANDEREN Eintrag, wenn währenddessen ein Favorit weiter oben
  entlassen wurde. Ist der gezogene Name verschwunden, passiert nichts.

Die neue Reihenfolge wird sofort gespeichert, nicht erst beim Beenden:
Der Zweck der Liste ist, dass sie über Sitzungen gleich bleibt.
Anschließend wird nicht neu gezählt — die Tabelle hat die Zeilen samt
Mengen schon umgehängt, ein zweiter Durchlauf über alle Items der Liga
brächte dieselben Zahlen noch einmal.

Getestet: `tests/test_favourites.py` (Addition, fehlender Bestand,
Items ohne Stapelgröße, Anzeigename statt Basistyp, Reihenfolge,
Zahlenformat samt `≥`, Tooltips, Verschwinden ohne Zeilen, Höhengrenze,
Mindestbreite, ein Durchlauf, Generator als Eingabe; fürs Ziehen:
Rechnung samt Off-by-one und Grenzfällen, Umhängen mitsamt Mengen,
Ablagestelle unter dem Mauszeiger, Ablehnen von außen, Änderung während
des Zugs) und `tests/test_main_window_helpers.py` (Aufnehmen und
Entlassen über das Kontextmenü, Überleben eines Neustarts — auch das
der Reihenfolge —, Summe aus Fächern und Charakteren, `≥` bei halb
geladener Liga, Obergrenze, Item ohne brauchbaren Namen) sowie
`tests/test_leveling_panel.py` für die Anordnung (Tabelle rechts vom
Textblock, füllt dessen Höhe, Gem-Balken bleiben darunter, Graph behält
den Rest).

**Ein Test prüft, dass sich überhaupt etwas anfassen lässt**, mit echten
Mausereignissen über `QTest` und einem `startDrag`, das nur mitschreibt
statt einen modalen Drag-Lauf zu öffnen. Alle anderen Tests hier rufen
`move_row`/`dropEvent` selbst auf und blieben auch dann grün, wenn kein
Mensch eine Zeile greifen kann — genau der Fehler, der am selben Tag
beim Fertig-Rahmen der Gem-Balken passiert ist: gebaut, geprüft,
gemeldet, auf dem Schirm nicht benutzbar.

Der Einfügestrich wird als **Unterschied zweier Aufnahmen** desselben
Widgets geprüft, mit und ohne Strich, nicht an seiner Farbe. Der erste
Anlauf suchte nach der Highlight-Farbe — die trägt aber auch die
ausgewählte Zeile, und im Offscreen-Betrieb (helle Palette) sind beide
identisch: Der Test hielt eine markierte Zeile für einen 19 px hohen
Strich. Aus demselben Grund steht der Strich in den Tests bewusst NICHT
auf der Zeile, die nach dem Zug ausgewählt ist — sonst wäre er im Bild
nicht von der Markierung zu trennen und der Test bewiese nichts.
Aufgefallen ist auch das nur an der Gegenprobe, die den Test nicht zum
Fallen brachte.

### 4.46 Charakterbogen-Export (`ui/character_sheet.py`)

Peter, 2026-08-21: "eine Hommage, mit den ganzen Eigenschaften und Items
und verwendeten Gems und Levels, im Stile der alten Pen&Paper RPGs."
Rechtsklick auf einen Charakter (Kontextmenü der `CharacterList`) →
Speichern-Dialog → Markdown-Datei.

**Keine berechneten Werte.** Peter hatte ursprünglich an das
Spiel-eigene Charakterblatt gedacht — Leben, Mana, Energieschild, die
drei Attribute, DPS-Aufschlüsselung. Nachgemessen am kompletten Cache
eines Charakters (`character_items`, alle Item-Rohdaten): Kein einziges
dieser Felder existiert irgendwo als Schlüssel, weder in der
Charakterliste noch im Item-Endpunkt. Diese Zahlen entstehen im
Spielclient aus dem VOLLEN Passivbaum plus sämtlichen Item-Mods —
dieselbe Rechnung, die Path of Building nachbaut. Sie nachzubilden wäre
ein eigenes Projekt, kein Feature nebenbei. Der Bogen zeigt deshalb
Ausrüstung und Gems; die Hommage an alte Papierbögen kommt über die
**Form** (Gliederung nach Körperslot, leere Plätze bleiben sichtbar),
nicht über erfundene Zahlen.

**Slot-Reihenfolge und -Beschriftung kommen aus der Paperdoll**, nicht
aus einer zweiten Liste: `DOLL_SLOTS`/`SWAP_SLOTS`/`TRINKET_SLOT` standen
bis dahin `paperdoll.py`-intern (`_DOLL_SLOTS` etc.) und wurden dafür
öffentlich gemacht — derselbe Grund, aus dem `EQUIPPED_SLOTS` schon
vorher öffentlich war: eine zweite, eigene Liste liefe bei der nächsten
Slot-Änderung leicht auseinander. Die zehn Kernplätze erscheinen immer,
auch leer (die Silhouette eines Papierbogens bleibt vollständig);
Tausch-Waffenset und Trinket nur, wenn tatsächlich etwas darin steckt —
dieselbe Regel wie in der Paperdoll selbst.

**Gems stehen gruppiert unter dem Ausrüstungsteil, in dem sie sitzen**,
mit einem Attribut-Kürzel ausgeschrieben (`Str`/`Dex`/`Int` statt GGGs
`S`/`D`/`I` — ein Kürzel allein sagt einem Fremden nichts) und demselben
`tooltip`-Text wie der Gem-Balken über dem XP-Graphen (§4.42): "level 4,
57% to next" bzw. "level 1 (Max)". Zwei Darstellungen derselben Zahl
dürfen nicht auseinanderlaufen, deshalb dieselbe Quelle. Nur `gem_progress_of`
selbst entscheidet außerdem, ob überhaupt ein Gem vorliegt — ``item=None``
(kein Slot belegt) braucht keinen eigenen Zweig, weil `getattr(None, …)`
dort ohnehin auf den Vorgabewert fällt.

**Mods** kommen aus denselben Funktionen wie `item_export_text`
(implizit, explizit, alle Zusatzlisten wie Verzauberung/Fraktur) — aber
ohne dessen PoB-Abschnittstrennung, ein Papierbogen muss nicht zwischen
"implizit" und "explizit" unterscheiden. In einer Markdown-Tabellenzelle
gibt es keinen echten Zeilenumbruch; mehrere Mods stehen deshalb durch
`<br>` getrennt (GitHub-Flavored Markdown, funktioniert auch beim
Drucken über den Browser).

**Stufe und Erfahrung kommen aus `_XpWatch`**, nicht aus
`Character.level` — dieselbe Zahl, die das Leveling-Feld zeigt. Ohne
laufende Beobachtung (Charakter nie geöffnet) fällt die Anzeige auf
`character.level` zurück und lässt die Erfahrung ganz weg, statt eine
unbekannte Zahl zu behaupten.

**Der Export ist eine ausdrückliche Handlung wie der CSV-Export**: Ist
der Charakter noch nie geöffnet worden (`_character_items` kennt ihn
nicht), erscheint ein Hinweis statt eines leeren Blatts oder eines
stillen Wartens auf einen Ladevorgang — anders als die Paperdoll, die
bei fehlendem Cache auf das Ergebnis des gerade laufenden Klicks wartet.
Ein Export soll nicht raten, wann "gerade eben geladen" gemeint ist.

Getestet: `tests/test_character_sheet.py` (reine Funktion — Kopf,
Ausrüstungstabelle samt leerer Slots und Tausch-/Trinket-Bedingung,
Flaschen-Reihenfolge, Mod-Zusammenfassung, Gem-Gruppierung samt
Attribut-Tag und Sonderfall "(Max)") und drei Verdrahtungstests in
`tests/test_main_window_helpers.py` (Datei entsteht mit erwartetem
Inhalt, Hinweis statt Dialog ohne geladene Items, Signal der
Charakterliste kommt im Hauptfenster an). Sieben Gegenproben an der
reinen Funktion, drei weitere an der Verdrahtung, alle greifen.

---

### 4.47 Login sichtbar machen (`ui/login_prompts.py`)

Peter, 2026-08-21: "habe gerade schon wieder vergessen mich
einzuloggen". Ein fehlender Login machte sich bis dahin nur zweifach
bemerkbar — die Beschriftung des Toolbar-Knopfes wechselte auf
"🔑 Log in", und in der Statuszeile stand ein Satz, den die nächste
Meldung überschreiben kann. Der eigentliche Grund, warum das so leicht
zu übersehen ist, steckt aber in einer früheren Entscheidung: Weil der
Datei-Cache Baum, Charakterliste und Items auch ohne Login weiter
anzeigt (§4.7, §4.12, FALLSTRICKE #46), **sieht ein nicht angemeldetes
PoE-VIEW2 aus wie ein angemeldetes, das gerade nichts Neues findet.**

Zwei Dialoge, beide nicht-modal (Peters Entscheidung): Ein modaler
Dialog würde ausgerechnet das Durchsuchen der lokalen Daten blockieren,
das ohne Login ausdrücklich weiterlaufen soll.

**Drei Anlässe, ein Signal.** `ApiWorker.login_required` meldete bisher
nur einen Grundtext. Der taugt nicht als Unterscheidungsmerkmal — er ist
für Menschen geschrieben und ändert sich mit jeder Umformulierung —, das
Signal trägt deshalb jetzt zusätzlich einen Anlass aus `LOGIN_NO_TOKEN`
/ `LOGIN_EXPIRED` / `LOGIN_LOGGED_OUT`:

| Anlass | Auslöser | Reaktion |
|---|---|---|
| `LOGIN_NO_TOKEN` | Programmstart ohne gültiges Token (`_bootstrap`) | `WelcomeDialog` |
| `LOGIN_EXPIRED` | HTTP 401 aus einem laufenden Job | `SessionExpiredDialog` |
| `LOGIN_LOGGED_OUT` | Nutzer meldet sich selbst ab | nichts |

Der dritte Fall ist der Grund für die Unterscheidung: Nach einem selbst
ausgelösten Logout wäre ein Fenster "Sie sind nicht mehr angemeldet"
eine Frechheit. Der Aufräumteil in `_on_login_required` läuft in allen
drei Fällen gleich, nur der Hinweis nicht.

**Wann der Willkommensdialog kommt.** Peters Wunsch war "beim ersten
Start zum Konfigurieren und Login, danach nur noch wenn kein Token da
ist". Beides ist dieselbe Bedingung — beim allerersten Start GIBT es nie
ein gültiges Token. Unterschiedlich ist nur der Inhalt: `first_run`
(Merker `welcome/seen` in `ui-settings.ini`) blendet zusätzlich einen
"Getting started"-Abschnitt ein. Der führt bewusst in den echten
Settings-Dialog, statt dessen Bedienelemente hier ein zweites Mal
aufzubauen — eine Kopie des Zone-Refresh-Feldes samt Pfad-Prüfung wäre
beim nächsten Umbau die Stelle, die stehen bleibt.

Das Häkchen "Show this when I am not logged in" (`welcome/on_startup`)
schaltet den Dialog ab, **wirkt aber erst nach dem ersten Start**: Beim
allerersten Mal erscheint er in jedem Fall, sonst gäbe es keine
Gelegenheit, ihn überhaupt zu sehen.

**Der Datenstand im Dialog** (`_cache_summary_text`) beantwortet, ob sich
das Einloggen lohnt. Gezählt werden die Fächer MIT DATEN
(`_last_loaded`), nicht die bekannten: Ein Baum mit 2295 Einträgen, von
denen zwei geladen sind, wäre eine irreführende Zahl.

**Beide Dialoge hängen als Kind am Hauptfenster** (Peter, 2026-08-22:
"Können wir den Login-Dialog auf Top-Layer legen, so dass er sich nicht
vom Hauptfenster verdecken lässt? Nicht modal, aber Top-Layer"). Genau
das ist die ganze Technik dahinter: Ein Kind-Dialog liegt beim
Fenstermanager dauerhaft über seinem Elternfenster. Vorher waren es zwei
gleichrangige Fenster, und ein Klick ins Hauptfenster schob den Dialog
dahinter.

Nativ gegen die WinAPI gemessen (offscreen gibt es keinen
Fenstermanager, die Stapelreihenfolge ist dort nicht prüfbar — dieselbe
Lehre wie FALLSTRICKE #71):

| | `transientParent` | nach `raise_()` aufs Hauptfenster |
|---|---|---|
| mit Elternteil | Hauptfenster | Dialog bleibt oben |
| ohne (bis 2026-08-22) | keiner | Dialog rutscht dahinter |

**Bewusst NICHT `WindowStaysOnTopHint`:** Das hielte den Dialog über
allem, auch über Path of Exile im Fenstermodus und über dem Browser, in
dem man sich gerade anmelden soll. Ein Elternteil reicht genau so weit
wie die Anforderung. Und es macht den Dialog **nicht** modal — das
entscheidet allein `setModal`/`windowModality`. (Eine frühere Fassung
behauptete im Code das Gegenteil und begründete damit, keinen Elternteil
zu setzen; das war schlicht falsch.)

Gemerkt werden sie trotzdem als Attribut — nicht mehr, um sie am Leben
zu halten (das tut jetzt der Elternteil), sondern um sie
wiederzufinden: schließen nach einem geglückten Login, und beim
Ablauf-Popup verhindern, dass sich mehrere stapeln. `closeEvent`
schließt sie ausdrücklich; nötig wäre es mit Elternteil nicht mehr,
aber es macht die Absicht sichtbar. `_close_login_prompts` räumt sie
außerdem nach jedem erfolgreichen Login weg, auch wenn der über den
Toolbar-Knopf lief, während das Popup offenstand. Vom Ablauf-Popup gibt
es nur EIN Exemplar: Nach einem 401 läuft die Reihe bereits eingereihter
Jobs weiter und meldet jeweils denselben Anlass — ohne diese Sperre
stapelten sich die Fenster.

**Zwei Befunde aus dem nativen Probelauf**, die offscreen unsichtbar
geblieben wären (FALLSTRICKE #55, #71, #74):

1. Ohne Mindestbreite schrumpft Qt den Dialog auf die Breite des
   längsten Knopfes — gemessen 262 px, worin die umbrechenden Absätze zu
   sechs- und siebenzeiligen Türmen werden. `_MIN_WIDTH = 430` bringt sie
   auf drei bis vier Zeilen.
2. `color: palette(mid)` für die Detailzeile ergab in Peters dunklem
   Windows-Design **1.13:1** — keine Dämpfung, sondern Unsichtbarkeit.
   Ersetzt durch `muted_colour()`, das die Textfarbe zu 65 % in Richtung
   Hintergrund mischt und dadurch in beiden Systemdesigns über 4.5:1
   bleibt (gemessen: 7.69:1 dunkel).

---

### 4.48 Leere Fächer ausblenden (`StashTree.set_hide_empty`)

Peter: "Neben dem Titel 'Stash' eine Checkbox mit 'Hide empty stashes' —
dient lediglich zur Anzeige, im Hintergrund werden natürlich weiterhin
alle Stashes gescannt, sonst würden wir niemals mitbekommen, das ein
Stash nicht mehr leer ist."

Diese Zusicherung ist keine Absichtserklärung, sondern folgt aus der
Umsetzung: Ausgeblendet wird über `QTreeWidgetItem.setHidden` am
Baumknoten. `MainWindow._leaf_stashes` — die Liste, aus der sich Sweep,
Refresh-Modi und "Load All Tabs" bedienen — sieht davon nichts. Ein
ausgeblendetes Fach wird also weiter abgerufen, und `mark_loaded`
bewertet die Ausblendung danach neu; es taucht von selbst wieder auf.
An Peters echtem Cache gemessen: 71 von 152 Baumknoten verschwinden
(47 %), `_leaf_stashes` bleibt unverändert bei 128.

**Maßstab ist die angezeigte Anzahl**, nicht ein interner Wert:
Ausgeblendet wird genau, was in der Anzahl-Spalte als `0` steht. Eine
LEERE Anzahl-Spalte heißt "unbekannt" (noch nie geladen, ⬇), nicht
"leer" — würden diese Fächer mitverschwinden, käme der Nutzer nie an
eines heran, das er noch gar nicht kennt, und ausgerechnet die sind die
interessanten. Ordner und Sektions-Gruppen verschwinden nur, wenn nichts
mehr darunter sichtbar ist.

Neu bewertet wird an drei Stellen: `set_stashes` (neuer Baum),
`set_children` (Sektionen eines Spezial-Fachs kommen nach) und
`mark_loaded` (erst der Ladevorgang macht aus "unbekannt" eine Null —
und umgekehrt). Der Stand liegt in `ui-settings.ini` unter
`stash_tree/hide_empty`.

---

### 4.49 poe.ninja-Datenstand (`price_cache.fetched_at`)

Peter: "Wir brauchen irgendwo die Info, welcher Datenstand von PoE.Ninja
ist." Der Cache vermerkte `fetched_at` schon immer, gab es aber nicht
heraus.

`fetched_at()` ist bewusst von `load()` getrennt: `load()` liefert bei
einem abgelaufenen Eintrag `None` — für den Aufrufer heißt das "neu
abrufen" —, und genau in dem Moment ist die Frage "wie alt sind die
Preise gerade?" am interessantesten. Die Prüfung auf `CACHE_VERSION`
bleibt trotzdem: Ein Eintrag aus einer anderen Rechenvorschrift
beschreibt keine Preise, die noch angezeigt würden, dann wäre auch sein
Alter irreführend.

Angezeigt neben der Wertsumme in der Statuszeile ("Value: 12 div  ·
poe.ninja 2 h ago"), weil beides dieselbe Frage beantwortet: wie ernst
ist diese Zahl zu nehmen. **Auch ohne Summe**, denn dass Preise
vorliegen, ist eine andere Aussage als dass eine Summe zustande kommt —
sonst verschwände die Altersangabe genau dann, wenn man sich fragt,
warum nichts bepreist ist. Der Tooltip nennt den genauen Zeitpunkt und
die TTL.

An Peters echtem Cache: Allflame 2 h, Hardcore 2 min, SSF Allflame 26 h,
SSF R Allflame 37 min, Standard 2 min — die Spannweite macht sichtbar,
was vorher unsichtbar war.

### 4.50 Fächer, die es bei GGG nicht gibt (`ApiWorker.stash_missing`)

GGG führt Map-Stash-Unterfächer in der Fächerliste, beantwortet den
Abruf aber mit `404` und `{"stash":null}`, solange nichts darin liegt.
Das ist eine gültige Antwort. Zum Problem wurde sie durch die
Auswahlregel des Rundlaufs: Ein nie geladenes Fach gilt als unendlich
alt (damit sich eine frische Truhe von selbst füllt), der Abruf
scheitert, es wird kein Ladezeitpunkt geschrieben — also ist dasselbe
Fach beim nächsten Takt wieder das älteste. Der Rundlauf kam an kein
anderes Fach mehr heran (Messung und Vorgeschichte: FALLSTRICKE #75).

Der Worker unterscheidet diesen Fall deshalb von einem Fehler: kein
`job_error` mit Traceback, sondern `stash_missing(liga, kennung, text)`
und eine erklärende Zeile im Log. `MainWindow._missing_stashes` hält die
betroffenen Kennungen **je Liga** (Fach-Kennungen sind ligaweit
vergeben), beide Rundläufe überspringen sie, und ein geglückter Abruf
nimmt das Fach wieder auf — legt der Nutzer eine Karte hinein, gibt es
das Fach plötzlich.

Der Merker ist **sitzungslokal und steht nicht im Cache**: Ob es ein Fach
gibt, entscheidet GGG, nicht unser letzter Programmlauf. Ein bewusster
Klick versucht es ohnehin weiter — ausgeschlossen ist nur der
automatische Rundlauf.

Der Text für die Statusleiste reist **im selben Signal** mit (leer bei
einem stillen Abruf), statt zusätzlich als `job_error` zu kommen: Beide
Empfänger geben die Kette des taktenden Modus frei, und zweimal
freigeben verschluckt einen Takt.

### 4.51 Die Liga der letzten Sitzung (`league/last`)

Peter, 2026-08-24: "Wir sollten uns merken, welche Liga zuletzt
ausgewählt war, und die nach dem Neustart anzeigen." Vorher entschied
`_sort_by_content()` den Start — also die Liga mit dem meisten Inhalt.
Das ist eine brauchbare Vorgabe für den allerersten Start und eine
schlechte für jeden weiteren: Wer in der aktuellen Liga spielt, deren
Truhe aber noch dünn ist, landete jedes Mal wieder in Standard.

Der Merker liegt in der `ui-settings.ini` neben den anderen
Oberflächen-Einstellungen und wird bei jedem Liga-Wechsel geschrieben.
Gelesen wird er **nur, wenn noch nichts gewählt ist**:

```python
previous = self._league_combo.currentText() or self._load_last_league()
```

Das ist die ganze Logik, und die Reihenfolge ist der Punkt. Andersherum
risse jeder Rebuild mitten in der Sitzung — neue Liga-Antwort,
Kontowechsel — die Auswahl auf den Startwert zurück. Dass beide Werte
auseinanderlaufen können, ist kein Sonderfall: Ein zweites Fenster
(Nur-Lese-Instanz) schreibt in dieselbe Datei.

**Ohne Prüfung, ob es die Liga noch gibt.** Temporäre Ligen enden; der
gemerkte Name steht dann in keiner Liste mehr, `findText` findet ihn
nicht, und die Auswahl fällt wie bisher auf den ersten Eintrag. Eine
eigene Prüfung wäre dieselbe Entscheidung ein zweites Mal, getroffen an
einer Stelle, die die fertige Liste noch gar nicht kennt.

### 4.52 Die Mod-Sammlung (`services/mod_collection.py`)

Peter, 2026-08-24: "Ich finde die Idee mit der eigenen Datenbank am
besten, hat etwas von einer Briefmarkensammlung: Einfach mal jedes Objekt
in der Hand gehalten zu haben und von PoE-VIEW kategorisiert und
eingetragen. Kann ja auch Spaß machen ;-)"

Vorgeschichte ist die Frage nach Affixen statt Mod-Zeilen. Die
GGG-Konto-API liefert Mod-Zeilen als fertigen Text: kein Affix-Name, kein
Tier, keine Wertspanne. **Nachgemessen am 2026-08-24 an Peters Cache:
kein einziges `extended`/`magnitudes`-Feld** — diese Angaben gibt es in
der Public-Stash- und der Trade-API, nicht in unserer. Eine fremde
Mod-Datenbank (RePoE o. ä.) wäre der übliche Ausweg; sie muss zur
laufenden Liga passen und bringt fremde Daten ins Repo.

**Was diese Sammlung stattdessen tut: aufschreiben, was durch die eigenen
Hände ging.** Kein Tier, keine wahre Spanne — sondern "so oft gesehen, so
hoch und so niedrig gerollt, auf Items dieser Stufen". Das ist ehrlich,
braucht niemanden sonst, veraltet bei keinem Patch und ist ab dem
zehnten Item nützlich statt ab dem zehntausendsten.

**Ein Primitiv trägt alles:** die Zeile ohne ihre Zahlen.
`+96 to maximum Life` → `# to maximum Life`. Das Vorzeichen gehört zur
Zahl und verschwindet mit ihr, sonst wären `+40%` und `-60%` zwei Mods
und die Spanne zeigte den negativen Roll nie. Dieselbe Umformung trägt
später die Gruppierung mehrzeiliger Affixe: Zwei Zeilen, die immer
gemeinsam auftreten, sind mit hoher Wahrscheinlichkeit ein Affix.

**Vier Messungen an Peters echtem Bestand haben den Entwurf geformt:**

1. **Die Sammlung ist klein.** 200.954 Mod-Zeilen aus 59.249 Items ergeben
   6.125 Identitäten, 1,5 MB JSON. Ein Datenbank-Server wäre Aufwand ohne
   Gegenwert. Knapp ein Viertel kam genau einmal vor.
2. **Ein Topf für alle Raritäten wäre wertlos.** `#% increased Attack
   Speed` reichte darin von 3 bis 100. Getrennt: Rare 3–27 (die echte
   Affix-Spanne über alle Tiers), Unique 4–100 (feste Werte, die kein
   Affix rollt). Die Spannen liegen deshalb **je Rarität** im Eintrag, und
   der Vergleich bleibt innerhalb einer Rarität.
3. **Maps bekommen einen eigenen Topf**, obwohl die API sie als Magic
   oder Rare führt: Ihre Mods rollen aus einer anderen Tabelle und oft in
   die andere Richtung ("-60% to Fire Resistance" ist dort eine Strafe).
   Erkannt über `models.map_tier()` — dieselbe Messung, die schon der
   Suchindex braucht, deshalb dorthin gezogen statt abgeschrieben.
4. **Das Erstbefüllen kostet 1,3 Sekunden.** Zu viel für einen Rutsch beim
   Start, also in Scheiben von 4000 Items über den Ereignis-Zyklus.

**Die Datei ist unersetzlich**, und das steuert die Schreibregeln: Ein
verkauftes Item lebt nur noch dort weiter. Die Sammlung wächst deshalb
nur — würde der neue Stand weniger Einträge haben als der alte, wird gar
nicht geschrieben. Eine unlesbare Datei wird nie überschrieben, sie
könnte reparierbar sein. Je Konto eine Datei, atomar geschrieben,
höchstens einmal pro Minute (1,5 MB nach jedem geladenen Fach wären
dieselbe Verschwendung, wegen der der Daten-Cache seinen `cache_writer`
hat).

**Angezeigt wird sie am Item, als Balkenspalte vor der Mod-Zeile** —
siehe §4.52.2. Die erste Fassung nutzte dafür Zeichen (`★` für den besten
Roll, `☆` für denselben Bestwert gegen den Altbestand gemessen, `✦` für
einen Erstfund); der Balken sagt dasselbe und dazu alles zwischen den
Extremen. Was aus der Zeichen-Fassung geblieben ist, ist die harte Regel
dahinter: **vorangestellt und von fester Breite.** Das ist keine
Geschmacksfrage — das Detail-Panel bricht lange Zeilen um, zählt sein
Höhenbudget aber in Zeilen. Ein angehängtes "deine 41–96" würde die
längsten Mod-Zeilen umbrechen lassen und das Panel still über seine feste
Höhe schieben, der Fehler aus §4.39.

#### 4.52.1 Ligen: warum eine Datei je Liga die falsche Antwort wäre

Peter, 2026-08-24: "Wir sollten berücksichtigen, dass sich die Werte der
Mods im Laufe der verschiedenen Ligen geändert haben. Evtl. sollten wir
die Modsammlung auf die jeweilige Liga beziehen, d.h. für jede Liga ein
eigenes File."

Der Einwand stimmt, die naheliegende Lösung nicht. **Das Liga-Feld sagt,
wo ein Item LIEGT — nicht, in welcher Liga es GEROLLT wurde.** Standard
und Solo Self-Found sammeln seit Jahren die Items jeder abgelaufenen Liga
ein; ein Ring aus Kalandra liegt heute in Standard. Gemessen an Peters
Bestand:

| Liga | Items | Art |
|---|---|---|
| Solo Self-Found | 31.929 | dauerhaft |
| Standard | 22.896 | dauerhaft |
| SSF Ruthless | 3.365 | dauerhaft |
| Allflame + SSF-Varianten | 1.053 | temporär |

**98 % liegen in dauerhaften Ligen.** Eine Datei je Liga hätte sie in drei
Töpfe geschaufelt, die genauso gemischt sind wie vorher. Dazu ein
statistischer Preis: Die Liga als volle Achse verdoppelt die Zellen
(7.815 → 16.304), jede also dünner besetzt — und dünne Zellen liefern
schlechte Spannen.

Deshalb: **ein Topf je temporärer Liga, ein gemeinsamer für alle
dauerhaften** (`LEGACY_LEAGUE`). Temporäre Ligen sind sauber — dort wurde
alles in dieser Liga gerollt, nach ihrer Tabelle. Der Altbestand bleibt
dicht besetzt, wo Dichte möglich ist, und heißt, was er ist.

Der Topf kommt vom **Item**, nicht aus der Auswahl im Fenster: Ein Ring in
Standard gehört in den Altbestand, auch während man die laufende Liga
betrachtet. Eine unbekannte Liga gilt als temporär — die richtige
Richtung zum Irren, denn eine neue dauerhafte Liga stünde dann für sich,
statt stillschweigend in den Altbestand zu rutschen.

**Die Bewertung nimmt die eigene Liga erst ab
`MIN_LEAGUE_OBSERVATIONS` (5) Sichtungen** und sagt in der Anzeige,
worauf sie sich stützt (voller Farbton: eigener Topf, gedämpft:
Altbestand — §4.52.2). Die Zahl ist
eine Setzung, keine Messung: Unter einer Handvoll Rolls ist eine Spanne
mehr Zufall als Aussage. Eine Bewertung, deren Grundlage man nicht kennt,
ist keine — deshalb reist die Grundlage in `rating_with_basis()` mit dem
Wert mit, statt in einer Fußnote zu stehen.

**Was auch das nicht löst:** Wann ein Item im Altbestand gerollt wurde,
weiß niemand. Ein Legacy-Roll von vor drei Jahren steht dort neben einem
von gestern. Die Sammlung kann das nicht auflösen, und sie behauptet es
auch nicht — sie sagt "so habe ich es gesehen", und im Altbestand heißt
das: irgendwann.

**Warum es den Merker `is_new` überhaupt braucht:** Die Anzeige sieht ein
Item immer erst, NACHDEM es eingetragen wurde — zum Anzeigezeitpunkt ist
also nichts mehr neu. Die Sammlung merkt sich deshalb, was seit dem
letzten `clear_new()` zum ersten Mal auftauchte. Nach der Erstbefüllung
wird einmal aufgeräumt: 6.125 Funde auf einmal sind kein Fund.

**Geplant, noch nicht gebaut:** ein Feld zum Einfügen des Strg+C-Textes
aus dem Spiel. Mit eingeschalteten "Advanced mod descriptions" trägt der
genau das, was der API fehlt — Affix-Name, Tier und echte Wertspanne in
geschweiften Klammern. Ein eingefügtes Item lehrt die Sammlung nicht nur
über sich selbst, sondern über die ZEILE: Sie gilt danach für jedes
andere Item mit derselben Zeile. Damit baut sich die Sammlung ihre eigene
Tier-Tabelle auf, aus dem eigenen Client, ohne fremde Daten. Was von dort
kommt, ist gemessen; was aus API-Zeilen kommt, ist beobachtet — beides
muss in der Anzeige unterscheidbar bleiben.

Getestet: `tests/test_mod_collection.py` (Identität, Spannen je Zahl und
je Rarität, Map-Topf, Bewertung samt der Fälle ohne Vergleich, Neufunde,
Runde durch die Datei, kaputte Zeilen, Schrumpfschutz, unlesbare Datei),
`tests/test_item_detail.py` (nur Mod-Zeilen bekommen eine Marke; das Feld
einer Zeile überlebt den Weg durchs Panel),
`tests/test_main_window_helpers.py` (geladene Fächer landen in der
Sammlung, Balken nur innerhalb der Rarität, Erstbefüllung in Scheiben).

#### 4.52.2 Der Balken vor der Mod-Zeile (`ui/mod_bar.py`)

Peter, 2026-08-24: "Können wir hinter die Mods eine Progressbar machen,
die anzeigt, wo der Mod im Vergleich zu anderen liegt? In etwa so:
|||||||I|| oder so ähnlich?" — und, nachdem die Zeichen-Variante an ihre
Grenzen kam: "Oder wir nehmen keine Balkenzeichen sondern definieren hier
eine extra Spalte mit einem Rechteck und das wird prozentual gefüllt."

Der Balken ist die Verallgemeinerung des Sterns: Er zeigt nicht nur den
Bestwert, sondern die Lage des Rolls in dem, was die Sammlung kennt.
`RaritySpan.rating()` liefert diese Zahl längst; sichtbar war bisher nur
ihr oberes Ende.

**Was ihn überhaupt trägt** (gemessen an Peters Bestand, 202.182
Mod-Zeilen):

| | Anteil |
|---|---|
| Balken | 75,8 % |
| kein Vergleich (nur ein Wert je gesehen) | 23,6 % |
| Zeile der Sammlung unbekannt | 0,6 % |

Der Median-Balken steht auf **218 Sichtungen**; nur 3,2 % auf unter zehn.
Unter `MIN_BAR_OBSERVATIONS` (5) wird gar keiner gezeichnet — das kostet
0,8 % der Zeilen und nimmt die heraus, bei denen zwei Rolls wie eine
Skala aussähen. Eigene Zahl, nicht `MIN_LEAGUE_OBSERVATIONS`: Jene
entscheidet, welcher Topf den Vergleich trägt, diese, ob ein Vergleich
überhaupt gezeigt wird.

**Warum ein gezeichnetes Rechteck und kein Balken aus Zeichen.** Peters
erster Vorschlag war `|||||||I||`; die Messung hat ihn widerlegt, und
zwar an der Stelle, an der man es nicht erwartet — nicht am Balken,
sondern an den 23,6 % Zeilen OHNE Balken. Die brauchen eine Lücke von
exakt der Balkenbreite, sonst rutscht ihr Text nach links. Alle Zeichen
des Block- und Rahmen-Bereichs (U+2500…U+259F) sind gleich breit, in
jeder Schriftgröße; **kein Leerzeichen der Schrift hält dazu ein festes
Verhältnis** — gemessen über 8 bis 14 pt schwankt NBSP zwischen 2,25 und
3,0 Blockbreiten. Ein Rechteck aus gefärbten geschützten Leerzeichen hat
das Problem nicht: Die Spalte besteht IMMER aus derselben Zahl Zellen,
gefärbt wird nur, was gefüllt ist. Die Lücke ist dieselbe Spalte,
ungefärbt.

**Aufbau der Spalte:** 14 Zellen plus zwei Zellen Abstand, bei 9 pt
gemessene 42 px breit und damit rund 7 % Auflösung. Der Erstfund behält
sein `✦` (plus zehn Zellen Auffüllung, die die Spaltenbreite auf ±1 px
trifft) — ein goldener Vollbalken war die naheliegende Alternative und
wurde verworfen, weil er sich als "Maximum" liest, und das ist beim
Erstfund gerade die falsche Aussage. **Ganz voll nur bei
genau 1.0:** Ohne das sähe ein Roll bei 0,97 aus wie der beste je gesehene
— und genau diese Aussage ist die einzige, die der Balken hart trifft.
**Ganz leer nie** (seit 2026-12-20, Peter: "Komplett leer und grau wirkt
irgendwie wie 'nicht vorhanden'"): Der schlechteste Roll behält einen
Strich links, bei Werten der Prioritätenliste in deren Farbe.

**Farben, gerechnet gegen den gemessenen Panel-Grund `#2d2d2d`:** Spur
`#4a4a4a` (Kontrast 1,55, ΔE 9,5 — sichtbar, aber leise), Füllung
`DASH_OK` für den eigenen Topf und ein um 25 % zum Grund gemischter Ton
für den Altbestand (ΔE 10,3 zwischen beiden). Das ist die Unterscheidung,
die vorher `★` und `☆` trugen.

**Der Preis:** Die Spalte steht vor der Mod-Zeile, also braucht dieselbe
Zeile mehr Platz. `ItemDetail.preferred_width()` schlägt sie auf, damit
die 68 Zeichen erhalten bleiben, für die das Panel bemessen ist; bei
gleicher Panelbreite deckt es 93,0 % der Items ohne Abschneiden ab statt
94,2 %.

**Zwei Fallen lagen auf dem Weg**, beide nur im echten Fenster sichtbar:
Der Panel-Grund ist `#2d2d2d`, obwohl `QPalette.Window` `#1e1e1e` meldet
(FALLSTRICKE #76), und Qt schneidet führenden Leerraum am Blockanfang
weg, wodurch die erste Mod-Zeile nach einer Trennlinie ihren Balken in
den Block DAVOR bekam (FALLSTRICKE #77).

**Die Marke ist HTML und wird nicht escaped**, der Mod-Text schon.
Deshalb trägt `item_detail.Line` beide Hälften in getrennten Feldern:
Wären sie ein String, müsste beim Zusammensetzen jemand entscheiden,
welcher Teil escaped wird — und das ist der Weg, auf dem fremder Text
irgendwann als Markup durchrutscht.

Getestet: `tests/test_mod_bar.py` (Füllstand samt beider Klemmungen,
gleiche Zellenzahl in allen Fällen, Farben je Topf, die Schwelle, kein
Balken ohne Zahl, und dass der Balken im Block SEINER Mod-Zeile landet —
geprüft am geparsten `QTextDocument`, weil die Frage nicht an der Schrift
hängt), `tests/test_item_detail.py` (die Escaping-Grenze in beide
Richtungen, Panelbreite).

#### 4.52.3 Das Album: durch die Sammlung blättern (`ui/mod_album.py`)

Peter, 2026-08-24, derselbe Satz, der die ganze Sammlung angestoßen hat:
"Ich finde die Idee mit der eigenen Datenbank am besten, hat etwas von
einer Briefmarkensammlung: Einfach mal jedes Objekt in der Hand gehalten
zu haben und von PoE-VIEW kategorisiert und eingetragen." Die ersten
beiden Stufen beantworten "wie gut ist DIESER Roll" — am Item, im
Moment. Eine Sammlung ist aber erst eine Sammlung, wenn man auch OHNE ein
Item in der Hand durchblättern kann, was man hat. Das ist die dritte
Stufe.

**Aufbau**, bewusst schlicht gehalten — ein Fenster für einen
Nachschlage-Blick, kein eigenes Datenmodell mit eigenen Regeln:

- Eine sortierbare Tabelle (Mod, Art, **Range**, Häufigkeit,
  Beispieltext) über `ModCollection.records()`, ungefiltert 6.125 Zeilen
  bei Peters Bestand.
- Eine Textsuche gegen die Identität (`QSortFilterProxyModel`,
  `setFilterFixedString`) und drei unabhängige Filter daneben — Art
  (Explicit/Implicit/Enchant/…), Liga und Rarität. Alle geltenden
  Bedingungen müssen gleichzeitig zutreffen, sonst ließe sich mit einem
  Filter ein anderer aushebeln. Jedes Menü listet nur Werte, die die
  Sammlung tatsächlich enthält; ein Eintrag ohne Treffer wäre eine
  Sackgasse.
- Ein Klick auf eine Zeile füllt ein Textfeld mit dem vollen Steckbrief:
  jede (Liga, Rarität), in der der Mod je auftauchte, mit Sichtungszahl,
  Wertspanne und Item-Stufen-Bereich — genau die Daten, die
  `RaritySpan`/`ModRecord` ohnehin schon führen, hier nur ausgeschrieben
  statt auf eine einzelne Zahl verdichtet wie am Item.

**Die Range-Spalte, Peters Nachtrag vom 25.08.: "Mir fehlt in der Mod
Collection die Spalte mit Range (minimum to maximum)."** Zeigt den
Wertebereich über GENAU die Töpfe, die Liga- und Raritäts-Filter gerade
durchlassen — bei "All leagues"/"All rarities" also über die ganze
Sammlung. Das ist eine bewusste Wahl gegen die naheliegende Alternative,
für jede Zeile "den einen richtigen" Topf zu erraten: Das würde exakt die
Frage vortäuschen zu beantworten, die die Liga-/Raritäts-Bucketierung
(§4.52.1) überhaupt aufgeworfen hat. Am echten Bestand sichtbar: `# to
maximum Life` zeigt ungefiltert `-148–500` (genau der historische
Ausreißer, der §4.52.1 zur Rarity-Trennung geführt hat), gefiltert auf
"Normal / Magic / Rare" `-148–203`, auf "Unique" `4–500` — die Spalte
zeigt ehrlich, was gerade eingeschlossen ist, statt eine homogene
Population zu unterstellen, die es ohne Filter nicht gibt.

**Liga- und Raritäts-Filter sind gleichzeitig Zeilen- UND
Range-Spalten-Filter** — mit derselben Auswahl gefüttert, aus demselben
Grund: Eine Zeile ohne passenden Topf für die eine Achse hätte für die
andere ohnehin nichts zu zeigen. Der Liga-Filter listet jede in der
Sammlung vorkommende Liga; `None` ist der Sentinel für "keine
Einschränkung" und bewusst NICHT der leere String — der ist
`LEGACY_LEAGUE` selbst, eine echte, einzeln wählbare Liga (der
Altbestand). Beide zu verwechseln hätte den Altbestand unwählbar gemacht.

**Rarität wird in Gruppen gefiltert, nicht einzeln** — Peters eigene
Gliederung ("Unique, Corrupted, (Normal/Magic/Rare), evtl. noch
andere"): Normal/Magic/Rare in einer Gruppe, Unique separat, Corrupted
als eigene Gruppe über alle Basis-Raritäten hinweg, dazu Map und ein
Sammeltopf für Gem/Currency/Card/Relic. Die Gruppen sind als PRÄDIKATE
definiert (`Callable[[int], bool]`), nicht als feste Zahlen-Tupel —
"Corrupted" lässt sich nicht als endliche Liste schreiben, weil der
Aufschlag (siehe unten) auf jeder Basis-Rarität gilt.

Als Combo-Box-Daten stehen die Rarity-Gruppen unter ihrem NAMEN, nicht
dem Prädikat selbst — `QComboBox.findData` verglich zwei identische
Python-Tupel an anderer Stelle gemessen nicht als gleich (FALLSTRICKE
#78), ein String-Schlüssel hat das Problem nicht (dieselbe Lösung wie
beim Art-Filter).

**Corrupted ist kein weiterer Wert einer bestehenden Achse, sondern ein
Aufschlag auf die Rarität selbst** (`mod_collection.CORRUPTED_OFFSET =
1000`, addiert in `collection_bucket()`, wenn `item.corrupted`). Ein
corrupted Rare bekommt damit einen anderen Topf als ein gewöhnliches Rare
UND als ein corrupted Unique — beides nötig, denn manche
Corruption-Ergebnisse sind eigene Implicit-Zeilen mit eigener
Wertetabelle (etwa eine große negative Resistenz als Strafe), die sonst
die Spanne des gewöhnlichen Topfs verzerrt hätten, während die
Rarity-Trennung aus §4.52.1 (Rare ≠ Unique) erhalten bleiben muss.

Diese Bauweise wurde bewusst gegen zwei Alternativen gewählt:

- **Ein eigener Topf, der `frameType` ganz ersetzt** (wie bei `MAP_RARITY`)
  wäre die einfachere Lösung gewesen, hätte aber genau die Rare/Unique-
  Vermischung wieder eingeführt, die §4.52.1 beheben sollte — ein
  corrupted Rare und ein corrupted Unique landeten dann im selben Topf.
- **Eine dritte Verschachtelungsebene** (`spans[league][rarity][corrupted]`)
  wäre am saubersten benannt, hätte aber die Datenstruktur, das
  Dateiformat und jede Stelle betroffen, die `rarity` als einzelnen int
  entgegennimmt (`ModRecord.span()`, `rating()`, `rating_detail()`,
  `mod_bar.py`). Der Aufschlag braucht dagegen NICHTS davon zu ändern:
  `ModRecord.spans` bleibt `dict[str, dict[int, RaritySpan]]`, nur der
  Zahlenraum der inneren Schlüssel wird breiter. Maps bekommen den
  Aufschlag NICHT — Kartenkorruption fügt keine neuen Implicit-Zeilen mit
  eigener Tabelle hinzu wie bei Ausrüstung, der Grund für den Aufschlag
  greift dort nicht.

**Der Balken am Item (§4.52.2) trennt automatisch mit**, ohne dass
`mod_bar.py` etwas davon weiß: Er bekommt seine Rarität über
`item_buckets()`/`collection_bucket()` und vergleicht ohnehin nur
innerhalb desselben Zahlenwerts — ein corrupted Item landet jetzt einfach
in einem anderen Zahlenwert und wird nur noch gegen andere corrupted
Items derselben Basis-Rarität verglichen. Nebenwirkung: Manche Mod-Zeilen
rutschen dadurch unter `MIN_BAR_OBSERVATIONS` und zeigen vorübergehend
keinen Balken mehr, bis genug corrupted Sichtungen zusammengekommen sind
— derselbe Tausch von Abdeckung gegen Richtigkeit wie beim Map-Topf.

**Nur NEUE Beobachtungen werden getrennt.** Ein Wert, der vor dieser
Änderung im gewöhnlichen Topf gelandet ist (corrupted oder nicht, beides
ununterscheidbar gemischt), bleibt dort für immer stehen — `RaritySpan`
kennt nur "je gesehen", kein Rückgängig. Dieselbe Regel wie bei der
Liga-Trennung: Gemessen an Peters Bestand haben 4.622 von 59.253 Items
(rund 7,8 %) `corrupted=true`; ihre bereits gespeicherten Beiträge zu den
alten, ungetrennten Töpfen bleiben, wo sie sind, und nur der weitere
Zuwachs trennt sich sauber.

**Ein Schnappschuss, keine Live-Ansicht.** Jeder Klick auf den
Werkzeugleisten-Knopf öffnet eine neue Instanz mit dem aktuellen Stand
der Sammlung (dieselbe Bauweise wie die Paperdoll, §4.7) — kein
Abonnement auf künftige Beobachtungen. Ein Fenster zum Durchblättern, das
sich unter der Maus neu sortiert, wäre schlechter als eines, das beim
nächsten Öffnen einfach frisch befüllt ist.

Getestet: `tests/test_mod_collection.py` (Corrupted-Aufschlag trennt von
gewöhnlicher UND von Unique-Rarität, trifft Maps nicht, die
Grenzwert-Falle bei `frameType 0` — ein `>` statt `>=` hätte genau diesen
einen Fall übersehen), `tests/test_mod_album.py` (Anzeigenamen inklusive
der beiden Sonder-Raritäten und "Corrupted X", der Steckbrief-Text, alle
vier Filter einzeln und kombiniert, die Corrupted-Gruppe über
Basis-Raritäten hinweg, die Range-Spalte inklusive mehrzahliger Mods,
negativer Spannen und der Liga-Sentinel-Falle, jedes Menü ohne leere
Einträge), `tests/test_main_window_helpers.py` (der Werkzeugleisten-Knopf
öffnet das Fenster mit der tatsächlichen Sammlung des laufenden
Fensters).

#### 4.52.4 Tier-Bänder aus dem Item-Level (`services/mod_tiers.py`)

Peter, 2026-08-25: "Ich weiß, dass Items mit einem Tier versehen sind;
wir kennen das Item-Level; wir wissen, dass ab einem bestimmten
Item-Level der nächste Tier freigeschaltet wird und dadurch der Range
erhöht wird; anhand der Gauss-Verteilung sollten wir die verschiedenen
Ranges eigentlich auseinanderkennen können."

**Der Gedanke stimmt, die Statistik geht anders aus — und das ist der
Kern dieses Abschnitts.**

**Warum Gauß nicht greift.** PoE-Tiers grenzen lückenlos aneinander. In
Peters Daten ist das Sechserraster direkt sichtbar: Plateaus bei 11, 17,
23, 29, 35, 41, 45. Zwischen 11 und 12 liegt kein Tal, sondern eine
Kante. Innerhalb eines Tiers ist der Roll gleichverteilt, nicht
glockenförmig. Ein Gauß-Mixture sucht getrennte Hügel — hier gibt es
keine. Im reinen Werte-Histogramm bliebe nur ein schwaches Signal übrig:
Die Dichte fällt an jeder Grenze etwas ab, weil hohe Tiers auf weniger
Items vorkommen.

**Das Item-Level ist kein statistisches Signal, sondern ein Beweis.** Ein
Tier KANN unterhalb seiner Freischaltung nicht auftreten. Die belastbare
Größe ist deshalb die untere Einhüllende: "das niedrigste iLvl, auf dem
ich je einen Wert ≥ t gesehen habe". Sie ist von Natur aus monoton, und
fehlende Daten machen sie nur zu vorsichtig, nie falsch.

**Gerechnet wird mit der Pareto-Front** (`mod_collection.add_evidence`).
Ein Beleg zählt nur, wenn kein anderer gleichzeitig einen höheren Wert
UND ein niedrigeres iLvl hat. Das ist genau die Treppe, und ihre Länge
hängt an der Zahl der Tiers, nicht an der Zahl der Beobachtungen: 1323
Sichtungen von `#% to Cold Resistance` schrumpfen auf 15 Punkte.
GESPEICHERT wurde die Front nur in Aufbau 3/4; seit Aufbau 5 liegt
stattdessen das Werte-Kontenbuch in der Datei (§4.52.6), aus dem
`ModRecord.tier_front` sie bei Bedarf ableitet — für die Front zählt je
Wert ohnehin nur sein niedrigstes iLvl, die Ableitung verliert also
nichts.

**Die Basis-Kategorie ist eine eigene Achse, die Liga nicht.** Ein Ring
rollt eine andere Tier-Tabelle als eine Rüstung, bei identischem
Mod-Text; ohne diese Trennung verschmiert die Leiter. Die Liga dagegen
spielt für die Tier-Schwellen keine Rolle und würde die Belege nur
ausdünnen — sie fehlt im Kontenbuch deshalb bewusst, obwohl `spans`
sie führt.

**Belegt werden nur gerollte Affixe** (`mod_collection.tierable`):
unkorrumpierte Magic-/Rare-Items mit bekanntem Item-Level. Normal hat
keine Affixe, Unique feste Werte, Maps eine eigene Tabelle, und
Korrumpiertes bringt Vaal-Ergebnisse mit eigenen Wertebereichen mit. Der
Corrupted-Aufschlag (§4.52.2) erledigt den letzten Fall schon von selbst,
weil er die Rarität aus dem Bereich `(1, 2)` heraushebt.

**Wie gut die Ableitung ist — gemessen gegen künstliche Daten mit
bekannter Wahrheit:**

| Item-Level der Belege | Beobachtungen | Güte (F1) |
|---|---|---|
| gleichverteilt 1–84 | 2000 | **1,00** |
| gleichverteilt 1–84 | 250 | 0,46 |
| wie in Peters Bestand | 2000 | 0,75 |
| nur 75–85 (Endgame) | beliebig | **0,25** |

**Die Methode ist also in Ordnung; was ihr fehlt, ist Streuung im
Item-Level — nicht Masse.** In Peters Bestand liegen 83,6 % der
Magic-/Rare-Items bei iLvl 70+ und nur 7,0 % unter iLvl 60. Ab iLvl 75
sind alle Tiers bis auf das letzte verfügbar; die Einhüllende hat dort
nichts mehr zu trennen, und weitere zehntausend Maps ändern daran
nichts. Scharf werden die Bänder erst, wenn eine Liga wieder von unten
hochgespielt wird.

**Deshalb schweigt `bands()` lieber.** Das Kriterium ist das tiefste
Belegs-iLvl — der stärkste der getesteten Prädiktoren (gegen
Front-Länge, iLvl-Spanne und Zahl der Beobachtungen): Reichen die Belege
unter iLvl 19, liegt die Güte im Mittel bei 0,81; fangen sie erst bei
iLvl 57 an, nur noch bei 0,24. An Peters Bestand tragen 189 von 2.144
Töpfen mit Belegen (8,8 %) überhaupt Bänder. Wo nicht, nennt
`why_silent()` den Grund — ein leeres Feld sähe aus wie ein Fehler, und
der häufigste Grund ist kein Mangel der Sammlung, sondern eine
Eigenschaft der Items.

**Warum das ein eigenes Modul ist.** `mod_collection` sammelt Belege und
verspricht ausdrücklich, nichts zu behaupten ("Beobachtung, keine
Wahrheit"). Bänder abzuleiten IST eine Behauptung. Die Trennung hält
sichtbar, welche Zahl woher kommt — und dieselbe Grenze steht in der
Anzeige: Obergrenzen sind belegt, Untergrenzen erschlossen (aus der
Annahme, dass Tiers lückenlos aneinandergrenzen). Eine Tier-NUMMER wird
bewusst nicht vergeben: Solange unbekannt ist, wie viele Tiers über dem
höchsten gesehenen liegen, wäre "T3" eine Erfindung.

**Der Nachtrag für vorhandene Sammlungen** (`backfill_tiers`) trägt die
Belege aus dem Cache nach, **ohne einen einzigen Zählstand anzufassen**.
Einfach neu einzulesen wäre der naheliegende Weg und der falsche: Jede
Sichtung zählte doppelt, und die Sammlung ist der einzige Ort, an dem ein
verkauftes Item noch existiert — eine verdoppelte Zählung ließe sich nie
wieder herausrechnen. Kostet gemessene 0,33 s für 59.253 Items.

Getestet: `tests/test_mod_tiers.py` (Pareto-Logik in beide Richtungen,
die Kappung, die echte Front aus Peters Bestand reproduziert die
bekannte Resistenzleiter, Bänder grenzen lückenlos aneinander — und vor
allem: Endgame-Belege ergeben KEINE Bänder, und das Schweigen begründet
sich selbst), `tests/test_mod_collection.py` (nur gerollte Affixe zählen
als Beleg, der Nachtrag lässt jeden Zählstand unberührt und legt keine
Einträge an, Runde durch die Datei, ein Stand nach Aufbau 2 lädt weiter),
`tests/test_mod_album.py` (Bänder im Steckbrief, der Grund beim
Schweigen, die Kennzeichnung von Beleg gegen Annahme).

#### 4.52.5 Die Kartenansicht: das Album als Album (`ui/mod_album.py`)

Peter, 2026-08-27, mit einem Screenshot der Tabelle: "das fühlt sich
irgendwie nicht wie ein Sammel-Album an." Die Diagnose dahinter: Ein
Briefmarkenalbum hat Seiten, Prunkstücke und sichtbare Lücken — die
Tabelle hatte nichts davon, sie war ehrlich eine Datenbank-Ansicht.
Zwei der drei Zutaten waren ohne neue Datenquelle zu haben und sind
diese Stufe; die dritte (Lücken = "was es im Spiel gibt, aber du nie
gesehen hast") bräuchte eine externe Mod-Liste und bleibt ein eigenes
Vorhaben.

**Karten statt Zeilen.** Eine `QListView` im IconMode mit einem
`QStyledItemDelegate` (`ModCardDelegate`) zeichnet jede Mod-Identität
als Karte: Name (zwei Zeilen, Volltext im Tooltip — die längste
Identität in Peters Bestand hat 381 Zeichen), Range in Grün, Art und
Sichtungszahl gedämpft in der Fußzeile. Bewusst KEINE 6.125
Karten-Widgets: Die Listenansicht zeichnet nur Sichtbares
(`LayoutMode.Batched`, `uniformItemSizes`), und weil sie auf DEMSELBEN
Proxy-Modell sitzt wie die Tabelle, wirken Suche und alle Filter in
beiden Ansichten identisch, ohne eine Zeile doppelter Filterlogik.
Beide Ansichten teilen sich zudem EIN `QItemSelectionModel` — wer in
der Tabelle eine Zeile wählt und umschaltet, steht auf derselben Karte.

**Trophäen als Sortier-Linsen, nicht als eigene Seiten.** "Newest
finds", "Most seen" und "Seen once first" sind Sortierungen derselben
Karten (`ALBUM_SORTS`): Einzelstücke tragen zusätzlich einen goldenen
Rand (`DASH_WARN` — die App hat genau ein Bernstein, und es bedeutet
"besonders"), Sitzungs-Funde ein ✦ (dasselbe Zeichen wie am Item,
§4.52.2). In der Tabelle sortiert weiter der Spaltenkopf; beim
Umschalten dorthin wird die Sortier-Rolle auf `DisplayRole`
zurückgesetzt, sonst deutete eine übrig gebliebene `FIRST_SEEN_ROLE`
jeden Kopf-Klick auf der Mod-Spalte still um.

**"Zuletzt eingetragen" braucht ein Datum: `first_seen`** (Aufbau 4 der
Datei, §`VERSION`). Nur der ERSTE Kontakt setzt es; ein alter Stand lädt
mit 0 = Grundstock, denn der Cache weiß nicht, WANN ein Item erstmals
durch die Truhe ging, und ein nachträglich erfundenes Datum wäre eine
Behauptung. Der Grundstock schreibt das Feld gar nicht erst in die Datei
(6.000+ bedeutungslose Nullen). Im Steckbrief steht das Datum als
"entered the collection on …", im Grundstock-Fall gar nichts.

**Der Sammlungs-Puls statt eines grauen Platzhalters.** Solange keine
Karte gewählt ist, zeigt das Detail-Feld den Stand der Sammlung
(`collection_greeting`): Gesamtzahl, Einzelstücke, Funde dieser Sitzung,
jüngster Fund mit Datum. Ein Album schlägt man auf und sieht zuerst,
wie es um die Sammlung steht.

**Farben gerechnet, nicht begutachtet** (gegen den GEMESSENEN Grund
`#2d2d2d` aus FALLSTRICKE #76, den die Ansicht per Stylesheet erzwingt,
statt `QPalette.Base` zu vertrauen): Karte `#3c3c3c` (ΔE 4,8 zum Grund)
mit Rand `#555555` (ΔE 9,7 zur Karte), Name `#e8e6e3` (WCAG 9,4),
Nebentext `#b0b0b0` (5,4), Range `#8fbf7f` (5,5 — `DASH_OK` selbst läge
mit 4,4 knapp unter 4,5), Einzelstück-Rand `DASH_WARN` (ΔE 52,8).

Getestet: `tests/test_mod_album.py` (Rollen, Sortier-Linsen, geteilte
Auswahl, Rücksetzen der Sortier-Rolle, Zeichnen ohne Fehler, Puls-Text,
Datum nur wo bekannt) und `tests/test_mod_collection.py` (Datum nur beim
ersten Kontakt, Runde durch die Datei, Grundstock schreibt kein Feld,
`new_keys` als Schnappschuss).

#### 4.52.6 Das Werte-Kontenbuch und die Band-Tabelle

Peter, 2026-08-27, zur Tier-Anzeige im Album: Er wollte je Tier eine
Zeile der Form `Count | Min | Max | iLvl-Min | iLvl-Max`. Aus einer
Pareto-Front lassen sich aber keine Zählungen je Band gewinnen — sie
hält von jedem Wert nur den besten Beleg. Aufbau 5 der Datei ersetzt
die gespeicherte Front deshalb durch das **Kontenbuch**
(`ModRecord.tier_ledger`): je Basis-Kategorie und WERT die Zahl der
Sichtungen samt iLvl-Spanne (`wert → [n, il_min, il_max]`). Die Front
ist daraus jederzeit ableitbar (`tier_front`), die Umkehrung nicht —
darum ersetzt das Buch die Front, statt daneben zu liegen. Gemessen an
Peters Cache: 32.258 Wert-Zeilen, ~0,7 MB, größtes Konto 76 Werte
(`# to maximum Life`); die Kappung `_MAX_LEDGER_VALUES = 512` ist reine
Vorsicht.

**Der Sprung von Aufbau 3/4 auf 5 nutzt den vorhandenen Nachtrag.** Ein
alter `tiers`-Block wird beim Laden verworfen — ohne Zählungen wäre er
im Kontenbuch eine Zeile mit erfundenem `n`. Danach ist
`has_tier_evidence()` falsch, und derselbe Mechanismus, der beim Sprung
auf Aufbau 3 die Belege aus dem Cache nachtrug (`backfill_tiers`,
§4.52.4), baut beim nächsten Start das volle Buch auf, ohne einen
Album-Zählstand anzufassen.

**Die Bänder heißen Prozent, nicht T-Nummern** (`mod_album.band_table`).
Peters eigene Begründung: "Wenn wir Zahlen benutzen ist das mit Ingame
verwechselbar und gerade am Anfang stimmt das noch nicht." Jedes Band
trägt seinen Anteil an der gesehenen Wertspanne (`0–14 %`, `21–100 %`);
sobald genug Daten das echte Tier-System hergeben, wird umbenannt. In
der Tabelle steht je Band: Sichtungen, Wert-Spanne, iLvl-Spanne — jeder
Wert des Kontos gehört zum ERSTEN Band, dessen Obergrenze er nicht
übersteigt, damit auch halbzahlige Werte zwischen zwei ganzzahligen
Grenzen nicht durchfallen. Das Detail-Feld ist seither eine feste
Schrift (`QFontDatabase.systemFont(FixedFont)`), sonst stünden die
Spalten nur ungefähr untereinander.

Getestet: `tests/test_mod_collection.py` (Kontenbuch akkumuliert je
Wert, Front aus dem Buch nimmt je Wert das niedrigste iLvl, alter
`tiers`-Block wird verworfen und der Nachtrag springt an) und
`tests/test_mod_album.py` (Zählungen je Band, Prozent-Beschriftung ohne
ein einziges "T", kein Wert fällt zwischen zwei Bänder, Tabelle im
Steckbrief).

#### 4.52.7 Eine Sichtung ist ein Item, kein Abruf (Aufbau 7)

Peter, 2026-08-28 spät, im Album seiner frischen Liga: "T2 71× gesehen?
Kontrollier das doch bei Gelegenheit nach." Ein Paar Boots mit +101
Life, in vier Kategorien zugleich dieselbe 71 — das war die aktuelle
Ausrüstung, und das Log zeigte 81 Charakter-Abrufe seit dem
Tier-Neuaufbau (Auto-Refresh alle ~56 s fürs XP-Tracking).
`_on_character_items` und `_on_stash_items` reichten bei JEDEM Abruf
alle Items erneut an `observe_items` — seit dem Bau der Sammlung am
24.08. Die Zahlen waren also Bestand × Abrufe, und die Fünf-Sichtungen-
Schwelle des Balkens (§4.52.2) ließ sich mit fünf Abrufen eines
einzigen Items nehmen. Aufgefallen ist es erst, als die Liga-Sicht
(§4.53.3) klein genug war, um die Wiederholung zu erkennen.

**Der Filter** (`fresh_items`): Vor jedem `observe_items` wird gegen
den vorigen Stand DESSELBEN Behälters (Fach bzw. Charakter) verglichen;
gezählt wird nur, was dort noch nicht lag. Der Fingerabdruck ist die
Item-ID plus alle Mod-Zeilen (`item_fingerprint`) — die ID allein
reicht nicht, ein gecraftetes Item behält sie und hat trotzdem neue
Zeilen. Kein persistenter Speicher nötig: Beim Start ist der Cache aus
der Datei der Vergleichsstand. Ein Item, das in ein anderes Fach
wandert, zählt höchstens einmal mehr — bewusst hingenommen, statt 59.000
Fingerabdrücke mitzuschreiben.

**Der Neuaufbau** (Peters Entscheidung, "Beides"): Ein Stand aus
Aufbau ≤ 6 wird nicht übernommen. `from_payload` behält je Eintrag nur
die Hülle mit `first_seen` (aus dem Cache nicht wiedergewinnbar) und
setzt `needs_rebuild`; `_restore_mod_collection` legt die alte Datei
beiseite (`retire` → `mod-collection-X.pre-v7.json`) und zählt den
ganzen Cache in Scheiben neu (Seed-Modus "rebuild"); `prune_unseen`
wirft danach die Hüllen weg, die nicht mehr auftauchten — verkaufte
oder zerlegte Items. Das Beiseitelegen ist kein Komfort, sondern
Voraussetzung: `save` lehnt Schrumpfen zu Recht ab (§4.52), und der
Neuaufbau kann kleiner sein als die alte Datei.

Getestet: `tests/test_mod_collection.py` (Fingerabdruck sieht Crafts,
Refetch zählt nicht, Hüllen mit `first_seen`, v7 lädt normal, `observe`
auf eine Hülle behält das Datum, `prune_unseen`, `retire`) und
`tests/test_main_window_helpers.py` (Fach dreimal abgeholt = 1
Sichtung, Charakter fünfmal + einmal gecraftet = 2, Neuaufbau-Weg
Ende-zu-Ende mit beiseitegelegter Datei). Acht Gegenproben, alle rissen.

#### 4.52.8 Hauptwerte: Rüstung und Schaden als Pseudo-Zeilen (Aufbau 8)

Peter, 2026-08-29: "Ich hätte gerne auch die Main-Stats berücksichtigt,
also den Rüstungswert und Schadenswert in Abhängigkeit von der
jeweiligen Rüstungs- oder Waffenart." Per `AskUserQuestion` entschieden:
Album-Karten UND Balken am Item, Maßstab die gesehene Spanne, Rohwerte
einzeln (kein errechneter DPS).

**Gemessen, was es zu sammeln gibt** (22.096 Normal/Magic/Rare-Items
mit Kategorie in Peters Cache): Rüstungsteile tragen Armour, Evasion
Rating, Energy Shield, Ward; Schilde dazu Chance to Block; Waffen
Physical Damage (`"42-127"`), Critical Strike Chance (`"6.50%"`),
Attacks per Second, Elemental Damage (ein Wert je Element). Quality,
Weapon Range und Memory Strands bleiben draußen — keine Basiseigenschaft,
die man sammelt. `base_items` in RePoE kennt zwar den Grundwert jeder
Basis (Plate Vest 19–27 Armour), aber Peter hat die GESEHENE Spanne als
Maßstab gewählt: Quality und lokale Mods heben ein 2.400er Body Armour
weit über jeden Grundwert, ein Balken gegen die Basen stünde bei 300 %.

**Der Kniff: Hauptwerte gehen als Pseudo-Zeilen denselben Weg wie
Mods.** `base_stat_line()` macht aus Kategorie und Property eine Zeile
— `"Body Armour: Armour 668"`, `"Bow: Physical Damage 42 to 127"` —
und die Sammlung behandelt sie unter der erfundenen Art
`BASE_STAT_KIND` wie jede Mod-Zeile: `mod_identity` ergibt `"Body
Armour: Armour #"`, Spannen je Liga und Rarität, Karte im Album (Art
"Base stat"), Balken über `mod_bar.mark_for` — kein neuer Datentyp,
kein zweites Kontenbuch. Die Kategorie steht VORN in der Zeile, weil
668 Armour auf Handschuhen enorm und auf einer Brust mager ist; sie ist
Teil der Identität, nicht Zusatzachse. Kein Tier-Konto (kein
`category`-Argument beim `observe`): Für Hauptwerte gibt es keine
Leiter.

**Zwei Fallen aus der API-Schreibweise:** `"42-127"` darf nicht durch
`mod_values` — dessen Zahlen-Regex läse `-127` als negative Zahl. Die
Zeile schreibt deshalb `to` wie das Spiel selbst ("Adds 42 to 127"),
über einen eigenen Spannen-Regex (`_DAMAGE_RANGE`). Und Elemental
Damage steht als bis zu drei Werte (Feuer, Kälte, Blitz) — gesammelt
wird die SUMME der Minima und Maxima, der Gesamtwert, der beim
Vergleichen zählt.

**Im Item-Detail** bekommen die Property-Zeilen jetzt eine Balkenspalte:
Hauptwerte den Balken (oder ✦), die übrigen Eigenschaften eine leere
Spalte derselben Breite — sonst stünde Quality drei Zellen weiter links
als Armour. Mit `_no_mark` bleibt alles leer, die Breiten-Tests des
Panels sind unberührt.

**Nachtrag statt Neuaufbau:** Das Dateiformat ändert sich nicht, nur
eine neue Art steht in den Zeilen. `has_base_stats()` entscheidet beim
Start; `backfill_base_stats()` DARF zählen (die Einträge existieren
noch nicht, nichts verdoppelt sich) und lässt Mod-Zählstände in Ruhe.
`_restore_mod_collection` fasst Tier- und Hauptwert-Nachtrag zum
Seed-Modus "backfill" mit zwei Flags zusammen — beide können fehlen,
beide laufen dann in derselben Scheiben-Schleife.

Getestet: `tests/test_mod_collection.py` (Kategorie vorn, `to` statt
Bindestrich samt `mod_values`/`mod_identity` darauf, Elementar-Summe,
Nicht-Hauptwerte bleiben draußen, Bogen und Brust, `observe_item`
sammelt ohne Tier-Konto, Nachtrag lässt Zählstände in Ruhe, Roundtrip),
`tests/test_item_detail.py` (Balkenspalte für Hauptwerte, leere für den
Rest, nichts ohne Marken-Funktion), `tests/test_main_window_helpers.py`
(Stand mit Tiers, ohne Hauptwerte → nur die kommen dazu). Acht
Gegenproben, alle rissen; Smoke am echten Cache, Detail und Album nativ
gegriffen.

#### 4.52.9 Kategorien korrigiert, Belege umgebucht (Aufbau 9)

14 Rüstungsbasen (Iron Hat, Leather Cap, die „…Helm“-Helme, Runic Crest,
Treads/Sabatons/Sollerets, Runic Gages) galten in `item_category` als
Body Armour (FALLSTRICKE #109). Die neue Endungs-Tabelle
`ARMOUR_SUFFIX_CATEGORIES` gilt nur für Items mit Rüstungswerten
(„Crest“ trifft sonst Kartenfragmente); gegen alle 624 Ausrüstungs-Basen
aus RePoE geprüft.

Im Album stand die falsche Kategorie im Tier-Kontenbuch und in den
Hauptwert-Zeilen. Kein Neuaufbau aus dem Cache — der hätte 13 % der
Tier-Belege und ein Viertel der Hauptwert-Sichtungen gekostet, weil
verkaufte Items nur im Album leben. Stattdessen `recategorize`, einmal
beim ersten Start mit einer Datei aus Aufbau 7/8 (`needs_recategorize`),
vor `clear_new`: Für jedes Cache-Item, das bis Aufbau 8 Body Armour war
(`legacy_category`), wird der Beleg unter Body Armour zurückgenommen
(`unbook_tier_evidence`, `unobserve_count`) und unter der richtigen
Kategorie neu gebucht — nur, wo es ihn gibt. Zähler exakt, Min/Max nicht
verkleinerbar, verkaufte Teile bleiben unter Body Armour. Die Sammlung
gilt danach immer als geändert, damit die Datei als Aufbau 9 gespeichert
wird; ein zweiter Lauf nähme echten Brustrüstungen Belege weg. Einträge
werden nie gelöscht (`save` lehnt Schrumpfen ab).

### 4.53 Das Fundament der echten Mod-Datenbank (`services/mod_knowledge.py`)

> **Werte in Anzeige-Einheiten** (seit 2026-12-13, FALLSTRICKE #107): Die
> Leitern rechnen die Rohwerte aus RePoE mit den `index_handlers` der
> Übersetzung um (`display_value`) — Life-Regeneration pro Minute → pro
> Sekunde, `negate` bei „reduced“, Millisekunden → Sekunden. Vorher
> fanden diese Mods keine Stufe.

Peter beim Betrachten der Prozent-Bänder aus §4.52.6, nach einem
Vergleich mit CraftOfExiles Intelligence-Tabelle: "was sehe ich hier
und was bringt mir das? [...] Ich bin mir nicht sicher, ob wir hier was
Sinnvolles machen oder einem Gespenst hinterherjagen." Eine
Machbarkeitsmessung (read-only gegen Peters echten Bestand, nichts
davon gespeichert) beantwortete das: **kein Gespenst.** RePoE
(`repoe-fork/repoe`, aktiv gepflegt, Exporte unter
`https://repoe-fork.github.io/`) liefert Mod-Definitionen, Stat-
Übersetzungen und Item-Basen als offene JSON-Exporte aus dem
Spielclient selbst — daraus lassen sich echte Tier-Leitern bauen, ohne
selbst tausende Beobachtungen zu brauchen.

**Lizenz-Falle, deshalb Laufzeit-Download statt Repo-Bündelung.** RePoEs
CODE ist MIT, die generierten DATEN gehören laut dessen eigenem
`LICENSE.md` GGG. Genau wie der poe.ninja-Preis-Cache (`price_cache.py`)
lädt `mod_knowledge.py` die Dateien deshalb zur Laufzeit
(`fetch()`, TTL 7 Tage — RePoE ändert sich mit Spiel-Patches, nicht mit
Sitzungen) und hält sie unter `%LOCALAPPDATA%/PoE-VIEW2/cache/mod-knowledge/`
vor, statt sie mitzuliefern. Ein Teil-Download (Abbruch nach der ersten
von vieren) darf keinen inkonsistenten Stand hinterlassen — erst
wenn alle da sind, schreibt `fetch()` sie und den Manifest.

**Die Übersetzung stat_id+Wert → Mod-Identität braucht die
`index_handlers` (negate, divide_by_X, ...) nicht.** `mod_identity()`
(§4.52, `mod_collection.py`) ersetzt JEDE Ziffernfolge durch `#` — für
die Identität reicht ein plausibel-numerisch gerenderter Text,
`render_identity()` rendert deshalb nur grob (Vorzeichen/Format aus der
passenden `condition`) und verzichtet auf die exakte Umrechnung. Das
war Teil der Messung, keine Abkürzung erst hier.

**Die Ground-Truth-Leiter ist über (Identität, `item_category()`)
geschlüsselt**, im selben Namensraum wie `ModRecord.tier_ledger` — nur
so sind beide vergleichbar. RePoEs Eligibility läuft dagegen über
Item-BASIS-Tags ("dex_boots", nicht "boots"), also muss `build()`
übersetzen: Es hält je Kategorie die Tag-Mengen ihrer ausgelieferten
Basen (`_bases_by_category`, eine Menge JE BASIS) und lässt einen Mod
zu, sobald er auf irgendeiner davon erscheinen kann.

**Drei Fehler in genau dieser Übersetzung — alle drei erst durch eine
Messung sichtbar, keiner durch einen Test** (FALLSTRICKE #79; Peters
CraftOfExile-Screenshot nennt für Intelligence/Amulett neun Tiers, die
erste Fassung baute eine einzige Sprosse, und die auch noch die
falsche):

1. *`spawn_weights` ist eine geordnete LISTE, keine Tabelle.* Das Spiel
   nimmt den ersten Eintrag, dessen Tag die Basis trägt; `default`
   steht am Ende und fängt den Rest. Die erste Fassung iterierte
   stattdessen über die Tags der Basis und schlug in einer
   Gewichts-Tabelle nach — dieselbe Menge, andere Reihenfolge. Weil die
   Tags in einem `frozenset` lagen, war das Ergebnis zwischen zwei
   Prozessen sogar verschieden (Pythons Hash-Randomisierung): Derselbe
   Cache lieferte mal eine Leiter, mal keine.
2. *Die Tag-VEREINIGUNG einer Kategorie ist eine Basis, die es nicht
   gibt.* Ein Schild vereinigt `int_armour`, `str_armour`, … — und die
   lokalen Verteidigungs-Mods schließen genau die fremden
   Rüstungstypen mit Gewicht 0 aus, VOR ihrem eigenen Tag. Gegen das
   Phantom geprüft greift der Ausschluss und der Mod verschwindet. An
   echten Daten trifft das 781 (Mod, Kategorie)-Paare, ausnahmslos in
   dieser Richtung. Deshalb wird je Basis geprüft und über die Basen
   oderverknüpft.
3. *Die Domain bestimmt die Kategorie, nicht das Gewicht.*
   `IntelligenceJewel` trägt `[{not_int: 300}, {default: 500}]`; ein
   Amulett hat keinen dieser Tags außer `default`, also war der
   Jewel-Mod für JEDE Kategorie zugelassen und schob sich als
   zusätzliche Sprosse vor die echten. Jetzt gilt: `domain: "misc"` und
   `"abyss_jewel"` nur für Jewels, `"item"` für alles außer Jewels.
   Nachtrag 2026-12-21: RePoE nennt `misc` inzwischen `jewel`; beide
   Namen gelten (FALLSTRICKE #121). Flaschen haben seither ihre eigene
   Domain `flask` (§4.69.3).

Danach reproduziert das Modul Peters Screenblatt exakt (neun Sprossen,
Freischaltung bei iLvl 1/11/22/33/44/55/66/74/82). Alle drei Fehler
stecken als Regressionstest im Modul, jeder mit gefahrener Gegenprobe.

**Was Annäherung BLEIBT:** Eine Kategorie fasst mehrere Basen zusammen,
ein Mod gilt als "für Boots möglich", sobald irgendein Stiefel ihn
tragen kann — auf einem Plattenstiefel muss er deshalb nicht erscheinen.
Ebenso fallen Abyss- und gewöhnliche Jewels in einen Topf, weil
`item_category()` sie über die baseType-Endung ohnehin nicht trennt.
Beides ist die Auflösung, die unser eigener Kategorie-Begriff hergibt.

**Kernzahl, validiert gegen das fertige Modul (nicht nur das
Mess-Skript):** **81,0 %** von Peters 113.290 tier-fähigen Sichtungen
haben eine belegte Leiter (39,5 % der 2.144 Identität/Kategorie-Paare,
davon 620 mit mehr als einer Sprosse). Vor der Korrektur der drei
Fehler oben waren es 68,0 % — und von den damals 9.842 "Leitern" hatten
nur 3,3 % überhaupt mehr als eine Sprosse, waren also gar keine Leitern.
Die verbleibenden Lücken (waffentyp-bedingte Jewel-Mods,
Hybrid-ES/Armour, Cluster-Jewels) sind noch nicht angefasst.

`build()` liefert ein schreibgeschütztes `Knowledge`-Objekt
(`ladder(identity, category)`, `has(...)`), `get()` hält es als
Im-Speicher-Singleton — das Bauen liest und verarbeitet ~30 MB JSON,
das lohnt sich nicht bei jeder Abfrage neu.

**Das Laden ist verdrahtet, eine UI-Auswertung noch nicht.** Ein neuer
`FetchModKnowledgeJob` (`services/api_worker.py`) läuft — wie
`FetchPricesJob` — ohne Login und ohne GGGs Rate-Limit-Budget zu
berühren, deshalb weder in `_NEEDS_AUTH` noch von `_skip_read_only`
betroffen. `MainWindow` reiht ihn einmal pro Programmstart ein, direkt
nach `BootstrapJob` (Reihenfolge spielt hier anders als bei Bootstrap
keine Rolle — der Job hängt an nichts, was `_build_ui()` auslöst). Im
Worker-Thread ruft er `ensure_fresh()` (Download nur bei Bedarf) und
danach IMMER `get(rebuild=True)`: Selbst ein bereits frischer
Platten-Cache muss einmal pro Prozess aus JSON in Python-Objekte
geparst werden, das ist der eigentlich teure Teil, nicht der Download
selbst. Das Ergebnis (`Knowledge | None`) landet über das Signal
`mod_knowledge_loaded` in `MainWindow._mod_knowledge` — bisher nur
gespeichert und geloggt, von keiner UI-Stelle gelesen.

**`_cache_dir()` ist eine Funktion, keine Modul-Konstante** — dieselbe
Regel wie bei `cache_backup.directory()`: `config.APP_DATA_DIR` bei
Modul-Import einzufrieren hätte den Testschutz (`tests/conftest.py`
biegt `APP_DATA_DIR` pro Test auf ein Temp-Verzeichnis um) wirkungslos
gemacht. Aus demselben Grund patcht `conftest.py`s Autouse-Fixture
zusätzlich `mod_knowledge.fetch` auf einen Fehlschlag: Ohne diese Zeile
hätte JEDES `MainWindow()` in der Testsuite (der Cache in einem frischen
Temp-Verzeichnis ist nie "fresh") real gegen `repoe-fork.github.io`
abgerufen.

Dieser Abschnitt ist damit das FUNDAMENT samt Lade-Pipeline (Stufe 1
eines vierstufigen Plans — Album-Range gegen die echte Spanne, echte
T-Nummern statt Prozent, Geisterkarten für nie gesehene Mods), Stufe
2–4 (die eigentliche UI-Auswertung) stehen noch aus.

Getestet: `tests/test_mod_knowledge.py` (Download/Cache-Lebenszyklus
gegen gemocktes HTTP, Leiter-Bau gegen kleine RePoE-artige Fixtures,
die Sackgassen der Messung UND die drei Übersetzungsfehler oben als
Regressionstest — die Fixture bildet dafür die echten Muster nach: eine
Basis mit zwei Tags für die Reihenfolge, zwei Basen derselben Kategorie
für die je-Basis-Prüfung, ein Jewel-Mod mit positivem `default` für die
Domain-Regel), `tests/test_api_worker.py` (Dispatch ruft `ensure_fresh`
dann `get(rebuild=True)`, kein Status-Text, läuft ohne Token) und
`tests/test_main_window_helpers.py` (Job steht nach Bootstrap in der
Queue, `_on_mod_knowledge_loaded` speichert das Ergebnis inklusive
`None`).

Eine der vier Gegenproben überlebte zunächst — der je-Basis-Test war so
gebaut, dass die Vereinigung dieselbe Antwort gab. Erst die Messung an
echten Daten zeigte das eigentliche Muster (Ausschlüsse mit Gewicht 0
VOR dem erlaubten Tag), und mit ihm in der Fixture riss die Gegenprobe.
Wieder ein Fall der Regel aus FALLSTRICKE: Eine überlebende Gegenprobe
zeigt auf den Test, nicht auf den Code.

#### 4.53.1 Die echte Leiter im Album (`ui/mod_album.py`)

Stufe 2: Was §4.53 an Wissen bereitstellt, wird hier sichtbar. Der
Steckbrief zeigt für jede Basis-Kategorie eine Tier-Tabelle, und die
Range-Spalte bekommt einen Sammel-Zähler.

**Zwei Tabellen, getrennt beschriftet, nie beide für dieselbe
Kategorie.** Kennt das Mod-Wissen eine Leiter, steht dort
`LADDER_HEADING` und die echte Leiter; sonst bleibt es bei den
geschätzten Prozent-Bändern (§4.52.6) unter `BANDS_HEADING`. Ein
Eintrag kann beides zeigen, wenn er auf mehreren Kategorien vorkommt
und nur für manche eine Leiter existiert — die echte kommt zuerst, sie
ist die belastbarere Aussage. Peters Begründung für die Prozente von
2026-08-27 gilt unverändert dort weiter, wo die Leiter fehlt: An seinem
Bestand sind das 19 % der Sichtungen.

**Die ungerollten Tiers stehen mit da, leer.** Peter hatte das Album
ursprünglich angestoßen mit "das fühlt sich irgendwie nicht wie ein
Sammel-Album an"; die leeren Sprossen (`not seen yet`) und die Zeile
`6 of 8 tiers collected` sind die Antwort darauf. Eine Tabelle nur aus
Getroffenem sähe für eine halbe Sammlung genauso aus wie für eine
volle. Auf Nachfrage hat Peter genau diese Fassung gewählt.

**`beyond the ladder`** fängt die Werte, die in keine Sprosse fallen —
gecraftete, mit Essenz gerollte und beeinflusste Mods rollen aus
eigenen Tabellen, die `build()` nicht mitbaut. Als Spanne, nicht als
Werteliste: Hier stehen zwei verschiedene Sorten nebeneinander (unter
der untersten und über der obersten Sprosse), und eine Liste zeigte je
nach Sortierrichtung nur eine davon. Sie zählen nicht als gesammeltes
Tier.

**T1 ist die LETZTE Sprosse.** PoE zählt von oben; die Leiter selbst
liegt nach Freischalt-Level aufsteigend vor, `tier_number()` dreht das
für die Anzeige um.

**Ein Wert kann in mehrere Sprossen fallen**, weil sich manche Tiers in
ihren Werten überlappen. Er zählt dann für jede: Das Kontenbuch weiß
nicht, von welchem Item er kam, und eine Zuordnung zu erfinden wäre
schlechter als beide zu nennen. An Peters Bestand betrifft das 3,8 %
der Sichtungen. **Das Item-Level hilft dabei NICHT** — nachgemessen:
Zieht man die iLvl-Spanne des Kontenbuchs als Schranke heran, sinkt die
Eindeutigkeit von 85,9 % auf 81,8 %. Der Grund ist strukturell: Das
Kontenbuch hält je Wert nur die Spanne über ALLE Sichtungen, nicht das
Level der einzelnen. Ein Wert, der einmal auf iLvl 20 und einmal auf 85
auftrat, bekäme die 20 als Schranke und verlöre die hohen Tiers.

**Die Kategorien stehen nach Sichtungen sortiert, nicht alphabetisch.**
Feuerresistenz hat in Peters Bestand 24 Kategorien à elf Zeilen;
alphabetisch stünde eine mit zwei Sichtungen über einer mit
zweihundert.

**Der Tier-Zähler in der Range-Spalte** (`6–48 · 8/8`) nimmt die
Kategorie mit den meisten Sichtungen — ein Mod, der überwiegend über
Ringe geht, soll seinen Ring-Stand zeigen. **Er verschwindet nur noch
beim Raritäts-Filter:** Das Kontenbuch dahinter kennt keine Rarität,
Range und Zähler wären dann zwei Zahlen über verschiedene Populationen
in einer Zelle — genau der Fehler, den Peter an der früheren
"Seen"-Spalte bemerkt hat (§matching_count). Die Liga kennt es seit
Aufbau 6 (§4.53.3); beim Liga-Filter folgen beide Zellenhälften
derselben Auswahl, und der Zähler bleibt stehen. (Ursprünglich
verschwand er bei JEDEM Topf-Filter — das war die richtige Regel für
ein Kontenbuch ohne Liga-Achse.)

Das `Knowledge`-Objekt wird dem Dialog beim Öffnen MITGEGEBEN, nicht
dort geholt: Es trifft asynchron ein, und das Album ist ein
Schnappschuss vom Öffnen wie die Sammlung daneben. Fehlt es (erster
Start ohne Netz), fällt alles auf die geschätzten Bänder zurück und der
Zähler bleibt weg — kein Sonderfall im Code, nur ein `None`.

Getestet: `tests/test_mod_album.py` (T1 ist die letzte Sprosse, leere
Sprossen erscheinen, Zähler zählt Sprossen statt Sichtungen, echte
Leiter verdrängt die Schätzung, beide Tabellen nebeneinander möglich,
Kategorie-Reihenfolge, `beyond the ladder`, Zähler nur ohne
Raritäts-Filter (§4.53.3), Zähler folgt der größten Kategorie,
Monospace-Trennung an der ersten Überschrift). Sieben Gegenproben gefahren; zwei überlebten zunächst,
beide Male weil der Test den Fall zu harmlos nachbaute — die
Kategorie-Sortierung war gar nicht geprüft, weil beide Kategorien in
verschiedenen Tabellen-Blöcken lagen.

#### 4.53.2 Die Design-Runde: das Album wird ein Album (`ui/mod_album.py`)

Peter am 2026-08-28, mit Screenshot des fertigen Stufe-2-Albums: "Das
sieht alles noch sehr öde aus [...] evtl Symbole und verschiedene
Farben, gezeichnete Tabellen, unterteilte Fenster, Icons". Nach kurzer
Recherche (Pokémon TCG Pocket, Panini-Alben, Completeness-Meter,
Gold/Silber/Bronze-Konventionen) vier Bausteine vorgeschlagen, Peter
hat alle vier gewählt:

**A — Themen-Streifen und Symbol** (`MOD_THEMES`, `mod_theme()`): Aus
der Identität wird per Regex-Tabelle ein Thema abgeleitet (Feuer,
Kälte, Blitz, Chaos, Life, Mana, ES, Rüstung, Ausweichen, Angriff,
Zauber, Minion, Tempo, Attribute) — die Karte bekommt ein 4-px-Band an
der linken Innenkante und das Symbol vor dem Namen. Die Farben folgen
der Sprache des Spiels, sind aber gerechnet: jedes Paar CIEDE2000
≥ 12,4, jede Fläche ≥ 30 gegen den Kartengrund. Die REIHENFOLGE der
Tabelle ist Priorität (Minion zuerst, sonst gewänne bei "Minions deal
#% increased Fire Damage" das Feuer); ein Mod ohne Treffer bleibt grau
— das Thema ist ein Zusatzsignal, keine Taxonomie. `lru_cache`, weil
der Delegate bei jedem Neuzeichnen fragt.

**B — Slot-Leiste und Gold für volle Sets** (`collected_mask`,
`tier_slots`, `card_border`, `TIER_SLOTS_ROLE`): Ein Kästchen je Tier,
von links (unterstes) nach rechts (T1), gefüllt = gesammelt — das
Panini-Prinzip, die Lücke ist in der Übersicht sichtbar. Eine komplette
Leiter bekommt einen satten Goldrahmen plus ✓ in der Fußzeile.
**Der Einzelstück-Rahmen wechselte deshalb von Gold auf Silber:** Zwei
Goldrahmen mit verschiedener Bedeutung (dE nur 14,7) wären nicht
auseinanderzuhalten gewesen; seit dieser Runde heißt Gold ausschließlich
"Set komplett" (Silber gegen Gold: dE 34,3). Die Rangordnung der Ränder
steht in `card_border()`: Auswahl > Gold > Silber > Grau — Auswahl
zuerst, sonst verlöre man die Markierung beim Anklicken einer
ausgezeichneten Karte.

**C — Der Steckbrief zeichnet die Leiter** (`_html_ladder_section`,
`ladder_rows`): Die echten Leitern sind jetzt `<table>`-Blöcke im
`QTextEdit` — Zellen richten die Spalten aus, die Monospace-Schrift
braucht dort niemand mehr. T1/T2/T3 tragen Gold/Silber/Bronze, ab T4
bleibt die Nummer grau (drei Metalle versteht jeder sofort, zehn
Farbstufen niemand); Sichtungen als logarithmischer Mini-Balken (2×
neben 216× — linear wäre einer unsichtbar); ungerollte Tiers gedämpft
kursiv; Zebra-Zeilen. Die Tabelle hat bewusst KEIN `width="100%"` —
sonst verteilt Qt die Spalten gleichmäßig übers Feld und zwischen
ihnen klaffen fingerbreite Lücken. Die geschätzten Prozent-Bänder
bleiben eine `<pre>`-Texttabelle: ausdrücklich schlichter, der optische
Rangunterschied IST die Botschaft (belegt gegen geraten). Beide
Renderer (Text für `ladder_table`, HTML) speisen sich aus DENSELBEN
Strukturdaten (`ladder_rows`, `_beyond_the_ladder`,
`_ladder_sections`) — zwei Darstellungen, eine Zeilenlogik.

**D — Die Sammel-Kopfzeile** (`album_stats`): über den Karten der
Stand der Sammlung — Bestand, komplette Sets, Tier-Fortschritt als
Balken. Der Balken zählt SPROSSEN, nicht Mods; ohne geladenes
Mod-Wissen bleibt nur der Bestand stehen, ein Balken ohne
Grundgesamtheit wäre erfunden. An Peters Bestand beim Bau: "6,125 mods
· 216 complete sets ✓ · tiers 611/881 ▰▰▰▰▰▰▰▱▱▱ 69%".

Beim Screenshot-Abgleich fiel nebenbei `frameType 10` als rohe Zahl in
der Topf-Liste auf — am echten Cache nachgeschlagen sind das Valdo
Maps und Foil-Uniques aus Valdos Puzzle-Box. `FRAME_TYPE_NAMES[10] =
"Foil"`, und die Unique-Filtergruppe nimmt 10 mit auf.

Getestet: `tests/test_mod_album.py` (Themen-Präzedenz, Masken-
Reihenfolge, Rang der Ränder, Slot-Rolle im Modell, gezeichnete Tabelle
mit Gold-T1 und sichtbarer Lücke, Bänder bleiben `<pre>`, Kopfzeilen-
Statistik, Foil-Label). Sechs Gegenproben, alle rissen den passenden
Test; Kontrolllauf grün. Smoke über alle 6125 echten Steckbriefe ohne
Fehler, Optik nativ per `grab()` geprüft (nicht offscreen — dort wäre
die Palette hell, §FALLSTRICKE #55/#71/#76).

#### 4.53.3 Die Liga-Achse des Kontenbuchs (`services/mod_collection.py`, Aufbau 6)

Peters erster Blick auf das fertige Design, mit Liga-Filter
"SSF R Allflame" im Screenshot: "Können wir das auf die ausgewählte
Liga beschränken? Im Screenshot scheinen alle Ligen berücksichtigt zu
sein." Er hatte recht — Slot-Leisten, Häkchen, Steckbrief-Leitern und
Sammel-Kopfzeile rechneten über das GESAMTE Kontenbuch, während der
Filter daneben etwas anderes behauptete. Das Kontenbuch kannte die
Liga schlicht nicht.

**Die Liga steht jetzt als äußerste Ebene davor:**
`tier_ledger[liga_topf][kategorie][wert] = [n, il_min, il_max]`, mit
denselben Ligen-Töpfen wie `spans` (§4.52.1, `league_bucket`:
temporäre Ligen eigene Töpfe, die dauerhaften teilen sich den
Altbestand `""`). Die Begründung von Aufbau 5, die Liga spiele für die
Tier-SCHWELLEN keine Rolle, stimmt weiter — aber die SAMMLUNG hängt an
ihr: "Welche Tiers habe ich in dieser Liga gerollt" ist genau die
Frage, die ein Liga-Filter stellt.

**Der Zugriff läuft über `ledgers(league)` und
`tier_front(category, league)`, nie direkt ins Feld.** `None` heißt
"alle Ligen": Die Töpfe werden zusammengelegt (Sichtungen addiert,
iLvl-Spannen vereinigt) und ergeben exakt den Stand von vor der
Trennung — ohne Filter ändert sich also nichts. Die Antwort ist immer
eine Kopie; ein Renderer kann das Buch nicht still beschädigen.

**Migration wie bei den Sprüngen davor:** Ein `ledger`-Block aus
Aufbau 5 (Kategorie direkt außen) wird beim Laden verworfen — ein
erfundener Liga-Topf wäre eine Behauptung. Der Cache kennt die Liga
jedes Items, `has_tier_evidence()` meldet danach `False`, und der
vorhandene `backfill_tiers`-Weg (§_restore_mod_collection, Seed-Modus
"tiers") baut das Buch beim nächsten Start liga-getrennt neu. Die
beiden Formate sind strukturell unterscheidbar (zweite Ebene dict
gegen Liste), eine Versionsprüfung beim Laden braucht es nicht.

**Im Album fließt `league` durch alle Sammel-Anzeigen:** `tier_slots`/
`tier_progress` (Slot-Leiste, Gold-Rahmen — `TIER_SLOTS_ROLE` nutzt
die `_range_league` des Modells, `set_range_filter` zeichnet deshalb
ALLE Spalten neu), `album_stats` (Kopfzeile, bei
`_on_pot_filter_changed` neu gesetzt), `record_detail_html`/
`format_bands` (Steckbrief-Leitern und -Bänder). Der Tier-Zähler der
Range-Spalte bleibt beim Liga-Filter stehen und weicht nur noch der
Rarität (§4.53.1).

**Auch die Spannen-Liste im Steckbrief-Kopf folgt den Filtern** — und
zwar beiden, Liga und Rarität, nach derselben Regel wie die
Range-Spalte (`matching_spans`). Der erste Wurf ließ sie absichtlich
vollständig ("sie IST die Aufschlüsselung nach Liga"); Peter sah im
Screenshot fünf Zeilen Altbestand über der einen Zeile seiner Liga:
"Wenn ich eine Sammlung anfange, dann meistens beim Start einer neuen
Liga und da benötige ich keine Infos mehr zur alten Liga, die
irritieren hier nur." Die Sichtungs-Zeile darüber nennt dann den
Ausschnitt UND die Gesamtzahl (`seen 212× in SSF R Allflame · 1746×
in total`, `seen_line`), damit sichtbar bleibt, dass man einen
Ausschnitt sieht; "All leagues" ist einen Klick entfernt.

**Eine Falle aus dem Umbau:** `format_record_detail` iterierte seine
Spannen schon immer mit `for league in record.leagues:` — der neue,
gleichnamige Parameter wurde von der Schleife überschattet, und der
Tier-Teil zeigte still die LETZTE Liga der Spannen-Liste statt der
gewählten. Aufgefallen am eigenen neuen Test, der plötzlich "1 of 3"
statt "3 of 3" sah; die Schleifenvariable heißt jetzt `liga`.

Gemessen an Peters Bestand nach dem Neuaufbau: Altbestand 52.297
Sichtungen, "Allflame" 598, "SSF R Allflame" 58, "SSF R Mirage" 10.
Die Kopfzeile für "SSF R Allflame" fiel von "217 complete sets · 69 %"
(alle Ligen) auf ehrliche "1 complete set · tiers 28/208 · 13 %" —
genau die Lücken, die ein Sammelalbum zeigen soll.

Getestet: `tests/test_mod_collection.py` (Liga-Trennung, Merge,
Kopie-Semantik, Front je Liga, Backfill sortiert in Töpfe, v5-Block
wird verworfen, Roundtrip) und `tests/test_mod_album.py` (Kopfzeile,
Slot-Maske über den Range-Filter, Steckbrief, Dialog zieht Kopfzeile
und offenen Steckbrief nach, Zähler-Regel). Neun Gegenproben — darunter
die wieder eingebaute Schatten-Variable und ein v5-Block, der als
Altbestand "gerettet" wird —, alle rissen; Kontrolllauf grün; Smoke:
6125 Steckbriefe × 4 Ligasichten ohne Fehler, nichts geschrieben.

**Vorwahl beim Öffnen** (`ModAlbumDialog(..., league=)`, `_preselect`,
2026-08-29): Das Hauptfenster gibt seine `_current_league` mit, das
Album beginnt in deren Topf (`league_bucket` — "Standard" landet im
Altbestand) und auf `DEFAULT_RARITY_GROUP` = "Normal / Magic / Rare".
Peter: "als Standard die aktuell im Viewer ausgewählte Liga nehmen
sowie auf normal/magic/rare stellen." Eine Liga ohne einzige Sichtung
steht nicht in der Box, dann bleibt es bei "All leagues". Die Vorwahl
läuft ERST am Ende von `__init__`, weil die Combos
`_on_pot_filter_changed` auslösen und das Kopfzeile und Detailfeld
anfasst. Beim Einbau prompt FALLSTRICKE #80 zum zweiten Mal erlebt: die
Schleife `for league in seen_leagues` überschattete den Parameter, jedes
Album öffnete in der alphabetisch letzten Liga.

#### 4.53.4 Stufe 3: Leiter-Balken und Tier-Etikett im Item-Detail (`ui/mod_bar.py`)

Die Mod-Datenbank kommt dorthin, wo Peter beim Spielen hinschaut: ins
Detail-Panel des markierten Items und in die Paperdoll. Zwei Dinge
ändern sich an jeder Mod-Zeile, deren Leiter bekannt ist:

**Der Balken misst gegen die echte Spanne** (`ladder_rating`): 0 ist
die unterste Sprosse unten, 1 die oberste oben — voll heißt "der beste
Roll, den das Spiel kennt", nicht mehr "der beste, den diese Sammlung
kennt". Hat jede Sprosse nur einen Wert (+2/+3/+4 zu Gem-Leveln, 32 Mods),
zählen die Stufen: +2 ist ein Drittel, nicht 0 %. Wo keine Leiter bekannt
ist oder der Wert neben ihr liegt
(gecraftet, Essenz, beeinflusst — 9 % der tier-fähigen Sichtungen),
bleibt der Sichtungs-Vergleich aus §4.52.2 unverändert stehen, samt
seiner zwei Farbtöne. Der Erstfund behält sein ✦ — ein Fund ist ein
Fund, auch wenn man ihn einordnen könnte.

**Hinter der Zeile steht das Tier** (`tail_for`, `ladder_tiers`,
`tier_label_html`): `T3` in denselben Metallen wie im Album (Gold,
Silber, Bronze, ab T4 grau; die Farbtabelle `TIER_COLORS` liegt seit
dieser Stufe in `mod_bar` und wird vom Album importiert — eine Liste an
zwei Orten läuft auseinander, §4.52). Per `AskUserQuestion` hat Peter
"hinter der Mod-Zeile" gewählt, gegen "in der Balkenspalte" und "nur
der Balken". Das Etikett IST zugleich der Hinweis, welcher Maßstab gilt:
eine Zeile ohne Etikett hat keine Leiter, ihr Balken ist der alte.

**Die eine Ausnahme von der Regel "nichts hinter die Zeile".** `_item_
blocks` warnt seit §4.52.2, dass angehängter Text die längsten Zeilen
umbrechen lässt und das Höhenbudget des Panels Zeilen zählt, nicht
Umbrüche. Vorher gemessen (Scratchpad `stufe3_messung.py`, 52.965
tier-fähige Ein-Zahl-Zeilen im Cache): 80,4 % haben eine Leiter; von
denen sind nur 0,4 % länger als 66 Zeichen. Zwei bis fünf Zeichen
Etikett treffen also praktisch keine Zeile, die nicht ohnehin schon
umbräche. Deshalb `Line.tail` als eigenes Feld (fertiges HTML, nicht
escaped — dieselbe Trennung wie `mark`), und `_blocks_to_html` hängt es
hinter den escapten Text.

**Das Item-Level siebt Mehrdeutigkeiten — aber es richtet wenig aus.**
2 % der Sichtungen fallen in zwei überlappende Sprossen; für ein
EINZELNES Item kennen wir das Level exakt (anders als im Kontenbuch,
§4.53.1), also fliegen Sprossen heraus, die das Item noch nicht rollen
kann. Gemessen löst das nur 55 von 844 Fällen — die Überlappungen
liegen meist zwischen Tiers, die beide längst freigeschaltet sind. Der
Rest steht ehrlich als `T2/T3` da, in der Farbe des besseren. Wird das
Sieb leer (Level unter jeder passenden Sprosse, eine Daten-Eigenheit),
gilt die ungesiebte Liste: Das Item ist echt, die Leiter hat die Lücke.

**Dieselben Bedingungen wie beim Kontenbuch** (`_ladder_lookup`, eine
Closure je Item für Balken UND Etikett): nur Explicit/Implicit, nur
`tierable` (unkorrumpierte Magic/Rare mit Item-Level), nur Zeilen mit
genau einer Zahl. Ein Unique bekommt kein `T1`, ein Corrupted keins —
dort wäre die Nummer eine Behauptung.

`tier_number()` ist dafür vom Album in `services/mod_knowledge.py`
gewandert — beide Anzeigen zählen von oben, und die Zählung gehört zur
Leiter, nicht zum Fenster.

Getestet: `tests/test_mod_bar.py` (Rating über die ganze Leiter, T von
oben, Sieb per Item-Level und sein Nicht-Leerwerden, Metallfarbe des
besten Tiers, Etikett nur für Affixe mit einer Zahl, keins für
Unique/Corrupted/ohne Level, Leiter schlägt Sammlung, Fallback neben
der Leiter, ✦ bleibt), `tests/test_item_detail.py` (Etikett hinter dem
escapten Text, selbst nicht escaped), `tests/test_main_window_helpers.py`
(Fenster reicht das Wissen an Balken und Etikett). Zehn Gegenproben,
alle rissen; Optik nativ per `grab()` geprüft.

#### 4.53.5 Stufe 4: Geisterkarten — das Album zeigt, was fehlt (`ui/mod_album.py`)

Die letzte Stufe des Plans vom 2026-08-27/28 und der Kern der Frage,
die alles ausgelöst hat ("das fühlt sich nicht wie ein Sammel-Album
an"): Ein Album hat leere Felder. Bisher zeigte das Fenster nur, was
Peter je gesehen hat; jetzt steht auch da, was er noch NICHT gesehen
hat — Mods, die das Spiel rollen kann (irgendeine Leiter in §4.53
bekannt) und die in der Auswahl nie auftauchten.

**Zwei Sorten Geist, eine Darstellung.** `ghost_records()` baut beim
Öffnen Hüllen (`ModRecord` mit `count == 0`, nie persistiert) für jede
Identität aus `Knowledge.identities()`, die die Sammlung nicht als
Explicit kennt — über Peters ganzen Bestand sind das nur 9 (Fischerei-
Mods). Die zweite, wichtigere Sorte entsteht durch den Filter: Ein
Mod, der aus Standard bekannt ist, in "SSF R Allflame" aber nie
gerollt wurde, hat dort keine Spanne — vorher versteckte ihn der Proxy,
jetzt bleibt er als Geist stehen (`is_ghost`: keine Sichtung in der
Auswahl UND Leiter bekannt). Gemessen: "73 of 313 mods collected" in
Peters frischer Liga, 47 von 903 Sprossen. Das ist die Zahl, die ein
Sammelalbum ausmacht.

**Die Karte:** gestrichelter Rand (Auswahl gewinnt weiterhin),
gedämpfter Name, `not collected yet` statt der Range, die LÄNGSTE
bekannte Leiter als leere Slot-Reihe (`tier_slots` ohne Konto; bei
gleicher Länge der alphabetisch erste Name, damit nichts flackert),
`0×` in der Fußzeile. Der Delegate entscheidet an `gesehen == 0` — der
Sichtungszahl der Auswahl, die er ohnehin malt.

**Der Steckbrief eines Geists** listet jede Leiter, die der Mod rollen
könnte (`_ladder_sections` ohne Konto: alle `Knowledge.categories`
mit leerem Konto — Kopf "not rolled yet", alle Sprossen `not seen
yet`). Ein GESEHENER Mod bekommt darunter eine Zeile `Not rolled yet
on: Amulet, Belt` (`unseen_categories`) — die Lücke je Basis, ohne
für Feuerresistenz 24 leere Leitern auszurollen.

**Kopfzeile und Balken zählen die Geister mit** (`album_stats`): "73
of 313 mods collected", und die leeren Leitern gehen als 0-von-n in
den Sprossen-Balken ein — deshalb fiel Peters Gesamt-Prozentsatz von
69 % auf 52 %: Vorher war die Grundgesamtheit nur das schon
Gesehene. Ehrlicher, und genau die Zahl, die beim Spielen wächst.

**Geister nur, wo sie Sinn haben.** Der Proxy lässt sie durch, solange
die Raritäts-Auswahl gerollte Items meint ("All rarities" oder
"Normal / Magic / Rare"); unter "Unique" wäre jeder Mod ohne
Unique-Sichtung ein Geist, und das ist keine Lücke. Der Dialog
entscheidet das am Combo-Namen (`_on_pot_filter_changed`) und gibt es
an Proxy und Kopfzeile weiter. Ohne geladenes Mod-Wissen gibt es keine
Geister — eine Lücke, die niemand belegen kann, ist keine.

Nebenwirkung, bewusst: `tier_slots` liefert für einen Mod ohne Konto
in der Liga jetzt die leere Maske statt `None`, also zeigt auch die
Range-Spalte `– · 0/8`. Der Test dazu (§4.53.3, "Liga ohne Belege")
wurde entsprechend umgeschrieben: Die Lücke ist sichtbar, nicht
abwesend.

Getestet: `tests/test_mod_album.py` (Geister = Wissen minus Sammlung,
`is_ghost` je Auswahl, längste Leiter leer, Steckbrief eines Geists,
`Not rolled yet on`, Kopfzeile "1 of 2", Proxy zeigt/versteckt nach
Rarität, Standard-Mod wird in der Liga zum Geist) und
`tests/test_mod_knowledge.py` (`identities`/`categories`). Zehn
Gegenproben, alle rissen. Smoke: 6135 Steckbriefe × 2 Sichten ohne
Fehler, Album nativ gegriffen.

#### 4.53.6 Der Schnappschuss bekommt einen Knopf (`ui/mod_album.py`)

Peter, 2026-08-29: "Wird die Mod Collection aktualisiert, während das
Mod Collection Fenster offen ist?" Antwort: die SAMMLUNG ja (jeder
Abruf trägt ein, §4.52.7), das FENSTER nicht — es ist bewusst ein
Schnappschuss vom Öffnen, wie die Paperdoll. Zur Wahl standen ein
Neu-Laden-Knopf und eine Live-Ansicht; Peter hat den Knopf gewählt.
Der Grund gegen live: Beim Sortieren nach "Most seen" oder mit Geistern,
die zu echten Karten werden, springen die Karten unter dem Mauszeiger
weg — und der Charakter-Refresh feuert alle ~56 s.

**`_reload()` behält, was der Nutzer eingestellt hat**: Suchtext,
Art-/Liga-/Raritätsfilter, Sortierung und die markierte Karte. Die
Auswahl wird über (Art, Identität) wiedergefunden (`_selected_key`,
`ModAlbumModel.row_of`), nicht über die Zeilennummer — nach dem
Neuladen steht dort eine andere Karte. Danach läuft dieselbe Kette wie
beim Umschalten eines Filters (`_on_pot_filter_changed`), die Kopfzeile,
Zähler, Range-Spalte und Steckbrief in einem Zug setzt.

**Warum ein Modell-Reset und kein neues Modell:** `ModAlbumModel.set_
records()` tauscht die Liste zwischen `beginResetModel`/`endResetModel`.
Ein neu gesetztes Modell hätte die Ansichten neu verdrahten müssen —
Tabelle und Karten teilen sich EIN Auswahlmodell (§4.52.5), und
`setModel` erzeugt ein neues. Der Reset lässt Proxy, Ansichten und
Auswahlmodell unangetastet. (Die Gegenprobe dazu überlebte zuerst: Der
Test prüfte nur `_model.rowCount()`, und das liest die Liste direkt —
er hätte einen stillen Austausch ohne Signal nicht bemerkt. Jetzt prüft
er die Proxy-Zeilen, also die Seite, die die Ansicht wirklich sieht.
Dieselbe Lehre wie in §4.53.1: Eine überlebende Gegenprobe zeigt auf
den Test.)

**Spät eintreffendes Mod-Wissen** nimmt denselben Weg: Der
RePoE-Download braucht beim Start ein paar Sekunden, und ein vorher
geöffnetes Album wäre bis zum Schließen ohne Leitern, Slots und
Geister. `_on_mod_knowledge_loaded` reicht es an ein sichtbares Album
weiter (`update_knowledge` → `_reload`), Proxy inklusive (er braucht es
für `is_ghost`).

Nebenbei vereinheitlicht: Die Kopfzeile zeigt "X of Y mods collected"
jetzt auch dann, wenn nichts fehlt ("313 of 313") — ein Zähler, der
beim letzten Fund die Form wechselt, nimmt die Belohnung weg. Ohne
Mod-Wissen bleibt es beim blanken Bestand, da gibt es kein Y.

Getestet: `tests/test_mod_album.py` (Neuladen holt Zuwachs und meldet
ihn der Ansicht, Suche/Filter/Auswahl überleben, Geist wird zur echten
Karte samt Kopfzeile, spätes Wissen füllt das offene Album) und
`tests/test_main_window_helpers.py` (Fenster reicht das Wissen durch).
Sieben Gegenproben, alle rissen.

**Nachträge vom 2026-08-29 (Peter: "maximieren", "Sortierung über
completeness"):** Ein `QDialog` bekommt unter Windows keinen
Maximieren-Knopf, bis man `WindowMaximizeButtonHint` setzt — 6000
Karten wollen Platz. Zwei Sortier-Linsen dazu: "Most complete first"
(`COMPLETENESS_ROLE`, Anteil gesammelter Sprossen) und "Most missing
first" (`MISSING_ROLE`, Zahl der fehlenden — die Karten, an denen sich
Arbeit lohnt). Beide Rollen liefern `-1` ohne Leiter, beide Linsen
sortieren absteigend: So landen Karten ohne Leiter in beiden am Ende,
statt sich zwischen die Lücken zu mischen. Zwei Rollen statt einer
mit zwei Richtungen, genau deshalb — eine einzige Zahl kann "unbekannt"
nicht in beiden Richtungen ans Ende legen. Beide folgen dem Liga-Filter
wie die Slots. Vier Gegenproben, alle rissen.

### 4.54 Rückblick auf die Maps vor dem Programmstart (`_estimated_points`)

Peter, 2026-09-22, mit einem Bild seines Leveling-Felds: "Auch wenn das
Tool noch nicht geladen wurde können wir aus den Zeitpunkten der
client.txt die Verweildauer in den Maps seit dem letzten Tool-Start
holen und die geschätzten XP/h darauf aufteilen. Das ist auf alle Fälle
besser als ein alleinstehender Peak."

Sein Bild an jenem Abend, aus beiden Protokollen rekonstruiert:

| Zeit | laut Client.txt | im Graphen |
|---|---|---|
| 22:21:23–22:29:17 | Cage, 474 s | nichts (Tool lief noch nicht) |
| 22:29:19 | PoE-VIEW2 startet, liest 744.393.041 XP | Startwert |
| 22:29:53–22:31:03 | Cage, 70 s | ein Balken, 11,3 Mio./h |

Die dicke Runde fiel unter den Tisch, die 70-Sekunden-Stippvisite in die
schon leergeräumte Instanz stand allein im Drei-Stunden-Fenster.

**Was den Rückblick möglich macht**, ist der Anker in der Verlaufsdatei
(§4.44): der zuletzt gesehene Erfahrungsstand mit seinem Zeitpunkt. Die
Differenz zum ersten Stand der neuen Sitzung ist der Zuwachs der
Programmpause; die Client.txt sagt sekundengenau, in welchen Maps er
verdient wurde (`zone_watcher.zone_stays`). Verteilt wird proportional
zur Dauer — alle Maps der Pause bekommen dieselbe Rate.

**Was sicher ist und was geschätzt:** Die Verweildauern sind exakt, der
Zuwachs ist die Differenz zweier tatsächlich beobachteter Stände.
Geschätzt ist allein die Aufteilung. Deshalb werden die Balken blasser
gezeichnet (§4.40) — sie behaupten nicht, gemessen zu sein.

**Vier Grenzen, bewusst eng:**

- **Nur mit lückenlosem Anker.** Peters Wahl zwischen "nur wenn
  lückenlos" und "immer schätzen": Ist der gespeicherte Stand älter als
  das Graph-Fenster, wird nicht geschätzt. Sonst verteilte man einen
  Zuwachs von vorgestern auf die Maps der letzten drei Stunden.
- **Nur abgeschlossene Kampfzonen vor dem Programmstart.** Die Map, die
  beim Start gerade läuft, hat ihre Erfahrung noch gar nicht
  veröffentlicht; ihre Zeit dürfte den Zuwachs nicht verdünnen. Aus
  demselben Grund zählen Hideout und Stadt nicht mit (§4.34).
- **Nur ein Zuwachs.** Ein Rückgang (Tod in der Pause) ließe sich nicht
  sinnvoll verteilen — jede Map bekäme einen Anteil an etwas, das an
  einer Stelle passiert ist.
- **Nur mit eingeschalteter Zonen-Beobachtung**, denn ohne sie gibt es
  keine Client.txt zu lesen.

Der Anschluss an die laufende Messung bleibt dabei sauber: Die
Schätzung endet beim Programmstart, der erste gemessene Abschnitt
beginnt dort. Die Aufenthalte werden am Fensterrand zugeschnitten, damit
kein Stück Spielzeit zweimal gezählt wird — derselbe Gedanke wie beim
Nenner im laufenden Betrieb.

---

### 4.55 Eine Mods-Spalte, die alle Mod-Listen zeigt (`models.mod_blocks`)

Peter, 2026-09-23: "Mir ist gerade aufgefallen, dass in der Item-Liste
die Implicits der Items fehlen."

Die Spalte baute sich seit jeher aus `" · ".join(item.explicit_mods)`,
der Tooltip aus `"\n".join(item.explicit_mods)`. Gemessen an Peters
Bestand (59.499 Items) hieß das:

| Mod-Liste | Items damit | war sichtbar |
|---|---|---|
| explicitMods | 45.518 | ja |
| implicitMods | 14.004 | nein |
| enchantMods | 2.278 | nein |
| utilityMods | 2.131 | nein |

Nach dem Umbau zeigen 17.647 Zellen mehr als vorher, und 3.298 vorher
LEERE Zellen haben überhaupt erst einen Inhalt — die Flaschen vor allem,
deren Wirkung komplett in `utilityMods` steht.

**Warum das lange nicht auffiel:** Die SUCHE kannte die Implicits
bereits (`_build_haystack`, Test `test_filter_matches_implicit_mods` mit
dem Kommentar "Implicits fehlten bisher im Suchindex"). Derselbe Fehler
war dort also schon einmal behoben worden, ohne dass die Anzeige
nachzog. Wer nach "Fire and Lightning" suchte, bekam den richtigen Ring
und sah in der Zeile nicht, warum er passt.

**Die Reihenfolge steht jetzt an einer Stelle.** `models.mod_blocks()`
liefert drei Blöcke aus `(Feld, Zeile)`-Paaren: Verzauberung — implizit
— explizit samt allen übrigen Zusatzlisten. Genau diese Aufteilung
stand bis hierher dreimal getrennt im Code (Detail-Panel §4.52.8,
Textexport §4.38, Charakterbogen), und die Item-Tabelle war die vierte
Stelle, die dieselbe Frage stellte — die einzige, die sie falsch
beantwortete. Das Detail-Panel ist auf die neue Funktion umgestellt, die
beiden Text-Erzeuger behalten ihre eigene Abschnittsbildung: PoBs Format
verlangt `--------`-Trenner an genau definierten Stellen, der
Charakterbogen will bewusst gar keine Blöcke.

Das Feld muss in den Paaren mitreisen, weil das Detail-Panel seine
Mod-Balken (§4.52.2) und Tier-Etiketten daran hängt: Dieselbe Zeile
bedeutet als Flaschen-Mod etwas anderes als als Affix. Leere Blöcke
bleiben in der Rückgabe stehen; wer sie anzeigt, filtert selbst.

**Die Blockgrenze muss im Text stehen** (`" | "` zwischen den Blöcken,
`" · "` innerhalb). Die Spalte ist eine Zeile hoch und 320 px breit —
ohne Trenner läse sich ein impliziter Widerstand wie ein weiterer Affix.
Der Tooltip trennt dieselben Blöcke durch eine Leerzeile und liefert
`None`, wenn das Item gar keinen Mod trägt; ein leerer gelber Kasten
unter dem Mauszeiger wäre schlechter als keiner.

**Nebenwirkung, gewollt:** Weil der Implicit vorn steht, ist er auch der
Teil, der bei 320 px Spaltenbreite übrig bleibt, wenn Qt den Rest
abschneidet. Genau die Zeile, wegen der man einen Ring trägt.

Der Suchindex hat die Zusatzlisten bei der Gelegenheit mitbekommen: Was
die Spalte zeigt, muss die Suche finden — bisher fand sie explizite und
implizite Mods, aber keine Verzauberung und keinen Flaschen-Mod.

---

### 4.56 Der Monsterlevel der Zone (`zone_watcher`, `services/experience.py`, `ui/zone_table.py`)

Peter, 2026-09-26: "Können wir irgendwie den Monster-Level der aktuellen
Zone rausfinden?"

**Die Antwort stand seit v0.15.0 im Code, eine Klammer zu weit weg.** Die
Zeile, aus der die Gebiets-Kennung kommt, lautet vollständig:

```
Generating level 68 area "MapWorldsChateau" with seed 1234
```

`_AREA_LINE` fing sie als `r'Generating level \d+ area "([^"]+)"'` ab —
die Zahl wurde gelesen und weggeworfen. Jetzt ist sie eine Gruppe.

**Gegen die volle Client.txt geprüft** (5.001 Generierungen vom 12.04.
bis 26.09., 381 Gebiete):

- **5.000 von 5.000 Zonen-Eintritten** haben so eine Zeile unmittelbar
  davor. Keine Lücke.
- Die Zahl hängt an der **Instanz**, nicht am Gebiet: `MapWorldsAtoll`
  steht je nach eingelegter Karte auf 70 oder 77, `Delve_Main` auf 34
  verschiedenen Werten je nach Tiefe. Eine statische Gebietsliste könnte
  das nicht leisten — der eigentliche Grund, warum die Client.txt hier
  die bessere Quelle ist als eine mitgelieferte Tabelle.

Für gewöhnliche Monster IST der Gebietslevel der Monsterlevel; Bosse
liegen ein bis zwei darüber. Die Anzeige nennt ihn deshalb "Monster
Level", obwohl im Log "area level" steht: Unter diesem Namen fragt
danach, wer auf die Spalte schaut.

#### 4.56.1 Was die Zahl wert ist: die Erfahrungs-Strafe

Der Gebietslevel allein ist Trivia. Interessant wird er mit dem
Charakterlevel daneben — `services/experience.py` rechnet daraus den
Anteil der Erfahrung, der überhaupt noch ankommt, und die Zonen-Anzeige
zeigt ihn an: `Chateau (Lv 68 · 14% XP)`.

**Die Formel ist Community-Wissen und ausdrücklich als solches
gekennzeichnet.** GGG hat sie nie veröffentlicht. Der Versuch, sie an
Peters eigenen Daten zu bestätigen, ist gescheitert — und zwar so, dass
sich daraus etwas ergab:

Die Methode stand bereit (`poe-verhalten.md` §4: Gems bekommen 10 % der
Monster-Erfahrung OHNE Strafe, der Charakter bekommt sie MIT — ihr
Verhältnis ist die Strafe). Über elf Tage, 122 Veröffentlichungen im
Programmlog und eine 29 MB große Gem-Mitschrift blieben am Ende **drei**
brauchbare Vergleichspunkte übrig, und die streuten von 25 % bis 221 %,
wo die Formel für alle drei "keine Strafe" sagte. Die Ursache ist keine
Eigenschaft des Spiels, sondern eine der Mitschrift: **Sie schrieb die
Charakter-Erfahrung nicht mit.** Der Abgleich musste deshalb über die
Zeitstempel zweier getrennter Dateien laufen, und deren Schnappschüsse
liegen nur bei 19 von 122 Veröffentlichungen nah genug beieinander.

Konsequenz: `gem_xp_log` führt seit 2026-09-26 die Spalten
`character_level` und `character_experience` mit. Damit liefert jede
Veröffentlichung einen Vergleichspunkt statt jede sechste, und die Frage
ist nach ein paar Spielabenden beantwortbar. Bis dahin bleibt sie in
`poe-verhalten.md` unter *Unconfirmed* — die Anzeige zeigt eine
Schätzung, und die Doku sagt das.

#### 4.56.2 Die Zonen-Tabelle

Peter, 2026-09-26: "einen Menüpunkt 'Zones', wo eine Tabelle öffnet,
unterteilt nach Story, Map und Special-Maps, wo alle Zonen aufgeführt
werden und deren Monster-Level. [...] Die Zonen sollte man auch als csv
exportieren können."

**Der Katalog wächst mit** (`services/zone_catalog.py`): PoE kürzt die
Client.txt irgendwann; der Katalog liegt daneben in `APP_DATA_DIR` und
behält, was einmal gesehen wurde. Peters Log reichte beim Bau 5,5 Monate
zurück und enthielt 381 Gebiete — die Tabelle ist also vom ersten Öffnen
an voll. Aufgefrischt wird bei jedem Öffnen (0,1 s für 11 MB Log),
gezählt wird nur, was seit dem letzten Lauf dazukam.

**Die vier Gruppen**, ausgezählt an denselben 381 Gebieten:

| Gruppe | Zahl | Beispiele |
|---|---|---|
| Story | 145 | `1_2_5`, `1_SideArea5_3_2` |
| Map | 124 | `MapWorldsChateau`, `MapSideArea4_2` |
| Special | 91 | Labyrinth, `Delve_Main`, Heist, Sanctum, Abyss |
| Rest | 21 | `HideoutSlum`, `2_8_town`, `HeistHub` |

Peter hat drei genannt; die vierte ist die Ruhezonen-Gruppe, und sie
kommt NICHT aus einer eigenen Regel, sondern aus
`zone_watcher.is_rest_area` — derselben Unterscheidung, mit der die
XP-Rate ihren Nenner bildet (§4.34). Sie zweimal zu treffen hieße, sie
zweimal falsch treffen zu können. Deshalb steht Sarn Encampment dort und
nicht bei der Story, obwohl seine Kennung wie eine Story-Kennung
aussieht: Was zählt, ist "hier fallen keine Monster".

**Sortiert wird beim Öffnen nach Gruppe** — und "nach Gruppe" heißt
Story, Map, Special, Rest in dieser Reihenfolge, innerhalb jeder Gruppe
nach Level (`ZoneFilterProxy.lessThan`). Alphabetisch stünde da "Map,
Rest, Special, Story": richtig sortiert und trotzdem verkehrt herum. So
liest sich die Tabelle beim Öffnen wie die bestellte Unterteilung, ohne
Zwischenüberschriften, die der erste Klick auf einen Spaltenkopf
zerreißen würde.

Die Level-Spalte zeigt eine **Spanne**, wo ein Gebiet mehrere Level
hatte (`70–77`); der Tooltip nennt die Einzelwerte und, sofern ein
Charakter bekannt ist, was dort noch zu holen wäre. Seit 2026-12-19 ist es
EIN Tooltip für die ganze Zeile (`_row_tooltip`: Level, XP, Monster, Zeit,
je ein Absatz): Vorher hatten vier Spalten je einen eigenen, und Peter
wusste nicht, dass es sie gibt. Die Erklärungen der Spaltenköpfe bleiben
je Spalte. Das Fenster trägt `WA_AlwaysShowToolTips` (FALLSTRICKE #117).
Der CSV-Export
schreibt die Level dagegen einzeln in eigene Spalten: Eine
Tabellenkalkulation soll damit rechnen können, und `70–77` ist dort
Text.

#### 4.56.3 Jede Season hat ihren eigenen Atlas

Peter, 2026-09-26: "bei den Maps musst du bedenken, dass die Zonen hier
auch von der aktuellen Season abhängen. Die Map-Zuordnung ändert sich
hier mit jeder Season, d.h. wir müssen die Zones-Tabelle um einen
Season-DropDown-Filter erweitern."

**An seinen Daten nachgemessen**, weil die erste Fassung der Tabelle
genau deshalb falsche Spannen zeigte. Peters Client.txt umfasst den
Wechsel zur Allflame-Season am 24.07.2026:

| | Zahl |
|---|---|
| Gebiete auf beiden Seiten des Wechsels | 233 |
| davon mit ANDEREM Level danach | **44** |
| Maps mit mehr als einem Level INNERHALB Allflames | 3 von 94 |
| dasselbe für die Zeit davor | 0 von 79 |

Chateau 76 → 68, Atoll 70 → 77, Gardens 80 → 71. Der Level einer Karte
ist innerhalb einer Season also stabil und springt am Season-Wechsel —
die Spanne "70–77", die die Tabelle vorher zeigte, hat nie existiert.
Übrig bleiben nach der Trennung genau die Gebiete, die von Natur aus
wandern (`Delve_Main` nach Tiefe, `DeepwaterEncounter`, die
Labyrinth-Prüfungen).

**Woher die Season kommt.** Nicht aus der Client.txt — die kennt keine
Liga. `/account/leagues` nennt zu jeder Liga `startAt` und markiert die
laufende Season über `category.current`; maßgeblich ist die KATEGORIE
("Allflame"), nicht die einzelne Liga, denn Allflame, HC Allflame und
SSF R Allflame teilen sich denselben Atlas. Jeder Aufenthalt wird über
seinen Zeitstempel einsortiert (`season_log.season_at`).

**Die Historie lässt sich nur vorwärts bauen.** Beendete Ligen
verschwinden aus der API-Antwort, `endAt` steht bei allen auf `null`.
`season_log` schreibt deshalb bei jedem Liga-Abruf die laufende Season
mit ihrem Startdatum fest; das Ende einer Season ist der Beginn der
nächsten. Alles vor der ältesten bekannten Season heißt `EARLIER` —
bei Peter heute noch 297 seiner 381 Gebiete, weil die API nur Allflame
datieren kann.

**Der naheliegende Umweg führt in die Irre** und wurde verworfen: Die
eigenen Charaktere tragen eine Liga, also könnte man die Vergangenheit
über sie benennen. Gemessen: Von 226 Toden in Peters Log entfallen alle
170 vor dem 24.07. auf Charaktere, die HEUTE in "SSF Ruthless" stehen —
nach dem Season-Ende wandern sie in die permanente Liga. Die
Liga-Angabe sagt, wo ein Charakter jetzt ist, nicht wo er gespielt
wurde. "Mirage" wäre geraten gewesen, und die Tabelle soll nicht
behaupten, was sie nicht belegen kann.

**Nachtrag 2026-09-27: getrennt wird nach LIGA, nicht nach Season**
(Peter: "Wir machen Liga, statt Season"). Der Anlass war ein zweiter
Unterschied, den die Season-Ebene nicht erfasst: "MapSideArea sind keine
eigenen Maps, das sind meistens Vaal-Side-Areas. Diese kommen aber in
SSF Ruthless nicht vor." Die Ligen EINER Season unterscheiden sich also
im Inhalt, nicht nur zwischen Seasons. Liga-Namen tragen die Season
ohnehin in sich ("SSF R Allflame" gegen "SSF R Mirage"), die
Liga-Trennung ist damit die feinere und kostet keine zweite Ebene.
``season_log`` bleibt trotzdem: Es liefert die Grenze, ab der die
Liga-Angabe der Charaktere überhaupt vertrauenswürdig ist (§4.56.4).

**In der Oberfläche** steht die Liga-Box links vor der Gruppen-Box,
vorbelegt mit der laufenden Season: Wer die Tabelle öffnet, meint den
Atlas, den er gerade spielt. Sie listet nur Seasons, die im Katalog
wirklich vorkommen (eine Season ohne eigene Daten wäre ein Eintrag, der
immer auf eine leere Tabelle führt), und ganz unten "All seasons" — dort
zeigt die Level-Spalte wieder die volle Spanne, der Tooltip aber, welche
Season welchen Wert beigesteuert hat. Zonen, die es in der gewählten
Season nicht gab, verschwinden ganz; eine leere Level-Spalte sähe aus
wie ein Fehler.

Der CSV-Export folgt derselben Logik: eine Zeile je Season statt einer
zusammengeworfenen, und die Season steht im vorgeschlagenen Dateinamen —
wer zwei Seasons vergleichen will, exportiert zweimal und hätte sonst
zweimal "zones.csv".

#### 4.56.4 Wer hat wann gespielt (`services/league_log.py`)

Peter, 2026-09-26: "Können wir eigentlich den gespielten Char über die
client.txt herausfinden?"

**Ja, punktuell.** Zwei Zeilenarten nennen ihn: `… is now level 83` und
`… has been slain.` — in Peters Log 256 und 226 Stück, zusammen 482
Zeitmarken über 5,5 Monate. Rechnet man jeden Zonen-Eintritt dem
Charakter der nächstgelegenen Marke zu, deckt das bei einem Fenster von
einer Stunde 84 % ab, bei sechs Stunden 92 %, bei zwölf 94 %. Gewählt
sind sechs: Sie sind enger als ein Schlaf und kosten gegenüber zwölf nur
zwei Punkte.

**Der Beleg, dass die Zuordnung trägt:** Von Peters zehn
Vaal-Side-Areas ließen sich neun zuordnen — alle neun in "Allflame",
keine in "SSF R Allflame". Genau die Unterscheidung, um die er gebeten
hat. Über die ganze Season stehen 1.050 Eintritte in Allflame gegen 951
in SSF R Allflame; zusammengeworfen wäre die halbe Tabelle falsch.

**Ab jetzt genau statt interpoliert:** Bei jeder Erfahrungs-
Veröffentlichung steht fest, welcher Charakter spielt
(`_on_character_snapshot`) — das wird mitgeschrieben, verdichtet auf
eine Marke je Charakter und Viertelstunde. Die Marken aus dem Log füllen
nur die Zeit davor.

**Die Halbwahrheit, die trotzdem nützt:** Nach dem Season-Ende wandern
Charaktere in die permanente Liga; ihr heutiger Name sagt nicht mehr, in
welcher SEASON sie spielten — wohl aber, in welcher SPIELART. Ein
Charakter, der heute in "SSF Ruthless" steht, hat auch damals Ruthless
gespielt, und genau darauf zielte die Frage. Zeiten vor der laufenden
Season bekommen deshalb `" (earlier)"` angehängt statt `UNKNOWN`: Die
Spielart bleibt lesbar, die alten Zahlen bleiben von den heutigen
getrennt. An Peters Daten hebt das die Zuordnung von 40 % auf 91 %
(2.574 Besuche als "SSF Ruthless (earlier)", 434 bleiben unbekannt).

#### 4.56.5 Tier, Tode, Verweildauer — und die Grenze der Messbarkeit

Peter, 2026-09-26: "Bitte nimm auch die Tier der Maps als Spalte auf.
Hier zählt natürlich nur die niedrigmöglichste Tier der Map. Wir könnten
hier auch die Tode in eine Spalte nehmen und auch die durchschnittliche
Dauer der Zone."

- **Tier** = Gebietslevel − 67 (Tier 1 ist Level 68), aus dem
  NIEDRIGSTEN gesehenen Level und nur für Karten und Side Areas.
  Alles außerhalb von Tier 1–17 bleibt leer: Ein Story-Gebiet hat keine
  Tier, und eine ausgerechnete wäre erfunden.
- **Tode** kommen aus derselben Client.txt (`deaths_since`) und werden
  dem Aufenthalt zugeordnet, in den ihr Zeitstempel fällt. Peters
  Spitzenreiter: 14 Tode in der Azurite Mine, 10 in Bramble Valley bei
  24 Besuchen.
- **Verweildauer** summiert `ZoneStay.seconds`, der Schnitt teilt durch
  die Besuche MIT Dauer. Der Grund für die Unterscheidung steht in den
  Daten: Die Client.txt schreibt beim Spielende nichts, der letzte
  Aufenthalt endet erst beim nächsten Start. Über Peters 1.108
  abgeschlossene Map-Aufenthalte liegt der Median bei 2,4 min, das 99.
  Perzentil bei 21,8 min — und das Maximum bei 1.175 min, also 19,6
  Stunden. Aufenthalte über einer Stunde (7 Stück, 0,6 %) zählen
  deshalb als Besuch, aber nicht im Schnitt.

**Die Gruppen sind feiner geworden** (Peter: "Wir machen eine extra
Gruppe 'Side Area', auch 'Delve' und 'Labyrinth' extra"): Story 145,
Map 115, Labyrinth 82, Rest 21, Side Area 9, Special 8, Delve 1. Die
Reihenfolge der Prüfungen in `categorise` ist dabei die Aussage —
Ruhezonen zuerst, dann Labyrinth vor Story (`1_Labyrinth_…` fängt mit
einer Aktnummer an), dann Side Area vor Map (`MapSideArea…` fängt mit
"Map" an).

**Die Lukrativität** ("evtl. sogar die Lukrativität der Zone [...]
anhand des Loots") bekommt zunächst eine Mitschrift statt einer Spalte
— siehe §4.56.6.

#### 4.56.6 Beute je Zone (`services/zone_loot_log.py`)

Peter, 2026-09-27, auf die Rückfrage, woran sich die Lukrativität
überhaupt messen ließe: "Ich denke aus der Sicht eines typischen
PoE-Spielers wird die Lukrativität in Chaos gemessen. Aus meiner Sicht,
SSF Ruthless, wird die Lukrativität in Währung, Blue- und Yellow-Items
gemessen. Natürlich auch in XP/h. Sozusagen Itemdichte und
Monsterdichte. Aber beides hängt von vielem ab. **Einfach mal
beobachten.**"

Genau das ist gebaut: eine CSV, kein Feature. Eine Zeile je
Veröffentlichung, mit der Zone daneben — Zählungen nach Seltenheit
(`currency`/`magic`/`rare` sind Peters drei, die übrigen kosten nichts),
die Währung im Klartext, der Chaos-Wert für die geläufige Sicht und der
Erfahrungs-Zuwachs für die Monsterdichte. Welche Kennzahl daraus wird,
entscheidet die Auswertung in ein paar Wochen.

**Die Zuordnung ist die eigentliche Arbeit.** Peters Ausgangspunkt: "Wir
bekommen ja unmittelbar nach dem Auftauchen aus der Map die
Zonenwechsel-Aktualisierung von GGG, evtl. können wir das auch benutzen.
Aber ist trotzdem nicht zu 100 % sicher." An seinem Programmlog
nachgezählt (287 beobachtete Inventar-Änderungen über vier Logdateien):
66 % aller Änderungen fallen mit einem Zonenwechsel zusammen, 78 %
liegen höchstens eine Minute dahinter.

Die Vermutung stimmt also — mit einem Haken, den erst die Zonennamen
zeigen: **Von den 108 Zuwächsen unmittelbar nach einem Wechsel landeten
95 im Hideout**, sieben in Sarn. Die Beute taucht fast nie in der Zone
auf, die sie geliefert hat.

Daraus folgt die Regel, und es ist dieselbe, mit der die XP-Rate schon
rechnet (§_XpWatch): *Eine Veröffentlichung kurz nach einem Zonenwechsel
berichtet über die Zone, die gerade VERLASSEN wurde; eine spätere über
die aktuelle.* Sie deckt beide Richtungen ohne Sonderfall ab:

| Beobachtet | Zugerechnet |
|---|---|
| Map → Hideout, Zuwachs gleichzeitig | der Map |
| Hideout → Map, Zuwachs gleichzeitig | der Ruhezone → fällt heraus |
| +16 Items 408 s nach Betreten von Phantasmagoria | der laufenden Map |

Der zweite Fall ist der Grund, warum die Regel nichts kostet: Wer aus
dem Hideout in die Map portet und dabei einen Zuwachs veröffentlicht,
hat ihn aus der Truhe geholt. Eine Ruhezone droppt nichts, also
schreibt die Mitschrift nichts.

**Was unsicher bleibt, wird nicht weggerechnet, sondern markiert.** Die
knapp 26 % Zuwächse ohne Zonenwechsel in der Nähe fallen der laufenden
Zone zu, obwohl ein Teil davon Handel oder Truhe sein dürfte; die Spalte
`trigger` hält beide Fälle auseinander. Und der Chaos-Wert ist eine
UNTERGRENZE: In Ruthless kennt poe.ninja die halbe Liga nicht, ein
unbekannter Preis ist kein Wert von 0 (FALLSTRICKE #39). Verlässlich
sind die Zählungen daneben.

**Zwei Signale, eine Veröffentlichung.** `character_items_loaded` kennt
die Items, `character_snapshot_loaded` die Erfahrung, und der Worker
sendet sie unmittelbar nacheinander. Der Zuwachs wird deshalb beim
ersten Signal berechnet und abgelegt (`_pending_loot`), beim zweiten
geschrieben — sonst stünde entweder die Beute ohne XP oder die XP ohne
Beute in der Zeile. Der erste Abruf eines Charakters schreibt gar
nichts: Er vergleicht gegen einen womöglich wochenalten Stand, sein
"Zuwachs" wäre das halbe Inventar (derselbe Grund wie beim Item-Verlauf,
§4.21).

**Zwei Zeitspalten, und nur eine davon ist ein Nenner.** `seconds` ist
die Verweildauer in der Zone, `interval` der Abschnitt, den diese eine
Zeile abdeckt. Peters erste fünf echten Zeilen zeigten sofort, warum
das nötig ist: zwei Veröffentlichungen derselben Map mit 260 s und
324 s — und die 324 enthielten die 260. Wer daraus XP/h rechnet, zählt
dieselbe Zeit zweimal. Der Abschnitt beginnt deshalb beim SPÄTEREN von
Zonenbetreten und voriger Veröffentlichung, genau wie bei der XP-Rate
(`_interval_seconds`, §_XpWatch). Der Zeitpunkt der Veröffentlichung
wird dabei fortgeschrieben, BEVOR die Ruhezonen-Prüfung greift: Eine
übersprungene Hideout-Veröffentlichung darf ihre Zeit nicht der
nächsten Map schenken.

**Sie läuft nur bei uns** — dieselbe Regel wie bei der Gem-Mitschrift
(§gem_xp_log). Peter, als er den fertigen Stand sah: "Die
Beute-Mitschrift wäre ja im Release mit dabei, obwohl das rein für das
Development ist." Aus dem Quellcode heraus läuft sie mit, in der
gepackten .exe bleibt sie still, und sie taucht aus demselben Grund
nicht im Changelog auf.

Der Haken daran ist der Grund für den Schalter
`POEVIEW_ZONE_LOOT_LOG`: Gemessen werden soll an echten Spielabenden,
und die spielt Peter mit der .exe. Ohne ihn gäbe es nie Daten — und
das Zurückhalten des Releases würde die Messung nicht etwa abwarten,
sondern verhindern, weil dann weiter die alte Fassung ohne jede
Mitschrift läuft. Mit ihm ist beides entkoppelt: Der Release kann
gehen, wann er fertig ist, und die Messung läuft davon unabhängig.

Bei fünf Megabyte legt sich die Datei selbst beiseite.

#### 4.56.7 Karten statt Eintritte, Aktualisieren, Filterzeile

Peter, 2026-10-01: "Mir ist gerade aufgefallen, dass ich ziemlich viel
Map-Visits hatte, wird hier jeder Besuch gezählt (auch Händlerbesuche)
oder die gesamte Map?" Jeder Eintritt. Map → Hideout zum Händler → durchs
Portal zurück waren zwei Besuche, ebenso jeder Tod mit Rückkehr.

**Ausgezählt an seiner Client.txt:** 1.130 Karten-Eintritte, aber nur
359 tatsächlich gelaufene Karten — Faktor 3,15. Nur 81 Karten liefen in
einem Rutsch durch, eine wurde 13-mal betreten. Port stand mit 72
"Besuchen" in der Tabelle und war 19-mal gelaufen; der Schnitt
"2,7 Minuten" war die Zeit pro Eintritt, je Karte sind es 10,3.

**Woran dieselbe Karte zu erkennen ist: am Seed, nicht an der
Instanz-ID.** Die Zeile `Generating level N area "…" with seed S` steht
vor jedem Eintritt. Der Seed bleibt über alle Rückkehrten in dieselbe
Karte gleich, im längsten Fall über 140 Minuten. Die Instanz-ID
(`Client-Safe Instance ID`), mit der der XP-Graph seit §4.40 gruppiert,
wechselt dagegen innerhalb derselben Karte — 483 IDs für 360 Karten,
407 Wechsel, davon nur 49 mit einem Tod dazwischen. Für den Graphen
reicht sie (dort geht es um aufeinanderfolgende Abschnitte), zum Zählen
nicht. Hideout und Städte stehen immer auf Seed 1, als einziger Seed,
der über mehr als sechs Stunden wiederkehrt (13 Gebiete); dort bleibt
jeder Eintritt ein Besuch. Das Bergwerk bekommt bei jedem Laden einen
neuen Seed — dort sind Besuche weiterhin Ladeereignisse (§poe-verhalten).

**Umsetzung:** `ZoneStay.seed`; `LevelStats` zählt `visits` je Seed und
`entries` je Eintritt, `timed_visits` je Karte mit messbarer Dauer —
"Avg. time" ist damit die Zeit pro Karte. Das Gedächtnis dafür
(`last_seed`, `last_seed_timed`) wird mitgespeichert, weil der Katalog
die Client.txt in Stücken einarbeitet: Eine Karte, die über zwei Stücke
reicht, zählte sonst doppelt. `VERSION = 5`; ein Katalog älterer Version
wird verworfen und aus der Client.txt neu aufgebaut — die alten Zahlen
zählten Eintritte, ein Umrechnen ist nicht möglich. Was die Client.txt
schon gekürzt hat, geht dabei verloren; Peters reicht bis zum 12.04.
zurück und ist vollständig.

**Dabei aufgefallen: Der laufende Aufenthalt wurde mit 0 Sekunden
gezählt — und nie korrigiert.** `refresh_from_log` arbeitete alle
Aufenthalte nach dem jüngsten bekannten ein, auch den noch offenen. Der
hatte noch keine Dauer und keine Tode; beim nächsten Lauf lag er vor der
Grenze und wurde nie nachgetragen. Wer die Tabelle mitten in einer Map
öffnete, verlor deren Zeit und Tode. Jetzt kommt ein Aufenthalt erst
in den Katalog, wenn er beendet ist (FALLSTRICKE #90).

**Aktualisieren** (Peter: "wir brauchen einen aktualisieren Button in
der Anzeige für die Zonen oder eine automatische aktualisierung"): Es
sind beide geworden. Der Dialog bekommt `reload` (=
`MainWindow._load_zone_records`), daran hängen der Knopf "⟳ Refresh" und
`MainWindow._refresh_open_zone_table`, das bei jedem Zonenwechsel läuft,
solange das Fenster zu sehen ist. Genau dann endet der Aufenthalt davor
und wird zählbar. Kosten gemessen: 180 ms auf dem 11-MB-Log
(Aufenthalte 122, Tode 25, Liga-Marken 30), sie fallen in den
Ladebildschirm. Ein Fehler darin wird geloggt und bricht den Zonenwechsel
nicht ab — daran hängen Ansichts-Refresh und XP-Rechnung.
`ZoneTableDialog.set_records` hält dabei Liga, Gruppe, Suche,
Spaltenfilter, Sortierung, aufgeklappte Gebiete, Auswahl und
Scrollposition fest; sonst risse jeder Zonenwechsel die Tabelle an den
Anfang.

**Filterzeile** (Peter: "wenn man die Filter direkt in eine Zeile
eintragen könnte, evtl eine kleine beschreibbare extra Tabelle oberhalb
mit den Headern und unterhalb die Header ausblenden"): umgesetzt als
`column_filter.FilterHeader`, ein Spaltenkopf mit einer Zeile Felder
unter den Namen. Optisch dasselbe wie die zweite Tabelle, aber Breiten,
seitliches Scrollen und Sortier-Klicks stimmen von selbst, weil die
Felder im Kopf sitzen und ihre Lage aus denselben Abschnittsmaßen
beziehen. Ein Klick in die Feldzeile sortiert nie. Die Lupe im
Spaltennamen entfällt hier — der Filter steht im Feld darunter. Die
Spaltenbreiten werden einmal nach dem Inhalt bemessen und stehen dann
still: Mit `ResizeToContents` passten sie sich jedem Filter an, und das
Feld, in das man tippt, rutschte unter dem Cursor weg (nativ gesehen,
die Spalte "Group" wurde schmaler, sobald "Side Area" herausfiel).

**Fenstergröße nach den Spalten** (Peter, 2026-10-02: "wir könnten die
Größe des Fensters überarbeiten abhängig von der optimierten
Spaltenbreite"): Zone und Kennung sind nicht mehr gestreckt, alle
Spalten werden einmal nach Inhalt bemessen, und `_fit_to_columns` macht
das Fenster so breit wie ihre Summe (nie schmaler als die Kopfzeile mit
Liga, Suche und Knöpfen) und so hoch wie die Zeilen — höchstens 90 % der
Breite und 70 % der Höhe des Bildschirms. Höhe knapper, weil 381 Zonen
sonst jeden Bildschirm füllten. Wird das Fenster größer gezogen, nimmt
die letzte Spalte den Rest. An Peters echtem Katalog nativ gemessen:
1128 Pixel breit statt vorher rund 1300 mit einer halb leeren
Zone-Spalte.

**Zwei Altfehler, die die neuen Tests fanden:** Der Liga-Wechsel rief
`horizontalHeader()` — das gibt es nur an einer QTableView, nicht an
einem QTreeView (FALLSTRICKE #91). Und der Zähler rechnete die Gesamtzahl
über den ganzen Katalog: nach dem Wechsel auf eine Liga mit zwei Zonen
stand "2 of 4 zones" da, als verstecke ein Filter zwei davon. Er zählt
jetzt die Zonen der gewählten Liga.

Getestet: `tests/test_zone_catalog.py` (Rückkehr in dieselbe Karte,
neuer Seed, Seed 1 und fehlender Seed, Dauer je Karte auch bei
unbrauchbarem erstem Eintritt, Summe über Ligen, Karte über zwei
Auffrischungen, laufender Aufenthalt erst nach Ende und mit seiner Zeit,
Speichern und Laden des Gedächtnisses, Version 4 wird verworfen),
`tests/test_zone_watcher.py` (Seed gelesen und nicht geerbt),
`tests/test_zone_table.py` (Entries-Spalte, Knopf nur mit `reload`,
neue Zahlen nach Aktualisieren, Filter/Liga/Aufgeklapptes bleiben,
leerer Reload ändert nichts, Liga-Wechsel sortiert und zählt neu,
Felder unter ihren Spalten, Klick in die Feldzeile sortiert nicht,
Spalten bleiben beim Tippen stehen, Feld zeigt auch einen von außen
gesetzten Filter), `tests/test_main_window_helpers.py` (offene Tabelle
folgt dem Zonenwechsel, geschlossene nicht, ein Fehler bricht den
Zonenwechsel nicht ab). Gegenprobe mit 13 Sabotagen. An Peters echtem
Log gegengerechnet: 360 Karten, 1.131 Eintritte.

---

#### 4.56.8 Tooltip je Balken im XP-Graphen

Peter, 2026-10-02, zu zwei Nadeln, die er nicht deuten konnte (sie waren
ein Fehler, FALLSTRICKE #92): "Wir könnten die XP-Anzeige in Areas
unterteilen und für jede Area ein Mouseover machen mit Erklärungen,
z.B. welche Map oder Zone, wieviel XP/h, wieviel XP-Malus". Unterteilt
war der Graph schon (ein Balken je Abschnitt, Flächen je Map); gefehlt
hat, was ein Balken war.

**Die Angaben entstehen beim Aufzeichnen**, nicht beim Anzeigen:
`XpPoint` trägt seither `zones` (Kampfzonen des Abschnitts als Name,
Kennung, Gebietslevel, Sekunden — je Gebiet und Level zusammengezählt,
längste zuerst) und `deaths`. Hinterher wüsste niemand mehr, welche
Zonen im Fenster lagen; die Aufenthaltsliste reicht nur so weit zurück
wie der Graph. `_combat_zones` schneidet dabei genauso zu wie
`_active_seconds`, damit Tooltip und Rate dieselbe Zeit meinen. Auch die
geschätzten Balken vor dem Programmstart bekommen ihre Map mit.

**Gespeichert ohne Versionssprung** (`xp_history`): Die Felder sind
zusätzlich und optional, ältere Zeilen laden mit leeren Werten. Peters
Verlauf bleibt dadurch erhalten; seine alten Balken zeigen nur Zeit und
Rate.

**Inhalt** (`xp_graph.point_tooltip`, reine Funktion, ohne Fenster
prüfbar): Zone mit Tier (nur wo es eine gibt, §zone_catalog
.TIER_CATEGORIES) und Level, Uhrzeit von–bis, Kampfzeit, Zuwachs und
Rate, die Strafe je vorkommendem Gebietslevel (`experience
.experience_multiplier`, "no penalty" statt "100 %"), Tode, bei einer
unterbrochenen Map die Summe aller Abschnitte, bei geschätzten Balken
der Hinweis darauf. **Keine Beute** — auf Peters Rückfrage gemeinsam
entschieden: Unidentifizierte Items tragen keine Mods, Delve-
Händlergänge sind unsichtbar, und die Beute einer Map erscheint erst im
Hideout (§4.56.6). Sie wäre die einzige Zahl im Tooltip, die nicht
stimmt. Ebenfalls nicht drin: der Anteil am Level — dafür fehlt dem
Projekt die Erfahrungstabelle der 100 Stufen.

**Treffen** (`bar_at`): nur die x-Lage zählt, mit drei Pixeln Spielraum
neben einem Balken — ein Balken ist oft nur ein paar Pixel hoch oder
breit. Nativ angesehen: Ein Bergwerk auf Tiefe 55 zeigt für einen
Charakter auf Stufe 79 "1.7% XP" — die Strafe, die Peter beim Delven
bezahlt, stand bis dahin nirgends.

**Markierung** (Peter: "Können wir den Bereich markieren der für den
Tooltip verwendet wird?"): ein durchscheinender Streifen über die volle
Höhe der Zeitspanne des Balkens, dazu ein Rahmen um den Balken. Der
Streifen, weil ein Balken oft nur zwei Pixel hoch ist; der Rahmen, weil
ein Streifen hinter einem hohen Balken verschwindet. Beides in der
Textfarbe des Systems statt in festem Weiß — die Tests laufen unter der
hellen Offscreen-Palette und zeigten, dass Weiß im hellen Design
unsichtbar bliebe. Nativ auf Peters Grund: #1e1e1e → #3c3c3c. Gemerkt
wird die Maus-x-Lage, nicht der Balken-Index; der Index wird beim
Zeichnen mit `bar_at` neu bestimmt, derselben Regel wie für den Tooltip,
sodass Markierung und Text nie auseinanderlaufen, auch wenn ein Abruf
die Punkte austauscht.

Getestet: `tests/test_xp_graph.py` (Zone mit Tier und Strafe, keine
Strafe, mehrere Zonen, Tode/Map-Summe/Schätzung, alter Punkt ohne
Zonen, Escaping, Treffen auch neben einem schmalen Balken, Widget
liefert den Text des Balkens unter der Maus), `tests/test_xp_history.py`
(Zonen und Tode überleben das Speichern, alte Zeile ladbar, kaputte
Einträge fallen still heraus), `tests/test_main_window_helpers.py`
(Punkt trägt Zonen und Tode, geschätzte Balken tragen ihre Map).
Gegenprobe mit acht Sabotagen; eine hielt zuerst (Schätzbalken ohne
Zone), der Test ist verschärft.

#### 4.56.9 Zeit bis zur nächsten Stufe

Peter, 2026-10-02, nach zwei Aqueduct-Läufen: "Wir brauchen neben den
XP/h auch eine Anzeige für Time to next Level (anhand der aktuellen
Zone)."

**Die Tabelle** (`experience.LEVEL_EXPERIENCE`): hundert Gesamtwerte aus
dem PoE-Wiki, direkt im Code — anders als die RePoE-Exporte (§4.53)
keine Datenbank, sondern hundert überall nachzulesende Zahlen. Beim
Übernehmen gegengerechnet: Die Kette Summe + Zuwachs = nächste Summe
bricht im Wiki zweimal. Bei Stufe 34 ein Zahlendreher in der Summe
(8.384.398 statt 8.348.398, beide Nachbarn belegen es), bei Stufe 89 ein
um 431 falscher Zuwachs bei stimmenden Summen — Stufe 100 kommt auf
4.250.334.444, genau das Ende der Erfahrung in der API. Peters
Charakter (79, 843.087.247) liegt zwischen den Werten für 79 und 80.

**Welche Rate** (`xp_graph.pace_for_next_level`): die Abschnitte der
aktuellen Zone auf DEMSELBEN Gebietslevel (bei mehreren Zonen in einem
Abschnitt zählt die längste), gemeinsam gerechnet wie die Flächen im
Graphen (`combined_rate`). "Anhand der aktuellen Zone" heißt das, weil
die Strafe am Gebietslevel hängt — eine Map-Rate sagt nichts über den
Aqueduct. Steht der Charakter im Hideout oder in der Stadt, gilt die
letzte Kampfzone davor (`MainWindow._pace_zone`): Wer zwischen zwei
Aqueducts verkauft, meint den Aqueduct. Gibt es keine passenden
Abschnitte, der Schnitt über den Zeitraum der Schnitt-Linie.

**Anzeige**: kurz, "⏱ Level 80 in ~2 h 34 min", auf die Minute — eine
Hochrechnung aus geschätzter Rate verdient keine Sekunden. Kurz auch,
weil die Textspalte neben der Währungsliste schmal ist; eine lange
Zeile bräche um und drückte den Graphen zusammen. Welche Rate dahinter
steht, sagt der Tooltip des Textes.

**Was Peter mit derselben Nachricht vorschlug und noch offen ist:**
`/kills` schreibt "You have killed 131.404 monsters." in die Client.txt
(deutscher Tausenderpunkt) — damit ließen sich Kills je Map, je Minute
und XP je Kill messen. Auf seinen Wunsch erst genauer ansehen, bevor
etwas gebaut wird. Bewusst NICHT vorgeschlagen: Bewegungs- oder
Schadenszuwachs in Zeit umzurechnen — wie viel einer Map Laufen und wie
viel Kämpfen ist, steht nirgends.

Getestet: `tests/test_experience.py` (Tabelle steigend, endet beim
API-Höchstwert, Korrektur bei 34, echter Stand liegt richtig,
Hochrechnung, nichts auf 100 oder ohne positive Rate),
`tests/test_xp_graph.py` (Tempo der aktuellen Zone auf ihrem Level,
anderes Level zählt nicht, Rückfall auf den Schnitt, keine Rate ohne
positiven Wert, Prozent der Stufe im Tooltip),
`tests/test_leveling_panel.py` (Zeile und Tooltip, beides verschwindet
ohne Hochrechnung), `tests/test_main_window_helpers.py` (in der Stadt
gilt die letzte Kampfzone, Dauer auf die Minute). Gegenprobe mit sieben
Sabotagen.

#### 4.56.10 XP je Zone und die Ampel der Level-Zelle

Peter, 2026-10-03: "Wir könnten in der "Zones"-Tabelle die Zonen, in
denen sich momentan Leveling lohnt (100%) grün einfärben, die Zonen,
welche noch mehr als 50% oder 60 % bringen gelb, die anderen rot ...
Evtl auch eine Spalte XP/min oder so." Entschieden: 50 %, XP je Stunde
wie überall sonst in der Anwendung.

**Die Formel ist seit dem Vortag belegt** (poe-verhalten §4: drei
Abschnitte mit Strafen von 2 bis 77 % ergaben denselben Gem-Anteil).
Neu dazu kam der **wirksame Monsterlevel über 70**
(`experience.effective_monster_level`, Wiki: `-0,03·L² + 5,17·L −
144,9`). Folge, bewusst so gelassen: Zone 71 wirkt wie 70,94 und liegt
für einen Charakter auf 78 um 0,06 Stufen außerhalb der Sicherheitszone
— 99,998 %. Die Ampel zählt ab 99,9 % als grün.

**Die Ampel tönt nur die Zelle "Monster Level"**, nicht die Zeile: Bei
einem Charakter auf 80 wären fast alle Story-Zeilen rot, und eine
überwiegend rote Tabelle sagt nichts mehr auf einen Blick. Hintergrund
statt Schrift, mit der Ampel der Anwendung (`DASH_OK/WARN/BAD`) zu 40 %
in den Grund gemischt — gerechnet gegen die echte Palette: dunkel Text
6,2–8,9:1 auf der Tönung, hell 12–15:1, Abstand zum ungetönten Grund ΔE
22–33. Als Schriftfarbe fiele Rot dunkel auf 3,2:1, Gelb hell auf 2,2:1.
Eine zugeklappte Zone zeigt ihre BESTE Stufe (die Frage ist "lohnt es
sich hier irgendwo"), Ruhezonen und eine unbekannte Charakterstufe
bleiben ungetönt.

**Spalte "XP %"** (Peter, 2026-12-19: "noch eine Spalte mit den aktuellen
prozentualen XP"): derselbe Anteil als Zahl, neben dem Monsterlevel.
Tönung, Spalte und Tooltip nehmen eine Quelle (`_share`) und zugeklappt
dieselbe Stufe (`_best_level`); der Tooltip nannte vorher die höchste, die
für einen niedrigen Charakter nicht die beste ist. "Aktuell" gilt auch bei
offenem Fenster: `MainWindow._update_open_zone_table_level` reicht den
Level nach jeder XP-Veröffentlichung nach, früher kam er nur beim Öffnen
hinein. Nicht im CSV-Export, der nur Zahlen ohne Charakterbezug enthält.

**XP/h wird vor der Strafe gespeichert** (`LevelStats.xp_base`,
`xp_seconds`; `zone_catalog.add_experience`), gezeigt wird Tempo ×
heutige Strafe des Charakters. So bleibt die Zahl beim Aufstieg
richtig, ohne alte Messungen zu verwerfen. Die Zusammenfassung einer
Zone rechnet jede Stufe mit IHRER Strafe und zählt dann zusammen.
Gebucht wird live in `MainWindow._note_zone_experience`, nach jedem
XP-Punkt, nur wenn er genau EINE Kampfzone abdeckt, keinen Tod enthält,
einen Zuwachs hat, nicht geschätzt ist, höchstens eine Stunde dauert
und die Strafe mindestens 2 % lässt (darunter vergrößert das
Zurückrechnen jeden Messfehler um das Fünfzig- bis Hundertfache, und
die Formel kennt eine Untergrenze von 1 %, unter der die wahre Strafe
liegen kann). Die Liga ist die des Charakters. **Anders als der übrige
Katalog lässt sich das nicht aus der Client.txt nachbauen** — sie
kennt keine Erfahrung. Wechselt die Katalog-VERSION, beginnt die
Spalte von vorn.

**Nachgebessert 2026-12-23** (Peter: "Warum fehlen eigentlich in der
Tabelle XP/h-Werte?"). Gemessen an seinem Covens-Katalog: 11 von 68
Karten ohne Wert, 7 weitere mit unter der Hälfte gemessener Zeit.

- *Kurze Abstecher stören nicht mehr.* Carcass blieb leer: Der
  Abschnitt 23:58–00:06 enthielt neben Carcass fünf Sekunden eines
  Rücksprungs nach Caldera. Jetzt zählt ein Abschnitt, wenn alle
  Nebenzonen zusammen unter 30 Sekunden bleiben
  (`_ZONE_XP_GRACE_S`, dieselbe Grenze wie `_KILL_GRACE_S` bei den
  /kills-Ablesungen); die ganze Erfahrung geht an die längste Zone, mit
  deren Zeit. Wirkt nur ab jetzt — verworfene Abschnitte lassen sich
  nicht nachholen.
- *Zu wenig gemessen heißt leer.* Caldera zeigte 3,2 M: gemessen waren
  60 von 465 Sekunden, ausgerechnet das Einsammeln nach dem Boss. Die
  Tabelle zeigt XP/h nur noch, wenn mindestens die Hälfte der
  Aufenthaltszeit gemessen ist (`zone_table._XP_MIN_COVERAGE`), je
  Zeile — Zusammenfassung und Stufe für sich. Sonst bleibt die Zelle
  leer, und der Tooltip nennt den gemessenen Anteil. Eine Karte ohne
  beendeten Aufenthalt (sie läuft noch) zeigt ihre Messung. Wirkt
  sofort, auch auf alte Werte; gespeichert wird weiter alles.

**Bewusst NICHT gebaut: Map-Mods.** Peters Einwand, als ich die
Zuordnung verschwundener Karten-Items vorschlug: "die Maps [bekommen]
ihre Mods erst oft im Map Device ... ohne Screen-Capture [würde] nichts
klappen." Die Client.txt nennt keine Mods, die API zeigt das Map Device
nicht, und das Overlay mitzulesen hieße, den Bildschirm aufzunehmen —
für die Minikarte sogar erst nach einem Umschalten. Die einzige
billigere Quelle wäre die Zwischenablage (Strg+C über der Karte im
Device kopiert ihren Text samt Mods); das ist aber ein Handgriff vor
jeder Map. Offen gelassen, bis sich zeigt, ob die übrigen Zahlen ohne
Mods genug sagen.

Getestet: `tests/test_experience.py` (wirksamer Level, Sicherheitszone),
`tests/test_zone_catalog.py` (Buchen und Speichern, Kills-Marke bleibt,
Summe über Ligen), `tests/test_main_window_helpers.py` (vor der Strafe
gebucht, sechs Ausschlüsse, Verdrahtung über eine echte
Veröffentlichung, kurzer Abstecher, 30 Sekunden zusammen),
`tests/test_zone_table.py` (Spalte mit heutiger Strafe und
Zusammenfassung, leer, drei Farben, Hideout und unbekannte Stufe, beste
Stufe, unter/über der Hälfte gemessen, laufende Karte). Gegenprobe mit
zwölf Sabotagen, alle fallen; für die Nachbesserung zehn weitere, alle
gefangen.

### 4.57 Hinweis auf neue Versionen (`services/update_check.py`)

Peter, 2026-09-28: "Haben wir eigentlich eine
Aktualisierungsbenachrichtigung bei neuen Versionen?" Nein — und die
Download-Zahlen desselben Abends zeigten, was das heißt: 45 Downloads
über 21 Releases, die meisten auf Versionen, die längst überholt sind.
Wer die .exe einmal geladen hatte, erfuhr von einer neuen nur, wenn er
zufällig im Forum oder auf GitHub vorbeischaute.

**Was gebaut ist:** Beim Start reiht das MainWindow einen
`CheckUpdateJob` ein. Der fragt `api.github.com/repos/…/releases/latest`
(Entwürfe und Vorab-Releases lässt dieser Endpunkt von sich aus weg),
vergleicht den Tag mit `__version__` und meldet über
`update_available` nur ein NEUERES Release. Das MainWindow zeigt dann
ganz rechts in der Statusleiste `v0.18.0 available` als Link auf die
Release-Seite.

**Entscheidungen und ihre Gründe:**

- **Kein Auto-Update.** Nichts wird heruntergeladen oder ersetzt. Das
  passt zu "It only reads", und eine unsignierte .exe, die sich selbst
  austauscht, wäre genau das, was ein vorsichtiger Nutzer einem
  Fremdwerkzeug nicht zutrauen sollte.
- **Standardmäßig an, abschaltbar** (Reiter "Updates" im
  Settings-Dialog, Schlüssel `update_check/enabled`). Peters
  Entscheidung: Ausgeschaltet erreichte der Hinweis genau die nicht,
  die ihn brauchen. Weil die README verspricht, welche Hosts das
  Programm kontaktiert, und "no others" dazuschreibt, steht
  `api.github.com` jetzt dort.
- **Nur in der .exe** (`config.RUNNING_AS_EXE`). Wer aus dem Quellcode
  startet, hat Git; und so fragt auch keine Testsuite je bei GitHub.
- **Sechs Stunden Vorrat** in `update-check.json`. Ohne Anmeldung
  erlaubt GitHub 60 Anfragen pro Stunde und IP; wer oft neu startet,
  soll davon höchstens eine verbrauchen. Ein **gescheiterter** Abruf
  wird nicht vorgehalten: ohne Netz erscheint nichts, und der nächste
  Start fragt erneut.
- **`X.Y.Z+dev` ist nicht älter als `X.Y.Z`.** Zwischen zwei Releases
  trägt das Programm den `+dev`-Zusatz (RELEASING §4). Der Vergleich
  läuft über die drei Zahlen als Tupel, der Zusatz fällt weg — sonst
  meldete jeder Entwicklerstand das Release, aus dem er entstanden ist.
  Als Zahlen, nicht als Text: Als Text wäre "0.9.0" größer als
  "0.17.0". Eine unlesbare Nummer auf einer Seite meldet nie etwas.
- **Zehn Sekunden Timeout.** Der Abruf läuft im EINEN Worker-Thread
  (§4.5); solange er wartet, wartet jeder GGG-Abruf dahinter. GitHub
  antwortet gewöhnlich in unter einer Sekunde.
- **Keine eigene Linkfarbe.** Qt nimmt die Link-Farbe der
  Systempalette: auf Peters Windows 11 dunkel `#99ebff` auf der
  Statusleiste `#1e1e1e`, Kontrast 12,5:1 (nativ gemessen, nicht
  offscreen). Eine feste Farbe hätte für den hellen Modus eigens
  gerechnet werden müssen und läge näher an den gelben Warnungen
  (`#d9a441`) weiter links.
- Tag und Adresse kommen von außen und werden vor dem Einsetzen ins
  HTML des Labels escaped.

Getestet: `tests/test_update_check.py` (Versionsvergleich inklusive
`+dev` und Zahl-statt-Text, Vorrat und Ablauf, gescheiterter Abruf
bleibt stumm und wird nicht vorgehalten, unbrauchbare Antworten
404/403/kein JSON/ohne `tag_name`, kaputte Vorratsdatei, Pfad im
umgebogenen Datenordner, Worker meldet nur Neueres, Einreihen nur in
der .exe und nur bei eingeschalteter Einstellung, Statusleiste leer bis
zur Meldung, Escaping, Einstellungs-Reiter und Neustart). Gegenprobe
mit sieben Sabotagen, alle fallen. Live gegen GitHub geprüft:
`0.17.0+dev` bekommt keinen Hinweis, `0.12.0` bekommt v0.17.0.

### 4.58 Die Ansicht überlebt den Neustart

Peter, 2026-10-02: "Was wir noch machen könnten ist uns die
verschiedenen Settings merken, Fensterposition, maximiert, welcher
character ausgewählt, was angepinnt, bei Zones: welche filter
ausgewählt, gruppe". Bis dahin blieben Liga, "Hide empty",
Watch-Liste, Spalten, Regex-Schalter, Tools und die Einstellungen des
Settings-Dialogs erhalten; alles andere fing bei jedem Start von vorn
an.

**Wo es liegt:** dieselbe `ui-settings.ini` (§`MainWindow._settings`).
Fenster und Trennbalken als Base64 von `saveGeometry`/`saveState`
(`window/geometry`, `window/main_splitter`, `window/table_splitter`,
`window/bottom_splitter`), geschrieben beim Beenden. Alles andere wird
SOFORT bei der Änderung geschrieben — ein Absturz verschluckte sonst
genau das, was man zuletzt eingestellt hat:
`item_table/sort` ("Name:desc"), `item_table/column_filters`
(JSON {Spaltenname: Ausdruck}), `view/last` (JSON
{league, kind, key}), `zone_table/state` (JSON aus
`ZoneTableDialog.view_state`). Spalten stehen überall unter ihrem
NAMEN, nicht ihrer Nummer: Kommt eine Spalte dazu, landete ein Filter
sonst in der falschen.

**`restoreGeometry`** (nach `winId()`, FALLSTRICKE #93) bringt "maximiert" mit und holt ein Fenster auf
einen vorhandenen Bildschirm zurück, wenn der zweite Monitor fehlt. Es
läuft nach `_build_ui()`, damit es die Voreinstellung aus `resize()`
überschreibt, nicht umgekehrt; die Trennbalken entsprechend nach ihren
`setSizes`-Voreinstellungen.

**Die Filterzeile in der Item-Tabelle** (Peter: "Oder wir machen auch
so eine Filterzeile bei den Items wie bei den Zones"). Gemerkte Filter
sind nur vertretbar, wenn sie zu SEHEN sind: Bis dahin meldete ein
gesetzter Filter sich nur kurz in der Statusleiste und mit 🔍 im
Spaltenkopf — nach einem Neustart fehlten Items, und nichts sagte,
warum. Jetzt sitzt der `FilterHeader` aus §4.56.7 auch an der
Item-Tabelle; ein Pin (§`_add_pin_action`) schreibt seinen Ausdruck ins
Feld. Unterschiede zur Zonen-Tabelle:
- **Getippt wird gedämpft** (`SEARCH_DEBOUNCE_MS`, wie das Suchfeld):
  Jeder Filterwechsel läuft über alle Zeilen, in der liga-weiten
  Ansicht zehntausende. Pin, Löschen und Ansichtswechsel greifen sofort.
- **Vorschläge erst beim Fokus** (`FilterHeader.field_focused`): Die
  Werte aller 20+ Spalten nach jedem Abruf vorab zu sammeln, kostete
  bei jedem Takt, wofür nur das Feld zahlen soll, in das jemand tippt.
- **Feld und Filter haben eine Quelle:** `_apply_column_filter`,
  `_clear_column_filters` und `_clear_view_relative_column_filters`
  setzen das Feld mit (`set_filter_text_silently`, ohne erneutes
  `filter_changed`), sonst stünde nach einem Ansichtswechsel ein Text
  im Feld, der nicht mehr filtert.
- Das Filterfeld im Kopfmenü entfiel — zwei Eingaben für denselben
  Filter. `_build_column_filter_edit` liefert seither das Feld aus der
  Zeile, mit frischen Vorschlägen.

**Die Auswahl** (`_remember_view`, `_restore_view`): gemerkt werden ein
Charakter oder ein EINZELNES Fach, je mit Liga; Mehrfachauswahl, Ordner
und "All Tabs" nicht — nach dem Start steht dann das zuletzt einzeln
Gewählte da. Wiederhergestellt wird, sobald Charakterliste bzw. Baum
der Liga befüllt sind (`_apply_character_league_filter`,
`_activate_stash_tree`), einmal; ein Klick vorher oder ein
Liga-Wechsel verwirft das Ausstehende — wer schon etwas anderes gewählt
hat, will nicht zurückgerissen werden. Das Anwählen läuft über dieselben
Methoden wie ein Klick, lädt also bei einem Cache-Fehlschlag nach.
**Falle:** Tab- und Position-Filter gehören zur Ansicht und werden bei
jedem Ansichtswechsel geräumt (§`_clear_view_relative_column_filters`,
Peter 2026-08-02). Beim Wiederherstellen ist das derselbe Wechsel — der
gemerkte Pin `Tab = MainInventory` wäre sofort wieder weg. Deshalb
werden diese beiden Filter vor dem Anwählen gelesen und danach wieder
gesetzt.

**Zonen-Tabelle** (`view_state`/`apply_view_state`): Gruppe, Suche,
Spaltenfilter, Sortierung, aufgeklappte Gebiete, Fenster. Die Liga
bewusst NICHT — sie richtet sich beim Öffnen nach der zuletzt
gespielten, und eine gemerkte stünde nach dem Start einer neuen Liga
auf der alten, also genau dann falsch, wenn man nachschaut. Gesichert
bei `finished` (Schließen) und im `closeEvent` des Hauptfensters, falls
die Tabelle da noch offen ist — dann sendet sie kein `finished`.
`apply_view_state` verträgt jeden Unsinn aus der Datei; ein kaputter
Eintrag fällt auf die Voreinstellung zurück, statt das Fenster am
Öffnen zu hindern.

Getestet: `tests/test_main_window_helpers.py` (Filter über Neustart und
im Feld, gedämpftes Tippen, Löschen, Ansichtswechsel leert das Feld,
kaputte Einstellung, Vorschläge beim echten Fokus-Ereignis, Sortierung
und ihre Voreinstellung, Fenster und Trennbalken, Charakter samt
Tab-Pin, Fach, Merken beim Klick, Klick vor den Daten, Liga-Wechsel,
Zonen-Zustand über die Einstellung), `tests/test_zone_table.py`
(Zustand hin und zurück, ohne Liga, Unsinn). Gegenprobe mit zehn
Sabotagen, alle fallen — die für die Trennbalken erst, nachdem der Test
auf den Verlauf-Trenner umgestellt war: Offscreen steht der linke
Bereich auf seiner Mindestbreite, `setSizes` blieb dort wirkungslos.

### 4.59 Erinnerung an `/kills` und die Kill-Mitschrift (`services/kills_log.py`, `ui/kills_reminder.py`)

Peter, 2026-10-02, nach zwei Aqueduct-Runs: "Die Anzahl der gekillten
Monster kann ich mittels /kills im Game ermitteln. daraus und aus der
Dauer der Map könnten wir schon ein paar Werte holen." Und für den
Versuch: "Ich benötige aber eine Erinnerung von dir wenn ich eine
Killzone betrete, einen kurzen Gong und ein kleines aufpoppendes
Fenster mit der Aufforderung den Befehl einzugeben." Was daraus wird
("Idee 2 schauen wir uns erst noch näher an"), entscheidet die
Auswertung; gebaut ist nur das Messen.

**Die Zeile:** `: You have killed 131.404 monsters.` — ein Zähler über
die Lebenszeit des Charakters, nicht je Map. Der Punkt ist der
Tausendertrenner des deutschen Windows (in Peters Client.txt vom August
und Oktober gleich); `parse_kills` nimmt nur die Ziffern und verträgt
damit Punkt, Komma und Leerzeichen. Der Ausdruck verlangt das Satzende
am Zeilenende — ein Mitspieler, der den Satz im Chat zitiert und etwas
dahinter schreibt, ist keine Ablesung. Der `ZoneWatcher` meldet sie als
`kills_reported(int, datetime)`.

**Wann erinnert wird:** beim Betreten einer Kampfzone (nicht
`is_rest_area`) mit einem anderen Seed als die vorige Kampfzone. Der
Seed bleibt bei der Rückkehr durch ein Portal gleich (FALLSTRICKE #90),
dafür hält der Beobachter jetzt `last_area_seed`. Delve lädt jeden
Knoten mit neuem Seed und erinnert deshalb je Knoten — seit 2026-12-18
nur noch ohne das Häkchen "Speedrun" (nächster Absatz).

**Speedruns durch Labyrinth und Delve (2026-12-18):** Peter: "Bei
Speed-Runs durchs Labyrinth stört der Kills-Prompter" — sechs Gongs je
Lab-Run, im Bergwerk einer je Knoten (am 16.12. etwa alle anderthalb
Minuten). Sein Vorschlag: "den Aspirant's Plaza als Lab-Starter benutzen,
genauso wie das Mine Encampment … Dort einmal den /kills starten lassen
und sobald eine andere Gegner-Instanz geöffnet wird, den /kills wieder
normalisieren und die kills auf die Anzahl der Lab-Runs aufteilen. Die
einzelnen Kammern ignorieren wir dabei." Und dazu: "eine
Speedrun-Checkbox im /kills-prompter …, welche nur in der jeweiligen
Start-Area erscheint."

- *Erkennung* (`zone_catalog.series_of`, `is_series_start`): Serie
  `Labyrinth` = `Labyrinth_Airlock` plus alle Lab-Kampfzonen, Serie
  `Delve` = `Delve_Main` jeder Tiefe; Startpunkt ist die jeweilige
  Ruhezone (Plaza, Basis auf Stufe 34). Heist bleibt außen vor: Ein
  Contract ist eine Instanz wie eine Map, und Peter hat noch keinen
  gespielt ("Um Heist kümmern wir uns, wenn ich das anfange zu laufen").
- *Blood Aqueduct* (2026-12-26, dritte Serie `AQUEDUCT`): Peter levelt
  dort Gems mit dem Controller und kommt weder an den GO-Knopf noch an
  "Skip". Eine Ruhezone als Startpunkt fehlt, deshalb trägt das Fenster
  der ersten Instanz selbst das Häkchen (`_aqueduct_tick`), ohne Häkchen
  das jeder weiteren. Aufgeteilt wird wie bei Delve, je Instanz gleich.
- *Erinnerung* (`MainWindow._maybe_remind_kills`): `_kills_series` hält
  die Serie der letzten Kampfzone bzw. des letzten Startpunkts. Am
  Startpunkt gongt es nur, wenn die Serie wechselt — zurück übers Hideout
  in die Plaza oder zum Verkaufen in die Basis bleibt still. In der Serie
  gongt es nur, wenn das Häkchen aus ist. Das Häkchen
  (`KillsReminder.speedrun_check`, Signal `speedrun_toggled`) ist
  vorbelegt und gilt bis zum Programmende (`_kills_speedrun`), nicht
  dauerhaft: Peter wollte entscheiden, "ob man in dieser Session gegongt
  werden will". Ein Klick darauf schließt das Fenster nicht — das
  Häkchen nimmt den Klick selbst an.
- *Zuordnung* (`zone_catalog._attribute_series`): Ein Abschnitt mit
  mehreren Kampfzonen fiel bisher weg. Gehören alle zu EINER Serie, zählt
  er jetzt: im Lab an der eigenen Zeile `LAB_RUNS_ID` ("Labyrinth runs")
  bei der Stufe der Kammern — nicht an der Plaza, die bei jeder Lab-Stufe
  auf 33 steht und Merciless und Eternal vermischt hätte (Peters erster
  Run am 2026-12-18 landete dort). `runs` = Plaza-Aufenthalte, die im
  Abschnitt enden und auf die eine Lab-Kammer folgt (ein Tod schickt in
  die Plaza zurück und ist ein eigener Run); im Bergwerk zu gleichen
  Teilen an jeden Knoten (Tiefe + Seed) bei seiner Tiefe. Gespeichert in
  `LevelStats.run_kills`/`runs` ohne Versionssprung (fehlen sie, sind sie
  0). Die Spalte "Monsters" nimmt `monsters_estimate`: ganze Durchgänge
  vor der Hochrechnung aus dem Tempo. Die Zuordnung hängt nur an der
  Client.txt, nicht am Häkchen — wer ohne Häkchen in jeder Kammer
  abliest, bekommt wie bisher Werte je Kammer.
- *Zwei Lücken, gefunden bei der Code-Prüfung 2026-12-19:*
  **Programmstart in der Plaza** — `_remind_kills_at_start` übersprang
  jede Ruhezone, also auch die Plaza; der erste Gong kam in der ersten
  Kammer, ohne Häkchen, und eine Ablesung dort ließ den Run fehlen
  (sein Plaza-Austritt lag vor der Ablesung). Jetzt geht ein Start an
  einem Serien-Startpunkt über `_remind_kills_at_series_start`, rot und
  mit Häkchen wie beim Betreten. **Ein Run mit nur einer Kammer** (Tod
  in der ersten, dann raus) hatte nur EINE Kampfzone im Abschnitt und
  lief am Lab vorbei in die Einzel-Zuordnung: Die Kammer bekam die
  Kills. Jetzt geht auch eine einzelne Lab-Kammer an `_attribute_series`
  — aber nur, wenn im Abschnitt die Plaza verlassen wurde. Ohne das wäre
  die Kammer-Messung ohne Häkchen verloren gegangen: Peters Katalog hat
  23 Kammern mit genau solchen Werten (beim ersten Entwurf des Fixes
  aufgefallen, ein Test hält es fest).

**Welche Zonen eine Zeile abdeckt:** Wer der Erinnerung folgt, liest am
Anfang der neuen Map ab. Der Unterschied zur vorigen Ablesung gehört
dann zu den Maps davor, nicht zu der, in der man steht. Deshalb werden
Kampfzonen vorgemerkt (auch bei ausgeschalteter Erinnerung, damit eine
Ablesung aus eigenem Antrieb stimmt) und bei der Ablesung die gerade
betretene herausgenommen, wenn man in ihr steht; im Hideout abgelesen
deckt die Zeile alle. Die erste Ablesung einer Sitzung hat keinen
Unterschied — gegen einen Stand aus einer früheren Sitzung zu rechnen,
mischte alles hinein, was dazwischen gespielt wurde.

**Die Datei** `kills-log.csv` im Log-Ordner (`log_path()` als Funktion,
CLAUDE.md "Tests"): `time, character, kills_total, kills_since_last,
seconds_since_last, zones_since_last, current_zone, area_level`.
Geschrieben wird bei jeder Ablesung, unabhängig von der Einstellung —
`/kills` ist eine bewusste Handlung. Ein Schreibfehler wird geloggt,
nicht geworfen.

**Das Fenster** (`KillsReminder`) darf dem Spiel den Fokus nicht
nehmen: Werkzeugfenster ohne Rahmen, immer oben,
`WA_ShowWithoutActivating`, keine Fokus-Policy; nativ gemessen ist es
nach dem Zeigen nicht aktiv. Es sitzt oben mittig (12 % der Höhe
unter dem Rand: ganz oben liegt die Lebensleiste eines Bosses, unten
rechts Skill-Leiste und Mana-Kugel) auf dem Bildschirm, auf dem das
Spielfenster liegt — gefunden über den Klassennamen `POEWindowClass`,
nur dessen Lage wird gelesen. Ohne Spielfenster der Bildschirm von
PoE-VIEW2. **Falle (Peter, 2026-10-03: "Das Fenster sehe ich
nicht"):** Zuerst saß es unten rechts auf dem Hauptbildschirm, PoE lief
aber auf dem Monitor links davon. Die Testsuite fragt das echte
Spielfenster nie ab (Autouse-Fixture). Es schließt sich bei der Ablesung, nach 30 s oder bei
einem Klick. Über dem Spiel liegt es nur, wenn PoE im Fenster oder in
"Windowed Fullscreen" läuft. Zuerst mit 2 px Rahmen in der
Akzentfarbe; Peter, 2026-10-03: "Mach den Rahmen rot und dicker und das
Fenster doppelt so groß. Es muss ins Auge stechen." Jetzt 5 px
`#e53935` (gerechnet: 3,94:1 gegen den dunklen, 3,71:1 gegen den hellen
Grund, beide über 3:1 für Bedienelemente; das grellere `#ff3b30` fiel
hell auf 3,1) und Schrift wie Abstände doppelt so groß (`GROESSE`),
nativ 301×110 statt 143×58 Pixel. **Zwei Fallen:** Eine eigene
`QWidget`-Unterklasse malt Hintergrund und Rahmen aus dem Stylesheet
erst mit `WA_StyledBackground` — nativ fehlte der Rahmen zunächst ganz.
Und mit einem Stylesheet am Fenster erben die Beschriftungen ein
`setFont()` des Fensters nicht (gemessen: Fenster 18 pt, Beschriftungen
9 pt); die Schrift wird deshalb an jeder einzeln gesetzt.

**Der Gong** wird gerechnet (vier Teiltöne im Verhältnis einer Glocke,
1,1 s, Spitze 32 % der Vollaussteuerung) und einmal als
`kills-gong.wav` in den Datenordner geschrieben; abgespielt mit
`winsound` aus der Standardbibliothek, asynchron. Keine Audiodatei im
Repo, kein Qt-Multimedia in der .exe. Außerhalb von Windows und bei
jedem Fehler bleibt es beim Systemton. Die Testsuite schaltet
`play_gong` in der Autouse-Fixture stumm.

Getestet: `tests/test_kills_log.py` (Trenner, Einzahl, fremde Zeilen
und zitierter Chat, Kopfzeile und Zeilen, Pfade in den umgebogenen
Ordnern, Schreibfehler, Gong-Datei, Fenster ohne Fokus, mit Rahmen,
Klick schließt), `tests/test_zone_watcher.py` (Signal, Seed),
`tests/test_main_window_helpers.py` (Gong und Fenster bei neuer
Kampfzone, keiner im Hideout und bei Rückkehr in dieselbe Map, aus
heißt still, Voreinstellung aus, Ablesung schließt das Fenster und
schreibt den Unterschied, Ablesung im Hideout deckt alles),
`tests/test_settings_dialog.py`. Gegenprobe mit neun Sabotagen, alle
fallen.

#### 4.59.1 Die Spalte "Monsters" (`zone_catalog.attribute_kills`)

Peter, 2026-10-03, nach den ersten Abenden mit der Erinnerung: "Wir
können jetzt für die Zones auch eine Monsters-Spalte einführen."

**Quelle ist die Client.txt, nicht `kills-log.csv`.** Die eigene
Mitschrift hatte am ersten Abend zwei Lücken: Eine zweite Ablesung in
derselben Map (Peter, 01:04 und 01:19 in der Haunted Mansion) ordnete
sie keiner Zone zu, weil sie mit Ablesungen am Anfang einer Map
rechnete; und nach einem Neustart von PoE-VIEW2 fehlte der Unterschied
ganz. Die Client.txt enthält jede Ablesung und jeden Zonenwechsel,
unabhängig davon, ob das Programm lief — wie der übrige Katalog
(§4.56). Nebeneffekt: Peters 224 Ablesungen seit August zählen
rückwirkend mit (81 Stufen mit Werten bei der ersten Durchsicht).

**Ein Abschnitt zählt nur mit genau einer Karte.** Zwei
aufeinanderfolgende Ablesungen (`zone_watcher.kill_readings`) bilden
einen Abschnitt; Karten darin werden an (Kennung, Stufe, Seed)
erkannt, Ruhezonen zählen nicht mit. Bei zwei Karten ist nicht zu
sagen, welche wie viele hatte — der Abschnitt fällt weg, statt nach
Zeit geteilt zu werden (das unterstellte gleiches Tempo, also genau
das, was gemessen werden soll). Damit die Erinnerungs-Routine
(Ablesung ein paar Sekunden nach dem Betreten der NEUEN Karte)
überhaupt Abschnitte liefert, zählt eine Karte mit unter 30 s im
Abschnitt nicht als zweite (`_KILL_GRACE_S`).

**Ausschlüsse**, jeder mit einem Grund aus Peters Log:
- **Eine Anmeldung dazwischen** (`Async connecting to
  fra.login.pathofexile.com`, beim Spielstart, 268-mal im Log): Danach
  kann ein anderer Charakter spielen. Dass die Zeile auch beim Wechsel
  über die Charakterauswahl kommt, ist angenommen, nicht gemessen; ein
  **fallender Zähler** wird zusätzlich übergangen.
- **Ein Aufenthalt über `_MAX_DWELL_S`** (eine Stunde, wie bei der
  Durchschnittszeit): Underground Sea stand sonst mit 11 Kills/min über
  2,8 Stunden da, Primordial Pool mit 14 — Pausen, kein Spiel. Ohne sie
  92 und 76 je Minute.

**Gespeichert wird ein Tempo, kein Wert je Besuch:** `kills` und
`kill_seconds` je Stufe, die Zeit in der Karte innerhalb der
Abschnitte. Wer mitten in der Map abliest, deckt nur einen Teil ab; eine
Summe je Besuch wäre dann zu klein. Die Spalte zeigt `kills_per_minute
× average_seconds` — hochgerechnet, und der Tooltip sagt es. Ohne
Durchschnittszeit steht das Tempo da ("85/min"), damit die Messung
nicht verschwindet. Leer, solange es keinen Abschnitt gibt; sortiert
dann ans Ende.

**Inkrementell wie der übrige Katalog:** `kills_until` im
Katalog-JSON hält die zuletzt eingearbeitete Ablesung; ein neues Feld
ohne Versionssprung — fehlt es, werden alle Ablesungen der Datei einmal
eingearbeitet. Ein zweiter Aufruf zählt nichts doppelt.

Getestet: `tests/test_zone_catalog.py` (zwei Ablesungen in einer Karte,
Erinnerungs-Routine mit Schonfrist, zwei Karten, gleiche Karte mit
anderem Seed, Anmeldung, fallender Zähler, Pause, kein Doppelzählen,
Hochrechnung, Speichern und Laden, Summe über Ligen, `refresh_from_log`
zweimal), `tests/test_zone_watcher.py` (Ablesungen mit Anmeldung,
fehlende Datei), `tests/test_zone_table.py` (Spalte, Kindzeilen und
Zusammenfassung, leer und Sortierung, CSV). Gegenprobe mit zehn
Sabotagen, alle fallen.

#### 4.59.2 Start mitten in einer Map: gelb und kurz

Peter, 2026-10-04: "Hab gerade das Tool gestartet, aber erst als ich
in die Map gegangen bin. Wir sollten das so machen, dass dann überprüft
wird, ob ich schon in einer Map bin, der Gong und das Fenster dann
trotzdem aufpoppt, aber der Rahmen des Fensters gelb ist und nach 3
Sekunden automatisch verschwindet, so dass es am Spieler hängt, ob er
für diese Runde die Kills zählen will."

Der Beobachter beginnt am Dateiende und sah den Eintritt nie.
`MainWindow._remind_kills_at_start` liest beim Aufsetzen des Beobachters
den letzten Aufenthalt der Client.txt (dieselbe Quelle wie
`_seed_running_stay`, FALLSTRICKE #92) und erinnert, wenn er noch offen
ist, in einer Kampfzone liegt, höchstens `_MAX_DWELL_S` (eine Stunde)
alt ist und **das Spielfenster existiert**. Die letzte Bedingung ist die
wichtige: Ohne laufendes Spiel ist der letzte Eintrag nur der Stand vom
letzten Spielen, und das Programm gongte beim Start nach jedem Abend in
einer Map. `zone_stays` liefert auch einen Aufenthalt, der VOR der
Grenze begann — das Alter wird deshalb eigens geprüft (erster Testlauf:
eine 90 Minuten alte Map gongte).

Der Seed wird vorgemerkt wie bei einem echten Zonenwechsel. Damit gongt
weder ein Portal zurück in dieselbe Map noch ein Speichern der
Einstellungen, das den Beobachter neu aufsetzt.

**Warum eine späte Ablesung überhaupt taugt:** `attribute_kills` rechnet
Monster und Zeit IN der Karte innerhalb des Abschnitts, also ein Tempo
(§4.59.1). Eine Ablesung mitten in der Map deckt den Rest der Map
richtig ab. Gelb und drei Sekunden heißt deshalb nicht "ungültig",
sondern "nicht nötig, wenn du gerade kämpfst".

Das Gelb ist gerechnet und hängt vom Fenstergrund ab: `#fbc02d` auf dem
dunklen Grund 10,1:1, auf dem hellen nur 1,45:1 — dort `#b8860b` mit
2,86:1. Ein Gelb mit 3:1 auf Hellgrau gibt es nicht; es wäre Ocker.
Beim nächsten normalen Gong stellt `pop` Rot und 30 Sekunden wieder her.

Getestet: `tests/test_main_window_helpers.py` (gelb und 3 s, Portal
zurück ohne Gong, nächste Map wieder rot; nicht im Hideout, nicht ohne
Spiel, nicht nach über einer Stunde; ausgeschaltet nur vorgemerkt;
Verdrahtung über `_apply_zone_watcher_config`, zweimal aufgesetzt
gongt einmal; das gemalte Rahmen-Pixel). Gegenprobe mit zehn
Sabotagen, alle fallen.

#### 4.59.1 Der GO-Knopf (`ui/go_button.py`)

Peter, 2026-12-21: „...beim Auftauchen des Kills-Gong Fenster einen
grünen Button ‚Go' unter dem Mauscursor platzieren, welcher das kills an
PoE sendet.“ Seine Vorgaben nach meinem ersten Vorschlag:

- **Akt-Zonen nur während der Kampagne**, das Blood Aqueduct (`2_9_1`)
  immer („schöne Farm-Gegend“), alles andere immer
  (`go_button.wanted`, Akt-Zone = `zone_catalog.categorise` → Story).
  Erst war es eine XP-Grenze („Solange es XP gibt“) mit 50 % — der
  Knopf blieb in Peters erster Map weg: Level 88 in Gebietsstufe 76 sind
  45,8 %, und ab Level 92 hätte keine Map mehr gereicht. Peter dann:
  „nach Abschluss der Kampagne werden die Akt-Zonen bis auf Blood
  Aqueduct ignoriert“ — erkennbar daran, „ob der Char jemals in den
  Karui Shores war“ (`2_11_endgame_town`, erst nach der Kampagne
  erreichbar). Die Client.txt nennt bei einem Zonenwechsel keinen
  Charakter; vermerkt wird deshalb der, den PoE-VIEW2 verfolgt
  (angepinnt, sonst angezeigt, `_leveling_target`), sobald der
  Beobachter die Karui Shores meldet (`_note_campaign_done` in
  `_on_zone_changed`), je Konto in `kills/campaign_done`. Ein Charakter,
  der vor dieser Fassung dort war, zählt ab seinem nächsten Besuch —
  bis dahin bekommt er auch in Akt-Zonen den Knopf, was nicht schadet.
- **Je Sitzung bewusst** („Ich will dass das eine bewusste Entscheidung
  der jeweiligen Session bleibt“): `MainWindow._go_session`, nie in
  `ui-settings.ini`. Einzuschalten im Gong-Fenster (Häkchen, gilt ab dem
  nächsten Gong; nicht im gelben Hinweis, dort entscheidet man ohnehin
  selbst) oder unter Settings → Zone Refresh.
- **Aussehen:** schwarzes Rechteck, 3 px hellgrüner Rahmen, fett
  „GO >>“, 76 px hoch wie der Delve-Ring (`RING_PX`), 2,2-mal so breit.
  #7cf27c auf Schwarz 14,9:1.
- **Weg bei bewusster Bewegung:** mehr als `WACKEL_PX` (3) vom Punkt, an
  dem er erschien, in x oder y („leichtes Zittern beim Klicken ist OK“);
  geprüft alle 20 ms über `QCursor.pos()` — über dem Spiel bekommt der
  Knopf keine Mausereignisse. Weg auch, sobald das Gong-Fenster geht
  (Antwort im Log, 30 s, Skip), und nach spätestens 30 s.
- **Klick wie beim Delve-Ring:** `/kills` beim Drücken, verschwinden beim
  Loslassen — sonst bekäme das Spiel das Loslassen, einen halben Klick.
  Während die Taste gedrückt ist, verschwindet er auch beim Zittern nicht.
  Gesendet über `game_command.send_kills` (nur wenn das Spiel vorne ist,
  keine Umschalttaste gehalten); ein Grund, warum nichts ging, landet in
  der Statusleiste.
- **GGG-Regeln:** von Hand ausgelöst, eine Chat-Nachricht je Klick
  (ggg-api.md). Der Knopf erscheint dort, wo die Maus steht; PoE-VIEW2
  bewegt sie nie. Ohne Spielfenster erscheint er nicht.

Bewusst in Kauf genommen (mit Peter besprochen): In einer neuen Map
klickt man fast sofort zum Laufen, der erste Klick trifft dann „GO >>“
statt den Boden — die Figur bleibt bei diesem einen Klick stehen, und
`/kills` geht hinaus, was die Erinnerung ohnehin will.

Tests in `tests/test_go_button.py`; Gegenprobe der ersten Fassung zwölf
Sabotagen (eine erwies sich als überflüssige Regel und flog raus), der
Karui-Shores-Regel sieben, alle gefangen.

### 4.60 Der Passiv-Baum (`services/passive_tree.py`, `services/tree_history.py`)

Peter, 2026-10-04: "wir könnten mal an den Skill-Points-Tree rangehen" —
und nach dem Vorschlag: "Wir sollten für den Baum auch eine Export-
Funktion integrieren um z.B. eine Einschätzung von dir zur
Skillpunktvergabe holen zu können." Er spielt Ruthless SSF ohne Guide:
"ich muss nehmen, was kommt."

**Woher die Daten kommen.** Den vergebenen Baum liefert
`/character/<name>` seit jeher im Feld `passives` mit (`hashes`,
`hashes_ex`, `mastery_effects`, `jewel_data`, Bandit, Pantheon) — er
wurde bisher weggeworfen. `PoeApiClient.get_character_items` legt ihn
jetzt in `last_trees` ab, `ApiWorker` holt ihn direkt danach ab und
sendet `character_tree_loaded`; die Rückgabe von `get_character_items`
blieb für alle übrigen Aufrufer gleich. Was die Nummern bedeuten,
veröffentlicht GGG in `grindinggear/skilltree-export` (`data.json`,
`ruthless.json`, je 6,6 MB). **Das Repo trägt keine Lizenz** — die
Dateien kommen deshalb wie das Mod-Wissen zur Laufzeit (im selben Job,
`FetchModKnowledgeJob`) und werden eine Woche vorgehalten.

**Ruthless hat einen eigenen Baum** mit gleicher Form, aber 118 Knoten
mit anderen Werten (gemessen 2026-10-04: Aspect of Carnage 25 statt 40 %
more Damage, Unwavering Faith 30 statt 50 %). Für eine Einschätzung
wäre der falsche Baum schlimmer als keiner. Entschieden wird über das
API-Feld `ruthless`; fehlt es, über den Liga-Namen ("SSF R Allflame",
"Ruthless …").

**Der Export ist ein Abschnitt im Charakterbogen** (§4.46), kein eigener
Menüpunkt — Peters Entscheidung. Ob ein Knoten sich lohnt, hängt an
Skill, Waffe und Defensive; die stehen im selben Bogen. Geschrieben für
einen Leser, der den Baum nicht vor sich hat: jeder vergebene große
Knoten mit Werten, Masteries mit dem GEWÄHLTEN Effekt, die kleinen
Knoten zusammengezählt (`summed_stats`: gleich bis auf die Zahlen),
die Jewels, und **"Within reach"** — Notables, Keystones und
Jewel-Sockel bis `REACH_POINTS` = 4 weitere Punkte, mit dem Weg.

`within_reach` ist eine Breitensuche von allen vergebenen Knoten
zugleich, jeder neue Knoten kostet einen Punkt. Nicht betreten werden
Aszendenz-Knoten (eigene Punkte), Masteries (liegen auf keinem Weg) und
fremde Klassen-Starts. Der eigene Start steht nie in `hashes`, ist aber
Quelle — sonst fände ein frischer Charakter gar nichts. Die Klasse
nennt die API als Aszendenz ("Juggernaut"); `Tree.class_starts` kennt
deshalb Klasse UND Aszendenzen. Gegen den echten Baum geprüft: Vom
Marauder-Start liegen Born to Fight und Warrior's Blood fünf Punkte
weit, innerhalb von vier also nichts — richtig so.

**Zeilenumbrüche in Werten** sind bei GGG mal eine zweite Eigenschaft
(Divine Shield), mal ein Umbruch mitten im Satz (Untiring: "…Hits in
the past\n10 seconds is Regenerated…"). Zerlegt hätte das den Satz
zerrissen; `_lines` verbindet mit " / ".

**Punkte:** Der Bogen nennt die vergebenen Punkte und "Level N gives
N−1 points from levels, plus quest rewards". Eine Zahl freier Punkte
steht bewusst nicht da: Die Quest-Punkte meldet die API nicht, und eine
geschätzte Zahl würde für eine Einschätzung als Tatsache gelesen.

**Der Verlauf** (`tree_history`, `passive-trees-<konto>.json`) schreibt
nur bei einer Änderung: andere Knoten, Masteries, Bandit oder Pantheon
legen einen Verlaufseintrag an; Level oder Jewels (`jewel_data`)
schreiben nur den aktuellen Stand fort. Dieselben Knoten in anderer
Reihenfolge sind keine Änderung, ein leeres `passives` (Feld fehlte)
auch nicht — sonst sähe ein Abruf ohne Baum wie ein Komplett-Respec
aus. Höchstens 500 Einträge je Charakter.

**Vorbereitet, nicht gebaut: benannte Konfigurationen.** Peter: "Wir
müssen uns auch eine Möglichkeit überlegen für den Baum verschiedene
Konfigurationen zur Verfügung zu stellen. Das wechseln der Knoten
kostet zwar Gold, aber ist oft die einzige Möglichkeit bestimmte Bosse
zu legen ... eine Konfiguration für maximale Feuerresistenz oder
maximalen Burst-Damage." Das Format lässt neben `current` Platz für
`"configs": {"<name>": …}` ohne Versionssprung. Geplant: speichern,
per Planer-/PoB-Link anlegen, die Respec-Liste "zurücknehmen / nehmen"
zeigen; eine automatische Optimierung auf einen Wert später.

Getestet: `tests/test_passive_tree.py` (Baum lesen, Kanten in beide
Richtungen, Klassen-Starts; Reichweite mit Weg, Grenze, frischer
Charakter, kein Weg durch fremde Starts oder die Aszendenz;
Ruthless-Erkennung; Masteries in beiden Formaten; Summen; Download
beider Bäume, Teil-Download schreibt nichts; Verlauf: einmal,
Level-Aufstieg, Respec, leer, Deckel, Jewel-Tausch, Speichern und
Version; Bogen-Abschnitt mit allen Teilen, ohne Baum, ohne Daten,
fehlende Knoten, Jewels), `tests/test_client.py`,
`tests/test_api_worker.py`, `tests/test_main_window_helpers.py`
(speichert einmal, Liga-Fallback, Export enthält den Baum). Gegenprobe
mit 19 Sabotagen.

#### 4.60.1 Konfigurationen, Verlauf und das Fenster "Passive tree"

Peters Wunsch (§4.60, letzter Absatz) als eigenes Fenster
(`ui/passive_tree_dialog.py`, Rechtsklick "Passive tree…"): links
aktueller Baum, Konfigurationen und Verlauf, rechts der Text zum
Gewählten. Bei einer Konfiguration steht oben die **Respec-Liste
gegenüber dem aktuellen Baum** (`passive_tree.compare`,
`character_sheet.respec_section`), beim Verlauf die Änderung gegenüber
dem Eintrag davor — dieselbe Liste, nur andere Enden.

**Kein eigener Baum-Renderer.** "Open in planner" baut den Link des
offiziellen Planers (`encode_url`) und öffnet ihn im Browser; GGG zeigt
den Baum dort grafisch. Das Format ist das von GGG und PoB (Version 6:
Version, Klasse, Aszendenz, Knoten, Cluster-Knoten, Mastery-Paare
*Effekt, Knoten*), nachgeprüft an PoBs `PassiveSpec.lua` und an zwei
echten Guide-Links von 2023: beide als Slayer gelesen, Keystones und
alle Masteries gültig, Hin- und Rückweg identisch; von 129 Knoten aus
3.22 fehlte im heutigen Baum einer. Zwei Einzelheiten, die man nicht
errät: Im Aszendenz-Byte stehen in Bit 2–3 die Zweit-Aszendenz einer
Liga-Mechanik (Wildwood, 3.23) — nur die unteren zwei Bits zählen; und
ein geteilter Link trägt oft `?accountName=…`, das vor dem Lesen weg
muss (Buchstaben darin überliest Base64, ein "/" darin nicht). **Eine
Ruthless-Form des Links ist nicht belegt** — weder PoB noch die
gesichteten Seiten kennen eine; der Link geht an den normalen Planer,
der dieselben Knoten zeigt, aber die Werte des normalen Baums. Die
Werte im Fenster selbst sind die des Ruthless-Baums.

**Die Werte-Differenz** (`stat_delta`) zählt alle Werte beider Bäume
nach Wortlaut zusammen (§summed_stats) und zieht ab. Vorzeichen: Bei
"+#% to X" ersetzt das der Änderung das der Vorlage; beginnt die Zeile
mit einem Wort ("Regenerate #% of Life"), steht die Änderung an der
Stelle der Zahl ("Regenerate -1% …" — erst so geschrieben, nachdem der
Test "-Regenerate 1%" zeigte). Zeilen ohne Zahl erscheinen als
"gained:"/"lost:". Gewinn oder Verlust entscheidet das Vorzeichen der
ersten Zahl, nicht der Zeilenanfang. **Punkte** zählt nur der normale
Baum: Aszendenz-Wechsel laufen übers Labyrinth, nicht über Gold. Einen
Goldpreis nennt das Fenster nicht — die Formel ist nicht gemessen.

**Gespeichert** wird über `on_change` → `MainWindow._save_trees`; das
Fenster ändert nur das übergebene Dict. Ein neuer Baum vom Server zieht
ein offenes Fenster desselben Charakters nach. Ein Link einer anderen
Klasse wird nur nach Rückfrage übernommen, ein vorhandener Name nur
nach Rückfrage ersetzt.

**Noch nicht gebaut:** eine automatische Optimierung ("höchstens N
Umbauten, möglichst viel Fire Res") und der Goldpreis.

Getestet: `tests/test_passive_tree.py` (Vergleich, Werte-Differenz mit
beiden Vorzeichen-Lagen und Zeilen ohne Zahl; Links: Hin- und Rückweg,
Starts ausgelassen, Version 6 Byte für Byte samt Zweit-Aszendenz,
Versionen 4 und 5, kaputte Links, Anhang mit "/"; Konfigurationen
anlegen, umbenennen, löschen, überleben neue Bäume; Respec-Text; das
Fenster: Liste, Respec und Verlauf, Speichern samt Rückfrage, Import
samt fremder Klasse und kaputtem Link, Umbenennen und Löschen,
Zwischenablage, ohne Baumdaten), `tests/test_character_list.py`
(Menüpunkt), `tests/test_main_window_helpers.py` (richtiger Baum,
Speichern, Nachziehen). Gegenprobe mit 16 Sabotagen; eine hielt zuerst
(Anhang ohne "/"), der Test wurde verschärft. Nativ angesehen.

#### 4.60.2 Themen, Reiter und Link-Gruppen

Peter, 2026-10-05, nach dem ersten echten Export (Level 81: über 100
Einträge "Within reach", 23 Notables in einer Liste): "Wir müssen
unbedingt den Tree übersichtlicher hinbekommen."

**Themen statt einer Liste.** `passive_tree.line_theme` ordnet jede
Wertzeile nach Stichworten ein: Minions zuerst ("Minions have +15% to
all Elemental Resistances" schützt nicht den Spieler), dann Zeilen über
Gegner als Angriff ("Enemies Cursed by you have 50% reduced Life
Regeneration" — vorher landete Last Rites wegen "Life Regeneration" im
Schutz), dann Schutz, Nutzen, Angriff. Ein Knoten nimmt das wichtigste
Thema seiner Zeilen, Schutz vor Minions vor Angriff vor Nutzen: Holy
Dominion zählt wegen der Resistenzen zum Schutz, Retribution wegen
"Minions deal 15%" zu den Minions. Über alle 783 Notables des
Ruthless-Baums bleiben 10 ohne Thema (Valour, Stances, Marks). Grob mit
Absicht — ein falsch einsortierter Knoten steht in der Nachbargruppe,
er verschwindet nicht.

**Im Fenster drei Reiter:** "Respec" (nur, wo es einen Umbau gibt;
der gewählte Reiter bleibt beim Wechsel der Auswahl, §4.60.6), "Overview" (der
Baum nach Themen, ohne Reichweite) und "Within reach" als
`QTreeWidget`: Gruppen Keystones, Jewel-Sockel, dann die Themen, innen
nach Punkten; Spalten Knoten, Punkte, Werte, Weg; ein Suchfeld, in dem
jedes Wort in Name oder Werten vorkommen muss, mit "2 of 29" in der
Gruppenzeile. Der Export und "Copy as text" bleiben Markdown mit
derselben Gliederung.

**Link-Gruppen im Charakterbogen.** Jedes Gem in `socketedItems` nennt
seinen Sockel (`socket`), jeder Sockel seine Gruppe — in Peters Cache
bei allen 474 Gems vorhanden. Der Bogen listet deshalb "Linked (4): A +
B + C + D" bzw. "Alone: …" und die Sockel als "B-B W". Anlass war die
erste Einschätzung: In seinen Handschuhen (W W W) steckte Trap and Mine
Damage Support allein — ohne Link wirkt es nicht, und aus der flachen
Liste war das nicht zu sehen. Fehlt einem Gem Sockel oder Kennung,
bleibt es bei der flachen Liste statt einer halb richtigen Gruppierung.

Getestet: `tests/test_passive_tree.py` (Thema je Zeile in neun Fällen,
Vorrang je Knoten, Abschnitt mit Zählungen und Gruppen, ohne
Reichweite, Reiter nur bei Umbau, Tabelle mit Gruppen, Filter mit
"x of y" und allen Wörtern), `tests/test_character_sheet.py` (Link-
Gruppen, flache Liste ohne Sockel-Nummern). Gegenprobe mit 11
Sabotagen; eine hielt zuerst (Filter mit "irgendein Wort"), der Test
wurde verschärft. Nativ am echten Baum angesehen.

#### 4.60.3 Gesamtwerte, Farbe und Symbole (`ui/tree_report.py`)

Peter, 2026-10-05: "Kannst du beim Baum noch ein bisschen mehr Farbe und
Symbole ins Spiel bringen? Und eine Summary oben mit den Insgesamtwerten,
z.B. 120% increased Damage, +95 max. Life..."

**Einmal gliedern, zweimal ausgeben.** Markdown kann keine Farbe. Der
Bericht entsteht deshalb als Liste von `Block` (Überschrift, Ebene,
Farbschlüssel, Absätze, Zeilen, Spaltenzahl) und wird zu Markdown
(Charakterbogen, "Copy as text": Symbole ja, Farben nein — ein Chat
zeigt sie ohnehin nicht) oder zu HTML (das Fenster). `character_sheet`
reicht nur noch durch.

**Totals** zählt `all_stats` zusammen — kleine Knoten, Notables,
Keystones, Aszendenz und die GEWÄHLTEN Masteries — und gliedert nach
Thema; sie ersetzen den Abschnitt "Small passives, summed". Jewels
zählen nicht mit: Ihre Werte stehen im Jewel-Abschnitt, und Radius-
Jewels ändern die Knoten selbst, das rechnet nur das Spiel. Innerhalb
eines Themas stehen die Werte vorn, nach denen man einen Baum beurteilt
(`_ZUERST`: Minion-Schaden und -Life, Life, Energy Shield,
Resistenzen …), der Rest alphabetisch. Die Minion-Muster stehen in der
Liste zuerst — sonst zog "Golems have 30% increased Maximum Life" vor
"Minions deal 198% increased Damage" (nativ gesehen). Im Fenster drei
Spalten, spaltenweise gefüllt, damit die vorn sortierten Werte links
oben bleiben; die erste Fassung als eine Zeile je Thema war eine
Textwand. Gewinne und Verluste im Respec folgen derselben Rangfolge.

**Farben gerechnet**, je eine Reihe für dunklen und hellen Grund gegen
den echten Grund des Textfelds (`Base`: #2d2d2d / #ffffff): dunkel
5,6–8,1:1, hell 4,9–6,5:1. Im Respec tragen die Knotennamen KEINE
Themenfarbe: Grün und Rot heißen dort Gewinn und Verlust, und ein roter
Angriffsknoten unter "Allocate" las sich wie ein Verlust (nativ
gesehen). Die Reichweiten-Tabelle färbt Gruppenzeile und Knotennamen.

Getestet: `tests/test_passive_tree.py` (Summen über alle Knotenarten
samt Mastery und Rangfolge, drei Spalten; HTML je Modus mit der
richtigen Farbe, auch in der Überschrift; Gewinne nach Rang statt
Alphabet; Einzahl "1 point"). Gegenprobe mit 7 Sabotagen; zwei hielten
zuerst (Alphabet und Rang fielen im Testfall zusammen; die Farbe stand
auch in den Knotennamen), beide Tests verschärft. Nativ am echten Baum
angesehen; den hellen Modus nur gerechnet, nicht angesehen.

#### 4.60.4 Der Baum als Bild (`ui/tree_graph.py`)

Peter, 2026-10-05: "Wieviel Aufwand ist es, den Skilltree analog zum
Original in einem weiteren Tab graphisch darzustellen?" Drei Stufen
vorgeschlagen (schematisch; Original-Grafiken; Konfigurationen per
Klick). Entschieden: Stufe 1 jetzt, Stufe 3 danach, "Stufe 2 benötigen
wir vorerst nicht" — den Original-Look liefert "Open in planner".

**Lage der Knoten** (`passive_tree._place`): Gruppe (x, y) plus
Kreisbahn (Halbmesser aus `constants.orbitRadii`) und Platz darauf;
Winkel im Uhrzeigersinn von oben, `x = gx + sin·r`, `y = gy − cos·r`.
**Die Winkel sind nicht gleichmäßig verteilt:** Bahnen mit 16 Plätzen
nach GGGs README (3.17.0: 0, 30, 45, 60, …), Bahnen mit 40 Plätzen wie
in Path of Building (alle 10° plus die 45°-Lagen). Für die 40er-Bahn
nennt GGG nichts; geprüft am echten Baum: Verbundene Knoten derselben
Gruppe auf Bahn 2/3 und 4 liegen mit der PoB-Tabelle in 106 von 198
Fällen exakt auf einem Strahl, mit gleichmäßigen 9°-Schritten nur in
40 — dort häufen sich 3°-Versätze. Verbindungen auf derselben Bahn
derselben Gruppe sind Bögen (kürzerer Weg; Qt misst gegen den
Uhrzeigersinn ab 3 Uhr), alle anderen Geraden.

**Gezeichnet** wird, was einer Gruppe angehört, außer Aszendenz (liegt
in den Daten weit außerhalb, steht im Overview) und Cluster-
Platzhaltern. Zuerst hieß die Regel "nicht bei 0/0" — ein Knoten genau
im Ursprung wäre weggefallen (im Test gesehen). Echter Baum: 2387
Knoten, 2347 Verbindungen, Aufbau 0,02 s; die Linien liegen in vier
Pfaden statt tausender Einzelstücke, Linien und Ränder sind kosmetisch
(gleich dick bei jedem Zoom).

**Zustände:** nicht vergeben hohl und gedämpft (#7a7a7a dunkel 3,2:1,
hell #7e7e7e 4,1:1 — Grafik braucht 3:1; hell zuerst #8a8a8a, auf den
Klassenbereichen §4.60.5 zu schwach), vergeben gefüllt in der
Themenfarbe, gewählte Masteries in der Farbe ihres Effekts, Start und
Keystones gold. Beim Vergleich (Konfiguration gegen den aktuellen Baum,
Verlaufseintrag gegen den davor) grün nehmen, rot zurücknehmen und
**Unverändertes neutral hell** — mit Themenfarben las sich ein grüner
Schutz-Knoten wie ein neuer (nativ gesehen, dieselbe Lehre wie im
Respec-Text §4.60.3). Ringe: Reichweite (nicht beim Vergleich) und
Suchtreffer (jedes Wort muss passen).

**Tooltip sofort, Klassennamen statt GGG-Namen** (Peter, 2026-10-05: "Der Tooltip erscheint im Skilltree zu langsam" und "Wie kommst du auf Seven?"): Qts Tooltip kommt erst nach rund 0,7 s; das Bild setzt keine Item-Tooltips, sondern zeigt den Text in `mouseMoveEvent` sofort (`tooltip_at`), beim Verschieben nicht. Die Startknoten heißen in GGGs Daten MARAUDER, WITCH … und der Scion "SEVEN"; `parse_tree` setzt den Klassennamen aus `classes` ein.

**Einpassen erst, wenn das Bild sichtbar ist:** Beim Wechsel der Auswahl
ist der Reiter oft verdeckt und hat keine Größe; `fitInView` zoomte dann
ins Leere (nativ gesehen). Der Dialog merkt sich "einpassen fällig" und
holt es beim Wechsel auf den Reiter nach.

Getestet: `tests/test_passive_tree.py` (Winkeltabellen, Lage aus
Gruppe/Bahn/Platz, Bogen gegen Gerade, keine Aszendenz, eigener Start
vergeben, Reichweite und Suche, Vergleich mit allen Zuständen, keine
Ringe beim Vergleich, der Reiter folgt der Auswahl samt Legende).
Gegenprobe mit 9 Sabotagen; zwei hielten zuerst (Reichweite und Suche
mit harmlosen Testfällen), beide Tests verschärft. Nativ am echten Baum
angesehen.

#### 4.60.5 Klassenbereiche und Namen am Rand

Peter, 2026-10-05: "den Hintergrund der jeweiligen Bereiche in
Abhängigkeit der Klasse einem Dunklen Rot (Strength), Blau
(Intelligence) und Grün (Dexterity), die Zwischenbereiche der
Hybridklassen jeweils schraffiert, markieren. Bitte auch außen am Rand
die entsprechenden Bezeichnungen der (Ascendancy) Klasse hinzufügen."

**Welche Farbe:** aus GGGs `classes[].base_str/dex/int` — die höchsten
Grundwerte (`ClassInfo.attributes`): Marauder 32 Str → rot, Duelist
23/23 Str/Dex → gestreift rot/grün, Scion 20/20/20 → keiner. Nicht
fest verdrahtet, damit ein geänderter Baum mitzieht.

**Wo:** Die sechs Startknoten liegen im echten Baum genau auf
60°-Strahlen um die Mitte (Witch 0°, Shadow 60°, Ranger 120°, Duelist
180°, Marauder 240°, Templar 300°). Jeder Bereich reicht von der Mitte
zum vorigen bis zur Mitte zum nächsten Start (`class_areas`), also
±30°; innen frei bis zum halben Abstand der Starts (dort sitzt der
Scion), außen bis zum entferntesten Knoten plus Rand.

**Gemalt** in `drawBackground`, nicht als Szenen-Item — sonst fände
`items()` für Tooltip und Klick die Fläche. Die Streifen (8 Pixel je
Farbe, diagonal) liegen in Bildschirmpixeln: Mit dem Zoom skaliert
wären sie herausgezoomt zu einem Brei verschwommen und hineingezoomt
riesig. Der Ursprung des Musters ist die Baummitte, damit die Streifen
beim Verschieben mitwandern statt stillzustehen.

**Farben gerechnet** (Knoten liegen jetzt auf der Tönung, nicht mehr auf
dem Grund): dunkel Str #401f1f, Int #1d2945, Dex #1c3622 — gedämpfte
Knoten darauf ab 3,06:1, Farbiges ab 5,3:1, ΔE2000 zum Grund 14–16.
Hell #fce6e6/#e4ebfc/#e1f5e5; dafür mussten das Grau der gedämpften
Knoten (#8a8a8a → #7e7e7e) und das Gelb des Suchrings (#b8860b →
#9a7000) dunkler werden, sonst unter 3:1. Danach hell ab 3,40:1.

**Namen am Rand:** je Bereich Klasse (groß) und darunter ihre
Aszendenzen, die eigene Klasse und Aszendenz gold
(`own_class` aus `class_ids`). Die Schrift zoomt nicht mit
(`ItemIgnoresTransformations`); deshalb wird der Kasten in Pixeln nach
außen geschoben, bis seine Kante den Randpunkt berührt. Voll zu sehen
ist die Beschriftung erst herausgezoomt — beim Einpassen auf den
eigenen Teil liegt sie außerhalb, das ist so gewollt.

Getestet: Attribute je Klasse, Bereichsgrenzen samt freier Mitte, das
gemalte Pixel (rein blau, rein grün, gestreift beide, Mitte ungetönt),
Beschriftung mit Gold nur bei der eigenen Aszendenz, nicht mitzoomend,
außen am Rand. Gegenprobe mit 9 Sabotagen, alle gefangen. Nativ dunkel
angesehen; hell nur gerechnet.

#### 4.60.6 Konfigurationen per Klick (Stufe 3)

Peter hatte Stufe 3 (§4.60.4) befürwortet: "Klick nimmt einen Knoten
samt kürzestem Weg, Rechtsklick nimmt ihn zurück".

**Regeln** (`passive_tree`, reine Funktionen, jede liefert ein NEUES
`passives`, Jewels/Bandit/Pantheon werden mitgenommen):

- `path_to`: Breitensuche vom vergebenen Baum plus eigenem Start zum
  Ziel, gesperrt wie bei der Reichweite (Aszendenz, Masteries, fremde
  Starts). **Masteries sperren ist nötig:** 315 von 353 Masteries haben
  in GGGs Daten Verbindungen; ohne Sperre kürzten Wege durch sie ab
  (Test mit verbundener Mastery, erst danach fiel die Sabotage auf).
- `cut_off` (Rechtsklick): der Knoten **und alles, was danach keinen
  Weg mehr zum Start hat** — abweichend vom ursprünglichen Vorschlag
  ("nur, wenn nichts abgeschnitten wird"), weil man sonst einen Ast
  Blatt für Blatt abbauen müsste; so macht es auch der offizielle
  Planer, Undo fängt Versehen auf, und der Tooltip nennt die Zahl
  vorher ("Right-click: refund (5 points)"). Aszendenz bleibt
  unberührt.
- Masteries: wählbar mit einem vergebenen **Notable** ihrer Gruppe
  (`mastery_allowed`; so bei allen sechs Masteries in Peters Baum),
  jeder Effekt nur einmal je Baum — gleichnamige Masteries teilen sich
  in GGGs Daten die Effekt-Kennungen. Fällt das letzte Notable weg,
  fällt die Mastery mit.
- `main_points`: Punkte im Hauptbaum (ohne Start und Aszendenz; Cluster-
  Knoten aus `hashes_ex` zählen nicht mit).

**Verbrauchte Punkte im Tree-Reiter** (Peter, 2026-10-08: "eine Anzeige
der aktuell verbrauchten Skillpoints"): eine eigene Zeile über dem
Bild, `tree_report.points_text` — "Points used: 101 (3 in cluster
jewels) · max 113 at level 90 · ascendancy 8". Anders als `main_points` zählen hier die Cluster-Knoten
mit, denn im Spiel kostet jeder einen Punkt; Starts (auch der
Aszendenz-Start) kosten keinen. Bei Konfiguration und Entwurf steht der
aktuelle Baum dahinter, wo er abweicht ("…, current tree 98"); beim
Verlauf nicht — dort ist der Vergleich der Eintrag davor.

Der **Höchstwert** (`passive_tree.max_points`, Peter: "ja, zeig das an")
ist Level − 1 plus alle Quest-Punkte: **24, wenn alle drei Banditen
getötet wurden, sonst 23** (poewiki.net "Passive skill": "23 points
from quests, and 1 optional point from the quest Deal with the Bandits
if all three Bandit Lords were killed"; Level 100 ergibt die bekannten
123). Ob jede Quest
erledigt ist, meldet die API nicht — daher "max". Den Banditen aber
schon: `bandit_choice` ist "Eramir" (alle getötet) oder der Name dessen,
dem man geholfen hat. Peter: In Ruthless holt man den Banditen-Punkt
meist nicht — die Wahl deckt das ab.

Zuerst stand hier 22 + 2 (Fandom-Wiki und Leitfäden: "22 Punkte, plus
2 von Eramir" — veraltet: Seit 3.23 ist einer der beiden Banditen-Punkte
zu "Through Sacred Ground" gewandert, so die Versionsgeschichte auf
poewiki.net). Maßgeblich ist poewiki.net (Peter: "der Goldstandard"),
nicht das Fandom-Wiki; poewiki.net blockt Abrufe per Bot-Schutz, der
Rohtext kommt über `index.php?title=…&action=raw`. Peters Bild zeigte dann "Points used: 103 ·
max 102 at level 81" (Peter: "Überprüfe das mit den Banditen nochmal").
Seine drei echten Bäume nutzen genau Level − 1 + 23 bzw. + 24: Level 81
Ruthless mit Alira 103, Level 91 Standard mit Kraityn 113, Level 100
mit Eramir 107 + 16 Cluster-Knoten = 123. Helfen kostet also einen
Punkt, nicht zwei — in Standard wie Ruthless. Lehre: Eine Zahl aus
Leitfäden gegen die echten Daten prüfen, bevor sie angezeigt wird; hier
lagen sie im Cache bereit. Level und Bandit stammen beim Verlauf aus dem
Eintrag, sonst vom Charakter heute (gebaut wird auf dem heutigen Level,
wie beim Goldpreis).

Die Zeile stand zuerst rechts neben dem Suchfeld; mit dem Höchstwert
wäre das Suchfeld nativ unter 168 px geschrumpft. Jetzt eigene Zeile:
der längste Text 539 px bei 711 px Platz (1000 px Fenster).

**Der Entwurf ist ein Listeneintrag** ("✎ Unsaved changes", Schlüssel
`DRAFT`), nicht ein Sonderzustand des Bildes: Dadurch zeigen Respec,
Overview, Within reach, "Open in planner" und "Copy link" ihn ohne
eigenen Code. Er lebt nur im Fenster; gespeichert wird er als
Konfiguration mit `source="edited"` ("Save as…", oder "Save to “X”",
wenn er aus der Konfiguration X entstand). Ein Klick aus einem anderen
Eintrag heraus fragt, bevor er einen bestehenden Entwurf ersetzt;
Schließen (Esc, ×) fragt ebenso.

**Im Bild bleiben:** Anfangs sprang das Fenster bei der Wahl einer
Konfiguration zum Reiter Respec. Peter (2026-10-08): "Beim Wechseln
eines Trees wird auf den Respec-Reiter gewechselt statt auf dem Tree zu
bleiben." Jetzt bleibt der gewählte Reiter immer; nur wenn der
Respec-Reiter verschwindet (Current tree), übernimmt "Overview".

**Ausschnitt und Zoom bleiben.** Anfangs passte jede neue Auswahl das
Bild auf den vergebenen Teil ein (`fit_allocated`). Das störte zweimal
(Peter, 2026-10-08): Der erste Klick wechselt die Auswahl auf den
Entwurf und zoomte damit um — beim Rechtsklick sichtbar, weil das
Zurücknehmen den vergebenen Teil schrumpfen lässt. Und beim Wechsel
zwischen Konfigurationen soll man "sofort sehen, was hinzukommt und
weggenommen wird". Jetzt passt das Fenster nur beim ersten Zeigen ein
(`_graph_fitted`); danach bleibt der Ausschnitt bei Klick, Undo,
Verwerfen und jeder Auswahl in der Liste. Das Einpassen wartet weiter,
bis der Reiter sichtbar ist (`_graph_fit_pending`).

**Undo reicht bis zum Ausgangsbaum.** Der erste Klick legte anfangs
keinen Rückschritt an, Undo war danach gesperrt (Peter, 2026-10-08).
Jetzt kommt auch der Ausgangsbaum auf den Stapel; nimmt Undo den
letzten Schritt zurück, verschwindet der Entwurf ohne Rückfrage und
das vorher Gewählte ist wieder ausgewählt — ein Entwurf ohne Änderung
würde sonst beim Schließen nachfragen.

**Klick oder Verschieben:** Ziehen verschiebt das Bild; als Klick gilt
nur, was sich zwischen Drücken und Loslassen höchstens 4 Pixel bewegt.

**Zeiger und Hover** (Peter: "Bitte noch unbedingt den Cursor ändern
wenn der Mauscursor über der Node ist und evtl auch die Node hovern"):
über einem Knoten Hand mit Zeigefinger, wenn ein Klick etwas tut,
"verboten", wenn nicht (nicht erreichbar, Mastery ohne Notable), dazu
ein weißer (hell: schwarzer) Ring außerhalb von Reichweiten- und
Suchring. Daneben die offene Hand fürs Verschieben — nicht der Pfeil,
den `unsetCursor` brächte. Das Verschieben setzt den Zeiger beim
Loslassen selbst zurück; nach einem Klick wird der Knoten darum neu
"gehovert". Die Klick-Info (Wegsuche) wird je Knoten einmal gerechnet,
nicht bei jeder Mausbewegung, und nach jedem `show_tree` verworfen —
sonst stünde nach dem Klick noch "allocate" am Knoten. Gegenprobe mit
7 Sabotagen; eine hielt zuerst (der Test fragte einen zweiten Knoten
ab und überschrieb damit den Zwischenspeicher), Test umgestellt.

**Tooltip umbrechen, ID, Strg+C** (Peter: "Einige sind zu lang, da
müssten wir den Text umbrechen. Gibt es auch eine Möglichkeit,
eindeutige IDs den Knoten zuzuordnen? Und den Namen und/oder die ID per
Strg+C zu kopieren?"): Ein Qt-Tooltip in reinem Text bricht nicht um —
Wind Dancer stand in einer Zeile über die halbe Bildschirmbreite. Die
Werte werden nach 70 Zeichen umbrochen (`TOOLTIP_BREITE`), ohne
Einrückung der Folgezeilen: Qt stellte die führenden Leerzeichen nur in
der ersten Folgezeile dar (nativ gesehen). **Eindeutige IDs gibt es
schon:** GGGs Knotennummer (`skill`, hier `Node.id`), dieselbe, die der
Planer-Link und Path of Building verwenden — sie steht jetzt im Tooltip.
Strg+C kopiert vom Knoten unter der Maus "Name (ID n)", Strg+Umschalt+C
dazu die Werte. Damit die Tasten im Bild ankommen und nicht im Suchfeld,
holt sich das Bild den Fokus, sobald die Maus hineinfährt. Ohne Knoten
unter der Maus bleibt die Zwischenablage unberührt. Gegenprobe mit 6
Sabotagen, alle gefangen.

**Tooltip bleibt stehen** (Peter, 2026-10-07: "Können wir die
Anzeigedauer des Tooltips bei den Nodes auf unendlich stellen?"): Qt
blendet nach 10 s aus (plus 40 ms je Zeichen über 100). `showText`
bekommt `TOOLTIP_MS` = 2³¹−1 ms mit, den größten Wert, den Qt annimmt;
weg ist der Tooltip, wenn die Maus den Knoten verlässt. **Gemessen ohne
echte Maus** (offscreen): Standard 10,0 s, 5.000 ms → 5,0 s,
`TOOLTIP_MS` nach 40 s noch sichtbar. Nativ auf Peters Desktop streuten
die Zeiten zwischen 0,4 und 40 s, unabhängig vom Wert — jede echte
Mausbewegung oder ein Fensterwechsel blendet Qt-Tooltips aus. Das ist
gewollt, macht die Dauer dort aber unmessbar.

Die eigentliche Ursache fand Peter: "Wenn es aktiv ist und ich geh
drüber verschwindet der Tooltip nach 1s", im inaktiven Fenster nicht.
Qt schickt nur im aktiven Fenster nach ~0,7 s Ruhe ein eigenes
`QEvent.ToolTip`; die Szene suchte einen Item-Tooltip, fand keinen und
blendete mit leerem Text unseren aus (Qt wartet dabei noch 0,3 s).
`TreeGraph.viewportEvent` schluckt das Ereignis jetzt. FALLSTRICKE #98.

**Mastery-Effekte im Tooltip** (Peter, 2026-10-07: "Bei den Masterys
sollten wir zumindest hinschreiben was möglich ist zum Planen"): Der
Tooltip einer Mastery listet ihre Effekte aus GGGs Daten — "Choose one:"
solange keiner gewählt ist, sonst "Effects:" mit ✓ am gewählten. Ein
Effekt, der schon in einer anderen Mastery des gezeigten Baums steckt,
trägt "(taken in another mastery)" (jeder nur einmal je Baum;
gleichnamige Masteries teilen sich die Kennungen, §4.60.6). Grundlage
ist die Wahl im gezeigten Baum (`TreeGraph.choices`, aus `show_tree`) —
beim Entwurf also die Wahl des Entwurfs. Strg+Umschalt+C kopiert die
Liste ungebrochen mit. Gegenprobe mit 5 Sabotagen, alle gefangen.

**ID in der Suche** (Peter: "Wir könnten noch die ID in die Suche
integrieren"): Ein Suchwort passt, wenn es im Namen oder in den Werten
vorkommt **oder genau die Knoten-ID ist** — nicht ein Teilstück davon
("1123" findet Wind Dancer 11239 nicht; als Teilstück hätten Zahlen
quer durch den Baum getroffen). Eine Zahl kann darum beides treffen:
"10" findet Knoten 10 und jeden mit "+10" im Text. Besteht die Suche
aus genau einer ID, springt das Bild dorthin — nur beim Tippen
(`highlight(..., center=True)`), nicht beim Neuzeichnen nach einem
Klick, sonst risse jeder Klick die Ansicht zur Suche zurück. Gegenprobe
mit 5 Sabotagen; eine hielt zuerst (ID als Teilstück — die kleinen
Test-IDs unterschieden es nicht), Test verschärft.

Gemessen am echten Baum: ein Klick samt Neuaufbau aller Reiter rund
80 ms. Getestet: Wege und Sperren, Abschneiden ohne Aszendenz,
Masteries (Notable, Effekt nur einmal, fällt mit), Entwurf → Speichern
und Überschreiben, Undo, Fragen vor Verlust, Klick gegen Ziehen.
Gegenprobe mit 14 Sabotagen; eine hielt zuerst (Masteries begehbar —
die Test-Mastery hatte keine Verbindung), Test verschärft.


#### 4.60.7 Was ein Respec an Gold kostet

Peter, 2026-10-06: "Goldpreis eines Respecs bekommen wir bestimmt über
die Patchnotes oder aus dem Netz". Die Patchnotes nennen keine Zahlen,
Artikel nur einen Richtwert (Level 90: 8.450 Gold je Punkt). Die Tabelle
stammt aus GGGs Spieldaten (`VillageBalancePerLevelShared.dat`, Spalte
`GoldRespec`), übernommen aus Path of Building (`src/Data/Misc.lua`,
`data.goldRespecPrices`) — ein Wert je Charakterlevel 1–100, maschinell
gegen PoB abgeglichen, der Richtwert stimmt. Das PoE-Wiki blockt
automatische Abrufe.

**Regel** (wie PoB, `TreeTab.lua`): Gold = Punkte im Hauptbaum ×
Tabellenpreis + Aszendenz-Punkte × Tabellenpreis × 5, nach dem Level
zum Zeitpunkt des Zurücknehmens. Das Fenster rechnet deshalb bei
Konfigurationen und Entwürfen mit dem **heutigen** Level und zeigt beim
Verlauf keinen Preis (der Umbau liegt zurück). Nur Nehmen kostet nichts.

**Im Spiel gemessen** (Peter, 2026-12-22, Covens, Charakter auf Level 89):
7.766 Gold je Punkt, "Refund all" 862.026 Gold. Das ist der
Tabellenwert für Level 89, und der Cache zeigt 111 Punkte im Hauptbaum
plus 8 in der Aszendenz: 111 × 7.766 = 862.026 genau. "Refund all"
nimmt also nur den Hauptbaum zurück, die Aszendenz bleibt stehen.

**Nicht belegt** und deshalb so gekennzeichnet: was der Wechsel eines
Mastery-Effekts kostet ("mastery changes not priced"), ob Ruthless
dieselbe Tabelle nutzt und ob Aszendenz-Punkte wirklich das Fünffache
kosten. Jedes davon ließe sich mit einem einzigen Respec im Spiel
nachprüfen.

Getestet: Tabelle (Länge, Stichproben, steigt nie), Aszendenz fünffach,
Text mit und ohne Level, kein Preis ohne Rücknahme, Hinweis bei
Mastery-Wechsel, Fenster: Konfiguration und Entwurf mit Preis, Verlauf
ohne. Gegenprobe mit 7 Sabotagen; zwei hielten zuerst — eine prüfte
eine überflüssige Bedingung (entfernt), eine einen Verlaufsschritt ohne
Rücknahme (Test verschärft).


#### 4.60.8 Die Aszendenzen im Bild

Peter, 2026-10-07: "Und die Ascendancy Skills fehlen, oder?" Zur Wahl
standen (1) nur die eigene Aszendenz zeigen und (2) sie zusätzlich per
Klick planen (eigener Zähler, 8 Punkte). Peter, 2026-10-08: "wir machen
vorerst nur 1." Nachdem die eigene stand: "kannst du die anderen
Ascendancys auch der anderen Klassen analog dazu einbauen? lediglich
als Information?" — also alle 21 Aszendenzen der Klassen (7 × 3).
Nicht gezeichnet werden die 16 Bloodline-/Liga-Aszendenzen ohne Klasse
(in GGGs Daten "Abyssal", "Farrul", "Warlock" …): Sie gehören zu
keinem Bereich, und gefragt war nach denen der Klassen.

**Wo sie liegen.** In GGGs Daten sind die Aszendenzen kleine Inseln
(halber Durchmesser höchstens 632 Einheiten, Ascendant; im Mittel rund
490) — und zwar bei Radius ~10.600, also mitten über dem Hauptbaum
(Necromancer um (1655, −10501)). In ihrer echten Lage gezeichnet,
lägen sie auf fremden Knoten; deshalb fehlten sie bisher ganz.
`TreeGraph._build_ascendancies` (einmal je Baum, in `set_tree`)
verschiebt jede Insel als Ganzes (Form unverändert) nach außen vor den
Bereich ihrer Klasse: Mitte bei Radius `aussen + ASC_ABSTAND + halber
Durchmesser`, die drei einer Klasse `ASC_SPREIZUNG` = 10° auseinander
(bei Radius ~11.800 rund 2.000 Einheiten — die größte Scheibe misst
gut 1.400). Reihenfolge wie die Namen in der Beschriftung, von links
gelesen; unten im Bild (cos w < 0) läuft der Winkel von rechts nach
links, dort andersherum. Der Scion hat keinen Bereich (er sitzt in der
Mitte); seine Inseln stehen um 30°, zwischen Witch und Shadow
(`ASC_WINKEL_OHNE_BEREICH`), und er bekommt dafür eine eigene
Beschriftung. Die Beschriftungen rücken hinter die Inseln ihrer Klasse
— sie wachsen in Bildschirmpixeln nach außen (§4.60.5), überdecken sie
also bei keinem Zoom. Ausnahme: Die schräge Scion-Beschriftung ragte in
der Gesamtansicht seitlich über die Ascendant-Insel (nativ gesehen) und
steht deshalb weiter draußen (`ASC_ABSTAND_SCHRAEG`).

Hinter jeder Insel eine Scheibe in der Tönung ihrer Klasse
(`AscIsland.disc`, gemalt in `drawBackground` wie die Bereiche; Scion
ohne Tönung). Die eigene ist golden umrandet, wie ihr Name in der
Beschriftung. Gerechnet: Gold gegen Tönung dunkel ≥ 7,7:1, hell
≥ 4,1:1 (Grafik braucht 3:1).

**Lage im Bild ≠ Lage in den Daten.** Die verschobenen Knoten stehen in
`_moved` (Kopien mit neuen x/y/gx/gy, damit auch die Bögen auf den
Kreisbahnen stimmen); `_lage(h)` gibt sie für Hover- und Suchringe
zurück. Wer künftig an einem Knoten etwas zeichnet, muss `_lage`
benutzen, nicht `tree.nodes[h]` — beide Ringe lagen sonst an der alten
Stelle über dem Hauptbaum (Gegenprobe).

**Zustand.** Fremde Aszendenzen sind nie vergeben, also hohl — reine
Information, mit Tooltip und Suche. Bei der eigenen gilt der
Aszendenz-Start als vergeben (er steht nie in `hashes`, in Peters
Bäumen nur kleine und Notables), wie der Klassenstart, sonst hinge die
Insel in der Luft. Vergeben, Vergleich (grün/rot beim Umbau), Suche und
Tooltip ("Mistress of Sacrifice (Necromancer, Notable)", "Necromancer
(Ascendancy start)") laufen über dieselben Wege wie im Hauptbaum.
`fit_allocated` schließt die eigene Insel ein, sie ist vergeben.

**Nicht planbar** (Variante 1): Ein Klick auf einen Aszendenz-Knoten
ändert nichts; der Tooltip sagt "Ascendancy: shown only, plan it in the
official planner", der Zeiger zeigt "verboten". Die Wegsuche
(`path_to`) sperrt die Aszendenz ohnehin; die Sperre im Dialog
(`_on_node_clicked`) verhindert vor allem, dass ein Rechtsklick eine
vergebene Aszendenz über `cut_off` zurücknimmt. Variante 2 bräuchte
eigene Wegsuche ab dem Aszendenz-Start und einen Zähler bis 8.

Nativ angesehen an GGGs echtem Baum (Necromancer, Ascendant): alle 21
Inseln, 404 Knoten mehr in der Szene. Getestet: Lage außen in
Klassenrichtung, Form, Lesereihenfolge oben und unten, Bloodlines
nicht, nur der eigene Start vergeben, Linien, Scheiben und Goldrand
gemalt (Pixel), Beschriftungen dahinter, Scion-Richtung und
-Beschriftung, Tooltip, Ringe an der neuen Lage, Klicks ohne Wirkung.
Gegenprobe zuerst (nur eigene) mit 14 Sabotagen — drei hielten
(Linien, Scheibe, Klick-Sperre), Tests verschärft —, für alle Inseln
mit 17, alle gefangen.


#### 4.60.9 Bäume aus Path-of-Building-Builds (Code, pobb.in)

Peter, 2026-10-08, mit Pohx' geschriebenem Build-Guide offen: Der
verweist auf https://pobb.in/KMJMGblyFcI7, "dort haben wir 9
verschiedene Trees und einen Info-Tree. Evtl. sollten wir die pobb.in
Unterstützung hinzufügen." Bis dahin las "Import link…" nur einzelne
Baum-Links (Planer, PoB-Baum-Link).

**Format.** Ein PoB-Code ist das Build-XML, zlib-gepackt, URL-sicher
Base64. pobb.in liefert ihn unter `<id>/raw`, pastebin unter
`raw/<id>` (`pob_import.remote_url`). Im XML steht je Baum ein
`<Spec title=… classId ascendClassId nodes masteryEffects>` — und PoB
schreibt die Planer-URL des Baums als `<URL>` mit. Die liest
`passive_tree.decode_url` schon, samt Masteries und Cluster-Knoten;
`pob_import` braucht also keinen eigenen Baum-Leser. Fehlt die URL,
baut `_spec_link` den Baum aus den Attributen (`masteryEffects` als
`{Knoten,Effekt}`, Cluster-Knoten über 65536). An Pohx' Build geprüft:
beide Wege gleich, bis auf die Startknoten, die PoB in `nodes`
mitführt — harmlos, Starts zählt nirgends etwas mit.
`<Tree activeSpec>` markiert den in PoB aktiven Baum.

**Titel** tragen PoB-Farbcodes ("Lvl 90 ^2Going Block Based ^7{6}"):
`clean_title` streicht `^0`–`^9` und `^xRRGGBB` und fasst Leerraum
zusammen. Sie werden die Namen der Konfigurationen.

**Ablauf im Fenster** (Knopf jetzt "Import…"): erst pobb.in/pastebin
(Abruf mit Sanduhr, im Vordergrund — 47 KB, vom Nutzer ausgelöst), dann
Baum-Link, zuletzt PoB-Code. Ein Baum: wie bisher nach dem Namen
fragen, Titel als Vorschlag. Mehrere: Auswahlfenster mit Häkchen, je
Zeile Titel, Klasse, Punkte (wie "Points used", §4.60.6) und "(active
in Path of Building)"; vorgewählt sind alle mit Punkten — der Info-Baum
("CHECK POB NOTES", nur der Start) nicht. Fremde Klasse: eine Frage für
alle. Schon vorhandene Namen: eine Frage für alle; gleiche Titel im
Build werden "Titel (2)". Herkunft `source="pob"`.

**Sicherheit.** Entpackt wird höchstens `MAX_XML` = 20 MB (Pohx' Build:
270 KB) — Schutz vor einer zlib-Bombe. XML liest `xml.etree`; das
mitgelieferte expat begrenzt Entity-Expansion seit 2.4.1. Netz nur auf
Wunsch, mit eigenem User-Agent `PoE-VIEW2/<Version> (+Repo)` ohne
Kontaktadresse (die gehört in den GGG-Kopf, §config.user_agent).
Die Autouse-Fixture ersetzt `pob_import._http` durch einen Client, der
jeden Abruf ablehnt; Tests reichen einen MockTransport herein.

Getestet: Code mit Titeln, aktivem Baum, Umbrüchen; Ersatzweg aus den
Attributen; Müll, fremde Wurzel, kein Baum, Bombe; welche Links geholt
werden (auch `pobb.in.evil.example` nicht); Abruf, 404, kein Netz;
Mehrfach-Import, Vorwahl, Namen, Klasse; pobb.in von Ende zu Ende.
Einmal echt gegen pobb.in geholt (Pohx: 10 Bäume, aktiv "Lvl 01-30").
Nativ gesehen: Mit fester Höhe war im Auswahlfenster der zehnte Baum
abgeschnitten, jetzt richtet sich die Höhe nach der Zahl. Gegenprobe
mit 15 Sabotagen, alle gefangen — eine ließ den Lauf zuerst hängen
(FALLSTRICKE #99).


#### 4.60.10 Rechtsklick-Menü und Tastenkürzel

Peter, 2026-10-08, nach dem ersten Import von Pohx' zehn Bäumen:
"Folgende QoL wären für die Configurations noch gut: Rechtsklick-Menüs
und Shortcuts."

**Eine QAction je Handlung** (`_build_actions`): Menü, Kürzel und Knopf
lösen dieselbe Methode aus; im Menü steht das Kürzel daneben, die
Knöpfe nennen es im Tooltip. Die Handler prüfen selbst, ob sie gerade
passen (Umbenennen nur bei einer Konfiguration usw.); `act_undo`,
`act_import` und `act_paste` werden in `_show_selected` mit den Knöpfen
an- und abgeschaltet — zuerst schaltete das Menü Undo ab, und Strg+Z
blieb aus, bis es wieder aufging (beim Lesen gefunden).

| Kürzel | Handlung | wo |
|---|---|---|
| Strg+S | Entwurf aus Konfiguration X → nach X, sonst "Save as…" | Fenster |
| Strg+Umschalt+S | Save as… (Entwurf bzw. aktueller Baum) | Fenster |
| Strg+Z | Undo im Entwurf | Fenster |
| Strg+I | Import… (Feld mit der Zwischenablage vorbelegt) | Fenster |
| Strg+D | Duplicate… / Save as configuration… (Verlauf) | Fenster |
| Strg+O / Strg+L | Open in planner / Copy link | Fenster |
| Strg+F | Suchfeld über dem Bild; im Reiter "Within reach" dessen Filter | Fenster |
| Strg+1 … 4 | Reiter (ein ausgeblendeter Respec bleibt aus) | Fenster |
| F2 / Entf | Rename… / Delete | Liste |
| Strg+C | Copy as text | Liste |
| Strg+V | Import aus der Zwischenablage, ohne Textfeld | Liste |
| Enter, Doppelklick | zum Reiter "Tree" | Liste |

**Warum manche nur in der Liste:** Entf, Strg+C und Strg+V brauchen
die Suchfelder für Text, und im Bild kopiert Strg+C den Knoten unter
der Maus (§4.60.6). Ein fensterweites Kürzel ginge vor — Qt fragt
Kürzel vor dem `keyPressEvent` des Widgets ab. Die übrigen kollidieren
mit nichts: `QLineEdit` meldet für Strg+Z/Strg+C/Strg+V selbst
"ShortcutOverride" an und behält sie.

**Das Menü** (`_context_actions`, testbar ohne es zu öffnen): bei einer
Konfiguration Show tree, Rename, Duplicate, Delete; bei aktuellem Baum
und Verlauf Show tree und Save as configuration; beim Entwurf Save to
“X”, Save as, Undo, Discard; dazu Planer, Link, Text, und immer
Import.

**Rechtsklick wählt nicht aus.** Zuerst tat er es (Windows-üblich), und
das Bild rechts wechselte mit. Peter, 2026-10-08: "Wenn ich auf eine
Config rechtsklicke wird diese automatisch ausgewählt - Bug?" — und:
"Wenn wir es rausnehmen, kann ich z.B. eine andere Config exportieren,
löschen, ... ohne den Fokus des aktuellen Trees zu verlieren. Deine
Entscheidung." Jetzt schluckt `_EntryList.mousePressEvent` die rechte
Taste; das Menü wirkt auf den Eintrag unter der Maus (`_menu_keys`,
gelesen über `_targets()`/`_target()`), der solange getönt ist. "Show
tree" wählt ihn dann aus und zeigt das Bild. Nach einer Handlung bleibt
die Auswahl (`_after`), außer sie galt dem Gewählten selbst. Die
Tönung wird über den Schlüssel zurückgesetzt, nicht über das Item:
Löschen und Umbenennen bauen die Liste neu (im Test als "Internal C++
object already deleted" aufgefallen).

**Mehrfachauswahl** (Strg-/Umschalt-Klick, `ExtendedSelection`; Idee 1
nach dem Pohx-Import mit zehn Konfigurationen): Entf bzw. "Delete"
löscht alle gewählten Konfigurationen nach einer Frage mit ihren
Namen; aktueller Baum und Verlauf in der Auswahl bleiben. Ein
Rechtsklick auf einen Eintrag der Auswahl gilt für alle, einer außerhalb
nur für ihn. Gezeigt wird immer der aktuelle Eintrag.

**Menüs öffnet `_exec_menu`**, nicht `QMenu.exec` direkt: Bei PySide6
lässt sich `QMenu.exec` an der Klasse nicht ersetzen (die statische
Überladung gleichen Namens geht vor, der Ersatz wird still übergangen),
und ein echtes Menü wartet offscreen ewig — der Testlauf hing zweimal
(FALLSTRICKE #99). `test_stash_tree.py` umgeht es aus demselben Grund
mit einem Ersatz-QMenu.

**Duplicate** speichert den gewählten Eintrag unter neuem Namen
(Vorschlag "Fire (copy)" bzw. "Level 29 tree" beim Verlauf, mit dessen
Level; `source="copy"`). Beim aktuellen Baum ist es "Save current as…".

**Zwischenablage:** Was nach pobb.in/pastebin, Planer-Link oder Code
(≥ 40 Zeichen Base64) aussieht, steht schon im Import-Feld
(`_clipboard_import_text`); Strg+V in der Liste importiert es direkt —
bei einem Baum bleibt nur die Namensfrage.

Getestet mit echten Tastendrücken (offscreen lösen Kürzel aus, wenn
das Fenster aktiv ist): F2/Entf in der Liste, Entf im Suchfeld löscht
Text, Strg+C in Liste und Bild, Strg+Z/S/F/2, Strg+V. Nativ angesehen:
das Menü einer Konfiguration. Gegenprobe mit 12 Sabotagen, alle
gefangen.


#### 4.60.11 Zwei Bäume miteinander vergleichen

Idee 2 aus der QoL-Runde (Peter, 2026-10-08: "da nehmen wir thematisch
einfach die Ideen noch dazu"): Nach dem Import von Pohx' Levelabschnitten
will man sehen, was von "Lvl 61-80" auf "Lvl 81-90" umzubauen ist — nicht
nur, was vom aktuellen Baum aus.

Über den Reitern steht **"Compare with:"** (`compare_box`): "Automatic"
(wie bisher — Konfiguration und Entwurf gegen den aktuellen Baum,
Verlauf gegen den Eintrag davor), "Current tree", alle Konfigurationen,
der Verlauf. `_base(key)` ist die einzige Stelle, die das entscheidet;
Respec-Liste (`_respec_blocks`, Titel "Respec: Lvl 61-80 {4} → Lvl
81-90 {5}"), Bild (grün/rot) und Punkte-Zeile ("…, Lvl 41-60 4")
fragen sie. Mit einer gewählten Basis gibt es einen Goldpreis auf dem
heutigen Level (umgebaut wird jetzt); "the tree before" im Verlauf
bleibt ohne Preis und ohne Nennung in der Punkte-Zeile. Ist die Basis
der gezeigte Eintrag selbst, gilt "Automatic"; gibt es sie nicht mehr
(gelöscht), springt die Auswahl auf "Automatic". Auch der aktuelle Baum
lässt sich gegen eine Konfiguration zeigen (dann mit Respec-Reiter).
Rechtsklick auf einen anderen Eintrag: "Compare with this".

Die Schlüssel der Auswahl stehen in einer eigenen Liste
(`_compare_keys`), nicht als Daten im QComboBox: `findData` vergleicht
Python-Objekte im QVariant über ihre **Identität** — ein gleiches, aber
neu gebautes Tupel ergab -1 (gemessen; eine erste Probe mit zweimal
demselben Tupel-Literal täuschte, Python legt Konstanten nur einmal an).

**Nebenbei, nativ gesehen:** Konfigurationen sortieren jetzt nach Zahlen
(`config_order`): "Lvl 31-40" vor "Lvl 100", vorher alphabetisch
durcheinander. In der Respec-Liste stand bei Knoten ohne Werte "(jewel
socket) — —" und bei kleinen Aszendenz-Knoten "(ascendancy )"; beides
behoben.

Getestet: Einträge der Auswahl, Vergleich zweier Konfigurationen
(Respec, Gold, Basis des Bildes per Spion — der Testbaum hat keine
Lage, also keine gezeichneten Knoten —, Punkte), Selbstvergleich,
aktueller Baum gegen Konfiguration, gelöschte Basis, Verlauf automatisch
und gewählt, Menü. Nativ angesehen mit Pohx' Bäumen. Gegenprobe mit 11
Sabotagen für den Vergleich und 3 für die Kleinigkeiten, alle gefangen.


#### 4.60.12 Gruppen nach Build

Idee 3: Die zehn Bäume eines importierten Builds stehen unter einer
aufklappbaren Überschrift, nicht alphabetisch zwischen den eigenen.

**Gespeichert** als optionales Feld `"group"` der Konfiguration
(`tree_history.save_config(..., group=)`, `set_group`, `groups`,
`group_of`); kein Versionssprung der Datei. `group=None` behält beim
Überschreiben die bisherige Gruppe — "Save to X" aus einem Entwurf soll
sie nicht verlieren —, `""` nimmt heraus. Das Duplikat übernimmt die
Gruppe des Originals.

**In der Liste** unter "Configurations" erst die ohne Gruppe, dann je
Gruppe "▾ Pohx RF (9)" mit eingerückten Mitgliedern (`config_order`
in beiden Ebenen). Ein Linksklick klappt zu ("▸"); zugeklappt fehlen die
Mitglieder in der Liste (nicht nur versteckt). Wird eine Konfiguration
einer zugeklappten Gruppe gewählt, klappt sie auf. Zugeklappt wird nur
für die Sitzung.

Die Überschrift hat **keine Item-Flags** wie "Configurations" und
"History", trägt die Gruppe in `GROUP_ROLE` (nicht in `UserRole`, sonst
hielte sie jede Handlung für einen Eintrag) und fängt ihren Klick in
`_EntryList.mousePressEvent` selbst ab (Signal `group_clicked`). Zuerst
war sie anklickbar ("enabled") und über `itemClicked` verdrahtet: Der
Klick machte sie zum aktuellen Eintrag, die Auswahl sprang auf "Current
tree" (im Test gefunden), und die Pfeiltasten landeten auf ihr, rechts
leer.

**Menü:** bei Konfigurationen "Move to group…" (auch für eine
Mehrfachauswahl; vorhandene Gruppe wählen oder neuen Namen tippen, leer
= keine); Rechtsklick auf die Überschrift: "Rename group…", "Ungroup"
(Konfigurationen bleiben), "Delete group and its N configurations…"
(nach einer Frage).

**Import:** Das Auswahlfenster eines Builds hat ein Feld "Group:",
vorbelegt mit der Aszendenz des aktiven Baums und der Adresse —
"Chieftain (pobb.in/KMJMGblyFcI7)" —, sonst "Chieftain build"; leer =
keine Gruppe. Ein einzelner Baum kommt ohne Gruppe.

Getestet: Reihenfolge mit Gruppen, Zuklappen per echtem Klick ohne
Auswahlwechsel, Aufklappen bei Auswahl, Pfeiltasten über die
Überschrift hinweg, Gruppe bleibt beim Überschreiben, Verschieben
(Mehrfachauswahl), Umbenennen, Auflösen, Löschen samt Frage, Import mit
Gruppe und Vorschlag. Nativ angesehen mit Pohx' Bäumen. Gegenprobe mit
12 Sabotagen, alle gefangen.


#### 4.60.13 Notizen je Konfiguration

Idee 4: "für Sirus, Feuerres-Ring tragen" — und beim PoB-Import die
Notizen des Builds (Pohx: rund 20.000 Zeichen mit Regex-Zeilen für die
Händler, Unique-Tabellen, Levelplan).

**Gespeichert** als optionales Feld `"notes"` der Konfiguration
(`save_config(..., notes=)`, `set_notes`); `notes=None` behält sie beim
Überschreiben ("Save to X"), das Duplikat übernimmt sie, leere Notizen
nehmen das Feld heraus.

**Reiter "Notes"** (Index 4, Strg+5): ein `QPlainTextEdit`, nur bei
Konfigurationen beschreibbar (aktueller Baum und Verlauf ändern sich von
selbst). Gespeichert wird 700 ms nach dem letzten Tastendruck
(`_notes_timer` — jedes Speichern schreibt die Datei), beim Wechsel der
Auswahl (`_show_selected` → `_commit_notes`) und beim Schließen
(`done`). Nur Getipptes (`_notes_dirty`): Zuerst schrieb das Feld beim
Wechsel seinen Inhalt immer zurück — hatte ein Import die gezeigte
Konfiguration samt neuen Notizen überschrieben, kamen die alten zurück
(im Test gefunden). Mit Notizen heißt der Reiter "Notes •", und der
Listeneintrag zeigt ihren Anfang (300 Zeichen) als Tooltip.

**Festbreite ohne Umbruch:** Build-Notizen richten Spalten mit
Leerzeichen aus; in der Proportionalschrift verrutschte Pohx'
Unique-Tabelle (nativ gesehen). Ganz exakt stehen die Spalten auch so
nicht — er mischt Tabs und Leerzeichen für PoBs Schrift —, lesbar sind
sie.

**Import:** `<Notes>` des Builds, ohne Farbcodes (`clean_notes`: `^0`–`^9`,
`^xRRGGBB`; ein `^` vor einem Buchstaben — Regex wie `^fire t` — bleibt),
ohne den Einzug des XML, Zeilen wie sie sind. Bei einem Mehrfach-Import
bekommt jede Konfiguration des Builds dieselben Notizen; so stehen sie
bei jedem Levelabschnitt zur Hand (bei Pohx 10 × 20 KB in der
Baum-Datei).

Getestet: Speichern nach der Pause, beim Wechsel, beim Schließen;
aktueller Baum nur lesen; leeren; "Save to X" und Duplikat behalten;
Import samt Farbcodes und Regex; erneuter Import über die gezeigte
Konfiguration behält die neuen Notizen. Nativ angesehen mit Pohx'
Notizen. Gegenprobe mit 12 Sabotagen, alle gefangen.

**Werkzeug-Falle beim Bauen:** Ein Patch über einen Bash-Heredoc machte
aus `"\r\n"` und `"\n"` in `clean_notes` echte Zeilenumbrüche (die
bekannte Falle; Reparatur über ein Skript aus dem Write-Werkzeug).


#### 4.60.14 Leveling-Plan

Peter, 2026-10-08: "Was nice wäre, wäre ein 'Leveling-Mode'. Das
Programm überwacht ja eh schon den Char-Level und zeigt dann den zu
vergebenden Skill-Punkt im Tree an." Entschieden (Auswahl im Dialog):
Reihenfolge **automatisch + per Klick umstellbar**; Anzeige **im
Baum-Bild, als Hinweis beim Levelaufstieg und in einem kleinen Fenster**.

**Die erste Fassung war falsch verstanden** und ist ersetzt, bevor sie
veröffentlicht wurde: eine Kette von Konfigurationen als Abschnitte
(Pohx' "Lvl 01-30" → "RF Start" → …), gerechnet immer vom echten Baum
aus, mit Rücknahmen beim Umbau und live "vermutet vergebenen" Punkten
zwischen zwei Abrufen. Peter, am echten Baum (Level 81, voll vergeben,
Plan "Fire Res"): "Der aktuell dargestellte Tree soll das Endziel sein.
Man startet am Klassenstart und es wird jeweils der nächste zu nehmende
Skillpunkt angezeigt. Mit jedem Level kommt, angefangen bei Stufe 1, ein
Skillpunkt dazu. Zusätzlich noch zwei Buttons um einen Skillpunkt bei
Questabschluss manuell hinzuzufügen bzw. bei einem Fehlklick wieder zu
entfernen." Und zur Reihenfolge: "Priorität am Anfang hat natürlich
Schaden und dann abwechselnd Defensive. Wenn dies nicht hinhaut, muss
der Plan von Hand angelegt werden."

**Der Plan** ist ein Ziel — eine Konfiguration, beim Namen genannt
(`tree_history.set_leveling`, unter `"leveling"` je Charakter;
Umbenennen zieht mit, Löschen beendet den Plan) — und eine Vorrangliste
angeklickter Knoten. Entsteht per Rechtsklick "Level towards this" auf
eine Konfiguration; die wird gleich gezeigt, mit den ersten Punkten
nummeriert. Ein Plan der ersten Fassung wird beim Lesen zu seinem
letzten Abschnitt.

**Die Reihenfolge** (`services/leveling.sequence`, ~4 ms für 103
Punkte am echten Baum) ist fest und hängt nicht vom echten Baum ab: vom
Klassenstart aus, nur über Knoten des Ziels (keine kürzere Abkürzung
durch fremde), jeder Schritt neben einem früheren. Zuerst das
vorrangige Ziel (Vorrangliste), sonst das nächstgelegene Notable,
Keystone oder Jewel-Sockel des **fälligen Themas** — Schaden, Schutz,
Schaden, … —, jeweils samt Weg; gibt es keins des fälligen Themas mehr,
das nächstgelegene überhaupt. Das Thema kommt aus `passive_tree.theme`
(dasselbe, nach dem der Baum färbt): Angriff und Minions sind Schaden,
Schutz ist Schutz, Nutzen und Sockel "anderes". Kleine Knoten, die auf
keinem Weg lagen, zuletzt; eine Mastery, sobald ihr Notable steht. Die
Aszendenz bleibt draußen (Labyrinth-Punkte, §4.60.8). Am echten Ziel
"Fire Res" (Witch, Minions): Lord of the Dead, Heart and Soul,
Arcanist's Dominion, Practical Application, … — alle 103 Schritte
nebeneinander, keiner fehlt.

Grenze: Die Themen kommen aus Schlüsselwörtern; Mischknoten (Holy
Dominion: Resistenzen *und* Schaden) zählen zum Schutz. Wo das nicht
passt, stellt "Set order" um.

**Wie weit der Spieler ist**, sagt nur die Zahl seiner Punkte
(`points_earned`): Level − 1 plus die von Hand gezählten Quest-Punkte.
Das Level ist das live aus der Client.txt ("… is now level N",
`ZoneWatcher.level_up`), sonst das vom letzten Abruf. Dran ist der
Schritt mit dem zuletzt bekommenen Punkt (Level 12 → Punkt 11); auf
Level 1 heißt es "First point (level 2)". Quest-Punkte meldet weder Log
noch API: "+1 quest"/"−1 quest" im Baum- und im Mini-Fenster, 0 bis 24
(`passive_tree.QUEST_POINTS`), gespeichert unter `"quest_points"` beim
Charakter — sie bleiben, wenn das Ziel wechselt oder der Plan endet.

Nur an einer Stelle zählt der echte Baum mit: Hat er mehr Punkte
vergeben (Hauptbaum + Cluster-Jewels), als Level − 1 hergibt, kamen die
übrigen aus Quests (`leveling_view.seen_quest`). Peter, mit einem
fertigen Charakter: "Warum resettet sich der tree auf 80/103 wenn ich
'now' drücke?" — Level 81, 103 Punkte vergeben, 0 eingetragen. Wirksam
ist der größere Wert aus eingetragenen und gesehenen Quest-Punkten;
die Knöpfe rechnen vom wirksamen Wert aus (`change_quest`), "−1 quest"
geht nicht unter das, was der Baum belegt (Peters Entscheidung zwischen
"23× +1 drücken" und dieser Automatik; Preis: die Zahl springt nach
einem Abruf von selbst, wenn im Spiel mehr vergeben wurde, als der Plan
dachte). Sonst zählt der echte Baum nicht: Wer abweicht, sieht es im
Bild (gefüllte Knoten gegen nummerierte Ringe). Nativ mit dem echten
Charakter: "level 81 + 23 quest = 103 points", Regler 103/103.

**Anzeige**, eine Rechnung für alle drei (`ui/leveling_view.progress`):

- Baum-Fenster, am aktuellen Baum und am Ziel: Zeile "Leveling towards
  “Fire Res” · level 20 + 2 quest = 21 points · Point 21/103:
  Intelligence (towards Quick Recovery) · then …" und die nächsten zehn
  Schritte im Bild mit ihrer Punktnummer (`TreeGraph.set_markers`:
  violetter Ring, der jetzige doppelt so kräftig; Farbe gerechnet dunkel
  ≥ 5,5:1, hell ≥ 6,9:1 gegen Grund und Tönung). Der erste Ausschnitt
  schließt diese Punkte ein (`fit_rect`) — ein frischer Charakter hatte
  sonst nur seinen Start im Bild (nativ gesehen). An anderen Einträgen
  nur der Hinweis. "Set order": Klicks setzen/entfernen Knoten der
  Vorrangliste statt einen Entwurf zu bauen; Knoten außerhalb des Ziels
  sagen es. "Stop plan".
- Regler darunter (Peter, nach dem ersten Test: "ein Progress Bar den
  ich selbst bedienen kann mit den zur Verfügung stehenden Skillpoints,
  so dass ich sehen kann, wie sich der Tree von 0 bis 121 oder so
  aufbaut"): 0 bis alle Schritte, steht auf den verfügbaren Punkten wie
  die Zeile darüber ("level 81 = 80 points" → 80). Zuerst standen dort
  die schon vergebenen (79) — Peter las das als falsches Level. Gezogen
  zeigt das Bild den Baum nach den ersten N Schritten
  (`leveling.passives_after`, samt Mastery-Effekten), die Nummern ab
  N + 1 und "Preview: 60/103 points · level 61 without quests"; "Now" —
  oder der Regler zurück auf den Stand — zeigt wieder den Eintrag
  selbst. Die Stellung bleibt beim Wechsel auf einen anderen Eintrag
  (dort ist der Regler aus) und gilt zurück am aktuellen Baum oder Ziel
  wieder (Peter: "die 79 erscheinen wenn ich z.B. von Ghazzy auf current
  zurückschalte, obwohl ich vorher 103 ausgewählt hatte"). Ein Klick
  neben den Schieber geht genau einen Punkt weiter (`setPageStep(1)`);
  die Beschriftung hat eine feste Breite für den längsten Text, sonst
  wuchs und schrumpfte der Regler beim Ziehen (nativ jetzt konstant
  791 px). Falle im Test: Liegt der Reiter "Tree" nicht vorne, ist der
  Regler unsichtbar und 15 px breit — Breite und Klick bewiesen nichts;
  der Test schaltet den Reiter vor und prüft die Sichtbarkeit. Nativ
  ~30 ms je Schritt am echten Baum, flüssig beim Ziehen. Der Ausschnitt
  bleibt, wie er ist (wie beim Wechsel der Einträge): Was wächst, sieht
  man an Ort und Stelle; spätere Punkte liegen oft außerhalb, dafür
  zoomt man heraus.
- Statusleiste: ein eigenes, festes Feld "Leveling: Point 21/103: …"
  (das Meldungsfeld überschreiben die Abrufe laufend), dazu beim
  Aufstieg "WitchOfPeter reached level 21 — Point 20/103: …".
- "Mini window" (`LevelingWindow`): klein, immer oben, ohne
  Taskleisten-Eintrag; jetziger Punkt fett, fünf weitere mit Nummer,
  die Quest-Knöpfe. Gehört dem Hauptfenster, lebt also weiter, wenn das
  Baum-Fenster zu ist.

**Am Ende des Plans** (`Progress.differs`, `complete_text`; Peter,
2026-12-24, Level 91, Plan "complete (110 points)" neben einem rot-grünen
Bild: "das passt doch nicht, oder?"): Weil nur Punkte zählen, ist ein
Charakter mit eigenem Baum "fertig", ohne am Ziel zu sein. `progress`
rechnet deshalb den echten Baum gegen das Ziel mit `passive_tree.compare`
— dieselbe Rechnung wie der Respec-Reiter — und zählt nur den Hauptbaum
(dazu, zurück = `Respec.points`, Masteries), wie der Plan selbst; die
Aszendenz kommt aus dem Labyrinth. Ohne echten Baum `None`, dann kein
Zusatz. Alle drei Anzeigen hängen den Satz an "plan complete" an; das
Mini-Fenster als zweite Zeile, sein Text liegt oben an (`AlignTop`),
vorher stand "Plan complete." mittig mit einer Lücke darüber. Die Meldung
beim Aufstieg bleibt am Ende stumm wie bisher. Gegenproben 7, alle fallen.

Statusleiste und Mini-Fenster folgen dem Charakter, der zuletzt mit Plan
aufgestiegen ist oder dessen Mini-Fenster geöffnet wurde
(`_leveling_char`); ein Aufstieg ohne Plan (Mitspieler im Log, ein
anderer Charakter) ändert nichts.

**Zwei Qt-Fallen beim Bauen der ersten Fassung** (FALLSTRICKE #100): Ein
vor dem Einhängen sichtbar geschalteter Knopf ("Mini window") war danach
unsichtbar — Qt versteckt ein Widget beim Wechsel des Elternwidgets. Und
ein übrig gebliebenes Hauptfenster aus einem Test blieb offscreen
"aktiv" und schluckte die Tastenkürzel eines späteren Tests.

Getestet: Reihenfolge (nebeneinander vom Start, Schaden zuerst, dann
abwechselnd, Minions als Schaden, Vorrang, unabhängig vom echten Baum,
Masteries, Unerreichbares und Aszendenz, Weg nur über Ziel-Knoten),
Punkte je Level und Quest, Speicherung (Ziel, Umbenennen, alte Pläne,
Quest-Punkte beim Charakter); Fenster (Ziel per Menü, Nummern und Zeile
an Ziel und aktuellem Baum, Level 1 und fertig, Quest-Knöpfe mit
Grenzen, Reihenfolge per Klick, Löschen beendet, Ausschnitt mit
Punkten); Hauptfenster (Aufstieg → Statusfeld und Meldung, Abruf mit
höherem Level, echter Baum ändert nichts, Mini-Fenster mit Quest,
offenes Baum-Fenster folgt). Nativ angesehen mit dem echten Ziel "Fire
Res" auf Level 20 + 2: Baum-Bild, Mini-Fenster. Gegenproben 22: drei
hielten zuerst — zwei zeigten überflüssigen Code (Aszendenz- und
Start-Prüfung in der Breitensuche, die `erlaubt` schon ausschließt;
eigenes Nachziehen des Baum-Fensters, das `set_level` schon macht),
beide entfernt; für die dritte (Obergrenze 24) Tests verschärft.
Regler: 15 Sabotagen, alle gefangen.
Gesehene Quest-Punkte: 6 Sabotagen, eine hielt — eine doppelte
Obergrenze, entfernt.

#### 4.60.15 Ältere Bäume bleiben ansehbar (Season-Wechsel)

Anlass: Ende der Allflame-Season (9.11.2026), Covens of Umbra (3.30.0)
ab 13.11. Peter, 2026-11-08: "Ich würde gerne die alten Trees als
'Read-Only' behalten, falls das geht. Dann kann man nachschauen, wie man
mal geskillt hatte." Dazu, von ihm abgenickt: einen neuen Baum sofort
holen statt nach bis zu einer Woche.

**Kennung eines Baums.** GGGs Daten tragen keine Versionsnummer
(`"tree": "Default"` in jeder Fassung). Kennung ist deshalb ein
Fingerabdruck beider Dateien (`_content_id`, sha256 über data.json und
ruthless.json, 12 Zeichen), im Manifest vermerkt; ein Bestand von vorher
bekommt sie beim ersten `current_id()`. Der Name ("3.29.1") kommt aus
den Commit-Meldungen des `skilltree-export` (GitHub-API, die Fassung,
die zum Download-Zeitpunkt dort stand); ohne Antwort "tree of
2026-10-05". Er ist Beiwerk: Ein Fehler beim Namen stört den Download
nicht.

**Archiv.** Bringt `fetch` einen anderen Baum, wandert der bisherige
nach `passive-tree/archive/<kennung>/` (beide Dateien, Manifest mit
Name). Eine Kopie liegt dort seit 2026-12-25 schon ab dem Download, weil
der aktuelle Baum selbst im löschbaren `cache` steht (§4.81);
`archived_ids()` lässt ihn aus, solange er der aktuelle ist. Derselbe Baum noch einmal legt nichts ab. `load(ruthless,
tree_id)` lädt einen archivierten.

**Wem ein Eintrag gehört.** `record` und `save_config` schreiben die
Kennung des aktuellen Baums mit (`"tree"`), Duplizieren behält die des
Originals. Einträge ohne Kennung entstanden vorher und gehören zum
ältesten bekannten Baum (`entry_tree_id` → `oldest_id`) — bei Peter
alle auf 3.29.1. Der Eintrag "Current tree" gehört immer zum heutigen
Baum: Er zeigt, was die API jetzt meldet.

**Im Baum-Fenster** gibt es zwei Bäume: `_live_tree` (heute) und
`_tree` (der des gezeigten Eintrags, beim Wechsel der Auswahl gesetzt).
Alles Zeigen — Bild, Overview, Within reach, Tooltips — rechnet mit
`_tree`; Planen, Import und Leveling mit `_live_tree`. Ein Eintrag auf
einem älteren Baum ist nur anzusehen:

- Liste " · 3.29.1" hinter dem Namen, Hinweiszeile "Read-only: made on
  the 3.29.1 tree, shown on that tree", Legende ohne "click: allocate".
- Klicks bauen keinen Entwurf (`_editing_base` → None) und stellen auch
  keine Plan-Reihenfolge um.
- Kein "Open in planner"/"Copy link": GGGs Planer zeigt immer den
  heutigen Baum, das gäbe ein falsches Bild. "Copy as text" bleibt.
- Kein Vergleich über Fassungen hinweg (`_base` → None, auch nicht mit
  einer von Hand gewählten Basis): Dieselbe Kennung kann im neuen Baum
  ein anderer Knoten sein. Zwei Stände desselben alten Baums
  vergleichen sich weiter.
- Kein "Level towards this", und ein Plan mit altem Ziel läuft nicht
  (`build_plan` → None).

**Neuer Baum sofort.** Trägt ein abgerufener Charakter Knoten, die der
gespeicherte Baum nicht kennt (`unknown_nodes`, ohne die Cluster-Knoten
aus `hashes_ex`), reiht das Hauptfenster `FetchPassiveTreeJob` ein —
einmal je Sitzung, damit unbekannte Knoten ohne neuen Baum nicht jeden
Abruf zum Download machen. Bringt er einen neuen Baum, meldet die
Statusleiste das, und ein offenes Baum-Fenster rechnet mit ihm weiter
(`set_live_tree`).

Getestet: Archiv (neuer Baum legt ab, gleicher nicht, Name aus dem
passenden Commit, Ersatzname ohne GitHub, Bestand ohne Kennung),
Zugehörigkeit (alt → ältester, Kennung in Verlauf/Konfiguration),
unbekannte Knoten; Fenster (alter Stand auf altem Baum, Hinweis, Liste,
Legende, keine Klicks, keine Reihenfolge, Planer/Link aus, Vergleich nur
innerhalb einer Fassung, kein Plan, Duplikat behält Baum; neuer Stand
bearbeitbar; neuer Baum im offenen Fenster); Hauptfenster (Kennung beim
Aufzeichnen, Nachladen einmal und nur bei unbekannten Knoten, Meldung).
Nativ mit Peters echten Daten in einer Kopie (echter 3.29.1-Baum ins
Archiv, ein veränderter als "neuer"): alle Konfigurationen und der
Verlauf mit " · 3.29.1", Bild aus dem Archiv, Planer aus. Gegenprobe 26
Sabotagen; drei hielten zuerst — eine doppelte Sperre im Klick-Hinweis
(entfernt), dazu Tests für "Set order" auf altem Stand und Vergleiche
über Fassungen ergänzt.

### 4.61 Mod-Merkmale, Stufe und doppelte Corruption im Item-Detail

Anlass: GGGs Entwickler-Changelog (gelesen 2026-12-11, docs/api-notes/
ggg-api.md). Peter: "mach bitte die o.a. kleinen Verbesserungen".

**Mod-Merkmale.** Seit 3.29.0 sind `explicitMods`/`implicitMods` Listen
von `ItemMod` (`description` + `flags`: fractured, crafted, mutated,
vestigial, rareonly); `craftedMods`/`fracturedMods` gibt es nicht mehr.
`_normalize_mods` (d9d9490, 2026-07-25) machte daraus Text und warf die
Merkmale weg — ein gecrafteter Mod stand seither unmarkiert da. Jetzt
legt `Item._keep_mod_flags` (Modell-Validator VOR der Feld-Prüfung) die
Merkmale je Mod in `explicitModsFlags`/`implicitModsFlags` ab, eine Liste
je Mod in derselben Reihenfolge, gelesen über `Item.mod_flags(feld)`.
Als Zusatzfeld (`extra="allow"`) überstehen sie den Daten-Cache, der
`model_dump` speichert. **Folge:** Items, die vor dieser Fassung in den
Cache kamen, haben ihre Merkmale schon verloren — sie erscheinen erst
nach dem nächsten Laden des Fachs.

Das Detail-Panel schreibt sie hinter die Zeile: " (crafted)" usw., im
Farbton des Spiels (crafted bläulich, fractured golden, übrige neutral),
je eine Fassung für dunkle und helle Paletten (`theme.MOD_FLAG_COLORS`).
Kontrast gerechnet: dunkel gegen den nativ gemalten Grund #2d2d2d 7,2 /
6,2 / 6,4; hell gegen #f0f0f0 6,9 / 5,6 / 5,6. Nur im Panel — Mods-Spalte,
Suche und Textexport bleiben beim reinen Text.

**Stufe und doppelte Corruption.** Seit 3.30.0 (Covens) gibt es
`unidentifiedTier` (gestufte Drops) und `doubleCorrupted` auch in PoE1.
Der Name im Panel bekommt "[Tier 3, Unidentified]" bzw. "[Double
corrupted]" statt "[Corrupted]". `unidentified_tier` nimmt nur echte
Zahlen (ein `true` wäre sonst "Tier True"). An echten Daten noch nicht
gesehen: Peters Covens-Charakter war am 2026-12-11 Level 5, kein Item
im Cache trug eines der beiden Felder.

Getestet: Merkmale in Reihenfolge, nach dem Cache-Umweg, ohne Merkmale
kein Zusatzfeld; Marken im Panel samt heller Palette; Etiketten am Namen.
Nativ angesehen (Demo-Item). Gegenprobe 8 Sabotagen, alle gefangen.

### 4.62 Die Leiste „Spaltenfilter aktiv“ über der Item-Liste

Peter, 2026-12-11: Die Spaltenfilter bleiben seit v0.21.0 über einen
Neustart erhalten (sein Wunsch vom 2026-10-02, „was angepinnt“). Nach dem
Start fehlen dann Items, und der einzige Hinweis ist der Text im schmalen
Feld unter dem Spaltennamen. Er wollte die Filter zurücksetzen oder
nachfragen lassen, „weil sonst nicht alle Items angezeigt werden bzw.
unbewusst ausgeblendet worden sein könnten“.

**Entscheidung (Peters Wahl aus drei Möglichkeiten):** Filter behalten,
aber eine Leiste über der Liste zeigen, solange einer greift. Verworfen:
ein Nachfrage-Fenster bei jedem Start (ein Klick mehr, jedes Mal) und
das Zurücksetzen beim Start (nähme das Merken wieder weg).

- **Text:** „Column filters from your last session are active: Tab “Mai”
  — 2 of 17 items shown“, daneben **Clear filters** (dieselbe Funktion wie
  „Clear All Column Filters“ im Kopfmenü). Ohne Filter ist die Leiste weg.
- **„from your last session“** nur, solange niemand einen Filter anfasst.
  `_filters_from_last_session` wird beim Laden gesetzt und von
  `_column_filters_changed` gelöscht. Ausnahme: `_restore_view` setzt die
  angepinnten Tab-/Position-Filter nach dem Anwählen der Ansicht wieder
  ein (sie gehören zur Ansicht und werden beim Wechsel weggeräumt). Das
  ist keine neue Wahl, der Merker bleibt deshalb über diesen Schritt
  erhalten. Gefunden erst in der nativen Probe mit Peters Einstellungen.
- **Aktualisiert in `_update_summaries`:** Der läuft an `modelReset` und
  genau einmal nach jeder Filteränderung (FALLSTRICKE #39). Die Zahlen
  stimmen damit auch nach jedem Abruf.
- **Farben:** bernsteinfarben wie ein Hinweis, je Palette (`theme.
  FILTER_BAR_COLORS`). Text/Grund 8,5 (dunkel) bzw. 7,2 (hell); die
  Leiste gegen den nativ gemessenen Fenstergrund #1e1e1e ΔE 20,2, hell
  gegen #f0f0f0 13,8. Nativ angesehen, der gemalte Grund ist #4d3d12.

Tests in `tests/test_filter_bar.py`; Gegenprobe 8 Sabotagen, alle
gefangen.

**Auch über der Zonen-Tabelle** (Peter, 2026-12-17, vor vier statt 206
Zonen: „Den Filter habe ich mal wieder übersehen. Da sollten wir das
gleiche machen wie in der Item-Liste“). Seitdem ist die Leiste ein
eigenes Widget, `column_filter.FilterBar`, für beide Fenster. Dort heißt
es „from last time“ statt „from your last session“: Gemerkt wird auch,
wenn nur das Fenster zu- und wieder aufging. `autoDefault` ist aus, sonst
drückte Enter im Filterfeld des Dialogs den Knopf. Gruppe und Suche stehen
nicht in der Leiste, sie sind oben in ihren Feldern sichtbar.

### 4.63 Was die nächste Gem-Stufe bringt (`services/gem_knowledge.py`)

Peter, 2026-12-12: „Hast du eine Idee, ob und wie wir Infos zu den
einzelnen Gems unterbringen können ohne dass wir unsere Oberfläche
überladen? z.B. was ein Level-Up des Gems bringt (mehr Schaden,
Cooldown-Reduction, mehr Manakosten,...)“

**Wo:** in der Gem-Tabelle unter dem Streifen (§`gem_progress`), nur für
das Gem unter der Maus — die Zeile, die ohnehin hervorgehoben ist. Nichts
Neues, das ständig sichtbar wäre.

**Quelle:** GGGs API kennt nur die aktuelle Stufe. RePoEs
`gems.min.json` (dieselbe Quelle wie das Mod-Wissen, §4.53) führt je Gem
und Stufe Kosten, Cooldown, Effektivität, Reservierung, Anforderungen und
die Werte als fertigen Spieltext (`stat_text`). Rund 14 MB; gespeichert
wird abgespeckt (nur gebrauchte Felder, Stufen 1–21) als
`gem-knowledge/gems.json`, rund 4 MB. Geladen im `FetchModKnowledgeJob`,
eine Woche frisch.

**Zuordnung:** `typeLine` des Gems = RePoEs `display_name`, auch für
Vaal- und transfigurierte Gems („Arc of Surging“). Weggelassen: Einträge
ohne Gem-Item, unveröffentlichte und die „Royale“-Fassungen. Zwei Namen
gibt es nur als Royale („Sweep“, „Increased Duration Support“); ohne den
Filter hätte ein altes Standard-Gem dieses Namens deren Werte bekommen.
Bei doppeltem Namen gewinnt der Eintrag mit mehr Stufen.

**Text:** Nur geänderte Angaben, in der Reihenfolge des Spiel-Tooltips
(Kosten, Reservierung, Multiplikator, Cooldown, Uses, Effektivität,
Angriffsschaden, Werte, Anforderung). Jede Zeile zeigt den NEUEN Wert,
dahinter die Änderung in Klammern („Mana cost 13 (+1)“) — Peter,
2026-12-12: „die Wertänderung in Klammern dahinter setzen und dezent
farblich hervorheben gegenüber dem Namen“; die erste Fassung hatte
„12 → 13“. „12 to 17“ zählt als ein Wert („16–24 (+4–7)“); steigen nicht
beide Enden, steht die Änderung je Ende („(+1 / +0)“ statt „+1–0“, das
sich wie eine Spanne las). Vorzeichen und Prozent gehören zum Wert
(„82% (+1%)“, „+0.2 (+0.1)“), Nachkommastellen wie beim genaueren Wert.
Die Klammer ist im Text mit zwei Zeichen aus Unicodes privatem Bereich
markiert (`DELTA_START`/`DELTA_END`); die Anzeige macht daraus ein
gedämpftes Blau (`theme.GEM_STEP_DELTA`: 6,0:1 gegen den gemalten
Tooltip-Grund #3c3c3c, hell 5,9:1 gegen #f0f0f0) — bewusst kein Grün/Rot,
mehr Manakosten sind schlechter, mehr Schaden besser. Unterscheidet sich
der Wortlaut (metre/metres), steht die neue Zeile ohne Klammer. RePoE bricht manche Werte wie das Spiel um
(„…more Damage with“ / „Ailments caused by Melee Hits“); endet eine
Zeile auf ein Bindewort, wird sie mit der nächsten verbunden, sonst fiel
die unveränderte zweite Hälfte weg. Über alle 870 Gems und Stufen
1–19: 44 077 Zeilen, 71 ohne Klammer (Wortlaut geändert).

**Anzeige:** umgebrochen nach der Breite, die Tabelle und Legende
ohnehin haben (`_ideal_width` misst sie mit einem `QTextDocument` in der
Tooltip-Schrift, `_wrap_px` füllt Wörter nach Pixeln auf, ohne die
Markierung der Änderung mitzuzählen). Nativ mit Peters 13 Gems: bei jedem
Gem 0 px breiter als ohne Block. Die erste Fassung brach fest nach 52
Zeichen um — passend zu 13 Gems (373 px), bei Peters 24 Gems mit
breiterer Tabelle brach „…against Burning / Enemies“ ohne Not um (Peter,
2026-12-12, mit Screenshot). „Needs character level N to level up“, wenn das Gem bereit ist,
das Charakter-Level (`_level_of`: live aus der Client.txt oder vom
Abruf) aber unter der Anforderung der nächsten Stufe liegt — das Spiel
lässt den Klick dann nicht zu. Attribute kennt PoE-VIEW2 nicht (die API
liefert keine Charakterwerte), deshalb nur das Level.

**Grenzen:** Ruthless hat eigene Gem-Werte, die RePoE nicht führt; Qualität
ändert sich nicht mit der Stufe und bleibt außen vor.

Tests: `tests/test_gem_knowledge.py`, `tests/test_gem_progress.py`,
`tests/test_api_worker.py`; Gegenprobe 16 Sabotagen, alle gefangen (zwei
erst nach geschärften Tests: Royale-Filter, fertige Gems).

### 4.64 Das Startfenster (`ui/startup_splash.py`)

Peter, 2026-12-12: „Mir ist aufgefallen, dass der Start des Programms
relativ lange dauert. Hier könnten wir ein kleines Startfenster öffnen,
welches anzeigt, was gerade im Hintergrund geschieht.“

**Gemessen vorher** (sein Start der .exe am 2026-12-12, Log plus
Prozess-Startzeiten): 0,7 s bis die .exe entpackt ist, 1,2 s bis Python
läuft, gut 6 s bis das Hauptfenster steht, rund 9 s bis zu den ersten
frischen Daten. Den Löwenanteil kostet `_restore_cached_data`: 80 MB
Daten-Cache, davon etwa 3,3 s für die pydantic-Prüfung der rund 61.000
Items und 1 s für das JSON. Dazu rund 1,4 s für das Einlesen der
Client.txt (`_apply_zone_watcher_config`).

**Was es ist:** ein kleines rahmenloses Fenster (Programmname mit
Version, der laufende Schritt, „Step x of 5“ gedämpft) auf dem
Bildschirm unter dem Mauszeiger. Es steht etwa 0,1 s nach dem
`QApplication`, weil `main.py` das Hauptfenster erst danach importiert
(der Import allein kostet gut eine halbe Sekunde). Die erste knappe
Sekunde, in der sich die .exe entpackt, deckt es nicht ab. Es schließt
sich, sobald `window.show()` gelaufen ist.

**Es macht den Start nicht schneller.** Den Start wirklich zu verkürzen
(etwa die Items aus dem eigenen Cache ohne erneute Prüfung zu laden) ist
ein eigenes Thema, weil es den Lade-Code mit dem Überschreibschutz
berührt (§`_persist_cache`).

- **Schritte:** `MainWindow.__init__(progress=…)` meldet vor jedem
  langsamen Schritt dessen Text; die Liste steht in
  `startup_splash.STEPS`. Ohne `progress` (alle Tests) ist es ein No-op.
- **`repaint()` statt `processEvents()`:** Die Schritte laufen alle im
  GUI-Thread innerhalb von `__init__`. `processEvents()` würde auch die
  dort schon gestellten Timer abarbeiten (`_seed_mod_collection_slice`)
  — gegen eine halb gebaute Oberfläche. `repaint()` malt nur das
  Startfenster neu; nativ geprüft, dass der neue Text tatsächlich im
  Fenster steht (FALLSTRICKE #105). Während eines Schritts steht die
  Anzeige still, eine Animation gibt es deshalb nicht.
- **Farben** aus der Anwendungspalette; die gedämpfte Zeile ist Text zu
  einem Viertel Richtung Grund: dunkel #c7c7c7 auf #1e1e1e 9,9:1, hell
  #3c3c3c auf #f0f0f0 9,7:1.
- **Balken mit zehn Abschnitten je Schritt** (Peter: „Das schaut dann
  schneller aus“). Er beginnt bei jedem Schritt von vorn und füllt sich
  nach echtem Fortschritt: `data_cache.load(on_progress=…)` meldet nach
  dem JSON ein Viertel (`_JSON_SHARE`, gemessen 1,0 von 4,3 s) und dann
  je 500 geprüfte Items; `_apply_zone_watcher_config` meldet nach jedem
  seiner drei Lesedurchgänge durch die Client.txt ein Drittel. Die
  kurzen Schritte melden nichts; bei ihnen steht der Balken gleich voll
  (Peter: „das sieht schneller aus“). Welche Schritte Anteile melden,
  steht in `startup_splash.STEPS_WITH_PROGRESS`. `MainWindow._start_fraction` ist nur
  während `__init__` verdrahtet, danach still — die Zonen-Methode läuft
  auch nach dem Settings-Dialog. Neu gemalt wird nur der Balken und nur,
  wenn ein Abschnitt dazukommt. Native Probe mit Peters Daten: Balken
  beim Cache-Laden 2/10 nach 0,6 s, dann gleichmäßig bis 10/10 nach
  4,7 s. Farben: voll = `Highlight` der Palette (#0078d4), leer = Grund
  15 % Richtung Text (#404040 dunkel, #cccccc hell); voll gegen Grund
  3,7:1 bzw. 4,0:1 (WCAG-Grenze für Bedienelemente 3:1), leer gegen Grund
  ΔE 10,9 bzw. 8,1, voll gegen leer ΔE 31,5 bzw. 36,1.
- **Log:** `finish()` schreibt die Dauer jedes Schritts („Start:
  Hauptfenster nach 6.9 s (Loading saved data 4.0 s, …)“). Eine
  Rückmeldung „der Start dauert lange“ lässt sich damit am echten Log
  prüfen.

Tests in `tests/test_startup_splash.py` (Reihenfolge der Schritte, Laden
angekündigt vor dem Cache, kein Abarbeiten von Timern, Log, Kontrast,
Verdrahtung in `main.main`, Balken, Fortschritt beim Cache-Laden und in
der Zonen-Beobachtung); Gegenprobe 15 + 13 Sabotagen, alle gefangen
(„Balken nicht im Fenster“ erst nach geschärftem Test).

### 4.65 Einen Charakter fürs Leveling-Feld anpinnen

Peter, 2026-12-12: „Wir könnten einen Character ‚anpinnen' welcher dann
beobachtet wird und für das Feld rechts unten zählt. Dann kann ich
theoretisch auch andere Fächer und Charactere anwählen, ohne dass die
Fixierung auf diesen Character verloren geht. Dazu müsste aber trotzdem
der Character regelmäßig abgefragt werden.“

**Anlass:** Am selben Abend fehlte eine ganze Spielstunde im XP-Graphen.
Nach dem Login-Test war ein Fach ausgewählt, der Takt holte 263-mal
Fächer und den Charakter kein einziges Mal; beim nächsten Start füllte
der Rückblick (§4.54) die Stunde nur noch geschätzt auf.

- **Wer im Feld steht:** `_leveling_target()` — der angepinnte Charakter,
  sonst der angezeigte. `_refresh_leveling_panel()` ersetzt die beiden
  alten Wege (`_show_leveling` am Ende von `_show_character_items`,
  `leveling.clear()` in `_show_items`); Tode (`_on_death_seen`) folgen
  demselben Ziel.
- **Abruf beim Zonenwechsel:** Dann veröffentlicht GGG die Erfahrung
  (§4.34), ein festes Intervall brächte nichts Neues. `_on_zone_changed`
  ruft nach dem Refresh der offenen Ansicht `_fetch_pinned_character()`
  — es sei denn, der Angepinnte IST die offene Ansicht (dann holt ihn der
  Refresh schon) oder die Instanz läuft nur lesend. Dieselben
  Abbruchgründe und dasselbe Burst-Budget wie der Ansichts-Refresh gelten
  davor. Charakter- und Fach-Abrufe laufen über getrennte GGG-Policies;
  zwei Charakter-Abrufe je Zonenwechsel (anderer Charakter offen) bleiben
  bei 30 je 5 Minuten im Rahmen, und der Rate-Limiter wartet notfalls.
- **Eigener Job-Zustand `FetchCharacterItemsJob(pinned=True)`:** still
  wie `silent` (kein Statustext, keine Offline-Meldung), aber das Signal
  trägt `silent=False`. Sonst liefe `_note_refresh_mode_job_done` auch
  für diesen Abruf und schöbe Fälligkeit und Policy des Takts für eine
  Ansicht weiter, die er gar nicht geladen hat.
- **Abruf beim Anpinnen und beim Login**, damit die XP-Basis steht, bevor
  der erste Zonenwechsel kommt.
- **Neu zeichnen nach der Erfahrung:** Der Worker schickt die Items vor
  `character_snapshot_loaded`. Das Feld zeichnete sich bisher in
  `_on_character_items`, also mit dem Erfahrungsstand des VORIGEN Abrufs
  — beim angezeigten Charakter unauffällig (der Takt kommt in Sekunden),
  bei einem nur je Zonenwechsel abgefragten eine ganze Zone zu spät.
  `_on_character_snapshot` zeichnet das Feld jetzt für das Ziel neu.
- **Gemerkt je Konto** in `ui-settings.ini` (`leveling/pinned_character`
  + `leveling/pinned_account`): Ein Charaktername des einen Kontos hat im
  anderen nichts zu suchen. Geladen nach `_build_ui()` und beim Login.
- **Sichtbar:** 📌 vor dem Namen in der Charakterliste (überlebt jeden
  Neuaufbau, `CharacterList.set_pinned`) und als Knopf vor dem Namen im
  Feld; ein Klick darauf löst die Fixierung. Ein angepinnter Charakter
  aus einer anderen Liga steht nicht in der Liste, das Feld zeigt ihn
  trotzdem (native Probe).
- **Die Watchlist zählt in der Liga des Angepinnten** (Peter, 2026-12-13,
  mit zwei Bildern: 3 461 Alchemy aus Standard neben dem
  Covens-Charakter, weil oben Standard gewählt war). `_favourites_league()`
  liefert die Liga des angepinnten Charakters, sonst die gewählte;
  `_items_of_league` und `_league_fully_loaded` nehmen die Liga als
  Argument — für eine andere als die gewählte wird deren Baum aus
  `_stash_trees` abgeflacht, damit das „≥“ an den richtigen Fächern
  hängt. Weicht die Liga ab, steht „League: Covens“ gedämpft über der
  Tabelle (#c7c7c7 auf #1e1e1e, 9,9:1, nativ abgelesen). Trade-off,
  bewusst gewählt: Wer bei angepinntem Charakter durch Fächer einer
  anderen Liga stöbert, sieht dort keine Mengen dieser Liga.

Tests in `tests/test_pin_character.py`; Gegenprobe 21 + 6 Sabotagen,
alle gefangen (Login-Laden/-Abruf erst nach einem zusätzlichen Test).

### 4.66 Gute Funde im Inventar (`services/good_finds.py`, `ui/good_find_sound.py`)

Peter, 2026-12-13: „... besondere Items mit guten oder gewünschten/
gesuchten Werten im Inventar hervorheben und bei einem besonders gutem
Item sogar einen Ton (einen tiefen Orgel-Bass, was richtig mächtiges)
abspielen.“ Sein Ablauf: Inventar vollsammeln, im Hideout bei Helena
identifizieren, zurück in die Stadt verkaufen — PoE-VIEW2 sieht die Items
also unidentifiziert UND identifiziert. Eine Spalte für die Item-Stufe
verwarf er deshalb („geht an der Realität vorbei“).

**Stufe 1 (Peters Wahl unter drei Quellen): aus Mod-Tiers und Links.**
Was zählt, sagt die Prioritätenliste des Platzes (§4.69.1), ohne eine die
Ableitung aus dem Charakter (§4.67) — für die gilt das Folgende;
Stufe 3 wären Preise.

- **Wann:** in `_on_character_items` für jedes FRISCHE Item
  (`mod_collection.fresh_items`) in `MainInventory`, das identifiziert
  ankommt — bei Peters Ablauf der Zonenwechsel vom Hideout in die Stadt.
  Nicht beim ersten Abruf der Sitzung (`stale_baseline`, sonst schlüge
  das halbe Inventar an) und nicht für angelegte Ausrüstung (die erste
  Probe meldete Peters eigenen 5-Link-Brustpanzer).
- *Kein Fund* ist, was in dieser Sitzung getragen wurde (`_worn_ids`), und
  ein schon gemeldeter Fund, der nach einer Lücke zurückkommt
  (`_announced_ids`). Verglichen wird nur mit dem vorigen Abruf, und beim
  Umziehen fehlt ein Teil leicht in einem: Peters Handschuhe waren am
  2026-12-26 um 20:55:11 weg und 28 s später "neu". Die Kennung bleibt
  dabei gleich.
- **Bewertet** werden identifizierte Magic/Rare-Items, deren Anforderung
  höchstens Charakter-Level + 5 ist und deren Verteidigungs- bzw.
  Waffenart zum Charakter passt (§4.67). Gezählt werden Explicit-Mods (nicht
  gecraftet), über die die Liste etwas sagt.
- **Tier relativ zum erreichbaren Tier** (`rank_for_item_level`): Rang 0
  ist die oberste Sprosse, die bis zum Bezugslevel rollen konnte. Der
  Bezug ist das HÖHERE von Item- und Charakter-Level (Peter: „Gute Drops
  mit Stufe 5 sind andere als mit Stufe 90“; die erste Probe hielt einen
  Iron Hat mit Item-Level 7 für einen Top-Fund eines Level-54-Charakters).
  „Top“ zählt erst ab zwei erreichbaren Sprossen, „nahe Top“ (Rang 1) erst
  ab drei — bei Item-Level 8 ist sonst jeder Roll „bestes oder
  zweitbestes“.
- **Urteil (seit Stufe 3, §4.67): Punkte.** Jeder Mod bringt Stufe ×
  Güte (Top 1, nahe Top ½), „lieber nicht“ kostet einen Punkt; die
  Summe geteilt durch den Maßstab der Teil-Art: hervorheben ab 40 %,
  Orgelbass ab 60 %. Vorher: hervorheben ab 2 Mods nahe Top, davon
  mindestens einer „wichtig“; Orgelbass ab 3 „wichtigen“ im Top-Tier.
  Ein Mod in mehreren Gruppen („Fire and Cold Resistances“) zählt
  einmal, mit der gewichtigsten. Links nach den Grenzen der Liste (Vorgabe 20/30): 3-Link
  bis zur 3-Link-Grenze hervorheben, 4-Link bis dahin Orgelbass und bis
  zur 4-Link-Grenze hervorheben, 5-/6-Link immer Orgelbass. Stufe 1
  hatte 30/60 und Movement Speed auf Boots allein als Fund — Peters
  erster Abend zeigte, dass das zu viel anschlägt.
- **Anzeige:** Zeilengrund magenta, zwei Stärken (`theme.ROW_FIND_*`),
  gewinnt über das Türkis „geändert“. Nativ gemalt: #5e334b / #76365a
  (Türkis daneben #276464); Magic-Schrift 3,4:1 bzw. 2,9:1, Rare 6,8:1
  bzw. 5,7:1 — das Türkis schafft bei Magic nur 2,3:1. Statusleiste
  „★ Good find: … — top: Life, Fire Resistance · near top: Cold
  Resistance · 55%“ (der Anteil am Maßstab), beim
  Orgelbass „★★“. Die Meldung kommt NACH `_show_character_items`, das
  sonst seine eigene Statuszeile darüberschriebe. Gemerkt je Charakter,
  solange das Item im Inventar liegt; ein bekanntes Item klingt nicht
  noch einmal.
- **Orgelbass:** gerechnet wie der /kills-Gong — C-G-C über vier Oktaven
  ab 32,7 Hz, je Pfeife sechs Obertöne (Prinzipal), 90 ms weicher
  Anstieg, 0,7 s Ausklang, 2,6 s. Die Obertöne tragen den Bass auch auf
  Lautsprechern, die 32 Hz nicht wiedergeben. Einmal geschrieben (0,4 s)
  nach `good-find-organ-v{VERSION}.wav` im Datenordner.

**Probe an Peters Bestand** (Drop-Zeitpunkt nachgestellt: Charakter-Level
= Item-Level): Standard 301 von 9 262 behaltenen identifizierten
Magic/Rare-Items (3,3 %), davon 62 Orgelbass, fast alle 5-/6-Links;
Covens 19 von 55. Behaltene Items sind eine Auswahl — im echten
Drop-Strom liegt der Anteil niedriger. Die Schwellen sind Konstanten in
`good_finds.py`, nach ein paar Abenden Spiel zu prüfen.

Tests in `tests/test_good_finds.py`; Gegenprobe 23 Sabotagen, alle
gefangen (drei erst nach geschärften Tests: Mindest-Sprossen „nahe Top“,
Movement Speed nur auf Boots, keine Begründung ohne Fund).

#### 4.66.1 Das Fund-Fenster über dem Spiel (`ui/good_find_overlay.py`)

Peter, 2026-12-21: „Wenn unser Item-Filter anspringt (2 oder mehr gute
Stats) könnten wir ein Fenster öffnen lassen, wo die entsprechenden Items
nebeneinander mit den Stats darunter wie im Detailbereich vergrößert
angezeigt werden.“ Lage nach seiner Wahl: „links unten, rechts neben der
Lebenskugel und oberhalb der Flaschen“.

- **Wann:** dieselben Funde wie Zeilenfarbe und Statusleiste
  (`_note_good_finds` liefert seit dem Fenster ALLE neuen Funde eines
  Abrufs, nicht nur den besten; die Statusleiste nimmt weiter den
  stärksten). Keine eigene Schwelle — „2 oder mehr gute Stats“ ist bei
  einer Prioritätenliste die Regel aus §4.66 (3 Treffer, 2 bei starken
  Rolls). Nur, wenn ein Spielfenster da ist
  (`kills_reminder.game_window_rect`): Ein Abruf von Hand bei
  geschlossenem Spiel soll kein Fenster auf den Desktop setzen.
- **Fokus:** gebaut wie die /kills-Erinnerung — Werkzeugfenster ohne
  Rahmen, immer oben, `WA_ShowWithoutActivating` und
  `WindowDoesNotAcceptFocus`; auch der Klick, der es schließt, aktiviert
  es nicht. Zu geht es per Klick oder beim nächsten Zonenwechsel
  (`_on_zone_changed`), bei Peters Ablauf also beim Verlassen der Stadt.
- **Lage:** als Anteil der HÖHE des Spielfensters, weil PoE seine
  Oberfläche mit der Höhe skaliert und Kugel und Flaschen an den linken
  Rand setzt. Gemessen an einem Bild aus Peters Spiel (2560×1440):
  Kugel bis x≈305, Rahmen über den Flaschen ab y≈1240; dazu 8 px Luft.
  Das Fenster wächst von dieser Ecke nach oben und rechts, nie über den
  Bildschirmrand.
- **Inhalt:** je Fund eine Karte — Bild (fehlt es, keine leere Fläche),
  Name mit ★/★★, die Begründung aus `Verdict.reasons`, darunter alles aus
  `item_detail._item_blocks` mit Balken und Tier-Etikett, über
  `item_detail.full_html` ohne die Kürzung des Detailbereichs (escaped
  wie dort). Schrift 1,25-fach, Kartenbreite 50 Zeichen einer Mod-Zeile
  (40 brachen bei Peters erstem Fund „37% increased Critical Strike
  Chance with Bows T2“ um). Der Hinweis „Click to close …“ steht UNTER
  dem Titel: neben ihm war der Kopf breiter als eine einzelne Karte, und
  rechts blieb eine leere Fläche (Peter: „Absicht?“). Die einzelnen Mod-Zeilen, die zum Fund
  beitragen, sind NICHT markiert: Ein Eintrag wie „Total Elemental
  Resistance“ entsteht aus mehreren Zeilen, die Zuordnung Zeile → Grund
  gibt es in `good_finds` nicht. Höchstens fünf Karten und nur so viele,
  wie rechts der Kugel ins Spielfenster passen; der Rest steht als
  „+N more“-Zeile da.
- **Bild nachgeliefert** (Peter, 2026-12-24: "Hatten wir hier nicht mal
  ein Item-Bild drin?"): Die Karte nahm nur `table_model.pixmap_for`, und
  die Tabelle lädt Bilder erst für sichtbare Zeilen — für frische Funde
  war fast nie eins da. `_show_good_find_overlay` fordert fehlende jetzt
  per `FetchIconJob` an (`missing_icons`), `_on_icon` reicht sie an
  `GoodFindOverlay.set_icon` weiter. Die Karte wird dadurch höher; weil das
  Fenster unten über den Flaschen hängt, wird es neu platziert, statt
  nach unten über sie zu wachsen.
- **Rahmen:** `theme.ROW_FIND_COLOR` (#d04090), dieselbe Farbe wie die
  Fund-Zeilen; gegen den dunklen Fenstergrund #1e1e1e (nativ gemalt)
  3,82:1, gegen den hellen 3,82:1 — über 3:1 für Bedienelemente.
- **Schalter:** `good_finds/overlay`, an bis man es abschaltet
  (Settings → Zone Refresh, neben der /kills-Erinnerung).

Tests in `tests/test_good_find_overlay.py` und `tests/test_good_finds.py`;
Gegenprobe zehn Sabotagen (Fokus, Zonenwechsel, ohne Spiel, Schalter,
Breite statt Höhe, Reihenfolge, Platzgrenze, Escaping, alte Karten, nur
der beste Fund), alle gefangen.

### 4.67 Die Automatik hinter den guten Funden (`services/find_wishes.py`)

Für jeden Ausrüstungsplatz OHNE Prioritätenliste (§4.69) leitet das
Programm aus dem Charakter ab, was ein Fund haben sollte
(`from_character`). Wer nichts einrichtet, bekommt so trotzdem gute Funde
gemeldet; wer umrüstet, dessen Maßstab wandert mit.

Anlass war Peters erster Abend mit §4.66: „Die Items werden zwar
hervorgehoben und manchmal ertönt auch der Bass, aber sinnvoll ist das
noch nicht wirklich.“ Stufe 1 wertete für jeden Charakter dasselbe — ein
Steel Circlet (Energy Shield) schlug bei seinem Armour-Chieftain an.

- **Verteidigung** aus der ANGELEGTEN Rüstung, aber nur Arten, die
  mindestens die Hälfte der Teile tragen (ein Hybrid-Helm macht keinen
  ES-Charakter); ohne Rüstung aus der Grundklasse (Aszendenz → Klasse,
  Tabelle im Modul). Ein Rüstungsteil braucht MINDESTENS EINE gewünschte
  Art (Peter zu Armour/Evasion-Handschuhen: „Die Evasion spielt keine
  Rolle“); reines Evasion oder ES bleibt draußen. Schilde sind
  ausgenommen — Pohx' RF-Guide trägt bis 60 einen Spirit Shield zur
  Armour-Rüstung.
- **Life** wichtig, bei reinem Energy Shield ES wichtig und Life nett;
  Elementar-Resistenzen und Movement Speed wichtig, Chaos-Resistenz nett.
- **Schaden** aus den Tags der Haupt-Gem (aktive Gem in der größten
  Link-Gruppe) als nett; Waffenarten aus den angelegten Waffen.
- **Links:** 3-Links zählen bis Level 20, 4-Links bis Level 30, 5- und
  6-Links immer. Peter: „Die Sockel zählen nur am Anfang, wenn man noch
  wenig oder keine Währung hat.“
- **Maßstab je Teil-Art** (`Wishes.potential`): die vier höchsten Gruppen,
  die dort rollen können (`rollable_groups`, aus den Leitern der
  Mod-Datenbank), nie unter 9. Peter: „Handschuhe müssen anders behandelt
  werden als Stiefel oder Ringe.“ Die Rechnung steht in §4.66.

Die Gruppen (`GROUPS`) erkennen Mods an ihrer Identität (Zeile ohne
Zahlen), geprüft an den häufigsten Explicit-Identitäten in Peters
Mod-Sammlung.

**Bis v0.29.0 gab es dafür ein Fenster** je Charakter („Good-find
wishes…“: 30 Gruppen mit Stufen, danach unveröffentlicht eine Skala von
-2 Brick bis +4 Must have, eigene Einträge, Export). Peter, 2026-12-15:
„Im Prinzip brauchen wir ja den ‚Good finds wishes...‘ nicht mehr, oder?
Das erledigt ja jetzt die Priorities-Seite.“ Entfernt samt Brick und Must
have. `find-wishes-<Konto>.json` bleibt liegen, wird aber nicht mehr
gelesen. Eine allgemeine „Wanted“-Liste ohne Charakterbezug wurde
erwogen und verworfen: Bases, Uniques und Currency zeigt der Lootfilter
schon am Boden, das Programm sieht sie erst im Inventar.

#### 4.67.1 Der Rechtsklick auf eine Mod-Zeile (`ui/item_detail.py`)

In allen drei Ansichten (Peter: „im Item-Feld unten oder im Character-
Viewer-Item-Feld oder direkt im Doppelclick-Item-View“); was das Menü
anbietet, steht in §4.69.1.
- **Für wen:** im Character-Viewer dessen Charakter; sonst der gerade
  angezeigte, sonst der angepinnte (§4.65); sonst Untermenüs mit den
  Charakteren der Liga (`_menu_targets`).
- **Welche Zeile:** `ModLabel` (in `item_detail.py`, auch von der
  Doppelklick-Ansicht benutzt) macht jede explizite Mod-Zeile zu einem
  `<a href="mod:N">`; Qt meldet beim Überfahren `linkHovered`. Eine
  eigene Trefferrechnung über das Textlayout müsste Ränder, Umbruch und
  Ausrichtung des Labels nachbauen. Die Verweise tragen die Textfarbe
  inline (über die Palettenrolle Link zeichnete Qt sie unter Windows 11
  hellblau, FALLSTRICKE #108) und keine Unterstreichung — nativ
  gemessen: 0 abweichende Pixel gegenüber derselben Zeile ohne Verweis.
  Den Handzeiger, den Qt über Verweisen setzt, nimmt `ModLabel` zurück
  (ein Linksklick tut nichts). Außerhalb einer Mod-Zeile bleibt das
  gewohnte Kontextmenü (Kopieren in der Doppelklick-Ansicht).

Tests in `tests/test_find_wishes.py` und `tests/test_mod_menu.py`.

### 4.68 Vergleich mit dem angelegten Teil (`services/item_compare.py`)

Peter, 2026-12-15: „In Abhängigkeit von der Stufe des Chars bzw. des
dropbaren Itemlevels die maximal erreichbaren Werte für die
verschiedenen möglichen Tiers. Dazu die aktuellen Boni der angelegten
Items und dann in Abhängigkeit der prozentualen Verbesserung
berechnen.“ Dazu seine „Old“-Truhenfächer: alles, was er gegen Besseres
getauscht hat — der Prüfstein.

**Anzeige:** rechts neben dem Item-Namen im Detail-Panel eine Zeile,
z. B. „★ Upgrade +19% vs equipped Eternal Burgonet · Life +28, Fire
Resistance +41, Chaos Resistance +34, Life Regeneration −87.7 · Int −11“.
Urteile: ★ Upgrade, ≈ Similar, ▼ Worse, ✖ Brick. Der
Tooltip zeigt beide Teile Mod für Mod (Wert, Anteil, Stufe, Punkte).
Einzeilig und mit „…“ gekürzt (`ElidedLabel`): Ein Umbruch schöbe das
Panel über seine feste Höhe, und die Zeile darf ihre Breite nicht als
Mindestbreite festhalten (Size-Policy `Ignored`), sonst ließe sich das
Panel nicht mehr schmaler ziehen.
- **Gegen wen:** der angezeigte Charakter, sonst der angepinnte (§4.65) —
  der nur, wenn er in der Liga der gezeigten Truhe spielt. Ohne beide
  keine Zeile.
- **Keine Uniques, weder als Kandidat noch als angelegtes Teil**
  (`COMPARABLE_FRAMES`). Peter: „da ändern sich die Stats nicht und in
  der Regel kaufst du das Item oder du weißt wonach du suchst und wie es
  aussieht“. Ein angelegtes Unique misst sich zudem schlecht an der
  Liste — seine besonderen Zeilen stehen in keiner Gruppe. Verglichen
  werden identifizierte Magic- und Rare-Teile.
- **Welches angelegte Teil** (`rivals`): dieselbe Kategorie, bei zwei
  Ringen der schwächere (bei einem Unique- und einem Rare-Ring der Rare);
  eine andere Waffenart gegen die Haupthand, Schild/Köcher gegen die
  Nebenhand. Inventar-Items sind keine Gegner, ein angelegtes Teil wird
  nicht mit sich selbst verglichen.
- Ändert sich die Wunschliste (Rechtsklick oder Editor), rechnet die
  Zeile des gezeigten Teils sofort neu.

**Rechnung** (`score`): je Mod Stufe der Wunschliste × (Wert ÷ bester
bei diesem Charakter-Level erreichbarer Wert); „lieber nicht“ −1. Anders
als bei den guten Funden:
- **stufenlos statt Top/fast Top.** 52 Life gegen 79 ist kein
  Unentschieden, nur weil beide unter der obersten Sprosse liegen.
- **Alles zählt, was das Teil trägt:** implizite Mods, Werkbank-Crafts,
  fractured. Ein angelegtes Teil hat fast immer einen Craft.
- **Negative Werte sind ein Minus** (Unique-Nachteile wie −23 % Fire
  Resistance).
- **Links zählen nicht** (Peter, 2026-12-15: „Natürlich sind sie die
  wichtigsten Attribute, aber für den Vergleich nicht aussagekräftig, da
  du ja im Game selbst sofort mitbekommst, wenn ein Six-Link dropt. Und
  die Links holst du dir per Crafting.“). Eine erste Fassung ließ 5-/
  6-Links vor den Mods entscheiden.
- **Attribute nur als Differenz** („Dex −30“), nicht in Punkten — außer
  die Liste gewichtet sie. Peter: „Dexterity brauchst du auf irgendeinem
  Gegenstand“; ob ein Minus weh tut, entscheidet der ganze Charakter.
- **Urteil:** Differenz ÷ Maßstab der Art (derselbe wie bei den guten
  Funden, §4.67.1); ab +10 % Upgrade, ab −10 % Worse, dazwischen Similar.

**Bezugswerte** (`Knowledge.best_value`): zuerst die natürliche Leiter
der Kategorie (höchste Obergrenze bis zum Level, ohne erreichbare Sprosse
die unterste), dann die beste Leiter einer anderen Kategorie (Implicits:
das Chaos-Resistenz-Implicit des Amethyst Ring misst sich an der
Ring-Leiter), zuletzt die neuen **Zusatzwerte** (`Knowledge._extra`, je
Identität ohne Kategorie): Werkbank, enthüllte Veiled-Mods, Eldritch- und
Corrupted-Implicits, Essenzen, Einfluss-Mods — bei Mods mit mehreren
Werten jeder Wert einzeln, so wie das Spiel sie als Zeilen zeigt. Die
Tier-Leitern bleiben dabei unverändert (gegen den alten Stand an den
echten RePoE-Daten geprüft: 872 Leitern, alle gleich), Album und gute
Funde sehen nichts davon. Zwei Funde dazu in FALLSTRICKE #111.

**Gemessen an Peters Old-Fächern** (463 Magic/Rare-Teile, je Teil der
Charakter der Liga, bei dem es am schlechtesten abschneidet), seine
RF-Charaktere mit seiner Liste:

| Rechnung | vergleichbar | richtig | ähnlich | falsch |
|---|---|---|---|---|
| A Top/fast Top (gute Funde) | 294 | 258 | 25 | 11 |
| B stufenlos, nur Explicits, ohne Links | 294 | 269 | 0 | 25 |
| erste Fassung (Links ab 5 zuerst, Uniques als Gegner) | 331 | 307 | 18 | 6 |
| §4.68 (ohne Links, ohne Uniques) | 313 | 274 | 26 | 13 |

Ohne Links stehen 9 der 13 Fehler gegen dieselbe angelegte Brustrüstung,
einen 5-Link mit weißen Sockeln, dessen eigene Mods (additional Physical
Damage Reduction, „taken as Fire/Lightning Damage“) in keiner Gruppe der
Liste stehen. Mit diesen drei Mods als eigene Einträge (Essential) bleiben
8 Fehler. Die Probe liegt nicht im Repo (echte Daten).

Tests in `tests/test_item_compare.py` und `tests/test_mod_knowledge.py`;
Gegenprobe 36 Sabotagen, alle gefangen (eine — die Size-Policy — erst
nach geschärftem Test: Verkleinern statt nur Vergrößern); nach dem Wegfall
der Links zwei weitere für die Uniques.

### 4.69 Prioritätenlisten je Ausrüstungsplatz (`services/slot_priorities.py`, `ui/slot_priorities.py`)

Peter, 2026-12-15: „Das Filterthema gefällt mir noch nicht so richtig“ —
dazu eine Skizze des Character-Viewers: je Platz eine Liste, „sortiert
TopDown“, mit Zielwerten wie „> 70 Life“ und „> T3 Life“ aus Pohx'
Crafting Guide. Die frühere Wunschliste kannte je Gruppe EINE Stufe für
alle Plätze; hier sagt die Reihenfolge, was wichtiger ist, und das Ziel,
wie viel davon.

Hat ein Platz eine Liste, entscheidet sie: bei den guten Funden (§4.66),
beim Vergleich (§4.68), in der Spalte „Prio“ und beim Rechtsklick. Für
Plätze ohne Liste gilt die Ableitung aus dem Charakter (§4.67) — wer nichts einrichtet, verliert nichts, und wer
mit einem Platz anfängt, verliert die anderen nicht.

**Vorab gemessen:** Peters Skizze an seinem Bestand (Rares, Ziel voll
erreicht). 3 oder mehr Treffer: 40 % der angelegten RF-Teile, 9 % der
Old-Fächer, 3 % der übrigen Truhe; ab 70 % des Ziels 57 / 13 / 5 %.

**Anzeige:** zweiter Reiter „Priorities“ neben „Items“, ein Umschalter
für das ganze Fenster statt eines Reiters je Platz — so sind alle Listen
auf einmal zu sehen. Beide Ringe zeigen dieselbe Liste. Ziehen oder
Alt+Pfeiltasten sortiert, Doppelklick ändert, „+“ fügt hinzu, Entf
entfernt. Jede Änderung wird sofort gespeichert. In den Listen stehen
Kurznamen („≥ 17% DoT Multi“), im Tooltip der volle Name und was das
Level hergibt.

**Werte:** ein Katalog (`STATS`) mit lesbaren Namen, dazu jeder Mod, der
auf dem Platz natürlich rollt (`mod:<Identität>`). Auf welchen Plätzen es
Einfluss-, Veiled-, Eldritch- und Corrupted-Mods gibt, steht im Katalog;
Quelle sind die `spawn_weights` der RePoE-Daten. „Physical Damage
Reduction / taken as“ ist EIN Wert (Peter: zusammen „ein immenser Buff“).
**Ziele:** Zahl, Tier oder leer („Hauptsache, er ist drauf“). Tiers
bleiben als Tier gespeichert; wo es keine natürliche Leiter gibt (Life
Recovery, % max Life auf dem Gürtel), wird nach einer Zahl gefragt. Bei
Waffen gilt die Leiter der angelegten Waffenart.

**Datei:** `slot-priorities-<Konto>.json`. Eine unlesbare oder neuere
Datei wird als `.unreadable.json` beiseitegelegt statt überschrieben — die
Listen sind Handarbeit und stehen nur dort. Als Datei gespeichert ohne
Konto- und Charakternamen; die Knöpfe heißen „Load…“ und „Save as…“ (bis
v0.30.0 „Import…“/„Export…“) — „as“, weil jede Änderung beim Charakter
ohnehin sofort gespeichert ist. Beide Dialoge schlagen
`Dokumente\PoE-VIEW2` vor (beim Speichern angelegt), danach den zuletzt
benutzten Ordner (`slot_priorities/folder`, `list_folder`). Vorher stand
nur ein Dateiname im Vorschlag, und Windows öffnete im Arbeitsordner —
bei der Quellfassung der Projektordner, wo Peters
„RF-priorities_Leveling.json“ am 2026-12-22 neben dem Code lag.

**Name der Liste** (Peter, 2026-12-16: „den Namen der Liste, falls sie
importiert wurde, und einen *, falls Änderungen stattgefunden haben. Dann
kann man sich selber Templates anlegen“): oben links der Dateiname. Jeder
Charakter merkt sich dazu einen Abdruck des Standes in der Datei
(`SlotPriorities.belongs_to_file`, `changed`) statt eines Schalters — so
zählt jede Änderung, auch per Rechtsklick, und wer sie zurücknimmt, ist
den Stern wieder los. Beim Laden fragt
das Programm nur, wenn etwas verloren ginge: nicht bei einer unveränderten
Liste aus einer Datei. Ein Guide, der die Listen ersetzt, löst den Namen.
Mitgelieferte Vorlagen im Programm wurden gebaut und wieder verworfen; ein
Beispiel (RF, Leveling) liegt als Datei beim Release.

Das
Fenster speichert in das Konto, mit dem es geöffnet wurde.

Tests in `tests/test_slot_priorities.py`; Gegenprobe 27 Sabotagen, alle
gefangen. Nicht automatisch prüfbar ist der Zug mit der Maus selbst
(FALLSTRICKE #112), nur das Ablegen.

#### 4.69.1 Items an den Listen messen (`services/priority_score.py`, `ui/priority_column.py`)

**Treffer:** mit Ziel ab 70 % davon, ohne Ziel ab einem Drittel dessen,
was auf dem Level möglich ist (ohne diese Schwelle wurde ein Schild mit
12 % des möglichen Life und 8 % der möglichen Fire Res grün). Ein Ziel
sinkt auf den besten Wert, den das Charakter-Level hergibt. Implicits und
Crafts zählen, Doppel-Resistenzen bei beiden Einträgen.

**Spalte „Prio“:** Farbfeld, hinter dem Namen. Grün 2 Treffer, Blau 3,
Weiß 4 und mehr (auf hellem Grund fast Schwarz); die Deckkraft zeigt die
Stärke der Treffer, die Zahl steht klein dabei. Von Peter aus drei
Entwürfen an seinen echten Items gewählt. Ein Treffer oder keiner: nur die
Zahl, gedimmt. Sortiert wird nach Trefferzahl, dann Stärke; der Filter
versteht „>=3“; der Tooltip nennt jeden Eintrag, auch die fehlenden.
- Sichtbar nur, wo Listen gelten: der angezeigte Charakter, sonst der
  angepinnte in der Liga der Truhe (`_measuring_character`, wie beim
  Vergleich). Uniques und Unidentifiziertes bleiben leer.
- Gemessen wird erst beim Malen oder Sortieren und dann gemerkt;
  gemessen 2215 Teile in 0,11 s.
- Farbabstände gerechnet (CIEDE2000): volle Töne mindestens 33
  auseinander, die schwächsten mindestens 11, und mindestens 10 zum
  Grund, dunkel wie hell. Die Zahl hat auf jeder Stufe mindestens 4,5:1.

**Item-Feld:** die vorhandenen Balken vor den Mod-Zeilen, eingefärbt
(Peter: „die brauchen wir dann eigentlich nur noch einfärben“). Treffer
tragen die Farbe des Teils, Werte der Liste unter der Schwelle einen
zurückgenommenen Ton, alles andere Grau. Die Füllung bleibt, was sie war:
die Lage in der Tier-Leiter. Nur ein Wert der Liste ohne Leiter („+2 to
Level of Socketed AoE Gems“) bekommt einen Balken zum Ziel hin.

**Punkte für den Vergleich:** Anteil am Ziel × Gewicht; jeder Eintrag
wiegt 0,08 weniger als der über ihm, über das Ziel hinaus zählt ein
Viertel. Geeicht an Peters Old-Fächern (20 Kombinationen; das Ergebnis
hängt kaum am Gewicht, aber „über dem Ziel voll“ kostet 5 Fehler):

| Rechnung | richtig | ähnlich | falsch |
|---|---|---|---|
| frühere Wunschliste | 274 | 26 | 13 |
| Listen je Platz, Peters Skizze | 288 | 26 | 1 |

**Gute Funde:** hervorheben ab 3 Treffern oder ab 2 starken (80 %),
Orgelbass ab 4 oder ab 3 starken. An 64 Covens-Teilen 16 bzw. 2. Links
zählen hier weiter, aber nur auf einer Rüstungs- oder Waffenart des
Builds.

**Rechtsklick auf eine Mod-Zeile:** „Add Life to Ring priorities…“ öffnet
den Dialog für das Ziel; steht der Wert schon da, „Change …“ und „Remove
…“. Ein Mod, der in mehrere Werte fällt („Fire and Chaos
Resistances“), bietet jeden an; Jewels und Flasks haben keinen Platz.

**Mods mit zwei Zahlen** („Adds 46 to 80 Fire Damage“) zählen mit ihrem
Durchschnitt (`line_value`).

Tests in `tests/test_priority_score.py`; Gegenprobe 34 Sabotagen, alle
gefangen (fünf erst nach geschärften Tests).

#### 4.69.2 Listen aus einem Build-Guide (`slot_priorities.from_guide`)

„Fill from build guide…“ auf der Priorities-Seite: pobb.in-Link oder
Path-of-Building-Code (`pob_import.read_xml`, wie beim Baum-Import
§4.60.9). Builds führen Ausrüstungs-Sets je Levelabschnitt (Pohx' RF:
„Level 1-30“ bis „Lvl 90+“); vorgewählt ist das zum Level passende: das
engste, das es enthält, sonst das mit der höchsten Untergrenze darunter
(`choose_set`).
- **Je Platz, was der Guide dort auf dem Teil hat**, mit seinem Wert als
  Ziel — bei einer Spanne das untere Ende, bei zwei Ringen der kleinere.
  Als Treffer zählen ohnehin schon 70 % davon.
- **Reihenfolge:** was auf den meisten Teilen steht, zuerst. Die Zeilen im
  Guide stehen nur nach Präfix und Suffix.
- **Nicht übernommen:** Uniques (samt ihrer festen Werte), Implizite,
  Nachteile, Flat- und Prozent-Rüstung (zusammen ergeben sie den Wert des
  Teils; als einzelne Ziele wären sie irreführend) und Mods ohne Gruppe
  („increased Stun and Block Recovery“).
- Sind schon Listen da, fragt das Programm: ersetzen oder nur leere
  Plätze füllen.
- Basis → Kategorie über RePoE; bei Magic-Items steckt die Basis im Namen
  („Cauterising Jingling Spirit Shield“), gewählt wird die längste
  bekannte; „Two-Stone Ring (Fire/Cold)“ wird abgeschnitten.

Am echten Guide geprüft: neun Sets, auf Level 73 „Level 61-80“ mit zwei
bis sechs Einträgen je Platz. Gegenprobe 17 Sabotagen, alle gefangen.

#### 4.69.3 Flaschen, Juwelen, Maps und Element-Resistenzen (2026-12-21)

Peter: "Wir könnten Flaschen, Jewels und Maps zur Priority-Liste
hinzufügen. Und noch den Zusatz-Punkt 'Elemental Resistance', da ich
mittels Harvest-Crafting die Resistenzen umwandeln kann." Seine
Entscheidungen auf Nachfrage:

- **Flask:** eine Liste für alle Arten. Flaschen-Mods stehen in RePoE in
  der Domain `flask`, die Basen in vier Klassen (LifeFlask … UtilityFlask);
  `mod_knowledge` kannte beides nicht und führt sie seither als Kategorie
  "Flask" (`FLASK_CATEGORIES`) — damit haben Flaschen-Mods auch Tier-Balken.
- **Jewel:** normale und Abyss-Juwelen, keine Cluster (die leben von
  Notables und Enchants). Ausgeschlossen am Namen der Basis
  (`slot_priorities.slot_of_item`), auch beim Guide-Import.
- **Map:** eine reine Wunschliste. Was eine Map bringt, steht als
  Eigenschaft darauf (Item Quantity, Item Rarity, Monster Pack Size, seit
  Covens Atlas Drops), ihre Mods sind fast nur Nachteile. Erkannt an der
  Basis ("Map (Tier 16)", vor Covens "Cemetery Map") — NICHT über
  `item_category`, nach der die Mod-Sammlung ordnet. Covens schreibt
  "[AtlasDropScaling|Atlas Drops]" in den Namen der Eigenschaft;
  `get_property_value` findet seither auch den lesbaren Namen.
- **Elemental Resistance** (`combine="max"`): der stärkste einzelne Mod.
  Peter: "Ich kann nur einen Mod innerhalb des gleichen Tiers ändern,
  daher zählt hier der höchste Wert."
- **Total Elemental Resistance** (`combine="elements"`): die Summe, eine
  Zweier-Zeile doppelt, "all Elemental" dreifach, Chaos nicht. Peter, kurz
  darauf: "für andere Skillungen macht das durchaus Sinn den Total Res mit
  einzubeziehen."

Die drei Listen stehen im Character-Viewer in Feldern, die die Puppe frei
lässt (`paperdoll.EXTRA_PRIORITY_SLOTS`: rechts oben, links und rechts
unten), damit das Fenster nicht wächst. Der Guide trägt die beiden
Sammel-Einträge nicht ein — sonst stünde jede Fire-Res-Zeile dreimal da;
im Rechtsklick auf eine Resistenz-Zeile werden sie angeboten. Den
Vergleich mit dem Angelegten (§4.68) gibt es für die neuen Listen nicht.

Tests in `tests/test_priority_extras.py`; Gegenprobe 13 Sabotagen, alle
gefangen (eine erst nach einem schärferen Testfall).

### 4.70 Markierung des angezeigten Eintrags (`ui/shown_marker.py`)

Peter, 2026-12-16: „Mir ist gerade aufgefallen, dass ich aus Versehen mein
Truhenfach markiert hatte und mich gewundert habe, warum sich mein
Inventar nicht aktualisiert.“ Charakterliste und Truhenbaum hatten jede
ihre eigene Qt-Auswahl, beide im selben Grau (#393939 auf #2d2d2d, 1,19:1),
unabhängig vom Fokus. Nach einem Klick auf ein Fach sah der Charakter
weiter aktiv aus.

- **Zwei getrennte Dinge:** Qts Auswahl (grau) folgt dem Klick, auch wenn
  das Fach noch lädt, und im Baum dem Herkunfts-Fach der gewählten Zeile.
  Die blaue Markierung folgt allein der Tabelle. `MainWindow._mark_shown`
  setzt sie; jede Stelle, die die Tabelle für eine andere Ansicht füllt,
  ruft es.
- **Immer nur eine Liste:** Beim Wechsel verliert die andere auch ihr
  Grau. Suche und „All Tabs“ markieren nichts, eine Mehrfachauswahl alle
  ihre Fächer.
- Qts Auswahl zieht nur beim Wechsel der Ansicht nach, nicht bei jedem
  Aktualisieren — sonst verlöre ein angeklicktes, noch ladendes Fach
  alle paar Sekunden sein Grau.
- `CharacterList.set_characters` merkt sich `selectedItems()` statt
  `currentItem()`: Das bleibt nach `clearSelection()` stehen und wählte
  den Charakter beim nächsten Neuaufbau wieder an.
- **Kein eigener Tastatur-Fokus:** Er entscheidet nicht, was aktualisiert
  wird; eine zweite Markierung wäre wieder missverständlich.
- **Farben** (`theme.SHOWN_COLORS`, gerechnet): #1c5288 gegen den
  Listengrund ΔE 22,9, Weiß darauf 8,0:1. Abgeblendete Namen (§4.7.2)
  werden auf dem Blau zur normalen Textfarbe, sobald sie unter 4,5:1
  fielen; das Türkis frisch geladener Fächer (4,9:1) bleibt.
- **Statuszeile:** „Single — WitchOfPeter — next update in 8s“, bei Auto
  „… + other tabs“. Der Stash-Modus hat kein festes Ziel und nennt keins.

Dabei gefunden: Bei einer Mehrfachauswahl läuft das Aktualisieren des
zuvor offenen Charakters absichtlich weiter, `_on_character_items` setzte
dabei aber auch die Tabelle auf ihn zurück. Gegenprobe: 17 Sabotagen, alle
gefangen.

### 4.71 Labyrinth-Bestenliste und Stoppuhr (`services/lab_runs.py`, `ui/lab_board.py`)

Peter, 2026-12-18, nach dem ersten Speedrun mit dem Häkchen (§4.59):
"wenn wir schon einen Speedrun machen, können wir uns ja auch eine
Tabelle mit den Top-Zeiten machen. Top 10 der letzten Läufe und eine
All-Time-TopTen oder TopThree … am Ende des Labs die Gesamt-Tabelle. Und
bitte mit gut sichtbarer Uhrzeit, weil die Zeit vergeht hier bei solchen
runs sehr schnell." Gemeint ist die echte Uhrzeit; "eine laufende
Stoppuhr ist eine gute Idee, evtl. optional".

**Der Run aus der Client.txt** (`lab_runs.runs_from_stays`): Beginn =
Eintritt in die erste Kammer nach der Plaza, Ende = Izaros Todeszeile im
Endraum (`_end` in der Kennung). Die Schatzkammer danach zählt nicht.
Ohne Todeszeile ist der Run abgebrochen (ein Tod schickt in die Plaza)
und fehlt in jeder Liste. Die Lab-Stufe kommt aus dem Präfix der
Kammer-Kennung (`1_`/`2_`/`3_Labyrinth`, `EndGame_Labyrinth`), nicht aus
dem Level der Plaza (immer 33). Je Kammer ein Split (Name, Sekunden) —
gespeichert für die geplante Anzeige beim Kammerwechsel, noch nicht
angezeigt.

**Die Todeszeilen sind ausgezählt:** poewiki.net sperrt automatische
Abrufe (Anubis). In Peters Log: 52 Endräume, 48-mal der Kampfbeginn "An
aspirant can afford to be promising …", danach genau sieben verschiedene
Schlusszeilen mit zusammen 48 Treffern, keine je außerhalb eines
Endraums (`zone_watcher.DEATH_LINES`). Sie stehen beim Beobachter, weil
er sie live meldet (`izaro_defeated`); `lab_runs` importiert sie von
dort, umgekehrt wäre es ein Ring-Import. An Peters Log: 54 Runs, 48
beendet (Merciless 35, Normal 5, Cruel 5, Eternal 3).

**Ablage** `lab-runs-<Konto>.json`, nur beendete Runs: Die Client.txt
gehört dem Spiel, wer sie leert, behält seine Zeiten. `refresh` legt
Gespeichertes und frisch Gelesenes zusammen (Schlüssel: Beginn + Stufe).
Gelesen wird die ganze Datei bei Izaros Tod: 0,1 s für 14 MB.

**Fenster** (`LabBoard`): gebaut wie die /kills-Erinnerung — ohne
Rahmen, oben, ohne Fokus, oben links auf dem Bildschirm des Spiels
(zuerst oben mittig; Peter: "das stört es momentan beim Loot
einsammeln" — die Beute liegt nach Izaros Tod in der Raummitte). Die
letzten zehn stehen nach Zeit sortiert, die schnellste oben. Ist die
Liste an, verschwindet die Stoppuhr bei Izaros Tod sofort (beide stehen
links, die Endzeit steht ohnehin groß in der Liste);
schließt nach 20 s, bei einem Klick oder mit "Close". Die Uhrzeit
dreifach groß oben rechts, darunter Zeit und Platz ("New best time!" /
"#4 of 35"), links die letzten zehn, rechts die besten drei, der Run in
beiden hervorgehoben. Rahmen gold bei neuer Bestzeit, sonst blau.
Gerechnet gegen den Grund #1e1e1e: Blau #5fb0ff 7,3:1, Gold #fbc02d
10,1:1. **Falle:** Beim zweiten Anzeigen lagen die alten Zeilen sichtbar
unter den neuen — `deleteLater` wirkt erst in der nächsten
Ereignisrunde; die alten Labels werden jetzt sofort versteckt und
abgehängt.

**Stoppuhr** (`LabStopwatch`, standardmäßig aus): startet beim Schritt
aus der Plaza in eine Kammer (`MainWindow._track_lab_run`; nicht bei
einem Programmstart mitten im Lab), steht links im oberen Drittel (oben
mittig liegt im Kampf Izaros Lebensleiste, oben links die Buffs, oben
rechts die Minikarte), hält bei Izaros Tod gold an und verschwindet nach
20 s oder beim Verlassen des Labs — mit eingeschalteter Liste sofort. **Falle
(Peter: "Die Stopwatch war nicht sichtbar"):** Er hatte PoE-VIEW2 in der
Plaza neu gestartet; der eigene Merker der vorigen Zone war leer, und
"aus der Plaza" galt nicht. Jetzt springt der Zonen-Verlauf ein, in den
`_seed_running_stay` die laufende Zone beim Start nachträgt. Die Bestenliste kommt trotzdem aus dem
Log, nicht aus der Stoppuhr. Einstellungen `lab/board` (an) und
`lab/stopwatch` (aus) im Reiter "Zone Refresh"; das normale Fenster
`LabBoardDialog` hinter "🧰 Extras → 🏆 Lab" startet auf der Stufe des
jüngsten Runs.

**Kammer-Zeiten** (`ChamberSplit`, Einstellung `lab/splits`, an):
"Die Tabelle jeweils für die jeweilige Zone, beim wechsle kurz
einblenden". Beim Schritt von Kammer zu Kammer derselben Stufe (nicht aus
der Plaza) liest `_show_chamber_split` die Runs aus der Client.txt — der
Wechsel steht dort schon, die verlassene Kammer ist damit der letzte
Split des laufenden Runs (`lab_runs.current_split`). Verglichen wird mit
`chamber_times`: alle Durchgänge dieser Kammer-KENNUNG auf dieser Stufe,
aus beendeten und abgebrochenen Runs, ohne Endräume (dort endet der
Split mit Izaros Tod). Die Kennung statt des Namens, weil "Estate Path"
in Peters Log zwei Kammern heißen (`OH_straight`,
`OH_straight_bottleneck`); `Split` trägt sie deshalb seit diesem Schritt
mit, Runs aus der ersten Fassung (nur Name, Sekunden) laden mit leerer
Kennung. Oben links, 253×111 Pixel nativ, endet damit über der Stoppuhr;
nach 6 s oder bei Klick weg, beim Erscheinen der Bestenliste sofort. An
Peters Log: 28 Durchgänge allein für `3_Labyrinth_OH_straight`. 15
Sabotagen, eine rutschte zunächst durch (Selbstschließen nur am
laufenden Timer geprüft).

**Falsche Türen** (Peters Log: sieben Kammern mit 2–5 s, als Bestzeit
unschlagbar; die Kammer davor zerfiel in zwei zu kurze Teile): Eine
Kammer-Instanz ist (Kennung, Seed) — der Seed bleibt bei der Rückkehr
gleich. Sie zählt als Split erst, wenn man aus ihr in eine noch nicht
besuchte Instanz weitergeht, mit der Summe aller Besuche; Reihenfolge
nach erstem Betreten. Das fängt auch das Hin und Her A → B → A → B ab.
`LabRun.last_split` ist die Instanz, die der jüngste Schritt verlassen
hat, und `None` nach einer Rückkehr — dann wird nichts eingeblendet.
Live bleibt eine Lücke: Beim Schritt IN die falsche Tür ist noch nicht
bekannt, dass man umkehrt; die Einblendung zeigt dann den ersten Teil
der Kammer davor. Die Gesamtzeit des Runs ist davon unberührt.

**Zusatz der Kennung** (`variant_of`, `chamber_label`): "bottleneck 1/2",
"bottleneck", "door" — im Spiel nicht zu sehen, aber vier verschiedene
"Sepulchre Halls" in Peters Log. Peter: "beschrifte die Kammern
zusätzlich noch mit dem Zusatz".

Gegenprobe: 22 Sabotagen, alle gefangen. Vier rutschten zunächst durch
(Hervorhebung nur in einer Liste, Vorwahl der Stufe, Start ohne Plaza,
Fenster trotz abgeschalteter Liste), eine weitere, weil der Test seine
Fälle aus der sabotierten Liste selbst ableitete; die Tests sind
nachgezogen.

### 4.72 Wo liegt das Item im Spiel? (`ui/item_location.py`)

Peter, 2026-12-19: "Kann man eigentlich ein Truhenfach per
Slash-Command oder so direkt in PoE öffnen?" Nein. Die Trade-Seite kann
es, weil GGGs eigener Server den Auftrag ans Spiel schickt; die
öffentliche API kann nur lesen. Ein Programm, das das Fach per
simulierter Eingabe öffnete, verstieße gegen GGGs Regeln. Die alten
Trade-Helfer haben deshalb auch nichts geöffnet, sondern nur einen Rahmen
über das Raster gelegt. Peter: "Es reicht ja in der Regel, das
Truhenfach bzw. Char-Inventar zu wissen und wo der Gegenstand ungefähr
ist. Und das Gitter ist ja bekannt."

**Suchtext für Ctrl+F** (`search_text`, Rechtsklick-Menü direkt unter
"Copy item text"). Der Name in Anführungszeichen, damit er EIN Begriff
bleibt (Spielregel wie §4.11): identifizierte Uniques und Rares über den
Eigennamen, alles andere über `typeLine`. Unidentifizierte und
Normal-Items tragen keinen Eigennamen, ihre Basis trifft viele — dort
grenzt `ilvl:N` ein. Zwei Eigenheiten der Spielsuche:

- Sie liest Begriffe als regulären Ausdruck. Regex-Sonderzeichen werden
  zum Punkt, der auf jedes Zeichen passt, also auch auf das
  ursprüngliche. Real betrifft das nur die Klammern in "Map (Tier 10)",
  10.281 Items in Peters Cache.
- Sie nimmt höchstens 50 Zeichen — so kennen es die Regex-Seiten wie
  poe.re, nicht selbst gemessen. Ein zu langer Name wird gekürzt, der
  Anfang trifft weiter; `ilvl:N` bleibt stehen. Betrifft real kaum etwas:
  29 von gut 60.000 Namen in Peters Cache sind 50 Zeichen oder länger.

Die Statuszeile nennt beim Kopieren das Fach (`place_text`), denn die
Suche wirkt nur im gerade offenen Fach.

**Tooltip mit Mini-Raster** (`tooltip_html`) über der ganzen Zeile. Nur
Mods und Prio zeigen ihre eigene Erklärung, sofern die Zelle eine hat
(`ItemTableModel._tooltip`). Die erste Fassung hing nur an Icon, Tab und
Position, damit der Tooltip über dem Namen nicht stört. Die Tab-Spalte ist
bei einem einzelnen Fach aber aus und Position stand bei Peter an elfter
Stelle, übrig blieb das Icon — er hielt den Tooltip für kaputt. Das
Raster ist ein gemaltes PNG, als `data:`-URL ins Tooltip-HTML gelegt —
Qts Rich-Text zeigt das nativ, geprüft. Die Rastergrößen sind an Peters
Cache gemessen (gut 70.000 Truhen-Items): Normal- und Premium-Fach
12×12, Quad-Fach 24×24, Charakter-Inventar 12×5; jedes Item trägt `w`
und `h`. Spezialfächer (Währung, Fragmente, Maps, Uniques, Gems, …)
zählen mit `x` nur ihre Plätze durch, bis 254 — ein Raster daraus wäre
erfunden, dort steht stattdessen ein Hinweis auf Ctrl+F. Den Fachtyp
kennt nur das Hauptfenster (`_tab_type_of` über `_stash_trees`); das
Model fragt ihn über `tab_type_source` ab, wie `rater_source` (§4.69).
Keine Tab-ID heißt Charakter-Item: Rucksack, angelegt (Beschriftungen
aus `paperdoll.DOLL_SLOTS`), Flaschenplatz, Juwel im Passiv-Baum oder ein
Platz am Wickerman (`WICKERMAN_SLOTS`, Covens). Dessen Teile hängt
`get_character_items` an die Ausrüstung an; in der Tab-Spalte steht über
`slot_text` der Platz im Klartext statt `VisceraLeg`.

Damit der Tooltip auch erscheint, während das Spiel den Fokus hat,
trägt das Hauptfenster `WA_AlwaysShowToolTips` (FALLSTRICKE #117).

Normal- und Quad-Fach erscheinen gleich groß (144 px), wie im Spiel.
Farben gerechnet: leere Zelle gegen Gitterlinie 1,75:1, Item gegen leere
Zelle 4,56:1. Das Bild bringt seinen eigenen Grund mit und hängt damit
nicht an der Tooltip-Palette.

Gegenprobe: 8 Sabotagen (Regex-Ersatz, ilvl, 50-Zeichen-Grenze,
Quad-Größe, Itemgröße, Tooltip-Spalten, Menüplatz, Verdrahtung des
Fachtyps), alle gefangen.

### 4.73 Delve beobachten (`services/delve_log.py`, `ui/delve_window.py`)

Peter, 2026-12-20: "Kannst du dir nochmal den Delve-Bereich anschauen …
Momentan fühlt sich das irgendwie leer an", dann: "Wir könnten erstmal ein
Fenster mit den Rohdaten bauen und Delve beobachten. Also nicht über dem
Spiel als Hud sondern ein ganz normales Fenster. Meine Idee geht eher
Richtung Sulphite-Verbrauch und Delve-Geschwindigkeit mit Graph."

**Was die Quellen hergeben** (nachgesehen am 2026-12-20): Die Client.txt
kennt Laden, Monsterlevel, Tode, Verkäufe und `/kills`, die API den
XP-Zuwachs. Tiefe, Azurite, Sulphite, Biom und Knotentyp stehen nirgends;
Niko kommentiert einen Sulphite-Fund, nennt aber keine Menge. Ausrechnen
lässt sich der Verbrauch nicht, er hängt an Entfernung und Zieltiefe.
Deshalb trägt der Spieler Stände ein, nach dem Muster von `/kills`: Erst
zwei Ablesungen ergeben eine Aussage.

**Ausflug** = vom Betreten der Mine bis zur ersten anderen Zone, nur mit
mindestens einem Abschnitt außerhalb der Basis. Er endet außerdem, wenn das
Spiel geschlossen wird (letzte Logzeile davor), und nach mehr als einer
Stunde AFK: In Peters Log stand er über Nacht in der Mine, 1449 Minuten.
45 Ausflüge seit April, gelesen in 0,12 s. **Abschnitt** = Ladevorgang,
kein Knoten (poe-verhalten.md).

**XP** schreibt `MainWindow._note_delve_xp` mit, auch bei geschlossenem
Fenster. Nur Zuwächse, deren Kampfzeit zu mindestens 95 % Delve ist; eine
Map dazwischen ließe sich nicht abtrennen. Zuerst musste ALLES Delve sein,
da kosteten elf Sekunden Abstecher in eine Map zehn Minuten Mine (Peters
erster Ausflug mit dem Fenster, 2026-12-20). Anders als bei der Zonen-Tabelle
(§4.56) zählen Tode und Verluste mit, es sind Rohdaten.

**Knoten** (`nodes`): die Strecke von einer Ablesung zur nächsten
DESSELBEN Ausflugs (5 Minuten Spielraum davor und danach). Peter: "Wir
haben ja jetzt mit dem kills command auch den genauen Start des Delvens
und beim rausporten auch das Ende." Ein Klick ohne Knoten unter der Maus
ist nur ein Ende; fehlt das letzte, endet der Knoten mit dem Ausflug.
Sinkt der Stand nicht, wurde der Knoten nur angesehen. Steigt er, gilt der
Preis von der Karte, ohne ihn fällt die Strecke weg. Über Ausflüge hinweg
wird nie gerechnet: Dazwischen liegen Maps, und eine Auffüllung, die
kleiner ist als der Verbrauch, fiele nicht auf.

**XP je Knoten werden nach Kills verteilt.** GGG veröffentlicht XP erst
beim nächsten Laden, ein Zuwachs deckt oft mehrere Knoten und das
Herumstehen dazwischen. Zuerst wurde nach Zeit geteilt: Ein Knoten mit 356
von 655 Kills bekam 1,5 von 6,75 Mio., jetzt 3,7. Fehlt an einer Grenze
der Kill-Stand, gilt für den ganzen Zuwachs die Zeit; beides zu mischen
zählte doppelt. Ungenau bleibt es, ein Kill ist nicht immer gleich viel
wert, deshalb steht "≈" davor. Solange die XP fehlen, steht nichts da
statt 0.

**Bosse** (`services/delve_bosses.py`): Der Name eines Knotens verrät bei
vielen den Boss, Tabelle und Tooltips nennen ihn. Quelle ist poewiki.net,
im Spiel nicht gegengeprüft.

**Symbole** (`node_kinds`, `NODE_SYMBOLS`; Peter: "mach die Kleinigkeiten:
… Symbole"): ♛ Stadtboss (die drei aus "Major Bosses"), ⚔ Boss, ◆ Azurite
(Cavity, Vault, Fissure), ✦ Fossilien (die Biom-Knoten mit "Contains
Fossils"), alle aus poewiki.net "Delve". Mehr verrät der Name nicht: Was ein
allgemeiner Knoten wie "Infested Warren" bringt, zeigt das Spiel nur am
Symbol auf der Karte, und das liest der Ring nicht. Von Peters 35 Knoten in
Covens (Stand 2026-12-21) bekamen 25 ◆, vier davon ⚔ (zwei Fissures, ein
Frigid Recess, ein Smuggler's Stash), acht kein Zeichen, vier davon ungelesen.

- Die Knotenspalte zeichnet mit "Segoe UI Symbol" als zweiter Schrift
  (`SYMBOL_FONT`). Nativ gemessen am 2026-12-21: Ohne sie holt Qt ⚔ aus
  "Segoe UI Emoji" (bunt, auf hellem Grund blass) und ♛ aus "MS UI Gothic"
  (bei 9 pt ein Klecks). Ein U+FE0E dahinter änderte nichts.
- Der Spaltenkopf erklärt die Zeichen (`NODE_LEGEND`). Qt behält die
  Kopfzellen beim Umbenennen samt Tooltip, unter "All events" wird er
  deshalb ausdrücklich geleert.
- Farbig (`SYMBOL_COLORS`, `SymbolDelegate`; Peter: "Kannst du Symbole
  farbig machen?"): Azurite blau wie im Spiel, Boss rot, Stadtboss gold,
  Fossilien orange, je Helligkeit ein Satz. Gegen die nativ gemalten
  Zeilen (dunkel #2d2d2d/#393939, hell #ffffff/#f6f6f6) mindestens 4,8
  bzw. 4,4 : 1; CIEDE2000 zwischen Gold, Rot und Blau 30–58, Orange zu Gold
  und Rot nur 15–18, dort trennt die Form. Eine Zelle kennt nur eine
  Schriftfarbe, deshalb malt ein Delegate die Zeichen einzeln. Eine
  gewählte Zeile malt weiter der Stil: Windows 11 hell schreibt dort
  schwarz, nicht in `HighlightedText`, der eigene Weg ergab in der Zeile
  weiß neben schwarz (nativ gesehen 2026-12-21).

**Eingabe von Hand** (`ReadingDialog`, Peter: "Eingabefelder ins Menü"):
Sulphite und Tiefe hinter "Add reading…" statt im Kopf, seit der Ring beides
liest. Nicht modal, damit das Spiel daneben bedienbar bleibt. Enter im Feld
trägt genau einmal ein; Unsinn lässt den Dialog offen, das Feld markiert.

**Die beste Tiefe** (`services/delve_depth.py`). Peter: "In erster Linie
zählt momentan für mich die optimale Tiefe fürs Delven herauszufinden, d.h.
leichte Gegner (keine Tode und schneller Progress) bei vielen XP."

- Gerechnet wird XP je Monster nach der Level-Strafe, geteilt durch sein
  Leben. Das ergibt einen flachen Gipfel; als guter Bereich gilt alles ab
  97 % davon: Level 85 → Tiefe 69–89, 86 → 74–113, 88 → 101–145. Tiefer als
  145 nie, dort wächst nur noch das Leben. Grundwerte von poewiki.net.
- Graph "Depth, with the best range" (Peters Idee: "die aktuelle Tiefe mit
  Grenzlinien ober- und unterhalb"): ein Balken je Knoten, der Bereich als
  Band dahinter, Balken außerhalb grau. Jeder Knoten bekommt den Bereich
  seines damaligen Levels (`Node.character_level`, aus der XP-Meldung, die
  ihn abdeckt, sonst der nächsten innerhalb 30 Minuten; Peter: "da ich heute
  Nacht um 2:00 noch keine 87 war"). Die Bänder stoßen ohne Lücke
  aneinander, an der Achse stehen die Grenzen des jüngsten. Das Level von
  damals kommt zuerst aus den Aufstiegen der Client.txt ("… is now level
  88", `level_timeline`, für den Charakter, der laut Liga-Marken gerade
  spielte; Peter: "nimm das Level aus der Client.txt"), sonst aus den XP.
  An Peters 35 Knoten in Covens hatte damit jeder ein Level, vorher fehlte
  es dem ersten, und das heutige stand als Band daneben (101–145 für 88 an
  einem Knoten auf Level 84). Ist es unbekannt, gibt es kein Band, der
  Balken bleibt grau (`Bar.fallback`); nur der Vergleich nach Tiefe nimmt
  den heutigen. Die Balkenfarbe geht wie der Grund der
  Mini-Karte mit der dritten Potenz des erwarteten Anteils von Grau nach
  Grün (`BarChart.colour_of`, Peter: "mach die Balkenfarbe als Verlauf");
  Grau statt Schwarz, sonst verschwände ein Balken auf dem dunklen Grund.
  Die Achse beginnt knapp unter dem flachsten Balken oder Band, auf Zehn
  abgerundet ("die Achse ab 60"): Ab 0 sahen 70 und 80 gleich aus.
- Graph "XP per hour, by depth": die eigenen Ergebnisse dazu, je
  Monsterlevel und nur aus der Zeit IN den Knoten, immer über alle
  Ausflüge. Die Rechnung kennt weder Knotenart noch Boss noch den Schaden,
  den der Charakter aushält. Ältere Knoten tragen die Strafe ihres
  damaligen Levels, das ist nicht herausgerechnet.
- Ohne gelesene Tiefe gilt die Spanne des Monsterlevels im Abschnitt.

**Tabelle: eine Zeile je Knoten** (`node_rows`, Peter: "fang mit einer Zeile
je Knoten an"). Ein Klick ergab vorher drei Zeilen (Ablesung, Knoten,
`/kills`), dazu Laden und XP; was ein Knoten gebracht hat, stand im
Details-Text. Jetzt Spalten für Tiefe, Level, Dauer, Kills, XP, XP/h und
Sulphite, dazwischen nur Einstieg, Tod, Händler und Ausstieg. Die
Rohdaten bleiben unter "All events", der CSV-Export schreibt sie immer.

- Grundlage ist `nodes`, das einen Klick ohne Verbrauch überspringt. Das
  behebt nebenbei den aufgehaltenen Klick: Am 2026-12-20, 20:44 hielt der
  Ring wegen 2/3 Dynamit auf, nach dem Auffüllen stand derselbe Knoten
  zweimal in der Tabelle.
- Den Knoten, in dem man steckt, kennt `nodes` erst nach dem nächsten
  Klick; `running_node` zeigt ihn vorher als "running".
- Löschen entfernt beide Ablesungen des Klicks (Stand und Knoten).
- Spalte *Azurite* (Peter: "die gefarmten Azurite im jeweiligen Abschnitt"):
  Vorrat beim nächsten Klick minus der beim eigenen, aus dem Text der
  Ablesung (`azurite_in`). Sinkt er, wurde in der Basis aufgefüllt oder
  aufgerüstet, dann steht nichts da.

**Je Liga** (`of_league`). Peter fragte, ob die Mine charakterübergreifend
ist. poewiki.net (Delve): "Progress through the mine is shared among all a
player's characters in a league; different leagues will have different
Azurite Mines", ebenso Sulphite und die Tiefe des Schachts. "All 59 trips"
mischte aber alle Ligen seit April. Jetzt zählen nur Ausflüge der Liga, in
der gespielt wird (`_active_league`, wie die Mini-Karte), zugeordnet wie in
der Zonen-Tabelle (`_league_lookup`, rund 50 ms). An Peters Daten: 21 von
59 Ausflügen in Covens, alle aus dem Dezember dabei. Ein laufender Ausflug
gehört immer dazu. XP, Tode und der Level sind dagegen Sache des
Charakters; seit dem 2026-12-20 trägt jeder XP-Eintrag seinen Namen
(`XpGain.character`). Gefiltert wird danach noch nicht: In Covens spielt
bisher nur einer.

**Kacheln** (`ui/delve_tiles.py`, Peter: "ja, mach die Kopfzeile mit
Kacheln"): links der Ausflug (Zeit in der Mine, XP/h, Sulphite, Tode, beste
Tiefe), rechts der zuletzt gelesene Vorrat. Vorher zwei Textzeilen, in
denen 3/10 Flares untergingen. Flares und Dynamit werden gelb, sobald etwas
fehlt, rot unter der Hälfte; Tode rot ab einem. Die Schrift der Stufen ist
je Helligkeit gewählt und am gemalten Pixel gegen den Grund der Kachel
gemessen: dunkel 6,0 und 8,1 : 1, hell 6,5 und 6,4 : 1. Die Vorratskacheln
gibt es nur mit Lese-Knopf, ohne ihn liest niemand den Vorrat.

**Hinweis "nicht aufgefüllt" unter dem Ring** (`restock_html`, Peter,
2026-12-24: "nicht schnell erfassbar ... bring evtl etwas Farbe da
rein"). Vorher fünf gleich aussehende weiße Zeilen mit rotem Rahmen.
Jetzt gegliedert: groß und rot "NOT RESTOCKED", je Vorrat eine Zeile
(Symbol, Name, Zahl, ✓/✗) in den Stufen der Kacheln, klein und grau der
Ausweg, darunter das Gelesene mit farbigem ✓/✗. Nur dieser Hinweis ist
Rich Text; `Notice.text` behält die schlichte Fassung (Tests). Gemalt wird
sofort (`paint_now`), bis dahin ist er durchsichtig (FALLSTRICKE #132). Farben
gegen den Grund #14181d gerechnet: Rot #ff7b6b 7,0, Gelb #ffd166 12,4,
Grün #86d67a 10,1, Grau #aab3bd 8,4 : 1 (DASH_BAD als Schrift nur 4,1).

**Wie voll der Vorrat sein muss, nach der Strecke** (Peter, 2026-12-24:
"je mehr Sulphite verbraucht wird, desto mehr Abzweigungen sind
unterwegs, desto mehr Flares benötigen wir. Bei kleinen Strecken ist es
ja OK wenn ich 10/11 Flares habe"). Die Stufen standen
zuerst nach festen Sulphite-Grenzen (unter 250 zwei Flares, unter 400
einer). Das passte nicht: Peter, "da bei niedrigen Tiefen alle Strecken
unter 250 Sulphite sind und bei hohen Tiefen die kleinen Strecken auch
über 400". An seinen 44 Knoten gemessen: **Kosten = Grundpreis der Tiefe
(`delve_depth.base_cost`) × 1,0, 1,9 oder 2,7** (30, 9 und 1 Knoten; dazu
wenige Ausreißer: flache Tiefen, 1,8× auf Tiefe 92, erkundete Wege für 2
und 17). Das Wiki bestätigt nur "depends on the distance between the two
nodes and the depth of the destination node". Der Faktor ist die Länge
der gestrichelten Linie: Das Spiel wählt selbst den Startpunkt, portet
dorthin, und die Linie von dort zum Ziel ist die Fahrt (Peter; zuerst
hatte ich ein Zwischenfeld mitgezählt). Genau auf ihr braucht man die
Flares. Regel (`_FAHRTEN`, `trip_kind`): unter 1,45× kurz (2 Flares,
1 Dynamit dürfen fehlen), unter 2,3× mittel (je 1), sonst lang (nichts).
Dynamit kurz "immer voll", dann eine Stufe sparsamer als die Flares
(Peter: "Danymite wird in der Regel nur bei Mauern benötigt"). Ohne
gelesene Kosten oder Tiefe gilt voll. Gemessen
bisher nur 3 und 4 Flares für einen Knoten zu 323 (Tiefe 78) — der
Vorrat steht seit dem 2026-12-24 bei jeder Ablesung im Delve-Speicher,
die Stufen lassen sich also später nachrechnen. Den Vorrat liest
`_ring_geklickt` sofort, die Kosten erst der Hintergrund (0,7–0,9 s nach
dem Klick, an den Log-Zeitstempeln gemessen). Daher: Fehlt mehr, als
irgendeine Strecke erlaubt, warnt der Ring sofort; fehlt wenig, hält er
in seiner normalen Farbe (`CursorRing.wait`), und `_kosten_entscheiden`
lässt ihn nach dem Lesen los (`release`) oder färbt ihn rot
(`confirm_hold`). Hat der Nutzer inzwischen ein zweites Mal geklickt,
hat der Ring BEIDE Klicks genommen und das Spiel keinen; der Hinweis ist
dann rot — mit der Warnung, wenn es nicht reicht, sonst mit "click the
node again to start" (Peter, 2026-12-24: grün angezeigt, "obwohl der
Start durch fehlen von Explosives verhindert wurde"; zuerst war es hier
still geblieben).

**Graph** ohne Zeitachse: Zwischen Ausflügen liegen Tage, auf einer echten
Achse wäre jeder ein Strich. Ausflüge unter zwei Minuten bekommen keinen
Tempo-Balken (29 Sekunden mit einem Abschnitt ergaben 124 je Stunde).

**Ablage** `delve-<Konto>.json`: beendete Ausflüge (überleben eine geleerte
Client.txt), XP und Ablesungen. Das Fenster bekommt drei Funktionen statt
Log und Konto und ist damit ohne Hauptfenster prüfbar.

**Sulphite und Tiefe vom Bildschirm lesen** (`services/delve_ocr.py`,
`ui/game_capture.py`). Peter: "Wir holen uns den Sulphite-Wert per
Screencapture direkt aus PoE, falls das erlaubt ist." Das ist es, und
GGG sagt auch wie: "Reading from the screen or clipboard may only be
performed once per manual key press", und der Nutzer muss wissen, was mit
den Daten geschieht (ggg-api.md, "GGGs Regeln für Programme neben dem
Spiel"). Deshalb:

- nur auf Knopf oder Ring (unten), ein Druck ist EIN Bild. **Laufend mitlesen
  scheidet damit aus** ("bzw. beobachten", Peters Idee), auch ausgelöst
  durch das Log oder einen Timer;
- der Tooltip des Knopfs sagt, was aufgenommen wird und was damit
  geschieht;
- das Bild wird nie verschickt. Gespeichert wird es nur, wenn etwas darauf
  nicht zu lesen war (`keep_image`, seit 2026-12-20, für die Fehlersuche):
  die letzten 20 in `logs/delve-unread`, der Tooltip sagt es. Darauf ist
  das ganze Spielfenster samt Chat, also nie ins Repo oder einen Bericht.
  Was fehlt, entscheidet seit 2026-12-21 das Fenster (`_aufheben`), nicht
  mehr das Lesen: Beim Heimweg fehlt der Knoten zu Recht (vorher 5 MB je
  Rückkehr), und bei einem Knoten zählt auch die Karte ("map"). Anlass:
  Peters erster Lauf mit der v0.32.0-.exe, ein Klick auf Tiefe 2 kam nicht
  in die Karte, ohne Warnung, und das Bild war weg, weil alle Zahlen
  gelesen waren. `merge` schreibt seither ins Log, warum ein Bild nicht
  passte. Ob ein Klick heim führt, prüft das Fenster dafür bei jedem
  Klick, nicht nur bei knappem Vorrat; außerhalb der Kachel kostet das
  nichts;
- das Gelesene löst nie eine Eingabe ans Spiel aus;
- seit v0.32.0 **auch in der .exe**, als "experimental" (Peter,
  2026-12-21), nach zwei Tagen im Alltag. Bis dahin hielten `available()`
  und `excludes` im Build-Rezept es heraus. Erprobt ist es nur an Peters
  Rechner (2560×1440, englischer Client); Hilfe und README sagen das. Im
  Quellcode-Betrieb nur mit `requirements-ocr.txt`.

Aufgenommen wird nur die Ecke oben rechts (Peter: "Es würde denke ich
ausreichen, nur diesen Bereich zu screenshoten"). Beim Klick auf den Ring
das ganze Fenster: Der Tooltip der Subterranean Chart steht überall
und nennt als einzige Stelle im Spiel die KOSTEN eines Knotens, dazu
Tiefe und Monsterlevel. Diese Tiefe ist nicht der Standort, sie bekommt
eine eigene Ereignisart und zählt nicht für die Tiefe pro Stunde.

Gelesen wird mit der in Windows eingebauten Erkennung, rund 0,2 s je Bild.
Sie irrt: An Peters Screenshots wurde aus 118 einmal 778 und, mit dem
Gold-Symbol daneben, 1183. Deshalb liegt das Symbol außerhalb des
Ausschnitts, jede Stelle wird mehrfach in verschiedenen Größen gelesen,
und eine Zahl gilt erst ab zwei Stimmen und mit Mehrheit. Gemessen an vier
Bildern in drei Auflösungen: alle Werte richtig, ein Truhenbild ergibt
nichts. Im Spiel bestätigt (2026-12-20): 5306, 5089 und 4872 gelesen,
dazwischen zwei Knoten zu je 217, beide Differenzen genau 217. Nicht
gemessen: eine volle Säule.

**Der Ring** (`ui/delve_ring.py`, Peters Idee): Solange `^` gehalten wird,
liegt ein Ring um den Mauszeiger. Der erste Klick trifft ihn und macht das
Bild, der zweite geht ans Spiel und startet die Delve. Genau dann stehen
Stand, Tiefe und Kosten zusammen auf dem Bildschirm; wer vor jedem Knoten
liest, bekommt den Verbrauch je Knoten statt nur je Ausflug. Die XP kommen
weiter nur beim Laden und werden auf die Knoten verteilt (oben).

- Der Ring ist ein eigenes Fenster ohne Fokus, kein abgefangener Klick
  (Maus-Hook): Sonst liefe jede Mausbewegung durch Python, und ein Hänger
  hier hielte die Maus im Kampf an. Im Spiel erprobt (Peter, 2026-12-20):
  Der Tooltip bleibt stehen, der erste Klick kommt im Spiel nicht an.
- Aufgenommen wird beim DRÜCKEN (32 ms), weg ist der Ring beim LOSLASSEN,
  sonst bekäme das Spiel einen halben Klick. Gelesen wird im Hintergrund,
  der zweite Klick wartet auf nichts.
- Ring und Rückmeldung fehlen auf der Aufnahme
  (`WDA_EXCLUDEFROMCAPTURE`, nativ geprüft: 408 Ringpixel gegen 0).
- Danach steht kurz unter dem Zeiger, was gelesen wurde und was fehlt.
  Unter, weil der Tooltip über dem Knoten steht. Klicks gehen hindurch.
- Die Taste (`RegisterHotKey`) gehört PoE-VIEW2 nur, solange das
  Delve-Fenster offen UND PoE im Vordergrund ist, sonst ließe sich in
  keinem Programm mehr ein "^" tippen. Windows gibt sie nicht ans Spiel
  weiter. Gemeint ist ihre Lage links neben der 1, auf englischen
  Tastaturen "`".
- Frei wählbar (Peter: "den Hotkey frei belegen lassen … Die F-Tasten würde
  ich da auch rausnehmen"): "Choose a key…" fragt nach der nächsten Taste
  samt Ctrl/Shift/Alt (`KeyDialog`) und merkt sie als
  `key:<Umschalttasten>:<Tastencode>:<Name>`. Abgelehnt sind Enter, Tab,
  Leertaste, Rücktaste und die Windows-Taste: Ohne sie ginge im Spiel nichts
  mehr. Früher gespeicherte F-Tasten gelten weiter, stehen aber nicht mehr
  zur Auswahl. Das "?" daneben erklärt den Ablauf Schritt für Schritt
  (`RING_HELP`, Peter: "einen expliziten Hilfetext für die Tastenprozedur").
  Nicht modal und über dem Spiel: Wer die Schritte beim Lesen ausprobiert,
  hat sie offen, und ein modales Fenster sperrte den Ring ("Da das aber
  modal ist funktioniert der Doppelklick nicht").
- Taste, "?" und `/kills` stehen in einem roten Rahmen (Peter: "Das ist
  wichtig sonst kapiert das niemand"). Farbe je Helligkeit, gegen den
  gemalten Fenstergrund gemessen: dunkel 4,6 : 1, hell 4,9 : 1.

**Das Bild beim Drücken der Taste** (2026-12-24, Peter: "Wir könnten den
Sulphite Check ausführen, sobald ich den Hotkey drücke und rechts neben
dem Ring das Ergebnis anzeigen ... Dadurch müssen wir nicht 1s nach dem
ersten Klick warten"). Zwei Wege standen zur Wahl: ein Bild beim Hotkey
und keins mehr beim Klick, oder je eins für Taste und Klick. Peter nahm
den ersten — er bleibt bei GGGs "only once per manual key press" ohne
Auslegung —, und er räumte den Einwand aus, die Maus könne nach dem
Drücken noch zu einem anderen Knoten wandern: "Sobald ich die Maus
bewege muss ich den Hotkey eh loslassen, da kein Tooltip erscheint, wenn
er gedrückt ist."

- `CursorRing.start` ruft `started` → `_taste_gedrueckt`: ein `_Druck`
  mit dem Bild (`read_from_game(whole=True)`), der Vorrat sofort, Knoten
  und Kosten im Hintergrund. Rechts neben dem Ring `SupplyBadge`
  (`supply_badge_html`): 🔥/🧨 mit ✓, ✗ oder … (Kosten noch offen).
  Reicht der Vorrat nicht, ist der Ring schon vor dem Klick rot
  (`set_blocked`).
- Der Klick (`_ring_geklickt`) nimmt kein Bild mehr und entscheidet mit
  dem des Drucks; nur wenn die Kosten noch nicht gelesen sind, wartet er
  wie zuvor (`wait`/`release`/`confirm_hold`).
- **Eingetragen wird erst mit dem Klick** (`_druck_eintragen`): Ein Knoten
  dauert von einem Klick bis zum nächsten, und wer die Taste ohne Klick
  loslässt, hat keinen gewählt. Jedes Bild trägt seinen Druck
  (`_Klick.druck`); kommt das Ergebnis eines älteren Drucks, wird es nur
  eingetragen, wenn er angeklickt wurde — mit seinem eigenen Vorrat —
  und fasst den laufenden Druck nicht an. Ein Bild ohne Druck (direkter
  Aufruf) wird wie bisher sofort eingetragen.
- **Eintragen erst nach dem Loslassen des ersten Klicks**
  (`_nach_dem_klick`, FALLSTRICKE #125): Mitten im Klick baute das
  Eintragen das ganze Fenster neu, der Ring verschwand zu spät, und der
  zweite Klick traf ihn statt das Spiel ("Der Doppelklick funktioniert
  nicht mehr").

**Flares und Dynamit** (`read_supplies`, Peter: "können wir den Button
blockieren und eine Meldung anzeigen, wenn man sich versucht in die Mine zu
porten ohne aufgefüllte Flares und Explosives"). Der Vorrat und das Azurite
stehen auf der Karte, gelesen wird beim DRÜCKEN des ersten Klicks, rund
50 ms, fertig vor dem Loslassen. (Seit 2026-12-24 beim Drücken der
Taste, siehe unten, und jeder Versuch mit dunklem Rand: Ohne ihn blieben
auf Peters Bildern viermal die Flares und sein 4/4 Dynamit ungelesen,
FALLSTRICKE #126; 63 ms.) Ist nur eins von beiden gelesen, hebt der Ring
das Bild auf, und das Schild zeigt "?".

**Wo die Karte liegt** (`chart_middle`, FALLSTRICKE #129): Bei offenem
Inventar schiebt das Spiel sie 443 Pixel nach links. Abgelesen wird das an
ihrer Überschrift, 7 ms je Bild; Vorrat, Kachel und Wege zählen ab dort.
Oben rechts liegt dann das Inventar, deshalb kommt das Sulphite von der
Säule auf der Karte selbst (`_read_chart_gauge`). Sie ist auch sonst bei
jedem Bild die Gegenprobe zur Zahl oben rechts (`_beide_saeulen`,
FALLSTRICKE #136). Unter dem
Tooltip oder bei zwei verschiedenen Lesungen gilt keine Zahl.

- Fehlt etwas, bleibt der Ring rot stehen und fängt auch den zweiten Klick
  ab; der nächste geht wieder ans Spiel. Weiterhin nur das eigene Fenster,
  kein abgefangener Klick und keine Eingabe ans Spiel.
- Überall, auch in der Mine. Anfangs nur im Lager, weil sich unterwegs
  nichts auffüllen lässt; dann lief Peter mit 3/9 Flares los ("Wir sollten
  den Ring-Button auch in der Mine blockieren"): Umkehren geht ja noch.
- Außer auf dem Heimweg: Steht die Maus auf der Kachel "Visit: Mine
  Encampment", bleibt der Klick frei (`leads_home`). Im Lager trägt dieselbe
  Kachel "Visit: The Mine", dort gilt die Sperre. Den langen Namen liest
  Windows oft nur in Teilen, "The" immer; entschieden wird danach.
- Einen leeren Vorrat schreibt das Spiel reinrot. In Grau fehlte "0/9", und
  der Ring hielt gerade dann nicht auf. Bleibt ein Feld leer, wird deshalb
  nach dem Rotanteil gelesen (`_nur_rot`). "0/9" ist an einem echten Bild
  geprüft, "0/3" beim Dynamit nur an umgefärbten.
- Den Schrägstrich liest Windows oft als 1 ("213" = 2/3); an sieben Bildern
  in drei Auflösungen nie falsch, dreimal fehlte eine Zahl.
- Stand an jeder Ablesung in der Tabelle ("Details"), der jüngste mit
  Uhrzeit fest oben rechts als Kacheln (`supply_tiles`; Peter: "Seh ich mein
  Azurite und Co im PV irgendwo?").

**Verlorene erste Ziffer:** "Cost: 217" kam in zwei von drei Größen als 17
an und gewann die Abstimmung. Ein Preis unter der Hälfte des Grundpreises
dieser Tiefe (`delve_depth.base_cost`) zählt nicht mehr. Der Monsterlevel
folgt aus der Tiefe und wird nicht mehr gelesen.

**Die Mini-Karte** (`services/delve_map.py`, `ui/delve_minimap.py`, Peter:
"eine Art Mini-Map von unserer Mine […] Reines Eye-Candy", und: "Die
seitliche Lage der Knoten bekommen wir doch aus der Minenkarte"). Es wird
kein Verlauf erkannt, sondern Gelb übertragen: Die Karte ist ein Raster,
auf dem Schacht liegen die Knoten exakt 130 Pixel auseinander (bei 1440
Pixeln Höhe, herausgezoomt 65), und eine Reihe ist eine Tiefe. Die gelben
Pixel landen in einem Raster mit zehn Punkten je Tiefe ab Schachtmitte,
zwei Bilder passen dann unabhängig von Zoom und Ausschnitt aufeinander, und
Zusammensetzen heißt Vereinigen.

- *Schacht:* die senkrechte Linie, die in gleichen Abständen von Knoten
  unterbrochen ist. Die Länge der Lücke muss zum Abstand passen, das hält
  Tooltip-Kanten heraus.
- *Ohne Schacht* (Karte zur Seite geschoben; Peters letzter Klick eines
  Ausflugs, dessen Weg deshalb fehlte) bleibt das Bild erst ein `Fragment`
  in Pixeln. `place` legt es in beiden Richtungen an die bekannten Knoten und
  Wege an, für beide Zoomstufen. Bedingungen: mindestens 20 Punkte und 40 %
  des Bildes bekannt, kaum Widerspruch, eine einzige Stelle, nichts über
  Tiefe 0. Geprüft an echten Bildern mit künstlich weggeschobenem Schacht:
  elf wurden angelegt, alle neun nachprüfbaren Tiefen stimmten; im Zweifel
  wird nichts übernommen.
- *Tiefe:* aus dem Tooltip, sein Knoten liegt genau unter seiner Mitte. Auch
  ein besuchter Knoten hilft; er nennt keine Kosten (`Tooltip.no_cost`) und
  zählt nicht als neuer. Ebenso wenig nennt sie ein noch nicht erreichbarer.
  Was von beidem, sagt die Karte (`_verbunden`, FALLSTRICKE #130): Zum
  besuchten führt ein gelber Weg, oder er zeigt die goldene Spirale; ein
  Ring allein beweist nichts, den bekommt beim Zeigen jeder erreichbare.
  Um einen unerreichbaren liegt keiner; das zählt nur, wenn der Tooltip
  nicht verschoben sein kann. Nur ein besuchter wird zum Standort, zum
  anderen führt der Klick nicht. Ohne Tooltip entscheiden die bekannten Seitenwege:
  der größere Teil muss passen, und zwar nur an einer Stelle. Ein bekannter
  Weg, der im Bild fehlt, spricht dagegen, außer Tooltip oder Bedienung
  verdecken ihn. Widersprechen sich beide, wird das Bild verworfen.
- *Bedienung:* Kerze, Info-Knopf, Vorrat und Säule haben stellenweise
  dasselbe Gelb. Ihre festen Plätze (`_BEDIENUNG`) werden ausgespart.
- *Geprüft* (2026-12-20) an elf Bildern: Die Wege lagen deckungsgleich auf
  den Linien des Screenshots, und die Knoten auf 72, 74 und 75 dort, wo die
  Ablesungen sie nennen. 30 bis 60 ms je Bild, im Hintergrund. Im ersten
  Lauf füllte Peter die Karte mit 20 Klicks von Tiefe 0 bis 79.
- *Skala:* rechts die Tiefe (blaugrün), links der Monsterlevel (rotbraun, Peters
  Wunsch), in denselben Zeilen.
- *Grund:* ein Verlauf von Schwarz nach Grün statt eines Bandes (Peters
  Wunsch). Maßstab ist `delve_depth.shares`, der errechnete Wert einer Tiefe
  im Verhältnis zur besten, nicht die gemessenen XP/h: Die gibt es nur für
  Tiefen, auf denen man schon war. Das Grün folgt der dritten Potenz, sonst
  wären 80 und 100 % kaum zu unterscheiden; die Zahl selbst steht im Tooltip.
  Es ist satt statt hell, damit die Schrift darauf 4,5 : 1 behält.
- *Level:* Ein Aufstieg aus der Client.txt zählt sofort
  (`_active_character_level`), auch für Zonen-Tabelle und Zonen-Anzeige. Aus
  dem Abruf allein kam er erst mit der nächsten Veröffentlichung.
  Nach einem Programmstart kennt das Hauptfenster gar keinen Level, bis GGG
  Erfahrung liefert; das Delve-Fenster nimmt bis dahin den aus den jüngsten
  Delve-XP (`DelveWindow._stufe`), sonst fehlten Grün und bester Bereich.
- *Ablage* `delve-map-<Konto>.json`, eine Karte je Liga: der Liga des
  Charakters, der gerade spielt (`_active_league`), nicht der angezeigten.
- Der graue Schacht reicht immer von 0 bis zum tiefsten Schachtknoten, auch
  wo nie ein Bild war. Unter der nötigen Fensterbreite verschwindet die
  Leiste; sie darf deshalb nicht in die Mindestgröße des Layouts eingehen.

**Verschluckte Buchstaben:** Von "Depth:" und "Cost:" kam einmal nur "D" und
"C" an, der Knoten war verloren. `_ganze_woerter` stellt beide über ihre
Lage zu "Level" und "Sulphite" wieder her, die immer lesbar waren. Gesucht
wird der Tooltip seither zuerst bei anderthalbfacher Größe: In Originalgröße
drehte Windows das Bild manchmal leicht und verlor ganze Wörter.

**Zahlen, die nicht sein können:** "Depth: 38" kam mehrheitlich als 8 an;
passt die Tiefe nicht zum gelesenen Monsterlevel, gilt sie als nicht gelesen.
Und aus 56 Sulphite wurde 567, weil der Ausschnitt zwei Pixel in das
Gold-Symbol ragte: 116 statt 118 Pixel Breite lasen alle 23 Bilder richtig.
Die Kehrseite: Eine kurze Zahl wie "99" steht rechtsbündig dicht am Rand und
kam nur in einer von acht Lesungen an. Fehlt die Zahl, folgt deshalb ein
zweiter Anlauf in Schwarz-Weiß (`_ZAHL_SW`); an den 28 bisher gelesenen
Bildern ergab er nie eine andere Zahl.

Umgekehrt das Level falsch (2026-12-21): "Monster Level: 77" kam als 97,
97, 77 und gar nicht an, "Depth: 74" viermal richtig — die Prüfung strich
die richtige Tiefe. Passt eine der Level-Lesungen zur Tiefe, gilt seither
die Tiefe.

**Zweitmeinung: eigener Ziffernvergleich** (`services/delve_digits.py`,
2026-12-21). Peters Einwand: "Wie kann es passieren, dass eine so
eindeutige Zahl nicht richtig gelesen wird? Wir haben einen festen
Bereich, die Zahlen bestehen immer aus dem selben Font, die Position der
Zahlen zum Tooltip Ursprung ändert sich nicht." Die Windows-Erkennung ist
für Fließtext gebaut und rät aus dem Zusammenhang; eine allein stehende
"74" liest sie oft gar nicht. Ein Schwellwert vor der Windows-Erkennung
half nicht (gemessen: schlechter, er löschte auch die grauen Beschriftungen,
an denen der Leser die Zahlen zuordnet).

Was trägt:
- **Stelle:** fest zur "Depth:"-Zeile, in Vielfachen der Zeilenhöhe. Die
  kommt aus der Bildhöhe (18 px bei 1440), NICHT aus dem Wortkasten: Den
  maß Windows bei 1,5-facher Vergrößerung 20,7 px hoch, das Feld rutschte
  nach rechts, und von "68" blieb die "8". Seither macht ein am linken Rand
  angeschnittenes Zeichen die ganze Zahl ungültig.
- **Farbe:** Beschriftungen grau (≤127), Zahlen weiß (254), Kosten gold
  (231, 180, 119). Weiß heißt alle drei Kanäle über 150 — gelbe Kartenwege
  scheinen durch den Tooltip und haben kaum Blau.
- **Zeichen:** zusammenhängende Flecken, nicht Spalten; "7" und "4" teilen
  sich Spalten.
- **Vergleich:** auf Höhe 16, Seitenverhältnis bleibt, mittig, 3x3
  weichgezeichnet, mittlere Pixeldifferenz. Ohne die Mitte glich eine
  schmale "1" eher einer "3".
- **Vorlagen aus der Schrift:** Peter legte Fontin Regular bei; damit wurde
  keine einzige Spiel-"1" erkannt (langer Anstrich im Spiel). Fontin
  SmallCaps und Bold von exljbris: 101 von 102 Spielziffern, die eine war
  ein abgeschnittener Messausschnitt. `tools/make_digit_patterns.py`
  zeichnet daraus 300 Muster (12–26 px) nach `delve_digit_patterns.py`.
  Die Schriftdateien liegen nur lokal in `temp/` (gitignored): Die Lizenz
  erlaubt die Nutzung in Programmen, nicht die Weitergabe der Schrift.

Zusammengeführt wird in `delve_ocr._zweitmeinung`: Fehlt eine Zahl, gilt
die andere; widersprechen sie sich, gilt keine (Log-Zeile mit beiden);
die eigene Lesung muss dieselbe Probe bestehen (Level passt zur Tiefe).
An Peters 9 Tooltip-Bildern: vorher 4 fehlende Tiefen und ein falsches
Level, danach eine fehlende Tiefe (dort fand der Tooltip-Finder ein
"Depth" in Nikos Dialogtext) und nichts Falsches. Zeit: ~25 ms je Tooltip.
Erprobt nur bei 2560x1440.

Seit 2026-12-26 liest er auch Azurite, Flares und Dynamit auf der Karte mit
(`read_supply`), weil Windows "11/12" oft ausließ und der Ring dann "?"
zeigte. Dieselbe Regel: Lücke gefüllt, Widerspruch heißt keine Zahl
(FALLSTRICKE #137).

**`/kills` mit demselben Klick** (`ui/game_command.py`, Peter: "Dürfen wir
nach Betätigen des Ring Buttons auch ein /kills an PoE schicken?"). Ab Werk
aus, Häkchen "Also send /kills". Es ist das Einzige, was PoE-VIEW2 je ans
Spiel sendet; eine Funktion für beliebige Befehle gibt es bewusst nicht.
Die Tabelle zeigt den Unterschied zur vorigen Ablesung, also Kills je
Knoten.

- Reihenfolge: Bild beim Drücken, `/kills` beim Loslassen. So steht der
  Chat nicht auf dem Bild.
- Enter, Text, Enter in EINEM `SendInput`, damit sich kein echter
  Tastendruck dazwischenschiebt. Im Spiel: 9 von 9 beantwortet, nach 0,1 s.
- Nur mit PoE im Vordergrund und ohne gehaltene Umschalttaste.
- Durch das Tippen meldete Windows die noch gehaltene Taste als neuen
  Druck (trotz `MOD_NOREPEAT`), der Ring kam sofort wieder und fing auch
  den zweiten Klick ab. Er wartet jetzt, bis die Taste wirklich los war.
- Zählt der Ring selbst, erinnert das Kills-Fenster im Delve nicht mehr
  (`_kills_reminder_wanted`): weder in der Basis noch je Abschnitt.
- War der Chat schon offen, schickt das erste Enter den Text darin ab und
  der Rest landet als Tasten im Spiel (von Peter mit "asdf" erprobt).
  Erkennen lässt sich das vorher nicht: In der Client.txt steht der Text
  erst, wenn er weg ist. Kommt binnen fünf Sekunden keine Antwort, sagt es
  die Rückmeldung.

Gegenprobe: 14 Sabotagen, für das Lesen vom Bildschirm weitere 11, für den
Ring weitere 17, alle gefangen.

---

### 4.74 Legacy-Uniques (`services/unique_variants.py`)

Peter, 2026-12-22: „Mir geht es in erster Linie darum, zu erkennen, ob
ich irgendwo Legacy-Items habe, die ich aufheben sollte.“

**Die Suche nach einer Quelle** (2026-12-22): GGGs API kennt kein
Legacy-Merkmal — geprüft an allen 71 Feldern von 62.445 Items in Peters
Cache; nur `isRelic` (Relikte der Legacy-Liga 2017) ist sicher. RePoE
führt 16.745 Unique-Mods mit Spannen, aber nicht, welches Unique welche
trägt (ein Probelauf „Wert außerhalb aller Unique-Spannen“ ergab vor
allem Textabgleich-Fehler). Im Netz außerhalb der Wikis: poedb führt
unter „Legacy“ nur Kosmetik, poe.ninja unterscheidet keine Fassungen
(`variant` sind dort Mod-Varianten wie „1 Jewel“). Path of Building
dagegen pflegt je Unique alle Fassungen (`Variant: Pre 3.19.0`,
`Variant: Current`) und je Zeile ihre Zugehörigkeit (`{variant:1,3}`).

- **Download** wie RePoE (§4.53): 22 Dateien aus `src/Data/Uniques/`
  (darunter `Special/New.lua`) von raw.githubusercontent.com,
  abgespeckt auf die 719 Uniques mit alten Fassungen (gut 600 KB), eine
  Woche gültig, im selben Job (`FetchModKnowledgeJob`). Fehlt eine
  Datei, bleibt der alte Stand — ein halber wäre schlimmer. Die Dateien
  tragen „Item data (c) Grinding Gear Games“, deshalb Laufzeit-Download
  statt Repo.
- **Einlesen:** Einträge zwischen `[[` und `]]`. Der Schnellparser der
  Probe trennte an `]],[[` und verlor jeden Eintrag nach einem
  Abschnitts-Kommentar — rund 960 Uniques aus Peters Bestand. Basis-
  Zeile, Kopfzeilen und `Implicits: N` werden übersprungen, Tags wie
  `{tags:…}` entfernt. Identität und Werte wie in der Mod-Sammlung
  (`mod_identity`, `mod_values`).
- **Urteil** (`UniqueVariants.judge`): Legacy, wenn eine explizite Zeile
  zu keiner heutigen Zeile derselben Art passt, wohl aber zu einer alten
  (Wert in deren Spanne). Ein Wert, der alt UND heute passt, sagt
  nichts. Die Fassung: die jüngste, die zu ALLEN alten Zeilen passt —
  „before 2.6.0“ ist für ein Teil aus der Zeit vor 1.0 auch wahr, aber
  ungenauer. Foulborn (mutiert) bleibt außen vor.
- **Anzeige:** im Detailbereich als Merkmal wie „(crafted)“, Farbe in
  `MOD_FLAG_COLORS["legacy"]` (dunkel #e8915a 5,8–6,9:1, hell #9c4a12
  5,4–6,2:1 — wie „fractured“): hinter der ersten Zeile „legacy, before
  3.25.0“, hinter jeder alten Zeile „legacy, now (60-80)“ bzw. „removed
  since“ — nur die Zahlen der heutigen Zeile, weil der Detailbereich
  Zeilen zählt. Suchwort `legacy` über `ItemTableModel.legacy_source`;
  nach dem Laden werden die Suchtexte der gezeigten Items nachgerechnet.

**Probe an Peters Bestand** (echter Download, 2026-12-22): Covens 157
Uniques, 0 Legacy — die Gegenprobe gegen Fehlalarme bei frischen
Drops. Standard 1.491 von 5.561, SSF-Standard 1.429 von 6.693, SSF
Ruthless 4 von 120 (Ruthless hat eigene Fassungen einzelner Uniques,
die PoB womöglich nicht führt — dort ist ein Fehlalarm möglich).
Beispiele: Death's Harp mit 121 % Physical Damage (heute 90–105),
Kaom's Heart mit Feuerschaden (vor 3.25.0, heute entfernt).

**Was es nicht kann:** sagen, ob sich das Aufheben lohnt. Legacy heißt
nur „alte Fassung“; ob sie besser ist, zeigt der heutige Wert daneben.
Rares mit Legacy-Mods erkennt es nicht, und das bleibt so.

**Gemessen 2026-12-22** (Peter: „Das mit den Rares kannst du mal
messen“): jede explizite, nicht gecraftete Zeile identifizierter
Magic-/Rare-Items gegen die heutigen RePoE-Leitern (§4.53), Covens als
Gegenprobe:

| | Covens | Standard | SSF-Standard |
|---|---|---|---|
| Zeilen | 754 | 21.779 | 34.750 |
| auf der Leiter | 83 % | 73 % | 73 % |
| keine Leiter | 13 % | 23 % | 24 % |
| unter der untersten Sprosse | 0,7 % | 2,8 % | 2,8 % |
| über der obersten Sprosse | 0,1 % | 0,6 % | 0,5 % |

Der Unterschied lässt sich Legacy nicht zuordnen. „Über der obersten“
ist meist eine ZUSAMMENGEFASSTE Zeile — das Spiel zeigt gleiche Werte
zweier Mods als eine (Item Rarity aus Präfix und Suffix 41 % auf einem
Ring, Armour aus Hybrid und reinem Armour 117 %, Life mit Einfluss-Mod
164 auf einem Helm), und die API liefert nur die Summe. „Keine Leiter“
ist schon in Covens 13 % (Hybrid-Mods über zwei Zeilen, Teile der
Juwelen-, Flaschen- und Reflect-Mods); die zusätzlichen 10 % in
Standard können entfernte Mods sein oder dieselben Lücken. Halbwegs
sauber wären nur Flaschen (Umbau in 3.15, z. B. 135 % Recovery rate,
heute höchstens 70) — die sind selten etwas wert. Entscheidung: keine
Markierung für Rares; eine, die meist irrt, wäre schlimmer als keine.

Tests in `tests/test_unique_variants.py`; Gegenprobe elf Sabotagen, zwei
(älteste statt jüngste Fassung, kein Schnitt über alle Zeilen) erst nach
einem eigenen Test mit drei Fassungen gefangen.

### 4.75 Atlas: welche Karten fehlen noch? (`services/atlas.py`)

Peter, 2026-12-22: "Mich würden die Karten interessieren, welche noch
fehlen." Den Atlas-Baum wollte er ausdrücklich nicht ("da gibt es
genügend, die sich um die Tree-Planung kümmern"), und der stünde ohnehin
nur hinter der Berechtigung `account:league_accounts`, die unsere
Anmeldung nicht hat (`ggg-api.md`).

**Fertig = ein Atlas-Punkt kam in der Karte.** Die Client.txt schreibt
`: You have received an Atlas Skill Point.` ohne Kartennamen, aber
während man in der Karte ist; die Zone ist die des letzten
`You have entered` davor (`zone_watcher.atlas_points`). Gemessen an
Peters Log seit dem Covens-Start: 65 Punkte, je einer in 64
verschiedenen Karten plus einer im Maven's Crucible, keine Karte doppelt.
Der Atlas im Spiel zeigte dazu "64/100" (Peters Screenshot, 2026-12-23).
Nicht verwechseln mit `You have received 2 Atlas Passive Respec Points.`
— die erste Zählung nahm diese Zeile mit und kam auf 66.

**Welche Karten es gibt, steht fest im Programm** (`atlas.MAPS`). Eine
abrufbare Quelle gibt es nicht:

| Quelle | Ergebnis |
|---|---|
| GGG-API | kein Atlas-Fortschritt; Karten-Items heißen nur "Map (Tier 6)" |
| poe.ninja | führt aus demselben Grund keine einzelnen Karten mehr |
| poewiki.net | Bot-Prüfung (Anubis) vor jedem Abruf |
| RePoE (3.30.0.9.2) | 219 Kartenzonen, aber feste Stufen: für 6 von 68 Covens-Karten stimmte die Stufe, keine Atlas-Tabelle |
| poedb.tw "Atlas of Worlds" | Atlas-Grafik mit allen Knotennamen — die Quelle |

Von den 116 Kartenknoten der poedb-Grafik fallen 16 Sonderknoten weg
(vier Watchstone-Plätze, vier Shaper-Wächter, Vaal Temple, Valdo's
Oubliette, Abomination, Blighted Lands, Citadel, Fortress, Sanctuary,
Ziggurat). Übrig bleiben genau 100, die Zahl des Spiels, und alle 64
fertigen Karten sind darunter; die 36 fehlenden lagen alle im roten
Bereich, weiße und gelbe waren komplett. Zur Laufzeit von poedb laden
wäre wackelig (Cloudflare, HTML auslesen) und brächte wenig: Der Atlas
ändert sich mit großen Patches, nicht täglich. **Bei einem großen Patch
prüfen**, ob die Gesamtzahl im Spiel noch `len(MAPS)` ist; Punkte in
Karten außerhalb der Liste zählt das Log mit ("außerhalb der
Kartenliste").

**Anzeige: in der Zonen-Tabelle, kein eigenes Fenster.** Zuerst war ein
eigener Atlas-Teil geplant; Peter, 2026-12-23: "Außerdem könnten wir die
geholten Zones als dunkelgraue Zeilen bereits unter 'Map' in der Tabelle
anzeigen." Daraus wurde:

- Spalte **Atlas** mit `done`/`open` für jede Karte aus `MAPS`
  (filterbar: `open` listet genau die fehlenden).
- Karten, die in der Liga nie betreten wurden, als **Platzhalter-Zeilen**:
  nur Gruppe, Name, Atlas-Stand und Stufe, sonst leer statt Null ("0
  Visits" sähe aus wie gemessen), Schrift zu 40 % Richtung Grund gemischt. Nicht
  `theme.dimmed_text` (50 %): nativ auf dem helleren Zeilenstreifen
  #393939 nur 3,9:1; mit 40 % 5,0:1 dort und 5,9:1 auf #2d2d2d.
- Der Zähler nennt nur betretene Zonen und dahinter `atlas 64/100`.
- Platzhalter und Stand entstehen beim Laden (`MainWindow.
  _load_zone_records` → `atlas.annotate`), nie im gespeicherten Katalog —
  sie sind aus der Client.txt jederzeit neu zu bilden. Ein Fehler dabei
  lässt die Tabelle ohne Atlas-Spalte stehen.

**Je Liga ein Atlas, nur in der laufenden Season.** Covens und SSF
Covens haben getrennte Atlanten; die Liga eines Punkts kommt aus
derselben Zuordnung wie die Besuche (§4.56.4). Gezählt wird ab dem
Beginn der laufenden Season (`season_log`), weil `MAPS` deren Atlas ist.
Eine Liga ohne einen einzigen Punkt bekommt keine Atlas-Spalte: Ob dort
gar nicht gemappt wurde oder alles fehlt, ist nicht zu unterscheiden,
und 100 graue Zeilen in einer Leveling-Liga wären Rauschen. Über "All
leagues" gibt es keinen einen Atlas, dort fehlen die Platzhalter.

**Die Stufe offener Karten** (Peter, 2026-12-23: "Der Tier sollte bei
den offenen Karten auch schon drin stehen") steht in `atlas.TIERS`, von
derselben poedb-Seite (je Karte "Tier: N"). Gegengeprüft an allen 68
Karten, die Peter in Covens betrat: gemessene Stufe (Monsterlevel − 67)
und poedb stimmen jedes Mal. Ruthless hat eigene Stufen
(`poe-verhalten.md`, Colonnade 6 statt 5), dort bleibt die Zelle leer —
lieber keine Zahl als eine falsche. Nur die Stufe, kein Monsterlevel
und keine XP-Tönung: Die übrigen Spalten bleiben gemessenen Werten
vorbehalten.

Die CSV bekommt "Atlas" als **letzte** Spalte, damit bestehende
Auswertungen ihre Spalten an derselben Stelle finden; Platzhalter haben
keine Stufe und damit keine CSV-Zeile.

Tests in `tests/test_atlas.py` (20) und zwei Verdrahtungstests in
`tests/test_main_window_helpers.py`; Gegenprobe 16 Sabotagen, eine
(Punkte außerhalb der Liste nicht mehr ausgesondert) hielt zuerst, weil
sie das Ergebnis nicht ändert, nur den Hinweis im Log — jetzt mit eigenem
Test; dazu vier für die Stufe (fehlt, nicht sortiert, Ruthless, keine
Liga), alle gefangen.

### 4.76 Abschaltbare Extras (`poe_view/extras`)

Peter, 2026-12-22: "Was hältst du von einer Plugin-Struktur? Lab und
Delve als Plugins zum runterladen zur Verfügung stellen statt im
Programm integriert. Zusätzlich würden später dann noch Heist und
Kingsmarch hinzukommen." Download-Plugins habe ich abgeraten: fremder
Code, den die .exe ausführt, wäre ein Sicherheitsthema; die .exe würde
kaum kleiner (Delve und Lab sind rund 5.300 Zeilen von 54 MB, fast alles
ist Qt und Python); ein Plugin könnte keine Bibliothek mitbringen, die
die .exe nicht schon hat; und Versionen müssten zueinander passen.
Stattdessen Module im Programm, je eins in einem eigenen Ordner, einzeln
abschaltbar (Peter: "Ja, Module klingen gut"). Seit dem 2026-12-27 ist
das überholt, siehe §4.87. Gebaut wird die Schnittstelle mit dem ersten neuen Extra, nicht auf Vorrat — das ist der
Client.txt-Viewer (§4.76.1, Peter: "Dann mach mal das erste Modul").

**Die Schnittstelle ist so klein wie das, was das erste Modul braucht:**

- `Extra` (Schlüssel, Menütext, Tooltip, Beschreibung, `open`, `close`)
  und `all_extras()`, das die Module ausdrücklich importiert — so packt
  PyInstaller sie mit, ohne den Ordner durchsuchen zu müssen.
- `ExtraContext` beim Öffnen: das Elternfenster und eine *Funktion* für
  den Pfad der Client.txt (er kann sich in den Einstellungen ändern,
  während ein Fenster offen ist).
- Ein Menüeintrag je Modul unter 🧰 Extras, hinter einem Strich unter den
  festen Einträgen.
- Ein Häkchen je Modul im neuen Reiter **Settings → Extras**, gespeichert
  als `extras/<key>/enabled` in `ui-settings.ini`, voreingestellt an (ein
  neues Modul soll man finden). Aus heißt: kein Menüeintrag, ein offenes
  Fenster geht zu (`Extra.close`), nichts läuft.

Zonenwechsel und Client.txt-Zeilen als Ereignisse an die Module gibt es
noch nicht. Sie kommen, wenn Lab oder Delve umziehen und sie wirklich
brauchen; dann ziehen beide einzeln um, je mit eigenem Commit und eigener
Prüfung (ToDo, "Extras als abschaltbare Module").

#### 4.76.1 Client.txt-Viewer (`extras/client_log`)

Peter, 2026-12-23: "Ich wollte mir gerade die Ereignisse um einen
bestimmten Zeitpunkt in einer Map anschauen, was dort alles passiert
ist." Mein erster Vorschlag, eine Gliederung nach Zonen-Besuchen mit
einem Feld "Go to time", fiel durch: "Keine Gliederung, eine
durchgehende Liste/Tabelle wäre mir lieber. Das Feld 'Go to time'
benötigen wir nicht, dazu haben wir ja die freie Suche, welche dann zur
entsprechenden Zeile springt. Gefiltert wird lediglich durch die
Kästchen." Neue Zeilen stehen oben. Vor dem Einbau lief eine
eigenständige Demo an seiner echten Datei ("ok, sieht gut aus").

**Arten statt Rohzeilen.** Gezählt an Peters Client.txt (151.665 Zeilen):
gut 85 % sind technische Meldungen. `parse.classify` ordnet jede Zeile
einer von zwölf Arten zu (Zone, Death, Level up, /kills, Atlas point,
Trade, Identify, Whisper, Chat channel, NPC / chat, System, Technical);
"Technical" ist anfangs aus. Zwei Fallen, beide in der Demo gefunden:

- Zeilen der Form "Name: Text" sind meist NPC-Sätze, aber je 6.858
  "Tile hash:" und "Doodad hash:" und 447 Grafikkarten-Zeilen sehen
  genauso aus — sie sind technisch.
- "Successfully allocated passive skill … name: Shaping the Mountains"
  sieht ebenso aus, ist aber für "was ist passiert" interessant: direkt
  nach einem Atlas-Punkt steht, welcher Atlas-Knoten es wurde. Das und
  Verbindungsabbrüche zählen als "System".

**Suchen springt, filtert nicht.** Beim Tippen (150 ms nach dem letzten
Buchstaben) zum neuesten Treffer, in die Mitte der Ansicht; Enter zum
nächsten älteren, Shift+Enter zurück, am Ende von vorn; daneben
"3 of 17". Gesucht wird in Zeit, Art und Text, ohne Groß/klein.

**Kein Filtermodell.** Das Modell führt die Liste der sichtbaren Zeilen
selbst (`_visible`, neueste zuerst) und zu jeder Zeile einen
vorbereiteten Suchtext. Bei 150.000 Zeilen ist ein Kästchen eine
einfache Schleife und die Suche ein Durchlauf über Zeichenketten statt
über `index().data()` je Zelle. Die ganze Datei lädt in gut einer
Sekunde.

**Live, ohne dass die Ansicht wegspringt.** Alle zwei Sekunden liest
`LogTail` nur, was dazukam — ganze Zeilen; eine angefangene wartet, eine
kürzere Datei (frische Client.txt nach einem Update) beginnt von vorn.
Neue sichtbare Zeilen kommen oben hinein. Liest man weiter unten, rückt
die Bildlaufleiste um ebenso viele Zeilen weiter. Das setzt voraus, dass
sie in Zeilen zählt: `ScrollPerItem` ist deshalb ausdrücklich gesetzt
(nativ unter dem windows11-Stil geprüft).

**Farben gerechnet**, je für dunkles und helles Design (`parse.KINDS`):
auf beiden Zeilenstreifen mindestens 5:1, nativ gemalt gemessen
5,6–13,8:1. Zonen und Tode fett, aber nur in der Textspalte — fett in
der Zeitspalte schnitt die Uhrzeit ab, wie auch `ResizeToContents`, das
nur die beim ersten Zeichnen sichtbaren Zeilen misst. Die beiden ersten
Spalten haben deshalb feste Breiten nach der Schrift.

**Gemerkt** werden die Kästchen und die Fenstergröße
(`extras/client_log/…`). **Nichts gespeichert** wird vom Inhalt: Chat und
Whisper enthalten Namen anderer Spieler.

Tests in `tests/test_client_log.py` (48: Einordnung, Nachlesen, Tabelle,
Suche, Kästchen, Mitlaufen, Fenster öffnen/schließen, Modul an/aus,
Einstellungen, Menü). Gegenprobe 27 Sabotagen; eine (Shift+Enter springt
vorwärts) hielt zuerst, weil vor und zurück bei zwei Treffern auf
derselben Zeile landen — jetzt mit drei.

### 4.77 Fremde Datenquellen: was erlaubt ist (geprüft 2026-12-23)

Peter, 2026-12-23, beim Plan eines Unique-Moduls mit der Build-Statistik
von poe.ninja: "Müssen wir da irgendwas berücksichtigen bzgl.
Daten-Abruf, Lizenzen, Erlaubnis?" — und dann: "überprüfe unsere anderen
Abrufe von Third-Party-Daten". Ergebnis je Quelle, mit dem, was dort
selbst steht (die öffentliche Liste der Hosts steht in der README unter
"Data sources"):

| Quelle | Wofür | Regeln der Quelle | Befund |
|---|---|---|---|
| GGG-API (`api.pathofexile.com`) | Charaktere, Truhen | Developer Docs, "API Policies" | erlaubt; eigenständige Programme "while not encouraged, permitted", öffentlicher OAuth-Client, keine kommerzielle Nutzung |
| `grindinggear/skilltree-export` | Passivbaum | GGGs "Data Exports" | offiziell; laut GGG die *einzigen* Spieldaten außerhalb der API (dazu `atlastree-export`) |
| `web.poecdn.com` | Icons | GGG-CDN, Adressen aus der API | erlaubt |
| poe.ninja, Preis-Endpunkte | Value-Spalte | poe.ninja.com/docs/api | erlaubt ("supported public surface"), mit Bedingungen, siehe unten |
| poe.ninja, Build-Endpunkte | — (Unique-Modul geplant) | ebenda | **verboten**: "not available for third-party use" (Last und Privatsphäre der Spieler) — wird nicht gebaut |
| RePoE (`repoe-fork.github.io`) | Mod-Leitern, Gems | MIT für den Code; die Daten "owned by Grinding Gear Games and shall not be used or published without being in accordance with their terms of use" | vertretbar: nicht kommerziell, zur Laufzeit geladen, nie mitgeliefert. GGG stellt diese Daten *nicht offiziell* bereit, verbietet sie aber nicht; dasselbe tun PoB, poedb und praktisch jedes Werkzeug |
| Path of Building (`raw.githubusercontent.com`) | Legacy-Uniques | MIT; Item-Daten "(c) Grinding Gear Games" | wie RePoE |
| pobb.in, pastebin.com | Build-Import | pobb.in: keine veröffentlichten Bedingungen; Pastebin: Massen-Abruf nur über die Scraping-API für PRO-Konten | vertretbar: nur auf ausdrückliche Eingabe des Nutzers, genau eine Anfrage je Link |
| `api.github.com` | Update-Hinweis, Baum-Version | GitHub-Bedingungen, 60 Anfragen/h ohne Anmeldung | erlaubt; eine Anfrage je sechs Stunden |
| poedb.tw | Atlas-Kartenliste und Stufen (§4.75) | keine Nutzungsbedingungen gefunden, "Copyright PoEDB" | nicht zur Laufzeit; 100 Kartennamen und Stufen stehen im Code — Spielfakten, Quelle genannt (Code und README) |

**poe.ninja-Bedingungen im Einzelnen** ([docs/api](https://poe.ninja/docs/api),
gelesen 2026-12-23): eigener User-Agent — erfüllt
(`PoE-VIEW2-price-lookup` mit Repo-Link); Zwischenspeichern und keine
übermäßige Nutzung — erfüllt (6 h je Liga, rund 30 Anfragen je Liga und
Nutzer); bedingte Anfragen über ETag — nicht umgesetzt, bei 6 h Abstand
ohne Belang, ließe sich nachrüsten; "Desktop apps … should proxy these
requests through their own backend" — nicht erfüllt und bewusst so:
Eine Empfehlung, kein Verbot, und ein eigener Server widerspräche dem
lokalen Grundsatz des Projekts und kostete laufend. Wieder ansehen,
falls die Nutzerzahl stark steigt oder poe.ninja sich meldet.

**Für neue Quellen gilt:** erst die Regeln der Quelle lesen, dann bauen.
Nicht-offizielle Spieldaten nur zur Laufzeit laden, nie mitliefern,
nie kommerziell; Fremdes nur auf ausdrückliche Eingabe des Nutzers
abrufen, wenn es um Inhalte Dritter geht.

### 4.78 Nachschlage-Links im schmalen Edge-Fenster (`ui/compact_browser.py`)

Peter, 2026-12-23: "Können und dürfen wir so eine Art Mini-Browser öffnen
um ohne viel außenrum Infos im Wiki oder poe.ninja anzuzeigen?" — dann:
"der muss auch explizit über Settings eingestellt werden, zuvor
überprüft. Evtl. können wir auch den Mobile-View der Seiten nutzen" und
"Wir haben ja momentan auch das Rechtsklick-Menü bei Items … somit jetzt
schon testen". Gedacht für das spätere Unique-Modul, eingehängt in die
vorhandenen Nachschlage-Einträge (§4.15).

**Entscheidungen:**

- **Edge im App-Modus statt Qt WebEngine.** WebEngine brächte ein
  eigenes Chromium mit (die .exe von gut 50 auf rund 200 MB) und dessen
  Sicherheits-Updates in unsere Pflege. Edge liegt auf jedem Windows 11
  und aktualisiert sich selbst; `--app=<Adresse>` öffnet ein Fenster ohne
  Adressleiste und Tabs.
- **Seite unverändert.** Nichts ausblenden, keinen fremden User-Agent
  vorgeben — eine umgebaute Seite wäre Abgrasen (§4.77). Die schmale
  Ansicht kommt allein über die Breite: poe.ninja ist responsiv
  (`viewport width=device-width`); poewiki.net hat keine Handy-Fassung
  (Vector-legacy, `?useformat=mobile` ändert nichts, geprüft
  2026-12-23). Zuerst 480 px — Peter: "doch ein bisschen zu klein", die
  feste Seitenleiste des Wikis lag über dem Inhalt. Dann zog Peter es
  selbst zurecht: "1202px Breite scheint ganz gut zu funktionieren"
  (PoEDB zeigt die Mod-Tabellen da zweispaltig). Standard deshalb 1216
  (`GetWindowRect` und `--window-size` zählen Windows 11s unsichtbare
  Ränder mit). Die Handy-Ansicht war damit kein Ziel mehr.
- **Ab Werk aus**, ein Kästchen für alle Einträge (Settings → External
  Tools). Beim Anhaken sucht `find_edge()` die `msedge.exe` (App-Paths-
  Eintrag, dann die üblichen Orte); fehlt sie, kommt ein Hinweis und das
  Kästchen bleibt leer. Ein gespeichertes "an" ohne Edge öffnet als
  "aus", und `_open_tool_url` fällt dann auf den normalen Browser
  zurück, ebenso, wenn Edge nicht startet.
- **Genau ein Fenster**, das ein neuer Link ersetzt; es bleibt, wo der
  Nutzer es hinschiebt (gemerkt in `external_tools/compact_window_geometry`,
  über Sitzungen; solange es offen ist, wird alle 2 s nachgesehen, weil
  ein selbst mit X geschlossenes Fenster seine eben gezogene Größe sonst
  nicht hinterließe — so geschehen bei Peters zweitem Test), sonst rechts neben dem Hauptfenster in dessen Höhe,
  ohne Platz links, sonst am rechten Bildschirmrand
  (`place_beside`). Ein gemerkter Platz zählt nur, solange er zur
  Hälfte auf einem Bildschirm liegt. Beim Beenden von PoE-VIEW2 geht
  das Fenster mit zu.

**Wie Edge sich verhält** (gemessen an Peters Rechner, Edge 159, 100 %
Skalierung, FALLSTRICKE #123): Läuft Edge schon, ignoriert ein neuer
Aufruf `--window-size`/`--window-position`. Mit eigenem
`--user-data-dir` (`cache/edge-window`, als Funktion, §4.81) startet ein
eigener Prozess, der beides einhält — aber nur für sein ERSTES Fenster.
Deshalb schließt `CompactBrowser.open` ein offenes Fenster (`WM_CLOSE`
an die Fenster des Prozesses, den wir selbst gestartet haben), wartet
per `QTimer`, bis der Prozess weg ist (gemessen 0,2–0,35 s, höchstens
3 s), und startet neu an der Stelle, an der das alte stand.
Platten-Cache auf 50 MB begrenzt (`--disk-cache-size`).

**Größe und Zustand getrennt** (Peter, 2026-12-26: "Die Größe sollte
natürlich die nicht maximierte Größe sein und der Zustand unabhängig
davon, der Bildschirm auf dem es maximiert war"; FALLSTRICKE #128).
Gemerkt wird ein `Place`: die normale Größe
(`compact_window_geometry`) und ob maximiert
(`compact_window_maximized`). Der normale Platz liegt immer auf dem
Bildschirm, auf dem das Fenster maximiert ist — stand er auf einem
anderen, zieht `on_screen` ihn mittig dorthin —, denn Windows maximiert
dort, wo das Fenster gerade steht. Beim Öffnen startet Edge in der
normalen Größe, und `_maximize_when_there` maximiert das Fenster, sobald
es da ist (`--start-maximized` wirkt neben `--window-size` nicht); bis
dahin wird nichts gemerkt. Minimiert zählt der zuletzt gesehene Platz.
Fehlt der Bildschirm, geht es neben dem Hauptfenster auf, der Zustand
bleibt. Einen Platz aus der Zeit davor erkennt `split_old_place` daran,
dass der Zustand fehlt: Deckt er einen ganzen Bildschirm ab, war es
maximiert, und als normale Größe gilt die ab Werk.

**Kein Konto im Profil** (FALLSTRICKE #124): Edge meldete das neue
Profil beim ersten Test von selbst mit Peters Windows-Konto an und
schaltete die volle Synchronisierung ein, installierte seine Add-ons und
öffnete deren Willkommensseiten. Gegen Wegwerf-Profile gemessen:
`--disable-sync --disable-extensions` verhindern Synchronisierung und
Add-ons, aber nicht die Anmeldung, `--guest` und `--inprivate` auch
nicht; erst `--disable-features=msImplicitSignin` hielt das Profil
abgemeldet (auch nach 45 s). Weil der Name nicht dokumentiert ist, prüft
`_launch` vor jedem Start `signed_in()` (`account_info` in
`Default/Preferences`) und verwirft ein angemeldetes Profil, statt es
weiterzubenutzen.

**Add-ons selbst installiert** (Peter: "AdBlock und Co. wären schon
gut"). Zur Wahl standen ein Haken "Privat/Standard" — im normalen Profil
gingen aber Größe, Lage und das eine Fenster nicht (der laufende Edge
übernimmt den Aufruf, seine Fenster findet PoE-VIEW2 nicht) — und
Add-ons im eigenen Profil; Peter nahm Letzteres. `--disable-extensions`
ist deshalb weg; ohne Synchronisierung kommt trotzdem nichts herein
(Wegwerf-Profil, 45 s). Der Knopf *Set up add-ons…* neben dem Haken
startet `open_setup`: dasselbe Profil als normales Fenster im Add-on-
Store von Microsoft. Es ersetzt ein offenes Nachschlage-Fenster
(derselbe Prozess), merkt sich aber keinen Platz (`_tracking`), und ein
Fehlstart fällt nicht auf den normalen Browser zurück — dort landete das
Add-on im falschen Profil. Meldet sich der Nutzer im Store-Fenster an,
verwirft der Wächter das Profil beim nächsten Start samt Add-ons; der
Tooltip des Knopfes sagt das.

**Eigene Einträge im Rechtsklick-Menü** (Peter, 2026-12-26: "Momentan
habe ich nur die Möglichkeit dort per Rechtsklick in neuem Tab zu öffnen.
Ich würde gerne aber per Rechtsklick auch im selben Fenster öffnen").
Edge lässt das nur über eine Erweiterung zu. `write_menu_extension`
schreibt sie nach `cache/edge-menu-<Kennung des Inhalts>` (FALLSTRICKE
#134), `_launch` gibt sie mit
(`--load-extension`). Sie hat allein das Recht `contextMenus`: keine
Seite, keine Adresse. "Open link in this window" steht auf Links, "View
picture" auf Bildern (Peter: "auch bei Bildern"), "Back" auf markiertem
Text und auf einem Bild, das allein im Fenster steht; auf der freien Seite
hat Edge selbst "Zurück". Treffen zwei zusammen, etwa auf einem Bild, das
ein Link ist, fasst Edge sie zu einem Untermenü "PoE-VIEW2 menu".

Voraussetzung ist der Entwicklermodus im eigenen Profil (FALLSTRICKE
#133). Ihn schaltet der Nutzer einmal selbst ein; `developer_mode` liest
ihn nur. Ist er aus, startet das Fenster ohne Erweiterung, und die
Settings nennen die Schritte. Verworfen: den Schalter in die
Profil-Datei zu schreiben (Edge schützt ihn mit einer Prüfsumme, und das
zu Recht) und das Fenster über die Entwickler-Schnittstelle zu steuern.
Chrome hat `--load-extension` abgeschafft; folgt Edge, fehlen nur die
Einträge.

**Offen:** Bei anderer Skalierung als 100 % ist die Umrechnung zwischen
Qts logischen Punkten (an Edge übergeben) und `GetWindowRect`
(physische Pixel) nicht nachgemessen. Läuft aus einer abgestürzten
Sitzung noch ein Edge mit unserem Profil, übernimmt der den Aufruf und
das Fenster steht, wo er will.

### 4.79 Schnellknöpfe der Nachschlage-Seiten (`ui/site_links.py`)

Peter, 2026-12-23: "Deren Seiten-Symbole könnten wir automatisch in die
Menüleiste oben einfügen und als Quicklink zu deren Hauptseite benutzen,
auch im Minibrowser geöffnet." Mein Vorschlag, die Symbole beim
Speichern der Settings einmal abzurufen, ersetzte Peter durch: "Wir
aktivieren die Symbole, sobald man das erste mal per Rechtsklick auf der
Seite gesucht hat. Kein extra Aufruf."

- **Wann ein Knopf erscheint:** nach dem ersten Öffnen über das
  Rechtsklick-Menü (`_open_tool_url` merkt den Rechner in
  `external_tools/visited_hosts`), solange ein aktiver Eintrag auf ihn
  zeigt. Ein Knopf je Seite; der Tooltip nennt die Einträge dazu.
  "Seite" heißt Rechnername ohne `www.` (Peter, 2026-12-24: "Wir haben
  hier zweimal das gleiche Symbol" — Favorit pathofexile.com,
  Trade-Eintrag www.pathofexile.com); die Startseite behält den Namen
  aus dem Eintrag. Ältere gemerkte Besuche mit `www.` zählen weiter, ihre
  Symbole holt der nächste Start neu aus der Edge-Ablage. Die
  Leiste baut `_refresh_site_links` neu, beim Start, nach einem neuen
  Besuch und nach OK in den Settings. Platz: rechts außen, links neben
  der Uhr (Peter: "probiere die Position mal links neben dem
  Timestamp"; zuerst stand er hinter "Help"). Anker für `insertAction`
  ist eine 8 px breite Lücke vor der Uhr.
- **Ziel:** die Startseite (`scheme://host/`), geöffnet wie ein Link —
  im Edge-Fenster, wenn eingeschaltet (§4.78).
- **Favoriten:** Peter trug pathofexile.com und pohx.net als
  Such-Einträge ein, um Knöpfe zu bekommen ("Hab die Suche-Settings als
  Favoriten misbraucht ;)") — sie standen danach bei jedem Item im
  Rechtsklick-Menü. Regel seither (`external_tools.is_favourite`): Ein
  Eintrag ohne `{slug}` kann kein Item nachschlagen und ist ein Favorit —
  nicht im Menü, Knopf sofort (ohne Besuch), Ziel genau seine Adresse.
  Teilt er die Seite mit einem Such-Eintrag, gewinnt seine Adresse.
  Keine eigene Liste und keine Spalte: dieselbe Wirkung ohne neue
  Bedienung.
- **Symbol ohne eigene Anfrage:** aus `Default/Favicons` des eigenen
  Edge-Profils, einer SQLite-Datei (`icon_mapping` → `favicon_bitmaps`,
  PNG je Größe; gesehen bei Edge 159). Gelesen wird eine Kopie, weil Edge
  das Original sperrt; die Kopie wird gleich wieder gelöscht. Genommen
  wird das Bild, das 32 px am nächsten kommt, abgelegt unter
  `cache/site-icons/<host>.png` (§4.81) und danach nie überschrieben.
  Gemessen: Edge schreibt das Symbol einer neu besuchten Seite nach
  etwa 13 s in die Ablage; deshalb wird 20 s und 60 s nach einem Besuch
  nachgesehen, solange es fehlt, und 2 s nach jedem Start. Ist die
  Ablage unlesbar (neues Format, mitten im Schreiben kopiert), bleibt es
  beim Anfangsbuchstaben in den Auswahlfarben der Palette
  (Highlight/HighlightedText). Mit Links im normalen Browser gibt es nur
  den Buchstaben.

### 4.80 Atlas als Bild (`poe_view/extras/atlas`) und aufgehobene Seasons

Peter, 2026-12-23: "danach als neues Modul den Atlas in einem eigenen
Release"; am 2026-12-25 zum Entwurf mit seinem echten Stand: "Entwurf
passt", die Sonderknoten "auch mitnhemen", "Ja, Seasons aufheben" und
"Bitte auch die Delve-Daten aufheben, die Delve-Grafik/Mine per
Rechtsklick als Grafik speicherbar machen". Das zweite Modul unter
`poe_view/extras` (§4.76).

**Die Lage** kommt aus der Atlas-Grafik von poedb.tw, derselben Seite wie
`atlas.MAPS`/`TIERS` (§4.75). Die Seite zeichnet den Atlas als SVG: je
Knoten ein `<text x= y=>` mit Namen und einer Klasse, je Verbindung ein
`<line>` (doppelt, einmal mit `class='green'`). `tools/make_atlas_layout.py`
liest das und schreibt je Season ein Modul `layout_<season>.py` (Name, x,
y, Art; Kanten als Namenspaare). Für Covens (3.30): 185 Knoten — die 100
Karten, 23 Unique-Karten, 12 Sonderkarten (Guardians, Citadels, Vaal
Temple …), 25 Bosse/Begegnungen, 21 Liga-Gebiete ohne Linien, 4
Watchstone-Plätze — und 226 Verbindungen, 150 davon zwischen den 100
Karten; jede Karte hat mindestens eine. Das Werkzeug bricht ab, wenn eine
Karte aus `MAPS` fehlt oder ohne Linie bleibt. Die Klasse an der Schrift
ist bei poedb nur die Farbstufe, nicht die Kartenstufe (Cage steht als
`tier1`, ist aber Stufe 5) — die Stufe kommt weiter aus `TIERS`. Das
Hintergrundbild der Seite ist GGGs Grafik und wird nicht übernommen.
Zwei Namen kommen mehrfach vor (Forgotten Shrine ×3, Syndicate Hideout
×4), beide ohne Linien, also unschädlich.

**`layouts.LAYOUTS`** hält jede Season mit Lage, eine alte bleibt
stehen: Frühere Ligen zeichnen ihren eigenen Atlas. Schlüssel ist die
Season-Kennung aus `season_log` ("Coven"). Für die Seasons davor gibt es
keine Lage — poedb zeigt nur den laufenden Atlas —, sie tauchen in der
Auswahl nicht auf.

**Stand je Knoten** (`model.states`, ohne Qt):

- Karte: `done` mit Atlas-Punkt in dieser Liga und Season, `entered`
  betreten ohne Punkt, sonst `open`.
- Sonderknoten: `entered` oder `open`; sie geben keinen Punkt. Erkannt am
  Zonennamen in der Client.txt — an Peters Log am 2026-12-25 nicht
  nachprüfbar, er hatte noch keinen betreten (80 Namen, 0 Treffer).
  Heißt eine Zone im Spiel anders als bei poedb, bleibt ihr Knoten hohl.
- Watchstone-Plätze: kein Stand, nur Wegpunkt der Linien.

"Betreten" heißt in DIESER Season: `last_seen` der Zonen-Zeile zwischen
Beginn dieser und der nächsten Season. Die permanenten Ligen laufen über
Seasons hinweg; eine Grotte der Vorsaison ist im neuen Atlas nicht
betreten. Platzhalter-Zeilen der Zonen-Tabelle zählen nie.

**Aufheben der Punkte** (`services/atlas.remembered_points`,
`atlas-<Konto>.json`): Bis dahin kamen die Punkte bei jedem Öffnen frisch
aus der Client.txt — kürzt das Spiel sie, waren sie weg. Und die Liga
eines Punkts lässt sich nur während seiner Season bestimmen
(`_league_lookup`: davor heißt sie "… (earlier)", weil die Charaktere
in die permanente Liga gewandert sind). Deshalb hält jeder Punkt beim
ersten Sehen seine Liga fest; eine gespeicherte bleibt, eine unbekannte
wird nachgetragen, sobald sie bekannt ist. Geschrieben wird nur bei
Neuem. Die Zonen-Tabelle liest seither dieselben Punkte (ein
gespeicherter gilt mit seiner Liga, Rest wie bisher), damit beide nie
Verschiedenes sagen. Bei Peter am 2026-12-25 gespeichert: 65 Punkte in
Covens, die übrigen 199 aus Allflame und davor mit "(earlier)"-Namen —
ohne Lage nur aufgehoben, nicht gezeigt.

**Das Fenster** (`window.AtlasWindow`): Liga-Auswahl (laufende Liga
oben, dann jede mit Punkten, jüngste zuerst, "Covens — 3.30"), Zähler
"Atlas 64/100 · 15 entered without a point", Legende, ⟳ Refresh. Das Bild
(`AtlasView`) zeichnet in den Koordinaten der Lage mal 1,6 und passt sie
ins Fenster ein; Mausrad zoomt um die Maus (1- bis 8-fach), Ziehen
verschiebt, Doppelklick zeigt alles. Tooltip: Stufe, Stand mit Zeit des Punkts, Besuche, Tode,
Durchschnittszeit, XP/h (`zone_table.xp_per_hour_text`, dieselbe Rechnung
wie die Spalte) und letzter Besuch. Rechtsklick speichert das Bild
(§ui/image_export).

**Die Namen** (`labels.place`, ohne Qt; Peter, 2026-12-25: "Teilweise ist
die Beschriftung auch überlappend"). Zuerst stand jeder Name stur unter
seinem Knoten in einem 120 breiten Kasten: Nachbarn überdeckten sich,
"Absence of Patience and Wisdom" war an beiden Enden abgeschnitten. Jetzt
hat jeder Name 12 Plätze am Knoten und 36 abseits mit Strich, ein- oder
zweizeilig, und nimmt den billigsten: fremde Namen und Knoten sind teuer
(1000/600), Linien billig (0,25 je Pixel), unter dem Knoten kostet
nichts. Danach zieht reihum jeder um, bis keiner mehr gewinnt. Ein Strich
darf durch keinen fremden Knoten laufen — im ersten Versuch zeigte der von
"Twisted Distant Memory" auf "Augmented". Nebeneinander halten zwei Namen
9 Abstand, sonst lasen sich "Dungeon" und "Sepulchre" als einer.
Gleichnamige Nachbarn teilen sich einen ("Syndicate Hideout ×4"). Gemessen
mit Segoe UI: keine Überdeckung, ein Strich, 0,2 s, und das nur beim ersten
Zeigen einer Lage (die Plätze hängen nicht am Stand). Der Rahmen des Bilds
schließt die Namen ein. Schrift ohne Hinting: Es rundet jeden Buchstaben
vor dem Skalieren auf ganze Pixel, die Abstände wurden ungleich.

**Die Auflösung gespeicherter Bilder** (Peter: "Bitte die exportierten
Images in optimaler Auflösung exportieren"). `QWidget.grab` lieferte die
Größe des Fensters, die Mini-Karte also 164 Pixel breit. Jetzt zeichnet
`image_export.render_widget` neu mit `LONG_SIDE` = 4000 Pixeln an der
langen Seite; der Atlas (`AtlasView.image`) dabei immer ganz, gleich wohin
gezoomt ist — ein Ausschnitt lässt sich aus 4000 Pixeln schneiden. Größe
der Dateien: Atlas 1,2 MB, Mini-Karte 85 KB, Graph 31 KB.

Farben gerechnet gegen den Grund #1b1f24: Schrift 13,3:1, erledigte
Namen 6,5:1, Sonderknoten 7,1–12,1:1. Offene Karten sind hohl mit grauem
Rand und heller Stufe: gefüllt grau hatte die dunkle Zahl nur 3,5:1.

**Was das Modul bekommt:** `ExtraContext` wuchs um `account_name`,
`current_league`, `character_level`, `zone_records`, `atlas_points` und
`client_log_problem` — alle als Funktionen, mit Vorgaben für "weiß das
Hauptfenster nicht", damit der Client.txt-Viewer unverändert bleibt.
Beim Öffnen erst die Zonen-Zeilen (`_load_zone_records` frischt dabei die
gespeicherten Punkte auf), dann die Punkte.

**Hinweis ohne Client.txt** (`_client_log_problem`): Zones, Lab, Delve,
Client log und Atlas sagten "the zone watcher is currently off", auch
wenn sie an war und nur der Pfad nicht stimmte. Jetzt je nach Fall "…
and the zone watcher is currently off. Turn it on …" oder "… but there
is no Client.txt at the path set under Settings > Zone Refresh. Point it
at your Path of Exile folder there".

**Delve: frühere Ligen und Bilder.** Gespeichert war schon alles
(`delve-<Konto>.json`, `delve-map-<Konto>.json`), das Fenster zeigte aber
nur die Liga, in der gespielt wird. Jetzt steht links eine Liga-Auswahl
(laufende oben, folgt ihr; dann jede frühere mit Ausflügen, jüngste
zuerst; versteckt bei nur einer; unbekannte als "Unknown league"). Die
Mini-Karte zeigt die Mine der gewählten Liga (`MapStore.load(league)`),
der Ring schreibt weiter in die laufende.

**Mini-Karte: eine Datei je Liga, Leeren nur von Hand.** Bis 2026-12-25
standen alle Minen eines Kontos in `delve-map-<Konto>.json` (eine Zeile,
ein Abschnitt je Liga), und der Rechtsklick bot "Clear this map". Peter:
"Wir sollten das explizit über eine manuelle Handlung auslösen … Ich bin
kein Fan davon sowas direkt per Klick löschen zu können." Den Abschnitt
einer Liga aus einer einzeiligen JSON-Datei zu schneiden, geht leicht
schief (ein Komma, und alle Minen sind unlesbar); eine Datei zu löschen
nicht. Deshalb `delve_map.map_path(konto, liga)` →
`delve-map-<Konto>-<Liga>.json` (Liga wie das Konto auf `[A-Za-z0-9#_-]`
gebracht, der echte Name steht zusätzlich als `league` in der Datei), und
`MapStore.clear` gibt es nicht mehr. `split_shared_file` teilt die alte
Datei bei jedem Zugriff, solange sie noch da ist, auf: Eine schon
vorhandene Liga-Datei gewinnt, danach wandert die alte nach `backups`
(`…vor-aufteilung-<Datum>.json`, wie beim Zonen-Katalog vor den
Lab-Läufen); scheitert das Schreiben, bleibt sie liegen und der nächste
Zugriff versucht es neu. Eine unlesbare alte Datei wird ebenfalls
beiseitegelegt. Die Mine liest `load()` bei jedem Zeigen neu von der
Platte, und `add()` auch — wer die Datei bei laufendem Programm löscht,
sieht die alte Karte bis zum nächsten Auffrischen, der nächste Ring-Klick
beginnt aber schon eine neue.
Damit das über das Season-Ende hält, hat jeder Ausflug ein Feld `league`:
`delve_log.refresh(…, league_at)` trägt es beim ersten Sehen ein, nur
echte Namen (nicht `unknown`, nicht "… (earlier)"), und ein Ausflug, den
die Client.txt neu liefert, behält es. Ohne das hieße "Covens" nach dem
Ende "Standard (earlier)", und die Mine, gespeichert unter "Covens",
fände sich nicht mehr. Bei Peter am 2026-12-25: 23 Ausflüge in Covens,
16 als "SSF Ruthless (earlier)", dazu "Standard (earlier)" und
unbekannte — die älteren lassen sich nicht mehr genauer benennen. Graph und Mini-Karte speichern
per Rechtsklick ein PNG (`ui/image_export.save_widget_image`): Dateiname
mit Art, Liga und Datum, der Dialog beginnt in Dokumente\PoE-VIEW2 wie
bei den Prioritätenlisten, danach im zuletzt benutzten Ordner.

Getestet: Lage (alle Karten, alle verbunden, Arten), Werkzeug (Namen,
doppelte Linien, Slot-Namen, Abbruch bei fehlender/unverbundener Karte,
erzeugtes Modul), Stand (done/entered/open, andere Liga, andere Season,
permanente Liga, Platzhalter, Slot), Auswahl (laufende oben, ohne Lage
weg, unbekannte Liga weg), Aufheben (Liga fest, unbekannt nachgetragen,
kein Schreiben ohne Neues, kaputte Datei), Fenster (Zähler, Wechsel,
Wahl bleibt beim Neuladen, Tooltips, Zoom um die Maus und Grenzen),
Modul (Reihenfolge des Ladens, Hinweis), Hauptfenster (Punkt übersteht
gekürzte Client.txt, Hinweis je Fall); Delve (Liga-Auswahl, Karte und
Leeren je Liga, Dateiname, Ordner, Endung). Gegenproben 16 + 10, alle
fallen. Nativ angesehen mit Peters echtem Stand (auf einer Kopie des
Datenordners): 64/100, 15 gelb, wie im Spiel.

### 4.81 Der Ordner `cache` (`services/cache_folder.py`)

Peter, 2026-12-25: "Gibt es sinnvolle Möglichkeiten die temporären
Dateien vom PoE-VIEW-Ordner zu trennen? Ich meine insbesondere die
jederzeit wieder herstellbaren Cache-Dateien?" Die Zusage des Ordners:
Bei geschlossenem Programm gelöscht, fehlt nichts, was sich nicht neu
holen ließe. `config.cache_dir()` nennt ihn, jedes Modul hängt seinen
Namen an.

| In `cache` | Außerhalb, weil unwiederbringlich |
|---|---|
| `edge-window`, `icon-cache`, `site-icons` | `data-cache-<Konto>.json`: hält trotz des Namens auch, was die API nicht mehr liefert |
| `mod-knowledge`, `gem-knowledge`, `unique-variants` | `passive-tree/archive`: ältere Bäume |
| `passive-tree` (nur der aktuelle) | Mod-Album, Zonen, Delve, Lab, Atlas, Baum-Verläufe |
| `price-cache.json`, `update-check.json` | `backups`, `logs`, `ui-settings.ini` |

**Einschränkung beim Edge-Profil:** Anmeldungen und Add-ons, die jemand
im Nachschlage-Fenster eingerichtet hat, sind mit weg. README und Hilfe
sagen das. Bei Peter sind die Add-ons 427 von 624 MB (2026-12-25; am
selben Tag waren es vorher 1,1 GB, Edge räumt seinen Teil selbst auf).

**Der aktuelle Baum brauchte eine Absicherung.** Ins Archiv kam er bisher
erst, wenn `fetch` einen anderen brachte. Löscht jemand `cache` und hat
GGG inzwischen einen neuen Baum veröffentlicht, wäre der alte weg, samt
der Ansicht aller Stände darauf. Deshalb legt `_keep_copy` sofort nach
dem Download eine Kopie ins Archiv (13 MB).

**Umzug** (`move_old_caches`, aus `main()` vor dem Hauptfenster):
umbenennen statt kopieren (0,03 s für Peters Bestand). Ein vorhandenes
Ziel gewinnt, das Alte bleibt liegen und steht im Log — so sieht es aus,
wenn danach noch einmal v0.35.0 oder älter lief. Scheitert ein Umbenennen,
versucht es der nächste Start wieder. Für das Edge-Profil ist das der
absehbare Fall (ein Edge-Fenster, das PoE-VIEW2 überlebt hat); bis dahin
liefert `profile_dir()` den alten Ort, sonst entstünde am neuen ein leeres
Profil und der Umzug käme nie mehr zustande. Der Baum wird kopiert und
erst gelöscht, wenn neue Ablage und Archiv-Kopie stehen.

**Verworfen:** `%TEMP%` (Windows räumt auf, dann fehlen Mod-Daten ohne
Netz) und `%ProgramData%` (gilt für alle Benutzer des Rechners; das
Edge-Profil enthält Anmeldungen, und ein zweites Windows-Konto könnte die
Dateien nicht ändern).

Getestet in `tests/test_cache_folder.py`; 14 Gegenproben, alle fallen.

### 4.82 Kingsmarch (`poe_view/extras/kingsmarch`)

Peter, 2026-12-26: "fang mit dem Dust-Wert an. Lass uns Kingsmarch
gemeinsam erforschen". Das dritte Modul (§4.76). Die Rekrutierung steht in
§4.84. Vorgeschlagen, nicht gebaut: Uhr und Lieferplaner — alle drei
brauchen den Bildschirm, denn die Client.txt nennt nur das Betreten von Kingsmarch, und
die API liefert keine Arbeiter, Erze oder Schiffe.

**Dust eines Uniques** (`services/dust.py`, seit §4.87 nicht mehr im Modul): Formel und Wert je Unique von poedb.tw,
fest im Programm (`dust_table.py`, erzeugt von `tools/make_dust_table.py`
aus der gespeicherten Seite; das Werkzeug bricht ab, wenn Wert und
Dust-Spalte der Seite nicht mehr zur Formel passen). poewiki.net nennt
dieselben Aufschläge für Qualität, Einfluss und verdorbene Implicits.
Gegen Rogs Vorschau geprüft (2026-12-27, neun Uniques, darunter Qualität,
zwei verdorbene Implicits und Foulborn): alle treffen genau, seit wie in
poewikis Formel für seltene Items erst die Aufschläge und dann das
Item-Level abgerundet werden. Nur Einfluss ist noch nicht nachgesehen. Dass
Qualität und Implicits erst ab bestimmten Rängen der Disenchanting-Station
zählen, spielt keine Rolle: Uniques zerlegt erst Rang 11, der letzte.
Unique-Maps und -Flaschen fehlen, obwohl poedb ihnen einen Wert gibt: Rog
nimmt sie nicht an. Juwelen sind noch nicht ausprobiert.

**Verdorbene Implicits** zählen je +50 %, die API kennzeichnet sie nicht.
Gezählt wird, was die Basis laut RePoE nicht von Haus aus hat, und nur bei
verdorbenen Items: 5 % der unverdorbenen Uniques in Peters Bestand tragen
alte Basis-Implicits aus Standard. Von 240 so erkannten Implicits kam
keins auch an einem unverdorbenen Exemplar desselben Uniques vor; einzige
bekannte Ausnahme ist "Eyes of the Greatwolf" mit eigenen Implicits.

**Nur Uniques im Fenster.** Den Dust magischer und seltener Items zeigt,
soweit er feststeht, die Spalte der Item-Liste (§4.83).

**Fenster statt nur einer Spalte in der Item-Liste:** Die Summe der Auswahl (Dust, Preis, Felder von 120) braucht einen
eigenen Platz. Sortiert ist nach Dust je Chaos, sonst stünde Headhunter
oben. "(legacy)" steht am Namen, weil Zerlegen nicht rückgängig zu machen
ist und der Preis nur für die heutige Fassung gilt. Der Filter vergleicht
Zahlen, nicht die Anzeige ("40,180" läse `first_number` als 40,18).

**Liga-Auswahl** wie in Delve und Atlas (Peter, 2026-12-27): Voreingestellt
ist die **gespielte** Liga (`_active_league`), nicht die im Hauptfenster
gezeigte; dieser Eintrag geht beim Ligawechsel mit. Darunter stehen alle
Ligen mit geladenen Items. `ExtraContext` bekam dafür `leagues`,
`league_items(liga)` (`ItemPlace`), `price_index(liga)` und `is_legacy`.
Preise lädt das Hauptfenster sonst nur für die gezeigte Liga,
`_price_index_of` holt fehlende einmal nach. Das Fenster sieht alle zwei
Sekunden nach, ob sich gespielte Liga oder Preise geändert haben, und liest
nur dann neu. Ohne Preise ist nach Dust sortiert, bis welche da sind; eine
selbst gewählte Sortierung bleibt.

### 4.83 Dust-Spalte der Item-Liste (`services/affixes.py`)

Peter, 2026-12-27: "Wir könnten den Dustwert ja dann eigentlich auch für alle
Items bestimmen und in der Itemliste aufnehmen, oder?" Uniques rechnet
`dust_for` (§4.82). Bei magischen und seltenen Items zählt die Mindeststufe
jedes Mods; die Formel steht auf poewiki.net (Tests von Kubuxu) und traf bei
Rog alle vier verglichenen Items, auch eines mit Werkbank-Mod: Dort zählt die
Stufe des Rezepts.

**Die Mindeststufe nennt die API nicht.** Die Tier-Leitern (§4.53) helfen nur
bei Mods mit einer Zeile, die allein auf ihr stehen. `Affixes.score_of` sucht
deshalb alle Kombinationen aus Präfixen und Suffixen, die auf dieser Basis bei
diesem Item-Level möglich sind und zusammen genau die Zeilen ergeben. Zuerst
nur, was von selbst rollt; passt nichts, mit Essenzen und enthüllten Mods;
zuletzt mit allem. Werkbank-Mods erkennt `explicitModsFlags`, welche es gibt
und worauf, sagt RePoEs `crafting_bench_options`. Mods aus "Royale" fallen
weg: Sie liegen nie auf normalen Items, ihre Werte überschneiden sich aber mit
den echten und machten ein Viertel der Items mehrdeutig.

**Nur was feststeht, wird gezeigt.** Führen mehrere Kombinationen zu
verschiedenen Punkten, bleibt die Zelle leer. Eindeutig war der Dust
(Ausrüstung, 2026-12-27) bei 80 % in SSF Ruthless, 76 % in SSF R Allflame,
66 % in Covens, 50 % in Standard. Leer bleibt sie auch bei Einfluss,
Eldritch-, synthetisierten und verdorbenen Implicits: Wie die bei seltenen
Items zählen, ist nicht gemessen.

**Zeit:** unter 1 ms je Item, gerechnet erst beim Malen oder Sortieren und
gemerkt. Nach `_MAX_SCHRITTE` gibt die Suche auf. Gebaut wird `Affixes` im
Worker mit den Tier-Leitern (0,1 s). Die Zahl steht ohne Tausendertrennzeichen
da, sonst läse der Spaltenfilter "10,748" als 10,748.

### 4.84 Raulfs Arbeiter (`extras/kingsmarch/recruits.py`, `recruit_log.py`, `recruit_panel.py`)

Peter, 2026-12-21: "für Kingsmarch benötige ich unbedingt ein Tool". Ein
Tastendruck liest die Liste der Arbeiter, und neben jeder Zeile steht, wofür
sich der Arbeiter lohnt. Regeln wie beim Delve-Ring (§4.73): ein Druck, ein
Bild, nichts verlässt den Rechner, nichts geht ans Spiel.

**Ohne Windows-Texterkennung.** Das Fenster hängt immer an derselben Stelle,
also reichen feste Kästen: Kosten und Lohn liest der Ziffernvergleich aus
dem Delve (`delve_digits`), Berufe und Ränge gleichen kleine Raster ab
(`worker_patterns.py`, erzeugt von `tools/make_worker_patterns.py` aus
Peters Bildern). Berufe zählen nach Tinte je Feld, Ränge nach Korrelation,
weil es hinter den hohen Rängen golden leuchtet. Die Lage in der Waagerechten sagt der
Strich vor den Kosten; der linke Rand taugt nicht, er leuchtet unter der Maus.
Namen werden nicht gelesen, das Ergebnis steht ja neben der Zeile.

An sieben Bildern in 2560×1440 (46 Zeilen) stimmt alles; die
Vorlagen stammen allerdings aus denselben Bildern. Auf 1080, 1200 und 1600
Zeilen umgerechnet bleiben einzelne Zahlen leer, falsch war keine.

**Die Schranke für Berufe war zu eng.** Im ersten Versuch im Spiel
(2026-12-27) blieben Schiff IV, Schaufel IV und Spitzhacke V unerkannt: Das
Leuchten verändert den Umriss, und die Vorlagen kannten von den hohen Rängen
nur Hammer IV. Bis 0,20 weicht ein Symbol von den Vorlagen aus anderen Rängen
ab, erlaubt waren 0,12, jetzt sind es 0,25. Verwechselt wird auch so keins:
Der nächste falsche Beruf liegt mindestens 0,09 dahinter. Nur im hellsten
Farbkanal zu messen, brachte nichts.

**Rang V verrät der Ring, nicht die Zahl.** Ein Schiff V wurde als IV gelesen:
Das "V" steht je Beruf an einer anderen Stelle, und der Schiffsrumpf daneben
sah aus wie das "I". Der goldene Ring um das Symbol trennt sauber: Von 21
Punkten darauf sind bei Rang V mindestens 12 golden, sonst höchstens 7.
Gemessen ist das erst an zwei Symbolen (Spitzhacke, Schiff), deshalb hebt das
Programm Bilder von Angeboten mit Rang V auf wie die, auf denen etwas fehlte
(`delve-unread`, Vorsilbe `recruits`).

**Zahlen brauchen zwei gleiche Ablesungen.** Jede wird mit zwei
Helligkeitsschwellen gelesen; widersprechen sie sich, bleibt das Feld leer.
Umgerechnet auf 1080 Zeilen wurde sonst aus 319 eine 119. Und hängt die
letzte Ziffer am Schrägstrich, gilt die Zahl nicht (aus 581 wurde 58).

**Die eigenen Arbeiter** stehen rechts im selben Fenster, 756 Pixel weiter,
mit denselben Zeilenmaßen; statt der Kosten zeigt das Spiel, was sie gerade
tun. Gesucht wird der kürzere Strich vor dem Lohn, auch wenn Raulf niemanden
mehr anbietet. Sie bekommen dasselbe Schild, nur schmaler. Der Mindestrang
gilt für sie nicht, er ist fürs Anheuern da; ein Beruf auf "not needed" zählt
auch hier nicht. Gemerkt werden sie nicht, sie standen ja schon in Raulfs
Liste, und verglichen wird ohne die Kosten, sonst träfe jeder auf sich selbst.

**Das Workers-Fenster einer Station** (`workers.py`; Peter, 2026-12-27: "Im
'Workers'-Screen bräuchten wir dann auch ein Overlay") liest dieselbe Taste.
Symbole und Ziffern sind dieselben, stehen aber in Karten und mittig: Ihre
Zahl ergibt sich daraus, bei welcher Lage alle erkannt werden und daneben
nichts mehr steht. In der linken Liste
sitzen sie knapp einen Pixel weiter links; beim ersten Versuch im Spiel blieb
dort jeder Rang III ungelesen. Sucht man die Zahl nur einen Pixel weit, wird aus
einem verschobenen III sogar eine II, deren Striche sich mit zweien davon
decken. Drei Pixel weit gesucht gewinnt immer III, dafür knapper; die
gerechnete Lage darf dann um 1,5 Pixel nach beiden Seiten falsch sein, ohne
dass sich auf den Bildern etwas ändert. Den Ring sucht das Programm weiter nur
eng, der Schein von IV sieht verschoben aus wie der Ring von V. Welcher Beruf gefragt ist, sagt das erste Wort des
Titels ("Smelting Verisium", "Map Device 1"), verglichen als Raster. Schiffe
haben Eigennamen; ein fremder Titel gilt als Schiff, wenn alle an Bord und der
erste der Liste Shipping können (das Spiel sortiert passende nach oben).
**Grün heißt hier: soll an dieser Station arbeiten** (§4.86). Bei den übrigen
steht dabei, was sie besser können.
Die Schilder stehen neben dem Fenster, in den Karten ist kein Platz. An zehn
Bildern in 2560×1440 (61 Karten) stimmt alles, ebenso an zehn, die das
Programm beim ersten Versuch im Spiel selbst aufgehoben hat.

**Was es bringt** (`output.py`; Peter, 2026-12-27: "ob sich das rentiert mit
diesem Arbeiter oder ob der Arbeiter lieber idlen soll"). Der gemeinsame
Maßstab ist der Shipment Value, denn verschickt wird am Ende alles; beim
Schmelzen zählt nur, was der Barren mehr wert ist als das Erz. Geteilt durch
den Lohn ergibt das eine Zahl, die quer über Schürfen, Schmelzen und Ernten
gilt: Gute Arbeiter bringen um die 30 je Gold, Fehlbesetzte 2 bis 11. Anschaulicher
ist, was 1.000 Barren an Lohn kosten; das steht auf den Schildern ("gold/1k"),
beides steht in den Tabellen. Wer arbeiten soll, entscheidet keine feste
Grenze, sondern der Vergleich unter den eigenen (§4.86). Fürs Segeln,
Kartenlaufen und Entzaubern gibt es keine solche Zahl. Der gelesene Lohn steht auf
jedem Schild als Beleg, dass richtig gelesen wurde.

Die Menge hängt am Erz: 1.470 Crimson Iron, aber 367 Verisium je Stunde. Über
die Karte geöffnet, gilt für alle das Erz im Titel; beim Schmied in der Stadt
hat jede Karte ein eigenes Auswahlfeld. Ist es aufgebraucht, nimmt das Spiel
das wertvollste, das noch da ist, deshalb liest das Programm auch den Vorrat,
auf der Karte am linken Rand, in der Stadt an den Ziffern, die hinter dem
Fenster hervorschauen (die erste genügt: 0 oder nicht). **Amber und Bismuth
kennt es als Wort noch nicht.** Führt der Vorrat trotzdem auf ein einziges
Erz, gilt das; sonst steht statt einer Menge "about 23,000 value/h", und das
Bild wird für die nächste Vorlage aufgehoben.

**Eine 1 ist höchstens 12 Zeilen hoch.** Von einer blassen 3 blieb umgerechnet
nur der senkrechte Teil, 319 wurde 119. Die 3 reicht unter die Zeile und ist
deshalb höher.

**Der Hammer ist Smelting, das runde Symbol Mapping.** Zuerst war es
umgekehrt eingetragen. Aufgeklärt hat es Peters Bild vom Schmelzofen
(2026-12-27): Dort arbeitet jemand mit Hammer IV.

**Maßstab.** Eine Tabelle üblicher Löhne gibt es weder auf poewiki.net noch
auf poedb.tw noch in den Anleitungen. Verglichen wird deshalb mit den
Arbeitern, die man selbst schon gelesen hat (`kingsmarch-recruits.jsonl`, je
Liga, jeder einmal), und zwar der Lohn für gleich viel Arbeit: geteilt durch
1 / 1,5 / 2,05 / 2,72 / 3,5 je Rang (poewiki.net, dort für Farmer und
Disenchanter belegt; beim Schmelzen passt Rang IV). Unter fünf anderen gibt es
kein Urteil, grün ist das billigste Viertel, solange man selbst noch niemanden
mit dem Beruf hat (sonst gilt §4.86). Jeder Arbeiter tut immer nur
eins, also zählt sein bester gesuchter Beruf. Bei Shipping und Mapping senkt
der Rang das Risiko, dafür gibt es den Mindestrang je Beruf.

**Die Schilder verschwinden beim ersten Klick**, spätestens nach 30
Sekunden: Neu würfeln und anheuern ändern die Liste, und nachsehen darf das
Programm nicht von selbst.

**Eine Taste für zwei Fenster.** Delve-Ring und Arbeiterliste haben beide
"^" voreingestellt. In Kingsmarch (Gebietskennung
`KalguuranSettlersLeague`) gehört sie der Liste, solange deren Fenster offen
ist, sonst dem Ring (`DelveWindow.key_free`). Ohne bekanntes Gebiet bekommt
sie, wer zuerst da ist; der andere sagt es in der Zeile neben der Auswahl.

### 4.85 Die eigenen Arbeiter als Tabelle (`extras/kingsmarch/crew.py`, `crew_panel.py`)

Peter, 2026-12-27: "Wir sollten in PV auch eine Tabelle mit unseren aktuell
rekrutierten Arbeitern anzeigen". Die API kennt sie nicht. Die Liste wächst
deshalb aus denselben Tastendrücken wie die Schilder (§4.84), je Liga in
`kingsmarch-workers.json`: Raulfs rechte Liste und die Workers-Fenster der
Stationen zeigen sechs bis sieben auf einmal.

**Der Name ist ein Bild.** Er steht in Handschrift da, und gelesen wird sie
nicht; aufgehoben wird der Ausschnitt (rund 3 KB je Arbeiter).
Wiedererkannt wird ein Arbeiter an Berufen, Rängen und Lohn. Stehen auf einem
Bild zwei gleiche, sind es zwei; stehen sie auf verschiedenen, hält das
Programm sie für denselben.

**Wer entlassen ist, zeigt sich nur an der Gesamtzahl.** Dass jemand auf einem
Bild fehlt, sagt nichts. Über der Liste steht aber "18/90": Sind so viele
innerhalb von 15 Minuten gelesen, gelten die übrigen als gegangen. Sie bleiben
in der Datei (`gone`) und kommen zurück, sobald sie wieder auf einem Bild
stehen. In Raulfs Fenster ist diese Zahl größer gesetzt als die Löhne und wird
vor dem Vergleich auf deren Größe verkleinert. Ist sie nicht zu lesen, gilt die
letzte.

**Wo jemand arbeitet**, wissen nur die Workers-Fenster: Wer der Station
zugeteilt ist, steht rechts, und bei den anderen verrät die Breite der grauen
Schrift, ob dort "Idling" steht. In Raulfs Liste ist dieselbe Schrift zu blass
dafür, dort bleibt der letzte bekannte Ort stehen. Deshalb heißt die Spalte
"Last seen at".

Menge und Wert rechnen mit dem wertvollsten Erz (Verisium); welches gerade
dran ist, steht nur auf den Schildern. Eine unlesbare Datei wird nicht
überschrieben. An zehn Bildern kamen genau die 18 Arbeiter heraus, die das
Spiel nannte.

### 4.86 Wer arbeiten soll (`extras/kingsmarch/advice.py`)

Peter, 2026-12-27: "Für mich ist nur von Interesse, so wenig Gold wie möglich
auszugeben um den maximalen Ertrag zu bekommen, zumal die Arbeiter mehr Idle
sind als arbeiten". Aus einem Erz wird immer ein Barren, ein höherer Rang ist
nur schneller fertig, und wer nichts tut, kostet nichts. Also soll der
arbeiten, bei dem dieselbe Arbeit am wenigsten kostet. Eine feste Grenze ("ab
15 Shipment Value je Gold") gab es nur einen Abend lang: Sie sagte nichts
darüber, ob ein billigerer danebensteht.

**Die eigenen** bekommen eine Reihenfolge je Beruf ("use first", "use 2nd,
581/h is 2% cheaper"). Ab 15 % Unterschied, einstellbar, heißt es "leave
idle". Statt des Namens steht der Lohn des Billigeren da, Namen liest das
Programm nicht. Beim Segeln und Kartenlaufen senkt der Rang das Risiko, nicht
die Dauer: Dort zählt der Lohn selbst, und nur gegen Arbeiter mit mindestens
demselben Rang. Auf Schiffe braucht man mehrere, deshalb sagt das Programm
dort nie "leave idle".

**Raulfs Angebote** messen sich am billigsten eigenen: Was spart jede Stunde,
die der Neue statt seiner arbeitet, für dieselbe Menge, und nach wie vielen
Arbeitsstunden sind die Kosten wieder drin? Grün wird es bis 24 Stunden. Der
Reroll (2.000 oder 16.000 Gold) steckt nicht darin, der ist beim Lesen schon
bezahlt. Ein billigerer Kartenläufer mit niedrigerem Rang wird nicht grün
("saves 479/h, but more risk").

Verglichen wird mit allen, die einmal gelesen wurden (§4.85). Ob der
Billigere gerade woanders arbeitet, sagt nur die Tabelle, soweit bekannt
("now Farming").

### 4.87 Was ein Modul benutzen darf (`poe_view/extras/api.py`)

Peter, 2026-12-27: "Ich möchte, dass PV die Basis ist, dass man sich das
einfach runterladen kann und ausführen, schlicht, ohne andere Tools.
Zusätzlich möchte ich aber noch bestimmen können, ob andere Tools, wie z.B.
Delve, Lab oder Kingsmarch, integriert werden." Die Module sollen dafür in
ein eigenes Repo und als Dateien, die jeder Nutzer selbst dazulegt, in den
Datenordner. Von den vier Einwänden gegen Download-Plugins (§4.76) bleibt
der wichtigste gewahrt: PoE-VIEW2 lädt nie selbst Code aus dem Netz.

Die Vorbereitung dafür, noch ohne sichtbare Änderung (das Laden selbst:
§4.88). Bis zum Umzug stecken die Module weiter in der .exe:

- **`extras/api.py` ist die einzige Tür.** Ein Modul importiert von
  PoE-VIEW2 nur, was dort in `__all__` steht. Liegt es erst als Datei bei
  jemandem, bricht sonst jede Umbenennung im Programm unbemerkt ein Modul.
  Zieht etwas um, ändert sich nur diese Datei.
- **Das Programm kennt kein Modul beim Namen**, außer in `all_extras()`.
  Statt `kingsmarch.wants_key()` fragt das Hauptfenster
  `extras.key_wanted()`; ein Modul meldet sich über `Extra.wants_key`.
- **Was Programm und Modul beide brauchen, liegt im Programm:** die
  Dust-Berechnung (`services/dust.py`, für die Spalte der Item-Liste),
  `services/duration_text.py`, `game_capture.hide_from_capture`.

`tests/test_extras_api.py` prüft die ersten beiden Punkte am Quelltext, auch
Importe innerhalb von Funktionen. Tests, die etwas vom Bildschirm ersetzen,
müssen es an `api` tun: Dort holt das Modul es ab.

### 4.88 Module aus Dateien (`poe_view/extras/loader.py`, `contract.py`)

Eine `.pvx` ist eine ZIP-Datei im Ordner `extras` des Datenordners, mit
`extra.json` (Schlüssel, Titel, Beschreibung, Version, Schnittstelle,
`page`) und genau einem Paket `pvx_<key>`, dessen `EXTRA` der Eintrag ist.
Der Ordner liegt im Datenordner statt neben der .exe: Dort finden ihn .exe
und Start aus dem Quellcode, und eine .exe im Download-Ordner sammelt keine
Module ein, die zufällig daneben landen.

**Kein Code ohne Ja.** Ein Modul darf alles, was PoE-VIEW2 darf; prüfen
lässt sich das nicht, also entscheidet der Nutzer. Vorher wird nur
`extra.json` gelesen. Gemerkt wird der SHA-256 der Datei, jede andere Fassung
fragt neu. Auch das Nein wird gemerkt und lässt sich über das Häkchen unter
Settings → Extras zurücknehmen. Die Texte aus der Datei stehen als reiner,
einzeiliger Text in der Frage, damit sie dort nichts vortäuschen. Gefragt
wird erst, wenn das Fenster steht (`main.py`), sonst hinge der Start.

**Ausgeführt wird aus dem Speicher**, über einen eigenen Importer statt
`zipimport`: Was läuft, sind genau die Bytes, deren Prüfsumme bekannt ist.
Und die Module importieren ihre Fenster erst beim Öffnen; wäre die Datei
bis dahin durch eine neue ersetzt, mischten sich zwei Fassungen.

**Die Schnittstelle hat eine eigene Nummer** (`contract.API_VERSION`),
unabhängig von der Programmversion: Kommt in `api.py` etwas dazu, steigt die
zweite Zahl; fällt etwas weg oder ändert sich, die erste. Passt ein Modul
nicht, steht es mit dem Grund im Menü ("⚠ …: not loaded") und in den
Einstellungen, statt wortlos zu fehlen.

**Bibliotheken:** PyInstaller packt nur ein, was das Programm selbst
importiert, und sieht ein Modul von außen nie. `contract.STDLIB` und `QT`
sind die Zusage, `PoE-VIEW2.spec` nimmt sie als `hiddenimports`, und ein Test
hält die Module daran. Mit einer echten .exe geprüft (2026-12-27): ein
Probe-Modul findet alle 98 zugesagten Teile, eines, das beim Laden
abstürzt, hält den Start nicht auf. Die .exe wächst um 0,3 MB.

**Fehler im Modul bleiben im Modul:** `open`, `close` und `wants_key`
laufen durch `_geschuetzt`. `close` ruft das Hauptfenster beim Beenden,
`wants_key` mehrmals in der Sekunde. Entfernt wird ein Modul nur von Hand,
durch Löschen der Datei; seine Daten bleiben.

## 5. UI-Konzept (Hauptfenster)

Ein Hauptfenster: Navigation links (Charaktere + Stash getrennt), Items
rechts, Dashboard unten. Die Skizze ist der ursprüngliche Entwurf und
zeigt nicht jedes spätere Element (Leveling-Feld, Filterleisten, Knöpfe
für Zonen, Mods und Lab); die einzelnen Bausteine beschreiben die
Abschnitte in Kapitel 4. `docs/ui-mockup.html` zeigt noch den
ursprünglichen gemeinsamen Baum.

```
┌────────────────────────────────────────────────────────────────────────┐
│  PoE-VIEW2                                              [– □ ✕]        │
├────────────────────────────────────────────────────────────────────────┤
│ Datei   Account   Ansicht   Hilfe                                      │
├────────────────────────────────────────────────────────────────────────┤
│ [🔑 Login] [⟳ Aktualisieren]  Liga: [Settlers ▾]   🔍 [Item-Filter…  ] │
├──────────────────────┬─────────────────────────────────────────────────┤
│ Charaktere            │ ITEMS — "Currency 1"          (142 Items)       │
│  MeinChar (91)        ├──────┬────────────┬─────────┬──────┬──────┬─────┤
│  Zweitchar (67)       │ Icon │ Name       │ Typ     │ Lvl  │ Qual │ Stk │
│ Stash          #  ⟳/⬇ ├──────┼────────────┼─────────┼──────┼──────┼─────┤
│  ▪ Currency 1  45 ⟳heu│ [ø]  │ Divine Orb │ Currency│  –   │  –   │ 12  │
│  ▪ Currency 2      ⬇  │ [◆]  │ Awakened…  │ Gem     │  5   │ 20%  │  1  │
│  📁 Gems              │ [▣]  │ Chaos Orb  │ Currency│  –   │  –   │ 843 │
│    ▪ Leveling  12 ⟳3d │ …    │            │         │      │      │     │
│  📁 Maps              │      │ (Spalten sortierbar, Filter oben)        │
│   🗂 Tier 6    58   ⬇ ├──────┴────────────┴─────────┴──────┴──────┴─────┤
│                       │ ITEM-DETAIL                                     │
│                       │ ┌────┐  Awakened Multistrike Support            │
│                       │ │IMG │  Gem · Level 5 · Quality +20%            │
│                       │ └────┘  Requires Level 72 · corrupted           │
├──────────────────────┴─────────────────────────────────────────────────┤
│ RATE-LIMIT   Policy: stash-request-limit                                │
│ [███████░░] 8/15 · 15 s · next in ~4s  [██░░░░░░] 12/90 · 300 s · ~2:19●│
│ Warte: – s                                                              │
├─────────────────────────────────────────────────────────────────────────┤
│ Bereit · Eingeloggt als PeterM · Not affiliated with Grinding Gear Games│
└─────────────────────────────────────────────────────────────────────────┘
```

**Toolbar-Kontextmenü deaktiviert:** `QMainWindow` bietet per Default ein
Rechtsklick-Kontextmenü über der Toolbar an, mit dem sich diese komplett
ausblenden lässt (`setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)`
am Fenster deaktiviert es). Ohne Menüleiste gäbe es dann keinen Weg mehr
zurück — Login, Refresh, Liga-Wahl, Typ-Filter und Suche wären komplett
verschwunden.

**Zwei Toolbar-Zeilen** (Peter, 2026-08-01: die erste Zeile wurde bei
schmalerem Fenster am rechten Rand abgeschnitten — Liga-Wahl, Typ-Filter
und Suche waren dann unsichtbar). Zwei getrennte `QToolBar`-Instanzen,
per `self.addToolBarBreak()` zwischen ihnen erzwungen auf zwei Zeilen:
oben Login/Refresh/Mode/Load-All-Tabs/Export/Settings, darunter
Liga-Wahl, Typ-Filter, Suchfeld und Regex-Umschalter — die Widgets, die am
ehesten gleichzeitig gebraucht werden und am meisten horizontalen Platz
beanspruchen.

**Extras-Menü** (Peter, 2026-12-21): Mod-Album, Zonen-Tabelle, Lab-
Bestenliste und Delve-Fenster stehen nicht mehr als vier Knöpfe in der
oberen Zeile, sondern im Menü hinter EINEM `QToolButton` "🧰 Extras"
(`_extras_button`, `InstantPopup`, Menü `_extras_menu` mit
`setToolTipsVisible(True)`, sonst zeigt ein `QMenu` die Tooltips der
Aktionen nicht). Anlass war Peters Befund nach v0.32.0, dass Delve und Lab
die API gar nicht nutzen und das Programm vom Hauptvorhaben wegwanderte;
Mods und Zonen sind nach seinen Worten "im Prinzip reine Statistiken" zum
Nachschlagen. Entschieden wurde: kein eigenes Programm abspalten (geteilter
Client.txt-Code, doppelte Pflege), Delve/Lab bekommen nur noch Fixes, die
Oberfläche stellt die API-Funktionen nach vorn. Die vier `QAction`s
(`_mod_album_action` usw.) bleiben unter ihren Namen erhalten, nur ihr
Platz ist das Menü.

**Mindestfenstergröße 800x600** (`setMinimumSize`, Peter, 2026-08-01:
"pragmatisch auf die bekannte Größe"), damit die zweite Zeile nie in den
Toolbar-Overflow-Pfeil "…" kollabiert und die Suche verschwinden lässt.
Die Breiten-Schwelle wurde real am Fenster gemessen (NICHT mit dem
Offscreen-Test-Setup — dessen fehlende echte Schriftart verzerrt
Pixelbreiten, siehe FALLSTRICKE #55): Suchfeld weg unterhalb 740px,
wieder da ab 745px. 800px ist bewusst kein exaktes Mindestmaß, sondern
der gängige Standard-Wert mit ordentlichem Puffer; die Höhe 600 ist
ungemessen (kein bekanntes Abschneide-Problem), ebenfalls der übliche
Standard.

**Elemente & Verhalten:**

| Bereich | Widget | Verhalten |
|---|---|---|
| Navigation: Charaktere | `CharacterList` (`QListWidget`) | Bewusst KEIN Tree — Charaktere haben keine Unterstruktur (spart eine Ebene samt Auf- und Zuklapp-Klick). Flach, absteigend nach Level, liga-gefiltert (`MainWindow._apply_character_league_filter`, siehe unten „Liga-Dropdown als einzige Quelle der Wahrheit“). Höhe begrenzt (`setMaximumHeight`), damit der Stash-Baum den meisten Platz bekommt. |
| Navigation: Stash | `StashTree` (`QTreeWidget`), 3 Spalten, **Header sichtbar** | Kein umschließender "Stash"-Wurzelknoten mehr — die Tabs SIND die Top-Level-Einträge (spart eine weitere Ebene). Ordner rekursiv (children), Map-Fächer zusätzlich nach Sektion gruppiert (§4.10). Namensspalte per `QHeaderView.ResizeMode.Interactive` (NICHT `Stretch` — Stretch-Spalten lassen sich in Qt nicht per Maus verbreitern, das war ein echter Bug) mit großzügiger Startbreite, per Header-Rand manuell nachziehbar. Tab-Farbe aus API als kleines Icon-Quadrat VOR dem Namen, bewusst NICHT als Textfarbe (manche API-Farben sind auf dunklem Grund sonst unlesbar). Klick auf Tab → `FetchStashItems`-Job, sofern nicht bereits im Cache. Spalte 2 (**#**) zeigt die Item-Anzahl (eigene Spalte statt "(N Items)"-Text im Namen; Details §4.7.1). Spalte 3 zeigt GENAU EINEN von DREI sich gegenseitig ausschließenden Zuständen (§4.7.1, §4.12): **⬇**-Text, solange nie geladen; ein **⟳-Button mit Alters-Beschriftung** (exakte Uhrzeit "⟳ 14:32:46" bei heute geladenen Daten, sonst "⟳ vor 3d") sobald mindestens einmal geladen — Klick lädt genau diesen Tab bewusst AM Cache vorbei neu (`stash_refresh_requested`-Signal); oder **📴** statt ⟳, solange GGG nicht erreichbar ist (Offline-Modus, §4.12) — derselbe Button, nur die Beschriftung ändert sich, ein Klick versucht trotzdem ein Neuladen. Rechtsklick öffnet ein Kontextmenü mit "🔍 Rohdaten anzeigen" (`raw_data_requested`-Signal, §4.9) — öffnet/aktualisiert den nicht-modalen Rohdaten-Mini-Viewer — sowie "▸ Expand All"/"▾ Collapse All" für den ganzen Baum (§4.7.3), Letzteres unabhängig davon, worauf geklickt wurde. |
| Typ-Filter (Toolbar, neben Liga) | 9× `_TypeFilterCheckBox` (eigene `QCheckBox`-Unterklasse) | Normal/Magic/Rare/Unique/Gem/Currency/Div Card/Map + "Sonstige" (§4.11) — Farbe des Käschchens = Typ-Farbe (Pink für "Sonstige"), Name nur im Tooltip. Alle neun standardmäßig an. Drei Gesten statt reinem An/Aus (Peter, 2026-07-28): ein modifierloser Klick zeigt NUR diesen Typ (`solo_requested`-Signal → `_solo_type_filter`) — der weitaus häufigere Wunsch als "nur diesen einen abwählen"; Strg+Klick bleibt das native `QCheckBox`-Einzel-Umschalten (dazu-/wegnehmen aus einer bereits eingeschränkten Ansicht, per `super().mousePressEvent()` durchgereicht); Strg+Umschalt+Klick oder Doppelklick setzen über `reset_requested` wieder alle Typen an. Ein normaler Doppelklick würde von Qt sonst als zwei Einzelklicks gewertet (Haken am Ende unverändert) — deshalb eigene `mouseDoubleClickEvent`-Behandlung. |
| Item-Tabelle rechts oben | `QTableView` + `QSortFilterProxyModel` | Spalten: Icon, Tab, **Position** ("#3 (4, 7)", Tab-Nummer plus Item-Koordinate, §4.11, unterscheidet gleichnamige Fächer), Name, **Base** (`item.baseType`, z. B. "Sun Plate", "Crimson Jewel" — anders als Name bei Uniques/Rares immer die reine Basis statt des Fantasienamens), Typ, Level, Quality, Stack, iLvl, **Anf.Lvl, Str, Dex, Int** (aus dem `requirements`-Array, §4.11), **Mods** (explicitMods, überwiegend Map-Modifikatoren, Tooltip zeilenweise) und **Value** (poe.ninja-Chaos-Wert × Stack, §4.14; leer bei unbekanntem Preis, unter 1 Chaos dezent Richtung Hintergrund abgeblendet). Klick auf den Spaltenkopf sortiert numerisch über `NUMERIC_SORT_ROLE`, also nach echten Zahlen statt nach Strings; Zeilen ohne Wert ("–") landen unten. Das Suchfeld sucht fächerübergreifend über die ganze Liga und schließt Item-Properties wie "Item Quantity" ein; ein eingebauter Clear-Button leert es, `*` zeigt alles an (gedacht für den Komplett-Export, §4.11). Je Spalte lässt sich über das Header-Rechtsklick-Menü zusätzlich ein Filter-Ausdruck setzen (`>=20`, `<45`, `=Text`, Teilstring), aktive Filter markiert ein 🔍 im Header. Sichtbarkeit UND Reihenfolge sind konfigurierbar (§4.18) — schnelles Ein/Aus per Header-Rechtsklick, volle Kontrolle inkl. Drag&Drop-Reihenfolge über den Settings-Dialog (⚙-Toolbar-Button, Reiter "Columns") — und werden in `%LOCALAPPDATA%/PoE-VIEW2/ui-settings.ini` gespeichert; "Typ" ist standardmäßig aus, da die Rarity bereits die Namensfarbe bestimmt. Die Tab-Spalte verwaltet die Anwendung selbst und ist nicht konfigurierbar: aus bei Einzelfach-Auswahl, an in Aggregat-Ansichten ("Alle Tabs", Spezial-Tab-Elternknoten, liga-weite Suche), wo sie die Herkunft trägt ("Map (Tier 1)"). |
| Item-Detail rechts unten | eigenes Widget | Großes Icon, Name in Rarity-Farbe (frameType) mit Tag-Suffix `[Unidentified, Corrupted]` (nur die zutreffenden Tags), eigene Zeile mit iLvl/Req.Lvl/Req.Str/Dex/Int (dieselben Helfer wie die Tabellenspalten, §4.11 — hier bewusst NUR im Detail-Panel, nicht zusätzlich in der Tabelle), Properties, Mods. Aktualisiert bei Zeilenauswahl. |
| Rate-Limit-Dashboard | `QProgressBar` pro Regel + Status-LED + Countdown | Gefüttert über das Signal `rate_limit_changed` und den 1-Sekunden-Tick (§4.8). Farbe je Regel: grün < 60 %, gelb < 90 %, rot ab 90 %/Wartephase. Countdown zeigt verbleibende Wartezeit; `(Paused)` neben dem Policy-Namen, solange der Refresh-Modus "Pause" aktiv ist. Jedes Regel-Label nennt zusätzlich eine grobe Restzeit bis zur nächsten Absenkung des Zählers (`12/30 · 300 s · next in ~2:19`, §4.8, immer mit `~` — GGGs Zähler sinkt blockweise, nicht gleitend pro Treffer, FALLSTRICKE #45 Runde 6) — ohne sie sieht eine völlig normale Phase, in der noch gar nichts frei werden kann, wie ein Hänger aus. *Intention: Der User soll immer sehen, WARUM die App gerade wartet.* |
| Statusbar | `QStatusBar` + `QProgressBar` (busy) | Login-Status, laufender Job, permanenter GGG-Disclaimer. Die `QProgressBar` läuft mit `setRange(0, 0)` im "busy"-Modus (Qt animiert das eingebaut, kein eigener Timer nötig). Sichtbarkeit hängt am eigenen `busy_changed`-Signal des Workers (`True` rund um jeden Job), NICHT am `status`-Text — siehe §4.5.1 zur Begründung. Ein permanentes **Offline-Banner** ("📴 Offline — GGG nicht erreichbar, zeige zwischengespeicherte Daten", §4.12) erscheint bei Konnektivitätsproblemen — als eigenes Label, damit die nächste "Lade …"-Statusmeldung es nicht überschreibt. Ein zweites permanentes Label (`_stack_sum_label`) zeigt die Summe der Stack-Größe über die aktuell sichtbaren (gefilterten) Zeilen ("Stack total: 12,345") — Items ohne Stack-Größe (Ausrüstung) zählen nicht mit, und die Zeile erscheint NUR, wenn alle stapelbaren Treffer denselben `display_name` tragen (FALLSTRICKE #39: bei "*" oder einer ungefilterten Truhe mit mehreren Currency-Sorten wäre eine Summe über verschiedene Item-Typen hinweg bedeutungslos). Ein drittes permanentes Label (`_value_sum_label`, §4.14) zeigt den Gesamt-Chaos-Wert derselben sichtbaren Zeilen ("Value: 1,234c") — anders als die Stack-Summe AUCH über verschiedene Item-Namen hinweg sinnvoll, erscheint also schon bei einem einzigen Item mit bekanntem Preis. Beide Summen-Labels hängen NUR an `proxy.modelReset` (`_update_summaries`, garantiert genau ein Signal pro `set_items()`) und werden zusätzlich an jeder Stelle, die den Filter ändert, GENAU EINMAL explizit aufgerufen (`_apply_debounced_search_filter`, `_on_type_toggled`, `_apply_column_filter`, `_clear_column_filters`) — NICHT an `layoutChanged`/`rowsInserted`/`-Removed` (FALLSTRICKE #39, zweiter Teil: genau das war der O(n²)-Bug). |

**"Alle Tabs laden" (Bulk) und CSV-Export:** Über den Toolbar-Button "⇊ Alle
Tabs laden" holt der `ApiWorker` (`FetchAllItemsJob`) die Items sämtlicher
Nicht-Ordner-Tabs der aktuellen Liga sequenziell — jeder Tab durchläuft
denselben Rate-Limit-Check wie eine Einzelabfrage, ein `QProgressDialog`
zeigt Fortschritt (`bulk_progress`-Signal) und erlaubt Abbrechen nach dem
aktuellen Tab (`ApiWorker.cancel_bulk()`). Die Reihenfolge (`_load_all_items`)
stellt die ältesten bzw. noch nie geladenen Fächer nach vorne
(`_last_loaded`, `_NEVER_LOADED`-Sentinel wie bei `_pick_stash_mode_candidate`)
— bricht der Nutzer über "Abbrechen" vorzeitig ab, sind die dringendsten
Fächer schon durch, nicht die per Zufall der Truhen-Reihenfolge nach vorne
gerutschten.

Zwischen zwei Tabs wartet die Schleife einen **gleichmäßigen Takt** aus
`steady_pace_interval_s()` — dieselbe Rate wie der Stash-Refresh-Modus
(§4.8, bei 30 Anfragen/300s rund 11s je Tab), nur einmal durch alle Fächer
statt endlos. Ohne diese Bremse feuerte die Schleife die Tabs so schnell
wie möglich durch, füllte binnen ~29 Tabs das Rate-Limit-Fenster und lief
in die 300-Sekunden-Zwangspause (dieselbe Mechanik wie FALLSTRICKE #34).
Der Durchsatz ist dadurch nicht geringer, nur gleichmäßig statt "Sprint,
dann fünf Minuten Stillstand" — und der Fortschrittsbalken läuft sichtbar
weiter. Gewartet wird über `_cancel_bulk.wait(...)` statt `time.sleep`,
damit "Abbrechen" sofort greift und nicht erst den Takt aussitzen muss.
**Fortschritt wird in ZWEI Einheiten gemeldet** (`bulk_progress` überträgt
einen `BulkProgress`-Datensatz statt einzelner Signal-Parameter — bei acht
Feldern wäre am Empfänger nicht mehr zu erkennen, welche Zahl welche ist),
weil keine allein genügt:

- **Truhenplätze** beantworten "wie viele meiner Fächer sind durch". Eine
  Map-/Unique-Sektion braucht zwar einen eigenen Request, teilt sich aber
  den Platz ihres Eltern-Tabs; `FetchAllItemsJob` bekommt dafür
  `positions` (`_tab_positions()`) mit. Ohne diese Gruppierung zeigte der
  Dialog "58/561" (ladbare Einheiten) statt "58/391" (echte Fächer) —
  FALLSTRICKE #37.
- **Abrufe** sind die Einheit, in der die Arbeit tatsächlich anfällt, und
  daher das Maximum des `QProgressDialog`. An Truhenplätzen gemessen
  stünde der Balken bei einem großen Spezial-Tab sehr lange still: in
  Peters SSF-Liga bündelt ein MapStash 365 Sektionen auf einem Platz —
  67 Minuten unveränderte Anzeige, bei insgesamt 1088 Abrufen gegenüber
  519 Plätzen (FALLSTRICKE #42).

Der Balken läuft also über die Abrufe, das Label nennt beide Zahlen
("Section 128 of 1088 · tab 3 of 519"). Beide Angaben sind korrekt —
falsch war nie die Zahl, sondern sie als "stash tabs" zu beschriften.

**Restzeit** kommt aus `max(steady_pace_interval_s(), elapsed /
done_requests)`. Reines `elapsed / done` wäre am Anfang grob zu
optimistisch, weil der erste Abruf ohne Taktpause läuft — bei 1088
Abrufen hätte der Dialog "etwa 5 min" für einen real dreistündigen Lauf
angezeigt. Der Soll-Takt trägt die Schätzung ab dem ersten Tick, die
Messung übernimmt, sobald Rate-Limit-Zwangspausen die Lage tatsächlich
verschlechtert haben.

**Sekunden-Countdown und Baum-Fokus** (Peter, 2026-07-30). Zwischen zwei
Abrufen liegen ~11s, gelegentlich eine mehrminütige Zwangspause — ohne
Countdown ist beides von außen nicht von einem Absturz zu unterscheiden
(dieselbe Rückfrage wie beim Auto-Refresh: "ca. 5 Minuten gewartet ohne
dass irgendwas passiert ist"). Der Dialog zeigt deshalb eine Zeile
"Next tab in 8s" bzw. "⏸ Rate limit — resuming in 287s". Zwei Details:

- Der Worker meldet die kommende Taktpause selbst mit (`next_wait_s`) —
  es ist exakt die Pause, die seine Schleife gleich abwartet, also keine
  Schätzung der UI. Heruntergezählt wird im ohnehin laufenden
  1-Sekunden-Tick (`_update_auto_refresh_countdown` → `_update_bulk_label`),
  ein eigener `QTimer` wäre überflüssig.
- Die Rate-Limit-Zwangspause kommt NICHT aus `snapshot()`: Sie ist selbst
  auferlegt (Fenster voll, kein HTTP 429) und steckt deshalb in keinem
  Header. Einzige Quelle ist der Sekunden-Countdown des
  `RateLimitManager` über `rate_limit_changed`, den `_on_rate_limit_changed`
  jetzt mitschneidet, statt ihn nur ans Dashboard durchzureichen. Sie hat
  Vorrang vor dem 11s-Takt.

Parallel wandert die Auswahl im Stash-Baum auf das gerade abgerufene Fach
(`StashTree.highlight_stash`, klappt Eltern-Ordner auf und scrollt hin).
Bewusst über `highlight_stash` und nicht über einen simulierten Klick: das
löst kein `stash_selected` aus, die Item-Tabelle wird also nicht bei jedem
Tick umgeschaltet. Dafür trägt `BulkProgress` die `stash_id` mit — Namen
allein reichen nicht, Map-/Unique-Sektionen tragen dieselben.

Solange der Bulk-Dialog offen ist, pausiert der Refresh-Modus
(`_drive_refresh_mode`) — sonst liefen beide Taktgeber parallel und
verdoppelten die Anfragerate. Nach Abschluss zeigt die
Item-Tabelle alle geladenen Tabs zusammen (`MainWindow._show_aggregate`) —
dafür trägt jede Zeile in der neuen **Tab-Spalte** ihren Herkunfts-Tab, damit
der Bezug beim Filtern/Sortieren über den gesamten Stash nicht verloren geht.
Der Toolbar-Button "💾 CSV exportieren" schreibt die aktuell sichtbaren
(gefilterten) Zeilen — egal ob Einzeltab oder Aggregat — über
`services/csv_export.py` als Semikolon-CSV mit UTF-8-BOM (Excel/de-DE-kompatibel);
Spaltensatz und der zweite Export-Weg per Rechtsklick sind in §4.22
beschrieben. Der Speicherdialog startet im echten Windows-Downloads-Ordner
(`config.downloads_dir()`, per Registry ermittelt — respektiert eine vom User
verschobene Downloads-Location) und schlägt einen Dateinamen vor
(`MainWindow._default_export_filename(count)`): **immer** die aktuelle
Liga voran (Items sind nie liga-übergreifend gültig), danach aktiver
Item-Filtertext, sonst der Name des Tabs bzw. "Alle Tabs" im Aggregat,
danach die tatsächlich exportierte Item-Anzahl und ein Zeitstempel — z. B.
`poe-view2-Settlers-Chaos-Orb-12items-2026-08-03_1542.csv`. Anzahl und
Zeitstempel kamen dazu (Peter, 2026-08-03: "etwas aussagekräftiger"),
weil "Export selected items" und "Export visible items" (§4.22) aus
derselben Ansicht sonst denselben Namen vorschlugen — ein 5- und ein
200-Item-Export derselben Truhe waren im Downloads-Ordner nicht mehr
unterscheidbar, und ein zweiter Export überschrieb den ersten
kommentarlos, sobald man den Speichern-Dialog nur bestätigte. Der Zähler
kommt vom Aufrufer (`_export_rows(rows, ...)` kennt `len(rows)` bereits),
nicht aus einem erneuten Blick auf die Tabelle — Auswahl- und
Sichtbar-Export benutzen dieselbe Methode, aber mit unterschiedlicher
Zählbasis.

**Liga-Dropdown als einzige Quelle der Wahrheit:** Charaktere kommen von
`/character` ligenübergreifend, werden aber NICHT mehr im Baum nach Liga
gruppiert — stattdessen filtert `MainWindow._apply_character_league_filter`
lokal auf `char.league == aktuelle Liga`, gesteuert vom selben Dropdown, das
auch die Stash-Tabs bestimmt. Ein Wechsel zwischen Ligen ist bei Items/Stash
ohnehin nicht möglich; die Vereinheitlichung spart eine Baum-Ebene und macht
Charaktere/Stash konsistent liga-scoped.

**Sortierung/Gliederung des Liga-Dropdowns
(`MainWindow._rebuild_league_combo`):** Gültige (Live-)
Ligen stehen oben, abgelaufene — nur noch im Datei-Cache vorhandene, von
GGG nicht mehr gelistete — Ligen darunter, per einer nicht-anwählbaren
Überschrift-Zeile ("── Beendete Ligen (nur Cache, kein Online-Zugriff) ──",
`_ARCHIVED_HEADER`, per `QStandardItem.setEnabled(False)` deaktiviert)
abgetrennt — bewusst KEIN blanker `insertSeparator`, damit für den Nutzer
explizit sichtbar ist, WARUM diese Ligen unten stehen ("als Offline-Liga
anhängen"), nicht nur eine positionelle Trennung.
Innerhalb der gültigen Ligen sortiert `_sort_by_content` die mit
tatsächlichem Spielstand (mindestens ein Charakter ODER bereits geladene
Items in dieser Liga) nach vorn: GGG legt pro Account automatisch leere
Hardcore-/Ruthless-Varianten an, ohne Sortierung landete der
Programmstart so zufällig auf einer komplett leeren Liga, nur weil die
API sie zuerst zurückgab ("Hardcore zuerst, alle Felder leer"). Der Sort
ist stabil — die relative Reihenfolge innerhalb "hat Inhalt"/"leer" bleibt
die der API bzw. (alphabetisch) des Caches. Ein Liga-Listen-Refresh
(`_on_leagues`) behält die aktuell ausgewählte Liga bei (`findText` auf
den bisherigen Text vor dem Neuaufbau) — bewusst OHNE `findText("")` bei
leerem Vorwert. Vor der ersten Live-Antwort (`live_leagues=None`,
Offline-Start §4.12) gilt der GESAMTE Cache als "oben", ohne Abtrennung —
wir wissen zu diesem Zeitpunkt noch nicht, was inzwischen abgelaufen ist.

**Archivierte Ligen: kein Online-Zugriff mehr (Liga-Start
— die alte temporäre Liga ist beendet).** `MainWindow._live_leagues`
merkt sich die letzte `/account/leagues`-Antwort als Set;
`_current_league_is_archived()` prüft, ob die GERADE angezeigte Liga
darin fehlt (`None`, also vor der ersten Antwort, gilt NICHT als
archiviert — sonst würde ein Offline-Start jede gecachte Liga fälschlich
als tot markieren). Ist eine Liga archiviert, unterdrückt
`_archived_league_guard()` JEDEN Netzwerk-Versuch dafür und zeigt
stattdessen eine erklärende Statusmeldung — betrifft `_on_league_changed`
(kein `FetchStashListJob`), `_on_stash_selected`/`_on_stash_refresh`
(kein `FetchStashItemsJob`, auch nicht für unentdeckte Spezial-Tab-Kinder),
`_load_all_items` (zeigt nur den Cache-Aggregat, kein Bulk-Fetch),
`_refresh()` (kein Stash-Listen-Refresh, `/character` bleibt aber
liga-unabhängig sinnvoll) und `_maybe_auto_refresh` (kein Kandidat aus
einer archivierten Liga). Bewusst PRÄVENTIV statt "versuchen und Fehler
behandeln": unklar (und ohne Netzwerkzugriff in dieser Umgebung nicht
verifizierbar), ob GGG für eine tote Liga einen HTTP-Fehler liefert oder
still eine LEERE Erfolgsantwort — Letzteres würde beim bisherigen
Cache-Ersetzungs-Verhalten (`_on_stash_list` überschreibt `_stash_trees`
mit der Antwort) den kompletten gecachten Stand der toten Liga
unwiederbringlich löschen. Ein präventiver Verzicht auf den Versuch
vermeidet beide möglichen Ausfallarten gleichermaßen. `StashTree` zeigt
für die aktuell archivierte Liga dasselbe 📴 wie beim globalen
Offline-Modus (`_update_tree_offline_display` kombiniert beide
Bedingungen mit ODER) — der Refresh-Button bleibt klickbar, aber
`_on_stash_refresh` fängt den Klick vorher ab.

**Rarity-Farben** (frameType → Textfarbe im Detail/Namen, `theme.RARITY_COLORS`):
0 normal (weiß), 1 magic (blau), 2 rare (gelb), 3 unique (orange), 4 gem
(grün-türkis), 5 currency (gold), 6 divination card (blau-cyan), 9 relic
(grün). Gem und Divination Card haben einen deutlichen Hue-Abstand: Gem
zieht Richtung Grün, Divination Card Richtung Blau. Die ursprünglichen
Töne #3fb8ae und #0ebac5 waren nebeneinander kaum zu unterscheiden.

---

## 6. Fehlerbehandlung & Robustheit

- **HTTP 401:** Token abgelaufen → Signal an UI → Login-Dialog anbieten.
- **HTTP 429:** Sollte durch den Rate-Limiter nie auftreten. Falls doch:
  `Retry-After`-Header respektieren, State als "gesperrt" markieren,
  Dashboard rot, einmaliger Retry. Vorfall loggen (Hinweis auf Parser-Lücke).
- **Netzwerkfehler:** Job schlägt fehl → `error`-Signal → nicht-modale
  Statusmeldung; kein automatischer Endlos-Retry.
- **Logging:** `logging`-Modul, Datei in `%LOCALAPPDATA%/PoE-VIEW2/logs/`.
  Alle Requests werden mit ihren Policy-Headern protokolliert. Diese
  Logdatei ist die wichtigste Grundlage für Rate-Limit-Analysen und hat
  bereits mehrfach Fehlerursachen aufgedeckt (FALLSTRICKE #28, #30).

## 7. Security & Open Source

- Client-ID und Kontaktadresse haben funktionierende Standardwerte in
  `config.py`; `.env` (Vorlage: `.env.example`) überschreibt sie nur bei
  Bedarf und steht in `.gitignore`. Als *public client* mit PKCE gibt es
  **kein** Client-Secret — es gibt also nichts Geheimes zu verteilen.
- Access-Token nur im Windows Credential Manager, nie auf Platte/im Repo.
- Disclaimer im Hilfe-Fenster (Thema "About") und in der README:
  *"This product isn't affiliated with or endorsed by Grinding Gear Games in any way."*
- Lizenz: MIT (siehe `LICENSE`).

### 7.1 Kontaktadresse im User-Agent

GGG schreibt das Format `OAuth {clientId}/{version} (contact: {contact})`
vor ([Doku](https://www.pathofexile.com/developer/docs)). Der Kontakt
identifiziert laut Doku und GGGs eigenem Beispiel die **Anwendung bzw.
deren Betreiber**, nicht den einzelnen Endnutzer — deshalb steht in
`config.DEFAULT_CONTACT_EMAIL` eine feste, bewusst öffentliche
Projekt-Adresse, und Nutzer einer fertigen `.exe` müssen nichts
konfigurieren. Das ist ein eigens angelegter Alias, **keine private
Adresse** (die Regel aus FALLSTRICKE #3 gilt unverändert weiter).

Wer PoE-VIEW2 forkt und selbst verteilt, sollte `POE_CONTACT_EMAIL` per
`.env` auf die eigene Adresse setzen — sonst landen GGG-Rückfragen zur
fremden Distribution beim ursprünglichen Autor.

### 7.2 Abhängigkeiten: festgeschrieben und täglich geprüft (2026-12-21)

Peter: "Wir sollten uns auch generell über Sicherheit unseres Tools
Gedanken machen und mindestens einmal täglich überprüfen, ob unsere
Toolchain und unsere verwendeten Bibliotheken noch auf dem aktuellen Stand
sind." Die erste Prüfung (`pip-audit` gegen die `.venv`) fand sechs
bekannte Lücken in drei Paketen. Die ernste: **certifi 2026.6.17**
vertraute der Wurzel `emSign ECC Root CA - G3`, unter der acht
Zwischenzertifikate mit kompromittierten Schlüsseln hingen — wer sich in
die Leitung hängt, hätte sich als `api.pathofexile.com` ausgeben und das
Login-Token abgreifen können. Das steckte in jeder bis dahin
veröffentlichten .exe. Dazu anyio (TLS bei Domains mit Umlauten,
Unterprozesse; hier ohne Wirkung) und setuptools (nur beim Bauen).

**Warum GitHub nichts gemeldet hatte:** Die Requirements nannten nur
Mindestversionen (`httpx>=0.27`); welche Version tatsächlich in der .exe
steckt, war nirgends festgehalten.

Seither:
- **`requirements-lock.txt`** hält jede Version fest, die in die .exe
  geht (`pip freeze` einer frischen venv). Gebaut wird nur daraus
  (RELEASING.md).
- **`requirements.txt`** verlangt `PySide6-Essentials` statt `PySide6`:
  Das Programm braucht nur QtCore/Gui/Widgets/Test, das Gesamtpaket bringt
  seit 6.12 PDF und einen ganzen Chromium mit (655 statt 214 MB). Dazu
  Mindestversionen für certifi und anyio, damit auch eine Installation
  ohne Sperrdatei nicht auf eine verwundbare Version fällt.
- **`tools/check_deps.py`** vor jedem Bauen: Umgebung = Sperrdatei?
  Bekannte Lücke laut OSV (osv.dev, vereint PYSEC und GHSA)? Gesendet
  werden nur Paketnamen und Versionen. Rückgabe 0/1/2.
- **GitHub, täglich** (`.github/workflows/dependency-audit.yml`): pip-audit
  gegen die Sperrdatei, nur Leserechte, Bausteine an ihre Commit-Kennung
  gebunden. Ein Fehlschlag kommt als Mail.
- **Dependabot** (`.github/dependabot.yml`): täglich ein gebündelter
  Vorschlag für die Python-Pakete, wöchentlich für die Bausteine; dazu die
  Sicherheits-Updates bei neuen Lücken.

**Python selbst** gehört zur Werkzeugkette und steckt in der .exe: Die
`.venv` lief auf 3.14.5, aktuell war 3.14.11. Patch-Versionen enthalten
Sicherheitskorrekturen; RELEASING.md fragt danach.

---

## 8. Entwicklungsstand

Die ursprünglich geplanten Meilensteine (Grundgerüst, Authentifizierung,
Rate-Limiter, Datenschicht, UI, Politur) sind abgeschlossen. Seither sind
zahlreiche Funktionen hinzugekommen, die nicht Teil der ersten Planung
waren: Offline-Modus, Charakter-Ausrüstung, Typ- und Spalten-Filter,
liga-weite Suche, Auto-Refresh und die Behandlung archivierter Ligen;
später das Leveling-Feld (XP/h, Gem-Fortschritt, Tode), die
Mod-Sammlung mit echten Tier-Leitern, die Zonen-Tabelle aus der
`Client.txt`, das Passiv-Baum-Fenster mit Leveling-Plan, Prioritäten
je Ausrüstungsplatz und die Labyrinth-Bestenliste.

Der aktuelle Stand lässt sich über den [CHANGELOG](../CHANGELOG.md) und
die Git-Historie nachvollziehen; die technischen Hintergründe einzelner
Entscheidungen stehen in
[FALLSTRICKE_UND_WORKAROUNDS.md](../FALLSTRICKE_UND_WORKAROUNDS.md).

Eine Reihenfolge-Empfehlung aus der Anfangszeit gilt weiterhin: Der
Rate-Limiter muss stehen, bevor die ersten umfangreichen API-Abfragen
laufen.
