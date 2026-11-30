"""v1.0.185: work for the computer the storage hangs on (the start of
C.11); the lyrics fetched by the helpers."""
import json
import types
from pathlib import Path


def test_paths_as_the_storage_computer_has_them() -> None:
    from modules import storage_host as sh

    share, local = r"\\10.0.0.242\g", "G:\\"
    assert sh.to_local(r"\\10.0.0.242\g\kt_media\cd_collectie", share,
                       local) == r"G:\kt_media\cd_collectie"
    assert sh.to_local(r"\\10.0.0.242\G\kt_media", share, local) == \
        r"G:\kt_media"
    assert sh.to_local("A - B.cdg", share, local) == "A - B.cdg"
    assert sh.to_share(r"G:\kt_media\x.cdg", share, local) == \
        r"\\10.0.0.242\g\kt_media\x.cdg"


def test_the_round_runs_the_task_there(monkeypatch) -> None:
    from modules import storage_host as sh

    seen = {}

    def task(collection, names):
        seen.update(collection=collection, names=names)
        return {"to_read": ["A - B.cdg"], "where": "G:\\kt_media\\x"}

    monkeypatch.setattr(sh, "_tasks", lambda: {"c11_prepare": task})
    answer = sh.run_round({"payload": {
        "task": "c11_prepare", "share": r"\\10.0.0.242\g", "local": "G:\\",
        "args": {"collection": r"\\10.0.0.242\g\kt_media\cd",
                 "names": ["A - B.cdg"]}}}, None, lambda: False)
    assert seen["collection"] == r"G:\kt_media\cd"
    assert answer["result"]["where"] == r"\\10.0.0.242\g\kt_media\x"
    assert answer["result"]["to_read"] == ["A - B.cdg"]


def test_without_a_storage_computer_the_program_does_it(tmp_path) -> None:
    from modules import storage_host as sh

    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=tmp_path))
    assert sh.ask(context, "c11_prepare", {}, lambda: False, "C.11") is None


def test_a_host_that_does_not_take_it_leaves_it_to_the_program(
        tmp_path, monkeypatch) -> None:
    from modules import storage_host as sh
    from modules import work_queue

    (tmp_path / sh.CONFIG).write_text(json.dumps(
        {"host": "Pav", "share": r"\\10.0.0.242\g", "local": "G:\\"}))
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    asked = {}

    def run_jobs(queue, jobs, version, handlers, on_answer, cancelled,
                 **kwargs):
        asked["job"] = jobs[0]
        asked["local"] = kwargs["local_accept"](jobs[0])
        clock[0] += 700.0
        asked["stopped"] = cancelled()
        return {}

    clock = [0.0]
    monkeypatch.setattr(work_queue, "run_jobs", run_jobs)
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=tmp_path))
    assert sh.ask(context, "c11_prepare", {"x": 1}, lambda: False, "C.11",
                  now=lambda: clock[0]) is None
    assert asked["job"]["for"] == "Pav" and asked["local"] is False
    assert asked["stopped"] is True


def test_c11_prepares_on_the_storage_computer(tmp_path) -> None:
    from modules import cd_collection as cc
    from modules import cdg_text

    collection = tmp_path / "cd_collectie"
    collection.mkdir()
    (collection / "A - B.cdg").write_bytes(b"same")
    (collection / "C - D.cdg").write_bytes(b"other!")
    ours = tmp_path / "karaokecd"
    (ours / cdg_text.FOLDER).mkdir(parents=True)
    (ours / "X - Y.cdg").write_bytes(b"same")
    found = cc.prepare(str(collection), str(ours), [str(ours),
                                                  str(tmp_path / "read")])
    assert [row["file"] for row in found["doubles"]] == ["A - B.cdg"]
    assert found["to_read"] == ["C - D.cdg"] and found["waiting"] == 0
    assert (collection / cc.SHA_FILE).exists()
    import inspect

    assert "storage_host.ask(" in inspect.getsource(cc.run)


def test_a_lyrics_round_brings_the_files_back(tmp_path, monkeypatch) -> None:
    from modules import cdg_survey, lyrics_fetch

    def fetch(artist, title, cache=None, sources=None):
        folder = Path(cache) / "abba-sos"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "reference.json").write_text(json.dumps(
            {"artist": artist, "title": title, "lines": ["so when you"]}))
        (folder / "genius.txt").write_text("so when you")
        return types.SimpleNamespace(lines=["so when you"], artist=artist,
                                     title=title)

    monkeypatch.setattr(lyrics_fetch, "fetch_reference", fetch)
    answer = cdg_survey.run_lyrics_round({"payload": {
        "songs": [["ABBA - SOS.cdg", "ABBA", "SOS"]], "sources": []}},
        None, lambda: False)
    assert answer["names"] == {"ABBA - SOS.cdg": ["ABBA", "SOS"]}
    assert cdg_survey.keep_lyrics(answer, tmp_path) == 1
    assert (tmp_path / "abba-sos" / "genius.txt").read_text() == "so when you"
    # never over what was kept, never outside the cache
    assert cdg_survey.keep_lyrics(answer, tmp_path) == 0
    assert cdg_survey.keep_lyrics({"folders": {"..": {"x": "y"}}},
                                  tmp_path) == 0


def test_the_lyrics_go_out_as_rounds_beside_the_reading() -> None:
    import inspect

    from modules import cdg_survey, queue_jobs

    source = inspect.getsource(cdg_survey.run)
    assert "lyrics_out(new)" in source
    assert "lyric_jobs.empty()" in source and "fetch_done.is_set()" in source
    assert "LYRICS_KIND" in source.split("useful=")[1][:200]
    handlers = queue_jobs.handlers()
    assert cdg_survey.LYRICS_KIND in handlers
    from modules import storage_host

    assert storage_host.JOB_KIND in handlers
