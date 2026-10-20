"""v1.0.59: B778 (helpers only on their own version, rounds meant for a
busy computer), B759 (lines onto the beat), E.6, E.7, 1.5.24."""
from __future__ import annotations

import json

from modules import work_queue


def _queue(tmp_path):
    return work_queue.Queue(tmp_path / "kt_work").ensure()


def _job(queue, jid, **fields):
    data = {"id": jid, "kind": "x"}
    data.update(fields)
    (queue.jobs / f"{jid}.json").write_text(json.dumps(data))


# ---- B778: only on the version the round was begun with -----------------

def test_a_round_of_a_newer_program_is_not_taken(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "new", version="1.0.59")
    job, newer = queue.claim("A-cpu", "1.0.58")
    assert job is None and newer
    job, newer = queue.claim("B-cpu", "1.0.59")
    assert job is not None and not newer


def test_an_older_round_is_taken_by_a_newer_helper(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "old", version="1.0.57")
    job, newer = queue.claim("A-cpu", "1.0.58")
    assert job is not None and not newer


def test_too_new_needs_both_versions() -> None:
    assert work_queue.too_new({"version": "1.0.10"}, "1.0.9")
    assert not work_queue.too_new({"version": "1.0.9"}, "1.0.10")
    assert not work_queue.too_new({}, "1.0.9")
    assert not work_queue.too_new({"version": "1.0.9"}, "")


def test_a_helper_waits_for_an_update_on_its_way(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "j", version="1.0.58")
    said = []
    ready = [False, True]

    outcome = work_queue.work(
        queue, "A-cpu", "cpu", "1.0.58", {"x": lambda *a: {}},
        stop=lambda: False, say=lambda key, values: said.append(key),
        idle_s=1, sleep=lambda s: None,
        update_check=lambda: ready.pop(0),
        coming_check=lambda: "1.0.59")
    assert outcome == "update"
    assert "helper_update_coming" in said
    # the round was never begun
    assert (queue.jobs / "j.json").exists()
    status = json.loads((queue.workers / "A-cpu.json").read_text())
    assert status["state"] == "stopped"


# ---- B778: a round meant for a busy computer ------------------------------

def _busy(queue, name, left_s):
    (queue.workers / f"{name}.json").write_text(json.dumps(
        {"worker": name, "state": "working", "left_s": left_s}))


def test_a_round_meant_for_a_computer_that_is_nearly_free_waits(
        tmp_path) -> None:
    queue = _queue(tmp_path)
    _busy(queue, "B-cpu", 120)
    _job(queue, "j1", prefer="B-cpu")
    job, _ = queue.claim("A-cpu", "1.0")
    assert job is None


def test_a_round_meant_for_a_computer_with_hours_of_work_is_taken(
        tmp_path) -> None:
    queue = _queue(tmp_path)
    _busy(queue, "B-cpu", 120)
    for n in range(4):
        _job(queue, f"j{n}", prefer="B-cpu")
    job, _ = queue.claim("A-cpu", "1.0")
    # the first ones are B's soon enough; a later one is not
    assert job is not None


def test_the_wait_counts_the_rounds_ahead(tmp_path) -> None:
    queue = _queue(tmp_path)
    _busy(queue, "B-cpu", 600)
    ordered = [(0, 0, f"j{n}.json", None, {"id": f"j{n}", "prefer": "B-cpu",
                                            "kind": "x"})
               for n in range(3)]
    queue._reach_cache = None
    assert queue.prefer_wait_s("b-cpu", "j0.json", ordered) == 600
    assert queue.prefer_wait_s("b-cpu", "j2.json", ordered) == \
        600 + 2 * work_queue.PREFER_GUESS_S


def test_the_window_says_a_helper_waits_for_an_update() -> None:
    from modules.translations import t

    text = t("helper_chip_update").format(have="1.0.58", coming="1.0.59")
    assert "1.0.58" in text and "1.0.59" in text


# ---- B759: lines that touch can go onto the beat ----------------------

