"""Tests für das vollständige-oder-gar-nicht-Schreiben der Cache-Dateien
(Peter, 2026-08-04: "Hab gerade gesehen, dass ich mehrere Instanzen von
PoE-VIEW gleichzeitig offen hatte. Konsequenzen?").

Der springende Punkt ist nicht, dass Schreiben funktioniert — das tat es
vorher auch. Geprüft wird der Fall, in dem es MISSLINGT: Dann muss die
bisherige Datei unangetastet auf ihrem letzten gültigen Stand bleiben.
"""

import json

import pytest

from poe_view.services import atomic_json, data_cache, price_cache
from poe_view.api.ninja import PriceIndex


def _kaputt_beim_schreiben(monkeypatch) -> None:
    """Die Nebendatei entsteht, das Schreiben bricht nach ein paar Zeichen
    ab — wie bei voller Platte."""
    echt = atomic_json.Path.open

    class Kaputt:
        def __init__(self, datei):
            self.datei = datei

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.datei.close()

        def write(self, text):
            self.datei.write(text[:3])
            raise OSError("Platte voll")

    def oeffnen(self, mode="r", *args, **kwargs):
        datei = echt(self, mode, *args, **kwargs)
        return Kaputt(datei) if "w" in mode else datei     # Lesen bleibt heil
    monkeypatch.setattr("pathlib.Path.open", oeffnen)


def _spion(monkeypatch, gesehen: list) -> None:
    """Merkt sich jede geöffnete Datei."""
    echt = atomic_json.Path.open

    def spy(self, *args, **kwargs):
        gesehen.append(self.name)
        return echt(self, *args, **kwargs)
    monkeypatch.setattr("pathlib.Path.open", spy)


def test_write_json_replaces_the_file_completely(tmp_path) -> None:
    path = tmp_path / "cache.json"
    atomic_json.write_json(path, {"a": 1})
    atomic_json.write_json(path, {"b": 2})

    assert json.loads(path.read_text(encoding="utf-8")) == {"b": 2}


@pytest.mark.parametrize("kaputt", [b'{"a": [1, 2', b"\0" * 200])
def test_a_damaged_file_is_kept_aside_instead_of_overwritten(tmp_path, kaputt) -> None:
    """Wer sie las, bekam nichts; ohne die Kopie wäre der Rest endgültig weg."""
    path = tmp_path / "atlas.json"
    path.write_bytes(kaputt)
    atomic_json.write_json(path, {"b": 2})
    assert (tmp_path / "atlas.json.unreadable").read_bytes() == kaputt
    assert json.loads(path.read_text(encoding="utf-8")) == {"b": 2}


@pytest.mark.parametrize("heil", [b"{}", b'{"a": 1}\r\n', b"[]", b""])
def test_an_intact_or_empty_file_is_simply_replaced(tmp_path, heil) -> None:
    path = tmp_path / "atlas.json"
    path.write_bytes(heil)
    atomic_json.write_json(path, {"b": 2})
    assert [p.name for p in tmp_path.iterdir()] == ["atlas.json"]


def test_a_failed_write_leaves_the_previous_file_intact(tmp_path, monkeypatch) -> None:
    """Der eigentliche Zweck: Absturz, Stromausfall oder eine zweite
    Instanz mitten im Schreibvorgang dürfen keine abgeschnittene Datei
    hinterlassen. Vorher wurde direkt in die Zieldatei geschrieben — dort
    stand danach ein Fragment."""
    path = tmp_path / "cache.json"
    atomic_json.write_json(path, {"wertvoll": "bleibt"})

    _kaputt_beim_schreiben(monkeypatch)
    with pytest.raises(OSError):
        atomic_json.write_json(path, {"neu": "geht schief"})

    assert json.loads(path.read_text(encoding="utf-8")) == {"wertvoll": "bleibt"}


def test_a_failed_write_leaves_no_leftover_temp_file(tmp_path, monkeypatch) -> None:
    """Sonst sammelten sich neben einer 52-MB-Datei beliebig viele
    52-MB-Leichen an."""
    path = tmp_path / "cache.json"

    _kaputt_beim_schreiben(monkeypatch)
    with pytest.raises(OSError):
        atomic_json.write_json(path, {"neu": "geht schief"})

    assert list(tmp_path.iterdir()) == []


