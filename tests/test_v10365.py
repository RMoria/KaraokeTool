"""v1.0.365: C.24 - one song, one name: found, looked up, and the files
renamed with everything that goes by their name."""
from __future__ import annotations

import csv
import json
from types import SimpleNamespace

import pytest


def test_version() -> None:
    from modules import __version__

    assert __version__


@pytest.mark.parametrize("one, two, kind", [
    ("Hell's Bells", "Hells Bells", "name"),
    ("The Clapping Song", "Clapping Song", "name"),
    ("Livin' On A Prayer", "Living On A Prayer", "name"),
    ("Twilght", "Twilight", "near"),
    ("Independent Women Part 1", "Independent Women Part 2", ""),
    ("Independent Women Part I", "Independent Women pt1", ""),
    ("Rock And Roll Part 2", "Rock And Roll Part Two", "near"),
    ("Can't Help Falling In Love", "I Can't Help Falling In Love", "near"),
    ("Heartbreak Hotel", "Heartbreak Hotel 2", "")])
def test_nearly_alike(one, two, kind) -> None:
    from modules import song_names as n

    assert n.kind_of_pair(one, two) == kind


def test_the_pairs_and_what_was_read_decide() -> None:
    from modules import song_names as n

    songs = [("a - twilight", "a", "Twilight"), ("a - twilght", "a",
                                                 "Twilght"),
             ("bill haley - rock around the clock", "bill haley",
              "Rock Around The Clock"),
             ("bill hailey - rock around the clock", "bill hailey",
              "Rock Around the Clock"),
             ("b - other", "b", "Something Else")]
    assert {frozenset(pair[:2]) for pair in n.near(songs)} == {
        frozenset(songs[0][:1] + songs[1][:1]),
        frozenset(songs[2][:1] + songs[3][:1])}
    assert n.one_song("near", 0.7) and not n.one_song("near", 0.4)
    assert n.one_song("name", 0.4) and n.one_song("name", None)
    assert not n.one_song("near", None) and not n.one_song("name", 0.1)


def test_musicbrainz_is_asked_for_every_spelling() -> None:
    from modules import song_names as n

    asked = []

    def fetch(url):
        asked.append(url)
        credit = [{"name": "Margaret Durante"}]
        return json.dumps({"recordings": [
            {"title": "Mississippi’s Cryin’", "artist-credit": credit},
            {"title": "Mississippi’s Cryin’", "artist-credit": credit},
            {"title": "Whiskey and Wine", "artist-credit": credit},
            {"title": "Mississippi’s Cryin’", "artist-credit":
             [{"name": "Karaoke Stars"}]}]})
    found = n.ask_musicbrainz([["Durante, Margaret", "Mississippi Cryin'"],
                               ["Margaret Durante", "Mississippi's Crying"]],
                              fetch)
    assert found == [["Margaret Durante", "Mississippi’s Cryin’", 4]]
    assert len(asked) == 2 and "Margaret+Durante" in asked[0]


def test_two_sources_have_to_agree() -> None:
    from modules import song_names as n

    votes = {"musicbrainz": [("Margaret Durante", "Mississippi’s Cryin’", 4)],
             "ours": [("Margaret Durante", "Mississippi's Cryin'", 2),
                      ("Margaret Durante", "Mississippi Cryin'", 1)]}
    found = n.decide(votes)
    assert found["sure"] and found["title"] == "Mississippi's Cryin'"
    assert found["by"] == ["musicbrainz", "ours"]
    # ours do not know: one source is not enough
    votes["ours"] = [("Margaret Durante", "Mississippi Cryin'", 1),
                     ("Margaret Durante", "Mississippi Crying", 1)]
    assert not n.decide(votes)["sure"]
    votes["karafun"] = [("Durante, Margaret", "Mississippi's Cryin'", 1)]
    assert n.decide(votes)["sure"]
    # one against one
    assert not n.decide({"musicbrainz": [("A", "Songbird", 1)],
                         "ours": [("A", "Song Of A Bird", 1)]})["sure"]
    assert n.who("Beatles, The") == n.who("The Beatles") == n.who("Beatles")
    assert n.who("JLS feat. Dev") == n.who("JLS ft Dev")


