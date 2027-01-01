# Observed behaviour of Path of Exile

This file collects how **the game and GGG's servers behave over time** —
not how the API is shaped (that is [ggg-api.md](ggg-api.md)), and not why
PoE-VIEW2 solves something the way it does (that is
[ARCHITEKTUR.md](../ARCHITEKTUR.md)).

**In English, unlike the rest of the project documentation** (Peter,
2026-08-12). The measurements here are useful to anyone writing against
GGG's API, and the forum post links to this file; German would put a
wall in front of exactly the people it might help.

**Why keep it separate?** Because this class of knowledge ages
differently and is proven differently. You look at a JSON structure once
and you know it. Whether GGG publishes a character's experience
immediately or only on a zone change can only be established by
measuring over hours — and whoever has not measured it is guessing.
Building the XP/h display produced three wrong assumptions in a single
evening, every one of them plausible (§ *Disproven*).

**Rules for entries here:**

1. Observations only. Every entry says **what it was measured against**.
2. What could not be confirmed goes under *Unconfirmed* — not left out,
   or it will be guessed at again next time.
3. What turned out to be wrong goes under *Disproven* and is not
   deleted. A plausible wrong assumption comes back otherwise.
4. Numbers carry a date. Behaviour can change with a league.
5. **Say where it comes from.** Entries marked **[wiki]** are also
   documented publicly and carry a link; the note then says what our own
   numbers add. Everything else we measured because we could not find it
   written down — which is not the same as it not existing.

Measuring tools behind all of this: PoE's own `Client.txt` (zone
changes, trading, identifying), the application log
(`%LOCALAPPDATA%\PoE-VIEW2\logs\poe-view2.log`, carrying one line per
experience publication since 2026-08-11) and the gem XP recording
(ARCHITEKTUR.md §4.35).

---

## 1. When does the API deliver new data?

**The API shows new data essentially only after a zone change.** Asking
more often buys nothing — in a 27-minute window without a zone change
PoE-VIEW2 asked about a hundred times and got something new **once**
(2026-08-10).

Across 91 logged inventory changes (2026-08-07 to -10):

| Distance from the last zone change | Share |
|---|---|
| 0–5 s | 62 % |
| 6–30 s | 1 % |
| 31–120 s | 12 % |
| 2–10 min | 20 % |
| more than 10 min | 5 % |

The late cases are genuine stragglers: the server does publish without a
zone change eventually, but unpredictably (once +26 items after 1803
seconds and 113 requests).

**Experience only appears once a zone is left.** In every case logged so
far, an experience publication landed 1–3 seconds after a zone change.
If you want to know how much experience the current map has produced so
far, the API cannot tell you — outside the game that number does not
exist yet.

**A zone without a gain produces no publication at all.** Going from
hideout into a map does not change the experience, so there is nothing
to report. Practical consequence: every experience publication belongs
to exactly one zone in which something happened — the one just left.

### Where the loot appears is not where it dropped

Re-counted on a larger sample in 2026-09 (287 logged inventory changes
across four log files), the picture from the 91 above holds:

| Distance from the last zone change | All changes | Gains only |
|---|---|---|
| simultaneous (0 s) | 66 % | 62 % |
| within 60 s | 78 % | 74 % |
| within 300 s | 89 % | 83 % |

The new part is the zone *name*. Of the 108 gains that arrived within
15 seconds of a zone change, **95 landed in a hideout** and seven in
Sarn — because the publication is triggered by leaving the map, and by
then the character is already somewhere else. Loot almost never shows up
in the zone that produced it.

The same event seen from the other side: entering a map right after
stash use publishes a gain too, and that one is not loot at all. Both
cases follow one rule — *a publication shortly after a zone change
describes the zone just left* — which is the same rule experience
already obeys (above).

A real sequence from the log, the whole cycle in four lines:

```
14:07:20  +13 items   0s after entering Backstreet Hideout   ← the map paid out
14:08:00  -13 items   0s after entering Chateau              ← dumped into the stash
14:11:37  +14 items   0s after entering Backstreet Hideout
14:20:50  -14 items   0s after entering Chateau
```

### The Azurite Mine (Delve) is a blind spot

Travelling back to the vendor in Delve produces **no** entry in
`Client.txt`. Measured on 2026-08-10: between 21:21:41 and 21:49:26
there is not a single `You have entered` line for 27 minutes, while
eight vendor events occurred in that time. Anyone using the zone change
as their only trigger is blind there.

The blind spot covers **only the vendor area**, though: a portal within
the mine does write `You have entered Azurite Mine` and triggers
everything downstream (2026-08-11, 22:59:11 — new data 0.3 seconds
later).

**Counted across the whole log (2026-09-27).** The footprint of an
invisible vendor trip is a vendor event with no zone line around it, so
it can be counted: of 228 Azurite Mine stays, **58 (25 %) contain vendor
events in the middle**, 158 events in total. Of 1119 map stays, **zero**
do — in a map you cannot reach a vendor without a zone change, in the
mine you can. The trips also show up in the clock: the median mine stay
with a vendor event inside runs 5.8 minutes against 2.5 minutes without.

