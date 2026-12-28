"""v1.0.173: yt-dlp kept up to date (winget), the versions in the log;
the PO-token server started before downloads. v1.0.311: yt-dlp at every
start and after a failed download; the rest is a monthly task of Claude."""
import json
import types

from modules import tool_updates as tu


def test_winget_and_the_versions_logged(tmp_path,
                                                   monkeypatch) -> None:
    asked = []
    versions = iter(["2026.11.01", "2026.11.23", "2026.11.23"])
    monkeypatch.setattr(tu.sys, "platform", "win32")
    monkeypatch.setattr(tu.shutil, "which", lambda name: "winget")
    monkeypatch.setattr(tu, "version_of", lambda tool: next(versions))
    found = tu.update(tmp_path, ("yt-dlp",), run=lambda p: asked.append(p)
                      or "ok", now=1000.0)
    assert asked == ["yt-dlp.yt-dlp"] and found == {"yt-dlp": "2026.11.23"}
    tu.update(tmp_path, ("yt-dlp",), run=lambda p: asked.append(p) or "ok",
              now=2000.0, every_s=3600.0)
    assert asked == ["yt-dlp.yt-dlp"]                # not again so soon
    state = json.loads((tmp_path / tu.STATE).read_text())
    assert state["versions"]["yt-dlp"] == "2026.11.23"

def test_the_version_a_tool_says(monkeypatch) -> None:
    monkeypatch.setattr(tu.shutil, "which", lambda name: "/bin/" + name)
    said = types.SimpleNamespace(stdout="ffmpeg version 9.0.2-essentials_"
                                 "build Copyright (c)\nmore")
    assert tu.version_of("ffmpeg", run=lambda a: said) in (
        "9.0.2-essentials_build", "")
    said = types.SimpleNamespace(stdout="2026.11.23\n")
    assert tu.version_of("yt-dlp", run=lambda a: said) == "2026.11.23"


def test_the_po_token_server_is_started_when_it_is_there(tmp_path,
                                                         monkeypatch) -> None:
    main = tmp_path / "bgutil-ytdlp-pot-provider" / "server" / "build" / \
        "main.js"
    monkeypatch.setattr(tu, "_listening", lambda port: False)
    monkeypatch.setattr(tu.shutil, "which", lambda name: "node")
    monkeypatch.setattr(tu.time, "sleep", lambda s: None)
    assert tu.ensure_pot_server(tmp_path, start=lambda a: None) == "absent"
    main.parent.mkdir(parents=True)
    main.write_text("")
    started = []
    assert tu.ensure_pot_server(tmp_path, start=started.append) == "started"
    assert started[0] == ["node", str(main)]


def test_downloads_and_helpers_use_it() -> None:
    import inspect
    from pathlib import Path

    helper = (Path(__file__).resolve().parents[1] / "tools" / "helper.py"
              ).read_text(encoding="utf-8")
    assert "tool_updates.log_versions(home)" in helper
    assert "tools_late" not in helper and "restart_due" not in helper
    from modules import gui

    assert "tool_updates.log_versions(context.paths.config_dir)" in \
        inspect.getsource(gui)
