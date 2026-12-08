"""v1.0.230: E.18 on Pav - a small language model on the graphics card
(llama.cpp, a 4-bit model of a few GB), measured on pairs of a text read
from a karaoke disc and lyrics: is it the same song, and which language.
Sent as the source of a task (:mod:`modules.helper_script`); the pairs
come in ``KT_TRIAL`` (a file). Everything it fetches lies in one folder
and goes when it ends (the owner: what a script makes on a helper, it
clears up itself). Prints ``RESULT`` + JSON on its last line."""
import argparse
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
}
#: What each model takes on the card (GB), to choose and to see room left.
MODEL_GB = {"7b": 4.7, "14b": 9.0, "32b": 19.9}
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
    with urllib.request.urlopen(request, timeout=120) as answer, \
            target.open("wb") as out:
        shutil.copyfileobj(answer, out, 4 * 1024 * 1024)


#: v1.0.252 (the owner, 8 December: "kan llama.cpp niet worden gecached?"
#: - every round of C.16 fetched it and the model of 4.5 GB again): kept
#: beside the helper, llama.cpp renewed once a week; the helper takes it
#: away after 30 days unused.
CACHE = BASE.parent / "llm_cache"
LLAMA_RENEW_S = 7 * 86400.0


def cached_llama() -> tuple[Path, bool]:
    """``(llama-server.exe, came from the cache)``."""
    folder = CACHE / "llama"
    stamp = folder / "fetched.json"
    exe = next(folder.rglob("llama-server.exe"), None) \
        if folder.is_dir() else None
    try:
        fetched = float(json.loads(stamp.read_text(encoding="utf-8"))
                        .get("at") or 0)
    except (OSError, ValueError, AttributeError):
        fetched = 0.0
    if exe is not None and time.time() - fetched < LLAMA_RENEW_S:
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


def cached_model(url: str) -> tuple[Path, bool]:
    """``(the model, came from the cache)``: kept whole (its size as it was
    fetched), else fetched again."""
    path = CACHE / url.rsplit("/", 1)[-1]
    meta = path.with_suffix(".json")
    try:
        size = int(json.loads(meta.read_text(encoding="utf-8"))["size"])
        if path.stat().st_size == size:
            return path, True
    except (OSError, ValueError, KeyError, TypeError):
        pass
    CACHE.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    fetch(url, part)
    part.replace(path)
    meta.write_text(json.dumps({"size": path.stat().st_size}),
                    encoding="utf-8")
    return path, False


