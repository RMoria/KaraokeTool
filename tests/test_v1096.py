"""v1.0.96: discs that draw their text anew are read, a kept disc with no
lines is read again, the language of the lyrics for 1.5.22, the reason
B800 moved nothing, a round for more than one computer, and E.9 - other
singing aligners on MainPC and Pav."""
from __future__ import annotations

import ast
import inspect

from modules import aligners, cdg, cdg_text, experiments, queue_jobs
from modules import jamendo_trial, pipeline, work_queue
from modules.translations import TRANSLATIONS


def test_the_reader_can_follow_a_redrawn_picture() -> None:
    assert "redraw" in inspect.signature(cdg.read).parameters
    source = inspect.getsource(cdg.read_song)
    assert "redraw=True" in source


def test_a_kept_disc_without_lines_is_read_again(tmp_path) -> None:
    disc = tmp_path / "disc.cdg"
    disc.write_bytes(b"\0" * 24)
    target, _text = cdg_text.paths(tmp_path, disc)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('{"song": {"lines": [], "size": 24, "mtime": 1.0, '
                      '"reader_version": "x"}}', encoding="utf-8")
    assert cdg_text.is_kept(tmp_path, disc) is False


def test_the_language_comes_from_the_lyrics() -> None:
    assert callable(jamendo_trial.lyrics_language)
    assert "lyrics_language(project)" in inspect.getsource(
        jamendo_trial.run_own)


def test_why_the_voice_start_moved_nothing_is_logged() -> None:
    for language in ("nl", "en"):
        text = TRANSLATIONS[language]["log_voice_start_why"]
        assert text.count("%s") == 5
    assert "log_voice_start_why" in inspect.getsource(
        pipeline._starts_on_voice)


def test_a_round_for_more_than_one_computer() -> None:
    job = {"for": "MainPC,Pav"}
    assert work_queue.addressed_to(job, "MainPC-1", here=False)
    assert work_queue.addressed_to(job, "pav", here=False)
    assert not work_queue.addressed_to(job, "EDE-1", here=False)
    assert work_queue.addressed_to({}, "EDE-1", here=False)


def test_the_aligner_trial_is_registered() -> None:
    codes = [action.code for action in experiments.actions()]
    assert "E.9" in codes
    assert queue_jobs.handlers()[aligners.JOB_KIND] is aligners.run_round
    assert aligners.HOSTS == "MainPC,Pav"
    assert '"for": HOSTS' in inspect.getsource(aligners.run)


def test_the_aligners_get_the_words_of_the_hand_timing() -> None:
    hand = [{"syllables": [{"text": "Hé", "start": 1.0},
                           {"text": "llo", "start": 1.2},
                           {"text": " wörld!", "start": 1.5}]},
            {"syllables": [{"text": "42", "start": 3.0},
                           {"text": " it’s", "start": 3.2}]},
            {"disabled": True, "syllables": [{"text": "no", "start": 9}]}]
    words = aligners.truth_words(hand)
    assert [w["word"] for w in words] == ["hello", "world", "it's"]
    assert aligners.lyrics_lines(words) == "hello world\nit's\n"
    found = aligners.compare(words, [1.1, 1.9, 3.25])
    assert found["words"] == 3 and found["within"] == 66.7
    assert found["line_within"] == 100.0 and not found["count_differs"]
    assert aligners.compare(words, [1.0])["count_differs"]


def test_the_runner_is_python_and_measures_itself() -> None:
    tree = ast.parse(aligners.RUNNER)
    assert any(isinstance(node, ast.FunctionDef) and node.name == "peak_mb"
               for node in ast.walk(tree))
    for needle in ("max_memory_allocated", "PeakWorkingSetSize",
                   "sys.path.append(deps)", "weights_only"):
        assert needle in aligners.RUNNER


def test_every_variant_has_a_repository() -> None:
    for name, way in aligners.VARIANTS.values():
        assert name in aligners.REPOSITORIES
    for name in aligners.REPOSITORIES:
        repository, branch, packages, works_on = \
            aligners.REPOSITORIES[name]
        assert "/" in repository and works_on in ("mix", "vocals")


def test_the_report_names_what_was_not_run() -> None:
    rows = [("s", "mtl_mtl", {"words": 3, "within": 66.7,
                              "line_within": 50.0, "median": 0.1,
                              "seconds": 12, "peak_mb": 900,
                              "gpu_mb": 300, "size_mb": 130}),
            ("s", "schufo", {"failed": "boom"})]
    text = aligners.report_text(rows)
    # v1.0.99: a column "shift off" after the words
    assert "| mtl_mtl | 1 | 66.7 | - | 50.0 |" in text
    assert "boom" in text and "SOFA" in text and "AutoLyrixAlign" in text
    header, line = text.splitlines()[4:6]
    assert header.count("|") == line.count("|")
    totals = aligners.totals(rows)
    assert totals["schufo"]["failed"] == 1


