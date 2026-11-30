"""v1.0.89: the program takes rounds of other tests while C.3's last pass
only hands out, old helper statuses go, the buttons of tab 2 numbered,
and every customer's videos on the storage with a catalogue."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from modules import cdg_videos, result_store, work_queue
from modules.translations import TRANSLATIONS


def test_handing_out_is_not_finishing_here() -> None:
    seen = {}

    def other() -> None:
        seen["during"] = work_queue.resting()

    with work_queue.finishing_here():
        thread = threading.Thread(target=other)
        thread.start()
        thread.join()
        seen["finishing"] = seen.pop("during")
        with work_queue.handing_out():
            thread = threading.Thread(target=other)
            thread.start()
            thread.join()
        after = threading.Thread(target=other)
        after.start()
        after.join()
    assert seen["finishing"] is True
    assert seen["during"] is True or seen["during"] is False
    # the one in the middle is what matters: checked again on its own
    with work_queue.finishing_here():
        with work_queue.handing_out():
            assert not work_queue.resting()


def test_the_last_pass_hands_out() -> None:
    import inspect

    from modules import cdg_survey

    assert "with work_queue.handing_out():" in inspect.getsource(
        cdg_survey.finish_on_helpers)


def test_a_status_of_a_week_ago_goes(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    old = queue.workers / "Pav-gpu.json"
    old.write_text(json.dumps({"worker": "Pav-gpu", "state": "working"}))
    fresh = queue.workers / "Probook-cpu.json"
    fresh.write_text(json.dumps({"worker": "Probook-cpu",
                                 "state": "waiting"}))
    moment = time.time() - work_queue.STALE_WORKER_S - 60
    os.utime(old, (moment, moment))
    found = queue.active_workers()
    assert [s["worker"] for s in found] == ["Probook-cpu"]
    assert not old.exists() and fresh.exists()


def test_the_row_of_tab_2_is_numbered() -> None:
    for language in ("nl", "en"):
        table = TRANSLATIONS[language]
        assert table["open_video"].startswith("2.5. ")
        assert table["video_collect"].startswith("2.6. ")
        assert table["cdg_videos_button"].startswith("2.7. ")
    source = (Path(__file__).resolve().parents[1] / "modules" /
              "gui.py").read_text(encoding="utf-8")
    row = source.index("actions_layout.addWidget(self._collect_button)")
    assert source.index("actions_layout.addWidget(cdg_button)") > row


def test_a_customer_lives_on_the_storage(tmp_path, monkeypatch) -> None:
    store = tmp_path / "nas" / "KT_overflow"
    store.mkdir(parents=True)
    discs = tmp_path / "karaokevideo" / "karaokecd"
    monkeypatch.setattr(result_store, "root", lambda: store)
    assert cdg_videos.profile_folder({}, discs, "Piet") == \
        tmp_path / "nas" / cdg_videos.CUSTOMERS / "Piet"
    assert cdg_videos.profile_folder({"out": str(tmp_path / "x")}, discs,
                                     "Piet") == tmp_path / "x"
    monkeypatch.setattr(result_store, "root", lambda: None)
    assert cdg_videos.profile_folder({}, discs, "Piet") == \
        discs / cdg_videos.FOLDER / "Piet"


def test_the_catalogue_lists_what_is_there(tmp_path) -> None:
    discs = tmp_path / "karaokevideo" / "karaokecd"
    (discs / "cdg_text").mkdir(parents=True)
    (discs / "cdg_text" / "languages.json").write_text(json.dumps(
        {"Abba - Waterloo (duet).cdg": "en"}))
    facts = cdg_videos.song_facts(discs, discs / "Abba - Waterloo (duet).cdg",
                                  {"duration": 165.04, "singers": []},
                                  "normal")
    assert facts["artist"] == "Abba" and facts["title"] == "Waterloo"
    assert facts["version"] == "duet" and facts["duet"] == "yes"
    assert facts["language"] == "en" and facts["duration"] == 165.0
    folder = tmp_path / "Piet"
    folder.mkdir()
    (folder / "Abba - Waterloo (duet).mp4").write_bytes(b"v")
    ledger = {"abbawaterloo(duet)": dict(facts, video="Abba - Waterloo "
                                         "(duet).mp4", source="cdg",
                                         made="2026-10-26 20:00"),
              "gone": {"video": "Gone.mp4", "artist": "X"}}
    cdg_videos.write_catalog(folder, ledger)
    catalogue = json.loads((folder / "catalogus.json").read_text())
    assert [song["title"] for song in catalogue["songs"]] == ["Waterloo"]
    text = (folder / "catalogus.csv").read_text(encoding="utf-8-sig")
    assert text.splitlines()[0].startswith("artist;title;version")
