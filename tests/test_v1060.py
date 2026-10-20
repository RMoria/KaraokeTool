"""v1.0.60: B784 (leave-one-out of all models), B785 (1.5.24 leaves the
input alone), B786 (the test button busy), B787 (new words taken over),
B788 (stacks before a stop), B789 (one model at a time, memory measured),
B790 (E.7 with three texts), B791 (own choice in the program), B792 (the
store keeps more, waits when away, tidies itself)."""
from __future__ import annotations

import inspect
import json
import shutil
from collections import namedtuple
from pathlib import Path

import pytest

from modules import work_queue
from modules.translations import TRANSLATIONS


# ---- B784: every model off once ---------------------------------------------

def test_leave_one_out_switches_every_other_model_on() -> None:
    from modules import jamendo_trial as jt

    every = jt._rounds_before()
    variants = jt.leave_one_out()
    assert variants
    for name, changes in variants.items():
        assert name.startswith(jt.ALL_BUT)
        assert len(changes) == len(every) - 1
    assert not any(code in name for name in variants
                   for code in jt.BEFORE_COUPLING)


def test_a_leave_one_out_variant_is_named_by_its_model() -> None:
    from modules import jamendo_trial as jt

    name = next(iter(jt.leave_one_out()))
    label = jt.variant_label(name)
    assert label and "{" not in label


def test_dead_variants_are_gone() -> None:
    from modules import jamendo_trial as jt

    for name in ("lrclib", "both", "notes", "beats"):
        assert name not in jt.MEASURED_VARIANTS


# ---- B785: 1.5.24 does not rewrite the input --------------------------------

def test_the_new_words_video_leaves_the_input_alone() -> None:
    from modules import pipeline, word_retime

    assert "sync=False" in inspect.getsource(word_retime.make_video)
    assert "sync" in inspect.signature(pipeline.video_render_inputs).parameters


# ---- B786: the test button busy when tests start by file --------------------

def test_the_test_button_shows_busy() -> None:
    from modules import gui

    source = inspect.getsource(gui)
    assert "self._tests_button = button" in source
    assert "_tests_button" in inspect.getsource(gui.MainWindow._start_tests)


# ---- B787: the new words taken over -------------------------------------------

def _project(tmp_path):
    settings = tmp_path / "output" / "settings"
    settings.mkdir(parents=True)
    paths = type("P", (), {"output_dir": tmp_path / "output",
                           "timing_file": settings / "timing.json"})()
    return type("C", (), {"paths": paths})(), settings


def test_adopt_keeps_the_old_timing_and_takes_the_newest(tmp_path) -> None:
    from modules import word_retime

    project, settings = _project(tmp_path)
    (settings / "timing.json").write_text("old")
    (settings / "timing_words_2026-10-15.json").write_text("older words")
    (settings / "timing_words_2026-10-16.json").write_text("new words")
    kept = word_retime.adopt(project)
    assert kept.name == "timing_before_words_2026-10-16.json"
    assert kept.read_text() == "old"
    assert (settings / "timing.json").read_text() == "new words"
    # again: the kept copy is never overwritten
    (settings / "timing.json").write_text("edited")
    second = word_retime.adopt(project)
    assert second.name == "timing_before_words_2026-10-16_2.json"
    assert kept.read_text() == "old" and second.read_text() == "edited"


def test_adopt_without_new_words_does_nothing(tmp_path) -> None:
    from modules import word_retime

    project, settings = _project(tmp_path)
    (settings / "timing.json").write_text("old")
    assert word_retime.adopt(project) is None
    assert (settings / "timing.json").read_text() == "old"


# ---- B788: where a hanging round stands ----------------------------------------

def test_a_round_is_asked_for_its_stacks_before_it_is_stopped() -> None:
    from modules import run_code

    source = inspect.getsource(run_code.run_round)
    assert source.index("_ask_stacks(") < source.index("kill_tree(process)")
    runner = Path(run_code.__file__).parent.parent / "tools" / \
        "round_runner.py"
    assert "faulthandler" in runner.read_text(encoding="utf-8")


def test_asking_for_stacks_ends_when_the_round_answers(tmp_path) -> None:
    from modules import run_code

    class Done:
        def poll(self):
            return 0

    stop = tmp_path / "stop"
    run_code._ask_stacks(Done(), stop)
    assert Path(str(stop) + ".dump").exists()


# ---- B789: memory -----------------------------------------------------------------

def test_ram_capabilities_follow_the_memory() -> None:
    from modules import proc

    have = proc.ram_capabilities(7.9)
    assert "ram8" in have and "ram6" in have and "ram10" not in have
    assert "ram12" in proc.ram_capabilities(11.9)
    assert "ram16" not in proc.ram_capabilities(11.9)


