"""v1.0.309: at most 450 YouTube downloads a day per location (internet
address), all kinds together - KaraFun first, then USDB (K.15), carnival
(K.14), the rest; the helpers count by their own address."""
from __future__ import annotations

import inspect
import time
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_one_count_per_address_with_the_order(tmp_path) -> None:
    from modules import download_route as dr

    now = time.mktime((2027, 1, 15, 2, 30, 0, 0, 0, -1))
    assert dr.YOUTUBE_A_DAY == 450
    assert dr.youtube_room(tmp_path, "1.2.3.4", "karafun", now) == 450
    assert dr.youtube_room(tmp_path, "1.2.3.4", "usdb", now) == 350
    assert dr.youtube_room(tmp_path, "1.2.3.4", "carnaval", now) == 290
    assert dr.youtube_room(tmp_path, "1.2.3.4", "other", now) == 230
    dr.youtube_used(tmp_path, "1.2.3.4", 300, now)
    assert dr.youtube_room(tmp_path, "1.2.3.4", "other", now) == 0
    assert dr.youtube_room(tmp_path, "1.2.3.4", "usdb", now) == 50
    assert dr.youtube_take(tmp_path, "usdb", "1.2.3.4", now)
    assert dr.used_today(tmp_path, "1.2.3.4", now) == 301
    assert not dr.youtube_take(tmp_path, "carnaval", "1.2.3.4", now)
    # another address has its own day
    assert dr.youtube_room(tmp_path, "5.6.7.8", "other", now) == 230
    # the next day starts again
    assert dr.used_today(tmp_path, "1.2.3.4", now + 86400) == 0


def test_a_full_address_gets_no_more(tmp_path) -> None:
    from modules import download_route as dr

    now = 1_800_000_000.0
    dr.youtube_used(tmp_path, "1.2.3.4", 449, now)
    assert "1.2.3.4" not in dr.full_ips(tmp_path, now)
    assert dr.youtube_take(tmp_path, "karafun", "1.2.3.4", now)
    assert "1.2.3.4" in dr.full_ips(tmp_path, now)
    assert not dr.youtube_take(tmp_path, "karafun", "1.2.3.4", now)


def test_own_address_asked_once_an_hour() -> None:
    from modules import download_route as dr

    asked = []

    def get(url):
        asked.append(url)
        return "9.9.9.9"

    dr._OWN_IP.update(ip="", at=0.0)
    assert dr.own_ip(get, now=1000.0) == "9.9.9.9"
    assert dr.own_ip(get, now=1500.0) == "9.9.9.9"
    assert len(asked) == 1
    dr._OWN_IP.update(ip="", at=0.0)


def test_every_download_counts() -> None:
    from modules import download_route as dr

    source = inspect.getsource(dr._Away).replace("self.config_dir",
                                                 "config_dir")
    assert "full_ips(config_dir)" in source and "youtube_used(" in source
    try:
        from private import karafun_download as kd
        from private.karafun_download import (carnaval_youtube, nl_karaoke,
                                              usdb_download)
    except ImportError:
        return
    assert 'youtube_take(config_dir, "karafun"' in inspect.getsource(
        kd.round_once)
    assert 'youtube_take(config_dir, "carnaval",' in inspect.getsource(
        carnaval_youtube.run)
    assert 'youtube_take(config_dir, "other",' in inspect.getsource(
        nl_karaoke.run)
    assert 'config_dir, "usdb", cancelled=cancelled)' in inspect.getsource(
        usdb_download.run)
