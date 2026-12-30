"""The helper: another computer that works for the program (v1.0.18).

Runs on a computer in the owner's network, from a copy of the program
that ``helper/install_helper.bat`` put in
``%LOCALAPPDATA%\\KaraokeToolHelper``. It takes jobs from the work queue
on the share (:mod:`modules.work_queue`), works on them and gives the
answers back; with nothing to do it waits until new work comes. Close
the window (or Ctrl+C) to stop: the job it was on goes back into the
queue.

v1.0.20: the helper keeps itself up to date. The installer carries a
version (``HELPER_VERSION`` in ``install_helper.bat``, the program's
version); after every job, and every minute while it waits, the helper
compares the one on the share with the one it was installed with. When
the share has a newer one it stops (exit code 3) and ``helper_start.bat``
runs the new installer, which starts the helper again when it is done.

A computer with a usable NVIDIA card works in two lanes at once: one on
the card and one on the processor - the owner's wish for his laptop with
an older card. A card that turns out unusable (too old for the PyTorch
that is installed, no driver) leaves the processor lane only, and says
why.

    python tools/helper.py --share \\\\10.0.0.18\\Tools\\KaraokeTool
    python tools/helper.py --share ... --lanes cpu    (processor only)
    python tools/helper.py --check                    (what would run)

Exit code 3: a newer version waits on the share - ``helper_start.bat``
then runs its installer.

v1.0.23: ``--window`` shows the helper in a small window of its own with
the program's icon instead of a console (:mod:`modules.helper_window`),
with "stop after the current round" and "stop now" (exit code 4: stopped
by the owner, the start file then ends quietly). A card with less than
6 GB of memory gets no lane of its own (B641) - ``lanes.txt`` in the
helper's folder says otherwise per computer (``cpu``, ``gpu,cpu``) - and
a computer with an NVIDIA card watched its heat (B642; taken out again in
v1.0.34 - the computer slows itself down).
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

#: The helper's own folder (%LOCALAPPDATA%\\KaraokeToolHelper): the program
#: copy is ``app`` inside it.
HOME = ROOT.parent
#: The installer on the share, relative to the KaraokeTool folder there.
INSTALLER = Path("helper") / "install_helper.bat"
#: v1.0.134: the installer of a helper on Linux (processor only, through
#: the web site; the owner asked for a simple one, 12 November).
LINUX_INSTALLER = Path("helper") / "install_helper.sh"
#: What the installer wrote down when it was done, next to ``app``.
INSTALLED_FILE = "installed_version.txt"
#: v1.0.23: the owner's choice of lanes for this computer, beside ``app``.
LANES_FILE = "lanes.txt"
#: v1.0.23: the window asks the lanes to finish their round and stop...
FINISH_FLAG = "stop_after_current.flag"
#: ...or to stop at once, the rounds going back into the queue.
STOP_FLAG = "stop_now.flag"
#: v1.0.147 (the owner: once a new version is seen no lane takes a round
#: until it is installed): set by the lane that saw it, gone at the start.
UPDATE_SEEN = "update_seen.flag"
#: v1.0.101: how long an extra lane waits between looks for work.
EXTRA_IDLE_S = 45.0
#: v1.0.102 (the owner: no python processes that do nothing): an extra
#: lane without work this long ends; the computer starts one again when
#: light rounds wait.
EXTRA_IDLE_EXIT_S = 300.0
#: Stopped by the owner from the window: the start file ends quietly.
OWNER_EXIT = 4
#: v1.0.63 (B798): a lane ended to go on the other way (the laptop's share
#: or the relay on the web site).
SWITCH_EXIT = 5
#: The helper's folder under its old name, up to v1.0.19 (OLD_HOME in the
#: installer): what is left of it goes.
OLD_HOME_NAME = "KaraokeToolHulp"
#: v1.0.24 (B655): the window asks the helper to take itself off this
#: computer, once the lanes have stopped.
REMOVE_FLAG = "remove.flag"


#: v1.0.24 (B646): the lane that takes one round at a time, on the card
#: when the round goes faster there, else on the processor - never both
#: at once (a small card that shares its cooler with the processor).
MIXED = "mixed"
#: How ``lanes.txt`` may call it.
MIXED_WORDS = ("mixed", "gpu-or-cpu", "gpu|cpu", "gpuorcpu", "gpu/cpu")


def choose_lanes(requested: str, gpu_ok: bool,
                 big_enough: bool = True) -> list[str]:
    """Which lanes to run. v1.0.66 (the owner): a working card ALWAYS
    gets the one mixed lane - a round goes on the card when it is faster
    there, otherwise on the processor - and never a card lane and a
    processor lane at the same time, whatever its size and also when
    "gpu,cpu" is asked for by name. No card: the processor. A lone "gpu"
    or "cpu" asked for by name stays that one lane. ``big_enough`` is
    kept for the callers; it no longer changes the answer."""
    del big_enough
    if requested == "auto":
        return [MIXED] if gpu_ok else ["cpu"]
    lanes = [lane.strip() for lane in requested.split(",") if lane.strip()]
    lanes = [MIXED if lane in MIXED_WORDS else lane for lane in lanes]
    lanes = [lane for lane in lanes if lane in ("gpu", "cpu", MIXED)]
    if not gpu_ok:
        lanes = ["cpu" if lane == MIXED else lane for lane in lanes
                 if lane != "gpu"]
    elif MIXED in lanes or ("gpu" in lanes and "cpu" in lanes):
        lanes = [MIXED]             # one round at a time, card or not
    unique = []
    for lane in lanes:
        if lane not in unique:
            unique.append(lane)
    return unique or ["cpu"]


#: v1.0.24 (B646): Whisper's compute type on a small card.
SMALL_CARD_COMPUTE = "int8_float16"
#: What a failure on the card says.
_CARD_TROUBLE = ("out of memory", "cuda", "cublas", "cudnn")


def card_round(job: dict) -> bool:
    """B646: does this round go faster on the card? (v1.0.216: also the
    text readers, where their onnxruntime is the card's -
    :func:`modules.work_queue.card_job`.)"""
    from modules import work_queue

    return work_queue.card_job(
        job, os.environ.get("KT_OCR_ON_CARD") == "1")


def _set_env(values: dict) -> None:
    for key, value in values.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def mixed_handlers(handlers: dict, card_env: dict, cpu_env: dict,
                   say=None) -> dict:
    """B646: every handler of the mixed lane runs its round on the card or
    on the processor, as :func:`card_round` says. A round the card cannot
    take (out of memory) runs once more on the processor at once, and
    rounds of that class go to the processor from then on."""
    failed: set[str] = set()

    def trouble(answer: dict) -> bool:
        text = str(answer.get("failed", "")).lower()
        return bool(text) and any(word in text for word in _CARD_TROUBLE)

    def wrap(handler):
        def run(job, queue, stop):
            on_card = card_round(job) and job.get("class") not in failed
            _set_env(card_env if on_card else cpu_env)
            if say is not None:
                # v1.0.34: the check of 1.5.18 runs its card tests itself.
                say("helper_tests_card" if job.get("own_heat") else
                    "helper_on_card" if on_card else "helper_on_processor",
                    {})
            answer = handler(job, queue, stop)
            if on_card and isinstance(answer, dict) and trouble(answer) \
                    and not stop():
                failed.add(str(job.get("class")))
                if say is not None:
                    say("helper_card_retry", {"problem": str(
                        answer.get("failed"))[:200]})
                _set_env(cpu_env)
                answer = handler(job, queue, stop)
            return answer
        return run

    if hasattr(handlers, "wrapped"):
        # v1.0.32: a helper's handlers are the code of the round itself.
        return handlers.wrapped(wrap)
    return {kind: wrap(handler) for kind, handler in handlers.items()}


def lanes_wanted(requested: str, home: Path | None = None) -> str:
    """``--lanes``, or when that is ``auto`` what ``lanes.txt`` says."""
    if requested != "auto":
        return requested
    try:
        raw = ((home or HOME) / LANES_FILE).read_bytes()
    except OSError:
        return "auto"
    # Notepad writes UTF-8 with a mark in front, PowerShell 5 UTF-16.
    for encoding in ("utf-16", "utf-8-sig") if raw[:2] in (
            b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except ValueError:
            continue
    else:
        return "auto"
    words = re.split(r"[\s,+;]+", text.strip().lower())
    return ",".join(word for word in words if word) or "auto"


def _flag(name: str, home: Path | None = None) -> Path:
    return (home or HOME) / name


def clear_flags(home: Path | None = None, keep_before: bool = False
                ) -> None:
    """A new start: what the window asked last time is done.

    v1.0.90 (the owner: the stop-before signal has to survive an update):
    ``keep_before`` - at a start, a "stop before" whose moment is still to
    come stays; only one whose moment passed goes."""
    from modules import stop_before

    names = [FINISH_FLAG, STOP_FLAG]
    moment = stop_before.read(home or HOME)
    if not keep_before or moment is None or moment <= time.time():
        names.append(stop_before.FLAG)
    for name in names:
        try:
            _flag(name, home).unlink()
        except OSError:
            pass


def set_flag(name: str, on: bool = True, home: Path | None = None) -> None:
    try:
        if on:
            _flag(name, home).write_text("1", encoding="utf-8")
        else:
            _flag(name, home).unlink()
    except OSError:
        pass


def probe() -> dict:
    """What this computer can do on its card, in a process of its own so
    the helper itself holds nothing on the card (see :mod:`modules.cuda`)."""
    from modules import cuda

    found = cuda.probe(whisper_too=True)
    found["gpu_ok"] = bool(found.get("torch"))
    return found


def _probe_elsewhere() -> dict:
    import json

    try:
        from modules import proc

        # v1.0.28 (B658): hidden, like every task of a helper.
        done = proc.run([proc.hidden_console_python(),
                         str(Path(__file__).resolve()), "--probe"],
                        timeout=900, check=False)
        line = [row for row in done.stdout.splitlines()
                if row.startswith("{")][-1]
        return json.loads(line)
    except Exception as exc:  # noqa: BLE001 - then the processor only
        return {"gpu_ok": False, "card": f"{type(exc).__name__}: {exc}"[:200],
                "device": "cpu", "compute": "int8"}


def _script_phase(fresh_s: float = 600.0) -> str:
    """What the script running here last said it does (v1.0.249)."""
    import json

    from modules import helper_script

    try:
        found = json.loads((HOME / helper_script.PHASE_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(found, dict) or \
            time.time() - float(found.get("at") or 0) > fresh_s:
        return ""
    return str(found.get("text") or "")[:80]


def _say(lane: str):
    import logging

    from modules.translations import t

    log = logging.getLogger("helper")

    def say(key: str, values: dict) -> None:
        import time as _time

        text = t(key).format(**values)
        # v1.0.317 (the owner, 24 December: the time of every message in
        # the window)
        print(f"{_time.strftime('%H:%M:%S')} [{lane}] " + text, flush=True)
        # v1.0.21: what the window shows is in the log too, and so on the
        # share (see mirror_logs). DEBUG: the file takes it, the window
        # (which shows INFO) has it already.
        log.debug("[%s] %s", lane, text)

    return say


# -- the logs, also on the laptop ------------------------------------------------

#: How long the logs are kept, here and on the share (the owner's choice).
KEEP_LOG_DAYS = 30
#: How often a running helper puts its logs on the share.
MIRROR_EVERY_S = 300.0


def central_logs(share: str) -> Path:
    """Where this helper's logs go on the laptop (v1.0.21): the program's
    own log folder, one subfolder per computer."""
    from modules import work_queue

    # v1.0.22: the name the helper list shows (the host name), which the
    # batch files use too (``hostname``). %COMPUTERNAME% can be another
    # name altogether: BarWin10's logs landed in LAPTOP-1VM4EIM2, which
    # reads like the laptop's.
    return Path(share) / "logs" / "helpers" / work_queue.host_name()


def mirror_logs(local: Path, central: Path,
                keep_days: float = KEEP_LOG_DAYS,
                now: float | None = None) -> int:
    """Put the local logs on the share: every file that is new or has
    changed, the ones from before the move to the share too. Logs older
    than ``keep_days`` go, here and there - there only in this helper's
    own folder. The share may be away: then nothing happens, and the
    next time catches up. Returns how many files were copied."""
    import shutil

    now = time.time() if now is None else now
    limit = now - keep_days * 86400.0
    copied = 0
    try:
        files = [path for path in local.rglob("*") if path.is_file()]
    except OSError:
        return 0
    for path in files:
        try:
            if path.stat().st_mtime < limit:
                path.unlink()
                continue
            target = central / path.relative_to(local)
            there = target.stat() if target.exists() else None
            here = path.stat()
            if there is None or there.st_size != here.st_size or \
                    there.st_mtime < here.st_mtime:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
                copied += 1
        except OSError:
            continue
    try:
        for path in [item for item in central.rglob("*") if item.is_file()]:
            if path.stat().st_mtime < limit:
                path.unlink()
    except OSError:
        pass
    return copied


#: v1.0.286 (the owner, 15 December: the helpers' logs once a day, to
#: look into what went wrong): a
#: helper through the web site sends its logs at every start (so after
#: every update, with the installation's log) and then once a day; one
#: of the share puts them there every :data:`MIRROR_EVERY_S`
SEND_LOGS_EVERY_S = 86400.0
_sending_logs: list = []


def _keep_sending_logs(relay, client, wait=None) -> None:
    import threading

    if _sending_logs:
        return
    _sending_logs.append(True)
    from modules import work_queue

    pause = wait or threading.Event().wait

    def loop() -> None:
        while True:
            pause(SEND_LOGS_EVERY_S)
            try:
                relay.upload_logs(client, HOME / "logs",
                                  work_queue.host_name(), days=1.5)
            except Exception:  # noqa: BLE001 - tried again tomorrow
                pass

    threading.Thread(target=loop, daemon=True, name="send_logs").start()


def _keep_mirroring(share: str, stop) -> None:
    """While the helper runs: its logs to the share now and then."""
    import threading

    def loop() -> None:
        while not stop.wait(MIRROR_EVERY_S):
            mirror_logs(HOME / "logs", central_logs(share))

    threading.Thread(target=loop, daemon=True).start()


#: v1.0.31: files in the helper's folder that keep a heavy part off this
#: computer, for a computer with little disk space left. The installation
#: leaves the part out (and takes it away when it is there).
from modules import helper_options  # noqa: E402

NO_ROFORMER = helper_options.MARKERS["roformer"]
NO_OCR = helper_options.MARKERS["ocr"]


def capabilities(say, problems: dict | None = None) -> set[str]:
    """What this computer can do, tried once at the start of a lane: a
    helper only takes rounds it can do (the ``needs`` of a job), so a
    missing Roformer environment leaves those rounds to another computer
    instead of failing them all in a minute.

    v1.0.33: ``problems`` gets, per part that is there but does not work
    (``main``, ``demucs``, ``roformer``, ``ocr``), why - for
    :func:`settle_health`. The program's environment and the text reader
    are really tried now, not only looked for."""
    from modules import ffmpeg, helper_health, separation

    problems = {} if problems is None else problems

    if not ffmpeg.is_available():
        say("helper_no_ffmpeg", {})
        return set()
    have = {"ffmpeg", "whisper"}
    trouble = helper_health.probe_main()
    if trouble is not None:
        problems["main"] = trouble
        say("helper_part_broken", {"part": helper_health.part_name("main"),
                                   "problem": trouble})
    if separation.is_available() and not helper_health.is_off(HOME,
                                                              "demucs"):
        # v1.0.23 (B649): Demucs only when PyTorch really loads here.
        problem = separation.torch_problem()
        if problem is None:
            have.add("demucs")
            # v1.0.23 (B652): the forced aligner, on the same PyTorch.
            from modules import word_alignment

            if word_alignment.is_available():
                # v1.0.344 (28 December: 164 rounds came back without
                # what WhisperX lays - it was there, but did not load):
                # really tried
                trouble = helper_health.probe_aligner()
                if trouble is None:
                    have.add("whisperx")
                else:
                    say("helper_part_broken", {
                        "part": "WhisperX", "problem": trouble})
        else:
            problems["demucs"] = problem
            say("helper_no_torch", {"problem": problem})
    if (HOME / NO_ROFORMER).exists():
        # v1.0.31: the owner keeps Roformer off this computer (disk space)
        say("helper_roformer_off", {"file": NO_ROFORMER})
    elif separation.roformer_python() is not None:
        problem = separation.roformer_selftest()
        if problem is None:
            have.add("roformer")
        else:
            problems["roformer"] = problem
            say("helper_no_roformer", {"problem": problem})
    if (HOME / NO_OCR).exists():
        say("helper_ocr_off", {"file": NO_OCR})
    else:
        from modules import video_lyrics

        if video_lyrics.ocr_available():
            # v1.0.33: the package being there is not enough (BarWin10 had
            # it and failed every video round in a second).
            trouble = helper_health.probe_ocr()
            if trouble is None:
                have.add("ocr")
                # v1.0.45: the newest text reader beside it, for E.3
                if video_lyrics.newest_ocr_available():
                    have.add("ocr3")
                # v1.0.149: PARSeq beside them, for E.13
                from modules import ocr_together

                if ocr_together.has_parseq():
                    have.add("parseq")
            else:
                problems["ocr"] = trouble
                say("helper_part_broken", {
                    "part": helper_health.part_name("ocr"),
                    "problem": trouble})
    # v1.0.253 (the owner: the language model on every computer with a
    # card that can carry it, not only on Pav): ``llm`` and the card's
    # memory, so the program gives the task to the biggest card
    from modules import cuda

    gb = cuda.card_memory_gb() or cuda._driver_memory_gb()
    if gb and gb >= LLM_LEAST_GB and os.name == "nt":
        have.update({"llm", f"vram{int(round(gb))}"})
    elif os.name == "nt":
        # v1.0.268 (the owner, 11 December: the model on the processor of
        # a computer with 10 GB or more without a card for it - in batches
        # of about an hour, when there is nothing else to do)
        from modules import proc as _proc

        ram = _proc.total_ram_gb() or 0.0
        if ram >= LLM_CPU_LEAST_GB:
            have.add("llm_cpu")
    # v1.0.280: murmel where it ran before (its model needs access)
    try:
        from modules import murmel_trial

        if murmel_trial.has_access():
            have.add("murmel")
    except Exception:  # noqa: BLE001 - without murmel
        pass
    say("helper_can", {"ways": ", ".join(sorted(
        have - {"ffmpeg", "whisper", "whisperx"})) or "-"})
    if "whisperx" in have:
        say("helper_can_align", {})
    return have


# -- a quiet window (v1.0.23, B648) --------------------------------------------

#: Loggers whose everyday lines (every request to Hugging Face) are for
#: the log file, not for the window.
CHATTY_LOGGERS = ("httpx", "httpcore", "urllib3", "huggingface_hub",
                  "filelock")


def quiet_downloads(env: dict | None = None) -> dict:
    """Hugging Face without its warning about symbolic links (Windows
    without developer mode cannot make them; the cache works all the
    same) and without progress bars, which come through the window's
    pipe as one endless line. Set before anything imports it."""
    env = os.environ if env is None else env
    env.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    env.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    return env


class _NotChatty:
    """A filter for the console handler: the chatty loggers only from a
    warning up. The log file keeps everything."""

    def filter(self, record) -> bool:
        import logging

        name = record.name.split(".")[0]
        return name not in CHATTY_LOGGERS or record.levelno >= logging.WARNING


def tidy_temp() -> None:
    """v1.0.304: old work folders of rounds in %TEMP% cleared, in the
    background (:mod:`modules.temp_tidy`). v1.0.312: and on the computer
    of the storage the daily backup kept (:mod:`modules.storage_disk`)."""
    from modules import storage_disk, temp_tidy

    temp_tidy.in_background()
    storage_disk.keep_backup(_tell)


def quiet_window() -> None:
    import logging

    for handler in logging.getLogger().handlers:
        if not isinstance(handler, logging.FileHandler):
            handler.addFilter(_NotChatty())


def prefetch_whisper(model: str | None = None, download=None,
                     cached=None) -> int:
    """At the installation: fetch the Whisper model the helper's rounds
    use, so that its first round does not spend a quarter of an hour on
    three gigabytes (EDE-JS6X0J4 did). A model already there is not
    fetched again. Returns 0, or 1 when the download failed (the helper
    then fetches it at its first round, as before)."""
    from modules import whisper
    from modules.config import WhisperSettings
    from modules.translations import t

    settings = WhisperSettings() if model is None else \
        WhisperSettings(model=model)
    cached = whisper.model_cached if cached is None else cached
    if cached(settings):
        print(t("helper_whisper_cached").format(model=settings.model),
              flush=True)
        return 0
    print(t("helper_whisper_fetch").format(model=settings.model), flush=True)
    try:
        if download is None:
            from faster_whisper import download_model as download
        download(settings.model)
    except Exception as exc:  # noqa: BLE001 - the first round fetches it
        from modules import separation

        print(t("helper_whisper_fetch_failed").format(
            model=settings.model,
            problem=separation.last_line(f"{type(exc).__name__}: {exc}")),
            flush=True)
        return 1
    print(t("helper_whisper_fetched").format(model=settings.model),
          flush=True)
    return 0


#: The languages whose aligner model the installer fetches (B652): the
#: owner's songs are Dutch, a few English.
ALIGN_LANGUAGES = ("nl", "en")


def prefetch_aligners(languages=ALIGN_LANGUAGES, load=None) -> int:
    """At the installation: the forced aligner's models (WhisperX, one
    wav2vec2 model per language) - the rounds of 1.5.15 and 1.5.20 need
    them. Without WhisperX nothing happens. Returns 0, or 1 when one could
    not be fetched (a round fetches it then)."""
    from modules import separation, word_alignment
    from modules.translations import t

    if load is None:
        if not word_alignment.is_available():
            return 0

        def load(language):
            import whisperx  # type: ignore

            whisperx.load_align_model(language_code=language, device="cpu")
    failed = 0
    for language in languages:
        print(t("helper_aligner_fetch").format(language=language),
              flush=True)
        try:
            load(language)
        except Exception as exc:  # noqa: BLE001 - a round fetches it
            failed = 1
            print(t("helper_aligner_fetch_failed").format(
                language=language,
                problem=separation.last_line(f"{type(exc).__name__}: {exc}")),
                flush=True)
    return failed


def _on_close(stop, queue) -> None:
    """Closing the window or Ctrl+C: put the job back, stop what runs
    under this lane, and let the lane end. Windows gives a closing
    console a few seconds, enough for this."""
    if os.name != "nt":
        return
    import ctypes
    from modules import proc

    def handler(event):
        stop.asked = True
        if stop.current is not None:
            queue.release(stop.current)
            stop.current = None
        proc.terminate_all()
        return event in (0, 1)          # Ctrl+C/Break: we end ourselves

    routine = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)(handler)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(routine, True)
    _on_close.keep = routine            # keep it alive


#: v1.0.28 (B659): the language the helper last followed, for the window
#: that opens before the laptop is found.
LANGUAGE_FILE = "language.txt"


def follow_language(queue_dir: Path | None = None,
                    home: Path | None = None) -> str:
    """v1.0.28 (B659): speak the program's language - what the program
    wrote into the queue (``laptop.json``), otherwise what was followed
    last time; Dutch when nothing says. Returns the code."""
    import json

    from modules import translations

    home = home or HOME
    code = None
    if queue_dir is not None:
        try:
            where = json.loads((Path(queue_dir) / "laptop.json").read_text(
                encoding="utf-8"))
            code = where.get("language") if isinstance(where, dict) else None
        except (OSError, ValueError):
            code = None
    remembered = home / LANGUAGE_FILE
    if code:
        try:
            remembered.write_text(str(code), encoding="utf-8")
        except OSError:
            pass
    else:
        try:
            code = remembered.read_text(encoding="utf-8").strip() or None
        except OSError:
            code = None
    translations.set_language(code or "nl")
    return translations.current_language()


def settle_health(problems: dict, have: set, say, share: str = "",
                  home: Path | None = None) -> tuple[set, str | None]:
    """v1.0.33: what a lane does about the parts that do not work: the
    first time a repair (the installer builds the environment again), the
    next time an optional part goes off and the helper goes on, or - the
    program's environment - the helper stops taking rounds. Returns what
    the lane can do and ``"repair"``, ``"broken"`` or ``None``."""
    from modules import helper_health, work_queue

    home = home or HOME
    version = installed_version(home)
    host = work_queue.host_name()
    have = set(have)
    action = None
    for part in ("main", "demucs", "roformer", "ocr"):
        problem = problems.get(part)
        if problem is None:
            continue
        name = helper_health.part_name(part)
        decision = helper_health.decide(home, part, problem, version,
                                        at_start=True)
        if decision == "repair":
            say("helper_repair", {"part": name, "problem": problem})
            helper_health.notify(share, host, _text_of(
                "helper_repair", part=name, problem=problem))
            action = action or "repair"
        elif decision == "off":
            have -= {"demucs", "whisperx"} if part == "demucs" else {part}
            say("helper_part_off_auto", {"part": name, "problem": problem})
            helper_health.notify(share, host, _text_of(
                "helper_part_off_auto", part=name, problem=problem))
        else:
            say("helper_broken", {"part": name, "problem": problem})
            helper_health.notify(share, host, _text_of(
                "helper_broken", part=name, problem=problem))
            action = "broken"
    if action == "broken":
        return have, "broken"
    return have, action


def _text_of(key: str, **values) -> str:
    from modules.translations import t

    return t(key).format(**values)


def guard_rounds(handlers, say, share: str = "", home: Path | None = None):
    """v1.0.33: a round that fails on the environment is no result: it
    goes back into the queue for another computer (not counted as a try),
    and this helper repairs itself - or, when that happened before, takes
    no new rounds."""
    from modules import helper_health, work_queue

    home = home or HOME

    def wrap(handler):
        def run(job, queue, stop):
            answer = handler(job, queue, stop)
            fault = helper_health.fault_of(answer, job)
            if fault is None:
                return answer
            part, problem = fault
            name = helper_health.part_name(part)
            decision = helper_health.decide(home, part, problem,
                                            installed_version(home))
            key = "helper_repair" if decision == "repair" else \
                "helper_broken"
            say(key, {"part": name, "problem": problem})
            helper_health.notify(share, work_queue.host_name(), _text_of(
                key, part=name, problem=problem))
            return {"release": True, "env_fault": part, "failed": problem}
        return run

    if hasattr(handlers, "wrapped"):
        return handlers.wrapped(wrap)
    return {kind: wrap(handler) for kind, handler in handlers.items()}


def _relay():
    """The part that carries the queue over the internet, or
    ``None`` (v1.0.63, B798)."""
    try:
        from modules import plugins

        return plugins.registry().relay
    except Exception:  # noqa: BLE001 - without it, as before
        return None


#: v1.0.156: a lane through the web site goes back to the share only when
#: the share answered this long on end.
SWITCH_BACK_S = 900.0


def _switch_watch(share: str, relay_mode: bool, always: bool, say=None):
    """B798: ``check()`` that says when this lane should end after its
    round to go on the other way: on the share, when the share has been
    gone :data:`parts.relay.SWITCH_S` and a relay is set; through the
    relay, when the share answers again (not for a helper installed from
    the web site)."""
    relay = _relay()
    config = relay.helper_config(HOME) if relay is not None else None
    state = {"gone": None, "back": None, "said": False, "last": 0.0,
             "changed": False}
    begun_with = (share or _stored_share()).strip().lower()

    def check() -> bool:
        # v1.0.96: the owner changed the main program's address in the
        # window (EDE had its own local path there): the lane ends after
        # its round - at once when it is waiting - and the start takes the
        # new address, instead of going on with the old one until a restart
        stored = _stored_share().strip()
        if stored and stored.lower() != begun_with:
            if not state["changed"] and say is not None:
                say("helper_share_changed", {"share": stored})
            state["changed"] = True
            return True
        # v1.0.95: also a helper installed from the web site goes over to
        # the laptop when it can reach it (after its round)
        if config is None:
            return False
        now = time.monotonic()
        if now - state["last"] < 30.0:
            return state["said"]
        state["last"] = now
        # v1.0.174 (the owner: local first whenever both are there):
        # every place the laptop is known by, not only the stored one
        places = candidates(share or _stored_share(), _known())[:6]
        if not places:
            return False
        # v1.0.96 (the owner: when there is no good connection, check the
        # main program's place AND the web site): a share only counts when
        # the work is there - after every round and every 30 s while
        # waiting the place is looked at first; a lane on a share where
        # nothing happens goes to the web site after SWITCH_S (5 minutes)
        there = any(_reachable(place, 8.0) and _live(place)
                    for place in places)
        if relay_mode:
            # v1.0.156 (BarWin10 went to and fro between the laptop and
            # the web site five times a night, idle in between - the
            # laptop's share on wifi answers late now and then): back to
            # the share only when it answered for SWITCH_BACK_S on end
            if not there:
                state["back"] = None
                state["said"] = False
                return False
            state["back"] = state["back"] or now
            state["said"] = now - state["back"] >= SWITCH_BACK_S
            return state["said"]
        if there:
            state["gone"] = None
            return False
        state["gone"] = state["gone"] or now
        state["said"] = now - state["gone"] >= relay.SWITCH_S
        return state["said"]

    check.changed = lambda: state["changed"]
    return check


def run_lane(queue_dir: Path, lane: str, share: str = "",
             relay: bool = False) -> int:
    """One lane: a worker loop until stopped. Returns the exit code.
    v1.0.63 (B798): ``relay`` - through the relay on the web site."""
    from modules import __version__, cuda, extra_lanes, logger, proc, run_code
    from modules import work_queue

    home = ROOT.parent
    quiet_downloads()
    follow_language(queue_dir)
    logger.setup_logging(home / "logs" / f"helper_{lane}")
    quiet_window()
    # v1.0.173 (the owner: the software of the helpers up to date, the
    # versions in the log); v1.0.311: yt-dlp at every start
    from modules import tool_updates

    # v1.0.209 (the owner, 3 December: a new lane needs no check of the
    # versions): only the first lane of the computer looks; an extra lane
    # starts at once
    if not extra_lanes.is_extra(lane):
        try:
            tool_updates.log_versions(home)
        except Exception:  # noqa: BLE001 - a look, never the helper
            pass
    os.environ["KT_WHISPER_LANES"] = "1"
    os.environ["KT_LANE"] = lane
    work_queue.FROM_LINE["on"] = True
    # v1.0.224: where this helper's own key and share are (the task that
    # gives it the login of the shares, modules.storage_login.set_login)
    os.environ["KT_HELPER_HOME"] = str(ROOT.parent)
    if not extra_lanes.is_extra(lane):
        try:
            from modules import secret_box

            secret_box.one_key_place(ROOT.parent)
        except Exception:  # noqa: BLE001 - tidying, never the helper
            pass
    card_env = cpu_env = None
    if lane == MIXED:
        cuda.add_cuda_libraries()
        # v1.0.216: the lane of the card takes the rounds for the card
        # first, and reads text there when the readers can
        os.environ["KT_CARD_LANE"] = "1"
        if work_queue.ocr_on_card():
            os.environ["KT_OCR_ON_CARD"] = "1"
        card_env = {"CUDA_VISIBLE_DEVICES": None, "KT_FREE_CARD": "1",
                    "KT_OCR_CARD": "1",
                    "KT_WHISPER_DEVICE": os.environ.get("KT_WHISPER_DEVICE",
                                                        "cuda"),
                    "KT_WHISPER_COMPUTE": os.environ.get(
                        "KT_WHISPER_COMPUTE", SMALL_CARD_COMPUTE)}
        cpu_env = {"CUDA_VISIBLE_DEVICES": "-1", "KT_FREE_CARD": None,
                   "KT_OCR_CARD": None,
                   "KT_WHISPER_DEVICE": "cpu", "KT_WHISPER_COMPUTE": "int8"}
        _set_env(cpu_env)
        device = "gpu-or-cpu"
    elif lane == "gpu":
        os.environ.setdefault("KT_WHISPER_DEVICE", "cuda")
        os.environ.setdefault("KT_WHISPER_COMPUTE", "float16")
        os.environ["KT_FREE_CARD"] = "1"
        os.environ["KT_CARD_LANE"] = "1"
        if work_queue.ocr_on_card():
            os.environ["KT_OCR_ON_CARD"] = "1"
            os.environ["KT_OCR_CARD"] = "1"
        cuda.add_cuda_libraries()
        device = "gpu" if os.environ["KT_WHISPER_DEVICE"] == "cuda" \
            else "gpu+cpu-whisper"
    else:
        os.environ["KT_WHISPER_DEVICE"] = "cpu"
        os.environ["KT_WHISPER_COMPUTE"] = "int8"
        device = "cpu"
    relay_part = _relay() if relay else None
    relay_config = relay_part.helper_config(HOME) \
        if relay_part is not None else None
    always = bool((relay_config or {}).get("always"))
    from modules import result_store

    if relay_config is not None:
        client = relay_part.Client(relay_config["url"], relay_config["key"])
        queue = relay_part.RelayQueue(queue_dir, client)
        # v1.0.66: the store at home through the web site - fetched
        # into a copy here, and what is made here goes there too (the
        # owner: a slow line is for retries, not a reason to compute
        # what is already there)
        result_store.configure(home / "relay" / "store",
                               pending=home / "relay"
                               / result_store.PENDING)
        import json

        os.environ[result_store.REMOTE_ENV] = json.dumps(
            {"url": relay_config["url"], "key": relay_config["key"]})
    else:
        queue = work_queue.Queue(queue_dir)
        # v1.0.35: the store of separations and transcriptions on the
        # laptop.
        result_store.configure(result_store.location(
            work_queue.data_root(queue)),
            pending=queue.root / result_store.PENDING)
    worker = f"{work_queue.host_name()}-{lane}"
    say = _say(lane)
    # v1.0.221 (the owner: the helper has a version of its own)
    say("helper_started", {"worker": worker, "queue": queue_dir,
                         "version": _helper_version()})
    # v1.0.60 (B792): a helper that cannot reach the store says so (and
    # its status tells the program, which names it in its log)
    if result_store.root() is not None and not result_store.reachable():
        say("helper_store_away", {"worker": worker,
                                  "where": str(result_store.root())})
    from modules import helper_health

    if helper_health.is_broken(home):
        say("helper_still_broken", {})
        return 0
    # v1.0.98: how hard this computer works, measured (the owner)
    try:
        from modules import extra_lanes, load_watch

        # v1.0.100 (the owner): the load is the computer's, not a lane's -
        # an extra lane does not measure it again
        if not extra_lanes.is_extra(lane):
            load_watch.start(f"{worker}", home / "logs" / f"helper_{lane}")
    except Exception:  # noqa: BLE001 - a measure, never a stop
        pass
    problems: dict = {}
    have = capabilities(say, problems)
    have, action = settle_health(problems, have, say, share, home)
    if action == "repair":
        # The installer builds the environment again: the start sees the
        # repair as an update waiting.
        return work_queue.UPDATE_EXIT
    if action == "broken":
        return 0
    # v1.0.59 (B781): enough memory for a whole song round
    if have:
        # v1.0.60 (B789): every memory size it has
        have |= proc.ram_capabilities()
    from modules import extra_lanes

    if (lane in ("cpu", MIXED) or extra_lanes.is_extra(lane)) and have:
        # v1.0.21: rounds for the processor alone (a render) go here, not
        # to the card lane beside it. v1.0.24: the mixed lane takes them
        # too, with the card hidden.
        have.add("processor")
    stop = work_queue.Stop()
    _on_close(stop, queue)
    _watch_stop_flag(stop, queue)
    _follow_owner(queue, home, say)          # v1.0.67
    # v1.0.34: no temperature rules at all (v1.0.24 already left them off
    # the mixed lane): the computer slows itself down - the owner's
    # choice; Pav runs close to 100 °C as a matter of course.
    # v1.0.32: the helper knows no kind of round itself: every round is
    # done with the code that came with it (modules.run_code), so the
    # code of a test is not in the helper and the helper can be updated
    # while a test goes on.
    handlers = run_code.SnapshotKinds(queue_dir, home / "code", ROOT)
    try:
        tidied = run_code.tidy_local(queue_dir, home / "code")
        if tidied:
            say("helper_code_tidied", {"count": len(tidied)})
    except OSError:
        pass
    if lane == MIXED:
        handlers = mixed_handlers(handlers, card_env, cpu_env, say)
    handlers = guard_rounds(handlers, say, share, home)
    switch = _switch_watch(share, relay_config is not None, always, say)
    switched = [False]
    # v1.0.65 (B799): done before the owner's moment
    from modules import stop_before

    late = {"said": False, "refused": False}
    accept_have = work_queue.accept_for(have, handlers)

    light = extra_lanes.light_from_logs(home / "logs") \
        if extra_lanes.is_extra(lane) else None

    def accept(job: dict) -> bool:
        if not accept_have(job):
            return False
        # v1.0.99: an extra lane takes light rounds only - v1.0.207 (the
        # owner, 3 December: a task for this computer at once, by the
        # first lane that is free): and a round meant for this computer
        # v1.0.353: nor does it matter for a round that waits for the lyrics
        # sites (one a location: the queue sees to that)
        if light is not None and work_queue.job_class(job) not in \
                light | extra_lanes.ONE_AT_A_TIME \
                and not work_queue.meant_for(job, worker):
            return False
        moment = stop_before.read(home)
        if moment is None:
            return True
        try:
            expected = work_queue.estimate(queue.read_speeds(), worker,
                                           work_queue.job_class(job))
        except Exception:  # noqa: BLE001 - unknown: counted as long
            expected = None
        if stop_before.fits(moment, expected):
            return True
        late["refused"] = True
        return False

    def due() -> bool:
        moment = stop_before.read(home)
        if moment is None:
            return False
        if time.time() >= moment or late["refused"]:
            if not late["said"]:
                late["said"] = True
                say("helper_stop_before_done",
                    {"at": stop_before.label(moment)})
            return True
        return False

    def watch_moment() -> None:
        # a round still running at the moment itself: stopped
        while not stop():
            moment = stop_before.read(home)
            if moment is not None and time.time() >= moment:
                say("helper_stop_before_now", {"at": stop_before.label(moment)})
                stop.asked = True
                proc.terminate_all()
                return
            time.sleep(10.0)

    import threading as _threading

    _threading.Thread(target=watch_moment, daemon=True).start()

    def finish_check() -> bool:
        if _flag(FINISH_FLAG).exists() or helper_health.is_broken(home):
            return True
        if light is not None and _flag(extra_lanes.STOP_FLAG.format(
                lane=lane)).exists():
            return True
        if due():
            return True
        if switch():
            if not switched[0] and relay_config is not None and \
                    not switch.changed():
                say("relay_helper_back", {})
            switched[0] = True
            return True
        # v1.0.64: the web site gone this long: the start tries again
        if relay_config is not None and \
                queue.down_for() >= relay_part.RETRY_WAIT_S:
            switched[0] = True
            return True
        return False

    update_check = (lambda: update_waiting(share)) if share else None

    if relay_config is not None:
        # B798: a helper of the web site updates from there; one of the
        # share waits for the share for that
        # v1.0.159: against the helper version the site offers
        # v1.0.174: also one of the share that went over to the web site
        update_check = lambda: bool(relay_part.newer_offered(  # noqa: E731
            queue.client, _helper_version()))
    # v1.0.332: only rounds there is memory for now
    queue.look_at_room()
    try:
        outcome = work_queue.work(
            queue, worker, device, __version__, handlers, stop, say,
            accept=accept,
            on_lost=proc.terminate_all, can=sorted(have),
            update_check=update_check,
            coming_check=(lambda: update_coming(share))
            if share and relay_config is None else None,
            finish_check=finish_check,
            # v1.0.28 (B665): answers the share could not take wait here.
            parked=home / "parked" / lane,
            # v1.0.147: another lane saw a new version
            hold_check=lambda: _flag(UPDATE_SEEN, home).exists(),
            # v1.0.101 (the laptop of the program too busy on the network):
            # an extra lane looks for work less often
            **({"idle_s": EXTRA_IDLE_S, "idle_exit_s": EXTRA_IDLE_EXIT_S}
               if extra_lanes.is_extra(lane) else {}))
    except KeyboardInterrupt:
        stop.asked = True
        proc.terminate_all()
        say("helper_stopped", {})
        return 0
    if stop():
        say("helper_stopped", {})
    if helper_health.is_broken(home):
        say("helper_still_broken", {})
        return 0
    if outcome == "update" or helper_health.repair_waiting(home):
        try:            # v1.0.147: the other lanes take nothing more
            _flag(UPDATE_SEEN, home).write_text("1", encoding="utf-8")
        except OSError:
            pass
        return work_queue.UPDATE_EXIT
    if switched[0] and not _flag(FINISH_FLAG).exists():
        return SWITCH_EXIT
    return 0


def _watch_stop_flag(stop, queue) -> None:
    """"Stop now" from the window: the round goes back into the queue,
    what runs under this lane is stopped, and the lane ends."""
    import threading

    from modules import proc

    def look() -> None:
        while not stop():
            if _flag(STOP_FLAG).exists():
                # The worker loop puts the round back itself once its
                # heartbeat has stopped - doing it here too could put
                # back a claim that is another worker's by then.
                stop.asked = True
                proc.terminate_all()
                return
            time.sleep(2.0)

    threading.Thread(target=look, daemon=True).start()


def apply_command(command: dict | None, home: Path, applied: dict,
                  say=lambda key, values: None) -> None:
    """v1.0.67: the owner's command for every helper (the program's
    buttons "program + helpers") turned into what this helper's own window
    would set: "stop now", "stop after the current round", "stop
    before"; a command taken back takes back what it set here.
    ``applied``: what was set and from which command (``at``)."""
    from modules import stop_before

    if command is None or command.get("at") == applied.get("at"):
        return
    applied["at"] = command.get("at")
    what = command.get("command") or ""
    if what == "":
        if applied.pop("finish", False):
            _flag(FINISH_FLAG, home).unlink(missing_ok=True)
        if applied.pop("before", False):
            stop_before.write(home, None)
        say("helper_owner_taken_back", {})
        return
    if what == "stop":
        _flag(STOP_FLAG, home).touch()
        say("helper_owner_stop", {})
    elif what == "finish":
        _flag(FINISH_FLAG, home).touch()
        applied["finish"] = True
        say("helper_owner_finish", {})
    elif what == "before" and isinstance(command.get("moment"),
                                         (int, float)):
        moment = float(command["moment"])
        mine = stop_before.read(home)
        if mine is None or moment < mine:
            stop_before.write(home, moment)
            applied["before"] = True
        say("helper_owner_before", {"at": stop_before.label(moment)})


def _follow_owner(queue, home: Path, say) -> None:
    """v1.0.67: look for the owner's command now and then (also while a
    round runs); a command written before this lane began does not
    count."""
    import threading

    from modules import work_queue

    started = work_queue._share_now(queue)
    applied: dict = {}

    def look() -> None:
        while True:
            try:
                apply_command(queue.helpers_command(started), home,
                              applied, say)
            except OSError:
                pass
            time.sleep(15.0)

    threading.Thread(target=look, daemon=True).start()


#: A lane that falls over is started again, but not more often than this
#: within :data:`_RESTART_WINDOW_S`.
_MAX_RESTARTS = 5
_RESTART_WINDOW_S = 3600.0


# -- where the laptop is ------------------------------------------------------

def split_unc(path: str) -> tuple[str, list[str]]:
    """``\\\\server\\share\\KaraokeTool`` -> ``("server", ["share",
    "KaraokeTool"])``; a path that is not UNC has no server."""
    text = str(path).replace("/", "\\")
    if not text.startswith("\\\\"):
        return "", []
    parts = [part for part in text.strip("\\").split("\\") if part]
    return (parts[0], parts[1:]) if parts else ("", [])


def join_unc(server: str, rest: list[str]) -> str:
    return "\\\\" + "\\".join([server] + list(rest))


def _reachable(path: str, timeout: float = 15.0) -> bool:
    """Does the KaraokeTool folder answer there? A share that is gone can
    keep Windows asking for half a minute, so it gets a time limit."""
    import threading

    found = []

    def look() -> None:
        try:
            found.append((Path(path) / "KaraokeTool.py").exists())
        except OSError:
            found.append(False)

    thread = threading.Thread(target=look, daemon=True)
    thread.start()
    thread.join(timeout)
    return bool(found and found[0])


#: v1.0.96: a share where nobody said anything for this long, and with no
#: round waiting, is not where the work is (EDE stood still on its own
#: local folder, given as the main program's address).
LIVE_S = 600.0


def _live(share: str, now: float | None = None, own: str | None = None,
          timeout: float = 15.0) -> bool:
    """Is the work at ``share``: a round waiting or taken there, or a
    status of another computer (the program, another helper) of the last
    :data:`LIVE_S` seconds? Read with a time limit, like :func:`_reachable`."""
    import json
    import threading

    from modules import work_queue

    now = time.time() if now is None else now
    own = (own or work_queue.host_name()).lower()
    folder = work_queue.queue_folder(share)
    found = []

    def look() -> None:
        try:
            for part in ("jobs", "claimed"):
                place = folder / part
                if place.is_dir() and any(place.iterdir()):
                    found.append(True)
                    return
            for status in (folder / "workers").glob("*.json"):
                try:
                    if now - status.stat().st_mtime > LIVE_S:
                        continue
                    host = str(json.loads(status.read_text(
                        encoding="utf-8")).get("host", ""))
                except (OSError, ValueError, AttributeError):
                    continue
                if host and host.lower() != own:
                    found.append(True)
                    return
        except OSError:
            pass
        found.append(False)

    thread = threading.Thread(target=look, daemon=True)
    thread.start()
    thread.join(timeout)
    return bool(found and found[0])


def _known() -> dict:
    import json

    try:
        return json.loads((HOME / "known.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remember(share: str) -> None:
    """Keep what the laptop said about itself (its name and addresses),
    for the day its address changes."""
    import json

    from modules import work_queue

    known = dict(_known(), share=share)
    where = work_queue.queue_folder(share) / "laptop.json"
    try:
        said = json.loads(where.read_text(encoding="utf-8"))
        known["host"] = said.get("host", known.get("host", ""))
        known["addresses"] = sorted(set(said.get("addresses") or []) |
                                    set(known.get("addresses") or []))
    except (OSError, ValueError):
        pass
    try:
        (HOME / "known.json").write_text(json.dumps(known), encoding="utf-8")
        (HOME / "share.txt").write_text(share + "\n", encoding="utf-8")
    except OSError:
        pass


def candidates(stored: str, known: dict) -> list[str]:
    """Where to look, in the owner's order: the folder the installation
    came from, the laptop by name, its last known addresses. v1.0.95:
    and the shares the laptop says it has (``laptop.json``, also through
    the web site) - a helper installed from the web site knows no folder
    of its own."""
    out = [stored] if stored else []
    out += [str(path) for path in known.get("shares") or () if path]
    server, rest = split_unc(stored or known.get("share", ""))
    if rest:
        names = [known.get("host", "")] + list(known.get("addresses") or [])
        out += [join_unc(name, rest) for name in names
                if name and name.lower() != server.lower()]
    seen, unique = set(), []
    for path in out:
        if path.lower() not in seen:
            seen.add(path.lower())
            unique.append(path)
    return unique


def _own_networks() -> list[str]:
    """The first three numbers of this computer's own IPv4 addresses."""
    import socket

    addresses = set()
    try:
        addresses |= set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("10.255.255.255", 1))      # sends nothing
        addresses.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return sorted({".".join(address.split(".")[:3]) for address in addresses
                   if address.count(".") == 3
                   and not address.startswith(("127.", "169.254."))})


