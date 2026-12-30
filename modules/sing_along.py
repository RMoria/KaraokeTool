"""v1.0.367: C.26 - of every song that came with its singer: the voice and
the karaoke version kept, and one with the singer softly.

The owner, 30 December: "see that of mp3s and other files that come in with
singing the voice and the instrumental we make are kept. Then we can make
the versions to sing along with in Kate: karaoke, the original, and one with
soft singing (20 % or so)".

Beside the song stand ``stem`` (the voice), ``karaoke`` (without the singer)
and ``soft``: the karaoke version with the voice at :data:`SOFT` of its
strength. That one is made of the two and not of the original: laid over a
karaoke version the original has the instruments twice, and the least
difference in time between the two is heard then.

The computer of the storage does it (:func:`on_disk`), what can be sung in
Kate first, a portion at a time so that its other work goes on in between.
What a producer's list waits for (carnaval_2027) comes when it is a song of
the collection.
"""
from __future__ import annotations

import logging
import re
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.26"
TASK = "sing_along"
SOFT_FOLDER = "soft"
#: The voice in the soft version, of its own strength.
SOFT = 0.2
#: A portion ends after this long, or so many songs.
PORTION, PORTION_S = 40, 8 * 60.0
ROOM_MB = 4500
#: The disk keeps this much.
LEAVE_BYTES = 40 * 2 ** 30
#: The loose songs still to be read.
LOOSE = "carnaval_mp3"
#: Discs that came with their singer.
WITH_SINGER = re.compile(r"(?i)[(\[](?:with |w/? ?)?vocals?[)\]]")


def with_singer(name: str) -> bool:
    """Does a disc say it has the singer ("(with vocals)")? Only a choir
    ("with backing vocals") is karaoke."""
    return bool(WITH_SINGER.search(str(name)))


def soft_place(source: Path) -> Path:
    return Path(source).parent / SOFT_FOLDER / f"{Path(source).stem}.mp3"


# ------------------------------------------------- on the storage's computer

def lacks(song: Path, soft: bool) -> list[str]:
    """What is not there of a song: ``"voice"``, ``"karaoke"``, ``"soft"``
    (also when one of the two was made anew since)."""
    from . import carnaval_listen as c

    parts = {"voice": c.voice_place(song), "karaoke": c.karaoke_place(song)}
    out = [name for name, path in parts.items() if not path.is_file()]
    if soft:
        made = soft_place(song)
        if out or not made.is_file() or made.stat().st_mtime + 2 < \
                parts["karaoke"].stat().st_mtime:
            out.append("soft")
    return out


def keep_parts(stems: dict, song: Path) -> None:
    """The voice and the karaoke version of a separation beside their song,
    where they are not there yet."""
    from . import carnaval_listen as c

    for name, place, channels, rate in (
            ("vocals", c.voice_place(song), 1, 160000),
            ("instrumental", c.karaoke_place(song), 2, 320000)):
        if stems.get(name) and not place.is_file():
            put(Path(stems[name]), place, channels, rate)


def put(wav: Path, place: Path, channels: int, bitrate: int) -> None:
    from . import ffmpeg

    spare = place.with_name(f"{place.stem}.part.mp3")
    try:
        place.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg.encode_mp3(wav, spare, 44100, channels, bitrate=bitrate)
        spare.replace(place)
    finally:
        spare.unlink(missing_ok=True)


def make_soft(song: Path) -> None:
    """The karaoke version with the voice softly; what would be too loud
    together is held (Kate makes every version as loud as the others)."""
    from . import carnaval_listen as c, ffmpeg, proc

    place = soft_place(song)
    spare = place.with_name(f"{place.stem}.part.mp3")
    place.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc.run([ffmpeg.find_executable("ffmpeg"), "-v", "error", "-y",
                  "-i", str(c.karaoke_place(song)),
                  "-i", str(c.voice_place(song)), "-filter_complex",
                  "[0:a]aformat=sample_rates=44100:channel_layouts=stereo[k];"
                  "[1:a]aformat=sample_rates=44100:channel_layouts=mono,"
                  f"volume={SOFT},pan=stereo|c0=c0|c1=c0[v];"
                  "[k][v]amix=inputs=2:duration=first:normalize=0,"
                  "alimiter=limit=0.97:level=false:latency=1[m]",
                  "-map", "[m]", "-c:a", "libmp3lame", "-b:a", "256k",
                  str(spare)], timeout=600)
        spare.replace(place)
    finally:
        spare.unlink(missing_ok=True)


