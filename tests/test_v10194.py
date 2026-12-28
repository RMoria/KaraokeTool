"""v1.0.194: the reviewers' list beside the work; the look of C.11T on
the computer of the storage; why discs are read again."""
import json
import time
from pathlib import Path


def test_the_second_order_is_made_beside_and_not_too_often(
        monkeypatch, tmp_path) -> None:
    from modules import open_words as ow

    made = []
    monkeypatch.setattr(ow, "write_second_order",
                        lambda folder: time.sleep(0.2) or made.append(1))
    ow._LATER.clear()
    first = ow.second_order_later(tmp_path)
    assert first is not None
    assert ow.second_order_later(tmp_path) is None     # still running
    first.join()
    assert ow.second_order_later(tmp_path) is None     # within the hour
    assert ow.second_order_later(tmp_path, every_s=0) is not None
    ow._LATER[str(ow.home(tmp_path))][1].join()
    assert made == [1, 1]
    ow._LATER.clear()


def _reading(kept, stem, size, mtime, lines, complete=False, reader="4"):
    """v1.0.219: a reading in the register (``kept``: the discs' folder)."""
    from modules import cdg_text

    data = {"disc": {"size": size, "mtime": mtime}, "reader_version": reader,
            "song": {"lines": lines}}
    if complete:
        data["compare"] = {"complete": "yes", "match_share": 100}
    cdg_text.keep_raw(kept, Path(kept) / f"{stem}.cdg", data)


def test_why_a_disc_is_to_be_read(tmp_path) -> None:
    from modules import cdg_text

    discs = tmp_path / "karaokecd"
    kept = discs
    kept.mkdir(parents=True)
    disc = tmp_path / "a.cdg"
    disc.write_bytes(b"x" * 10)
    now = cdg_text.stamp(disc)
    assert cdg_text.kept_reason(discs, disc, "4") == cdg_text.NOT_READ
    _reading(kept, "a", now["size"], now["mtime"], [])
    # v1.0.329: only by another reader
    assert cdg_text.kept_reason(discs, disc, "4") == ""
    assert cdg_text.kept_reason(discs, disc, "5") == cdg_text.NO_LINES
    _reading(kept, "a", now["size"] + 1, now["mtime"], [{"text": "x"}])
    assert cdg_text.kept_reason(discs, disc, "4") == cdg_text.OTHER_DISC
    _reading(kept, "a", now["size"], now["mtime"], [{"text": "x"}],
             reader="3")
    assert cdg_text.kept_reason(discs, disc, "4") == cdg_text.OLD_READER
    _reading(kept, "a", now["size"], now["mtime"], [{"text": "x"}])
    assert cdg_text.kept_reason(discs, disc, "4") == ""
    assert cdg_text.is_kept(discs, disc, "4")


def test_final_pass_takes_the_prepared_look() -> None:
    import inspect

    from modules import cdg_survey

    source = inspect.getsource(cdg_survey.final_pass)
    assert "if prepared is not None and not learn_first:" in source
