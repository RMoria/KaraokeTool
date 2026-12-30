"""v1.0.230: E.18 on Pav - a small language model on the graphics card
(llama.cpp, a 4-bit model of a few GB), measured on pairs of a text read
from a karaoke disc and lyrics: is it the same song, and which language.
Sent as the source of a task (:mod:`modules.helper_script`); the pairs
come in ``KT_TRIAL`` (a file). Everything it fetches lies in one folder
and goes when it ends (the owner: what a script makes on a helper, it
clears up itself). Prints ``RESULT`` + JSON on its last line."""
import argparse
import difflib
import json
import os
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

RELEASES = ("https://api.github.com/repos/ggml-org/llama.cpp/releases"
            "?per_page=30")
#: v1.0.236 (the owner, 7 December: "Ja probeer 7B" - the 3B model gave
#: no gain): the model by name; a 7B at 4 bits (4.7 GB) does not fit the
#: card's 4 GB whole, so part of its layers stay on the processor
#: (:data:`LAYERS`, tried from the most down).
MODELS = {
    "7b": ("https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF/"
           "resolve/main/Qwen2.5-7B-Instruct-Q4_K_M.gguf",
           ("99", "22", "18", "14")),
    # v1.0.253 (the owner: a computer with a bigger card takes a better
    # model): the same family, larger
    "14b": ("https://huggingface.co/bartowski/Qwen2.5-14B-Instruct-GGUF/"
            "resolve/main/Qwen2.5-14B-Instruct-Q4_K_M.gguf",
            ("99", "40", "32", "24")),
    "32b": ("https://huggingface.co/bartowski/Qwen2.5-32B-Instruct-GGUF/"
            "resolve/main/Qwen2.5-32B-Instruct-Q4_K_M.gguf",
            ("99", "56", "48", "40")),
    # v1.0.295 (the owner, 17 December: tests for everything new - E.26):
    # Qwen3.5, the 9B and the mixture of experts with 3B
    # at work of 35B; asked for by name only. ``hf:`` names repositories:
    # the 4-bit file (Q4_K_M) is looked up there when it is fetched.
    "q35-9b": ("hf:unsloth/Qwen3.5-9B-GGUF|bartowski/Qwen_Qwen3.5-9B-GGUF",
               ("99", "24", "16", "8")),
    "q35-35b": ("hf:unsloth/Qwen3.5-35B-A3B-GGUF|"
                "bartowski/Qwen_Qwen3.5-35B-A3B-GGUF",
                ("99", "16", "8", "0")),
    # v1.0.310 (the owner, 22 December: the newer Qwen models, E.31):
    # Qwen3.6 35B-A3B (April 2026) in 4 bits, Qwen4 35B-A3B (December
    # 2026) in 3 bits (Unsloth's UD-Q3_K_XL, in two parts: 31 GB)
    "q36-35b": ("hf:unsloth/Qwen3.6-35B-A3B-GGUF|"
                "bartowski/Qwen_Qwen3.6-35B-A3B-GGUF",
                ("99", "16", "8", "0")),
    "q4-35b": ("hf:unsloth/Qwen4-35B-A3B-GGUF#ud-q3_k_xl",
               ("99", "12", "6", "0")),
}
#: v1.0.351: the model of this run, kept with each of its answers.
ASKED = {"model": ""}
#: What each model takes on the card (GB), to choose and to see room left.
MODEL_GB = {"7b": 4.7, "14b": 9.0, "32b": 19.9, "q35-9b": 5.7,
            "q35-35b": 21.0, "q36-35b": 22.1, "q4-35b": 30.9}
#: v1.0.302: memory a model needs free before it starts (GB).
NEEDS_FREE_GB = {"q35-35b": 8.0, "q36-35b": 8.0, "q4-35b": 14.0}
#: v1.0.310: a model of a new build of the model (Qwen4) needs llama.cpp
#: fetched after this day (the one kept is renewed first).
LLAMA_AFTER = {"q4-35b": "2026-12-10"}
#: The models that think before they answer unless told not to.
THINKING = ("q35", "q36", "q4-")


#: v1.0.317 (the owner, 24 December: on Pav the 35B model may use its
#: elbows): the program keeps Pav for it alone; the rounds still there
#: are given this long to end and free their memory.
ROOM_WAIT_S = 900.0
ROOM_LOOK_S = 15.0


def room_for(name: str, wait_s: float = ROOM_WAIT_S,
             look_s: float = ROOM_LOOK_S, sleep=time.sleep) -> bool:
    """Enough memory free for ``name`` - at once, or once the rounds
    beside it ended (at most ``wait_s``)."""
    need = NEEDS_FREE_GB.get(name, 0.0)
    began = time.monotonic()
    while free_gb() < need:
        if time.monotonic() - began >= wait_s:
            return False
        phase(_t("llm_phase_room").format(free=round(free_gb(), 1),
                                          need=need))
        sleep(look_s)
    return True


def free_gb() -> float:
    """The memory free on this computer now (GB; large when unknown)."""
    try:
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = Status()
        status.dwLength = ctypes.sizeof(status)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.ullAvailPhys / 2 ** 30
    except Exception:  # noqa: BLE001 - not Windows: not known
        return 999.0


#: v1.0.295: Qwen3.5 thinks before it answers unless told not to.
NO_THINK = {"on": False}


def resolve(url: str) -> str:
    """A ``hf:`` name (repositories, ``|`` between them): the URL of the
    first 4-bit GGUF file in one piece found there."""
    return resolve_all(url)[0]


def resolve_all(url: str) -> list[str]:
    """v1.0.310: every file of the model: one, or the parts of a model in
    pieces (``-00001-of-00002``), first part first. ``#quant`` after the
    name: that quantisation (else Q4_K_M)."""
    if not url.startswith("hf:"):
        return [url]
    names_part, _, quant = url[3:].partition("#")
    quant = (quant or "q4_k_m").lower()
    for repo in names_part.split("|"):
        request = urllib.request.Request(
            f"https://huggingface.co/api/models/{repo}",
            headers={"User-Agent": "KaraokeTool"})
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                found = json.loads(answer.read().decode("utf-8"))
        except (OSError, ValueError):
            continue
        names = sorted(str(item.get("rfilename") or "")
                       for item in found.get("siblings") or [])
        picked = pick_files(names, quant)
        if picked:
            return [f"https://huggingface.co/{repo}/resolve/main/{name}"
                    for name in picked]
    raise RuntimeError("no model file found in " + url[3:])


def pick_files(names: list[str], quant: str) -> list[str]:
    """The GGUF files of ``quant``: one in one piece first, else all parts
    of one model in pieces (never the vision or MTP files)."""
    fitting = [name for name in sorted(names)
               if name.lower().endswith(".gguf") and
               quant in name.lower().rsplit("/", 1)[-1] and
               not any(skip in name.lower().rsplit("/", 1)[-1]
                       for skip in ("mmproj", "mtp-"))]
    whole = [name for name in fitting if "-of-" not in name.lower()]
    if whole:
        return whole[:1]
    parts = [name for name in fitting
             if re.search(r"-0*1-of-\d+\.gguf$", name.lower())]
    if not parts:
        return []
    stem = re.sub(r"-0*1-of-\d+\.gguf$", "", parts[0], flags=re.I)
    return [name for name in fitting if name.startswith(stem + "-")]
#: v1.0.253: questions at once when the card has room beside the model
#: (more slots of llama-server, the parts asked side by side).
SLOTS = {"n": 1}


def card_gb() -> float:
    from modules import proc

    try:
        said = proc.run(["nvidia-smi", "--query-gpu=memory.total",
                         "--format=csv,noheader,nounits"], timeout=20,
                        check=False).stdout
        return max(float(x) for x in said.split()) / 1024.0
    except Exception:  # noqa: BLE001 - no card known
        return 0.0


