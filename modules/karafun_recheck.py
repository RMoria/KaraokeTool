"""K.5: the KaraFun videos at 100 % checked again (v1.0.130).

The owner, 9 November: "100% moet betrouwbaar zijn". Of the 933 videos
that stood at 100 % that day, 890 failed against their lyrics. This test
holds the text of every video in ``karafun_read`` against its lyrics
once more, with the rules of now: no lyrics, or a word where the lyrics
have another one for one (:func:`modules.text_check.differing`), is a
fault. Nothing moves; every video has a row in
``karafun_read/nacontrole_k5.csv`` and the report says how many faults
there are per thousand words.
"""
from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "K.5"
OVERVIEW = "nacontrole_k5.csv"
COLUMNS = ("video", "result", "words", "differs", "examples")
TIMING = ".timing.json"


def judge(words: list[str], lyric_lines) -> dict:
    """One video's words against its lyrics: ``result`` ("ok",
    "no_lyrics", "differs"), the count and a few of the pairs."""
    from . import text_check

    lyric = [text_check.plain(word) for line in lyric_lines or ()
             for word in str(line).split()]
    plains = [text_check.plain(word) for word in words]
    if not [word for word in lyric if word]:
        return {"result": "no_lyrics", "words": len(words), "differs": 0,
                "examples": ""}
    found = text_check.differing(plains, lyric)
    return {"result": "differs" if found else "ok", "words": len(words),
            "differs": len(found),
            "examples": " ".join(f"{plains[index]}>{right}"
                                 for index, right in found[:6])}


def run(context, report, cancelled) -> str:
    from . import karafun_check, lyrics_fetch, video_trial
    from . import video_on_original as vo

    folder = karafun_check.read_folder(video_trial.videos_folder(context))
    files = sorted(folder.glob(f"*{TIMING}")) if folder.is_dir() else []
    if not files:
        return t("k5_none").format(folder=folder)
    rows = []
    for number, path in enumerate(files, 1):
        if cancelled():
            break
        stem = path.name[:-len(TIMING)]
        report(int(100 * number / len(files)), stem[:60])
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rows.append({"video": stem, "result": "unreadable"})
            continue
        words = [str(word.get("text", "")) for line in data.get("lines") or []
                 for word in line.get("words") or []]
        artist, title = vo.names_of(Path(stem + ".mp4"))
        try:
            reference = lyrics_fetch.fetch_reference(artist, title)
        except Exception:  # noqa: BLE001 - one song, not the test
            reference = None
        rows.append({"video": stem, **judge(
            words, getattr(reference, "lines", None))})
    overview = folder / OVERVIEW
    try:
        with overview.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(COLUMNS)
            for row in sorted(rows, key=lambda r: (
                    r.get("result") == "ok", -int(r.get("differs") or 0),
                    r["video"])):
                writer.writerow([row.get(key, "") for key in COLUMNS])
    except OSError as exc:
        logger.warning(t("log_cdg_done_failed"), overview.name, exc)
    words = sum(int(row.get("words") or 0) for row in rows)
    faults = sum(int(row.get("differs") or 0) for row in rows)
    return t("k5_report").format(
        videos=len(rows),
        ok=sum(1 for row in rows if row.get("result") == "ok"),
        no_lyrics=sum(1 for row in rows if row.get("result") == "no_lyrics"),
        differs=sum(1 for row in rows if row.get("result") == "differs"),
        per_thousand=f"{1000 * faults / words:.1f}" if words else "-",
        overview=overview)
