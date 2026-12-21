"""Tests für ``tools/check_deps.py`` — ohne Netz: Die Antwort von OSV
kommt aus einem ``httpx.MockTransport``."""

import importlib.util
import json
from pathlib import Path

import httpx
import pytest

_PFAD = Path(__file__).resolve().parent.parent / "tools" / "check_deps.py"
_spec = importlib.util.spec_from_file_location("check_deps", _PFAD)
cd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cd)


def test_the_lock_file_of_the_repo_pins_every_package() -> None:
    gesperrt = cd.read_lock(cd.LOCK.read_text(encoding="utf-8"))
    assert {"pyside6-essentials", "httpx", "certifi", "anyio", "pyinstaller"} <= set(gesperrt)
    assert "pyside6" not in gesperrt          # das Gesamtpaket mit Chromium nicht


@pytest.mark.parametrize("zeile", ["httpx>=0.27", "httpx", "httpx==", "httpx[http2]==0.29.0"])
def test_a_line_without_a_fixed_version_is_refused(zeile) -> None:
    with pytest.raises(ValueError):
        cd.read_lock(f"# Kopf\n{zeile}\n")


def test_names_are_compared_the_way_pypi_does() -> None:
    gesperrt = cd.read_lock("PySide6_Essentials==6.12.1\n# Kommentar\n\ncertifi==2026.11.20  # Grund\n")
    assert gesperrt == {"pyside6-essentials": "6.12.1", "certifi": "2026.11.20"}


def test_every_difference_is_named() -> None:
    gesperrt = {"certifi": "2026.11.20", "anyio": "4.16.0", "httpx": "0.29.0"}
    installiert = {"certifi": "2026.6.17", "httpx": "0.29.0", "git-filter-repo": "2.47.0",
                   "pip": "26.3.1", "pip-audit": "2.10.1"}
    assert cd.compare(gesperrt, installiert) == [
        "fehlt: anyio==4.16.0", "anders: certifi ist 2026.6.17, gesperrt 2026.11.20",
        "nicht gesperrt: git-filter-repo==2.47.0"]
    assert cd.compare(gesperrt, {**gesperrt, "pip": "1"}) == []


def _osv(antwort) -> tuple[httpx.Client, list[dict]]:
    gefragt = []

    def handler(anfrage: httpx.Request) -> httpx.Response:
        gefragt.append(json.loads(anfrage.content))
        return httpx.Response(200, json=antwort)
    return httpx.Client(transport=httpx.MockTransport(handler)), gefragt


def test_known_vulnerabilities_are_reported_per_package() -> None:
    """So kam es am 2026-12-21 für die damalige .venv."""
    client, gefragt = _osv({"results": [
        {"vulns": [{"id": "GHSA-82r6-8w77-94w6"}, {"id": "PYSEC-2026-4025"}]},
        {"vulns": [{"id": "GHSA-6q48-6c7w-9gw2"}]}, {}]})
    funde = cd.vulnerabilities({"certifi": "2026.6.17", "anyio": "4.14.1", "httpx": "0.29.0"},
                               client)
    assert funde == {"anyio==4.14.1": ["GHSA-82r6-8w77-94w6", "PYSEC-2026-4025"],
                     "certifi==2026.6.17": ["GHSA-6q48-6c7w-9gw2"]}
    assert gefragt[0]["queries"][0] == {"package": {"name": "anyio", "ecosystem": "PyPI"},
                                        "version": "4.14.1"}


def test_an_incomplete_answer_is_no_all_clear() -> None:
    """Fehlt eine Antwort, darf das nicht "keine Lücke" heißen."""
    client, _ = _osv({"results": [{}]})
    with pytest.raises(ValueError):
        cd.vulnerabilities({"certifi": "2026.11.20", "anyio": "4.16.0"}, client)


def test_no_network_means_exit_code_two(monkeypatch, capsys) -> None:
    def kein_netz(*_a, **_k):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(cd, "installed", lambda: cd.read_lock(cd.LOCK.read_text(encoding="utf-8")))
    monkeypatch.setattr(cd, "vulnerabilities", kein_netz)
    assert cd.main() == 2
    assert "OSV nicht erreichbar" in capsys.readouterr().out
