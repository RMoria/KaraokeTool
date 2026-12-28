"""v1.0.104: a project from a song at 100 %.

The owner (30 October): a parody made on the timing of a song that was
read completely. The music of the CD or the KaraFun video is the karaoke
track, the word timing read from it (with the lead taken off) is the
basis, and the lines of the parody are laid on it line by line.

What the project gets (and nothing of the lyrics is ever logged):

* ``input/karaoke.mp3`` - the music of the 100 % song;
* ``settings/timing_original.json`` - the song's own word timing (the
  timing of the original text, as the editor and the tests read it);
* ``settings/timing_auto.json`` - the lines of the parody on the timing
  of the song's lines, line for line (the words of a line share its time
  by their length); hand timing is never written - it is the owner's;
* ``input/karaoke_text.txt`` - the parody lines;
* ``settings/from_hundred.json`` - where it came from.
"""
from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

logger = logging.getLogger(__name__)

#: v1.0.111: K.1 keeps the sound unchanged (.m4a, .opus, ...).
AUDIO = (".mp3", ".wav", ".ogg", ".flac", ".m4a", ".opus", ".mka")
READ_FOLDERS = ("karaokecd_read", "karafun_read")


def sources(videos_folder: Path) -> list[dict]:
    """Every song at 100 %: ``{"name", "kind", "music", "timing"}`` from
    ``karaokecd_read`` and ``karafun_read`` beside the videos folder, and
    the other videos read completely."""
    found = []
    for folder_name in READ_FOLDERS:
        folder = Path(videos_folder).parent / folder_name
        if not folder.is_dir():
            continue
        for timing in sorted(folder.glob("*.timing.json")):
            stem = timing.name[:-len(".timing.json")]
            music = next((folder / (stem + ext) for ext in AUDIO
                          if (folder / (stem + ext)).exists()), None)
            if music is not None:
                found.append({"name": stem, "kind": "cdg"
                              if folder_name == "karaokecd_read"
                              else "karafun", "music": music,
                              "timing": timing})
    # v1.0.337: the videos of other makers read completely, their timing
    # beside them
    from . import library

    for video in library.paths_under(videos_folder, ("100",)) or []:
        timing = video.with_name(video.stem + ".timing.json")
        if timing.exists():
            found.append({"name": video.stem, "kind": "video",
                          "music": video, "timing": timing})
    return found


def search(items: list[dict], query: str) -> list[dict]:
    """The sources whose name holds every word of ``query``."""
    words = [word for word in query.lower().split() if word]
    return [item for item in items
            if all(word in item["name"].lower() for word in words)]


def source_lines(source: dict) -> list[dict]:
    """The lines of the song's timing (``text``, ``start``, ``end``,
    ``words``), their own clock."""
    data = json.loads(Path(source["timing"]).read_text(encoding="utf-8"))
    out = []
    for line in data.get("lines") or []:
        words = [w for w in line.get("words") or [] if w.get("text")]
        if words:
            out.append({"text": str(line.get("text") or ""),
                        "start": float(words[0]["start"]),
                        "end": float(words[-1]["end"]), "words": words})
    return out


def _spread(words: list[str], start: float, end: float) -> list[tuple]:
    """The words of a line over its time, by their length."""
    total = sum(len(word) for word in words) or 1
    span = max(end - start, 0.01)
    moment, out = start, []
    for word in words:
        part = span * len(word) / total
        out.append((word, round(moment, 3), round(moment + part, 3)))
        moment += part
    return out


def parody_timing(lines: list[dict], parody: list[str], lead: float = 0.0):
    """The parody lines on the song's lines, one for one: ``TimedLine``s.
    A parody with more lines than the song gets the last line's time
    after it (short); fewer simply uses the first ones."""
    from .timing import Syllable, TimedLine

    out = []
    for number, text in enumerate(parody):
        words = text.split()
        if not words:
            continue
        base = lines[min(number, len(lines) - 1)]
        start, end = base["start"] + lead, base["end"] + lead
        if number >= len(lines):
            start = end = lines[-1]["end"] + lead
            end += 0.5 * len(words)
        syllables = tuple(
            Syllable(text=(" " if index else "") + word, start=a, end=b)
            for index, (word, a, b) in enumerate(
                _spread(words, start, end)))
        out.append(TimedLine(index=len(out) + 1, text=text, crowd=False,
                             syllables=syllables, quality="word",
                             block=0))
    return out


def make_project(paths, source: dict, parody: list[str],
                 lead: float = 0.0) -> dict:
    """Make the project of ``paths`` (:class:`filesystem.ProjectPaths` of
    the new project) from ``source``. Nothing that exists is overwritten:
    returns ``{"made": [...], "kept": [...]}`` (names of files)."""
    from . import filesystem, history, pipeline, timing as timing_module

    filesystem.ensure_directories(paths)
    made, kept = [], []

    def put(target: Path, writer) -> None:
        if target.exists():
            kept.append(target.name)
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        writer(target)
        made.append(target.name)

    music = Path(source["music"])
    if music.suffix.lower() in AUDIO:
        put(paths.input_dir /
            f"{pipeline.TRACK_KARAOKE}{music.suffix.lower()}",
            lambda target: shutil.copyfile(music, target))
    else:                               # v1.0.337: a video, its sound
        from . import ffmpeg

        put(paths.input_dir / f"{pipeline.TRACK_KARAOKE}.mp3",
            lambda target: ffmpeg.encode_mp3(music, target, 44100, 2,
                                             bitrate=320000))
    lines = source_lines(source)

    def original(target: Path) -> None:
        out = [{"line_no": number, "text": line["text"],
                "start": round(line["start"] + lead, 3),
                "end": round(line["end"] + lead, 3), "by_hand": False,
                "words": [{"text": str(w["text"]),
                           "start": round(float(w["start"]) + lead, 3),
                           "end": round(float(w["end"]) + lead, 3)}
                          for w in line["words"]]}
               for number, line in enumerate(lines, 1)]
        history.keep_a_copy(target)
        target.write_text(json.dumps({
            "version": "from_hundred", "clock": "karaoke",
            "source": source["name"], "lead": lead, "lines": out},
            ensure_ascii=False, indent=1), encoding="utf-8")

    put(paths.settings_dir / pipeline.ORIGINAL_TIMING, original)
    parody = [line.strip() for line in parody if line.strip()]
    if parody and lines:
        put(paths.input_dir / "karaoke_text.txt",
            lambda target: target.write_text("\n".join(parody) + "\n",
                                             encoding="utf-8"))
        put(paths.timing_auto_file, lambda target:
            timing_module.save_timing(
                parody_timing(lines, parody, lead), target,
                project=paths.song, version="from_hundred"))
    put(paths.settings_dir / "from_hundred.json", lambda target:
        target.write_text(json.dumps({"source": source["name"],
                                      "kind": source["kind"],
                                      "lead": lead}, indent=1),
                          encoding="utf-8"))
    return {"made": made, "kept": kept}