def on_disk(songs: list, make: bool = True) -> dict:
    """Task: ``[[song, soft]]``. Without ``make`` only looked:
    ``{"lacks": [[song, soft]]}``; else made, as many as fit in the time:
    ``{"done": [song], "failed": {song: why}, "looked": n}``."""
    import shutil

    from . import ffmpeg, proc, separation, temp_tidy, test_board

    if not make:
        return {"lacks": [[song, soft] for song, soft in songs
                          if Path(song).is_file() and
                          lacks(Path(song), soft)]}
    began = time.monotonic()
    done, failed, looked = [], {}, 0
    for song, soft in songs:
        path = Path(song)
        if looked and time.monotonic() - began > PORTION_S:
            break
        test_board.running(CODE, done=looked, total=len(songs),
                           phase=t("c26_phase"))
        try:
            if path.is_file():
                if shutil.disk_usage(path.parent).free < LEAVE_BYTES:
                    return {"done": done, "failed": failed, "looked": looked,
                            "full": True}
                wanted = lacks(path, soft)
                if {"voice", "karaoke"} & set(wanted):
                    free = proc.free_ram_mb()
                    if free is not None and free < ROOM_MB:
                        return {"done": done, "failed": failed,
                                "looked": looked, "no_room": True}
                    with temp_tidy.work_dir("kt_c26_") as work:
                        keep_parts(separation.separate_way(
                            ffmpeg.convert_to_wav(path, Path(work) /
                                                  "song.wav"),
                            Path(work) / "sep", separation.Way()), path)
                if "soft" in wanted:
                    make_soft(path)
                done.append(song)
        except Exception as exc:  # noqa: BLE001 - one song
            failed[song] = f"{type(exc).__name__}: {exc}"[:200]
        looked += 1
    return {"done": done, "failed": failed, "looked": looked}


# ------------------------------------------------------------- the program

def wanted(db) -> list[list]:
    """``[[song, soft]]`` out of the register: what Kate has with its times
    (all three versions), then the loose songs that are not that far."""
    from . import library

    first, later = [], []
    for path, sound, kind, place, timing in db.execute(
            "SELECT path, sound, kind, place, timing FROM file WHERE "
            "status='present' AND double_of='' AND (kind='mp3' OR "
            "(kind='100' AND name LIKE '%vocal%')) ORDER BY path"):
        place = str(place or "")
        if place.startswith("_"):
            continue
        if kind == "100":
            if place == library.READ_CD and sound and with_singer(path):
                first.append([sound, True])
        elif timing:
            # (a song read is known by its times, its sound beside them)
            song = sound or path
            if song.lower().endswith(".mp3"):
                first.append([song, True])
        elif place == LOOSE:
            later.append([path, False])
    return first + later


def run(context, report, cancelled, pause=time.sleep) -> str:
    from . import library, song_db, storage_host, test_board

    db = library.connect(song_db.path_of(Path(context.paths.config_dir)))
    try:
        songs = wanted(db)
    finally:
        db.close()
    made, failed, silent = 0, {}, 0
    try:
        test_board.running(CODE, phase=t("c26_phase_look"))
        got = storage_host.ask(context, TASK, {"songs": songs,
                                               "make": False},
                               cancelled, CODE)
        if not isinstance(got, dict) or "lacks" not in got:
            return t("c26_away")
        todo, total = got["lacks"], len(got["lacks"])
        while todo and not cancelled():
            test_board.running(CODE, done=total - len(todo), total=total,
                               phase=t("c26_phase"))
            got = storage_host.ask(context, TASK, {
                "songs": todo[:PORTION], "make": True}, cancelled, CODE)
            if not isinstance(got, dict) or "looked" not in got:
                break
            if got.get("full"):
                return t("c26_full").format(songs=made, left=len(todo))
            made += len(got["done"])
            failed.update(got["failed"])
            todo = todo[got["looked"]:]
            if got.get("no_room") and not got["looked"]:
                silent += 1
                if silent > 12:
                    break
                for _second in range(300):
                    if cancelled():
                        break
                    pause(1.0)
            else:
                silent = 0
        for song, why in failed.items():
            logger.warning(t("log_c26_song"), Path(song).name, why)
    finally:
        test_board.done(CODE)
    return t("c26_done").format(songs=made, failed=len(failed),
                                left=len(todo))
