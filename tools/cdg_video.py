"""CLI: a karaoke video of our own from a CD+G disc track (v1.0.66).

Usage:
    python tools/cdg_video.py <file.cdg> [--audio <file.mp3>]
                              [--lyrics <text file>] [--out <folder>]
                              [--logo <picture>] [--width 1280 --height 720]

Reads the CD+G (lines, words and their times, and for a duet who sings
what, see :mod:`modules.cdg`) and renders it with the program's own video
look on the backing track of the disc. ``--lyrics`` puts the spelling of
the real lyrics in the place of what the text reader made of the screen;
the times stay the disc's. No project is made: the video and what was
read (``.json``) go to ``--out``, by default the folder ``cdg_videos``
beside the CD+G file. Everything stays on this computer.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules import cdg, fonts, video  # noqa: E402
from modules.translations import t  # noqa: E402


def names_from(path: Path) -> tuple[str, str]:
    """``"SF278-16 - Artist - Title"`` -> ``("Artist", "Title")``."""
    parts = [part.strip() for part in path.stem.split(" - ")]
    if len(parts) >= 3:
        return parts[1], " - ".join(parts[2:])
    if len(parts) == 2:
        return parts[0], parts[1]
    return "", path.stem


def find_audio(path: Path) -> Path | None:
    for suffix in (".mp3", ".wav", ".MP3", ".WAV", ".flac", ".ogg"):
        candidate = path.with_suffix(suffix)
        if candidate.exists():
            return candidate
    return None


def make(cdg_path: Path, audio: Path, out: Path, lyrics: Path | None = None,
         logo: Path | None = None, width: int = 1280, height: int = 720,
         fps: int = 50, say=print) -> Path:
    """Read ``cdg_path`` and render it; returns the video."""
    song = cdg.read_song(cdg_path)
    if lyrics is not None:
        changed = cdg.correct(song, lyrics.read_text(encoding="utf-8"))
        say(t("cdg_video_corrected").format(count=changed))
    lines = cdg.timed_lines(song)
    if not lines:
        raise cdg.CdgError(t("cdg_video_no_words"))
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{cdg_path.stem}.json").write_text(
        json.dumps(song, ensure_ascii=False, indent=1), encoding="utf-8")
    artist, title = names_from(cdg_path)
    singers = cdg.singers_option(song, lines)
    target = out / f"{cdg_path.stem}.mp4"
    with tempfile.TemporaryDirectory() as folder:
        if logo is None:
            # The intro (title and, for a duet, the legend) only comes
            # with a logo: an empty one keeps it.
            from PIL import Image

            logo = Path(folder) / "logo.png"
            Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(logo)
        video.render_video(
            lines, audio, logo, title, target, width=width, height=height,
            fps=fps, font_path=fonts.resolve_font(""), artist=artist,
            singers=singers,
            progress=lambda share, *_rest: None)
    say(t("cdg_video_done").format(
        path=target, lines=len(lines),
        singers=", ".join(f"{code} {name}".strip() for code, name in
                          sorted((song.get("singers") or {}).items()))
        or "-"))
    return target


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="A karaoke video of our own from a CD+G file.")
    parser.add_argument("cdg", help="the .cdg file")
    parser.add_argument("--audio", default=None,
                        help="the backing track (default: beside the .cdg)")
    parser.add_argument("--lyrics", default=None,
                        help="the real lyrics, for the spelling")
    parser.add_argument("--out", default=None,
                        help="where the video goes (default: cdg_videos "
                             "beside the .cdg)")
    parser.add_argument("--logo", default=None)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=int, default=50)
    arguments = parser.parse_args(sys.argv[1:] if argv is None else argv)
    cdg_path = Path(arguments.cdg)
    audio = Path(arguments.audio) if arguments.audio else find_audio(cdg_path)
    if not cdg_path.exists() or audio is None or not audio.exists():
        print(t("cdg_video_missing").format(path=cdg_path))
        return 2
    out = (Path(arguments.out) if arguments.out
           else cdg_path.parent / "cdg_videos")
    try:
        make(cdg_path, audio, out,
             Path(arguments.lyrics) if arguments.lyrics else None,
             Path(arguments.logo) if arguments.logo else None,
             arguments.width, arguments.height, arguments.fps)
    except (cdg.CdgError, video.VideoError) as exc:
        print(exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