def llama() -> Path:
    # v1.0.234 (E.18 of 7 December: the newest release held only
    # "nightly-tag.txt"): the newest release that has the builds
    request = urllib.request.Request(RELEASES,
                                     headers={"User-Agent": "KaraokeTool"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        releases = json.loads(answer.read().decode("utf-8"))
    names = {}
    for release in releases if isinstance(releases, list) else [releases]:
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
        return low.endswith(".zip") and "win" in low and "x64" in low \
            and re.search(r"cu(da-?)?(cu)?12", low) is not None
    main = sorted(name for name in names if cuda12(name)
                  and "cudart" not in name.lower())
    runtime = sorted(name for name in names if cuda12(name)
                     and name.lower().startswith("cudart"))
    if not main:
        raise RuntimeError("no CUDA build of llama.cpp for Windows among: "
                           + ", ".join(sorted(names))[:400])
    folder = WORK / "llama"
    folder.mkdir(parents=True, exist_ok=True)
    for name in main[-1:] + runtime[-1:]:
        zipped = WORK / name
        fetch(names[name], zipped)
        with zipfile.ZipFile(zipped) as archive:
            archive.extractall(folder)
        zipped.unlink()
    return next(folder.rglob("llama-server.exe"))


def ask(messages: list, most: int = 4) -> tuple[str, float]:
    body = json.dumps({"messages": messages, "max_tokens": most,
                       "temperature": 0}).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/v1/chat/completions", data=body,
        headers={"Content-Type": "application/json"})
    began = time.perf_counter()
    with urllib.request.urlopen(request, timeout=300) as answer:
        found = json.loads(answer.read().decode("utf-8"))
    return (found["choices"][0]["message"]["content"].strip().lower(),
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


def _distance(a: str, b: str) -> int:
    a, b = a.lower(), b.lower()
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(row[j] + 1, new[j - 1] + 1,
                           row[j - 1] + (x != y and y != "?" and x != "?")))
        row = new
    return row[-1]


def _near(readings: list, lyric: str) -> str:
    """What the program can do without a model: the lyric word nearest
    to the readings."""
    words = {w for w in WORD.findall(lyric)}
    best, score = "", 99
    for word in words:
        d = min(_distance(r, word) for r in readings)
        if d < score:
            best, score = word, d
    return best


def _plain(word: str) -> str:
    return "".join(WORD.findall(str(word))).lower()


def _ask_word(item: dict, lyric: str) -> tuple[str, float]:
    if lyric:
        told = f"Song lyrics:\n{lyric}\n\n"
    else:
        told = ""
    reply, spent = ask([
        {"role": "system", "content":
         "You restore one word read wrongly from a karaoke screen. "
         "Answer with that one word only."},
        {"role": "user", "content":
         f"Language: {item.get('language') or 'unknown'}\n{told}"
         "Lines just before:\n" + "\n".join(item.get("before") or []) +
         f"\n\nThe line, [?] is the word:\n{' '.join(item['line'])}\n"
         f"Two readers read it as: {item['readings'][0]} / "
         f"{item['readings'][1]}\nWhat is the word?"}], 8)
    return _plain(reply.split()[0] if reply.split() else ""), spent


def problem_words(items: list) -> dict:
    """v1.0.233: a word the readers got wrong, chosen with the lyrics,
    the lines before, the language and both readings.

    v1.0.240 (the owner: "Als 7b kan als 2de meting worden gebruikt.
    Probeer ook zonder songtekst"): the same words asked again without the
    lyrics, and how often the model and the nearest lyric word agree and
    are right then; the words chosen are kept."""
    right = near = blind = 0
    agree = {"words_agree": 0, "words_agree_right": 0, "words_differ": 0,
             "words_differ_llm": 0, "words_differ_near": 0}
    times, blind_times = [], []
    each = []
    for item in items:
        lyric = " ".join(item["lyric"].split()[:250])
        truth = _plain(item["truth"])
        got, spent = _ask_word(item, lyric)
        times.append(spent)
        bare, spent = _ask_word(item, "")
        blind_times.append(spent)
        guess = _plain(_near(item["readings"], lyric)) if lyric else ""
        right += got == truth
        near += guess == truth
        blind += bare == truth
        if got and guess:
            if got == guess:
                agree["words_agree"] += 1
                agree["words_agree_right"] += got == truth
            else:
                agree["words_differ"] += 1
                agree["words_differ_llm"] += got == truth
                agree["words_differ_near"] += guess == truth
        each.append([item.get("key", ""), got == truth, guess == truth,
                     bare == truth, truth, got, guess, bare])
    return {"words_asked": len(items), "words_llm": right,
            "words_near": near, "words_nolyric_llm": blind, **agree,
            "s_per_word": round(sum(times) / len(times), 2)
            if times else None,
            "s_per_word_nolyric": round(sum(blind_times) /
                                        len(blind_times), 2)
            if blind_times else None, "words_each": each}


def line_splits(items: list) -> dict:
    """v1.0.233: lines run together or cut in the wrong place, set right
    with the lyrics (the owner: odd splits in the golden set)."""
    right = 0
    times = []
    each = []
    for item in items:
        lyric = " ".join(item["lyric"].split()[:250])
        reply, spent = ask([
            {"role": "system", "content":
             "You fix the line breaks of karaoke lines. Keep every word as "
             "it is; only move the breaks. Answer with the lines "
             "separated by ' | ' and nothing else."},
            {"role": "user", "content":
             f"Song lyrics:\n{lyric}\n\nLines before:\n"
             + "\n".join(item.get("before") or []) +
             "\n\nThese lines as read (breaks shown as |):\n"
             + " | ".join(item["given"]) +
             "\nGive them with the breaks where the song has them."}], 80)
        times.append(spent)
        # v1.0.236 (0 of 100 the first time - the form of the answer):
        # only where the breaks fall counts, "|" or a new line
        parts = [part for part in re.split(r"\s*\|\s*|\n+", reply)
                 if WORD.findall(part)]
        ok = [len(WORD.findall(part)) for part in parts] == \
            [len(WORD.findall(part)) for part in item["truth"]]
        right += ok
        each.append([item.get("key", ""), ok])
    return {"lines_asked": len(items), "lines_llm": right,
            "s_per_line": round(sum(times) / len(times), 2)
            if times else None, "lines_each": each}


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
         f"Song: {item['artist']} - {item['title']}\nSome words of it: "
         f"{item['text']}\nIn which language is this song sung?"}], 3)
    code = re.sub(r"[^a-z]", "", reply)[:2]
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

def _word_choice(item: dict) -> str:
    offered = [str(o) for o in item.get("offered") or [] if str(o).strip()]
    reply, _ = ask([
        {"role": "system", "content":
         "You write down karaoke lyrics read from the screen. Answer only "
         "with one of the words given, as it is written."},
        {"role": "user", "content":
         f"The line, the word in question in [[ ]]: {item.get('line')}\n"
         f"It is one of: {' / '.join(offered)}\nWhich one?"}], 10)
    got = _plain(reply.split()[0] if reply.split() else "")
    return next((o for o in offered if _plain(o) == got), "")


MARKED = 2


def _lyric_of(word: dict) -> str:
    offered = word.get("offered") or []
    return word.get("lyrics") or (
        offered[1] if word.get("why") == "differs" and len(offered) > 1
        else "")


