"""v1.0.171: K.11, a trial of film subtitles for their songs (the owner:
Bare Necessities and Cruella De Vil) - OpenSubtitles, held against our
CD; nothing changes."""
import importlib
import io
import json

import pytest


def _fs():
    import os

    if os.environ.get("KT_NO_PRIVATE"):
        pytest.skip("no private parts")
    try:
        return importlib.import_module("private.karafun_download.film_subs")
    except ImportError:
        pytest.skip("no private parts")


SRT = """1
00:01:00,000 --> 00:01:02,000
Something else is said here

2
00:30:00,000 --> 00:30:02,500
<i>Look for the simple things</i>

3
00:30:03,000 --> 00:30:05,000
forget about your worry

4
00:30:06,000 --> 00:30:08,000
we go along together
"""


def test_cues_and_the_stretch_of_the_song() -> None:
    fs = _fs()
    found = fs.cues(SRT)
    assert len(found) == 4 and found[1][2] == "Look for the simple things"
    assert found[1][0] == 1800.0 and found[1][1] == 1802.5
    part = fs.song_stretch(found, ["Look for the simple things",
                                   "forget about your worry and your strife",
                                   "a line not in the film"])
    assert part["cues"] == 2 and part["covered"] == 2 and part["lines"] == 3
    assert part["from"] == 1800.0 and part["to"] == 1805.0


def test_the_client_never_logs_a_secret_and_says_why(monkeypatch) -> None:
    fs = _fs()
    asked = []

    class Answer(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(request, timeout=0):
        asked.append(request)
        if request.full_url.endswith("login"):
            return Answer(json.dumps({"token": "abc"}).encode())
        if "/subtitles?" in request.full_url:
            return Answer(json.dumps({"data": [{"attributes": {
                "language": "nl", "files": [{"file_id": 7}]}}]}).encode())
        if request.full_url.endswith("download"):
            return Answer(json.dumps({"link": "https://x/y.srt"}).encode())
        return Answer(SRT.encode("utf-8"))

    client = fs.Client({"api_key": "k", "username": "u",
                        "password": 'a"b'}, opener=opener)
    client.login()
    assert json.loads(asked[0].data)["password"] == 'a"b'
    assert client.search_film("The Jungle Book", 1967, "nl")[0]["files"][
        0]["file_id"] == 7
    assert "year=1967" in asked[1].full_url and "languages=nl" in \
        asked[1].full_url
    assert asked[1].headers["Authorization"] == "Bearer abc"
    assert "simple things" in client.download(7)


def test_k11_needs_a_key(tmp_path) -> None:
    import types

    fs = _fs()
    (tmp_path / fs.CONFIG).write_text(json.dumps({"api_key": "HIER_X"}),
                                      encoding="utf-8")
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=tmp_path, logs_dir=tmp_path))
    assert "K.11" in fs.run(context, lambda *a: None, lambda: False)


def test_the_dutch_copy_takes_the_dutch_title_when_known(tmp_path) -> None:
    fs = _fs()
    (tmp_path / fs.TITLES).write_text(
        "# English = Dutch\nCruella De Vil = Cruella de Vil\n",
        encoding="utf-8")
    titles = fs.dutch_titles(tmp_path)
    assert fs.dutch_name("Jungle Book - The Bare Necessities", titles) == \
        "Jungle Book - Als je van beren leren kan"
    assert fs.dutch_name("101 Dalmatians - Cruella De Vil [Disney Karaoke]",
                         titles) == "101 Dalmatians - Cruella de Vil"
    assert fs.dutch_name("Film - Unknown Song", titles) == \
        "Film - Unknown Song (Nederlands)"


def test_the_copy_has_the_sound_the_lines_and_never_overwrites(
        tmp_path) -> None:
    fs = _fs()
    discs = tmp_path / "karaokecd"
    discs.mkdir()
    (discs / "Jungle Book - The Bare Necessities.mp3").write_bytes(b"mp3")
    song = {"name": "Jungle Book - The Bare Necessities", "kind": "cd"}
    made = fs.make_copy(tmp_path, song,
                        "Jungle Book - Als je van beren leren kan",
                        ["regel een", "regel twee"], {"film": "x"})
    assert made.read_text(encoding="utf-8") == "regel een\nregel twee\n"
    assert (made.with_suffix(".mp3")).read_bytes() == b"mp3"
    assert json.loads(made.with_suffix(".json").read_text(
        encoding="utf-8"))["disc"] == "Jungle Book - The Bare Necessities"
    assert fs.make_copy(tmp_path, song,
                        "Jungle Book - Als je van beren leren kan",
                        ["anders"], {}) is None
    # v1.0.337: times are added to the same lines, never to other ones
    times = [{"text": "regel een", "start": 1.0, "end": 2.0, "words": []}]
    assert fs.make_copy(tmp_path, song, made.stem, ["anders"], {},
                        times) is None
    assert fs.make_copy(tmp_path, song, made.stem,
                        ["regel een", "regel twee"], {}, times) == made
    assert json.loads(made.with_name(made.stem + ".timing.json").read_text(
        encoding="utf-8"))["lines"] == times


