"""v1.0.126: 100 % only against lyrics and without a word where the lyrics
have another; a KaraFun video at 100 % kept beside its text
(see tests/test_v10125.py)."""


def test_a_word_where_the_lyrics_have_another_is_not_confirmed() -> None:
    from modules import cdg_survey, text_check

    assert text_check.differing(["sit", "che", "river"],
                                ["sit", "the", "river"]) == [(1, "the")]
    assert text_check.differing(["goin", "im"], ["going", "i'm"]) == []
    words = [{"text": w, "exact": True, "confirmed": "lexicon"}
             for w in ("sit", "che", "river")]
    found = cdg_survey.mark_short_words({"lines": [{"words": words}]},
                                        ["sit the river"])
    assert found["differs"] == 1 and words[1]["differs"] == "the"
    assert "confirmed" not in words[1] and words[0]["confirmed"]


def test_k1_is_complete_only_against_lyrics() -> None:
    import inspect

    from modules import karafun_check

    source = inspect.getsource(karafun_check.check)
    assert "reference_lines and covered_enough" in source
    assert "text_check.differing(" in source


def test_a_video_at_100_stays_beside_its_text(tmp_path, monkeypatch) -> None:
    from modules import karafun_check as kc

    videos = tmp_path / "karaokevideo"
    (videos / "karafun").mkdir(parents=True)
    video = videos / "karafun" / "A - B.mp4"
    video.write_bytes(b"x")
    monkeypatch.setattr(kc, "video_facts", lambda path: {"height": 720})
    kc.remember_and_keep(videos, video, "A - B", "A - B.m4a")
    assert (kc.read_folder(videos) / "A - B.mp4").exists()
    assert not video.exists()
    assert kc.read_ledger(videos)["A - B"]["sound"] == "A - B.m4a"
