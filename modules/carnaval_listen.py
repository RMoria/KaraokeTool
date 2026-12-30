"""v1.0.270: C.19 - the carnival songs listened to, towards 100 %.

The owner, 11 December, after the clean-up of ``carnaval_mp3`` (C.18):
"Kijk eerst bij welke nummers songteksten te vinden zijn. Die daarna
laten beluisteren met whisper roformer en murmel. Probeer ze naar 100% te
krijgen. Daarna hetzelfde voor de liedjes waar geen songtekst van te vinden
is."

A round per song (on a helper): the voice separated with Roformer (the
standard separation where Roformer is not installed), heard by Whisper
large-v3 and by murmel-flash (where this computer has access to it), both
without the lyrics as a hint. Back come the words each heard, with their
starts. Here every word of the lyrics is laid on both (:func:`confirm`):
a word heard by both in its order is sure, with Whisper's start; a song
whose words are all sure is at 100 % (in ``nakijken\\carnaval\\c19.csv``
and the timing per song in ``nakijken\\carnaval\\timing``). The songs with
lyrics go first; then those without, where what both heard alike is the
text.
"""
from __future__ import annotations

import csv
import json
import logging
import time
from pathlib import Path

from . import proc
from .translations import t
from . import temp_tidy

logger = logging.getLogger(__name__)

CODE = "C.19"
JOB_KIND = "carnaval_listen"
#: Whisper's start and the place in the line may lie this far apart.
NEAR_S = 1.5
#: v1.0.272 (the owner, 14 December: mp3s in the overviews only at 90 % or
#: better): a song with lyrics whose words are sure for this share goes
#: with its timing to ``carnaval_read`` - only there the register (and so
#: the overviews) counts it.
SURE_SHARE = 0.9
#: The listeners beside Whisper and murmel (:mod:`modules.dutch_listeners`).
OTHERS = ("parakeet",)
#: v1.0.364: ... and who hears the song later, on the storage (C.23).
LATER = ("qwen3s",)
#: v1.0.334 (26 December: BarWin10 and MiniPC3, 8 GB, ran full on them):
#: the memory of a computer they listen on.
OTHERS_GB = 9
#: v1.0.276 (the owner, 14 December, a harpsichord march among them:
#: "Geen tekst, geen karaoke"): a song in which Whisper and murmel each
#: heard fewer words than this has no singing; it goes aside
#: (``_to_delete\carnaval_<date>\instrumental``).
INSTRUMENTAL_WORDS = 12


def plain(word: str) -> str:
    from .lyrics_fetch import normal_words

    found = normal_words(str(word))
    return found[0] if found else ""


#: v1.0.278 (14 December, the first 27 songs: Whisper heard 150-400 words
#: in most, yet the exact word matched 0-65 %): a heard word lies on a
#: lyric word when their letters are this close (Dutch dialect, a letter
#: heard otherwise), laid in order by the lyrics aligner.
WORD_CLOSE = 0.34
#: ... and lyrics of which Whisper heard less than this share, while it
#: heard at least :data:`HEARD_ENOUGH` words, are another song's: the song
#: counts as one without lyrics (``lyrics_wrong``).
LYRICS_FIT = 0.3
#: v1.0.364 (E.25, 40 songs): with Qwen beside them four listeners find 31 %
#: of another song's lyrics at most, and 42 % of a song's own at least.
LYRICS_FIT_LATER = 0.35
HEARD_ENOUGH = 50
#: v1.0.335 (26 December: C.21 laid a book of 109,095 words that Genius has
#: on a carnival song, for hours and with 12 GB): no song has more words.
LYRICS_MOST = 2500


def laid(lyric: list[str], heard: list[list]) -> list:
    """Per lyric word the start of the heard word it lies on (in order,
    letters close enough), else ``None``."""
    from . import lyric_align

    mine = [plain(word) for word in lyric]
    theirs = [plain(item[0]) for item in heard]
    out: list = [None] * len(lyric)
    if not mine or not theirs:
        return out
    for i, j in enumerate(lyric_align.align(mine, theirs)):
        if j is not None and mine[i] and \
                lyric_align.word_cost(mine[i], theirs[j]) <= WORD_CLOSE:
            out[i] = heard[j][1]
    return out


def wrong_lyrics(words: list[list], heard: int,
                 fit: float = LYRICS_FIT) -> bool:
    """Lyrics of another song (see :data:`LYRICS_FIT`)."""
    return heard >= HEARD_ENOUGH and bool(words) and \
        share(words, 1) < fit


def confirm(lyric: list[str], whisper: list[list],
            murmel: list[list] | None, others: dict | None = None
            ) -> list[list]:
    """``[[word, start, by_whisper, by_murmel, by_another ...], ...]``
    (:data:`OTHERS` in their order, only those that listened); the start
    of the first that heard it."""
    nobody = [None] * len(lyric)
    rows = [laid(lyric, whisper),
            laid(lyric, murmel) if murmel is not None else nobody]
    rows += [laid(lyric, others[name]) for name in OTHERS + LATER
             if (others or {}).get(name)]
    out = []
    for at, word in enumerate(lyric):
        starts = [row[at] for row in rows]
        first = next((x for x in starts if x is not None), None)
        out.append([word, None if first is None else round(float(first), 2)]
                   + [x is not None for x in starts])
    return out


