"""v1.0.366: C.25 - what a producer sets before every song, taken off.

The owner, 30 December: "Berk used to give his songs a fixed intro, see
whether you can recognise it and then remove it" and "in the carnival and
other mp3 songs there can be intros of producers".

Such an intro is the very same sound at the beginning of different songs.
Of the first :data:`LOOK_S` seconds of every song a print is made (32 bits
per 12 ms: in which bands the sound grows, after Haitsma and Kalker; it
survives an mp3). Two songs that begin with the same prints and then go on
differently have a piece in common; :data:`SONGS_LEAST` songs of different
titles with the same piece: that is no music of the song. The same song
twice goes on alike and is left alone.

The computer of the storage does the looking (:func:`find_on_disk`) and the
cutting (:func:`cut_on_disk`: whole mp3 frames, nothing encoded anew; what
was goes to ``_to_delete`` in the root of the storage). The voice and the
karaoke version kept with a song are cut alike and what was heard of it
moves along. So many songs as ``config\\intro.json`` allows (``{"cut": 20}``
or ``"all"``); the list is ``nakijken\\carnaval\\intros.csv``.

v1.0.367 (the owner: "the same goes for an outro"): what stands behind
every song too - the last :data:`LOOK_S` seconds looked at backwards.
"""
from __future__ import annotations

import csv
import json
import logging
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Sequence

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.25"
FIND, CUT = "intros_find", "intros_cut"
CONFIG = "intro.json"
LIST = "intros.csv"
#: The folders of loose songs under the media (USDB's times are of the very
#: recording: those stay).
FOLDERS = ("carnaval_mp3", "carnaval_2*", "carnaval_read",
           "karaokevideo/originelen")
RATE, FRAME, HOP, BANDS = 5512, 2048, 64, 33
STEP_S = HOP / RATE
LOOK_S = 45.0
#: An intro: so long, over by then, and begun with the sound.
SHORTEST_S, LAST_S, BEGINS_S = 1.4, 25.0, 1.5
#: Of 32 bits so many may differ in the piece two songs share; behind it
#: they differ in more.
SAME_BITS, OTHER_BITS = 9.0, 12.0
SMOOTH = 60
SONGS_LEAST = 3
VOTES = 5
PORTION = 25


# --------------------------------------------------------------- the prints

