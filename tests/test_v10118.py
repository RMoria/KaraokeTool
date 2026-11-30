"""v1.0.118: K.1's lyrics for the finishing are fetched with the
program's paths (it fell over without them)."""
import inspect
from modules import apart, karafun_check


def test_lyrics_along_without_a_context_runs_here(monkeypatch) -> None:
    monkeypatch.setattr(apart, "ENABLED", True)
    monkeypatch.setattr(karafun_check, "_lyrics_job",
                        lambda data, report, cancelled: {"0": {"lyrics": ["x"]}})
    items = [{"artist": "A", "title": "B"}]
    assert karafun_check.lyrics_along(items) == 1
    assert "lyrics_along(todo, cancelled, context" in inspect.getsource(
        karafun_check.run)