def test_two_writers_do_not_share_a_temp_file(tmp_path, monkeypatch) -> None:
    """Die Nebendatei trägt die Prozess-ID: Zwei gleichzeitig laufende
    Instanzen schreiben nicht in dieselbe Zwischendatei, sonst wäre das
    Problem nur verschoben."""
    seen = []
    _spion(monkeypatch, seen)
    monkeypatch.setattr(atomic_json.os, "getpid", lambda: 4711)
    atomic_json.write_json(tmp_path / "cache.json", {"a": 1})

    assert seen[0] == "cache.json.4711.tmp"     # danach nur ein Blick auf die alte Datei


# --- Wiederholung, wenn ein LESER das Ersetzen blockiert (2026-08-07) ---
#
# Im Log eines Spielabends standen zwei PermissionError [WinError 5] auf
# os.replace. Ursache war ein zweiter Prozess, der die 67-MB-Datei zum
# Lesen geoeffnet hatte. Windows laesst MoveFileEx auf eine offene Datei
# nicht zu, und Pythons open() gibt sie nicht zum Loeschen frei. Ein
# Virenscanner auf einer frisch geschriebenen 67-MB-Datei verhaelt sich
# genauso.

def test_a_briefly_blocked_replace_is_retried(tmp_path, monkeypatch) -> None:
    """Der Leser ist gleich wieder weg — beim zweiten Anlauf klappt es."""
    path = tmp_path / "cache.json"
    atomic_json.write_json(path, {"alt": True})

    real = atomic_json.os.replace
    versuche = []

    def stoerrisch(src, dst):
        versuche.append(src)
        if len(versuche) < 3:
            raise PermissionError("[WinError 5] Zugriff verweigert")
        return real(src, dst)

    monkeypatch.setattr(atomic_json.os, "replace", stoerrisch)
    monkeypatch.setattr(atomic_json.time, "sleep", lambda _s: None)

    atomic_json.write_json(path, {"neu": True})

    assert len(versuche) == 3
    assert json.loads(path.read_text(encoding="utf-8")) == {"neu": True}


def test_a_permanently_blocked_replace_still_fails(tmp_path, monkeypatch) -> None:
    """Wer dauerhaft blockiert, blockiert dauerhaft — dann hilft auch
    Warten nicht. Ein stillschweigend verschlucktes Scheitern waere hier
    das Schlimmste: Der Aufrufer glaubte, gespeichert zu haben."""
    path = tmp_path / "cache.json"
    atomic_json.write_json(path, {"wertvoll": "bleibt"})

    def nie(src, dst):
        raise PermissionError("[WinError 5] Zugriff verweigert")

    monkeypatch.setattr(atomic_json.os, "replace", nie)
    monkeypatch.setattr(atomic_json.time, "sleep", lambda _s: None)

    with pytest.raises(PermissionError):
        atomic_json.write_json(path, {"neu": "geht schief"})

    assert json.loads(path.read_text(encoding="utf-8")) == {"wertvoll": "bleibt"}
    assert list(tmp_path.iterdir()) == [path]  # keine Nebendatei uebrig


def test_the_retries_stay_within_a_second(tmp_path) -> None:
    """``_persist_cache`` laeuft synchron im GUI-Thread. Ein blockierter
    Speichervorgang darf die Oberflaeche nicht spuerbar anhalten."""
    assert sum(atomic_json._RETRY_DELAYS_S) <= 1.0


