"""Tests für den Update-Hinweis der Module (§4.57,
``services/extra_updates.py``). Kein Test spricht mit GitHub: Alle Antworten
kommen aus einem ``httpx.MockTransport``.
"""

import json

import httpx
import pytest

from poe_view import config
from poe_view.extras import loader
from poe_view.services import extra_updates, update_check
from poe_view.services.api_worker import ApiWorker, CheckUpdateJob
from poe_view.services.extra_updates import ExtraUpdate, Installed
from poe_view.ui.main_window import MainWindow

_URL = "https://github.com/peterm2024/PoE-VIEW2-extras/releases/tag/2027-01-05"
_ATLAS = Installed("atlas", "🧭 Atlas", "1.0")
_LAB = Installed("lab", "🏆 Lab", "1.0")


def _github(module, calls=None, tag="2027-01-05", api_status=200):
    """``module``: Schlüssel → extra.json, Statuscode oder Ausnahme."""
    def antwort(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(str(request.url))
        if request.url.host == "api.github.com":
            return httpx.Response(api_status, json={"tag_name": tag, "html_url": _URL})
        teile = request.url.path.split("/")
        assert teile[:4] == ["", "peterm2024", "PoE-VIEW2-extras", tag]
        assert teile[4] == "src" and teile[6] == "extra.json"
        was = module.get(teile[5].removeprefix("pvx_"), 404)
        if was is None:
            raise httpx.ConnectError("kein Netz", request=request)
        if isinstance(was, int):
            return httpx.Response(was)
        return httpx.Response(200, content=was) if isinstance(was, bytes) else httpx.Response(200, json=was)
    return httpx.Client(transport=httpx.MockTransport(antwort))


def _json(version, api="1.0"):
    return {"key": "x", "version": version, "api": api}


def _check(module, *installed, api=(1, 0), now=1000.0, **mehr):
    return extra_updates.check(_github(module, **mehr), installed, api=api, now=now)


def test_only_the_module_with_a_newer_version_is_reported() -> None:
    assert _check({"atlas": _json("1.1"), "lab": _json("1.0")}, _ATLAS, _LAB) == [
        ExtraUpdate("🧭 Atlas", "1.0", "1.1", _URL, needs_newer_app=False)]


@pytest.mark.parametrize("neu, alt, erwartet", [
    ("1.10", "1.9", True), ("1.9", "1.10", False), ("1.0.1", "1.0", True),
    ("1.1", "neu", False), ("neu", "1.0", False), ("1.1<b>", "1.0", False),
])
def test_versions_are_compared_as_numbers(neu, alt, erwartet) -> None:
    assert bool(_check({"atlas": _json(neu)}, _ATLAS._replace(version=alt))) is erwartet


@pytest.mark.parametrize("api, erwartet", [
    ("1.0", [False]), ("1.2", [False]), ("1.3", [True]), ("2.0", [True]),
    ("0.9", []),            # für ein älteres PoE-VIEW2: liefe hier nicht
    ("neu", []),
])
def test_it_says_when_poe_view2_has_to_be_updated_first(api, erwartet) -> None:
    neuere = _check({"atlas": _json("1.1", api)}, _ATLAS, api=(1, 2))
    assert [u.needs_newer_app for u in neuere] == erwartet


def test_without_extras_nobody_is_asked() -> None:
    calls = []
    assert _check({}, calls=calls) == [] and calls == []


def test_only_the_extras_in_use_are_asked_about_and_only_once_in_six_hours() -> None:
    calls = []
    module = {"atlas": _json("1.1"), "lab": _json("1.1")}
    _check(module, _ATLAS, calls=calls)
    assert [c.rsplit("/", 2)[-2] for c in calls] == ["releases", "pvx_atlas"]
    assert len(_check(module, _ATLAS, calls=calls)) == 1
    assert len(calls) == 2
    # Ein Modul dazugelegt: nur nach dem einen fragen.
    assert len(_check(module, _ATLAS, _LAB, calls=calls)) == 2
    assert [c.rsplit("/", 2)[-2] for c in calls[2:]] == ["pvx_lab"]
    # Die neue Fassung eingelegt: Der Hinweis geht, auch aus dem Vorrat.
    assert _check(module, _ATLAS._replace(version="1.1"), calls=calls) == []
    assert len(calls) == 3
    _check(module, _ATLAS, calls=calls, now=1001.0 + update_check.TTL_SECONDS)
    assert len(calls) == 5


@pytest.mark.parametrize("antwort", [404, 500, b"<html>", b"[]", b'{"version": "1.1"}'])
def test_an_unusable_answer_hides_only_that_module(antwort) -> None:
    calls = []
    module = {"atlas": antwort, "lab": _json("1.1")}
    assert [u.title for u in _check(module, _ATLAS, _LAB, calls=calls)] == ["🏆 Lab"]
    module["atlas"] = _json("1.1")          # nächster Start: noch einmal
    assert len(_check(module, _ATLAS, _LAB, calls=calls)) == 2


def test_without_a_network_it_does_not_wait_for_every_module() -> None:
    calls = []
    assert _check({"atlas": None, "lab": _json("1.1")}, _ATLAS, _LAB, calls=calls) == []
    assert len(calls) == 2


def test_no_release_page_is_silent_and_not_kept() -> None:
    assert _check({"atlas": _json("1.1")}, _ATLAS, api_status=403) == []
    assert not extra_updates._cache_path().exists()
    assert len(_check({"atlas": _json("1.1")}, _ATLAS)) == 1


@pytest.mark.parametrize("inhalt", ["{kaputt", "[]", '{"checked_at": 1000, "version": "x", '
                                    '"url": "y", "modules": {"atlas": 3}}'])
def test_a_broken_cache_file_is_simply_asked_again(inhalt) -> None:
    pfad = extra_updates._cache_path()
    assert config.cache_dir() in pfad.parents
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt, encoding="utf-8")
    assert len(_check({"atlas": _json("1.1")}, _ATLAS)) == 1
    assert json.loads(pfad.read_text(encoding="utf-8"))["modules"] == {"atlas": ["1.1", "1.0"]}


