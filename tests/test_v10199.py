"""v1.0.199: KaraFun towards 100 % - the readers confirm a word they read
alike; the CD lines only of the songs asked for, by the computer of the
storage; what holds each video in the register; K.13, the fixed
yardstick of KaraFun; the things of C:/Muziek in the program's folder."""
import csv
import json
import types

from modules import video_check, video_lyrics


def _line(text, at):
    return video_lyrics.LyricLine(text, at, at + 4.0, "front")


def test_two_readers_that_agree_confirm_a_word() -> None:
    read = video_lyrics.VideoLyrics("v", 60, [_line("zwartepiet danst", 10)])
    alone = video_check.check(read, None, frozenset(), vote=False)
    words = alone["lines"][0]["words"]
    assert not any(word.get("confirmed") for word in words)
    both = video_check.check(read, None, frozenset(), vote=False,
                               readers={"10.0": ["zwartepiet", "danst"]})
    sources = [word.get("confirmed") for word in both["lines"][0]["words"]]
    assert sources == ["readers", "readers"]
    # a word of two letters is not enough
    short = video_lyrics.VideoLyrics("v", 60, [_line("ab cd", 10)])
    found = video_check.check(short, None, frozenset(), vote=False,
                                readers={"10.0": ["ab", "cd"]})
    assert not any(w.get("confirmed") for w in found["lines"][0]["words"])
    assert video_check.FINISH_VERSION == "9"


def test_only_the_cds_of_the_songs_asked_for(tmp_path) -> None:
    from modules import cdg_text, counterpart_check

    videos = tmp_path / "v"
    discs = videos / "karaokecd"
    kept = cdg_text.folder_of(discs)
    kept.mkdir(parents=True)
    for stem in ("Abba - Sos", "Queen - Bohemian Rhapsody"):
        (kept / f"{stem}.json").write_text(json.dumps({"song": {"lines": [
            {"words": [{"text": "x", "exact": True}]}]}}))
    wanted = {counterpart_check._names("Abba - Sos")[0]}
    found = video_check.cd_index(videos, wanted)
    assert list(found) == list(wanted)
    got = video_check.cd_lines(str(videos), ["Abba - Sos"])
    assert list(got["cds"]) == list(wanted)
    from modules import storage_host

    assert "k1_cd_lines" in storage_host.TASKS


def test_what_holds_a_video_is_in_the_register(tmp_path) -> None:
    from modules import song_db

    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=tmp_path / "config"))
    rows = [{"video": "a.mp4", "reference_lines": 20, "coverage": 100,
             "complete": "yes"},
            {"video": "b.mp4", "reference_lines": 0, "coverage": 0},
            {"video": "c.mp4", "reference_lines": 9, "coverage": 100}]
    review = [["c.mp4", 1, "1.0", "x", "y", "differs"],
              ["c.mp4", 2, "2.0", "x", "x", "unconfirmed"]]
    assert video_check.register(context, rows, review) == 3
    db = song_db.connect(song_db.path_of(context.paths.config_dir))
    assert song_db.reasons(db, song_db.KARAFUN) == {
        "": 1, "no_lyrics": 1, "differs": 1}
    row = db.execute("SELECT blockers FROM discs WHERE name='c.mp4'"
                     ).fetchone()
    assert json.loads(row[0]) == {"differs": 1, "unconfirmed": 1}
    db.close()


def test_an_old_register_gets_the_new_column(tmp_path) -> None:
    import sqlite3

    from modules import song_db

    path = tmp_path / song_db.FILE
    old = sqlite3.connect(str(path))
    old.execute("CREATE TABLE discs (place TEXT NOT NULL, name TEXT NOT "
                "NULL, size INTEGER, mtime REAL, double_of TEXT DEFAULT '', "
                "reason TEXT DEFAULT 'none', reader TEXT DEFAULT '', "
                "read_at REAL, complete TEXT DEFAULT '', language TEXT "
                "DEFAULT '', interim_at REAL, updated REAL, PRIMARY KEY "
                "(place, name))")
    old.commit()
    old.close()
    db = song_db.connect(path)
    song_db.put(db, "karafun", {"x": {"blockers": "{}"}})
    db.close()


def _finish(complete="yes", estimated=False, lines=10):
    return {"numbers": {"complete": complete, "coverage": 100.0},
            "lines": [{"words": [
                {"text": f"w{n}", "start": n * 3.0, "end": n * 3.0 + 1,
                 "confirmed": "lyrics",
                 **({"estimated": True} if estimated else {})}]}
                for n in range(lines)]}


def test_k13_chooses_once_and_measures(monkeypatch, tmp_path) -> None:
    from modules import karafun_yardstick as ky
    from modules import video_trial, work_queue

    videos = tmp_path / "v"
    place = video_check.check_folder(videos)
    place.mkdir(parents=True)
    with (place / "overzicht.csv").open("w", encoding="utf-8-sig",
                                        newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["video", "complete"])
        for key in ("a.mp4", "b.mp4", "c.mp4", "d.mp4"):
            writer.writerow([key, "yes"])
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(video_trial, "videos_folder", lambda c: videos)
    for key, found in (("a.mp4", _finish()), ("b.mp4", _finish()),
                       ("c.mp4", _finish(estimated=True)),
                       ("d.mp4", _finish(lines=3))):
        video_check.keep_finish(queue, key, found)       # v1.0.219
    config = tmp_path / "config"
    config.mkdir()
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=config))
    text = ky.run(context, lambda *a: None, lambda: False)
    assert ky.listed(config) == ["a.mp4", "b.mp4"]
    assert "times: 1" in text and "short: 1" in text
    # K.1 now reads one word otherwise: the measure says it
    worse = _finish()
    worse["lines"][0]["words"][0]["text"] = "other"
    video_check.keep_finish(queue, "a.mp4", worse)
    ky.run(context, lambda *a: None, lambda: False)
    with (place / ky.HISTORY).open(encoding="utf-8-sig") as handle:
        history = list(csv.DictReader(handle, delimiter=";"))
    assert [row["words_right"] for row in history] == ["20", "19"]
    assert ky.listed(config) == ["a.mp4", "b.mp4"]


def test_k13_is_a_test_in_its_own_process() -> None:
    import os as _os

    import pytest as _pytest

    if _os.environ.get("KT_NO_PRIVATE"):
        _pytest.skip("v1.0.271: the KaraFun tests are private")
    from modules import experiments, test_child

    assert "K.13" in [action.code for action in experiments.actions()]
    assert "K.13" in test_child.CODES


def test_the_golden_set_is_found_in_the_programs_folder(tmp_path) -> None:
    from modules import golden_measure

    root = tmp_path / "KaraokeTool"
    (root / "nakijken" / golden_measure.FOLDER).mkdir(parents=True)
    context = types.SimpleNamespace(paths=types.SimpleNamespace(root=root))
    assert golden_measure.folder_of(context, tmp_path / "storage" / "v") \
        == root / "nakijken" / golden_measure.FOLDER


def test_the_owners_folders_never_go_to_github() -> None:
    from tools import github_export

    for name in ("beheer", "archief", "nakijken", "updates", "web", "data"):
        assert name in github_export.SKIPPED_FOLDERS


def test_k13_fixes_no_empty_set(monkeypatch, tmp_path) -> None:
    from modules import karafun_yardstick as ky
    from modules import video_trial, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(video_trial, "videos_folder",
                        lambda c: tmp_path / "v")
    config = tmp_path / "config"
    config.mkdir()
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=config))
    text = ky.run(context, lambda *a: None, lambda: False)
    assert ky.listed(config) is None and "0" in text
