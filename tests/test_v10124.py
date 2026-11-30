"""v1.0.124: the settings say what the last KaraFun download brought; the
lyric part of a video picture; corrections only where no language has the word
(see tests/test_v10123.py)."""
from pathlib import Path


def test_twins_are_settled_only_at_100(tmp_path, monkeypatch) -> None:
    from modules import karafun_check as kc

    videos = tmp_path / "karaokevideo"
    home = videos / "karafun"
    home.mkdir(parents=True)
    facts = {"A - B.mp4": {"height": 720, "size": 3},
             "A - B (2).mp4": {"height": 360, "size": 2},
             "A - B (3).mp4": {"height": 1080, "size": 9}}
    monkeypatch.setattr(kc, "video_facts", lambda path: dict(
        facts[Path(path).name], name=Path(path).name))
    monkeypatch.setattr(kc, "keep_sound", lambda video, folder, stem: (
        folder / f"{stem}.opus").write_bytes(b"s") and folder / f"{stem}.opus")
    for name in facts:
        (home / name).write_bytes(b"v")
    assert kc.twin_base("A - B (2)") == "A - B"
    lines = [{"text": "la", "appear": 1.0, "vanish": 2.0,
              "words": [{"text": "la", "start": 1.0, "end": 1.5}]}]
    assert kc.move_complete(videos, home / "A - B.mp4", lines)
    twins = tmp_path / "_to_delete" / kc.TWINS
    # the worse one went, the better one stays to replace it at 100 %
    assert (twins / "A - B (2).mp4").exists()
    assert (home / "A - B (3).mp4").exists()
    assert "A - B" in kc.replace_marks(videos)
    assert kc.move_complete(videos, home / "A - B (3).mp4", lines)
    assert kc.read_ledger(videos)["A - B"]["height"] == 1080


def test_disc_twins_wait_for_100(tmp_path, monkeypatch) -> None:
    from modules import cdg_done, cdg_text

    discs = tmp_path / "karaokevideo" / "karaokecd"
    (discs / "cdg_text").mkdir(parents=True)
    read = cdg_done.read_folder(discs)
    for name, size in (("A - B.cdg", 10), ("A - B (2).cdg", 20),
                       ("A - B (3).cdg", 5)):
        (discs / name).write_bytes(b"x" * size)
        (discs / name).with_suffix(".mp3").write_bytes(b"m")
    monkeypatch.setattr(cdg_text, "load", lambda folder, disc: {
        "song": {"lines": []}})
    moved = cdg_done.move_complete(discs, [{"file": "A - B.cdg",
                                            "complete": "yes"}])
    assert moved == ["A - B.cdg"] and (read / "A - B.cdg").exists()
    # the smaller twin went, the bigger stays to be read
    assert not (discs / "A - B (3).cdg").exists()
    assert (discs / "A - B (2).cdg").exists()
    moved = cdg_done.move_complete(discs, [{"file": "A - B (2).cdg",
                                            "complete": "yes"}])
    assert moved == ["A - B (2).cdg"]
    assert (read / "A - B.cdg").stat().st_size == 20
    assert (read / "A - B.mp3").exists()


def test_a_run_going_on_here_is_never_over(tmp_path, monkeypatch) -> None:
    import json

    from modules import run_code, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    record = run_code.start_run(queue.root, "K.1", "1", "c", ["k"], "r9")
    run_code.finish_run(queue.root, record)
    assert queue._run_over("r9")
    queue._run_states = None
    monkeypatch.setattr(work_queue, "ACTIVE_RUNS", {"r9"})
    assert not queue._run_over("r9")
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "kind": "k", "run": "r9"}))
    assert queue.fail_orphaned_pinned() == []


def test_k3_finishes_under_its_own_code() -> None:
    import inspect

    from modules import karafun_check

    source = inspect.getsource(karafun_check.run)
    assert "least=FINISH_SINCE), todo, report, cancelled,\n        keep, code)" \
        in source
    assert "test=code" in inspect.getsource(karafun_check.finish_on_helpers)


def test_c3_lines_confirm_exact_words_and_signs_are_no_words() -> None:
    from modules import cdg_survey
    from modules.cdg_glyphs import counts_as_read, is_read

    song = {"lines": [
        {"status": "match", "words": [{"text": "gonna", "exact": True}]},
        {"status": "close", "words": [{"text": "wanna", "exact": True}]},
        {"status": "extra", "words": [{"text": "??", "exact": False},
                                      {"text": "a?", "exact": False}]}]}
    cdg_survey.mark_line_evidence(song)
    first, second, third = (line["words"] for line in song["lines"])
    assert first[0]["confirmed"] == "line" and is_read(first[0])
    assert "confirmed" not in second[0]
    assert counts_as_read(third[0]) and not counts_as_read(third[1])
    assert is_read({"text": "little", "why": "unknown",
                    "confirmed": "lyrics"})


def test_e10_measures_line_starts_of_own_dutch_songs() -> None:
    from modules import murmel_trial as mt

    truth = mt.truth_of_lines([{"text": "hallo daar jij", "start": 1.0},
                               {"text": "nog een keer", "start": None}])
    assert [w["start"] for w in truth] == [1.0, None, None, None, None, None]
    heard = [{"word": "hallo", "start": 1.2}, {"word": "daar", "start": 1.5},
             {"word": "nog", "start": 4.0}]
    found = mt.measure(truth, heard)
    assert found["within"] == 100.0 and found["median"] == 0.2


def test_a_line_without_a_front_outside_the_lyric_part_is_a_screen() -> None:
    from types import SimpleNamespace as N

    from modules import karafun_check as kc

    sung = [N(kind="front", text="one two", box=(100, 100 + 50 * k, 500,
                                               140 + 50 * k))
            for k in range(4)] * 2
    region = kc.lyric_region(sung)
    assert region is not None
    assert not kc.outside((150, 210, 450, 250), region)
    assert kc.outside((150, 400, 450, 430), region)      # credits below
    assert kc.outside((10, 5, 90, 30), region)           # a corner mark
    assert kc.lyric_region(sung[:3]) is None
    assert not kc.outside((0, 0, 10, 10), None)
    singers = kc._letters("Tina Turner & Rod Stewart")
    assert kc.is_singer("Rod Stewart", singers)
    assert not kc.is_singer("It takes two", singers)
