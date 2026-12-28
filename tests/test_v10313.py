"""v1.0.313: K.16 - a song with priority, its text as .txt; its round
before every other; the large model writes the text right; C.16 waits for
it; K.14 fetches nothing that is ours already, puts such songs aside and
(v1.0.317: no longer the season's songs per artist.)"""
from __future__ import annotations

import json
from contextlib import nullcontext
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PRIVATE = not os.environ.get("KT_NO_PRIVATE") and \
    (ROOT / "private" / "karafun_download").is_dir()
needs_private = pytest.mark.skipif(not PRIVATE, reason="private part")


def test_urgent_round_first() -> None:
    from modules import work_queue

    def item(name, seq, urgent=False):
        job = {"id": name, "seq": seq, "class": "x"}
        if urgent:
            job["urgent"] = True
        return (0, 1.0, name, None, job)

    found = [item("a", 3), item("b", 7, urgent=True), item("c", 1)]
    for top in (True, False):
        ordered = work_queue.weight_order(found, {}, top)
        assert ordered[0][2] == "b"


def test_c16_sees_priority(tmp_path) -> None:
    from modules import llm_rounds

    assert not llm_rounds.priority_waits(tmp_path)
    (tmp_path / "voorrang.txt").write_text("# a note\n\n", encoding="utf-8")
    assert not llm_rounds.priority_waits(tmp_path)
    (tmp_path / "voorrang.txt").write_text("# a note\nA - B\n",
                                           encoding="utf-8")
    assert llm_rounds.priority_waits(tmp_path)


def test_llm_song_text(monkeypatch) -> None:
    from tools import llm_host

    asked = []

    def ask(messages, most=4, lower=True, wait_s=300.0):
        asked.append((messages, most, lower))
        return "Line one\nLine two", 0.1

    monkeypatch.setattr(llm_host, "ask", ask)
    monkeypatch.setattr(llm_host, "phase", lambda text: None)
    out = llm_host.song_texts([{"id": "x", "name": "A - B",
                                "lines": ["lien one", "line too"]}])
    assert out == {"songs": [{"id": "x", "text": "Line one\nLine two"}]}
    assert asked[0][2] is False and asked[0][1] > 40
    assert "lien one" in asked[0][0][1]["content"]
    assert llm_host.song_texts([]) == {}


@needs_private
def test_wishes_and_done(tmp_path) -> None:
    from private.karafun_download import priority_song as k16

    assert k16.wishes(tmp_path) == []
    assert (tmp_path / k16.INBOX).exists()           # made with a note
    (tmp_path / k16.INBOX).write_text(
        "# note\nhttps://youtu.be/iLIkKJ2_cLg?si=x\nRaggende Manne - Kramp\n",
        encoding="utf-8")
    assert k16.wishes(tmp_path) == ["https://youtu.be/iLIkKJ2_cLg?si=x",
                                    "Raggende Manne - Kramp"]
    assert k16.waiting(tmp_path)
    k16.done_with(tmp_path, "Raggende Manne - Kramp", "x.txt")
    assert k16.wishes(tmp_path) == ["https://youtu.be/iLIkKJ2_cLg?si=x"]
    assert "x.txt" in (tmp_path / k16.DONE).read_text(encoding="utf-8")


@needs_private
def test_targets() -> None:
    from private.karafun_download import priority_song as k16

    assert k16.video_id("https://youtu.be/iLIkKJ2_cLg?si=x") == \
        "iLIkKJ2_cLg"
    assert k16.video_id("https://www.youtube.com/watch?v=iLIkKJ2_cLg&t=3") \
        == "iLIkKJ2_cLg"
    assert k16.target_of("A - B") == "ytsearch1:A - B"
    assert k16.target_of("https://youtu.be/iLIkKJ2_cLg").endswith(
        "v=iLIkKJ2_cLg")
    order = k16.command("yt-dlp", "A - B", Path("t"))
    assert "--write-info-json" in order and order[-1] == "ytsearch1:A - B"


@needs_private
def test_name_from_info() -> None:
    from private.karafun_download import priority_song as k16

    assert k16.name_from({"artist": "Sjonnie Slijptol, Sjors Boes",
                          "track": "Als m'n tante"}, "x") == \
        "Sjonnie Slijptol - Als m'n tante"
    assert k16.name_from({"title": "Kramp", "channel": "Raggende Manne - "
                          "Topic"}, "x") == "Raggende Manne - Kramp"
    assert k16.name_from({}, "A - B") == "A - B"


