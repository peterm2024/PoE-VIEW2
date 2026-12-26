"""Schmales Edge-Fenster für die Nachschlage-Einträge im Rechtsklick-Menü.

Peter, 2026-12-23: "Können und dürfen wir so eine Art Mini-Browser öffnen
um ohne viel außenrum Infos im Wiki oder poe.ninja anzuzeigen?" — und
dazu: "der muss auch explizit über Settings eingestellt werden, zuvor
überprüft. Evtl. können wir auch den Mobile-View der Seiten nutzen".

**Warum Edge im App-Modus und kein eingebauter Browser:** Qt WebEngine
brächte ein eigenes Chromium mit (die .exe wüchse von gut 50 auf rund
200 MB) und damit dessen Sicherheits-Updates in unsere Pflege. Edge liegt
auf jedem Windows 11 und aktualisiert sich selbst; ``--app=<Adresse>``
öffnet ein Fenster ohne Adressleiste und Tabs.

**Die Seite bleibt unverändert** — nichts wird ausgeblendet, kein fremder
User-Agent vorgegeben. Eine Seite umzubauen (Werbung, Navigation weg)
wäre im Kern Abgrasen (ARCHITEKTUR §4.77). Die "Handy-Ansicht" kommt nur
über die Fensterbreite — verworfen: In 480 px lag poewikis Seitenleiste
über dem Inhalt (keine Handy-Fassung, ``?useformat=mobile`` ändert
nichts), und PoEDB zeigt seine Mod-Tabellen erst breit zweispaltig.
Peter fand 1202 px sichtbar richtig (``DEFAULT_WIDTH``).

**Gemessen an Peters Rechner (2026-12-23, Edge 159, 100 % Skalierung):**

- Läuft Edge schon (bei Peter immer, Hintergrundprozesse), übergibt ein
  neuer Aufruf an den laufenden Prozess, und der IGNORIERT
  ``--window-size``/``--window-position`` (480×900 bestellt, 1149×1420
  bekommen). Mit eigenem ``--user-data-dir`` startet ein eigener Prozess,
  und der hält beides ein.
- Ein ZWEITES Fenster im schon laufenden eigenen Profil ignoriert die
  Vorgaben wieder. Deshalb gibt es nur EIN Fenster: Ein neuer Klick
  schließt das alte (``WM_CLOSE``), wartet, bis sich der Prozess beendet
  (0,2 s gemessen), und startet neu — an der Stelle, an der das alte
  Fenster zuletzt stand.
- Die Fenster gehören dem Prozess, den wir starten (``Popen.pid``); das
  ist der Griff, über den wir sie finden. Nur diese werden geschlossen.
- **Edge meldet ein neues Profil von selbst mit dem Windows-Konto an**
  und schaltet die volle Synchronisierung ein — Erweiterungen,
  Passwörter, Favoriten, Verlauf. Bei Peters erstem Test installierte es
  so seine Add-ons neu und öffnete deren Willkommensseiten in normalen
  Browserfenstern (FALLSTRICKE #124). ``--disable-sync`` und
  ``--disable-extensions`` verhindern Synchronisierung und Add-ons, aber
  nicht die Anmeldung; ``--guest`` und ``--inprivate`` auch nicht (das
  Profil dahinter wurde trotzdem angemeldet). Erst
  ``--disable-features=msImplicitSignin`` hielt es abgemeldet, auch nach
  45 s. Der Name ist nicht dokumentiert; deshalb prüft ``open`` vor
  jedem Start, ob das Profil doch angemeldet ist, und verwirft es dann
  (``signed_in``).
- **Add-ons dürfen sein, aber nur selbst installiert** (Peter,
  2026-12-23: "AdBlock und Co. wären schon gut", Variante B statt seines
  normalen Profils, in dem Größe/Lage und das eine Fenster nicht gingen).
  ``--disable-extensions`` ist deshalb wieder weg; ohne Synchronisierung
  kommt trotzdem nichts aus dem Konto (gegen ein Wegwerf-Profil geprüft,
  45 s: abgemeldet, keine Erweiterungen). ``open_setup`` öffnet das
  Profil einmal als normales Fenster im Add-on-Store von Microsoft.

**Größe und Zustand getrennt** (Peter, 2026-12-26: "Die Größe sollte
natürlich die nicht maximierte Größe sein und der Zustand unabhängig
davon, der Bildschirm auf dem es maximiert war"). Bis dahin wurde nur
``GetWindowRect`` gemerkt: Maximiert war das der ganze Bildschirm, und das
nächste Fenster ging in dieser Größe, aber nicht maximiert auf. Gemessen
am 2026-12-26 auf einem unsichtbaren Desktop:

- ``--start-maximized`` neben ``--window-size`` wirkt nicht. Darum startet
  Edge in der normalen Größe, und wir maximieren das Fenster, sobald es da
  ist; das hielt.
- ``GetWindowPlacement`` nennt die normale Größe auch im maximierten
  Zustand, aber um die Taskleiste verschoben (bei Peter links, 82 px) —
  und zwar um die des Bildschirms, auf dem der NORMALE Platz liegt.
- Der kann ein anderer sein als der, auf dem das Fenster maximiert ist.
  Dann ziehen wir den Platz dorthin, sonst maximierte es sich beim
  nächsten Mal auf dem falschen.

**Eigene Einträge im Rechtsklick-Menü** (Peter, 2026-12-26: "Ich würde
gerne aber per Rechtsklick auch im selben Fenster öffnen"). Das geht nur
über eine Erweiterung. Sie wird bei jedem Start mitgegeben
(``--load-extension``, §write_menu_extension) und darf nur Menüeinträge
anlegen, keine Seite lesen. Gemessen auf einem unsichtbaren Desktop:

- Edge schaltet sie ab dem zweiten Start ab, solange im Profil der
  Entwicklermodus aus ist (``disable_reasons`` 1 << 24). Den schützt Edge
  mit einer Prüfsumme gegen fremde Programme; daran drehen wir nicht, der
  Nutzer legt ihn einmal auf edge://extensions um. Bis dahin geben wir
  sie nicht mit (``developer_mode``): Sonst wären die Einträge einmal da
  und dann weg. Mit Entwicklermodus blieb sie, ohne Hinweisfenster.
- Auf der freien Seite hat Edge selbst "Zurück", auf Bildern und
  markiertem Text nicht: Nur dort steht unser "Back".
- Zwei Einträge im selben Menü fasst Edge zu einem Untermenü zusammen.
  Deshalb hat ein Link nur "Open link in this window" und ein Bild nur
  "View picture" (Peter, 2026-12-26: "auch bei Bildern"). Beide zusammen
  kommen auf einem Bild, das ein Link ist, und "Back" zu "View picture",
  wo das Bild allein im Fenster steht (erkannt an der Dateiendung).
- Chrome hat ``--load-extension`` abgeschafft. Folgt Edge, fehlen nur die
  Einträge.

Bei anderer Skalierung als 100 % ist die Umrechnung zwischen Qts
logischen Punkten (an Edge übergeben) und ``GetWindowRect`` (physische
Pixel) nicht nachgemessen.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import QRect, QTimer

from poe_view import config

log = logging.getLogger(__name__)

# 480 war zu schmal (Peter, 2026-12-23: "doch ein bisschen zu klein"):
# poewikis feste Seitenleiste schob sich über den Inhalt. Peter zog das
# Fenster dann selbst zurecht: "1202px Breite scheint ganz gut zu
# funktionieren" (PoEDB-Modifier-Seite zweispaltig). Gemerkt wurden 1216 —
# ``GetWindowRect`` zählt Windows 11s unsichtbare Ränder mit, und
# ``--window-size`` meint dieselbe Größe (480 bestellt, 480 gemessen).
DEFAULT_WIDTH = 1216
# Chromiums Platten-Cache wüchse sonst auf mehrere hundert MB — für ein
# Nachschlagefenster reichen 50.
_DISK_CACHE_BYTES = 50 * 1024 * 1024
# So lange warten wir höchstens, bis das alte Fenster samt Prozess weg ist
# (gemessen 0,2 s); danach wird trotzdem gestartet.
_CLOSE_TIMEOUT_MS = 3000
_POLL_MS = 50
# So oft wird nachgesehen, wo das offene Fenster steht: Schließt der
# Nutzer es selbst mit X, wäre eine eben gezogene Größe sonst verloren
# (Peter, 2026-12-23: "Die Breite passt noch nicht" — der alte, gemerkte
# Platz hatte gewonnen).
_WATCH_MS = 2000
# So lange warten wir auf das neue Fenster, um es zu maximieren.
_APPEAR_TIMEOUT_MS = 15_000


class Place(NamedTuple):
    """``rect`` ist immer die NICHT maximierte Größe; maximiert wird auf dem
    Bildschirm, auf dem sie liegt."""
    rect: QRect
    maximized: bool = False


def profile_dir() -> Path:
    """Eigenes Edge-Profil — als Funktion, damit die Test-Fixture
    ``APP_DATA_DIR`` umbiegen kann (CLAUDE.md, Tests).

    Bis 2026-12-25 lag es neben ``cache``. Ließ es sich beim Start nicht
    umziehen, weil noch ein Edge-Fenster daran hing, gilt der alte Ort
    weiter: Ein neues, leeres Profil hätte weder Anmeldungen noch Add-ons,
    und der Umzug käme danach nie mehr zustande (§cache_folder)."""
    neu, alt = config.cache_dir() / "edge-window", config.APP_DATA_DIR / "edge-window"
    return alt if alt.is_dir() and not neu.exists() else neu


def _registry_edge() -> Path | None:
    try:
        import winreg
    except ImportError:
        return None
    schluessel = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"
    for wurzel in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(wurzel, schluessel) as key:
                wert, _ = winreg.QueryValueEx(key, "")
        except OSError:
            continue
        if wert:
            return Path(str(wert).strip('"'))
    return None


def _standard_edge_paths() -> list[Path]:
    pfade = []
    for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        basis = os.environ.get(variable)
        if basis:
            pfade.append(Path(basis) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    return pfade


def find_edge() -> Path | None:
    """Pfad zur ``msedge.exe`` oder None. Erst der Eintrag, den Windows
    selbst zum Starten nutzt (App Paths), dann die üblichen Orte."""
    kandidaten = [p for p in [_registry_edge()] if p] + _standard_edge_paths()
    for pfad in kandidaten:
        if pfad.is_file():
            return pfad
    return None


# Microsofts eigener Add-on-Store — kein Drittanbieter; welches Add-on
# der Nutzer dort holt, entscheidet er.
ADDON_STORE_URL = "https://microsoftedge.microsoft.com/addons/Microsoft-Edge-Extensions-Home"


def _profile_flags(profile: Path) -> list[str]:
    return [f"--user-data-dir={profile}", f"--disk-cache-size={_DISK_CACHE_BYTES}",
            "--no-first-run", "--no-default-browser-check",
            # Kein Konto, keine Synchronisierung (Docstring).
            "--disable-sync", "--disable-features=msImplicitSignin"]


_MENU_FILES = {
    "manifest.json": """{
  "manifest_version": 3,
  "name": "PoE-VIEW2 menu",
  "description": "Adds 'Open link in this window', 'View picture' and 'Back' to the right-click menu.",
  "version": "1.0",
  "permissions": ["contextMenus"],
  "background": {"service_worker": "menu.js"}
}
""",
    "menu.js": """const build = () => chrome.contextMenus.removeAll(() => {
  const add = (entry) => chrome.contextMenus.create(entry, () => void chrome.runtime.lastError);
  add({id: "here", title: "Open link in this window", contexts: ["link"]});
  add({id: "picture", title: "View picture", contexts: ["image"]});
  add({id: "back", title: "Back", contexts: ["selection"]});
  // A picture on its own in the window, as after "View picture".
  add({id: "back-picture", title: "Back", contexts: ["image"],
       documentUrlPatterns: ["png", "jpg", "jpeg", "gif", "webp", "avif"]
         .map((type) => `*://*/*.${type}*`)});
});
chrome.runtime.onInstalled.addListener(build);
chrome.runtime.onStartup.addListener(build);
chrome.contextMenus.onClicked.addListener((info, tab) => {
  const url = {here: info.linkUrl, picture: info.srcUrl}[info.menuItemId];
  const done = url ? chrome.tabs.update(tab.id, {url}) : chrome.tabs.goBack(tab.id);
  done.catch(() => {});   // nothing to go back to, or a link Edge won't open
});
""",
}


def developer_mode(profile: Path) -> bool:
    """Hat der Nutzer den Entwicklermodus im Profil eingeschaltet? Nur lesen,
    nie setzen (Modul-Docstring)."""
    try:
        daten = json.loads((profile / "Default" / "Secure Preferences")
                           .read_text(encoding="utf-8"))
        return daten["extensions"]["ui"]["developer_mode"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def write_menu_extension() -> Path | None:
    """Die Erweiterung mit unseren Menüeinträgen (Modul-Docstring) in den
    Cache-Ordner schreiben. ``None``, wenn das nicht geht: Dann öffnet das
    Fenster ohne sie. Nicht als Datei beigelegt, weil die .exe sich bei
    jedem Start in einen anderen Ordner entpackt, und der Ordner ist für
    Edge die Kennung der Erweiterung.

    Er heißt deshalb nach dem Inhalt: Unter derselben Kennung führt Edge das
    zuerst gesehene Skript weiter aus, auch bei neuer Versionsnummer
    (FALLSTRICKE #134)."""
    inhalt_kennung = hashlib.sha256("".join(_MENU_FILES.values()).encode()).hexdigest()[:8]
    ordner = config.cache_dir() / f"edge-menu-{inhalt_kennung}"
    if "," in str(ordner):              # trennt bei Edge zwei Erweiterungen
        return None
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        for name, inhalt in _MENU_FILES.items():
            (ordner / name).write_text(inhalt, encoding="utf-8", newline="\n")
    except OSError as fehler:
        log.warning("Edge-Menüeinträge nicht angelegt: %s", fehler)
        return None
    for alt in config.cache_dir().glob("edge-menu*"):
        if alt != ordner:
            shutil.rmtree(alt, ignore_errors=True)
    return ordner


def launch_args(edge: Path, url: str, rect: QRect, profile: Path) -> list[str]:
    return [str(edge), f"--app={url}",
            f"--window-position={rect.x()},{rect.y()}",
            f"--window-size={rect.width()},{rect.height()}",
            *_profile_flags(profile)]


def setup_args(edge: Path, profile: Path) -> list[str]:
    """Dasselbe Profil als NORMALES Fenster (mit Adressleiste und
    Erweiterungs-Knopf) im Add-on-Store — zum einmaligen Einrichten."""
    return [str(edge), ADDON_STORE_URL, *_profile_flags(profile)]


def signed_in(profile: Path) -> bool:
    """Hat Edge das Profil doch mit einem Konto verbunden? Steht in
    ``Default/Preferences`` unter ``account_info``."""
    try:
        daten = json.loads((profile / "Default" / "Preferences").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool(isinstance(daten, dict) and daten.get("account_info"))


def place_beside(main: QRect, available: QRect, width: int = DEFAULT_WIDTH) -> QRect:
    """Rechts neben dem Hauptfenster, so hoch wie es; passt das nicht auf
    den Bildschirm, links daneben; passt auch das nicht, an den rechten
    Bildschirmrand (dann über dem Hauptfenster)."""
    width = min(width, available.width())
    top = max(main.top(), available.top())
    height = min(main.bottom(), available.bottom()) - top + 1
    if height < 200:
        top, height = available.top(), available.height()
    if main.right() + width <= available.right():
        x = main.right() + 1
    elif main.left() - width >= available.left():
        x = main.left() - width
    else:
        x = available.right() - width + 1
    return QRect(x, top, width, height)


def usable_saved(saved: QRect | None, screens: list[QRect]) -> bool:
    """Ein gemerkter Platz zählt nur, wenn er noch zu einem guten Teil
    auf einem Bildschirm liegt — sonst ginge das Fenster nach einem
    Monitorwechsel unsichtbar auf."""
    if saved is None or saved.width() < 100 or saved.height() < 100:
        return False
    flaeche = saved.width() * saved.height()
    return any((saved & s).width() * (saved & s).height() >= flaeche // 2 for s in screens)


def on_screen(rect: QRect, screen: QRect) -> QRect:
    """``rect`` in gleicher Größe auf ``screen``: unverändert, wenn seine
    Mitte schon dort liegt, sonst mittig und höchstens so groß wie er."""
    if screen.contains(rect.center()):
        return rect
    w, h = min(rect.width(), screen.width()), min(rect.height(), screen.height())
    return QRect(screen.x() + (screen.width() - w) // 2, screen.y() + (screen.height() - h) // 2,
                 w, h)


def split_old_place(saved: QRect, screens: list[QRect]) -> Place:
    """Ein vor dem 2026-12-26 gemerkter Platz, ohne Zustand: Deckt er einen
    ganzen Bildschirm ab, war das Fenster dort maximiert, und die normale
    Größe ist verloren — dann die ab Werk, auf diesem Bildschirm."""
    for s in screens:
        if saved.contains(s):
            w, h = min(DEFAULT_WIDTH, s.width()), round(s.height() * 0.85)
            return Place(QRect(s.x() + (s.width() - w) // 2, s.y() + (s.height() - h) // 2, w, h),
                         True)
    return Place(saved)


class _Win32:
    """Die Fensteraufrufe, die wir brauchen — eigene Klasse, damit Tests sie
    ersetzen können."""

    def windows_of(self, pid: int) -> list[int]:
        if sys.platform != "win32":
            return []
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        gefunden: list[int] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def rueckruf(hwnd, _):
            besitzer = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(besitzer))
            if besitzer.value == pid and user32.IsWindowVisible(hwnd) \
                    and user32.GetWindowTextLengthW(hwnd):
                gefunden.append(hwnd)
            return True

        user32.EnumWindows(rueckruf, 0)
        return gefunden

    def place(self, hwnd: int) -> Place | None:
        """``None`` auch, solange es minimiert ist: Dann steht es bei
        -32000, und der zuletzt gesehene Platz soll gelten."""
        if sys.platform != "win32":
            return None
        from ctypes import wintypes
        # Eigene Instanz: ``ctypes.windll`` teilen sich alle Module, und die
        # Bildschirm-Griffe brauchen einen gesetzten Rückgabetyp (64 Bit).
        user32 = ctypes.WinDLL("user32")

        class Placement(ctypes.Structure):
            _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT),
                        ("showCmd", wintypes.UINT), ("ptMinPosition", wintypes.POINT),
                        ("ptMaxPosition", wintypes.POINT), ("rcNormalPosition", wintypes.RECT)]

        class MonitorInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.MonitorFromWindow.restype = wintypes.HANDLE
        user32.MonitorFromRect.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        user32.MonitorFromRect.restype = wintypes.HANDLE
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]

        def als_qrect(r) -> QRect:
            return QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)

        def monitor(griff) -> MonitorInfo | None:
            info = MonitorInfo()
            info.cbSize = ctypes.sizeof(info)
            return info if user32.GetMonitorInfoW(griff, ctypes.byref(info)) else None

        if user32.IsIconic(hwnd):
            return None
        if not user32.IsZoomed(hwnd):
            r = wintypes.RECT()
            return Place(als_qrect(r)) if user32.GetWindowRect(hwnd, ctypes.byref(r)) else None
        stand = Placement()
        stand.length = ctypes.sizeof(stand)
        if not user32.GetWindowPlacement(hwnd, ctypes.byref(stand)):
            return None
        normal = als_qrect(stand.rcNormalPosition)
        naechster = 2                                   # MONITOR_DEFAULTTONEAREST
        seiner = monitor(user32.MonitorFromRect(ctypes.byref(stand.rcNormalPosition), naechster))
        if seiner is not None:
            normal.translate(seiner.rcWork.left - seiner.rcMonitor.left,
                             seiner.rcWork.top - seiner.rcMonitor.top)
        hier = monitor(user32.MonitorFromWindow(hwnd, naechster))
        return Place(on_screen(normal, als_qrect(hier.rcWork)) if hier is not None else normal,
                     True)

    def maximize(self, hwnd: int) -> None:
        if sys.platform == "win32":
            # Async: wartet nicht, falls Edge beim Laden gerade nicht antwortet.
            ctypes.windll.user32.ShowWindowAsync(hwnd, 3)  # SW_MAXIMIZE

    def close(self, hwnd: int) -> None:
        if sys.platform == "win32":
            ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE


class CompactBrowser:
    """Genau ein Edge-Fenster ohne Adressleiste. ``open`` ersetzt ein offenes
    Fenster; ``close`` schließt es (beim Beenden von PoE-VIEW2).

    ``on_place`` bekommt jeden neuen Platz (§Place) — damit ihn der Aufrufer
    über Sitzungen merken kann. ``on_failed`` bekommt die Adresse, wenn Edge nicht startet; der
    Aufrufer öffnet sie dann im normalen Browser."""

    def __init__(self, *, popen: Callable = subprocess.Popen, win32: _Win32 | None = None,
                 on_place: Callable[[Place], None] | None = None,
                 on_failed: Callable[[str], None] | None = None) -> None:
        self._popen = popen
        self._win32 = win32 or _Win32()
        self._on_place = on_place
        self._on_failed = on_failed
        self._process = None
        self._pending: tuple[list[str], str, Place | None] | None = None
        # Nur das Nachschlage-Fenster merkt sich seinen Platz, nicht das
        # Einrichtungsfenster für Add-ons.
        self._tracking = False
        self._timer = QTimer()
        self._timer.setInterval(_POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._waited_ms = 0
        self._seen: Place | None = None
        self._watch = QTimer()
        self._watch.setInterval(_WATCH_MS)
        self._watch.timeout.connect(self._remember_place)
        # Läuft, bis das neue Fenster da und maximiert ist.
        self._maximizing = QTimer()
        self._maximizing.setInterval(_POLL_MS)
        self._maximizing.timeout.connect(self._maximize_when_there)
        self._appear_ms = 0

    def _alive(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def current_place(self) -> Place | None:
        """Wo das offene Fenster gerade steht (vom Nutzer verschoben oder
        nicht), sonst None."""
        if not self._alive() or self._maximizing.isActive():
            return None                 # noch nicht maximiert: der Stand trügt
        for hwnd in self._win32.windows_of(self._process.pid):
            place = self._win32.place(hwnd)
            if place is not None:
                return place
        return None

    def _maximize_when_there(self) -> None:
        self._appear_ms += _POLL_MS
        fenster = self._win32.windows_of(self._process.pid) if self._alive() else []
        for hwnd in fenster:
            self._win32.maximize(hwnd)
        if fenster or not self._alive() or self._appear_ms >= _APPEAR_TIMEOUT_MS:
            self._maximizing.stop()

    def _remember_place(self) -> None:
        """Jede Änderung von Lage, Größe oder Zustand sofort melden, solange das
        Fenster offen ist; danach ruhen."""
        if not self._alive():
            self._watch.stop()
            return
        if not self._tracking:
            return
        place = self.current_place()
        if place is not None and place != self._seen:
            self._seen = place
            if self._on_place is not None:
                self._on_place(place)

    def _close_windows(self) -> bool:
        """Schließt die Fenster unseres Prozesses; True, wenn es welche gab."""
        if not self._alive():
            return False
        self._remember_place()
        fenster = self._win32.windows_of(self._process.pid)
        for hwnd in fenster:
            self._win32.close(hwnd)
        return bool(fenster)

    def open(self, edge: Path, url: str, place: Place) -> None:
        """``place`` ist der gewünschte Platz; steht schon ein Fenster
        offen, gewinnt dessen aktueller (der Nutzer hat es vielleicht
        verschoben oder maximiert)."""
        place = (self.current_place() if self._tracking else None) or place
        self._start(launch_args(edge, url, place.rect, profile_dir()), url, place)

    def open_setup(self, edge: Path) -> None:
        """Das Profil als normales Fenster im Add-on-Store öffnen. Ein
        offenes Nachschlage-Fenster geht dafür zu (derselbe Prozess)."""
        self._start(setup_args(edge, profile_dir()), ADDON_STORE_URL, None)

    def _start(self, args: list[str], url: str, place: Place | None) -> None:
        """``place`` None: das Einrichtungsfenster, das sich keinen merkt."""
        if self._close_windows():
            # Erst starten, wenn der alte Prozess weg ist — sonst übergibt
            # Edge an ihn und vergisst Größe und Lage (Modul-Docstring).
            self._pending = (args, url, place)
            self._waited_ms = 0
            self._timer.start()
        else:
            self._launch(args, url, place)

    def _poll(self) -> None:
        self._waited_ms += _POLL_MS
        if self._alive() and self._waited_ms < _CLOSE_TIMEOUT_MS:
            return
        self._timer.stop()
        if self._alive():
            log.warning("Edge-Fenster schloss nicht innerhalb von %d ms — starte trotzdem",
                        _CLOSE_TIMEOUT_MS)
        pending, self._pending = self._pending, None
        if pending is not None:
            self._launch(*pending)

    def _launch(self, args: list[str], url: str, place: Place | None) -> None:
        profil = profile_dir()
        if signed_in(profil):
            # Unser eigenes Profil, und angemeldet darf es nie sein: Es
            # trüge sonst Passwörter und Verlauf des Kontos in sich.
            log.warning("Edge-Profil %s war mit einem Konto angemeldet — verworfen", profil)
            shutil.rmtree(profil, ignore_errors=True)
        # Erst hier: Ein eben geschlossenes Einrichtungsfenster hat den
        # Entwicklermodus erst beim Beenden gespeichert.
        if place is not None and developer_mode(profil):
            if menue := write_menu_extension():
                args = [*args, f"--load-extension={menue}"]
        try:
            self._process = self._popen(args)
            self._seen = None
            self._tracking = place is not None
            self._watch.start()
            self._maximizing.stop()
            if place is not None and place.maximized:
                self._appear_ms = 0
                self._maximizing.start()
        except OSError:
            log.exception("Edge-Fenster ließ sich nicht starten")
            self._process = None
            # Das Einrichtungsfenster nicht im normalen Browser nachholen:
            # Dort landete das Add-on im falschen Profil.
            if self._on_failed is not None and place is not None:
                self._on_failed(url)

    def close(self) -> None:
        self._timer.stop()
        self._pending = None
        self._close_windows()
        self._watch.stop()
        self._maximizing.stop()