def scan(rest: list[str], networks: list[str], limit_s: float = 120.0,
         reachable=None) -> str | None:
    """Look for the share on every address of the own networks, many at
    once: the last resort when the name and the known addresses fail."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    reachable = reachable or (lambda path: _reachable(path, 8.0))
    paths = [join_unc(f"{net}.{last}", rest) for net in networks
             for last in range(1, 255)]
    if not paths:
        return None
    pool = ThreadPoolExecutor(max_workers=64)
    futures = {pool.submit(reachable, path): path for path in paths}
    found = None
    try:
        for future in as_completed(futures, timeout=max(1.0, limit_s)):
            if future.result():
                found = futures[future]
                break
    except Exception:  # noqa: BLE001 - the time limit
        pass
    # What still waits is not looked at any more; what runs ends on its
    # own time limit without anybody waiting for it.
    pool.shutdown(wait=False, cancel_futures=True)
    return found


def remember_laptop(said: dict) -> None:
    """v1.0.95: what the laptop says about itself through the web site
    (its name, addresses and shares), kept for finding it directly."""
    import json

    if not isinstance(said, dict):
        return
    known = _known()
    known["host"] = said.get("host") or known.get("host", "")
    known["addresses"] = sorted(set(said.get("addresses") or []) |
                                set(known.get("addresses") or []))
    known["shares"] = [str(p) for p in said.get("shares") or []] or \
        known.get("shares", [])
    try:
        (HOME / "known.json").write_text(json.dumps(known), encoding="utf-8")
    except OSError:
        pass


_NOT_FOUND_SAID: list = [None]


def _say_not_found(places: list[str]) -> None:
    key = tuple(places)
    if _NOT_FOUND_SAID[0] == key:
        return
    _NOT_FOUND_SAID[0] = key
    from modules.translations import t

    _tell(t("helper_laptop_not_found").format(
        places=", ".join(places) or "-"))


#: v1.0.227: how often a helper that never found the laptop scans its
#: own networks for it.
SCAN_NEVER_S = 3600.0
_LAST_SCAN: list = [-SCAN_NEVER_S]


def find_share(stored: str, reachable=_reachable,
               networks=None) -> str | None:
    """The KaraokeTool folder on the laptop, wherever it is today."""
    known = _known()
    for path in candidates(stored, known):
        if reachable(path):
            return path
    _server, rest = split_unc(stored or known.get("share", "") or next(
        iter(known.get("shares") or []), ""))
    if not rest:
        return None
    if networks is None:
        # v1.0.227 (the owner, 4 December: the web helpers can never reach
        # the laptop - each try waited up to two minutes for the scan):
        # a helper that never found the laptop scans once an hour
        now = time.monotonic()
        if not known.get("share") and now - _LAST_SCAN[0] < SCAN_NEVER_S:
            return None
        _LAST_SCAN[0] = now
        networks = _own_networks()
    return scan(rest, networks, reachable=reachable)


# -- keeping itself up to date -------------------------------------------------

_VERSION_LINE = re.compile(r'set "HELPER_VERSION=([0-9][0-9A-Za-z.]*)"')


def installer_version(path: Path) -> str | None:
    """The version an installer carries, or ``None``."""
    try:
        found = _VERSION_LINE.search(path.read_text(encoding="utf-8",
                                                    errors="replace"))
    except OSError:
        return None
    return found.group(1) if found else None


def _helper_version() -> str:
    """v1.0.159: the helper version of this helper's program."""
    import modules

    return str(getattr(modules, "HELPER_VERSION", "") or modules.__version__)