def from_both(whisper: list[list], murmel: list[list] | None,
              others: dict | None = None, title: str = "") -> list[list]:
    """Without lyrics (v1.0.280): Whisper's words are the text, each sure
    where another heard it too (before, only the words both heard made
    the text, and such a song was "100 %" of a text half its length).
    v1.0.335: words that sound like the title are the title
    (:func:`modules.sure_words.titled`). v1.0.340: on every place the word
    most listeners heard (E.32 on 40 songs: 1.1 points more words right
    than Whisper alone, with the rule of the title)."""
    from . import sure_words

    heard = {name: words for name, words in
             {**(others or {}), "murmel": murmel}.items() if words}
    text = sure_words.titled(sure_words.vote(whisper, heard), title)
    words = confirm([item[0] for item in text], whisper, murmel, others)
    for word, item in zip(words, text):
        if word[1] is None:             # not as Whisper heard it
            word[1] = round(float(item[1] or 0.0), 2)
    return words


def score(lyric: list[str], whisper: list[list],
          murmel: list[list] | None, others: dict | None = None,
          title: str = "") -> tuple[list, bool]:
    """``(words, lyrics wrong)`` of a song: laid on its lyrics, or on what
    Whisper heard when there are none or they are another song's."""
    if len(lyric) > LYRICS_MOST:
        return from_both(whisper, murmel, others, title), True
    words = confirm(lyric, whisper, murmel, others) if lyric else []
    heard = max([len(whisper), len(murmel or [])] +
                [len((others or {}).get(name) or []) for name in OTHERS + LATER])
    wrong = bool(lyric) and wrong_lyrics(
        words, heard, LYRICS_FIT_LATER if any(
            (others or {}).get(name) for name in LATER) else LYRICS_FIT)
    if wrong or not lyric:
        words = from_both(whisper, murmel, others, title)
    return words, wrong


def run_round(job: dict, queue, stop) -> dict:
    """On a helper: one song separated and heard twice."""

    from . import (disk, dutch_listeners, ffmpeg, murmel_trial,
                   result_store, round_say, separation, voice_sound)
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_c19_") as work:
        folder, work = Path(folder), Path(work)
        original = next(iter(sorted(folder.glob("original.*"))), None)
        if original is None:
            return {"failed": t("e9_no_original")}
        try:
            for system in ("murmel",) if payload.get("murmel_only") else \
                    OTHERS if payload.get("others_only") else \
                    ("whisper", "murmel") + OTHERS:
                if system != "murmel" or murmel_trial.may_try():
                    disk.check_model(*dutch_listeners.MODEL_ROOM[system])
            # v1.0.321: the voice Whisper heard, kept for the round of
            # murmel alone (before, Demucs did the song once more)
            before = folder / VOICE_FILE
            if payload.get("murmel_only") and before.is_file():
                return _murmel_answer(murmel_trial.run_murmel(
                    ffmpeg.convert_to_wav(before, work / "voice.wav"), work)
                    if murmel_trial.may_try() else {"failed": "no_access"},
                    began)
            # v1.0.331: the song heard before, now by the others alone
            if payload.get("others_only") and before.is_file():
                return _others_answer(other_listeners(
                    ffmpeg.convert_to_wav(before, work / "voice.wav"), work,
                    str(payload.get("language") or "nl")), "", began)
            audio = ffmpeg.convert_to_wav(original, work / "original.wav")
            # v1.0.292 (the owner, 16 December: Roformer only when asked
            # for in a project, for listening to the mp3s plain Demucs -
            # little difference in what Whisper hears): the standard
            # separation, also on a card
            audio_sum = result_store.checksum(audio)        # M.19
            round_say.tell("round_voice")
            stems = separation.separate_way(audio, work / "sep",
                                            separation.Way())
            used = "demucs"
            # v1.0.292 (the owner: keep the karaoke version at once): the music
            # without the voice goes back with the answer
            karaoke = None
            if stems.get("instrumental"):
                try:
                    karaoke = ffmpeg.encode_mp3(
                        Path(stems["instrumental"]),
                        queue.out_dir(job["id"]) / KARAOKE_FILE,
                        44100, 2, bitrate=320000)
                except Exception:  # noqa: BLE001 - the listening counts
                    karaoke = None
            vocals = Path(stems["vocals"])
            if stop is not None and stop():
                return {"cancelled": True}
            # v1.0.280: a round for murmel alone (where this computer has
            # access to it) after one where it had none
            alone = payload.get("murmel_only") or payload.get("others_only")
            if not alone:
                round_say.tell("round_listens", system="Whisper")
            heard = {} if alone else \
                murmel_trial.run_whisper(vocals, work,
                                         str(payload.get("language") or ""))
            # v1.0.317: murmel only where it may run (see may_try)
            if murmel_trial.may_try() and not payload.get("others_only"):
                round_say.tell("round_listens", system="murmel")
            other = murmel_trial.run_murmel(vocals, work) \
                if murmel_trial.may_try() and \
                not payload.get("others_only") else {"failed": "no_access"}
            # v1.0.330 (E.25 of 25 December, 40 songs: Parakeet had most
            # of the lyrics, 69 %, and the three together 82 %)
            # v1.0.334: where there is memory for it; else a round for them
            # alone on a larger computer, with the voice kept here
            others = {} if payload.get("murmel_only") or \
                (proc.total_ram_gb() or 99) < OTHERS_GB else \
                other_listeners(vocals, work,
                                str(payload.get("language") or "nl"))
            try:                        # v1.0.361: when the voice sounds
                loud = voice_sound.packed(voice_sound.loudness(vocals))
            except Exception:  # noqa: BLE001 - the listening counts
                loud = ""
            voice = ""
            if payload.get("keep_voice"):
                try:
                    ffmpeg.encode_mp3(vocals, queue.out_dir(job["id"]) /
                                      VOICE_FILE, 44100, 1, bitrate=160000)
                    voice = VOICE_FILE
                except Exception:  # noqa: BLE001 - then separated again
                    voice = ""
        except disk.NotEnoughRoom as exc:
            return {"failed": str(exc), "release": True, "no_room": True}
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    # v1.0.335: ``[word, start, how sure Whisper was]``
    whisper = dutch_listeners.heard_as_said(heard.get("words"))
    if payload.get("murmel_only"):
        return _murmel_answer(other, began)
    if payload.get("others_only"):
        return dict(_others_answer(others, voice, began),
                    karaoke=KARAOKE_FILE if karaoke else "", loud=loud)
    murmel = _murmel_words(other)
    return {"whisper": whisper, "murmel": murmel, "separation": used,
            "karaoke": KARAOKE_FILE if karaoke else "", "voice": voice,
            "audio_sum": audio_sum, "others": others, "loud": loud,
            "murmel_failed": other.get("failed", ""),
            "seconds": round(time.monotonic() - began, 1)}


