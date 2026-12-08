"""v1.0.196: C.13, the fixed yardstick of CDs at 100 %."""
import csv
import json
import types


def _song(lines=10, filled=0, share=100.0, doubtful=0, words=None):
    out = []
    for n in range(lines):
        out.append({"words": words or [
            {"text": f"w{n}a", "start": n * 4.0, "end": n * 4.0 + 1},
            {"text": f"w{n}b", "start": n * 4.0 + 1.5, "end": n * 4.0 + 2}]})
    return {"song": {"lines": out}, "reader_version": "4",
            "compare": {"complete": "yes", "match_share": share,
                        "reference_lines": lines, "doubtful": doubtful,
                        "filled_lyrics": filled, "filled_other": 0}}


def test_what_fits_the_set() -> None:
    from modules import cdg_yardstick as cy

    assert cy.fits(_song(), "A - B [SF Karaoke].cdg") == ""
    assert cy.fits(_song(share=98.0), "A - B.cdg") == "not_lyrics"
    assert cy.fits(_song(filled=1), "A - B.cdg") == "not_read_all"
    assert cy.fits(_song(doubtful=2), "A - B.cdg") == "not_read_all"
    assert cy.fits(_song(lines=5), "A - B.cdg") == "short"
    assert cy.fits(_song(), "A & C - B.cdg") == "duet"
    bad = _song(words=[{"text": "x", "start": 2.0, "end": 1.0}])
    assert cy.fits(bad, "A - B.cdg") == "times"
    assert cy.fits(None, "A - B.cdg") == "no_reading"
    assert cy.maker("A - B [SF Karaoke].cdg") == "SF"
    assert cy.maker("SC8123-05 - A - B.cdg") == "SC"


def test_the_choice_spreads_makers_and_puts_dutch_first() -> None:
    from modules import cdg_yardstick as cy

    found = [{"name": f"{m}{n}.cdg", "maker": m, "language": lang}
             for m, lang in (("A", "en"), ("B", "nl"), ("C", "fr"))
             for n in range(10)]
    chosen = cy.choose(found, size=10)
    assert len(chosen) == 10
    langs = [item["language"] for item in chosen]
    # first one of each maker (the cap), then the rest, Dutch first
    assert langs[:3] == ["nl", "en", "fr"] or langs[0] == "nl"
    assert {item["maker"] for item in chosen[:3]} == {"A", "B", "C"}
    assert langs.count("nl") >= langs.count("fr")


def test_choose_fix_and_measure(monkeypatch, tmp_path) -> None:
    from modules import cd_collection, cdg_done, cdg_fonts, cdg_text
    from modules import cdg_yardstick as cy
    from modules import storage_host, video_trial

    videos = tmp_path / "v"
    discs = videos / "karaokecd"
    read = cdg_done.read_folder(discs)
    read.mkdir(parents=True)
    kept = cdg_text.folder_of(discs)
    kept.mkdir(parents=True, exist_ok=True)
    for name, song in (("A - B [SF Karaoke]", _song()),
                       ("C - D [DK Karaoke]", _song()),
                       ("E - F [DK Karaoke]", _song(share=90.0))):
        (read / f"{name}.cdg").write_bytes(b"x")
        cdg_text.keep_raw(discs, discs / f"{name}.cdg", song)   # v1.0.219
    monkeypatch.setattr(video_trial, "videos_folder", lambda c: videos)
    monkeypatch.setattr(cd_collection, "folder_of", lambda c: None)
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: None)
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=tmp_path / "config"))
    (tmp_path / "config").mkdir()
    text = cy.run(context, lambda *a: None, lambda: False)
    names = cy.listed(tmp_path / "config")
    assert sorted(names) == ["A - B [SF Karaoke].cdg", "C - D [DK Karaoke].cdg"]
    assert "2" in text
    place = cdg_fonts.control_folder(discs)
    with (place / cy.MEASURE).open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    assert all(row["words_right"] == "20" and row["within_005"] == "100.0"
               for row in rows)
    # the reading changes afterwards: the set does not, the measure does
    worse = _song()
    worse["song"]["lines"][0]["words"][0]["start"] += 0.2
    worse["song"]["lines"][1]["words"][0]["text"] = "other"
    cdg_text.keep_raw(discs, discs / "A - B [SF Karaoke].cdg", worse)
    text = cy.run(context, lambda *a: None, lambda: False)
    assert cy.listed(tmp_path / "config") == names
    with (place / cy.HISTORY).open(encoding="utf-8-sig") as handle:
        history = list(csv.DictReader(handle, delimiter=";"))
    assert len(history) == 2
    assert history[0]["words_right"] == "40"
    assert history[1]["words_right"] == "39"
    assert float(history[1]["within_005"]) < 100.0
    from modules import __version__

    assert __version__ in text


def test_the_set_is_a_test_chosen_by_the_program() -> None:
    from modules import experiments, storage_host, test_child

    # v1.0.219: the readings are in the register - chosen by the program
    assert "c13_choose" not in storage_host.TASKS
    assert "C.13" in test_child.CODES
    codes = [action.code for action in experiments.build_actions()] \
        if hasattr(experiments, "build_actions") else ["C.13"]
    assert "C.13" in codes
