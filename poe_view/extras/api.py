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
from poe_view.api.models import Item
from poe_view.api.ninja import PriceIndex
from poe_view.extras import Extra, ExtraContext, ItemPlace, settings
from poe_view.services.atlas import AtlasPoint
from poe_view.services.atlas import tier_of as atlas_tier
from poe_view.services.atomic_json import write_json
from poe_view.services.delve_digits import blobs, digit
from poe_view.services.delve_ocr import keep_image
from poe_view.services.duration_text import format_duration
from poe_view.services.dust import Dust, dust_for
from poe_view.services.dust import explain as explain_dust
from poe_view.services.league_log import UNKNOWN as UNKNOWN_LEAGUE
from poe_view.services.season_log import Season, season_at
from poe_view.services.season_log import load as load_seasons
from poe_view.services.zone_catalog import MAP as MAP_CATEGORY
from poe_view.services.zone_catalog import LeagueStats, ZoneRecord
from poe_view.ui.column_filter import PLACEHOLDER, FilterHeader, expression_matches
from poe_view.ui.game_capture import (LEFT_OF_ONE, GlobalHotkey, KeyDialog, game_is_foreground,
                                      game_to_screen, grab_game_window, hide_from_capture,
                                      key_label)
from poe_view.ui.image_export import LONG_SIDE, file_name, save_widget_image
from poe_view.ui.item_location import place_text, search_text
from poe_view.ui.item_location import tooltip_html as place_tooltip
from poe_view.ui.item_table import format_chaos_value
from poe_view.ui.taskbar import show_in_taskbar
from poe_view.ui.theme import DASH_OK as GOOD_COLOR
from poe_view.ui.theme import RARITY_COLORS
from poe_view.ui.zone_table import xp_per_hour_text


def data_dir() -> Path:
    """Der Ordner für gesammelte Daten. Als Funktion, damit die Testfixture
    (gepatchtes ``APP_DATA_DIR``) greift."""
    return config.APP_DATA_DIR


__all__ = [
    # Das Modul selbst
    "Extra", "ExtraContext", "ItemPlace", "settings",
    # Speichern
    "data_dir", "write_json", "keep_image",
    # Bildschirm und Taste
    "LEFT_OF_ONE", "GlobalHotkey", "KeyDialog", "game_is_foreground", "game_to_screen",
    "grab_game_window", "hide_from_capture", "key_label",
    # Ziffern auf einem Bild
    "blobs", "digit",
    # Items, Preise, Dust
    "Dust", "Item", "PriceIndex", "dust_for", "explain_dust", "format_chaos_value",
    "place_text", "place_tooltip", "search_text",
    # Zonen, Atlas, Seasons
    "MAP_CATEGORY", "UNKNOWN_LEAGUE", "AtlasPoint", "LeagueStats", "Season", "ZoneRecord",
    "atlas_tier", "format_duration", "load_seasons", "season_at", "xp_per_hour_text",
    # Aussehen
    "GOOD_COLOR", "LONG_SIDE", "PLACEHOLDER", "RARITY_COLORS", "FilterHeader",
    "expression_matches", "file_name", "save_widget_image", "show_in_taskbar",
]