def choose_model(asked: str, gb: float) -> str:
    """``auto``: the largest model the card carries whole, else the
    smallest, part of it on the processor."""
    if asked in MODELS:
        return asked
    fitting = [name for name in ("32b", "14b", "7b")
               if MODEL_GB[name] + 1.0 <= gb]
    return fitting[0] if fitting else "7b"


def slots_for(model: str, gb: float) -> int:
    room = gb - MODEL_GB.get(model, 99.0) - 1.0
    return max(1, min(4, 1 + int(room // 1.5))) if room > 1.5 else 1


def side_by_side(work, items: list) -> list:
    """``work(item)`` for every item, as many at once as there are slots,
    the answers in the order of the items."""
    if SLOTS["n"] <= 1 or len(items) < 2:
        return [work(item) for item in items]
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(SLOTS["n"]) as pool:
        return list(pool.map(work, items))


PORT = 8791
#: v1.0.326 (24 December, five times "the model did not start" after
#: exactly five minutes: since the models lie on the storage's disk, 21 GB
#: take longer than that when it is busy): as long as the server lives and
#: loads it is waited for, at most this long.
START_WAIT_S = 1500.0
#: So many questions in a row without an answer: the model is gone.
SILENT_MOST = 3
SILENT = {"n": 0}


class ModelGone(RuntimeError):
    pass


def wait_up(server, said: list, wait_s: float = START_WAIT_S,
            sleep=time.sleep) -> bool:
    """Until the model answers; ``False`` when its server ended or the
    time is over."""
    began = time.monotonic()
    told = began
    while time.monotonic() - began < wait_s:
        if server.poll() is not None:
            return False                    # it did not fit: fewer
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health",
                                   timeout=5)
            return True
        except OSError:
            sleep(2)
        if time.monotonic() - told >= 60:
            told = time.monotonic()
            phase(_t("llm_phase_start"))
    said.append(f"not ready after {round(wait_s / 60)} min")
    return False


#: v1.0.238: a folder of its own per run, inside this one (7 December: a
#: second run emptied the folder the first one still used).
BASE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / \
    "KaraokeToolHelper" / "llm_trial"
WORK = BASE / f"run_{os.getpid()}"
WORD = re.compile(r"[^\W\d_]+")


def _t(key: str) -> str:
    from modules.translations import t

    return t(key)


def phase(text: str) -> None:
    """v1.0.249: what is being done, for the helper's window."""
    where = os.environ.get("KT_PHASE")
    if not where:
        return
    try:
        Path(where).write_text(json.dumps({"text": text, "at": time.time()}),
                               encoding="utf-8")
    except OSError:
        pass


def fetch(url: str, target: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "KaraokeTool"})
    with urllib.request.urlopen(request, timeout=120) as answer:
        # v1.0.332 (the owner, 25 December: look whether there is disk
        # space enough for a new model, else refuse)
        from modules import disk

        size = float(answer.headers.get("Content-Length") or 0)
        disk.check(target.parent, size / 1024 ** 3, target.stem,
                   margin=disk.MODEL_MARGIN_GB)
        with target.open("wb") as out:
            shutil.copyfileobj(answer, out, 4 * 1024 * 1024)


#: v1.0.252 (the owner, 8 December: "kan llama.cpp niet worden gecached?"
#: - every round of C.16 fetched it and the model of 4.5 GB again): kept
#: beside the helper, llama.cpp renewed once a week; the helper takes it
#: away after 30 days unused.
CACHE = BASE.parent / "llm_cache"
LLAMA_RENEW_S = 7 * 86400.0
#: v1.0.329: a model that does not fit the memory (16 GB) is read from the
#: disk while it works: from this size on the fast one. v1.0.344 (28
#: December: the storage's disk stood still a quarter of an hour, and the
#: 9B model with it): that one too.
FAST_FROM_GB = 5


def models_on_storage() -> Path:
    """v1.0.312 (the owner, 23 December: the models fill C: on Pav): on
    the computer of the storage the models are kept on its own disk, what
    was kept on C: moved there once (:mod:`modules.storage_disk`)."""
    global CACHE
    from modules import storage_disk

    home = storage_disk.models_home()
    if home is None:
        return CACHE
    new = home / "llm_cache"
    if CACHE != new:
        if CACHE.is_dir():
            phase(_t("llm_phase_models_move"))
            storage_disk.move_into(CACHE, new)
        CACHE = new
    return CACHE


#: v1.0.268 (the owner, 11 December: the model on the processor of a
#: computer with 10 GB or more and no card for it, in batches of about an
#: hour): the build for the processor, the threads it takes.
CPU = {"on": False}


def cpu_threads() -> int:
    return max(1, (os.cpu_count() or 2) - 1)


def cached_llama(after: float = 0.0) -> tuple[Path, bool]:
    """``(llama-server.exe, came from the cache)``; v1.0.310: one fetched
    before ``after`` is renewed first."""
    folder = CACHE / ("llama_cpu" if CPU["on"] else "llama")
    stamp = folder / "fetched.json"
    exe = next(folder.rglob("llama-server.exe"), None) \
        if folder.is_dir() else None
    try:
        fetched = float(json.loads(stamp.read_text(encoding="utf-8"))
                        .get("at") or 0)
    except (OSError, ValueError, AttributeError):
        fetched = 0.0
    if exe is not None and time.time() - fetched < LLAMA_RENEW_S and \
            fetched >= after:
        return exe, True
    try:
        llama()                              # into WORK/llama
    except Exception:  # noqa: BLE001 - the one kept still does
        if exe is not None:
            return exe, True
        raise
    shutil.rmtree(folder, ignore_errors=True)
    folder.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(WORK / "llama"), str(folder))
    stamp.write_text(json.dumps({"at": time.time()}), encoding="utf-8")
    return next(folder.rglob("llama-server.exe")), False


def cached_models(urls: list[str]) -> tuple[Path, bool]:
    """v1.0.310: every part of the model kept; ``(the first part, all came
    from the cache)`` - llama.cpp finds the other parts beside it."""
    found = [cached_model(url) for url in urls]
    return found[0][0], all(cached for _path, cached in found)


#: The models of the listeners that made room for this one.
MOVED: list = []


#: A model fetched by half is left for the next try this long.
HALF_KEPT_S = 2 * 86400.0


def _half_fetched(wanted: Path) -> None:
    """v1.0.344 (10 GB of a model nobody asks for any more stood on Pav
    for five days): what was left half fetched goes."""
    for part in CACHE.glob("*.part"):
        try:
            if part != wanted.with_suffix(".part") and \
                    time.time() - part.stat().st_mtime > HALF_KEPT_S:
                part.unlink()
        except OSError:
            continue


#: The models of this run that were not what their source has.
DAMAGED: list = []


def _whole(path: Path, url: str) -> bool:
    """v1.0.351 (29 December: the 9B model on Pav had the right size and
    other contents, and answered nonsense for weeks): the checksum of its
    source, looked at once for a file as it stands there; away when it is
    another. No checksum to be had: used, looked at the next time."""
    from modules import checked_fetch

    meta = path.with_suffix(".json")
    try:
        known = json.loads(meta.read_text(encoding="utf-8"))
        stands = path.stat().st_mtime
        if known.get("sha256") and known.get("at") == stands:
            return True
    except (OSError, ValueError, AttributeError):
        return False
    want = checked_fetch.hub_sha(url)
    if not want:
        return True
    phase(_t("llm_phase_checksum"))
    if checked_fetch.sha_of(path) == want:
        meta.write_text(json.dumps(dict(known, sha256=want, at=stands)),
                        encoding="utf-8")
        return True
    DAMAGED.append(path.name)
    path.unlink()
    meta.unlink(missing_ok=True)
    return False


