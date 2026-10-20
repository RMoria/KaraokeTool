"""Experiments: trials that are not one of the tests (v1.0.34).

They have a place of their own in the test panel, below the tests: never
ticked with "all", not counted with the tests, and each lives in one
module of its own - taking one out is taking out its line here and its
module.
"""
from __future__ import annotations


def actions() -> tuple:
    """The experiments, as actions of the test panel."""
    from .test_panel import TestAction

    return (
        # v1.0.34: the video reader against the JamendoLyrics hand timing.
        TestAction("E.1", "video_experiment_name", "video_experiment_hint",
                   True, _video_reader, on_request=True),
        # v1.0.36: the video reader learns from the videos with a truth.
        TestAction("E.2", "video_learning_name", "video_learning_hint",
                   True, _video_learning, on_request=True),
        # v1.0.45: the newest text reader against the current one.
        TestAction("E.3", "ocr_experiment_name", "ocr_experiment_hint",
                   True, _ocr_compare, on_request=True),
        # v1.0.59: karaoke videos laid on the original through their text
        TestAction("E.6", "vo_own_name", "vo_own_hint",
                   True, _video_on_own, on_request=True),
        TestAction("E.7", "vo_alone_name", "vo_alone_hint",
                   True, _video_on_alone, on_request=True),
    ) + _private()


def _private() -> tuple:
    """v1.0.50: the experiments of the private parts (:mod:`modules.
    plugins`), when they are there."""
    from . import plugins

    out = []
    for build in plugins.registry().tests:
        try:
            out.append(build())
        except Exception:  # noqa: BLE001 - a plug-in, not the panel
            pass
    return tuple(out)


def _video_reader(context, report, cancelled) -> str:
    from . import video_experiment

    return video_experiment.run(context, report, cancelled)


def _video_learning(context, report, cancelled) -> str:
    from . import video_learning

    return video_learning.run(context, report, cancelled)


def _ocr_compare(context, report, cancelled) -> str:
    from . import ocr_experiment

    return ocr_experiment.run(context, report, cancelled)


def _video_on_own(context, report, cancelled) -> str:
    from . import video_on_original

    return video_on_original.run_own(context, report, cancelled)


def _video_on_alone(context, report, cancelled) -> str:
    from . import video_on_original

    return video_on_original.run_alone(context, report, cancelled)
