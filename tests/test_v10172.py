"""v1.0.172: big tests in portions of 500 (the owner: "T1.1, T1.2"), and
new code for the tests without starting the program anew."""
import json
import sys
import zipfile

import pytest


def test_a_big_test_goes_in_portions_and_puts_itself_in_line(
        tmp_path) -> None:
    from modules import portions

    items = list(range(1200))
    part, name, left = portions.take(tmp_path, "C.11", items)
    assert len(part) == 500 and name == "C.11.1" and left == 700
    part, name, left = portions.take(tmp_path, "C.11", items[500:])
    assert part[0] == 500 and name == "C.11.2" and left == 200
    part, name, left = portions.take(tmp_path, "C.11", items[1000:])
    assert len(part) == 200 and name == "C.11.3" and left == 0
    # the next time begins at 1 again
    assert portions.take(tmp_path, "C.11", items[:10])[1] == "C.11.1"
    (tmp_path / "commands").mkdir()
    (tmp_path / "commands" / "start.json").write_text(
        json.dumps({"tests": ["K.10"], "scope": "all"}))
    assert portions.again(tmp_path, "C.11")
    assert portions.again(tmp_path, "C.11")
    assert json.loads((tmp_path / "commands" / "start.json").read_text())[
        "tests"] == ["K.10", "C.11"]


def test_c3_reads_in_portions_and_finishes_after_the_last() -> None:
    import inspect

    from modules import cdg_survey

    source = inspect.getsource(cdg_survey.run)
    assert "portions.take(queue.root, code," in source
    assert source.index("portions.again(queue.root, code)") < \
        source.index("final_pass(discs_folder, discs")


@pytest.mark.skipif(sys.platform.startswith("win"),
                    reason="the junctions are tried on the owner's pc")
def test_new_code_is_made_ready_next_to_the_program(tmp_path,
                                                    monkeypatch) -> None:
    from modules import hot_code

    root = tmp_path / "KaraokeTool"
    (root / "config").mkdir(parents=True)
    (root / "config" / "x.json").write_text("{}")
    (root / "helper" / "kt_work").mkdir(parents=True)
    archive = tmp_path / "KaraokeTool_v9.9.9.zip"
    with zipfile.ZipFile(archive, "w") as made:
        made.writestr("KaraokeTool/modules/new.py", "VALUE = 1\n")
        made.writestr("KaraokeTool/config/bad.json", "{}")
        made.writestr("KaraokeTool/helper/install_helper.bat", "x")
    monkeypatch.setattr(hot_code, "list_actions", lambda place: [
        {"code": "K.99", "name": "K.99 Nieuw", "hint": "h"}])
    place = hot_code.prepare([archive], "9.9.9", root)
    assert (place / "modules" / "new.py").read_text() == "VALUE = 1\n"
    assert (place / "config").is_symlink()                  # the program's
    assert (place / "config" / "x.json").exists()
    assert not (root / "config" / "bad.json").exists()
    assert (place / "helper" / "kt_work").is_dir()          # linked
    assert hot_code.child_root(root) == place
    assert hot_code.extra_actions({"K.1"}, root) == [
        {"code": "K.99", "name": "K.99 Nieuw", "hint": "h"}]
    assert hot_code.extra_actions({"K.99"}, root) == []


def test_the_window_knows_a_test_only_the_new_code_has(monkeypatch) -> None:
    from modules import hot_code, test_child, test_panel

    monkeypatch.setattr(hot_code, "extra_actions", lambda known, root=None:
                        [{"code": "K.99", "name": "K.99 Nieuw", "hint": ""}]
                        if "K.99" not in known else [])
    actions = {a.code: a for a in test_panel.runnable_actions()}
    assert actions["K.99"].hot and actions["K.99"].name_key == "K.99 Nieuw"
    with pytest.raises(RuntimeError):
        actions["K.99"].function(None, None, None)
    monkeypatch.setattr(test_child, "ENABLED", True)
    assert test_child.wanted("K.99")


def test_a_child_lists_the_tests_of_its_code() -> None:
    import os as _os

    import pytest as _pytest

    if _os.environ.get("KT_NO_PRIVATE"):
        _pytest.skip("v1.0.271: the KaraFun tests are private")
    from modules import test_child

    codes = {item["code"] for item in test_child.list_actions()}
    assert {"C.3", "K.10", "C.11"} <= codes


def test_k12_tries_once_more_another_way_and_says_why(tmp_path,
                                                      monkeypatch) -> None:
    import os
    import subprocess

    if os.environ.get("KT_NO_PRIVATE"):
        pytest.skip("no private parts")
    import importlib

    nl = importlib.import_module("private.karafun_download.nl_karaoke")
    asked = []

    class Done:
        stdout, stderr = "", ""

    def run(order, **kwargs):
        asked.append(order)
        (tmp_path / "done").mkdir(exist_ok=True)
        (tmp_path / "done" / "abc.mp4").write_bytes(b"v")
        return Done()

    monkeypatch.setattr(subprocess, "run", run)
    made, _said = nl.again("yt-dlp", "abc", tmp_path / "temp",
                           tmp_path / "done", tmp_path / "a.txt", [])
    assert made.name == "abc.mp4"
    order = asked[0]
    assert order[-1].endswith("v=abc") and "tv,mweb" in " ".join(order)
    assert order.count("-f") == 1
    assert nl.reason("ERROR: Requested format is not available") == "format"
    assert nl.reason("Playback on other websites has been disabled") == \
        "embedding"
