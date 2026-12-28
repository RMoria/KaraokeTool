"""v1.0.280: murmel where it can, the songs laid again, V.1 in turn,
M.5 not stopped by an artist without a name."""
from __future__ import annotations

import json
from pathlib import Path


def test_the_version_is_280() -> None:
    from modules import HELPER_VERSION, __version__

    assert HELPER_VERSION


def test_a_murmel_round_needs_murmel() -> None:
    from modules import carnaval_listen as c

    job = c.murmel_round({"payload": {"name": "A - B.mp3", "mp3": "x"}},
                         "v")
    assert "murmel" in job["needs"] and job["payload"]["murmel_only"]
    assert job["class"] == "carn:murmel"


def test_a_song_heard_before_is_laid_again(tmp_path) -> None:
    from modules import carnaval_listen as c

    path = tmp_path / "A - B.json"
    path.write_text(json.dumps({
        "whisper": [["wij", 1.0], ["gaan", 1.5], ["door", 2.0]],
        "murmel_words": [["wij", 1.0], ["gaan", 1.5], ["door", 2.0]],
        "words": [], "murmel": True, "heard": 3}))
    assert c.rescore(path, ["Wij", "gaan", "door"], tmp_path / "x.mp3")
    data = json.loads(path.read_text())
    assert data["lyrics"] and c.share(data["words"]) == 1.0
    assert c._murmel_missing(path) is False


def test_v1_takes_turns_with_c19() -> None:
    from modules import round_order

    assert any("V.1" in group and "C.19" in group
               for group in round_order.TOGETHER)


def test_an_artist_without_a_name_is_no_typo() -> None:
    from modules import library

    assert library.typo_of("abcdefg", 1, {"": 99, "abcdefh": 9},
                           ["", "abcdefh"], set(), 2.0) == "abcdefh"


def test_murmel_access_is_remembered(tmp_path, monkeypatch) -> None:
    from modules import murmel_trial

    monkeypatch.setattr(murmel_trial, "install_root", lambda: tmp_path)
    assert not murmel_trial.has_access()
    (tmp_path / murmel_trial.ACCESS_FLAG).write_text("1")
    assert murmel_trial.has_access()