def test_a_strange_tag_stays_in_its_place_in_the_address() -> None:
    calls = []
    http = httpx.Client(transport=httpx.MockTransport(
        lambda r: calls.append(r.url.raw_path) or httpx.Response(404)))
    extra_updates._fetch_module(http, "../x?y", "atlas")
    assert calls == [b"/peterm2024/PoE-VIEW2-extras/..%2Fx%3Fy/src/pvx_atlas/extra.json"]


# --- Im Programm --------------------------------------------------------- #

def test_the_worker_reports_both_and_stays_quiet_without_news(qapp) -> None:
    worker = ApiWorker()
    gemeldet = []
    worker.extra_updates_available.connect(gemeldet.append)
    worker._github_http = _github({"atlas": _json("1.1"), "lab": _json("1.0")}, tag="2027-01-05")
    worker._dispatch(CheckUpdateJob((_LAB,)))
    assert gemeldet == []
    worker._dispatch(CheckUpdateJob((_ATLAS, _LAB)))
    assert [[u.title for u in liste] for liste in gemeldet] == [["🧭 Atlas"]]


@pytest.fixture
def fenster(qapp, monkeypatch):
    monkeypatch.setattr(ApiWorker, "start", lambda self: None)
    return MainWindow


def test_only_extras_from_our_page_are_asked_about(fenster, monkeypatch) -> None:
    """Ein fremdes Modul kann denselben Schlüssel tragen."""
    def datei(key, page):
        return loader.ExtraFile(loader.folder() / f"{key}.pvx", key, key, key.title(), "", "1.0", page)
    dateien = [datei("atlas", extra_updates.PAGE), datei("lab", extra_updates.PAGE + "/"),
               datei("fremd", "https://github.com/jemand/anderes"), datei("ohne", "")]
    monkeypatch.setattr(loader, "load_accepted", lambda: dateien)
    monkeypatch.setattr(config, "RUNNING_AS_EXE", True)
    win = fenster()
    jobs = []
    while not win.worker._jobs.empty():
        jobs.append(win.worker._jobs.get_nowait())
    [job] = [j for j in jobs if isinstance(j, CheckUpdateJob)]
    assert job.extras == (Installed("atlas", "Atlas", "1.0"), Installed("lab", "Lab", "1.0"))


def test_the_status_bar_names_one_and_counts_several(fenster) -> None:
    win = fenster()
    atlas = ExtraUpdate("🧭 Atlas", "1.0", "1.1", _URL, False)
    win.worker.extra_updates_available.emit([atlas])
    assert win._update_label.text() == f'<a href="{_URL}">🧭 Atlas 1.1 available</a>'
    assert "🧭 Atlas 1.1 (you have 1.0)" in win._update_label.toolTip()

    lab = ExtraUpdate("🏆 <b>Lab", "1.0", "2.0", _URL, True)
    win.worker.extra_updates_available.emit([atlas, lab])
    win.worker.update_available.emit(update_check.Release("v9.0.0", "https://x.test/app"))
    text, tooltip = win._update_label.text(), win._update_label.toolTip()
    assert text.index("v9.0.0 available") < text.index(
        "2 newer extras available (update PoE-VIEW2 first)")
    assert 'href="https://x.test/app"' in text and _URL in text
    assert "PoE-VIEW2 v9.0.0 (you have" in tooltip
    assert "Lab 2.0 (you have 1.0), needs a newer PoE-VIEW2" in tooltip
    assert "Atlas 1.1 (you have 1.0)\n" in tooltip and "<b>" not in tooltip