def test_ram_need_from_the_measured_peak() -> None:
    from modules import proc

    assert proc.ram_need(None) == "ram12"
    assert proc.ram_need(3000) == "ram6"        # 2.9 + 2.5 GB
    assert proc.ram_need(6000) == "ram10"       # 5.9 + 2.5
    assert proc.ram_need(10 ** 6) == "ram64"


def test_the_queue_keeps_the_highest_peak_per_class(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    assert queue.ram_need("jam:baseline") == "ram12"
    queue.note_peak("jam:baseline", 3000)
    queue.note_peak("jam:baseline", 2000)
    queue.note_peak("jam:baseline", None)
    data = json.loads(queue.peaks_path.read_text())
    assert data == {"jam:baseline": 3000}
    assert queue.ram_need("jam:baseline") == "ram6"


def test_the_round_notes_its_most_memory() -> None:
    from modules import run_code

    peak = [0.0, None]
    values = iter([500.0, 900.0, 700.0])
    run_code._note_memory(1, 0.0, peak, lambda pid: next(values))
    run_code._note_memory(1, 5.0, peak, lambda pid: 10 ** 6)   # too soon
    run_code._note_memory(1, 31.0, peak, lambda pid: next(values))
    run_code._note_memory(1, 62.0, peak, lambda pid: next(values))
    assert peak[0] == 900.0
    run_code._note_memory(1, 99.0, peak, lambda pid: 1 / 0)
    assert peak[0] == 900.0


def test_this_computer_tells_its_memory_tree() -> None:
    import os

    from modules import proc

    held = proc.tree_rss_mb(os.getpid())
    assert held is None or held > 1


def test_whisper_goes_before_the_aligners() -> None:
    from modules import jamendo_trial

    source = inspect.getsource(jamendo_trial)
    assert source.index("detect_track(context") < \
        source.index("release_models()") < \
        source.index("build_coupling(context)")


# ---- B790: E.7 with three texts -------------------------------------------------

def test_combined_text_takes_the_videos_lines_where_they_differ() -> None:
    from modules import video_on_original as vo

    internet = ["first line here", "second line here", "third line here"]
    video = ["first line here", "second line hero", "an extra line only seen",
             "third line here"]
    together = vo.combine_texts(internet, video)
    assert together == ["first line here", "second line hero",
                        "an extra line only seen", "third line here"]


def test_combined_keeps_lines_only_the_internet_has() -> None:
    from modules import video_on_original as vo

    internet = ["one two three four", "five six seven eight",
                "nine ten eleven twelve"]
    video = ["one two three four", "nine ten eleven twelve"]
    assert vo.combine_texts(internet, video) == internet


def test_song_texts_leave_out_what_is_missing_or_the_same() -> None:
    from modules import video_on_original as vo

    assert set(vo.song_texts(["a b c"], [])) == {"internet"}
    assert set(vo.song_texts([], ["a b c"])) == {"video"}
    same = vo.song_texts(["one two three"], ["one two three"])
    assert set(same) == {"internet", "video"}
    both = vo.song_texts(["one two three", "four five six",
                          "only online here"],
                         ["one two three", "four five sex", "seven"])
    assert set(both) == {"internet", "video", "combined"}


def test_the_folder_has_a_text_per_kind(tmp_path, monkeypatch) -> None:
    from modules import video_on_original as vo

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    original = tmp_path / "song.mp3"
    original.write_bytes(b"x" * 10)
    monkeypatch.setattr(vo, "_duration", lambda path: 100.0)
    folder = vo.alone_folder(queue, original, {"internet": ["a"],
                                               "video": ["b"]})
    assert (folder / vo.lyrics_name("internet")).read_text().strip() == "a"
    assert (folder / vo.lyrics_name("video")).read_text().strip() == "b"
    assert (folder / "original.mp3").exists()


def test_the_program_chooses_the_text_by_its_own_score(monkeypatch) -> None:
    from modules import video_on_original as vo

    def measure(queue, folder, videos, result):
        return {"fit": {"inliers": 5, "pairs": 6},
                "program": {"lines": 10, "within": result["w"]}}

    monkeypatch.setattr(vo, "measure_alone", measure)
    found = vo.measure_texts(None, Path("."), [], {
        "internet": {"w": 60.0, "self": {"rise": 0.5}},
        "video": {"w": 80.0, "self": {"rise": 0.7}},
        "combined": {"failed": "boom"}})
    assert found["chosen"] == "video"
    assert found["choice"]["within"] == 80.0
    assert set(found["texts"]) == {"internet", "video"}
    text = vo.alone_report([dict(found, song="A - B", videos=1)])
    assert "60% (10)" in text and "80% (10)" in text


def test_a_round_brings_the_text_it_was_made_with() -> None:
    from modules import jamendo_trial, video_on_original

    assert "lyrics" in inspect.signature(jamendo_trial.make_song).parameters
    source = inspect.getsource(video_on_original.run_round)
    assert 'payload.get("lyrics")' in source and '"self"' in source


# ---- B791: the program's own choice ---------------------------------------------

def test_the_choice_is_a_model_that_is_on() -> None:
    from modules import model_register

    model = model_register.by_code("B791")
    assert model is not None and model.default_on
    every = model_register.all_models()
    assert "B791" not in every
    assert not set(every) & set(model_register.BEFORE_COUPLING)


def _score_by(monkeypatch, values):
    from modules import self_score

    monkeypatch.setattr(self_score, "signals", lambda ctx: ([], [], None))
    monkeypatch.setattr(self_score, "score",
                        lambda lines, *a: {"rise": values[lines[0]]})


class _Store:
    def __init__(self):
        self.meta = {}

    def set_meta(self, key, value):
        self.meta[key] = value


def test_the_better_timing_by_own_score_is_kept(monkeypatch) -> None:
    from modules import pipeline

    context = type("C", (), {"store": _Store()})()
    _score_by(monkeypatch, {"mine": 0.5, "theirs": 0.6})
    assert pipeline._choose_by_own_score(context, ("mine",),
                                         lambda: ["theirs"]) == ("theirs",)
    assert context.store.meta["own_choice"] == "all_models"
    _score_by(monkeypatch, {"mine": 0.6, "theirs": 0.6})
    made = ("mine",)
    assert pipeline._choose_by_own_score(context, made,
                                         lambda: ["theirs"]) is made
    assert context.store.meta["own_choice"] == "baseline"


def test_a_failing_choice_keeps_the_timing(monkeypatch) -> None:
    from modules import pipeline

    context = type("C", (), {"store": _Store()})()
    made = ("mine",)

    def boom():
        raise RuntimeError("no")

    assert pipeline._choose_by_own_score(context, made, boom) is made


def test_the_timing_is_made_twice_only_through_the_choice() -> None:
    from modules import pipeline

    source = inspect.getsource(pipeline.generate_timing)
    assert "_choose_by_own_score(" in source and "def shape(" in source


# ---- B792: the store ----------------------------------------------------------------

@pytest.fixture
def store(tmp_path, monkeypatch):
    from modules import result_store as rs

    monkeypatch.delenv(rs.ENV, raising=False)
    monkeypatch.delenv(rs.PENDING_ENV, raising=False)
    rs.configure(tmp_path / "store", pending=tmp_path / "pending")
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"voice" * 100)
    yield rs, audio, tmp_path
    rs.configure(None)
    monkeypatch.delenv(rs.PENDING_ENV, raising=False)