def other_listeners(vocals: Path, work: Path, language: str) -> dict:
    """``{listener: [[word, start], ...]}``; one that fails is left out -
    what the others heard counts."""
    from . import dutch_listeners, round_say

    out = {}
    for system in OTHERS:
        round_say.tell("round_listens", system=system)
        try:
            found = dutch_listeners.listen(system, vocals, work, language)
        except Exception as exc:  # noqa: BLE001 - one listener
            found = {"failed": str(exc)}
        if "failed" not in found:
            out[system] = dutch_listeners.heard_as_said(found.get("words"))
    return out


def _others_answer(others: dict, voice: str, began: float) -> dict:
    return {"others": others, "others_only": True, "voice": voice,
            "seconds": round(time.monotonic() - began, 1)}


def _murmel_words(other: dict) -> list | None:
    return None if "failed" in other else [
        [w.get("word") or w.get("text"), round(float(w.get("start") or 0), 2)]
        for w in other.get("words") or []
        if (w.get("word") or w.get("text"))]


def _murmel_answer(other: dict, began: float) -> dict:
    return {"murmel": _murmel_words(other),
            "murmel_failed": other.get("failed", ""), "murmel_only": True,
            "seconds": round(time.monotonic() - began, 1)}


#: v1.0.291: the rules of :func:`score`; one more when they change.
SCORE_RULES = 2


def scored_stamp(lyric: list[str], data: dict) -> str:
    import hashlib

    digest = hashlib.sha1(json.dumps(
        [lyric, data.get("whisper"), data.get("murmel_words"),
         data.get("others") or {}],
        ensure_ascii=False).encode("utf-8")).hexdigest()[:12]
    # v1.0.335: the rule of the title, for the songs without lyrics;
    # v1.0.340: and the votes
    return f"{SCORE_RULES}{'' if lyric else 'v'}:{digest}"


def rescore(path: Path, lyric: list[str], mp3: Path) -> bool:
    """v1.0.280: a song heard before laid again by the rules of now (what
    was heard is kept); at 90 % it goes to the overviews."""
    from . import heard_store, sure_words

    data = heard_store.read(path)
    if data is None or "whisper" not in data:
        return False
    # v1.0.291 (16 December: every start laid all songs again, an hour of
    # work before the first round): only when the lyrics, what was heard
    # or the rules changed
    stamp = scored_stamp(lyric, data)
    if data.get("scored") == stamp:
        # v1.0.335 (26 December: two songs at 90 % could not be moved at
        # that moment and were never tried again)
        if lyric and data.get("lyrics") and sure_share(
                data.get("words") or [], True) >= SURE_SHARE:
            to_read(mp3, data)
        return False
    words, wrong = score(lyric, data["whisper"], data.get("murmel_words"),
                         data.get("others"), sure_words.title_of(mp3.stem))
    data.update(words=words, lyrics_wrong=wrong,
                lyrics=bool(lyric) and not wrong, scored=stamp)
    timed(mp3, data)
    if not heard_store.write(path, data):
        return False
    if data["lyrics"] and sure_share(words, True) >= SURE_SHARE and \
            mp3.exists():
        to_read(mp3, data)
    return True