def test_the_settings_keep_a_password_with_a_quote(tmp_path) -> None:
    import types

    from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton

    fs = _fs()
    QApplication.instance() or QApplication([])
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=tmp_path))
    group = fs.build_group(None, context)
    edits = group.findChildren(QLineEdit)
    edits[0].setText("key")
    edits[2].setText('pa"ss')
    group.findChildren(QPushButton)[0].click()
    saved = json.loads((tmp_path / fs.CONFIG).read_text(encoding="utf-8"))
    assert saved["api_key"] == "key" and saved["password"] == 'pa"ss'
    assert edits[0].echoMode() == QLineEdit.EchoMode.Password


def test_our_disney_songs_are_found_by_their_film() -> None:
    fs = _fs()
    assert fs.film_of("Jungle Book - The Bare Necessities") == (
        "The Jungle Book", 1967)
    assert fs.film_of("Little Mermaid, The - Part of Your World") == (
        "The Little Mermaid", 1989)
    assert fs.film_of("Lion King (1994 film) (Carmen Twillie & Lebo M.), "
                      "The - Circle of Life") == ("The Lion King", 1994)
    assert fs.film_of("Lion King 2 (Lebo M.), The - He Lives in You") == (
        "The Lion King II: Simba's Pride", 1998)
    assert fs.film_of("Frozen 2 - Show Yourself") == ("Frozen II", 2019)
    assert fs.film_of("Frozen - Let it Go") == ("Frozen", 2013)
    assert fs.film_of("Madonna - Frozen") is None
    assert fs.film_of("Aladdin (2019 film) (Will Smith) - Prince Ali") is None
    assert fs.film_of("Aladdin (musical) - Prince Ali") is None
    assert fs.film_of("101 Dalmatians (1996 film) (Dr. John) - Cruella De "
                      "Vil") is None
    assert fs.film_of("Cars, The - Drive") is None           # the band
    assert fs.film_of("Cars (John Mayer) - Route 66") == ("Cars", 2006)


def test_a_dutch_spoken_subtitle_comes_first() -> None:
    fs = _fs()
    items = [{"release": "Jungle.Book.1967.DVDRip", "download_count": 900},
             {"release": "Jungle Boek NL audio", "download_count": 3},
             {"release": "x", "hearing_impaired": True, "download_count": 5}]
    assert [i["release"] for i in sorted(items, key=fs._dubbed_first)] == [
        "Jungle Boek NL audio", "x", "Jungle.Book.1967.DVDRip"]


def test_k11_plans_its_next_run_and_learns_the_day(tmp_path) -> None:
    fs = _fs()
    plan = fs.keep_plan(tmp_path, 12, True, 30, 0, now=1000.0)
    # v1.0.311: the next 02:00 (the owner: downloads at night)
    import time

    assert time.localtime(plan["next"]).tm_hour == 2
    assert 1000.0 < plan["next"] <= 1000.0 + 86400 + 60
    assert plan["per_day"] == 12
    plan = fs.keep_plan(tmp_path, 3, False, 0, 17, now=2000.0)
    assert plan["next"] is None and plan["per_day"] == 12
    at = fs.keep_plan(tmp_path, 20, True, 5, 0, now=3000.0)["next"]
    commands = tmp_path / "commands"
    assert not fs.due(tmp_path, commands, now=at - 60)
    assert fs.due(tmp_path, commands, now=at + 1)
    assert json.loads((commands / "start.json").read_text())["tests"] == [
        "K.11"]
    assert fs.load_plan(tmp_path)["per_day"] == 20
    assert not fs.due(tmp_path, commands, now=at + 4000)
    # v1.0.337: asked, but it never ran: asked again (once the program took
    # the first)
    (commands / "start.json").unlink()
    assert not fs.due(tmp_path, commands, now=at + 4000)
    assert fs.due(tmp_path, commands, now=at + 2 + fs.ASK_AGAIN_S)


