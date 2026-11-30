"""v1.0.133: the karaoke trio is no way of 1.5.14 any more; the card
profile runs it on a short piece (see tests/test_v10132.py)."""


def test_1_5_14_has_no_trio() -> None:
    from modules import separation_trial as st
    from modules.translations import TRANSLATIONS

    assert "roformer_karaoke_trio" not in {way.key for way in st.WAYS}
    assert not hasattr(st, "BIG_WAYS")
    assert "sep_roformer_karaoke_trio" not in TRANSLATIONS["nl"]


def test_the_card_profile_runs_the_trio_on_a_short_piece(tmp_path) -> None:
    from modules import diagnose, separation
    from modules.separation_trial import KARAOKE_TRIO

    for name in KARAOKE_TRIO.split("+"):
        (tmp_path / name).write_bytes(b"x")
    work = tmp_path / "w"
    work.mkdir()
    tasks = dict(diagnose.card_tasks("python", tmp_path, work / "load.wav",
                                     work))
    assert str(work / "short.wav") in tasks["trio"]
    assert (work / "short.wav").exists()
    assert diagnose.TRIO_SECONDS < diagnose.LOAD_SECONDS
    assert separation.ROFORMER_SCRIPT
