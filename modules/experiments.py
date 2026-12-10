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
        # v1.0.92: the voice as the original minus the karaoke version
        TestAction("E.8", "e8_name", "e8_hint",
                   True, _difference, on_request=True),
        # v1.0.96: other singing aligners, on MainPC and Pav only
        TestAction("E.9", "e9_name", "e9_hint",
                   True, _aligners, on_request=True),
        # v1.0.99: murmel-flash (Dutch) against Whisper, on sung voices
        TestAction("E.10", "e10_name", "e10_hint",
                   True, _murmel, on_request=True),
        # v1.0.66: karaoke CDs (CD+G) as the truth
        TestAction("C.1", "cdg_truth_name", "cdg_truth_hint",
                   True, _cdg_truth, on_request=True),
        # v1.0.66: the karaoke CDs read and held against the lyrics - a
        # sample, and all of them
        TestAction("C.3", "cdg_survey_all_name", "cdg_survey_all_hint",
                   True, _cdg_all, on_request=True),
        # v1.0.75: one disc per font, to bring it to 100 %
        TestAction("C.5", "cdg_fonts_name", "cdg_fonts_hint",
                   True, _cdg_fonts, on_request=True),
        # v1.0.77: a larger set - five discs per font
        TestAction("C.6", "cdg_fonts5_name", "cdg_fonts5_hint",
                   True, _cdg_fonts5, on_request=True),
        # v1.0.169: the owner's collection of CDs on the storage
        TestAction("C.11", "c11_name", "c11_hint",
                   True, _cd_collection, on_request=True),
        # v1.0.182: the CDs at 100 % read again with the reader of now
        TestAction("C.12", "c12_name", "c12_hint",
                   True, _cdg_reread, on_request=True),
        # v1.0.196: the fixed yardstick of CDs at 100 %
        TestAction("C.13", "c13_name", "c13_hint",
                   True, _cdg_yardstick, on_request=True),
        # v1.0.206: the capitals of the songs at 100 %
        TestAction("C.14", "c14_name", "c14_hint",
                   True, _case_rules, on_request=True),
        # v1.0.79: the KaraFun videos towards 100 %
        TestAction("K.1", "karafun_check_name", "karafun_check_hint",
                   True, _karafun_check, on_request=True),
        # v1.0.84: the tags of the songs' music the same everywhere
        TestAction("C.7", "song_tags_name", "song_tags_hint",
                   True, _song_tags, on_request=True),
        # v1.0.91: listening against the karaoke CDs with vocals
        TestAction("C.8", "cdg_vocals_name", "cdg_vocals_hint",
                   True, _cdg_vocals, on_request=True),
        # v1.0.125: the discs at 100 % finished again, nothing moved
        TestAction("C.9", "c9_name", "c9_hint",
                   True, _cdg_recheck, on_request=True),
        # v1.0.152: the discs at 100 % read again with PARSeq and rapid
        TestAction("C.10", "c10_name", "c10_hint",
                   True, _cdg_parseq, on_request=True),
        # v1.0.130: the same for the KaraFun videos at 100 %
        TestAction("K.5", "k5_name", "k5_hint",
                   True, _karafun_recheck, on_request=True),
        # v1.0.153: the videos at 100 % read again with PARSeq and rapid
        TestAction("K.6", "k6_name", "k6_hint",
                   True, _video_parseq, on_request=True),
        # v1.0.167: the golden set as a fixed yardstick
        TestAction("K.8", "k8_name", "k8_hint",
                   True, _golden_measure, on_request=True),
        # v1.0.199: the fixed yardstick of KaraFun videos at 100 %
        TestAction("K.13", "k13_name", "k13_hint",
                   True, _karafun_yardstick, on_request=True),
        # v1.0.168: the KaraFun lines by their colours
        TestAction("K.10", "k10_name", "k10_hint",
                   True, _karafun_colour, on_request=True),
        # v1.0.148: the text readers together against the reviewers
        TestAction("E.13", "e13_name", "e13_hint",
                   True, _ocr_together, on_request=True),
        # v1.0.149: the same song at 100 % as the truth; the letters of
        # the CDs learned from the reviewers' answers
        TestAction("E.14", "e14_name", "e14_hint",
                   True, _counterpart, on_request=True),
        TestAction("E.15", "e15_name", "e15_hint",
                   True, _glyph_answers, on_request=True),
        # v1.0.215: a script on one helper, without a new version
        TestAction("E.17", "e17_name", "e17_hint",
                   True, _helper_script, on_request=True),
        # v1.0.230: a small language model on Pav's card, Pav kept for it
        TestAction("E.18", "e18_name", "e18_hint",
                   True, _llm_trial, on_request=True),
        # v1.0.232: the lyrics of the songs that have none yet
        TestAction("C.15", "c15_name", "c15_hint",
                   True, _lyrics_missing, on_request=True),
        # v1.0.237: help for the problem words (Word, word list, gap)
        TestAction("E.19", "e19_name", "e19_hint",
                   True, _word_help, on_request=True),
        # v1.0.242: what else the language model on Pav can do
        TestAction("E.20", "e20_name", "e20_hint",
                   True, _llm_more, on_request=True),
        # v1.0.243: the language model's rounds for the program
        TestAction("C.16", "c16_name", "c16_hint",
                   True, _llm_rounds, on_request=True),
        # v1.0.248: the problem words by the text around them
        TestAction("E.21", "e21_name", "e21_hint",
                   True, _problem_words, on_request=True),
        # v1.0.249: learning the timing from its own measurements
        TestAction("E.22", "e22_name", "e22_hint",
                   True, _timing_learn, on_request=True),
        # v1.0.254: every site's text of a song
        TestAction("C.17", "c17_name", "c17_hint",
                   True, _lyrics_versions, on_request=True),
        # v1.0.263: two ways of asking the language model, measured
        TestAction("E.23", "e23_name", "e23_hint",
                   True, _llm_rules_trial, on_request=True),
    ) + _private()


