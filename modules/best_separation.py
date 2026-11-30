"""Several separations of a song, the best of each kept (v1.0.112).

The owner (4 November, after 1.5.14 and E.8): "meerdere paden maken. Voor
alle de beste pakken. Transcriptie/karaoke muziek uit origineel. Wel meer
werk, maar betere resultaten" and "E.8 beide doen en programma laten
beslissen". 1.5.14 showed no way that is best for every song, and E.8
that the voice by difference (original less its karaoke) is better for
11 of 23 songs and worse for the rest.

The separation way ``best`` (:data:`modules.separation.METHODS`) makes
the song's original in every way of :data:`WAYS` that is installed here
(each kept in its own stems folder, so nothing is made twice), and, when
the project has a karaoke version of its own, the voice by difference
(:func:`modules.difference.make_voice`). Then, without a hand timing:

* the voice for the transcription: the one in which Whisper hears the
  most of the lyrics, in order (:func:`modules.difference.heard_share`,
  as E.8 measured);
* the music for the karaoke from the original: the one with the least
  voice left in it - the words of the lyrics Whisper still hears in it -
  plus the seconds it falls far below its own level while the original
  plays on (:func:`modules.separation_trial.dip_seconds`, as 1.5.14).

The chosen two are put in ``stems_<key>_best`` as ``vocals.wav`` and
``no_vocals.wav`` with ``choice.json`` (what was chosen, every score).
"""
from __future__ import annotations

import json
import logging
import shutil
import tempfile
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

#: The ways measured, in the order a tie goes (1.5.14 of 1-2 November:
#: Roformer's two models for clean music best overall, Demucs with clean
#: music the least voice in the music, Demucs as it always was).
WAY_NAMES = ("music_clean", "demucs_music_clean", "demucs")
DIFFERENCE = "difference"
CHOICE = "choice.json"


def ways() -> dict:
    from . import separation

    return {"music_clean": separation.BLENDS["music_clean"],
            "demucs_music_clean": separation.BLENDS["demucs_music_clean"],
            "demucs": separation.Way()}


def folder_name(key: str) -> str:
    return f"stems_{key}_best"


