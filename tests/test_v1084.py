"""v1.0.84: the private parts as plug-ins (a folder and a zip each), the
manual in one language, C.4 per person (update, rework, the ledger, the
intro), C.7 (the song tags), the helper's settings, the server script,
and C.3's last pass left to the helpers."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules import (cdg_videos, helper_settings, plugins, self_update,
                     song_tags, work_queue)
from modules.translations import TRANSLATIONS

ROOT = Path(__file__).resolve().parents[1]


# -- the private parts as plug-ins ------------------------------------------

def _fresh(monkeypatch, root: Path) -> None:
    import sys

    monkeypatch.setattr(plugins, "FOLDER", root)
    monkeypatch.setattr(plugins, "PUBLIC", root.parent / "no_public_parts")
    monkeypatch.delenv(plugins.OFF_VARIABLE, raising=False)
    for name in [n for n in sys.modules if n == "private" or
                 n.startswith("private.")]:
        monkeypatch.delitem(sys.modules, name)
    plugins.reset()


def _clean() -> None:
    import sys

    plugins.reset()
    for name in [n for n in sys.modules if n == "private" or
                 n.startswith("private.")]:
        sys.modules.pop(name)


def _part(root: Path, name: str, code: str = "", needs=(),
          manual: dict | None = None) -> None:
    (root / name).mkdir(parents=True)
    (root / name / "__init__.py").write_text(
        code or "def register(r):\n    pass\n", encoding="utf-8")
    (root / name / "plugin.json").write_text(json.dumps(
        {"name": name, "title": {"nl": name.upper(), "en": name.title()},
         "needs": list(needs)}), encoding="utf-8")
    for language, text in (manual or {}).items():
        (root / name / f"manual_{language}.md").write_text(
            text, encoding="utf-8")


def test_a_part_without_what_it_needs_is_not_loaded(tmp_path, monkeypatch
                                                    ) -> None:
    root = tmp_path / "private"
    root.mkdir()
    (root / "__init__.py").write_text("")
    _part(root, "one", manual={"nl": "## Over\nTekst", "en": "Text"})
    _part(root, "two", needs=["three"])
    _fresh(monkeypatch, root)
    try:
        found = plugins.registry()
        assert found.loaded == ["one"]
        assert found.missing == {"two": ["three"]}
        assert set(found.parts) == {"one", "two"}
        assert plugins.manual_pieces("nl") == [("ONE", "## Over\nTekst")]
        assert plugins.manual_pieces("en") == [("One", "Text")]
    finally:
        _clean()


def test_the_old_layout_goes_aside(tmp_path) -> None:
    root = tmp_path / "KaraokeTool" / "private"
    root.mkdir(parents=True)
    (root / "__init__.py").write_text("")
    _part(root, "relay")
    (root / "relay" / "web_relay").mkdir()
    (root / "relay.py").write_text("old")
    (root / "youtube.py").write_text("old, no folder yet")
    (root / "web_relay").mkdir()
    moved = plugins.tidy_old_layout(root)
    assert {path.name for path in moved} == {"relay.py", "web_relay"}
    assert not (root / "relay.py").exists()
    assert (root / "youtube.py").exists()
    aside = list((tmp_path / "_to_delete").glob("private_old_layout_*"))
    assert aside and (aside[0] / "relay.py").read_text() == "old"


def test_every_private_part_is_a_folder_with_its_manual() -> None:
    base = ROOT / "private"
    if not base.is_dir():
        pytest.skip("private parts not here")
    assert not [p.name for p in base.glob("*.py") if p.name != "__init__.py"]
    parts = plugins.part_folders(base)
    assert {p.name for p in parts} >= {"lyrics_sites"}
    # v1.0.255: the relay and the YouTube links went public
    assert {p.name for p in plugins.part_folders(ROOT / "parts")} >= \
        {"relay", "youtube", "remote_start"}
    for part in parts:
        info = plugins.part_info(part)
        assert info.get("name") == part.name
        assert set(info.get("title") or {}) == {"nl", "en"}
        for need in info.get("needs") or []:
            assert (base / need / "__init__.py").is_file() or \
                (ROOT / "parts" / need / "__init__.py").is_file()
        for language in ("nl", "en"):
            assert (part / f"manual_{language}.md").read_text(
                encoding="utf-8").strip(), (part.name, language)
    assert (ROOT / "parts" / "relay" / "web_relay" / "index.php").is_file()


# -- the manual --------------------------------------------------------------

def test_the_manual_is_one_language(monkeypatch) -> None:
    from modules import gui

    monkeypatch.setattr(plugins, "manual_pieces", lambda language: [])
    dutch = gui.manual_text("nl")
    english = gui.manual_text("en")
    assert dutch.startswith("# Handleiding KaraokeTool")
    assert english.startswith("# KaraokeTool Manual")
    for key in ("step_detect", "video_timing", "video_edit_timing",
                "cdg_videos_button", "video_collect"):
        assert TRANSLATIONS["nl"][key].rstrip(".") in dutch, key
        assert TRANSLATIONS["en"][key].rstrip(".") in english, key
    # the Dutch names do not stand in the English manual, nor the
    # English ones in the Dutch
    for key in ("step_couple", "video_edit_stress", "test_force_again"):
        assert TRANSLATIONS["nl"][key] not in english, key
        assert TRANSLATIONS["en"][key] not in dutch, key
    assert not (ROOT / "docs" / "manual.md").exists()


def test_the_private_manual_comes_after_the_manual(monkeypatch) -> None:
    from modules import gui

    monkeypatch.setattr(plugins, "manual_pieces", lambda language: [
        ("Website", "## Instellen\nZo.")])
    text = gui.manual_text("nl")
    assert "## " + TRANSLATIONS["nl"]["help_private_title"] in text
    assert text.index("### Website") > text.index("## De diagnostiek")
    assert "\n### Instellen\n" in text


def test_the_manual_names_every_test_of_the_panel() -> None:
    from modules import experiments

    codes = [action.code for action in experiments.actions()
             if not action.code.startswith(("E.4", "E.30", "K.3", "K.4", "K.15", "K.16"))]
    for name in ("manual_nl.md", "manual_en.md"):
        text = (ROOT / "docs" / name).read_text(encoding="utf-8")
        for code in codes:
            assert f"| {code} |" in text, (name, code)


# -- C.4 per person -----------------------------------------------------------

def _discs(tmp_path) -> Path:
    videos = tmp_path / "karaokevideo"
    discs = videos / "karaokecd"
    discs.mkdir(parents=True)
    for name in ("A - One", "B - Two", "C - Three"):
        (discs / f"{name}.cdg").write_bytes(b"\0" * 96)
        (discs / f"{name}.mp3").write_bytes(b"mp3")
    done = tmp_path / "karaokecd_read"
    done.mkdir()
    (done / "B - Two.cdg").write_bytes(b"\0" * 96)
    (done / "B - Two.mp3").write_bytes(b"mp3")
    (done / "B - Two.timing.json").write_text('{"lines": []}')
    return discs


def test_the_best_source_counts(tmp_path) -> None:
    discs = _discs(tmp_path)
    kf = tmp_path / "karafun_read"
    kf.mkdir()
    (kf / "C - Three.mp4").write_bytes(b"v")
    (kf / "C - Three.mp3").write_bytes(b"a")
    (kf / "C - Three.timing.json").write_text('{"lines": []}')
    best = cdg_videos.best_sources(discs)
    assert {key: source for key, (_p, source) in best.items()} == {
        "aone": "cdg", "btwo": "own", "cthree": "karafun"}
    assert cdg_videos.song_key("Artist - Movin' On.cdg") == \
        cdg_videos.song_key("artist - moving on.mp4")
    assert cdg_videos.song_key("A - B (duet).cdg") != \
        cdg_videos.song_key("A - B.cdg")


def test_update_rework_and_chosen(tmp_path) -> None:
    discs = _discs(tmp_path)
    folder = tmp_path / "out"
    profile = dict(cdg_videos.default_profile(discs), out=str(folder))
    first = cdg_videos.plan(discs, profile, "update", folder=folder)
    assert [(p.name, s, w) for p, s, w in first] == [
        ("A - One.cdg", "cdg", "new"), ("B - Two.cdg", "own", "new"),
        ("C - Three.cdg", "cdg", "new")]
    look = cdg_videos.look_key(profile)
    folder.mkdir()
    for name in ("A - One", "B - Two", "C - Three"):
        (folder / f"{name}.mp4").write_bytes(b"v")
    cdg_videos.write_ledger(folder, {
        "aone": {"video": "A - One.mp4", "source": "cdg", "look": look},
        # made from the disc before the disc was read completely
        "btwo": {"video": "B - Two.mp4", "source": "cdg", "look": look},
        "cthree": {"video": "C - Three.mp4", "source": "cdg",
                   "look": "other"}})
    update = cdg_videos.plan(discs, profile, "update", folder=folder)
    assert [(p.name, w) for p, _s, w in update] == [("B - Two.cdg",
                                                    "better")]
    rework = cdg_videos.plan(discs, profile, "rework", folder=folder)
    assert [(p.name, w) for p, _s, w in rework] == [
        ("B - Two.cdg", "better"), ("C - Three.cdg", "look")]
    (folder / "A - One.mp4").unlink()
    chosen = cdg_videos.plan(discs, profile, "chosen", ["A - One.cdg"],
                             folder=folder)
    assert [(p.name, w) for p, _s, w in chosen] == [("A - One.cdg", "gone")]
    counts = cdg_videos.ledger_summary(discs, profile, folder)
    assert counts["made"] == 3 and counts["cdg"] == 3
    assert counts["better"] == 1 and counts["look"] == 1
    assert counts["gone"] == 1
    # the folder does not change the look; the background does
    assert cdg_videos.look_key(dict(profile, out="elsewhere")) == look
    assert cdg_videos.look_key(dict(profile, background="x.jpg")) != look


def test_profiles_are_kept(tmp_path) -> None:
    context = SimpleNamespace(paths=SimpleNamespace(
        config_dir=tmp_path / "config"))
    discs = _discs(tmp_path)
    data = cdg_videos.load_profiles(context, discs)
    assert list(data["profiles"]) == [
        TRANSLATIONS["en"]["cdg_videos_profile_default"]] or \
        list(data["profiles"]) == [
            TRANSLATIONS["nl"]["cdg_videos_profile_default"]]
    data["profiles"]["Piet"] = dict(cdg_videos.default_profile(discs),
                                    color_vocal="#ff0000")
    data["last"] = "Piet"
    cdg_videos.save_profiles(context, data)
    again = cdg_videos.load_profiles(context, discs)
    assert again["last"] == "Piet"
    assert again["profiles"]["Piet"]["color_vocal"] == "#ff0000"
    video = SimpleNamespace(color_vocal="", color_before="#ffffff",
                            font="")
    from dataclasses import dataclass

    @dataclass
    class Video:
        color_vocal: str = ""
        color_before: str = "#ffffff"
        color_after: str = ""
        color_background: str = ""
        font: str = ""

    context.config = SimpleNamespace(video=Video())
    settings = cdg_videos.settings_for(context, again["profiles"]["Piet"])
    assert settings.color_vocal == "#ff0000"
    assert settings.color_before == "#ffffff"
    assert video.color_before == "#ffffff"


def test_the_intro_is_kept_and_a_fixed_one_stays(tmp_path) -> None:
    discs = _discs(tmp_path)
    cdg_videos.remember_intro(discs, "A - One.cdg",
                              {"intro_end": 12.345, "first": 16.0,
                               "last": 180.0})
    intros = cdg_videos.read_intros(discs)
    assert intros["A - One.cdg"]["intro_end"] == 12.35
    assert cdg_videos.fixed_intro(discs, "A - One.cdg") is None
    intros["A - One.cdg"].update({"intro_end": 9.0, "fixed": True})
    cdg_videos.intro_path(discs).write_text(json.dumps(intros))
    cdg_videos.remember_intro(discs, "A - One.cdg", {"intro_end": 14.0})
    assert cdg_videos.fixed_intro(discs, "A - One.cdg") == 9.0


def test_the_render_takes_a_fixed_intro() -> None:
    import inspect

    from modules import cdg_render

    source = inspect.getsource(cdg_render.render)
    assert "intro_end: float | None = None" in source
    assert '"intro_end": round(intro_end, 2)' in source


# -- C.7 the tags ------------------------------------------------------------

def test_the_name_gives_artist_title_and_version() -> None:
    assert song_tags.parse_name(
        "Adele (with vocals) - Rumour Has It (Live) (2011).mp3") == {
        "artist": "Adele", "title": "Rumour Has It",
        "version": "with vocals, Live, 2011"}
    assert song_tags.parse_name("Beatles, The - Help!.mp3") == {
        "artist": "Beatles, The", "title": "Help!", "version": ""}
    assert song_tags.wanted_tags("A - B.mp3") == {"artist": "A",
                                                  "title": "B"}
    assert song_tags.is_tidy({"artist": "A", "title": "B",
                              "encoder": "Lavf"}, {"artist": "A",
                                                   "title": "B"})
    assert not song_tags.is_tidy({"artist": "A", "title": "B",
                                  "album": "Karaoke Diversen"},
                                 {"artist": "A", "title": "B"})


def test_a_reading_gets_the_same_names(tmp_path) -> None:
    from modules import cdg_text

    disc = tmp_path / "A - B (duet).cdg"
    cdg_text.keep_raw(tmp_path, disc, {"disc": {"size": 1, "mtime": 2},
                                       "file": "A - B (duet).cdg",
                                       "artist": "A", "title": "B (duet)"})
    assert song_tags.tidy_reading(tmp_path, disc)
    data = cdg_text.raw(tmp_path, disc)          # v1.0.219: the register
    assert (data["artist"], data["title"], data["version"]) == \
        ("A", "B", "duet")
    assert list(data)[0] == "disc"
    assert not song_tags.tidy_reading(tmp_path, disc)


def test_the_tags_are_rewritten(tmp_path) -> None:
    from modules import ffmpeg as ffmpeg_module

    executable = ffmpeg_module.find_executable("ffmpeg")
    if executable is None:
        pytest.skip("no ffmpeg")
    music = tmp_path / "A (with vocals) - B (Live).mp3"
    subprocess.run([executable, "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=1", "-metadata",
                    "album=Karaoke Diversen", "-metadata",
                    "comment=Tagged by someone", str(music)], check=True)
    tags = song_tags.current_tags(music)
    assert tags.get("album") == "Karaoke Diversen"
    wanted = song_tags.wanted_tags(music.name)
    assert song_tags.retag(music, wanted)
    tags = song_tags.current_tags(music)
    assert song_tags.is_tidy(tags, wanted), tags


# -- the helper's settings ---------------------------------------------------

def test_the_helper_keeps_the_address_and_the_site(tmp_path) -> None:
    assert helper_settings.read_share(tmp_path) == ""
    helper_settings.write_share(tmp_path, "  \\\\pc\\Tools\\KaraokeTool ")
    assert helper_settings.read_share(tmp_path) == \
        "\\\\pc\\Tools\\KaraokeTool"
    assert helper_settings.share_ok(str(ROOT))
    assert not helper_settings.share_ok(str(tmp_path))
    (tmp_path / "relay.json").write_text(json.dumps({"always": True}))
    data = helper_settings.write_web(tmp_path, "https://x/kt", "k1")
    # v1.0.85: and the sites it knew
    assert {k: v for k, v in data.items() if k != "sites"} == {
        "always": True, "url": "https://x/kt", "key": "k1",
        "enabled": True}

    class Part:
        class Client:
            def __init__(self, url, key, timeout=0):
                self.key = key

            def ping(self):
                if self.key != "good":
                    raise OSError("not found")
                return {}

    assert helper_settings.sign_in("https://x", "good", Part)[0]
    known, said = helper_settings.sign_in("https://x", "bad", Part)
    assert not known and "not found" in said
    assert not helper_settings.sign_in("", "good", Part)[0]


def test_the_window_has_the_settings_button() -> None:
    import inspect

    from modules import helper_window

    assert "helper_settings.button(self, settings_home)" in \
        inspect.getsource(helper_window.HelperWindow.__init__)
    helper = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    assert 'lambda: state["ended"], Options, StopBefore, HOME,' in helper


# -- the server script --------------------------------------------------------

def test_the_server_script_comes_from_the_settings(tmp_path) -> None:
    relay = pytest.importorskip("parts.relay")
    from modules import translations

    translations.add(relay.TRANSLATIONS)
    written = relay.server_files(tmp_path, {
        "key": "k3y-of-the-laptop", "server": {
            "data": "/mnt/nas/kt_relay", "ibay": "kt", "web": "/relay/",
            "mount": "/mnt/nas", "nas": "//10.0.0.9/share",
            "nas_user": "o'neil"}})
    script = tmp_path / relay.SCRIPT_NAME
    assert script in written
    raw = script.read_bytes()
    assert b"\r\n" not in raw and raw.startswith(b"#!/bin/bash\n")
    text = raw.decode("utf-8")
    assert "@" not in re.sub(r"[\w.-]+@[\w.-]+", "", text)
    assert "IBAY='kt'" in text and "WEBSUB='relay'" in text
    assert "STORE='/mnt/nas/KT_overflow'" in text
    assert "NAS_USER='o'\\''neil'" in text
    assert "k3y-of-the-laptop" not in text
    for needed in ("kt-relay-check.service", "templates-custom",
                   "PHPBaseDir", "Type=cifs", "--check", "--boot"):
        assert needed in text
    bash = subprocess.run(["bash", "-n", str(script)], capture_output=True)
    assert bash.returncode == 0, bash.stderr
    ini = (tmp_path / ".user.ini").read_text()
    assert "upload_max_filesize = 16M" in ini


def test_the_script_speaks_both_languages() -> None:
    relay = pytest.importorskip("parts.relay")
    from parts import kate
    keys = set(re.findall(r"@(relay_sh_\d+)@", relay.SCRIPT_TEMPLATE
                          .read_text(encoding="utf-8")))
    assert keys
    for language in ("nl", "en"):
        for key in keys:
            # v1.0.339: the lines about Kate are in her own table
            text = {**relay.TRANSLATIONS[language],
                    **kate.TRANSLATIONS[language]}[key]
            assert '"' not in text and "`" not in text, key


# -- installing: a zip per part ----------------------------------------------

def test_an_update_brings_each_part(tmp_path) -> None:
    archive = tmp_path / "KaraokeTool_v1.0.99.zip"
    archive.write_bytes(b"zip")
    one = tmp_path / "KaraokeTool_private_relay_v1.0.99.zip"
    one.write_bytes(b"one")
    two = tmp_path / "KaraokeTool_private_youtube_v1.0.99.zip"
    two.write_bytes(b"two")
    assert self_update.part_zips(tmp_path, "1.0.99") == [one, two]
    order = self_update.request(tmp_path / "commands", archive, "1.0.99",
                                None, [one, two])
    command = self_update.updater_command(order, 1, "nl", ROOT)
    assert command.count("--private") == 2
    assert command[command.index("--private") + 1] == str(one)


def test_the_updater_takes_several_private_zips(tmp_path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "kt_self_update", ROOT / "tools" / "self_update.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = (ROOT / "tools" / "self_update.py").read_text(encoding="utf-8")
    assert 'add_argument("--private", action="append", default=[])' in \
        source
    assert callable(module.main)


# -- C.3's last pass on the helpers --------------------------------------------

def test_a_helper_busy_elsewhere_keeps_the_rounds_away_from_here(
        tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "q").ensure()
    assert not work_queue.helpers_alive(queue)
    (queue.workers / "pc-cpu.json").write_text(json.dumps(
        {"worker": "pc-cpu", "state": "working"}))
    assert work_queue.helpers_alive(queue)
    (queue.workers / "me.json").write_text(json.dumps(
        {"worker": "laptop-" + work_queue.OWN_LANE, "state": "working"}))
    (queue.workers / "pc-cpu.json").unlink()
    assert not work_queue.helpers_alive(queue)


def test_the_last_pass_asks_for_helpers_only() -> None:
    import inspect

    from modules import cdg_survey

    assert "helpers_only=True" in inspect.getsource(
        cdg_survey.finish_on_helpers)
    assert "and not (helpers_only and helpers_alive(queue))" in \
        inspect.getsource(work_queue._run_jobs)


def test_a_version_tag_is_left_out_of_the_search() -> None:
    from modules import cdg_truth

    assert cdg_truth.search_names(Path(
        "Adele (with vocals) - Hello.cdg")) == ("Adele", "Hello")
