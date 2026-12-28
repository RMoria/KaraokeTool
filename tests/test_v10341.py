"""v1.0.341: Kate is a program of her own, and her site has the database of
the server (MariaDB)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KATE = ROOT / "parts" / "kate"
WEB, APP = KATE / "web", KATE / "app"


def test_version():
    from modules import __version__

    assert __version__ == "1.0.341"


def _maria() -> str:
    """The socket of a MariaDB that lets us in without asking, or ""."""
    tool = shutil.which("mariadb") or shutil.which("mysql")
    if not tool or not shutil.which("php"):
        return ""
    found = subprocess.run([tool, "-N", "-B", "-e", "SELECT @@socket"],
                           capture_output=True, text=True)
    return found.stdout.strip() if found.returncode == 0 else ""


def _sql(text: str) -> str:
    return subprocess.run([shutil.which("mariadb") or "mysql", "-N", "-B"],
                          input=text, capture_output=True, text=True,
                          check=True).stdout


@pytest.fixture
def base(tmp_path):
    """A database of its own, as kt_server_setup.sh makes it."""
    socket = _maria()
    if not socket:
        pytest.skip("no MariaDB and PHP here")
    name = f"kt_kate_test_{os.getpid()}"
    _sql(f"""DROP DATABASE IF EXISTS {name};
CREATE DATABASE {name} CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
CREATE USER IF NOT EXISTS '{name}'@'localhost' IDENTIFIED BY 'x';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX ON {name}.*
 TO '{name}'@'localhost';""")
    (tmp_path / "login.php").write_text(
        f"<?php return ['database' => '{name}', 'user' => '{name}', "
        f"'password' => 'x', 'socket' => '{socket}'];", encoding="utf-8")
    yield tmp_path
    _sql(f"DROP DATABASE {name}; DROP USER '{name}'@'localhost';")


def _php(folder: Path, body: str):
    page = folder / "t.php"
    page.write_text(f"""<?php
const KT_DATA = {json.dumps(str(folder))}; const KT_MAIN_KEY_SHA256 = 'x';
const KT_KATE_DIR = {json.dumps(str(folder))};
require {json.dumps(str(WEB / 'db.php'))};
require {json.dumps(str(WEB / 'search.php'))};
{body}""", encoding="utf-8")
    done = subprocess.run(["php", str(page)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads(done.stdout)


def test_search_forgives(base):
    found = _php(base, """
foreach ([['André Hazes', 'De Vlieger', 1, 0], ['Queen', 'Bohemian Rhapsody', 1, 0],
          ['AC/DC', 'Thunderstruck', 0, 1], ['Beatles', 'Help', 1, 0]] as $n => [$a, $t, $own, $bought]) {
    kate_run('INSERT INTO song (song_key, artist, title, also, versions, nart, ntit, own, bought) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
        ["$n", $a, $t, '', '[]', kate_plain($a), kate_plain($t), $own, $bought]);
    kate_index_song(kate_new_id(), $a, $t, '');
}
$out = [];
foreach (['hazes vl', 'vleiger', 'kwien', 'bietels', 'acdc', "x' OR 1=1 -- "] as $q) {
    foreach ([0, 1] as $bought) {
        $r = kate_search($q, '', ['id' => 1, 'bought' => $bought, 'loose' => 1]);
        $out[$q . $bought] = array_column([...$r['hits'], ...$r['maybe']], 'title');
    }
}
echo json_encode($out);
""")
    assert found["hazes vl1"] == ["De Vlieger"]
    assert found["vleiger1"][0] == "De Vlieger"
    assert found["kwien1"][0] == "Bohemian Rhapsody"
    assert found["bietels1"][0] == "Help"
    # not for a customer without the videos the owner bought
    assert found["acdc1"] == ["Thunderstruck"] and not found["acdc0"]


def test_keys_are_compared_to_the_letter(base):
    found = _php(base, """