def kept(folder: Path, checksum: str) -> dict | None:
    """The stems chosen before for this source, when they are there."""
    try:
        choice = json.loads((folder / CHOICE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    stems = {"vocals": folder / "vocals.wav",
             "instrumental": folder / "no_vocals.wav"}
    if choice.get("checksum") != checksum or \
            not all(path.exists() for path in stems.values()):
        return None
    return stems


def choose(voices: dict[str, float | None], music: dict[str, float | None]
           ) -> tuple[str, str]:
    """``(voice, music)``: the voice with the most of the lyrics heard,
    the music with the least left in it; a tie (or no score) goes by
    :data:`WAY_NAMES`."""
    order = list(WAY_NAMES) + [DIFFERENCE]

    def rank(name: str) -> int:
        return order.index(name) if name in order else len(order)

    voice = max(voices, key=lambda n: (voices[n] if voices[n] is not None
                                       else -1.0, -rank(n)))
    tune = min(music, key=lambda n: (music[n] if music[n] is not None
                                     else float("inf"), rank(n)))
    return voice, tune


def lyric_words(heard: list[str], lyrics: list[str]) -> int:
    """How many of the words heard in a music track are words of the
    lyrics: voice the separation left behind."""
    from .difference import _plain

    known = {w for line in lyrics for w in _plain(line)}
    return sum(1 for word in heard for w in _plain(word) if w in known)


def _heard(audio: Path, settings, language: str, prompt: str, work: Path,
           cancelled) -> list[str]:
    from . import whisper

    segments = whisper.transcribe(audio, settings, work,
                                  language_override=language or None,
                                  cancelled=cancelled,
                                  initial_prompt=prompt or None)
    return [word.text for segment in segments for word in segment.words]


def separate(context, wav_path: Path, key: str = "original",
             cancelled=None) -> dict[str, Path]:
    """The best voice and music of ``wav_path`` (see the module's text):
    ``{"vocals": path, "instrumental": path}``."""
    from . import (audio, difference, filesystem, pipeline, separation,
                   separation_trial, song_text)

    cache = Path(context.paths.cache_dir)
    folder = cache / folder_name(key)
    checksum = separation._source_checksum(wav_path)
    found = kept(folder, checksum)
    if found is not None:
        return found
    made: dict[str, dict] = {}
    for name in WAY_NAMES:
        way = ways()[name]
        if not pipeline._way_available(way):
            continue
        try:
            made[name] = separation.separate_cached(wav_path, cache, key,
                                                    way=way)
        except separation.SeparationError:
            logger.exception(t("log_best_way_failed"), name)
    if not made:
        raise separation.SeparationError(t("err_best_nothing"))
    folder.mkdir(parents=True, exist_ok=True)
    voices = {name: stems["vocals"] for name, stems in made.items()}
    musics = {name: stems["instrumental"] for name, stems in made.items()}
    lyrics_path = Path(context.paths.input_dir) / song_text.LYRICS_FILENAME
    lyrics: list[str] = []
    if lyrics_path.exists():
        words = pipeline._effective_lyrics(context, lyrics_path)
        by_line: dict[int, list[str]] = {}
        for word in words:
            by_line.setdefault(word.line, []).append(word.text)
        lyrics = [" ".join(by_line[n]) for n in sorted(by_line)]
    karaoke = filesystem.find_audio_file(context.paths.input_dir,
                                         pipeline.TRACK_KARAOKE)
    if key == "original" and karaoke is not None and \
            not context.store.get_meta("karaoke_from_original"):
        try:
            with tempfile.TemporaryDirectory(prefix="kt_diff_") as work:
                difference.make_voice(wav_path, karaoke,
                                      folder / "difference.wav", Path(work))
            voices[DIFFERENCE] = folder / "difference.wav"
        except Exception:  # noqa: BLE001 - one candidate less
            logger.exception(t("log_best_way_failed"), DIFFERENCE)
    voice_scores: dict[str, float | None] = {}
    music_scores: dict[str, float | None] = {}
    if lyrics and len(voices) + len(musics) > 2:
        settings = context.config.whisper
        language = pipeline._language_for(context, pipeline.TRACK_ORIGINAL)
        prompt = song_text.deduped_prompt_text(
            pipeline._effective_lyrics(context, lyrics_path))
        mix, mix_rate = audio.load_audio(wav_path)
        with tempfile.TemporaryDirectory(prefix="kt_best_") as work:
            for name, path in voices.items():
                heard = _heard(path, settings, language, prompt,
                               Path(work) / f"v_{name}", cancelled)
                voice_scores[name] = difference.heard_share(lyrics, heard)
            for name, path in musics.items():
                heard = _heard(path, settings, language, "",
                               Path(work) / f"m_{name}", cancelled)
                music, rate = audio.load_audio(path)
                music_scores[name] = lyric_words(heard, lyrics) + \
                    separation_trial.dip_seconds(music, rate, mix, mix_rate)
    else:
        voice_scores = {name: None for name in voices}
        music_scores = {name: None for name in musics}
    voice, music = choose(voice_scores, music_scores)
    shutil.copyfile(voices[voice], folder / "vocals.wav")
    shutil.copyfile(musics[music], folder / "no_vocals.wav")
    choice = {"checksum": checksum, "voice": voice, "music": music,
              "voice_scores": voice_scores, "music_scores": music_scores}
    (folder / CHOICE).write_text(json.dumps(choice, indent=1),
                                 encoding="utf-8")
    logger.info(t("log_best_chosen"), voice, music,
                ", ".join(f"{n} {s}" for n, s in voice_scores.items()),
                ", ".join(f"{n} {s}" for n, s in music_scores.items()))
    return {"vocals": folder / "vocals.wav",
            "instrumental": folder / "no_vocals.wav"}
