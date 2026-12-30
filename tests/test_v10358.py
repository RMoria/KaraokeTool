"""v1.0.358: every kind of download goes on through the web helpers; how
far each location is in its day; a task for one web helper goes first."""
from __future__ import annotations

import csv
import json
import threading
import time
from types import SimpleNamespace

import pytest

from modules import download_route as dr


def test_version() -> None:
    from modules import __version__

    assert __version__


def _context(tmp_path, monkeypatch, hosts, ips):
    from modules import work_queue

    config = tmp_path / "config"
    config.mkdir()
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda _c: queue)
    monkeypatch.setattr(dr, "own_ip", lambda **_k: "1.1.1.1")
    monkeypatch.setattr(dr, "POLL_S", 1.0)
    monkeypatch.setattr(dr, "helpers", lambda _c: sorted(hosts))
    for host, ip in ips.items():
        dr.learn(config, host, ip)
    return SimpleNamespace(paths=SimpleNamespace(config_dir=config)), queue


def _helper(queue, host, answer, stop):
    """A helper: takes the tasks for it, answers as ``answer(args, out)``."""
    from modules import __version__

    def work():
        while not stop.is_set():
            for path in sorted(queue.jobs.glob("*.json")):
                try:
                    if json.loads(path.read_text(encoding="utf-8")).get(
                            "for") != host:
                        continue
                except (OSError, ValueError):
                    continue
                job, _newer = queue.claim(f"{host}-cpu", __version__,
                                          lambda job: job["for"] == host)
                if job is None:
                    break
                out = queue.out_dir(job["id"])
                out.mkdir(parents=True, exist_ok=True)
                queue.finish(job, {"result": answer(job["payload"]["args"],
                                                    out)}, f"{host}-cpu",
                             "cpu")
                break
            time.sleep(0.05)
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    return thread


def test_downloads_through_one_helper_per_address(tmp_path, monkeypatch
                                                  ) -> None:
    ips = {"Freek": "5.5.5.5", "Nel": "5.5.5.5", "AtHome": "1.1.1.1"}
    context, queue = _context(tmp_path, monkeypatch, set(ips), ips)
    config = context.paths.config_dir
    asked, placed, failed = [], [], []

    def answer(args, out):
        asked.append((args["video_id"], args["order"]))
        if args["video_id"] == "v3":
            return {"ip": "5.5.5.5", "file": "", "said": "gone"}
        (out / f"{args['video_id']}.mp3").write_bytes(b"x")
        return {"ip": "5.5.5.5", "file": f"{args['video_id']}.mp3"}
    stop = threading.Event()
    _helper(queue, "Freek", answer, stop)
    try:
        counts = dr.elsewhere(
            context, ({"id": f"v{n}", "name": f"Song {n}"}
                      for n in range(6)), "F", lambda: False,
            lambda item, path: placed.append((item["id"], path.read_bytes())),
            who="other", order=("-x",),
            failed=lambda item, said: failed.append((item["id"], said)))
    finally:
        stop.set()
    assert sorted(placed) == [(f"v{n}", b"x") for n in (0, 1, 2, 4, 5)]
    assert failed == [("v3", "gone")]
    assert {tuple(order) for _v, order in asked} == {("-x",)}
    assert (counts["fetched"], counts["failed"], counts["left"],
            counts["helpers"]) == (5, 1, 0, 1)
    # counted at that location, for the one that asked
    places = {row["location"]: row for row in dr.places(config)}
    assert places["Freek + Nel"]["used"] == 6
    assert places["Freek + Nel"]["other"] == 6
    assert places["AtHome"]["used"] == 0
    with (config / dr.SHEET).open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    assert [(row["location"], row["used"], row["of"]) for row in rows] == [
        ("Freek + Nel", "6", "450")]
    assert not list(queue.jobs.glob("*.json"))


def test_no_more_than_the_day_of_that_address(tmp_path, monkeypatch) -> None:
    context, queue = _context(tmp_path, monkeypatch, {"Freek"},
                              {"Freek": "5.5.5.5"})
    dr.youtube_used(context.paths.config_dir, "5.5.5.5", 447)
    monkeypatch.setattr(dr, "SHARES_TILL_HOUR", 0)
    stop = threading.Event()

    def answer(args, out):
        (out / "a.mp4").write_bytes(b"x")
        return {"ip": "5.5.5.5", "file": "a.mp4"}
    _helper(queue, "Freek", answer, stop)
    items = [{"id": f"v{n}", "name": f"S{n}"} for n in range(8)]
    try:
        counts = dr.elsewhere(context, items, "F", lambda: False,
                              lambda _i, _p: None, who="usdb")
    finally:
        stop.set()
    assert counts["fetched"] == 3 and counts["left"] == 5
    assert dr.used_today(context.paths.config_dir, "5.5.5.5") == 450


def test_a_helper_without_the_tool_is_left_out(tmp_path, monkeypatch) -> None:
    ips = {"Freek": "5.5.5.5", "Nel": "5.5.5.5"}
    context, queue = _context(tmp_path, monkeypatch, set(ips), ips)
    monkeypatch.setattr(dr.logger, "warning", lambda *_a: None)
    stop = threading.Event()

    def has(args, out):
        (out / "a.mp4").write_bytes(b"x")
        return {"ip": "5.5.5.5", "file": "a.mp4"}
    _helper(queue, "Freek", lambda _a, _o: {"ip": "5.5.5.5",
                                            "said": dr.NO_TOOL}, stop)
    _helper(queue, "Nel", has, stop)
    try:
        counts = dr.elsewhere(context, [{"id": "a", "name": "A"},
                                        {"id": "b", "name": "B"}], "F",
                              lambda: False, lambda _i, _p: None)
    finally:
        stop.set()
    assert counts["fetched"] == 2