def test_our_disney_songs_come_from_the_register(monkeypatch) -> None:
    from modules import song_store

    fs = _fs()
    kept = {"karaokecd": {"Frozen - Let It Go.cdg", "ABBA - SOS.cdg"},
            "karafun": {"Moana - How Far I'll Go.mp4"}}
    monkeypatch.setattr(song_store, "names",
                        lambda place: kept.get(place, set()))
    found = fs.our_songs()
    assert {song["name"] for songs in found.values() for song in songs} == {
        "Frozen - Let It Go", "Moana - How Far I'll Go"}
    monkeypatch.setattr(song_store, "get", lambda place, name: {"lines": [
        {"words": [{"text": "Let", "start": 2.0}, {"text": "it"}]},
        {"words": []}]})
    assert fs._lines(found[("Frozen", 2013)][0]) == [(2.0, "Let it")]


def test_the_subtitle_with_the_sung_titles_comes_first() -> None:
    fs = _fs()
    items = [{"file": "a", "cues": [(1, 2, "Hoe ver ik zal gaan")]},
             {"file": "b", "cues": [(1, 2, "Ver van hier,"),
                                    (3, 4, "ver van hier!")]}]
    assert [i["file"] for i in fs.best_dutch(items, ["Ver van hier"])] == [
        "b", "a"]
    assert [i["file"] for i in fs.best_dutch(items, [])] == ["a", "b"]


def test_dutch_lines_get_the_times_of_our_karaoke() -> None:
    fs = _fs()
    words = ["look for the simple things", "forget about your worry",
             "we go along together", "nothing here to hold me back",
             "every morning brings a song", "under trees we sleep all day",
             "honey from the highest branch", "laughing at the falling rain"]
    english = [(1800.0 + 4 * n, 1803.0 + 4 * n, text)
               for n, text in enumerate(words)]
    ours = [(12.0 + 4 * n, text) for n, text in enumerate(words)]
    fitted = fs.film_to_ours(english, ours)
    made = fs.timed_dutch([(1804.0, 1807.0, "vergeet je zorgen maar")],
                          fitted)
    assert made[0]["start"] == pytest.approx(16.0, abs=0.1)
    assert made[0]["end"] == pytest.approx(19.0, abs=0.1)
    assert [w["text"] for w in made[0]["words"]] == [
        "vergeet", "je", "zorgen", "maar"]
    assert fs.film_to_ours(english[:3], ours) is None
    assert fs.timed_dutch([(1.0, 2.0, "x")], None) == []


def test_copies_get_the_dutch_title_found_since(tmp_path) -> None:
    fs = _fs()
    folder = tmp_path / "vertaald"
    folder.mkdir()
    for stem, disc in (("Frozen - Let It Go (Nederlands)",
                        "Frozen - Let It Go [SF Karaoke]"),
                       ("Film - Onbekend (Nederlands)", "Film - Onbekend")):
        (folder / (stem + ".txt")).write_text("regel", encoding="utf-8")
        (folder / (stem + ".mp3")).write_bytes(b"x")
        (folder / (stem + ".json")).write_text(json.dumps({"disc": disc}),
                                               encoding="utf-8")
    titles = {"let it go": "Laat het los"}
    assert fs.rename_copies(folder, titles) == 1
    assert (folder / "Frozen - Laat het los.mp3").is_file()
    assert (folder / "Film - Onbekend (Nederlands).txt").is_file()
    assert fs.rename_copies(folder, titles) == 0
    # one of that name there already: aside
    (folder / "Frozen - Oud.txt").write_text("x", encoding="utf-8")
    (folder / "Frozen - Oud.json").write_text(json.dumps(
        {"disc": "Frozen - Let It Go"}), encoding="utf-8")
    assert fs.rename_copies(folder, titles) == 1
    assert (tmp_path / "vertaald" / "_to_delete" / "vertaald" /
            "Frozen - Oud.txt").is_file()


def test_the_subtitles_move_out_of_the_logs(tmp_path) -> None:
    fs = _fs()
    old, new = tmp_path / "logs", tmp_path / "data"
    old.mkdir()
    new.mkdir()
    (old / "a.srt").write_text("x", encoding="utf-8")
    assert fs.bring_over(old, new) == 1 and (new / "a.srt").is_file()
    assert fs.bring_over(tmp_path / "none", new) == 0


def _nl():
    import os

    if os.environ.get("KT_NO_PRIVATE"):
        pytest.skip("no private parts")
    return importlib.import_module("private.karafun_download.nl_karaoke")


