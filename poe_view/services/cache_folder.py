"""Der Ordner ``cache`` im Datenordner: alles, was PoE-VIEW2 neu holen kann.

Peter, 2026-12-25: "Gibt es sinnvolle Möglichkeiten die temporären Dateien
vom PoE-VIEW-Ordner zu trennen? Ich meine insbesondere die jederzeit wieder
herstellbaren Cache-Dateien?" Seither gilt: Was in ``cache`` liegt, darf man
bei geschlossenem Programm löschen; was daneben liegt, nicht. Der
Datenbestand (``data-cache-…``) bleibt trotz seines Namens draußen, er hält
auch, was die API nicht mehr liefert.

Hier steht nur der einmalige Umzug aus dem alten Ort. Wo etwas liegt, sagt
weiter das Modul, dem es gehört (``config.cache_dir() / …``).
"""

from __future__ import annotations

import logging
from pathlib import Path

from poe_view import config
from poe_view.services import passive_tree

log = logging.getLogger(__name__)

# Der Passiv-Baum fehlt hier: Sein Archiv bleibt im Datenordner, er zieht
# deshalb für sich um (§passive_tree.move_to_cache).
MOVED = ("edge-window", "icon-cache", "mod-knowledge", "gem-knowledge",
         "unique-variants", "site-icons", "price-cache.json", "update-check.json")


def _move(alt: Path, neu: Path) -> None:
    """Umbenennen, nicht kopieren: auf demselben Laufwerk sofort fertig,
    auch bei 1 GB Edge-Profil. Ein vorhandenes Ziel gewinnt, das Alte bleibt
    dann liegen (etwa von einer älteren PoE-VIEW2-Version daneben)."""
    if not alt.exists():
        return
    if neu.exists():
        log.info("Cache-Umzug: %s gibt es schon, %s bleibt liegen", neu, alt)
        return
    try:
        neu.parent.mkdir(parents=True, exist_ok=True)
        alt.rename(neu)
        log.info("Cache-Umzug: %s → %s", alt.name, neu)
    except OSError as fehler:
        # Meist hält noch jemand eine Datei offen (ein Edge-Fenster, das
        # PoE-VIEW2 überlebt hat). Der nächste Start versucht es wieder.
        log.warning("Cache-Umzug: %s blieb liegen (%s)", alt, fehler)


def move_old_caches() -> None:
    """Vor dem Hauptfenster aufrufen, bevor jemand in ``cache`` schreibt."""
    for name in MOVED:
        _move(config.APP_DATA_DIR / name, config.cache_dir() / name)
    passive_tree.move_to_cache()
