"""v1.0.142: the second reviewers get the files answered once, fewest open
words first, so those come to 100 % soonest (see tests/test_v10141.py)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _open(tools, name, words):
    from modules import open_words as ow

    folder = ow.home(tools) / ow.OPEN
    folder.mkdir(parents=True, exist_ok=True)
    data = {"words": [{"id": str(k)} for k in range(words)]}
    (folder / name).write_text(json.dumps(data), encoding="utf-8")


def _answer(tools, folder, name, chose=True):
    from modules import open_words as ow

    path = ow.home(tools) / folder
    path.mkdir(parents=True, exist_ok=True)
    answers = {"0": {"choice": "x"}} if chose else {}
    (path / name).write_text(json.dumps({"answers": answers}),
                             encoding="utf-8")


def test_second_order_fewest_open_words_first(tmp_path) -> None:
    from modules import open_words as ow

    _open(tmp_path, "cd_a.json", 5)
    _open(tmp_path, "cd_b.json", 1)
    _open(tmp_path, "cd_c.json", 2)
    _open(tmp_path, "cd_d.json", 1)
    for name in ("cd_a.json", "cd_b.json", "cd_c.json", "cd_d.json"):
        _answer(tmp_path, ow.ANSWERS if name < "cd_c" else "answers_haiku",
                name)
    _answer(tmp_path, "answers_haiku2", "cd_d.json")     # done twice
    _answer(tmp_path, "answers_haiku", "_claim_t1.json")
    _open(tmp_path, "cd_f.json", 1)
    _answer(tmp_path, "answers_haiku", "cd_f.json", chose=False)  # seen
    assert ow.second_order(tmp_path) == ["cd_b.json", "cd_c.json",
                                         "cd_a.json"]
    assert ow.write_second_order(tmp_path) == 3
    text = (ow.home(tmp_path) / ow.SECOND_ORDER).read_text(encoding="utf-8")
    assert text.splitlines() == ["cd_b.json", "cd_c.json", "cd_a.json"]


def test_the_order_is_written_with_the_rules(tmp_path) -> None:
    from modules import open_words as ow

    ow._RULES.clear()
    ow._LATER.clear()
    (ow.home(tmp_path) / ow.OPEN).mkdir(parents=True)
    ow.scan(tmp_path)       # v1.0.320: on the computer of the storage
    # v1.0.194: beside the work
    ow._LATER[str(ow.home(tmp_path))][1].join()
    assert (ow.home(tmp_path) / ow.SECOND_ORDER).exists()