def installed_version(home: Path | None = None) -> str:
    try:
        return ((home or HOME) / INSTALLED_FILE).read_text(
            encoding="utf-8").strip()
    except OSError:
        return ""


def update_waiting(share: str, home: Path | None = None) -> bool:
    """Does the share have a NEWER installer than the one this helper was
    installed with? Unreadable (the share is away): no."""
    from modules import work_queue

    from modules import helper_options

    # A switch the owner changed in the window: the installer puts the
    # environment back (or takes what is left of it away).
    # v1.0.42 (B720): an installation running here (by hand, say) is
    # left alone; the next look after it is done will see what is new.
    if _installing(home):
        return False
    if helper_options.reinstall_waiting(home or HOME):
        return True
    # v1.0.33: a part that failed: the installer builds it again.
    from modules import helper_health

    if helper_health.repair_waiting(home or HOME) and \
            not helper_health.is_broken(home or HOME):
        return True
    offered = installer_version(Path(share) / INSTALLER)
    if not offered:
        return False
    have = installed_version(home)
    newer = not have or work_queue.version_key(offered) > \
        work_queue.version_key(have)
    # v1.0.40 (B714): not while the new version is still being put on the
    # share - a helper that fetched half of it would not start again.
    return newer and share_ready(share, offered)


def update_coming(share: str, home: Path | None = None) -> str:
    """v1.0.59 (B778): the version a newer installer on the share offers,
    also while it is still being copied there (no :data:`QUIET_S` wait);
    ``""`` when there is none or it cannot be read."""
    from modules import work_queue

    try:
        if _installing(home):
            return ""
        offered = installer_version(Path(share) / INSTALLER)
        have = installed_version(home)
        if offered and have and work_queue.version_key(offered) > \
                work_queue.version_key(have):
            return str(offered)
    except Exception:  # noqa: BLE001 - a look, never a reason to stop
        pass
    return ""


