"""Tests für ``tools/run_tests.py``: Es darf keinen Test verlieren und
keinen Fehlschlag verschlucken — sonst wäre "Alles grün" eine Lüge."""

import importlib.util
from pathlib import Path

import pytest

_PFAD = Path(__file__).resolve().parent.parent / "tools" / "run_tests.py"
_spec = importlib.util.spec_from_file_location("run_tests", _PFAD)
run_tests = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_tests)


@pytest.mark.parametrize(("tests", "anzahl"), [(1, 24), (7, 3), (24, 24), (2689, 24), (5, 1)])
def test_every_test_lands_in_exactly_one_block(tests, anzahl) -> None:
    ids = [f"t.py::test_{n}" for n in range(tests)]
    bloecke = run_tests.split_blocks(ids, anzahl)
    assert [i for block in bloecke for i in block] == ids
    assert all(bloecke) and len(bloecke) == min(tests, anzahl)
    assert max(map(len, bloecke)) - min(map(len, bloecke)) <= 1


def test_the_summary_line_is_counted() -> None:
    ausgabe = "FAILED a.py::x - 3 passed\n1 failed, 40 passed, 2 errors, 1 warning in 3.1s (0:00:03)\n"
    assert run_tests.count_results(ausgabe) == {"failed": 1, "passed": 40, "error": 2}
    assert run_tests.count_results("Fatal Python error: access violation") == {}


@pytest.mark.parametrize(("letzter", "rueckgabe", "meldung"), [
    ("assert True", 0, "Alles grün"),
    ("assert False", 1, "1 failed"),
    ("import os; os._exit(0)", 1, "ACHTUNG: 6 Tests aufgezählt"),
])
def test_failures_and_crashes_reach_the_result(tmp_path, capsys, letzter, rueckgabe,
                                               meldung) -> None:
    """Der dritte Fall ist der tückische: Ein Prozess bricht mitten im Block
    mit Rückgabewert 0 ab, ohne dass pytest etwas melden kann."""
    (tmp_path / "test_probe.py").write_text(
        "".join(f"def test_{n}(): assert True\n" for n in range(5))
        + f"def test_letzter(): {letzter}\n", encoding="utf-8")
    assert run_tests.run([], 1, tmp_path) == rueckgabe
    ausgabe = capsys.readouterr().out
    assert meldung in ausgabe
    assert ("ABGESTÜRZT bei test_probe.py::test_letzter" in ausgabe) == ("_exit" in letzter)


def test_a_crash_names_the_test_after_the_last_finished_one() -> None:
    ids = [f"t.py::{n}" for n in range(6)]
    assert run_tests.crashed_at("", ids) == "t.py::0"
    assert run_tests.crashed_at(".F                [ 33%]\n.x", ids) == "t.py::4"
    assert run_tests.crashed_at("......\n6 passed in 1.0s", ids) == ""
    assert run_tests.crashed_at("......", ids) == "nach dem letzten Test"


def test_an_empty_selection_is_not_green(tmp_path) -> None:
    assert run_tests.run(["-k", "gibtsnicht"], 1, tmp_path) != 0


@pytest.mark.parametrize(("prozessoren", "last", "erwartet"), [
    (16, 0.0, 14),     # ruhig: zwei bleiben frei
    (16, 0.6, 6),      # das Spiel läuft
    (16, 1.0, 3),      # alles belegt: trotzdem weiterkommen
    (4, 0.0, 2),
    (2, 1.0, 1),
])
def test_the_number_of_processes_follows_the_free_cpu(prozessoren, last, erwartet) -> None:
    assert run_tests.choose_processes(prozessoren, last) == erwartet


def test_the_measured_load_is_a_share() -> None:
    assert 0.0 <= run_tests.cpu_load(0.1) <= 1.0
