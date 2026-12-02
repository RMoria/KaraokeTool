"""v1.0.195: readings kept at once; runs in one place share the lanes."""
import json


def _item(name, run, seq, cls):
    return (0, 0.0, name, None, {"run": run, "seq": seq, "class": cls})


def test_the_run_with_fewer_lanes_goes_first() -> None:
    from modules import work_queue

    found = [_item(f"r{n}", "read", 246, "cdg:read") for n in range(4)] + \
        [_item(f"f{n}", "finish", 246, "cdg:finish") for n in range(4)]
    weights = {"cdg:read": 30.0, "cdg:finish": 600.0}
    order = [item[2] for item in work_queue.weight_order(
        found, weights, False, {"finish": 3, "read": 0})]
    # the reading has none busy, the pass three: three reads first
    assert order[:4] == ["r0", "r1", "r2", "r3"] or \
        order[:3] == ["r0", "r1", "r2"]
    assert order.index("f0") > order.index("r2")
    # without lanes busy: in turns, as before
    order = [item[2] for item in work_queue.weight_order(found, weights,
                                                         False)]
    assert order[:4] == ["r0", "f0", "r1", "f1"]


def test_the_queue_counts_its_lanes_per_run(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path).ensure()
    for name, run in (("a", "x"), ("b", "x"), ("c", "y")):
        (queue.claimed / f"{name}.json").write_text(json.dumps(
            {"id": name, "run": run}))
    assert queue.busy_by_run() == {"x": 2, "y": 1}
    assert work_queue._shared_place([_item("a", "x", 1, "c"),
                                     _item("b", "y", 1, "c")])
    assert not work_queue._shared_place([_item("a", "x", 1, "c"),
                                         _item("b", "y", 2, "c")])


def test_a_reading_is_kept_when_it_comes() -> None:
    import inspect

    from modules import cdg_survey

    source = inspect.getsource(cdg_survey.run)
    answer = source[source.index("def on_answer"):source.index(
        "def learn_all")]
    assert answer.index("keep_reading(") < answer.index("to_learn.put(")
    learner = source[source.index("def learn_all"):]
    assert "behind > LEARN_BEHIND_MAX" in learner
    assert cdg_survey.LEARN_BEHIND_MAX == 200
