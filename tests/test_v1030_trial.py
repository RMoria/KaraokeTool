"""v1.0.30: the trial of the video reader - which project a video belongs
to, how a reading is compared with the real text, and the whole run."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from modules import lyrics_fetch as lf
from modules import video_lyrics as vl
from modules import video_trial as vt

TAGS = {
    "Track_A":
        "Gus Meadows & Vagabonds - Railway Line (Clatter Clatter) "
        "(Audio Only)",
    "Track_B": "give me a moment lyrics",
    "Track_C": "Unbeatable - Some Singer - Official Audio HD",
    "Track_D": "Old Band - Rolling fast",
    "Track_E": "SINGER - Free of wanting [Official Video]",
    "Track_F": "Famous Crooner - Prison Dance (Official Audio)",
    "Track_G": "",
}


def _projects(tmp_path: Path) -> Path:
    root = tmp_path / "input"
    for name in TAGS:
        folder = root / name
        folder.mkdir(parents=True)
        (folder / "original.mp3").write_bytes(b"x")
    return root


def _tag(path: Path) -> str:
    return TAGS[path.parent.name]


def _videos(tmp_path: Path, names: list[str]) -> list[Path]:
    folder = tmp_path / "videos"
    folder.mkdir(exist_ok=True)
    out = []
    for name in names:
        path = folder / name
        path.write_bytes(b"x")
        out.append(path)
    return out


def test_projects_carry_the_title_and_artist_of_their_original(
        tmp_path: Path) -> None:
    known = {p.name: p for p in vt.projects(_projects(tmp_path), _tag)}
    assert known["Track_A"].artist == "Gus Meadows & Vagabonds"
    assert known["Track_A"].title == "Railway Line (Clatter Clatter)"
    assert known["Track_B"].artist == ""
    assert known["Track_G"].title == ""


def test_videos_find_their_project(tmp_path: Path) -> None:
    known = vt.projects(_projects(tmp_path), _tag)
    videos = _videos(tmp_path, [
        "Railway Line (Known from Gus Meadows & Vagabonds).mp4",
        "Karaoke HD Give me a moment Some Singer (orchestra with "
        "backing vocals).mp4",
        "Karaoke Unbeatable - Some Singer.mp4",
        "Karaoke - Rolling fast - Old Band (without vocals!) incl. "
        "lyrics.mp4",
        "SINGER - Free Of Wanting (Lyrics).mp4",
        "Rapper - Paradise Lost (Lyrics) ft. Guest.mp4",
    ])
    found = {m.video.name: m for m in vt.match_videos(videos, known)}
    assert found[videos[0].name].project == "Track_A"
    assert found[videos[1].name].project == "Track_B"
    assert found[videos[2].name].project == "Track_C"
    assert found[videos[3].name].project == "Track_D"
    assert found[videos[4].name].project == "Track_E"
    lost = found[videos[5].name]
    assert lost.project is None and lost.note
    # the song is still looked up, with what the name of the video says
    assert "paradise" in lost.title.lower()


def test_two_projects_that_do_equally_well_are_not_guessed(
        tmp_path: Path) -> None:
    known = [vt.Project("a", "", "Lied R and summer"),
             vt.Project("b", "", "Lied R and summer")]
    video = _videos(tmp_path, ["Lied R and summer.mp4"])
    match = vt.match_videos(video, known)[0]
    assert match.project is None and "video_matches" in match.note


def test_the_owner_can_say_which_project_a_video_is(tmp_path: Path) -> None:
    known = vt.projects(_projects(tmp_path), _tag)
    video = _videos(tmp_path, ["Just a name.mp4"])
    overrides = {"Just a name.mp4": {"project": "Track_D"}}
    match = vt.match_videos(video, known, overrides)[0]
    assert match.project == "Track_D"
    assert match.title == "Rolling fast" and match.artist == "Old Band"
    (video[0].parent / vt.OVERRIDES).write_text(
        json.dumps(overrides), encoding="utf-8")
    assert vt.load_overrides(video[0].parent) == overrides
    assert vt.load_overrides(tmp_path / "nowhere") == {}


REFERENCE = lf.Reference("Band", "Long Track", [
    "Clatter clatter clatter clatter", "Clatter clatter oh oh", "",
    "Miles of track are rushing under me", "I am on my way to you",
    "Because I am mad about you", "Left early in the morning"])


def _read(texts: list[str], *, timed: bool = False) -> vl.VideoLyrics:
    lines = []
    for number, text in enumerate(texts):
        words = ([vl.WordTime(w, number + i * 0.2, number + i * 0.2 + 0.1)
                  for i, w in enumerate(text.split())] if timed else [])
        lines.append(vl.LyricLine(text, number * 3.0, number * 3.0 + 2.0,
                                  "front" if timed else "line", words))
    return vl.VideoLyrics("v.mp4", 30.0, lines)


def test_a_good_reading_scores_high() -> None:
    read = _read([line for line in REFERENCE.lines if line], timed=True)
    got = vt.compare(read, REFERENCE)
    assert got.coverage == 1.0 and got.precision == 1.0
    assert got.word_error_rate == pytest.approx(0.0)
    assert got.timed_share == 1.0 and got.out_of_order == 0


def test_noise_and_missing_lines_show() -> None:
    read = _read(["Clatter clatter clatter clatter", "www.karaoke.example",
                  "I am on my way to you", "A line that is not in it",
                  "Miles of track are rushing under me"])
    got = vt.compare(read, REFERENCE)
    assert got.reference_lines == 6 and got.lines_read == 5
    assert got.covered == 3 and got.real == 3
    assert got.coverage == pytest.approx(0.5)
    assert got.precision == pytest.approx(0.6)
    assert got.word_error_rate > 0.3
    assert got.timed_share == 0.0
    # "I am on my way" came before "Miles of track", earlier in the song
    assert got.out_of_order == 1


def test_lines_in_the_wrong_order_are_counted() -> None:
    lines = [line for line in REFERENCE.lines if line]
    read = _read(list(reversed(lines)))
    assert vt.compare(read, REFERENCE).out_of_order >= 2


def test_nothing_to_compare_with_is_zero_not_a_crash() -> None:
    empty = lf.Reference("", "", [])
    got = vt.compare(_read(["a b c"]), empty)
    assert got.coverage == 0.0 and got.precision == 0.0
    assert vt.compare(vl.VideoLyrics("v", 1.0), REFERENCE).lines_read == 0


needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg is not installed here")


@needs_ffmpeg
def test_a_trial_runs_from_video_to_report(tmp_path: Path) -> None:
    # v1.0.46 (B735): its pages are those of the private site readers
    from modules import plugins

    if not plugins.installed():
        import pytest

        pytest.skip("private parts not installed")
    import tests.test_v1030_video as drawn

    projects = _projects(tmp_path)
    folder = tmp_path / "videos"
    folder.mkdir()
    frames = drawn._frames(drawn.TEXT, end=8.0)
    video = drawn._video(tmp_path, frames)
    target = folder / "Karaoke HD Give me a moment Some Singer.mp4"
    shutil.move(str(video), str(target))
    reading = vl.Reading(drawn.TEXT, drawn.BOX, 0.9)
    ocr = drawn._readings({n: [reading] for n in range(1, 6)})
    song = ["Sing a song for me", "Take some time for me",
            "Every hour of the day", "I keep thinking of your smile",
            "Only you make me glad", "Sing a song for me"]
    pages = {
        "songteksten.net/search": "<a href='/lyric/1/2/some-singer/"
                                  "give-me-a-moment.html'>Give me a "
                                  "moment - Some Singer</a>",
        "songteksten.net/lyric": "<div>" + "<br>".join(song) + "</div>",
    }

    def fetch(url: str) -> str:
        for key, page in pages.items():
            if key in url:
                return page
        raise lf.FetchError(url)

    said: list[str] = []
    saved = tmp_path / "logs" / "trial.json"
    results = vt.run_trial(folder, projects, ocr=ocr, fetch=fetch,
                           cache=tmp_path / "read", pause=lambda s: None,
                           reference_cache=tmp_path / "refs",
                           say=said.append, save_to=saved, tag_title=_tag)
    assert len(results) == 1
    result = results[0]
    assert result.project == "Track_B"
    assert result.kind == "front"
    assert result.comparison.lines_read == 1
    assert result.comparison.real == 1
    assert result.comparison.covered == 2   # the line is in the song twice
    assert saved.exists()
    data = json.loads(saved.read_text(encoding="utf-8"))
    assert data[0]["kind"] == "front" and data[0]["project"]
    assert "front" in vt.report(results)
    assert any("1" in line for line in said)
    # the second time the text reader is not asked again
    again = vt.run_trial(folder, projects, ocr=lambda picture: 1 / 0,
                         fetch=fetch, cache=tmp_path / "read",
                         pause=lambda s: None,
                         reference_cache=tmp_path / "refs", tag_title=_tag)
    assert again[0].kind == "front"
    # only the videos that are asked for
    assert vt.run_trial(folder, projects, only="zzz", tag_title=_tag,
                        fetch=fetch, reference_cache=tmp_path / "refs") == []


@needs_ffmpeg
def test_without_text_from_the_sites_the_video_is_still_read(
        tmp_path: Path) -> None:
    import tests.test_v1030_video as drawn

    projects = _projects(tmp_path)
    folder = tmp_path / "videos"
    folder.mkdir()
    video = drawn._video(tmp_path, drawn._frames(drawn.TEXT, end=8.0))
    shutil.move(str(video), str(folder / "Unknown song.mp4"))
    reading = vl.Reading(drawn.TEXT, drawn.BOX, 0.9)
    ocr = drawn._readings({n: [reading] for n in range(1, 6)})

    def fetch(url: str) -> str:
        raise lf.FetchError(url)

    results = vt.run_trial(folder, projects, ocr=ocr, fetch=fetch,
                           cache=tmp_path / "read", tag_title=_tag,
                           pause=lambda s: None,
                           reference_cache=tmp_path / "refs")
    assert results[0].kind == "front"
    assert results[0].reference is None
    assert "video_trial_no_reference" not in results[0].note
    assert results[0].note


def test_a_missing_text_reader_stops_the_trial(tmp_path: Path,
                                               monkeypatch) -> None:
    folder = tmp_path / "videos"
    folder.mkdir()
    (folder / "x.mp4").write_bytes(b"x")
    (tmp_path / "input").mkdir()

    def refuse(*args, **kwargs):
        raise vl.OcrUnavailable("no reader")

    monkeypatch.setattr(vt.video_lyrics, "read_video", refuse)
    monkeypatch.setattr(vt.lyrics_fetch, "fetch_reference",
                        lambda *a, **k: None)
    with pytest.raises(vl.OcrUnavailable):
        vt.run_trial(folder, tmp_path / "input")


def test_the_report_is_a_table() -> None:
    result = vt.VideoResult("a.mp4", "Proj", "A", "T", "front",
                            comparison=vt.Comparison(
                                reference_lines=10, lines_read=12, covered=9,
                                real=10, words_timed=30, words_total=40),
                            note="note this")
    text = vt.report([result])
    assert "a.mp4" in text and "90%" in text and "Proj" in text
    assert "note this" in text
    assert text.splitlines()[0].count("|") == 6