def murmel_round(job: dict, version: str) -> dict:
    """The same song for murmel alone, on a computer that has it."""
    from . import work_queue

    payload = dict(job["payload"], murmel_only=True)
    return {"id": work_queue.job_id(f"{CODE}|{version}|murmel|"
                                    f"{payload['name']}"),
            "kind": JOB_KIND, "class": "carn:murmel",
            "needs": ["ffmpeg", "demucs", "murmel"],
            "label": f"{CODE} murmel {Path(payload['name']).stem}"[:60],
            "payload": payload}


def others_round(mp3: Path, version: str, ram: str) -> dict:
    """v1.0.331: a song heard before, for :data:`OTHERS` alone."""
    from . import work_queue

    return {"id": work_queue.job_id(f"{CODE}|{version}|others|{mp3.name}"),
            "kind": JOB_KIND, "class": "carn:others",
            # "llm_cpu": a computer of 10 GB or more (a need of memory
            # alone is let go when a computer has nothing else to do)
            "needs": ["ffmpeg", "demucs", "llm_cpu", ram],
            "label": f"{CODE} parakeet {mp3.stem}"[:60],
            "payload": {"name": mp3.name, "language": "nl", "folder": "..",
                        "mp3": str(mp3), "others_only": True,
                        "keep_voice": True}}


def asked_nothing(artist: str, title: str) -> bool:
    """Were the lyrics of this song looked for, and none found?"""
    from . import lyrics_fetch

    try:
        return lyrics_fetch.box(artist, title).exists("nothing.json")
    except OSError:
        return False


def _heard_kept(path: Path) -> bool:
    """v1.0.278: what was heard is kept (to lay it again); the songs of
    before without it are heard again."""
    from . import heard_store

    return "whisper" in (heard_store.read(path) or {})


#: v1.0.317: a song's murmel round asked again at most this often.
MURMEL_TRIES = 2


def _murmel_missing(path: Path) -> bool:
    from . import heard_store

    data = heard_store.read(path)
    if data is None:
        return False
    return not data.get("murmel") and int(data.get("heard") or 0) >= \
        INSTRUMENTAL_WORDS and \
        int(data.get("murmel_tries") or 0) < MURMEL_TRIES


def _tried(path: Path, key: str = "murmel_tries") -> None:
    """v1.0.317 (24 December: the same songs back for murmel after every
    restart, André van Duin's 21 times): a murmel round that heard
    nothing is counted with the song."""
    from . import heard_store

    data = heard_store.read(path)
    if data is not None:
        data[key] = int(data.get(key) or 0) + 1
        heard_store.write(path, data)


def _others_missing(path: Path) -> bool:
    """v1.0.331: heard before :data:`OTHERS` listened along (a song that is
    sure already needs them no more)."""
    from . import heard_store

    data = heard_store.read(path)
    if data is None or int(data.get("heard") or 0) < INSTRUMENTAL_WORDS or \
            int(data.get("others_tries") or 0) >= MURMEL_TRIES:
        return False
    if data.get("lyrics") and \
            sure_share(data.get("words") or [], True) >= SURE_SHARE:
        return False
    return any(name not in (data.get("others") or {}) for name in OTHERS)


def _kept_song(path: Path) -> dict | None:
    from . import heard_store

    data = heard_store.read(path)
    return data if data and data.get("whisper") else None


def _leading_ways(found) -> list[list[str]]:
    """v1.0.327: the texts of the sites that agree on a song, as words."""
    from . import lyrics_fetch

    lead = lyrics_fetch.leading(found, []) if found is not None else None
    return [] if lead is None else [
        [word for line in found.versions[name] for word in str(line).split()]
        for name in lead.sources]


def _best_way(lyric: list[str], ways: list[list[str]], heard: list
              ) -> list[str]:
    """The site that has the words heard right most often leads the song."""
    from . import lyrics_fetch

    if len(ways) < 2:
        return lyric
    evidence = lyrics_fetch.normal_words(" ".join(str(w[0]) for w in heard))
    return max(ways, key=lambda words: lyrics_fetch.evidence_score(
        [" ".join(words)], evidence))


def trust(lyric: list[str], found, heard: bool = False) -> int:
    """v1.0.327: how sure a song's lyrics are, 0 first: agreed on by two
    sites (or found by what was heard, or USDB's own), of one site, none."""
    if not lyric:
        return 2
    if heard or found is None or not found.lines or \
            len(found.sources or []) >= 2:
        return 0
    return 1


