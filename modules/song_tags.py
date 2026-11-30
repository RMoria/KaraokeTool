"""C.7: the tags of the songs made the same everywhere (v1.0.84).

The owner: "Cdg teksten en de mp3's hebben vaak tags. Haal degene weg die
niets met de artiest/titel/versie te maken hebben. Maak het uniform voor
artiest/titel/versie". The music of the karaoke CDs carried an album
("Karaoke Diversen", a maker's disc), a genre, comments ("Tagged &
Renamed by ..."), a publisher, a track number; a third had no artist or
title. The name of the file is the truth (it was made right by hand):
``Artist (with vocals) - Title (Version).mp3`` gives

* ``artist`` - ``Artist``;
* ``title`` - ``Title``;
* ``version`` - what stands between brackets, in the artist's part and
  at the end of the title (``with vocals, Version``); left out when
  there is none.

Every other tag goes, and so does a picture in the file. The music is
copied as it is (``ffmpeg -c copy``); a file that already has exactly
these tags is not touched. The readings of the discs
(``cdg_text/<name>.json``, and beside a disc read completely) get the
same artist, title and version.

v1.0.86: what is done is kept as it goes (``cdg_text/song_tags_done.json``,
each file with its size and time), so C.7 stopped in the middle - by the
owner, by an update - goes on where it was, and a file that did not
change since is not looked at again.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.7"
AUDIO = (".mp3",)
KEYS = ("artist", "title", "version")
_BRACKETS = re.compile(r"\s*[\(\[]([^\)\]]*)[\)\]]\s*$")
_INNER = re.compile(r"\s*[\(\[]([^\)\]]*)[\)\]]")


def parse_name(name: str) -> dict:
    """``{"artist", "title", "version"}`` from a file name."""
    stem = Path(str(name)).stem.strip()
    if " - " in stem:
        artist, title = stem.split(" - ", 1)
    else:
        artist, title = "", stem
    versions = [part.strip() for part in _INNER.findall(artist)]
    artist = _INNER.sub("", artist).strip()
    tail = []
    while True:
        found = _BRACKETS.search(title)
        if not found or found.start() == 0:
            break
        tail.insert(0, found.group(1).strip())
        title = title[:found.start()].strip()
    versions += tail
    return {"artist": artist, "title": title,
            "version": ", ".join(part for part in versions if part)}


def wanted_tags(name: str) -> dict:
    """The tags a music file of this name should have (no empty ones)."""
    return {key: value for key, value in parse_name(name).items() if value}


def current_tags(path: Path) -> dict | None:
    """The tags of a music file (lower-case keys), ``None`` when ffprobe
    cannot read it."""
    from . import ffmpeg as ffmpeg_module, proc

    probe = ffmpeg_module.find_executable("ffprobe")
    if probe is None:
        return None
    try:
        result = proc.run([probe, "-v", "quiet", "-show_entries",
                           "format_tags:stream=codec_type", "-of", "json",
                           str(path)], timeout=60, check=False)
        data = json.loads(result.stdout or "{}")
    except (OSError, ValueError):
        return None
    tags = {str(key).lower(): str(value) for key, value in
            ((data.get("format") or {}).get("tags") or {}).items()}
    if any(stream.get("codec_type") == "video"
           for stream in data.get("streams") or []):
        tags["(picture)"] = "1"
    return tags


def is_tidy(tags: dict, wanted: dict) -> bool:
    """Exactly the wanted tags (ffmpeg's own encoder tag aside)."""
    have = {key: value for key, value in tags.items()
            if key not in ("encoder",)}
    return have == {key: value for key, value in wanted.items()}


def retag(path: Path, wanted: dict) -> bool:
    """Only ``wanted`` on the music file, the sound copied as it is."""
    from . import ffmpeg as ffmpeg_module, proc

    executable = ffmpeg_module.find_executable("ffmpeg")
    if executable is None:
        return False
    path = Path(path)
    spare = path.with_name(path.stem + ".retag" + path.suffix)
    command = [executable, "-v", "error", "-y", "-i", str(path),
               "-map", "0:a", "-c", "copy", "-map_metadata", "-1",
               "-id3v2_version", "3", "-write_id3v1", "0"]
    for key, value in wanted.items():
        command += ["-metadata", f"{key}={value}"]
    command.append(str(spare))
    try:
        result = proc.run(command, timeout=300, check=False)
        if result.returncode != 0 or not spare.is_file() or \
                spare.stat().st_size < 1024:
            spare.unlink(missing_ok=True)
            return False
        shutil.copystat(path, spare)
        spare.replace(path)
    except OSError:
        spare.unlink(missing_ok=True)
        return False
    return True


def tidy_reading(path: Path, disc_name: str) -> bool:
    """Artist, title and version of a reading (json) like the name."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    wanted = parse_name(disc_name)
    if all(str(data.get(key) or "") == wanted[key] for key in KEYS):
        return False
    data.update(wanted)
    spare = Path(path).with_name(Path(path).name + ".tmp")
    spare.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    spare.replace(path)
    return True


def music_files(discs: Path) -> list[Path]:
    """The music of the karaoke CDs: beside the discs and beside those
    read completely."""
    from . import cdg_done

    out = []
    for folder in (Path(discs), cdg_done.read_folder(discs)):
        if folder.is_dir():
            out += sorted(p for p in folder.iterdir()
                          if p.suffix.lower() in AUDIO and
                          p.with_suffix(".cdg").exists())
    return out


DONE_FILE = "song_tags_done.json"


def _stamp(path: Path) -> list:
    info = Path(path).stat()
    return [info.st_size, round(info.st_mtime, 1)]


class Done:
    """The files C.7 finished, with their size and time."""

    SAVE_EVERY_S = 60.0

    def __init__(self, folder: Path) -> None:
        import time

        self.path = Path(folder) / DONE_FILE
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            found = {}
        self.files = found if isinstance(found, dict) else {}
        self._saved = time.monotonic()
        self._clock = time.monotonic

    def has(self, path: Path) -> bool:
        try:
            return self.files.get(str(path)) == _stamp(path)
        except OSError:
            return False

    def add(self, path: Path) -> None:
        try:
            self.files[str(path)] = _stamp(path)
        except OSError:
            return
        if self._clock() - self._saved >= self.SAVE_EVERY_S:
            self.save()

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            spare = self.path.with_name(self.path.name + ".tmp")
            spare.write_text(json.dumps(self.files), encoding="utf-8")
            spare.replace(self.path)
            self._saved = self._clock()
        except OSError:
            pass


def run(context, report, cancelled) -> str:
    from . import cdg_done, cdg_text, cdg_videos, test_panel

    discs = cdg_videos.discs_folder(context)
    files = music_files(discs)
    done = Done(cdg_text.folder_of(discs))
    steps = test_panel.Steps(report, CODE, len(files))
    counts = {"tidy": 0, "retagged": 0, "failed": 0, "unread": 0,
              "readings": 0, "before": 0}
    removed: dict[str, int] = {}
    failed = []
    for path in files:
        if cancelled():
            break
        steps.tick()
        if done.has(path):
            counts["before"] += 1
            continue
        tags = current_tags(path)
        if tags is None:
            counts["unread"] += 1
            continue
        wanted = wanted_tags(path.name)
        if is_tidy(tags, wanted):
            counts["tidy"] += 1
            done.add(path)
            continue
        for key in tags:
            if key not in wanted and key != "encoder":
                removed[key] = removed.get(key, 0) + 1
        if retag(path, wanted):
            counts["retagged"] += 1
            done.add(path)
        else:
            counts["failed"] += 1
            failed.append(path.name)
    done.save()
    for folder, pattern in ((cdg_text.folder_of(discs), "*.json"),
                            (cdg_done.read_folder(discs), "*.json")):
        if cancelled() or not folder.is_dir():
            continue
        for reading in folder.glob(pattern):
            if reading.name in (DONE_FILE, "intro.json") or \
                    reading.name.startswith("final_pass_") or \
                    reading.name.endswith(".timing.json") or \
                    not reading.with_suffix(".cdg").exists() and \
                    not (discs / (reading.stem + ".cdg")).exists():
                continue
            if tidy_reading(reading, reading.stem + ".cdg"):
                counts["readings"] += 1
    out = ["## " + t("song_tags_title"), "",
           t("song_tags_intro").format(files=len(files), **counts)]
    if removed:
        out.append(t("song_tags_removed").format(tags=", ".join(
            f"{key} ({count})" for key, count in sorted(
                removed.items(), key=lambda item: -item[1])[:15])))
    for name in failed[:15]:
        out.append(f"- {name}")
    return "\n".join(out)