Two consequences for anything that measures per zone: a Delve stay's
duration silently includes the shopping, and items that appear during
one may have been bought rather than found. Neither can be subtracted
away — the log does not say what happened. They can be *marked*, which
is what the loot record does (§4.56.6, column `vendor_events`).

**What a mine entry actually is.** Not a node — a *load event*. Delve is
a chain of nodes, and moving to a directly adjacent one does not reload:
several nodes live inside one generated area. A new area is generated
when you pick a node that is not the direct neighbour, and sometimes on
its own while travelling, apparently once an internal size is exceeded
(player report, 2026-09-27). So of 228 mine entries, 186 follow another
with a new instance id — those are loads, not nodes, and how many nodes
sit inside one of them the log does not say. The recorded area level is
the depth at load time; whatever was delved onward inside that chunk
carries the same number.

**The number in the log is the monster level, not the depth**, and the
two drift apart. Read off the in-game Subterranean Chart:

| Delve depth | Monster level |
|---|---|
| 0 (the base) | 34 |
| 24 | 57 |
| 53 | 72 |
| 62 | 74 |

The full table is on the PoE wiki [wiki] (Cargo table
`delve_level_scaling`); it agrees with every row above. The level stops at
83 from depth 145 on, below that only life and damage keep growing.

The chart's tooltip is also the only place that names a node's Sulphite
cost (2026-12-20: 217 for one at depth 62).

23 levels over the first 24 depths, 15 more over the next 29 — the curve
flattens, so deeper down several depths share one monster level. That
shows in the log: of 149 consecutive load pairs inside the mine, 52 %
carry the *same* level as the one before. **The depth appears nowhere in
`Client.txt`** and cannot be recovered from the level.

**Level 34 is not a depth, it is the mine entrance.** The game says so
outright — standing at the base, the info panel reads `Azurite Mine ·
Monster Level: 34 · Delve Depth: 0`. That is where Niko, the Voltaxic
Generator, the Subterranean Chart and the mine's **only waypoint** are;
individual nodes are picked from the chart, not travelled to, so anyone
entering the mine from outside arrives here.

The log agrees on all four counts: entered from a hideout or a town in
42 of 44 cases while all 184 entries at other levels come from inside
the mine; median stay 21 seconds against 256; nobody ever died there (0
deaths against 14); and it is the lowest level the mine ever reports.
Anything counting Delve content should keep it apart — it is a vendor
camp with the area id of a mine.

### Vendors: neither identifying nor selling publishes reliably

| Event | New data available |
|---|---|
| `N Items identified` | in 2 of 30 cases within seconds, otherwise not |
| `Trade accepted` | never immediately; measured 17 s, 32 s, 57 s or only at the next zone change |

Evaluated across two play sessions (2026-08-10 and -11, 30 events, each
of which demonstrably triggered an immediate request): seven times new
data was there within six seconds — but **five** of those seven fell 2–4
seconds behind a zone change into the hideout, where the zone change is
at least as good an explanation. That leaves two clean cases, both on
2026-08-10 and within six minutes of each other.

That is inside the range GGG's spontaneous late publications produce
anyway (see the distribution table above). **As an effect of identifying
it is not demonstrable.** Peter suspected this first, from observation
(2026-08-12): "I identified my items at the vendor, but they still show
as unidentified — maybe only returning to base triggers it, and what we
have seen so far was coincidence, or a favourable moment."

### Forcing a publication after identifying: change the instance

Peter found the way round it (2026-10-04): re-entering the hideout as a
**new instance** (Ctrl+click on the waypoint, "New") publishes at once.
`/hideout` while already in the hideout does nothing — there is no zone
change. A round trip through another zone with its own chat command
(`/menagerie`, then `/hideout`) works too, at the cost of a second
loading screen.

Both measured the same day, PoE-VIEW2 requesting the character within a
second of each log line:

```
12:06:46.2  7 Items identified        request 0.3 s later: nothing changed
12:06:52.2  entered Backstreet Hideout (re-port, hideout to hideout)
            request 0.34 s later: all 7 items identified

12:28:21.4  1 Item identified         request 0.3 s later: nothing changed
12:28:38.3  entered The Menagerie
            request 0.35 s later: the item identified
```

So the trigger is the instance change, not the zone: hideout to a new
hideout counts. Two cases, both clean (no other zone change within 16 s).
Whoever wants a hotkey for it: one key per chat command — GGG's rule is
one server action per key press.

---

## 2. `Client.txt` as an event source

Merely reading this text file is permitted by GGG (unlike reading the
running client's memory — that would be a ban risk and is out of the
question).

Counted in a real file with 81,639 lines (2026-08-10):

| Line | Count | Meaning |
|---|---|---|
| `: You have entered <zone>.` | 3829 | zone change |
| `: Trade accepted.` | 1028 | selling to an NPC **and** player trading |
| `: N Items identified` | 821 | plural |
| `: 1 Item identified` | 78 | its own spelling, easy to miss |
| `: Trade cancelled.` | 60 | nothing changed |
| `: You have killed N.N monsters.` | 204 | |
| `: You have received an Atlas Skill Point.` | 146 | |
| `: <character> (<class>) is now level N` | several | level up |
| `: Reached level N in H:MM:SS` | 73 | with play time |
| `: You have received a Passive Skill Point.` | 41 | |
| `: Your Stash Tab with the Unique Affinity does not have enough space for this item.` | 31 | |
| `: Item on cursor destroyed.` | 27 | |

