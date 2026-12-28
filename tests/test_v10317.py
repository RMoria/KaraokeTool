"""v1.0.317: the answers of the CD collection taken; murmel only where it
may run; a song of priority pauses every other round; the parts of every
helper (M.17); C.19 goes on past a song gone; the side parts inside the
helper's folder; the 35B model waits for memory on Pav."""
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
from modules import work_queue as wq  # noqa: E402

PRIVATE = not os.environ.get("KT_NO_PRIVATE") and \
    (ROOT / "private" / "karafun_download").is_dir()
needs_private = pytest.mark.skipif(not PRIVATE, reason="private part")


def test_the_disc_in_the_collection(tmp_path, monkeypatch) -> None:
    from modules import cdg_survey, song_store

    discs = tmp_path / "karaokevideo" / "karaokecd"
    collection = tmp_path / "cd_collectie"
    discs.mkdir(parents=True)
    collection.mkdir()
    (collection / "A.cdg").write_bytes(b"x")
    monkeypatch.setattr(song_store, "connect", lambda: None)
    assert cdg_survey.disc_of(discs, "A.cdg", [collection]) == \
        collection / "A.cdg"
    assert cdg_survey.disc_of(discs, "B.cdg", [collection]) is None


def test_a_disc_not_found_is_tried_again(tmp_path, monkeypatch) -> None:
    from modules import cdg_survey, cdg_text, song_store

    tools = tmp_path
    discs = tools / "karaokevideo" / "karaokecd"
    discs.mkdir(parents=True)
    base = ow.home(tools)
    now = time.time()
    for name in ("A", "B"):
        path = base / ow.OPEN / f"cd_{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"name": name, "words": []}))
        os.utime(path, (now - 100, now - 100))
        answer = base / "answers_haiku" / f"cd_{name}.json"
        answer.parent.mkdir(parents=True, exist_ok=True)
        answer.write_text(json.dumps({"answers": {}}))
    monkeypatch.setattr(song_store, "connect", lambda: None)
    monkeypatch.setattr(cdg_text, "raw", lambda folder, disc: {
        "file": Path(disc).name, "song": {"lines": []},
        "compare": {"readers_done": True}})
    (discs / "A.cdg").write_bytes(b"x")
    monkeypatch.setattr(cdg_survey, "with_task", lambda *a: 0)
    said = []
    out = cdg_survey.settle_answers(discs, say=lambda *a: said.append(a))
    assert out["no_disc"] == 1
    # A was taken (written down), B was not - it comes again
    assert ow.waiting_answers(tools, ow.CD) == ["B"]


def test_murmel_refused_is_said_and_forgotten(tmp_path, monkeypatch) -> None:
    from modules import murmel_trial

    monkeypatch.setattr(murmel_trial, "install_root", lambda: tmp_path)
    (tmp_path / murmel_trial.ACCESS_FLAG).write_text("1")
    assert murmel_trial.has_access() and murmel_trial.may_try()
    murmel_trial.lose_access()
    assert not murmel_trial.has_access()
    assert not murmel_trial.may_try()
    assert murmel_trial.may_try(time.time() + murmel_trial.TRY_AGAIN_S + 1)
    murmel_trial.fresh_key()
    assert murmel_trial.may_try()
    # a lane that had murmel no longer takes its rounds
    accept = wq.accept_for({"murmel", "ffmpeg"}, {"k": None})
    assert not accept({"kind": "k", "needs": ["murmel"]})
    assert wq._with_murmel(["ffmpeg", "murmel"]) == ["ffmpeg"]


def test_the_real_reason_of_no_access() -> None:
    from modules import murmel_trial

    assert '"no_access: "' in murmel_trial.RUNNER
    assert "hf_***" in murmel_trial.RUNNER


def test_priority_takes_only_urgent(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    have = wq.accept_for(set(), {"k": None})
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "kind": "k", "class": "x", "needs": [], "payload": {}}))
    queue.priority(1.0)
    assert queue.priority_on()
    job, _ = queue.claim("H-cpu", "1.0", have)
    assert job is None
    (queue.jobs / "b.json").write_text(json.dumps(
        {"id": "b", "kind": "k", "class": "x", "needs": [], "urgent": True,
         "payload": {}}))
    job, _ = queue.claim("H-cpu", "1.0", have)
    assert job and job["id"] == "b"
    queue.priority(0)
    assert not queue.priority_on()
    job, _ = queue.claim("H-cpu", "1.0", have)
    assert job and job["id"] == "a"