#: The program on the share must have been left alone this long before a
#: helper fetches it (B714).
QUIET_S = 120.0
#: What a new version changes on the share.
_PROGRAM_PARTS = ("KaraokeTool.py", "modules", "tools", "helper",
                  "languages", "assets", "requirements.txt",
                  "private", "parts")         # v1.0.46 (B735), v1.0.255


def share_version(share: str) -> str | None:
    """The helper version of the program on the share (its
    ``HELPER_VERSION``; v1.0.159: since 1.0.157 it differs from
    ``__version__`` when only the program changed - an older program
    without it: ``__version__``)."""
    try:
        text = (Path(share) / "modules" / "__init__.py").read_text(
            encoding="utf-8", errors="replace")
    except OSError:
        return None
    found = re.search(r'^HELPER_VERSION\s*=\s*"([^"]+)"', text, re.M) or \
        re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return found.group(1) if found else None


def share_ready(share: str, offered: str, now: float | None = None,
                quiet_s: float = QUIET_S) -> bool:
    """Is the new version all there on the share? The program says the
    version the installer offers, and none of its files changed in the
    last ``quiet_s`` seconds (an update being copied there goes on)."""
    if share_version(share) != offered:
        return False
    now = time.time() if now is None else now
    newest = 0.0
    for part in _PROGRAM_PARTS:
        path = Path(share) / part
        try:
            if path.is_file():
                newest = max(newest, path.stat().st_mtime)
                continue
        except OSError:
            return False
        newest = max(newest, _newest_in(path))
    return now - newest >= quiet_s


#: Folders beside the program that are no part of it (v1.0.43): the queue,
#: the data, the copies of code of test runs (with links into the
#: program folder of the laptop, which a helper cannot follow) - never
#: walked through.
_NOT_PROGRAM = {"__pycache__", "kt_work", "kt_data", "kt_code", ".git",
                "_to_delete"}


def _newest_in(folder: Path) -> float:
    """The time of the newest file of the program in ``folder``; folders
    that are no part of it are not entered, links are not followed, and a
    file that cannot be read is passed by."""
    from modules import filesystem

    newest = 0.0
    for top, folders, files in os.walk(folder, onerror=lambda error: None,
                                       followlinks=False):
        # v1.0.72: a junction is no link to os.walk on Windows
        folders[:] = [name for name in folders if name not in _NOT_PROGRAM
                      and not filesystem.is_link(os.path.join(top, name))]
        for name in files:
            if name.endswith(".log"):
                continue
            try:
                newest = max(newest, os.stat(os.path.join(top, name),
                                             follow_symlinks=False).st_mtime)
            except OSError:
                continue
    return newest


def quiet_crashes() -> bool:
    """v1.0.301 (Pav, 18 December: a crash of Demucs showed Windows'
    "Application Error" window and its round waited until someone clicked
    OK): no such windows for this process and what it starts - a crash
    is a failed round at once."""
    if os.name != "nt":
        return False
    try:
        import ctypes

        # SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX |
        # SEM_NOOPENFILEERRORBOX - inherited by the processes it starts
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
        return True
    except Exception:  # noqa: BLE001 - then as before
        return False


