"""v1.0.45: a video laid on the karaoke track by its harmony (B729), the
newest text reader beside the current one (E.3), a maker's song list,
a folder put in its place on a network disk, and a round's warnings in
the helper's log."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest

from modules import filesystem
from modules import ocr_experiment as oe
from modules import song_catalog as sc
from modules import video_learning as vlearn
from modules import video_lyrics as vl
from modules import video_trial as vt


# -- B729: the harmony -----------------------------------------------------------------------

def test_a_straight_line_is_found_through_a_crooked_path() -> None:
    rng = np.random.default_rng(3)
    xs = np.linspace(0, 200, 400)
    ys = 1.02 * xs + 7.5 + rng.normal(0, 0.1, xs.size)
    ys[::5] += rng.uniform(-30, 30, ys[::5].size)      # a fifth astray
    a, b, share = vlearn._straight(xs, ys)
    assert abs(a - 1.02) < 0.01 and abs(b - 7.5) < 0.5 and share > 0.7


def test_no_line_when_the_speed_is_impossible() -> None:
    xs = np.linspace(0, 200, 100)
    assert vlearn._straight(xs, 2.0 * xs) is None


def test_the_fronts_decide_whether_the_harmony_is_believed(
        tmp_path, monkeypatch) -> None:
    fronts = [5.0 + 4.0 * n for n in range(30)]
    lines = [vl.LyricLine(f"line {n}", s - 1, s + 3, "front",
                          [vl.WordTime("x", s, s + 0.3)])
             for n, s in enumerate(fronts)]
    monkeypatch.setattr(vl, "load_tracks", lambda path: ("t", "s"))
    monkeypatch.setattr(vl, "judge_tracks",
                        lambda *a, **k: vl.VideoLyrics("v", 130.0, lines))
    good, info = vlearn.check_with_fronts([s + 0.1 for s in fronts],
                                          tmp_path / "x.npz")
    assert good and info["hit"] > 0.9
    bad, _info = vlearn.check_with_fronts([s + 2.0 for s in fronts],
                                          tmp_path / "x.npz")
    assert not bad
    monkeypatch.setattr(vl, "load_tracks", lambda path: None)
    assert vlearn.check_with_fronts(fronts, tmp_path / "x.npz")[1] == \
        {"why": "not_read"}


def test_a_failed_truth_is_made_again_once_with_the_harmony(tmp_path) -> None:
    target = tmp_path / "t.json"
    assert vlearn._truth_wanted(target, True)
    target.write_text(json.dumps({"kind": "lines", "skip": "unclear"}))
    assert vlearn._truth_wanted(target, True)
    assert not vlearn._truth_wanted(target, False)
    target.write_text(json.dumps({"kind": "lines", "skip": "unclear",
                                  "chroma_tried": True}))
    assert not vlearn._truth_wanted(target, True)


def test_the_settings_may_go_further() -> None:
    low, high, _kind = vlearn.TUNABLE["event_share"]
    assert low <= 0.05 and high >= 0.5
    assert vlearn.TUNABLE["word_start"][0] < 0


# -- E.3: the text readers ---------------------------------------------------------------------

def test_an_unknown_reader_is_unavailable() -> None:
    with pytest.raises(vl.OcrUnavailable):
        vl.make_ocr("nothing")


def test_every_reader_keeps_its_own_cache() -> None:
    name = "folder/" + "a very long video name " * 10
    names = {oe._names(name, engine) for engine in vl.OCR_ENGINES}
    files = {vl._cache_file(Path("."), None, n)
             for n in names}
    assert len(files) == len(vl.OCR_ENGINES)


def test_the_videos_are_chosen_per_kind_and_the_same_every_time() -> None:
    found = {f"w{n}": {"video": f"w{n}", "truth": {"kind": "words"}}
             for n in range(20)}
    found.update({f"t{n}": {"video": f"t{n}", "truth": {"kind": "text"}}
                  for n in range(3)})
    found["s"] = {"video": "s", "truth": {"kind": "lines", "skip": "x"}}
    chosen = oe.choose(found)
    assert [c["name"] for c in chosen] == [c["name"]
                                           for c in oe.choose(found)]
    kinds = [c["kind"] for c in chosen]
    assert kinds.count("words") == oe.PER_KIND["words"]
    assert kinds.count("text") == 3 and "lines" not in kinds


def test_spaces_are_counted_on_lyrics_only() -> None:
    reference = ["we walk along the river side", "and sing a song"]
    read = {"lines": [{"text": "we walk along the river side"},
                      {"text": "wewalkalongtheriverside"},
                      {"text": "some other words on the screen"}]}
    assert oe.spaces_read(read, reference) == (1, 2)


def test_the_report_has_a_row_per_reader() -> None:
    results = {engine: {"v": {"kind": "words", "seconds": 10.0,
                              "starts": 0.5, "on_time": 0.8, "words": 0.6,
                              "spaces": 0.9},
                        "x": {"kind": "text", "failed": "-"}}
               for engine in vl.OCR_ENGINES}
    text = oe.report_text(results)
    assert all(f"| {engine} |" in text for engine in vl.OCR_ENGINES)
    assert "80%" in text


# -- a maker's song list ------------------------------------------------------------------------

def _catalog(tmp_path, rows, delimiter=";"):
    path = tmp_path / "maker_catalog.csv"
    lines = [delimiter.join(["Id", "Title", "Artist", "Year"])]
    lines += [delimiter.join([str(n), title, artist, "2000"])
              for n, (artist, title) in enumerate(rows)]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_a_video_without_project_gets_its_names_from_the_list(
        tmp_path) -> None:
    _catalog(tmp_path, [("Band One", "Long Track"),
                        ("Other Band", "Short Song")])
    catalog = sc.for_folder(tmp_path)
    assert catalog is not None and len(catalog) == 2
    video = tmp_path / "Long Track - Band One (Karaoke Version).mp4"
    match = vt.match_videos([video], [], {}, catalog)[0]
    assert (match.artist, match.title) == ("Band One", "Long Track")


def test_the_list_says_nothing_about_a_song_it_does_not_have(
        tmp_path) -> None:
    _catalog(tmp_path, [("Band One", "Long Track")], delimiter=",")
    catalog = sc.for_folder(tmp_path)
    assert catalog.lookup("Somebody Else Another Song") is None


def test_a_list_without_titles_is_no_list(tmp_path) -> None:
    (tmp_path / "x_catalog.csv").write_text("a;b\n1;2\n", encoding="utf-8")
    assert sc.for_folder(tmp_path) is None


# -- a folder on a network disk --------------------------------------------------------------------

def test_a_folder_that_cannot_be_renamed_is_moved_by_file(
        tmp_path, monkeypatch) -> None:
    spare = tmp_path / "x.tmp"
    spare.mkdir()
    (spare / "segments.json").write_text("[]")
    (spare / "meta.json").write_text("{}")
    folder = tmp_path / "x"

    def denied(*args):
        raise PermissionError("access denied")

    real = os.replace
    monkeypatch.setattr(os, "replace",
                        lambda a, b: denied() if os.path.isdir(a)
                        else real(a, b))
    waits = []
    assert filesystem.settle_folder(spare, folder, "meta.json",
                                    sleep=waits.append)
    assert sorted(p.name for p in folder.iterdir()) == ["meta.json",
                                                       "segments.json"]
    assert not spare.exists() and len(waits) == len(
        filesystem.SETTLE_WAITS_S)


def test_a_twin_that_was_quicker_wins(tmp_path) -> None:
    spare = tmp_path / "x.tmp"
    spare.mkdir()
    folder = tmp_path / "x"
    folder.mkdir()
    (folder / "meta.json").write_text("{}")
    assert filesystem.settle_folder(spare, folder, "meta.json")
    assert not spare.exists()


# -- a round's warnings ------------------------------------------------------------------------------

def test_a_rounds_warning_goes_in_the_log(caplog) -> None:
    import logging

    from modules import run_code

    class Process:
        stdout = ["WARNING  something odd\n", "just a line\n"]

    said = []
    with caplog.at_level(logging.DEBUG, logger="modules.run_code"):
        run_code._forward(Process(), said.append)
    levels = {r.getMessage(): r.levelno for r in caplog.records}
    assert levels["WARNING  something odd"] == logging.WARNING
    assert levels["just a line"] == logging.DEBUG
    assert len(said) == 2


# -- the end of a word ----------------------------------------------------------------------------

def test_where_the_colour_leaves_a_word_is_measured_too() -> None:
    hand = [{"text": "one two three", "syllables": [
        {"text": "one", "start": 10.0, "end": 10.4},
        {"text": "two", "start": 10.5, "end": 10.9},
        {"text": "three", "start": 11.0, "end": 11.6}]}]

    def read(ends):
        return {"lines": [{"text": "one two three", "appear": 9.0, "words": [
            {"text": w, "start": s, "end": e} for w, s, e in zip(
                ("one", "two", "three"), (10.0, 10.5, 11.0), ends)]}]}

    good = vlearn.compare_words(read((10.4, 10.9, 11.6)), hand)
    late = vlearn.compare_words(read((11.4, 11.9, 12.6)), hand)
    assert good["ends_on_time"] == 1.0 and late["ends_on_time"] == 0.0
    assert good["on_time"] == late["on_time"] == 1.0
    assert good["score"] > late["score"]