def test_the_aligner_texts_exist_in_both_languages() -> None:
    keys = [k for k in TRANSLATIONS["nl"] if k.startswith("e9_")]
    assert len(keys) >= 10
    for key in keys:
        assert key in TRANSLATIONS["en"]


def test_a_new_address_of_the_main_program_is_taken_at_once(
        monkeypatch, tmp_path) -> None:
    import tools.helper as helper

    monkeypatch.setattr(helper, "HOME", tmp_path)
    monkeypatch.setattr(helper, "_reachable", lambda path, timeout=15: False)
    (tmp_path / "share.txt").write_text("C:/Muziek\\karaoketool\n")
    said = []
    check = helper._switch_watch("C:/Muziek\\karaoketool", False, False,
                                 lambda key, values: said.append(key))
    assert not check() and not check.changed()
    (tmp_path / "share.txt").write_text("\\\\10.0.0.18\\Tools\\karaoketool\n")
    assert check() and check.changed()
    assert check()
    assert said == ["helper_share_changed"]
    for language in ("nl", "en"):
        assert "{share}" in TRANSLATIONS[language]["helper_share_changed"]


def test_a_share_counts_when_the_work_is_there(tmp_path) -> None:
    import json
    import os
    import time

    import tools.helper as helper

    share = tmp_path / "KaraokeTool"
    queue = work_queue.queue_folder(share)
    (queue / "workers").mkdir(parents=True)
    (queue / "jobs").mkdir()
    assert not helper._live(str(share), own="ede")
    mine = queue / "workers" / "EDE-gpu.json"
    mine.write_text(json.dumps({"host": "EDE"}))
    assert not helper._live(str(share), own="ede"), "only itself there"
    other = queue / "workers" / "Pav-gpu.json"
    other.write_text(json.dumps({"host": "Pav"}))
    assert helper._live(str(share), own="ede")
    old = time.time() - helper.LIVE_S - 60
    os.utime(other, (old, old))
    assert not helper._live(str(share), own="ede"), "said nothing for long"
    (queue / "jobs" / "x.json").write_text("{}")
    assert helper._live(str(share), own="ede"), "a round waits there"


def _relay_part():
    from modules import plugins

    return plugins.registry().relay


def test_a_quiet_share_tries_the_web_site_first(monkeypatch,
                                                tmp_path) -> None:
    import json

    import pytest

    import tools.helper as helper

    relay = _relay_part()
    if relay is None:
        pytest.skip("without the private parts")
    monkeypatch.setattr(helper, "HOME", tmp_path)
    (tmp_path / relay.CONFIG).write_text(json.dumps(
        {"url": "https://x/", "key": "k", "always": False}))
    monkeypatch.setattr(helper, "_installing", lambda *a: False)
    monkeypatch.setattr(helper, "_owner_asked", lambda: False)
    monkeypatch.setattr(helper, "_tell", lambda text: None)
    monkeypatch.setattr(helper, "mirror_logs", lambda *a: None)
    monkeypatch.setattr(helper, "_keep_mirroring", lambda *a: None)
    monkeypatch.setattr(helper, "update_waiting", lambda *a: False)
    share = tmp_path / "local" / "karaoketool"
    share.mkdir(parents=True)
    went = []

    def fake_session(requested, window, part, config, serve_, update, sleep):
        went.append("web")
        return helper.OWNER_EXIT

    monkeypatch.setattr(helper, "relay_session", fake_session)
    code = helper.session("auto", {"ended": lambda: None},
                          find=lambda s: str(share),
                          serve_=lambda *a, **k: went.append("share") or 0,
                          update=lambda s: False, sleep=lambda s: None,
                          live=lambda s: False)
    assert code == helper.OWNER_EXIT and went == ["web"]

    # the web site does not answer: the share after all
    monkeypatch.setattr(helper, "relay_session",
                        lambda *a: went.append("web") or None)
    went.clear()
    code = helper.session("auto", {"ended": lambda: None},
                          find=lambda s: str(share),
                          serve_=lambda *a, **k: went.append("share")
                          or helper.OWNER_EXIT,
                          update=lambda s: False, sleep=lambda s: None,
                          live=lambda s: False)
    assert code == helper.OWNER_EXIT and went == ["web", "share"]
