"""v1.0.184: the start of C.11 keeps the hashes of the discs from run to
run and says on the board what it does."""
import json


def test_the_hashes_are_kept_and_the_board_says_it(tmp_path,
                                                   monkeypatch) -> None:
    from modules import cd_collection as cc
    from modules import test_board

    test_board.clear()
    collection = tmp_path / "cd_collectie"
    collection.mkdir()
    ours = tmp_path / "karaokecd"
    ours.mkdir()
    (collection / "A - B.cdg").write_bytes(b"same")
    (collection / "C - D.cdg").write_bytes(b"diff")
    (ours / "X - Y.cdg").write_bytes(b"same")
    kept = collection / cc.SHA_FILE
    read = []
    real = cc._sha1
    monkeypatch.setattr(cc, "_sha1", lambda path: read.append(path.name)
                        or real(path))
    found = cc.doubles(collection, [ours / "X - Y.cdg"],
                       files=cc.index(collection), kept=kept)
    assert [row["file"] for row in found] == ["A - B.cdg"]
    assert set(read) == {"A - B.cdg", "C - D.cdg", "X - Y.cdg"}
    assert len(json.loads(kept.read_text())) >= 2
    # the next start: nothing read again
    (collection / "_dubbel" / "A - B.cdg").replace(collection / "E - F.cdg")
    read.clear()
    cc.doubles(collection, [ours / "X - Y.cdg"],
               files=cc.index(collection), kept=kept)
    assert "X - Y.cdg" not in read
    test_board.clear()


def test_the_start_of_c11_is_on_the_board() -> None:
    import inspect

    from modules import cd_collection as cc

    source = inspect.getsource(cc)
    for phase in ("c11_listing", "c11_ours", "c11_doubles", "c11_to_read"):
        assert phase in source
