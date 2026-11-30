"""v1.0.159: a helper is updated to the helper version of the program,
not to its own version (EDE-JS6X0J4 over the web site: "The folder ...
holds no KaraokeTool" - the installer looked for ``__version__ =
1.0.157`` in a program of 1.0.158; see tests/test_v10158.py)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _helper():
    spec = importlib.util.spec_from_file_location(
        "kt_helper_159", ROOT / "tools" / "helper.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_installers_look_for_the_helper_version() -> None:
    for name in ("install_helper.bat", "install_helper.sh"):
        text = (ROOT / "helper" / name).read_text(encoding="utf-8")
        assert '__version__ = \\"' not in text, name
        assert 'HELPER_VERSION = \\"' in text, name


def test_the_share_says_its_helper_version(tmp_path) -> None:
    helper = _helper()
    (tmp_path / "modules").mkdir()
    init = tmp_path / "modules" / "__init__.py"
    init.write_text('__version__ = "1.0.160"\nHELPER_VERSION = "1.0.159"\n')
    assert helper.share_version(str(tmp_path)) == "1.0.159"
    init.write_text('__version__ = "1.0.150"\n')
    assert helper.share_version(str(tmp_path)) == "1.0.150"


def test_the_web_site_offers_the_helper_version() -> None:
    text = (ROOT / "private" / "relay" / "__init__.py").read_text(
        encoding="utf-8")
    if "start_publisher" not in text:
        return
    assert "start_publisher(queue, config, root, __version__)" not in text
    assert "start_publisher(queue, config, root, HELPER_VERSION)" in text
