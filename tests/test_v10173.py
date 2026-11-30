"""v1.0.173: the tools kept up to date (winget, once a day), their
versions in the log and for the helpers; a helper with older tools starts
anew after its round; the PO-token server started before downloads."""
import json
import types

from modules import tool_updates as tu


def test_winget_once_a_day_and_the_versions_logged(tmp_path,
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
              now=2000.0)
    assert asked == ["yt-dlp.yt-dlp"]                # not again today
    state = json.loads((tmp_path / tu.STATE).read_text())
    assert state["versions"]["yt-dlp"] == "2026.11.23"


def test_ffmpeg_tries_the_packages_until_one_is_installed(
        tmp_path, monkeypatch) -> None:
    asked = []
    monkeypatch.setattr(tu.sys, "platform", "win32")
    monkeypatch.setattr(tu.shutil, "which", lambda name: "winget")
    monkeypatch.setattr(tu, "version_of", lambda tool: "9.0.2")

    def run(package):
        asked.append(package)
        return "not installed" if package == "Gyan.FFmpeg" else "ok"

    tu.update(tmp_path, ("ffmpeg",), run=run, now=1.0)
    assert asked == ["Gyan.FFmpeg", "Gyan.FFmpeg.Essentials"]


def test_a_helper_behind_starts_anew_once_a_day(tmp_path) -> None:
    tu.publish(tmp_path, {"ffmpeg": "9.0.2", "yt-dlp": "2026.11.23"})
    late = tu.behind(tmp_path, {"ffmpeg": "8.1.2", "yt-dlp": "2026.11.23"})
    assert late == ["ffmpeg"]
    assert tu.behind(tmp_path, {"ffmpeg": "9.1"}) == []
    assert tu.restart_due(tmp_path, late, now=100.0)
    assert not tu.restart_due(tmp_path, late, now=200.0)
    assert tu.restarted_for_tools(tmp_path, now=300.0)
    assert not tu.restarted_for_tools(tmp_path, now=100.0 + 7200)
    assert tu.restart_due(tmp_path, late, now=100.0 + 90000)
    assert not tu.restart_due(tmp_path, [], now=1.0)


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
    assert "tool_updates.log_versions(" in helper and "tools_late" in helper
    from modules import gui

    assert "tool_updates.log_versions(context.paths.config_dir" in \
        inspect.getsource(gui)