def lyrics_of(root: Path, mp3: Path, kept: dict | None,
              own_texts: set | None = None) -> tuple:
    """``(lyrics as words, what the sites have, the texts of the sites that
    agree, found by what was heard)`` of a song (``kept``: heard before)."""
    from . import carnaval_lyrics_heard, lyrics_fetch

    artist, _, title = mp3.stem.partition(" - ")
    found = lyrics_fetch.load_cached(artist, title)
    lyric = [word for line in (found.lines if found else [])
             for word in str(line).split()]
    # v1.0.293: lyrics C.21 found by what was heard go first
    heard_lyric = carnaval_lyrics_heard.lyric_for(Path(root), mp3.stem)
    if heard_lyric:
        lyric = heard_lyric
    # v1.0.327: people wrote USDB's text for this very recording;
    # v1.0.335: the owner's own text goes before all
    own = (own_lyric(mp3) if own_texts is None or
           mp3.with_suffix(".txt").name.lower() in own_texts else []) or \
        usdb_lyric(mp3)
    ways = [] if heard_lyric or own else _leading_ways(found)
    lyric = own or lyric
    if kept:
        lyric = _best_way(lyric, ways, kept["whisper"])
    return lyric, found, ways, bool(heard_lyric)


def aside(mp3: Path, why: str) -> bool:
    """A song that is no karaoke to ``_to_delete/carnaval_<date>/<why>``
    beside the media (never deleted)."""
    from . import library

    target = library.aside_of(mp3.parent.parent) / \
        f"carnaval_{time.strftime('%Y%m%d')}" / why
    try:
        target.mkdir(parents=True, exist_ok=True)
        if not mp3.exists() or (target / mp3.name).exists():
            return False
        library.move(mp3, target / mp3.name)
        follow_karaoke(mp3, target)
    except OSError as exc:
        logger.warning(t("log_c19_move_failed"), mp3.name, exc)
        return False
    return True


def heard_by(word: list, least: int = 2) -> bool:
    """Did ``least`` of the listeners hear this word?"""
    return sum(1 for x in word[2:] if x) >= least


def share(words: list, least: int = 2) -> float:
    return sum(1 for w in words if heard_by(w, least)) / len(words) \
        if words else 0.0


def least_of(lyrics: bool) -> int:
    """v1.0.331 (E.25, 25 December, 40 songs: one of the three listeners
    heard 82 % of a song's own lyrics and 14 % of another song's): how many
    must have heard a word for it to be sure - with lyrics that are the
    song's own the lyrics are one witness and one listener is enough,
    without them two listeners."""
    return 1 if lyrics else 2


def sure_share(words: list, lyrics: bool) -> float:
    return share(words, least_of(lyrics))


def timed(mp3: Path, data: dict) -> None:
    """v1.0.337: the lines, words and syllables of a song heard, with
    their times (:mod:`modules.heard_timing`)."""
    from . import heard_timing, voice_sound

    try:
        config = Path(__file__).resolve().parents[1] / "config"
        heard_timing.give(mp3, data, heard_timing.lags(config),
                          voice_sound.rule_of(config))
    except Exception:  # noqa: BLE001 - what was heard counts
        logger.warning(t("log_c19_timing_failed"), mp3.name, exc_info=True)


def to_read(mp3: Path, kept: dict) -> bool:
    """A song heard well enough: the mp3 and its timing to
    ``carnaval_read`` beside ``carnaval_mp3``."""
    from . import library

    target = mp3.parent.parent / library.READ_MP3
    try:
        target.mkdir(parents=True, exist_ok=True)
        if (target / mp3.name).exists():
            return False
        # v1.0.334: a song that moved since its round went out stays where
        # it is now; the register says where
        if not mp3.is_file():
            library.touch(mp3)
            logger.info(t("log_c19_moved_since"), mp3.name, library.now(mp3))
            return False
        (target / f"{mp3.stem}.timing.json").write_text(json.dumps(
            kept, ensure_ascii=False), encoding="utf-8")
        _move_firmly(mp3, target / mp3.name)
        library.touch(target / f"{mp3.stem}.timing.json")
        follow_karaoke(mp3, target)
    except OSError as exc:
        logger.warning(t("log_c19_move_failed"), mp3.name, exc)
        return False
    return True


def _move_firmly(source: Path, target: Path, pause=time.sleep) -> None:
    """v1.0.335: the storage says now and then that a file is not there
    (26 December, 08:01 and 08:16): three times."""
    from . import library

    for attempt in range(MOVE_TRIES):
        try:
            library.move(source, target)
            return
        except OSError:
            if attempt == MOVE_TRIES - 1:
                raise
            pause(MOVE_PAUSE_S)


def text_place(source: Path) -> Path:
    """v1.0.335: the owner's own text of a song, beside it."""
    return Path(source).with_suffix(".txt")


def own_lyric(mp3: Path) -> list[str]:
    """The words of the text the owner put right himself: it goes before
    every site."""
    try:
        text = text_place(mp3).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return []
    lines = text.splitlines()
    if lines and plain_line(lines[0]) == plain_line(Path(mp3).stem):
        lines = lines[1:]
    return [word for line in lines for word in line.split()]


def plain_line(text: str) -> str:
    return " ".join(filter(None, map(plain, str(text).split())))


def follow_karaoke(mp3: Path, folder: Path) -> None:
    """v1.0.292: a song's karaoke version goes where the song went
    (v1.0.330: its voice too; v1.0.335: and the owner's own text)."""
    import shutil

    from .sing_along import soft_place

    for place in (karaoke_place, voice_place, text_place, soft_place):
        made, target = place(mp3), place(Path(folder) / mp3.name)
        if made.is_file() and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(made), str(target))


