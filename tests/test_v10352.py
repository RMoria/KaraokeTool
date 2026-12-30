"""v1.0.352: the order for much network traffic, the line in one file,
messages that say what is done, no "?" inside a proven word."""
from __future__ import annotations

import json
import time

import pytest

from modules import round_order, work_queue


def test_version():
    from modules import __version__

    assert __version__


@pytest.fixture()
def queue(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / round_order.NETWORK).write_text(json.dumps(
        {"order": [["Store"], ["Cable1", "Cable2"]]}))
    found = work_queue.Queue(tmp_path / "helper" / "kt_work").ensure()
    work_queue._WAITING.clear()
    monkeypatch.setitem(work_queue.FROM_LINE, "on", False)
    yield found
    work_queue._WAITING.clear()


def _job(queue, name, cls, **more):
    (queue.jobs / f"{name}.json").write_text(json.dumps(dict(
        {"id": name, "class": cls, "kind": "k", "needs": ["ocr"],
         "label": f"#1 C.22 {name}", "seq": 1,
         "payload": {"items": ["much"] * 50}}, **more)))


def _lane(queue, worker, state="working"):
    (queue.workers / f"{worker}.json").write_text(json.dumps(
        {"worker": worker, "state": state, "can": ["ocr"]}))


def test_much_traffic_goes_by_the_steps(queue) -> None:
    _job(queue, "song", "c22:cd")
    _job(queue, "video", "c22:video")
    for worker in ("Store-mixed", "Cable1-cpu", "Wifi-cpu"):
        _lane(queue, worker)
    round_order.write(queue)
    data = json.loads((queue.root / work_queue.ORDER).read_text())
    assert data["net"]["ids"] == {"video": 0}
    now = time.time()
    line = [(0.0, now, f"{name}.json", None, {"id": name})
            for name in ("song", "video")]

    def names(host, at=now):
        return [item[4]["id"] for item in work_queue.network_order(
            queue.root, line, host, at)]

    assert names("Store") == ["video", "song"]
    assert names("cable2") == ["song"] and names("Wifi") == ["song"]
    waited = [(0.0, now - 700, item[2], None, item[4]) for item in line]
    assert [i[4]["id"] for i in work_queue.network_order(
        queue.root, waited, "Cable1", now)] == ["song", "video"]
    assert len(work_queue.network_order(queue.root, waited, "Wifi",
                                        now)) == 1
    # the storage's computer away: the next step at once
    (queue.workers / "Store-mixed.json").unlink()
    round_order.write(queue)
    assert names("Cable1") == ["video", "song"]


def test_without_an_order_all_as_before(queue) -> None:
    _job(queue, "video", "c22:video")
    (queue.root.parents[1] / "config" / round_order.NETWORK).unlink()
    round_order.write(queue)
    line = [(0.0, 1.0, "video.json", None, {"id": "video"})]
    assert work_queue.network_order(queue.root, line, "Any") == line


def test_a_lane_reads_the_line_and_its_own_round(queue,
                                                 monkeypatch) -> None:
    for number in range(30):
        _job(queue, f"j{number:02}", "c22:cd")
    round_order.write(queue)
    line = json.loads((queue.root / work_queue.LINE).read_text())
    assert len(line) == 30 and "items" not in line["j00.json"][1]["payload"]
    work_queue._WAITING.clear()
    monkeypatch.setitem(work_queue.FROM_LINE, "on", True)
    read = []
    real = work_queue._read_json

    def counted(path, *a, **k):
        read.append(str(path))
        return real(path, *a, **k)

    monkeypatch.setattr(work_queue, "_read_json", counted)
    job, _newer = queue.claim("Wifi-cpu", "1.0.352")
    assert job["payload"]["items"] == ["much"] * 50
    assert not [path for path in read if "jobs" in path.split("/")[-2]]
    # a round made since the line was written is read itself
    _job(queue, "new", "c22:cd")
    files = dict((path.name, moment) for path, moment in
                 queue.waiting_files())
    assert queue._waiting_job(queue.jobs / "new.json",
                              files["new.json"])["payload"]["items"]


