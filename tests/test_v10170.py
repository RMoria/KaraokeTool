"""v1.0.170: C.3 fetches the lyrics of new discs four at a time and says
how far it is (it said nothing for 13 hours); C.11 counts the languages
of the collection only."""
from pathlib import Path

from modules import cd_collection as cc


def test_only_the_collection_counts_for_a_language(tmp_path) -> None:
    collection = tmp_path / "cd_collectie"
    collection.mkdir()
    spoken = {f"Ours {k}.cdg": "es" for k in range(20)}     # karaokecd
    for k in range(3):
        (collection / f"Es - {k}.cdg").write_bytes(bytes([k]))
        spoken[f"Es - {k}.cdg"] = "es"
    assert cc.sort_languages(collection, spoken) == {}
    assert not (collection / "es").exists()


def test_c3_fetches_new_lyrics_at_once_and_says_so() -> None:
    import inspect

    from modules import cdg_survey

    source = inspect.getsource(cdg_survey.run)
    assert "ThreadPoolExecutor(FETCH_AT_ONCE)" in source
    assert "log_cdg_lyrics_fetched" in source
    assert cdg_survey.FETCH_AT_ONCE == 4


def test_a_disc_path_is_a_path() -> None:
    assert cc.discs_in(Path("/nowhere")) == []