def main(argv: list[str]) -> int:
    quiet_crashes()
    parser = argparse.ArgumentParser(
        description="KaraokeTool helper: works on the long tests of the "
                    "program on the share.")
    parser.add_argument("--share", help="the KaraokeTool folder on the "
                        "share, e.g. \\\\10.0.0.18\\Tools\\KaraokeTool")
    parser.add_argument("--queue", help="the work queue folder (default: "
                        "helper\\kt_work in --share)")
    parser.add_argument("--lanes", default="auto",
                        help="auto, cpu, gpu or gpu,cpu")
    parser.add_argument("--check", action="store_true",
                        help="only say which lanes would run")
    parser.add_argument("--window", action="store_true",
                        help="show the helper in a window of its own "
                        "instead of the console")
    parser.add_argument("--lane", help=argparse.SUPPRESS)
    parser.add_argument("--relay", action="store_true",
                        help=argparse.SUPPRESS)
    parser.add_argument("--probe", action="store_true",
                        help=argparse.SUPPRESS)
    parser.add_argument("--find", metavar="PATH",
                        help="print where the KaraokeTool folder on the "
                        "laptop is today (starting from PATH); exit 1 when "
                        "it is nowhere")
    parser.add_argument("--needs-update", metavar="SHARE",
                        help="exit 1 when the share has a newer installer "
                        "than this helper was installed with")
    parser.add_argument("--web-update", action="store_true",
                        help="install the version the web site offers "
                        "(for a helper that cannot reach the share's "
                        "installer); exit 0 when the installation started")
    parser.add_argument("--fetch-web", action="store_true",
                        help="fetch the program the web site offers into "
                        "web_src, without installing (the installer's "
                        "step when the laptop's address has no program); "
                        "exit 0 when it is there")
    parser.add_argument("--mirror-logs", metavar="SHARE",
                        help="put this helper's logs on the share")
    parser.add_argument("--prefetch-whisper", action="store_true",
                        help="fetch the Whisper model of the rounds and "
                        "the aligner's models now (the installer's step)")
    parser.add_argument("--leave-web", action="store_true",
                        help="v1.0.134: revoke this helper's key")
    parser.add_argument("--headless", action="store_true",
                        help="v1.0.134: without a window (Linux)")
    parser.add_argument("--start", action="store_true",
                        help="the shortcut's start: find the laptop, update "
                        "and run the helper in its window, no console")
    parser.add_argument("--remove", action="store_true",
                        help="take the helper off this computer")
    parser.add_argument("--installed", metavar="VERSION",
                        help="note the version this helper is installed "
                        "with (the installer's last step)")
    args = parser.parse_args(argv)
    # v1.0.28 (B659): the language followed last time, until the queue
    # says which the program speaks now.
    follow_language()

    from modules import work_queue
    from modules.translations import t

    if args.probe:
        import json

        print(json.dumps(probe()), flush=True)
        return 0
    if args.find is not None:
        found = find_share(args.find.strip().strip('"'))
        if found is None:
            print(t("helper_share_not_found").format(share=args.find),
                  file=sys.stderr, flush=True)
            return 1
        remember(found)
        print(found, flush=True)
        return 0
    if args.mirror_logs is not None:
        mirror_logs(HOME / "logs",
                    central_logs(args.mirror_logs.strip().strip('"')))
        return 0
    if args.web_update:
        relay = _relay()
        config = relay.helper_config(HOME) if relay is not None else None
        return 0 if config is not None and update_from_web(relay, config) \
            else 1
    if args.fetch_web:
        return 0 if fetch_from_web() is not None else 1
    if args.needs_update is not None:
        return 1 if update_waiting(args.needs_update.strip().strip('"')) \
            else 0
    if args.start:
        return start(args.lanes)
    if args.headless:
        return headless(args.lanes)
    if args.leave_web:
        return 0 if leave_web() else 1
    if args.remove:
        return remove_command()
    if args.prefetch_whisper:
        quiet_downloads()
        # v1.0.23 (B652): and the aligner's models with it.
        return max(prefetch_whisper(), prefetch_aligners())
    if args.installed:
        (HOME / INSTALLED_FILE).write_text(args.installed.strip() + "\n",
                                           encoding="utf-8")
        # v1.0.104 (the owner: every helper registers at its installation)
        register_helper(args.installed.strip())
        return 0
    if args.queue:
        queue_dir = Path(args.queue)
    elif args.share:
        queue_dir = work_queue.queue_folder(args.share)
    elif not args.check:
        parser.error("--share or --queue is needed")
    if args.lane:
        return run_lane(queue_dir, args.lane, args.share or "",
                        relay=args.relay)
    if args.share:
        import threading

        from modules import logger as log_setup

        log_setup.setup_logging(HOME / "logs" / "helper")
        tidy_temp()
        remember(args.share)
        mirror_logs(HOME / "logs", central_logs(args.share))
        stop_mirror = threading.Event()
        _keep_mirroring(args.share, stop_mirror)
        if update_waiting(args.share):
            _tell(t("helper_update"))
            mirror_logs(HOME / "logs", central_logs(args.share))
            return work_queue.UPDATE_EXIT
    if args.check:
        lanes, found, _big, card = plan_lanes(args.lanes)
        print(t("helper_check").format(card=card,
                                     lanes=", ".join(lanes),
                                     device=found["device"],
                                     compute=found["compute"]))
        return 0
    clear_flags(keep_before=True)
    window = _window_parts(queue_dir) if args.window else None
    if window is None:
        code = serve(args.share or "", queue_dir, args.lanes)
    else:
        import threading

        result: dict = {}

        def run() -> None:
            result["code"] = serve(args.share or "", queue_dir, args.lanes,
                                   window)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        window["run"](lambda: not thread.is_alive())
        thread.join()
        code = result.get("code", 0)
    if code == OWNER_EXIT and _flag(REMOVE_FLAG).exists():
        remove_helper(args.share or "")
    return code


#: v1.0.136: a helper needs at least this much memory (GB) to take work.
MIN_RAM_GB = 7.0


def _total_ram() -> float | None:
    from modules import proc

    try:
        return proc.total_ram_gb()
    except Exception:  # noqa: BLE001 - unknown: no reason to stop
        return None


def plan_lanes(requested: str) -> tuple[list[str], dict, bool, str]:
    """The lanes this computer runs, what the card test found, whether
    the card is big enough, and what to say of the card."""
    from modules import cuda
    from modules.translations import t

    requested = lanes_wanted(requested)
    found = (_probe_elsewhere() if requested != "cpu" else
             {"gpu_ok": False, "card": "-", "device": "cpu",
              "compute": "int8"})
    big = cuda.big_enough(found)
    lanes = choose_lanes(requested, found["gpu_ok"], big)
    card = found["card"]
    if found.get("gpu_ok") and not big and MIXED in lanes:
        card = t("helper_card_mixed").format(
            card=card, memory=found.get("memory_gb"),
            least=cuda.MIN_CARD_GB)
    elif found.get("gpu_ok") and not big and "gpu" not in lanes:
        card = t("helper_card_too_small").format(
            card=card, memory=found.get("memory_gb"),
            least=cuda.MIN_CARD_GB)
    return lanes, found, big, card


