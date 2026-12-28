"""v1.0.120: a round of a run that ended in this program never waits on;
C.3 learns only from lyrics that fit and counts a word once per disc; a
song found by text only when the disc fits it; the KaraFun song list gone,
the KaraFun download in the settings with "Nu downloaden"."""
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules import cdg_glyphs, cdg_survey, work_queue


# -- rounds of an ended run ------------------------------------------------------

def test_a_waiting_round_of_an_ended_run_goes(tmp_path, monkeypatch) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    ended, older = "100-1", "50-2"
    monkeypatch.setattr(work_queue, "ENDED_RUNS", {ended})
    monkeypatch.setattr(work_queue, "ACTIVE_RUNS", set())
    for name, run in (("a", ended), ("b", older)):
        (queue.jobs / f"{name}.json").write_text(json.dumps(
            {"id": name, "kind": "k", "run": run, "label": f"#1 {name}"}))
    assert queue._run_over(ended)
    assert not queue._run_over(older)    # an earlier start: left alone
    gone = queue.fail_orphaned_pinned()
    assert gone == ["a"]
    assert (queue.jobs / "b.json").exists()


def test_a_paused_run_keeps_its_rounds() -> None:
    import inspect

    source = inspect.getsource(work_queue.run_jobs)
    assert "except Paused:" in source and "ENDED_RUNS.add" in source


# -- C.3 learning ------------------------------------------------------------------

def _song(words):
    return {"lines": [{"words": [{"text": w, "exact": True}
                                 for w in words]}], "language": "en"}


def test_a_word_counts_once_per_disc_and_a_pass_starts_afresh() -> None:
    table = cdg_glyphs.Table()
    table.remember_words(_song(["love", "love", "me", "love"]))
    assert table.words["love"] == 1
    table.remember_words(_song(["love"]))
    assert table.words["love"] == 2 and table.lang_words["en"]["love"] == 2
    table.forget_words()
    assert not table.words and not table.lang_words


def test_lyrics_of_another_song_teach_nothing(monkeypatch) -> None:
    from modules import cdg_text

    asked = []

    class Table:
        def fully_learned(self, *args):
            return False

        def learn_answers(self, *args):          # v1.0.152
            return 0

        def learn(self, *args, **kwargs):
            asked.append("learn")
            return 3

        def learn_near(self, *args, **kwargs):
            return 0

    monkeypatch.setattr(cdg_text, "compare",
                        lambda song, lines, clean=False: {"match_share": 40})
    reference = SimpleNamespace(lines=["some other song"])
    assert cdg_survey.learn(Table(), Path("a.zip"), _song(["x"]),
                            reference) == 0
    assert asked == []
    monkeypatch.setattr(cdg_text, "compare",
                        lambda song, lines, clean=False: {"match_share": 90})
    assert cdg_survey.learn(Table(), Path("a.zip"), _song(["x"]),
                            reference) == 3


def test_a_song_found_by_text_must_fit(monkeypatch) -> None:
    from modules import cdg_text, lyrics_fetch

    song = {"lines": [{"words": [{"text": w, "exact": True}
                                 for w in "one two three".split()]}]}
    monkeypatch.setattr(lyrics_fetch, "fetch_reference",
                        lambda artist, title: SimpleNamespace(
                            lines=[title]) if artist == "Other" else None)
    monkeypatch.setattr(lyrics_fetch, "search_by_text",
                        lambda text: [("Other", "wrong"), ("Other", "right")])
    monkeypatch.setattr(cdg_text, "compare", lambda s, lines, clean=False: {
        "match_share": 80 if lines == ["right"] else 10})
    found = cdg_survey.lyrics_for("A", "B", song, True)
    assert found is not None and found.lines == ["right"]
    monkeypatch.setattr(lyrics_fetch, "search_by_text",
                        lambda text: [("Other", "wrong")])
    assert cdg_survey.lyrics_for("A", "B", song, True) is None


def test_no_graphics_and_versions_have_a_status_of_their_own() -> None:
    assert cdg_survey.no_graphics(Path("SC1234-05 - A - B (No Graphics).zip"))
    assert not cdg_survey.no_graphics(Path("SC1234-05 - A - B.zip"))
    assert cdg_survey.SEARCH_FITS < cdg_survey.VERSION_FROM < \
        cdg_survey.OTHER_SONG


# -- the KaraFun song list is gone ---------------------------------------------------

def test_the_song_list_is_gone() -> None:
    root = Path(__file__).resolve().parents[1]
    assert not (root / "modules" / "song_catalog.py").exists()
    assert not (root / "private" / "karafun").exists()
    for path in list((root / "modules").glob("*.py")) + \
            list((root / "private").rglob("*.py")):
        assert "song_catalog" not in path.read_text(encoding="utf-8"), path


# -- the KaraFun download in the settings ----------------------------------------------

def _download():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import karafun_download

    return karafun_download


def test_download_now_resets_the_week(tmp_path) -> None:
    kd = _download()
    now = time.time()
    assert not kd.wanted_now(tmp_path, now)            # no archive
    kd.archive_path(tmp_path).write_text("")
    kd.save_settings(tmp_path, {"enabled": False, "next": now + 3 * 86400})
    assert not kd.wanted_now(tmp_path, now)
    kd.ask_now(tmp_path, now)
    assert kd.wanted_now(tmp_path, now)                # also when off
    settings = kd.after_round(tmp_path, False, now + 60)
    assert "now" not in settings
    # v1.0.311: a week on, at 02:00
    assert time.localtime(settings["next"]).tm_hour == 2
    assert 6 * 86400 < settings["next"] - now < 8 * 86400
    assert not kd.wanted_now(tmp_path, now + 120)
    kd.save_settings(tmp_path, dict(settings, enabled=True))
    assert kd.wanted_now(tmp_path, settings["next"] + 1)


def test_the_download_has_a_settings_group(tmp_path) -> None:
    kd = _download()
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton

    QApplication.instance() or QApplication([])
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    kd.archive_path(tmp_path).write_text("")
    group = kd.build_group(None, context)
    group.findChild(QCheckBox).setChecked(True)
    settings = kd.load_settings(tmp_path)
    assert settings["enabled"] and settings["next"] > time.time()
    looked = []
    kd.LOOK[0] = lambda: looked.append(1)
    try:
        group.findChild(QPushButton).click()
        assert kd.load_settings(tmp_path)["now"]
    finally:
        kd.LOOK[0] = None
    from modules import plugins

    assert kd.build_group in plugins.registry().settings


def test_the_storage_watch_waits_three_looks() -> None:
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    root = Path(__file__).resolve().parents[1]
    script = (root / "parts" / "relay" / "server_setup.sh.in").read_text(
        encoding="utf-8")
    assert "kt_nas_fails" in script and 'MAILTO=\\"\\"' in script
    assert "TimeoutSec=180" in script and "/sbin/e-smith" in script
