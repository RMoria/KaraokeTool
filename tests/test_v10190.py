"""v1.0.190: C.11's last pass every 5 portions beside the reading (C.11T,
what was learned while reading, beginning with what was read), and at
the end over every disc read that is not complete."""
import json
import types


def test_the_rounds_of_the_pass_draw_as_the_reading_does() -> None:
    import inspect

    from modules import cdg_survey, work_queue

    assert "SEQ_AS if SEQ_AS is not None else record[\"seq\"]" in \
        inspect.getsource(work_queue._run_jobs)
    source = inspect.getsource(cdg_survey.final_pass)
    assert "learned = progress.learned() or not learn_first" in source
    assert "if learn_first:\n        table.forget_words()" in source


def test_the_interim_pass_runs_as_a_test_beside(monkeypatch,
                                               tmp_path) -> None:
    from modules import cd_collection as cc
    from modules import test_board, test_child, work_queue

    queue = types.SimpleNamespace(root=tmp_path)
    queue.ensure = lambda: queue
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(test_board, "run_of", lambda code: 246)
    called = {}

    def run(action, context, report, cancelled, target=None):
        called.update(code=action.code, target=target)
        return "Tussenronde: 3"

    monkeypatch.setattr(test_child, "run", run)
    beside = cc.Interim(object(), lambda: False)
    assert beside.start()
    beside.join()
    assert called == {"code": "C.11T",
                      "target": "modules.cd_collection:interim"}
    assert json.loads((tmp_path / cc.INTERIM_STATE).read_text())["seq"] \
        == 246
    assert not beside.busy() and beside.start()
    beside.join()
