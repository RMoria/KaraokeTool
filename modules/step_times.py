"""How long a step with a progress bar still takes (v1.0.20).

For a step with a real progress bar (Whisper, the render) the window works
out from the bar how long is left. (v1.0.110: the learning of how long a
separation takes went with the status line it was shown on.)
"""
from __future__ import annotations


def left_from_progress(done: float, total: float,
                       busy_s: float) -> float | None:
    """From a progress bar: ``busy_s`` for ``done`` of ``total``. Nothing
    under 3 %, where the start-up cost still dominates."""
    if total <= 0 or done <= 0 or busy_s <= 0:
        return None
    share = min(1.0, done / total)
    if share < 0.03:
        return None
    return busy_s * (1.0 - share) / share
