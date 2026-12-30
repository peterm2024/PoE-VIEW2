"""Die Schnittstelle für Module (ARCHITEKTUR §4.87). Dass ein Modul nur sie
benutzt, prüft das Extras-Repo."""

import ast
import inspect
from pathlib import Path

import poe_view
from poe_view import config, extras
from poe_view.extras import Extra, ExtraListener, ExtraSwitch, api, loader, moved


def test_the_program_knows_no_module_by_name() -> None:
    """``pvx_…`` ist der Name jedes Modul-Pakets (§loader)."""
    treffer = []
    for pfad in Path(poe_view.__file__).parent.rglob("*.py"):
        for knoten in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            namen = ([n.name for n in knoten.names] if isinstance(knoten, ast.Import)
                     else [knoten.module or ""] if isinstance(knoten, ast.ImportFrom) else [])
            treffer += [f"{pfad.name}: {n}" for n in namen if n.startswith("pvx_")]
    assert treffer == []


def test_the_interface_has_everything_it_promises() -> None:
    assert [n for n in api.__all__ if not hasattr(api, n)] == []
    assert len(set(api.__all__)) == len(api.__all__)


def test_the_data_folder_follows_the_test_setup(tmp_path) -> None:
    assert tmp_path in api.data_dir().parents


def _modul(key: str, **mehr) -> Extra:
    return Extra(key=key, title=key, tooltip="", description="", open=lambda c: None,
                 close=lambda: None, **mehr)


def test_the_key_belongs_to_whichever_module_wants_it(monkeypatch) -> None:
    assert not extras.key_wanted()                          # kein Modul da
    monkeypatch.setattr(loader, "loaded", lambda: [_modul("a")])
    assert not extras.key_wanted()
    monkeypatch.setattr(loader, "loaded", lambda: [_modul("a"), _modul("b", wants_key=lambda: True)])
    assert extras.key_wanted()


def test_an_extra_is_on_until_switched_off() -> None:
    assert extras.is_enabled("a")
    extras.set_enabled("a", False)
    assert not extras.is_enabled("a") and extras.is_enabled("b")


def test_a_switch_keeps_its_default_until_it_is_set() -> None:
    an, aus = ExtraSwitch("probe/an", "", True), ExtraSwitch("probe/aus", "", False)
    assert extras.switch_on(an) and not extras.switch_on(aus)
    extras.set_switch("probe/an", False)
    extras.set_switch("probe/aus", True)
    assert not extras.switch_on(an) and extras.switch_on(aus)


def test_events_reach_only_switched_on_modules_and_a_crash_stops_nobody(monkeypatch, caplog) -> None:
    class Kaputt(ExtraListener):
        def counts_kills(self, series: str) -> bool:
            raise RuntimeError("kaputt")

    class Zaehlt(ExtraListener):
        def counts_kills(self, series: str) -> bool:
            return series == "Delve"

    monkeypatch.setattr(loader, "loaded", lambda: [
        _modul("ohne"), _modul("a", listener=Kaputt()), _modul("b", listener=Zaehlt()),
        _modul("c", listener=ExtraListener())])
    assert extras.tell("counts_kills", "Delve") == [True, False]
    assert "Extra a: counts_kills" in caplog.text
    extras.set_enabled("b", False)
    assert extras.tell("counts_kills", "Delve") == [False]


def test_a_picture_nobody_needs_is_passed_on_to_the_other_modules(monkeypatch) -> None:
    class Sieht(ExtraListener):
        def __init__(self, brauchbar: bool) -> None:
            self.brauchbar, self.bilder = brauchbar, []

        def picture_taken(self, picture) -> bool:
            self.bilder.append(picture)
            return self.brauchbar

    a, b, c = Sieht(True), Sieht(False), Sieht(True)
    monkeypatch.setattr(loader, "loaded", lambda: [
        _modul("a", listener=a), _modul("b", listener=b), _modul("c", listener=c)])
    assert api.share_picture("bild") is True
    assert a.bilder == b.bilder == c.bilder == ["bild"]         # alle, nicht nur der erste
    extras.set_enabled("a", False)
    extras.set_enabled("c", False)
    assert api.share_picture("bild") is False


def test_the_base_listener_accepts_every_event() -> None:
    """Sonst bräche ein neues Ereignis alle Module, die es nicht kennen."""
    basis = ExtraListener()
    for name in ("zone_changed", "xp_gained", "level_up", "kills_reported", "izaro_defeated",
                 "switched", "counts_kills", "items_updated", "log_lines", "picture_taken"):
        anzahl = len(inspect.signature(getattr(basis, name)).parameters)
        assert not getattr(basis, name)(*[None] * anzahl)


def test_only_who_used_it_is_told_where_it_went(tmp_path) -> None:
    assert moved.missing(set()) == []                       # neuer Nutzer
    config.APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.APP_DATA_DIR / "lab-runs-TestAccount_1234.json").write_text("{}")
    (config.APP_DATA_DIR / "delve-map-TestAccount_1234-Covens.json").write_text("{}")
    assert [m.key for m in moved.missing(set())] == ["lab", "delve"]
    assert [m.key for m in moved.missing({"lab"})] == ["delve"]
    moved.hide("delve")
    assert [m.key for m in moved.missing(set())] == ["lab"]
