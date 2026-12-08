"""v1.0.198: the register of the discs (SQLite) - only what is new is
looked at, what happens is ticked off; its copy at every close and every
hour; an update waits for work that may not be broken off; the status
says what runs."""
import json
import time
import types

import pytest


def test_the_register_ticks_off_and_sees_what_is_new(tmp_path) -> None:
    from modules import song_db

    path = tmp_path / "data" / song_db.FILE
    db = song_db.connect(path)
    new, gone = song_db.changed(db, "c", {"a.cdg": (10, 1.0),
                                          "b.cdg": (20, 2.0)})
    assert sorted(new) == ["a.cdg", "b.cdg"] and gone == []
    song_db.put(db, "c", {"a.cdg": {"size": 10, "mtime": 1.0,
                                    "reason": ""},
                          "b.cdg": {"size": 20, "mtime": 2.0,
                                    "reason": "none"}})
    new, gone = song_db.changed(db, "c", {"a.cdg": (10, 1.0),
                                          "b.cdg": (21, 2.0),
                                          "c.cdg": (5, 3.0)})
    assert sorted(new) == ["b.cdg", "c.cdg"] and gone == []
    new, gone = song_db.changed(db, "c", {"a.cdg": (10, 1.0)})
    assert gone == ["b.cdg"] and song_db.count(db, "c") == 1
    db.close()
    song_db.tick(path, "c", "a.cdg", complete="yes", language="nl")
    db = song_db.connect(path)
    assert song_db.names(db, "c", "complete='yes'") == ["a.cdg"]
    assert song_db.reasons(db, "c") == {"": 1}
    song_db.set_meta(db, "k", 5)
    assert song_db.meta(db, "k") == "5"
    db.close()


def test_the_register_is_copied(tmp_path) -> None:
    from modules import song_db

    path = tmp_path / "data" / song_db.FILE
    song_db.connect(path).close()
    target = song_db.backup(path, tmp_path / "storage")
    assert target == tmp_path / "storage" / song_db.FILE and target.exists()
    assert len(list((tmp_path / "storage").glob("kt_songs_*.db"))) == 1
    # the storage away: beside the file
    blocked = tmp_path / "blocked"
    blocked.write_text("a file, not a folder")
    target = song_db.backup(path, blocked / "x")
    assert target == path.parent / song_db.BACKUP_FOLDER / song_db.FILE


def test_the_copy_is_made_at_every_close_and_every_hour() -> None:
    import inspect

    from modules import gui

    main = (inspect.getsourcefile(gui).replace("modules", "").rstrip("\\/")
            .rsplit("gui.py", 1)[0]) + "KaraokeTool.py"
    text = open(main, encoding="utf-8").read()
    assert text.index("song_db.backup(") < text.index(
        'logger.info(t("log_app_closed"))')
    assert "keep_backing_up(context)" in inspect.getsource(gui)


def _collection(tmp_path):
    from modules import cdg_text

    collection = tmp_path / "cd_collectie"
    collection.mkdir()
    discs = tmp_path / "v" / "karaokecd"
    kept = cdg_text.folder_of(discs)
    kept.mkdir(parents=True)
    (discs / "Same - Name.cdg").write_bytes(b"ours")
    (collection / "Same - Name.cdg").write_bytes(b"other version")
    (collection / "Copy - Of Ours.cdg").write_bytes(b"ours")
    for k in range(3):
        (collection / f"New - {k}.cdg").write_bytes(bytes([k]) * 9)
    disc = collection / "Read - It.cdg"
    disc.write_bytes(b"read it")
    (kept / "Read - It.json").write_text(json.dumps({
        "disc": cdg_text.stamp(disc), **cdg_text.stamp(disc),
        "reader_version": "4", "song": {"lines": [{"text": "x"}]},
        "compare": {"complete": "yes"}}))
    return collection, discs


def test_the_storage_looks_once_at_what_is_new(tmp_path, monkeypatch) -> None:
    from modules import cd_collection as cc
    from modules import cdg

    monkeypatch.setattr(cdg, "READER_VERSION", "4")
    collection, discs = _collection(tmp_path)
    names = sorted(cc.listing(str(collection))["listing"])
    found = cc.check(str(collection), str(discs), [str(discs)], names)
    rows = found["rows"]
    assert rows["Same - Name.cdg"]["reason"] == cc.WAITING
    assert rows["Copy - Of Ours.cdg"]["double_of"] == "Same - Name.cdg"
    assert rows["New - 0.cdg"]["reason"] == "none"
    assert rows["Read - It.cdg"]["reason"] == "" and \
        rows["Read - It.cdg"]["complete"] == "yes"
    assert (collection / cc.DOUBLES / "Copy - Of Ours.cdg").exists()


