"""v1.0.33: a helper that repairs itself, and stops taking rounds when a
repaired part fails again."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from modules import helper_health as hh
from modules import run_code as rc
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BLOCKED = ('OSError: [WinError 4551] An Application Control policy has '
           'blocked this file. Error loading "C:\\Users\\user1\\'
           'AppData\\Local\\KaraokeToolHelper\\app\\venv_separator\\Lib\\'
           'site-packages\\torch\\lib\\shm.dll"')
PYAV = ("Transcription failed: open() got an unexpected keyword argument "
        "'metadata_errors'")


# -- what a failed round says ------------------------------------------------------

def test_faults_of_the_environment_are_told_from_faults_of_a_round() -> None:
    assert hh.fault_of({"failed": BLOCKED})[0] == "roformer"
    assert hh.fault_of({"failed": PYAV})[0] == "main"
    assert hh.fault_of({"failed": "ImportError: DLL load failed while "
                                  "importing _direct"},
                       {"needs": ["ffmpeg", "roformer"]})[0] == "roformer"
    assert hh.fault_of({"failed": "ImportError: DLL load failed"},
                       {"needs": ["ffmpeg", "demucs"]})[0] == "main"
    from modules.translations import TRANSLATIONS

    for table in TRANSLATIONS.values():
        assert hh.fault_of({"failed": table["err_video_ocr_missing"]},
                           {"needs": ["ffmpeg", "ocr"]})[0] == "ocr"
    assert hh.fault_of({"failed": "no timing could be made"}) is None
    assert hh.fault_of({"cancelled": True}) is None
    assert hh.fault_of("not a dict") is None                 # type: ignore


# -- what the helper decides ---------------------------------------------------------

def test_the_first_fault_asks_for_a_repair(tmp_path: Path) -> None:
    assert hh.decide(tmp_path, "roformer", BLOCKED, "1.0.33") == "repair"
    assert hh.repair_waiting(tmp_path)
    assert hh.repair_parts(tmp_path) == ["roformer"]
    # the same fault while the repair waits: still the repair
    assert hh.decide(tmp_path, "roformer", BLOCKED, "1.0.33") == "repair"
    assert hh.decide(tmp_path, "ocr", "x", "1.0.33") == "repair"
    assert hh.repair_parts(tmp_path) == ["roformer", "ocr"]
    assert hh.decide(tmp_path, "demucs", "x", "1.0.33") == "repair"
    assert "main" in hh.repair_parts(tmp_path), "Demucs is in that one"


def test_a_fault_in_a_round_after_a_repair_stops_the_helper(
        tmp_path: Path) -> None:
    hh.decide(tmp_path, "main", PYAV, "1.0.33")
    (tmp_path / hh.REPAIR_FLAG).unlink()               # the installer did it
    assert hh.decide(tmp_path, "main", PYAV, "1.0.33") == "broken"
    assert hh.is_broken(tmp_path)
    assert hh.broken_reason(tmp_path)["part"] == "main"
    hh.clear_broken(tmp_path)                          # the owner's start
    assert not hh.is_broken(tmp_path)
    assert hh.decide(tmp_path, "main", PYAV, "1.0.33") == "broken", \
        "a fault that comes back stops it again at once"


def test_an_optional_part_that_fails_again_at_the_start_goes_off(
        tmp_path: Path) -> None:
    hh.decide(tmp_path, "roformer", BLOCKED, "1.0.33", at_start=True)
    (tmp_path / hh.REPAIR_FLAG).unlink()
    assert hh.decide(tmp_path, "roformer", BLOCKED, "1.0.33",
                     at_start=True) == "off"
    assert hh.is_off(tmp_path, "roformer") and not hh.is_broken(tmp_path)
    assert (tmp_path / "no_roformer.txt").exists(), "the box shows it"
    # the program's own environment is not optional
    hh.decide(tmp_path, "main", PYAV, "1.0.33", at_start=True)
    (tmp_path / hh.REPAIR_FLAG).unlink()
    assert hh.decide(tmp_path, "main", PYAV, "1.0.33",
                     at_start=True) == "broken"


def test_a_new_version_starts_with_a_clean_slate(tmp_path: Path) -> None:
    hh.decide(tmp_path, "main", PYAV, "1.0.33")
    (tmp_path / hh.REPAIR_FLAG).unlink()
    hh.decide(tmp_path, "main", PYAV, "1.0.33")
    assert hh.is_broken(tmp_path)
    assert hh.decide(tmp_path, "main", PYAV, "1.0.34") == "repair"
    data = hh.state(tmp_path, "1.0.34")
    assert not data["broken"]
    assert [e["what"] for e in data["history"]] == ["repair", "broken",
                                                    "repair"]


def test_what_happened_is_kept_on_the_laptop(tmp_path: Path) -> None:
    hh.notify(tmp_path, "helper1", "the text reader is built again")
    hh.notify(tmp_path, "helper2", "Roformer is off")
    lines = (tmp_path / "logs" / hh.REPAIR_LOG).read_text(
        encoding="utf-8").splitlines()
    assert len(lines) == 2 and "helper1" in lines[0]
    hh.notify("", "x", "nowhere")                       # no share: nothing


def test_a_check_runs_in_a_process_of_its_own() -> None:
    assert hh._try("print('ok')") is None
    problem = hh._try("raise ImportError('DLL load failed while importing "
                      "_direct')")
    assert "DLL load failed" in problem


# -- the helper ----------------------------------------------------------------------

def _helper():
    from tools import helper

    return helper


def test_a_lane_that_finds_a_broken_part_asks_for_a_repair(
        tmp_path: Path) -> None:
    helper = _helper()
    said = []
    have, action = helper.settle_health(
        {"main": PYAV}, {"ffmpeg", "whisper"},
        lambda key, values: said.append(key), str(tmp_path / "share"),
        tmp_path)
    assert action == "repair" and "helper_repair" in said
    assert hh.repair_parts(tmp_path) == ["main"]
    log = tmp_path / "share" / "logs" / hh.REPAIR_LOG
    assert "metadata_errors" in log.read_text(encoding="utf-8")


def test_roformer_that_fails_again_goes_off_and_the_rest_goes_on(
        tmp_path: Path) -> None:
    helper = _helper()
    hh.decide(tmp_path, "roformer", BLOCKED, "", at_start=True)
    (tmp_path / hh.REPAIR_FLAG).unlink()
    have, action = helper.settle_health(
        {"roformer": BLOCKED}, {"ffmpeg", "whisper", "roformer", "demucs"},
        lambda key, values: None, "", tmp_path)
    assert action is None
    assert have == {"ffmpeg", "whisper", "demucs"}


def test_a_round_that_fails_on_the_environment_is_no_result(
        tmp_path: Path) -> None:
    helper = _helper()
    handlers = helper.guard_rounds(
        {"k": lambda job, queue, stop: {"failed": PYAV}},
        lambda key, values: None, str(tmp_path / "share"), tmp_path)
    answer = handlers["k"]({"id": "a", "needs": []}, None, lambda: False)
    assert answer["release"] and answer["env_fault"] == "main"
    assert hh.repair_waiting(tmp_path)
    good = helper.guard_rounds(
        {"k": lambda job, queue, stop: {"failed": "no timing"}},
        lambda key, values: None, "", tmp_path)
    assert good["k"]({"id": "b"}, None, lambda: False) == {
        "failed": "no timing"}


def test_the_guard_wraps_the_code_of_the_round_too(tmp_path: Path) -> None:
    helper = _helper()
    kinds = rc.SnapshotKinds(tmp_path / "q", tmp_path / "local")
    order = []
    once = kinds.wrapped(lambda h: lambda *a: order.append("mixed") or h(*a))
    twice = helper.guard_rounds(once, lambda k, v: None, "", tmp_path)
    assert isinstance(twice, rc.SnapshotKinds)
    answer = twice.get("x")({"id": "j", "code": ""}, None, lambda: False)
    assert order == ["mixed"] and isinstance(answer, dict)


def test_a_repair_waiting_counts_as_an_update_unless_broken(
        tmp_path: Path) -> None:
    helper = _helper()
    assert not helper.update_waiting(str(tmp_path / "nowhere"), tmp_path)
    hh.decide(tmp_path, "ocr", "x", "")
    assert helper.update_waiting(str(tmp_path / "nowhere"), tmp_path)
    data = hh.state(tmp_path)
    data["broken"] = {"part": "main"}
    hh._save(tmp_path, data)
    assert not helper.update_waiting(str(tmp_path / "nowhere"), tmp_path)


def test_the_owners_start_lets_a_stopped_helper_try_again() -> None:
    source = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    start = source[source.index("def start(requested"):]
    assert "clear_broken(HOME)" in start[:2000]
    lane = source[source.index("def run_lane("):]
    assert "helper_health.is_broken(home)" in lane[:6000]


# -- the work loop --------------------------------------------------------------------

def test_the_worker_gives_the_round_back_untried_and_goes_to_repair(
        tmp_path: Path) -> None:
    queue = wq.Queue(tmp_path / "q").ensure()
    queue.publish({"id": "a", "kind": "k", "version": "1", "label": "a"})
    outcome = wq.work(
        queue, "pc-cpu", "cpu", "1",
        {"k": lambda job, q, stop: {"release": True, "env_fault": "main",
                                    "failed": PYAV}},
        lambda: False, idle_s=0, sleep=lambda s: None,
        update_check=lambda: True)
    assert outcome == "update"
    job = json.loads((queue.jobs / "a.json").read_text())
    assert int(job.get("tries", 0)) == 0, "not the round's fault"
    assert not queue.answers()


# -- the installation -------------------------------------------------------------------

def test_the_installer_builds_what_was_asked_again() -> None:
    raw = (ROOT / "helper" / "install_helper.bat").read_bytes()
    assert b"\n" not in raw.replace(b"\r\n", b"")
    text = raw.decode("cp1252")
    assert ':repair_env' in text and 'call :repair_env "%VENV%"' in text
    assert 'call :repair_env "%SEPENV%"' in text
    assert 'del "%HOME_DIR%\\repair.flag"' in text
    assert '"av>=11,<19"' in text
    assert "RapidOCR()" in text, "the text reader is tried, not looked for"


def test_pyav_that_fits_faster_whisper_is_asked_for() -> None:
    assert "av>=11,<19" in (ROOT / "requirements.txt").read_text()


def test_the_helper_check_shows_the_repairs() -> None:
    source = (ROOT / "modules" / "diagnose.py").read_text(encoding="utf-8")
    assert "helper_health.state(home)" in source


@pytest.mark.parametrize("key", ["helper_repair", "helper_broken",
                                 "helper_part_off_auto", "helper_part_broken"])
def test_the_texts_name_part_and_problem(key: str) -> None:
    from modules.translations import TRANSLATIONS

    for table in TRANSLATIONS.values():
        assert table[key].format(part="P", problem="X")