#: v1.0.335: how often a song is tried to be moved, and the pause between.
MOVE_TRIES, MOVE_PAUSE_S = 3, 5.0
#: v1.0.321: the voice alone, in the song's folder of the queue until
#: murmel heard it.
VOICE_FILE = "voice.mp3"


def keep_voice(queue, job: dict, result: dict) -> None:
    """The voice of a round murmel could not do goes to the song's folder;
    once murmel heard the song it goes. v1.0.330 (the owner: "als eventueel
    de andere luisteraars ook mee kunnen gaan doen"): the voice also beside
    the song (:func:`voice_place`), for a listener that comes later."""
    import shutil

    from . import work_queue

    kept = queue.files / "carnaval" / work_queue.job_id(
        job["payload"]["name"]) / VOICE_FILE
    try:
        if result.get("voice"):
            made = queue.out_dir(job["id"]) / str(result["voice"])
            if made.is_file():
                if job["payload"].get("mp3"):
                    place = voice_place(Path(job["payload"]["mp3"]))
                    place.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(made, place)
                if kept.parent.is_dir() and result.get("murmel") is None:
                    shutil.move(str(made), str(kept))
        elif result.get("murmel") is not None and \
                not job["payload"].get("others_only"):
            kept.unlink(missing_ok=True)
    except OSError:
        pass


#: v1.0.292: the music without the voice, beside the answer.
KARAOKE_FILE = "karaoke.mp3"
#: ... and beside the song: ``<its folder>\\karaoke\\<its name>.mp3``.
KARAOKE_FOLDER = "karaoke"


#: v1.0.330: the voice alone: ``<its folder>\\stem\\<its name>.mp3``.
VOICE_FOLDER = "stem"


def voice_place(source: Path) -> Path:
    return Path(source).parent / VOICE_FOLDER / f"{Path(source).stem}.mp3"


def karaoke_place(source: Path) -> Path:
    return Path(source).parent / KARAOKE_FOLDER / f"{Path(source).stem}.mp3"


def keep_karaoke(queue, job: dict, result: dict, source: Path) -> bool:
    """The karaoke version a round brought, beside its song (once)."""
    import shutil

    if not result.get("karaoke"):
        return False
    made = queue.out_dir(job["id"]) / str(result["karaoke"])
    target = karaoke_place(source)
    try:
        if not made.is_file():
            return False
        if target.exists():
            made.unlink()
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(made), str(target))
        return True
    except OSError:
        return False


def song_folder(queue, mp3: Path) -> Path:
    import shutil

    from . import work_queue

    folder = queue.files / "carnaval" / work_queue.job_id(mp3.name)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("original" + mp3.suffix.lower())
    if not target.exists() or target.stat().st_size != mp3.stat().st_size:
        shutil.copy2(mp3, target)
    return folder


#: v1.0.307: where K.15 keeps the songs of USDB (beside carnaval_mp3).
USDB_FOLDER = "usdb"


