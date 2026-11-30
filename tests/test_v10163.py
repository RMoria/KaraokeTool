"""v1.0.163: a disc's word read exactly but a letter or two short of the
lyrics' word at its place ("te" for "the" - C.10: 61,800 words at 100 %)
takes the lyrics' word; the usual size of a letter is its narrowest; C.9
gives a disc still complete its new reading (see tests/test_v10162.py)."""
import json
from collections import Counter

from modules import cdg_glyphs, cdg_text


def _song(*lines):
    return {"lines": [{"words": [{"text": w, "exact": True}
                                 for w in line.split()]} for line in lines]}


def test_an_exact_word_short_of_the_lyrics_takes_the_lyrics() -> None:
    song = _song("te ligt of te world", "wit love", "tis is not te same")
    cdg_text.compare(song, ["the light of the world", "with love",
                            "this is not the same"])
    first = [w["text"] for w in song["lines"][0]["words"]]
    assert first == ["the", "light", "of", "the", "world"]
    word = song["lines"][0]["words"][0]
    assert word["read"] == "te" and word["confirmed"] == "lyrics"
    assert word["filled"] == "lyrics_short"
    # an exact word that is another word, not shorter, stays the disc's
    other = _song("the light of the hall")
    cdg_text.compare(other, ["the light of the world"])
    assert other["lines"][0]["words"][4]["text"] == "hall"


def test_the_usual_size_of_a_letter_is_its_narrowest() -> None:
    found = Counter({(10, 20): 3, (21, 20): 9, (9, 30): 5})
    assert cdg_glyphs._narrow_usual(found) == (10, 20)


def test_c9_gives_a_complete_disc_its_new_reading(tmp_path) -> None:
    from modules import cdg_done, cdg_recheck

    main = tmp_path / "karaokevideo" / "karaokecd"
    main.mkdir(parents=True)
    read = cdg_done.read_folder(main)
    (read / cdg_recheck.PLACE).mkdir(parents=True)
    old_song = {"lines": [{"start": 1.0, "words": [
        {"text": "te", "start": 1.0, "end": 1.5}]}]}
    new_song = {"lines": [{"start": 1.0, "words": [
        {"text": "the", "start": 1.0, "end": 1.5}]}]}
    for stem in ("a", "b"):
        (read / f"{stem}.txt").write_text(cdg_text.karaoke_text(old_song),
                                          encoding="utf-8")
        (read / f"{stem}.json").write_text(json.dumps(
            {"artist": "X", "title": stem, "song": old_song,
             "text_sha1": cdg_text._digest(read / f"{stem}.txt")}))
        (read / cdg_recheck.PLACE / f"{stem}.json").write_text(json.dumps(
            {"song": new_song, "compare": {"complete": "yes"}}))
    (read / "b.txt").write_text("my own text\n", encoding="utf-8")
    done = cdg_recheck.take_new(main, {
        "a.cdg": {"complete": "yes", "changed_words": 1},
        "b.cdg": {"complete": "yes", "changed_words": 1}})
    assert done == ["a.cdg"]
    assert (read / "a.txt").read_text(encoding="utf-8") == "The\n"
    kept = json.loads((read / "a.json").read_text(encoding="utf-8"))
    assert kept["song"]["lines"][0]["words"][0]["text"] == "The"
    assert kept["artist"] == "X"
    assert (read / "a.timing.json").exists()
    assert (read / "b.txt").read_text(encoding="utf-8") == "my own text\n"


def test_a_file_in_use_is_tried_again(tmp_path, monkeypatch) -> None:
    import importlib.util
    import os
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "kt_self_update_163", Path(__file__).resolve().parents[1] / "tools"
        / "self_update.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    spare, target = tmp_path / "a.update_tmp", tmp_path / "a"
    spare.write_text("new")
    target.write_text("old")
    real, tries = os.replace, []

    def busy(a, b):
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError("in use")
        real(a, b)

    monkeypatch.setattr(module.os, "replace", busy)
    module._replace(spare, target, sleep=lambda _s: None)
    assert target.read_text() == "new" and len(tries) == 3


def test_tests_wait_for_their_version(tmp_path) -> None:
    from modules import self_update

    (tmp_path / self_update.AFTER).write_text(json.dumps(
        {"version": "9.9.9", "tests": ["C.9", "K.5"]}))
    assert not self_update.start_after_update(tmp_path, "1.0.163")
    assert not (tmp_path / "start.json").exists()
    assert self_update.start_after_update(tmp_path, "9.9.9")
    started = json.loads((tmp_path / "start.json").read_text())
    assert started["tests"] == ["C.9", "K.5"] and started["scope"] == "all"
    assert not (tmp_path / self_update.AFTER).exists()


def test_the_lyrics_lookup_says_how_far_it_is(monkeypatch) -> None:
    from modules import karafun_check, lyrics_fetch

    monkeypatch.setattr(lyrics_fetch, "fetch_reference", lambda a, t: None)
    told = []
    found = karafun_check._lyrics_job(
        {"items": [{"key": str(k), "artist": "a", "title": "t"}
                   for k in range(30)]},
        lambda done, total: told.append((done, total)), lambda: False)
    assert len(found) == 30
    assert told == [(25, 30), (30, 30)]
