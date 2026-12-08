"""v1.0.226: the web server's PHP may look in the spool of a new login of
the storage (SME's PHPBaseDir) - it answered 503 without."""
from __future__ import annotations

from pathlib import Path

import pytest

SH = Path(__file__).resolve().parents[1] / "parts" / "relay" / \
    "server_setup.sh.in"


@pytest.mark.skipif(not SH.exists(), reason="no private part")
def test_php_may_look_in_the_spool() -> None:
    script = SH.read_text(encoding="utf-8")
    line = next(row for row in script.splitlines()
                if row.startswith("BASEDIR="))
    assert "$SPOOL/" in line and "$MOUNT/" in line
    assert script.index("SPOOL=/var/lib/kt_relay_spool") < \
        script.index("BASEDIR=")
