"""v1.0.364: C.23 - Qwen3-ASR hears the loose songs, on the card of the
computer of the storage.

E.25 of 30 December, 40 songs: Qwen3-ASR of 0.6B had 71 % of the words,
Parakeet 69, Whisper 57, murmel 53; two of them heard the same word in 75 %
instead of 61 %. The owner: "let the Qwen run on Pav" - the songs and their
voices lie there and it has a card.

A task of the storage does :data:`PORTION` songs with the model loaded
once: the voice kept with a song (made and kept there when there is none),
cut where it is quiet. What was heard goes beside what the others heard and
the song is laid and timed anew (:func:`modules.carnaval_listen.rescore`).
Qwen gives no times of its words: they count as text, not for the timing.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.23"
TASK = "qwen_voices"
SYSTEM = "qwen3s"
#: So many songs at a time (some minutes on a card, an hour without).
PORTION = 10
#: The model needs so much free: in the card, or else in the computer.
CARD_MB, ROOM_MB = 2500, 6500
TRIES = 2
ROUND_TIMEOUT_S = 2.5 * 3600
#: What Qwen calls the languages; it is told, or a piece of 20 s of a song
#: becomes any of its fifty.
NAMES = {"nl": "Dutch", "en": "English", "de": "German", "fr": "French",
         "es": "Spanish", "it": "Italian", "pt": "Portuguese"}

RUNNER_MAIN = r'''
def main():
    model_id, asked, card_mb, out = sys.argv[2:6]
    began = time.monotonic()
    heard, failed = {}, {}
    try:
        import torch
        device, kind = "cpu", torch.float32
        # (v1.0.366: whole numbers of 32 bits did not fit the card of 4 GB
        # beside what Windows keeps of it; a card that imitates bfloat16
        # has the time for it when it gets the stretches together)
        if torch.cuda.is_available() and \
                torch.cuda.mem_get_info()[0] / 2 ** 20 >= float(card_mb):
            device = "cuda:0"
            kind = torch.bfloat16 if torch.cuda.is_bf16_supported() \
                else torch.float32
        model = load(model_id, kind, device)
        for name, (audio, language) in json.load(
                open(asked, encoding="utf-8")).items():
            print("hears", len(heard), flush=True)
            try:
                heard[name] = [[word["word"], word["start"]]
                               for word in words_of(model, audio, language)]
            except Exception as exc:
                failed[name] = f"{type(exc).__name__}: {exc}"[-200:]
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}"[-300:], file=sys.stderr)
        return 2
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"heard": heard, "errors": failed, "device": device,
                   "seconds": round(time.monotonic() - began, 1),
                   "peak_mb": peak_mb()}, handle)
    return 0

sys.exit(main())
'''


# ------------------------------------------------- on the storage's host

def for_songs(songs: dict) -> dict:
    """Task: ``{name: [mp3, where its voice is kept, language]}`` ->
    ``{"heard": {name: [[word, start]]}, "errors": {name: why}}``;
    ``{"no_room": True}`` when the computer has no memory for it now."""
    import json
    import os

    from . import disk, dutch_listeners as d, ffmpeg, proc, separation
    from . import side_install, temp_tidy, test_board

    free = proc.free_ram_mb()
    if free is not None and free < ROOM_MB:
        return {"no_room": True, "free_mb": round(free)}
    errors, asked = {}, {}
    with temp_tidy.work_dir("kt_c23_") as work:
        work = Path(work)
        disk.check_model(*d.MODEL_ROOM[SYSTEM])
        for number, (name, (mp3, kept, language)) in enumerate(
                sorted(songs.items())):
            test_board.running(CODE, done=number, total=len(songs),
                               phase=t("round_voice"))
            try:
                voice = Path(kept)
                if not voice.is_file():
                    stems = separation.separate_way(
                        ffmpeg.convert_to_wav(Path(mp3), work / "song.wav"),
                        work / "sep", separation.Way())
                    voice = Path(stems["vocals"])
                    keep_made(stems, Path(mp3))
                asked[name] = [str(ffmpeg.convert_to_wav(
                    voice, work / f"{number}.wav", sample_rate=16000,
                    channels=1)), language]
            except Exception as exc:  # noqa: BLE001 - one song
                errors[name] = f"{type(exc).__name__}: {exc}"[:200]
        if not asked:
            return {"heard": {}, "errors": errors}
        test_board.running(CODE, done=0, total=len(songs),
                           phase=t("round_listens").format(system="Qwen"))
        listed = work / "asked.json"
        listed.write_text(json.dumps(asked), encoding="utf-8")
        # (an extra lane hides the card; the runner looks itself whether
        # there is room in it)
        env = {key: value for key, value in os.environ.items()
               if key != "CUDA_VISIBLE_DEVICES"}
        found = side_install.run_runner(
            d.QWEN_FOLDER, d.QWEN_LISTENS + RUNNER_MAIN,
            d.qwen_installed()["deps"],
            [d.QWEN_MODELS[SYSTEM], listed, CARD_MB], work / "heard.json",
            ROUND_TIMEOUT_S, env=env)
    if "failed" in found:
        return {"failed": found["failed"]}
    return dict(found, errors={**errors, **found["errors"]})


def keep_made(stems: dict, song: Path) -> None:
    """What was made here kept beside the song, the karaoke version too
    (v1.0.367); not to be written: the listening goes on."""
    from . import sing_along

    try:
        sing_along.keep_parts(stems, song)
    except Exception:  # noqa: BLE001 - it is made again
        logger.debug(t("log_c26_song"), song, "", exc_info=True)


# ------------------------------------------------------------- the program

def missing(data: dict | None) -> bool:
    """A song Qwen has not heard and that is not sure already."""
    from . import carnaval_listen as c

    if not data or not data.get("whisper") or \
            SYSTEM in (data.get("others") or {}) or \
            int(data.get("heard") or 0) < c.INSTRUMENTAL_WORDS or \
            int(data.get("qwen_tries") or 0) >= TRIES:
        return False
    return not (data.get("lyrics") and c.sure_share(
        data.get("words") or [], True) >= c.SURE_SHARE)


def language_of(data: dict) -> str:
    """By its lyrics, or by what Whisper heard; Dutch when unsure."""
    from . import cdg_vocals

    words = data.get("words") if data.get("lyrics") else data["whisper"]
    found = cdg_vocals.lyrics_language(
        [" ".join(str(word[0]) for word in words or [])])
    return NAMES.get(found, NAMES["nl"])


def wanted(songs: list) -> list[tuple[Path, Path, str]]:
    """``[(record, mp3, language)]``, the songs without lyrics first: they
    have only the listeners."""
    from . import heard_store

    out = []
    for path, mp3 in songs:
        data = heard_store.read(path)
        if missing(data):
            out.append((bool(data.get("lyrics")), path, mp3,
                        language_of(data)))
    return [item[1:] for item in sorted(out, key=lambda item: item[0])]


def take_in(context, path: Path, mp3: Path, words: list | None) -> bool:
    """What Qwen heard with the song, and the song laid anew."""
    from . import carnaval_listen, heard_store

    data = heard_store.read(path)
    if data is None:
        return False
    if words:
        data["others"] = dict(data.get("others") or {}, **{SYSTEM: words})
    else:
        data["qwen_tries"] = int(data.get("qwen_tries") or 0) + 1
    if not heard_store.write(path, data):
        return False
    if words:
        lyric, _found, _ways, _heard = carnaval_listen.lyrics_of(
            Path(context.paths.root), mp3, data)
        carnaval_listen.rescore(path, lyric, mp3)
    return bool(words)


def run(context, report, cancelled, pause=time.sleep) -> str:
    from . import carnaval_listen, heard_timing, storage_host, test_board

    todo = wanted(heard_timing.songs_of(context))
    total, count, silent = len(todo), 0, 0
    failed: list[str] = []
    began = time.monotonic()
    try:
        at = 0
        while at < total and not cancelled():
            test_board.running(CODE, done=at, total=total,
                               phase=t("c23_phase"))
            part = [item for item in todo[at:at + PORTION]
                    if item[1].is_file()]
            got = storage_host.ask(context, TASK, {"songs": {
                path.stem: [str(mp3),
                            str(carnaval_listen.voice_place(mp3)), language]
                for path, mp3, language in part}}, cancelled, CODE) \
                if part else {"heard": {}}
            if cancelled():
                break
            if isinstance(got, dict) and got.get("no_room") and silent < 12:
                silent += 1             # other work there: later once more
                logger.info(t("log_c23_no_room"), got.get("free_mb"))
                for _second in range(300):
                    if cancelled():
                        break
                    pause(1.0)
                continue
            if not isinstance(got, dict) or "heard" not in got:
                return t("c23_stopped").format(
                    songs=count, left=total - at,
                    why=(got or {}).get("failed") or
                    t("c23_away") if isinstance(got, dict) else
                    t("c23_away"))
            silent = 0
            for path, mp3, _language in part:
                if take_in(context, path, mp3, got["heard"].get(path.stem)):
                    count += 1
                else:
                    failed.append(path.stem)
            for name, why in (got.get("errors") or {}).items():
                logger.warning(t("log_c23_song"), name, why)
            at += PORTION
            if part:
                logger.info(t("log_c23_part"), count, total,
                            got.get("device", "-"), got.get("seconds", 0))
        left = max(0, total - at)
    finally:
        test_board.done(CODE)
    if not left and not cancelled():
        card_free(context)
        # v1.0.367: the versions to sing along with
        from . import cdg_watch, sing_along

        cdg_watch.ask(sing_along.CODE, first=False)
    return t("c23_done").format(
        songs=count, left=left, failed=len(failed),
        minutes=round((time.monotonic() - began) / 60))


def card_free(context) -> None:
    """The card was kept off the language model for this: it may again."""
    from . import cdg_watch, llm_rounds, test_hold

    if test_hold.free_one(Path(context.paths.config_dir),
                          llm_rounds.CARD_HOLD):
        cdg_watch.ask(llm_rounds.CODE, first=False)