def _mark_lyrics(path: Path, target: Path) -> bool:
    """An answer file of before v1.0.245: each choice that is the lyrics'
    word marked as such. True when it was written again."""
    try:
        if not target.exists() or \
                target.stat().st_mtime < path.stat().st_mtime:
            return False
        answer = json.loads(target.read_text(encoding="utf-8"))
        if int(answer.get("v") or 0) >= MARKED:
            return False
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return False
    chosen = answer.get("answers") or {}
    for word in data.get("words") or []:
        item = chosen.get(str(word.get("id")))
        lyric = _lyric_of(word)
        if item and lyric and _plain(lyric) == _plain(item.get("choice")):
            item["with"] = "lyrics"
    answer["v"] = MARKED
    try:
        spare = target.with_suffix(".tmp")
        spare.write_text(json.dumps(answer, ensure_ascii=False),
                         encoding="utf-8")
        spare.replace(target)
    except OSError:
        return False
    return True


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
    counts = {"open_files": 0, "open_words": 0, "open_chosen": 0,
              "open_left": 0}

    # v1.0.244 (the owner, 8 December: KaraFun first, then the discs and
    # the rest, as many as can to 100 %): the files with the fewest open
    # words (the smallest) first
    def order(path: Path):
        rank = 0 if path.name.startswith("video_") else \
            1 if path.name.startswith("cd_") else 2
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        return rank, size, path.name

    try:
        files = sorted(opened.glob("*.json"), key=order)
        answered.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        counts["open_error"] = str(exc)[:200]
        return counts
    for path in files:
        target = answered / path.name
        # v1.0.247: answers of before the lyrics' mark (v1.0.245) get it,
        # without asking again
        if _mark_lyrics(path, target):
            counts["open_marked"] = counts.get("open_marked", 0) + 1
        if counts["open_words"] >= most:
            try:
                if not target.exists() or \
                        target.stat().st_mtime < path.stat().st_mtime:
                    counts["open_left"] += 1
            except OSError:
                pass
            continue
        try:
            if target.exists() and \
                    target.stat().st_mtime >= path.stat().st_mtime:
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        chosen = {}
        phase(_t("llm_phase_open").format(done=counts["open_words"],
                                          most=most))
        asked = [word for word in data.get("words") or []
                 if len(word.get("offered") or []) >= 2]
        counts["open_words"] += len(asked)

        def choose(word):
            try:
                return _word_choice(word)
            except Exception:  # noqa: BLE001 - one word, not the round
                return ""

        for word, choice in zip(asked, side_by_side(choose, asked)):
            if choice:
                chosen[str(word.get("id"))] = {"choice": choice,
                                               "by": "llm"}
                # v1.0.245: the lyrics' word chosen (the word that differs
                # from what was read is the lyrics' one) counts as two
                lyric = _lyric_of(word)
                if lyric and _plain(lyric) == _plain(choice):
                    chosen[str(word.get("id"))]["with"] = "lyrics"
                    counts["open_with_lyrics"] = \
                        counts.get("open_with_lyrics", 0) + 1
        counts["open_files"] += 1
        counts["open_chosen"] += len(chosen)
        try:
            spare = target.with_suffix(".tmp")
            spare.write_text(json.dumps({"answers": chosen, "v": MARKED},
                                        ensure_ascii=False), encoding="utf-8")
            spare.replace(target)
        except OSError:
            pass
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
        exe, out["llama_cached"] = cached_llama()
        gb = card_gb()
        name = choose_model(str(given.get("model") or "auto"), gb)
        url, layers = MODELS[name]
        out["model"], out["card_gb"] = name, round(gb, 1)
        phase(_t("llm_phase_model"))
        model, out["model_cached"] = cached_model(url)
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
        for count in layers:
            SLOTS["n"] = slots_for(name, gb) if count == "99" else 1
            server = proc.start(
                [str(exe), "-m", str(model), "--port", str(PORT), "-ngl",
                 count, "-c", str(4096 * SLOTS["n"]), "--parallel",
                 str(SLOTS["n"]), "-t", "2"], cwd=str(exe.parent))
            # what it says is read away, or its pipe fills and it waits
            import threading

            threading.Thread(target=lambda: [None for _ in server.stdout],
                             daemon=True).start()
            up = False
            for _ in range(150):
                if server.poll() is not None:
                    break                       # it did not fit: fewer
                try:
                    urllib.request.urlopen(
                        f"http://127.0.0.1:{PORT}/health", timeout=5)
                    up = True
                    break
                except OSError:
                    time.sleep(2)
            if up:
                out["layers_on_card"] = count
                break
            proc.kill_tree(server)
            proc.finished(server)
            server = None
        if server is None:
            raise RuntimeError("the model did not start on the card")
        out["gpu_loaded"] = gpu()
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
        out.update(problem_words(given.get("words") or []))
        out.update(line_splits(given.get("lines") or []))
        out.update(more_parts(given.get("more") or {}))
        out.update(program_rounds(given.get("rounds") or {}))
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
        result = {"error": f"{type(exc).__name__}: {exc}"[:500]}
    print("RESULT" + json.dumps(result))
    sys.exit(0)
