"""v1.0.197: answers taken over without holding them; slim analysis
lines; a child that ended itself begins again; actions leave the board;
the program decides the order of the rounds; the helper's fingerprint
leaves out what only the program runs; C.13 fills up to 200."""
import json
import time
import types


def test_answers_are_taken_over_from_their_place(tmp_path) -> None:
    from modules import work_queue

    path = tmp_path / "run_1.jsonl"
    lines = [{"id": "a", "kind": "x", "files": False, "result": {"v": 1}},
             {"id": "b", "kind": "x", "files": True, "result": {"v": 2}},
             {"id": "c", "kind": "x", "files": False, "result": {"v": 3}},
             {"id": "c", "kind": "x", "files": True, "result": {"v": 4}},
             {"id": "d", "kind": "cdg_read", "files": False, "slim": True,
              "result": {"ok": True}}]
    path.write_text("".join(json.dumps(line) + "\n" for line in lines)
                    + "not json\n")
    kept = work_queue.KeptAnswers(path)
    assert len(kept) == 1 and set(kept.places) == {"a"}
    assert kept.pop("a")["result"] == {"v": 1}
    assert kept.pop("a") is None and kept.pop("zz", "no") == "no"
    assert set(work_queue.kept_answers(path)) == {"a"}
    assert len(work_queue.KeptAnswers(None)) == 0


def test_readings_and_lyrics_are_slim_in_the_analysis(tmp_path) -> None:
    from modules import work_queue

    path = tmp_path / "run.jsonl"
    work_queue.keep_for_analysis(path, {
        "job": {"id": "r", "kind": "cdg_read", "payload": {"big": "x" * 999}},
        "result": {"song": {"lines": ["y" * 999]}, "seconds": 3.0}},
        files=False)
    work_queue.keep_for_analysis(path, {
        "job": {"id": "s", "kind": "other", "payload": {"p": 1}},
        "result": {"song": 1}}, files=False)
    first, second = [json.loads(line) for line in path.read_text()
                     .splitlines()]
    assert first["slim"] and first["payload"] is None
    assert first["result"] == {"seconds": 3.0, "ok": True}
    assert second["result"] == {"song": 1} and "slim" not in second


def test_a_child_that_heard_nothing_begins_again() -> None:
    import inspect

    from modules import gui, test_child

    assert issubclass(test_child.ChildOrphaned, test_child.ChildFailed)
    assert test_child.ORPHAN_EXIT == 3
    source = inspect.getsource(gui)
    assert "except test_child.ChildOrphaned:" in source


def test_actions_leave_the_board_soon(monkeypatch) -> None:
    from modules import test_board

    test_board.clear()
    test_board.running("M.2")
    test_board.done("M.2")
    test_board.running("C.99")
    test_board.done("C.99")
    later = time.time() + test_board.ACTION_SHOWN_S + 5
    codes = [entry["code"] for entry in test_board.snapshot(now=later)]
    assert codes == ["C.99"]
    test_board.clear()


def test_m2_only_when_tools_are_looked_at(monkeypatch, tmp_path) -> None:
    from modules import tool_updates

    monkeypatch.setattr(tool_updates.sys, "platform", "win32")
    monkeypatch.setattr(tool_updates.shutil, "which", lambda name: "w")
    assert tool_updates.due(tmp_path)
    tool_updates._save(tmp_path, {"looked": {"yt-dlp": time.time(),
                                             "ffmpeg": time.time()}})
    assert not tool_updates.due(tmp_path)


def test_the_helper_follows_the_programs_order(tmp_path) -> None:
    from modules import round_order, work_queue

    queue = work_queue.Queue(tmp_path).ensure()
    for name, cls, seq in (("a", "light", 1), ("b", "heavy", 1),
                           ("c", "light", 2)):
        (queue.jobs / f"{name}.json").write_text(json.dumps(
            {"id": name, "kind": "x", "class": cls, "seq": seq,
             "run": "r"}))
    assert round_order.write(queue) == 3
    data = json.loads((tmp_path / work_queue.ORDER).read_text())
    assert data["light"][-1] == "c" and set(data["heavy"]) == {"a", "b",
                                                                 "c"}
    found = [(0.0, 0.0, f"{n}.json", None, {"id": n}) for n in "cba"]
    ordered = work_queue.program_order(tmp_path, found, False)
    assert [item[4]["id"] for item in ordered] == data["light"]
    # an old order is not followed
    data["at"] = time.time() - work_queue.ORDER_FRESH_S - 5
    (tmp_path / work_queue.ORDER).write_text(json.dumps(data))
    assert work_queue.program_order(tmp_path, found, False) is None


def test_what_only_the_program_runs_does_not_touch_the_helper() -> None:
    import test_helper_files as helper_files

    text = (helper_files.ROOT / "modules/work_queue.py").read_bytes()
    base = helper_files._code_of("modules/work_queue.py", text)
    more = text + b"\n\ndef kept_answers(path):\n    return 1\n"
    # a program-only function changed: the helper's code is the same
    changed = text.replace(b"def kept_answers(", b"def kept_answers_(")
    assert helper_files._code_of("modules/work_queue.py", more) != b"" \
        and base
    assert helper_files._code_of(
        "modules/work_queue.py",
        text.replace(b"# v1.0.197", b"# v1.0.197 a remark")) == base
    assert helper_files._code_of("modules/work_queue.py", changed) != base


def test_c13_fills_up_once_and_keeps_what_it_had(monkeypatch,
                                                 tmp_path) -> None:
    from modules import cd_collection, cdg_done, cdg_text
    from modules import cdg_yardstick as cy
    from modules import storage_host, video_trial

    def song():
        return {"song": {"lines": [{"words": [
            {"text": f"w{n}", "start": n * 2.0, "end": n * 2.0 + 1}]}
            for n in range(10)]},
            "compare": {"complete": "yes", "match_share": 100,
                        "reference_lines": 10, "doubtful": 0,
                        "filled_lyrics": 0, "filled_other": 0}}

    videos = tmp_path / "v"
    discs = videos / "karaokecd"
    read = cdg_done.read_folder(discs)
    read.mkdir(parents=True)
    kept = cdg_text.folder_of(discs)
    kept.mkdir(parents=True, exist_ok=True)
    (read / "A - B.cdg").write_bytes(b"x")
    (kept / "A - B.json").write_text(json.dumps(song()))
    # a reading beside the disc (C.9) and one of a second disc
    (read / "C - D.cdg").write_bytes(b"x")
    (read / "C - D.json").write_text(json.dumps(song()))
    (read / "E - F.cdg").write_bytes(b"x")
    (kept / "E - F (2).json").write_text(json.dumps(song()))
    monkeypatch.setattr(video_trial, "videos_folder", lambda c: videos)
    monkeypatch.setattr(cd_collection, "folder_of", lambda c: None)
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: None)
    config = tmp_path / "config"
    config.mkdir()
    (config / cy.LIST).write_text("# set\nA - B.cdg\n")
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=config))
    cy.run(context, lambda *a: None, lambda: False)
    names = cy.listed(config)
    assert names[0] == "A - B.cdg"
    assert sorted(names) == ["A - B.cdg", "C - D.cdg", "E - F.cdg"]
    # the owner takes one out: no filling up again
    (config / cy.LIST).write_text("A - B.cdg\n")
    cy.run(context, lambda *a: None, lambda: False)
    assert cy.listed(config) == ["A - B.cdg"]
