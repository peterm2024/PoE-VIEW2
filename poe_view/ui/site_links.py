"""Schnellknöpfe in der oberen Leiste für die eigenen Nachschlage-Seiten.

Peter, 2026-12-23: "Wir haben in den Settings verschiedene
Internetseiten. Deren Seiten-Symbole könnten wir automatisch in die
Menüleiste oben einfügen und als Quicklink zu deren Hauptseite benutzen,
auch im Minibrowser geöffnet." — und dazu: "Wir aktivieren die Symbole,
sobald man das erste mal per Rechtsklick auf der Seite gesucht hat. Kein
extra Aufruf."

**Ein Knopf je Seite** (Rechnername), nicht je Eintrag: Zwei
poe.ninja-Einträge ergeben ein Symbol. Er erscheint erst, wenn der Nutzer
die Seite einmal über das Rechtsklick-Menü geöffnet hat
(``external_tools/visited_hosts``), und nur, solange ein aktiver Eintrag
auf sie zeigt; er öffnet die Startseite.

**Favoriten** (Einträge ohne ``{slug}``, ``external_tools.is_favourite``;
Peter: "Hab die Suche-Settings als Favoriten misbraucht ;)"): Ihr Knopf
steht sofort da, ohne Besuch, und öffnet genau die eingetragene Adresse.
Teilen sich ein Favorit und ein Such-Eintrag eine Seite, gewinnt die
Adresse des Favoriten.

**Woher das Symbol kommt — ohne eigene Anfrage:** PoE-VIEW2 sieht die
Seite nie, Edge lädt sie. Edge legt die Symbole aber in seinem Profil
ab, und das schmale Fenster hat ein eigenes (``compact_browser``):
``Default/Favicons`` ist eine SQLite-Datei mit den Tabellen
``icon_mapping`` (Seite → Symbol), ``favicons`` und ``favicon_bitmaps``
(PNG je Größe). Gelesen wird eine KOPIE — das Original ist gesperrt,
solange Edge läuft. Gemessen 2026-12-23 (Edge 159): Das Symbol einer neu
besuchten Seite steht nach etwa 13 s darin; deshalb wird 20 s und 60 s
nach einem Besuch nachgesehen und bei jedem Start. Das Format ist nicht
dokumentiert; ändert es sich, bleibt es beim Anfangsbuchstaben. Öffnen
die Links im normalen Browser, gibt es ebenfalls nur den Buchstaben.
"""

from __future__ import annotations

import logging
import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from poe_view import config
from poe_view.ui.external_tools import ToolEntry, is_favourite

log = logging.getLogger(__name__)

# 32 px reichen für die Leiste (16 px sähe bei höherer Skalierung matschig
# aus); Edge legt beide Größen ab.
_WANTED_SIZE = 32


@dataclass(frozen=True)
class Site:
    host: str
    url: str                 # Startseite, bei Favoriten die eingetragene Adresse
    names: tuple[str, ...]

    @property
    def label(self) -> str:
        return self.host


def host_of(url: str) -> str | None:
    """Die Seite als Schlüssel — ohne ``www.``: Peters Favorit zeigte auf
    pathofexile.com, sein Trade-Eintrag auf www.pathofexile.com, und die
    Leiste trug zweimal dasselbe Symbol (2026-12-24)."""
    teile = urlsplit(url.strip())
    if teile.scheme not in ("http", "https") or not teile.hostname:
        return None
    return teile.hostname.lower().removeprefix("www.")


def homepage_of(url: str) -> str | None:
    """Die Startseite mit dem Rechnernamen, wie er im Eintrag steht —
    ``www.`` bleibt, manche Seiten sind ohne es nicht erreichbar."""
    teile = urlsplit(url.strip())
    if host_of(url) is None:
        return None
    port = f":{teile.port}" if teile.port else ""
    return f"{teile.scheme}://{teile.hostname.lower()}{port}/"


