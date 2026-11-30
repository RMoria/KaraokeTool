"""v1.0.127: the relay sends only rounds a web helper can do, weighs a
few new rounds per look and looks up only paths in the queue; the look for
new work names the test it asks (see tests/test_v10126.py)."""
import json

import pytest


def _relay():
    import os

    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import relay

    return relay


def test_only_rounds_a_web_helper_can_do_go(tmp_path) -> None:
    relay = _relay()
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for name, needs in (("a", ["ocr"]), ("b", ["roformer", "ram24"]),
                        ("c", [])):
        (queue.jobs / f"{name}.json").write_text(json.dumps(
            {"id": name, "kind": "k", "needs": needs, "payload": {}}))

    class Client:
        def workers(self):
            return [{"worker": "web-cpu", "state": "waiting",
                     "can": ["ocr", "roformer"]}]

    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher.queue = queue
    publisher.client = Client()
    publisher.state = {}
    assert publisher.web_can() == {"ocr", "roformer"}
    chosen = publisher.choose({"a", "b", "c"}, 10, publisher.web_can())
    assert sorted(job["id"] for job in chosen) == ["a", "c"]
    publisher.WEIGH_PER_LOOK = 1
    publisher.state = {}                 # nothing weighed yet
    assert len(publisher.choose({"a", "b", "c"}, 10, None)) == 1


def test_names_and_other_drives_are_no_payload_files(tmp_path) -> None:
    relay = _relay()
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.files / "x").mkdir(parents=True)
    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher.queue = queue
    job = {"payload": {"a": "files/x", "b": "ffmpeg", "c": "C:/elders",
                       "d": "\\\\nas\\g\\x"}}
    assert publisher.payload_files(job) == ["kt_work/files/x"]


def test_the_look_names_the_test_it_asks() -> None:
    from modules import translations

    for lang in ("nl", "en"):
        text = translations.TRANSLATIONS[lang]["log_cdg_watch_asked"]
        assert text.count("%") == 2 and "C.3" not in text
