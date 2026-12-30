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
    from . import cdg_survey, cdg_videos, pc_compare, video_on_original
    from . import aligners, carnaval_listen, difference, video_check, \
        murmel_trial, karaoke_better
    from . import dutch_listeners, heard_timing, separation_new
    from . import aligner_trial, own_reader, song_names, sure_trial, torch_new, two_readers, word_set
    from . import cdg_parseq_check, ocr_together, video_parseq_check
    from . import karafun_colour_check, storage_host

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
            video_on_original.JOB_KIND: video_on_original.run_round,
            # v1.0.66: C.2/C.3, the karaoke CDs read
            cdg_survey.JOB_KIND: cdg_survey.run_round,
            # v1.0.83: the final pass of the karaoke CDs on the helpers
            cdg_survey.FINISH_KIND: cdg_survey.run_finish_round,
            # v1.0.185: the lyrics fetched by the helpers
            cdg_survey.LYRICS_KIND: cdg_survey.run_lyrics_round,
            # v1.0.68: C.4, karaoke CDs to videos
            cdg_videos.JOB_KIND: cdg_videos.run_round,
            # v1.0.92: experiment E.8, the voice as original minus karaoke
            difference.JOB_KIND: difference.run_round,
            # v1.0.96: experiment E.9, other singing aligners
            aligners.JOB_KIND: aligners.run_round,
            # v1.0.99: experiment E.10, murmel-flash against Whisper
            murmel_trial.JOB_KIND: murmel_trial.run_round,
            # v1.0.295: the trials of the update check (E.25, E.27, E.28)
            dutch_listeners.JOB_KIND: dutch_listeners.run_round,
            separation_new.JOB_KIND: separation_new.run_round,
            # v1.0.335: the listeners with their certainty (E.32)
            sure_trial.JOB_KIND: sure_trial.run_round,
            # v1.0.337: the lyrics laid on the voice (E.33)
            heard_timing.JOB_KIND: heard_timing.run_round,
            # v1.0.346: E.34 and E.35
            word_set.MAKE: word_set.make_round,
            word_set.READ: word_set.read_round,
            own_reader.JOB_KIND: own_reader.run_round,
            aligner_trial.JOB_KIND: aligner_trial.run_round,
            song_names.JOB_KIND: song_names.run_round,
            # v1.0.350: C.22, the open words read by two readers more
            two_readers.JOB_KIND: two_readers.run_round,
            torch_new.JOB_KIND: torch_new.run_round,
            # v1.0.270: C.19, the carnival songs listened to
            carnaval_listen.JOB_KIND: carnaval_listen.run_round,
            # v1.0.292: a better karaoke version when nothing else waits
            karaoke_better.JOB_KIND: karaoke_better.run_round,
            # v1.0.99: K.1's finishing on the helpers
            video_check.FINISH_KIND: video_check.run_finish_round,
            # v1.0.148: experiment E.13, the text readers together
            ocr_together.JOB_KIND: ocr_together.run_round,
            # v1.0.152: C.10, the discs at 100 % read with PARSeq
            cdg_parseq_check.JOB_KIND: cdg_parseq_check.run_round,
            # v1.0.153: K.6, the videos at 100 % read with PARSeq
            video_parseq_check.JOB_KIND: video_parseq_check.run_round,
            # v1.0.168: K.10, the KaraFun lines by their colours
            karafun_colour_check.JOB_KIND: karafun_colour_check.run_round,
            # v1.0.185: work done by the computer of the storage
            storage_host.JOB_KIND: storage_host.run_round}
    # v1.0.64: the rounds of private parts
    found.update(plugins.registry().kinds)
    return found
