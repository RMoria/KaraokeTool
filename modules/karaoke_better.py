"""v1.0.292: a better karaoke version, when there is nothing else to do.

The owner, 16 December: "Roformer alleen gebruiken als er om wordt gevraagd
bij het maken van een project ... Nu voor het beluisteren van de mp3's
gewoon demucs gebruiken ... Wel meteen de karaoke-versie bewaren van mp3.
Als roformer een betere karaoke versie levert, dit opnemen als een 'er is
niets anders te doen' taak", and: "C.16 gaat voor, zolang er werk voorraad
is voor C.16".

* Which songs: the carnival songs C.19 heard sung (its timings), the ones
  in ``carnaval_read`` first.
* When: every few minutes the program looks (with C.16 on the processors,
  :func:`modules.llm_rounds.watch`); no round for everyone waits, a
  computer that can separate with Roformer has no lane at work, and it is
  not one C.16 on the processor wants while C.16 has open words - then it
  gets one song.
* What: the music without the voice made with Roformer's clean music
  (``separation.BLENDS["music_clean"]``, the way 1.5.14 found cleanest)
  and with Demucs (the version C.19 kept, or made anew); Whisper (small)
  listens to both: fewer words heard in the music is cleaner. The cleaner
  one is the song's karaoke version (``karaoke\\<name>.mp3`` beside it); a
  Demucs version it replaces goes to ``_to_delete``.
* No time limit (v1.0.293): a round stops only when its computer's
  processor did nothing for half an hour (:class:`Progress`).
* What was done: ``nakijken\\carnaval\\karaoke_better.json``.
"""
from __future__ import annotations

import json
import logging
import shutil
import threading
import time
from pathlib import Path

from .translations import t
from . import temp_tidy

logger = logging.getLogger(__name__)

CODE = "C.19K"
JOB_KIND = "karaoke_better"
#: A separation class: never an extra lane's.
JOB_CLASS = "sep:karaoke"
NEEDS = ("ffmpeg", "demucs", "roformer", "whisper")
STATE = "karaoke_better.json"
#: v1.0.293 (the owner, 16 December: no time limit for this task, but it
#: must be checked whether progress comes out of it): a round stops only
#: when its computer's processor stayed under :data:`BUSY_CPU` percent
#: for :data:`STILL_S` - Roformer on a processor works for hours.
BUSY_CPU = 10.0
STILL_S = 30 * 60.0
_BUSY: dict[str, threading.Thread] = {}


# ---------------------------------------------------------------------------
# On a helper
# ---------------------------------------------------------------------------

def words_heard(music: Path, work: Path) -> int:
    """How many words Whisper (small) hears in a piece of music."""
    from . import whisper
    from .config import WhisperSettings

    segments = whisper.transcribe(Path(music), WhisperSettings(
        model="small", language="nl"), Path(work))
    return sum(len(segment.words) for segment in segments)


def run_round(job: dict, queue, stop) -> dict:

    from . import ffmpeg, separation
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_kar_") as work:
        folder, work = Path(folder), Path(work)
        original = next(iter(sorted(folder.glob("original.*"))), None)
        if original is None:
            return {"failed": t("e9_no_original")}
        try:
            audio = ffmpeg.convert_to_wav(original, work / "original.wav")
            kept = folder / "demucs.mp3"
            if kept.is_file():
                demucs = kept
            else:
                demucs = Path(separation.separate_way(
                    audio, work / "demucs", separation.Way())["instrumental"])
            if stop is not None and stop():
                return {"cancelled": True}
            roformer = Path(separation.separate_way(
                audio, work / "roformer",
                separation.BLENDS["music_clean"])["instrumental"])
            if stop is not None and stop():
                return {"cancelled": True}
            counts = {"demucs": words_heard(demucs, work / "wd"),
                      "roformer": words_heard(roformer, work / "wr")}
            better = "roformer" if counts["roformer"] < counts["demucs"] \
                else "demucs"
            karaoke = ""
            if better == "roformer" or not kept.is_file():
                source = roformer if better == "roformer" else demucs
                ffmpeg.encode_mp3(source, queue.out_dir(job["id"]) /
                                  "karaoke.mp3", 44100, 2, bitrate=320000)
                karaoke = "karaoke.mp3"
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    return {"words": counts, "better": better, "karaoke": karaoke,
            "seconds": round(time.monotonic() - began, 1)}


# ---------------------------------------------------------------------------
# In the program
# ---------------------------------------------------------------------------

def _state_path(context) -> Path:
    return Path(context.paths.root) / "nakijken" / "carnaval" / STATE


