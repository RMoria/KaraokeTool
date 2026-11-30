"""v1.0.162: every helper of the share its own key on the web site; the
last line of a video, sung once more without a colour front seen, is no
end screen (golden set 57; see tests/test_v10161.py)."""
import hashlib
import json

import pytest

from modules import karafun_check, video_lyrics
from modules import work_queue


def _line(text, appear, kind):
    words = [video_lyrics.WordTime(w, appear + k * 0.4, appear + k * 0.4
                                   + 0.3) for k, w in
             enumerate(text.split())] if kind == "front" else []
    return video_lyrics.LyricLine(text, appear, appear + 3.0, kind,
                                  words=words, box=(10, 100, 300, 120))


class _Ref:
    lines = ["hold me now", "never let go", "far away from here",
             "hold me now"]
    versions: dict = {}

    def words(self):
        return " ".join(self.lines).split()


def test_the_last_line_sung_again_is_kept() -> None:
    read = video_lyrics.VideoLyrics("v", 120, [
        _line("hold me now", 10.0, "front"),
        _line("never let go", 20.0, "front"),
        _line("far away from here", 30.0, "front"),
        _line("hold me now", 40.0, "line"),       # after the last front
        _line("thank you for singing", 50.0, "line")])
    texts = [line["text"] for line in
             karafun_check.check(read, _Ref(), vote=False)["lines"]]
    assert texts.count("hold me now") == 2
    assert "thank you for singing" not in texts
    assert karafun_check.FINISH_VERSION >= "7"   # see test_v10164


def test_every_helper_of_the_share_gets_its_own_key(tmp_path,
                                                    monkeypatch) -> None:
    relay = pytest.importorskip("private.relay")
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.register_helper("BarWin10", {"via": "share"})
    queue.register_helper("Ninkear", {"via": "web"})
    (queue.root / relay.HELPER_FILE).write_text(json.dumps(
        {"url": "https://x/", "key": "shared", "enabled": True}))

    class Client:
        url = "https://x/"
        site: dict = {}

        def keys(self):
            return dict(self.site)

        def restore_keys(self, keys):
            self.site.update(keys)
            return {"added": len(keys)}

    client = Client()
    publisher = relay.Publisher(queue, client, tmp_path, "1.0.162")
    assert publisher.give_local_keys(now=10_000.0) == 1
    offered = json.loads((queue.root / relay.LOCAL_KEYS /
                          "BarWin10.json").read_text())
    digest = hashlib.sha256(offered["key"].encode()).hexdigest()
    assert client.site[digest]["name"] == "BarWin10"
    assert not (queue.root / relay.LOCAL_KEYS / "Ninkear.json").exists()
    # an hour later, the key still there: nothing new
    assert publisher.give_local_keys(now=20_000.0) == 0
    # the site revoked it (three weeks unused): a new one
    client.site[digest]["revoked"] = True
    assert publisher.give_local_keys(now=30_000.0) == 1
    # the helper takes its own key, not the shared one
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(work_queue, "host_name", lambda: "BarWin10")
    assert relay.adopt_helper_config(queue.root, home)
    mine = json.loads((home / relay.CONFIG).read_text())
    assert mine["key"] != "shared" and mine["always"] is False