def look_again(path: Path) -> None:
    """The checksum of a model is looked at once more the next time."""
    meta = path.with_suffix(".json")
    try:
        known = json.loads(meta.read_text(encoding="utf-8"))
        known.pop("sha256", None)
        meta.write_text(json.dumps(known), encoding="utf-8")
    except (OSError, ValueError, AttributeError):
        pass


def cached_model(url: str) -> tuple[Path, bool]:
    """``(the model, came from the cache)``: kept whole (its size as it was
    fetched), else fetched again."""
    from modules import storage_disk

    path = CACHE / url.rsplit("/", 1)[-1]
    _half_fetched(path)
    # v1.0.329: a big model stands on the fast disk
    places = [path]
    if storage_disk.storage_here():
        places[0:0] = [home / CACHE.name / path.name
                       for home in storage_disk.fast_homes()]
    for place in places:
        try:
            size = int(json.loads(place.with_suffix(".json").read_text(
                encoding="utf-8"))["size"])
            if place.stat().st_size == size and _whole(place, url):
                if place != places[0] and size >= FAST_FROM_GB * 1024 ** 3:
                    phase(_t("llm_phase_models_move"))
                    MOVED[:] = storage_disk.make_room(size)
                    place = storage_disk.to_fast(place, size)
                    if not _whole(place, url):
                        continue
                return place, True
        except (OSError, ValueError, KeyError, TypeError):
            continue
    meta = path.with_suffix(".json")
    CACHE.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    for _attempt in range(2):
        fetch(url, part)
        part.replace(path)
        meta.write_text(json.dumps({"size": path.stat().st_size}),
                        encoding="utf-8")
        if _whole(path, url):
            return path, False
    raise RuntimeError(_t("err_fetch_damaged").format(name=path.name))


def llama() -> Path:
    # v1.0.234 (E.18 of 7 December: the newest release held only
    # "nightly-tag.txt"): the newest release that has the builds
    from modules import checked_fetch

    request = urllib.request.Request(RELEASES,
                                     headers={"User-Agent": "KaraokeTool"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        releases = json.loads(answer.read().decode("utf-8"))
    names, sums = {}, {}
    for release in releases if isinstance(releases, list) else [releases]:
        sums = {asset["name"]: str(asset.get("digest") or "")
                for asset in release.get("assets") or []}
        names = {asset["name"]: asset["browser_download_url"]
                 for asset in release.get("assets") or []}
        if any("win" in name.lower() and "cu" in name.lower()
               for name in names):
            break
    # v1.0.232 (E.18 of 4 December: the names were not what was looked
    # for - "...-bin-win-cuda-cu12.4-x64.zip", "cudart-llama-bin-win-cu12.4
    # -x64.zip"): any CUDA 12 build for Windows x64
    def cuda12(name: str) -> bool:
        low = name.lower()
        if CPU["on"]:
            # v1.0.268: the build for the processor ("...-bin-win-cpu-x64")
            return low.endswith(".zip") and "win" in low and \
                "x64" in low and ("cpu" in low or "avx2" in low) and \
                "cudart" not in low
        return low.endswith(".zip") and "win" in low and "x64" in low \
            and re.search(r"cu(da-?)?(cu)?12", low) is not None
    main = sorted(name for name in names if cuda12(name)
                  and "cudart" not in name.lower())
    runtime = sorted(name for name in names if cuda12(name)
                     and name.lower().startswith("cudart"))
    if CPU["on"]:
        runtime = []
    if not main:
        raise RuntimeError("no build of llama.cpp for Windows among: "
                           + ", ".join(sorted(names))[:400])
    folder = WORK / "llama"
    folder.mkdir(parents=True, exist_ok=True)
    for name in main[-1:] + runtime[-1:]:
        zipped = WORK / name
        fetch(names[name], zipped)
        # v1.0.351: as GitHub has it
        kind, _colon, want = sums.get(name, "").partition(":")
        if kind == "sha256" and checked_fetch.sha_of(zipped) != want:
            zipped.unlink()
            raise RuntimeError(_t("err_fetch_damaged").format(name=name))
        with zipfile.ZipFile(zipped) as archive:
            archive.extractall(folder)
        zipped.unlink()
    return next(folder.rglob("llama-server.exe"))


def ask(messages: list, most: int = 4, lower: bool = True,
        wait_s: float = 300.0) -> tuple[str, float]:
    asked = {"messages": messages, "max_tokens": most, "temperature": 0}
    if NO_THINK["on"]:
        asked["chat_template_kwargs"] = {"enable_thinking": False}
    body = json.dumps(asked).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/v1/chat/completions", data=body,
        headers={"Content-Type": "application/json"})
    began = time.perf_counter()
    if SILENT["n"] >= SILENT_MOST:
        raise ModelGone("the model no longer answers")
    try:
        with urllib.request.urlopen(request, timeout=wait_s) as answer:
            found = json.loads(answer.read().decode("utf-8"))
    except OSError:
        SILENT["n"] += 1
        raise
    SILENT["n"] = 0
    reply = found["choices"][0]["message"]["content"] or ""
    reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.S).strip()
    return (reply.lower() if lower else reply,
            time.perf_counter() - began)


def overlap(read: str, lyric: str) -> float:
    words = [word.lower() for word in WORD.findall(read)]
    known = {word.lower() for word in WORD.findall(lyric)}
    return sum(word in known for word in words) / len(words) if words else 0.0


def gpu() -> str:
    from modules import proc

    try:
        return proc.run(["nvidia-smi", "--query-gpu=memory.used,"
                         "temperature.gpu,utilization.gpu",
                         "--format=csv,noheader"], timeout=20,
                        check=False).stdout.strip()
    except Exception:  # noqa: BLE001 - only a figure
        return ""


# v1.0.265: the problem words and line breaks left E.18 (E.23 measures
# words; E.18 keeps same song and language).
def _plain(word: str) -> str:
    return "".join(WORD.findall(str(word))).lower()


# ---------------------------------------------------------------------------
# v1.0.242: E.20 - what else the model can do (the owner, 7 December: test
# the model on all that was proposed). Each part gets its items with the
# truth, answers per item kept to look at.
# ---------------------------------------------------------------------------

def _yes(reply: str) -> bool:
    return reply.strip().lower().startswith(("yes", "ja"))


def _numbers(reply: str) -> set:
    found = set()
    for low, high in re.findall(r"(\d+)\s*(?:-|to)\s*(\d+)", reply):
        found.update(range(int(low), int(high) + 1))
    reply = re.sub(r"\d+\s*(?:-|to)\s*\d+", " ", reply)
    found.update(int(n) for n in re.findall(r"\d+", reply))
    return found


def _timed(part: str, items: list, judge) -> dict:
    """``judge(item) -> (right or None, what it said)`` per item."""
    right = asked = 0
    times = []
    each = []
    for number, item in enumerate(items, 1):
        if number % 10 == 1:
            phase(f"{part} {number}/{len(items)}")
        began = time.perf_counter()
        try:
            ok, said = judge(item)
        except Exception as exc:  # noqa: BLE001 - one item, not the part
            ok, said = False, f"error: {exc}"[:200]
        times.append(time.perf_counter() - began)
        if ok is not None:
            asked += 1
            right += bool(ok)
        each.append([item.get("id", ""), ok, said[:200]])
    return {f"{part}_asked": asked, f"{part}_right": right,
            f"{part}_s": round(sum(times) / len(times), 2) if times
            else None, f"{part}_each": each}