def test_relay_claims_are_not_moved_on(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    assert queue._holder_moved_on({"worker": "Ninkear-cpu",
                                   "token": "relay"},
                                  tmp_path / "x.json") is False


def test_side_parts_in_the_helper(tmp_path, monkeypatch) -> None:
    from modules import side_install

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("KT_HELPER_HOME", raising=False)
    assert side_install.root_of("X") == tmp_path / "X"
    (tmp_path / "X").mkdir()
    (tmp_path / "X" / "f").write_text("1")
    home = tmp_path / "KaraokeToolHelper"
    monkeypatch.setenv("KT_HELPER_HOME", str(home))
    moved = side_install.root_of("X")
    assert moved == home / side_install.PARTS / "X"
    assert (moved / "f").exists() and not (tmp_path / "X").exists()
    assert side_install.root_of("Y") == home / side_install.PARTS / "Y"


def test_room_for_the_large_model(monkeypatch) -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    import llm_host

    free = iter([2.0, 5.0, 9.0])
    monkeypatch.setattr(llm_host, "free_gb", lambda: next(free))
    monkeypatch.setattr(llm_host, "phase", lambda text: None)
    assert llm_host.room_for("q35-35b", wait_s=100, look_s=0,
                             sleep=lambda s: None)
    monkeypatch.setattr(llm_host, "free_gb", lambda: 1.0)
    assert not llm_host.room_for("q35-35b", wait_s=0, look_s=0,
                                 sleep=lambda s: None)


def test_parts_report(tmp_path) -> None:
    from modules import helper_parts as hp

    analysis = tmp_path / "analysis"
    (analysis / "C.19").mkdir(parents=True)
    at = time.strftime("%Y-%m-%d %H:%M")
    lines = [{"at": at, "worker": "Dell-cpu", "payload": {},
              "result": {"whisper": [], "murmel": None,
                         "murmel_failed": "no access hf_abcdefghijkl"}},
             {"at": at, "worker": "Pav-extra1", "payload": {},
              "result": {"whisper": [], "murmel": []}}]
    (analysis / "C.19" / "run_1.jsonl").write_text(
        "\n".join(json.dumps(line) for line in lines))
    rounds = hp.from_rounds(analysis)
    assert rounds["Dell"]["murmel"]["failed"] == 1
    assert "hf_***" in rounds["Dell"]["murmel"]["why"]
    assert rounds["Pav"]["murmel"]["ok"] == 1
    path = hp.write_report(tmp_path / "r.md", {"Dell": {"parts": {
        "ffmpeg": {"ok": True}, "murmel_access": {"ok": False,
                                                  "why": "403"}}}}, rounds)
    text = path.read_text(encoding="utf-8")
    assert "| Dell |" in text and "403" in text
    assert hp.seconds_until("04:30", time.mktime(
        (2026, 12, 24, 4, 0, 0, 0, 0, -1))) == 1800


def test_parts_check_on_a_helper(monkeypatch, tmp_path) -> None:
    from modules import helper_parts as hp
    from modules import storage_host

    assert "parts_check" in storage_host.TASKS
    monkeypatch.setattr(hp, "_ffmpeg", lambda work: {"ok": True})
    monkeypatch.setattr(hp, "_murmel_access", lambda repo: {"ok": False,
                                                             "why": "x"})
    monkeypatch.setattr(hp, "_side", lambda *a: {"ok": None})
    found = hp.check(shares=[str(tmp_path)])
    assert found["parts"]["ffmpeg"]["ok"]
    assert found["parts"][f"share {tmp_path}"]["ok"]


def test_c19_feed_goes_on_past_a_song_gone() -> None:
    import inspect

    from modules import carnaval_listen

    source = inspect.getsource(carnaval_listen.run)
    assert "except FileNotFoundError" in source
    assert "if job]" in source


def test_murmel_tries_counted(tmp_path) -> None:
    from modules import carnaval_listen as cl

    path = tmp_path / "s.json"
    path.write_text(json.dumps({"whisper": [], "heard": 40,
                                "murmel": False}))
    assert cl._murmel_missing(path)
    cl._tried(path)
    cl._tried(path)
    assert not cl._murmel_missing(path)


def test_torchcodec_not_loaded() -> None:
    from modules import dutch_listeners

    assert "_torchcodec_available = False" in dutch_listeners.HF_RUNNER


@needs_private
def test_k16_pauses_the_rest(tmp_path, monkeypatch) -> None:
    from private.karafun_download import priority_song as k16

    calls = []

    class Q:
        root = tmp_path

        def ensure(self):
            return self

        def priority(self, hours):
            calls.append(hours)

    monkeypatch.setattr(wq, "queue_for", lambda context: Q())
    from modules import llm_rounds

    with k16.rest_paused(None):             # v1.0.321: while it listens
        assert calls == [llm_rounds.KEPT_H]
    assert calls == [llm_rounds.KEPT_H, 0]


@needs_private
def test_k14_no_artist_searches() -> None:
    from private.karafun_download import carnaval_youtube as k14

    assert not hasattr(k14, "artists_in_turn")
    assert not hasattr(k14, "ARTIST_SEARCHES")


def test_the_helper_block_says_what_and_since() -> None:
    from modules import helper_window as hw

    job = {"needs": ["ffmpeg", "demucs", "whisper", "ram10"],
           "payload": {"name": "x"}}
    assert wq.uses_of(job) == ["ffmpeg", "Demucs", "Whisper"]
    assert wq.uses_of({"needs": ["ffmpeg", "murmel"],
                       "payload": {"system": "canary"}}) == \
        ["ffmpeg", "murmel", "Canary"]
    since = time.mktime((2026, 12, 24, 10, 32, 0, 0, 0, -1))
    text, busy = hw.lane_block("cpu", {"state": "working", "since": since,
                                       "uses": ["Demucs", "Whisper"]},
                               now=since + 60)
    assert busy and "Demucs, Whisper" in text and "10:32" in text


def test_every_message_has_its_time() -> None:
    text = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    assert "_time.strftime('%H:%M:%S')} [{lane}] " in text
