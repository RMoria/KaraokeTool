"""v1.0.183: a test runs once more only for what came after its run
began; a KaraFun video at 100 % is finished by one test; C.11 begins
without asking the storage about every disc; the server's watch mounts a
storage that is not mounted at all."""
import json
import os
import subprocess
import time
from pathlib import Path

import pytest


def test_the_watch_knows_when_the_newest_came(tmp_path) -> None:
    from modules import cdg_watch, karafun_check

    old = tmp_path / "a.mp4"
    old.write_bytes(b"x")
    moment = cdg_watch._newest([old, tmp_path / "gone.mp4"])
    assert moment >= old.stat().st_mtime
    cdg_watch._NEWEST.clear()
    cdg_watch.decide({"videos": [str(old)],
                      "newest": {karafun_check.CODE: moment}})
    assert cdg_watch.newest(karafun_check.CODE) == moment
    import inspect

    from modules import gui

    source = inspect.getsource(gui)
    assert "cdg_watch.newest(code) < began" in source
    cdg_watch._NEWEST.clear()


def test_one_test_finishes_a_video(tmp_path) -> None:
    from modules import karafun_check as kc

    lock = kc._claim(tmp_path, "A - B")
    assert lock is not None and lock.exists()
    assert kc._claim(tmp_path, "A - B") is None          # another test
    os.utime(lock, (time.time() - 2 * kc.CLAIM_OLD_S,) * 2)
    assert kc._claim(tmp_path, "A - B") is not None      # fell over
    videos = tmp_path / "karaokevideo"
    videos.mkdir()
    # a video another test moved already: no fault, nothing done
    assert kc.move_complete(videos, videos / "karafun" / "gone.mp4",
                            []) is False


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="private part left out")
def test_the_server_never_works_under_an_empty_mount_point(tmp_path) -> None:
    from private import relay

    raw = {"server": {"data": "/mnt/kt_nas/kt_relay", "mount": "/mnt/kt_nas",
                      "nas": "//10.0.0.242/g", "ibay": "Primary",
                      "web": "karaoketool"}}
    text = relay.server_script(raw)
    script = tmp_path / "setup.sh"
    script.write_text(text)
    assert subprocess.run(["bash", "-n", str(script)]).returncode == 0
    assert "NOT_MOUNTED=1" in text
    assert "storage not mounted" in text
    assert text.index("mountpoint -q") < text.index("NOT_MOUNTED=1")
    watch = text[text.index('WANT_WATCH="'):text.index('WANT_CRON=')]
    assert watch.index("storage not mounted") < watch.index("touch")
    assert Path  # noqa: B018
    assert json  # noqa: B018
