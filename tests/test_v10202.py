"""v1.0.202: K.6 reads a video where it lies on the storage (no copy
through the laptop) and the rounds of the K tests go first."""
from __future__ import annotations

from pathlib import Path


SOURCE = (Path(__file__).resolve().parents[1] / "modules" /
          "video_parseq_check.py").read_text(encoding="utf-8")


def test_k6_sends_the_path_on_the_storage_and_copies_only_local() -> None:
    from modules import video_parseq_check as k6

    assert k6.AHEAD >= 200
    assert 'payload["video"] = str(video)' in SOURCE
    assert "if local_copy.is_remote(video):" in SOURCE


def test_k6_never_clears_the_folder_of_a_video_on_the_storage() -> None:
    # the answer clears only the copy in the work folder
    block = SOURCE[SOURCE.index("def on_answer"):]
    block = block[:block.index("steps.tick")]
    assert 'copy.parts[:1] == ("files",)' in block
    assert "not local_copy.is_remote(copy)" in block


def test_a_round_reads_a_path_on_the_storage(tmp_path) -> None:
    from modules.local_copy import fetched

    video = tmp_path / "storage" / "karafun" / "a.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"v")
    with fetched(tmp_path / "queue", "job", [str(video)], copy=True) as (
            path,):
        assert path.read_bytes() == b"v" and path != video
    assert video.exists()


def test_the_rounds_of_k_go_first() -> None:
    from modules import round_order

    def item(label, seq):
        return (0.0, seq, label, Path(label),
                {"id": label, "label": label, "seq": seq, "run": seq})

    found = [item("#246 C.11 1-20", 246), item("#258 C.11T 1-20", 246),
             item("#262 K.6 Boz Scaggs", 262), item("#246 C.11 21-40", 246)]
    ids = [entry[4]["id"] for entry in round_order.order(found, {}, False,
                                                          None)]
    assert ids[0] == "#262 K.6 Boz Scaggs"
    assert set(ids[1:]) == {"#246 C.11 1-20", "#258 C.11T 1-20",
                            "#246 C.11 21-40"}
    assert round_order.first({"label": "K.1 1-20"})
    assert not round_order.first({"label": "#5 C.3 x"})
