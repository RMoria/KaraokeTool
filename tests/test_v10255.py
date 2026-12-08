"""v1.0.255: C.16 waits for a helper with a card; the work queue over the
internet, the command files and the YouTube links are public parts; the
colour reader, the colour front and the learned letters are generic."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_255() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__ == "1.0.255"
    assert HELPER_VERSION == "1.0.255"


def test_a_round_waits_for_a_helper_with_a_card(tmp_path, monkeypatch
                                                ) -> None:
    from modules import llm_trial, test_board, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    looks = []

    def choose(q):
        looks.append(1)
        return ""

    monkeypatch.setattr(llm_trial, "choose_host", choose)
    monkeypatch.setattr(llm_trial, "HOST_WAIT_S", 0.05)
    monkeypatch.setattr(llm_trial, "HOST_LOOK_S", 0.01)
    monkeypatch.setattr(test_board, "running", lambda *a, **k: None)
    monkeypatch.setattr(test_board, "done", lambda *a, **k: None)
    context = SimpleNamespace(paths=SimpleNamespace(root=tmp_path))
    answer = llm_trial.send(context, lambda: False, "C.16", {}, "", "")
    assert isinstance(answer, str)
    assert len(looks) >= 2


def test_the_public_parts_load_without_the_private_ones(monkeypatch
                                                        ) -> None:
    from modules import plugins

    monkeypatch.setenv(plugins.OFF_VARIABLE, "1")
    plugins.reset()
    try:
        found = plugins.registry()
        assert {"relay", "remote_start", "youtube"} <= set(found.loaded)
        assert found.relay is not None
        assert not found.private
        assert not plugins.installed()
    finally:
        monkeypatch.delenv(plugins.OFF_VARIABLE)
        plugins.reset()


def _part(base: Path, name: str) -> None:
    (base / name).mkdir(parents=True)
    (base / name / "__init__.py").write_text("")


def test_a_private_copy_of_a_public_part_goes_aside(tmp_path, monkeypatch
                                                   ) -> None:
    from modules import plugins

    monkeypatch.delenv("KT_HELPER_HOME", raising=False)

    public = tmp_path / "program" / "parts"
    private = tmp_path / "program" / "private"
    _part(public, "relay")
    _part(private, "relay")
    _part(private, "lyrics_sites")
    moved = plugins.shadowed(public, private)
    assert [path.name for path in moved] == ["relay"]
    assert not (private / "relay").exists()
    assert (private / "lyrics_sites").is_dir()
    aside = list((tmp_path / "_to_delete").glob("private_now_public_*"))
    assert aside and (aside[0] / "relay" / "__init__.py").is_file()


def test_the_youtube_settings_keep_what_other_parts_put_there(tmp_path
                                                              ) -> None:
    import parts.youtube as youtube

    path = tmp_path / "youtube.json"
    path.write_text(json.dumps({"api_key": "", "own_channels": ["@a"]}),
                    encoding="utf-8")
    settings = youtube.load_settings(path)
    assert settings["own_channels"] == ["@a"]
    youtube.save_settings(settings, path)
    assert json.loads(path.read_text(encoding="utf-8"))["own_channels"] \
        == ["@a"]


def test_the_public_parts_and_generic_readers_name_no_maker() -> None:
    files = [ROOT / "modules" / f"video_{name}.py"
             for name in ("colour", "wipe", "glyphs")]
    files += sorted((ROOT / "parts").rglob("*.py"))
    files += sorted((ROOT / "parts").rglob("*.md"))
    for path in files:
        text = path.read_text(encoding="utf-8").lower()
        assert "karafun" not in text, path
        assert "(private part" not in text, path


def test_the_public_parts_travel_with_the_code_and_the_helpers() -> None:
    from modules import run_code

    files = [p.relative_to(ROOT).as_posix()
             for p in run_code._code_files(ROOT)]
    assert "parts/relay/__init__.py" in files
    helper = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    assert '"parts")' in helper


def test_a_helper_removes_the_old_private_copy(tmp_path, monkeypatch
                                              ) -> None:
    from modules import plugins

    monkeypatch.setenv("KT_HELPER_HOME", str(tmp_path))
    public = tmp_path / "app" / "parts"
    private = tmp_path / "app" / "private"
    _part(public, "youtube")
    _part(private, "youtube")
    assert plugins.shadowed(public, private)
    assert not (private / "youtube").exists()
    assert not (tmp_path / "_to_delete").exists()


def test_a_start_command_waits_for_its_version(tmp_path) -> None:
    from parts import remote_start

    path = tmp_path / "start.json"
    path.write_text(json.dumps({"tests": ["C.17"],
                                "from_version": "1.0.255"}),
                    encoding="utf-8")
    assert not remote_start.version_reached(path, "1.0.254")
    assert remote_start.version_reached(path, "1.0.255")
    path.write_text(json.dumps({"tests": ["C.17"]}), encoding="utf-8")
    assert remote_start.version_reached(path, "1.0.1")


def test_the_export_leaves_registers_and_waiting_tasks_out(tmp_path
                                                           ) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "github_export", ROOT / "tools" / "github_export.py")
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    for name in ("docs/kt_songs.db", "docs/kt_songs.db-wal",
                 "tools/x.out", "modules/a.json.part",
                 "helper/kt_work/jobs/a.json", "data/kt_songs.db",
                 "nakijken/scripts/x.py", "updates/KaraokeTool_v1.zip",
                 "private/lyrics_sites/__init__.py",
                 "helper/unsaved/a.json"):
        assert not export._wanted(tmp_path / name, tmp_path), name
    assert export._wanted(tmp_path / "parts/relay/__init__.py", tmp_path)
    assert export._wanted(tmp_path / "modules/library.py", tmp_path)


def test_a_start_for_a_coming_version_waits_in_its_own_file(tmp_path
                                                           ) -> None:
    from modules import __version__
    from parts import remote_start

    pending = tmp_path / remote_start.NEXT
    pending.write_text(json.dumps({"tests": ["C.17"],
                                   "from_version": "9.9.9"}),
                       encoding="utf-8")
    assert not remote_start.take_next(tmp_path)
    pending.write_text(json.dumps({"tests": ["C.17"],
                                   "from_version": __version__}),
                       encoding="utf-8")
    assert remote_start.take_next(tmp_path)
    assert (tmp_path / remote_start.COMMAND).is_file()
    assert not pending.exists()