def _context(tmp_path, monkeypatch, collection, discs):
    from modules import cd_collection as cc
    from modules import storage_host, video_trial, work_queue

    monkeypatch.setattr(cc, "folder_of", lambda context: collection)
    monkeypatch.setattr(video_trial, "videos_folder",
                        lambda context: discs.parent)
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: None)
    queue = types.SimpleNamespace(root=tmp_path / "q")
    queue.root.mkdir(exist_ok=True)
    queue.ensure = lambda: queue
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    config = tmp_path / "config"
    config.mkdir(exist_ok=True)
    return types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=config))


def test_the_register_is_filled_once_and_then_only_what_is_new(
        tmp_path, monkeypatch) -> None:
    from modules import cd_collection as cc
    from modules import cdg, song_db

    monkeypatch.setattr(cdg, "READER_VERSION", "4")
    collection, discs = _collection(tmp_path)
    context = _context(tmp_path, monkeypatch, collection, discs)
    looked = []
    real = cc.check
    monkeypatch.setattr(cc, "check", lambda **k: looked.append(
        sorted(k["names"])) or real(**k))
    path, moved = cc.register(context, lambda: False)
    assert [row["file"] for row in moved] == ["Copy - Of Ours.cdg"]
    assert len(looked[0]) == 6
    # nothing new: not even listed again
    cc.register(context, lambda: False)
    assert len(looked) == 1
    # one new disc: only it is looked at
    time.sleep(0.05)
    (collection / "Brand - New.cdg").write_bytes(b"new!")
    db = song_db.connect(path)
    song_db.set_meta(db, "collection_mtime", "0")
    db.close()
    cc.register(context, lambda: False)
    assert looked[1] == ["Brand - New.cdg"]
    db = song_db.connect(path)
    reasons = song_db.reasons(db, song_db.COLLECTION)
    db.close()
    assert reasons == {"none": 4, "": 1, cc.WAITING: 1}


def test_c11_reads_what_the_register_says_and_ticks_it_off(
        tmp_path, monkeypatch) -> None:
    from modules import cd_collection as cc
    from modules import cdg, cdg_survey, song_db

    monkeypatch.setattr(cdg, "READER_VERSION", "4")
    collection, discs = _collection(tmp_path)
    context = _context(tmp_path, monkeypatch, collection, discs)
    monkeypatch.setattr(cc, "settings", lambda config_dir: {"portion": 1})
    monkeypatch.setattr(cc, "sort_languages", lambda *a: {})
    starts, passes = [], []

    class Beside:
        def __init__(self, context, cancelled):
            pass

        def start(self):
            starts.append(1)
            return True

        def join(self):
            pass

    monkeypatch.setattr(cc, "Interim", Beside)
    monkeypatch.setattr(cc, "last_pass", lambda *a, **k: passes.append(k)
                        or "end")
    seen = []

    def survey(context, report, cancelled, chosen, code, fonts, more,
               last_pass, on_kept, on_failed):
        batch = list(chosen)
        while batch:
            for disc in batch:
                seen.append(disc.name)
                (on_failed if disc.name == "New - 2.cdg" else on_kept)(disc)
            batch = more()
        return ""

    monkeypatch.setattr(cdg_survey, "run", survey)
    cc.run(context, lambda *a: None, lambda: False)
    assert seen == ["New - 0.cdg", "New - 1.cdg", "New - 2.cdg"]
    assert passes == [{"learn_first": True, "code": "C.11"}]
    db = song_db.connect(song_db.path_of(context.paths.config_dir))
    assert song_db.reasons(db, song_db.COLLECTION) == {
        "": 3, cc.FAILED: 1, cc.WAITING: 1}
    db.close()