def test_a_doubtful_line_that_touches_its_neighbour_goes_onto_the_beat(
        ) -> None:
    from modules import pipeline
    from modules import timing as tim

    sure = tim.TimedLine(0, "a", False, (tim.Syllable("a", 1.0, 3.1),),
                         quality="high")
    doubt = tim.TimedLine(1, "b", False, (tim.Syllable("b", 3.1, 4.6),),
                          quality="sentence")
    after = tim.TimedLine(2, "c", False, (tim.Syllable("c", 4.6, 6.0),),
                          quality="high")
    grid = pipeline.beat_grid([0.0, 1.0, 2.0, 3.0, 4.0, 5.0])
    out, moved = pipeline.lines_to_grid([sure, doubt, after], grid)
    assert moved == 1
    assert out[1].start == 3.0 and out[1].end == 4.6     # the end stays
    assert out[0].end == 3.0                             # room taken
    assert out[2] is after


def test_the_grid_never_makes_a_line_too_short() -> None:
    from modules import pipeline
    from modules import timing as tim

    sure = tim.TimedLine(0, "a", False, (tim.Syllable("a", 2.7, 3.1),),
                         quality="high")
    doubt = tim.TimedLine(1, "b", False, (tim.Syllable("b", 3.1, 4.6),),
                          quality="sentence")
    grid = pipeline.beat_grid([0.0, 1.0, 2.0, 3.0, 4.0])
    out, moved = pipeline.lines_to_grid([sure, doubt], grid)
    assert moved == 0 and out[0] is sure


# ---- E.6 / E.7: a video laid on the original through its text ------------

def _read_line(text, start, words=None):
    from modules import video_lyrics

    timed = [video_lyrics.WordTime(w, start + 0.4 * n, start + 0.4 * n + 0.3)
             for n, w in enumerate(words or [])]
    return video_lyrics.LyricLine(text, start - 1.0, start + 3.0, "front",
                                  timed)


def _song():
    texts = [f"regel {n} met woorden {chr(97 + n)} en meer {n * 7}"
             for n in range(10)]
    starts = [5.0 + 4.0 * n for n in range(10)]
    return texts, starts


def test_a_video_is_laid_on_the_heard_words() -> None:
    from modules import video_on_original as vo

    texts, starts = _song()
    # the video runs 2% slower and 3 s later than the original
    lines = [_read_line(text, (s - 0.0) / 1.02 + 3.0)
             for text, s in zip(texts, starts)]
    heard = []
    for text, s in zip(texts, starts):
        for n, word in enumerate(vo._words(text)):
            heard.append((word, s + 0.3 * n))
    found, fit = vo.video_starts(lines, heard, texts)
    assert fit is not None and 0.97 < fit.a < 1.07
    assert len(found) == 10
    assert all(abs(found[k] - starts[k]) < 0.1 for k in found)


def test_no_map_from_too_few_pairs() -> None:
    from modules import video_on_original as vo

    assert vo.fit_map([(1.0, 2.0), (10.0, 11.0)]) is None


def test_a_map_ignores_pairs_off_the_line() -> None:
    from modules import video_on_original as vo

    pairs = [(float(x), x + 2.0) for x in range(0, 100, 7)]
    pairs += [(50.0, 10.0), (60.0, 99.0)]
    fit = vo.fit_map(pairs)
    assert fit is not None and abs(fit.b - 2.0) < 0.05
    assert fit.inliers == len(pairs) - 2


def test_texts_align_in_order_and_fuzzily() -> None:
    from modules import video_on_original as vo

    first = ["one two three", "four five six", "seven eight"]
    second = ["intro", "one two thre", "four five six!", "nine"]
    assert vo.align_texts(first, second) == [(0, 1), (1, 2)]


def test_compare_and_together() -> None:
    from modules import video_on_original as vo

    truth = {0: 1.0, 1: 2.0, 2: 3.0}
    program = {0: 1.5, 1: 2.1, 2: 6.0}
    video = {0: 1.05, 2: 3.1}
    found = vo.compare(truth, vo.together(program, video))
    assert found["lines"] == 3 and found["within"] == 66.7
    assert vo.compare(truth, {}) == {"lines": 0}


