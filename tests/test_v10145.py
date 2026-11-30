"""v1.0.145: no whole texts for the tasks any more (a disc without lyrics
gives its words that are not proven), videos read with the newest text
reader, E.5 went, and a helper taken off its computer says so - the
program forgets it at once (see tests/test_v10144.py)."""
import json
import os
from pathlib import Path

import pytest

from modules import open_words as ow
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]


def _song():
    words = [{"text": "rock", "x0": 0, "x1": 10, "exact": True,
              "confirmed": "words", "second": True},
             {"text": "and", "x0": 12, "x1": 20, "exact": True,
              "confirmed": "words"},
             {"text": "rol", "x0": 22, "x1": 30, "exact": True}]
    return {"lines": [{"start": 1.0, "words": words}]}


def test_never_a_whole_text_and_unproven_words_go_without_lyrics(
        tmp_path) -> None:
    song = _song()
    with_lyrics = [w["read"] for w in ow.cd_open(song, True)]
    without = [w["read"] for w in ow.cd_open(song, False)]
    assert with_lyrics == ["rol"]
    assert without == ["and", "rol"]          # "rock" was read twice alike
    assert ow.write_open(tmp_path, "cd", "A - B", ow.cd_open(song, False))
    data = json.loads((ow.home(tmp_path) / ow.OPEN / "cd_A - B.json")
                      .read_text(encoding="utf-8"))
    assert "whole" not in data


def test_a_word_read_alike_twice_is_marked() -> None:
    from modules import cdg_survey

    song = {"lines": [{"words": [
        {"text": "rock", "x0": 0, "x1": 10, "confirmed": "words"},
        {"text": "roll", "x0": 12, "x1": 20, "confirmed": "words"}],
        "ocr": [{"text": "rock", "x0": 0, "x1": 10},
                {"text": "rail", "x0": 12, "x1": 20}]}]}
    assert cdg_survey.mark_second_reading(song) == 1
    first, second = song["lines"][0]["words"]
    assert first.get("second") and ow.proven(first)
    assert second.get("ocr_differs") and not ow.proven(second)


def test_videos_are_read_with_the_newest_reader(monkeypatch) -> None:
    from modules import video_lyrics as vl

    monkeypatch.setattr(vl, "newest_ocr_available", lambda: True)
    monkeypatch.setattr(vl, "make_ocr", lambda kind: f"made {kind}")
    assert vl.video_ocr() == "made rapid3"
    monkeypatch.setattr(vl, "newest_ocr_available", lambda: False)
    monkeypatch.setattr(vl, "default_ocr", lambda: "old")
    assert vl.video_ocr() == "old"


def test_e5_is_gone() -> None:
    from modules import experiments

    assert "E.5" not in [a.code for a in experiments.actions()]
    assert not (ROOT / "private" / "karaoke_subtitles").exists()


def test_a_removed_helper_is_forgotten_at_once(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    queue.register_helper("Pav", {"via": "share", "at": "2026-11-16 08:00"})
    (queue.workers / "Pav-cpu.json").write_text(
        json.dumps({"worker": "Pav-cpu", "state": "idle"}), encoding="utf-8")
    wq._write_json(queue.speeds_path, {"Pav-cpu": {"a": [1.0, 1]}})
    queue.say_removed("Pav")
    assert queue.registered_helpers() == []
    assert queue.forget_removed() == ["pav"]
    assert list(queue.workers.glob("*.json")) == []
    assert wq._read_json(queue.speeds_path) == {}
    assert not any("Pav" in name for name, _ in queue.silent_workers())


def _relay():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    return pytest.importorskip("private.relay")


def test_a_web_helper_tells_the_site_who_left(monkeypatch) -> None:
    relay = _relay()
    sent = {}
    client = relay.Client("http://x/", "k")
    monkeypatch.setattr(client, "_post",
                        lambda action, data: sent.update(action=action,
                                                         data=data))
    client.leave("Pav")
    assert sent == {"action": "leave", "data": {"host": "Pav"}}
    text = (relay.WEB_FOLDER / "index.php").read_text(encoding="utf-8")
    assert "'state' => 'removed'" in text


def test_a_helper_stopped_by_the_system_says_so() -> None:
    import inspect

    from tools import helper

    source = inspect.getsource(helper.serve)
    assert "_say_stopped_on_term(queue_dir, lanes, relay)" in source
