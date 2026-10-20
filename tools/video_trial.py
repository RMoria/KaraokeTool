"""CLI: read karaoke videos for their text and timing (v1.0.30).

Usage:
    python tools/video_trial.py <folder with videos> [--input <projects>]
                                [--only <part of a name>] [--refresh]

Per video it finds the project the song belongs to, fetches the real text
from the lyrics sites, reads the video and prints how much of the song was
found. The report is also written to ``logs/video_trial.json``. What the
sites gave is kept in ``cache/reference_lyrics`` and what the text reader
saw in ``cache/video_read``, so a second run is quick. Both folders stay on
this computer.

A video whose project cannot be told gets no project; put the right one in
``video_matches.json`` in the folder of the videos:

    {"<video file name>": {"project": "<project>", "artist": "...",
                           "title": "..."}}
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules import video_lyrics, video_trial  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Read karaoke videos for their text and timing.")
    parser.add_argument("videos", metavar="<videos>",
                        help="the folder with the karaoke videos")
    parser.add_argument("--input", default=str(ROOT / "input"),
                        help="the folder with the projects")
    parser.add_argument("--only", default=None,
                        help="only the videos with this text in their name")
    parser.add_argument("--refresh", action="store_true",
                        help="fetch the lyrics again")
    arguments = parser.parse_args(sys.argv[1:] if argv is None else argv)
    folder = Path(arguments.videos)
    if not folder.is_dir():
        print(f"Not a folder: {folder}")
        return 2
    cache = ROOT / "cache" / "video_read"
    if arguments.refresh:
        from modules import lyrics_fetch

        for old in lyrics_fetch.CACHE_DIR.glob("*/reference.json"):
            old.unlink()
    try:
        results = video_trial.run_trial(
            folder, Path(arguments.input), cache=cache,
            say=lambda message: print(message, flush=True),
            save_to=ROOT / "logs" / "video_trial.json", only=arguments.only)
    except video_lyrics.OcrUnavailable as exc:
        print(exc)
        return 3
    print()
    print(video_trial.report(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
