"""v1.0.155 (the owner: "Updates verminderen. Als het niet nodig is om een
helper te updaten voor nieuwe tests of een hoofdprogramma update, mag de
werkende versie blijven staan. Als er een helper update komt moet de
versie weer worden rechtgetrokken met het hoofdprogramma"): the helper's
version is raised only when what the helper itself runs changes. Rounds
bring their own code, so new tests need no update.

When this test fails, the helper changed: set ``HELPER_VERSION`` in
``modules/__init__.py`` and in the three installers to the program's
version and write that version and the new fingerprint (the test prints
it) in ``helper/helper_files.sha``.
"""
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: What a helper runs itself (not the code of the rounds).
FILES = ("tools/helper.py", "helper/install_helper.bat",
         "helper/install_helper.sh", "helper/helper_start.bat",
         "modules/work_queue.py", "modules/helper_window.py",
         "modules/helper_health.py", "modules/helper_options.py",
         "modules/helper_settings.py", "modules/extra_lanes.py",
         "modules/keep_awake.py", "modules/run_code.py",
         "modules/local_copy.py", "modules/temp_tidy.py", "modules/proc.py", "modules/chip_row.py",
         "modules/round_room.py",
         "parts/relay/__init__.py", "requirements.txt",
         "helper/keep_awake.ps1", "modules/tool_updates.py")


#: v1.0.197 (the owner, 2 December: the helper is a framework everything
#: runs under; it need not have a new version every time): what the
#: program alone runs of these files does not count - handing out and
#: taking in a test's rounds, keeping its answers. Comments do not count
#: either (the code is compared, not the text).
PROGRAM_ONLY = {
    "modules/work_queue.py": {
        "run_jobs", "_run_jobs", "SEQ_AS", "KeptAnswers", "_replayable",
        "kept_answers", "keep_for_analysis", "SLIM_KINDS",
        "REPLAY_UNMARKED", "_has_files", "analysis_file", "Trial",
        "is_new_test"},
    # v1.0.342: the program's own thread to the web site, and the files
    # for the server
    "parts/relay/__init__.py": {
        "start_publisher", "AWAY_AFTER", "server_script", "server_files"},
}


def _code_of(name: str, text: bytes) -> bytes:
    """The code of a Python file without what only the program runs."""
    import ast

    skip = PROGRAM_ONLY.get(name, set())
    tree = ast.parse(text.decode("utf-8"))
    parts = []
    for node in tree.body:
        names = set()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            names = {node.name}
        elif isinstance(node, ast.Assign):
            names = {target.id for target in node.targets
                     if isinstance(target, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and \
                isinstance(node.target, ast.Name):
            names = {node.target.id}
        if names and names <= skip:
            continue
        parts.append(ast.unparse(node))
    return "\n".join(parts).encode("utf-8")


def fingerprint() -> str:
    digest = hashlib.sha256()
    for name in FILES:
        path = ROOT / name
        if not path.exists():
            continue
        text = path.read_bytes()
        # the version lines themselves do not count
        text = re.sub(rb"[^\n]*HELPER_VERSION=[^\n]*\n", b"", text)
        if name.endswith(".py"):
            text = _code_of(name, text)
        digest.update(name.encode() + b"\0" + text)
    return digest.hexdigest()


def test_the_installers_carry_the_helpers_version() -> None:
    from modules import HELPER_VERSION

    for name in ("helper_start.bat", "install_helper.bat"):
        assert f"HELPER_VERSION={HELPER_VERSION}" in (
            ROOT / "helper" / name).read_text(encoding="cp1252")
    assert f'HELPER_VERSION="{HELPER_VERSION}"' in (
        ROOT / "helper" / "install_helper.sh").read_text(encoding="utf-8")


def test_the_helper_version_follows_the_helper_files() -> None:
    from modules import HELPER_VERSION, __version__

    kept = (ROOT / "helper" / "helper_files.sha").read_text(
        encoding="utf-8").split()
    now = fingerprint()
    assert kept == [HELPER_VERSION, now], (
        f"the helper changed: HELPER_VERSION -> {__version__} and "
        f"helper/helper_files.sha -> '{__version__} {now}'")
