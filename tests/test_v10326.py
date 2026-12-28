"""v1.0.326: what a day of logs showed - the model's server waited for as
long as it loads, a server gone ends the run, a disc that cannot be read
is not new after every start - and what the reviewers solved used more."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules import open_words as ow  # noqa: E402

PRIVATE = not os.environ.get("KT_NO_PRIVATE") and \
    (ROOT / "private" / "karafun_download").is_dir()
needs_private = pytest.mark.skipif(not PRIVATE, reason="private part")


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__
    assert HELPER_VERSION


class _Server:
    def __init__(self, ends=None) -> None:
        self.ends = ends

    def poll(self):
        return self.ends


def test_a_slow_disk_is_waited_for(monkeypatch) -> None:
    """24 December: five starts of the 35B model given up at five
    minutes."""
    from tools import llm_host

    clock = [0.0]

    def urlopen(*a, **k):
        if clock[0] < 700:
            raise OSError("loading")

    monkeypatch.setattr(llm_host.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(llm_host.urllib.request, "urlopen", urlopen)
    told = []
    monkeypatch.setattr(llm_host, "phase", told.append)

    def sleep(seconds):
        clock[0] += seconds

    said: list = []
    assert llm_host.wait_up(_Server(), said, sleep=sleep) and not said
    assert len(told) > 5                    # it says that it lives
    clock[0] = 0.0
    assert not llm_host.wait_up(_Server(), said, 300.0, sleep)
    assert "5 min" in said[0]
    clock[0] = 0.0
    assert not llm_host.wait_up(_Server(1), [], sleep=sleep)
    assert clock[0] == 0.0


def test_a_model_gone_ends_the_run(monkeypatch, tmp_path) -> None:
    from tools import llm_host

    for number in range(6):
        path = tmp_path / "open" / f"cd_{number}.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"name": str(number), "words": [
            {"id": "1", "line": "[[a]] b", "read": "a",
             "offered": ["a", "b"], "why": "differs"}]}))
    asked = []

    def urlopen(*a, **k):
        asked.append(1)
        raise OSError("gone")

    monkeypatch.setattr(llm_host.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(llm_host, "phase", lambda text: None)
    monkeypatch.setitem(llm_host.SILENT, "n", 0)
    monkeypatch.setitem(llm_host.SLOTS, "n", 1)
    counts = llm_host.open_words({"folder": str(tmp_path), "most": 100})
    assert counts["model_gone"] and len(asked) == llm_host.SILENT_MOST
    # the file it fell away on is asked again
    assert not (tmp_path / "answers_llm" / "cd_2.json").exists()


def test_one_disc_is_new_once(monkeypatch, tmp_path) -> None:
    from modules import cdg_watch

    monkeypatch.setattr(cdg_watch, "TRIED_FILE", tmp_path / "t.json")
    cdg_watch._TRIED.clear()
    assert cdg_watch.decide({"discs": ["a.cdg"]}) == ([cdg_watch.CODE], 1)
    cdg_watch._TRIED.clear()                # the program again
    assert cdg_watch.decide({"discs": ["a.cdg"]}) == ([], 0)
    assert cdg_watch.decide({"discs": ["a.cdg", "b.cdg"]})[0]
    (tmp_path / "t.json").write_text(json.dumps(
        {"a.cdg": time.time() - 2 * cdg_watch.TRIED_KEEP_S}))
    cdg_watch._TRIED.clear()
    assert cdg_watch.decide({"discs": ["a.cdg"]})[0]    # weeks later
    cdg_watch._TRIED.clear()


def test_a_pause_is_no_time_of_the_pace(monkeypatch, tmp_path) -> None:
    from modules import test_board

    clock = [1000.0]
    monkeypatch.setattr(test_board.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(test_board, "PACE_FILE", tmp_path / "p.json")
    monkeypatch.setattr(test_board, "_HELD", {"since": None, "sum": 0.0})
    test_board.clear()
    for number in range(21):
        test_board.running("C.19", number, 1000, phase="x")
        clock[0] += 60.0
    before = test_board.estimate(test_board.snapshot()[0])[0]
    test_board.hold(True)
    clock[0] += 3600.0
    test_board.hold(True)
    assert abs(test_board.estimate(test_board.snapshot()[0])[0] -
               before) < 1
    test_board.hold(False)
    clock[0] += 60.0
    test_board.running("C.19", 21, 1000, phase="x")
    assert test_board.estimate(test_board.snapshot()[0])[0] < before * 1.1
    test_board.clear()


def test_letters_taken_for_others() -> None:
    assert ow.letters_of(["lllet", "ilet"])
    assert ow.letters_of(["same", "same"]) == "" == ow.letters_of(["a"])
    pairs = {f"{word}m|{word}n": {f"{word}n": 5}
             for word in ("so", "ca", "ru")}
    rules = ow.all_rules(pairs)
    assert not rules and rules.letters == {"m>n": 1}
    # a word never seen: beside an answer only
    assert rules.hint(["tim", "tin"]) == "tin"
    assert ow.agreed({"choice": "tin", "votes": 1}, rules, ["tim", "tin"])
    assert not ow.agreed({"choice": "tim", "votes": 1}, rules,
                         ["tim", "tin"])
    assert rules.get(ow.rule_key(["tim", "tin"])) is None
    pairs["dam|dan"] = {"dam": 5}           # not clear enough any more
    assert not ow.all_rules(pairs).letters


def test_the_model_makes_a_rule_only_beside_the_reviewers() -> None:
    model = {"a|b": {"b": 60}, "c|d": {"d": 60}, "e|f": {"f": 60}}
    people = {"a|b": {"b": 3}, "c|d": {"d": 3, "c": 1}}
    assert dict(ow.all_rules(people, model)) == {"a|b": "b"}


def _open(base: Path, name: str, offered: list) -> None:
    path = base / ow.OPEN / f"cd_{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"name": name, "words": [
        {"id": "1", "offered": offered}]}))


def test_the_rules_go_over_the_open_discs(tmp_path, monkeypatch) -> None:
    base = ow.home(tmp_path)
    for number in range(ow.LEARN_LEAST):
        _open(base, f"L{number}", ["tbe", "the"])
        path = base / "answers_haiku" / f"cd_L{number}.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"answers": {"1": {"choice": "the"}}}))
    _open(base, "solved", ["tbe", "the"])
    _open(base, "other", ["x", "y"])
    old = base / ow.OPEN / "cd_half.tmp"
    old.write_text("x")
    os.utime(old, (1000, 1000))
    monkeypatch.setattr(ow, "second_order_later", lambda tools: None)
    ow._RULES.clear()
    found = ow.scan(str(tmp_path))
    assert "solved" in found["cd"] and "other" not in found["cd"]
    assert found["by_rules"] == 1 and not old.exists()
    assert "solved" not in ow.scan(str(tmp_path))["cd"]     # once a day
    # the rules are on this computer too
    assert dict(ow._rules_here()) == {"tbe|the": "the"}
    ow._RULES.clear()
    assert ow.learned(tmp_path / "away" / "x") == {"tbe|the": "the"}
    ow._RULES.clear()


def test_the_model_is_counted_apart(tmp_path) -> None:
    base = ow.home(tmp_path)
    _open(base, "A", ["a", "b"])
    path = base / ow.LLM_ANSWERS / "cd_A.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"answers": {"1": {"choice": "b"}}}))
    assert ow.count_answers(tmp_path)["pairs"] == {}
    assert ow.count_answers(tmp_path, model=True)["pairs"] == {
        "a|b": {"b": 1}}


def test_a_closed_window_does_not_hang() -> None:
    source = (ROOT / "KaraokeTool.py").read_text(encoding="utf-8")
    assert source.index("gui_watchdog.stop()") < source.index(
        "song_db.backup(")