def test_the_reports_read() -> None:
    from modules import video_on_original as vo

    rows = [{"project": "P", "file": "v.mp4", "why": "x"},
            {"project": "Q", "file": "w.mp4",
             "fit": {"tempo": 1.0, "shift": 0.0, "inliers": 9, "pairs": 12},
             "video": {"lines": 10, "within": 80.0, "median": 0.1},
             "program": {"lines": 10, "within": 70.0, "median": 0.2},
             "program_all": {"lines": 40, "within": 72.0, "median": 0.2},
             "together": {"lines": 10, "within": 90.0, "median": 0.1}}]
    text = vo.own_report(rows)
    assert "80% (10)" in text and "90% (10)" in text
    # v1.0.60 (B790): per text
    rows = [{"song": "A - B", "videos": 1, "why": "geen"},
            {"song": "C - D", "videos": 2, "texts": {"internet": {
                "fit": {"tempo": 1.0, "inliers": 8, "pairs": 10},
                "program": {"lines": 20, "within": 75.0, "median": 0.2}}}}]
    assert "75% (20)" in vo.alone_report(rows)


def test_rendered_own_videos_are_no_measure() -> None:
    from pathlib import Path

    from modules import video_on_original as vo

    assert vo._rendered_own(Path("own_Song__ab12.mp4"))
    assert not vo._rendered_own(Path("Toto - Africa.mp4"))


def test_the_videos_of_an_original_are_found_by_name() -> None:
    from pathlib import Path

    from modules import video_on_original as vo
    from modules.video_trial import Match

    matches = [Match(Path("a.mp4"), None, "Toto", "Africa"),
               Match(Path("b.mp4"), "Project", "Toto", "Africa"),
               Match(Path("c.mp4"), None, "ABBA", "Dancing Queen")]
    found = vo.videos_of("Toto", "Africa", matches)
    assert [m.video.name for m in found] == ["a.mp4"]


# ---- B779: words laid anew inside lines that stay -----------------------

def _line(starts, end):
    from modules import timing as tim

    syls = tuple(tim.Syllable(f"w{n}", s, (starts[n + 1] if n + 1 <
                                            len(starts) else end))
                 for n, s in enumerate(starts))
    return tim.TimedLine(0, " ".join(s.text for s in syls), False, syls,
                         quality="high")


def test_new_words_stay_inside_the_line() -> None:
    from modules import pipeline

    old = _line([10.0, 10.5, 11.0], 12.0)
    new = _line([9.8, 10.7, 12.4], 12.6)
    kept = pipeline.keep_bounds(new, old)
    assert kept.start == 10.0 and kept.end == 12.0
    starts = [s.start for s in kept.syllables]
    assert starts == sorted(starts) and starts[1] == 10.7
    assert all(10.0 <= s.start < 12.0 for s in kept.syllables)


def test_other_syllables_keep_the_old_line() -> None:
    from modules import pipeline

    old = _line([10.0, 10.5], 12.0)
    assert pipeline.keep_bounds(_line([10.1], 11.0), old) is old


def test_words_within_lines_keeps_every_bound(monkeypatch) -> None:
    from modules import pipeline

    lines = (_line([1.0, 1.5], 2.0), _line([2.0, 2.4, 2.8], 3.5))
    moved = (_line([0.7, 1.9], 2.3), _line([2.2, 2.6, 3.0], 3.6))
    monkeypatch.setattr(pipeline, "_two_aligners_ready", lambda c, t: True)
    monkeypatch.setattr(pipeline, "_two_aligner_words",
                        lambda c, t, room: list(moved))
    out = pipeline.words_within_lines(None, lines)
    for a, b in zip(lines, out):
        assert (a.start, a.end) == (b.start, b.end)
    assert out[1].syllables[1].start == 2.6


