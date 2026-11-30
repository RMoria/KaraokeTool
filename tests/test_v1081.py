"""v1.0.81: the program hands out more and does less itself: answers of
the CD rounds kept lightly, no own round while a helper could take it,
the discs to read told from the head of their kept files, answers of
other runs left or set aside."""
from __future__ import annotations

import json
from pathlib import Path

from modules import cdg_text
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]


def _job(key, needs=(), **extra):
    return dict({"id": wq.job_id(key), "kind": "k", "class": "c",
                 "version": "1.0", "label": key, "needs": list(needs),
                 "payload": {}}, **extra)


def test_no_own_round_while_a_helper_could_take_it(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    assert not wq.helper_could_take(queue)
    queue.publish(_job("a", needs=["ocr"]))
    queue.status("Slow", "waiting", "cpu", can=("ffmpeg",))
    assert not wq.helper_could_take(queue)          # cannot do it
    queue.status("Pav", "waiting", "cpu", can=("ocr",))
    assert wq.helper_could_take(queue)
    queue.status("Pav", "working", "cpu", _job("b"), can=("ocr",))
    assert not wq.helper_could_take(queue)
    queue.status(wq.own_worker(), "waiting", "cpu", can=("ocr",))
    assert not wq.helper_could_take(queue)          # the program itself
    source = (ROOT / "modules" / "work_queue.py").read_text(encoding="utf-8")
    assert source.count("not helper_could_take(queue)") == 2


def test_the_discs_to_read_come_from_the_head_of_the_kept_files(
        tmp_path) -> None:
    discs = tmp_path / "karaokecd"
    discs.mkdir()
    disc = discs / "A - B.cdg"
    disc.write_bytes(b"\0" * 96)
    assert not cdg_text.is_kept(discs, disc, "4")
    # v1.0.96: a kept reading without lines is read again, so one line
    cdg_text.save(discs, disc, {"lines": [{"start": 1.0, "words": []}]},
                  {}, "4", "A", "B")
    assert cdg_text.is_kept(discs, disc, "4")
    assert cdg_text.is_kept(discs, disc, "4:rapid")
    assert not cdg_text.is_kept(discs, disc, "5")
    disc.write_bytes(b"\0" * 192)                  # another disc now
    assert not cdg_text.is_kept(discs, disc, "4")
    target, _text = cdg_text.paths(discs, disc)
    target.write_text(json.dumps({"song": {}}))    # no head: read it all
    assert not cdg_text.is_kept(discs, disc, "4")


def test_a_cd_answer_is_kept_lightly(tmp_path) -> None:
    from modules import cdg_survey

    discs = tmp_path / "karaokecd"
    discs.mkdir()
    disc = discs / "SF001-01 - Artist - Song.cdg"
    disc.write_bytes(b"\0" * 96)
    row = cdg_survey.keep_reading(discs, disc, {"lines": [], "reader": "4"})
    assert row["status"] == "read" and row["artist"] == "Artist"
    assert cdg_text.load(discs, disc)["compare"] == {"status": "read"}
    source = (ROOT / "modules" / "cdg_survey.py").read_text(encoding="utf-8")
    assert "rows[name] = keep_reading(discs_folder, disc, song)" in source


def test_answers_of_other_runs_are_left_or_set_aside(tmp_path) -> None:
    from modules import run_code

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    code = queue.root / run_code.CODE_DIR / "abc"
    code.mkdir(parents=True)
    (code / "manifest.json").write_text("{}")
    other = run_code.start_run(queue.root, "C.6", "1.0", "abc", run="r6")
    assert other["state"] == "open"
    mine = _job("m", run="r3")
    theirs = _job("t", run="r6")
    stale = _job("s", run="old")
    for job in (mine, theirs, stale):
        queue.publish(job)
        queue.claim("W", "1.0", lambda j, job=job: j["id"] == job["id"])
        queue.finish(job, {"ok": 1}, "W", "cpu")
    got = []
    wq.run_jobs(queue, [mine], "1.0", {"k": lambda j, q, s: {}},
                lambda answer: got.append(answer["job"]["id"]),
                lambda: False, local_accept=lambda job: False, poll_s=0.01,
                sleep=lambda s: None, test="C.3")
    assert got == [mine["id"]]
    left = {path.stem for path in queue.done.glob("*.json")}
    assert theirs["id"] in left and stale["id"] not in left


def test_rounds_are_only_twinned_at_the_end_of_a_test(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    assert not queue.still_feeding()
    queue.mark_feeding("r1", True)
    assert queue.still_feeding()
    queue.mark_feeding("r1", False)
    assert not queue.still_feeding()
    source = (ROOT / "modules" / "work_queue.py").read_text(encoding="utf-8")
    assert "not self.queue.still_feeding()" in source
    assert "queue.mark_feeding(run, True)" in source