def test_the_interim_pass_takes_the_register(tmp_path, monkeypatch) -> None:
    from modules import cd_collection as cc
    from modules import cdg_survey, counterparts, song_db, work_queue

    collection, discs = _collection(tmp_path)
    context = _context(tmp_path, monkeypatch, collection, discs)
    monkeypatch.setattr(counterparts, "first_discs", lambda context: set())
    path = song_db.path_of(context.paths.config_dir)
    db = song_db.connect(path)
    song_db.put(db, song_db.COLLECTION, {
        "A.cdg": {"reason": "", "complete": "yes"},
        "B.cdg": {"reason": ""},
        "C.cdg": {"reason": "", "interim_at": 1.0},
        "D.cdg": {"reason": "none"}})
    db.close()
    seen = {}

    def final_pass(discs_folder, discs, table, lyrics, failed, report,
                   cancelled, **k):
        seen.update(discs=[disc.name for disc in discs],
                    prepared=k["prepared"])
        return [{"file": disc.name, "complete": "yes"} for disc in discs]

    monkeypatch.setattr(cdg_survey, "final_pass", final_pass)
    monkeypatch.setattr(work_queue, "SEQ_AS", None)
    cc.interim(context, lambda *a: None, lambda: False)
    assert seen["discs"] == ["A.cdg", "B.cdg"]
    assert seen["prepared"]["ready"] == ["B.cdg"]
    db = song_db.connect(path)
    assert song_db.names(db, song_db.COLLECTION,
                         "interim_at IS NULL AND reason=''") == []
    assert song_db.names(db, song_db.COLLECTION, "complete='yes'") == [
        "A.cdg", "B.cdg"]
    db.close()
    monkeypatch.setattr(work_queue, "SEQ_AS", None)


def test_an_update_waits_for_work_that_says_so(tmp_path) -> None:
    from modules import self_update, update_hold

    commands = tmp_path / "commands"
    commands.mkdir()
    with update_hold.hold(commands, "C.11", "register"):
        assert update_hold.holding(commands) == ["C.11: register"]
    assert update_hold.holding(commands) == []
    old = update_hold.folder_of(commands) / "x.json"
    old.write_text(json.dumps({"code": "X", "why": "y",
                               "at": time.time() - update_hold.FRESH_S - 9}))
    assert update_hold.holding(commands) == [] and not old.exists()
    waiter = self_update.Waiter(commands, "1.0.0")
    waiter.order = {"version": "9.9.9", "zip": "x"}
    waiter._met = True
    (commands / self_update.COMMAND).write_text("{}")
    with update_hold.hold(commands, "C.11", "register"):
        assert waiter.look(False) == "planned"
        assert waiter.planned_for == ["C.11: register"]
        later = time.time() + update_hold.MAX_S + 1
        assert waiter.look(False, now=later) == "go"
    assert waiter.look(False) == "go"


@pytest.mark.skipif(__import__("os").environ.get("KT_NO_PRIVATE") in
                    ("1", "true", "yes"), reason="private part left out")
def test_the_status_says_what_runs(tmp_path) -> None:
    from modules import test_board
    from parts import remote_start

    test_board.clear()
    test_board.running("C.11", done=3, total=9, phase="lezen")
    remote_start.write_status(tmp_path, tmp_path, True)
    status = json.loads((tmp_path / remote_start.STATUS).read_text())
    test_board.clear()
    assert status["board"][0]["code"] == "C.11"
    assert status["board"][0]["done"] == 3
    assert status["update_waits_for"] == []


def test_a_host_that_is_busy_is_waited_for(monkeypatch, tmp_path) -> None:
    from modules import storage_host as sh
    from modules import test_board, work_queue

    (tmp_path / sh.CONFIG).write_text(json.dumps(
        {"host": "Pav", "share": r"\\h\g", "local": "G:\\"}))
    queue = work_queue.Queue(tmp_path / "q").ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    clock = [0.0]
    stops = []

    def run_jobs(queue, jobs, version, handlers, on_answer, stop, **k):
        # v1.0.204: 30 minutes away, 3 hours busy (were 10 and 60)
        for moment in (100.0, 1900.0, 3700.0, 10900.0):
            clock[0] = moment
            if stop():
                stops.append(moment)
                return {}
        return {}

    monkeypatch.setattr(work_queue, "run_jobs", run_jobs)
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=tmp_path))
    # Pav is there, busy: waited for up to BUSY_WAIT_S
    monkeypatch.setattr(queue, "active_workers", lambda: [
        {"worker": "Pav-mixed", "host": "Pav", "state": "working"}])
    assert sh.ask(context, "c11_check", {}, lambda: False, "C.11",
                  now=lambda: clock[0]) is None
    assert stops == [10900.0]
    # Pav away: done here after WAIT_TAKEN_S
    stops.clear()
    clock[0] = 0.0
    monkeypatch.setattr(queue, "active_workers", lambda: [])
    sh.ask(context, "c11_check", {}, lambda: False, "C.11",
           now=lambda: clock[0])
    assert stops == [1900.0]
    test_board.clear()
