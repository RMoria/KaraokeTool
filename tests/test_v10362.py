"""v1.0.362: E.25 hears only what is new, the forecast reckons once, and the
window does not read the lyrics."""
from __future__ import annotations

from types import SimpleNamespace


def test_version() -> None:
    from modules import __version__

    assert __version__


def test_the_answers_of_before_stay() -> None:
    from modules import dutch_listeners as d

    old = {"on": "11", "matched": 50.0}
    results = {"CV: A|whisper|1.0.320": old, "CV: B|murmel|1.0.320":
               {"failed": "x"}, "CV: C|whisper|1.0.295": {"wer": 3}}
    places = [("CV: A", "a", "nl"), ("CV: B", "b", "nl")]
    assert d.carried(results, places, "1.0.362") == places[:1]
    assert results["CV: A|whisper|1.0.362"] is old
    assert "CV: B|murmel|1.0.362" not in results
    assert d.carried({}, places, "1.0.362") == places


def test_a_forecast_reckons_a_kind_once_per_worker(monkeypatch) -> None:
    from modules import work_queue as w

    speeds = {f"w{n}": {"e:a": [10.0 * (n + 1), 1]} for n in range(4)}
    status = [{"worker": f"w{n}", "state": "waiting", "can": []}
              for n in range(4)]
    jobs = [{"id": str(n), "class": "e:new", "needs": []}
            for n in range(200)]
    queue = SimpleNamespace(
        read_speeds=lambda: speeds, active_workers=lambda: status,
        waiting_files=lambda: [(SimpleNamespace(name=job["id"]), 0.0)
                               for job in jobs],
        _waiting_job=lambda path, _m: jobs[int(path.name)],
        claimed=SimpleNamespace(glob=lambda _p: []))
    asked = []
    real = w.estimate
    monkeypatch.setattr(w, "estimate", lambda *a: asked.append(a[1:])
                        or real(*a))
    found = w.forecast(queue, "1.0.362")
    assert found["seconds"] and len(asked) == 4