def serve(share: str, queue_dir: Path, requested: str = "auto",
          window: dict | None = None, relay: bool = False) -> int:
    """Start the lanes and keep them going until they end: 0, the exit
    code of an update (a newer version waits) or :data:`OWNER_EXIT` (the
    owner stopped the helper)."""
    from modules import local_copy, work_queue
    from modules.translations import t

    follow_language(queue_dir)
    # v1.0.136 (the owner, 12 November: at least 7 GB of memory for every
    # helper): a smaller computer takes no work
    total = _total_ram()
    if total is not None and total < MIN_RAM_GB:
        _tell(t("helper_too_little_memory").format(
            have=round(total, 1), least=MIN_RAM_GB))
        return 0
    lanes, found, big, card = plan_lanes(requested)
    # v1.0.23 (B647): what crashed rounds left in %TEMP% goes.
    local_copy.tidy()
    if window is not None:
        window["set_lanes"](lanes, queue_dir)
    _tell(t("helper_lanes").format(card=card, lanes=", ".join(lanes)))

    def start(lane: str):
        env = quiet_downloads(dict(os.environ, PYTHONUNBUFFERED="1",
                                   PYTHONIOENCODING="utf-8"))
        from modules import extra_lanes

        if lane == "cpu" or extra_lanes.is_extra(lane):
            # The processor lane may not see the card, or both lanes
            # would end up on it. v1.0.99: nor may an extra lane.
            env["CUDA_VISIBLE_DEVICES"] = "-1"
        else:
            env["KT_WHISPER_DEVICE"] = found["device"]
            env["KT_WHISPER_COMPUTE"] = found["compute"]
            if lane == MIXED or not big:
                # v1.0.24 (B646): large-v3 in float16 does not fit a 4 GB
                # card (1.5.18 on Pav); the smaller type is half of it.
                env["KT_WHISPER_COMPUTE"] = SMALL_CARD_COMPUTE
        command = [_console_python(), str(Path(__file__).resolve()),
                   "--queue", str(queue_dir), "--lane", lane]
        if share:
            command += ["--share", share]
        if relay:
            command += ["--relay"]
        # v1.0.99: an extra lane below normal priority (the owner: nicely)
        nice = {"creationflags": BELOW_NORMAL} \
            if extra_lanes.is_extra(lane) and os.name == "nt" else {}
        if window is None:
            return subprocess.Popen(command, env=env, **nice)
        from modules import proc

        extra = proc.no_window_kwargs()
        if nice:
            extra["creationflags"] = extra.get("creationflags", 0) | \
                BELOW_NORMAL
        child = subprocess.Popen(
            command, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", **extra)
        _read_lines(child, window["lines"])
        return child

    _flag(UPDATE_SEEN).unlink(missing_ok=True)       # v1.0.147
    # v1.0.147 (the owner): a helper of the web site grows extra lanes too
    # (the rounds waiting there are fetched into its own jobs folder)
    grow = _grower(queue_dir)
    _say_stopped_on_term(queue_dir, lanes, relay)
    codes = _supervise(start, lanes, share, grow, on_lanes=(
        (lambda now: window["set_lanes"](now, queue_dir))
        if window is not None else None))
    if share:
        mirror_logs(HOME / "logs", central_logs(share))
    # The owner's stop goes before an update: the start finds the update
    # at the next start all the same.
    from modules import stop_before

    # v1.0.90: an update before the moment comes is done; the moment
    # stays and counts again after the start
    updating = work_queue.UPDATE_EXIT in codes.values() and \
        not _flag(FINISH_FLAG).exists() and not _flag(STOP_FLAG).exists() \
        and (stop_before.read(HOME) or 0.0) > time.time()
    if not updating and (_flag(FINISH_FLAG).exists() or
                         _flag(STOP_FLAG).exists() or
                         stop_before.read(HOME) is not None):
        why = "stop" if _flag(STOP_FLAG).exists() else \
            "finish" if _flag(FINISH_FLAG).exists() else "before"
        say_stopped(queue_dir, lanes, relay=relay, why=why)
        clear_flags()
        return OWNER_EXIT
    if work_queue.UPDATE_EXIT in codes.values():
        say_stopped(queue_dir, lanes, relay=relay, why="update")
        return work_queue.UPDATE_EXIT
    if SWITCH_EXIT in codes.values():
        say_stopped(queue_dir, lanes, relay=relay, why="switch")
        return SWITCH_EXIT
    if REPLACED_EXIT in codes.values():
        return REPLACED_EXIT            # its status is the newer one's now
    say_stopped(queue_dir, lanes, relay=relay, why="ended")
    return 0


def _say_stopped_on_term(queue_dir, lanes, relay: bool) -> None:
    """v1.0.145 (the owner: a helper that stops says so): stopped by the
    system (systemd, ``kill``) the helper still says it stopped."""
    import signal

    if os.name == "nt" or not hasattr(signal, "SIGTERM"):
        return

    def ended(number, _frame) -> None:
        say_stopped(queue_dir, lanes, relay=relay, why="system")
        signal.signal(number, signal.SIG_DFL)      # then stop as asked
        os.kill(os.getpid(), number)

    try:
        signal.signal(signal.SIGTERM, ended)
    except (ValueError, OSError):     # not the main thread
        pass


def say_stopped(queue_dir, lanes, relay: bool = False, why: str = "") -> None:
    """v1.0.90 (the owner: helpers report back when they stopped neatly,
    so that they are not missed): every lane leaves a "stopped" status
    with the reason and the moment; the program shows it for a while
    instead of the helper simply going missing."""
    from modules import work_queue

    try:
        queue = work_queue.Queue(Path(queue_dir))
        relay_part = _relay() if relay else None
        config = relay_part.helper_config(HOME) \
            if relay_part is not None else None
        if config is not None:
            # a web helper says it on the web site, where the program
            # looks for it
            queue = relay_part.RelayQueue(Path(queue_dir), relay_part.Client(
                config["url"], config["key"]))
        for lane in lanes:
            queue.status(f"{work_queue.host_name()}-{lane}", "stopped",
                         lane, why=why)
    except Exception:  # noqa: BLE001 - a report, never the stop itself
        pass

def _log_crashes() -> None:
    """Under pythonw nothing shows an error: it goes into the log."""
    import logging

    def hook(kind, value, trace) -> None:
        logging.getLogger("helper").error(_text("log_helper_crashed"),
                                          exc_info=(kind, value, trace))

    sys.excepthook = hook
    try:
        import faulthandler

        faulthandler.enable(open(HOME / "logs" / "helper_crash.log", "a",
                                 encoding="utf-8"))
    except OSError:
        pass


def _console_python() -> str:
    """The lanes run under ``python.exe`` also when the helper itself is
    ``pythonw.exe`` (the window): their lines come through a pipe, and
    they need a console of their own for nothing."""
    path = Path(sys.executable)
    if path.name.lower() == "pythonw.exe":
        console = path.with_name("python.exe")
        if console.exists():
            return str(console)
    return sys.executable


def _read_lines(child, lines) -> None:
    """A lane's lines into the window, and into the helper's log."""
    import threading

    def read() -> None:
        for row in child.stdout:
            lines.put(row.rstrip())

    threading.Thread(target=read, daemon=True).start()


def _window_parts(queue_dir: Path | None = None) -> dict | None:
    """What the window needs; ``None`` without Qt (then the console).
    v1.0.24 (B653): the lanes and the queue come in later
    (``set_lanes``) - the window is there from the start."""
    import queue as queue_module

    try:
        from modules import helper_window
    except Exception:  # noqa: BLE001 - no Qt here: the console as before
        return None
    from modules import work_queue
    from modules.translations import t

    import threading

    lines: queue_module.Queue = queue_module.Queue()
    global _SINK
    _SINK = lines.put
    _log_crashes()
    host = work_queue.host_name()
    state: dict = {"lanes": [], "queue": queue_dir, "ended": False}
    known: dict[str, dict] = {}

    def set_lanes(lanes: list[str], queue: Path | None = None) -> None:
        if queue is not None:
            state["queue"] = queue
        state["lanes"] = list(lanes)

    def read_status() -> None:
        # On a thread of its own: a share that is away can keep a read
        # waiting for half a minute, and the window may never hang on it.
        import json

        while True:
            queue = state["queue"]
            for lane in list(state["lanes"]):
                if queue is None:
                    break
                path = work_queue.Queue(Path(queue)).workers / \
                    f"{work_queue._safe(f'{host}-{lane}')}.json"
                try:
                    known[lane] = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    pass
            time.sleep(2.0)

    threading.Thread(target=read_status, daemon=True).start()

    def status_of(lane: str) -> dict | None:
        found = known.get(lane)
        # v1.0.249 (the owner: show what the language model is doing): a
        # script running here says how far it is
        if isinstance(found, dict) and found.get("state") == "working" \
                and "LLM" in str(found.get("job") or ""):
            said = _script_phase()
            if said:
                found = dict(found, job=f"{found.get('job')} - {said}")
        return found

    def remove(on: bool = True) -> None:
        # v1.0.95: a tick - removed once the helper stopped neatly (stop
        # now, after the round, stop before); not a stop of its own
        set_flag(REMOVE_FLAG, on)

    remove.is_on = lambda: _flag(REMOVE_FLAG).exists()

    class Options:
        keys = tuple(helper_options.MARKERS)

        @staticmethod
        def is_on(key: str) -> bool:
            return helper_options.is_on(HOME, key)

        @staticmethod
        def change(key: str, on: bool) -> str:
            return helper_options.set_on(HOME, key, on)

    class StopBefore:
        """v1.0.65 (B799): the moment the lanes have to be done by."""

        @staticmethod
        def get():
            from modules import stop_before

            return stop_before.read(HOME)

        @staticmethod
        def set(moment) -> None:
            from modules import stop_before

            stop_before.write(HOME, moment)

    def run(finished) -> None:
        helper_window.run(
            t("helper_window_title").format(host=host,
                                            version=_helper_version()),
            lambda: state["lanes"], status_of, lines,
            lambda on: set_flag(FINISH_FLAG, on),
            lambda: set_flag(STOP_FLAG, True), finished, remove,
            lambda: state["ended"], Options, StopBefore, HOME,
            lambda: _flag(FINISH_FLAG).exists())

    def ended() -> None:
        state["ended"] = True

    return {"lines": lines, "run": run, "set_lanes": set_lanes,
            "ended": ended, "state": state}


# -- the start, in the window (v1.0.24, B653) --------------------------------------

#: The helper's process number while it runs (for ``--remove``).
PID_FILE = "helper.pid"
#: An installation that started longer ago than this has gone wrong.
_LOCK_S = 3 * 3600.0
_LOCK_QUIET_S = 20 * 60.0


def _installing(home: Path | None = None, now: float | None = None) -> bool:
    """Is an installation running (it started this helper's update)?"""
    lock = (home or HOME) / "installing.lock"
    moment = time.time() if now is None else now
    try:
        age = moment - lock.stat().st_mtime
    except OSError:
        return False
    if age >= _LOCK_S:
        return False
    # v1.0.105: an installation cut off leaves its lock behind; running
    # means the lock or the installation's log moved in the last 20 minutes
    if age < _LOCK_QUIET_S:
        return True
    try:
        log = (home or HOME) / "logs" / "install_helper.log"
        return moment - log.stat().st_mtime < _LOCK_QUIET_S
    except OSError:
        return False


def _owner_asked() -> bool:
    return _flag(FINISH_FLAG).exists() or _flag(STOP_FLAG).exists()


def _wait(seconds: float, sleep=time.sleep) -> bool:
    """Wait, unless the owner asks to stop: then ``True`` at once.
    v1.0.114 (the owner: what "try again now" does was not clear): while
    it waits, the window shows that button (:data:`WAITING_FLAG`)."""
    waiting = _flag(WAITING_FLAG)
    try:
        waiting.write_text("1", encoding="utf-8")
    except OSError:
        pass
    try:
        return _wait_steps(seconds, sleep)
    finally:
        try:
            waiting.unlink()
        except OSError:
            pass


#: v1.0.114: there while the helper waits before it tries to connect again.
WAITING_FLAG = "waiting_retry.flag"


def _wait_steps(seconds: float, sleep) -> bool:
    for _step in range(max(1, int(seconds))):
        if _owner_asked():
            return True
        # v1.0.104: "try again now" in the window ends the wait
        retry = _flag("retry_now.flag")
        if retry.exists():
            try:
                retry.unlink()
            except OSError:
                pass
            return False
        sleep(1.0)
    return _owner_asked()


#: v1.0.154 (the owner: the window of the update minimized): Windows'
#: SW_SHOWMINNOACTIVE - minimized, and the focus stays where it is.
SHOW_MINIMIZED = 7


def _minimized():
    """The start of a window of its own, minimized (Windows); ``None``
    elsewhere."""
    if os.name != "nt":
        return None
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = SHOW_MINIMIZED
    return info


def launch_update(share: str, home: Path | None = None) -> bool:
    """The installer of the share, copied here and started with ``/update``
    in a window of its own - it starts the helper again when it is done."""
    import shutil

    home = home or HOME
    if _installing(home):
        return False                    # B720: one installation at a time
    if os.name != "nt" and (Path(share) / LINUX_INSTALLER).exists():
        return _launch_linux_update(share, home)
    target = home / "install_helper_run.bat"
    try:
        shutil.copyfile(Path(share) / INSTALLER, target)
    except OSError:
        return False
    # v1.0.256 (the owner: the EDE laptops fell asleep during an update):
    # with the tick on, a process apart keeps the computer awake before
    # this helper stops, until the new one takes over
    from modules import keep_awake

    keep_awake.hold_during_update(home)
    try:
        # v1.0.121: the installer is told where the program is (the web
        # site's copy, or the share) - not only share.txt
        subprocess.Popen(["cmd", "/c", str(target), "/update", str(share)],
                         cwd=str(home),
                         creationflags=getattr(subprocess,
                                               "CREATE_NEW_CONSOLE", 0),
                         startupinfo=_minimized())
    except OSError:
        return False
    return True


def _launch_linux_update(share: str, home: Path) -> bool:
    """v1.0.134: the Linux installer of ``share`` started with ``/update``
    outside this helper's service (it restarts the service when done)."""
    import shutil

    target = home / "install_helper_run.sh"
    try:
        shutil.copyfile(Path(share) / LINUX_INSTALLER, target)
    except OSError:
        return False
    command = ["bash", str(target), "/update", str(share)]
    if shutil.which("systemd-run"):
        command = ["systemd-run", "--user", "--collect",
                   f"--unit=karaoketool-helper-update-{int(time.time())}",
                   "--setenv=KT_HOME=" + str(home)] + command
    try:
        subprocess.Popen(command, cwd=str(home), start_new_session=True,
                         env=dict(os.environ, KT_HOME=str(home)))
    except OSError:
        return False
    return True


def headless(requested: str = "cpu") -> int:
    """v1.0.134: ``--headless`` - the helper without a window (Linux, run
    by its systemd service): through the web site, as the window does."""
    from modules import helper_health
    from modules import logger as log_setup

    (HOME / "logs").mkdir(parents=True, exist_ok=True)
    log_setup.setup_logging(HOME / "logs" / "helper")
    tidy_temp()
    clear_flags(keep_before=True)
    helper_health.clear_broken(HOME)
    window = {"ended": lambda: None}

    def serve_(share, queue_dir, lanes="auto", _window=None, relay=False):
        return serve(share, queue_dir, lanes, None, relay)

    return session(requested, window, serve_=serve_)


def _stored_share(home: Path | None = None) -> str:
    try:
        return ((home or HOME) / "share.txt").read_text(
            encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def session(requested: str, window: dict, find=None, serve_=None,
            update=None, sleep=time.sleep, live=None) -> int:
    """What ``helper_start.bat`` did, in the window: find the laptop (every
    minute while it is away), fetch a newer version when the share has
    one, start the lanes, and after an update of the lanes start over."""
    import shutil
    import threading

    from modules import work_queue
    from modules.translations import t

    find = find or find_share
    live = live or _live
    serve_ = serve_ or serve
    update = update or launch_update
    if _installing():
        _tell(t("helper_being_updated"))
        sleep(15.0)
        return 0
    shutil.rmtree(Path(os.environ.get("LOCALAPPDATA", str(HOME.parent)))
                  / OLD_HOME_NAME, ignore_errors=True)
    clear_leftovers()
    stored = _stored_share()
    relay = _relay()
    while True:
        # v1.0.85: an address the owner chose in the helper's settings
        # counts from the next look
        stored = _stored_share() or stored
        if replaced():
            _tell(t("helper_replaced"))
            window["ended"]()
            return REPLACED_EXIT
        if _owner_asked():
            clear_flags()
            if _flag(REMOVE_FLAG).exists():
                remove_helper(stored)
            return OWNER_EXIT
        # v1.0.63 (B798): through the relay on the web site - always for
        # a helper installed from there, else when the laptop is away
        config = relay.helper_config(HOME) if relay is not None else None
        # v1.0.95 (the owner: a helper in the laptop's own network works
        # with the laptop directly, also one installed from the web site):
        # the laptop first, the web site when it is not there
        share = find(stored)
        if share is None and config is not None:
            # v1.0.174: where it looked, once per change (26 November:
            # the helpers lost the laptop for hours and nothing said why)
            _say_not_found(candidates(stored, _known()))
        code = None
        # v1.0.96: a place without work (EDE: its own local folder as the
        # address) is no good connection - the web site is tried too
        dead = share is not None and config is not None and \
            not live(share)
        if dead:
            _tell(t("helper_share_quiet").format(share=share))
        if (share is None or dead) and config is not None:
            code = relay_session(requested, window, relay, config,
                                 serve_, update, sleep)
            if code == SWITCH_EXIT:
                continue
            if dead and code is None:
                # the web site does not answer: the share after all (its
                # lanes look again every 5 minutes, first here, then there)
                code = _SHARE_AFTER_ALL
            elif code is None:
                continue
        if (share is None or dead) and config is not None and \
                code != _SHARE_AFTER_ALL:
            if code == work_queue.UPDATE_EXIT:
                if _updated_from_relay[0]:
                    return code     # the installer runs; it starts us again
                continue            # the lanes saw a new version: fetch it
            if code == OWNER_EXIT:
                if _flag(REMOVE_FLAG).exists():
                    remove_helper(stored)
                return OWNER_EXIT
            _tell(t("helper_stopped_end"))
            window["ended"]()
            return code
        if share is None:
            _tell(t("helper_start_no_laptop"))
            _wait(60.0, sleep)
            continue
        remember(share)
        stored = share
        if relay is not None:
            try:
                relay.adopt_helper_config(work_queue.queue_folder(share),
                                          HOME)
            except OSError:
                pass
        _tell(t("helper_start_found").format(share=share))
        mirror_logs(HOME / "logs", central_logs(share))
        if update_waiting(share):
            _tell(t("helper_update"))
            mirror_logs(HOME / "logs", central_logs(share))
            if update(share):
                return work_queue.UPDATE_EXIT
            # v1.0.104 (the owner, 2 November: a helper that works through
            # the web site cannot reach the share's installer): the
            # installation of the web site
            if config is not None and update_from_web(relay, config,
                                                      update):
                return work_queue.UPDATE_EXIT
            _tell(t("helper_update_failed"))
            _wait(60.0, sleep)
            continue
        stop_mirror = threading.Event()
        _keep_mirroring(share, stop_mirror)
        try:
            code = serve_(share, work_queue.queue_folder(share), requested,
                          window)
        except OSError as exc:
            # v1.0.296: the share away for a moment - looked for again
            if not _network_fault(exc):
                raise
            _share_blip(exc)
            _wait(60.0, sleep)
            continue
        finally:
            stop_mirror.set()
        if code == OWNER_EXIT:
            if _flag(REMOVE_FLAG).exists():
                remove_helper(share)
            return OWNER_EXIT
        if code in (work_queue.UPDATE_EXIT, SWITCH_EXIT):
            continue
        if code == REPLACED_EXIT:
            window["ended"]()
            return code
        _tell(t("helper_stopped_end"))
        window["ended"]()
        return code


def register_helper(version: str, home: Path | None = None) -> str:
    """v1.0.104: the installation's last step: tell the program (through
    the share) or the web site who is installed here: name, computer,
    version and the way it works. Returns ``"share"``, ``"web"`` or
    ``""`` (nowhere to tell it; the helper tells it again at its next
    installation)."""
    import json

    from modules import work_queue

    host = _host_name()
    info = {"version": version, "computer": os.environ.get(
        "COMPUTERNAME", host), "at": time.strftime("%Y-%m-%d %H:%M")}
    stored = _stored_share(home)
    if stored:
        try:
            if Path(stored).exists():
                queue = work_queue.Queue(work_queue.queue_folder(stored))
                queue.register_helper(host, dict(info, via="share"))
                return "share"
        except OSError:
            pass
    relay = _relay()
    config = relay.helper_config(home or HOME) if relay is not None \
        else None
    if config is not None:
        try:
            client = relay.Client(config["url"], config["key"])
            client.put_bytes(f"kt_work/helpers/{work_queue._safe(host)}.json",
                             json.dumps(dict(info, via="web", host=host))
                             .encode("utf-8"))
            return "web"
        except OSError:
            pass
    return ""


def update_from_web(relay, config: dict, update=None) -> bool:
    """v1.0.104: install the version the web site offers - the installer
    comes from the site, not from the share. ``True`` when the
    installation was started."""
    from modules.translations import t

    update = update or launch_update
    try:
        client = relay.Client(config["url"], config["key"])
        offered = relay.newer_offered(client, installed_version()
                                      or _helper_version())
        if not offered:
            return False
        source = _fetch_awake(relay, client)
    except OSError:
        return False
    _tell(t("relay_helper_update").format(version=offered))
    return bool(update(str(source)))


def fetch_from_web(relay=None, config: dict | None = None) -> Path | None:
    """v1.0.121: the program the web site offers, unpacked in ``web_src``
    (the installer takes it when the laptop's address has none); ``None``
    when there is no web site or it did not answer."""
    relay = relay or _relay()
    if relay is None:
        return None
    config = config or relay.helper_config(HOME)
    if config is None:
        return None
    try:
        client = relay.Client(config["url"], config["key"])
        return _fetch_awake(relay, client)
    except OSError:
        return None


_updated_from_relay = [False]
_relay_failures = [0]
#: v1.0.117: a newer helper took over on this computer.
REPLACED_EXIT = 7
#: v1.0.96: the web site did not answer for a share without work: serve
#: the share after all.
_SHARE_AFTER_ALL = -96


def relay_session(requested: str, window: dict, relay, config: dict,
                  serve_, update, sleep=time.sleep) -> int | None:
    """B798: the lanes through the relay on the web site. ``None``: the
    relay could not be reached (looked at again after a minute)."""
    from modules import work_queue
    from modules.translations import t

    _updated_from_relay[0] = False
    client = relay.Client(config["url"], config["key"])
    try:
        client.ping()
    except OSError as exc:
        # v1.0.64: a helper of the web site waits ten minutes between
        # tries; one of the share looks again every minute (and for its
        # laptop). v1.0.174 (the owner: keep trying both ways, never give
        # up): never switched off - the laptop is looked for before every
        # try
        if config.get("always"):
            _relay_failures[0] += 1
            # v1.0.102 (2 November: EDE said "not reachable" while its key
            # was refused or the site could not write): the cause said,
            # and the first tries a minute apart
            wait = RELAY_FIRST_WAIT_S if _relay_failures[0] <= 2 \
                else relay.RETRY_WAIT_S
            _tell(t("relay_helper_retry").format(
                url=config["url"], number=_relay_failures[0],
                minutes=max(1, round(wait / 60)), why=relay_cause(exc)))
            _wait(wait, sleep)
            return None
        _tell(t("relay_helper_away").format(url=config["url"]))
        _wait(60.0, sleep)
        return None
    _relay_failures[0] = 0
    # v1.0.95: what the laptop says about itself, to find it directly
    try:
        import json as _json

        remember_laptop(_json.loads(client.get("kt_work/laptop.json")
                                    .decode("utf-8")))
    except Exception:  # noqa: BLE001 - only a help to find the laptop
        pass
    # v1.0.174 (26 November: the helpers of the share that went to the
    # web site when the laptop could not be found stopped every four
    # minutes for 1.0.173 and never got it): every helper on the web site
    # takes the version the site offers
    offered = relay.newer_offered(client, installed_version()
                                  or _helper_version())
    if offered:
        try:
            source = _fetch_awake(relay, client)
        except OSError:
            _tell(t("relay_helper_away").format(url=config["url"]))
            _wait(60.0, sleep)
            return None
        _tell(t("relay_helper_update").format(version=offered))
        if update(str(source)):
            _updated_from_relay[0] = True
            return work_queue.UPDATE_EXIT
        _tell(t("helper_update_failed"))
        _wait(60.0, sleep)
        return None
    if not config.get("always"):
        _tell(t("relay_helper_switch"))
    relay.upload_logs(client, HOME / "logs", work_queue.host_name())
    _keep_sending_logs(relay, client)
    _tell(t("relay_helper_working").format(url=config["url"]))
    return serve_("", HOME / "relay" / "kt_work", requested, window,
                  relay=True)


def start(requested: str = "auto") -> int:
    """``--start``, what the shortcut runs under ``pythonw``: the window at
    once, and the start of :func:`session` in it - no console."""
    import threading

    from modules import logger as log_setup

    (HOME / "logs").mkdir(parents=True, exist_ok=True)
    log_setup.setup_logging(HOME / "logs" / "helper")
    tidy_temp()
    clear_flags(keep_before=True)
    # v1.0.95: "remove after stopping" stays ticked over an update or a
    # restart, like the moment of "stop before"
    # v1.0.33: started by the owner: a helper that stopped on a fault may
    # try again (a fault that comes back stops it again at once).
    from modules import helper_health

    helper_health.clear_broken(HOME)
    window = _window_parts(None)
    if window is None:
        # No Qt here: the start file in a console, as before.
        subprocess.Popen(["cmd", "/c", str(HOME / "helper_start.bat")],
                         cwd=str(HOME),
                         creationflags=getattr(subprocess,
                                               "CREATE_NEW_CONSOLE", 0))
        return 0
    try:
        (HOME / PID_FILE).write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass
    result: dict = {"code": 0}

    def control() -> None:
        try:
            result["code"] = session(requested, window)
        except Exception:  # noqa: BLE001 - into the log, the window says it
            import logging

            logging.getLogger("helper").exception(_text("log_helper_start_failed"))
            window["ended"]()

    thread = threading.Thread(target=control, daemon=True)
    thread.start()
    window["run"](lambda: not thread.is_alive()
                  and not window["state"]["ended"])
    # Closed while the lanes still stop (or the helper removes itself):
    # that is finished first.
    thread.join()
    try:
        (HOME / PID_FILE).unlink()
    except OSError:
        pass
    return result["code"]


# -- taking the helper off this computer (v1.0.24, B655) ---------------------------

#: What the installer wrote down it installed itself (``ffmpeg``,
#: ``python``; ``unknown`` for a helper installed before it kept count).
INSTALLED_BY_FILE = "installed_by_helper.txt"
#: What winget calls them.
WINGET_IDS = {"ffmpeg": "Gyan.FFmpeg", "python": "Python.Python.3.13"}
#: Demucs' checkpoints for the two ways the program uses, when the list of
#: the installed Demucs cannot be read.
_DEMUCS_FILES = ("955717e8-8726e21a.th", "f7e0c4bc-ba3fe64a.th",
                 "d12395a8-e57c48e6.th", "92cfc3b6-ef3bcb9c.th",
                 "04573f0d-f3cf25b2.th")
#: The aligner's models, when WhisperX cannot say.
_ALIGNER_REPOS = ("jonatasgrosman/wav2vec2-large-xlsr-53-dutch",)
_ALIGNER_FILES = ("wav2vec2_fairseq_base_ls960_asr_ls960.pth",)


def installed_by_helper(home: Path | None = None) -> set[str]:
    """What this helper installed itself. "unknown" in the note - a helper
    from before v1.0.24 - counts as both: the owner's choice."""
    try:
        words = {line.strip().lower() for line in
                 ((home or HOME) / INSTALLED_BY_FILE).read_text(
                     encoding="utf-8", errors="replace").splitlines()}
    except OSError:
        # v1.0.286 (15 December: an installation that failed before it
        # wrote its count took the owner's own Python): no note, nothing
        # of the helper's
        return set()
    if "unknown" in words:
        return set(WINGET_IDS)
    return {word for word in words if word in WINGET_IDS}


def program_here(share: str, host: str | None = None,
                 addresses=None) -> bool:
    """Does the program itself run on this computer (the helper on the
    laptop)? Then what the two share - Python, ffmpeg, the models - stays."""
    from modules import work_queue

    server, _rest = split_unc(share)
    if not share or not server:
        return bool(share)          # a local folder: the program is here
    names = {(host or work_queue.host_name()).lower(), "localhost",
             "127.0.0.1"}
    if addresses is None:
        import socket

        try:
            names |= set(socket.gethostbyname_ex(socket.gethostname())[2])
        except OSError:
            pass
    else:
        names |= set(addresses)
    return server.lower() in {name.lower() for name in names}


def _desktop() -> Path:
    """The desktop as Windows has it (OneDrive moves it)."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            buffer = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0,
                                                   buffer)
            if buffer.value:
                return Path(buffer.value)
        except Exception:  # noqa: BLE001 - the usual place then
            pass
    return Path.home() / "Desktop"


def _model_caches() -> list[Path]:
    """The models this helper fetched outside its own folder: Whisper's
    and the aligner's in the Hugging Face cache, Demucs' and the English
    aligner's in PyTorch's."""
    from modules import whisper

    found: list[Path] = []
    hub = whisper.hub_cache_dir()
    repos = list(_ALIGNER_REPOS)
    files = list(_DEMUCS_FILES) + list(_ALIGNER_FILES)
    try:
        from whisperx import alignment  # type: ignore

        repos += [name for language, name in
                  alignment.DEFAULT_ALIGN_MODELS_HF.items()
                  if language in ALIGN_LANGUAGES]
    except Exception:  # noqa: BLE001 - the names above then
        pass
    try:
        from importlib import resources

        listed = (resources.files("demucs") / "remote" / "files.txt"
                  ).read_text(encoding="utf-8")
        files += [line.strip().split("/")[-1] for line in listed.splitlines()
                  if line.strip().endswith(".th")]
    except Exception:  # noqa: BLE001 - the names above then
        pass
    try:
        for entry in hub.iterdir():
            if entry.name.lower().startswith("models--systran--faster-"):
                found.append(entry)
    except OSError:
        pass
    found += [hub / ("models--" + repo.replace("/", "--"))
              for repo in dict.fromkeys(repos)]
    torch_home = Path(os.environ.get("TORCH_HOME") or
                      Path.home() / ".cache" / "torch")
    found += [torch_home / "hub" / "checkpoints" / name
              for name in dict.fromkeys(files)]
    return [path for path in found if path.exists()]


def removal_plan(share: str, home: Path | None = None) -> dict:
    """What "Helper verwijderen" takes away, and what stays."""
    from modules import local_copy

    home = home or HOME
    local = Path(os.environ.get("LOCALAPPDATA", str(home.parent)))
    here = program_here(share)
    desktop = _desktop()
    return {
        "home": home,
        "now": [path for path in (local / OLD_HOME_NAME,
                                  local_copy.base(),
                                  desktop / "KaraokeTool helper.lnk",
                                  desktop / "KaraokeTool hulp.lnk")
                if path.exists()] + ([] if here else _model_caches()),
        "uninstall": [] if here else [WINGET_IDS[name] for name in
                                      sorted(installed_by_helper(home))],
        "program_here": here,
    }


#: v1.0.232 (the owner, 4 December: everything no longer needed, and what
#: the too large copy left; the program clears up after itself on a
#: helper, nothing put aside there): folders of the
#: program a helper's copy never needs (robocopy /MIR leaves a folder it
#: skips alone, so one copied before stays), and what an update or a trial
#: left in the helper's own folder.
APP_LEFTOVERS = ("data", "updates", "archief", "beheer", "nakijken",
                 "tests", "output", "input", "web",
                 "karaokevideo")
HOME_LEFTOVERS = ("web_src", "web_src.zip", "llm_trial")
LEFTOVER_AGE_S = 3600.0
#: v1.0.253: the least memory on a card that carries the language model.
LLM_LEAST_GB = 3.5
#: v1.0.268: memory for the model on the processor.
LLM_CPU_LEAST_GB = 10.0
#: v1.0.252: how long the language model's cache stays unused.
LLM_CACHE_KEEP_S = 30 * 86400.0


def _fetch_awake(relay, client) -> Path:
    """v1.0.234: the new version fetched from the web site with the
    computer kept awake (a slow line takes a while; Ede-I fell asleep in
    the middle of an update), whatever the tick says."""
    from modules import keep_awake

    keep_awake.apply(True)
    try:
        return relay.fetch_release(client, HOME / "web_src")
    finally:
        keep_awake.apply(keep_awake.wanted(HOME))


def clear_leftovers(root: Path | None = None, home: Path | None = None,
                    now: float | None = None) -> list[str]:
    """What is gone (names); only in a helper's own copy (``app``)."""
    import shutil

    root = Path(root or ROOT)
    home = Path(home or HOME)
    now = time.time() if now is None else now
    if root.name.lower() != "app" or root.parent != home:
        return []
    gone = []
    for name in APP_LEFTOVERS:
        path = root / name
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, ignore_errors=True)
            gone.append(f"app/{name}")
    for name in HOME_LEFTOVERS:
        path = home / name
        try:
            if not path.exists() or now - path.stat().st_mtime < \
                    LEFTOVER_AGE_S:
                continue
        except OSError:
            continue
        gone += [name] if not _remove_now([path]) else []
    # v1.0.252: the language model kept for the next round (llm_cache) -
    # away when no round used it for LLM_CACHE_KEEP_S
    cache = home / "llm_cache"
    try:
        used = (cache / "used.txt").stat().st_mtime if \
            (cache / "used.txt").exists() else cache.stat().st_mtime
        if cache.is_dir() and now - used > LLM_CACHE_KEEP_S:
            shutil.rmtree(cache, ignore_errors=True)
            gone.append("llm_cache")
    except OSError:
        pass
    if gone:
        _tell_leftovers(gone)
    return gone


def _tell_leftovers(gone: list[str]) -> None:
    try:
        from modules.translations import t

        _tell(t("helper_leftovers_cleared").format(names=", ".join(gone)))
    except Exception:  # noqa: BLE001 - only said
        pass


def _remove_now(paths) -> list[str]:
    import shutil

    failed = []
    for path in paths:
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError:
            failed.append(str(path))
    return failed


def _forget_in_queue(share: str) -> None:
    """Its statuses and registration go from the queue, and v1.0.145 (the
    owner: removing a helper is reported back) a status "removed" says it
    to the program, which then forgets it at once. Its logs on the laptop
    stay."""
    from modules import work_queue

    if not share:
        return
    queue = work_queue.Queue(work_queue.queue_folder(share))
    host = work_queue.host_name()
    for lane in ("gpu", "cpu", MIXED):
        try:
            (queue.workers / f"{work_queue._safe(f'{host}-{lane}')}.json"
             ).unlink()
        except OSError:
            pass
    queue.say_removed(host)


def removal_script(plan: dict, pid: int) -> str:
    """The last step, in a batch file of its own in %TEMP%: once this
    helper has stopped, uninstall what it installed and remove its folder
    (a program cannot remove the folder it runs from)."""
    from modules.translations import t

    home = str(plan["home"])
    rows = ["@echo off", "title KaraokeTool helper",
            "echo " + t("helper_remove_script_busy"),
            ":wait",
            f'tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul',
            "if not errorlevel 1 (",
            "    timeout /t 2 /nobreak >nul",
            "    goto :wait",
            ")"]
    for package in plan["uninstall"]:
        rows.append(f"winget uninstall -e --id {package} --silent "
                    "--accept-source-agreements")
    rows += ["set TRIES=0",
             ":again",
             f'rd /s /q "{home}" >nul 2>nul',
             f'if not exist "{home}" goto :done',
             "set /a TRIES+=1",
             "if %TRIES% GEQ 15 goto :done",
             "timeout /t 3 /nobreak >nul",
             "goto :again",
             ":done",
             f'if exist "{home}" echo '
             + t("helper_remove_script_left").format(folder=home),
             "echo " + t("helper_remove_script_done"),
             "timeout /t 15 >nul",
             '(goto) 2>nul & del "%~f0"']
    return "\r\n".join(rows) + "\r\n"


def remove_helper(share: str, pid: int | None = None, start=True) -> Path:
    """B655: take this helper off this computer. What can go now goes now;
    the folder it runs from, and what it installed, go in a batch file
    that waits until it has stopped. Returns that file."""
    import logging
    import tempfile

    from modules.translations import t

    leave_web()                 # v1.0.145: says "removed" first
    plan = removal_plan(share)
    _tell(t("helper_removing"))
    if plan["program_here"]:
        _tell(t("helper_remove_program_here"))
    _forget_in_queue(share)
    for path in _remove_now(plan["now"]):
        logging.getLogger("helper").warning(_text("log_helper_not_removed"),
                                            path)
    pid = os.getpid() if pid is None else pid
    script = Path(tempfile.gettempdir()) / f"kt_helper_remove_{pid}.bat"
    script.write_bytes(removal_script(plan, pid).encode("cp1252",
                                                        errors="replace"))
    if start:
        subprocess.Popen(["cmd", "/c", str(script)],
                         cwd=tempfile.gettempdir(),
                         creationflags=getattr(subprocess,
                                               "CREATE_NEW_CONSOLE", 0))
    return script


def leave_web(home: Path | None = None) -> bool:
    """v1.0.134 (the owner: removing a helper must also end its key on
    the web site): a helper installed from the web site revokes its key
    there and forgets it here; ``True`` when the site said yes."""
    relay = _relay()
    config = relay.helper_config(home or HOME) if relay is not None \
        else None
    # only a key of its own (installed from the web site): the helpers of
    # the share all have the program's one key
    if not config or not config.get("always"):
        return False
    try:
        # v1.0.145: the site takes its registration away and tells the
        # program it was removed, before the key goes
        from modules import work_queue

        relay.Client(config["url"], config["key"], timeout=30.0).leave(
            work_queue._safe(_host_name()))
    except OSError:
        return False
    for name in ("relay.json",):
        try:
            ((home or HOME) / name).unlink()
        except OSError:
            pass
    return True


def replaced(home: Path | None = None) -> bool:
    """v1.0.117 (4 November: on Probook the old helper went on after its
    update began, and the installation started a new one beside it - two
    lanes of one name took each other's rounds away): another helper
    that is running wrote its number in ``helper.pid`` after this one."""
    try:
        pid = int(((home or HOME) / PID_FILE).read_text(
            encoding="utf-8").strip())
    except (OSError, ValueError):
        return False
    return pid != os.getpid() and _alive(pid)


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return code.value == 259            # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def remove_command() -> int:
    """``--remove`` (``install_helper.bat /remove``): a helper that runs is
    asked to stop and take itself off; otherwise this does it."""
    from modules.translations import t

    try:
        pid = int((HOME / PID_FILE).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pid = 0
    if pid and pid != os.getpid() and _alive(pid):
        set_flag(REMOVE_FLAG, True)
        set_flag(STOP_FLAG, True)
        print(t("helper_remove_asked"), flush=True)
        return 0
    remove_helper(_stored_share())
    return 0


#: v1.0.99: Windows' "below normal" priority class.
BELOW_NORMAL = 0x00004000


def _stop_before_set() -> bool:
    try:
        from modules import stop_before

        return stop_before.read(HOME) is not None
    except Exception:  # noqa: BLE001 - not set then
        return False


#: v1.0.102: the first tries of a web helper, this far apart.
RELAY_FIRST_WAIT_S = 60.0


def relay_cause(exc: Exception) -> str:
    """Why the web site could not be used, in words."""
    from modules.translations import t

    text = str(exc)
    for code, key in (("HTTP 401", "relay_cause_key"),
                      ("HTTP 403", "relay_cause_key"),
                      ("HTTP 404", "relay_cause_missing"),
                      ("HTTP 423", "relay_cause_off"),
                      ("HTTP 5", "relay_cause_server")):
        if code in text:
            return t(key)
    return t("relay_cause_network")


def _host_name() -> str:
    from modules import work_queue

    return work_queue.host_name()


def _grower(queue_dir: Path):
    """v1.0.99: ``grow(extras) -> +1/-1/0`` from this computer's load,
    looked at every :data:`modules.extra_lanes.LOOK_S`."""
    from modules import extra_lanes, load_watch

    from modules import work_queue

    state = {"last": 0.0, "before": load_watch.cpu_times(), "samples": [],
             "owner": None, "owner_at": -1e9}
    queue = work_queue.Queue(Path(queue_dir))
    since = work_queue._share_now(queue)

    def grow(extras: int) -> int:
        now = time.monotonic()
        # v1.0.225 (the owner, 4 December: after "stop after the current
        # rounds" Probook still began a lane - the lanes read the command
        # every 15 s and only then set the flag this looks at): the
        # owner's command read here too, before anything is added; and
        # no lane in the minute after one
        try:
            command = queue.helpers_command(since)
        except OSError:
            command = None
        if command is not None and command.get("at") != (
                state["owner"] or {}).get("at"):
            state["owner"], state["owner_at"] = command, now
        held = (state["owner"] or {}).get("command") in \
            work_queue.HELPER_COMMANDS
        if held or now - state["owner_at"] < OWNER_QUIET_S:
            return 0
        # v1.0.299 (the owner: the pause holds for everything, also lanes
        # made or closed): while everything pauses no lane comes or goes
        try:
            if work_queue.all_paused(queue):
                return 0
        except OSError:
            pass
        if now - state["last"] < extra_lanes.LOOK_S:
            return 0
        state["last"] = now
        found, state["before"] = load_watch.sample(state["before"])
        state["samples"] = (state["samples"] + [found])[-extra_lanes.WINDOW:]
        from modules import site_pace

        light = extra_lanes.light_from_logs(HOME / "logs")
        # v1.0.100 (Pav, 31 October: rounds of E.9 of 6-9 GB stopped
        # abruptly beside four extra lanes): while a lane of this computer
        # does a heavy round, no extra lanes - those there go
        if extra_lanes.heavy_busy(Path(queue_dir) / "workers",
                                  _host_name()):
            return -1 if extras else 0
        # v1.0.332 (the owner, 25 December: no extra lanes beside the
        # language model, but for work on the storage): a computer kept for
        # one test opens one, while a small task of its own waits
        try:
            kept = queue.kept_host(_host_name())
        except OSError:
            kept = False
        if kept:
            waits = _own_task_waiting(queue)
            return 1 if waits and not extras else \
                -1 if extras > (1 if waits else 0) else 0
        taker = extra_lanes.taker(Path(queue_dir) / "workers", _host_name())
        # v1.0.352: the line read once (800 files a minute before, over
        # wifi as well)
        line = [queue._waiting_job(path, moment)
                for path, moment in queue.waiting_files()]
        waiting = extra_lanes.light_waiting(line, light, accept=taker)
        wanted = extra_lanes.decide(state["samples"], extras, waiting,
                                    os.cpu_count() or 1)
        # v1.0.267: one lane for the rounds that wait for the sites
        net = extra_lanes.light_waiting(line, set(extra_lanes.ONE_AT_A_TIME),
                                        accept=taker)
        busy = not site_pace.seat_free(Path(queue_dir)) or \
            extra_lanes.busy_with(Path(queue_dir) / "workers", _host_name())
        if wanted <= 0 and extra_lanes.net_lane(state["samples"], extras,
                                                net, busy):
            return 1
        # the lane on such a round is not let go for the processor while
        # more of them wait
        if wanted < 0 and extras == 1 and net > 0 and \
                extra_lanes.busy_with(Path(queue_dir) / "workers",
                                      _host_name(), extra_only=True):
            return 0
        return wanted

    return grow


def _own_task_waiting(queue) -> bool:
    """v1.0.251: a small task of the storage for this computer waits."""
    from modules import work_queue

    host = _host_name().lower()
    try:
        waiting = queue.waiting_files()
    except OSError:
        return False
    for path, moment in waiting:
        try:
            job = queue._waiting_job(path, moment)
        except (OSError, ValueError):
            continue
        if isinstance(job, dict) and work_queue.own_task(job) and \
                str(job.get("for") or "").lower() == host:
            return True
    return False


#: v1.0.225: no extra lane this long after a command of the owner.
OWNER_QUIET_S = 60.0


def _supervise(start, lanes: list[str], share: str,
               grow=None, on_lanes=None) -> dict[str, int]:
    """Start the lanes and keep them going; a lane that falls over is
    started again (not after the owner asked to stop). A lane that ended
    because the owner asked to stop after its round is started again when
    he takes that back while another lane still works. Returns the exit
    code of every lane."""
    from modules import work_queue
    from modules.translations import t

    from modules import extra_lanes

    children = {lane: start(lane) for lane in lanes}
    restarts: dict[str, list[float]] = {lane: [] for lane in lanes}
    codes: dict[str, int] = {}
    parked: list[str] = []
    extras: list[str] = []
    stopped_once = [False]
    told: list[str] = list(lanes)

    def tell_lanes() -> None:
        # v1.0.114 (the owner): the window shows the extra lanes too
        now = list(lanes) + list(extras)
        if on_lanes is not None and now != told:
            told[:] = now
            try:
                on_lanes(now)
            except Exception:  # noqa: BLE001 - the window, never the lanes
                pass

    def step():
        """One look of the supervision: a result ends it."""
        nonlocal parked
        tell_lanes()
        if replaced():
            # v1.0.117: one helper per computer - the newer one goes on
            _tell(t("helper_replaced"))
            for child in children.values():
                try:
                    child.kill()
                except OSError:
                    pass
            return {lane: REPLACED_EXIT for lane in children}
        # v1.0.99: an extra lane while the computer has room.
        # v1.0.101 (the owner: the stop buttons count for every lane):
        # while a stop of any kind is asked no lane is added, and the
        # extra lanes there are end after their round
        # v1.0.115 (the owner, 4 November: the stop on BarWin10 took
        # so long that he closed the window - extra lanes kept coming
        # after it): once "stop now" is asked, no lane is added any more
        # ("stop after the round" can be taken back)
        stopped_once[0] = stopped_once[0] or _flag(STOP_FLAG).exists()
        # v1.0.147: a new version seen - no extra lanes, those there end
        stopping = stopped_once[0] or _flag(FINISH_FLAG).exists() or \
            _flag(STOP_FLAG).exists() or _stop_before_set() or \
            _flag(UPDATE_SEEN).exists()
        if stopping:
            for lane in extras:
                _flag(extra_lanes.STOP_FLAG.format(lane=lane)).write_text(
                    "1", encoding="utf-8")
        if grow is not None and not stopping:
            step = grow(len(extras))
            if step > 0:
                number = 1
                while extra_lanes.name(number) in extras:
                    number += 1
                lane = extra_lanes.name(number)
                _flag(extra_lanes.STOP_FLAG.format(lane=lane)).unlink(
                    missing_ok=True)
                extras.append(lane)
                restarts[lane] = []
                children[lane] = start(lane)
                _tell(t("helper_extra_lane_on").format(lane=lane))
            elif step < 0 and extras:
                lane = extras[-1]
                _flag(extra_lanes.STOP_FLAG.format(lane=lane)).write_text(
                    "1", encoding="utf-8")
                # v1.0.100 (the owner): a lane that stops is not
                # announced - only written down
                import logging

                logging.getLogger("helper").debug(
                    t("helper_extra_lane_off").format(lane=lane))
        if parked and not _flag(FINISH_FLAG).exists() and \
                not _flag(STOP_FLAG).exists():
            for lane in parked:
                codes.pop(lane, None)
                children[lane] = start(lane)
            parked = []
        for lane, child in list(children.items()):
            code = child.poll()
            if code is None:
                continue
            del children[lane]
            if extra_lanes.is_extra(lane):
                # v1.0.99: an extra lane that ends is not started again
                if lane in extras:
                    extras.remove(lane)
                _flag(extra_lanes.STOP_FLAG.format(lane=lane)).unlink(
                    missing_ok=True)
                codes[lane] = code
                continue
            if code == 0 and _flag(FINISH_FLAG).exists() and \
                    not _flag(STOP_FLAG).exists():
                parked.append(lane)
                codes[lane] = code
                continue
            if code in (0, work_queue.UPDATE_EXIT, SWITCH_EXIT) or \
                    _flag(FINISH_FLAG).exists() or \
                    _flag(STOP_FLAG).exists():
                codes[lane] = code
                continue
            now = time.monotonic()
            recent = [moment for moment in restarts[lane]
                      if now - moment < _RESTART_WINDOW_S]
            if len(recent) >= _MAX_RESTARTS:
                _tell(t("helper_lane_gave_up").format(lane=lane))
                codes[lane] = code
                continue
            restarts[lane] = recent + [now]
            _tell(t("helper_lane_restart").format(lane=lane, code=code))
            time.sleep(30.0)
            children[lane] = start(lane)
        return None

    last_seen = [time.time(), _awake_s()]
    try:
        while children:
            time.sleep(2.0)
            _noticed_sleep(last_seen)
            # v1.0.296 (17 December: EDE-1 stood still for eight hours -
            # the laptop's share was away for a moment, a look at it failed
            # and the supervision ended while the window stayed open): a
            # network fault is said and the next look tries again
            try:
                result = step()
            except OSError as exc:
                if not _network_fault(exc):
                    raise
                _share_blip(exc)
                continue
            if result is not None:
                return result
    except KeyboardInterrupt:
        for child in children.values():
            try:
                child.wait(timeout=60)
            except Exception:  # noqa: BLE001
                child.kill()
        if share:
            mirror_logs(HOME / "logs", central_logs(share))
        codes = {lane: 0 for lane in lanes}
    return codes


#: v1.0.296: Windows' numbers for a network place that is away for a
#: while (53 path not found on the network, 64 name gone, 67 name not
#: found, 121 timeout, 1231/1232 not reachable, 59/51 network errors).
NETWORK_FAULTS = frozenset({51, 53, 59, 64, 67, 121, 1219, 1222, 1231, 1232})
_BLIP = {"said": 0.0}


def _network_fault(exc: OSError) -> bool:
    """A share that is away for a moment (not a file the helper got
    wrong)."""
    if getattr(exc, "winerror", None) in NETWORK_FAULTS:
        return True
    name = str(getattr(exc, "filename", "") or "")
    return name.startswith("\\\\") and not isinstance(
        exc, (FileNotFoundError, PermissionError, FileExistsError))


#: v1.0.296: a look of the supervision this much later than the last
#: one means the computer slept (or stood still) in between.
SLEPT_S = 120.0


def _awake_s() -> float:
    """v1.0.312: a clock that stands still while the computer sleeps
    (Windows: the unbiased interrupt time; elsewhere the monotonic clock,
    which leaves a suspend out on Linux)."""
    if sys.platform == "win32":
        try:
            import ctypes

            value = ctypes.c_ulonglong(0)
            if ctypes.windll.kernel32.QueryUnbiasedInterruptTime(
                    ctypes.byref(value)):
                return value.value / 1e7
        except Exception:  # noqa: BLE001 - the monotonic clock then
            pass
    return time.monotonic()


def _noticed_sleep(last_seen: list, now: float | None = None,
                   awake: float | None = None) -> bool:
    """v1.0.296 (the owner: EDE-1 falls asleep although "keep awake" is
    on): a gap in the supervision is written down, with whether keep
    awake was on - so it can be seen when and how long.

    v1.0.312 (the owner, 23 December: the message on helpers that never
    slept): only the part of the gap the computer was asleep counts - a
    supervision that was busy for a while is no sleep."""
    now = time.time() if now is None else now
    awake = _awake_s() if awake is None else awake
    if len(last_seen) < 2:
        last_seen[:] = [last_seen[0] if last_seen else now, awake]
    gap = now - last_seen[0]
    asleep = gap - (awake - last_seen[1])
    last_seen[:] = [now, awake]
    if gap < SLEPT_S or asleep < SLEPT_S:
        return False
    _tell(_text("helper_slept").format(
        since=time.strftime("%H:%M", time.localtime(now - gap)),
        minutes=round(asleep / 60),
        awake=_text("yes" if _flag("keep_awake.flag").exists() else "no")))
    return True


def _share_blip(exc: OSError) -> None:
    """Said once a minute at most; the supervision looks again."""
    import logging

    now = time.monotonic()
    if now - _BLIP["said"] >= 60.0:
        _BLIP["said"] = now
        _tell(_text("helper_share_blip"))
        logging.getLogger("helper").debug("%s", exc)
    time.sleep(10.0)


#: v1.0.23: where :func:`_tell` puts its lines when the helper has a window.
_SINK = None


def _text(key: str) -> str:
    """A log text in the helper's language (v1.0.28, B659)."""
    from modules.translations import t

    return t(key)


def _tell(text: str) -> None:
    """A line in the window (or the console) and in the log."""
    import logging

    if _SINK is not None:
        _SINK(text)
    else:
        print(text, flush=True)
    logging.getLogger("helper").debug(text)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