def sites(entries: list[ToolEntry], visited: set[str]) -> list[Site]:
    """Je Rechner ein Knopf, in der Reihenfolge der Einträge: für jeden
    Favoriten, für Such-Einträge erst nach dem ersten Besuch.
    Abgeschaltete Einträge zählen nicht."""
    ziele: dict[str, str] = {}
    favorit: set[str] = set()
    namen: dict[str, list[str]] = {}
    for entry in entries:
        if not entry.enabled:
            continue
        host = host_of(entry.url_template)
        if host is None:
            continue
        if is_favourite(entry):
            if host not in favorit:
                ziele[host] = entry.url_template.strip()
                favorit.add(host)
        elif host in visited:
            ziele.setdefault(host, homepage_of(entry.url_template))
        else:
            continue
        namen.setdefault(host, []).append(entry.name)
    return [Site(host, ziele[host], tuple(namen[host])) for host in namen]


def icon_dir() -> Path:
    """Als Funktion — die Test-Fixture biegt ``APP_DATA_DIR`` um."""
    return config.APP_DATA_DIR / "site-icons"


def icon_path(host: str) -> Path:
    return icon_dir() / f"{host}.png"


def icons_from_edge_profile(profile: Path, hosts: set[str]) -> dict[str, bytes]:
    """PNG-Daten je Rechner aus Edges Symbol-Ablage, soweit vorhanden."""
    quelle = profile / "Default" / "Favicons"
    if not hosts or not quelle.is_file():
        return {}
    icon_dir().mkdir(parents=True, exist_ok=True)
    kopie = icon_dir() / "Favicons.copy"
    try:
        shutil.copyfile(quelle, kopie)
        db = sqlite3.connect(f"file:{kopie.as_posix()}?mode=ro", uri=True)
        try:
            zeilen = db.execute(
                "SELECT m.page_url, b.width, b.image_data FROM icon_mapping m "
                "JOIN favicon_bitmaps b ON b.icon_id = m.icon_id").fetchall()
        finally:
            db.close()
    except (OSError, sqlite3.Error) as fehler:
        # Mitten im Schreiben kopiert oder ein neues Format: beim nächsten
        # Mal wieder versuchen, bis dahin bleibt der Buchstabe.
        log.info("Symbol-Ablage von Edge nicht lesbar: %s", fehler)
        return {}
    finally:
        kopie.unlink(missing_ok=True)
    beste: dict[str, tuple[int, bytes]] = {}
    for page_url, breite, daten in zeilen:
        host = host_of(str(page_url))
        if host not in hosts or not daten:
            continue
        # Am nächsten an 32 px, bei Gleichstand das größere.
        rang = (-abs((breite or 0) - _WANTED_SIZE), breite or 0)
        if host not in beste or rang > beste[host][0]:
            beste[host] = (rang, bytes(daten))
    return {host: daten for host, (_, daten) in beste.items()}


def save_icons(icons: dict[str, bytes]) -> list[str]:
    """Legt die Symbole im eigenen Datenordner ab; liefert die neuen Rechner."""
    neu = []
    for host, daten in icons.items():
        ziel = icon_path(host)
        if ziel.exists():
            continue
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(daten)
        neu.append(host)
    return neu


def site_icon(site: Site, palette):
    """Das abgelegte Symbol, sonst der Anfangsbuchstabe in den Farben der
    Auswahl (Highlight/HighlightedText — dasselbe Paar, das Qt für
    markierte Zeilen nimmt, also lesbar in hell und dunkel)."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap

    pfad = icon_path(site.host)
    if pfad.is_file():
        bild = QPixmap()
        if bild.loadFromData(pfad.read_bytes()) and not bild.isNull():
            return QIcon(bild)
    bild = QPixmap(_WANTED_SIZE, _WANTED_SIZE)
    bild.fill(QColor(0, 0, 0, 0))
    maler = QPainter(bild)
    maler.setRenderHint(QPainter.RenderHint.Antialiasing)
    maler.setPen(Qt.PenStyle.NoPen)
    maler.setBrush(palette.color(QPalette.ColorRole.Highlight))
    maler.drawRoundedRect(QRectF(1, 1, _WANTED_SIZE - 2, _WANTED_SIZE - 2), 6, 6)
    schrift = QFont()
    schrift.setBold(True)
    schrift.setPixelSize(20)
    maler.setFont(schrift)
    maler.setPen(palette.color(QPalette.ColorRole.HighlightedText))
    maler.drawText(QRectF(0, 0, _WANTED_SIZE, _WANTED_SIZE), Qt.AlignmentFlag.AlignCenter,
                   (site.label[:1] or "?").upper())
    maler.end()
    return QIcon(bild)