Format of a line:
`2026/08/01 21:44:37 15181671 cffb0658 [INFO Client 18604] : You have entered The Coast.`

**A few lines before every zone entry sits the instance identity**, and
it is the only way to tell "back into the same map" from "the next map
of the same name" — the `You have entered` line reads identically for
both. Measured 2026-08-13, one map left and re-entered after a selling
trip:

```
17:23:10 Client-Safe Instance ID = 2308728564
17:23:10 Generating level 80 area "MapWorldsBrambleValley" with seed 711400918
17:23:11 : You have entered Bramble Valley.
        ... six minutes of map, then out to the hideout and back ...
17:30:09 Client-Safe Instance ID = 2308728564      <- the same
17:30:09 Generating level 80 area "MapWorldsBrambleValley" with seed 711400918
17:30:10 : You have entered Bramble Valley.
```

The hideout in between carried a different id (3117141110), and the
area name plus seed repeat the identity. Note these are `[DEBUG]` lines,
unlike the `[INFO]` zone line — anything relying on them needs to work
without them too.

**To count maps, use the seed, not the instance id** (measured
2026-10-01 over the full log, 12.04.–01.10.). The seed stays the same
across every return into one map — the longest span was 140 minutes —
while the instance id changes within the same map: 483 ids for 360
maps, 407 changes, only 49 of them with a death in between. So the
example above, where both repeat, is the lucky case.

| | entries | distinct seeds | distinct instance ids |
|---|---|---|---|
| Maps (`MapWorlds…`) | 1,132 | 360 | 483 |
| Azurite Mine (`Delve_Main`) | 229 | 229 | 229 |
| Hideout | 944 | — (always seed 1) | 829 |

Hideouts and towns always carry **seed 1**, the only seed that recurs
over more than six hours (13 areas). The Azurite Mine gets a fresh seed
on every load. Only 81 of the 360 maps were played in one go; a typical
map is entered two to four times, one was entered 13 times.

Not in the file: anything about experience points below a level up,
loot, currency, or the contents of the stash.

---

## 3. Character experience

- `character.experience` is the **cumulative total**, not the progress
  within the current level. Observed magnitudes: level 87 ≈ 1.63
  billion, level 89 ≈ 1.80 billion.
- It arrives **in bursts**: over one hour of play (231 sample points,
  2026-08-10) only **8 of 230** steps had any gain at all, spaced from
  one and a half to seventeen minutes apart.
- Magnitude for an established level 89 character: 40–163 million XP/h
  depending on the zone, measured over the time spent in that zone
  (2026-08-11). A trial or a short town run sits well below a full map.
- **It can go down.** First observed on 2026-08-13 at 01:32:24: a
  242-second zone came back at **−6,189,392** for a level 90 character,
  i.e. −92.1 million XP/h. Dying costs experience in PoE from act 5
  onwards; until this point that was common knowledge we had never seen
  in our own data.

  **The number is a net figure and says nothing about the penalty
  itself.** Whatever was killed in those four minutes is already
  subtracted from it. A death penalty of 10 % of the level's
  requirement would be roughly 16 million at level 90, so this section
  earned about 10 million and lost more — but that is arithmetic on one
  observation, not a measurement. Isolating the penalty would need a
  publication with no kills in it at all.

  **Checked against more deaths, 2026-12-20:** five losses since August
  (levels 79–84, all in maps) cost 0.1 to 7.7 % of the level on balance.
  None exceeds 10 %, and 7.1 and 7.7 % rule out the 5 % of the acts. The
  10 % for maps [wiki] is therefore the figure to calculate with.

  **A death never goes below the start of the level.** [wiki] Seen once:
  3.8 % into level 81, one death, exactly 0.0 % afterwards (2026-10-03).

---

## 4. Socketed gems

