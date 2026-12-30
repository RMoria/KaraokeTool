"""v1.0.335: E.32 - the certainty of the listeners, tried in many ways.

The owner, 26 December: "Met die betrouwbaarheid cijfers moeten toch goede
dingen mee te verzinnen zijn. Dat zou ook mee kunnen naar de llm. Maak een
goed plan om dat uit te proberen op verschillende manieren en combinaties.
Maak een testset van liedjes met meervoudig juist gedownloade songteksten,
waar niet alles goed was gehoord."

* **The songs** (:func:`songs_of`): fixed once (``config\\e32_songs.json``):
  Dutch songs of C.19 of whose lyrics two or more sites agree for 90 % or
  more and of which 50 to 97 % was heard; and the songs whose text the
  owner put right himself. Every other song is for choosing limits (``tune``),
  the rest (``check``) say what is really won.
* **Listening**: Whisper and Parakeet anew, now with their certainty per
  word, on the voice C.19 kept; murmel as it heard the song for C.19 (it
  says nothing about its certainty).
* **Without a language model** (:func:`ways`): each listener, votes with and
  without certainty, only the doubtful words replaced; each with and
  without the rule of the title.
* **The statistics** (:mod:`modules.sure_stats`): each listener's figure
  turned into the chance that it was right, votes by those chances, words
  dropped that are more likely wrong, whether listeners err in the same
  places, and the 95 % margin of every gain.
* **With one** (:data:`ASKED`): only the text, with the other listeners, the
  doubtful words marked, or with their percentage; of every answer also what
  is left when only doubtful words may change (:func:`sure_words.guarded`).
* **The report**: ``nakijken\\luisteraars\\e32.md`` and ``e32.json`` (all that
  was heard and answered; a next run asks only what is missing).

How much: ``config\\e32.json`` (:data:`DEFAULTS`), a small sample first.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from pathlib import Path

from . import sure_stats, sure_words, temp_tidy
from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.32"
JOB_KIND = "sure_listen"
SONGS_FILE = "e32_songs.json"
CONFIG = "e32.json"
#: ``songs``: how many are listened to; ``llm_songs``: of how many the
#: language models are asked.
DEFAULTS = {"songs": 40, "llm_songs": 6, "models": ["q35-35b"]}
SET = 40
#: The songs of the set.
AGREE, HEARD_FROM, HEARD_TO, WORDS_FROM, WORDS_TO = 0.9, 0.5, 0.97, 80, 400
LISTENERS = ("whisper", "parakeet")
#: What the language model is asked, best known first.
ASKED = ("text", "heard", "marked", "figures")
#: A word less sure than this is marked for the language model.
DOUBT = 0.6
#: Answers of one language model asked in one go (then kept).
A_GO = {"q35-35b": 3}
GO = 6
ALONE_H = 3.0
LIMITS = tuple(step / 10 for step in range(2, 10))
#: A word less likely right than this goes.
DROPS = (0.2, 0.3, 0.4, 0.5)
MARKED = (" Words between ((double brackets)) were heard with doubt: they "
          "may be another word that sounds alike. The other words were heard "
          "clearly: leave them as they are. Write your answer without the "
          "brackets.")
FIGURES = (" Behind some words stands how sure the recogniser was of them, "
           "e.g. (41%). The lower, the more likely it is another word that "
           "sounds alike; the words without a figure were heard clearly. "
           "Write your answer without the figures.")


# ---------------------------------------------------------------- the songs

def _alike(a, b) -> float:
    import difflib

    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _agreed(found) -> list[str]:
    """The lines of the text two or more sites agree on, or none."""
    from . import lyrics_fetch

    lead = lyrics_fetch.leading(found, []) if found is not None else None
    if lead is None:
        return []
    texts = [lyrics_fetch.normal_words(" ".join(map(str, lines)))
             for lines in (found.versions[name] for name in lead.sources)]
    if max((_alike(texts[0], other) for other in texts[1:]),
           default=0.0) < AGREE:
        return []
    return [str(line) for line in lead.lines if str(line).strip()]


def _own(context) -> list[dict]:
    """The songs whose text the owner put right."""
    from . import carnaval_listen, carnaval_mp3

    media = carnaval_mp3.media_root(context)
    out = []
    for folder in ("voorrang", carnaval_mp3.FOLDER):
        try:
            texts = sorted((media / folder).glob("*.txt"))
        except OSError:
            continue
        for text in texts:
            mp3 = text.with_suffix(".mp3")
            if folder == "voorrang" and not _mended(context, text):
                continue
            words = carnaval_listen.own_lyric(mp3)
            if len(words) >= WORDS_FROM and mp3.is_file():
                out.append({"name": mp3.stem, "mp3": str(mp3),
                            "truth": " ".join(words), "own": True})
    return out


def _mended(context, text: Path) -> bool:
    """Seen by K.16 as a text the owner changed."""
    for path in Path(context.paths.config_dir).glob("voorrang_*.json"):
        try:
            kept = json.loads(path.read_text(encoding="utf-8"))
            if (kept.get(text.stem) or {}).get("seen"):
                return True
        except (OSError, ValueError, AttributeError):
            continue
    return False


def songs_of(context, language=None) -> list[dict]:
    """``[{"name", "mp3", "truth", "part"}, ...]``, the same every time."""
    from . import (carnaval_listen, carnaval_mp3, heard_store, lyrics_fetch,
                   song_language)

    fixed = Path(context.paths.config_dir) / SONGS_FILE
    try:
        found = json.loads(fixed.read_text(encoding="utf-8"))
        if found:
            return found
    except (OSError, ValueError):
        pass
    timing = Path(context.paths.root) / "nakijken" / "carnaval" / "timing"
    folder = carnaval_mp3.media_root(context) / carnaval_mp3.FOLDER
    there = {mp3.stem: mp3 for mp3 in carnaval_listen.songs_in(folder)}
    language = language or (lambda text: song_language.judge(text)[0])
    own = _own(context)
    out = []
    for path in sorted(heard_store.paths(timing), key=lambda item:
                       hashlib.sha1(item.stem.encode("utf-8")).hexdigest()):
        if len(out) >= SET:
            break
        mp3 = there.get(path.stem)
        data = heard_store.read(path) if mp3 else None
        words = (data or {}).get("words") or []
        if not data or not data.get("lyrics") or data.get("lyrics_wrong") \
                or not WORDS_FROM <= len(words) <= WORDS_TO or \
                not HEARD_FROM <= carnaval_listen.sure_share(
                    words, True) < HEARD_TO or \
                path.stem in {song["name"] for song in own}:
            continue
        artist, _, title = path.stem.partition(" - ")
        lines = _agreed(lyrics_fetch.load_cached(artist, title))
        if not lines or language("\n".join(lines)) != "nl":
            continue
        out.append({"name": path.stem, "mp3": str(mp3),
                    "truth": " ".join(lines)})
    out = own + out
    for number, song in enumerate(out):
        song["part"] = ("check", "tune")[number % 2]
    if len(out) > len(own):
        try:
            fixed.write_text(json.dumps(out, ensure_ascii=False, indent=1),
                             encoding="utf-8")
        except OSError:
            pass
    return out


# ------------------------------------------------------------- listening

def run_round(job: dict, queue, stop) -> dict:
    """On a helper: one song heard by :data:`LISTENERS`, with how sure
    they were of every word."""
    from . import disk, dutch_listeners, ffmpeg, separation
    from .carnaval_listen import VOICE_FILE
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    heard = {}
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_e32_") as work:
        folder, work = Path(folder), Path(work)
        try:
            for system in LISTENERS:
                disk.check_model(*dutch_listeners.MODEL_ROOM[system])
            if (folder / VOICE_FILE).is_file():
                voice = ffmpeg.convert_to_wav(folder / VOICE_FILE,
                                              work / "voice.wav")
            else:
                original = next(iter(sorted(folder.glob("original.*"))), None)
                if original is None:
                    return {"failed": t("e9_no_original")}
                voice = Path(separation.separate_way(
                    ffmpeg.convert_to_wav(original, work / "original.wav"),
                    work / "sep", separation.Way())["vocals"])
            for system in LISTENERS:
                if stop is not None and stop():
                    return {"cancelled": True}
                found = dutch_listeners.listen(system, voice, work, "nl")
                if "failed" in found:
                    return {"failed": f"{system}: {found['failed']}"[:200]}
                heard[system] = dutch_listeners.heard_as_said(
                    found.get("words"))
        except disk.NotEnoughRoom as exc:
            return {"failed": str(exc), "release": True, "no_room": True}
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    return {"heard": heard, "seconds": round(time.monotonic() - began, 1)}


def _listened(context, songs: list[dict], kept: dict, save, cancelled
              ) -> None:
    """The songs without it, listened to on the helpers."""
    from . import (__version__, carnaval_listen, heard_store, library, proc,
                   test_board, work_queue)
    import shutil

    timing = Path(context.paths.root) / "nakijken" / "carnaval" / "timing"
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={JOB_KIND})
    ram = proc.at_least(queue.ram_need("e25:parakeet"))
    jobs = []
    for song in songs:
        row = kept.setdefault(song["name"], {})
        if "murmel" not in row:
            before = heard_store.read(timing / f"{song['name']}.json") or {}
            row["murmel"] = before.get("murmel_words") or []
        if row.get("whisper"):
            continue
        mp3 = library.now(song["mp3"])
        try:
            place = carnaval_listen.song_folder(queue, mp3)
            voice = carnaval_listen.voice_place(mp3)
            if voice.is_file() and not (
                    place / carnaval_listen.VOICE_FILE).exists():
                shutil.copyfile(voice, place / carnaval_listen.VOICE_FILE)
        except OSError as exc:
            logger.warning(t("log_e32_song_failed"), song["name"], exc)
            continue
        jobs.append({
            "id": work_queue.job_id(f"{CODE}|{version}|{song['name']}"),
            "kind": JOB_KIND, "class": "e32:listen",
            "needs": ["ffmpeg", "demucs", "whisper", "llm_cpu", ram],
            "label": f"{CODE} {song['name']}"[:60],
            "payload": {"name": song["name"], "folder": Path("..").joinpath(
                place.relative_to(queue.root.parent)).as_posix()}})
    if not jobs:
        return
    done = [0]

    def on_answer(answer: dict) -> None:
        name = answer["job"]["payload"]["name"]
        result = answer.get("result") or {}
        if result.get("heard"):
            kept[name].update(result["heard"])
            save()
        else:
            logger.warning(t("log_e32_song_failed"), name,
                           result.get("failed") or "-")
        done[0] += 1
        test_board.running(CODE, done=done[0], total=len(jobs),
                           phase=t("e32_phase_listen"))

    test_board.running(CODE, done=0, total=len(jobs),
                       phase=t("e32_phase_listen"))
    work_queue.run_jobs(queue, jobs, version, {JOB_KIND: run_round},
                        on_answer, cancelled, test=CODE, try_first=False)


# ------------------------------------------------ without a language model

OTHERS = ("parakeet", "murmel")


class Learned:
    """What the songs for choosing say of the listeners."""

    def __init__(self, rows: list[tuple[str, dict, list[str]]]) -> None:
        self.mean, self.curve = {}, {}
        for name in ("whisper",) + OTHERS:
            pairs = figures(rows, name)
            self.curve[name] = sure_stats.fitted(
                [pair for pair in pairs if pair[0] is not None])
            self.mean[name] = sum(right for _sure, right in pairs) / \
                len(pairs) if pairs else 0.0
        told = []
        for _name, heard, truth in rows:
            whisper = heard["whisper"]
            told += [(sure_words.certainty(item), also, right)
                     for item, also, right in zip(
                whisper, sure_words.agreed(whisper, others_of(heard)),
                sure_words.right_marks(truth, whisper))]
        self.beliefs = sure_stats.beliefs(told)

    def by_figure(self, name: str, sure: float | None) -> float:
        """The figure as it is, times how often the listener is right."""
        return self.mean[name] * (sure_words.NOT_SAID if sure is None
                                  else sure)

    def by_chance(self, name: str, sure: float | None) -> float:
        return sure_stats.weight(sure_stats.chance(
            self.curve[name], sure, self.mean[name]))


def others_of(heard: dict) -> dict:
    return {name: heard[name] for name in OTHERS if heard.get(name)}


def figures(rows, listener: str) -> list[tuple]:
    """``(certainty or None, right)`` of every word it heard."""
    return [(sure_words.certainty(item), right)
            for _name, heard, truth in rows
            for item, right in zip(
                heard.get(listener) or [], sure_words.right_marks(
                    truth, heard.get(listener) or []))]


def ways(heard: dict, title: str, learned: Learned) -> dict:
    """``{way: words}`` of one song, every way without a language model."""
    whisper, others = heard["whisper"], others_of(heard)
    out = {name: words for name, words in heard.items() if words}
    out["vote"] = sure_words.vote(whisper, others)
    out["vote_figure"] = sure_words.vote(whisper, others,
                                         learned.by_figure)
    out["vote_chance"] = sure_words.vote(whisper, others,
                                         learned.by_chance)
    for limit in LIMITS:
        for better in (0.5, 0.7, 0.9):
            out[f"doubt<{limit}>{better}"] = sure_words.doubt_only(
                whisper, others, limit, better)
    chances = [sure_stats.belief(learned.beliefs,
                                 sure_words.certainty(item), also)
               for item, also in zip(whisper, sure_words.agreed(
                   whisper, others))]
    for limit in DROPS:
        out[f"drop<{limit}"] = [item for item, sure in zip(
            whisper, chances) if sure >= limit]
    for name in list(out):
        out[f"{name}+title"] = sure_words.titled(out[name], title)
    return out


def _sum(found: list[dict]) -> dict:
    total = {key: sum(row[key] for row in found)
             for key in ("words", "right", "heard")}
    total["score"] = 2 * total["right"] / max(
        1, total["words"] + total["heard"])
    total["songs"], total["each"] = len(found), list(found)
    return total


def measured(rows: list[tuple[str, dict, list[str]]], learned: Learned
             ) -> dict:
    """``{way: totals}`` over ``(name, heard, truth)``."""
    found: dict = {}
    for name, heard, truth in rows:
        for way, words in ways(heard, sure_words.title_of(name),
                               learned).items():
            found.setdefault(way, []).append(sure_words.counted(
                truth, [item[0] for item in words]))
    # a listener that did not hear them all is measured on fewer songs
    return {way: _sum(each) for way, each in found.items()
            if len(each) == len(rows)}


def calibration(rows: list[tuple[str, dict, list[str]]], listener: str
                ) -> list[tuple[float, int, int]]:
    """Per tenth of certainty: ``(from, words, of them right)``."""
    out = [[0, 0] for _ in range(10)]
    for sure, right in figures(rows, listener):
        if sure is not None:
            place = out[min(9, int(sure * 10))]
            place[0] += 1
            place[1] += right
    return [(step / 10, *pair) for step, pair in enumerate(out) if pair[0]]


# --------------------------------------------------- with a language model

def question(name: str, heard: dict, way: str) -> dict:
    """What the model gets of a song in this way (``tools/llm_host.py``,
    ``song_text``)."""
    lines = sure_words.lines_of(heard["whisper"], heard)

    def word(item) -> str:
        said, sure = str(item[0]).strip(), sure_words.certainty(item)
        if sure is None or sure >= DOUBT:
            return said
        return {"marked": f"(({said}))", "figures":
                f"{said} ({round(sure * 100)}%)"}.get(way, said)

    title = sure_words.title_of(name)
    others = {} if way == "text" else {
        other: "\n".join(" ".join(str(item[0]) for item in line)
                         for line in sure_words.lines_of(heard[other]))
        for other in ("parakeet", "murmel") if heard.get(other)}
    return {"id": f"{name}|{way}", "name": name, "title": title,
            "lines": [" ".join(map(word, line)) for line in lines],
            "heard": others,
            "extra": {"marked": MARKED, "figures": FIGURES}.get(way, "")}


def without_marks(text: str) -> str:
    text = re.sub(r"\(\s*\d{1,3}\s*%\s*\)", " ", str(text))
    return " ".join(text.replace("((", " ").replace("))", " ").split())


def answered(heard: dict, lines: list[str], title: str) -> dict:
    """What came of an answer: as it is, only the doubtful words changed,
    and that with the rule of the title."""
    asked = sure_words.lines_of(heard["whisper"], heard)
    new = [without_marks(line) for line in lines]
    free = [word for line in new for word in line.split()]
    out = {"free": free}
    if len(new) == len(asked):
        held = [word for line, said in zip(asked, new)
                for word in sure_words.guarded(line, said, DOUBT)]
        out["held"] = held
        out["held+title"] = [item[0] for item in sure_words.titled(
            [[word, 0.0] for word in held], title)]
    return out


def _ask(context, cancelled, model: str, items: list[dict]) -> tuple:
    """``({question id: lines}, what went wrong)``."""
    from . import download_route, llm_trial, work_queue

    queue = work_queue.queue_for(context).ensure()
    host = llm_trial.chosen.get("host") or llm_trial.choose_host(queue)
    if host:
        queue.alone(host, ALONE_H)
    try:
        answer = llm_trial.send(
            context, cancelled, CODE,
            {"model": model, "pairs": [], "songs": items},
            t("e32_phase_llm").format(
                model=llm_trial.SHORT.get(model, model), songs=len(items)))
    finally:
        if host:
            queue.alone("")
    if isinstance(answer, str) or not answer:
        return {}, str(answer)[:200]
    found = download_route._result(answer) or {}
    result = found.get("result") or {}
    out = {song["id"]: str(song["text"]).splitlines()
           for song in result.get("songs") or [] if song.get("text")}
    why = next((song["error"] for song in result.get("songs") or []
                if song.get("error")), "") or result.get("error") or ""
    return out, str(why)


def _asked_all(context, songs: list[dict], kept: dict, models, save,
               cancelled) -> list[str]:
    """Every song in every way of every model that was not asked yet."""
    from . import llm_rounds

    wrong: list[str] = []
    wanted = {model: [(song["name"], way) for song in songs
                      if kept[song["name"]].get("whisper")
                      for way in ASKED if way not in (
                          kept[song["name"]].get("llm") or {}
                      ).get(model, {})] for model in models}
    if not any(wanted.values()):
        return wrong
    # C.16 ends its run at the file it is on and waits
    with llm_rounds.Kept(
            lambda hours: llm_rounds.priority_mark(context, hours)):
        for model, todo in wanted.items():
            size = A_GO.get(model, GO)
            again: set = set()
            while todo:
                if cancelled():
                    return wrong
                part, todo = todo[:size], todo[size:]
                found, why = _ask(context, cancelled, model, [
                    question(name, kept[name], way) for name, way in part])
                for name, way in part:
                    lines = found.get(f"{name}|{way}")
                    if lines:
                        kept[name].setdefault("llm", {}).setdefault(
                            model, {})[way] = lines
                save()
                if why:
                    wrong.append(f"{model}: {why}")
                    logger.warning(t("log_e32_llm_failed"), model, why)
                if not found:
                    break               # this model does not go now
                # v1.0.337: what it had no time for, once more
                left = [item for item in part if item not in again and
                        f"{item[0]}|{item[1]}" not in found]
                again.update(left)
                todo = todo + left
    return wrong


# --------------------------------------------------------------- the report

def _row(name: str, total: dict, base: dict | None = None) -> str:
    more = margin = ""
    if base is not None:
        more = f"{100 * (total['score'] - base['score']):+.1f}"
        found = sure_stats.margin(list(zip(total["each"], base["each"])))
        margin = "-" if found is None else \
            f"{100 * found[0]:+.1f} .. {100 * found[1]:+.1f}"
    share = 100 * total["right"] / max(1, total["words"])
    return (f"| {name} | {total['songs']} | {total['right']}/"
            f"{total['words']} ({share:.1f}%) | "
            f"{total['heard'] - total['right']} | "
            f"{100 * total['score']:.1f} | {more} | {margin} |")


def _statistics(every: list, learned: Learned) -> list[str]:
    """The figures of the listeners, by themselves and together."""
    out = ["", "## " + t("e32_stats_title"), "", t("e32_stats_intro"), "",
           "| " + " | ".join(t(key) for key in (
               "e32_listener", "e32_words", "e32_brier", "e32_gap",
               "e32_parts")) + " |", "| --- | ---: | ---: | ---: | ---: |"]
    for name in LISTENERS:
        found = sure_stats.quality([pair for pair in figures(every, name)
                                    if pair[0] is not None])
        if found:
            parts = found["parts"]
            out.append(f"| {name} | {found['words']} | "
                       f"{found['brier']:.3f} | {100 * found['gap']:.1f} | "
                       + ("-" if parts is None else f"{parts:.2f}") + " |")
    out += ["", t("e32_together_intro"), "", "| " + " | ".join(
        t(key) for key in ("e32_pair", "e32_words", "e32_both",
                           "e32_by_chance", "e32_link")) + " |",
        "| --- | ---: | ---: | ---: | ---: |"]
    names = ("whisper",) + OTHERS
    for at, one in enumerate(names):
        for other in names[at + 1:]:
            pairs = [pair for _name, heard, truth in every
                     if heard.get(one) and heard.get(other)
                     for pair in zip(
                         sure_words.heard_marks(truth, heard[one]),
                         sure_words.heard_marks(truth, heard[other]))]
            found = sure_stats.together(pairs)
            if found:
                out.append(f"| {one} + {other} | {found['words']} | "
                           f"{100 * found['both']:.1f}% | "
                           f"{100 * found['chance']:.1f}% | "
                           f"{found['link']:.2f} |")
    out += ["", t("e32_belief_intro"), "",
            "| " + t("e32_sure") + " | 0 | 1 | 2 |",
            "| --- | ---: | ---: | ---: |"]
    bounds = ("-", *(f"{round(100 * low)}-{round(100 * high)}%"
                     for low, high in zip((0.0,) + sure_stats.STEPS,
                                          sure_stats.STEPS + (1.0,))))
    for step, bound in enumerate(bounds, -1):
        cells = [learned.beliefs.get((step, also)) for also in range(3)]
        if any(cells):
            out.append(f"| {bound} | " + " | ".join(
                f"{100 * cell[0]:.0f}% ({cell[1]})" if cell else "-"
                for cell in cells) + " |")
    return out


def report_text(songs: list[dict], kept: dict, models) -> str:
    rows = {part: [(song["name"], {name: kept[song["name"]].get(name) or []
                                   for name in ("whisper", "parakeet",
                                                "murmel")},
                    str(song["truth"]).split()) for song in songs
                   if song["part"] == part and
                   (kept.get(song["name"]) or {}).get("whisper")]
            for part in ("tune", "check")}
    every = rows["tune"] + rows["check"]
    out = ["# " + t("e32_title"), "", t("e32_intro").format(
        songs=len(every), tune=len(rows["tune"]),
        check=len(rows["check"])), ""]
    if not every:
        return "\n".join(out + [t("e32_nothing")])
    head = ["| " + " | ".join(t(key) for key in (
        "e32_way", "e32_songs", "e32_right", "e32_extra", "e32_score",
        "e32_more", "e32_margin")) + " |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    out += ["## " + t("e32_sure_title"), "", t("e32_sure_intro"), "",
            "| " + t("e32_sure") + " | Whisper | Parakeet |",
            "| --- | ---: | ---: |"]
    tenths = {name: {low: (words, right) for low, words, right in
                     calibration(every, name)} for name in LISTENERS}
    for step in range(10):
        cells = [tenths[name].get(step / 10) for name in LISTENERS]
        if any(cells):
            out.append(f"| {step * 10}-{step * 10 + 10}% | " + " | ".join(
                f"{cell[1]}/{cell[0]} ({100 * cell[1] / cell[0]:.0f}%)"
                if cell else "-" for cell in cells) + " |")
    # the limits by the songs for choosing, what they are worth by the rest
    learned = Learned(rows["tune"] or every)
    out += _statistics(every, learned)
    tune = measured(rows["tune"] or every, learned)
    check = measured(rows["check"] or every, learned)
    chosen = ("doubt", "drop")
    shown = [way for way in tune if not way.startswith(chosen)]
    for kind in chosen:
        for ending in ("", "+title"):
            tried = [way for way in tune if way.startswith(kind) and
                     way.endswith("+title") == bool(ending)]
            shown.append(max(tried, key=lambda way: tune[way]["score"]))
    out += ["", "## " + t("e32_without_title"), "", t("e32_without_intro"),
            ""] + head
    out += [_row(way, check[way], check["whisper"]) for way in sorted(
        (way for way in shown if way in check),
        key=lambda way: -check[way]["score"])]
    out += ["", "## " + t("e32_llm_title"), "", t("e32_llm_intro"), ""]
    for model in models:
        there = [row for row in every
                 if (kept[row[0]].get("llm") or {}).get(model)]
        there = [row for row in there if all(
            way in kept[row[0]]["llm"][model] for way in ASKED)]
        if not there:
            out += [f"{model}: -", ""]
            continue
        base = _sum([sure_words.counted(truth, [
            item[0] for item in heard["whisper"]])
            for _name, heard, truth in there])
        found: dict = {}
        for name, heard, truth in there:
            for way in ASKED:
                for kind, words in answered(
                        heard, kept[name]["llm"][model][way],
                        sure_words.title_of(name)).items():
                    found.setdefault(f"{model} {way} {kind}", []).append(
                        sure_words.counted(truth, words))
        totals = {way: _sum(each) for way, each in found.items()
                  if len(each) == len(there)}
        out += head + [_row("whisper", base)] + [
            _row(way, totals[way], base) for way in sorted(
                totals, key=lambda way: -totals[way]["score"])] + [""]
    return "\n".join(out)


def run(context, report, cancelled) -> str:
    from . import test_board

    place = Path(context.paths.root) / "nakijken" / "luisteraars"
    place.mkdir(parents=True, exist_ok=True)
    config = dict(DEFAULTS)
    try:
        config.update(json.loads((Path(context.paths.config_dir) /
                                  CONFIG).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        pass
    songs = songs_of(context)[:int(config["songs"])]
    if not songs:
        return t("e32_nothing")
    path = place / "e32.json"
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = {}

    def save() -> None:
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(kept, ensure_ascii=False),
                         encoding="utf-8")
        spare.replace(path)

    try:
        _listened(context, songs, kept, save, cancelled)
        save()
        wrong = []
        if not cancelled():
            wrong = _asked_all(context, songs[:int(config["llm_songs"])],
                               kept, config["models"], save, cancelled)
    finally:
        test_board.done(CODE)
    text = report_text(songs, kept, config["models"])
    if wrong:
        text += "\n" + "\n".join(f"- {line}" for line in wrong)
    (place / "e32.md").write_text(text, encoding="utf-8")
    return text