def background_actions() -> tuple:
    """v1.0.83: what the window starts from a button of its own (not in
    the test panel) but that runs like a test: C.4, the karaoke CDs to
    videos (the button on the video tab)."""
    from .test_panel import TestAction

    return (TestAction("C.4", "cdg_videos_name", "cdg_videos_hint",
                       True, _cdg_videos, on_request=True),)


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




def _aligners(context, report, cancelled) -> str:
    from . import aligners

    return aligners.run(context, report, cancelled)


def _ocr_together(context, report, cancelled) -> str:
    from . import ocr_together

    return ocr_together.run(context, report, cancelled)


def _cd_collection(context, report, cancelled) -> str:
    from . import cd_collection

    return cd_collection.run(context, report, cancelled)


def _cdg_yardstick(context, report, cancelled) -> str:
    from . import cdg_yardstick

    return cdg_yardstick.run(context, report, cancelled)


def _cdg_reread(context, report, cancelled) -> str:
    from . import cdg_reread

    return cdg_reread.run(context, report, cancelled)


def _karafun_colour(context, report, cancelled) -> str:
    from . import karafun_colour_check

    return karafun_colour_check.run(context, report, cancelled)


def _karafun_yardstick(context, report, cancelled) -> str:
    from . import karafun_yardstick

    return karafun_yardstick.run(context, report, cancelled)


def _helper_script(context, report, cancelled) -> str:
    from . import helper_script

    return helper_script.run(context, report, cancelled)


def _word_help(context, report, cancelled) -> str:
    from . import word_help

    return word_help.run(context, report, cancelled)


def _lyrics_missing(context, report, cancelled) -> str:
    from . import lyrics_missing

    return lyrics_missing.run(context, report, cancelled)


def _lyrics_versions(context, report, cancelled) -> str:
    from . import lyrics_versions

    return lyrics_versions.run(context, report, cancelled)


def _timing_learn(context, report, cancelled) -> str:
    from . import timing_learn

    return timing_learn.run(context, report, cancelled)


def _llm_rules_trial(context, report, cancelled) -> str:
    from . import llm_rules_trial

    return llm_rules_trial.run(context, report, cancelled)


def _problem_words(context, report, cancelled) -> str:
    from . import problem_words

    return problem_words.run(context, report, cancelled)


def _llm_rounds(context, report, cancelled) -> str:
    from . import llm_rounds

    return llm_rounds.run(context, report, cancelled)


def _llm_more(context, report, cancelled) -> str:
    from . import llm_more

    return llm_more.run(context, report, cancelled)


def _llm_trial(context, report, cancelled) -> str:
    from . import llm_trial

    return llm_trial.run(context, report, cancelled)


def _case_rules(context, report, cancelled) -> str:
    from . import case_rules

    return case_rules.run(context, report, cancelled)


def _golden_measure(context, report, cancelled) -> str:
    from . import golden_measure

    return golden_measure.run(context, report, cancelled)


def _video_parseq(context, report, cancelled) -> str:
    from . import video_parseq_check

    return video_parseq_check.run(context, report, cancelled)


def _cdg_parseq(context, report, cancelled) -> str:
    from . import cdg_parseq_check

    return cdg_parseq_check.run(context, report, cancelled)


def _counterpart(context, report, cancelled) -> str:
    from . import counterpart_check

    return counterpart_check.run(context, report, cancelled)


def _glyph_answers(context, report, cancelled) -> str:
    from . import glyph_answers

    return glyph_answers.run(context, report, cancelled)


def _murmel(context, report, cancelled) -> str:
    from . import murmel_trial

    return murmel_trial.run(context, report, cancelled)


def _difference(context, report, cancelled) -> str:
    from . import difference

    return difference.run(context, report, cancelled)


def _karafun_recheck(context, report, cancelled) -> str:
    from . import karafun_recheck

    return karafun_recheck.run(context, report, cancelled)


def _cdg_recheck(context, report, cancelled) -> str:
    from . import cdg_recheck

    return cdg_recheck.run(context, report, cancelled)


def _cdg_vocals(context, report, cancelled) -> str:
    from . import cdg_vocals

    return cdg_vocals.run(context, report, cancelled)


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


def _cdg_truth(context, report, cancelled) -> str:
    from . import cdg_truth

    return cdg_truth.run(context, report, cancelled)


def _cdg_all(context, report, cancelled) -> str:
    from . import cdg_survey

    return cdg_survey.run_all(context, report, cancelled)


def _cdg_fonts(context, report, cancelled) -> str:
    from . import cdg_fonts

    return cdg_fonts.run(context, report, cancelled)


def _cdg_fonts5(context, report, cancelled) -> str:
    from . import cdg_fonts

    return cdg_fonts.run(context, report, cancelled, per_font=5,
                         code="C.6")


def _song_tags(context, report, cancelled) -> str:
    from . import song_tags

    return song_tags.run(context, report, cancelled)


def _karafun_check(context, report, cancelled) -> str:
    from . import karafun_check

    return karafun_check.run(context, report, cancelled)


def _cdg_videos(context, report, cancelled) -> str:
    from . import cdg_videos

    return cdg_videos.run(context, report, cancelled)
