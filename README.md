<img src="assets/PoE-VIEW2.png" alt="" width="72" align="right">

# PoE-VIEW2

[![Release](https://img.shields.io/github/v/release/peterm2024/PoE-VIEW2?label=Release)](https://github.com/peterm2024/PoE-VIEW2/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Dependency audit](https://github.com/peterm2024/PoE-VIEW2/actions/workflows/dependency-audit.yml/badge.svg)](https://github.com/peterm2024/PoE-VIEW2/actions/workflows/dependency-audit.yml)

PoE-VIEW2 (PoEView2) shows all your **Path of Exile 1** stash tabs and
characters in one searchable table on your desktop. It uses GGG's official
API. Windows, free, open source.

**[Download](https://github.com/peterm2024/PoE-VIEW2/releases)**: one .exe,
nothing to install. See [First start](#first-start).

![Every stash tab and character of a league in one table](docs/screenshots/uebersicht.png)

*All pictures show made-up demo data.*

## Features

**Stash and characters**

- Search every tab and character of a league at once, the way the in-game
  search works. Regex from poe.re works too.
- Filter any column (`>=20`), sort, export to CSV.
- Prices from poe.ninja, and the dust Rog in Kingsmarch gives.
- Hover an item to see which tab it is in and where. Right-click copies a
  search for the game, or the item for Path of Building.
- Refreshes in the background within GGG's rate limit. When GGG is down, you
  still see everything you loaded before.

**Items**

- Tier and roll of every mod, hybrid mods included.
- Your own priorities per equipment slot, typed in or read from a build guide.
  Magic and rare items are rated against them and compared with what you wear.
- Good drops show up in a small window over the game.
- Search for `legacy` to find old versions of uniques.

**Levelling**

- Experience per hour, time to the next level, a graph of the last three hours,
  deaths.
- Progress of every gem and what its next level brings.
- A list of stack sizes you want to keep an eye on.

**Passive tree**

- Save trees under a name, or import them from Path of Building, pobb.in or
  the official planner.
- See what a respec costs, as a list and in the tree.
- Pick a tree to level towards. At every level-up a small window names the
  next point.

**Collections**

- Mod album: every mod you have seen, and the tiers you still miss.
- Zone table: every zone you have entered, with monster level, XP per hour,
  deaths, kills and the atlas maps still open.

The details are in the program, under **❓ Help**.

## Pictures

One stash tab. The bars show how good each roll is, the tier stands behind it.

![A stash tab with an item and the tiers of its mods](docs/screenshots/item-details.png)

Priorities per slot. The better an item fits, the stronger its colour in the table.

![One priority list per equipment slot](docs/screenshots/priorities.png)

A character after a refresh. New and changed items are highlighted.

![Inventory, item history and the levelling panel](docs/screenshots/charakter-verlauf.png)

A respec in the passive tree. Red is refunded, green is taken instead.

![The passive tree with a respec in green and red](docs/screenshots/passive-tree.png)

The mod album. Dashed cards are mods you have not found in this league.

![The mod collection as cards](docs/screenshots/mod-album.png)

The zone table, two zones expanded by monster level.

![The zone table](docs/screenshots/zonen.png)

## Optional extras

These are separate files, so PoE-VIEW2 itself stays simple. Get them from
[PoE-VIEW2-extras](https://github.com/peterm2024/PoE-VIEW2-extras).

| Extra | |
|---|---|
| Atlas | your atlas as a picture |
| Bucket list | what you want to do in this league, to tick off |
| Client log | the game's log as a searchable table |
| Delve | your trips node by node, the best depth for your level, a map of your mine |
| Gold | your gold over the season as a graph |
| Kingsmarch | dust per unique, which workers are worth their wage, orders for your ships |
| Lab | your best times, shown when Izaro falls |

Delve, Lab and Client log were built in up to v0.35.0. They go on with the data
you already have.

## First start

1. Run `PoE-VIEW2.exe`. Windows SmartScreen warns about an unknown publisher,
   because the file is not signed: *More info*, then *Run anyway*.
2. Click **Log in**. GGG's sign-in page opens in your browser.
   - It says **PoE-VIEW**, without the 2. The registration comes from the
     first version of this tool.
   - A red box says GGG cannot verify where the request came from. Every
     desktop program gets that box.
   - All permissions on the list are read-only.
3. Recommended: under *Settings → Zone Refresh*, switch on zone tracking and
   enter your Path of Exile folder. PoE-VIEW2 then reads the game's
   `Client.txt`. The zone table, the death counter and the refresh on every
   zone change need it.

Off until you switch them on:

| | Settings tab |
|---|---|
| Reminder to type `/kills` in a new zone, and a button or hotkey that sends it and reads the map mods | Zone Refresh |
| Exact mods of an item, taken over when you press Ctrl+Alt+C in the game | Item Window |
| Your own lookup sites in the right-click menu, in a small Edge window if you like | External Tools |

## Good to know

- Path of Exile 1 only. GGG's API has no stash tabs for PoE 2.
- GGG publishes new data mostly when you change zones, so that is how fresh
  the table can be.
- The API does not show mods of unidentified items or what is in the map device.
- No prices in SSF leagues, poe.ninja does not track them.
- Windows over the game need windowed or windowed fullscreen mode. Map mods and
  exact mods need the English client.

## Privacy

- You log in at GGG. PoE-VIEW2 never sees your password; the access token is
  kept in the Windows Credential Manager. *Log out* deletes it. To revoke the
  access itself, use your GGG account settings.
- No server in between and no telemetry. Your data stays in
  `%LOCALAPPDATA%\PoE-VIEW2`. The `cache` folder in there can be deleted while
  the program is closed, everything else is yours and does not come back.
- It never reads the game's memory, and of its files only `Client.txt`. The Gold
  extra also looks up two of your keys in the game's settings file.
  Features that take a picture of the game or read the clipboard are off by
  default and do it once per key press or click. The pictures never leave your
  computer.

PoE-VIEW2 contacts only these hosts:

| Host | For |
|---|---|
| `www.pathofexile.com`, `api.pathofexile.com` | login, characters, stash tabs |
| `web.poecdn.com` | item pictures |
| `poe.ninja` | prices |
| `repoe-fork.github.io` | mod and gem data (RePoE) |
| `raw.githubusercontent.com` | GGG's passive tree, Path of Building's list of uniques, versions of the extras you use |
| `api.github.com` | is there a new version of PoE-VIEW2 or the extras? (can be switched off), name of the last tree version |
| `pobb.in`, `pastebin.com` | only when you import a build from there |

Sites you add as lookups yourself open in your browser or in the Edge window.

## From source

```bash
git clone https://github.com/peterm2024/PoE-VIEW2.git
cd PoE-VIEW2
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-ocr.txt   # Windows text recognition: map mods, some extras
python main.py
```

Python 3.12 or newer, PySide6. Tests: `python tools/run_tests.py`. Building the
.exe: [RELEASING.md](RELEASING.md).

If you publish your own version, use your own client ID and contact address,
see `.env.example`.

## More

- [CHANGELOG.md](CHANGELOG.md) (German)
- [How the game and GGG's servers behave](docs/api-notes/poe-verhalten.md),
  measured: when new data appears, what `Client.txt` contains, how gems level
- [Notes on the GGG API](docs/api-notes/ggg-api.md),
  [architecture](docs/ARCHITEKTUR.md) and
  [solved problems](FALLSTRICKE_UND_WORKAROUNDS.md) (German)

Bug reports and pull requests are welcome. If the program closes on its own,
please attach `logs\crash.log` from the data folder.

## Credits and license

[MIT](LICENSE). Atlas maps and dust values come from
[poedb.tw](https://poedb.tw), the digit shapes for reading numbers are drawn
from the Fontin typeface by Jos Buivenga ([exljbris](https://www.exljbris.com)).
Game data belongs to Grinding Gear Games and is downloaded, not shipped.

This product isn't affiliated with or endorsed by **Grinding Gear Games** in
any way, nor by **poe.ninja**.