def test_a_step_in_between_is_made_once(store) -> None:
    rs, audio, _tmp = store
    calls = []

    def make():
        calls.append(1)
        return [[["word", 1.0, 1.5, 0.9]]]

    spans = [[1.0, 2.0, ["word"]]]
    first = rs.kept_piece("mms_words", audio, make, spans=spans)
    again = rs.kept_piece("mms_words", audio, make, spans=spans)
    assert first == again and len(calls) == 1
    rs.kept_piece("mms_words", audio, make, spans=[[1.0, 2.5, ["word"]]])
    assert len(calls) == 2
    kinds = {entry["kind"] for entry in rs.entries()}
    assert kinds == {rs.PIECES}


def test_a_new_step_version_makes_it_again(store, monkeypatch) -> None:
    rs, audio, _tmp = store
    calls = []
    make = lambda: calls.append(1) or [1]   # noqa: E731
    rs.kept_piece("whisperx_words", audio, make, spans=[1])
    monkeypatch.setitem(rs.STEP_VERSIONS, "whisperx_words", 2)
    rs.kept_piece("whisperx_words", audio, make, spans=[1])
    assert len(calls) == 2


def test_nothing_is_kept_when_nothing_was_made(store) -> None:
    rs, audio, _tmp = store
    assert rs.kept_piece("mms_words", audio, lambda: None, spans=[1]) is None
    assert rs.entries() == []


