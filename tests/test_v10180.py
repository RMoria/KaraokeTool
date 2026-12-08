"""v1.0.180: the copy to the storage runs again (it fell over at once);
a web site that refused the program for helpers is tried every hour."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


def test_the_copy_runs_as_its_own_process_and_moves(tmp_path) -> None:
    """The copy the way the program starts it: ``python -m
    modules.media_mirror <root>`` in a program folder of its own."""
    import shutil

    source = Path(__file__).resolve().parents[1]
    tools = tmp_path / "Tools"
    program = tools / "KaraokeTool"
    shutil.copytree(source / "modules", program / "modules",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (program / "config").mkdir(parents=True)
    target = tmp_path / "nas" / "kt_media"
    (program / "config" / "media_mirror.json").write_text(json.dumps(
        {"target": str(target)}))
    (program / "config" / "storage_move.json").write_text(json.dumps(
        {"enabled": True}))
    (tools / "karaokevideo" / "karafun").mkdir(parents=True)
    (tools / "karaokevideo" / "karafun" / "a.mp4").write_bytes(b"x")
    (tools / "karafun_read").mkdir()
    (tools / "karafun_read" / "b.mp3").write_bytes(b"y")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    env.pop("PYTHONPATH", None)
    done = subprocess.run([sys.executable, "-m", "modules.media_mirror",
                           str(program), "--media-mirror"], cwd=program,
                          env=env, capture_output=True, text=True,
                          timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    assert (target / "karaokevideo" / "karafun" / "a.mp4").read_bytes() \
        == b"x"
    assert (target / "karafun_read" / "b.mp3").read_bytes() == b"y"
    assert not (tools / "karaokevideo" / "karafun" / "a.mp4").exists()
    state = json.loads((program / "config" / "storage_move.json")
                       .read_text())
    assert "media" in state["switched"]


def test_the_main_lines_come_last() -> None:
    from modules import media_mirror

    source = Path(media_mirror.__file__).read_text(encoding="utf-8")
    assert source.rstrip().endswith("sys.exit(3)")
    assert source.index('if __name__ == "__main__"') > \
        source.index("def _answers(")


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="private part left out")
def test_a_refusing_site_is_tried_every_hour(tmp_path) -> None:
    from parts import relay

    class Site:
        seen = "1.0.179"

        def ping(self):
            return {"version": self.seen}

    sent = []
    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher.version, publisher.state = "1.0.180", {}
    publisher.state_path = tmp_path / "relay_state.json"
    publisher.client = Site()
    storage = object()

    def send(out=None):
        sent.append(out)
        if out is publisher.client:
            raise relay.RelayError("relay put: HTTP 500")

    publisher.send_release = send
    assert publisher.release_once(storage, now=10_000.0) is True
    assert sent == [storage, publisher.client]
    assert publisher.release_once(storage, now=11_000.0) is False
    assert publisher.release_once(storage, now=13_700.0) is True
    assert sent == [storage, publisher.client, publisher.client]
    # the site has it now: nothing more
    publisher.client.seen = "1.0.180"
    assert publisher.release_once(storage, now=20_000.0) is False
    assert publisher.release_once(storage, now=30_000.0) is False
    assert len(sent) == 3


def test_a_held_test_goes_after_the_one_it_waits_for(tmp_path) -> None:
    from modules import test_hold

    (tmp_path / test_hold.HELD).write_text(json.dumps(
        {"K.1": {"why": "na K.10", "after": "K.10"}, "C.3": "hand"}))
    assert test_hold.held(tmp_path) == {"K.1": "na K.10", "C.3": "hand"}
    assert test_hold.free_after(tmp_path, "K.12") == []
    assert test_hold.free_after(tmp_path, "K.10") == ["K.1"]
    assert test_hold.held(tmp_path) == {"C.3": "hand"}
    import inspect

    from modules import gui

    assert "test_hold.free_after(" in inspect.getsource(gui)
