"""v1.0.193: a pass beside a test gets no trial."""


def test_no_trial_beside_a_test(monkeypatch, tmp_path) -> None:
    from modules import work_queue

    made = []

    class Trial:
        faults = []

        def __init__(self, jobs):
            made.append(1)
            self.rest = []

    monkeypatch.setattr(work_queue, "Trial", Trial)
    monkeypatch.setattr(work_queue, "is_new_test", lambda test: True)
    import inspect

    def fake(*a, **k):
        return {}

    fake.__signature__ = inspect.signature(work_queue._run_jobs)
    monkeypatch.setattr(work_queue, "_run_jobs", fake)
    queue = work_queue.Queue(tmp_path).ensure()
    monkeypatch.setattr(work_queue, "SEQ_AS", 246)
    work_queue.run_jobs(queue, [], "1", {}, lambda answer: None,
                        lambda: False, test="C.11T")
    assert made == []
    monkeypatch.setattr(work_queue, "SEQ_AS", None)
    work_queue.run_jobs(queue, [], "1", {}, lambda answer: None,
                        lambda: False, test="C.11T")
    assert made == [1]
