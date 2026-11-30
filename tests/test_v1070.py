"""v1.0.70: the memory watch that measures on Windows too, rounds of the
CD tests in portions, lyrics looked up without version tags, and clean
versions spelled as the lyrics."""
from __future__ import annotations

import inspect
from pathlib import Path

from modules import cdg_text, cdg_truth, memory_watch


def test_the_memory_of_python_objects_is_told_apart() -> None:
    import tracemalloc

    tracemalloc.start(1)
    try:
        assert memory_watch.traced_mb() is not None
    finally:
        tracemalloc.stop()
    assert memory_watch.traced_mb() is None
    assert memory_watch.TRACE_FROM_MB <= 1024.0


def test_the_windows_measure_has_its_types() -> None:
    source = inspect.getsource(memory_watch._windows_private_mb)
    assert "argtypes" in source and "restype" in source


def test_lyrics_are_looked_up_without_version_tags() -> None:
    cases = {
        "SF362-01 - Mike Posner - I Took A Pill In Ibiza (Seeb Remix)":
            ("Mike Posner", "I Took A Pill In Ibiza"),
        "SF306-02 - Nicki Minaj - Super Bass (Clean Version)":
            ("Nicki Minaj", "Super Bass"),
        "SF315-18 - Engelbert Humperdinck (Eurovision 2012) - Love Will "
        "Set You Free": ("Engelbert Humperdinck", "Love Will Set You Free"),
        "SF278-13 - A.R. Rahman - Jai Ho (You Are My Destiny)":
            ("A.R. Rahman", "Jai Ho (You Are My Destiny)"),
    }
    for stem, wanted in cases.items():
        assert cdg_truth.search_names(Path(stem + ".cdg")) == wanted
    assert cdg_truth.is_clean(Path("X - Y - Z (Clean Ver).cdg"))
    assert not cdg_truth.is_clean(Path("X - Y - Cleaning Up.cdg"))


def _song(words):
    return {"lines": [{"start": 0.0, "end": 2.0, "singer": "",
                       "words": [{"text": w, "start": n * 0.3,
                                  "end": n * 0.3 + 0.2, "conf": 95.0}
                                 for n, w in enumerate(words)]}]}


def test_a_clean_version_takes_the_words_of_the_lyrics() -> None:
    lyrics = ["what the hell is going on tonight my friend"]
    plain = _song("what the darn is going on tonight my friend".split())
    cdg_text.compare(plain, lyrics)
    assert plain["lines"][0]["words"][2]["text"] == "darn"
    clean = _song("what the darn is going on tonight my friend".split())
    numbers = cdg_text.compare(clean, lyrics, clean=True)
    assert clean["lines"][0]["words"][2]["text"] == "hell"
    assert clean["lines"][0]["words"][2]["read"] == "darn"
    assert numbers["match"] == 1
    assert "clean" in cdg_text.COLUMNS


def test_the_cd_tests_hand_out_rounds_in_portions() -> None:
    from modules import cdg_survey, cdg_videos

    for module in (cdg_survey, cdg_videos):
        source = inspect.getsource(module.run)
        assert 'portion["out"] + len(out) - portion["in"] < AHEAD' in source
        assert 'portion["in"] += 1' in source


def test_the_start_installs_the_text_reader_once_more() -> None:
    import importlib.util

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "kt_setup_check", root / "tools" / "setup_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.SETUP_LEVEL >= 3