def test_the_hand_line_words_are_totalled_per_run() -> None:
    from modules import jamendo_trial

    results = {
        "a|baseline|1.0.58": {"hand_line_words": {"scaled": [10, 7],
                                                  "retimed": [10, 9]}},
        "b|baseline|1.0.59": {"hand_line_words": {"scaled": [10, 7],
                                                  "retimed": [10, 9]}},
        "c|baseline|1.0.59": {"hand_line_words": {"scaled": [10, 8],
                                                  "retimed": [10, 6]}}}
    found = jamendo_trial.hand_line_totals(results)
    assert found["version"] == "1.0.59" and found["songs"] == 2
    assert found["scaled"] == 75.0 and found["retimed"] == 75.0
    assert found["better"] == 1 and found["worse"] == 1


def test_1_5_24_does_nothing_without_a_gain(monkeypatch) -> None:
    from modules import word_retime

    monkeypatch.setattr(word_retime, "gate", lambda c: {
        "version": "1.0.59", "songs": 70, "words": 9000, "scaled": 80.0,
        "retimed": 80.2, "better": 30, "worse": 30})
    text = word_retime.run(None, lambda *a: None, lambda: False)
    assert "80.2" in text
    monkeypatch.setattr(word_retime, "gate", lambda c: None)
    assert word_retime.run(None, lambda *a: None, lambda: False)


def test_the_new_video_gets_the_next_number(tmp_path, monkeypatch) -> None:
    from modules import pipeline, word_retime

    base = tmp_path / "Song.mp4"
    for name in ("Song.mp4", "Song_3.mp4"):
        (tmp_path / name).write_bytes(b"x")
    monkeypatch.setattr(pipeline, "video_target", lambda c: base)
    monkeypatch.setattr(pipeline, "existing_videos", lambda c, like=None: [
        tmp_path / "Song.mp4", tmp_path / "Song_3.mp4"])
    assert word_retime.next_number_target(None).name == "Song_4.mp4"


def test_bounds_kept_sees_a_moved_line() -> None:
    from modules import word_retime

    a = [_line([1.0, 1.5], 2.0)]
    assert word_retime.bounds_kept(a, a)
    assert not word_retime.bounds_kept(a, [_line([1.1, 1.5], 2.0)])


# ---- B780: a round that hangs is seen while it hangs ---------------------

def test_a_silent_idle_round_is_stopped_early(tmp_path, monkeypatch) -> None:
    from modules import run_code as rc
    from tests.test_v1032 import HANDLERS, _job, _program

    monkeypatch.setattr(rc, "STALL_LOOK_S", 0.2)
    root = _program(tmp_path, HANDLERS.replace("while not stop():",
                                               "while True:"))
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    answer = rc.run_round(_job("wait", name), queue, lambda: False,
                          tmp_path / "local", root, say=lambda s: None,
                          limit_s=60.0, stall_s=1.5,
                          cpu=lambda pid: 1.0)          # computes nothing
    assert answer["stalled"] and answer["release"] and answer["too_long"]


def test_a_silent_round_that_computes_is_left_alone() -> None:
    from modules import run_code as rc

    used = [0.0]

    def cpu(pid):
        used[0] += 10.0
        return used[0]

    samples: list = []
    for moment in range(0, 2000, 40):
        assert rc._stalled(1, float(moment), 0.0, samples, 900.0, cpu) == ""


def test_silence_without_computing_counts_after_the_window() -> None:
    from modules import run_code as rc

    samples: list = []
    hung = [rc._stalled(1, float(m), 0.0, samples, 900.0, lambda p: 5.0)
            for m in range(0, 1200, 40)]
    assert not any(hung[:22]) and hung[-1] == "hung"
    # a line said lately: not hanging
    assert rc._stalled(1, 1240.0, 1100.0, samples, 900.0,
                       lambda p: 5.0) == ""


def test_a_round_starved_by_a_busy_computer_gets_longer() -> None:
    from modules import run_code as rc

    samples: list = []
    clock = [0.0]

    def system():
        # the whole computer 95 % busy
        return (0.95 * clock[0] * 8, clock[0] * 8)

    found = []
    for moment in range(0, 3000, 40):
        clock[0] = float(moment)
        found.append((moment, rc._stalled(1, float(moment), 0.0, samples,
                                          900.0, lambda p: 5.0, system)))
    first = next(m for m, why in found if why)
    assert first >= rc.CROWDED_S
    assert dict(found)[first] == "crowded"


