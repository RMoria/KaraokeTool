"""v1.0.273: C.18 and C.19 take turns."""
from __future__ import annotations


def test_c19_takes_turns_with_c18() -> None:
    from modules import round_order

    found = [(0.0, 0.0, f"a{n}", None, {"label": f"#399 C.18 x{n}",
                                         "seq": 10, "run": "399",
                                         "id": f"a{n}", "kind": "lyrics"})
             for n in range(4)] + \
        [(0.0, 0.0, f"b{n}", None, {"label": f"#401 C.19 y{n}", "seq": 20,
                                     "run": "401", "id": f"b{n}",
                                     "kind": "carnaval_listen"})
         for n in range(2)]
    ids = [item[4]["id"] for item in
           round_order.order(found, {}, False, {"399": 9})]
    assert ids[:2] == ["b0", "b1"]