@needs_private
def test_lines_and_text(tmp_path) -> None:
    from private.karafun_download import priority_song as k16

    words = [["een", 1.0], ["twee", 1.3], ["drie", 3.0]] + \
        [[f"w{n}", 4.0 + n * 0.1] for n in range(12)]
    lines = k16.lines_of(words)
    # v1.0.335: divided as a lyrics sheet (tests/test_v10335.py)
    assert " ".join(lines).split() == [word for word, _start in words]
    assert len(lines) > 1
    path = k16.write_text(tmp_path / "x.txt", "A - B", lines)
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw
    assert path.read_text(encoding="utf-8-sig").splitlines()[2] == \
        lines[0]


@needs_private
def test_one_writes_both_texts(tmp_path, monkeypatch) -> None:
    from modules import test_board
    from private.karafun_download import priority_song as k16

    mp3 = tmp_path / "voorrang" / "A - B.mp3"
    mp3.parent.mkdir()
    mp3.write_bytes(b"x")
    monkeypatch.setattr(k16, "folder_of", lambda context: mp3.parent)
    monkeypatch.setattr(k16, "fetch", lambda context, wish, folder:
                        (mp3, ""))
    monkeypatch.setattr(k16, "listen_all", lambda *a:
                        {"whisper": [["lien", 1.0], ["een", 1.2],
                                     ["lien", 3.0], ["twee", 3.2]],
                         "parakeet": [["lijn", 1.0], ["een", 1.2]]})
    monkeypatch.setattr(k16, "corrected", lambda context, cancelled,
                        name, lines, heard=None: (["lijn een", "lijn twee"],
                                                  "q35-35b"))
    monkeypatch.setattr(k16, "rest_paused", lambda context: nullcontext())
    monkeypatch.setattr(test_board, "running", lambda *a, **k: None)
    row = k16.one(SimpleNamespace(paths=SimpleNamespace(
        config_dir=tmp_path)), "A - B", lambda: False)
    assert row["llm"] and Path(row["text"]).name == "A - B.txt"
    assert "lijn een" in Path(row["text"]).read_text(encoding="utf-8-sig")
    assert "lien een" in Path(row["heard"]).read_text(encoding="utf-8-sig")
    assert sorted(Path(p).name for p in row["listeners"]) == [
        "A - B - parakeet.txt", "A - B - whisper.txt"]


@needs_private
def test_k14_ours_and_aside(tmp_path, monkeypatch) -> None:
    from modules import library
    from private.karafun_download import carnaval_youtube as k14

    monkeypatch.setattr(library, "load_aliases", lambda config_dir: {})
    have = ({library.key_of("Zware Jongens", "De Poes Van Tante Loes")},
            {"andre pronk - slipje van tante loes"})
    assert k14.ours("Zware Jongens - De Poes Van Tante Loes", have)
    assert k14.ours("Andre Pronk - Slipje van Tante Loes", have)
    assert not k14.ours("Sjonnie Slijptol - Als m'n tante", have)
    folder = tmp_path / "kt_media" / "carnaval_2027"
    folder.mkdir(parents=True)
    for name in ("Zware Jongens - De Poes Van Tante Loes",
                 "Sjonnie Slijptol - Als m'n tante"):
        (folder / f"{name}.mp3").write_bytes(b"x")
    config = tmp_path / "config"
    config.mkdir()
    k14.write_ledger(config, [{"id": "a", "title": "t", "channel": "c",
                               "from": "f", "state": "here", "file":
                               "Zware Jongens - De Poes Van Tante Loes.mp3"}])
    assert k14.aside_owned(folder, have, config) == 1
    assert not (folder / "Zware Jongens - De Poes Van Tante Loes.mp3"
                ).exists()
    assert (folder / "Sjonnie Slijptol - Als m'n tante.mp3").exists()
    moved = list((tmp_path / "_to_delete").rglob("*.mp3"))
    assert len(moved) == 1 and moved[0].parent.name == k14.ASIDE_HAVE
    assert k14.ledger_rows(config)[0]["state"] == "have_elsewhere"


@needs_private
def test_k14_choose_skips_ours(monkeypatch) -> None:
    from collections import Counter

    from modules import library
    from private.karafun_download import carnaval_youtube as k14

    monkeypatch.setattr(library, "load_aliases", lambda config_dir: {})
    have = ({library.key_of("Zware Jongens", "Poes")}, set())
    why = Counter()
    items = [{"id": "1", "title": "Zware Jongens - Poes", "channel": "c",
              "from": "f"},
             {"id": "2", "title": "Als m'n tante een piemel had",
              "channel": "Sjonnie Slijptol - Topic", "from": "f"}]
    out = k14.choose(items, set(), set(), why, have)
    assert [item["id"] for item in out] == ["2"]
    assert why["have_elsewhere"] == 1


