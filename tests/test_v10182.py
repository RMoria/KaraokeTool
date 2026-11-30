"""v1.0.182: C.11 goes on to the next portion while the last rounds of
one go out; C.12 reads the CDs at 100 % with an old reading again; the
copy to the storage (M.1) and the tools (M.2) on the board."""
import json
import time
from pathlib import Path


def test_c11_hands_the_next_portion_to_the_reading() -> None:
    import inspect

    from modules import cd_collection, cdg_survey

    source = inspect.getsource(cd_collection.run)
    assert "more=more" in source
    survey = inspect.getsource(cdg_survey.run)
    assert "next_portion()" in survey and "steps.grow(" in survey


def test_steps_grow() -> None:
    from modules import test_panel

    steps = test_panel.Steps(lambda *a: None, "C.11", 500)
    steps.grow(500)
    assert steps._total == 1000


def test_c12_takes_the_discs_read_by_an_old_reader(tmp_path,
                                                   monkeypatch) -> None:
    from modules import cdg, cdg_reread, cdg_text

    read = tmp_path / "karaokecd_read"
    read.mkdir()
    for name in ("A - B.cdg", "C - D.cdg", "C - D.mp3"):
        (read / name).write_bytes(b"x")
    monkeypatch.setattr(cdg_text, "is_kept", lambda folder, disc, reader:
                        disc.name == "A - B.cdg" and
                        reader == cdg.READER_VERSION)
    old = cdg_reread.old_readings(read, tmp_path / "karaokecd")
    assert [disc.name for disc in old] == ["C - D.cdg"]
    assert cdg_reread.old_readings(tmp_path / "none", tmp_path) == []


def test_c12_is_a_test_of_its_own_process() -> None:
    from modules import experiments, test_child

    assert "C.12" in [action.code for action in experiments.actions()]
    assert "C.12" in test_child.CODES


def test_the_copy_shows_on_the_board(tmp_path) -> None:
    from modules import media_mirror as mm
    from modules import test_board

    test_board.clear()
    path = tmp_path / mm.PROGRESS
    mm.write_progress(path, "copy", 500, 172610, copied=20, gb=1.5)
    mm.show_progress(tmp_path)
    entry = [e for e in test_board.snapshot() if e["code"] == "M.1"][0]
    assert entry["state"] == test_board.RUNNING
    assert entry["done"] == 500 and entry["total"] == 172610
    assert test_board.running_count() == 0        # no test
    mm.write_progress(path, "clear media", 1000, 172610)
    mm.show_progress(tmp_path)
    assert "media" in test_board.snapshot()[0]["phase"]
    mm.write_progress(path, "done", 172610, 172610)
    mm.show_progress(tmp_path)
    assert test_board.snapshot()[0]["state"] == test_board.DONE
    # an old one is of a copy that is no more
    mm.write_progress(path, "copy", 5, 10)
    data = json.loads(path.read_text())
    data["at"] = time.time() - 2 * mm.PROGRESS_FRESH_S
    path.write_text(json.dumps(data))
    test_board.running("M.1")
    mm.show_progress(tmp_path)
    assert test_board.snapshot()[0]["state"] == test_board.DONE
    test_board.clear()


def test_the_tools_show_on_the_board() -> None:
    import inspect

    from modules import gui

    source = inspect.getsource(gui)
    assert 'test_board.running("M.2"' in source
    assert Path  # noqa: B018