def test_k12_names_and_chooses_dutch_karaoke_we_lack() -> None:
    nl = _nl()
    from private import karafun_download as kd

    assert nl.name_of("Bloed, Zweet en Tranen - André Hazes | Karaoke "
                      "Version | KaraFun", "KaraFun Nederland")[1] is True
    assert nl.name_of("André Hazes - Zij gelooft in mij (Karaoke versie)",
                      "Zing Mee")[0] == "André Hazes - Zij gelooft in mij"
    assert nl.name_of("André Hazes - Zij gelooft in mij (official)",
                      "x")[0] is None
    assert nl.playlist_id("https://music.youtube.com/playlist?list=PLx1") \
        == "PLx1"
    items = [
        {"id": "a", "title": "Frans Bauer - Heb je even voor mij (Karaoke)",
         "channel": "Zing Mee", "from": "playlist"},
        {"id": "b", "title": "Guus Meeuwis - Brabant (Karaoke)",
         "channel": "Zing Mee", "from": "search: x"},          # channel
        {"id": "c", "title": "Some Band - Some Song (Karaoke)",
         "channel": "Other", "from": "search: x"},             # not Dutch
        {"id": "d", "title": "Snollebollekes - Links rechts (Karaoke) "
         "nederlands", "channel": "Other", "from": "search: x"},
        {"id": "e", "title": "Frans Bauer - Heb je even voor mij (Karaoke)",
         "channel": "Elders", "from": "search: y"}]              # twice
    present = {kd.song_key("Guus Meeuwis - Brabant"): ("other", None)}
    chosen = nl.choose(items, present, {"d"})
    assert [item["id"] for item in chosen] == ["a"]
    chosen = nl.choose(items, {}, set())
    assert [item["id"] for item in chosen] == ["a", "b", "d"]


def test_k12_never_puts_a_video_over_another(tmp_path) -> None:
    nl = _nl()
    (tmp_path / "A - B.mp4").write_bytes(b"old")
    made = tmp_path / "x.mp4"
    made.write_bytes(b"new")
    assert nl.place_other(tmp_path, made, "A - B").name == "A - B (2).mp4"
    assert (tmp_path / "A - B.mp4").read_bytes() == b"old"


# -- v1.0.338: only songs that are in the film ----------------------------

def test_a_band_with_the_name_of_a_film_is_none(tmp_path, monkeypatch
                                                ) -> None:
    from modules import library

    fs = _fs()
    monkeypatch.setattr(library, "_config_dir", lambda: tmp_path)
    assert fs.film_of("Cars - Life is a Highway") == ("Cars", 2006)
    (tmp_path / library.SPLIT).write_text(
        "Cars | Life is a Highway; Route 66 = Cars (film)\n"
        "Cinderella | So This Is Love = Cinderella (film)\n",
        encoding="utf-8")
    assert fs.film_of("Cars - Drive [MH Karaoke]") is None
    assert fs.film_of("Cars (John Mayer) - Route 66") == ("Cars", 2006)
    assert fs.film_of("Cinderella - Nobody's Fool") is None
    assert fs.film_of("Cinderella (1950 film) - Bibbidi-Bobbidi-Boo") == (
        "Cinderella", 1950)
    assert fs.film_of("Frozen Ghost - Dream Come True") is None
    assert fs.film_of("Coco Jamboo - Mr President") is None
    assert fs.film_of("Mary Poppins Returns Ost - A Cover") == (
        "Mary Poppins Returns", 2018)


def test_one_line_found_by_chance_is_no_song() -> None:
    fs = _fs()
    part = {"from": 10.0, "covered": 1, "lines": 51}
    assert not fs.fits_film(part, False) and not fs.fits_film(part, True)
    part["covered"] = 8
    assert fs.fits_film(part, True) and not fs.fits_film(part, False)
    part["covered"] = 20
    assert fs.fits_film(part, False)
    assert not fs.fits_film(dict(part, **{"from": None}), True)


def test_wrong_copies_go_aside(tmp_path) -> None:
    fs = _fs()
    folder = tmp_path / "kt_media" / "karaokevideo" / "vertaald"
    folder.mkdir(parents=True)
    for stem, more in (("Cars - Drive (Nederlands)", {"subtitle": "x"}),
                       ("Moana - Ver van hier", {"subtitle": "x"}),
                       ("Cars - Los (songtekst)", {"lyrics": "x"})):
        (folder / (stem + ".txt")).write_text("regel", encoding="utf-8")
        (folder / (stem + ".mp3")).write_bytes(b"x")
        (folder / (stem + ".json")).write_text(json.dumps(
            dict(more, disc=stem.partition(" (")[0])), encoding="utf-8")
    assert fs.put_wrong_aside(folder, lambda disc: "Cars" in disc) == 1
    aside = tmp_path / "_to_delete" / "vertaald"
    assert sorted(p.name for p in aside.iterdir()) == [
        "Cars - Drive (Nederlands).json", "Cars - Drive (Nederlands).mp3",
        "Cars - Drive (Nederlands).txt"]
    assert len(list(folder.iterdir())) == 6
