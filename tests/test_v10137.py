"""v1.0.137: the answers of Codex (and later Copilot) beside the task's;
a word they answered differently stays open (see tests/test_v10136.py)."""
import json


def _write(tools, folder, data, name="cd_song.json"):
    from modules import open_words as ow

    place = ow.home(tools) / folder
    place.mkdir(parents=True, exist_ok=True)
    (place / name).write_text(json.dumps(data), encoding="utf-8")


def test_answers_of_several_folders_are_merged(tmp_path) -> None:
    from modules import open_words as ow

    _write(tmp_path, "answers", {"answers": {
        "a": {"choice": "the"}, "b": {"choice": "love"}}})
    _write(tmp_path, "answers_codex", {"answers": {
        "a": {"choice": "The"}, "b": {"choice": "live"},
        "c": {"choice": "down"}}})
    found = ow.answers(tmp_path, "cd", "song")
    assert set(found["answers"]) == {"a", "c"} and found["differ"] == 1
    assert "whole_ok" not in found                      # v1.0.145
    assert ow.answers(tmp_path, "cd", "other") == {}


def test_codex_answers_count_for_what_is_learned(tmp_path) -> None:
    from modules import open_words as ow

    open_file = {"words": [{"id": "1", "offered": ["tbe", "the"]}]}
    _write(tmp_path, "open", open_file)
    _write(tmp_path, "answers", {"answers": {"1": {"choice": "the"}}})
    _write(tmp_path, "answers_codex", {"answers": {"1": {"choice": "the"}}})
    data = ow.count_answers(tmp_path)
    assert data["pairs"]["tbe|the"] == {"the": 2}
    assert set(data["seen"]) == {"cd_song.json", "answers_codex/cd_song.json"}