def test_a_helper_gets_its_own_tool(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    ran = []

    def run(cmd):
        ran.append(cmd)
        folder = tmp_path / dr.TOOL_FOLDER / "pkg"
        (folder / "yt_dlp").mkdir(parents=True, exist_ok=True)
        (folder / "bin").mkdir(exist_ok=True)
        (folder / "bin" / "deno.exe").write_bytes(b"")
        return SimpleNamespace(returncode=0)
    order = dr._own_tool(run)
    assert "--target" in ran[0] and order[1] == "-c"
    assert order[-1].startswith("deno:")
    assert dr._own_tool(run) == order and len(ran) == 1
    dr._own_tool(run, time.time() + 8 * 86400)
    assert len(ran) == 2
    # nothing came of it: no tool
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "other"))
    assert dr._own_tool(lambda _c: SimpleNamespace(returncode=1)) is None


def test_what_is_left_goes_on_at_the_first_chance() -> None:
    def at(hour):
        return time.mktime((2026, 12, 29, hour, 0, 0, 0, 0, -1))
    assert time.localtime(dr.next_chance(at(3)))[2:4] == (29, 14)
    assert time.localtime(dr.next_chance(at(18)))[2:4] == (30, 2)


def test_a_task_for_a_web_helper_goes_first(tmp_path) -> None:
    from modules import work_queue
    from parts import relay

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for name, extra in (("a", {"seq": 1}), ("b", {"seq": 9, "for": "Web"}),
                        ("c", {"seq": 1, "for": "Pav"})):
        (queue.jobs / f"{name}.json").write_text(json.dumps(
            {"id": name, "kind": "k", "needs": [], "payload": {}, **extra}))
    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher.queue, publisher.state = queue, {}
    publisher.client = SimpleNamespace(workers=lambda: [
        {"worker": "Web-cpu", "state": "working", "can": []}])
    chosen = publisher.choose({"a", "b", "c"}, 5)
    assert [job["id"] for job in chosen] == ["b", "a"]
    assert [job["id"] for job in publisher.choose({"a", "b", "c"}, 0)] == [
        "b"]
    assert publisher.choose({"a", "b", "c"}, -1) == []


def test_k7_through_the_helpers(tmp_path, monkeypatch) -> None:
    k7 = pytest.importorskip("private.karafun_download.wanted_songs")
    from modules import library, lyrics_missing, tool_updates, video_trial
    from parts import youtube
    from private import karafun_download as kd

    (tmp_path / k7.WANTED).write_text(
        "Band - One\nBand - Two\nBand - Tune\n", encoding="utf-8")
    monkeypatch.setattr(lyrics_missing, "has_lyrics",
                        lambda _a, title, _d: title != "Tune")
    monkeypatch.setattr(video_trial, "videos_folder", lambda _c: tmp_path)
    monkeypatch.setattr(tool_updates, "before_download", lambda _c: None)
    monkeypatch.setattr(kd, "find_ytdlp", lambda: "yt-dlp")
    monkeypatch.setattr(kd, "cookie_args", lambda *_a: (["secret"], "none"))
    monkeypatch.setattr(kd, "here", lambda _f: {})
    monkeypatch.setattr(youtube, "load_settings", lambda: dict(
        youtube.DEFAULTS))
    monkeypatch.setattr(library, "move", lambda a, b: a.rename(b))
    monkeypatch.setattr(library, "touch", lambda *_a: None)
    monkeypatch.setattr(k7.logger, "info", lambda *_a: None)
    monkeypatch.setattr(dr, "helpers_ready", lambda _c: True)
    monkeypatch.setattr(k7, "search", lambda _y, words, **_k: {
        "Band One karaoke": [{"id": "k1", "title": "Band - One (Karaoke)",
                              "channel": "Sing", "duration": 200}],
        "Band Two official audio": [
            {"id": "o2", "title": "Band - Two (Official Audio)",
             "channel": "Band"},
            {"id": "o3", "title": "Band - Two", "channel": "Band"}]}.get(words, []))
    given = []

    def elsewhere(_c, items, _f, _s, place, who, failed):
        for item in items:
            given.append(item)
            made = tmp_path / f"{item['id']}.tmp"
            made.write_bytes(item["id"].encode())
            item["kbps"] = {"o2": 48, "o3": 128}.get(item["id"], 0)
            better = place(item, made)
            if better:
                made.write_bytes(better["id"].encode())
                better["kbps"] = 128
                given.append(better)
                assert place(better, made) is None
    monkeypatch.setattr(dr, "elsewhere", elsewhere)
    k7.run(SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path)),
           lambda *_a: None, lambda: False, pause=lambda _s: None)
    rows = k7.ledger(tmp_path)
    assert {name: row["result"] for name, row in rows.items()} == {
        "Band - One": "karaoke", "Band - Two": "mp3"}
    # only a low quality there: another upload, and that one is better
    assert (tmp_path / k7.FOLDER / "Band - Two.mp3").read_bytes() == b"o3"
    assert rows["Band - Two"]["kbps"] == "128"
    assert rows["Band - Two"]["id"] == "o3"
    assert (tmp_path / "Band - One.mp4").is_file()
    assert given[0]["order"] is None and "-x" in given[1]["order"]
    assert "secret" not in str(given)       # no cookies to a helper


def test_the_bitrate_yt_dlp_says() -> None:
    assert dr.kbps_of("x\nKT_KBPS 129.502\n") == 129
    assert dr.kbps_of("KT_KBPS NA") == dr.kbps_of("") == 0