@pytest.mark.parametrize("stem, new", [
    ("Margaret Durante (with vocals) - Mississippi's Crying",
     "Margaret Durante (with vocals) - Mississippi's Cryin'"),
    ("Durante, Margaret - Mississippi Cryin' [CB Karaoke]",
     "Margaret Durante - Mississippi's Cryin' [CB Karaoke]"),
    ("CB123-04 - Margaret Durante - Mississippi Cryin'(1)",
     "Margaret Durante - Mississippi's Cryin'")])
def test_the_new_name_of_a_file(stem, new) -> None:
    from modules import song_rename as r

    assert r.new_stem(stem, "Margaret Durante", "Mississippi's Cryin'") == new


def test_minidisco_is_turned_round() -> None:
    from modules import song_names as n, song_rename as r

    stem = "Dierentuin \U0001f405 - Minidisco"
    assert n.turned(stem) and n.untidy(stem + ".mp4")
    assert not n.untidy("Minidisco - Superman.mp3")
    assert r.new_stem(stem, "Minidisco", "Dierentuin") == \
        "Minidisco - Dierentuin"
    assert n.tidy('What’s Up? (Live) “x” 1/2: A – B') == \
        "What's Up Live x 1-2 A-B"


def _touch(*paths) -> None:
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(path.name, encoding="utf-8")


