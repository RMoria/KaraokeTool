"""v1.0.318: a side part moved into the helper's folder is found where it
is now; M.17's task takes its arguments as the storage's tasks give them."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_murmel_found_where_it_is(tmp_path) -> None:
    from modules import murmel_trial

    root = tmp_path / murmel_trial.PACKAGE_FOLDER      # v1.0.320
    root.mkdir()
    (root / "installed.json").write_text(json.dumps(
        {"deps": "C:/old/KaraokeToolMurmel/deps", "size_mb": 1,
         "wanted": [murmel_trial.PACKAGE]}))
    found = murmel_trial.ensure_installed(tmp_path)
    assert found["deps"] == str(root / "deps")
    assert found["size_mb"] == 1


def test_side_part_found_where_it_is(tmp_path, monkeypatch) -> None:
    from modules import side_install

    root = tmp_path / "X"
    root.mkdir()
    (root / "installed.json").write_text(json.dumps(
        {"deps": "C:/old/X/deps", "wanted": ["a"]}))
    found = side_install._ensure(root, ["a"], frozenset(), "", ())
    assert found["deps"] == str(root / "deps")


def test_parts_check_takes_keywords(tmp_path, monkeypatch) -> None:
    from modules import helper_parts as hp

    monkeypatch.setattr(hp, "_ffmpeg", lambda work: {"ok": True})
    monkeypatch.setattr(hp, "_murmel_access", lambda repo: {"ok": True})
    monkeypatch.setattr(hp, "_side", lambda *a: {"ok": None})
    args = {"shares": [str(tmp_path)]}
    assert hp.check(**args)["parts"][f"share {tmp_path}"]["ok"]