def test_a_computer_that_slept_does_not_end_a_healthy_round(
        tmp_path, monkeypatch) -> None:
    from modules import run_code as rc
    from tests.test_v1032 import HANDLERS, _job, _program

    monkeypatch.setattr(rc, "STALL_LOOK_S", 0.0)
    root = _program(tmp_path, HANDLERS)
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    real = __import__("time").monotonic
    jump = [0.0]
    asked = [0]

    def clock():
        return real() + jump[0]

    def stop():
        asked[0] += 1
        if asked[0] == 3:
            jump[0] = 3600.0            # an hour of standby
        return asked[0] > 8

    answer = rc.run_round(_job("wait", name), queue, stop,
                          tmp_path / "local", root, say=lambda s: None,
                          limit_s=1800.0, stall_s=900.0,
                          cpu=lambda pid: 1.0, clock=clock)
    assert "stalled" not in answer and not answer.get("too_long")


def test_the_cpu_of_a_process_tree_is_known_here() -> None:
    import os

    from modules import proc

    used = proc.tree_cpu_seconds(os.getpid())
    assert used is not None and used >= 0.0
    assert proc.tree_cpu_seconds(99999999) is None


def test_how_busy_the_whole_computer_is_is_known_here() -> None:
    from modules import proc

    busy, total = proc.system_cpu_times()
    assert 0.0 <= busy <= total


# ---- B781: song rounds only where the memory holds them ------------------

def test_song_rounds_ask_for_a_big_memory() -> None:
    import inspect

    from modules import jamendo_trial, proc, video_on_original

    assert proc.BIG_RAM == "ram12"
    # v1.0.60 (B789): by what rounds of the class were measured to hold,
    # ram12 while nothing was measured
    for module in (jamendo_trial, video_on_original):
        assert "queue.ram_need(" in inspect.getsource(module)
    accept = work_queue.accept_for({"ffmpeg", "demucs", "whisper"},
                                   {"jamendo_round": None})
    job = {"kind": "jamendo_round",
           "needs": ["ffmpeg", "demucs", "whisper", "ram12"]}
    assert not accept(job)
    assert work_queue.accept_for({"ffmpeg", "demucs", "whisper", "ram12"},
                                 {"jamendo_round": None})(job)


def test_the_memory_of_this_computer_is_known() -> None:
    from modules import proc

    found = proc.total_ram_gb()
    assert found is None or found > 0.5
    assert isinstance(proc.big_ram(), bool)


# ---- B782: Dutch and German lines stay, their words move -----------------

def test_two_aligners_keep_dutch_lines(monkeypatch) -> None:
    from modules import pipeline

    lines = (_line([1.0, 1.5], 2.0), _line([2.0, 2.4, 2.8], 3.5))
    moved = [_line([0.7, 1.9], 2.3), _line([2.2, 2.6, 3.0], 3.6)]
    monkeypatch.setattr(pipeline, "_two_aligners_ready", lambda c, t: True)
    monkeypatch.setattr(pipeline, "_two_aligner_words",
                        lambda c, t, room: list(moved))
    monkeypatch.setattr(pipeline, "_block_model",
                        lambda c, key, timed, work: tuple(work()))
    for language, kept in (("nl", True), ("de", True), ("en", False)):
        monkeypatch.setattr(pipeline, "_language_for",
                            lambda c, track, lang=language: lang)
        out = pipeline._words_by_two_aligners(None, lines)
        same = all((a.start, a.end) == (b.start, b.end)
                   for a, b in zip(lines, out))
        assert same is kept


def test_a_round_that_crashed_on_a_helper_goes_to_another(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "j")
    said = []
    outcome = work_queue.work(
        queue, "A-cpu", "cpu", "1.0", {"x": lambda *a: {
            "failed": "the round's process stopped abruptly",
            "crashed": True}},
        stop=lambda: False, say=lambda key, values: said.append(key),
        idle_s=0, sleep=lambda s: None, once=True)
    assert outcome == "stopped" and "helper_round_crashed" in said
    assert (queue.jobs / "j.json").exists()            # back for another
    assert not queue.answers()
