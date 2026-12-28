"""v1.0.122: E.10 only on Dutch songs, its murmel rounds bound to the
computers with access and Whisper on every helper; a test a pause left
goes on after the tests started next; a round that crashed on a small
computer goes to a bigger one; a kind of round without a computer waits
until the shut-outs lapse."""
import inspect
import json

from modules import murmel_trial, test_panel, work_queue


def test_e10_is_dutch_only_and_whisper_goes_anywhere() -> None:
    source = inspect.getsource(murmel_trial.run)
    assert "disc_folders" not in source
    assert 'if system == "murmel":' in source and \
        'job["needs"].append("murmel")' in source     # v1.0.320
    rows = [("NL: a", "murmel", {"words": 3, "wer": 1.0}),
            ("NL2000: b", "whisper", {"words": 3, "wer": 2.0})]
    assert set(murmel_trial.totals(rows)) == {"murmel|nl", "whisper|top2000"}


def test_a_paused_test_comes_after_the_new_ones(tmp_path) -> None:
    codes = [a.code for a in test_panel.runnable_actions()][:3]
    test_panel.remember_running(tmp_path, codes[:2], "all")
    found = test_panel.paused_actions(tmp_path, [codes[1], codes[2]])
    assert [a.code for a in found] == [codes[0]]
    test_panel.forget_running(tmp_path)
    assert test_panel.paused_actions(tmp_path, codes) == []
    from modules import gui

    assert "paused_actions(" in inspect.getsource(gui.MainWindow._start_tests)


def test_a_round_that_crashed_on_a_small_computer_asks_more(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    job = {"id": "a", "kind": "k", "class": "sep:x", "needs": ["ram8"]}
    (queue.claimed / "a.json").write_text(json.dumps(job))
    queue.mark_more_ram(job, total_gb=7.9)
    stored = json.loads((queue.claimed / "a.json").read_text())
    assert stored["ram_over"] == 7.9
    assert "ram10" in queue.with_ram_need(stored, None)["needs"]
    queue.mark_more_ram(job, total_gb=32.0)          # big: not marked more
    assert json.loads((queue.claimed / "a.json").read_text())[
        "ram_over"] == 7.9
    assert "queue.mark_more_ram(job)" in inspect.getsource(work_queue._work)


def test_no_computer_left_waits_for_the_shut_outs_to_lapse() -> None:
    assert work_queue.STRAND_WAIT_S > work_queue.Queue.EXCLUDE_KEEP_S
    assert "strand_since" in inspect.getsource(work_queue._run_jobs)
