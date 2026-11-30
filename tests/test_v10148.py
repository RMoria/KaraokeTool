"""v1.0.148: E.13, the text readers alone and together against the words
two reviewers chose alike (see tests/test_v10147.py)."""
import json

from modules import ocr_together as ot


def test_e13_is_a_test_with_its_rounds() -> None:
    from modules import experiments, queue_jobs

    assert "E.13" in [a.code for a in experiments.actions()]
    assert queue_jobs.handlers()[ot.JOB_KIND] is ot.run_round


def test_the_ways_of_putting_readers_together() -> None:
    three = {"glyphs": "tbe", "rapid1": "the", "rapid3": "the"}
    assert ot.combine(three, "majority") == "the"
    assert ot.combine(three, "two_alike") == "the"
    assert ot.combine(three, "all_alike") == ""
    assert ot.combine(three, "glyphs_and_one") == ""
    split = {"glyphs": "the", "rapid1": "tha", "rapid3": "", "x": "thy"}
    assert ot.combine(split, "majority") == ""
    assert ot.combine(split, "two_alike") == ""
    assert ot.combine({"glyphs": "rock", "rapid1": "Rock"},
                      "glyphs_and_one") == "rock"
    assert ot.combine({"glyphs": "rock", "rapid1": "rock"},
                      "all_alike") == "rock"


def test_judged_against_the_truth() -> None:
    items = [{"name": "d", "words": [
        {"id": "1", "truth": "the", "glyphs": "tbe"},
        {"id": "2", "truth": "rock", "glyphs": "rock"}]}]
    answers = {"d": {"read": {"1": {"rapid1": "the", "rapid3": "the"},
                              "2": {"rapid1": "rack", "rapid3": "rock"}}}}
    found = ot.judge(items, answers)
    assert found["glyphs"] == {"words": 2, "sure": 2, "right": 1,
                               "wrong": 1}
    assert found["majority"]["right"] == 2
    assert found["glyphs_and_one"] == {"words": 2, "sure": 1, "right": 1}
    text = ot.report_text(found, 1)
    assert "| --- |" in text and "E.13" in text


def test_the_truth_is_two_alike_answers(tmp_path) -> None:
    from modules import cdg_text, open_words

    tools = tmp_path / "Tools"
    discs_folder = tools / "karaokevideo" / "karaokecd"
    discs_folder.mkdir(parents=True)
    disc = discs_folder / "A - B.cdg"
    disc.write_bytes(b"\0" * 96)
    song = {"lines": [{"start": 1.0, "words": [
        {"text": "the", "read": "tbe", "x0": 5, "x1": 20},
        {"text": "rol", "x0": 22, "x1": 30}]}]}
    target = cdg_text.paths(discs_folder, disc)[0]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"song": song}), encoding="utf-8")
    for folder in (open_words.ANSWERS, "answers_haiku2"):
        place = open_words.home(tools) / folder
        place.mkdir(parents=True, exist_ok=True)
        (place / "cd_A - B.json").write_text(json.dumps({"answers": {
            "1.00:5": {"choice": "the"}}}), encoding="utf-8")
    place = open_words.home(tools) / "answers_codex"
    place.mkdir(parents=True)
    (place / "cd_A - B.json").write_text(json.dumps({"answers": {
        "1.00:22": {"choice": "roll"}}}), encoding="utf-8")
    found = ot.truth(tools, {"A - B": disc}, discs_folder)
    assert [w["id"] for w in found[0]["words"]] == ["1.00:5"]
    assert found[0]["words"][0]["glyphs"] == "tbe"
    assert found[0]["words"][0]["truth"] == "the"
