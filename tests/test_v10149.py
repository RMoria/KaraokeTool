"""v1.0.149: the reviewers' answers taken at once (not only by the next
pass), a round its run took out is no longer worked on, and a test asked
for while a run ended still begins (see tests/test_v10148.py)."""
import inspect
import json
import os
import time
from pathlib import Path

from modules import open_words as ow
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]


# -- a round its run took out ----------------------------------------------------------------

def _job(queue, key="a"):
    (queue.jobs / f"{key}.json").write_text(json.dumps(
        {"id": key, "kind": "k", "class": "c", "needs": [], "payload": {}}))


def test_a_round_is_withdrawn_only_when_nothing_holds_it(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    _job(queue)
    assert not queue.withdrawn("a")                 # waiting
    job, _newer = queue.claim("W-cpu", "1.0.149")
    assert job and not queue.withdrawn("a")         # claimed
    (queue.claimed / "a.json").unlink()
    assert queue.withdrawn("a")                     # its run took it out
    (queue.claimed / "a.answered").touch()
    assert not queue.withdrawn("a")                 # answered


def test_a_worker_leaves_a_withdrawn_round_without_an_answer(tmp_path
                                                            ) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    _job(queue)

    def handler(job, q, stop):
        (q.claimed / "a.json").unlink()             # the run ended
        return {"done": 1}

    wq.work(queue, "W-cpu", "cpu", "1.0.149", {"k": handler},
            lambda: False, sleep=lambda s: None, once=True)
    assert not list(queue.done.glob("*.json"))
    assert not (queue.claimed / "a.alive").exists()


def test_beats_without_their_round_go_after_an_hour(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    old, new = queue.claimed / "x.alive", queue.claimed / "y.alive"
    for path in (old, new):
        path.write_text("{}")
    then = time.time() - 2 * 3600
    os.utime(old, (then, then))
    wq._TIDIED.clear()
    queue._tidy_leftovers()
    assert not old.exists() and new.exists()


def test_the_relay_says_lost_itself() -> None:
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        return
    from parts import relay

    assert relay.RelayQueue.withdrawn(object.__new__(relay.RelayQueue),
                                      "a") is False


# -- the answers taken at once ----------------------------------------------------------------

def _tools(tmp_path, answered_later=True):
    tools = tmp_path / "Tools"
    base = ow.home(tools)
    for folder in (ow.OPEN, "answers", "answers_haiku2"):
        (base / folder).mkdir(parents=True)
    name = "Artist - Song"
    opened = base / ow.OPEN / ow._file_name(ow.CD, name)
    opened.write_text(json.dumps({"kind": "cd", "name": name, "words": [
        {"id": "1.00:10"}]}), encoding="utf-8")
    answer = base / "answers_haiku2" / ow._file_name(ow.CD, name)
    answer.write_text(json.dumps({"answers": {"1.00:10": {
        "choice": "the"}}}), encoding="utf-8")
    then = time.time() - 600
    os.utime(answer if not answered_later else opened, (then, then))
    return tools, name


def test_names_answered_since_their_open_words(tmp_path) -> None:
    tools, name = _tools(tmp_path)
    assert ow.waiting_answers(tools, ow.CD) == [name]
    assert ow.waiting_answers(tools, ow.VIDEO) == []
    tools, _name = _tools(tmp_path / "b", answered_later=False)
    assert ow.waiting_answers(tools, ow.CD) == []


def test_a_pass_that_goes_on_does_answered_discs_again(tmp_path) -> None:
    from modules import cdg_survey

    tools, name = _tools(tmp_path)
    discs = tools / "karaokevideo" / "karaokecd"
    rows = {f"{name}.cdg": {}, "Other - Song.cdg": {}}
    assert list(cdg_survey.answered_again(discs, rows)) == \
        ["Other - Song.cdg"]


def test_answers_are_kept_and_a_complete_disc_moves(tmp_path,
                                                    monkeypatch) -> None:
    from modules import cdg_done, cdg_survey, cdg_text

    tools, name = _tools(tmp_path)
    discs = tools / "karaokevideo" / "karaokecd"
    discs.mkdir(parents=True)
    disc = discs / f"{name}.cdg"
    disc.write_bytes(b"\0" * 96)
    song = {"lines": [{"start": 1.0, "end": 2.0, "words": [
        {"text": "tbe", "x0": 10, "start": 1.0, "end": 2.0}]}]}
    cdg_text.save(discs, disc, song, {"glyph_words": 1}, "r1", "Artist",
                  "Song")

    def with_task(folder, disc_, song_, numbers, row):
        song_["lines"][0]["words"][0]["text"] = "the"
        numbers["complete"] = "yes"
        ow.write_open(tools, ow.CD, Path(disc_).stem, [])
        return 1

    monkeypatch.setattr(cdg_survey, "with_task", with_task)
    found = cdg_survey.settle_answers(discs)
    assert found == {"discs": 1, "words": 1, "complete": 1, "moved": 1,
                     "unreadable": 0, "no_disc": 0, "no_reading": 0,
                     "by_sites": 0, "complete_collection": 0}
    moved = cdg_done.read_folder(discs)
    assert (moved / f"{name}.cdg").exists() and not disc.exists()
    kept = cdg_text.raw(moved, moved / f"{name}.cdg")     # v1.0.219
    # v1.0.158: a line begins with a capital
    assert kept["song"]["lines"][0]["words"][0]["text"] == "The"
    assert ow.waiting_answers(tools, ow.CD) == []


def test_the_program_takes_the_answers_now_and_then() -> None:
    from modules import cdg_watch

    source = inspect.getsource(cdg_watch.start)
    assert "cdg_survey.settle_answers(" in source
    # v1.0.260: beside C.3, its discs in a round left alone
    assert cdg_watch.SETTLE_NOT_BESIDE == ("C.9",)
    from modules import cdg_recheck, cdg_survey

    assert "answered_again(" in inspect.getsource(cdg_recheck.run)
    assert "answered_again(" in inspect.getsource(cdg_survey.final_pass)


# -- a test asked for while a run ended ---------------------------------------------------------

def test_an_asked_test_begins_when_nothing_runs() -> None:
    from modules import cdg_watch, gui

    source = inspect.getsource(cdg_watch.start)
    assert "window.start_tests_by_code(asked)" in source
    assert "log_test_asked_skipped" in inspect.getsource(gui)

