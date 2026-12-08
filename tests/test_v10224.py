"""v1.0.224: a safe place for the login of the shares (M.7) - kept
protected, given to Windows here, to the web server and sealed to every
helper of the share; never in a log."""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import types
from pathlib import Path

import pytest

from modules import secret_box, storage_login

ROOT = Path(__file__).resolve().parents[1]


def test_sealed_for_one_key_only() -> None:
    sealed = secret_box.seal("key-a", "geheim")
    assert "geheim" not in sealed
    assert secret_box.unseal("key-a", sealed) == "geheim"
    assert secret_box.unseal("key-b", sealed) is None
    broken = sealed[:-4] + ("AAAA" if not sealed.endswith("AAAA") else "BBBB")
    assert secret_box.unseal("key-a", broken) is None


def test_kept_protected_and_a_plain_file_of_before_protected(tmp_path):
    storage_login.save(tmp_path, "rob", "geheim")
    text = (tmp_path / storage_login.FILE).read_text()
    assert "geheim" not in text
    assert storage_login.load(tmp_path) == {"user": "rob",
                                            "password": "geheim"}
    (tmp_path / storage_login.FILE).write_text(json.dumps(
        {"user": "rob", "password": "oud"}))           # v1.0.177
    assert storage_login.load(tmp_path)["password"] == "oud"
    assert "oud" not in (tmp_path / storage_login.FILE).read_text()


def test_given_to_windows_without_saying_the_password(caplog) -> None:
    asked = []

    class Done:
        returncode = 0

    with caplog.at_level(logging.DEBUG):
        found = storage_login.apply(
            "rob", "geheim", [r"\\10.0.0.242\g", r"\\MainPC\KaraokeTool"],
            run=lambda args: asked.append(args) or Done(),
            answers=lambda share: share.startswith(r"\\MainPC"))
    assert [args[:2] for args in asked[:2]] == [
        ["cmdkey", "/add:10.0.0.242"], ["cmdkey", "/add:MainPC"]]
    assert asked[2][:3] == ["net", "use", r"\\10.0.0.242\g"]   # not there
    assert len(asked) == 3                       # MainPC answers already
    assert found == {"servers": 2, "connected": 1, "failed": []}
    assert "geheim" not in caplog.text
    assert storage_login.share_of(r"C:/Muziek/KaraokeTool") == ""


def test_a_helper_opens_only_what_was_sealed_for_it(tmp_path, monkeypatch):
    home = tmp_path / "helper_home"
    home.mkdir()
    (home / "relay.json").write_text(json.dumps({"key": "mine"}))
    (home / "share.txt").write_text(r"\\MainPC\KaraokeTool\helper")
    monkeypatch.setenv("KT_HELPER_HOME", str(home))
    used = {}

    def apply(user, password, shares):
        used.update(user=user, shares=shares)
        return {"servers": 2, "connected": 0, "failed": []}

    monkeypatch.setattr(storage_login, "apply", apply)
    text = json.dumps({"user": "rob", "password": "geheim"})
    assert storage_login.set_login(secret_box.seal("mine", text),
                                   [r"\\10.0.0.242\g"])["ok"]
    assert used["shares"] == [r"\\10.0.0.242\g", r"\\MainPC\KaraokeTool"]
    assert not storage_login.set_login(secret_box.seal("other", text),
                                       [])["ok"]


def test_the_helpers_get_it_sealed_never_as_it_is(tmp_path, monkeypatch):
    from modules import download_route, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.register_helper("Pav", {"via": "share"})
    queue.register_helper("Ninkear", {"via": "web"})
    queue.register_helper("Dell", {"via": "share"})
    keys = queue.root / "relay_helpers"
    keys.mkdir()
    (keys / "Pav.json").write_text(json.dumps({"key": "pav-key"}))
    monkeypatch.setattr(work_queue, "queue_for",
                        lambda context: types.SimpleNamespace(
                            ensure=lambda: queue))
    monkeypatch.setattr(storage_login, "shares_here",
                        lambda config: [r"\\10.0.0.242\g"])
    sent = []
    monkeypatch.setattr(download_route, "_run",
                        lambda context, jobs, *a, **k: sent.extend(jobs))
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=tmp_path))
    found = storage_login.send(context, "rob", "geheim", background=False)
    assert found["sent"] == 1 and found["no_key"] == ["Dell"]
    job = sent[0]
    assert job["for"] == "Pav" and "geheim" not in json.dumps(job)
    assert json.loads(secret_box.unseal("pav-key", job["payload"]["args"][
        "sealed"]))["password"] == "geheim"
    from modules import storage_host

    assert "set_login" in storage_host.TASKS


