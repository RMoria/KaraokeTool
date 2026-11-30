"""v1.0.175: K.12 leaves a source YouTube refuses and looks further."""
import os
import urllib.error

import pytest


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="private part left out")
def test_a_refused_source_is_left_and_asked_again_tomorrow(tmp_path) -> None:
    import importlib

    from private import youtube

    nl = importlib.import_module("private.karafun_download.nl_karaoke")

    def refuse(code):
        def fetch():
            exc = urllib.error.HTTPError("u", code, "x", {}, None)
            exc.why = "badRequest"
            raise exc
        return fetch

    day = nl.Day(tmp_path)
    assert day.get("search:a", refuse(400)) is None
    assert "search:a" not in day.looked
    assert day.get("search:b", lambda: [{"id": "b"}]) == [{"id": "b"}]
    with pytest.raises(youtube.QuotaUsedUp):
        day.get("search:c", refuse(403))