def usdb_lyric(mp3: Path) -> list[str]:
    """The words of a song of USDB, from the timing kept beside it."""
    try:
        found = json.loads(Path(mp3).with_suffix(".usdb.json").read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [str(word.get("text") or "") for line in found.get("lines") or []
            for word in line.get("words") or [] if word.get("text")]


def run(context, report, cancelled) -> str:
    from . import __version__, carnaval_mp3, heard_store, sure_words
    from . import test_board
    from . import work_queue

    folder = carnaval_mp3.media_root(context) / carnaval_mp3.FOLDER
    try:
        songs = songs_in(folder)
    except OSError:
        return t("c18_no_folder").format(folder=folder)
    # v1.0.307: the Dutch songs of USDB too (K.15, beside the carnival)
    try:
        songs += songs_in(folder.parent / USDB_FOLDER)
    except OSError:
        pass
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={JOB_KIND})
    out = Path(context.paths.root) / "nakijken" / "carnaval"
    timing = out / "timing"
    timing.mkdir(parents=True, exist_ok=True)
    heard_store.bring_in(timing)
    texts, jobs, murmel_first, others_last = {}, [], [], []
    ways: dict[str, list] = {}
    # v1.0.344 (the owner, 28 December: does C.19 begin again? - the board
    # counted from 0 after every start): the songs heard before count
    heard_before = 0
    own_texts = texts_in(folder)
    for mp3 in songs:
        artist, _, title = mp3.stem.partition(" - ")
        lyric, found, ways[mp3.name], heard_lyric = lyrics_of(
            Path(context.paths.root), mp3,
            _kept_song(timing / f"{mp3.stem}.json"), own_texts)
        texts[mp3.name] = lyric
        rescore(timing / f"{mp3.stem}.json", lyric, mp3)
        # v1.0.272 (the owner, 14 December: the songs with lyrics now,
        # beside C.18 still fetching): a song not asked yet waits; one done
        # without lyrics that has them now is done again
        if not lyric and not asked_nothing(artist, title):
            continue
        kept = timing / f"{mp3.stem}.json"
        # v1.0.327 (25 December: 8105 rounds for 1927 songs - a song whose
        # lyrics were another song's counted as one without lyrics and was
        # heard again at every start): what was heard is never heard again,
        # new lyrics are laid on it (:func:`rescore`)
        if _heard_kept(kept):
            if _murmel_missing(kept):
                murmel_first.append(mp3)
            if _others_missing(kept):
                others_last.append(mp3)
            heard_before += 1
            continue
        jobs.append((trust(lyric, found, heard_lyric), mp3))
    jobs.sort(key=lambda item: item[0])  # the surest lyrics first
    rounds = []
    for _rank, mp3 in jobs:
        rounds.append({
            "id": work_queue.job_id(f"{CODE}|{version}|{mp3.name}"),
            "kind": JOB_KIND, "class": "carn:listen",
            "needs": ["ffmpeg", "demucs", "whisper",
                      proc.at_least(queue.ram_need("carn:listen"))],
            "label": f"{CODE} {mp3.stem}"[:60],
            "payload": {"name": mp3.name, "language": "",
                        "folder": "..", "mp3": str(mp3),
                        "keep_voice": True}})
    # v1.0.280: the songs heard before without murmel, for murmel alone -
    # first, they go only to the computers that have it
    rounds[0:0] = [murmel_round({"payload": {
        "name": mp3.name, "language": "", "folder": "..",
        "mp3": str(mp3)}}, version) for mp3 in murmel_first]
    # v1.0.331: Parakeet for the songs heard before it listened along, after
    # the songs nobody heard yet
    ram = proc.at_least(queue.ram_need("e25:parakeet"))
    rounds += [others_round(mp3, version, ram) for mp3 in others_last]
    heard_before -= len(set(murmel_first) | set(others_last))
    done = {"n": heard_before}

    def prepared(job: dict) -> dict | None:
        # v1.0.317 (23 December: "Nieuwe rondes klaarzetten mislukt" - an
        # mp3 K.14 had put aside meanwhile stopped all that followed):
        # a song gone since is left out
        try:
            place = song_folder(queue, Path(job["payload"]["mp3"]))
        except FileNotFoundError:
            return None
        voice = voice_place(Path(job["payload"]["mp3"]))
        if job["payload"].get("others_only") and voice.is_file() and \
                not (place / VOICE_FILE).exists():
            import shutil

            shutil.copyfile(voice, place / VOICE_FILE)
        job["payload"]["folder"] = Path("..").joinpath(
            place.relative_to(queue.root.parent)).as_posix()
        return job

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = dict(answer.get("result") or {})
        name = job["payload"]["name"]
        path = timing / f"{Path(name).stem}.json"
        keep_voice(queue, job, result)
        if result.get("murmel_only") and result.get("murmel") is not None:
            # v1.0.280: murmel's words beside what Whisper heard before
            before = heard_store.read(path)
            if before and "whisper" in before:
                result = {"whisper": before["whisper"],
                          "murmel": result["murmel"],
                          "separation": before.get("separation"),
                          "others": before.get("others"),
                          "audio_sum": before.get("audio_sum")}
        elif result.get("others_only") and result.get("others"):
            before = heard_store.read(path)
            if before and "whisper" in before:
                result = {"whisper": before["whisper"],
                          "murmel": before.get("murmel_words"),
                          "separation": before.get("separation"),
                          "others": dict(before.get("others") or {},
                                         **result["others"]),
                          "audio_sum": before.get("audio_sum"),
                          "loud": result.get("loud"),
                          "karaoke": result.get("karaoke")}
        elif result.get("others_only"):
            _tried(path, "others_tries")
        elif result.get("murmel_only"):
            _tried(path)
        if "failed" not in result:
            keep_karaoke(queue, job, result, Path(job["payload"]["mp3"]))
        if "failed" not in result and "whisper" in result:
            lyric = texts[name] = _best_way(
                texts.get(name) or [], ways.get(name) or [],
                result["whisper"])
            words, wrong = score(lyric, result["whisper"],
                                 result.get("murmel"),
                                 result.get("others"),
                                 sure_words.title_of(Path(name).stem))
            if wrong:
                lyric = []
            heard = max(len(result["whisper"]),
                        len(result.get("murmel") or []),
                        *(len(words_) for words_ in
                          (result.get("others") or {}).values()))
            if heard < INSTRUMENTAL_WORDS:
                aside(Path(job["payload"]["mp3"]), "instrumental")
            kept = {"words": words, "lyrics": bool(lyric), "heard": heard,
                    "lyrics_wrong": wrong, "whisper": result["whisper"],
                    "murmel_words": result.get("murmel"),
                    "separation": result.get("separation"),
                    "others": result.get("others") or {},
                    "audio_sum": result.get("audio_sum") or "",
                    "murmel": result.get("murmel") is not None}
            kept["scored"] = scored_stamp(texts.get(name) or [], kept)
            # v1.0.337: what the aligners laid (E.33) stays with the song;
            # v1.0.364: C.23 may have come meanwhile (it is laid with its
            # words at the next start)
            earlier = heard_store.read(path) or {}
            kept["others"] = {**{name: said for name, said in
                                 (earlier.get("others") or {}).items()
                                 if name in LATER}, **kept["others"]}
            if earlier.get("laid"):
                kept["laid"] = earlier["laid"]
            loud = result.get("loud") or earlier.get("loud")
            if loud:
                kept["loud"] = loud
            timed(Path(job["payload"]["mp3"]), kept)
            heard_store.write(path, kept)
            if lyric and sure_share(words, True) >= SURE_SHARE:
                to_read(Path(job["payload"]["mp3"]), kept)
            elif result.get("murmel") is None and heard >= \
                    INSTRUMENTAL_WORDS and not (
                        job["payload"].get("murmel_only") or
                        job["payload"].get("others_only")):
                # v1.0.280 (14 December: murmel worked on two computers
                # only - no access elsewhere): murmel once more, where it
                # can
                rounds.append(murmel_round(job, version))
        done["n"] += 1
        test_board.running(CODE, done=done["n"],
                           total=heard_before + len(rounds),
                           phase=t("c19_phase"))

    if rounds:
        test_board.running(CODE, done=heard_before,
                           total=heard_before + len(rounds),
                           phase=t("c19_phase"))
        portion = 40
        given = {"at": portion}

        def feed() -> list | None:
            if given["at"] >= len(rounds):
                return None
            chunk = rounds[given["at"]:given["at"] + portion]
            given["at"] += len(chunk)
            return [job for job in map(prepared, chunk) if job]

        work_queue.run_jobs(queue, [job for job in
                                    map(prepared, rounds[:portion]) if job],
                            version,
                            {JOB_KIND: run_round}, on_answer, cancelled,
                            test=CODE, feed=feed, feed_kinds=[JOB_KIND])
    # v1.0.302 (the owner: learn from all that is heard): hallucinations,
    # misheard words and dialect, anew from every song heard well
    try:
        from . import heard_learning

        heard_learning.update(context)
    except Exception:  # noqa: BLE001 - a lesson, never the test
        logger.debug(t("log_heard_learned_failed"), exc_info=True)
    # v1.0.364: Qwen hears them on the computer of the storage
    from . import cdg_watch, qwen_listen

    if not cancelled() and any(qwen_listen.missing(heard_store.read(
            timing / f"{mp3.stem}.json")) for mp3 in songs):
        cdg_watch.ask(qwen_listen.CODE, first=False)
    elif not cancelled():
        # v1.0.367: the versions to sing along with (else after C.23)
        from . import sing_along

        cdg_watch.ask(sing_along.CODE, first=False)
    return summary(out, timing, songs)