def test_the_old_places_are_gone() -> None:
    from modules import media_mirror

    assert not hasattr(media_mirror, "publish_login")
    assert not hasattr(media_mirror, "login_of")
    helper = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    assert "media_mirror.login(" not in helper
    assert 'os.environ["KT_HELPER_HOME"]' in helper


PHP = ROOT / "parts" / "relay" / "web_relay" / "index.php"
SH = ROOT / "parts" / "relay" / "server_setup.sh.in"


@pytest.mark.skipif(not PHP.exists(), reason="no private part")
def test_the_server_takes_it_only_with_the_main_key() -> None:
    text = PHP.read_text(encoding="utf-8")
    assert "case 'nas_login':" in text and "function action_nas_login" in text
    assert "$me['role'] !== 'main'" in text.split(
        "function action_nas_login")[1].split("}")[0]
    script = SH.read_text(encoding="utf-8")
    assert "nas_credentials" in script and "SPOOL=/var/lib/kt_relay_spool" \
        in script
    assert '! grep -qs "nas_credentials" "$WATCH"' in script


@pytest.mark.skipif(shutil.which("php") is None or not PHP.exists(),
                    reason="no php or no private part")
def test_the_server_writes_it_where_its_watch_takes_it(tmp_path) -> None:
    import hashlib

    site = tmp_path / "site"
    site.mkdir()
    spool = tmp_path / "spool"
    spool.mkdir()
    shutil.copy(PHP, site / "index.php")
    key_hash = hashlib.sha256(b"main").hexdigest()
    (site / "config.php").write_text(
        f"<?php\nconst KT_DATA = '{(tmp_path / 'data').as_posix()}';\n"
        f"const KT_MAIN_KEY_SHA256 = '{key_hash}';\n"
        f"const KT_SPOOL = '{spool.as_posix()}';\n")
    (tmp_path / "data").mkdir()
    body = json.dumps({"user": "rob", "password": "geheim"})
    (tmp_path / "body.json").write_text(body)
    script = ("$_GET = ['a' => 'nas_login']; "
              "$_SERVER['REQUEST_METHOD'] = 'POST'; "
              "$_SERVER['HTTP_X_KT_KEY'] = 'main'; "
              f"chdir('{site.as_posix()}'); "
              f"include '{(site / 'index.php').as_posix()}';")
    # php://input is empty with -r: the wrapper reads a file instead
    wrapper = tmp_path / "run.php"
    wrapper.write_text(
        "<?php\nstream_wrapper_unregister('php');\n"
        "class In { public $p = 0; public $context;\n"
        f" function stream_open($a,$b,$c,&$d) {{ $this->d = file_get_contents('{(tmp_path / 'body.json').as_posix()}'); return true; }}\n"
        " function stream_read($n) { $r = substr($this->d, $this->p, $n); $this->p += strlen($r); return $r; }\n"
        " function stream_eof() { return $this->p >= strlen($this->d); }\n"
        " function stream_stat() { return []; } }\n"
        "stream_wrapper_register('php', 'In');\n"
        + script + "\n")
    done = subprocess.run(["php", str(wrapper)], capture_output=True,
                          text=True, timeout=60)
    assert '"ok":true' in done.stdout, done.stdout + done.stderr
    written = (spool / "nas_credentials").read_text()
    assert written == "username=rob\npassword=geheim\n"
    assert oct((spool / "nas_credentials").stat().st_mode)[-3:] == "600"
