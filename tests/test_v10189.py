"""v1.0.189: the glyphs are learned beside the line (C.3/C.11)."""


def test_an_answer_only_hands_the_reading_on() -> None:
    import inspect

    from modules import cdg_survey

    source = inspect.getsource(cdg_survey.run)
    answer = source[source.index("def on_answer"):source.index(
        "def learn_all")]
    # v1.0.195: kept in the answer, learned beside
    assert "learn(table" not in answer and "keep_reading(" in answer
    assert "to_learn.put((name, disc" in answer
    learner = source[source.index("def learn_all"):]
    learner = learner[:learner.index("learner = threading")]
    assert "learn(table" in learner and "keep_reading(" not in learner
    assert source.index("to_learn.put(None)") < source.index(
        "_keep_table(table, table_file)\n    if not last_pass")
