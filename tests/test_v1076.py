"""v1.0.76: idle computers get the next test, also when they cannot do
the rounds there are; only tests with rounds out count."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _job(key, needs=(), run="r1", cls="jam:baseline", **extra):
    from modules import work_queue as wq

    return dict({"id": wq.job_id(key), "run": run, "kind": "k",
                 "class": cls, "version": "1.0", "label": key,
                 "needs": list(needs), "priority": 0,
                 "payload": {"key": key}}, **extra)


def test_a_computer_that_cannot_do_any_waiting_round_is_spare(
        tmp_path) -> None:
    from modules import work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    for n in range(3):
        queue.publish(_job(f"big{n}", needs=("whisper", "ram12")))
    queue.status("BarWin10", "waiting", "cpu",
                 can=("whisper", "ram8", "roformer"))
    queue.status("Pav", "waiting", "cpu", can=("whisper", "ram12"))
    assert wq.spare_waiting(queue) == ["BarWin10"]
    queue.publish(_job("small", needs=("roformer",)))
    assert wq.spare_waiting(queue) == []
    # a round meant for another is not one it could take
    queue.publish(_job("theirs", needs=(), **{"for": "Pav"}))
    queue.status("Mini", "waiting", "cpu", can=("ram4",))
    assert wq.spare_waiting(queue) == ["Mini"]


def test_only_tests_with_rounds_out_count(tmp_path) -> None:
    from modules import run_code
    from modules import work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    for test, run in (("C.5", "rc5"), ("1.5.25", "r25"), ("1.5.22", "r22")):
        code = queue.root / run_code.CODE_DIR / f"code_{run}"
        code.mkdir(parents=True)
        (code / "manifest.json").write_text("{}", encoding="utf-8")
        run_code.start_run(queue.root, test, "1.0.76", f"code_{run}",
                           run=run)
    queue.publish(_job("a", run="r25"))
    queue.publish(_job("b", run="r22"))
    assert wq.tests_with_rounds(queue, ["C.5", "1.5.25", "1.5.22",
                                        "E.7"]) == ["1.5.25", "1.5.22"]
    assert wq.MAX_TESTS_AT_ONCE == 3 and wq.SPARE_PAUSE_S >= 60


def test_the_panel_counts_and_pauses() -> None:
    gui = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert "tests_with_rounds(" in gui and "SPARE_PAUSE_S" in gui
    assert "or _spare_helpers(context)" in gui
