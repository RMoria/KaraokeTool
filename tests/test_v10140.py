"""v1.0.140: a computer not approved for a round's memory takes it when it
has nothing else; approved ones twin those rounds first, spread; the
memory a class asks is that of its last peaks; discs "(No Graphics)"
are left out of C.3 (see tests/test_v10139.py)."""
import json
from pathlib import Path

from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]


def _job(queue, jid, needs=("whisper", "ram10")):
    (queue.jobs / f"{jid}.json").write_text(json.dumps(
        {"id": jid, "kind": "k", "class": "alone:internet",
         "needs": list(needs), "payload": {}}))


def test_a_small_computer_stretches_only_when_asked(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    _job(queue, "a")
    have = wq.accept_for({"whisper", "ram4", "ram6", "ram8"}, {"k": None})
    job, _ = queue.claim("Mini-cpu", "1.0", have)
    assert job is None
    job, _ = queue.claim("Mini-cpu", "1.0", have, stretch=True)
    assert job["id"] == "a" and job["stretch"] is True
    stored = json.loads((queue.claimed / "a.json").read_text())
    assert stored["stretch"] is True


def test_twins_go_to_stretched_rounds_first_and_spread(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    for jid, stretch in (("n", False), ("s1", True), ("s2", True)):
        (queue.claimed / f"{jid}.json").write_text(json.dumps(
            {"id": jid, "kind": "k", "class": "c", "needs": [],
             "payload": {}, "stretch": stretch}))
        queue.heartbeat(jid, f"small-{jid}", 5, "t")
    accept = lambda job: True  # noqa: E731
    first = queue.claim_twin("big1", "1.0", accept, lambda j, b: True)
    second = queue.claim_twin("big2", "1.0", accept, lambda j, b: True)
    third = queue.claim_twin("big3", "1.0", accept, lambda j, b: True)
    assert {first["id"], second["id"]} == {"s1", "s2"}
    assert third["id"] == "n"


def test_memory_need_follows_the_last_peaks(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    queue.note_peak("alone:x", 7400)            # one big round
    for _ in range(9):
        queue.note_peak("alone:x", 4000)
    assert queue.peaks()["alone:x"] < 7400
    assert queue.ram_need("alone:x") == "ram8"
    queue.note_peak("alone:y", 7400)            # too few: the most
    assert queue.ram_need("alone:y") == "ram10"


def test_c3_leaves_out_discs_without_pictures() -> None:
    from modules import cdg_survey

    assert cdg_survey.NO_GRAPHICS.search("Aly & AJ - Rush (No Graphics).cdg")
    assert not cdg_survey.NO_GRAPHICS.search("ABBA - Dancing Queen.cdg")
