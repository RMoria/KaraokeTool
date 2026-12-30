"""v1.0.342: lyrics for the songs between two tests, Kate with or without
the singer, and a server that puts a new version of the site in itself."""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from test_v10341 import _php, base  # noqa: F401 - the database


def test_version():
    from modules import __version__

    assert __version__


@pytest.fixture
def register(tmp_path):
    from modules import library, song_db

    config = tmp_path / "config"
    config.mkdir()
    path = song_db.path_of(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = library.connect(path)
    yield db
    db.close()


def _put(db, *paths):
    from modules import library

    with db:
        library.settle(db, library.put(db, [
            [f"\\\\p\\kt_media\\{path}", 1, 1.0, "", ""]
            for path in paths]))


def test_the_new_carnival_songs_are_looked_up_first(register):
    from modules import lyrics_missing

    _put(register, "cd_collectie\\Band - Drie.cdg",
         "carnaval_2027\\Band - Nieuw.mp3", "carnaval_mp3\\Band - Een.mp3")
    assert [name for _key, name in lyrics_missing.wanted(register)] == [
        "Band - Nieuw.mp3", "Band - Drie.cdg"]


def test_a_file_of_times_is_no_part_of_the_title():
    from modules import lyrics_missing

    for name in ("Band - Lied.timing.json", "Band - Lied.usdb.json",
                 "Band - Lied [SC Karaoke].cdg"):
        assert lyrics_missing.names(name) == ("Band", "Lied"), name


def test_lyrics_of_a_name_of_before_go_to_their_song(register):
    from modules import lyrics_fetch, lyrics_missing

    _put(register, "cd_collectie\\David Bowie - Fame [CB Karaoke].cdg",
         "cd_collectie\\Queen - Jealousy [CB Karaoke].cdg")
    keys = {row[0] for row in register.execute("SELECT key FROM song")}
    fame = next(key for key in keys if "fame" in key)
    kept = lyrics_fetch.cache_key("David Bowie", "Fame")
    with register:
        for source in ("reference.json", "genius.txt"):
            register.execute(
                "INSERT INTO lyrics (cache_key, source, song_key, data) "
                "VALUES (?, ?, 'david bowie - fame cb karaoke', 'x')",
                (kept, source))
    assert lyrics_missing.linked(register) == 1
    assert {row[0] for row in register.execute(
        "SELECT song_key FROM lyrics")} == {fame}
    assert lyrics_missing.linked(register) == 0
    assert [key for key, _n in lyrics_missing.wanted(register)] == [
        key for key in keys if key != fame]


# -- Kate: with the singer of the record or without --------------------------

def test_a_loose_song_goes_with_and_without_its_singer(register, tmp_path,
                                                       monkeypatch):
    from parts import kate

    folder = tmp_path / "kt_media" / "carnaval_read"
    (folder / "karaoke").mkdir(parents=True)
    for name in ("A - Beide", "A - Zang"):
        (folder / f"{name}.mp3").write_bytes(b"x")
        (folder / f"{name}.timing.json").write_text("{}", encoding="utf-8")
    (folder / "karaoke" / "A - Beide.mp3").write_bytes(b"x")
    from modules import library

    with register:
        library.settle(register, library.put(register, [
            [str(folder / f"{name}.timing.json"), 1, 1.0,
             str(folder / f"{name}.mp3"),
             str(folder / f"{name}.timing.json")]
            for name in ("A - Beide", "A - Zang")]))
    found = {row["t"]: row["v"] for row in kate.songs(register)}
    assert [(one["kind"], one.get("voice")) for one in found["Beide"]] == [
        ("made", None), ("mp3", 1)]
    assert found["Beide"][0]["parts"]["sound"] == \
        "carnaval_read/karaoke/A - Beide.mp3"
    assert [one["kind"] for one in found["Zang"]] == ["mp3"]


def test_who_may_choose(base):          # noqa: F811
    found = _php(base, """
foreach ([[0, 1, 0], [1, 1, 0], [1, 0, 1], [1, 0, 0]] as $n => [$sung, $clear, $bought]) {
    kate_run('INSERT INTO song (song_key, artist, title, also, versions, own, sung, clear, bought) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)',
        ["$n", 'x', "$n", '', '[]', $sung, $clear, $bought]);
}
$out = [];
foreach ([1, 0] as $bought) {
    $out[] = array_map('intval', array_column(kate_rows('SELECT ' . kate_way(['bought' => $bought, 'loose' => 0]) . ' FROM song s ORDER BY id'), 'way'));
}
echo json_encode($out);
""")
    assert found == [[0, 1, 1, 2], [0, 1, 2, 2]]


def test_a_database_of_before_gets_what_it_lacks(base):    # noqa: F811
    found = _php(base, """
kate_db();
kate_db()->query('ALTER TABLE song DROP COLUMN sung, DROP COLUMN clear');
kate_db()->query('ALTER TABLE request DROP COLUMN wish');
kate_run('INSERT INTO song (song_key, artist, title, also, versions, own) VALUES (?, ?, ?, ?, ?, 1)',
    ['a', 'a', 'a', '', '[{"kind":"made","parts":{}},{"kind":"mp3","parts":{},"voice":1}]']);
kate_schema(kate_db(), 1);
kate_run("INSERT INTO request (customer, artist, title, lyrics, at, changed, wish) VALUES (1, 'a', 'b', '', 1, 1, 'sung')");
echo json_encode([kate_row('SELECT sung, clear FROM song'), kate_meta('songs_rev'), kate_meta('schema')]);
""".replace("DROP COLUMN", "DROP COLUMN IF EXISTS")) \
        if _may_drop(base) else None
    if found is not None:
        assert found == [{"sung": 1, "clear": 1}, "2", "4"]


def _may_drop(folder) -> bool:
    """The user of the test may do more than Kate's: dropping a column."""
    from test_v10341 import _sql

    name = re_name((folder / "login.php").read_text(encoding="utf-8"))
    _sql(f"GRANT ALL ON {name}.* TO '{name}'@'localhost';")
    return True


def re_name(text: str) -> str:
    import re

    return re.search(r"'database' => '(\w+)'", text).group(1)


# -- the site renews itself --------------------------------------------------

@pytest.mark.skipif(not shutil.which("openssl"), reason="no openssl here")
def test_what_this_computer_signs_openssl_knows(tmp_path):
    from parts.kate import signing

    data = b"the files"
    (tmp_path / "data").write_bytes(data)
    (tmp_path / "sign").write_bytes(signing.sign(tmp_path, data))
    (tmp_path / "pem").write_text(signing.public_pem(tmp_path),
                                  encoding="ascii")

    def right() -> bool:
        return subprocess.run(
            ["openssl", "dgst", "-sha256", "-verify", "pem", "-signature",
             "sign", "data"], cwd=tmp_path, capture_output=True
        ).returncode == 0

    assert right()
    (tmp_path / "data").write_bytes(data + b" of another")
    assert not right()
    # the secret half is not in the file as it is, nor in the open one
    kept = json.loads((tmp_path / signing.FILE).read_text(encoding="utf-8"))
    assert kept["d"].split(":")[0] in ("dpapi", "plain")


def test_a_new_site_is_sent_once_and_only_to_who_knows_the_key(
        tmp_path, monkeypatch):
    import hashlib

    from parts import kate
    from parts.kate import signing

    asked = []

    class Site:
        def ask(self, action, data=None, **_values):
            asked.append(action)
            return {}

    monkeypatch.setattr(kate, "_STATE", {})
    key = hashlib.sha256(signing.public_pem(tmp_path).strip().encode())\
        .hexdigest()[:16]
    state = {"site": "old", "updater": "", "said": "", "waits": False}
    assert kate.renew_site(Site(), tmp_path, state) == "script"
    assert kate.renew_site(Site(), tmp_path,
                           {**state, "updater": key}) == "sent"
    assert kate.renew_site(Site(), tmp_path,
                           {**state, "updater": key, "waits": True}) == \
        "waits"
    assert kate.renew_site(Site(), tmp_path, {
        **state, "updater": key, "said": "no answer"}) == "no answer"
    assert asked == ["sync_site"]
    assert kate.renew_site(Site(), tmp_path,
                           {"site": kate.site_sum()}) == "is"
    assert kate.renew_site(Site(), tmp_path, {"site": kate.site_sum()}) == ""
    with tarfile.open(fileobj=io.BytesIO(kate.package(7))) as tar:
        names = tar.getnames()
    assert "config.php" not in names and "index.php" in names
    assert {"number", "kate/index.php", "kate/.htaccess"} <= set(names)


def test_the_server_script_never_runs_what_it_gets():
    text = (Path(__file__).resolve().parents[1] / "parts" / "relay" /
            "server_setup.sh.in").read_text(encoding="utf-8")
    job = text[text.index("WANT_UPDATER="):text.index("WANT_UPDATER_CRON=")]
    assert job.index("-verify") < job.index("tar -xzf")
    assert "bash" not in job.split("<<'EOS'")[1]
    for name in ("site.tgz", "site.sig"):
        assert f'as_www head -c' in job and name in job


def test_one_slow_answer_of_the_site_is_not_away():
    from parts import relay

    assert relay.AWAY_AFTER >= 3
