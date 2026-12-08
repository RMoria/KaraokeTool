"""v1.0.209: downloads past a day limit through another internet
address (M.4); the models looked at for newer versions."""
from __future__ import annotations

import json
import types

from modules import download_route as dr
from modules import model_updates as mu


def test_a_limit_holds_its_address_for_the_day(tmp_path) -> None:
    dr.hit(tmp_path, dr.YOUTUBE, "1.2.3.4", now=1000.0)
    assert dr.blocked(tmp_path, dr.YOUTUBE, now=1000.0 + 3600) == \
        {"1.2.3.4"}
    assert dr.blocked(tmp_path, dr.YOUTUBE, now=1000.0 + dr.LIMIT_S + 1) \
        == set()
    dr.hit(tmp_path, dr.YOUTUBE, "")                # unknown: nothing
    assert dr.blocked(tmp_path, "other") == set()


def test_one_computer_per_address_and_never_a_blocked_one() -> None:
    ips = {"Ninkear-Freek": "5.5.5.5", "Ninkear-Nel": "5.5.5.5",
           "Pav": "1.2.3.4", "Probook": "1.2.3.4", "Webby": "7.7.7.7",
           "Nobody": ""}
    hosts = sorted(ips)
    assert dr.choose(hosts, ips, {"1.2.3.4"}) == ["Ninkear-Freek", "Webby"]
    assert dr.choose(hosts, ips, set()) == ["Ninkear-Freek", "Pav", "Webby"]


def test_the_addresses_are_kept_and_grow_old(tmp_path) -> None:
    dr.learn(tmp_path, "Pav", "1.2.3.4", now=100.0)
    assert dr.known_ips(tmp_path, now=200.0) == {"Pav": "1.2.3.4"}
    assert dr.known_ips(tmp_path, now=100.0 + dr.IP_FRESH_S + 1) == {}


def test_the_address_of_this_computer() -> None:
    assert dr.external_ip(lambda url: "84.12.3.4\n") == "84.12.3.4"
    assert dr.external_ip(lambda url: "<html>") == ""

    def fails(url):
        raise OSError("no network")

    assert dr.external_ip(fails) == ""


def test_a_helper_with_a_blocked_address_does_not_download(tmp_path,
                                                          monkeypatch):
    monkeypatch.setattr(dr, "external_ip", lambda: "1.2.3.4")
    assert dr.dl_youtube("abc", "b", str(tmp_path), ["1.2.3.4"]) == {
        "ip": "1.2.3.4", "blocked": True}
    monkeypatch.setattr(dr, "_ytdlp", lambda: "yt-dlp")

    def run(cmd):
        (tmp_path / "abc.mp4").write_bytes(b"v")
        return types.SimpleNamespace(stdout="ok", stderr="")

    found = dr.dl_youtube("abc", "b", str(tmp_path), [], run=run,
                          sleep=lambda s: None)
    assert found["file"] == "abc.mp4" and not found["refused"]

    def refused(cmd):
        return types.SimpleNamespace(stdout="", stderr=(
            "HTTPSConnectionPool(host='rr1.googlevideo.com'"))

    found = dr.dl_youtube("xyz", "b", str(tmp_path), [], run=refused,
                          sleep=lambda s: None)
    assert found["refused"] and found["file"] == ""


def test_the_tasks_run_on_any_helper_with_their_files(tmp_path,
                                                     monkeypatch) -> None:
    from modules import storage_host, work_queue

    assert {"net_ip", "dl_youtube"} <= set(storage_host.TASKS)
    queue = work_queue.Queue(tmp_path / "q").ensure()
    seen = {}

    def dl(video_id, format, bad, out):
        seen["out"] = out
        return {"file": "x.mp4"}

    monkeypatch.setattr(dr, "dl_youtube", dl)
    answer = storage_host.run_round({"id": "j1", "payload": {
        "task": "dl_youtube", "share": "", "local": "",
        "args": {"video_id": "x", "format": "b", "bad": []}}}, queue,
        lambda: False)
    assert answer["result"] == {"file": "x.mp4"}
    assert seen["out"] == str(queue.out_dir("j1"))


def test_the_karafun_download_goes_on_elsewhere() -> None:
    from pathlib import Path

    source = (Path(dr.__file__).resolve().parents[1] / "private" /
              "karafun_download" / "__init__.py")
    if not source.exists():
        return
    text = source.read_text(encoding="utf-8")
    assert "download_route.hit(config_dir, download_route.YOUTUBE" in text
    assert "download_route.elsewhere(context, rest, FORMAT, stop, place)" \
        in text


def test_a_newer_model_is_said_not_fetched(tmp_path) -> None:
    cache = tmp_path / "hub"
    for name, revision in (("models--Systran--faster-whisper-large-v3",
                            "aaa111"), ("models--org--same", "bbb222")):
        (cache / name / "refs").mkdir(parents=True)
        (cache / name / "refs" / "main").write_text(revision)
    assert mu.local_models(cache) == {
        "Systran/faster-whisper-large-v3": "aaa111", "org/same": "bbb222"}

    def get(url):
        return json.dumps({"sha": "bbb222" if "org/same" in url
                           else "ccc333"})

    config = tmp_path / "config"
    config.mkdir()
    newer = mu.look(config, cache, get, now=200000.0)
    assert newer == [{"model": "Systran/faster-whisper-large-v3",
                      "here": "aaa111", "there": "ccc333"}]
    assert mu.look(config, cache, get, now=201000.0) is None  # once a day
    assert (cache / "models--Systran--faster-whisper-large-v3" / "refs" /
            "main").read_text() == "aaa111"                  # untouched


def test_an_extra_lane_starts_without_a_check_of_the_versions() -> None:
    from pathlib import Path

    source = (Path(dr.__file__).resolve().parents[1] / "tools" /
              "helper.py").read_text(encoding="utf-8")
    block = source[source.index("def run_lane"):]
    block = block[:block.index("os.environ[\"KT_WHISPER_LANES\"]")]
    assert "if not extra_lanes.is_extra(lane):" in block
    assert block.index("if not extra_lanes.is_extra(lane):") < \
        block.index("tool_updates.log_versions(")