def test_on_the_disk_all_or_nothing(tmp_path) -> None:
    from modules import song_rename as r

    media = tmp_path / "kt_media"
    cds = media / "karaokevideo" / "karaokecd"
    asked = media / "nakijken_taak"
    _touch(cds / "a - b.cdg", cds / "a - b.mp3",
           cds / "cdg_text" / "a - b.txt", cds / "a - bc.cdg",
           cds / "c - d.cdg", cds / "c - d.mp3", cds / "C - E.mp3")
    (asked / "open").mkdir(parents=True)
    (asked / "open" / "cd_a - b.json").write_text('{"name": "a - b"}')
    found = r.on_disk([
        {"old": "a - b", "new": "A - B's", "folders": [str(cds)]},
        {"old": "c - d", "new": "C - E", "folders": [str(cds)]},
        {"old": "gone", "new": "x", "folders": [str(cds)]}], str(media))
    assert found == {"done": ["a - b"],
                     "left": {"c - d": "taken", "gone": "gone"}}
    assert (cds / "A - B's.cdg").is_file() and (cds / "A - B's.mp3").is_file()
    assert (cds / "cdg_text" / "A - B's.txt").is_file()
    assert (cds / "a - bc.cdg").is_file() and (cds / "c - d.cdg").is_file()
    assert json.loads((asked / "open" / "cd_A - B's.json").read_text()) == {
        "name": "A - B's"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A register and a storage with one song under three names."""
    from modules import case_rules, library, lyrics_fetch, song_db
    from modules import song_store, storage_host, work_queue

    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(case_rules, "PROGRAM_CONFIG", config)
    monkeypatch.setattr(library, "_config_dir", lambda: config)
    media = tmp_path / "kt_media"
    cds = media / "karaokevideo" / "karaokecd"
    read = media / "karaokecd_read"
    fun = media / "karaokevideo" / "karafun"
    names = ["M D - Mississippi Cryin'", "M D - Mississippi's Crying [CB]"]
    _touch(cds / f"{names[0]}.cdg", cds / f"{names[0]}.mp3",
           cds / f"{names[1]}.cdg", cds / f"{names[1]}.mp3",
           read / f"{names[1]}.cdg", read / f"{names[1]}.mp3",
           read / f"{names[1]}.timing.json",
           fun / "M D - Mississippi Crying.mp4")
    db = library.connect(song_db.path_of(config))
    rows = [[str(path), 5, 1.0, str(path.with_suffix(".mp3")), ""]
            for path in (cds / f"{names[0]}.cdg", cds / f"{names[1]}.cdg",
                         read / f"{names[1]}.cdg")]
    rows.append([str(fun / "M D - Mississippi Crying.mp4"), 9, 1.0, "", ""])
    with db:
        library.put(db, rows)
        library.settle(db)
        for name in names:
            db.execute("INSERT INTO reading (place, name, data) VALUES "
                       "('karaokecd', ?, ?)", (f"{name}.cdg", song_store.pack(
                           {"file": f"{name}.cdg", "song": {"lines": []}})))
        db.execute("INSERT INTO lyrics (cache_key, source, song_key, data) "
                   "VALUES (?, 'reference.json', ?, ?)", (
                       lyrics_fetch.cache_key("M D", "Mississippi Cryin'"),
                       "m d - mississippi cryin", song_store.pack({"x": 1})))
        db.execute("INSERT INTO discs (place, name, size, mtime) VALUES "
                   "('collection', ?, 5, 1.0)", (f"{names[0]}.cdg",))
    (config / "cdg_again.json").write_text(json.dumps(
        [names[0], names[0] + " x"]))
    queue = SimpleNamespace(jobs=tmp_path / "jobs",
                            claimed=tmp_path / "claimed", root=tmp_path / "q")
    queue.jobs.mkdir()
    queue.claimed.mkdir()
    queue.ensure = lambda: queue
    monkeypatch.setattr(work_queue, "queue_for", lambda _c: queue)
    monkeypatch.setattr(library, "media_of", lambda _c: media)
    monkeypatch.setattr(storage_host, "ask", lambda _c, task, args, *_a, **_k:
                        storage_host._tasks()[task](**args))
    yield SimpleNamespace(
        db=db, config=config, cds=cds, read=read, fun=fun, names=names,
        queue=queue, root=tmp_path, context=SimpleNamespace(
            paths=SimpleNamespace(root=tmp_path, config_dir=config)))
    db.close()


def _plan(world):
    from modules import song_rename as r

    keys = [row[0] for row in world.db.execute(
        "SELECT key FROM song ORDER BY key")]
    assert len(keys) == 3
    what = {"artist": "M D", "title": "Mississippi's Cryin'",
            "key": "m d - mississippi s cryin", "sure": True}
    return dict(what, keys=keys, files=r.plan(world.db, keys, what))


def test_the_register_follows_the_files(world) -> None:
    from modules import library, lyrics_fetch, song_rename as r

    row = _plan(world)
    assert row["files"] == {
        f"{world.names[0]}.cdg": "M D - Mississippi's Cryin'.cdg",
        f"{world.names[1]}.cdg": "M D - Mississippi's Cryin' [CB].cdg"}
    done = r.carry_out(world.context, [row], lambda: False)
    assert (done["songs"], done["files"], done["left"]) == (1, 3, {})
    db = world.db
    assert [x[0] for x in db.execute("SELECT key FROM song")] == [row["key"]]
    here = {x[0]: x[1:] for x in db.execute(
        "SELECT name, sound, song_key FROM file WHERE status='present'")}
    assert set(here) == {"M D - Mississippi's Cryin'.cdg",
                         "M D - Mississippi's Cryin' [CB].cdg",
                         "M D - Mississippi Crying.mp4"}
    assert here["M D - Mississippi's Cryin'.cdg"][0].endswith("Cryin'.mp3")
    assert {x[1] for x in here.values()} == {row["key"]}
    # KaraFun keeps its name, and a file of an old spelling is this song
    assert (world.fun / "M D - Mississippi Crying.mp4").is_file()
    assert library.real_names(world.config)["m d - mississippi cryin"] == [
        "M D", "Mississippi's Cryin'"]
    assert {x[0] for x in db.execute("SELECT name FROM reading")} == set(
        row["files"].values())
    from modules import song_store
    assert song_store.unpack(db.execute(
        "SELECT data FROM reading").fetchone()[0])["file"] in \
        row["files"].values()
    assert db.execute("SELECT name FROM discs").fetchone()[0] == \
        "M D - Mississippi's Cryin'.cdg"
    assert db.execute("SELECT 1 FROM lyrics WHERE cache_key=?", (
        lyrics_fetch.cache_key("M D", "Mississippi's Cryin'"),)).fetchone()
    assert library.now(world.cds / f"{world.names[0]}.cdg", db_path=None
                       ).name == "M D - Mississippi's Cryin'.cdg"
    assert (world.read / "M D - Mississippi's Cryin' [CB].timing.json"
            ).is_file()
    assert json.loads((world.config / "cdg_again.json").read_text()) == [
        "M D - Mississippi's Cryin'", world.names[0] + " x"]

    # and back
    assert r.undo(world.context, "all", lambda: False) == 3
    assert (world.cds / f"{world.names[0]}.mp3").is_file()
    assert {x[0] for x in db.execute("SELECT name FROM reading")} == {
        f"{name}.cdg" for name in world.names}
    with open(world.root / "nakijken" / "namen" / r.LOG,
              encoding="utf-8-sig") as sheet:
        assert len(list(csv.reader(sheet, delimiter=";"))) == 5


def test_a_file_in_work_waits_and_none_is_written_over(world) -> None:
    from modules import song_rename as r

    row = _plan(world)
    (world.queue.jobs / "1.json").write_text(json.dumps(
        {"payload": {"cdg": f"x/{world.names[0]}.cdg"}}))
    _touch(world.cds / "M D - Mississippi's Cryin' [CB].cdg")
    done = r.carry_out(world.context, [row], lambda: False)
    assert done["songs"] == 0 and len(done["left"]) == 2
    assert (world.cds / f"{world.names[1]}.cdg").is_file()


def test_the_files_go_back_when_the_register_fails(world, monkeypatch
                                                   ) -> None:
    from modules import song_rename as r

    row = _plan(world)

    def broken(*_a):
        raise ValueError("x")
    monkeypatch.setattr(r, "in_register", broken)
    done = r.carry_out(world.context, [row], lambda: False)
    assert done["songs"] == 0
    assert (world.cds / f"{world.names[0]}.cdg").is_file()
    assert (world.read / f"{world.names[1]}.timing.json").is_file()


def test_the_whole_test(world, monkeypatch) -> None:
    from modules import song_names as n, work_queue

    monkeypatch.setattr(work_queue, "run_version", lambda *_a, **_k: "v")
    monkeypatch.setattr(work_queue, "data_root", lambda _q: world.root / "d")
    asked = []

    def rounds(_q, jobs, _v, _h, on_answer, *_a, **_k):
        for job in jobs:
            asked.append(job)
            on_answer({"job": job, "result": {"names": {
                name: [["M D", "Mississippi’s Cryin’", 3]]
                for name, _s in job["payload"]["songs"]}}})
    monkeypatch.setattr(work_queue, "run_jobs", rounds)
    # (nothing was read of them: these are one by their name alone)
    text = n.run(world.context, None, lambda: False)
    assert len(asked) == 1 and "1" in text
    assert (world.cds / f"{world.names[0]}.cdg").is_file()   # not allowed
    with open(world.root / "nakijken" / "namen" / n.LIST,
              encoding="utf-8-sig") as sheet:
        rows = list(csv.DictReader(sheet, delimiter=";"))
    assert rows[0]["artist"] == "M D" and "musicbrainz" in rows[0]["by"]


def test_the_light_computers_ask_a_few_at_a_time(monkeypatch, tmp_path
                                                 ) -> None:
    from modules import extra_lanes, queue_jobs, song_names as n, work_queue

    assert n.JOB_CLASS in extra_lanes.LIGHT_DEFAULT
    assert n.JOB_CLASS in work_queue.LIGHT_HERE
    assert queue_jobs.handlers()[n.JOB_KIND] is n.run_round
    seen = []
    monkeypatch.setattr(work_queue, "run_version", lambda *_a, **_k: "v")
    monkeypatch.setattr(work_queue, "run_jobs",
                        lambda _q, jobs, *_a, **_k: seen.extend(jobs))
    n._ask_all(None, "v", [[str(at), [["A", "B"]]] for at in range(100)], {},
               tmp_path / "x.json", lambda: False)
    assert len(seen) == 5 and seen[3]["after"] == [seen[0]["id"]]
    assert not seen[2].get("after") and not seen[0]["needs"]