def prints(wave):
    """``(prints, loudness)`` per :data:`STEP_S` of mono sound."""
    import numpy as np

    count = (len(wave) - FRAME) // HOP
    if count < 100:
        return np.zeros(0, "uint32"), np.zeros(0, "float32")
    edges = np.geomspace(300, 2000, BANDS + 1) * FRAME / RATE
    window = np.hanning(FRAME).astype("float32")
    energy = np.zeros((count, BANDS), "float32")
    loud = np.zeros(count, "float32")
    for start in range(0, count, 512):
        some = min(512, count - start)
        rows = np.lib.stride_tricks.as_strided(
            wave[start * HOP:], (some, FRAME),
            (wave.strides[0] * HOP, wave.strides[0]))
        power = np.abs(np.fft.rfft(rows * window, axis=1)) ** 2
        for band in range(BANDS):
            low, high = int(edges[band]), max(int(edges[band]) + 1,
                                              int(edges[band + 1]))
            energy[start:start + some, band] = power[:, low:high].sum(1)
        middle = rows[:, FRAME // 2 - HOP:FRAME // 2 + HOP]
        loud[start:start + some] = np.sqrt((middle ** 2).mean(1))
    slope = energy[:, :-1] - energy[:, 1:]
    grows = np.zeros((count, 32), bool)
    grows[1:] = slope[1:] > slope[:-1]
    out = (grows * (np.uint32(1) << np.arange(32, dtype="uint32"))).sum(
        1, dtype="uint32")
    return out, loud


def begins(loud) -> int:
    """The first step with sound in it."""
    import numpy as np

    if not len(loud):
        return 0
    there = np.flatnonzero(loud > max(60.0, 0.03 * float(loud.max())))
    return int(there[0]) if len(there) else len(loud)


def _bits(values):
    import numpy as np

    table = np.array([bin(n).count("1") for n in range(65536)], "uint8")
    return table[values & 0xffff] + table[values >> 16]


def shared(one, two, shift: int) -> tuple[int, int] | None:
    """The longest piece ``one`` has in common with ``two`` (that has it
    ``shift`` steps later), as steps of ``one``; None when there is none or
    they go on alike after it."""
    import numpy as np

    first = max(0, -shift)
    last = min(len(one), len(two) - shift)
    if last - first < 3 * SMOOTH:
        return None
    apart = _bits(one[first:last] ^ two[first + shift:last + shift]).astype(
        "float32")
    line = np.convolve(apart, np.ones(SMOOTH) / SMOOTH, "same")
    # (at the edges the mean counts what is not there)
    size = np.convolve(np.ones(len(apart)), np.ones(SMOOTH) / SMOOTH, "same")
    low = np.concatenate([[False], line / size < SAME_BITS, [False]])
    turns = np.flatnonzero(low[1:] != low[:-1])
    runs = [(int(a), int(b)) for a, b in zip(turns[::2], turns[1::2])]
    if not runs:
        return None
    start, end = max(runs, key=lambda run: run[1] - run[0])
    rest = apart[end + SMOOTH:end + SMOOTH + int(8 / STEP_S)]
    if len(rest) < 2 / STEP_S or rest.mean() < OTHER_BITS:
        return None
    return first + start, first + end


def common(songs: Sequence[tuple]) -> dict[int, tuple[float, int]]:
    """``{song: (its intro ends at s, group)}`` of ``[(prints, loudness,
    title)]`` (``title``: the letters of it, to tell two songs apart)."""
    import numpy as np

    most = int(LAST_S / STEP_S)
    starts = [begins(loud) for _print, loud, _title in songs]
    keys, owners, places = [], [], []
    for number, (print_, loud, _title) in enumerate(songs):
        low = starts[number]
        part = np.arange(low, min(len(print_), low + most))
        if not len(part):
            continue
        part = part[loud[part] > 0.05 * float(loud.max())]
        keys.append(print_[part])
        owners.append(np.full(len(part), number, "int64"))
        places.append(part.astype("int64"))
    if not keys:
        return {}
    keys, owners, places = map(np.concatenate, (keys, owners, places))
    order = np.lexsort((places, owners, keys))
    keys, owners, places = keys[order], owners[order], places[order]
    votes = []
    for step in (1, 2, 3):
        same = np.flatnonzero((keys[step:] == keys[:-step]) &
                              (owners[step:] != owners[:-step]))
        shift = (places[same + step] - places[same]) // 3 + 5000
        votes.append((owners[same] << 40) | (owners[same + step] << 16) |
                     shift)
    found, count = np.unique(np.concatenate(votes), return_counts=True)
    ends: dict[int, list[int]] = defaultdict(list)
    root: dict[int, int] = {}

    def top(item: int) -> int:
        while root.setdefault(item, item) != item:
            item = root[item]
        return item

    done: dict = {}
    for code, many in sorted(zip(found.tolist(), count.tolist()),
                             key=lambda item: -item[1]):
        if many < VOTES:
            break
        one, two = code >> 40, (code >> 16) & 0xffffff
        if songs[one][2] == songs[two][2] or done.get((one, two), 0) >= 3:
            continue
        done[(one, two)] = done.get((one, two), 0) + 1
        about = ((code & 0xffff) - 5000) * 3
        piece = shift = None
        for near in range(about, about + 3):
            piece = shared(songs[one][0], songs[two][0], near)
            if piece:
                shift = near
                break
        if not piece:
            continue
        low, high = piece
        if (high - low) * STEP_S < SHORTEST_S or \
                (low - starts[one]) * STEP_S > BEGINS_S or \
                (low + shift - starts[two]) * STEP_S > BEGINS_S or \
                high * STEP_S > LAST_S or \
                (high + shift) * STEP_S > LAST_S:
            continue
        done[(one, two)] = 3
        ends[one].append(high)
        ends[two].append(high + shift)
        root[top(one)] = top(two)
    groups = defaultdict(list)
    for item in ends:
        groups[top(item)].append(item)
    out: dict[int, tuple[float, int]] = {}
    number = 0
    for items in sorted(groups.values(), key=len, reverse=True):
        titles = {songs[item][2] for item in items}
        if len(titles) < SONGS_LEAST:
            continue
        long = {item: statistics.median(ends[item]) - starts[item]
                for item in items}
        usual = statistics.median(long.values())
        number += 1
        for item in items:
            if abs(long[item] - usual) * STEP_S <= 0.5:
                out[item] = (cut_at(songs[item][1], statistics.median(
                    ends[item])), number)
    return out


def cut_at(loud, end: float) -> float:
    """The quietest moment about the end of the piece, in seconds of the
    sound (a print is of the middle of its frame)."""
    import numpy as np

    low = max(0, int(end - 0.25 / STEP_S))
    high = min(len(loud), int(end + 0.35 / STEP_S))
    if high <= low:
        return round(end * STEP_S + FRAME / RATE / 2, 3)
    part = np.convolve(loud[low:high], np.ones(4) / 4, "same")[2:-2]
    # (quiet for what stands around it, or the end is where it is)
    if len(part) and part.min() < 0.4 * float(np.median(part)):
        end = low + 2 + int(part.argmin())
    return round(end * STEP_S + FRAME / RATE / 2, 3)


# ------------------------------------------------- on the storage's computer

def _title(path: Path) -> str:
    from . import library, song_names

    artist, title = library.names_of(path)
    return song_names.loose(title) or song_names.letters(artist)


def _sound(tool, path: Path, tail: bool):
    """The first (``tail``: the last) piece of a song, mono; the last one
    backwards, so that its end is where it begins."""
    import subprocess

    import numpy as np

    from . import proc

    try:
        done = proc.run([tool, "-v", "error",
                         *(("-sseof", f"-{LOOK_S}") if tail else
                           ("-t", str(LOOK_S))), "-i", str(path), "-ac", "1",
                         "-ar", str(RATE), "-f", "s16le", "-"], text=False,
                        check=False, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return np.zeros(0, "float32")
    wave = np.frombuffer(done.stdout[:len(done.stdout) // 2 * 2],
                         "<i2").astype("float32")
    return wave[::-1].copy() if tail else wave


def find_on_disk(media: str) -> dict:
    """Task: every loose song looked at; ``{"found": [{"file", "at",
    "group", "tail"}], "looked": n}`` (``file``: under the media; ``at``:
    the seconds to go off, ``tail``: at its end)."""
    from . import ffmpeg, test_board

    base = Path(media)
    tool = ffmpeg.find_executable("ffmpeg")
    if tool is None:
        raise RuntimeError(t("err_ffmpeg_missing"))
    paths = sorted({path for folder in FOLDERS for path in
                    base.glob(f"{folder}/*.mp3")})
    songs: dict[bool, list] = {False: [], True: []}
    kept: dict[bool, list] = {False: [], True: []}
    for number, path in enumerate(paths):
        if number % 20 == 0:
            test_board.running(CODE, done=number, total=len(paths),
                               phase=t("c25_phase_look"))
        for tail in (False, True):
            print_, loud = prints(_sound(tool, path, tail))
            if len(print_):
                songs[tail].append((print_, loud, _title(path)))
                kept[tail].append(path)
    test_board.running(CODE, phase=t("c25_phase_compare"))
    return {"looked": len(kept[False]), "found": [
        {"file": kept[tail][item].relative_to(base).as_posix(), "at": at,
         "group": f"{'outro' if tail else 'intro'} {group}", "tail": tail}
        for tail in (False, True) for item, (at, group) in
        sorted(common(songs[tail]).items(),
               key=lambda row: (row[1][1], row[0]))]}


def companions(path: Path) -> list[Path]:
    """The song, and the voice and the karaoke version kept with it."""
    return [path] + [place for place in (
        path.parent / "stem" / path.name,
        path.parent / "karaoke" / path.name,
        path.parent / "soft" / path.name) if place.is_file()]


def cut_on_disk(songs: list, media: str, day: str) -> dict:
    """Task: ``[[file, seconds, seconds at the end]]`` cut; ``{"done":
    [file], "left": {file: why}, "long": {file: s it lasts now}}``."""
    from . import ffmpeg, library, test_board

    base = Path(media)
    aside = library.aside_of(base) / f"intros_{day}"
    done, left, long = [], {}, {}
    for number, (name, at, tail) in enumerate(songs):
        test_board.running(CODE, done=number, total=len(songs),
                           phase=t("c25_phase_cut"))
        try:
            why = _cut_all(companions(base / name), float(at), base, aside,
                           float(tail))
        except Exception as exc:  # noqa: BLE001 - one song
            why = f"{type(exc).__name__}: {exc}"[:120]
        if why:
            left[name] = why
        else:
            done.append(name)
            long[name] = round(ffmpeg.probe(base / name).duration, 2)
    return {"done": done, "left": left, "long": long}


def _cut_all(paths: list[Path], at: float, base: Path, aside: Path,
             tail: float = 0.0) -> str:
    """The files without their first ``at`` and last ``tail`` seconds, all
    or none."""
    from . import ffmpeg, proc

    tool = ffmpeg.find_executable("ffmpeg")
    made = []
    try:
        for path in paths:
            if (aside / path.relative_to(base)).exists():
                return "cut before"
            part = path.with_name(f"{path.stem}.kt_cut.mp3")
            made.append((path, part))
            whole = ffmpeg.probe(path).duration
            proc.run([tool, "-v", "error", "-y",
                      *(("-ss", f"{at:.3f}") if at else ()), "-i",
                      str(path), *(("-t", f"{whole - at - tail:.3f}")
                                   if tail else ()), "-map", "0:a", "-map_metadata", "0", "-c",
                      "copy", str(part)], timeout=300)
            gone = whole - ffmpeg.probe(part).duration
            if abs(gone - at - tail) > 0.4:
                return f"{gone:.1f} s"
        for path, part in made:
            target = aside / path.relative_to(base)
            target.parent.mkdir(parents=True, exist_ok=True)
            path.replace(target)
            part.replace(path)
        return ""
    finally:
        for _path, part in made:
            part.unlink(missing_ok=True)


# ------------------------------------------------------------- the program

def earlier(data: dict, by: float, long: float = 1e9) -> dict:
    """What was heard of a song (:mod:`modules.heard_store`), ``by`` seconds
    earlier; a word heard in a piece that went, goes (``long``: how long the
    song lasts now)."""
    from . import voice_sound

    out = dict(data)

    def said(rows):
        return [[row[0], round(float(row[1]) - by, 2), *row[2:]]
                for row in rows if -0.2 < float(row[1] or 0) - by < long]

    for name in ("whisper", "murmel_words"):
        if out.get(name):
            out[name] = said(out[name])
    if out.get("others"):
        out["others"] = {name: said(rows) for name, rows in
                         out["others"].items()}
    out["words"] = [[row[0], None if row[1] is None else
                     round(max(0.0, float(row[1]) - by), 2), *row[2:]]
                    for row in out.get("words") or []]
    if out.get("laid"):
        out["laid"] = {name: [None if row is None else
                              [round(max(0.0, row[0] - by), 3), *row[1:]]
                              for row in rows]
                       if isinstance(rows, list) else rows
                       for name, rows in out["laid"].items()}
    if out.get("loud"):
        out["loud"] = voice_sound.packed(voice_sound.unpacked(
            out["loud"])[int(round(by / voice_sound.STEP_S)):])
    for name in ("audio_sum", "timed_as", "scored"):
        out.pop(name, None)
    return out


def allowed(config_dir: Path):
    try:
        found = json.loads((Path(config_dir) / CONFIG).read_text(
            encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def run(context, report, cancelled) -> str:
    from . import library, song_rename, storage_host, test_board, work_queue

    config_dir = Path(context.paths.config_dir)
    media = str(library.media_of(context))
    try:
        got = storage_host.ask(context, FIND, {"media": media}, cancelled,
                               CODE)
        if not isinstance(got, dict) or "found" not in got:
            return t("c25_away")
        found = got["found"]
        allow = allowed(config_dir)
        not_these = set(allow.get("not") or ())
        most = allow.get("cut") or 0
        cuts: dict[str, list[float]] = {}
        for row in found:
            if row["group"] not in not_these:
                cuts.setdefault(row["file"], [0.0, 0.0])[
                    bool(row["tail"])] = row["at"]
        ready = [[name, *both] for name, both in cuts.items()]
        chosen = ready if most == "all" else ready[:int(most)]
        # (a song a round has on another computer now: another time)
        busy = song_rename._in_work(work_queue.queue_for(context).ensure()) \
            if chosen else ""
        chosen = [row for row in chosen if not song_rename._named(
            Path(row[0]).stem, busy)]
        done: set = set()
        for start in range(0, len(chosen), PORTION):
            if cancelled():
                break
            part = chosen[start:start + PORTION]
            answer = storage_host.ask(context, CUT, {
                "songs": part, "media": media,
                "day": time.strftime("%Y%m%d")}, lambda: False, CODE)
            if not isinstance(answer, dict):
                break
            for name, at, _tail in part:
                if name in answer["done"]:
                    done.add(name)
                    _follow(context, Path(media) / name, at,
                            answer["long"][name])
            for name, why in answer["left"].items():
                logger.warning(t("log_c25_left"), name, why)
        if most and most != "all":
            (config_dir / CONFIG).write_text(json.dumps(
                dict(allow, cut=0), indent=1), encoding="utf-8")
        write_list(Path(context.paths.root) / "nakijken" / "carnaval",
                   found, done)
    finally:
        test_board.done(CODE)
    return t("c25_done").format(
        looked=got["looked"], songs=len(found),
        groups=len({row["group"] for row in found}), cut=len(done))


def _follow(context, mp3: Path, by: float, long: float) -> None:
    """What the program knows of the song: where it was heard, earlier."""
    from . import carnaval_listen, heard_store, heard_timing, library

    library.touch(mp3)
    path = Path(context.paths.root) / "nakijken" / "carnaval" / "timing" / \
        f"{mp3.stem}.json"
    data = heard_store.read(path)
    if not data or not data.get("whisper"):
        return
    data = earlier(data, by, long)
    if heard_store.write(path, data):
        lyric, _found, _ways, _heard = carnaval_listen.lyrics_of(
            Path(context.paths.root), mp3, data)
        carnaval_listen.rescore(path, lyric, mp3)
        heard_timing.beside(mp3, heard_store.read(path) or {})


def write_list(folder: Path, found: list[dict], done: set) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / LIST, "w", encoding="utf-8-sig", newline="") as sheet:
        writer = csv.writer(sheet, delimiter=";")
        writer.writerow(["group", "songs", "file", "seconds", "cut"])
        sizes = defaultdict(int)
        for row in found:
            sizes[row["group"]] += 1
        for row in found:
            writer.writerow([row["group"], sizes[row["group"]], row["file"],
                             row["at"], "yes" if row["file"] in done else ""])