def part_belongs(item: dict):
    reply, _ = ask([
        {"role": "system", "content":
         "You check lyrics found on the internet. Answer only yes or no."},
        {"role": "user", "content":
         f"Song: {item['artist']} - {item['title']}\n\nLyrics found:\n"
         f"{' '.join(item['lyric'].split()[:200])}\n\n"
         "Are these the lyrics of this song?"}])
    return _yes(reply) == item["same"], reply


def part_language(item: dict):
    reply, _ = ask([
        {"role": "system", "content":
         "Answer only with the two-letter ISO 639-1 code."},
        {"role": "user", "content":
         f"Song: {item['artist']} - {item['title']}\nIts words: "
         f"{item['text']}\nIn which language is this song sung? Leave out "
         "sounds that are no words (la la, oya lele). Sung in more than one "
         "language: the one most of it is in."}], 6)
    # v1.0.351 (29 December: the first two letters of nonsense became
    # languages, "olandstal" "ol"): the whole answer, the program knows
    # which codes there are
    code = reply.strip().strip(".\"'`")
    truth = item.get("truth") or ""
    return (code == truth if truth else None), code


def part_artists(item: dict):
    reply, _ = ask([
        {"role": "system", "content":
         "You know music artists. Answer only yes or no."},
        {"role": "user", "content":
         f"Artist names in a karaoke list: \"{item['a']}\" and "
         f"\"{item['b']}\". Is the first a misspelling of the second "
         "(the same artist)?"}])
    return _yes(reply) == item.get("same", True), reply


def part_turned(item: dict):
    reply, _ = ask([
        {"role": "system", "content":
         "You know songs and artists. Answer only yes or no."},
        {"role": "user", "content":
         f"A karaoke file is named \"{item['name']}\". It should be "
         "\"Artist - Title\". Is it turned round (title first, artist "
         "second)?"}])
    return _yes(reply) == item["turned"], reply


def _numbered(lines: list) -> str:
    return "\n".join(f"{n}: {line}" for n, line in enumerate(lines, 1))


def part_junk(item: dict):
    reply, _ = ask([
        {"role": "system", "content":
         "You clean song lyrics found on the internet. Answer only with "
         "the numbers of the lines that are not part of the sung text "
         "(adverts, credits, chords, site texts), separated by commas, "
         "or 'none'."},
        {"role": "user", "content": _numbered(item["lines"])}], 30)
    got = _numbers(reply)
    return got == set(item["junk"]), reply


def part_chorus(item: dict):
    reply, _ = ask([
        {"role": "system", "content":
         "You write out song lyrics. Answer only with the line numbers "
         "that are repeated where the text says to repeat the chorus, "
         "as 'from-to'."},
        {"role": "user", "content": _numbered(item["lines"]) +
         f"\n\nLine {item['at']} says to repeat the chorus. Which lines "
         "are the chorus?"}], 12)
    got = _numbers(reply)
    return got == set(range(item["first"], item["last"] + 1)), reply


def part_title(item: dict):
    reply, _ = ask([
        {"role": "system", "content":
         "You clean song titles of karaoke files. Answer only with the "
         "title of the song, without karaoke words, disc numbers, versions "
         "or the artist."},
        {"role": "user", "content":
         f"Artist: {item['artist']}\nAs given: {item['given']}"}], 20)
    got = re.sub(r"[^\w]+", " ", reply.strip().strip('"')).lower().strip()
    truth = item.get("truth")
    return (got == truth if truth else None), reply


def part_hearing(item: dict):
    choices = item["choices"]
    reply, _ = ask([
        {"role": "system", "content":
         "You write down what is sung. Answer only with one of the words "
         "given."},
        {"role": "user", "content":
         f"Language: {item.get('language') or 'unknown'}\nLines before:\n"
         + "\n".join(item.get("before") or []) +
         f"\n\nThe line, [?] is a word heard: {' '.join(item['line'])}\n"
         f"It sounded like one of: {', '.join(choices)}\nWhich word?"}], 8)
    got = _plain(reply.split()[0] if reply.split() else "")
    return got == _plain(item["truth"]), got


PARTS = {"belongs": part_belongs, "language": part_language,
         "doubt_language": part_language, "artists": part_artists,
         "turned": part_turned, "junk": part_junk, "chorus": part_chorus,
         "titles": part_title, "real_titles": part_title,
         "hearing": part_hearing}


#: v1.0.321: of what another listener heard, at most this much.
OTHER_CHARS = 3500
#: v1.0.321: the room for a whole song heard by seven (tokens).
SONG_CONTEXT = 16384


#: v1.0.329 (25 December: 35B gave nothing after 36 minutes, 9B one line
#: for 42): a song in pieces of this many numbered lines.
PIECE_LINES = 10
_NUMBERED = re.compile(r"^\s*(\d+)\s*[.):\-]\s*(.*\S)\s*$")


def numbered_reply(reply: str, lines: list, first: int) -> list | None:
    """The lines of a piece as the model wrote them, by their numbers (or,
    without numbers, as many lines as were asked); a line it left out
    stays as it was heard. None: no answer."""
    out = list(lines)
    rows = [row.strip() for row in str(reply).splitlines() if row.strip()]
    if not any(_NUMBERED.match(row) for row in rows):
        return rows if len(rows) == len(lines) else None
    for row in rows:
        found = _NUMBERED.match(row)
        if found and 0 <= int(found.group(1)) - first < len(out):
            out[int(found.group(1)) - first] = found.group(2)
    return out


def _part_of(text: str, start: float, end: float) -> str:
    """The words of ``text`` around that part of the song."""
    words = str(text).split()
    return " ".join(words[max(0, int(len(words) * (start - 0.08))):
                          int(len(words) * (end + 0.08)) + 1])


def song_text(item: dict) -> str:
    """v1.0.313 (K.16, the owner: a song with priority, its text heard and
    then put right by the large model - errors may stay): the lines as
    heard, the misheard words written right, one line out for one in;
    v1.0.329: piece by piece, each line by its number."""
    lines = [str(line) for line in item.get("lines") or []][:200]
    # v1.0.321 (the owner, 24 December, a hint: the title is in the lyrics
    # too; and every listener errs elsewhere): what each of them heard,
    # and the title as words that are sung
    title = str(item.get("title") or "").strip()
    others = [(str(name), str(text)) for name, text in
              (item.get("heard") or {}).items() if str(text).strip()]
    hint = (f" The title of the song, \"{title}\", is sung in it, most "
            "likely in the chorus: where the lines have something that "
            "sounds like it, write the words of the title.") if title else ""
    more = (" Below them stands what other recognisers heard around the "
            "same place; each makes other mistakes. Use them to find the "
            "words that were sung: what several heard alike, or what makes "
            "sense there.") if others else ""
    # v1.0.335 (E.32): what the lines say more than their words (which were
    # heard with doubt)
    extra = str(item.get("extra") or "")
    out, answered, wrong, last = [], 0, None, ""
    for at in range(0, len(lines), PIECE_LINES):
        piece = lines[at:at + PIECE_LINES]
        told = "\n".join(f"{at + n + 1}. {line}"
                         for n, line in enumerate(piece))
        for name, text in others:
            told += f"\n\nHeard by {name}:\n" + _part_of(
                text, at / len(lines), (at + len(piece)) / len(lines)
            )[:OTHER_CHARS]
        try:
            reply, _ = ask([
                {"role": "system", "content":
                 "You write down sung lyrics. The numbered lines below were "
                 "heard by speech recognition from a song (often Dutch or a "
                 "Dutch dialect, carnival). Correct words that were clearly "
                 "misheard, so that each line reads as the singer sang it. "
                 "Keep the language and the dialect, keep every line with "
                 "its number, add nothing and leave nothing out."
                 + more + hint + extra +
                 " Answer only with the numbered lines."},
                {"role": "user", "content":
                 f"Song: {item.get('name') or ''}\n\n" + told}],
                40 + 40 * len(piece), lower=False, wait_s=900.0)
        except ModelGone:
            raise
        except Exception as exc:  # noqa: BLE001 - this piece as heard
            wrong = exc
            out += piece
            continue
        got = numbered_reply(reply, piece, at + 1)
        last = f"{len(reply)} letters in {len(reply.splitlines())} lines " \
            f"for {len(piece)}" if got is None else last
        answered += got is not None
        out += piece if got is None else got
    if lines and not answered:
        raise RuntimeError(f"no piece answered: "
                           f"{wrong or last or 'no lines'}")
    return "\n".join(out)


