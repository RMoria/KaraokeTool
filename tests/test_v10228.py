"""v1.0.228: the zip for the helpers is the program only (4 December: it
had grown to 3.2 GB with the register and the update zips)."""
from __future__ import annotations

import io
import os
import zipfile

import pytest


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="no private part")
def test_the_release_leaves_the_register_and_the_zips_out(
        tmp_path, monkeypatch) -> None:
    relay = pytest.importorskip("parts.relay")
    root = tmp_path / "KaraokeTool"
    for name in ("modules/a.py", "tools/helper.py", "helper/x.bat",
                 "data/kt_songs.db", "data/_backup/kt_songs.db",
                 "updates/KaraokeTool_v1.0.1.zip", "beheer/n.md",
                 "nakijken/scripts/s.py", "archief/old.zip", "tests/t.py",
                 "big.bin"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
    monkeypatch.setattr(relay, "RELEASE_FILE_MAX", 10)
    (root / "big.bin").write_bytes(b"0" * 11)
    names = set(zipfile.ZipFile(io.BytesIO(relay.release_zip(root)))
                .namelist())
    assert names == {"KaraokeTool/modules/a.py", "KaraokeTool/tools/helper.py",
                     "KaraokeTool/helper/x.bat"}