def test_only_the_replace_is_retried_not_the_serialising(tmp_path, monkeypatch) -> None:
    """Die Nebendatei liegt fertig da — sie erneut zu schreiben waere
    verschwendete Zeit und wuerde den Speichervorgang bei jedem Versuch
    verlaengern."""
    path = tmp_path / "cache.json"
    schreibvorgaenge = []
    real_replace = atomic_json.os.replace
    versuche = []

    def stoerrisch(src, dst):
        versuche.append(src)
        if len(versuche) < 3:
            raise PermissionError("blockiert")
        return real_replace(src, dst)

    _spion(monkeypatch, schreibvorgaenge)
    monkeypatch.setattr(atomic_json.os, "replace", stoerrisch)
    monkeypatch.setattr(atomic_json.time, "sleep", lambda _s: None)

    atomic_json.write_json(path, {"a": 1})

    assert len(versuche) == 3
    assert sum(name.endswith(".tmp") for name in schreibvorgaenge) == 1


def test_the_data_cache_writes_through_the_atomic_path(tmp_path, monkeypatch) -> None:
    """Verdrahtung statt nur Baustein: Die Funktion nützt nichts, wenn
    der Daten-Cache weiter direkt schreibt."""
    calls = []
    # write_chunks: der Cache schreibt seinen JSON-Text Fach für Fach.
    monkeypatch.setattr(atomic_json, "write_chunks",
                        lambda path, chunks: calls.append(path))

    data_cache.save(data_cache.CachedData(), tmp_path / "data.json")

    assert calls == [tmp_path / "data.json"]


def test_the_price_cache_writes_through_the_atomic_path(tmp_path, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(price_cache, "_cache_file", lambda: tmp_path / "prices.json")
    monkeypatch.setattr(atomic_json, "write_json",
                        lambda path, payload: calls.append(path))

    price_cache.save("Standard", PriceIndex())

    assert calls == [tmp_path / "prices.json"]


def test_chunks_are_written_one_after_another(tmp_path) -> None:
    path = tmp_path / "cache.json"
    atomic_json.write_chunks(path, iter(['{"a": ', "[1, 2]", ', "b": "\u00e4"}']))
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": [1, 2], "b": "\u00e4"}


def test_a_chunk_that_fails_midway_leaves_the_previous_file(tmp_path) -> None:
    """Der Daten-Cache erzeugt seine Stücke erst beim Schreiben — ein
    Fehler mittendrin darf nichts Halbes hinterlassen."""
    path = tmp_path / "cache.json"
    atomic_json.write_json(path, {"wertvoll": "bleibt"})

    def stuecke():
        yield '{"neu": '
        raise OSError("Platte voll")
    with pytest.raises(OSError):
        atomic_json.write_chunks(path, stuecke())
    assert json.loads(path.read_text(encoding="utf-8")) == {"wertvoll": "bleibt"}
    assert list(tmp_path.iterdir()) == [path]


def test_stale_temp_files_are_removed_but_fresh_ones_stay(tmp_path) -> None:
    """Am 2026-10-06 lagen bei Peter vier Reste von je 77 MB neben dem
    Cache. Eine frische Nebendatei kann einer zweiten Instanz gehören, die
    gerade schreibt — die bleibt."""
    import os
    import time
    path = tmp_path / "data-cache-X.json"
    path.write_text("{}", encoding="utf-8")
    alt = tmp_path / "data-cache-X.json.2572.tmp"
    frisch = tmp_path / "data-cache-X.json.9999.tmp"
    fremd = tmp_path / "data-cache-X.json.backup.tmp"     # kein Prozess-Muster
    for f in (alt, frisch, fremd):
        f.write_text("x", encoding="utf-8")
    vor_zwei_stunden = time.time() - 7200
    os.utime(alt, (vor_zwei_stunden, vor_zwei_stunden))
    os.utime(fremd, (vor_zwei_stunden, vor_zwei_stunden))
    assert atomic_json.remove_stale_temp(path) == 1
    assert sorted(f.name for f in tmp_path.iterdir()) == sorted(
        [path.name, frisch.name, fremd.name])


def test_loading_the_data_cache_cleans_up_stale_temp_files(tmp_path) -> None:
    import os
    import time
    path = tmp_path / "data.json"
    data_cache.save(data_cache.CachedData(), path)
    rest = tmp_path / "data.json.123.tmp"
    rest.write_text("x", encoding="utf-8")
    os.utime(rest, (time.time() - 7200, time.time() - 7200))
    assert data_cache.load(path) is not None
    assert not rest.exists()
