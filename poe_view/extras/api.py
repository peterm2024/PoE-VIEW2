"""Alles, was ein Modul von PoE-VIEW2 benutzen darf (ARCHITEKTUR §4.87).

Die Module sollen als eigene Dateien außerhalb der .exe liegen können
(Peter, 2026-12-27: PoE-VIEW2 als Basis, "schlicht, ohne andere Tools").
Dann bricht jede Änderung an dem, was sie benutzen, womöglich ein Modul,
das schon bei jemandem liegt. Deshalb steht hier vollständig, was sie
benutzen: Ein Modul importiert nur aus dieser Datei, und was hier nicht
steht, darf sich in PoE-VIEW2 jederzeit ändern. Das prüft das Extras-Repo
(``tests/test_modules.py`` dort). Ändert sich etwas hier, steigt
``contract.API_VERSION``.

Was unter welchem Namen wo liegt, ist nur hier bekannt. Zieht etwas um,
ändert sich diese Datei und kein Modul.
"""

from __future__ import annotations

from pathlib import Path

from poe_view import config
from poe_view.api.models import (Item, get_property_value, is_map, item_category, map_tier,
                                 mod_blocks, req_attribute, req_level)
from poe_view.api.ninja import PriceIndex
from poe_view.extras import (Extra, ExtraArea, ExtraContext, ExtraListener, ExtraSwitch, ItemPlace,
                             ItemsUpdate, XpGain, ZoneChange, key_wanted, settings, switch_on)
from poe_view.extras.auto_open import show_window
from poe_view.services import league_file
from poe_view.services.account_files import path as account_file
from poe_view.services.atlas import AtlasPoint
from poe_view.services.atlas import tier_of as atlas_tier
from poe_view.services.atomic_json import write_json
from poe_view.services.digits import agreed, blobs, digit, mask, read_blob, read_number
from poe_view.services.duration_text import format_duration
from poe_view.services.dust import Dust, dust_for
from poe_view.services.dust import explain as explain_dust
from poe_view.services.experience import experience_multiplier
from poe_view.services.kills_log import parse_kills
from poe_view.services.league_log import EARLIER_SUFFIX as EARLIER_LEAGUES
from poe_view.services.league_log import UNKNOWN as UNKNOWN_LEAGUE
from poe_view.services.passive_tree import is_ruthless_league
from poe_view.services.season_log import Season, season_at
from poe_view.services.season_log import load as load_seasons
from poe_view.services.text_recognition import (Recognizer, Word, keep_image, recognize, scaled,
                                                with_margin)
from poe_view.services.text_recognition import available as can_read_text
from poe_view.services.zone_catalog import DELVE as DELVE_SERIES
from poe_view.services.zone_catalog import MAP as MAP_CATEGORY
from poe_view.services.zone_catalog import LeagueStats, ZoneRecord
from poe_view.services.zone_watcher import _AREA_LINE as AREA_LINE
from poe_view.services.zone_watcher import _DEATH_LINE as DEATH_LINE
from poe_view.services.zone_watcher import _LOGIN_MARK as LOGIN_MARK
from poe_view.services.zone_watcher import _ZONE_LINE as ZONE_LINE
from poe_view.services.zone_watcher import ZoneStay, is_rest_area, zone_stays
from poe_view.services.zone_watcher import _line_time as line_time
from poe_view.services.zone_watcher import is_death_line as is_izaro_death_line
from poe_view.ui.column_filter import PLACEHOLDER, FilterHeader, expression_matches
from poe_view.ui.game_capture import (LEFT_OF_ONE, GlobalHotkey, KeyDialog, cursor_in_game,
                                      game_is_foreground, game_to_screen, grab_game_window, hide_from_capture,
                                      key_label, virtual_key)
from poe_view.ui.game_command import send_kills
from poe_view.ui.image_export import LONG_SIDE, file_name, save_widget_image
from poe_view.ui.item_location import place_text, search_text
from poe_view.ui.item_location import tooltip_html as place_tooltip
from poe_view.ui.item_table import format_chaos_value
from poe_view.ui.key_combo import KeyCombo
from poe_view.ui.kills_reminder import play_gong
from poe_view.ui.kills_reminder import target_screen as game_screen
from poe_view.ui.league_choice import LeagueChoice
from poe_view.ui.taskbar import show_in_taskbar
from poe_view.ui.theme import DASH_BAD as BAD_COLOR
from poe_view.ui.theme import DASH_OK as GOOD_COLOR
from poe_view.ui.theme import RARITY_COLORS, blend
from poe_view.ui.tiles import (TILE_BAD, TILE_GOOD, TILE_OK, TILE_WARN, Tile, TileRow,
                               tone_color)
from poe_view.ui.window_memory import remember_window
from poe_view.ui.xp_graph import axis_label as short_number
from poe_view.ui.zone_table import xp_per_hour_text


def data_dir() -> Path:
    """Der Ordner für gesammelte Daten, die keinem Konto gehören; für die
    eines Kontos gibt es ``account_file``. Als Funktion, damit die
    Testfixture (gepatchtes ``APP_DATA_DIR``) greift."""
    return config.APP_DATA_DIR


__all__ = [
    # Das Modul selbst
    "Extra", "ExtraArea", "ExtraContext", "ExtraSwitch", "ItemPlace", "settings", "switch_on",
    # Im Hintergrund
    "ExtraListener", "ItemsUpdate", "XpGain", "ZoneChange",
    # Speichern
    "account_file", "data_dir", "league_file", "write_json", "keep_image",
    # Bildschirm und Taste
    "LEFT_OF_ONE", "GlobalHotkey", "KeyCombo", "KeyDialog", "cursor_in_game", "game_is_foreground",
    "game_screen", "game_to_screen", "grab_game_window", "hide_from_capture", "key_label",
    "key_wanted", "play_gong", "send_kills", "virtual_key",
    # Ziffern und Wörter auf einem Bild
    "Recognizer", "Word", "agreed", "blobs", "can_read_text", "digit", "mask", "read_blob", "read_number", "recognize",
    "scaled", "with_margin",
    # Zeilen der Client.txt
    "AREA_LINE", "DEATH_LINE", "LOGIN_MARK", "ZONE_LINE", "ZoneStay", "is_izaro_death_line",
    "is_rest_area", "line_time", "parse_kills", "zone_stays",
    # Items, Preise, Dust
    "Dust", "Item", "PriceIndex", "dust_for", "explain_dust", "format_chaos_value",
    "place_text", "place_tooltip", "search_text",
    # Was ein Item ist und kann
    "get_property_value", "is_map", "item_category", "map_tier", "mod_blocks", "req_attribute",
    "req_level",
    # Zonen, Atlas, Seasons
    "DELVE_SERIES", "EARLIER_LEAGUES", "MAP_CATEGORY", "UNKNOWN_LEAGUE", "AtlasPoint",
    "LeagueStats", "Season", "ZoneRecord", "atlas_tier", "experience_multiplier",
    "format_duration", "is_ruthless_league", "load_seasons", "season_at", "xp_per_hour_text",
    # Aussehen
    "BAD_COLOR", "GOOD_COLOR", "LONG_SIDE", "PLACEHOLDER", "RARITY_COLORS", "TILE_BAD",
    "TILE_GOOD", "TILE_OK", "TILE_WARN", "FilterHeader", "LeagueChoice", "Tile", "TileRow", "blend",
    "expression_matches", "file_name", "remember_window", "save_widget_image",
    "short_number", "show_in_taskbar", "show_window", "tone_color",
]
