"""v1.0.352: what a round on a helper says of itself in the window.

The owner, 29 December: "de meldingen song x/20 zijn niet duidelijk, maak de
melding uitgebreider, zodat ik kan zien wat het doet". A sentence in the
helper's language; the helper puts the time and its lane before it
(:func:`modules.run_code.timed`). It is a sign of life as well: a round that
says nothing for long is taken for one that hangs.
"""
from __future__ import annotations

from .translations import t


def tell(key: str, **values) -> None:
    print(t(key).format(**values), flush=True)
