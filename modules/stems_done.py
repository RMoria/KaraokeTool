"""M.19 (v1.0.321) - the stems of the songs at 100 % go.

The owner, 18 December: once an mp3 is at 100 % there must be the
original, the music without the voice and the timing of the lyrics; then
every FLAC of that song may go for good. On 24 December: yes, they can go
- where needed they are made again.

* Which: the songs of ``carnaval_read`` (C.19) with lyrics of which every
  word was heard by Whisper and by murmel, with the mp3, the karaoke
  version (``karaoke/<name>.mp3``) and the timing there and not empty.
* What goes: the separations kept of exactly that sound
  (:mod:`modules.result_store`, by the checksum of the sound, never by a
  name). Nothing else of the song is touched.
* Where: on the computer of the storage, on its own disk
  (:mod:`modules.storage_host`); when it does not take the task, the next
  day - never over the network.
"""
from __future__ import annotations

import json
import logging
import shutil
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.19"
STATE = "stems_done.json"
EVERY_S = 20 * 3600.0
#: Songs whose sound is made into a wav for its checksum, a run (the
#: storage's computer has more to do).
MOST_NEW = 300
#: Less than this is no song (bytes).
LEAST_SOUND = 200_000


def at_hundred(folder: Path, timing: Path) -> tuple[Path, str] | None:
    """``(mp3, checksum when it was kept)`` of a song with all it needs."""
    from . import carnaval_listen

    name = timing.name[:-len(".timing.json")]
    mp3 = Path(folder) / f"{name}.mp3"
    try:
        data = json.loads(timing.read_text(encoding="utf-8"))
        words = data.get("words") or []
        if not words or not data.get("lyrics") or data.get("lyrics_wrong") \
                or not all(word[2] and word[3] for word in words):
            return None
        for sound in (mp3, carnaval_listen.karaoke_place(mp3)):
            if sound.stat().st_size < LEAST_SOUND:
                return None
    except (OSError, ValueError, AttributeError, IndexError, TypeError):
        return None
    return mp3, str(data.get("audio_sum") or "")


def remove(store: Path, audio_sum: str, now: float | None = None
           ) -> tuple[int, int]:
    """``(separations, bytes)`` of this sound removed for good."""
    from . import result_store

    count = size = 0
    if len(audio_sum) != 40:
        return 0, 0
    now = time.time() if now is None else now
    home = Path(store) / result_store.SEPARATIONS / audio_sum[:16]
    try:
        folders = [path for path in home.iterdir() if path.is_dir()]
    except OSError:
        return 0, 0
    for folder in folders:
        try:
            meta = json.loads((folder / result_store.META).read_text(
                encoding="utf-8"))
            if (meta.get("recipe") or {}).get("audio") != audio_sum:
                continue
            newest = max(path.stat().st_mtime for path in folder.iterdir())
            if now - newest < result_store.KEEP_RECENT_S:
                continue
            # the list of what is there first: without it the store no
            # longer offers a half removed one
            held = result_store._size(folder)
            (folder / result_store.META).unlink()
            shutil.rmtree(folder)
        except (OSError, ValueError, AttributeError):
            continue
        count += 1
        size += held
    try:
        home.rmdir()                    # only when nothing is left in it
    except OSError:
        pass
    return count, size


def clear(songs: str, store: str, known: dict | None = None,
          most: int = MOST_NEW) -> dict:
    """On the storage's computer: ``{"songs", "removed", "bytes",
    "no_stems", "later", "sums"}``."""
    from . import ffmpeg, result_store, temp_tidy, test_board

    known = dict(known or {})
    out = {"songs": 0, "removed": 0, "bytes": 0, "no_stems": 0, "later": 0}
    folder = Path(songs)
    timings = sorted(folder.glob("*.timing.json"))
    made = 0
    with temp_tidy.work_dir("kt_m19_") as work:
        for number, timing in enumerate(timings):
            if number % 20 == 0:
                test_board.running(CODE, done=number, total=len(timings),
                                   phase=t("m19_phase"))
            found = at_hundred(folder, timing)
            if found is None:
                continue
            out["songs"] += 1
            mp3, audio_sum = found
            audio_sum = audio_sum or str(known.get(mp3.stem) or "")
            if not audio_sum:
                if made >= most:
                    out["later"] += 1
                    continue
                made += 1
                wav = Path(work) / "original.wav"
                try:
                    audio_sum = result_store.checksum(
                        ffmpeg.convert_to_wav(mp3, wav))
                    wav.unlink(missing_ok=True)
                except Exception:  # noqa: BLE001 - this song another day
                    out["later"] += 1
                    continue
            known[mp3.stem] = audio_sum
            count, size = remove(Path(store), audio_sum)
            out["removed"] += count
            out["bytes"] += size
            out["no_stems"] += not count
    test_board.done(CODE)
    return dict(out, sums=known)


def _state(config_dir: Path) -> dict:
    try:
        found = json.loads((Path(config_dir) / STATE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def run_once(context, now: float | None = None) -> dict | None:
    """Once a day, by the computer of the storage alone."""
    from . import carnaval_mp3, library, result_store, storage_host, \
        test_board

    now = time.time() if now is None else now
    config_dir = Path(context.paths.config_dir)
    state = _state(config_dir)
    store = result_store.root()
    if now - float(state.get("at") or 0) < EVERY_S or store is None:
        return None
    songs = carnaval_mp3.media_root(context) / library.READ_MP3
    try:
        got = storage_host.ask(
            context, "stems_done",
            {"songs": str(songs), "store": str(store),
             "known": state.get("sums") or {}}, lambda: False, CODE,
            keep_free=False)
    except Exception:  # noqa: BLE001 - another day
        logger.exception(t("log_m19_failed"))
        got = None
    finally:
        test_board.done(CODE)
    if isinstance(got, dict) and isinstance(got.get("result"), dict):
        got = got["result"]
    if not isinstance(got, dict) or "removed" not in got:
        return None
    try:
        (config_dir / STATE).write_text(json.dumps(
            {"at": now, "sums": got.get("sums") or {},
             "last": {key: got[key] for key in got if key != "sums"}},
            indent=1, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    logger.info(t("log_m19_done"), got["songs"], got["removed"],
                f"{got['bytes'] / 1e9:.1f}", got["no_stems"], got["later"])
    return got


def beside(context) -> threading.Thread:
    """Beside the program (the task may wait for hours)."""
    thread = threading.Thread(target=run_once, args=(context,),
                              daemon=True, name="stems_done")
    thread.start()
    return thread
