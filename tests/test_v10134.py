"""v1.0.134: the video reader reads only the pictures that changed (E.11
went), E.7 without the two texts together, E.4 without Megalobiz and with
Kugou, QQ Music and YouTube Music, a round out of memory or on the
network is tried again, C.8 only takes what C.3 read, the program does
what the task's answers taught (see tests/test_v10133.py)."""
import json
import os

import pytest


def test_e11_and_its_ways_are_gone() -> None:
    from modules import experiments, video_lyrics
    from modules.translations import TRANSLATIONS

    assert "E.11" not in [a.code for a in experiments.actions()]
    for name in ("sight_with", "TRICKS", "bright_only", "STITCH_COUNT"):
        assert not hasattr(video_lyrics, name)
    assert not any(key.startswith("reader_tricks_")
                   for key in TRANSLATIONS["nl"])
    import inspect

    source = inspect.getsource(video_lyrics.read_video)
    assert "sight_changed(" in source and "trick" not in source


def test_e7_makes_no_text_of_the_two_together() -> None:
    from modules import video_on_original as vo

    assert vo.TEXTS == ("internet", "video")
    assert not hasattr(vo, "combine_texts")
    text = vo.alone_report([{"song": "A - B", "videos": 0,
                             "why": "none"}])
    assert "| A - B | 0 | - | - | - | none |" in text


def test_memory_and_network_faults_are_known() -> None:
    from modules import work_queue as wq

    assert wq.memory_fault("Transcriptie mislukt: mkl_malloc: failed to "
                           "allocate memory")
    assert wq.memory_fault("MemoryError")
    assert not wq.memory_fault("Roformer-scheiding mislukt: crashed")
    assert wq.passing_fault("FileNotFoundError: [WinError 53] Kan het "
                            "netwerkpad niet vinden")
    assert wq.passing_fault("RuntimeError: Failed to download x.ckpt from "
                            "any source: https://example")
    assert not wq.passing_fault("FileNotFoundError: [WinError 2] x")
    import inspect

    source = inspect.getsource(wq)
    assert 'answer = dict(answer, crashed=True)' in source
    assert wq.PASSING_WAIT_S >= 30


def test_c8_takes_only_what_c3_read(tmp_path) -> None:
    from modules import cdg_truth, work_queue

    from modules import cdg_text

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    read = tmp_path / "karaokecd_read"
    read.mkdir()
    disc = read / "Band (with vocals) - Song.cdg"
    disc.write_bytes(b"\0" * 96)
    with pytest.raises(cdg_truth.NotReadYet):
        cdg_truth.read_disc(queue, disc, fresh=False)
    # v1.0.219: the reading beside a disc at 100 % is in the register
    cdg_text.keep_raw(read, disc, {"song": {"lines": [
        {"words": [{"text": "hello"}]}]}})
    song = cdg_truth.read_disc(queue, disc, fresh=False)
    assert song["lines"][0]["words"][0]["text"] == "hello"


# -- E.4 ---------------------------------------------------------------------------------------

def _e4():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    return pytest.importorskip("private.synced_sources")


def test_e4_asks_no_megalobiz_and_the_new_sources() -> None:
    e4 = _e4()
    assert "Megalobiz" not in e4.SOURCES
    assert {"QQMusic", "YTMusic"} <= set(e4.SOURCES)   # v1.0.136: no Kugou
    assert set(e4.OWN) <= set(e4.SOURCES)
    assert e4._stamp(83.456) == "[01:23.46]"


def test_e4_qqmusic_takes_the_lyric_of_a_fitting_song(monkeypatch) -> None:
    e4 = _e4()
    monkeypatch.setattr(e4, "PAUSE_S", 0.0)
    monkeypatch.setattr(e4, "QQ_PAUSE_S", 0.0)          # v1.0.138

    def answer(url, headers=None):
        assert headers and headers.get("Referer")
        if "smartbox_new" in url:
            return {"data": {"song": {"itemlist": [
                {"mid": "z", "name": "Other", "singer": "Band"},
                {"mid": "x", "name": "Song", "singer": "Band"},
                {"mid": "y", "name": "Song (Live)", "singer": "The Band"}]}}}
        if "songmid=x" in url:
            return {"lyric": "[06:40.00]longer than the song"}
        assert "songmid=y" in url
        return {"lyric": "[00:01.00]rock &amp; roll"}

    monkeypatch.setattr(e4, "_get_json", answer)
    assert e4._qqmusic([("Band", "Song")], 201.0) == \
        "[00:01.00]rock & roll"


def test_e4_one_source_failing_is_its_own_error(tmp_path,
                                               monkeypatch) -> None:
    e4 = _e4()
    monkeypatch.setattr(e4, "PAUSE_S", 0.0)
    monkeypatch.setattr(e4.time, "sleep", lambda s: None)

    def broken(terms, duration):
        raise RuntimeError("ytmusicapi")

    monkeypatch.setitem(e4.OWN, "YTMusic", broken)
    assert e4.ask("YTMusic", [("A", "B")], tmp_path) == ("error", None)


# -- what the task's answers taught (the owner, 12 November) ---------------------------------

def _answered(tools, n, choice, name="cd_x"):
    from modules import open_words as ow

    folder = ow.home(tools)
    (folder / ow.OPEN).mkdir(parents=True, exist_ok=True)
    (folder / ow.ANSWERS).mkdir(exist_ok=True)
    for k in range(n):
        file = f"{name}{k}.json"
        (folder / ow.OPEN / file).write_text(json.dumps({"words": [
            {"id": "1.00:5", "offered": ["tbe", "the"]}]}), encoding="utf-8")
        (folder / ow.ANSWERS / file).write_text(json.dumps({"answers": {
            "1.00:5": {"choice": choice, "how": "similar_letter"}}}),
            encoding="utf-8")


def test_answers_are_counted_once_and_become_a_rule(tmp_path) -> None:
    from modules import open_words as ow

    _answered(tmp_path, ow.LEARN_LEAST - 1, "the")
    assert ow.rules_of(ow.count_answers(tmp_path)["pairs"]) == {}
    # counted once: a second count adds nothing
    assert ow.count_answers(tmp_path)["pairs"]["tbe|the"] == {
        "the": ow.LEARN_LEAST - 1}
    _answered(tmp_path, 1, "the", name="cd_y")
    rules = ow.rules_of(ow.count_answers(tmp_path)["pairs"])
    assert rules == {"tbe|the": "the"}
    # answers that disagree make no rule
    _answered(tmp_path, 2, "tbe", name="cd_z")
    assert ow.rules_of(ow.count_answers(tmp_path)["pairs"]) == {}


def test_a_rule_settles_a_cd_word_and_a_video_word() -> None:
    from modules import open_words as ow
    from modules.cdg_glyphs import counts_as_read

    word = {"text": "tbe", "differs": "the", "x0": 5, "x1": 20,
            "exact": True, "start": 1.0, "end": 1.5}
    song = {"lines": [{"start": 1.0, "words": [word]}]}
    assert ow.cd_settle(song, {}, {"tbe|the": "the"}) == 1
    assert word["text"] == "the" and word["confirmed"] == "learned"
    assert counts_as_read(word) and "differs" not in word
    video = {"text": "tbe", "differs": "the"}
    lines = [{"appear": 2.0, "words": [video]}]
    assert ow.video_settle(lines, {}, {"tbe|the": "the"}) == 1
    assert video["text"] == "the" and video["confirmed"] == "learned"
    assert ow.video_open(lines) == []
