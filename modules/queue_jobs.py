"""Every kind of job the program puts in the work queue, in one place
(v1.0.19): the helper takes what is listed here, the program the same.
v1.0.20: besides the tests, a separation of ordinary work
(:mod:`modules.shared_work`).

A kind is ``(handler, name)``: the handler does one round from plain
data, ``handler(job, queue, stop) -> answer``. Modules are imported when
asked, so a helper without the Qt window never loads it.
"""
from __future__ import annotations

from typing import Callable


def handlers() -> dict[str, Callable]:
    """Kind -> handler, for all tests and the shared separation."""
    from . import block_trial, jamendo_trial, musdb_trial, separation_trial
    from . import diagnose, shared_work, stem_trial, video_trial
    from . import ocr_experiment, video_experiment, video_learning
    from . import pc_compare, video_on_original

    from . import plugins

    found = {separation_trial.JOB_KIND: separation_trial.run_round,
            shared_work.JOB_KIND: shared_work.run_round,
            shared_work.RENDER_KIND: shared_work.run_render_round,
            diagnose.JOB_KIND: diagnose.run_round,
            block_trial.JOB_KIND: block_trial.run_round,
            stem_trial.PREP_KIND: stem_trial.prep_round,
            jamendo_trial.JOB_KIND: jamendo_trial.run_round,
            musdb_trial.JOB_KIND: musdb_trial.run_round,
            video_trial.JOB_KIND: video_trial.run_round,
            # v1.0.34: experiment E.1 (modules.experiments)
            video_experiment.RENDER_KIND: video_experiment.render_round,
            # v1.0.36: experiment E.2
            video_learning.JOB_KIND: video_learning.run_round,
            # v1.0.45: experiment E.3
            ocr_experiment.JOB_KIND: ocr_experiment.run_round,
            # v1.0.55: 1.5.23, the computers compared
            pc_compare.JOB_KIND: pc_compare.run_round,
            # v1.0.59: experiment E.7, an original alone
            video_on_original.JOB_KIND: video_on_original.run_round}
    # v1.0.64: the rounds of private parts
    found.update(plugins.registry().kinds)
    return found