def test_a_round_that_cannot_be_read_goes_back(queue, monkeypatch) -> None:
    monkeypatch.setattr(work_queue.time, "sleep", lambda s: None)
    away = queue.jobs / "gone.json"
    assert work_queue._whole_job(away, {"id": "x"}) == {"id": "x"}
    assert work_queue._whole_job(away, {"id": "x", "brief": True}) is None


def test_no_path_on_the_button() -> None:
    from modules.translations import t

    own = t("uses_own_reader")
    assert work_queue.uses_of({"needs": ["ocr"], "payload": {
        "model": "../kt_data/word_set/own_parseq.onnx"}}) == ["OCR", own]
    assert work_queue.uses_of({"needs": ["ocr"], "payload": {
        "uses": ["own_parseq", "OpenOCR 2"]}}) == [own, "OpenOCR 2"]
    assert work_queue.uses_of({"payload": {"model": "murmel"}}) == ["murmel"]


def test_every_line_has_its_time(monkeypatch) -> None:
    import re

    from modules import run_code

    monkeypatch.setenv("KT_LANE", "extra1")
    assert re.fullmatch(r"\d\d:\d\d:\d\d \[extra1\] hello",
                        run_code.timed("hello"))
    assert run_code.timed("12:00:01 [cpu] x") == "12:00:01 [cpu] x"


def test_what_c15_says(monkeypatch, capsys) -> None:
    from types import SimpleNamespace

    from modules import cdg_survey, lyrics_fetch

    def fetch(artist, title, **_k):
        if title != "One":
            return None
        for tell in lyrics_fetch.WAITS:
            tell("lrclib", 31.0)
        return SimpleNamespace(lines=["x"], artist=artist, title=title,
                               sources=("lrclib",))

    monkeypatch.setattr(lyrics_fetch, "fetch_reference", fetch)
    cdg_survey.run_lyrics_round(
        {"payload": {"songs": [["a", "Abba", "One"], ["b", "Abba", "Two"]]}},
        None, lambda: False)
    said = capsys.readouterr().out
    assert "Abba - One" in said and "Abba - Two" in said
    assert "31" in said and "lrclib" in said and "song 1/" not in said


def test_no_question_mark_inside(monkeypatch) -> None:
    from modules import open_words, whole_words

    monkeypatch.setattr(open_words, "_KNOWN", [frozenset({
        "again", "nothing", "scared", "its", "others", "in"})])
    assert whole_words.unmarked("Agai?n") == "Again"
    assert whole_words.unmarked("nothi?n'") == "nothin'"
    assert whole_words.unmarked("scar?d", ["scared"]) == "scared"
    assert whole_words.unmarked("it?s") == "it's"
    assert whole_words.unmarked("i?ove") == ""
    assert whole_words.unmarked("again?") == "again?"
    lines = [{"words": [{"text": "Agai?n", "confirmed": "task",
                         "syllables": []},
                        {"text": "i?ove", "confirmed": "line"},
                        {"text": "i?n"}]}]
    assert open_words._marks_gone(lines) == 2
    first, second, third = lines[0]["words"]
    assert first["text"] == first["syllables"][0]["text"] == "Again"
    assert "confirmed" not in second and third["text"] == "i?n"


def test_the_word_the_model_said(monkeypatch) -> None:
    import llm_host

    monkeypatch.setattr(llm_host, "ask", lambda *a, **k: ("side", 0.1))
    for number in "12":
        assert llm_host.neutral_choice(
            {"id": number, "line_marked": "x",
             "offered": ["S?ide", "side"]}) == "side"
    assert llm_host.neutral_choice(
        {"id": "1", "line_marked": "x", "offered": ["S?ide"]}) == "side"