def priority_asks(task: dict, now: float | None = None) -> bool:
    """v1.0.321: does a song of priority wait (the program's file beside
    the open words, with the moment it ends)?"""
    if not task.get("priority"):
        return False
    try:
        found = json.loads((Path(task.get("folder") or "") /
                            task["priority"]).read_text(encoding="utf-8"))
        return float(found.get("until") or 0) > \
            (time.time() if now is None else now)
    except (OSError, ValueError, AttributeError, TypeError):
        return False


#: v1.0.337 (26 December: 24 songs of E.32 took more than the three hours
#: a script may run, and nothing of them came back): after this long no
#: next song is begun; those left are asked again.
TEXTS_S = 2.0 * 3600.0


def song_texts(songs: list) -> dict:
    """v1.0.313: :func:`song_text` of every song (K.16)."""
    if not songs:
        return {}
    out = []
    began = time.monotonic()
    for item in songs:
        if time.monotonic() - began > TEXTS_S:
            break
        phase(_t("llm_phase_song").format(
            song=item.get("name") or "")[:80])
        try:
            out.append({"id": item.get("id", ""), "text": song_text(item)})
        except Exception as exc:  # noqa: BLE001 - one song, said back
            out.append({"id": item.get("id", ""), "text": "",
                        "error": f"{type(exc).__name__}: {exc}"[:200]})
    return {"songs": out}


def more_parts(more: dict) -> dict:
    out = {}
    for part, judge in PARTS.items():
        if more.get(part):
            out.update(_timed(part, more[part], judge))
    return out


# ---------------------------------------------------------------------------
# v1.0.243: C.16 - the language model's rounds for the program (what E.20
# showed it does well): titles cleaned, the language of songs in doubt,
# misspelt artists, and a vote on the open words of the discs and videos.
# ---------------------------------------------------------------------------

#: v1.0.266 (E.23 run 3: the neutral question and the second reader
#: alike were right 46 of 46 times): C.16 asks every open word
#: neutrally (:func:`neutral_choice`); the rules of v1.0.261 went.


#: v1.0.340 (27 December: 1,811 of 14,169 answers of the large model were
#: no words at all - bits of tokens, Chinese, one syllable over and over -
#: and from the first one on every file after it): how many in a row, and
#: how often the model was started anew for it.
GARBLED = {"row": 0, "all": 0, "again": 0}
GARBLED_MOST, AGAIN_MOST = 3, 4
#: Starts the model anew (set by :func:`main`).
RESTART: list = []
_OVER_AND_OVER = re.compile(r"(.{2,8}?)\1{3,}")


def garbled(word: str, offered, line: str = "") -> bool:
    """An answer that is no word: none of those offered, and too long, one
    piece over and over, or in letters the line does not have."""
    import unicodedata

    if not word or word in [str(o) for o in offered or []]:
        return False
    if len(word) > 26 or _OVER_AND_OVER.search(word.lower()):
        return True
    seen = line + " ".join(str(o) for o in offered or [])
    for letter in word:
        if unicodedata.category(letter) in ("Cf", "Co", "Cn", "Cc"):
            return True
        if ord(letter) > 0x24F and letter.isalpha() and \
                not any(ord(other) > 0x24F and other.isalpha()
                        for other in seen):
            return True
    # v1.0.351: a word that looks neither like what was read nor like the
    # lyrics' word
    offered = [_plain(str(o)) for o in offered or [] if _plain(str(o))]
    return len(offered) > 1 and len(word) > 5 and all(
        difflib.SequenceMatcher(None, _plain(word), one).ratio() < FAR
        for one in offered)


#: v1.0.351: less alike than this a word has nothing to do with another.
FAR = 0.3


def healthy() -> bool:
    """v1.0.351: does the model answer in words at all?"""
    for word in ("karaoke", "microphone"):
        try:
            said, _spent = ask([{"role": "user", "content":
                                 "Repeat this word, nothing else: " + word}],
                               10)
        except (OSError, ValueError, KeyError, ModelGone):
            continue
        if word in said:
            return True
    return False


def start_anew() -> bool:
    """The model gives no words any more: started again, a few times a
    run. Whether it may go on."""
    if not RESTART or GARBLED["again"] >= AGAIN_MOST:
        return False
    GARBLED["again"] += 1
    GARBLED["row"] = 0
    return bool(RESTART[0]())


#: v1.0.344: one word takes seconds; three times this without an answer is
#: well within the quarter of an hour after which the helper stops a round.
WORD_WAIT_S = 120.0


def neutral_choice(item: dict) -> str:
    """v1.0.264 (E.23): the word asked without saying where each option
    comes from, in an order set by the item (no source first)."""
    options = [str(o) for o in item.get("offered") or [] if str(o).strip()]
    options = list(dict.fromkeys(options))
    if len(options) > 1 and int(str(item.get("id") or "0")[-1:] or 0) % 2:
        options.reverse()
    told = [f"The line, the word in [[ ]]: {item.get('line_marked')}"]
    if len(options) > 1:
        told.append("It is one of: " + " / ".join(options))
    else:
        told.append("It was read by OCR and may be misread.")
    # v1.0.293: lyrics of another performance may differ here
    if item.get("lyrics_other"):
        told.append("Note: one of these comes from the lyrics of another "
                    f"performance ({item['lyrics_other']}); the words of "
                    "this one may differ at this place.")
    reply, _ = ask([
        {"role": "system", "content":
         "A karaoke line was read from the screen by OCR (text "
         "recognition), which makes mistakes. Give the word of the "
         "original song in its place. Answer with that one word only."},
        {"role": "user", "content": "\n".join(told)}], 10, lower=False,
        wait_s=WORD_WAIT_S)
    word = reply.split()[0].strip("\"'.,!?;:") if reply.split() else ""
    # v1.0.352 ("side" said, "S?ide" taken): what it says, letter for
    # letter, before what only sounds the same
    same = [o for o in options if _plain(o) == _plain(word)]
    return next((o for o in same if o.lower() == word.lower()),
                next((o for o in same if "?" not in o), word))


def rules_trial(items: list) -> dict:
    """v1.0.263 (E.23): every item asked neutrally (v1.0.266: the rules
    of v1.0.261 went)."""
    if not items:
        return {}
    answers = {}
    neutral_times = []
    for number, item in enumerate(items):
        phase(_t("llm_phase_e23").format(done=number, total=len(items)))
        offered = [item.get("read")] + (
            [item["lyric"]] if item.get("lyric") else [])
        began = time.perf_counter()
        try:
            neutral = neutral_choice(dict(item, offered=offered))
        except Exception:  # noqa: BLE001 - one word, not the trial
            neutral = ""
        neutral_s = time.perf_counter() - began
        neutral_times.append(neutral_s)
        answers[str(item.get("id"))] = {
            "neutral": [neutral, round(neutral_s, 2)]}
    return {"rules_answers": answers,
            "rules_s_neutral": round(sum(neutral_times) /
                                     len(neutral_times), 2)}