def texts_in(folder: Path) -> set[str]:
    """The names of the owner's own texts beside the songs."""
    try:
        return {path.name.lower() for path in Path(folder).glob("*.txt")}
    except OSError:
        return set()


def songs_in(folder: Path) -> list[Path]:
    """v1.0.328: the loose songs of a folder as the library has them (no
    look through the folder); not in it yet: the folder itself."""
    from . import carnaval_mp3, library

    found = library.paths_under(folder, ("mp3",))
    if found is None:
        found = sorted(Path(folder).iterdir())
    return [path for path in found
            if path.suffix.lower() in carnaval_mp3.SUFFIXES]


def summary(out: Path, timing: Path, songs: list[Path]) -> str:
    """``c19.csv``: per song the words, sure words, whether at 100 % and
    whether in the overviews (90 % or more)."""
    from . import heard_store

    counts = {"songs": 0, "complete": 0, "words": 0, "sure": 0,
              "no_lyrics": 0, "overview": 0}
    with open(out / "c19.csv", "w", encoding="utf-8-sig",
              newline="") as sheet:
        writer = csv.writer(sheet, delimiter=";")
        writer.writerow(["song", "lyrics", "words", "whisper", "murmel",
                         "sure", "complete", "in_overview", "parakeet",
                         "qwen"])
        for mp3 in sorted({path.stem: path for path in songs +
                           heard_store.paths(timing)}.values()):
            data = heard_store.read(timing / f"{mp3.stem}.json")
            if data is None:
                continue
            words = data.get("words") or []
            least = least_of(bool(data.get("lyrics")))
            sure = sum(1 for w in words if heard_by(w, least))
            complete = bool(words) and sure == len(words) and \
                data.get("lyrics")
            counts["songs"] += 1
            counts["complete"] += bool(complete)
            counts["overview"] += bool(data.get("lyrics")) and \
                share(words, least) >= SURE_SHARE
            counts["words"] += len(words)
            counts["sure"] += sure
            counts["no_lyrics"] += not data.get("lyrics")
            writer.writerow([mp3.stem, "yes" if data.get("lyrics") else "no",
                             len(words), sum(1 for w in words if w[2]),
                             sum(1 for w in words if w[3]), sure,
                             "yes" if complete else "",
                             "yes" if data.get("lyrics") and
                             share(words, least) >= SURE_SHARE else "",
                             *("yes" if (data.get("others") or {}).get(name)
                               else "" for name in OTHERS + LATER)])
    return t("c19_done").format(**counts)
