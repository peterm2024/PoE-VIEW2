"""Hilfe-Fenster: erklärt die Oberfläche an einer Stelle (Peter,
2026-08-03: "Punkt 5 wäre eine kleine Hilfe-Funktion", nach dem
Spielertest, der mehrere selbsterklärungsbedürftige Stellen zutage
gefördert hatte — unbeschriftete Farbfilter, `#2 (0, 0)` in der
Positionsspalte, die Pfeile im Verlauf, die leere Wertspalte in
SSF-Ligen).

**Texte auf Englisch**, wie die gesamte Oberfläche und die README —
Kommentare und Projektdoku bleiben deutsch (bewusste Trennung, siehe
README/ARCHITEKTUR). Ein Hilfetext auf Deutsch in einer englischen
Oberfläche wäre für die Zielgruppe wertlos.

Aufbau bewusst schlicht: Themenliste links, Text rechts, keine
Navigation, keine Suche. Der Inhalt steht als HTML in ``TOPICS`` und ist
damit an einer Stelle pflegbar. Farben kommen aus ``theme.TYPE_FILTER_COLORS``
statt aus fest eingetippten Werten — sonst liefe die Legende der
Typ-Filter beim nächsten Farbwechsel aus dem Ruder.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout,
                               QListWidget, QSplitter, QTextBrowser,
                               QVBoxLayout, QWidget)

from poe_view import __version__, config
from poe_view.ui.theme import (LED_OFFLINE, LED_ONLINE, LED_UNKNOWN,
                               MAP_TYPE, OTHER_TYPE, ROW_CHANGED_COLOR,
                               ROW_GEM_LEVELED_COLOR, TYPE_FILTER_COLORS)


def _icon_src() -> str:
    """Das Anwendungssymbol als ``file:``-Adresse fürs ``<img>`` im
    About-Text. Qts Rich Text braucht eine echte URL, kein Windows-Pfad
    (Backslashes und ein ``C:`` am Anfang landen sonst als relativer
    Pfad im Nichts). Fehlt die Datei — in der gepackten .exe wäre das
    ein vergessener ``datas``-Eintrag —, bleibt die Adresse leer und Qt
    zeigt gar nichts an statt eines kaputten Bildrahmens."""
    if not config.APP_ICON_PNG.exists():
        return ""
    return QUrl.fromLocalFile(str(config.APP_ICON_PNG)).toString()


def _swatch(colour: str, label: str, glyph: str = "&#9632;") -> str:
    """Farbfleck + Name — bildet die Typ-Filter-Kästchen der Toolbar nach,
    damit die Zuordnung Farbe → Bedeutung ohne Raten möglich ist.

    ``glyph`` gibt die Form vor: voreingestellt das Quadrat der
    Filter-Kästchen, für die runde Verbindungs-LED (§4.41) der Punkt. Eine
    Legende, die anders aussieht als das Erklärte, kostet den Leser einen
    zweiten Blick."""
    return (f'<tr><td><span style="color:{colour};">{glyph}</span></td>'
            f'<td>&nbsp;{label}</td></tr>')


_TYPE_LEGEND = "<table>" + "".join(
    _swatch(TYPE_FILTER_COLORS[key], name) for key, name in (
        (0, "Normal"), (1, "Magic"), (2, "Rare"), (3, "Unique"), (4, "Gem"),
        (5, "Currency"), (6, "Divination Card"),
        (MAP_TYPE, "Map — of any rarity; maps do not show under Normal, Magic, Rare or Unique"),
        (OTHER_TYPE, "Other — quest items, relics, anything without its own category"),
    )) + "</table>"


# Legende der Charakter-Refresh-Hervorhebung (§4.20/§4.33). Dieselben
# Konstanten wie die Tabelle selbst — eine Farbe, die hier fest
# hingeschrieben wäre, liefe beim nächsten Theme-Wechsel auseinander.
_REFRESH_LEGEND = "<table>" + "".join((
    _swatch(ROW_CHANGED_COLOR, "New or changed since the last refresh"),
    _swatch(ROW_GEM_LEVELED_COLOR, "A socketed gem gained a level"),
)) + "</table>"


# Die Verbindungs-LED der Statuszeile (§4.41). Drei Zustände, und der
# graue ist der erklärungsbedürftigste: Er heißt NICHT "kaputt".
_LED_GLYPH = "&#9679;"

_CONNECTION_LEGEND = "<table>" + "".join((
    _swatch(LED_ONLINE, "Connected — what you see came from GGG just now",
            _LED_GLYPH),
    _swatch(LED_OFFLINE, "GGG unreachable: maintenance, or no network. "
                         "The tool keeps working from its cache", _LED_GLYPH),
    _swatch(LED_UNKNOWN, "Nothing asked yet — not logged in, or no request "
                         "has run so far", _LED_GLYPH),
)) + "</table>"


TOPICS: tuple[tuple[str, str], ...] = (
    ("Getting started", f"""
<h3>Getting started</h3>
<p>Click <b>Log in</b> in the toolbar. Your browser opens the official
Path of Exile sign-in page. PoE-VIEW2 never sees your password: it
receives only an access token, which is kept in the Windows Credential
Manager.</p>
<p>Two things on that page look more alarming than they are. It asks you
to authorize <b>PoE-VIEW</b>, without the "2" — that is this tool: the
first PoE-VIEW was a LabVIEW program, this one is the rewrite in Python,
and the registration with GGG came along from the older one. And a red
box tells you GGG cannot verify that the request came from PoE-VIEW:
every application without a client secret gets it, because a desktop
program has nowhere to keep a secret, and it says nothing about your
login going wrong. The permissions the page lists are all read-only; the
API offers this tool no way to change anything on your account.</p>
<p>While the program starts, a small window shows what it is loading.
Pick a league in the second toolbar row, then click a stash tab or a
character on the left. The league you picked last comes back the next
time you start. Tabs are fetched when you first open them, not
all at once — that keeps the tool inside the API rate limit.</p>
<p>Once data has been loaded it stays available offline. If the API is
unreachable, or during GGG maintenance, you keep browsing the last known
state; the stash tree marks this with 📴, and a red bar above the item
list says since when GGG has not answered and how old the list is. When
GGG answers again, the bar stays until the next update has arrived —
the first one after an outage can still carry an older state. The
experience graph marks the same stretches with an orange stripe below its
time axis; hover over it for the times.</p>
<p>The dot at the right-hand end of the status bar says which of those
you are looking at:</p>
{_CONNECTION_LEGEND}
<p>GGG announce their maintenance windows in advance, and they are
usually short — a quarter of an hour is typical. The dot goes back to
green by itself, without a restart, as soon as a request succeeds
again.</p>
"""),
    ("The item table", """