#: v1.0.261: answers of before the question of now are asked again
#: (v1.0.266: 4, the neutral question).
MARKED = 4
#: v1.0.269 (the owner, 10 December: "geef c.16 een sub versie (c.16.x)"):
#: the version of the way C.16 asks; a better way raises :data:`MARKED`,
#: and every answer of before that is not settled yet is asked again.
SUBVERSION = f"C.16.{MARKED}"


def _lyric_of(word: dict) -> str:
    offered = word.get("offered") or []
    return word.get("lyrics") or (
        offered[1] if word.get("why") == "differs" and len(offered) > 1
        else "")


#: v1.0.302 (the owner, 18 December: the Qwen models together - each
#: where E.29 found it best): what is known of a word before asking.
GROUPS = ("none", "same", "differ")


#: v1.0.351: how often a word is asked that got no usable answer.
TRIES = 2


def group_of(word: dict) -> str:
    """``none``: no lyrics; ``same``: what was read is the lyrics' word;
    ``differ``: they differ."""
    read = str(word.get("read") or (word.get("offered") or [""])[0])
    lyric = _lyric_of(word)
    if not _plain(lyric):
        return "none"
    return "same" if _plain(read) == _plain(lyric) else "differ"


def _answered(path: Path, target: Path) -> bool:
    """An open file answered after it was written, by the rules of now."""
    try:
        if not target.exists() or \
                target.stat().st_mtime < path.stat().st_mtime:
            return False
    except OSError:
        return False
    return bool(_earlier(target))


def _earlier(target: Path) -> dict:
    """v1.0.268: the answers of now already given for a file: ``{"answers":
    {...}, "asked": set}`` (empty when none, or by an older question). A
    file written anew keeps them; only words not asked yet are asked (11-13
    December: 1500-1900 files a round answered, the open ones went down
    by 300 - written anew, every word was asked again)."""
    try:
        answer = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(answer, dict) or int(answer.get("v") or 0) < MARKED:
        return {}
    given = answer.get("answers") or {}
    asked = set(str(a) for a in answer.get("asked") or given)
    # v1.0.340: what was no word is asked again
    wrong = {key for key, one in given.items() if garbled(
        str((one or {}).get("choice") or ""), ())}
    given = {key: one for key, one in given.items() if key not in wrong}
    asked -= wrong
    return {"answers": given, "asked": asked,
            "tries": dict(answer.get("tries") or {}),
            "partial": bool(answer.get("partial"))}


#: v1.0.285 (the owner, 15 December: the helper's window stood at "open
#: words 0/4000" for a quarter of an hour): the open files answered, per
#: computer, as ``name: [mtime of the open file, MARKED]`` - a file
#: answered is passed without reading its answer again
INDEX = "_answered_{host}.idx"
INDEX_EVERY = 50
#: v1.0.290: how long before an empty folder is looked at again.
EMPTY_WAIT_S = 30.0


def _index_read(answered: Path, tag: str = "") -> dict:
    """Every computer's list of the answered files, together (v1.0.302:
    ``tag`` - of the groups a run asked)."""
    found: dict = {}
    try:
        lists = sorted(answered.glob(f"_answered_*{_tagged(tag)}.idx"))
        if not tag:
            lists = [path for path in lists if "~" not in path.name]
    except OSError:
        return found
    for path in lists:
        try:
            some = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(some, dict):
            found.update({key: value for key, value in some.items()
                          if isinstance(value, list) and len(value) == 2
                          and value[1] == MARKED})
    return found


def _tagged(tag: str) -> str:
    return f"~{tag}" if tag else ""


def _index_own(answered: Path, tag: str = "") -> Path:
    host = re.sub(r"\W", "_", os.environ.get("COMPUTERNAME") or "here")
    return answered / INDEX.format(host=host + _tagged(tag))


def _index_write(answered: Path, index: dict, tag: str = "") -> None:
    target = _index_own(answered, tag)
    try:
        spare = target.with_suffix(".tmp")
        spare.write_text(json.dumps(index), encoding="utf-8")
        spare.replace(target)
    except OSError:
        pass


def open_phase(task: dict, done: int, most: int) -> str:
    """v1.0.308 (the owner: the real number, what is left and the
    model): ``9B (read = lyrics) - words 371 of 2000 - 40900 files
    open``; without a label as before."""
    if not task.get("label"):
        return _t("llm_phase_open").format(done=done, most=most)
    text = _t("llm_phase_run").format(label=task["label"], done=done,
                                      most=most)
    if task.get("left") is not None:
        text += _t("llm_phase_left").format(
            left=f"{int(task['left']):,}".replace(",", "."))
    return text


#: v1.0.331: fewer words than this after so long at work is too slow (35B
#: did 1,800-2,700 in two hours and a half on the fast disk).
SLOW_AFTER_S = 1800.0
SLOW_WORDS = 100
#: The begin of the script.
BEGAN = time.monotonic()


