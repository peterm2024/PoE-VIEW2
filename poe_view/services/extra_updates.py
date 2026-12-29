"""Gibt es neuere Fassungen der eingelegten Module? (§4.57)

Peter, 2026-12-29: "Bekommt der User dann auch eine Update-Benachrichtigung
für das jeweilige Modul?"

Wie bei PoE-VIEW2 selbst (``update_check``) nur ein Hinweis: Geladen und
ersetzt wird nichts. Gefragt wird nach dem neuesten Release des Extras-Repos
und dann, genau zu diesem Stand, nach der ``extra.json`` der Module, die
jemand benutzt. Die Nummern stehen dort ohnehin; eine eigene Liste am Release
könnte jemand vergessen.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

import httpx

from poe_view import config
from poe_view.extras.contract import API_VERSION
from poe_view.services import atomic_json, update_check

log = logging.getLogger(__name__)

REPO = "peterm2024/PoE-VIEW2-extras"
PAGE = f"https://github.com/{REPO}"         # ``page`` in der extra.json
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
MANIFEST_PATH = "src/pvx_{key}/extra.json"  # im Extras-Repo


class Installed(NamedTuple):
    key: str
    title: str
    version: str


class ExtraUpdate(NamedTuple):
    title: str
    installed: str
    version: str
    url: str                # die Release-Seite, nicht die .pvx
    needs_newer_app: bool   # läuft erst mit einem neueren PoE-VIEW2


class _Stand(NamedTuple):
    """Das neueste Release und, je Modul, (Version, Schnittstelle) darin."""

    checked_at: float
    release: update_check.Release
    modules: dict[str, tuple[str, str]]


def _cache_path() -> Path:
    """Als Funktion, siehe ``update_check._cache_path``."""
    return config.cache_dir() / "extras-update-check.json"


def _zahlen(text: str) -> tuple[int, ...] | None:
    if not re.fullmatch(r"\d+(\.\d+){1,2}", text):
        return None
    return tuple(int(t) for t in text.split("."))


def _load_cached(now: float) -> _Stand | None:
    try:
        d = json.loads(_cache_path().read_text(encoding="utf-8"))
        stand = _Stand(float(d["checked_at"]),
                       update_check.Release(str(d["version"]), str(d["url"])),
                       {str(k): (str(v), str(a)) for k, (v, a) in d["modules"].items()})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return stand if now - stand.checked_at <= update_check.TTL_SECONDS else None


def _save(stand: _Stand) -> None:
    try:
        _cache_path().parent.mkdir(parents=True, exist_ok=True)
        atomic_json.write_json(_cache_path(), {
            "checked_at": stand.checked_at, "version": stand.release.version,
            "url": stand.release.url, "modules": stand.modules})
    except OSError as fehler:
        log.info("Update-Pruefung Extras: Vorrat nicht geschrieben (%s)", fehler)


def _fetch_module(http: httpx.Client, tag: str, key: str) -> tuple[str, str] | None:
    adresse = (f"https://raw.githubusercontent.com/{REPO}/{quote(tag, safe='')}/"
               + MANIFEST_PATH.format(key=key))
    antwort = http.get(adresse, timeout=update_check.TIMEOUT_SECONDS)
    try:
        antwort.raise_for_status()
        daten = antwort.json()
        return str(daten["version"]), str(daten["api"])
    except (httpx.HTTPStatusError, ValueError, KeyError, TypeError) as fehler:
        log.info("Update-Pruefung Extras: %s ohne Ergebnis (%s)", key, fehler)
        return None


def _stand(http: httpx.Client, keys: Sequence[str], now: float) -> _Stand | None:
    """Aus dem Vorrat, was dort steht; geholt wird nur, was fehlt."""
    stand = _load_cached(now)
    if stand is None:
        release = update_check.fetch_latest(http, LATEST_URL)
        if release is None:
            return None
        stand = _Stand(now, release, {})
    fehlend = [k for k in keys if k not in stand.modules]
    try:
        for key in fehlend:
            gelesen = _fetch_module(http, stand.release.version, key)
            if gelesen is not None:
                stand.modules[key] = gelesen
    except httpx.HTTPError as fehler:
        # Kein Netz: nicht für jedes weitere Modul noch einmal warten, der
        # Abruf hält alle anderen auf (§4.5).
        log.info("Update-Pruefung Extras: abgebrochen (%s)", fehler)
    if fehlend:
        _save(stand)
    return stand


def check(http: httpx.Client, installed: Sequence[Installed], *,
          api: tuple[int, int] = API_VERSION, now: float | None = None) -> list[ExtraUpdate]:
    """Die Module, von denen es eine neuere Fassung gibt."""
    if not installed:
        return []
    stand = _stand(http, [i.key for i in installed], time.time() if now is None else now)
    if stand is None:
        return []
    neuere = []
    for i in installed:
        version, braucht = stand.modules.get(i.key, ("", ""))
        neu, jetzt, schnittstelle = _zahlen(version), _zahlen(i.version), _zahlen(braucht)
        if neu is None or jetzt is None or schnittstelle is None or neu <= jetzt:
            continue
        if schnittstelle[0] < api[0]:
            continue        # für ein älteres PoE-VIEW2 gemacht, liefe hier nicht
        neuere.append(ExtraUpdate(i.title, i.version, version, stand.release.url,
                                  schnittstelle[:2] > api))
        log.info("Update-Pruefung Extras: %s %s verfuegbar (eingelegt %s)",
                 i.key, version, i.version)
    return neuere