<h3>The item table</h3>
<p><b>Position</b> looks like <code>#2 (0, 0)</code>. The
<code>#2</code> is the tab's number in your stash, the pair in brackets
is the item's grid coordinate inside that tab. The tab number matters
when several tabs share the same name.</p>
<p><b>iLvl</b> is the item level (relevant for crafting),
<b>Req.Lvl</b> the character level required to equip it. <b>Stack</b> is
filled only for stackable items.</p>
<p><b>Mods</b> holds every mod the item has, in the order the game
writes them: enchant, implicit, then explicit and the rest, with
<code>|</code> between the groups. Hover over the cell to read all of
them on separate lines — the column shows as much as fits.</p>
<p><b>Columns</b> can be shown, hidden and reordered — either in
Settings, or quickly via right-click on a column header.</p>
<p><b>Extras → 🗺 Zones</b> in the toolbar opens every zone you have
entered, with its <b>monster level</b>. Path of Exile writes that level
into its <code>Client.txt</code> on every zone entry, so the table knows
the level of the map you actually rolled, not just of the area. Sorted
by group it reads story, maps, special areas, then the places without
monsters; the search box and the group box narrow it down, and
<b>Export CSV</b> saves whatever is on screen.</p>
<p>The <b>league box</b> matters more than it looks: the atlas is rebuilt
every season, so the same map sits at a different level in each one —
across the last switch, 44 of 233 areas changed — and the leagues of one
season differ in content, with Vaal side areas absent from Ruthless
entirely. The table therefore opens on the league you played last. Pick
<i>All leagues</i> to see the whole range instead, with the tooltip
naming which league contributed which level. Which league a zone visit
belonged to is worked out from the character named in level-up and death
lines; times before the running season are marked <i>(earlier)</i>,
because characters move to the permanent league once a season ends.</p>
<p>Hover anywhere on a row for the details behind its numbers: every
level seen, the experience your character still gets there, the XP and
kill rates with how long they were measured, and the total time. Hover
over a column header to read what the column means.</p>
<p><b>Tier</b>, <b>Deaths</b> and <b>Avg. time</b> come from the same
log. <b>Monsters</b> counts the monsters killed per visit from the answers
to <code>/kills</code>: two readings with exactly one map in between give
a pace, and the pace times the average visit gives the number. Readings
with two maps in between cannot be split and are left out.
<b>XP/h</b> is what your character would get there now: the pace measured
before the level penalty, times today's penalty. It needs a stretch of
play in one zone (a detour of under 30 seconds is fine) and appears once
at least half of your time there is measured; until then the tooltip
says how much is. The <b>Monster Level</b>
cell is shaded green where you still get all the experience, yellow from
50 %, red below, and <b>XP %</b> next to it gives the exact share at your
current level — for a collapsed zone, that of its best level. A stay longer than an hour counts as a visit but not towards the
average — the game writes nothing when you quit, so the last zone of an
evening would otherwise run until the next start.
The zone display next to it names the level of the zone you are in, and
once the experience penalty bites, the share you still get there.</p>
<p><b>Atlas</b> shows which maps of this season's atlas you still need:
<code>done</code> for every map that gave you an atlas point (the game
notes that in <code>Client.txt</code>), <code>open</code> for the rest.
Atlas maps you have never entered in the chosen league appear as grey
rows with their tier (left empty in Ruthless, whose tiers differ), and
the counter at the top reads e.g. <i>atlas 64/100</i> — the
same number the atlas shows in game. Type <code>open</code> into the
column's filter to list only the missing maps. Each league has its own
atlas; the column appears once a league has its first atlas point.</p>
<p><b>Column filters</b> sit in the row of fields right below the column
names. They accept comparisons, so <code>&gt;=20</code> on Quality or
<code>&lt;45</code> on iLvl work as expected. A filtered column is also
marked with 🔍. While you type, the field completes what you have
started from the values actually present in that column — press Return
or Tab to take the suggestion. The filters are kept when you close the
program; while any is active, a bar above the list says so and shows
how many items are visible — <b>Clear filters</b> there removes them all.
Characters and the stash keep <b>separate filters</b>, type filters
included: filter a character down to <code>MainInventory</code> without
currency, look into a stash tab, and both are back when you return.
The ✕ in a field clears just that one, and right-clicking a column name
also offers to clear them all. The zone table works the same way.</p>
<p><b>📌 Pin</b> is the quick way to the same thing: right-click an item
and pick it to filter that column down to exactly the value you clicked
on. Right-clicking <code>MainInventory</code> in the Tab column leaves
only items from there. The pinned value then shows in that column's
field.</p>
<p><b>Finding an item in the game:</b> hover anywhere on its row to see
where it lies — the stash tab with a small picture of its grid and the
item marked, or its place on the character. Only Mods and Prio show
their own details instead, if there are any. Then
right-click and pick <b>🔍 Copy search text for the game (Ctrl+F)</b>:
open that tab in the game, press Ctrl+F and paste, and the item lights
up. Currency, map and other special tabs have fixed slots rather than a
free grid, so there the search does the work alone.</p>
<p><b>Looking an item up:</b> right-click and pick <b>Open in …</b> for
the reference sites you added under Settings → External Tools (the list
starts empty). A template can use <code>{name}</code>,
<code>{unique}</code>, <code>{base}</code>, <code>{class}</code>,
<code>{group}</code> and <code>{league}</code>, each with a style such as
<code>{base:-}</code>; the settings list them all. An entry whose
placeholder has no value for an item, such as <code>{unique}</code> on a
rare, is left out of that item's menu. Tick <i>Open these links in a compact Microsoft Edge
window</i> there to get a window without address bar or tabs next to PoE-VIEW2 instead of a
new browser tab: one window that each new link replaces, and that keeps
the place and size you give it, or stays maximized on its screen. It closes together with PoE-VIEW2 and
runs in its own Edge profile without your Microsoft account or sync.
<i>Set up add-ons…</i> opens that profile in Microsoft's add-on store,
for example to add an ad blocker. If you switch on <i>Developer mode</i> on that
profile's <code>edge://extensions</code> page once, the window's right-click menu also offers
<i>Open link in this window</i>, <i>View picture</i>, and <i>Back</i> on selected text and
on a picture you are viewing.</p>
<p><b>Quick links:</b> after you have opened a site this way once, its
icon appears at the right end of the toolbar, next to the clock, and opens the site's
front page. Switching its entry off removes the button. An entry
without <code>{slug}</code> is a favourite: its button is there at once,
opens exactly the address you entered, and it does not appear in the
right-click menu.</p>
"""),
    ("Type filters", """
<h3>Type filters</h3>
<p>The coloured boxes next to the league selector filter by item
rarity or category:</p>
""" + _TYPE_LEGEND + """
<p>Three gestures: a plain <b>click</b> shows only that type,
<b>Ctrl+click</b> adds or removes one type, and <b>Ctrl+Shift+click</b>
or a <b>double-click</b> brings all types back. Characters and the stash
each keep their own selection, also across restarts.</p>
"""),
    ("Searching", """