def test_a_store_away_keeps_beside_the_queue_and_moves_on(
        store, monkeypatch) -> None:
    rs, audio, tmp = store
    monkeypatch.setattr(rs, "reachable",
                        lambda base=None: Path(base or rs.root())
                        != tmp / "store")
    rs.kept_piece("mms_words", audio, lambda: [7], spans=[1])
    assert list((tmp / "pending" / rs.PIECES).glob("*/*/meta.json"))
    # found there while it waits
    assert rs.kept_piece("mms_words", audio, lambda: 1 / 0, spans=[1]) == [7]
    monkeypatch.setattr(rs, "reachable", lambda base=None: True)
    assert rs.flush_pending() == 1
    assert not list((tmp / "pending" / rs.PIECES).glob("*/*/meta.json"))
    assert list((tmp / "store" / rs.PIECES).glob("*/*/meta.json"))


def test_an_old_store_beside_the_data_moves_on_too(store) -> None:
    rs, audio, tmp = store
    rs.configure(tmp / "old")
    rs.kept_piece("mms_words", audio, lambda: [1], spans=[1])
    rs.configure(tmp / "store")
    assert rs.flush_pending([tmp / "old"]) == 1
    assert len(rs.entries()) == 1


Usage = namedtuple("Usage", "total used free")


def test_the_store_tidies_the_least_worth_first(store) -> None:
    import os

    rs, audio, tmp = store
    for n in range(3):
        rs.kept_piece("mms_words", audio, lambda n=n: [n], spans=[n])
    found = sorted(rs.entries(), key=lambda e: e["folder"])
    for n, entry in enumerate(found):
        folder = tmp / "store" / entry["folder"]
        stamp = 1000.0 * (n + 1)
        for name in (rs.META, rs.USED):
            if (folder / name).exists():
                os.utime(folder / name, (stamp, stamp))
    room = {"free": 3}

    def usage(_base):
        return Usage(100, 100 - room["free"], room["free"])

    original_rmtree = shutil.rmtree

    def rmtree(path, ignore_errors=False):
        original_rmtree(path, ignore_errors=ignore_errors)
        room["free"] += 1

    import modules.result_store as module
    module.shutil.rmtree, saved = rmtree, module.shutil.rmtree
    try:
        gone = rs.tidy(usage=usage, now=10 ** 6)
    finally:
        module.shutil.rmtree = saved
    assert gone == 2
    left = rs.entries()
    assert [e["folder"] for e in left] == [found[2]["folder"]]


def test_the_store_leaves_room_alone_when_there_is_enough(store) -> None:
    rs, audio, _tmp = store
    rs.kept_piece("mms_words", audio, lambda: [1], spans=[1])
    assert rs.tidy(usage=lambda base: Usage(100, 50, 50)) == 0


def test_nothing_used_just_now_is_tidied(store) -> None:
    rs, audio, _tmp = store
    rs.kept_piece("mms_words", audio, lambda: [1], spans=[1])
    assert rs.tidy(usage=lambda base: Usage(100, 99, 1)) == 0


def test_a_helper_tells_whether_it_reaches_the_store(tmp_path) -> None:
    from modules import gui
    import tools.helper as helper

    assert '"store": _store_reached()' in inspect.getsource(work_queue)
    assert "helper_store_away" in inspect.getsource(helper)
    assert "helper_chip_no_store" in inspect.getsource(gui)


def test_the_aligners_use_the_store() -> None:
    from modules import pipeline

    assert "kept_piece" in inspect.getsource(pipeline._align_known_text)
    assert '"mms_words"' in inspect.getsource(pipeline)


def test_the_program_moves_on_what_waits() -> None:
    main = Path(work_queue.__file__).parent.parent / "KaraokeTool.py"
    text = main.read_text(encoding="utf-8")
    assert "start_keeper(" in text and "pending=" in text


# ---- texts -----------------------------------------------------------------------------

NEW_KEYS = ("jamendo_variant_all_but", "adopt_words_button",
            "adopt_words_tip", "adopt_words_ask", "adopt_words_done",
            "log_words_adopted", "vo_alone3_cols", "vo_alone3_total",
            "vo_alone3_legend", "vo_text_internet", "vo_text_video",
            "vo_text_combined", "model_name_b791", "log_own_choice",
            "log_own_choice_failed", "log_store_pending",
            "log_store_flushed", "log_store_tidied",
            "log_store_away_worker", "helper_store_away",
            "store_kind_pieces", "helper_chip_no_store")


@pytest.mark.parametrize("key", NEW_KEYS)
def test_new_texts_in_both_languages(key) -> None:
    import re

    nl, en = TRANSLATIONS["nl"][key], TRANSLATIONS["en"][key]
    assert nl and en
    places = re.compile(r"\{[a-z_]+\}|%s")
    assert sorted(places.findall(nl)) == sorted(places.findall(en))