def load_state(context) -> dict:
    try:
        found = json.loads(_state_path(context).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def save_state(context, state: dict) -> None:
    try:
        path = _state_path(context)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    except OSError:
        pass


def songs(context) -> list[Path]:
    """The carnival songs heard sung, those of ``carnaval_read`` first."""
    from . import carnaval_listen, carnaval_mp3
    from .library import READ_MP3

    media = carnaval_mp3.media_root(context)
    timing = Path(context.paths.root) / "nakijken" / "carnaval" / "timing"
    from . import heard_store

    stems = [path.stem for path in heard_store.paths(timing)
             if int((heard_store.read(path) or {}).get("heard") or 0) >=
             carnaval_listen.INSTRUMENTAL_WORDS]
    out = []
    for folder in (media / READ_MP3, media / carnaval_mp3.FOLDER):
        for stem in stems:
            for suffix in carnaval_mp3.SUFFIXES:
                path = folder / f"{stem}{suffix}"
                if path.is_file():
                    out.append(path)
                    break
    return out


def free_hosts(statuses: list[dict], c16_first: bool) -> list[str]:
    """Computers that can separate with Roformer and have no lane at work;
    with ``c16_first`` not those C.16 on the processor wants."""
    from . import llm_cpu, work_queue

    can, working, c16 = set(), set(), set()
    for status in statuses:
        host = work_queue.host_of(str(status.get("worker") or ""))
        said = [str(c) for c in status.get("can") or []]
        if "roformer" in said:
            can.add(host)
        if llm_cpu.CAN in said:
            c16.add(host)
        if status.get("state") == "working":
            working.add(host)
    return sorted(can - working - (c16 if c16_first else set()))


def song_folder(queue, song: Path) -> Path:
    from . import carnaval_listen, work_queue

    folder = queue.files / "karaoke_better" / work_queue.job_id(song.name)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("original" + song.suffix.lower())
    if not target.exists():
        shutil.copy2(song, target)
    kept = carnaval_listen.karaoke_place(song)
    if kept.is_file() and not (folder / "demucs.mp3").exists():
        shutil.copy2(kept, folder / "demucs.mp3")
    return folder


def keep(queue, job: dict, result: dict, song: Path) -> str:
    """The karaoke version a round brought, beside the song; a Demucs
    version it replaces to ``_to_delete``."""
    from . import carnaval_listen, library

    if not result.get("karaoke"):
        return ""
    made = queue.out_dir(job["id"]) / str(result["karaoke"])
    target = carnaval_listen.karaoke_place(song)
    try:
        if not made.is_file():
            return ""
        if target.exists():
            aside = library.aside_of(song.parent.parent) / \
                f"karaoke_{time.strftime('%Y%m%d')}"
            aside.mkdir(parents=True, exist_ok=True)
            shutil.move(str(target), str(aside / target.name))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(made), str(target))
        return str(target)
    except OSError as exc:
        logger.warning(t("log_karaoke_better_failed"), song.name, exc)
        return ""


class Progress:
    """Is the computer still working on its round? Its processor, as its
    lanes say it in their status, above :data:`BUSY_CPU` now and then."""

    def __init__(self, host: str, clock=time.monotonic) -> None:
        self.host = host
        self.clock = clock
        self.seen = clock()
        self.looked = 0.0

    def still(self, queue) -> bool:
        """True (stop the round) when nothing moved for :data:`STILL_S`."""
        from . import work_queue

        now = self.clock()
        if now - self.looked >= 60.0:
            self.looked = now
            try:
                statuses = queue.active_workers()
            except Exception:  # noqa: BLE001 - not known: still working
                statuses = None
            if statuses is None:
                self.seen = now
            else:
                for status in statuses:
                    load = status.get("load") or {}
                    if work_queue.host_of(str(status.get(
                            "worker") or "")).lower() == self.host.lower() \
                            and isinstance(load, dict) and \
                            float(load.get("cpu") or 0) >= BUSY_CPU:
                        self.seen = now
                        break
        if now - self.seen > STILL_S:
            logger.warning(t("log_karaoke_better_still"), self.host,
                           round(STILL_S / 60))
            return True
        return False


def feed(context) -> list[str]:
    """One song for every free computer that may take one now."""
    from . import (__version__, llm_cpu, test_hold, work_queue)

    config_dir = Path(context.paths.config_dir)
    if CODE in test_hold.held(config_dir) or work_queue.stopping_all():
        return []
    queue = work_queue.queue_for(context).ensure()
    others, _taken = llm_cpu.waiting_jobs(queue)
    if others:
        return []
    hosts = [host for host in free_hosts(
        queue.active_workers(), llm_cpu.words_left(config_dir))
        if not (host in _BUSY and _BUSY[host].is_alive())]
    if not hosts:
        return []
    state = load_state(context)
    todo = [song for song in songs(context)
            if song.name not in state and song.name not in _BUSY_SONGS]
    sent = []
    for host, song in zip(hosts, todo):
        version = work_queue.run_version(queue, CODE, __version__, False,
                                         kinds={JOB_KIND})
        place = song_folder(queue, song)
        job = {"id": work_queue.job_id(f"{CODE}|{version}|{song.name}"),
               "kind": JOB_KIND, "class": JOB_CLASS,
               "needs": list(NEEDS), "for": host,
               "label": f"{CODE} {song.stem}"[:60],
               "payload": {"name": song.name, "folder": Path("..").joinpath(
                   place.relative_to(queue.root.parent)).as_posix()}}

        def work(job=job, song=song, version=version, place=place) -> None:
            def on_answer(answer: dict) -> None:
                result = dict(answer.get("result") or {})
                done = load_state(context)
                done[song.name] = {
                    "at": time.strftime("%Y-%m-%d %H:%M"),
                    "words": result.get("words"),
                    "better": result.get("better"),
                    "failed": result.get("failed", ""),
                    "kept": keep(queue, answer["job"], result, song)}
                save_state(context, done)
                logger.info(t("log_karaoke_better_done"), song.name,
                            result.get("better") or result.get("failed"))

            watch = Progress(host)
            try:
                work_queue.run_jobs(
                    queue, [job], version, {JOB_KIND: run_round},
                    on_answer, lambda: watch.still(queue), test=CODE)
            except Exception:  # noqa: BLE001 - tried again later
                logger.debug(t("log_karaoke_better_failed"), song.name,
                             "", exc_info=True)
            finally:
                _BUSY_SONGS.discard(song.name)
                shutil.rmtree(place, ignore_errors=True)

        _BUSY_SONGS.add(song.name)
        thread = threading.Thread(target=work, daemon=True,
                                  name=f"karaoke-{host}")
        _BUSY[host] = thread
        thread.start()
        sent.append(host)
    if sent:
        logger.info(t("log_karaoke_better_sent"), ", ".join(sent))
    return sent


_BUSY_SONGS: set = set()