foreach (['a - b', 'A - b', 'á - b'] as $key) {
    kate_run('INSERT INTO song (song_key, artist, title, also, versions) VALUES (?, ?, ?, ?, ?)', [$key, 'x', 'y', '', '[]']);
}
kate_set_meta('songs_rev', '7');
kate_songs_changed();
$pace = [kate_pace('p', 2, 600), kate_pace('p', 2, 600), kate_pace('p', 2, 600)];
echo json_encode([kate_song_count(), kate_meta('songs_rev'), $pace,
    kate_row('SELECT id FROM song WHERE song_key=?', ['A - b'])['id'] !== kate_row('SELECT id FROM song WHERE song_key=?', ['a - b'])['id']]);
""")
    assert found == [3, "8", [True, True, False], True]


def test_the_script_makes_the_database_of_kate():
    text = (ROOT / "parts" / "relay" / "server_setup.sh.in").read_text(
        encoding="utf-8")
    assert "sqlite" not in text.lower()
    # the password is made on the server and is on no command line
    assert "--password=" not in text and "IDENTIFIED BY '$secret'" in text
    assert "GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX ON " \
        "$KATE_NAME.*" in text
    assert not re.search("sqlite", "".join(
        path.read_text(encoding="utf-8") for path in WEB.glob("*.php")),
        re.IGNORECASE)


def test_no_maker_in_kate():
    from modules import library

    maker = library.KINDS[2]
    for path in KATE.rglob("*"):
        if path.is_file() and path.suffix in (
                ".php", ".js", ".cjs", ".css", ".html", ".nsi", ".json",
                ".md", ".yml"):
            assert maker not in path.read_text(
                encoding="utf-8").lower(), path.name


def test_a_bought_video_has_another_name_on_the_site():
    from modules import library
    from parts import kate

    made = kate.version_of(library.KINDS[2], "", "G:/kt_media/v/a.mp4",
                           "", "")
    assert made == {"kind": "bought", "parts": {"video": "v/a.mp4"}}
    assert json.loads(kate.names_file())["bought"]


def test_the_installer_goes_to_the_storage_once(tmp_path):
    from parts import kate

    root, target = tmp_path / "root", tmp_path / "opslag" / kate.READY
    folder = root / "updates" / "kate"
    assert not kate.put_installer(root, target)
    folder.mkdir(parents=True)
    data = b"MZ" * 50
    (folder / "Kate-Setup-1.0.0.exe").write_bytes(data)
    note = {"version": "1.0.0", "file": "Kate-Setup-1.0.0.exe",
            "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    (folder / "kate.json").write_text(json.dumps(note), encoding="utf-8")
    assert kate.put_installer(root, target)
    assert json.loads((target / "kate.json").read_text()) == note
    assert not kate.put_installer(root, target)
    # half a file is no installer
    (folder / "Kate-Setup-1.0.0.exe").write_bytes(b"MZ")
    assert kate.installer(root) is None


def test_the_program_keeps_to_itself():
    main = (APP / "main.js").read_text(encoding="utf-8")
    assert "contextIsolation: true" in main and "sandbox: true" in main
    assert "nodeIntegration: false" in main
    installer = (APP / "installer.nsi").read_text(encoding="utf-8")
    assert "RequestExecutionLevel user" in installer
    assert "HKLM" not in installer
    # what it takes away is Kate's own and nothing else
    gone = re.findall(r'RMDir /r "([^"]+)"', installer)
    assert set(gone) <= {"$INSTDIR", "$1", "$LOCALAPPDATA\\Kate\\program",
                         "$LOCALAPPDATA\\Kate\\data"}
    about = json.loads((APP / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((APP / "package-lock.json").read_text(
        encoding="utf-8"))
    for name, version in about["devDependencies"].items():
        assert lock["packages"][f"node_modules/{name}"]["version"] == \
            version
    for part in re.findall(r"from '\./([\w.]+)'", main):
        assert (APP / part).exists()


@pytest.mark.skipif(not shutil.which("node"), reason="no node here")
def test_the_stock_of_the_player():
    done = subprocess.run([shutil.which("node"), "--test",
                           "test/depot.test.js"], cwd=APP,
                          capture_output=True, text=True, timeout=120)
    if "Unknown" in done.stderr or "bad option" in done.stderr:
        pytest.skip("an old node")
    assert done.returncode == 0, done.stdout[-3000:]