<h3>Searching</h3>
<p>The search field searches <b>all loaded tabs and characters of
the league at once</b>, no matter which tab is open. The Tab column then
shows where each hit came from. Clear the field to return to the tab or
character you had selected.</p>
<p>Tick <b>Selection only</b> to search just what is selected on the left:
a tab, a folder, several tabs or a character. The search text then stays
when you select something else, so you can go through your tabs with it.
With nothing selected, the whole league is searched.</p>
<p>Type <code>*</code> to list the entire league — useful before an
export.</p>
<p><b>Several keywords, separated by spaces, must all match</b> — the
same rule as the game's own stash search. <code>life resistance</code>
finds items carrying both, even though the two words never stand next to
each other in the text. Each further word narrows the result down.</p>
<p>To search for a phrase that contains a space, put it in
<b>quotation marks</b>: <code>"maximum life"</code> no longer matches an
item that merely has maximum mana and some life regeneration.</p>
<p><b>Regular expressions</b> are on by default (the <code>.*</code>
toggle), matching how Path of Exile's own stash search behaves. Socket
patterns copied from sites like poe.re therefore work unchanged, for
example <code>r-r-g|r-g-r|g-r-r</code>. Each keyword is its own pattern,
so a regex that contains a space belongs in quotation marks. Turn the
toggle off for plain text search.</p>
<p>Searched is everything the item says about itself: name, base, rarity,
sockets, all its mods and properties, the tab it sits in, the names of
the <b>gems socketed into it</b> — and its state, as the game words it:
<code>corrupted</code>, <code>"double corrupted"</code>,
<code>unidentified</code>, <code>mirrored</code>,
<code>fractured</code>, <code>"shaper item"</code> — and
<code>legacy</code> for uniques that are an older version than what drops
today. Such an item names its version in the item panel ("legacy, before
3.25.0"), and each old line says what it is today ("legacy, now (60-80)")
or that it no longer exists. Whether the old version is worth keeping is
your call: no price site tells versions apart. The versions come from
Path of Building's unique item data, downloaded once a week.</p>
<p>Two shorthands from the game work as well: <code>ilvl:84</code> finds
item level exactly 84, <code>tier:16</code> map tier exactly 16. Both
combine with everything else (<code>ilvl:84 ring</code>). For ranges use
a column filter instead — type <code>&gt;=84</code> into the field below
the column name.</p>
<p><b>Ctrl+F</b> jumps to the search field and selects what is in it, so
you can start typing over it straight away.</p>
<p>In very large leagues the search waits until you pause typing before
it filters, instead of rebuilding the table on every keystroke.</p>
"""),
    ("Keeping data fresh", f"""
<h3>Keeping data fresh</h3>
<p>The <b>Mode</b> dropdown decides what happens in the background. All
modes share the same rate-limit budget and leave room for your clicks:</p>
<ul>
<li><b>Auto</b> — keeps the open tab or character current and gradually
fills in the rest of the stash. The default.</li>
<li><b>Single</b> — refreshes only what you have selected, on a steady
clock.</li>
<li><b>Stash</b> — cycles through the whole league continuously,
non-empty tabs first.</li>
<li><b>Pause</b> — no background requests at all. Clicks and
"Load All Tabs" still work and get the full budget.</li>
</ul>
<p>The character or tab marked in <b>blue</b> is the one whose items you
see on the right. Auto and Single keep that one up to date, and the
status bar names it.</p>
<p>Above the tree, <b>Hide empty</b> takes tabs that are known to hold
no items out of the list. Tabs that were never loaded stay — an empty
count column means unknown, not empty. This only changes the view: every
tab keeps being refreshed in the background, so one reappears the moment
you put something in it.</p>
<p>GGG's API publishes new character data almost only after a zone
change, a second or two later. PoE-VIEW2 can watch the game's own
<code>Client.txt</code> for that moment — and for vendor trades and
identifying, which occasionally publish too — and refresh right then,
instead of on a fixed clock. Off by default,
switch it on under <i>Settings &gt; Zone Refresh</i>. The toolbar then
shows the zone last detected. A burst of events in quick succession is
capped at four refreshes, so it never eats into the request budget your
own clicks need.</p>
<p><b>Tip:</b> back in town with a full inventory, select your character,
identify the loot, then enter a new instance of the town (Ctrl-click the
waypoint and pick a new instance). That zone change publishes the
identified items, and PoE-VIEW2 shows them right away.</p>
<p>On the same tab you can switch on a <b>/kills reminder</b>: entering a
new combat zone plays a short gong and shows a small window asking you to
type <code>/kills</code> in chat. It closes once the game has answered,
after 30 seconds (the window says so), or when you click <b>Skip</b> —
for a quick visit, or a map you walked into by mistake; the click
leaves the game its focus. The answers, with the difference to the previous one, go to
<code>kills-log.csv</code> in the log folder. Started while already in
a map, you get the same gong with a yellow frame that disappears after
three seconds.</p>
<p><b>GO &gt;&gt; button</b>, for one session at a time: tick it in the gong
window or on this tab, and from the next combat zone on a green
<b>GO &gt;&gt;</b> button appears under the mouse with the gong. One click
sends <code>/kills</code> to the game — exactly one chat command per click,
as GGG's rules allow. In act zones it only appears until your character
has finished the campaign — PoE-VIEW2 notes that when the character it
follows (pinned or shown) enters Karui Shores, the epilogue town —
except in the Blood Aqueduct; in maps and all other areas always. A small jitter while clicking is fine; moving the
mouse away removes it. It is not remembered: next session, tick it
again.</p>
<p><b>Labyrinth and Delve speedruns:</b> in the Aspirants' Plaza and at
the base of the Azurite Mine the reminder comes once, with a
<b>Speedrun</b> tick. While it is ticked, the chambers and nodes stay
quiet, also between runs; the first zone outside rings again. Type
<code>/kills</code> at both reminders: the Zones window splits the kills
in between over your Labyrinth runs (row <i>Labyrinth runs</i>, one
line per Labyrinth difficulty) or
over the Delve nodes (on each depth's row). A death in the Labyrinth
counts as a run of its own. Untick it to be reminded in every chamber
or node; the choice holds until you close PoE-VIEW2. Farming the
<b>Blood Aqueduct</b> works the same way: the reminder with the tick comes
in the first instance, then stays quiet until you enter another combat
zone, and the kills are split over your runs.</p>
<p><b>Labyrinth best times:</b> when Izaro falls, a window at the top
left shows your time, your last 10 runs (fastest first) and your three
fastest ever for that difficulty, with
the time of day in large print. A run counts from leaving the
Aspirants' Plaza to Izaro's death; the treasure room afterwards does not.
Runs you did not finish are left out. The list is read from the game
log, so it includes every run you played before installing PoE-VIEW2,
and it is kept even if the log is cleared. <b>Extras → 🏆 Lab</b> in
the toolbar opens it at any time. An optional stopwatch on the left
edge of the screen shows the running time of the current run; both are
switched on and off on the same tab of the Settings.</p>
<p><b>Delve:</b> <b>Extras → ⛏ Delve</b> in the toolbar opens your trips
into the Azurite Mine in the league you are playing, newest first (every
league has its own mine; earlier leagues stay selectable under
<i>League</i>): one line per node with its depth, monster level,
time, kills, the Azurite it brought, XP and Sulphite, the node you are in
marked "running". A symbol in front of a node says what its name gives
away: ♛ city boss, ⚔ boss, ◆ Azurite node, ✦ fossil node; hover over it for
the boss. Tick <b>All events</b> for the raw data: every area the game
loaded with its monster level and time, deaths, vendor stops,
<code>/kills</code> and XP. Earlier trips come from the game log; XP is recorded
while PoE-VIEW2 is running. An area is a loading screen, not a node:
neighbouring nodes do not load again. The game tells no program how much
<b>Sulphite</b> you have or how <b>deep</b> you are; the ring reads both,
or type them in under <b>Add reading…</b>, once at the start of a trip and
again later. Two readings in the
same trip give the Sulphite spent and the XP it brought; if the amount
went up in between, that pair is ignored. If you type <code>/kills</code>
at the same moments, the XP is shared out by kills instead of by time, so
standing around gets nothing. Right-click a reading to remove it. The graph
can show the depth of each node together with the range that paid best at
your level back then (XP per monster after the level penalty, against its life; it
does not know your build), XP per hour by depth, XP per hour, XP per Sulphite, kills and minutes between two
readings, areas per hour, minutes per area and depth per hour; hover over a
bar for the details. Right-click the graph or the mini map to save it as a
picture. To start a league's mini map over, close PoE-VIEW2 and delete
<i>delve-map-&lt;account&gt;-&lt;league&gt;.json</i> in the data folder.</p>
<p><b>The ring</b> (experimental) reads the game's screen once per click,
as GGG's rules allow, with the text recognition built into Windows. The
picture never leaves your computer. So far it has been tried at 2560×1440
with the English game client only; other sizes and languages may read
less. Keep the Delve window open
and open the Subterranean Chart. Move the mouse onto the next node and
<b>wait until the game shows its tooltip</b>; without it the node's depth
and cost are missing. Only then hold the <b>ring key</b> — <code>^</code>,
the key left of 1, unless you chose another under <i>Ring key</i> — and a
ring appears around the mouse. The key takes one picture and reads your
Sulphite, Azurite, flares and dynamite, the node and the paths for the
mini map; right of the ring a tick or a cross shows whether your flares
and dynamite are enough for this node. <b>Double-click the node</b>: the
first click records it (the game does not get it), the second starts
the delve; letting go without a click records nothing. Then let go of the key. A red ring
means your flares or dynamite are short for this trip and the second
click is held back: click once more to go anyway, or restock first
(never on <i>Visit: Mine Encampment</i>). How much may be missing depends
on how long the trip is — the node's cost against the base cost of its
depth: short trips allow two flares and one dynamite to be missing,
medium ones a flare and a dynamite, long ones nothing. <b>Going back to the camp works the same way</b>:
point at <i>Visit: Mine Encampment</i>, hold the ring key and
double-click. That click ends or pauses the delve; without it the last
node has no end. The <b>?</b> next to the key explains it step by step.</p>
<p><b>Extras → 🧭 Atlas</b> draws your atlas: every map at its place with
its tier and the lines between them — green with an atlas point, yellow
entered without one, hollow still open — and the count on top. Unique maps,
guardians, bosses and league areas are diamonds, filled once entered this
season. Hover a map for visits, deaths, average time and XP per hour; the
mouse wheel zooms, dragging moves, a double-click shows the whole atlas,
right-click saves the whole atlas as a large picture. Pick an earlier league under
<i>League</i>: every atlas point is kept with the league it came in, also
after the game truncates its log.</p>
<p><b>Extras → ⚓ Kingsmarch</b> lists the uniques of the league you are
playing in with the Thaumaturgic Dust they give when Rog disenchants
them, next to their price; the cheapest dust is on top. Other leagues can
be chosen above the table. Only loaded stash
tabs and character inventories count, and nothing a character wears. Every
column sorts and filters. Select rows to see their dust, price and slots
added up — Rog's window holds 120. <i>(legacy)</i> marks old versions: they
can be worth more than the price shown. Right-click copies the search text
for the game's stash search.</p>
<p>Its <b>Recruits</b> tab helps you hire: open Raulf's Recruitment window in
Kingsmarch and press the key (<b>^</b> unless you choose another one).
PoE-VIEW2 takes one picture and writes next to each worker, on offer or
already yours, what they are best
used for and what a <i>work-hour</i> costs with them — the work a rank I
worker does in one hour. Choose a minimum rank per job above the table. From
the sixth worker with the same job on it also says how many were more
expensive; as long as you have nobody for that job yourself, the cheapest
quarter gets a green frame. Your own list shows seven at a time: scroll and press the key again.
The key also works in the <b>Workers</b> window of a station on the Kingsmarch
map: green marks who belongs there, the others show what they are better at.
Every note repeats the wage as PoE-VIEW2 read it. For miners, smelters and
farmers it adds what they make per hour and what 1,000 bars, ore or crops
cost in wages (<i>gold/1k</i>). A higher rank only gets the same work done
sooner, and idle workers cost nothing. So your own are put in order: <i>use
first</i> is whoever does the same work for the least gold, and from the
difference set under <i>Leave idle if another is</i> on, the note says
<i>leave idle</i>. In Raulf's window there is less room: <i>best −8%</i> means
your cheapest costs 8% less. A new worker is measured against your cheapest: <i>saves 38/h, cost
back after 14 h</i> counts hours of work, and up to 24 the frame is green. For
Shipping and Mapping only workers of at least the same rank are compared,
because the rank lowers the risk.
All your own workers read this way are listed in the tab <b>Your workers</b>.
To fill it, untick <i>Show Idle Only</i> in Raulf's window and press the key
once per page. PoE-VIEW2 compares the number the game shows above the list:
as soon as that many have been read within 15 minutes, the others count as gone.
The notes disappear with your
next click. In Kingsmarch the key belongs to this window, everywhere else to
the Delve ring.</p>
<p><b>Extras → 📜 Client log</b> shows Path of Exile's <code>Client.txt</code>
as one table, newest line first: zone changes, deaths, level-ups,
<code>/kills</code>, atlas points, trades, whispers, NPC lines and system
messages. The tick boxes above it show or hide each type; technical lines
start hidden. The search does not filter — it jumps to the newest matching
line, <b>Enter</b> to the next older one, <b>Shift+Enter</b> back. New
lines come in at the top while you play, and what you are reading stays
where it is. Like every optional extra, it can be switched off under
<b>Settings → Extras</b>.</p>
<p><b>More extras</b> are separate downloads, files ending in <code>.pvx</code>.
Put one into the folder that <b>Settings → Extras → Open extras folder</b>
opens and restart PoE-VIEW2. It asks once before it loads the file, and again
when the file has changed; an extra is a program, so only say yes if you know
where it comes from. If one does not fit this version, the menu shows it as
<i>not loaded</i> and says why. To remove one, delete its file while PoE-VIEW2
is closed.</p>
<p><b>Chamber times:</b> moving on to the next chamber shows, for six
seconds at the top left, how long the last one took against your best
in that very chamber (<i>best 0:27 · +0:02</i>, gold for a new best),
and its place among all your times there. Chambers that share a name
but not a layout are kept apart, and the variant the game does not show
is added to the name, e.g. <i>Sepulchre Halls (bottleneck 2)</i>. A
wrong door you step through and straight back out of is not counted; the
chamber you returned to keeps all of its time.</p>
<p>After a character refresh the table marks what moved:</p>
{_REFRESH_LEGEND}
<p>An item that left the inventory stays visible for one more cycle,
greyed out and <s>struck through</s>, then disappears.</p>
<p>Equipment lights up more often than you might expect, because a
socketed gem gaining a level counts as a change to the item holding it —
that is what the green is for. Gem <i>experience</i>, which ticks up
constantly while you play, is ignored, as are flask charges.</p>
<p>The status bar tells you how that is going. <b>Updated 14:23:05</b> is
when the table was last rebuilt; if <b>unchanged for 12m</b> appears next
to it, data kept arriving but stayed identical — almost always the
API holding back a new stash state rather than a fault. Change zone in
the game and it will catch up.</p>
"""),
    ("Load All Tabs", """
<h3>Load All Tabs</h3>
<p>Fetches every stash tab of the current league, one after another.
With a large stash this takes a while: the rate limit allows only a
handful of requests per minute, and the tool deliberately stays below
it.</p>
<p>The progress window shows two different counts, and they rarely
match:</p>
<ul>
<li><b>tab x of y</b> — your stash tabs, the ones you see in the game.</li>
<li><b>x of y requests</b> — the actual calls to the API. This is what
the progress bar tracks and what the remaining time is based on.</li>
</ul>
<p>The reason they differ: a map or unique stash is a single tab in your
stash, but holds up to several hundred sections, and each one needs its
own request. The window breaks the total down for you, so the numbers
add up in front of you rather than looking like a contradiction. It also
means the tab counter can sit still for a long while — that is the tool
working through one big tab, not a hang.</p>
<p>Remove-only tabs are fetched too. They can only shrink, never grow,
but this button is the one you press when you want everything.</p>
<p>You can close the window at any time; loading stops, and everything
fetched so far is kept.</p>
"""),
    ("Item values", """
<h3>Item values</h3>
<p>The <b>Value</b> column shows prices from
<a href="https://poe.ninja">poe.ninja</a>, in chaos or divine depending
on the amount. The status bar adds up everything currently visible, so
filtering or searching narrows the total accordingly. For a stack, the
column shows the whole stack; hover over the row or click the item to see
the price of a single one.</p>
<p>The table starts sorted by value, cheapest first — items without a
known price group with the cheap ones, since both are usually not worth
keeping.</p>
<p><b>Why the Value column stays empty in SSF leagues:</b> poe.ninja
derives prices from trading activity, and Solo Self-Found leagues have
none, so they are not tracked at all. The status bar says <b>No prices
for this league</b> when that is the case. It is a limit of the data
source, not a fault in PoE-VIEW2 — there is nothing to fix or
configure.</p>
<p>The <b>Dust</b> column shows the Thaumaturgic Dust an item gives when Rog
in Kingsmarch disenchants it. Uniques always have a number, except maps
and flasks, which Rog does not take. For magic and
rare items it depends on the tier of every modifier, which the official API
does not name; PoE-VIEW2 works out which modifiers fit the lines on the
item. If several results are possible, or the rare is influenced or
synthesised, the cell stays empty. Hover over it for the calculation.</p>
<p>Prices are community data, not official, and are cached for up to six
hours. Next to the total the status bar names how old the current set
is — <b>poe.ninja 2 h ago</b> — so you can tell a genuinely cheap item
from a stale price. Hover it for the exact time it was fetched.</p>
"""),
    ("Characters", """
<h3>Characters</h3>
<p>The list at the top left shows the characters of the league selected
at the top, highest level first. <b>Click one</b> and its equipment and
inventory fill the item table, just as searchable and filterable as a
stash tab.</p>
<p><b>Double-click</b> a character to open the character viewer. The
<i>Items</i> tab lays the equipment out as a doll instead of table rows,
including the jewels socketed in the passive tree; the
<i>Priorities</i> tab holds the priority lists per slot (see
<i>Levelling</i>).</p>
<p><b>Right-click</b> a character for everything else:</p>
<ul>
<li><b>⟳ Refresh</b> fetches it now.</li>
<li><b>📜 Export character sheet…</b> writes a Markdown document laid
out like an old pen-and-paper sheet: equipment by body slot, the gems in
each piece grouped by which are actually linked, and the passive tree —
ascendancy, keystones, notables, masteries, the small passives added up,
your jewels, and every notable, keystone and jewel socket at most four
points away, with the path. Paste it into an AI chat or a forum post to
get advice on your next points. There are no computed stats such as life
or DPS: the API does not provide them.</li>
<li><b>🌳 Passive tree…</b> opens the tree window (see <i>Passive
tree</i>).</li>
<li><b>📌 Pin for leveling panel</b> keeps that character in the levelling
panel while you look at other things (see <i>Levelling</i>).</li>
<li><b>★ Priorities…</b> opens the priority lists directly.</li>
<li><b>💾 Export visible items</b> saves its items as CSV.</li>
</ul>
<p>The character whose items are shown is marked in blue with a bar at
its left edge. Once you open a stash tab, the mark moves there.</p>
"""),
    ("Passive tree", """
<h3>Passive tree</h3>
<p>Right-click a character and pick <b>🌳 Passive tree…</b>. The list on
the left holds the <b>current tree</b>, its <b>history</b> (every change
PoE-VIEW2 has seen) and your <b>named configurations</b>, such as
<i>Max fire res</i> for a boss that needs it.</p>
<p><b>Getting configurations in:</b> <i>Save current as…</i> keeps the
tree you have now. <i>Import…</i> takes a link from the official tree
planner, a Path of Building code, or a pobb.in or pastebin link; a build
with several trees (one per levelling stage, say) becomes one
configuration per tree you tick, kept together in a collapsible group.
Ctrl+V in the list imports whatever tree or build link is on the
clipboard.</p>
<p><b>Working with them:</b> right-click a configuration to rename,
duplicate or delete it (Ctrl/Shift-click deletes several at once). The
usual shortcuts work: Ctrl+S, Ctrl+Z, F2, Del, Ctrl+D. Each configuration
has its own <i>Notes</i>; a build's Path of Building notes come with the
import. <i>Open in planner</i> shows it in the official planner, and
<i>Copy link</i> or <i>Copy as text</i> take it elsewhere.</p>
<p><b>What a configuration costs:</b> the <i>Respec</i> tab lists what
to refund, what to allocate and which masteries change, against your
current tree or, with <i>Compare with</i>, against any other
configuration — what changes going from <i>Lvl 61-80</i> to <i>Lvl
81-90</i>, say. It also names the points and the gold the respec costs
at your level. <i>Overview</i> adds up all allocated nodes by theme
(defence, minions, offence, utility) with the key values first, and
<i>Within reach</i> is a filterable table of what is close by.</p>
<p><b>The Tree tab</b> draws the tree: zoom with the wheel, drag to move,
search by name or node ID. A configuration's respec shows in
<b>green</b> (allocate) and <b>red</b> (refund) right on the tree, with
the points used and the most your level allows. The background marks
each class's area, and every class's ascendancies sit just outside it,
yours outlined in gold.</p>
<p><b>Building in the picture:</b> click a node to allocate it along the
shortest path, right-click to refund it and whatever would be cut off,
click a mastery to pick its effect. The tooltip tells you the cost first.
Changes stay a draft until you <i>Save</i> them or <i>Discard
changes</i>. Ctrl+C copies the name and ID of the node under the mouse,
Ctrl+Shift+C with its stats.</p>
<p><b>Leveling plan:</b> right-click a configuration and pick <i>Level
towards this</i>. The plan leads there from your class start one point at
a time, each next to an earlier one: damage first, then defence and
damage by turns, masteries as soon as they open up. <i>Set order</i> lets
you click your own order instead. The tree numbers the next ten points,
and on every level-up (read live from Client.txt) the status bar and a
small always-on-top window (<i>Mini window</i>) name the point to take.
The plan counts points, not what you actually took: once you have enough,
it is complete and says whether your tree already is the goal, or how many
nodes still differ (the <i>Respec</i> tab lists them).
Quest points are added with <i>+1 quest</i> / <i>−1 quest</i>; the slider
lets you watch the tree grow from 0 points to the goal. <i>Stop plan</i>
ends it.</p>
<p>When GGG ships a new tree, trees and configurations from the old one
stay viewable on the tree they were made on, read-only and marked with
its version (e.g. <i>· 3.29.1</i>). Ruthless characters get GGG's
Ruthless tree with its own values. The tree data comes from GGG's own
<code>skilltree-export</code> and is refreshed weekly.</p>
"""),
    ("Levelling", """
<h3>Levelling</h3>
<p>Open a character and the panel to the right of the item detail shows
level, total experience and how fast you are gaining it.</p>
<p><b>The rate is measured per area, over the time you spent in it</b> —
not against the clock. Standing in your hideout does not drag it down,
and a break does not make it decay: it simply stays where it was. GGG
only publish experience when you leave an area, so the number can never
be fresher than your last zone change; if it is more than a minute old,
that is written next to it.</p>
<p><b>Pin a character</b> to keep it in this panel: right-click it in the
character list and pick <i>Pin for leveling panel</i>. The panel then stays
on that character while you look at stash tabs or other characters, and
PoE-VIEW2 fetches it on every zone change (zone tracking must be on). A
📌 marks it; click the 📌 next to its name to unpin. The watched stack
sizes then count in that character's league, named above the list when it
differs from the one selected at the top.</p>
<p><b>Good finds</b>: when a freshly identified magic or rare item arrives
in your inventory and is worth keeping at your level, its row turns
magenta and the status bar names it with the reason. With a priority list
for its slot (see below) it needs 3 priorities met, or 2 with strong
rolls; one more plays a deep organ chord. For slots without a list
PoE-VIEW2 works out what counts from what the character wears: life and
resistances, the defence type of its armour, the damage type of its main
skill and its weapon types. Links count too: 3-links up to level 20,
4-links up to level 30, 5- and 6-links always. Gear you have worn since
starting PoE-VIEW2 is never announced when you take it off.</p>
<p>While the game runs, the new finds also appear <b>side by side in a
window over the game</b>, right of the life globe and above the flasks,
each with all its mods and tier bars — one glance tells you which items
to look at before you sell. It never takes the focus from the game
(keys keep going to the game) and closes when you click it or change
zone. <i>Settings → Zone Refresh</i> switches it off. Like the /kills
reminder, it shows over the game in windowed or windowed fullscreen
mode, not in true fullscreen.</p>
<p><b>Priorities per slot</b>: right-click a character and pick
<i>Priorities…</i>, or double-click it and open the <i>Priorities</i> tab. Every equipment slot has its own list, most
important on top. Flasks, jewels (with abyss jewels, without cluster
jewels) and maps have one too; for maps it lists what a map gives: Item
Quantity, Item Rarity, Monster Pack Size, Atlas Drops.
<i>Elemental Resistance</i> counts the strongest resistance mod of any
element, for when you swap elements with Harvest; <i>Total Elemental
Resistance</i> is the sum, a double resistance counted twice and "all
Elemental" three times. A goal can be a number (<i>70</i>), a tier (<i>T3</i>)
or empty; a value counts from 70% of its goal, without a goal from a third
of what your level can roll. Drag or Alt+Up/Down sorts, a double-click
changes an entry, Del removes it, and both rings share one list.
<i>Fill from build guide…</i> takes a pobb.in link or Path of Building
code and fills each slot with what the guide's rare or magic item has
there, its values as goals. Guide items are examples, so check the result.
<i>Save as…</i> writes the lists to a file and <i>Load…</i> reads them
back, so you can keep your own templates and switch between them. They
start out in <code>Documents\\PoE-VIEW2</code>, afterwards in the folder you
used last. Your
changes are kept for the character either way. The name
of the file stands at the top left, with a <b>*</b> once the lists differ
from it.</p>
<p><b>Right-click a mod line</b> in the item details, the character viewer
or the double-click view to add it to the priorities of that slot, or to
change or remove it there. It applies to the character shown (or the
character viewer's, or the pinned one); otherwise you pick the
character.</p>
<p><b>The Prio column</b> measures each magic or rare item against the
list of its slot, for the character shown or the pinned one in its
league: <b>green</b> means 2 priorities met, <b>blue</b> 3, <b>white</b> 4
or more, and the stronger the colour, the better the rolls. Hover over it
to see what is missing, sort by it, or filter with <i>&gt;=3</i>. In the
item details the bars of wanted mods take the same colour, the others are
grey.</p>
<p><b>Compared with what you wear</b>: next to a magic or rare item's
name the item details say whether it would be an upgrade for the
character shown, or the pinned one when you look at a stash tab of its
league: <i>★ Upgrade</i>, <i>≈ Similar</i> or <i>▼ Worse</i>, with the
difference in percent and the values that change. Each priority counts
with its share of the goal, the top of the list weighing most; without a
list, each wanted mod counts with its share of the best value that can
roll at the character's level. Crafted mods and implicits count too; links do not. Attributes (<i>Dex −30</i>) are
shown but not scored. Against two rings the weaker one is compared.
Uniques are left out, both the item and an equipped unique. Hover over the line for both items mod by mod.</p>
<p><b>Watched stack sizes</b> fill the right-hand side of this panel,
beside the level, the rate and the gem bars. Right-click any
item in the table and pick <i>Watch stack size</i>; its total across every
loaded stash tab and character of this league then stays in view, whatever
you are looking at. Right-click it again to stop. A <b>≥</b> in front of a
number means some tabs of this league have not been loaded yet, so there
may be more than it says. An item you own none of shows <b>0</b> rather
than disappearing — that is the answer you were looking for.
<b>Drag a row</b> to move it: the list stays in the order you put it in,
across restarts, and is never re-sorted by amount behind your back.
<b>Every league has its own list.</b> A new league starts with the one you
changed last, Ruthless and other leagues kept apart.
Items lying in the <b>map device</b> are not counted — the official API
does not expose its contents, so nothing outside the game can see
them.</p>
<p>Above the graph, <b>one narrow bar per socketed gem</b> shows its
<b>level</b> as the filled height, coloured by the attribute it needs.
Read the strip as a profile of the character: the short bars are the
gems lagging behind. Hover for the name, level and progress.</p>
<p>The thin <b>yellow line</b> inside a bar is the progress towards the
next level, read across the whole height of the bar. The <b>translucent
yellow block</b> hanging from it is what the gem gained since you
started PoE-VIEW2 — it grows over the evening. When a gem levels up, the
block starts again from the bottom. Hover a bar and a table of all
your gems opens — name, level, a level bar, progress and the session's
gain — with the gem under the mouse highlighted; move along the bars
and the highlight follows. Below the table you see <b>what that gem's
next level brings</b>: damage, mana cost, cooldown and every other value
that changes, plus the character level and attributes the next level
requires. If the gem is ready but your character is still too low for
that level, it says so — the game will not let you level it up yet.</p>
<p>A <b>solid bar in a vivid colour</b> — red, green, blue or white —
means the gem is finished: level 20, or 21 if it is corrupted, or
whatever its own maximum is. Nothing left to do there.</p>
<p>A <b>yellow cap</b> on top means the opposite — the bar is full but the
gem is below its maximum. Gems never level up on their own, so that is
free character power sitting unclaimed until you click it.</p>
<p>The graph below covers the <b>last three hours</b>, one bar per
finished area:</p>
<ul>
<li>The <b>width</b> is how long you were in there, so a long map looks
different from a quick trial.</li>
<li><b>Gaps are real.</b> Where nothing is drawn, no experience was
made — town, stash, a break. Time spent there is left out of the rate
too: only areas that give experience count towards it, and all of them
since the last update, not just the one you left last.</li>
<li><b>Fainter bars</b> are maps you ran before PoE-VIEW2 was started,
reconstructed from the game's Client.txt. Their length is exact; the
experience you made while the program was closed is spread across them
evenly, so the height is an estimate. They only appear if the program
was last open within the three hours the graph covers.</li>
<li>A <b>red bar below the line</b> is an area that cost you experience
on balance. Dying does that from act 5 onwards. Losses get at most a
quarter of the height — a death in a short stretch makes for a huge
<i>rate</i> that would squash everything else — so a bar that would
reach deeper is cut off at the bottom with a small gap.</li>
<li><b>Green above and red below in the same spot</b> is a map you died
in: green is what you earned there, red what the death took. The game
only reports the difference, so both are calculated from the fixed cost
of a death in a map, 10% of the level; hover for the numbers. The red
part gets at most 15% of the height. Where the cost is not certain, such
as close to the start of a level, the bar shows the difference alone.</li>
<li>The <b>line across the graph</b> is your average rate over the
stretch it is drawn solid on. If you died in that stretch, it names two
numbers — <b>⌀ 85K net · 34M gross</b>: what you kept after the deaths,
and what came in while nothing went wrong. A long way between the two
means the deaths, not the maps, decide your progress. The line is drawn
below zero if you lost experience on balance.</li>
<li>A <b>dark green block behind several bars</b> means they are the
same map: you left it and came back. Its height is the rate for the map
as a whole, so you can see what the trip outside cost.</li>
<li>A <b>small red triangle at the top edge</b> marks a death, at the
exact moment the game logged it. The line above the graph counts them: <b>☠ 2
deaths (24 h)</b>, read from the game's own Client.txt, so it survives
restarts. The window is a rolling 24 hours rather than "today", so a
session running past midnight keeps its count. Both need the Client.txt
watch (<i>Settings &gt; Zone Refresh</i>); without it they stay hidden
rather than claim a zero nobody verified.</li>
<li>The <b>average line</b> is your rate over the stretch you are
currently in: since your last level-up, or since a break of more than
half an hour, whichever came later, and never more than the three hours
on screen. That stretch is drawn as a <b>solid green line</b>, its
length is written next to the number, and outside it the line thins to a
dashed one — there it is only a yardstick for the older bars, not a
measurement.</li>
</ul>
<p><b>Closing the program does not empty the graph.</b> Finished sections
are stored per account and drawn again next time, as long as they still
fall inside the three-hour window. What does start over is the
measurement itself: the first rate after a restart needs two
publications again, because a baseline carried across a break would turn
whatever you levelled meanwhile into one absurd number.</p>
"""),
    ("Mod collection", """
<h3>Mod collection</h3>
<p>The <b>bar in front of a mod line</b> comes from your <b>mod
collection</b>: it shows where this roll sits between the worst and the
best you have ever seen of that mod, on items of the same rarity and
league. A full bar is the best you know of — exactly, a roll just short of
the record never fills it completely — and a thin stroke at the left is
the worst. A <b>dimmed</b> bar means the comparison had to fall back
on your permanent stash, because the item's own league has too few
sightings yet. <b>No bar</b> means there is nothing to compare: the mod
has only ever shown one value, or fewer than five sightings. <b>✦</b>
means the mod is new to your collection. The collection fills itself from
everything that passes through your stash — it says what YOU have seen,
not what the game allows. Temporary leagues are kept apart, since mod
values change between them; Standard and the other permanent leagues
share one pot, because they hold items rolled in every league there ever
was. <b>Extras → 📚 Mods</b> in the toolbar opens the whole collection as an
<b>album of cards</b> — every mod a card with its range and how often it
was seen. Cards carry a <b>coloured edge and symbol</b> for their theme
(fire red, lightning yellow, cold blue, chaos green, and so on — the
colours you know from the game), and where the real tier ladder is
known, a row of <b>slots</b>, one box per tier: filled means rolled,
an empty outline is a gap in your album. A <b>golden frame with a ✓</b>
crowns a complete set, a <b>silver frame</b> marks the mods seen exactly
once (the singles of the collection), and a <b>✦</b> sits on this
session's new finds. The line above the cards keeps the score: how many
mods, how many complete sets, and how far along all their tiers you are.
A sighting is one item passing through your hands — the same item
fetched again on the next refresh does not count twice. Mods the game
can roll that you have never collected in the selected league appear as
<b>ghost cards</b> — dashed frame, dimmed name, every tier slot empty —
so the score line reads <i>73 of 313 mods collected</i> and the tier bar
counts the empty ladders as gaps; a ghost's details list every ladder it
could roll on, and a collected mod lists the bases it has never rolled
on yet. Ghosts show while the rarity box means rolled items (all, or
Normal / Magic / Rare). The collection also keeps the <b>base stats</b>
— armour, evasion, energy shield, ward and block per armour type,
physical and elemental damage, crit and attacks per second per weapon
type — as cards of their own ("Body Armour: Armour #"), and the same
lines in the item panel get a bar showing where that value sits between
the worst and best you have seen on that kind of item. The window is a snapshot of the moment you
opened it: the collection keeps growing behind it, and <b>⟳</b> pulls
that growth in, keeping your search, filters and selected card.
Sort the cards by name, newest finds, most seen, singles first, most
complete first or most missing first (the biggest gaps on top); the
<b>Show table</b> button flips to a sortable list of the same mods.
The album opens on the league you are viewing and on
<b>Normal / Magic / Rare</b>, the rolled items a collection is about; both
boxes stay free to change.
Search and the filters (text, kind, league, rarity) work in both views,
and the <b>Range</b> column shows the lowest and highest value ever seen
for whichever of those you have selected (everything, if you have not
narrowed it down), followed by how many of that mod's tiers you have
already rolled — <b>6/8</b> means two tiers are still missing from your
collection. That counter needs the game data below, and it steps aside
when you filter by rarity, because the tier record does not tell
rarities apart. The league filter, on the other hand, reaches all the
way through: slots, golden frames, the score line, the tier counter and
the tier tables then count only what you rolled in that league — pick
your current league to see the real gaps in this season's album.
Rarity includes a <b>Corrupted</b> group of its own:
a corrupted item's mods are counted apart from an uncorrupted one's, even
at the same rarity, since some corruption outcomes roll from an entirely
different table. Click a mod to see every rarity and league it has ever
shown up on — or, with a filter active, just the selected ones, with the
grand total kept beside the count — and its <b>tiers</b>, one row per
tier.</p>

<p>Where PoE-VIEW2 knows the real ladder, the table is headed <b>Tiers,
straight from game data</b>: every tier the game can roll, T1 at the
top, with the item level that unlocks it, how often you have seen it and
your best roll. <b>The tiers you have never rolled are listed too, and
left empty</b> — those are the gaps in your album, and the line beneath
counts them up (<i>6 of 8 tiers collected</i>). A roll that belongs to
no tier at all gets its own <i>beyond the ladder</i> row: crafted,
essence and influenced mods roll from tables of their own.</p>

<p>The same knowledge reaches the item panel: every mod line whose ladder
is known ends in its tier — <b>T1</b> in gold, <b>T2</b> in silver,
<b>T3</b> in bronze — and the bar in front of it then measures against
the real ladder, so a full bar means the best roll the game can give,
not just the best you have seen. Mods with fixed steps, such as +2, +3 or
+4 to gem levels, fill it step by step. A line without a tier label has no
known ladder (or a crafted, essence or influenced value beside it); its
bar keeps comparing against your own collection. <b>T2/T3</b> means the
value sits in two overlapping tiers. Uniques and corrupted items carry
no tier.</p>

<p>For a mod whose ladder is not known, the table falls back to
<b>tier bands</b> worked out from item level: a tier cannot appear below
the level that unlocks it, so the lowest level a value ever showed up on
marks where the boundaries are. Those bands are labelled as
<b>% of the seen span</b> rather than tier numbers, since numbers would
invite comparison with the real ladder while this is still a guess.
Upper bounds are proven, lower bounds assume tiers meet without gaps. If
a mod shows a reason instead of bands, that is usually because every
sighting came from high-level maps, where nearly all tiers are already
unlocked — levelling through the campaign is what tells them apart.</p>

<p>The game data behind all this is fetched in the background when the
program starts and kept locally for a week. Until it arrives — on a
first start without a connection, say — every mod falls back to the
estimated bands.</p>
"""),
    ("Item history", """
<h3>Item history</h3>
<p>The collapsible panel below the table logs the last 120 items that
moved through the inventory of <b>any</b> of your characters — a quick
way to check what you just stashed, sold or traded. It follows every
character, not only the one on screen.</p>
<p>The Event column uses three symbols:</p>
<ul>
<li><b>↑</b> — the item appeared</li>
<li><b>↓</b> — the item is gone</li>
<li><b>±</b> — the quantity changed; the Stack column then carries the
difference, for example <code>53 (+3)</code></li>
</ul>
<p>Stash tabs are deliberately not covered: the history is about what
passes through your hands while playing.</p>
"""),
    ("The rate-limit bar", """
<h3>The rate-limit bar</h3>
<p>GGG allows only a limited number of API requests per time window and
locks the account out temporarily when that is exceeded. PoE-VIEW2
tracks every rule the API reports and paces itself to stay below the
limit — the bar at the bottom shows what it currently knows.</p>
<p>Each bar is one rule, labelled like <code>28/60 · 300 s</code>: 28 of
60 permitted requests used within a 300-second window. Green means
plenty of room, the colour shifts as it fills up.</p>
<p>You do not need to watch this. It is there so that unusual waiting
times are explainable rather than mysterious, and it is genuinely useful
during a long "Load All Tabs" run.</p>
"""),
    ("Your data", """
<h3>Your data</h3>
<p>Everything PoE-VIEW2 stores stays on your computer, under
<code>%LOCALAPPDATA%\\PoE-VIEW2</code>: the loaded stash and character
data, the icon cache, prices, the experience graph's history, your
settings and the log file. Nothing is sent anywhere except to the
servers listed in the README.</p>
<p><b>The <code>cache</code> sub-folder can be deleted</b> at any time while
PoE-VIEW2 is closed. It holds only what can be downloaded again: item
pictures, mod and gem data, the current passive tree, prices, and the
browser profile of the lookup window (sign-ins and add-ons you set up
there are lost with it). Everything next to it is your own data and does
not come back.</p>
<p><b>Each account keeps its own data file</b>, so switching accounts
never mixes them up, and switching back brings your previous state with
it.</p>
<p><b>Log out</b> (in the account button) removes only the locally
stored token. It does not revoke the authorisation on GGG's side — do
that in your GGG account settings if you want it gone completely. Your
loaded data is kept either way.</p>
<p><b>A second window on the same account runs read-only</b>, and the
status bar says so. Only one window may fetch and save, otherwise the
two would write over each other and share the same request budget. The
read-only one still browses everything already loaded — search, filters,
item details, CSV export. Log in there with a different account and it
becomes fully usable; accounts never get in each other's way.</p>
<p><b>A backup is written at every start</b>, before the new session can
change anything, into the <code>backups</code> sub-folder. Each one is
named after the moment it was taken and is compressed to about a tenth of
the original size. Backups are kept for 24 hours; the most recent one is
never removed, however old it is. Nothing is written when the data has
not changed since the last backup.</p>
<p>To go back to an earlier state: close PoE-VIEW2, unpack the backup you
want with any archive program, rename the result to match the data file
next to the <code>backups</code> folder, and replace it.</p>
<p>There is deliberately no delete or restore function inside the
program. Both are one click away from destroying data that took hours of
requests to gather — in Explorer you see exactly what you are doing.</p>
<p><b>If the program ever closes on its own</b>, <code>logs\\crash.log</code>
in the same folder records what it was doing at that moment. Please
attach it to a bug report, together with <code>logs\\poe-view2.log</code>.</p>
"""),

    ("Path of Exile 2", """
<h3>Path of Exile 2</h3>
<p>PoE-VIEW2 reads Path of Exile 1. There is no PoE2 support, and this
is not a temporary gap in the tool.</p>
<p>GGG's API selects the game with a <code>realm</code> parameter. Its
documentation allows <code>poe2</code> on the character and league
endpoints but not on the stash endpoints, and stash tabs are the heart
of this program — so a PoE2 mode would be missing its main half.</p>
<p>Measured on 15 August 2026, it is emptier than that. Asking for
<code>realm=poe2</code>, asking for nothing, and asking for a realm that
does not exist all return byte-identical Path of Exile 1 data. The
parameter is not being evaluated at all, so the API cannot even tell you
whether your account has PoE2 characters.</p>
<p>You can check this yourself at any time: open the account menu next
to your name and pick <b>PoE2 raw data</b>. It runs the same request
three ways, compares the checksums and writes its verdict in plain words
above the raw JSON. Nothing from it enters the table, the cache or the
value column.</p>
<p>The dump is also written to <code>poe2-probe.txt</code> next to the
other local files, since a full character is too long to read in one
screen. It contains your account and character names, so look before
you pass it on.</p>
"""),
    ("About PoE-VIEW2", f"""
<h3>About PoE-VIEW2</h3>
<p><img src="{_icon_src()}" width="64" height="64" style="float: left"
   align="left">
<b>Version {__version__}</b> — a desktop viewer for Path of Exile
stash tabs and characters, built on the official GGG API.</p>
<p><b>{config.DISCLAIMER}</b> It is likewise not affiliated with or
endorsed by poe.ninja, whose publicly available price data the optional
value display builds on.</p>
<p>PoE-VIEW2 is free software under the MIT licence. Source code, issue
tracker and releases:
<a href="https://github.com/peterm2024/PoE-VIEW2">github.com/peterm2024/PoE-VIEW2</a></p>
<p><b>New versions:</b> at startup the .exe asks GitHub once whether a
newer release exists, and if so a link to it appears at the right end of
the status bar. Nothing is downloaded or installed on its own. The answer
is kept for six hours; switch the check off under <i>Settings &gt;
Updates</i>.</p>
"""),
)


class HelpDialog(QDialog):
    """Themenliste links, Text rechts. Bewusst nicht modal aufgebaut wie
    ein Assistent — man soll nachschlagen und weiterarbeiten können."""

    def __init__(self, parent: QWidget | None = None,
                 extra_topics: tuple[tuple[str, str], ...] = ()) -> None:
        """``extra_topics``: Kapitel geladener Module (§4.88), am Ende."""
        super().__init__(parent)
        self.topics = (*TOPICS, *extra_topics)
        self.setWindowTitle("PoE-VIEW2 — Help")
        self.resize(760, 560)

        self._topics = QListWidget()
        self._topics.addItems([title for title, _ in self.topics])
        self._topics.setMaximumWidth(200)

        self._text = QTextBrowser()
        self._text.setOpenExternalLinks(True)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._topics)
        splitter.addWidget(self._text)
        splitter.setStretchFactor(1, 1)

        row = QHBoxLayout()
        row.addWidget(splitter)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(row)
        layout.addWidget(buttons)

        self._topics.currentRowChanged.connect(self._show_topic)
        self._topics.setCurrentRow(0)

    def _show_topic(self, row: int) -> None:
        if 0 <= row < len(self.topics):
            self._text.setHtml(self.topics[row][1])
