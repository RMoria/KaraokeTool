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
        # v1.0.153: the videos at 100 % read again with PARSeq and rapid
        TestAction("K.6", "k6_name", "k6_hint",
                   True, _video_parseq, on_request=True),
        # v1.0.167: the golden set as a fixed yardstick
        TestAction("K.8", "k8_name", "k8_hint",
                   True, _golden_measure, on_request=True),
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
        # v1.0.269: the karaoke videos that are not KaraFun's
        TestAction("V.1", "v1_name", "v1_hint",
                   True, _other_videos, on_request=True),
        # v1.0.268: the carnival songs of the owner
        TestAction("C.18", "c18_name", "c18_hint",
                   True, _carnaval, on_request=True),
        # v1.0.270: and listened to
        TestAction("C.19", "c19_name", "c19_hint",
                   True, _carnaval_listen, on_request=True),
        # v1.0.293: the carnival songs' lyrics by what was heard
        TestAction("C.21", "c21_name", "c21_hint",
                   True, _lyrics_heard, on_request=True),
        # v1.0.364: Qwen hears the loose songs, on the storage
        TestAction("C.23", "c23_name", "c23_hint",
                   True, _qwen_listen, on_request=True),
        # v1.0.284: the songs without text on the screen, listened to
        TestAction("C.20", "c20_name", "c20_hint",
                   True, _listen_rest, on_request=True),
        # v1.0.350: the open words read by the own reader and OpenOCR 2
        TestAction("C.22", "c22_name", "c22_hint",
                   True, _two_readers, on_request=True),
        # v1.0.282: the OCR proof
        TestAction("E.24", "e24_name", "e24_hint",
                   True, _ocr_proof, on_request=True),
        TestAction("E.23", "e23_name", "e23_hint",
                   True, _llm_rules_trial, on_request=True),
        # v1.0.295: the new models and versions of the update check
        TestAction("E.25", "e25_name", "e25_hint",
                   True, _dutch_listeners, on_request=True),
        TestAction("E.26", "e26_name", "e26_hint",
                   True, _llm_new_models, on_request=True),
        TestAction("E.27", "e27_name", "e27_hint",
                   True, _separation_new, on_request=True),
        TestAction("E.28", "e28_name", "e28_hint",
                   True, _torch_new, on_request=True),
        # v1.0.297: the Qwen models together, on a new set
        TestAction("E.29", "e29_name", "e29_hint",
                   True, _llm_combo, on_request=True),
        # v1.0.310: the newer Qwen models on E.29's set
        TestAction("E.31", "e31_name", "e31_hint",
                   True, _llm_qwen_new, on_request=True),
        # v1.0.335: how sure the listeners were, tried in many ways
        TestAction("E.32", "e32_name", "e32_hint",
                   True, _sure_trial, on_request=True),
        # v1.0.337: the songs heard timed per line, word and syllable
        TestAction("E.33", "e33_name", "e33_hint",
                   True, _heard_timing, on_request=True),
        # v1.0.344: new text readers, and the program's own
        TestAction("E.34", "e34_name", "e34_hint",
                   True, _word_set, on_request=True),
        TestAction("E.35", "e35_name", "e35_hint",
                   True, _own_reader, on_request=True),
        # v1.0.365: one song, one name
        TestAction("C.24", "c24_name", "c24_hint",
                   True, _song_names, on_request=True),
        # v1.0.366: the intros of producers off the loose songs
        TestAction("C.25", "c25_name", "c25_hint",
                   True, _intros, on_request=True),
        # v1.0.367: the versions to sing along with
        TestAction("C.26", "c26_name", "c26_hint",
                   True, _sing_along, on_request=True),
        # v1.0.363: another aligner beside the two
        TestAction("E.36", "e36_name", "e36_hint",
                   True, _aligner_trial, on_request=True),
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
            made = build()
        except Exception:  # noqa: BLE001 - a plug-in, not the panel
            continue
        # v1.0.271: a part may bring more tests at once
        out.extend(made if isinstance(made, (list, tuple)) else [made])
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


def _dutch_listeners(context, report, cancelled) -> str:
    from . import dutch_listeners

    return dutch_listeners.run(context, report, cancelled)


def _heard_timing(context, report, cancelled) -> str:
    from . import heard_timing

    return heard_timing.run(context, report, cancelled)


def _word_set(context, report, cancelled) -> str:
    from . import word_set

    return word_set.run(context, report, cancelled)


def _two_readers(context, report, cancelled) -> str:
    from . import two_readers

    return two_readers.run(context, report, cancelled)


def _own_reader(context, report, cancelled) -> str:
    from . import own_reader

    return own_reader.run(context, report, cancelled)


def _qwen_listen(context, report, cancelled) -> str:
    from . import qwen_listen

    return qwen_listen.run(context, report, cancelled)


def _song_names(context, report, cancelled) -> str:
    from . import song_names

    return song_names.run(context, report, cancelled)


def _intros(context, report, cancelled) -> str:
    from . import intros

    return intros.run(context, report, cancelled)


def _sing_along(context, report, cancelled) -> str:
    from . import sing_along

    return sing_along.run(context, report, cancelled)


def _aligner_trial(context, report, cancelled) -> str:
    from . import aligner_trial

    return aligner_trial.run(context, report, cancelled)


def _sure_trial(context, report, cancelled) -> str:
    from . import sure_trial

    return sure_trial.run(context, report, cancelled)


def _llm_new_models(context, report, cancelled) -> str:
    from . import llm_new_models

    return llm_new_models.run(context, report, cancelled)


def _separation_new(context, report, cancelled) -> str:
    from . import separation_new

    return separation_new.run(context, report, cancelled)


def _llm_qwen_new(context, report, cancelled) -> str:
    from . import llm_qwen_new

    return llm_qwen_new.run(context, report, cancelled)


def _llm_combo(context, report, cancelled) -> str:
    from . import llm_combo

    return llm_combo.run(context, report, cancelled)


def _torch_new(context, report, cancelled) -> str:
    from . import torch_new

    return torch_new.run(context, report, cancelled)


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


def _other_videos(context, report, cancelled) -> str:
    from . import video_check

    return video_check.run(context, report, cancelled,
                             code=video_check.OTHER_CODE, pick="other")


def _lyrics_heard(context, report, cancelled) -> str:
    from . import carnaval_lyrics_heard

    return carnaval_lyrics_heard.run(context, report, cancelled)


def _listen_rest(context, report, cancelled) -> str:
    from . import listen_rest

    return listen_rest.run(context, report, cancelled)


def _ocr_proof(context, report, cancelled) -> str:
    from . import ocr_proof

    return ocr_proof.run(context, report, cancelled)


def _carnaval_listen(context, report, cancelled) -> str:
    from . import carnaval_listen

    return carnaval_listen.run(context, report, cancelled)


def _carnaval(context, report, cancelled) -> str:
    from . import carnaval_mp3

    return carnaval_mp3.run(context, report, cancelled)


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


def _cdg_videos(context, report, cancelled) -> str:
    from . import cdg_videos

    return cdg_videos.run(context, report, cancelled)
