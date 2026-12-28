"""v1.0.314: K.16 - the 9B model when the 35B one cannot; a song asked
again uses its mp3 and what was heard."""
from __future__ import annotations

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


@needs_private
def test_smaller_model_after() -> None:
    from private.karafun_download import priority_song as k16

    asked = []

    def ask(context, cancelled, model, name, lines):
        asked.append(model)
        return [] if model == "q35-35b" else ["goed"]

    assert k16.corrected(None, lambda: False, "A - B", ["x"], ask) == \
        (["goed"], "q35-9b")
    assert asked == ["q35-35b", "q35-9b"]
    assert k16.corrected(None, lambda: False, "A - B", ["x"],
                         lambda *a: []) == ([], "")


@needs_private
def test_asked_again(tmp_path, monkeypatch) -> None:
    from modules import test_board
    from private.karafun_download import priority_song as k16

    mp3 = tmp_path / "Raggende Manne - Kramp van je Kanis.mp3"
    mp3.write_bytes(b"x")
    k16.write_text(tmp_path / f"{mp3.stem}{k16.HEARD}.txt", mp3.stem,
                   ["een", "twee"])
    assert k16.known_mp3(tmp_path, "Raggende Manne - Kramp van je kanis") \
        == mp3
    assert k16.heard_before(tmp_path, mp3) == ["een", "twee"]
    monkeypatch.setattr(k16, "folder_of", lambda context: tmp_path)
    monkeypatch.setattr(k16, "fetch", lambda *a: pytest.fail("fetched"))
    monkeypatch.setattr(k16, "listen_all", lambda *a: pytest.fail("heard"))
    from modules import dutch_listeners as dl

    for system in dl.SYSTEMS:               # v1.0.321: heard by all
        k16.write_text(tmp_path / f"{mp3.stem} - {system}.txt", "x",
                       ["een"])
    monkeypatch.setattr(k16, "corrected", lambda context, cancelled, name,
                        lines, heard=None: (["EEN", "TWEE"], "q35-9b"))
    monkeypatch.setattr(test_board, "running", lambda *a, **k: None)
    row = k16.one(SimpleNamespace(paths=SimpleNamespace(
        config_dir=tmp_path)), "Raggende Manne - Kramp van je kanis",
                  lambda: False)
    assert row["llm"] == "q35-9b"
    assert "EEN" in Path(row["text"]).read_text(encoding="utf-8-sig")