**Every socketed gem gains exactly the same amount.** [wiki] Over one
hour of play and eight publications the gain was identical to the unit
for every active gem (12,187,472 XP, 2026-08-10). A single gem therefore
stands in for all of them — as long as it stays socketed and is not at
its cap. The [PoE wiki](https://www.poewiki.net/wiki/Gem) states the
same and adds the number we could not derive ourselves: gems get **10 %
of the character's experience, calculated before any level penalties**,
and the number of socketed gems makes no difference.

**Gems in the swapped-out weapon set too.** [wiki] Cross-checked over 21
publications (2026-08-11): every continuously socketed gem stood at
33,501,737 XP of gain — those in `Weapon2` and `Offhand2` exactly like
those in the active set. Also documented on the
[wiki](https://pathofexile.fandom.com/wiki/Weapon_swap), which is worth
knowing before "measuring" it: the obvious counter-assumption ("the
inactive set gets nothing") is simply false.

### The gem/character ratio measures the experience penalty

This one falls out of the wiki's wording. If gems get 10 % of the
experience **before** penalties, while `character.experience` only ever
shows the amount **after** them, then the ratio between the two says how
hard the character is currently being penalised:

    penalty ≈ 10 % ÷ (gem gain ÷ character gain)

Measured against one real session (2026-08-11/12, one row per
publication):

| Time | Zone | gem/character | implied penalty |
|---|---|---|---|
| 21:58–22:40 | maps | 18.5 % (constant to five digits) | 54 % |
| 22:59–23:15 | maps | 21.1 % | 47 % |
| 23:25–23:32 | maps | 18.5 % | 54 % |
| 00:00–00:18 | The Fathomless Depths (per the zone log) | **1030–1840 %** | **≈ 1 %** |

The three points in the last row carried tiny character gains (+1670,
+61, +5625), so their spread says little; what matters is the order of
magnitude. There the gems gained **roughly ten times what the character
gained**
— which is exactly what the rule predicts once the penalty crushes the
character's share to about a hundredth while the gems keep their full
10 %. The constant comes from the wiki, the variation from our data, and
the two fit; neither alone would have shown this.

**Confirmed 2026-10-02: the 10 % and the community penalty formula
together.** Since 2026-09-26 the gem log carries the character's own
experience, and the zone log the area level (§7). One day of play gave
three clean stretches at three very different penalties. Solving
`gem/character = k ÷ multiplier` for `k`, with the multiplier from the
formula:

| Stretch (local time) | Zone, area level | Character | Formula | gem/character | k |
|---|---|---|---|---|---|
| 11:59–12:36 | Colosseum, 69 | 79 | 77 % | 12.3 % | 9.5 % |
| 14:18–14:21 | The Blood Aqueduct, 61 | 79 | 7.2 % | 132 % | 9.5 % |
| 12:41–14:15 | Azurite Mine, 55–57 | 79 | 2–3 % | 501 % | ≈ 10 % |

A penalty spanning a factor of 35 and the same `k` each time: had the
formula been wrong anywhere in that range, `k` would have moved with it.
Both halves therefore hold — gems get about 10 % of the experience
**before** the penalty, and the formula gives the penalty. The
measurement that prompted this: in The Blood Aqueduct the character
made 4.1–4.7 million XP per hour at 7.2 %, i.e. 57–65 million before
the penalty, which looked implausible next to about 30 million per hour
in unpenalised level-72 maps the following day. The gems say it is
real: they gained 6.4 million per hour there, against 1.1 million in
the Colosseum. That zone is simply that much faster to clear for this
build — the penalty is not mis-modelled.

The 18.5–21 % ratios in maps from August (table above) imply a penalty
of about 50 % there; the zone levels of those maps were not yet logged,
so they cannot be checked against the formula after the fact.

Differing **levels of progress** between gems come purely from history:

- A gem that was **taken out** gets nothing. `Summon Skitterbots` was
  out for ten minutes and afterwards was short exactly the 1,066,352 XP
  of the one burst in that window.
- A **freshly socketed** gem only takes what fits below its cap.
  `Ice Nova`, newly inserted, took only 147,967 out of a burst of
  1,066,352.

**Gems do not level up by themselves.** A full experience bar means
"waiting for the click", and until then the experience is frozen. That
is how you deliberately keep gems at level 1.

### The Divine Font: a flat amount on one gem, visible after the lab

[wiki] The Divine Font at the end of the Labyrinth can add a fixed amount
of experience to one gem; the amounts per difficulty are listed on
[poedb](https://poedb.tw/us/Divine_Font) (Merciless: 15/30/50/75 million).
Measured over three Merciless runs on 2026-12-18 (character level 84,
26 socketed gems, an external watcher on the data cache), our numbers
add three things:

- **The amount arrives exactly and outside the 10 % rule.** In the
  publication after the run, every gem gained 13,331 XP of ordinary
  combat experience, and one gained 15,013,331. The difference is
  exactly 15,000,000. Because all other gems gain the same amount, font
  experience can be separated without any threshold: one gem's gain
  minus the common gain.
- **It shows with the first publication after leaving the lab.** The
  font stands in Izaro's room, and no publication happened there. The
  next one came with the zone change out of the lab, 39 s after Izaro
  died, and it already carried the jump.
- **The quality option gave +4 % each time** (two runs, 10 → 14 % and
  4 → 8 %), with no change to the gem's experience.

What it means for rates: at about 10 % of the character's experience
(above), a gem in unpenalised maps gains in the order of 10 million per
hour. A six-minute run with the smallest Merciless amount is therefore
worth roughly 130 million per hour, but **to one gem only**. All other
gems gained about 0.9 million each over the whole run. Not measured: how
often the font offers which amount, and the Facetor's Lens (no corrupted
level-20 gem to sacrifice yet).

**Fields of a socketed gem** (raw, no Pydantic model of its own):

- `additionalProperties` → an `Experience` entry with
  `values[0][0] = "66921722/212046017"` and `progress` (0…1).
- `nextLevelRequirements` appears **only** when the bar is full, and
  lists the requirements of the next level — **regardless of whether
  they are met**. The field alone therefore does not say whether a gem
  is stuck.
- `requirements` lists the requirements of the **current** level.
- `properties` → `Level`, `Quality` (as with items, `values[0][0]`).

**Whether a gem is really blocked can only be decided via the
attributes** — and the character endpoint does not provide them. What
does help: whatever the character is WEARING, it necessarily meets, so
the `requirements` of the equipped items give a safe lower bound. That
bound proves "met", never "not met" — on a real character the bounds
were Str ≥ 151 / Int ≥ 131 / Dex ≥ 108 while the actual values were
280 / 145 / 114 (passive tree and jewels).

One real blocked case observed (2026-08-11): a Vaal Blade Vortex at
level 12 requires `Level 53; Dex 119` for its next level, with 114 Dex
actually available.

---

## 5. Items

- **The experience of socketed gems is part of the item data.** A
  socketable piece of equipment therefore looks "changed" on almost
  every request while playing: between two requests only twelve seconds
  apart, 25 of 29 gems had new values. Anyone comparing items to display
  changes has to strip the experience first.
- **Item IDs stay stable**, across zone changes too — an obvious
  counter-assumption that the logs disproved.
- **An item's `requirements` are the maximum over the item itself and
  its socketed gems.** Entries originating from the gems carry
  `"suffix": "(gem)"`. Example (2026-08-11): a wand showing
  `Level 68 (gem) / Str 66 (gem) / Dex 87 (gem) / Int 95 (gem)` — each
  number the highest of the three gems in it; a sceptre next to it shows
  `Str 95` and `Int 131` **without** the suffix, which is the weapon
  itself. Consequence: a gem level-up changes not only `socketedItems`
  but possibly the `requirements` of the item holding it.
- **Flasks change constantly while playing.** `properties` contains
  `Currently has {0} Charges`, and the value moves with every use. An
  item comparison therefore regularly considers flasks "changed" (four
  times in one evening, 2026-08-11) — the same kind of noise as gem
  experience, just rarer.
- **Equipped gear does not change otherwise.** Over twenty minutes of
  play, rings, amulet and belt showed not a single differing field.
- **The item text the game copies can be reconstructed from the API —
  except for the mod details.** Compared line by line on 2026-08-12: an
  export built purely from API fields matched the game's own Ctrl+C
  output exactly in every header section (item class, rarity, both name
  lines, properties with their `(augmented)` marks, requirements,
  sockets, item level). Two things worth knowing:
  - The requirements in that block include the ones raised by **socketed
    gems** — the game shows the combined value, and so does the API.
  - The game client has an option called **Advanced mod descriptions**.
    With it enabled, the copied text carries the affix name, tier and
    value range per mod (`35(33-38)% increased Armour and Energy
    Shield`). **The API never provides any of that** — checked against a
    47 MB stash cache, not one item carries an "extended" field with
    tags, tier or range. A text built from the API therefore cannot
    satisfy a tool that requires the advanced format, no matter how well
    the rest is reconstructed.
- **Thaumaturgic Dust of a unique:
  `floor(floor(500 × value × bonus) × level / 4)`**
  [wiki: [poewiki.net](https://www.poewiki.net/wiki/Kingsmarch), values per
  unique from [poedb.tw](https://poedb.tw/us/Kingsmarch)]. *Level* is the
  item level minus 64, at least 1 and at most 20; *bonus* is 1, plus 0.02
  per 1 % quality, plus 0.5 per influence and per corrupted implicit. What
  our numbers add (2026-12-27, nine previews at Rog, all matched exactly):
  the rounding. poedb rounds down to multiples of five; the game rounds
  down after the bonuses and again after the item level, the order the wiki
  gives for rare items. Two Soul Strikes (value
  8.05) of item level 69 and 70 show 5,031 and 6,037; Lochtonial Caress
  (1, level 81) 2,125; Demon Stitcher (4.08, level 80) 8,160; Doedre's
  Tongue (13.95, level 83) 33,131; The Stormheart (2.22) 5,272, which fits
  item level 83. Mon'tregul's Grasp (14.49, level 78, 21 % quality) shows
  36,004 and Doomsower (13.26, level 69, 18 % quality, two corrupted
  implicits) 19,557 — computed in one go they would be 36,007 and 19,558.
  A Foulborn unique counts like the ordinary one (The Aylardex, 3.13, level
  69: 1,956). Influence is not measured yet. Rog does not take unique maps
  or flasks, although poedb lists a value for them.
- **Thaumaturgic Dust of a magic or rare item** [wiki:
  [poewiki.net](https://www.poewiki.net/wiki/Kingsmarch), tested by Kubuxu]
  depends on the minimum level of every modifier, the item level and the
  quality, not on the rolls. Checked against four previews (2026-12-27), all
  exact: 10,748, 6,996, 2,730 and 924. What our numbers add: the last one
  carries a **crafted** modifier, which the source does not cover. It counts
  like any other, with the level of its bench recipe (41 % increased Armour:
  level 50, 62 points). A **corrupted implicit** adds 50 %, as it does for
  uniques: a magic Butcher Axe of item level 81 with modifiers of level 73 and
  58 (282 points) and "+0.3 metres to Weapon Range" shows 5,393, exactly
  `floor(floor(3 × 282 × 1.5) × 4.25)` (2026-12-29). Influence is not measured.
- **The atlas point of a map is its bonus objective** (2026-12-28): with 64
  maps completed according to `Client.txt`, the game's atlas bonus showed 16 %,
  a quarter of a percent per map.
- **Kingsmarch job symbols** (2026-12-27): pickaxe = Mining, **hammer =
  Smelting**, shovel = Farming, ship = Shipping, crossed moons and diamond =
  Disenchanting, **round disc = Mapping** (the map device). The hammer is certain:
  a worker with hammer IV, ship II and pickaxe II was assigned to the
  furnace. The disc is what remains, and its wages are the highest seen, as
  the wiki says of mappers.
- **Rank V is drawn differently**: a golden ring surrounds the symbol, and the
  "V" stands in a different place for each job (pickaxe and ship seen,
  2026-12-27). Rank III and IV only glow.
- **Work per rank in Kingsmarch**: 1 / 1.5 / 2.05 / 2.72 / 3.5 times rank I
  [wiki: [poewiki.net](https://www.poewiki.net/wiki/Kingsmarch), "true for
  farmers and disenchanters"]. One pair of ours fits it for smelting too: a
  rank IV smelter makes 367 Verisium per hour, a rank I miner 135, and
  135 × 2.72 = 367 (assuming both jobs share the base rate).
  Farming fits as well (2026-12-27): one rank IV farmer grows 245 Blue
  Zanthimum per hour, 90 × 2.72 = 245.
- **Mining, smelting and farming rates in Kingsmarch** (read off the game's own
  "Production Rate" and tooltips, 2026-12-21 and 2026-12-27). Per hour for a
  rank I worker: Crimson Iron 540, Orichalcum 448, Amber 360, Bismuth about
  225, Verisium 135, Blue Zanthimum 90. Times the rank factor above this gives
  every displayed rate within 0.3 %: smelting Crimson Iron 1,470 (IV) and
  1,110 (III), Orichalcum 1,216 and 918, Amber 980 and 740, Verisium 367 (IV).
  Bismuth is derived from remaining times. Mining was only seen for Verisium;
  one "all work complete in" over all five ores fits the same rates within
  1.5 %.
- **A smelter whose ore has run out takes the most valuable ore left**, in the
  order Verisium, Bismuth, Amber, Orichalcum, Crimson Iron [the maintainer;
  matches the stocks seen over one night].
- **What a wage buys**, in shipment value (values per unit [wiki:
  [poewiki.net](https://www.poewiki.net/wiki/Kingsmarch)]): smelting adds bar
  minus ore. A rank IV smelter at 840 per hour adds 30 per gold with Verisium,
  but only 21 with Crimson Iron; the best farmers and miners seen bring 18 to
  33. Workers paid for another job bring 2 to 11.
- **Kingsmarch workers cost gold only while there is work** (2026-12-27): with
  18 workers hired, 16 of them idle, one assigned to a mine without ore and
  one smelting, the town's wage was exactly the smelter's 840 per hour. A
  farmer on a plot without a crop is free too ("Idling on empty plot"). Mapping,
  mining, smelting, disenchanting and shipping end by themselves; farming goes
  on, and costs, as long as a crop is chosen [last sentence: the maintainer].
- **Wages differ widely for the same rank** (nine workers, 2026-12-21 and
  2026-12-27). Workers with one job only: Mining I 102 per hour, Farming I 73,
  Mapping II 995. With several jobs the wiki says the best-paid one
  decides.
- **Places in Kingsmarch** (read off the Workers windows, 2026-12-27, one fully
  upgraded town): Mining 12, Smelting 6, Disenchanting 6, each farming plot 3,
  each ship 6, the map device 6; the town holds 90 workers. Raulf's list of
  your own workers has a door button in each row to release them. Whether that
  costs or refunds anything is not known; no source says.

---

## 6. Maintenance: one outage, two different status codes

Measured on 2026-08-13 from 01:03:41 to 01:17:41 — 22 request cycles, 40
seconds apart, each cycle asking one character endpoint and one stash
endpoint about 170 ms apart:

| Endpoint | Answers during the outage |
|---|---|
| `/character/<name>` | 22 × `503 Service Unavailable` |
| `/stash/<league>/<id>` | **19 × `400 Bad Request`**, 3 × `503` |

The 400 carries GGG's error envelope:

```json
{"error": {"code": 2, "message": "Invalid query; League not found"}}
```

**The league existed the whole time.** At 01:18:21 the very same URL,
same league, same stash id, returned 200 with data. Nothing about the
request had changed; the servers had come back.

So during maintenance the stash endpoint blames the request rather than
the server, and picks a message that points at the caller's league.
Anyone deciding "the server is down" from the status code alone will
read most of an outage as an application bug of their own. That is
exactly what PoE-VIEW2 did: it wrote 19 stack traces into its log and
pushed 19 error messages over its own offline banner, each one telling
Peter that a league he was looking at did not exist.

Two things worth carrying over if you build on this:

- **Match on the message, not on the code.** Code 2 is GGG's general
  "Invalid query" and would equally cover a request that really is
  malformed — a wrong sub-stash path, say. Treating code 2 as "server is
  down" would swallow your own bugs.
- **The switch is not consistent even within one outage.** Three cycles
  in the middle (01:07:01–01:08:21) answered 503 on the stash endpoint
  as well, before it went back to 400.

**The outage itself lasted fourteen minutes — and GGG had announced
fifteen.** They announce maintenance ahead of time with a duration, and
for this one the announcement was accurate to within a minute (Peter,
2026-08-13: "GGG announce the maintenance, in this case they wrote 15
minutes. I think it varies"). So the duration is knowable in advance,
but only by a human reading the announcement; nothing in the API says
"back in ten minutes". Treat the fourteen minutes as one instance of a
per-event figure, not as a typical length.

---

## 7. The zone level is in the client log, on every single entry

The line that carries the area id carries the area level with it:

```
2026/09/26 13:48:46 ... Generating level 68 area "MapWorldsChateau" with seed 1234
```

Measured against the full `Client.txt` (5,001 generations between
2026-04-12 and 2026-09-26, 381 distinct areas):

- **All 5,000 zone entries** had such a line immediately before them.
  There was no entry without one.
- The number belongs to the **instance, not the area**. `MapWorldsAtoll`
  appears at 70 and at 77 depending on the map rolled into it;
  `Delve_Main` covers 34 different values by depth; `MapWorldsPort`
  showed 69 and 71 within the same league. A static area table cannot
  express this, which is why PoE-VIEW2 builds its zone catalogue from
  the log instead of shipping a list.
- Towns and hideouts carry a level too, and a fixed one — Backstreet
  Hideout sat at 60 across 908 visits, The Sarn Encampment at 60, Karui
  Shores at 69. It is an area level like any other, just without
  content.

For ordinary monsters the area level **is** the monster level; bosses
sit one or two above it. [wiki]

### A zone has no level — a *visit* has one

Asked why the same map showed up at two different area levels, the log
alone could not say: `Generating level 71 area "MapWorldsBazaar"` on
2026-09-15 and `level 72` for the same base on 2026-09-27, same league,
no corruption, no patch in between. Four of 94 maps in one season
behaved that way, and every one of them differed by exactly 1.

The stash answered it. **Every map item in this account is a numbered
generic item, not a named map:**

```
baseType   "Map (Tier 4)"
descrText  "Travel to a Map of this tier or lower by using this in a
            personal Map Device. Maps can only be used once."
monsterLevel 71
```

Tier → monster level is exact and gapless: Tier N gives area level
67 + N (checked across 14 tiers). So the area level comes from **the map
item you burn**, and the destination zone is drawn from that tier *or
lower*. Run a Tier 4 map and land on Bazaar: level 71. Run a Tier 5 map
and land on Bazaar again: level 72. Same zone, different content.

Two consequences for anything that reads the log:

- **A zone's level is not a property of the zone.** Averaging deaths or
  dwell time across a zone's visits mixes a Tier 1 run with a Tier 9 run.
- **"Tier" is a property of the trip, not of the area.** Computing it as
  `area level − 67` is right, but it describes which map was used, not
  where you went.

And a separate, smaller finding from the same data: Ruthless has its own
map tiers. Of four maps that appeared at two levels across the whole
catalogue, two resolve completely once the leagues are separated —
Colonnade was tier 5 in the normal league and tier 6 in Ruthless,
Laboratory the other way round.

### A boss kill has no line of its own

Searched in 168,254 lines (2027-01-01): nothing says "you killed <boss>".
Three things come close:

| What | Line | Says |
|---|---|---|
| map boss | `: You have received an Atlas Skill Point.` | the map's bonus objective, once per map and season |
| The Maven's Crucible (`MavenHub`) | the same point and `: You have received 2 Atlas Passive Respec Points.`, in the same second as her first words after the fight ("Win!", "Champion!", "Predator?") | the fight was won; seen in 4 of 5 visits, the fifth had no fight |
| Izaro | his dying words | every kill |

Her words vary and she also talks during the fight, so the point is the
reliable part. Whether winning the same invitation again leaves any trace is
not measured. No arena of the Shaper, the Elder, their guardians or the
conquerors appears in this log, so nothing is known about them.

### The atlas is rebuilt every season, and the log shows it

The same map zone carries a different level in each season. Measured
across the switch to the Allflame season on 2026-07-24, which sits in
the middle of the same `Client.txt`:

| | |
|---|---|
| Areas entered on both sides of the switch | 233 |
| of those with a different level afterwards | **44** |
| Maps with more than one level *within* the new season | 3 of 94 |
| the same for the months before it | 0 of 79 |

Chateau went 76 → 68, Atoll 70 → 77, Gardens 80 → 71. So within a season
a map's level is fixed, and it jumps at the season boundary. Anything
that still varies inside a season varies by design: `Delve_Main` by
depth, `DeepwaterEncounter` by progress, the labyrinth trials by which
one is running.

**The log does not say which season it was.** That has to come from
`/account/leagues`, where the running season is the league category
marked `current` and `startAt` gives its beginning. Finished leagues
drop out of that answer entirely and `endAt` is `null` throughout, so
the history can only be built going forward — one entry per season
observed while the program was running.

**Do not try to recover it from your own characters.** Of 226 deaths in
the log, all 170 before the switch belong to characters that today sit
in "SSF Ruthless": when a season ends, its characters migrate to the
permanent league. A character's league says where it is now, not where
it was played. What survives the migration is the *game mode* — a
character in "SSF Ruthless" today played Ruthless back then too.

### The log names the character, but only now and then

Two line types carry a character name:

```
: Name (Chieftain) is now level 83
: Name has been slain.
```

256 and 226 of them in the same log, 482 marks across 5.5 months.
Assigning each zone entry to the character of the nearest mark covers
84 % of entries within one hour, 92 % within six, 94 % within twelve.
That is enough to tell the leagues of one season apart — of ten Vaal
side areas visited, nine matched a character and **all nine were in the
non-Ruthless league**, which is where they exist. It is interpolation,
though: a character swap with no death and no level-up in between is
invisible.

---

## 8. Unconfirmed

What was looked for and **not** found. Do not read as "does not exist",
read as "not demonstrable with these means".

- **A switch that turns off a gem's experience gain.** Not to be found
  in the raw data nor in the public documentation. What looks like it is
  fully explained by the two known cases: gem taken out, or bar full and
  not clicked.
- ~~**The exact formula for the experience penalty**~~ — **answered
  2026-10-02**, see §4: the community formula and the wiki's 10 % fit
  three stretches whose penalty differs by a factor of 35. The history
  of the question is kept below. That one exists is known. What we can now do is
  *measure the current penalty* from the gem/character ratio (§4) — but
  that rests on the wiki's 10 %, which our own data cannot confirm
  independently. Deriving it would need a character low enough to have
  no penalty at all, where the ratio should read exactly 10 %.
  **Update 2026-09-26: the missing half is no longer the zone level.**
  It now comes out of the `Client.txt` for every zone entered (§7), so
  the pairing character level / zone level / measured penalty is finally
  available. A first attempt over eleven days of logs yielded only three
  usable points, spread between 25 % and 221 % where the formula said
  "no penalty at all" — not because the game is unpredictable, but
  because the gem log did not carry the character's experience, so the
  two had to be matched across files by timestamp and only 19 of 122
  publications lined up. That column exists as of this date; the
  question should be answerable after a few evenings of play.
- **The size of the death penalty.** That experience is lost on death is
  no longer unconfirmed — see §3, first observed 2026-08-13. How *much*
  still is: what the API publishes per zone is the net of everything
  earned and everything lost there, and the two cannot be separated from
  outside. The widely quoted "10 % of the current level's requirement"
  is consistent with our one observation but not established by it.

---

## 9. Disproven

Plausible assumptions that turned out to be wrong. They are here so they
do not come back.

- **"GGG hands out new item IDs on zone changes."** Would have been the
  most convenient explanation for items wrongly detected as new. The
  pattern that would require (a simultaneous arrival and departure of
  the same magnitude) does not occur once in the logs.
- **"The order of `socketedItems` is unstable between requests."**
  Sounded compelling, because Pydantic's list comparison reacts to it.
  Across 47 consecutive sample points the order was stable **without
  exception**. The real cause was gem experience.
- **"Gems gain different amounts of experience depending on how often
  the skill is used."** Concluded from a single snapshot in which the
  gems stood at very different levels of progress. But a snapshot shows
  stocks, and the question was about increments — those are identical.
- **"Identifying at a vendor publishes immediately."** Concluded from
  two direct hits on 2026-08-10, where new data was there 0.4 seconds
  after the `Items identified` line, having been requested 35 and 9
  times in vain before that. Recalculated two days later across 30
  events: 7 hits, 5 of them in the slipstream of a zone change, so 2
  clean ones out of 30. That is the background rate of late
  publications, not an effect. **The lesson is not "identifying does
  nothing" but "two hits are not a sample"** — the claim stood in the
  documentation for four days because nobody asked about the misses.
- **"If equipment still lights up after stripping gem experience, some
  of the bug is left."** On 2026-08-11 the weapon and the shield hand
  were the only equipped items lighting up. Comparing every single
  highlight of that evening against the gem recording showed: **all** of
  them went back to a genuine gem level-up or a socket change. Freshly
  socketed low-level gems level up every few minutes and make their item
  light up on almost every zone change — it looks like the old bug, but
  it is the correct display.
- **"At publication time the character is in the zone it has just
  returned to."** Usually yes, but not always: the publication can
  arrive when the character is long since in the next zone. Basing a
  time measurement on that gives denominators of a few seconds and rates
  in the billions.
- **"A 4xx from GGG is always our own fault."** A reasonable rule, and
  the one PoE-VIEW2 was built on: 5xx means the server, 4xx means the
  request. The maintenance window of 2026-08-13 broke it — see §6. Most
  of that outage arrived as HTTP 400.

---

## 10. What PoE-VIEW2 makes of it

Signposts only — the reasoning lives in each place:

| Observation | Implementation |
|---|---|
| Data arrives on a zone change | zone watcher, ARCHITEKTUR.md §ZoneWatcher |
| Delve is blind, vendors publish | vendor trigger, §4.36 |
| Gem experience sits inside the item data | `_stable_item_dump`, §4.33 |
| Flask charges fluctuate constantly | `_VOLATILE_ITEM_PROPERTIES`, §4.33 |
| A gem level-up changes the whole item | green highlight, §4.33 |
| Experience arrives in bursts, zone by zone | XP/h over dwell time, §4.34 |
| Gem states, attribute lower bound | gem recording, §4.35 |
| Maintenance answers 400 as well | offline detection, §4.12 |
| Every zone entry logs its area level | zone catalogue and monster level, §4.56 |
