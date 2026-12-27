<img src="assets/PoE-VIEW2.png" alt="" width="72" align="right">

# PoE-VIEW2

[![Release](https://img.shields.io/github/v/release/peterm2024/PoE-VIEW2?label=Release)](https://github.com/peterm2024/PoE-VIEW2/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Dependency audit](https://github.com/peterm2024/PoE-VIEW2/actions/workflows/dependency-audit.yml/badge.svg)](https://github.com/peterm2024/PoE-VIEW2/actions/workflows/dependency-audit.yml)

PoE-VIEW2 (PoEView2) is a desktop tool for **Path of Exile**. It displays characters and stash
tabs through the official GGG API, searches them league-wide across all
tabs, and keeps the data up to date automatically without exhausting the
API rate limit. If the GGG API is unreachable, PoE-VIEW2 keeps working
from the local cache.

Behind the **🧰 Extras** button sit a few windows for looking things up:
a collection of every mod you have seen, and — read from the game's own
`Client.txt` rather than the API — a zone table, Labyrinth best times,
a log of your Delve trips and the log file itself as a colour-coded table.

Login runs via OAuth2 directly against GGG (`www.pathofexile.com`). PoE-VIEW2
never sees your password, and no third party is involved in the login.
The access token is stored in the Windows Credential Manager. The
account button in the toolbar offers "Log out" once you're signed in —
this only removes the locally stored token; it does not revoke the
authorization on GGG's side. To fully revoke it, do that from your GGG
account settings.

The "2" in the name is history: the first PoE-VIEW was a LabVIEW
program, and this one is the rewrite in Python — the second tool of that
name. Its registration with GGG came along from the older one, which is
why the sign-in page still asks you to authorize "PoE-VIEW" without the
2.

## Screenshots

*All screenshots show synthetic demo data, not a real account.*

League-wide search with `*`: stash tabs and characters appear together
in one table, with the Tab column showing where each item came from.
Type filters are above, the rate-limit dashboard below. The Value column
holds the poe.ninja price; the table starts sorted by it, cheapest
first. The Prio column rates magic and rare items against your own
priority lists (shown further below).

![League-wide search across tabs and characters](docs/screenshots/uebersicht.png)

A single stash tab with an item selected; its mods are shown in the
detail panel below. The bar in front of each line shows where that roll
sits on the real tier ladder (or, without a known ladder, between the
worst and best roll you have ever seen), and the tier stands behind the
line. With a priority list for the slot, the bars of wanted mods take the
colour of the Prio field and the others turn grey. Beside the name stands
how the item compares with what the character wears. Crafted, fractured
and other marked mods carry their tag behind
the line, coloured as in the game; an unidentified item shows its tier
("Tier 3, Unidentified", and "(T3)" behind its name in the table), a
doubly corrupted one says "Double corrupted".

![Single tab with a selected item and its mods](docs/screenshots/item-details.png)

What you want on each slot, most important on top: your own priorities,
typed in, added with a right-click on a mod line, or read from a build
guide. They colour the Prio column — green for 2 priorities met, blue for
3, white for 4 or more, stronger the better the rolls — and decide what
counts as a good find.

![The character viewer with one priority list per equipment slot](docs/screenshots/priorities.png)

A character inventory right after a refresh: rows that are new or
changed are highlighted, items that disappeared stay visible for one
cycle in grey and struck through. The panel underneath logs what moved
through the inventory of every character — pulled open here, collapsed
to a single line by default. On the right, the levelling panel shows gem
progress and the last three hours of experience.

![Character inventory with refresh highlighting and the item history](docs/screenshots/charakter-verlauf.png)

Your passive tree, with named configurations for the fights that need
them. Selected here: "Max fire res" — red is what you would refund,
green what you would take instead, white stays. Click nodes to build a
configuration right in the picture; the background shows whose part of
the tree you are in.

![The passive tree window with a configuration's respec drawn in green and red](docs/screenshots/passive-tree.png)

The mod collection as an album: one card per mod, a coloured edge and
symbol for its theme, a row of slots — one per tier the game can roll,
filled means you have rolled it — and a golden frame for a complete set.
Dashed cards are ghosts: mods the game knows that you have not collected
in this league yet. The score line above counts collected of possible;
the panel below is the selected mod's ladder, straight from game data,
with the tiers you still miss left empty.

![The mod collection as an album with tier slots, ghost cards and the tier ladder](docs/screenshots/mod-album.png)

Every zone you have ever entered, with the monster level the game
generated it at. A zone does not have a tier — a *visit* does: maps are
numbered items that send you to a map of that tier or lower, so the same
zone shows up at several levels. Expand one to see each level with its
own visits, deaths and average time. Here Bazaar was run at tier 4 and
at tier 5, and the Azurite Mine separates its base (monster level 34,
delve depth 0, where nobody dies) from the depths below it. Labyrinth
speedruns get a row of their own, counted in whole runs rather than
chambers.

![The zone table, with Bazaar and the Azurite Mine expanded into one row per monster level](docs/screenshots/zonen.png)

When Izaro falls, a small window in the top left corner of the game
shows the run's time, your last ten runs and your best ever for that
difficulty — all read from the game's own `Client.txt`, so the runs you
did before installing PoE-VIEW2 are already in it.

![The Labyrinth best-times window after a Merciless run, placed second of thirteen](docs/screenshots/lab-board.png)

The Delve window after a trip: one line per node with a symbol for what
its name gives away, the tiles on top with time, XP per hour and the
best depth for the character's level, and the last read stock (flares and
dynamite turn yellow when not full). The graph shows each node's depth
against that best range; the mini map on the right is the mine as the
ring has seen it, greener where the depth pays more.

![The Delve window with one line per node, a depth graph and the mini map of the mine](docs/screenshots/delve.png)

## Features

### Browsing and searching

- **OAuth2 login (PKCE)** against the official GGG API. The access
  token is stored in the Windows Credential Manager, not in plain text
  on disk. Starting without a valid login opens a welcome window that
  names what is already stored locally and offers to log in or carry on
  offline; if the login expires while the app is running, a separate
  window says so. Both stay above the main window without blocking it —
  local data stays browsable either way.
- **Stash tree** with folders; special tabs (map and unique stash) are
  automatically grouped by section or category. **Hide empty** takes
  tabs known to hold nothing out of the view — tabs never loaded stay,
  and every tab keeps being refreshed in the background, so one
  reappears as soon as it holds something.
- **Item table** with icon, source tab, position (tab number and grid
  coordinate, distinguishing tabs with the same name), name, base type,
  level, quality, stack size, item level, requirements (level, Str,
  Dex, Int), mods, and value. The mods cell lists every mod the item
  has, in the order the game writes them — enchant, implicit, explicit —
  with `|` between the groups; hover for the full text on separate
  lines.
- **Configurable columns**: which columns are shown and in what order is
  set either in the settings dialog (checkboxes and drag & drop) or via
  a quick toggle in the header's right-click menu. The choice is saved
  between sessions.
- **Column filters** in a row of fields right below the column names,
  supporting comparison expressions such as `>=20` for quality or `<45`
  for item level, with autocomplete over the values actually present in
  that column. Filters, including pinned ones, are kept between sessions;
  while any is active, a bar above the list says so, with how many items
  are hidden and a button to clear them all. Characters and the stash
  keep **separate filters**: filter a character down to `MainInventory`
  without currency, glance at a stash tab, and both are back when you
  return. The zone table works the same way.
- **Picks up where you left off**: window position and size (including
  maximised), the dividers between the panels, the selected character
  or stash tab, the sort order, and in the zone table the group,
  search, filters, sort order, expanded areas and window size.
- **Search like the in-game stash search**: several keywords separated
  by spaces must all match, so `life resistance` finds items carrying
  both even though the two words never stand next to each other.
  Quotation marks hold a phrase together (`"maximum life"`), `ilvl:84`
  and `tier:16` match exactly that item level or map tier, and `Ctrl+F`
  jumps to the field. **Regular expressions** are on by default (toggle
  `.*`), so patterns built on sites like poe.re work unchanged — sockets
  are indexed in the in-game notation (`R-R-G`), making link patterns
  such as `r-r-g|r-g-r|g-r-r` work directly. Searched is everything the
  item says about itself, down to the names of the gems socketed into
  it and states such as `corrupted`, `unidentified` or `shaper`.
- **Legacy uniques**: search for `legacy` to list every unique in your
  holdings that is an older version than what drops today. The item
  panel says which version it comes from ("legacy, before 3.25.0") and,
  behind each old mod line, what that line is today ("legacy, now
  (60-80)") or that it no longer exists — so you can see whether the old
  version is the better one before you vendor it. Prices for legacy
  versions do not exist: poe.ninja does not tell versions apart.
- **League-wide search** across all loaded tabs and characters at once.
  `*` as the search text lists the entire holdings, useful for
  exporting a whole league. Tick **Selection only** to search just the
  selected tab, folder, group of tabs or character instead.
- **Type filters** for Normal, Magic, Rare, Unique, Gem, Currency,
  Divination Card, Map, and Other, shown as color-coded checkboxes next
  to the league selector. Maps of every rarity sit under Map, so Rare
  shows your gear and not your map tabs. Like the column filters, they
  are set separately for characters and for the stash and kept between
  sessions.
- **Multi-selection in the stash tree**: Ctrl- or Shift-click several
  tabs, or pick a folder, to view their items together. This shows only
  what is already cached and never triggers a fetch of its own; tabs
  that have never been loaded are named in the status bar instead.
- **CSV export** of the visible, filtered items or of just the selected
  rows — from the toolbar or the right-click menu of the table, the
  stash tree, and the character list. The file carries the full item
  detail: position, requirements, sockets and links, every mod category,
  influences, flags such as mirrored or fractured, note, and value. The
  complete, unmodified API object per item is available as an optional
  extra column.

### Item and character views

- **Character view**: equipment and inventory appear in the same table
  as stash items and are just as searchable and filterable — and so do
  the parts attached to your Wickerman (Covens).
- **Character paperdoll** (double-click a character): equipment laid out
  as a doll instead of flat table rows, including the jewels socketed in
  the passive tree.
- **Character sheet export** (right-click a character): a Markdown
  document laid out like an old pen-and-paper RPG sheet — equipment by
  body slot and the gems socketed into each piece, with their level,
  grouped by which ones are actually linked.
  No computed stats (life, resistances, DPS): the API doesn't provide
  them, they come from the game client simulating the full passive
  tree.
  The sheet ends with the **passive tree**: ascendancy, keystones,
  notables and masteries with their values, the small passives added
  up, your jewels, and **what is within reach** — every notable,
  keystone and jewel socket at most four more points away, with the
  path. Paste it into an AI chat or a forum post to get advice on
  where to put your next points. Ruthless characters get GGG's Ruthless
  tree with its own values. The tree data comes from GGG's
  `skilltree-export` on GitHub and is refreshed weekly.
- **Passive tree window** (right-click a character > *Passive tree…*):
  the current tree, a history of every change, and **named
  configurations** — say "Max fire res" for a boss that needs it. Save
  the current tree as one, or import a link from the official tree
  planner, a Path of Building code or a **pobb.in** / pastebin link —
  a build with several trees (one per levelling stage, say) becomes
  one configuration per tree you tick. Right-click a configuration for
  rename, duplicate, delete and the rest (the tree you are looking at
  stays; Ctrl/Shift-click to delete several at once); the usual shortcuts work
  (Ctrl+S, Ctrl+Z, F2, Del, Ctrl+D, and Ctrl+V in the list imports
  whatever tree or build link is on the clipboard). *Compare with*
  shows any configuration against any other — what to change going from
  "Lvl 61-80" to "Lvl 81-90", say — instead of against your current
  tree. A build's trees stay together under a collapsible group, and
  each configuration has its own notes (a build's Path of Building notes
  come with the import). **Leveling plan:** right-click a configuration and
  *Level towards this* — it becomes the goal, and the plan leads there
  from your class start one point at a time (each next to an earlier
  one; damage first, then defence and damage by turns; masteries as soon
  as they open up; *Set order* lets you click your own order). One point
  per level from level 2 (read live from Client.txt), quest points with
  *+1 quest* / *−1 quest*. The tree numbers the next ten points, and on
  every level-up the status bar and a small always-on-top window name the
  point to take now; a slider lets you watch the tree grow from 0 points
  to the goal. The plan counts points, not what you actually took: once
  you have enough, it is complete and says whether your tree already is
  the goal or how many nodes still differ (listed under *Respec*). When GGG ships a new tree, trees and configurations from
  the old one stay viewable on the tree they were made on (read-only,
  marked e.g. "· 3.29.1").
  For each configuration you get the
  respec as a to-do list against your current tree (refund, allocate,
  change mastery, number of points and the gold it costs at your level)
  and what it gains and loses in
  stats. *Open in planner* shows any of them in the official planner.
  Everything is grouped by theme — defence, minions, offence, utility —
  with colours and symbols, a **totals** summary on top (all allocated
  nodes added up, the key values first), and *Within reach* is a table
  you can filter ("fire res"). The *Tree* tab draws the tree itself —
  zoom, drag, search — and shows a configuration's respec in green and
  red right on the tree, with the points used and the most your level
  allows (all 24 quest points, 23 if you helped a bandit). The
  background marks each class's area (red
  Strength, green Dexterity, blue Intelligence, striped for hybrids),
  with class and ascendancy names around the edge. Every class's
  ascendancies sit just outside its area (yours outlined in gold, with
  your allocated nodes). **Build
  configurations right in the picture:** click a node to allocate it
  with the shortest path, right-click to refund it (and whatever would
  be cut off), click a mastery to pick its effect (its tooltip lists them
  all). The tooltip tells you the cost first; changes stay a draft until you save them. Ctrl+C
  copies the name and ID of the node under the mouse (Ctrl+Shift+C with
  its stats); type an ID into the search to jump to that node.
- **Enlarged item view** (double-click an item): large icon and the full
  property and mod text without the compact detail panel's line
  clipping. Divination cards show their real artwork from GGG's own CDN
  instead of the generic icon the stash API returns for every card.
- **Dust column**: the Thaumaturgic Dust an item gives when Rog in
  Kingsmarch disenchants it. Uniques always, except maps and flasks, which
  he does not take; magic and rare items when the lines on them allow
  only one result — the API does not name modifier tiers, so PoE-VIEW2
  works out which modifiers fit. Otherwise, and for influenced or
  synthesised rares, the cell stays empty. Hover over it for the
  calculation; hide it under Settings → Columns.
- **Item value** via poe.ninja prices: a Value column (chaos or divine
  depending on magnitude) plus the total for the visible items in the
  status bar. The row tooltip and the item panel add the price per item
  for stacks. Covers currency, fragments, uniques (including 5- and
  6-link pricing), gems (matched exactly by level, quality, and
  corruption), divination cards, scarabs, essences, and fossils. Unknown
  prices stay empty rather than showing 0. The status bar also names how
  old the current price set is, so a genuinely cheap item is
  distinguishable from a stale price.
- **Copy for Path of Building**: right-clicking an item puts it on the
  clipboard in the game's own item text format, ready to paste into PoB.
  Aimed at stash items in particular — PoB imports characters by itself,
  but cannot reach your stash.
- **Find it in the game**: hovering anywhere on an item's row shows
  which stash tab it is in and a small picture of that tab's grid with
  the item marked (Mods and Prio keep their own tooltips) — or, for a character's items, the place in the
  inventory, the flask belt or the gear slot. Right-click → *Copy search
  text for the game* puts a search on the clipboard that finds exactly
  this item with the game's own stash search (Ctrl+F). Opening the tab in
  the game stays your click: no outside program may do that for you.
- **Configurable item lookups**: right-clicking an item can open it in
  reference sites you define yourself (name and a URL template). The
  template takes placeholders — `{name}`, `{unique}`, `{base}`,
  `{class}`, `{group}` (weapons, armours, accessories, flasks, jewels)
  and `{league}` — each with an optional style after a colon: `_`
  (`Chaos_Orb`), `-` (`chaos-orb`), `+` (`Chaos+Orb`), `lower`, and
  `json` for a search written as JSON in the address. For example
  `https://poe.ninja/poe1/economy/{league:lower}/unique-{group}/{unique:-}-{base:-}`
  opens a unique's own poe.ninja page (poe.ninja spells hardcore
  leagues differently; write those into the template by hand), and
  `https://www.pathofexile.com/trade/search/{league}?q={"query":{"name":"{unique:json}","type":"{base:json}"}}`
  opens the official trade site with the search filled in (the trade
  site needs you to be signed in there). If a placeholder has no value
  (`{unique}` on a rare item), the entry is left out of that item's
  menu. The older `{slug}` keeps working. Nothing is preconfigured — see
  [Data sources](#data-sources). Optionally (Settings → External Tools,
  off by default) the links open in a **compact Microsoft Edge window**
  next to PoE-VIEW2, without address bar or tabs. There is one such
  window; a new link replaces its page, and it stays where and how big
  you make it, or maximized on the same screen. It uses its own Edge profile, never signed in to your
  Microsoft account and without sync, so your normal Edge's add-ons and
  data stay out. *Set up add-ons…* next to the option opens that profile
  once in Microsoft's add-on store, for example to install an ad blocker
  there. PoE-VIEW2 can also add *Open link in this window*, *View
  picture* and *Back* (on selected text and on a picture you are viewing,
  where Edge has none) to that window's right-click menu, through a tiny extension of its own that can add menu
  entries and nothing else. Edge only keeps such an extension while
  *Developer mode* is on, so you switch that on once yourself, on
  `edge://extensions` in the window *Set up add-ons…* opens; Settings
  shows the steps.
- **Quick links**: once you have opened a site through the right-click
  menu, a button with its icon appears at the right end of the toolbar,
  next to the clock, and
  opens the site's front page (in the compact window, if it is on). One
  button per site, even with several entries for it. The icon is taken
  from what the compact Edge window has already stored, so PoE-VIEW2
  sends no request of its own; without it the button shows the site's
  first letter. An entry without `{slug}` is a **favourite**: it gets its
  button straight away, opens exactly its own address and stays out of
  the right-click menu.
  PoE-VIEW2 checks that Edge is installed before the option can be
  switched on.

### Mod collection

- **Every mod line the API shows you is collected** — from your stash
  tabs and your character inventories alike: how often seen, lowest and highest roll, on which item levels — kept apart
  by league (temporary leagues each get their own pot, the permanent
  ones share one) and by rarity, with corrupted items counted
  separately. The collection fills itself from the existing cache on
  first start and grows from then on without a single extra request. A
  sighting is one item passing through your hands; the same item fetched
  again on the next refresh does not count twice.
  The collection only learns what is identified at the moment GGG
  publishes it. The API sends no mods at all for an unidentified item,
  so anything you identify and sell before the next publication never
  reaches it.
- **A bar in front of every mod line** in the item panel: where this
  roll sits on the real tier ladder of that mod — full means the best
  roll the game can give — with the tier (`T1` gold, `T2` silver, `T3`
  bronze) behind the line. Where no ladder is known, the bar compares
  against the worst and best roll you have seen yourself. `✦` marks a
  mod seen for the first time. The worst roll still keeps a sliver at the
  left, and fixed steps such as +2/+3/+4 to gem levels fill the bar step
  by step.
- **Real tier ladders from game data**: PoE-VIEW2 downloads public game
  data (RePoE) in the background at start and builds the tier ladder of
  every prefix and suffix per item base — checked against a real stash:
  81 % of all tier-capable sightings have a proven ladder. Hybrid mods
  (e.g. "Fire and Lightning Resistances") are a known gap.
- **The album** (🧰 Extras → 📚 Mods): one card per mod, with a
  coloured edge and symbol for its theme, a row of tier slots (filled =
  rolled) and a golden frame for a complete set. Ghost cards show what
  the game can roll but you have never collected in the selected league;
  the score line reads "73 of 313 mods collected". The detail panel
  lists every league and rarity the mod was seen in and its full ladder
  — T1 at the top, unlock level, how often seen, your best roll, the
  missing tiers left empty. Search, kind/league/rarity filters, sorting
  by name, newest finds, most seen, most complete or most missing; a
  table view for serious searching; `⟳` reloads what the collection
  gained while the window was open. The album opens on the league you
  are viewing.
- **Base stats are collected too**: armour, evasion, energy shield,
  ward and block per armour type, physical and elemental damage, crit
  and attacks per second per weapon type — as cards of their own and
  with the same bar on the item panel.

### Levelling

- **Experience per hour** while a character is open, at no extra API
  request — level and experience already come with the response that
  loads the equipment. It is measured per area, over the time actually
  spent in there, so hideout time does not water it down and a break
  does not make it collapse. Once the number is older than a minute, it
  says so.
- **Pin a character** (right-click it → *Pin for leveling panel*): the
  panel then keeps showing that character while you browse stash tabs
  or other characters, and PoE-VIEW2 fetches it on every zone change, so
  its rate and graph keep running. A 📌 marks it in the list and next to
  its name in the panel; click that 📌 to unpin. The pin is remembered
  across restarts. Watched stack sizes then count in the pinned
  character's league; if that differs from the league selected at the
  top, its name stands above the list.
- **Good finds**: when a freshly identified magic or rare item lands in
  your inventory and is worth keeping at your level, its row turns
  magenta and the status bar says "★ Good find" with the reason. What
  counts comes from the priorities of its slot (below); for slots without
  a list PoE-VIEW2 works it out from what the character wears: life and
  resistances, the defence type of its armour, the damage type of its main
  skill, its weapon types. Links count too (an early 3- or 4-link, any 5-
  or 6-link). A really good find also plays a deep organ chord. While
  the game runs, the new finds also appear **side by side in a window
  over the game**, next to the life globe and above the flasks — each
  with its mods and tier bars, so one glance tells you which items to
  look at before you sell. It never takes the focus from the game and
  closes on a click or the next zone change; *Settings → Zone Refresh*
  switches it off. It shows over the game in windowed or windowed
  fullscreen mode, not in true fullscreen.
- **Priorities per slot**: double-click a character → *Priorities*. Each
  equipment slot has its own list, most important on top, with goals like
  "≥ 70 Life" or "≥ T3 Life". Flasks, jewels (abyss jewels included,
  cluster jewels not) and maps have a list too; the map list is about
  what a map gives — Item Quantity, Item Rarity, Pack Size, Atlas Drops.
  *Elemental Resistance* counts the strongest resistance mod, whatever the
  element (handy if you swap elements with Harvest); *Total Elemental
  Resistance* adds them all up. Drag to sort, double-click to change,
  right-click a mod line on any item to add it. Save the lists to a file
  (in Documents\PoE-VIEW2 unless you pick another folder)
  and load them again, to share them or to switch between your own
  templates: the page shows the name of the file, with a * once you
  change something. *Fill from build guide…* reads a pobb.in link or Path of Building
  code and takes the item set for your level, with the guide's values as
  goals. The item table then shows a *Prio* field
  per item for the character shown (or the pinned one, in its league):
  green for 2 priorities met, blue for 3, white for 4 or more, stronger
  the better the rolls. Sort by it, filter it (">=3"), hover to see what
  is missing. In the item details the bars of wanted mods take that
  colour.
- **Compared with what you wear**: next to a magic or rare item's name
  the item details say whether it would be an upgrade for the character
  shown (or the pinned one, in its league) — "★ Upgrade +19% vs equipped
  Eternal Burgonet · Life +28, Fire Resistance +41 · Int −11". Each
  priority counts its share of the goal, weighted by its place in the
  list; without a list, each wanted mod counts its share of the best value
  there is at the character's level. Crafted mods and implicits count, links do not,
  attributes are shown as a difference only. Two rings: the weaker one.
  Uniques are left out, as the item and as what you wear. The tooltip
  works through both items mod by mod.
- **Three-hour graph**: one bar per finished area, its width the time
  spent there. Gaps are real — no experience was made in them. Leaving a
  map and coming back puts both visits on one dark block showing the
  rate for the map as a whole, so the cost of the trip outside is
  visible. An area that cost experience on balance hangs below the line
  in red, capped at a quarter of the height so one death cannot squash
  the rest. A death inside a map shows as well: green above the line is
  what the area earned, red below it what the death cost (10 % of the
  level). A line across the graph marks your average rate and says which
  stretch it covers: it begins at your last level-up, or after a break of
  more than half an hour, whichever came later, ends with your last
  section once you have stopped playing for more than half an hour, and
  is drawn solid and green over exactly that stretch — dashed before it, where it is only a
  yardstick for the older bars. How long the stretch is stands next to
  the number. If you lost experience in that stretch, the line names two
  rates — "⌀ 85K net · 34M gross · 22 min": what you actually kept, and
  what came in while nothing went wrong. The distance between them is
  what dying costs you. The rate counts only the time you spent in areas that give
  experience: hideout, town and the hubs stay out of it, and every map
  since the last update counts, not just the one you left last. The graph
  survives a restart: measured sections are stored per account and drawn
  again next time, so closing the program does not empty it.
  An orange stripe under the time axis marks when GGG could not be
  reached (hover for the time and duration), so a bar that is wider than
  expected, or missing data, explains itself afterwards.
  **Time to the next level** stands under the rate ("⏱ Level 80 in
  ~2 h 34 min"), projected from your pace in the zone you are in — or,
  in your hideout or a town, the last combat zone before it — at that
  same area level, since the level penalty depends on it. Without such
  sections it uses your average. Hover over the line to see which rate
  it used.
  **Hover over a bar** to see what it was: the zone (with map tier and
  area level, or several zones with their times), when, how long in
  combat, the experience gained and the rate, the level penalty at that
  area level, deaths in that stretch, and for a map left and re-entered
  the total for the whole map. Loot is deliberately not in it — it is
  the one number that could not be told reliably. The bar the tooltip
  describes is marked with a light band over its whole time span, so
  even a bar only two pixels tall is easy to find.
- **The maps you ran before starting PoE-VIEW2** show up as well, drawn
  fainter than the measured ones. Their length comes from the game's own
  `Client.txt` and is exact; the experience gained while the program was
  closed is spread across them evenly, which is an estimate — hence the
  fainter bars. This needs the `Client.txt` watch, and it only happens
  when the last stored experience is still within the three-hour window;
  after a longer break the graph starts empty as before.
- **Death counter**: with the `Client.txt` watch enabled, the levelling
  panel counts the shown character's deaths of the last 24 hours
  ("☠ 4 deaths (24 h)") and the graph marks each death with a small red
  triangle at the top edge. A death in a map also splits its bar: green
  shows what you earned, red below the line what the death took (10 % of the
  level), so a good run and an expensive death no longer cancel each other out
  unseen. The count is read from the game's own log, so it
  survives restarts, and the rolling window means a session running past
  midnight keeps its count.
- **Watched stack sizes**: right-click any item and pick *Watch stack
  size* to put it in a table filling the right-hand side of the levelling
  panel. It adds up every
  loaded stash tab and character of the league, so a glance tells you how
  much Wild Crystallised Lifeforce you are sitting on. Items left in the
  map device are missing from the total: the official API does not
  expose that inventory. A `≥` marks a
  total that is still missing unloaded tabs. Drag a row to reorder the
  list; it keeps the order you gave it across restarts and is never
  re-sorted by amount. Every league has its own list; a new league starts
  with the one you changed last, Ruthless and other leagues kept apart.
- **Gem progress**: one narrow bar per socketed gem, its filled height
  the gem's **level**, coloured by the attribute it needs — the strip
  reads as a profile of the character, so the short bars are the gems
  lagging behind. A thin yellow line inside each bar is the progress
  towards the next level, and the translucent yellow block below it is
  what the gem gained since the program started — after a level-up it
  starts again from the bottom. Hovering a bar opens a table of all
  gems with the one under the mouse highlighted, and below it **what
  that gem's next level brings**: damage, mana cost, cooldown, the
  values that change, and the level and attributes it will require. If
  a gem is ready to level up but your character is too low for the next
  level, it says so. A solid bar in a vivid colour marks a finished
  gem (level 20, or 21 corrupted). A yellow cap means the opposite: the
  bar is full but the gem is below its maximum — gems never level up on
  their own, so that is character power waiting to be claimed.

### Staying up to date

- **Refresh modes** (toolbar dropdown), all on the same clock, computed
  from the rate limit GGG actually reports rather than a fixed number:
  *Auto* alternates between keeping the open view fresh and sweeping the
  rest of the stash, *Single* focuses only on the current selection,
  *Stash* cycles continuously through the whole league, and *Pause*
  stops all background requests. Auto additionally keeps a small reserve
  free so a manual click never waits. The character or tab whose items
  are on the right is marked in blue, and the status bar names what is
  being kept up to date.
- **Change highlighting** in the character view: rows that appeared or
  changed since the last refresh are highlighted, and items that
  disappeared stay visible for one cycle in grey and struck through. An
  item whose socketed gem just gained a level turns green instead of
  turquoise, so a gem-up is distinguishable at a glance from a genuinely
  new item.
- **Item history**: a collapsible panel below the table logs the last
  120 items that entered, left, or changed quantity in any character's
  inventory — a quick way to check what you just stashed, sold, or
  traded. Stack changes carry the difference, for example `53 (+3)`.
- **Optional zone-change trigger** (off by default): PoE-VIEW2 can watch
  the game's own `Client.txt` (read-only, path entered by you) and
  reload the open view as soon as the game reports a zone change, which
  is when GGG's API tends to publish new stash contents. **Tip:** back
  in town with a full inventory, select your character in PoE-VIEW2,
  identify the loot, then enter a new instance of the town (Ctrl-click
  the waypoint and pick a new instance) — that zone change publishes the
  identified items, and PoE-VIEW2 shows them right away. The toolbar
  shows the zone most recently detected this way, together with the
  monster level the game generated it at and — when the gap to your
  character level is wide enough to cost you — how much of the
  experience still arrives: `Chateau (Lv 68 · 14% XP)`. The penalty is
  the community's formula, not our own measurement, and it is marked as
  an estimate wherever it appears.
- **Optional `/kills` reminder** (off by default, *Settings > Zone
  Refresh*): on entering a new combat zone — not on returning to the
  same map through a portal — a short gong sounds and a small window at
  the top of the game's screen asks you to type `/kills` in chat. It does not take the
  keyboard away from the game, and closes itself once the answer shows
  up in `Client.txt`, or after 30 seconds — it says so — or when you
  click **Skip** (just passing through, or walked in by mistake); the
  click leaves the game its focus. Every answer is written to `kills-log.csv` in the
  log folder, with the difference to the previous one and the combat
  zones in between. The window sits above the game in windowed or
  windowed-fullscreen mode, not in exclusive fullscreen.
  If you start PoE-VIEW2 while already inside a map, you get the same
  gong with a yellow frame that disappears after three seconds — your
  call whether to take a reading for that run.
  **Labyrinth and Delve speedruns:** in the Aspirants' Plaza and at the
  base of the Azurite Mine the window comes once, with a **Speedrun**
  tick. Ticked, the chambers and nodes stay quiet until you leave; the
  kills in between are split over your Labyrinth runs (a row of their
  own, per difficulty) or Delve nodes in the Zones window. Untick it to
  be reminded in every chamber or node. Farming the **Blood Aqueduct**
  works the same way: one window in the first instance, then quiet until
  you enter another combat zone.
  **GO >> button** (per session): tick it in the gong window or in
  *Settings > Zone Refresh*, and from then on a green **GO >>** button
  appears under the mouse with each gong — one click sends `/kills` to
  the game. In act zones only until your character has finished the
  campaign — recognised by a visit to Karui Shores, the epilogue town —
  except the Blood Aqueduct; in maps and everything else always. Moving the mouse more than a few pixels
  removes it. It is never remembered: each session is your own decision.
  Like the Delve ring, the click is yours and sends exactly one chat
  command, as GGG's rules allow.
- **Offline mode**: during GGG maintenance or a lost connection, the
  app shows the last known state from the cache, clearly marked as such
  (📴), with a red bar above the item list that says since when GGG has
  not answered and how old the list is. A dot in the status bar carries the same information at a
  glance: green while the API answers, red during an outage, grey before
  anything has been requested. It returns to green on its own as soon as
  a request succeeds.
- **Startup window**: while PoE-VIEW2 loads your saved data, a small
  window shows which step it is on ("Loading saved data…", "Building
  window…") with a ten-segment bar that fills as each step progresses. With a large cache the start takes a few seconds; the
  window tells you the double-click arrived.
- **The league you were in comes back**: PoE-VIEW2 starts in the league
  you last selected, not in whichever one holds the most items.
- **Separate cache per account**: every GGG account keeps its own local
  data, so switching accounts never mixes up stash trees, items, or
  characters. Nothing is deleted in the process — each account keeps its
  own state, including when you switch back.
- **New release notice**: at startup the .exe asks GitHub once whether
  a newer version exists, and if so shows a link to the release page at
  the right end of the status bar. Nothing is downloaded or installed
  automatically — you click, you decide. The answer is kept for six
  hours; without a network connection nothing appears. Switch it off
  under Settings → Updates. Running from source never checks.
- **Rate-limit dashboard** with rules, current usage, and active locks.
- **Raw data viewer** per stash tab, showing the unmodified API
  response.
- **PoE2 raw data** (account menu): asks GGG's API for the PoE2 realm
  and shows the answer as plain text. It asks the same question three
  times — without a realm, with `poe2`, and with a made-up value — and
  writes the verdict above the raw data, so the tool cannot mistake a
  PoE1 answer for a PoE2 one. Measured result so far: **GGG ignores the
  `realm` parameter.** All three answers are byte-for-byte identical
  PoE1 data, the invented realm included, so whether an account has PoE2
  characters cannot be determined this way. PoE-VIEW2 reads Path of
  Exile 1 only.

### Extras

Windows for looking things up, behind the **🧰 Extras** button in the
toolbar. The mod album is described under
[Mod collection](#mod-collection); the other three need no API at all —
they read Path of Exile's own `Client.txt`.

- **Zone table** (🧰 Extras → 🗺 Zones): every zone you have ever
  entered, with the monster level the game generated it at — grouped
  into story, maps, side areas, labyrinth, delve, special areas and the
  places without monsters, and exportable as CSV. It is built from Path
  of Exile's own `Client.txt`, which names the area level on every single
  zone entry, and it keeps what it has seen even after the game
  truncates that log. Columns: group, map tier, monster level, the
  share of experience you get there at your current level, visits, entries, deaths, monsters, XP/h, the average time per visit and when
  you were last there.
  **Monsters** is the number killed per visit, worked out from the
  game's own `/kills` answers in that log: the pace between two readings
  with exactly one map in between, times the average time per visit; for
  Labyrinth and Delve speedruns, the kills per run or node. It fills in
  as you use `/kills` — including any readings you took before
  installing PoE-VIEW2.
  **XP/h** is what your character would earn there *now*: the pace
  measured before the level penalty, times today's penalty, so it stays
  right as you level up. It fills in from now on, from publications that
  cover one zone (a detour of under 30 seconds into another is fine),
  and shows once at least half of your time there is measured — the
  tooltip says how much is. The **monster level** cell is shaded by how
  much experience you still get there: green at 100 %, yellow from 50 %,
  red below. **Hover anywhere on a row** for the details: every level
  seen, the experience you still get, and how long the rates were
  measured.
  **A visit is one map**, however often you went in and out of it:
  walking to a vendor and back through the portal is still the same
  visit. The game writes a seed for every area it generates, and the
  same map keeps its seed across returns. **Entries** counts every time
  you went in, so many entries per visit mean many trips out and back.
  Hideouts and towns count every entry as a visit.
  **Updates itself** on every zone change while it is open, keeping your
  filters, expanded zones and scroll position; there is a ⟳ Refresh
  button too.
  **Atlas** says `done` for every map of this season's atlas that gave
  you an atlas point and `open` for the rest; atlas maps you have never
  entered in that league show up as grey rows with their tier (not in
  Ruthless, whose tiers differ), and the counter above the
  table reads e.g. "atlas 64/100", the same number as the atlas in game.
  Filter the column for `open` to see just the maps you still need.
  Read from `Client.txt`, per league, for leagues with at least one
  atlas point.
  **Expand a zone** to see one row per monster level, each with its own
  visits, deaths and average time. A zone does not have a tier — a visit
  does: maps are numbered items ("Map (Tier 4)") that send you to a map
  of that tier *or lower*, so the same zone shows up at several levels,
  and averaging across them mixes a tier 1 run with a tier 9 one.
  **Separated by league**, because the atlas is rebuilt every season
  (across the last switch, 44 of 233 areas changed level) and the
  leagues of one season differ in content. Starts on the league you
  played most recently.
  **Filter fields right under the column names**: type `>=70`, `<45`,
  `=Cells` or any substring and the table filters as you type, with the
  same completion over the column's values as the item list.
- **Labyrinth best times**: when Izaro falls, a window shows your time,
  your last 10 runs and your three fastest for that difficulty, with the
  time of day in large print — these runs go by fast. Read from
  `Client.txt`, so your earlier runs are already in it; **🧰 Extras → 🏆 Lab**
  opens the list at any time. An optional stopwatch shows the
  running time during a run (*Settings > Zone Refresh*). Moving on to
  the next chamber briefly shows how long the last one took against your
  best in that chamber.
- **Delve window** (🧰 Extras → ⛏ Delve), built to find the depth
  that pays best for your character: easy enough to clear without dying,
  deep enough for good experience.
  **One line per node** of your trips into the Azurite Mine in the league
  you are playing (every league has its own mine; earlier leagues stay
  selectable under *League*, mini map included): depth, monster level,
  time, kills, the Azurite it brought, XP, XP per hour and Sulphite. A
  symbol in front of a node says what its name gives away: ♛ city boss,
  ⚔ boss, ◆ Azurite, ✦ fossils; hover for the boss. "All events" shows the
  raw data instead: areas loaded, deaths, vendor stops, `/kills` and XP.
  Earlier trips come from `Client.txt`; XP is recorded while PoE-VIEW2 is
  running.
  **Tiles** at the top sum up the trip: time in the mine, XP per hour,
  Sulphite spent, deaths and the best depth for your level, next to your
  last read stock of flares and dynamite (yellow when not full, red below
  half).
  **Graphs**: the depth of every node against the range that paid best at
  your level back then (experience per monster after the level penalty,
  against its life — it does not know your build), XP per hour by depth
  from your own nodes, and more: XP per hour, XP per Sulphite, kills and
  minutes per node, areas per hour, depth per hour. CSV export included.
  **The ring** (experimental): hold a key of your choice over a node on
  the Subterranean Chart and double-click it. Pressing the key takes one
  picture of the game and reads your Sulphite, Azurite, flares, dynamite,
  the node's name, depth and cost and the paths you have walked; a tick
  or a cross right of the ring shows at once whether your flares and
  dynamite are enough for that node. The first click records the node,
  the second starts the delve. With flares or dynamite short for the trip the
  ring turns red and holds the second click back — how much may be
  missing depends on how long the trip is, worked out from the node's cost
  and depth (short: two flares and one dynamite, medium: one of each,
  long: nothing). One key press is one picture, as
  GGG's rules allow; the picture never leaves your computer. So far tried
  at 2560×1440 with the English game client only.
  **Mini map** at the right edge: your own mine, grown from the ring's
  pictures, with depth and monster level; the greener the ground, the more
  experience that depth promises at your level. Each league's mine is
  its own file; to start one over, close PoE-VIEW2 and delete
  `delve-map-<account>-<league>.json` in the data folder.
  Without the ring, type your Sulphite and depth under **Add reading…**:
  two readings in one trip show how much XP each Sulphite brought.
  Right-click the graph or the mini map to **save it as a picture** (PNG,
  in Documents\PoE-VIEW2 unless you pick another folder).

Below a line in the same menu sit the **optional extras**. Each can be
switched off under **Settings → Extras**; it then disappears from the
menu and stops running. Extras can also be separate downloads: put the
`.pvx` file into the folder that **Open extras folder** on the same tab
opens and restart PoE-VIEW2. It asks once per file before running anything
from it, and it never downloads extras by itself.

- **Atlas** (🧰 Extras → 🧭 Atlas): your atlas as a picture — every map
  at its place with the lines between them and its tier, green when it
  gave you an atlas point, yellow when you entered it without one, hollow
  when it is still open, with the count above ("Atlas 64/100"). The
  unique maps, guardians, bosses and league areas are drawn too, as
  diamonds, filled once you entered them this season. Hover a map for
  its visits, deaths, average time and XP per hour; mouse wheel zooms,
  dragging moves, right-click saves the whole atlas as a picture 4000
  pixels wide, whatever the window shows. Every league keeps its
  own atlas, earlier ones included: each atlas point is stored with the
  league it came in, so it survives the game truncating `Client.txt` and
  the end of the season. Map positions and lines come from the atlas
  page of [poedb.tw](https://poedb.tw/us/Atlas_of_Worlds), written into
  PoE-VIEW2 once per season (the picture there is not used).
- **Kingsmarch** (🧰 Extras → ⚓ Kingsmarch): how much Thaumaturgic
  Dust your uniques give when Rog disenchants them. One line per unique
  of the league you are playing in, or of another one chosen from the
  list above the table — loaded stash tabs and character
  inventories, not what a character wears — with item level, quality,
  dust, price, dust per chaos, dust per inventory slot, how many copies
  you have and where it lies. The cheapest dust is on top; every column
  sorts and filters (`<=5` under *Value*). Select rows to add up their
  dust, price and slots (Rog's window holds 120). Legacy versions are
  marked: the price shown is that of the current version, and
  disenchanting cannot be undone. Right-click copies the search text for
  the game's stash search. Item level, quality, influences and corrupted
  implicits are counted in. Magic and rare items are not in this window;
  their dust is in the *Dust* column of the item table. The
  value per unique comes from
  [poedb.tw](https://poedb.tw/us/Kingsmarch), written into PoE-VIEW2 once
  per season.
  The *Recruits* tab tells you which of Raulf's workers are worth their
  wage. Open his Recruitment window and press the key (`^` unless you
  choose another): PoE-VIEW2 takes one picture, reads his list and your own
  workers beside it, and writes
  next to each worker what they are best used for and what the same amount
  of work costs with them, a higher rank counted as more work. Choose a
  minimum rank per job, or that you do not need it. In the *Workers* window
  of a station the same key marks in green who belongs there. Each note
  repeats the wage it read and, for miners, smelters and farmers, says how
  much they make per hour and what 1,000 bars, ore or crops cost in wages.
  Workers without work cost nothing, so your own get an order per job: who
  does the same work for the least gold comes first, and whoever is clearly
  dearer should stay idle. For a new worker it says how much gold they save
  against your cheapest and after how many hours of work the cost of hiring
  is back. The *Your workers* tab lists everyone you have hired, as far
  as you have read them, with wage, output and where they were last seen;
  whoever left disappears once the rest of the list has been read again.
  Every worker read is remembered per league; from the sixth with the same job on you see how
  many were more expensive, and as long as you have nobody for that job, the
  cheapest quarter gets a green frame. The
  notes disappear with your next click. The game must run in windowed or
  windowed-fullscreen mode; so far this has been tried at
  2560×1440 only.
- **Client log** (🧰 Extras → 📜 Client log): Path of Exile's
  `Client.txt` as one table, newest line first — zone changes, deaths,
  level-ups, /kills, atlas points, trades, whispers, NPC lines and
  system messages, each in its own colour. Tick boxes show and hide each
  type (technical lines start hidden); the search jumps to the newest
  matching line, Enter to the next older one, Shift+Enter back. It
  follows the file live without moving what you are reading. It only
  reads; nothing from the log is stored.

## Data sources

PoE-VIEW2 contacts these hosts, and no others:

- **`www.pathofexile.com`** — GGG's sign-in page and token exchange
  (the login itself).
- **`api.pathofexile.com`** — the official GGG API: characters, stash
  tabs, and items.
- **`web.poecdn.com`** — GGG's own CDN, for item icons and divination
  card artwork.
- **`poe.ninja`** — for the optional price display (roughly 1.2 MB per
  league, cached for up to 6 hours). Prices are unofficial community
  data. Note that SSF leagues are not tracked there at all: without
  player trading there is no market activity to derive prices from, so
  the Value column stays empty in those leagues.
- **`repoe-fork.github.io`** — the public RePoE export of the game's
  mod tables (`mods`, `stat_translations`, `base_items`,
  `crafting_bench_options`, about 30 MB), for the real tier ladders in the
  mod collection and the dust of magic and rare items, and the gem data
  (`gems.min.json`, about 14 MB) for what a gem's next level brings.
  Downloaded at start and cached for seven days. The data itself belongs to Grinding Gear
  Games; it is fetched at runtime and never shipped with PoE-VIEW2.
- **`raw.githubusercontent.com`** — GGG's own `skilltree-export`, the
  passive tree data (normal and Ruthless) for the tree window and the
  character sheet; and Path of Building's unique item data (about
  1 MB), which lists every unique's older versions, for recognising
  legacy uniques. Both downloaded at start and cached for seven days.
  Path of Building marks that item data as belonging to Grinding Gear
  Games; it is fetched at runtime and never shipped with PoE-VIEW2.
- **`api.github.com`** — one request at startup, to see whether a newer
  PoE-VIEW2 release exists (the .exe only; kept for six hours, can be
  switched off under Settings → Updates). It sends nothing about you or
  your account. When GGG ships a new passive tree, one more request
  reads the name of the tree version it replaces.
- **`pobb.in`** and **`pastebin.com`** — only when you paste a build
  link of theirs (passive tree import, *Fill from build guide…*), to
  read the Path of Building code behind it.

The list of this season's atlas maps and their tiers (the *Atlas* column
of the zone table), and the positions and lines of the atlas picture, are
not downloaded: they are written into PoE-VIEW2, taken from the atlas
page of [poedb.tw](https://poedb.tw/us/Atlas_of_Worlds), one set per
season. The same goes for the dust values of the uniques, taken from its
[Kingsmarch page](https://poedb.tw/us/Kingsmarch).

Beyond that, the item lookups in the right-click menu are **empty out of
the box**. PoE-VIEW2 deliberately ships without any preconfigured
reference site, so it never opens a third-party page on its own. If you
add an entry in the settings dialog, that is your own decision — please
check that the site's operator is fine with being opened this way. The
compact Edge window shows the page exactly as the site serves it,
nothing is hidden or changed. The quick-link icons are read from that
window's own Edge profile, not downloaded.

Two features look at the game's screen, the Delve ring and the list of
recruits in Kingsmarch: one picture per key press, read on your computer.
The ring uses the text recognition built into Windows, the recruits only
comparisons with small stored shapes. The numbers in a node's tooltip are checked a second
time against the digits of the game's own typeface, Fontin by Jos
Buivenga ([exljbris](https://www.exljbris.com)); PoE-VIEW2 carries only
small digit shapes drawn from it, not the font. The picture is never sent anywhere; only pictures
that could not be read completely (for recruits also those showing rank
V, which has rarely been seen so far) are kept, the last 20 of
each kind in the log folder, so a reading error can be traced.

## Download (Windows, no Python required)

The [releases page](https://github.com/peterm2024/PoE-VIEW2/releases)
provides a ready-to-run `PoE-VIEW2.exe` for every version. Download and
run it — no installation or configuration needed. On first launch,
clicking "Log in" opens the GGG sign-in flow in your browser.

Windows SmartScreen warns about an "unknown publisher" for unsigned
applications. This affects any application without code signing and
can be confirmed via "More info" and "Run anyway".

The GGG sign-in page carries a warning of its own, and two things on it
look more alarming than they are. It asks you to authorize
**PoE-VIEW**, without the "2" — that is this tool, under the client name
it inherited from its LabVIEW predecessor (see the top of this page).
Below the permission list sits a red box saying GGG cannot verify that
the request came from PoE-VIEW. Every application without a client
secret gets that box: a desktop program cannot keep a secret, since it
would ship inside the `.exe` where anyone could read it, so GGG has no
way to prove the request came from this program rather than from
something that copied the client ID. It says nothing about your
particular login going wrong; PKCE and a state parameter are what
protect the login itself in transit.

The permissions the page lists are all read-only: your account name,
your profile, your leagues, your characters including their inventories
and passive trees, and your stashes. The API offers this tool no way to
change anything on your account.

Everything the program stores lives in `%LOCALAPPDATA%\PoE-VIEW2`. Its
`cache` folder holds only what can be downloaded again: item pictures, mod
and gem data, the current passive tree, prices, and the browser profile of
the lookup window. With PoE-VIEW2 closed you can delete `cache` at any
time or leave it out of a backup; the only things lost are sign-ins and
add-ons you set up in the lookup window. Everything next to it is your own
data and does not come back.

## Tech stack

- Python 3.12+, [PySide6](https://doc.qt.io/qtforpython/) (GUI),
  [httpx](https://www.python-httpx.org/) (HTTP),
  [pydantic v2](https://docs.pydantic.dev/) (data models),
  [keyring](https://pypi.org/project/keyring/) (token storage),
  Windows' built-in text recognition via
  [winrt](https://pypi.org/project/winrt-Windows.Media.Ocr/) (Delve ring)
- OAuth2 with PKCE against the official GGG API (no client secret
  required)

## Setup from source

```bash
git clone https://github.com/peterm2024/PoE-VIEW2.git
cd PoE-VIEW2
python -m venv .venv
.venv\Scripts\activate          # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-ocr.txt   # optional, Windows: the Delve ring
python main.py
```

`requirements-lock.txt` pins the exact versions that go into the release
.exe (`pip install -r requirements-lock.txt` to get the same). GitHub
checks them for known vulnerabilities every day (badge above), and
Dependabot proposes updates.

A `.env` file is not required; the client ID and contact address have
working defaults. If you fork PoE-VIEW2 and distribute it yourself, you
should override both (`.env.example` serves as a template):

- **`POE_CLIENT_ID`** — defaults to `poeview`, a public client ID
  registered with GGG. You can register your own at
  <https://www.pathofexile.com/developer/docs/authorization>; the
  redirect port `64338` must then match the redirect URI registered
  there.
- **`POE_CONTACT_EMAIL`** — the contact address sent in the User-Agent
  header. Per the [GGG documentation](https://www.pathofexile.com/developer/docs),
  it identifies the application, not the individual user, and should
  point to your own address if you distribute your own build.

On first launch, the login button opens the default browser for the
GGG sign-in. After that, the session stays valid until the token
expires; GGG determines the token's lifetime.

To build your own `.exe`, see [RELEASING.md](RELEASING.md).

## Tests

```bash
pytest                      # one process, about eight minutes
python tools/run_tests.py   # the same tests in parallel, about two
```

The test suite covers data models, the API client, the rate limiter,
the worker, and the UI logic. It requires no network access.

## Documentation

- [CHANGELOG.md](CHANGELOG.md) — changes per version.
- [docs/ARCHITEKTUR.md](docs/ARCHITEKTUR.md) — application structure
  and the reasoning behind design decisions (in German).
- [docs/api-notes/ggg-api.md](docs/api-notes/ggg-api.md) — observed
  behavior of the GGG API, including deviations from the official
  documentation (in German).
- [docs/api-notes/poe-verhalten.md](docs/api-notes/poe-verhalten.md) —
  how the game and GGG's servers behave over time, measured rather than
  assumed: when the API publishes new data, what `Client.txt` contains,
  how socketed gems gain experience, and what turned out to be wrong
  along the way (in English).
- [FALLSTRICKE_UND_WORKAROUNDS.md](FALLSTRICKE_UND_WORKAROUNDS.md) —
  solved technical hurdles with cause and fix (in German).

## Status

PoE-VIEW2 is in daily use. Login, stash and character views, search,
filters, CSV export, refresh modes, price display, levelling display,
the mod collection with its album, the zone table, the passive tree
window, priorities per slot, the Labyrinth and Delve windows, the atlas
picture and offline mode all work; the Delve ring is still experimental. The project is
developed by a single person
and makes no claim to completeness compared to the official PoE website.
Bug reports and pull requests are welcome. If the program ever closes on
its own, `logs\crash.log` in `%LOCALAPPDATA%\PoE-VIEW2` records what it
was doing at that moment — please attach it to the report.

## License

[MIT](LICENSE)

## Disclaimer

This product isn't affiliated with or endorsed by **Grinding Gear Games**
in any way. It is likewise not affiliated with or endorsed by
**poe.ninja**, whose publicly available price data the optional value
display builds on.