def open_words(task: dict) -> dict:
    """A vote on the open words: every open file not answered since it was
    written, up to ``most`` words; ``answers_llm/<file>`` beside the
    others."""
    base = Path(task.get("folder") or "")
    # v1.0.253: on the computer of the storage, its own disk
    here = os.environ.get("COMPUTERNAME", "").lower()
    if task.get("local") and here and \
            here == str(task.get("storage_host") or "").lower():
        base = Path(task["local"])
    opened, answered = base / "open", base / "answers_llm"
    most = int(task.get("most") or 3000)
    # v1.0.302: only the words of these groups (empty: all of them); a
    # file is passed by this run once its words of these groups were
    # asked, and marked done for every run once all its words were
    groups = set(task.get("groups") or ()) & set(GROUPS)
    # v1.0.268: a batch on the processor stops after about an hour, and
    # takes the files from the other end (the card's task from this one)
    # v1.0.305: a batch gives way only after this long at work (the
    # model was loaded for nothing when it gave way at once)
    began = time.monotonic()
    least = float(task.get("give_way_after_s") or 0)
    # v1.0.331: C.16's limit counts from the begin of the script (loading
    # the model is part of it)
    until = (BEGAN if task.get("whole") else began) + \
        float(task["seconds"]) if task.get("seconds") else None
    counts = {"open_files": 0, "open_words": 0, "open_chosen": 0,
              "open_left": 0}

    # v1.0.244 (the owner, 8 December: KaraFun first, then the discs and
    # the rest, as many as can to 100 %): the files with the fewest open
    # words (the smallest) first
    stamps: dict = {}

    def order(path: Path):
        rank = 0 if path.name.startswith("video_") else \
            1 if path.name.startswith("cd_") else 2
        try:
            known = path.stat()
            size = known.st_size
            stamps[path.name] = round(known.st_mtime, 3)
        except OSError:
            size = 0
        return rank, size, path.name

    # v1.0.290 (15 December: the storage's USB drives drop out now and
    # then; a listing came back with half the files, then none, and C.16
    # took that for done): an empty listing is looked at again twice,
    # half a minute apart, and stays an error
    files: list = []
    for attempt in range(3):
        try:
            files = sorted(opened.glob("*.json"), key=order,
                           reverse=bool(task.get("reverse")))
            answered.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            counts["open_error"] = str(exc)[:200]
            files = []
        if files:
            counts.pop("open_error", None)
            break
        if attempt < 2:
            time.sleep(EMPTY_WAIT_S)
    if not files:
        counts.setdefault("open_error", "no open files to be read")
        return counts
    index = _index_read(answered)
    try:
        mine = {key: value for key, value in json.loads(_index_own(
            answered).read_text(encoding="utf-8")).items()
            if key in index}
    except (OSError, ValueError, AttributeError):
        mine = {}
    tag = "-".join(sorted(groups))
    group_index = _index_read(answered, tag) if groups else {}
    # v1.0.351: groups that go together now were asked each alone before
    alone = [_index_read(answered, group) for group in sorted(groups)] \
        if len(groups) > 1 else []
    try:
        group_mine = {key: value for key, value in json.loads(_index_own(
            answered, tag).read_text(encoding="utf-8")).items()
            if key in group_index} if groups else {}
    except (OSError, ValueError, AttributeError):
        group_mine = {}
    looked = 0
    asking = [0.0]

    def done_before(path: Path, target: Path) -> bool:
        stamp = stamps.get(path.name)
        if stamp is not None and (index.get(path.name) or [None])[0] == \
                stamp:
            return True
        if groups and stamp is not None and \
                (group_index.get(path.name) or [None])[0] == stamp:
            return True
        if alone and stamp is not None and all(
                (one.get(path.name) or [None])[0] == stamp for one in alone):
            return True
        if not groups and _answered(path, target) and \
                not _earlier(target).get("partial"):
            if stamp is not None:
                index[path.name] = mine[path.name] = [stamp, MARKED]
            return True
        return False

    for path in files:
        looked += 1
        if looked % 500 == 0:
            # v1.0.285: also while passing the files answered before
            phase(_t("llm_phase_looked").format(
                looked=looked, files=len(files), done=counts["open_words"],
                most=most))
            _index_write(answered, mine)
        target = answered / path.name
        if until is not None and time.monotonic() > until:
            most = counts["open_words"]
        # v1.0.331: a model that reads itself from a slow disk all the time
        # does nothing for hours; the next one goes on
        if task.get("whole") and not counts.get("too_slow") and \
                asking[0] > SLOW_AFTER_S and \
                counts["open_words"] < SLOW_WORDS:
            most = counts["open_words"]
            counts["too_slow"] = True
        # v1.0.291: a batch on a processor gives way to other work
        if task.get("give_way") and counts["open_words"] < most and \
                looked % 20 == 0 and \
                time.monotonic() - began >= least and \
                (Path(task.get("folder") or "") /
                                      task["give_way"]).exists():
            most = counts["open_words"]
            counts["gave_way"] = True
        # v1.0.321: a song of priority needs the model - what was asked
        # is kept, the rest is for the next run
        if looked % 5 == 0 and not counts.get("priority") and \
                priority_asks(dict(task, folder=str(base))):
            most = counts["open_words"]
            counts["priority"] = True
        if counts["open_words"] >= most:
            if not done_before(path, target):
                counts["open_left"] += 1
            continue
        try:
            if done_before(path, target):
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        before = _earlier(target)
        present = [word for word in data.get("words") or []
                   if len(word.get("offered") or []) >= 2]
        ids = {str(word.get("id")) for word in present}
        chosen = {key: value for key, value in
                  (before.get("answers") or {}).items() if key in ids}
        phase(open_phase(task, counts["open_words"], most))
        asked = [word for word in present if str(word.get("id")) not in
                 before.get("asked", set())
                 and (not groups or group_of(word) in groups)]
        if not asked:
            # nothing of this run's groups (or anything) left to ask here
            if path.name in stamps:
                if groups:
                    group_index[path.name] = group_mine[path.name] = \
                        [stamps[path.name], MARKED]
                elif ids <= set(before.get("asked", set())):
                    index[path.name] = mine[path.name] = \
                        [stamps[path.name], MARKED]
            continue
        counts["open_words"] += len(asked)

        def choose(word):
            # v1.0.266: asked as E.23 measured it - what was read and the
            # lyrics' word offered, not the second reader's word (that one
            # has to agree apart from the model)
            read = str(word.get("read") or (word.get("offered") or [""])[0])
            lyric = _lyric_of(word)
            offered = [read] + ([lyric] if lyric else [])
            try:
                said_now = neutral_choice({
                    "id": word.get("id"), "line_marked": word.get("line"),
                    "offered": offered,
                    "lyrics_other": data.get("lyrics_other") or ""})
                if garbled(said_now, offered, str(word.get("line") or "")):
                    return "", "garbled"
                return said_now, "neutral"
            except Exception:  # noqa: BLE001 - one word, not the round
                return "", ""

        asked_at = time.monotonic()
        said = side_by_side(choose, asked)
        # v1.0.344 (28 December: three questions of five minutes without an
        # answer, then the rest of the run lost): silent - the model anew,
        # this file again
        if SILENT["n"] and start_anew():
            said = side_by_side(choose, asked)
        # v1.0.340: no words any more - the model anew, this file again
        odd = sum(kind == "garbled" for _choice, kind in said)
        GARBLED["all"] += odd
        GARBLED["row"] = GARBLED["row"] + odd if odd else 0
        if GARBLED["row"] >= GARBLED_MOST:
            if not start_anew():
                counts["open_words"] -= len(asked)
                counts["open_error"] = "the model gives no words any more"
                counts["model_gone"] = True
                break
            said = side_by_side(choose, asked)
        asking[0] += time.monotonic() - asked_at
        for word, (choice, kind) in zip(asked, said):
            if choice:
                # v1.0.264: one vote, whatever the kind (E.23)
                # v1.0.269: with the version of C.16 that gave it
                chosen[str(word.get("id"))] = {"choice": choice, "by": "llm",
                                               "kind": kind,
                                               "model": ASKED["model"],
                                               "v": SUBVERSION}
                counts[f"open_{kind}"] = counts.get(f"open_{kind}", 0) + 1
        # v1.0.326: a server that fell away - what it did not answer is
        # not asked yet
        if SILENT["n"] >= SILENT_MOST:
            counts["open_words"] -= len(asked)
            counts["open_error"] = "the model no longer answers"
            counts["model_gone"] = True
            break
        counts["open_files"] += 1
        counts["open_chosen"] += len(chosen)
        # v1.0.302: what is asked now (with what was asked before); a file
        # with words of other groups still open is "partial"
        # v1.0.351 (28 December: the same 15 words 55 times in a night): a
        # word without a usable answer is asked :data:`TRIES` times
        tries = dict(before.get("tries") or {})
        open_still = set()
        for word, (_choice, kind) in zip(asked, said):
            word_id = str(word.get("id"))
            if kind == "garbled":
                tries[word_id] = int(tries.get(word_id) or 0) + 1
                if tries[word_id] < TRIES:
                    open_still.add(word_id)
        now_asked = set(before.get("asked", set())) | (
            {str(word.get("id")) for word in asked} if groups else ids)
        now_asked -= open_still
        whole = ids <= now_asked
        settled = not open_still
        try:
            spare = target.with_suffix(".tmp")
            spare.write_text(json.dumps({"answers": chosen, "v": MARKED,
                                         "asked": sorted(now_asked),
                                         "tries": tries,
                                         "partial": not whole},
                                        ensure_ascii=False), encoding="utf-8")
            spare.replace(target)
            if path.name in stamps:
                if whole:
                    index[path.name] = mine[path.name] = [stamps[path.name],
                                                          MARKED]
                if groups and settled:
                    group_index[path.name] = group_mine[path.name] = \
                        [stamps[path.name], MARKED]
                # v1.0.305: a helper over the web keeps its list after
                # every file (it may be closed at any moment)
                if counts["open_files"] % int(task.get("index_every")
                                              or INDEX_EVERY) == 0:
                    _index_write(answered, mine)
                    if groups:
                        _index_write(answered, group_mine, tag)
        except OSError:
            pass
    _index_write(answered, mine)
    if groups:
        _index_write(answered, group_mine, tag)
    if GARBLED["all"]:
        counts["open_garbled"] = GARBLED["all"]
        counts["model_again"] = GARBLED["again"]
    return counts


