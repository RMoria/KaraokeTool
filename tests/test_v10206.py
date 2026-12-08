"""v1.0.206: C.14 - the capitals of the songs at 100 %."""
from __future__ import annotations

import json

from modules import case_rules as cr


def song(*lines):
    return {"lines": [{"text": text, "words": [
        {"text": word, "start": 0, "end": 1} for word in text.split()]}
        for text in lines]}


def texts(found):
    return [line["text"] for line in found["lines"]]


KEEP = {"paris": "Paris", "john": "John", "usa": "USA"}


def test_a_capital_only_where_a_sentence_begins() -> None:
    found = song("she said Baby I'm Coming home", "to Paris with John",
                 "stop. Look at Mama", "we go to the USA, Oh Yeah")
    assert cr.fix_song(found, KEEP) == 9          # 4 line starts too
    assert texts(found) == ["She said baby I'm coming home",
                            "To Paris with John", "Stop. Look at mama",
                            "We go to the USA, oh yeah"]


def test_god_stays_as_it_stands_but_the_same_over_the_song() -> None:
    found = song("praise the Lord and His name", "for He is good",
                 "and his love, the lord")
    cr.fix_song(found, KEEP)
    # Lord: 1 capital, 1 small - a tie, the capital; His 1 / his 1 -
    # the capital; He as it stands
    assert texts(found) == ["Praise the Lord and His name",
                            "For He is good", "And His love, the Lord"]
    found = song("I love you and you and You", "you make me happy")
    cr.fix_song(found, KEEP)
    assert texts(found)[0] == "I love you and you and you"   # most small


def test_without_the_keep_list_nothing_changes() -> None:
    found = song("she said Baby")
    assert cr.fix_song(found, None) == 0
    assert texts(found) == ["she said Baby"]
    assert cr.load_keep(cr.PROGRAM_CONFIG.parent / "nothing_here") is None


def test_syllables_follow_their_word() -> None:
    found = {"lines": [{"text": "oh Ba by", "words": [
        {"text": "oh"}, {"text": "Baby", "syllables": [
            {"text": "Ba"}, {"text": "by"}]}]}]}
    cr.fix_song(found, {})
    word = found["lines"][0]["words"][1]
    assert word["text"] == "baby"
    assert [part["text"] for part in word["syllables"]] == ["ba", "by"]
    assert found["lines"][0]["text"] == "Oh baby"


def test_the_list_and_the_fix_on_the_storage(tmp_path) -> None:
    cds, kf = tmp_path / "karaokecd_read", tmp_path / "karafun_read"
    cds.mkdir()
    kf.mkdir()
    (cds / "a.timing.json").write_text(json.dumps(song(
        "she said Baby", "in Paris")))
    (kf / "b.timing.json").write_text(json.dumps(song("hey Baby")))
    (kf / "b.txt").write_text("hey Baby\n")
    found = cr.scan([str(cds), str(kf)], KEEP)
    rows = {row["word"]: row for row in found["rows"]}
    assert found["files"] == 2
    assert rows["Baby"]["count"] == 2 and rows["Baby"]["songs"] == 2
    assert rows["Paris"]["kept"] == "keep"
    aside = tmp_path / "aside"
    done = cr.fix([str(cds), str(kf)], KEEP, str(aside))
    assert done == {"files": 2, "songs": 2, "words": 5}
    assert (kf / "b.txt").read_text() == "Hey baby\n"
    assert json.loads((aside / "karafun_read" / "b.timing.json")
                      .read_text())["lines"][0]["text"] == "hey Baby"
    assert cr.scan([str(cds), str(kf)], KEEP)["rows"][0]["word"] == "Paris"


def test_new_songs_at_100_get_the_rules_and_pav_does_c14() -> None:
    from pathlib import Path

    from modules import storage_host

    assert {"c14_scan", "c14_fix"} <= set(storage_host.TASKS)
    root = Path(cr.__file__).resolve().parents[1] / "modules"
    for name in ("cdg_done.py", "karafun_check.py"):
        assert "case_rules.fix_song(song" in (root / name).read_text(
            encoding="utf-8")
