"""v1.0.158: C.3, C.9, K.1 and K.5 in a process of their own too, and the
small copies of the videos (K.1, E.3) on the storage (see
tests/test_v10157.py)."""
import os
from pathlib import Path

from modules import media_mirror, test_child


def test_the_cd_and_karafun_tests_run_apart() -> None:
    for code in ("C.3", "C.9", "K.1", "K.5", "C.10", "K.6", "E.3"):
        assert code in test_child.CODES


def test_the_clips_go_to_the_storage_too(tmp_path) -> None:
    videos = tmp_path / "karaokevideo"
    clips = tmp_path / "kt_data" / "video" / "clips"
    clips.mkdir(parents=True)
    (clips / "a.mp4").write_bytes(b"clip")
    sources = media_mirror.sources_of(videos, clips)
    assert sources[media_mirror.CLIPS] == clips
    mirror = media_mirror.Mirror(str(tmp_path / "nas"), sources)
    queue_root = tmp_path / "kt_work"
    payload = mirror.tag_relative(
        {"video": "../kt_data/video/clips/a.mp4"}, "video", queue_root)
    entry = payload["mirror"]["../kt_data/video/clips/a.mp4"]
    assert Path(entry["path"]) == tmp_path / "nas" / "video_clips" / "a.mp4"
    assert entry["size"] == 4
    # a file outside every folder that is copied: no entry
    assert "mirror" not in mirror.tag_relative(
        {"video": "files/x.mp4"}, "video", queue_root)


def test_the_rounds_that_read_videos_take_the_copy() -> None:
    root = Path(__file__).resolve().parents[1] / "modules"
    for name in ("video_trial.py", "ocr_experiment.py", "cdg_survey.py",
                 "cdg_parseq_check.py", "video_parseq_check.py"):
        source = (root / name).read_text(encoding="utf-8")
        assert 'mirror=payload.get("mirror")' in source, name
    assert os.path.exists(root / "karafun_check.py")


def _song(*lines):
    return {"lines": [{"words": [{"text": w} for w in line.split()]}
                      for line in lines]}


def test_capitals_follow_the_rules_of_a_sentence() -> None:
    from modules import cdg_text

    song = _song("I'M GOING DOWN TO SEE MR. JONES", "AND I FEEL FINE")
    cdg_text.sentence_case(song, ["I'm going down to see Mr. Jones",
                                  "and I feel fine"])
    assert cdg_text.karaoke_text(song) == \
        "I'm going down to see Mr. Jones\nAnd I feel fine\n"
    mixed = _song("oh i love Paris", "she's my lady")
    cdg_text.sentence_case(mixed)
    assert cdg_text.karaoke_text(mixed) == "Oh I love Paris\nShe's my lady\n"
    # once more, as at every save: nothing changes
    assert cdg_text.sentence_case(mixed) == 0


def test_i_and_l_taken_for_one_another() -> None:
    from modules import cdg_text

    song = _song("aii glvlng fa11ing", "LOVlNG lil")
    known = {"all", "giving", "falling", "loving", "lil", "ill"}
    assert cdg_text.fix_look_alike(song, known) == 4
    texts = [w["text"] for line in song["lines"] for w in line["words"]]
    assert texts == ["all", "giving", "falling", "LOVING", "lil"]
    assert song["lines"][0]["words"][0]["read"] == "aii"


def test_a_count_down_is_no_text() -> None:
    from modules import cdg_glyphs, cdg_text

    song = _song("- - - -", "4 bar", "BREAK", "1 2 3 4", "hello you")
    for line in song["lines"]:
        cdg_glyphs._mark_line(line, False)
    assert [line.get("kind") for line in song["lines"]] == \
        ["instruction"] * 4 + [None]
    assert cdg_text.karaoke_text(song) == "hello you\n"


def test_the_lyrics_win_a_small_difference_the_apostrophe_stays() -> None:
    from modules import text_check as tc

    assert tc.spelled_alike("evenin'", "evening")
    assert tc.spelled_alike("harbor", "harbour")
    assert not tc.spelled_alike("now", "know")
    assert not tc.close_word("now", "know")
    groups = tc.correct_words(
        "to the harbor this evenin'".split(),
        ["to the harbour this evening"],
        {"to", "the", "harbor", "harbour", "this", "evening"})
    assert [g[2][0] for g in groups] == \
        ["to", "the", "harbour", "this", "evenin'"]
    assert groups[2][3] == "close"


def test_k6_and_c10_take_another_spelling_as_right() -> None:
    from modules import video_parseq_check as k6

    row, doubts = k6.judge(
        [{"words": [{"text": "evening"}, {"text": "harbour"}]}],
        {"0": {k6.FIRST: ["evenin' harbor"], k6.SECOND: ["evenin harbor"]}})
    assert row["both_right"] == 2 and not doubts


def test_c9_sends_what_is_not_complete_back(tmp_path) -> None:
    import json

    from modules import cdg_done, cdg_recheck, cdg_text

    main = tmp_path / "karaokevideo" / "karaokecd"
    main.mkdir(parents=True)
    read = cdg_done.read_folder(main)
    (read / cdg_recheck.PLACE).mkdir(parents=True)
    for stem in ("a", "b"):
        (read / f"{stem}.cdg").write_bytes(b"cdg")
        (read / f"{stem}.json").write_text(json.dumps(
            {"artist": "X", "title": stem, "song": {"lines": []}}))
        (read / f"{stem}.txt").write_text("old")
    (read / cdg_recheck.PLACE / "a.json").write_text(json.dumps(
        {"song": {"lines": [{"words": [{"text": "new"}]}]},
         "compare": {"complete": "no"}, "reader_version": "r"}))
    back = cdg_recheck.send_back(main, {
        "a.cdg": {"complete": "", "open_words": 3},
        "b.cdg": {"complete": "yes"}})
    assert back == ["a.cdg"]
    assert (main / "a.cdg").exists() and (read / "b.cdg").exists()
    # v1.0.219: the old reading put aside in the register
    assert cdg_text.raw(read, read / "a.cdg") is None
    kept = cdg_text.load(main, main / "a.cdg")
    assert kept["song"]["lines"][0]["words"][0]["text"] == "New"
    assert (read / cdg_recheck.SENT_BACK).exists()
