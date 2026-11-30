"""v1.0.85: switching web sites in the program and in the helper, every
address of the main program kept, and the web installer keeping the old
settings as a backup."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from modules import helper_settings

ROOT = Path(__file__).resolve().parents[1]


def test_the_helper_keeps_every_address(tmp_path) -> None:
    helper_settings.write_share(tmp_path, "\\\\10.0.0.18\\Tools\\KaraokeTool")
    helper_settings.write_share(tmp_path, "\\\\192.168.1.5\\Tools\\KaraokeTool")
    assert helper_settings.read_share(tmp_path) == \
        "\\\\192.168.1.5\\Tools\\KaraokeTool"
    assert helper_settings.known_shares(tmp_path) == [
        "\\\\192.168.1.5\\Tools\\KaraokeTool",
        "\\\\10.0.0.18\\Tools\\KaraokeTool"]
    helper_settings.write_share(tmp_path, "\\\\10.0.0.18\\Tools\\KaraokeTool")
    assert helper_settings.known_shares(tmp_path)[0] == \
        "\\\\10.0.0.18\\Tools\\KaraokeTool"
    assert len(helper_settings.known_shares(tmp_path)) == 2


def test_the_helper_keeps_every_site(tmp_path) -> None:
    (tmp_path / "relay.json").write_text(json.dumps(
        {"url": "https://groenzwartereiger.nl/karaoketool/", "key": "old",
         "always": True}))
    # what the web installer leaves when it installs over a helper
    (tmp_path / "relay.json.backup_20261020_100000").write_text(json.dumps(
        {"url": "https://other.example/kt/", "key": "older"}))
    data = helper_settings.write_web(tmp_path,
                                     "https://tolot.net/karaoketool/", "new")
    assert data["url"] == "https://tolot.net/karaoketool/"
    assert data["always"] is True
    sites = helper_settings.sites(tmp_path)
    assert sites["tolot.net/karaoketool"] == {
        "url": "https://tolot.net/karaoketool/", "key": "new"}
    assert sites["groenzwartereiger.nl/karaoketool"]["key"] == "old"
    assert sites["other.example/kt"]["key"] == "older"
    assert list(sites)[0] == "tolot.net/karaoketool"
    # and back
    helper_settings.write_web(tmp_path, sites[
        "groenzwartereiger.nl/karaoketool"]["url"], "old")
    assert helper_settings.read_web(tmp_path)["key"] == "old"
    assert "tolot.net/karaoketool" in helper_settings.sites(tmp_path)


def test_the_web_installer_keeps_a_backup() -> None:
    php = (ROOT / "private" / "relay" / "web_relay" / "index.php")
    if not php.is_file():
        pytest.skip("private parts not here")
    text = php.read_text(encoding="utf-8")
    backup = text.index("relay.json.backup_")
    write = text.index('> "%HOME_DIR%\\\\relay.json" echo')
    assert backup < write


def test_the_helper_reads_the_address_at_every_look() -> None:
    source = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    assert "stored = _stored_share() or stored" in source


def test_the_program_switches_sites(tmp_path) -> None:
    relay = pytest.importorskip("private.relay")
    raw = {"url": "https://groenzwartereiger.nl/karaoketool/",
           "key": "k1", "helper_key": "h1", "enabled": True,
           "server": {"data": "/mnt/old"}}
    assert list(relay.known_sites(raw)) == [
        "groenzwartereiger.nl/karaoketool"]
    new = relay.use_site(raw, "tolot.net/karaoketool", {
        "url": "https://tolot.net/karaoketool/", "key": "k2",
        "server": {"ibay": "Primary", "web": "karaoketool"}})
    assert new["url"] == "https://tolot.net/karaoketool/"
    assert new["key"] == "k2" and "helper_key" not in new
    assert new["enabled"] is True
    assert new["site"] == "tolot.net/karaoketool"
    assert new["sites"]["groenzwartereiger.nl/karaoketool"]["helper_key"] \
        == "h1"
    back = relay.use_site(new, "groenzwartereiger.nl/karaoketool")
    assert back["key"] == "k1" and back["helper_key"] == "h1"
    assert back["server"] == {"data": "/mnt/old"}
    assert back["sites"]["tolot.net/karaoketool"]["key"] == "k2"
    (tmp_path / "config").mkdir()
    relay.write_settings(tmp_path, new)
    switched = relay.switch_site(tmp_path, None,
                                 "groenzwartereiger.nl/karaoketool")
    assert relay.read_raw(tmp_path / "config" / relay.CONFIG)["key"] == "k1"
    assert switched["site"] == "groenzwartereiger.nl/karaoketool"


# -- stopping in between: an update need not wait for a whole round -------

def test_a_helper_finishes_its_round_before_it_updates(tmp_path,
                                                      monkeypatch) -> None:
    """v1.0.86 (the owner: "Helper updates niet direct, wel gewoon na
    huidige taak laten zodat geen tijd verloren gaat"): the round is
    finished first, then the helper updates."""
    from modules import work_queue

    monkeypatch.setattr(work_queue, "STATUS_S", 0.05)
    monkeypatch.setattr(work_queue, "UPDATE_LOOK_S", 0.0)
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.jobs / "r.json").write_text(json.dumps(
        {"id": "r", "kind": "x", "version": "1.0.86"}))
    asked = {"n": 0}

    def update_check() -> bool:
        asked["n"] += 1
        return asked["n"] > 1

    def a_round(job, queue_, stop):
        import time

        time.sleep(0.3)
        return {"done": True}

    outcome = work_queue.work(
        queue, "A-cpu", "cpu", "1.0.86", {"x": a_round},
        stop=lambda: False, idle_s=1, sleep=lambda s: None,
        update_check=update_check)
    assert outcome == "update"
    assert (queue.done / "r.json").exists()
    assert not (queue.jobs / "r.json").exists()


def test_the_program_finishes_its_own_round_before_an_update() -> None:
    import inspect

    from modules import work_queue

    source = inspect.getsource(work_queue._run_jobs)
    assert "INSTALL_WAITING:" not in source.split("def local_accept")[0]
    assert "given_up" not in source
    assert "if MEMORY_HIGH or INSTALL_WAITING:" in source


def test_the_last_pass_goes_on_where_it_was(tmp_path) -> None:
    from modules import cdg_survey

    discs = tmp_path / "karaokevideo" / "karaokecd"
    discs.mkdir(parents=True)
    progress = cdg_survey.FinalProgress(discs, "C.3")
    assert progress.rows() == {}
    progress.add("A - B.cdg", {"status": "ok", "exact_share": 100.0})
    progress.save()
    again = cdg_survey.FinalProgress(discs, "C.3")
    assert again.rows() == {"A - B.cdg": {"status": "ok",
                                          "exact_share": 100.0}}
    assert cdg_survey.FinalProgress(discs, "C.6").rows() == {}
    again.done()
    assert cdg_survey.FinalProgress(discs, "C.3").rows() == {}
    # an old unfinished pass is not carried on
    progress = cdg_survey.FinalProgress(discs, "C.3")
    progress.add("A - B.cdg", {})
    progress.save()
    data = json.loads(progress.path.read_text())
    data["began"] -= cdg_survey.FinalProgress.KEEP_DAYS * 86400 + 1
    progress.path.write_text(json.dumps(data))
    assert cdg_survey.FinalProgress(discs, "C.3").rows() == {}
