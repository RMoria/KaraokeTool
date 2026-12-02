"""v1.0.191: runs sharing a place in the line take turns."""


def _item(name, run, seq, cls):
    return (0, 0.0, name, None, {"run": run, "seq": seq, "class": cls})


def test_the_interim_pass_and_the_reading_take_turns() -> None:
    from modules import work_queue

    found = [_item(f"r{n}", "read", 246, "cdg:read") for n in range(4)] + \
        [_item(f"f{n}", "finish", 246, "cdg:finish") for n in range(3)] + \
        [_item("old", "other", 100, "cdg:finish")]
    weights = {"cdg:read": 30.0, "cdg:finish": 600.0}
    order = [item[2] for item in work_queue.weight_order(found, weights,
                                                         False)]
    assert order == ["old", "r0", "f0", "r1", "f1", "r2", "f2", "r3"]
    # a computer at the top: the heavy first, still in turns
    order = [item[2] for item in work_queue.weight_order(found, weights,
                                                         True)]
    assert order[0] == "old" and order[1:3] in (["r0", "f0"], ["f0", "r0"])
    assert order[1:7:2] != order[2:8:2]


def test_one_run_keeps_its_order() -> None:
    from modules import work_queue

    found = [_item("a", "x", 5, "heavy"), _item("b", "x", 5, "light")]
    weights = {"heavy": 100.0, "light": 1.0}
    assert [item[2] for item in work_queue.weight_order(
        found, weights, False)] == ["b", "a"]
    assert [item[2] for item in work_queue.weight_order(
        found, weights, True)] == ["a", "b"]