def program_rounds(rounds: dict) -> dict:
    out = {}
    for part, judge in (("titles", part_title), ("language", part_language),
                        ("artists", part_artists)):
        found = {}
        items = rounds.get(part) or []
        done = [0]

        def one(item, judge=judge, part=part, items=items):
            done[0] += 1
            if done[0] % 10 == 1:
                phase(f"{part} {done[0]}/{len(items)}")
            try:
                return item["id"], judge(item)[1]
            except Exception:  # noqa: BLE001 - one item, not the round
                return item["id"], None

        for key, said in side_by_side(one, items):
            if said is not None:
                found[key] = said
        out[f"{part}_answers"] = found
    if rounds.get("open_words"):
        out.update(open_words(rounds["open_words"]))
    return out


def main() -> dict:
    given = json.loads(Path(os.environ["KT_TRIAL"]).read_text(
        encoding="utf-8"))
    # v1.0.233: {"pairs", "words", "lines"} (a list: the pairs alone)
    if isinstance(given, list):
        given = {"pairs": given}
    pairs = given.get("pairs") or []
    out = {"pairs": len(pairs)}
    CPU["on"] = bool(given.get("cpu"))
    # v1.0.238: a model server left by a run of before goes first (Pav is
    # kept for E.18 alone, so none of it is in use), and its folders
    from modules import proc

    try:
        proc.run(["taskkill", "/IM", "llama-server.exe", "/F", "/T"],
                 timeout=60, check=False)
    except Exception:  # noqa: BLE001 - none was running
        pass
    shutil.rmtree(BASE, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)
    server = None
    try:
        began = time.perf_counter()
        phase(_t("llm_phase_llama"))
        gb = 0.0 if CPU["on"] else card_gb()
        name = choose_model(str(given.get("model") or "auto"), gb)
        after = 0.0
        if name in LLAMA_AFTER:
            after = time.mktime(time.strptime(LLAMA_AFTER[name],
                                              "%Y-%m-%d"))
        models_on_storage()
        exe, out["llama_cached"] = cached_llama(after)
        url, layers = MODELS[name]
        NO_THINK["on"] = name.startswith(THINKING)
        # v1.0.302 (the owner: 35B on Pav, but the memory must not run
        # full): only with enough memory free, else this run says so and
        # the program takes another model next time
        if name in NEEDS_FREE_GB and not room_for(name):
            raise RuntimeError(f"not enough memory for {name}: "
                               f"{free_gb():.1f} GB free")
        if CPU["on"]:
            layers = ("0",)
        out["model"], out["card_gb"] = name, round(gb, 1)
        ASKED["model"] = name
        phase(_t("llm_phase_model"))
        model, out["model_cached"] = cached_models(resolve_all(url))
        try:
            (CACHE / "used.txt").write_text(str(time.time()),
                                            encoding="utf-8")
        except OSError:
            pass
        out["fetch_s"] = round(time.perf_counter() - began, 1)
        out["model_mb"] = round(model.stat().st_size / 2 ** 20)
        # the card does the work; the processor stays low (never both at
        # 100 %)
        from modules import proc

        phase(_t("llm_phase_start"))
        out["model_at"] = str(model.parent)
        out["moved"] = list(MOVED)
        said: list = []

        def start(count: str) -> bool:
            """The model started with ``count`` layers on the card."""
            nonlocal server
            import threading

            songs = bool(given.get("songs"))
            SLOTS["n"] = slots_for(name, gb) \
                if count == "99" and not songs else 1
            server = proc.start(
                [str(exe), "-m", str(model), "--port", str(PORT), "-ngl",
                 count, "-c", str(SONG_CONTEXT if songs else
                                  4096 * SLOTS["n"]), "--parallel",
                 str(SLOTS["n"]), "-t",
                 str(cpu_threads() if CPU["on"] else 2)],
                cwd=str(exe.parent))
            # what it says is read away, or its pipe fills and it waits
            threading.Thread(target=lambda now=server: [
                said.append(str(line).strip()[:200]) or
                (len(said) > 6 and said.pop(0)) for line in now.stdout],
                daemon=True).start()
            SILENT["n"] = 0
            if wait_up(server, said):
                out["layers_on_card"] = count
                return True
            proc.kill_tree(server)
            proc.finished(server)
            server = None
            return False

        def anew() -> bool:
            if server is not None:
                proc.kill_tree(server)
                proc.finished(server)
                time.sleep(3)
            return start(out["layers_on_card"])

        for count in layers:
            if start(count):
                RESTART[:] = [anew]
                break
        if server is None:
            raise RuntimeError("the model did not start: " +
                               " / ".join(said[-3:])[:300])
        out["gpu_loaded"] = gpu()
        out["start_s"] = round(time.perf_counter() - began)
        out["damaged"] = list(DAMAGED)
        if not healthy():
            look_again(model)
            raise RuntimeError(_t("err_model_nonsense").format(model=name))
        same_right = base_right = told = 0
        lang_right = lang_told = 0
        times = []
        each = []
        for pair in pairs:
            read = " ".join(WORD.findall(pair["read"])[:150])
            lyric = " ".join(pair["lyric"].split()[:250])
            reply, spent = ask([
                {"role": "system", "content":
                 "You compare karaoke texts. Answer only yes or no."},
                {"role": "user", "content":
                 "Words read from a karaoke screen (with reading errors):\n"
                 f"{read}\n\nSong lyrics:\n{lyric}\n\n"
                 "Are these the same song?"}])
            times.append(spent)
            told += 1
            share = overlap(read, lyric)
            same_right += reply.startswith("yes") == bool(pair["same"])
            base_right += (share >= 0.35) == bool(pair["same"])
            # per pair (no text): to look at where they disagree
            each.append([pair.get("key", ""), bool(pair["same"]),
                         reply.startswith("yes"), round(share, 2)])
            if pair.get("language") and pair["same"]:
                reply, spent = ask([
                    {"role": "system", "content":
                     "Answer only with the two-letter ISO 639-1 code."},
                    {"role": "user", "content":
                     f"In which language is this song text?\n{read}"}], 3)
                times.append(spent)
                lang_told += 1
                lang_right += reply[:2] == pair["language"][:2]
        out.update({
            "asked": told, "llm_right": same_right, "overlap_right":
            base_right, "language_asked": lang_told,
            "language_right": lang_right,
            "s_per_question": round(sum(times) / len(times), 2)
            if times else None,
            "s_max": round(max(times), 2) if times else None,
            "gpu_end": gpu(), "each": each})
        out.update(more_parts(given.get("more") or {}))
        out.update(song_texts(given.get("songs") or []))
        out.update(program_rounds(given.get("rounds") or {}))
        out.update(rules_trial(given.get("rules_trial") or []))
        out["gpu_end"] = gpu()
    finally:
        if server is not None:
            from modules import proc

            proc.kill_tree(server)
            proc.finished(server)
        time.sleep(2)
        shutil.rmtree(BASE, ignore_errors=True)
        out["cleared"] = not WORK.exists()
    return out


if __name__ == "__main__":
    argparse.ArgumentParser(description="E.18 on Pav: a small language "
                            "model measured (sent by the program).") \
        .parse_args()
    try:
        result = main()
    except Exception as exc:  # noqa: BLE001 - said back
        result = {"error": f"{type(exc).__name__}: {exc}"[:500],
                  "damaged": list(DAMAGED)}
    print("RESULT" + json.dumps(result))
    sys.exit(0)
