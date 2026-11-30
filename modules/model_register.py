"""The register of switchable models (B361).

Every idea that has ever been built into the timing and the coupling
stands here by code, with a level, a neutral replacement and a state.
Its name and the reason for its state are texts on screen, so they live
in ``translations.py`` under ``model_name_<key>`` and
``model_reason_<key>``.
There are two reasons for this register.

The first is the user's rule: a model that turns out to be worth nothing
is **switched off, not removed**. The idea behind it is usually good for
something, so it stays in the code, it stays in this list and it keeps
taking part in the measurements - only neutralised. B360 taught what
happens when knowledge about models lives in temporary test code: it
drifts away from the real thing without anyone noticing.

The second is the measurement itself. The big trial (1.5.10) reads this
register, so the matrix is symmetrical: for a model that is ON it
measures what switching it off costs, and for a model that is OFF what
switching it on would deliver. A switched-off idea therefore reports
itself the moment it does turn out to be worth something on new songs.

How switching off works: every model carries a list of ``(module,
attribute, replacement)`` - the same shape the leave-one-out has used
since v0.111.0. :func:`apply_disabled` installs those replacements once
at startup for everything that is off. That is monkey-patching in a
running program, which deserves a word of justification: the
alternative, an ``if`` at every call site, would mean twenty places in
five modules, each with its own idea of what "neutral" means. One table
that both the app and the measurement read is easier to check and
impossible to get out of step - and getting out of step is exactly what
B360 was about. Every switch-off is logged by name at startup, so a
model is never silently off.

Not to be confused with :mod:`modules.models`, which is about the large
optional libraries (Demucs, wav2vec2).

The measured value per model is in ``docs/modelmatrix.md``; the
reasoning behind a state is in ``docs/development_log.md``.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

#: Level a model works on; determines where it lands in the matrix.
#: ``view`` models only feed the coupling editor, never the times - the
#: ruler cannot see those, so they are measured on coverage.
LEVELS = ("blok", "zin", "koppeling", "woord", "venster")


@dataclass(frozen=True)
class Model:
    """One switchable idea.

    The fields are ids only. What a person reads - the name, the level
    word and the reason - comes out of the translation layer at the
    moment it is shown, through the ``display_*`` properties. The
    register is built before the interface language is known, so a
    text fetched while building would stay in the language of that
    moment for good.
    """

    #: The B-number(s), e.g. "B329/332/340". Unique, and the key used by
    #: the settings and the measurement history.
    code: str
    #: One of :data:`LEVELS`; an id, not a text on screen.
    level: str
    #: Default state. Off means: measured and kept, but not running.
    default_on: bool = True
    #: ``(module, attribute, replacement)``; a replacement has to accept
    #: the same arguments as the real function.
    targets: tuple = field(default_factory=tuple)

    @property
    def key(self) -> str:
        """The code as the tail of a translation key ("B329/332/340" ->
        "b329_332_340")."""
        return self.code.lower().replace("/", "_")

    @property
    def display_name(self) -> str:
        """Short name in the tables, in the interface language."""
        from .translations import t
        return t(f"model_name_{self.key}")

    @property
    def display_level(self) -> str:
        """The level as a word, in the interface language."""
        from .translations import t
        return t(f"model_level_{self.level}")

    @property
    def display_reason(self) -> str:
        """Why it is off, in the interface language; empty when none.

        Ends up in the startup log and in the matrix, so a state is
        never anonymous. A model has a reason when the translation table
        carries ``model_reason_<key>``. A reason that names another model
        does so by its key (``{b336}``) and gets its code filled in here:
        a code is data, and the translation table holds no B-numbers.
        """
        from .translations import TRANSLATIONS, t
        key = f"model_reason_{self.key}"
        if key not in TRANSLATIONS["nl"]:
            return ""
        return t(key).format(**{m.key: m.code for m in register()})

    @property
    def label(self) -> str:
        """Code plus name, as the reports print it (translated)."""
        return f"{self.code} {self.display_name}"


def _build() -> tuple[Model, ...]:
    """The register, built late so the imports stay circular-free."""
    from . import listen_again as again
    from . import align
    from . import pipeline
    from . import whisper as whisper_module
    from . import song_text as song
    from . import timing as tim
    from . import timing_rules as rules

    # B373: ``lyrics=`` was added, so the replacement has to swallow it too.
    same = lambda segments, *a, **k: segments                    # noqa: E731
    real_arbitrate = rules.arbitrate_anchors
    real_align = song.align_lyrics

    def without_block_border(candidates):
        # Everything in the same (virtual) block: then a later anchor can
        # push away an earlier anchor from another block (B250/B251).
        from dataclasses import replace as _replace
        return real_arbitrate([_replace(c, block=0) for c in candidates])

    def without_filler_round(lyrics, segments, skip_filler=False,
                             priority_lines=None):
        # B213: let filler words simply take part in the main alignment.
        return real_align(lyrics, segments, skip_filler=False,
                          priority_lines=priority_lines)

    real_hallucinations = pipeline._filter_hallucinations

    def without_song_wide(segments, *args, **kwargs):
        # B536: switching this model off may not take B141 and B514 with
        # it. Those live in the same function and were measured on their
        # own; the model is named after B258/B285 and only those two go.
        kwargs["song_wide"] = False
        return real_hallucinations(segments, *args, **kwargs)

    return (
        Model("B250/B251", "blok",
              targets=((rules, "arbitrate_anchors", without_block_border),)),
        # B522/B529: the switch has to sit on the function the pipeline
        # really calls. ``implausible_anchors`` became a wrapper and
        # ``sanitize_timing`` calls ``implausible_and_overlong``
        # directly, so switching the old name off changed nothing at all
        # - and then the matrix reports 0.00 s for this model and the
        # conclusion "that check does nothing" is a measuring error.
        Model("B329/332/340", "zin",
              targets=((tim, "implausible_and_overlong",
                        lambda *a, **k: (set(), set())),)),
        Model("B332", "zin",
              targets=((tim, "phrase_period", lambda *a, **k: None),)),
        Model("B329", "zin",
              targets=((tim, "reference_durations", lambda *a, **k: {}),)),
        Model("B330/B351", "zin",
              targets=((tim, "snap_to_onsets",
                        lambda lines, *a, **k: tuple(lines)),)),
        Model("B351", "zin",
              targets=((tim, "_onset_before_start", lambda *a, **k: None),)),
        Model("B336", "zin",
              targets=((tim, "tail_over_windows", lambda *a, **k: None),)),
        Model("B334", "zin",
              targets=((pipeline, "_drop_repetition_loop", same),)),
        Model("B342", "zin",
              targets=((pipeline, "_merge_boundary_duplicates", same),)),
        Model("B343", "zin",
              targets=((pipeline, "_drop_phantom_words", same),)),
        # B377: the vocal stem as referee. If a segment sits on no
        # measured singing at all, it is not singing - not even when the
        # text comes word for word from the lyrics (the prompt echo).
        Model("B377", "koppeling",
              targets=((pipeline, "_drop_unsung_segments",
                        lambda ctx, segments, *a, **k: segments),)),
        # B536: OFF since v0.150.0, and that was a surprise. The filter
        # throws away segments that look like a hallucination of the
        # model, and on the benchmark set it costs more than it saves:
        # switching it off gave -0.14 s over all projects with hand
        # timing, measured twice (26 and 31 August, 1.5.9). On "Lied T
        # " it is not a nuance but the main defect: 17.29 s
        # error with it on against 7.28 s with it off, and the damage to
        # lines the user never touched falls from 7.47 s to 0.69 s. It
        # does earn its keep somewhere - "Lied I" goes
        # from 1.81 s to 4.34 s without it - so off, not gone: the trial
        # keeps taking it along and reports the day it turns.
        Model("B258/B285", "koppeling", default_on=False,
              targets=((pipeline, "_filter_hallucinations",
                        without_song_wide),)),
        Model("B307/B337", "koppeling",
              targets=((pipeline, "_filter_hallucinations_in_position",
                        lambda segments, *a, **k: segments),)),
        # B536: ON again since v0.150.0. It was off from v0.115.0
        # because it cost 0.13 s on the benchmark set of the day, but
        # the set and the steps around it have both grown since; on
        # 26 and 31 August the leave-out trial (1.5.9) measured it the
        # other way round, twice: -0.18 s WITH it on. A model that is
        # off keeps being measured every run precisely so a verdict from
        # thirty versions ago cannot quietly stay standing.
        Model("B213", "koppeling",
              targets=((song, "align_lyrics", without_filler_round),)),
        Model("B276", "koppeling",
              targets=((pipeline, "_filler_priority_lines",
                        lambda ctx: frozenset()),)),
        Model("B159", "koppeling",
              targets=((song, "trim_tail_matches",
                        lambda aligned, *a, **k: tuple(aligned)),)),
        Model("B121", "koppeling",
              targets=((pipeline, "_pins_for_transcript",
                        lambda *a, **k: {}),)),
        Model("B313", "koppeling",
              targets=((pipeline, "_place_skipped_on_energy",
                        lambda ctx, a: a),)),
        # B380: take an impossible line duration from the same line
        # elsewhere in the song. Where the biggest error sits (repeated
        # lines, 1.89 s against 0.48 s) the solution sits too: of those
        # lines there is a well measured copy elsewhere.
        # OFF, with reason. The idea is right - a repeated line IS well
        # measured elsewhere in the song - but this one builds its
        # templates from the OUTPUT of the sentence coupling, and that is
        # exactly the step that is broken in an outro. Measured on
        # "Lied K": four "instances" of exactly 1.00 s,
        # which is not a measurement but the floor from sanitize_timing, and
        # nine instances with a spread of 1.48. The template should come
        # from the TRANSCRIPTION TIMES (the original side), through the
        # coupling map. Off instead of gone: the trial keeps taking it
        # along every run and reports the moment it IS worth something.
        Model("B392", "zin",
              targets=((tim, "windows_between",
                        lambda count, windows, after, before: None),)),
        Model("B380", "zin", default_on=False,
              targets=((pipeline, "_retime_from_templates",
                        lambda ctx, timed: timed),)),
        Model("B234/B347", "woord",
              targets=((tim, "distribute_over_windows",
                        lambda line, *a, **k: line),)),
        Model("B241", "woord",
              targets=((tim, "apply_phonetic_timing",
                        lambda lines, *a, **k: tuple(lines)),)),
        # These two only feed the coupling view and not the times; the
        # yardstick cannot see them by definition and scores them on
        # coverage.
        Model("B191", "venster",
              targets=((song, "extend_coupling",
                        lambda text, transcript, base, claimed, **k:
                        [base]),)),
        Model("B228", "venster",
              targets=((song, "creative_couplings",
                        lambda texts, transcript, targets, **k:
                        [list(x) for x in targets]),)),
        # v1.0.13: what "Listen again" and the known text of step 1.1 may
        # offer. They only shape what is laid on or offered, so they
        # count as view models: the yardstick on a stored transcription
        # cannot see them, 1.5.13 measures them from the start.
        Model("B578", "venster",
              targets=((again, "squeezed", lambda words, lines: []),
                       (again, "coverage", lambda *a, **k: None))),
        Model("B579", "venster",
              targets=((again, "unlike_elsewhere",
                        lambda *a, **k: []),)),
        Model("B580", "venster",
              targets=((again, "on_singing", lambda *a, **k: None),)),
        Model("B581", "zin",
              targets=((pipeline, "_made_starts",
                        lambda segments: frozenset()),)),
        # B583: a hint per cut piece. Off at first - B424 measured the
        # whole text as the better hint. ON since v1.0.15: the second
        # 1.5.13 night (27 September) measured +0.014 s over 22 songs,
        # and +0.029 s on the third of the songs it was not chosen on.
        Model("B583", "venster",
              targets=((pipeline, "_placed_for_prompts",
                        lambda *a, **k: None),)),
        # B595: anchors that cram their lines lose their anchor. ON since
        # v1.0.15: small (+0.004 s on its own) but one song better and
        # none worse, and with B583 it leaves 44 lines worse where B583
        # alone leaves 53 (1.5.13, 27 September).
        Model("B595", "zin",
              targets=((tim, "unstack_anchors",
                        lambda kept, floors, weights, fixed=frozenset():
                        dict(kept)),)),
        # v1.0.15: blocks that come back, timed together. All four off
        # until test 1.5.15 has measured them against the hand timings,
        # each on its own and together (see ``block_timing``).
        Model("B602", "blok", default_on=False,
              targets=((pipeline, "_fill_linked_blocks",
                        lambda ctx, timed, *a, **k: timed),)),
        Model("B603", "blok", default_on=False,
              targets=((pipeline, "_fuse_linked_blocks",
                        lambda ctx, timed, *a, **k: timed),)),
        Model("B604", "blok", default_on=False,
              targets=((pipeline, "_place_blocks",
                        lambda ctx, timed, *a, **k: timed),)),
        Model("B605", "woord", default_on=False,
              targets=((pipeline, "_lyrics_first",
                        lambda ctx, timed, *a, **k: timed),)),
        # v1.0.23: the text laid on the voice between the heard lines,
        # in one piece per stretch. Off until test 1.5.20 has measured it.
        Model("B651", "woord", default_on=False,
              targets=((pipeline, "_lyrics_between_anchors",
                        lambda ctx, timed, *a, **k: timed),)),
        # v1.0.22: the models on the other stems - the drums, the lead
        # voice's breaths, the choir (see ``stem_models``). Off until test
        # 1.5.19 has measured them against the hand timings.
        Model("B633", "zin", default_on=False,
              targets=((pipeline, "_drum_grid",
                        lambda ctx, timed, *a, **k: timed),)),
        Model("B634", "zin", default_on=False,
              targets=((pipeline, "_breath_pauses",
                        lambda ctx, timed, *a, **k: timed),)),
        Model("B635", "zin", default_on=False,
              targets=((pipeline, "_bg_on_choir",
                        lambda ctx, timed, *a, **k: timed),)),
        # v1.0.48/49: LRCLIB as a safety net through the lines of the
        # original (checked on 14 own songs: 13 lines moved, 12 better,
        # 1 worse), and a chorus heard elsewhere. Off until the rounds of
        # 1.5.16 and 1.5.22 (B742) confirm them.
        Model("B740", "zin", default_on=False,
              targets=((pipeline, "_lrclib_anchors",
                        lambda ctx, timed, *a, **k: timed),)),
        Model("B741", "zin", default_on=False,
              targets=((pipeline, "_copy_heard_repeats",
                        lambda ctx, timed, *a, **k: timed),)),
        # v1.0.51: a chorus not heard, found by its music. Off until the
        # rounds of 1.5.22 and 1.5.16 (variant "chorus_music") measure it.
        Model("B750", "zin", default_on=False,
              targets=((pipeline, "_chorus_by_music",
                        lambda ctx, timed, *a, **k: timed),)),
        # v1.0.53 (B752): the words of a line a source placed laid on the
        # voice again within that line; measured (variant "sources_words").
        Model("B752", "woord", default_on=False,
              targets=((pipeline, "_words_in_moved_lines",
                        lambda ctx, before, timed: timed),)),
        # v1.0.53 (B756): syllables onto the notes of the voice; measured
        # (variant "notes").
        Model("B756", "woord", default_on=False,
              targets=((pipeline, "_words_on_notes",
                        lambda ctx, timed: timed),)),
        # v1.0.53 (B758, B759): a second aligner; doubtful lines onto the
        # beat. Measured (variants "two_aligners", "beats").
        # v1.0.57: on - 1.5.16 on v1.0.56: lines on time 76.1% -> 79.4%,
        # words within 0.3 s 79.1% -> 87.4% (56 songs better, 15 worse);
        # measured now as the variant without it ("no_two_aligners").
        Model("B758", "woord", default_on=True,
              targets=((pipeline, "_words_by_two_aligners",
                        lambda ctx, timed: timed),)),
        # v1.0.53 (B757): the offsets by a time warp of the whole song. It
        # changes the coupling, so a round's variants cannot measure it:
        # switch it on and run 1.5.16 once to compare.
        Model("B757", "zin", default_on=False,
              targets=((align, "_dtw_windows", lambda *a, **k: []),)),
        # v1.0.57 (B773): Whisper on the processor in float32 instead of
        # int8 (the same words on every computer, 1.5.23). Before the
        # coupling, so no variant of a round: switch it on and run 1.5.16
        # and 1.5.22 once.
        Model("B773", "woord", default_on=False,
              targets=((whisper_module, "cpu_float32", lambda: False),)),
        Model("B759", "zin", default_on=False,
              targets=((pipeline, "_lines_to_beats",
                        lambda ctx, timed: timed),)),
        # v1.0.60 (B791): the timing made twice (as it is, and with every
        # model on) and the better by the program's own score kept.
        Model("B791", "zin", default_on=True,
              targets=((pipeline, "_choose_by_own_score",
                        lambda ctx, timed, redo: timed),)),
        # v1.0.75 (B800): a line's start onto where the voice comes in -
        # in 1.5.16 on v1.0.74 lines 0.5-1 s off were mostly early (158
        # early, 43 late), most right after the line before; measured as
        # the variant "voice_start".
        Model("B800", "zin", default_on=False,
              targets=((pipeline, "_starts_on_voice",
                        lambda ctx, timed: timed),)),
    )


_REGISTER: tuple[Model, ...] | None = None
#: Overrides from the settings; :func:`apply_settings` fills this.
_OVERRIDES: dict[str, bool] = {}
#: Which models are really neutralised right now, with their originals.
_DISABLED_NOW: dict[str, tuple] = {}


def register() -> tuple[Model, ...]:
    """All models, built once."""
    global _REGISTER
    if _REGISTER is None:
        _REGISTER = _build()
    return _REGISTER


def by_code(code: str) -> Model | None:
    return next((m for m in register() if m.code == code), None)


def enabled(code: str) -> bool:
    """Is this model on? A setting wins over the default."""
    if code in _OVERRIDES:
        return _OVERRIDES[code]
    model = by_code(code)
    return True if model is None else model.default_on


def apply_settings(overrides) -> None:
    """Take over the ``models`` block from the settings.

    An unknown code is ignored with a warning: a typo in a settings file
    must not silently switch off a model that does exist, nor pretend a
    non-existent one is being steered.
    """
    from .translations import t

    _OVERRIDES.clear()
    for code, state in dict(overrides or {}).items():
        if by_code(str(code)) is None:
            logger.warning(t("log_model_unknown"), code)
            continue
        _OVERRIDES[str(code)] = bool(state)


def apply_disabled() -> tuple[str, ...]:
    """Neutralise everything that is off, and report by name.

    Idempotent: calling twice does not switch anything off twice, and a
    model that is on again gets its real function back.
    """
    from .translations import t

    for code, saved in list(_DISABLED_NOW.items()):
        if enabled(code):
            for module, attribute, real in saved:
                setattr(module, attribute, real)
            _DISABLED_NOW.pop(code)
            logger.info(t("log_model_enabled"), code)
    for model in register():
        if enabled(model.code) or model.code in _DISABLED_NOW:
            continue
        saved = tuple((module, attribute, getattr(module, attribute))
                      for module, attribute, _new in model.targets)
        for module, attribute, replacement in model.targets:
            setattr(module, attribute, replacement)
        _DISABLED_NOW[model.code] = saved
        logger.info(t("log_model_disabled"), model.code,
                    model.display_name, model.display_reason or "-")
    return disabled_now()


#: v1.0.60 (B791): models that work before the coupling (a variant made
#: on one coupling cannot switch them), and the ones the 1.5.16 rounds
#: before v1.0.48 never ran.
BEFORE_COUPLING = ("B757", "B773")
#: v1.0.75: B800 stays out until it is measured on its own (otherwise it
#: would change "the program as it is" through B791's own choice).
NEVER_ALL = ("B740", "B741", "B750", "B752", "B756", "B759", "B800")


def all_models() -> dict:
    """B744/B791: every model that is off by default switched on (the
    "all_models" variant of 1.5.16)."""
    return {model.code: True for model in register()
            if not model.default_on
            and model.code not in NEVER_ALL + BEFORE_COUPLING}


from contextlib import contextmanager


@contextmanager
def switched(changes: dict):
    """v1.0.48 (B742): the models as ``changes`` say for a while (a
    variant measured in the same round), then as they were."""
    before = current_settings()
    apply_settings(dict(before, **changes))
    apply_disabled()
    try:
        yield
    finally:
        apply_settings(before)
        apply_disabled()


def current_settings() -> dict:
    """The overrides as they stand now (B439).

    Enough to put the register back exactly as it was after something
    measured a variant in this same interpreter. Deliberately the
    OVERRIDES and not the full on/off map: handing back a complete map
    would turn every default into an explicit setting, and then a later
    change of a default would silently not arrive.
    """
    return dict(_OVERRIDES)


def restore_all() -> None:
    """Put every neutralised model back (for tests)."""
    for code, saved in list(_DISABLED_NOW.items()):
        for module, attribute, real in saved:
            setattr(module, attribute, real)
        _DISABLED_NOW.pop(code)


def disabled_now() -> tuple[str, ...]:
    """The codes that are really neutralised at this moment."""
    return tuple(sorted(_DISABLED_NOW))


def state_line() -> str:
    """One line for a report: how many on, how many off, and which."""
    from .translations import t

    off = [m.code for m in register() if not enabled(m.code)]
    on = len(register()) - len(off)
    line = t("model_state_count").format(on=on, off=len(off))
    if off:
        line += t("model_state_off_codes").format(codes=", ".join(off))
    return line
