"""v1.0.345: the trials of the text readers go first, and cut their words out
once."""
from __future__ import annotations

import threading
import time


def test_version():
    from modules import __version__

    assert __version__


def test_the_readers_go_before_the_long_tests():
    from modules import round_order as r

    rows = [(0, 0, 0, 0, {"label": f"#1 {code} x"})
            for code in ("E.34", "E.33") for _ in range(r.SMALL_MOST + 1)]
    rows.append((0, 0, 0, 0, {"label": "#2 E.13 x"}))
    assert r.small_ones(rows) == {"E.34", "E.13"}


def test_the_words_are_cut_out_once(tmp_path, monkeypatch):
    from modules import test_board, word_set

    at_work, most, made = [0], [0], []

    def cut(*_args):
        at_work[0] += 1
        most[0] = max(most[0], at_work[0])
        time.sleep(0.2)
        at_work[0] -= 1
        made.append(1)
        return True

    monkeypatch.setattr(word_set, "place", lambda _q: tmp_path / "set")
    monkeypatch.setattr(word_set, "_ready", cut)
    monkeypatch.setattr(word_set.time, "sleep", lambda s, w=time.sleep:
                        w(min(s, 0.05)))
    monkeypatch.setattr(test_board, "running", lambda *a, **k: None)
    both = [threading.Thread(target=word_set.ready,
                             args=(None, None, "1", lambda: False))
            for _ in range(2)]
    for one in both:
        one.start()
    for one in both:
        one.join(10)
    assert len(made) == 2 and most[0] == 1
