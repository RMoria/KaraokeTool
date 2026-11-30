"""C.4: karaoke CDs to videos, drawn straight from the disc (v1.0.68).

v1.0.83 (the owner: "dus ook alles wat naar de 100% goed map was gegaan
en die op onze manier gemaakt kunnen worden. Haal het bij test weg, en
zet het als (laatste) knop op tab2"; "Het video maken ook via helpers
natuurlijk ... Laat me ook een uitvoer map aangeven"): a button on the
video tab; the discs read completely (``karaokecd_read``, with their
``.timing.json``) are made our way - our letters, our sweep, from their
timing (:func:`timed_lines`, :func:`modules.video.render_video`) - the
others straight from the disc; the owner chooses the folder the videos go
to and the quality (:data:`QUALITY`), and sees beforehand about how long
it takes. Every video is a round for the helpers.

The owner chooses the discs (some, or all), the background and the speed
in a window (:class:`ChoiceDialog`, from the test panel); the choice is
kept in ``cdg_videos/order.json`` beside the discs and C.4 makes the
videos: one round per disc on the helpers (the disc, its music, the
background and the font go along), each video into ``cdg_videos`` beside
the discs. A video that is there already is not made again. No project
is made or touched. See :mod:`modules.cdg_render` for how a video is
drawn.

v1.0.84 (the owner: "Ik wil bij "Karaoke-cdg naar video" voor
verschillende mensen wat maken. Ieder met zijn eigen instellingen zoals
achtergrond. Ook moet worden bijgehouden wat er al voor die mensen is
omgezet, wat de bron was ... Een update knop om alle nieuwe dingen erbij
te zetten, verbeteringen door te voeren ... Ook een 'rework' optie"):
the videos are made for a *profile* - a person, with his own background,
letter colours, font, quality and folder (:func:`load_profiles`, in
``config/cdg_video_profiles.json``). Per profile a ledger
(``made.json`` in its folder, :func:`read_ledger`) keeps which video was
made from which source - straight from the disc (``cdg``), from a
KaraFun video read completely (``karafun``, ``karafun_read``) or our way
from a disc read completely (``own``) - with which settings. Three ways
to make (:func:`plan`): *update* (new songs, and a song whose better
source came since: a disc read completely replaces the video made
straight from the disc), *rework* (every video made with other settings
again, besides the update) and *chosen* songs. Per disc the end of its
intro (the title screen, the maker's logo) is kept in
``cdg_text/intro.json`` (:func:`remember_intro`); our intro stands over
it, and a value the owner fixed there is used as it is.
"""
from __future__ import annotations

import hashlib
import json
import logging
import queue as queues
import re
import shutil
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.4"
JOB_KIND = "cdg_video"
#: Beside the discs: where the videos go, and the owner's choice.
FOLDER = "cdg_videos"
ORDER = "order.json"
#: v1.0.111: with the sounds K.1 keeps unchanged (.m4a, .opus, .mka).
AUDIO_SUFFIXES = (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".opus", ".mka")
#: Copies made ahead of the helpers, at most.
AHEAD = 12


def discs_folder(context) -> Path:
    from . import cdg_truth, video_trial

    return Path(video_trial.videos_folder(context)) / cdg_truth.CD_FOLDER


#: v1.0.83: width, height, frames a second and the encoder's speed.
QUALITY = {"fast": (960, 540, 25, "veryfast"),
           "normal": (1280, 720, 50, "veryfast"),
           "best": (1920, 1080, 50, "medium")}
#: Seconds of making per minute of song, when nothing was measured yet.
MAKING_PER_MINUTE = {"fast": 20.0, "normal": 45.0, "best": 120.0}
SONG_MINUTES = 3.5
TIMING_SUFFIX = ".timing.json"


def out_folder(discs: Path, order: dict | None = None) -> Path:
    """Where the videos go: the owner's folder (v1.0.83), else
    ``cdg_videos`` beside the discs."""
    if order and str(order.get("out") or "").strip():
        return Path(str(order["out"]).strip())
    return Path(discs) / FOLDER


def read_folder(discs: Path) -> Path:
    from . import cdg_done

    return cdg_done.read_folder(discs)


def read_discs(discs: Path) -> list[Path]:
    """v1.0.83: the discs read completely, with their timing."""
    folder = read_folder(discs)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir()
                  if p.suffix.lower() == ".cdg" and
                  p.with_name(p.stem + TIMING_SUFFIX).exists())


def is_own(disc: Path) -> bool:
    """Made our way: a disc read completely."""
    return Path(disc).with_name(Path(disc).stem + TIMING_SUFFIX).exists()


def timed_lines(timing: dict) -> tuple[list, dict | None]:
    """v1.0.83: the lines of a ``.timing.json`` as the render wants them,
    and who sings which (:func:`modules.karaoke_text.singers`)."""
    from .timing import Syllable, TimedLine

    lines, sung = [], []
    for line in timing.get("lines") or []:
        syllables = []
        for number, word in enumerate(line.get("words") or []):
            parts = [part for part in word.get("syllables") or []
                     if part.get("text") and part.get("start") is not None]
            if "".join(p["text"] for p in parts) != word.get("text"):
                parts = [{"text": word["text"], "start": word["start"],
                          "end": word["end"]}]
            for piece, part in enumerate(parts):
                text = (" " if number and not piece else "") + part["text"]
                syllables.append(Syllable(text, float(part["start"]),
                                          float(part["end"])))
        if not syllables:
            continue
        index = len(lines)
        lines.append(TimedLine(index=index, text="".join(
            s.text for s in syllables).strip(), crowd=False,
            syllables=tuple(syllables), quality="syllable"))
        if line.get("singer"):
            sung.append([index, str(line["singer"])])
    singers = {"names": dict(timing.get("singers") or {}), "lines": sung} \
        if sung else None
    return lines, singers


def audio_of(disc: Path) -> Path | None:
    for suffix in AUDIO_SUFFIXES + tuple(s.upper() for s in AUDIO_SUFFIXES):
        candidate = Path(disc).with_suffix(suffix)
        if candidate.exists():
            return candidate
    return None


def target_of(discs: Path, disc: Path, order: dict | None = None) -> Path:
    return out_folder(discs, order) / (Path(disc).stem + ".mp4")


def read_order(discs: Path) -> dict | None:
    try:
        found = json.loads((out_folder(discs) / ORDER).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def write_order(discs: Path, order: dict) -> None:
    path = out_folder(discs) / ORDER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(order, ensure_ascii=False, indent=1),
                    encoding="utf-8")


def every_disc(discs: Path) -> list[Path]:
    """The discs in ``karaokecd`` and (v1.0.83) those read completely."""
    from . import cdg_truth

    return cdg_truth.cd_files(discs.parent) + read_discs(discs)


def chosen_discs(discs: Path, order: dict) -> list[Path]:
    """The discs of the order that have music and no video yet."""
    every = every_disc(discs)
    if not order.get("all"):
        wanted = set(order.get("discs") or ())
        every = [disc for disc in every if disc.name in wanted]
    return [disc for disc in every if audio_of(disc) is not None
            and not target_of(discs, disc, order).exists()]


def estimate_s(queue, count: int, quality: str) -> tuple[float, int]:
    """v1.0.83: about how long ``count`` videos take, and on how many
    computers (the helpers there are and this one)."""
    from . import work_queue

    per = None
    if queue is not None:
        try:
            speeds = queue.read_speeds()
            took = [entry[0] / entry[1] for table in speeds.values()
                    for cls, entry in table.items()
                    if cls == f"cdg:video:{quality}" and entry[1]]
            per = sum(took) / len(took) if took else None
            workers = 1 + sum(
                1 for status in queue.active_workers()
                if not str(status.get("worker", "")).endswith(
                    work_queue.OWN_LANE))
        except OSError:
            workers = 1
    else:
        workers = 1
    per = per or MAKING_PER_MINUTE.get(quality, 45.0) * SONG_MINUTES
    return count * per / max(1, workers), workers


# ---------------------------------------------------------------------------
# v1.0.84: profiles, the ledger, what to make
# ---------------------------------------------------------------------------

PROFILES_FILE = "cdg_video_profiles.json"
LEDGER = "made.json"
INTRO_FILE = "intro.json"
#: Which source is better: a video made from a better one replaces it.
SOURCE_RANK = {"cdg": 1, "karafun": 2, "own": 3}
#: What a profile holds; colours empty: as in the video settings.
PROFILE_KEYS = ("background", "font", "color_before", "color_vocal",
                "color_after", "color_background", "quality", "smoother",
                "out")
#: What changes the look (the folder does not).
LOOK_KEYS = tuple(key for key in PROFILE_KEYS if key != "out")
MODES = ("update", "rework", "chosen")


def profiles_path(context) -> Path:
    return Path(context.paths.config_dir) / PROFILES_FILE


def default_profile(discs: Path, order: dict | None = None) -> dict:
    """A first profile: what the window had before profiles (v1.0.83)."""
    order = order or {}
    return {"background": str(order.get("background") or ""), "font": "",
            "color_before": "", "color_vocal": "", "color_after": "",
            "color_background": "",
            "quality": str(order.get("quality") or "normal"),
            "smoother": str(order.get("smoother") or "smooth"),
            "out": str(out_folder(discs, order))}


def load_profiles(context, discs: Path | None = None) -> dict:
    """``{"profiles": {name: profile}, "last": name}``; one profile (the
    old choice) when there is none yet."""
    try:
        found = json.loads(profiles_path(context).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    profiles = found.get("profiles") if isinstance(found, dict) else None
    if not isinstance(profiles, dict) or not profiles:
        discs = discs or discs_folder(context)
        profiles = {t("cdg_videos_profile_default"):
                    default_profile(discs, read_order(discs))}
    for name, profile in list(profiles.items()):
        if not isinstance(profile, dict):
            profiles.pop(name)
            continue
        for key in PROFILE_KEYS:
            profile.setdefault(key, "")
    last = found.get("last") if isinstance(found, dict) else None
    if last not in profiles:
        last = next(iter(profiles))
    return {"profiles": profiles, "last": last}


def save_profiles(context, data: dict) -> None:
    path = profiles_path(context)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                    encoding="utf-8")


def look_key(profile: dict) -> str:
    """What a video's look depends on, as a short name: two videos with
    the same key look the same."""
    plain = {key: str(profile.get(key) or "") for key in LOOK_KEYS}
    return hashlib.sha1(json.dumps(plain, sort_keys=True).encode(
        "utf-8")).hexdigest()[:12]


#: v1.0.89 (the owner asked to keep it per customer, on the storage so
#: this computer does not fill up): the customers' folders beside the
#: store on the network storage.
CUSTOMERS = "KaraokeTool_klanten"


def customers_folder() -> Path | None:
    """Where the customers' videos go by default: beside the store
    (``KT_overflow``) on the network storage, when it is reachable."""
    from . import result_store

    base = result_store.root()
    if base is None:
        return None
    try:
        if not Path(base).is_dir():
            return None
    except OSError:
        return None
    return Path(base).parent / CUSTOMERS


def profile_folder(profile: dict, discs: Path, name: str = "") -> Path:
    if str(profile.get("out") or "").strip():
        return Path(str(profile["out"]).strip())
    store = customers_folder()
    if store is not None:
        return store / (name or "video")
    return Path(discs) / FOLDER / (name or "video")


def read_ledger(folder: Path) -> dict:
    try:
        found = json.loads((Path(folder) / LEDGER).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def write_ledger(folder: Path, ledger: dict) -> None:
    Path(folder).mkdir(parents=True, exist_ok=True)
    spare = Path(folder) / (LEDGER + ".tmp")
    spare.write_text(json.dumps(ledger, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    spare.replace(Path(folder) / LEDGER)


def song_key(name: str) -> str:
    """One song, whatever source and small spelling: lower case,
    ``in'`` as ``ing``, ``&`` as ``and``, only letters, digits and what
    stands between brackets (a version is another song)."""
    text = Path(str(name)).stem.lower().replace("’", "'")
    text = re.sub(r"in'(?=\W|$)", "ing", text).replace("&", "and")
    return re.sub(r"[^a-z0-9()]", "", text)


def karafun_read_discs(discs: Path) -> list[Path]:
    """KaraFun videos read completely (``karafun_read``, with their
    timing and music)."""
    from . import karafun_check

    folder = karafun_check.read_folder(Path(discs).parent)
    if not folder.is_dir():
        return []
    # v1.0.87: K.1 keeps only the sound with the timing (v1.0.111: as it
    # was in the video); a video there from before counts as well, once
    found = {p.stem: p for p in folder.iterdir()
             if p.suffix.lower() in (".mp4", ".mkv", ".avi", ".webm")
             and is_own(p) and audio_of(p) is not None}
    found.update({p.stem: p for p in folder.iterdir()
                  if p.suffix.lower() in karafun_check.SOUND_SUFFIXES
                  and is_own(p)})
    return sorted(found.values())


def source_of(path: Path) -> str:
    path = Path(path)
    if path.suffix.lower() != ".cdg":
        return "karafun"
    return "own" if is_own(path) else "cdg"


def best_sources(discs: Path) -> dict:
    """Per song the best source there is: ``{key: (path, source)}``."""
    best: dict = {}
    every = every_disc(discs) + karafun_read_discs(discs)
    for path in every:
        if audio_of(path) is None:
            continue
        source = source_of(path)
        key = song_key(path.name)
        have = best.get(key)
        if have is None or SOURCE_RANK[source] > SOURCE_RANK[have[1]]:
            best[key] = (path, source)
    return best


def plan(discs: Path, profile: dict, mode: str, chosen=(),
         folder: Path | None = None, best: dict | None = None
         ) -> list[tuple[Path, str, str]]:
    """What to make for a profile: ``(source path, source, why)`` with
    why ``new``, ``better`` (a better source came), ``look`` (made with
    other settings; rework only), ``gone`` (the video is not there any
    more) or ``chosen``."""
    best = best_sources(discs) if best is None else best
    folder = Path(folder) if folder is not None else \
        profile_folder(profile, discs)
    ledger = read_ledger(folder)
    key_now = look_key(profile)
    wanted = None
    if mode == "chosen":
        wanted = {song_key(name) for name in chosen}
    out = []
    for key, (path, source) in sorted(best.items(),
                                      key=lambda item: item[1][0].name):
        if wanted is not None and key not in wanted:
            continue
        made = ledger.get(key)
        if made is None:
            out.append((path, source, "chosen" if wanted else "new"))
            continue
        there = (folder / str(made.get("video") or "")).is_file()
        if SOURCE_RANK.get(source, 0) > SOURCE_RANK.get(
                str(made.get("source")), 0):
            out.append((path, source, "better"))
        elif not there:
            out.append((path, source, "gone"))
        elif mode == "rework" and made.get("look") != key_now:
            out.append((path, source, "look"))
        elif wanted is not None and made.get("look") != key_now:
            out.append((path, source, "chosen"))
    return out


def ledger_summary(discs: Path, profile: dict,
                   folder: Path | None = None) -> dict:
    """For the window: how many were made and from what, and what
    waits."""
    folder = Path(folder) if folder is not None else \
        profile_folder(profile, discs)
    ledger = read_ledger(folder)
    best = best_sources(discs)
    counts = {"made": len(ledger), "cdg": 0, "own": 0, "karafun": 0}
    for entry in ledger.values():
        source = str(entry.get("source"))
        if source in counts:
            counts[source] += 1
    waiting = plan(discs, profile, "rework", folder=folder, best=best)
    for why in ("new", "better", "look", "gone"):
        counts[why] = sum(1 for _p, _s, reason in waiting if reason == why)
    counts["songs"] = len(best)
    return counts


CATALOG = "catalogus"
CATALOG_COLUMNS = ("artist", "title", "version", "language", "duet",
                   "duration", "source", "quality", "video", "made")


def song_facts(discs: Path, disc: Path, result: dict, quality: str) -> dict:
    """v1.0.89: artist, title, version, language, duet and length of a
    song, for the customer's catalogue."""
    from . import song_tags

    facts = dict(song_tags.parse_name(Path(disc).name))
    facts["quality"] = quality
    duration = result.get("duration")
    timing = Path(disc).with_name(Path(disc).stem + TIMING_SUFFIX)
    singers = result.get("singers") or []
    if timing.exists():
        try:
            data = json.loads(timing.read_text(encoding="utf-8"))
            lines = data.get("lines") or []
            if duration is None and lines:
                duration = max(float(line.get("end") or 0) for line in lines)
            singers = singers or list((data.get("singers") or {}))
        except (OSError, ValueError, TypeError):
            pass
    facts["duration"] = round(float(duration), 1) if isinstance(
        duration, (int, float)) else ""
    facts["duet"] = "yes" if len(singers) > 1 or "duet" in str(
        facts.get("version", "")).lower() else ""
    try:
        from . import cdg_text

        languages = json.loads((cdg_text.folder_of(discs) /
                                "languages.json").read_text(encoding="utf-8"))
        facts["language"] = str(languages.get(Path(disc).name, ""))
    except (OSError, ValueError):
        facts["language"] = ""
    return facts


def write_catalog(folder: Path, ledger: dict) -> None:
    """v1.0.89 (the owner: "Bijhouden, ook voor het maken van lijsten en
    misschien een afspeel programma ... wel alvast de voorbereidingen"):
    every video of the customer with what is known of it, as
    ``catalogus.json`` (for a program) and ``catalogus.csv`` (for Excel),
    sorted by artist and title; only videos that are there."""
    import csv

    rows = []
    for entry in ledger.values():
        if not isinstance(entry, dict) or not entry.get("video"):
            continue
        if not (Path(folder) / str(entry["video"])).is_file():
            continue
        rows.append({column: entry.get(column, "")
                     for column in CATALOG_COLUMNS})
    rows.sort(key=lambda row: (str(row["artist"]).lower(),
                               str(row["title"]).lower()))
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        (Path(folder) / f"{CATALOG}.json").write_text(json.dumps(
            {"songs": rows, "made": time.strftime("%Y-%m-%d %H:%M")},
            ensure_ascii=False, indent=1), encoding="utf-8")
        with open(Path(folder) / f"{CATALOG}.csv", "w", encoding="utf-8-sig",
                  newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CATALOG_COLUMNS,
                                    delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
    except OSError:
        pass


def intro_path(discs: Path) -> Path:
    from . import cdg_text

    return cdg_text.folder_of(discs) / INTRO_FILE


def read_intros(discs: Path) -> dict:
    try:
        found = json.loads(intro_path(discs).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def fixed_intro(discs: Path, name: str) -> float | None:
    """The end of the intro of a disc when the owner fixed it."""
    entry = read_intros(discs).get(name)
    if isinstance(entry, dict) and entry.get("fixed") and \
            isinstance(entry.get("intro_end"), (int, float)):
        return float(entry["intro_end"])
    return None


def remember_intro(discs: Path, name: str, found: dict) -> None:
    """Keep where the intro of a disc ends (and its first and last sung
    line); a value the owner fixed stays."""
    if not isinstance(found.get("intro_end"), (int, float)):
        return
    intros = read_intros(discs)
    entry = intros.get(name) if isinstance(intros.get(name), dict) else {}
    if entry.get("fixed"):
        return
    entry.update({key: round(float(found[key]), 2)
                  for key in ("intro_end", "first", "last")
                  if isinstance(found.get(key), (int, float))})
    entry["measured"] = time.strftime("%Y-%m-%d")
    intros[name] = entry
    path = intro_path(discs)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_name(path.name + ".tmp")
        spare.write_text(json.dumps(intros, ensure_ascii=False, indent=1),
                         encoding="utf-8")
        spare.replace(path)
    except OSError:
        pass


def settings_for(context, profile: dict):
    """The video settings with the profile's font and colours over
    them."""
    from dataclasses import replace

    video = context.config.video
    changes = {key: str(profile.get(key) or "") for key in
               ("color_before", "color_vocal", "color_after",
                "color_background") if str(profile.get(key) or "")}
    if str(profile.get("font") or ""):
        changes["font"] = str(profile["font"])
    try:
        return replace(video, **changes)
    except TypeError:
        return video


# ---------------------------------------------------------------------------
# The round
# ---------------------------------------------------------------------------

def run_round(job: dict, queue, stop) -> dict:
    """One disc into a video, here; the video is left beside the
    queue."""
    import tempfile
    import time

    from . import cdg, cdg_render
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,):
        folder = Path(folder)
        names = payload["files"]
        look = cdg_render.Look(**dict(payload["look"]))
        look.background_path = str(folder / names["background"]) \
            if "background" in names else ""
        look.font_path = str(folder / names["font"]) \
            if "font" in names else ""
        with tempfile.TemporaryDirectory(prefix="kt_cdgvideo_",
                                         ignore_cleanup_errors=True) as here:
            local = Path(here) / "video.mp4"
            try:
                if payload.get("mode") == "own":
                    found = _render_own(folder, names, look, payload, local)
                else:
                    found = cdg_render.render(
                        folder / names["cdg"], folder / names["audio"],
                        local, look, payload.get("title", ""),
                        payload.get("artist", ""), stop=stop,
                        intro_end=payload.get("intro_end"))
            except (cdg.CdgError, ValueError, OSError) as exc:
                if stop is not None and stop():
                    return {"cancelled": True}
                return {"failed": str(exc)[:300]}
            except Exception as exc:  # noqa: BLE001 - the render's own
                return {"failed": str(exc)[:300]}
            out = queue.out_dir(job["id"])
            out.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(local, out / "video.mp4")
    found["video"] = "video.mp4"
    found["seconds"] = round(time.monotonic() - began, 1)
    return found


def _render_own(folder: Path, names: dict, look, payload: dict,
                local: Path) -> dict:
    """v1.0.83: a disc read completely made our way, from its timing."""
    from . import video

    timing = json.loads((folder / names["timing"]).read_text(
        encoding="utf-8"))
    lines, singers = timed_lines(timing)
    if not lines:
        raise ValueError(t("cdg_videos_no_timing"))
    palette = {key: tuple(value) if isinstance(value, list) else value
               for key, value in (payload.get("colors") or {}).items()}
    video.render_video(
        lines, folder / names["audio"], None, payload.get("title", ""),
        local, width=look.width, height=look.height, fps=look.fps,
        font_path=look.font_path, colors=palette or None,
        artist=payload.get("artist", ""),
        orig_title=payload.get("title", ""),
        background_path=look.background_path, singers=singers,
        preset=look.preset)
    return {"singers": sorted((singers or {}).get("names") or {})}


# ---------------------------------------------------------------------------
# C.4 itself
# ---------------------------------------------------------------------------

def run(context, report, cancelled) -> str:
    from dataclasses import asdict

    from . import __version__, cdg_render, cdg_truth, test_panel, work_queue
    from .separation_trial import _clear_files, local_capabilities

    discs = discs_folder(context)
    order = read_order(discs)
    if order is None:
        return t("cdg_videos_no_order")
    # v1.0.84: for a profile (the owner's choice of person), else as the
    # v1.0.83 window chose
    data = load_profiles(context, discs)
    name = str(order.get("profile") or "")
    profile = data["profiles"].get(name)
    if profile is None:
        profile = default_profile(discs, order)
        name = ""
    folder = profile_folder(profile, discs, name)
    if name:
        mode = str(order.get("mode") or "update")
        todo_plan = plan(discs, profile, mode, order.get("discs") or (),
                         folder=folder)
    else:
        todo_plan = [(disc, source_of(disc), "chosen")
                     for disc in chosen_discs(discs, order)]
    todo = [entry[0] for entry in todo_plan]
    sources = {entry[0].name: entry[1] for entry in todo_plan}
    settings = settings_for(context, profile)
    look = cdg_render.look_from_settings(
        settings, str(profile.get("background") or ""), None,
        str(profile.get("smoother") or "smooth"))
    # v1.0.83: the owner's quality
    quality = str(profile.get("quality") or "normal")
    if quality in QUALITY:
        look.width, look.height, look.fps, look.preset = QUALITY[quality]
    from . import video

    colors = {key: list(value) if isinstance(value, tuple) else value
              for key, value in video.colors_from_settings(
                  settings).items()}
    key_now = look_key(profile)
    ledger = read_ledger(folder)
    ledger_lock = threading.Lock()
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    made: "queues.Queue" = queues.Queue(maxsize=AHEAD)
    plain = asdict(look)
    plain.pop("background_path", None)
    plain.pop("font_path", None)

    def target_name(disc: Path) -> str:
        entry = ledger.get(song_key(disc.name)) or {}
        return str(entry.get("video") or (disc.stem + ".mp4"))

    def copy_all() -> None:
        for disc in todo:
            if cancelled():
                break
            job_id = work_queue.job_id(f"cdgvideo|{version}|{disc.name}|"
                                       f"{json.dumps(plain, sort_keys=True)}"
                                       f"|{json.dumps(colors, sort_keys=True)}")
            place = queue.files / "cdg_video" / job_id
            names = {}
            own = is_own(disc)
            try:
                place.mkdir(parents=True, exist_ok=True)
                if own:
                    names["timing"] = "timing.json"
                    shutil.copyfile(disc.with_name(disc.stem + TIMING_SUFFIX),
                                    place / "timing.json")
                else:
                    names["cdg"] = "disc.cdg"
                    shutil.copyfile(disc, place / "disc.cdg")
                audio = audio_of(disc)
                names["audio"] = "audio" + audio.suffix.lower()
                shutil.copyfile(audio, place / names["audio"])
                if look.background_path and \
                        Path(look.background_path).exists():
                    names["background"] = "background" + Path(
                        look.background_path).suffix.lower()
                    if not (place / names["background"]).exists():
                        shutil.copyfile(look.background_path,
                                        place / names["background"])
                if look.font_path and Path(look.font_path).exists():
                    names["font"] = "font" + Path(look.font_path).suffix
                    shutil.copyfile(look.font_path, place / names["font"])
            except OSError:
                logger.exception(t("log_cdg_copy_failed"), disc.name)
                continue
            artist, title = cdg_truth.disc_names(disc)
            made.put({"id": job_id, "kind": JOB_KIND,
                      "class": f"cdg:video:{quality}",
                      "needs": ["ffmpeg"], "label": disc.stem[:60],
                      "payload": {"folder": place.relative_to(
                          queue.root).as_posix(), "files": names,
                          "look": plain, "title": title, "artist": artist,
                          "name": disc.name, "video": target_name(disc),
                          "mode": "own" if own else "straight",
                          "intro_end": None if own else
                          fixed_intro(discs, disc.name),
                          "colors": colors}})
        made.put(None)

    finished = [False]

    # v1.0.70 (the owner: in smaller portions): never more than AHEAD
    # rounds of this run out at once - C.3 put 5663 out in one go, and
    # copied 9.6 GB of discs for them
    portion = {"out": 0, "in": 0}

    def feed() -> list | None:
        out = []
        while portion["out"] + len(out) - portion["in"] < AHEAD:
            try:
                job = made.get_nowait()
            except queues.Empty:
                break
            if job is None:
                finished[0] = True
                break
            out.append(job)
        portion["out"] += len(out)
        # v1.0.131: copied all - the feeding is over (see K.1)
        if finished[0] and not out:
            return None
        return out

    steps = test_panel.Steps(report, CODE, len(todo),
                             forecast=work_queue.forecaster(queue, version))
    done: list[str] = []
    failed: list[tuple[str, str]] = []

    def on_answer(answer: dict) -> None:
        portion["in"] += 1
        job = answer["job"]
        result = dict(answer.get("result") or {})
        payload = job["payload"]
        name = payload["name"]
        source = queue.out_dir(job["id"]) / str(result.get("video", ""))
        if result.get("video") and source.is_file():
            target = folder / str(payload.get("video") or
                                  (Path(name).stem + ".mp4"))
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                spare = target.with_name(target.stem + ".part" +
                                         target.suffix)
                shutil.copyfile(source, spare)
                spare.replace(target)
                done.append(name)
                with ledger_lock:
                    ledger[song_key(name)] = {
                        "video": target.name, "source": sources.get(
                            name, payload.get("mode")),
                        "from": name, "look": key_now,
                        "made": time.strftime("%Y-%m-%d %H:%M"),
                        # v1.0.89: what a list or a player wants to know
                        **song_facts(discs, Path(name), result, quality)}
                    write_ledger(folder, ledger)
                    write_catalog(folder, ledger)
            except OSError as exc:
                failed.append((name, str(exc)))
            if payload.get("mode") == "straight":
                remember_intro(discs, name, result)
        else:
            failed.append((name, str(result.get("failed")
                                     or t("vo_no_round"))))
        shutil.rmtree(queue.out_dir(job["id"]), ignore_errors=True)
        shutil.rmtree(queue.root / payload["folder"], ignore_errors=True)
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({answer.get('worker', '')})")

    copier = threading.Thread(target=copy_all, daemon=True)
    copier.start()
    handlers = {JOB_KIND: run_round}
    try:
        if todo:
            work_queue.run_jobs(
                queue, [], version, handlers, on_answer, cancelled,
                local_accept=work_queue.accept_for(local_capabilities(),
                                                   handlers),
                can=sorted(local_capabilities()), test=CODE, feed=feed,
                feed_kinds=[JOB_KIND],
                useful=lambda answer: bool(
                    (answer.get("result") or {}).get("video")))
    finally:
        while copier.is_alive():
            try:
                made.get_nowait()
            except queues.Empty:
                pass
            copier.join(timeout=0.2)
    _clear_files(queue, "cdg_video")
    if name:
        write_catalog(folder, ledger)        # v1.0.89: also what went away
    reasons = {}
    for _path, _source, why in todo_plan:
        reasons[why] = reasons.get(why, 0) + 1
    out = ["## " + t("cdg_videos_title"), "",
           t("cdg_videos_intro").format(asked=len(todo), made=len(done),
                                        failed=len(failed), folder=folder)]
    if name:
        out.append(t("cdg_videos_profile_report").format(
            profile=name, mode=t(f"cdg_videos_mode_{mode}"),
            new=reasons.get("new", 0), better=reasons.get("better", 0),
            look=reasons.get("look", 0), gone=reasons.get("gone", 0),
            chosen=reasons.get("chosen", 0)))
    for disc_name, why in failed[:15]:
        out.append(f"- {disc_name[:60]}: {why[:150]}")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# The owner's choice
# ---------------------------------------------------------------------------

def choose(parent, context) -> bool:
    """The window (v1.0.84): the person (profile) with his background,
    font, letter colours, quality and folder; what to make - update,
    rework or chosen songs - with what was made for him so far and about
    how long it takes. The choice is written beside the discs. True when
    something is to be made."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import (QButtonGroup, QColorDialog, QComboBox,
                                   QDialog, QDialogButtonBox, QFileDialog,
                                   QFormLayout, QGroupBox, QHBoxLayout,
                                   QInputDialog, QLabel, QLineEdit,
                                   QListWidget, QListWidgetItem,
                                   QMessageBox, QPushButton, QRadioButton,
                                   QVBoxLayout)

    from . import fonts, pipeline, test_panel

    discs = discs_folder(context)
    data = load_profiles(context, discs)
    before = read_order(discs) or {}
    best = best_sources(discs)
    dialog = QDialog(parent)
    dialog.setWindowTitle(t("cdg_videos_window"))
    dialog.resize(760, 720)
    layout = QVBoxLayout(dialog)
    explain = QLabel(t("cdg_videos_explain_profiles"))
    explain.setWordWrap(True)
    layout.addWidget(explain)

    # -- the person -------------------------------------------------------
    top = QHBoxLayout()
    top.addWidget(QLabel(t("cdg_videos_profile")))
    people = QComboBox()
    top.addWidget(people, stretch=1)
    add_button = QPushButton(t("cdg_videos_profile_new"))
    rename_button = QPushButton(t("cdg_videos_profile_rename"))
    drop_button = QPushButton(t("cdg_videos_profile_remove"))
    for button in (add_button, rename_button, drop_button):
        top.addWidget(button)
    layout.addLayout(top)
    group = QGroupBox(t("cdg_videos_profile_settings"))
    form = QFormLayout(group)
    background = QComboBox()
    background.addItem(t("cdg_videos_no_background"), "")
    for path in pipeline.stored_backgrounds(context):
        background.addItem(path.stem, str(path))
    form.addRow(t("meta_background"), background)
    font = QComboBox()
    font.addItem(t("cdg_videos_as_settings"), "")
    for label, path in fonts.available_fonts():
        font.addItem(label, path)
    form.addRow(t("cdg_videos_font"), font)
    colour_row = QHBoxLayout()
    colour_buttons = {}
    for key in ("color_before", "color_vocal", "color_after",
                "color_background"):
        button = QPushButton(t(f"cdg_videos_{key}"))
        button.setProperty("value", "")
        colour_buttons[key] = button
        colour_row.addWidget(button)
    reset_colours = QPushButton(t("cdg_videos_colours_reset"))
    colour_row.addWidget(reset_colours)
    form.addRow(t("cdg_videos_colours"), colour_row)
    smoother = QComboBox()
    smoother.addItem(t("cdg_videos_smooth"), "smooth")
    smoother.addItem(t("cdg_videos_xbr"), "xbr")
    form.addRow(t("cdg_videos_smoother"), smoother)
    quality = QComboBox()
    for key in QUALITY:
        width, height, frames, _preset = QUALITY[key]
        quality.addItem(t(f"cdg_videos_quality_{key}").format(
            width=width, height=height, fps=frames), key)
    form.addRow(t("cdg_videos_quality"), quality)
    where_row = QHBoxLayout()
    where = QLineEdit()
    where_row.addWidget(where, stretch=1)
    browse = QPushButton(t("cdg_videos_browse"))
    where_row.addWidget(browse)
    form.addRow(t("cdg_videos_out"), where_row)
    layout.addWidget(group)
    state = QLabel()
    state.setWordWrap(True)
    layout.addWidget(state)

    # -- what to make -----------------------------------------------------
    ways = QButtonGroup(dialog)
    way_buttons = {}
    for mode in MODES:
        button = QRadioButton(t(f"cdg_videos_mode_{mode}_long"))
        ways.addButton(button)
        way_buttons[mode] = button
        layout.addWidget(button)
    way_buttons[str(before.get("mode") or "update")
                if str(before.get("mode") or "update") in MODES
                else "update"].setChecked(True)
    search = QLineEdit()
    search.setPlaceholderText(t("cdg_videos_search"))
    layout.addWidget(search)
    listing = QListWidget()
    kept = set(before.get("discs") or ())
    entries = sorted(best.values(), key=lambda item: item[0].name.lower())
    for path, source in entries:
        item = QListWidgetItem(path.stem + t(f"cdg_videos_source_{source}"))
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if path.name in kept
                           else Qt.CheckState.Unchecked)
        item.setData(Qt.ItemDataRole.UserRole, path.name)
        listing.addItem(item)
    layout.addWidget(listing, stretch=1)
    estimate = QLabel()
    estimate.setWordWrap(True)
    layout.addWidget(estimate)
    try:
        from . import work_queue

        queue = work_queue.queue_for(context)
    except Exception:  # noqa: BLE001 - no queue: this computer alone
        queue = None

    current = {"name": data["last"]}

    def show_colour(key: str) -> None:
        button = colour_buttons[key]
        value = str(button.property("value") or "")
        button.setStyleSheet(f"background-color: {value};" if value else "")
        button.setToolTip(value or t("cdg_videos_as_settings"))

    def gathered() -> dict:
        return {"background": background.currentData() or "",
                "font": font.currentData() or "",
                **{key: str(button.property("value") or "")
                   for key, button in colour_buttons.items()},
                "quality": quality.currentData() or "normal",
                "smoother": smoother.currentData() or "smooth",
                "out": where.text().strip()}

    def put(profile: dict) -> None:
        background.setCurrentIndex(max(0, background.findData(
            profile.get("background") or "")))
        font.setCurrentIndex(max(0, font.findData(profile.get("font")
                                                  or "")))
        for key, button in colour_buttons.items():
            button.setProperty("value", str(profile.get(key) or ""))
            show_colour(key)
        smoother.setCurrentIndex(max(0, smoother.findData(
            profile.get("smoother") or "smooth")))
        quality.setCurrentIndex(max(0, quality.findData(
            profile.get("quality") or "normal")))
        where.setText(str(profile_folder(profile, discs, current["name"])))

    def keep_current() -> None:
        if current["name"] in data["profiles"]:
            data["profiles"][current["name"]] = gathered()

    def fill_people() -> None:
        people.blockSignals(True)
        people.clear()
        for name in data["profiles"]:
            people.addItem(name, name)
        people.setCurrentIndex(max(0, people.findData(current["name"])))
        people.blockSignals(False)
        put(data["profiles"][current["name"]])
        refresh()

    def switch(_index: int) -> None:
        keep_current()
        current["name"] = people.currentData()
        put(data["profiles"][current["name"]])
        refresh()

    def mode_now() -> str:
        for mode, button in way_buttons.items():
            if button.isChecked():
                return mode
        return "update"

    def chosen_names() -> list[str]:
        return [listing.item(n).data(Qt.ItemDataRole.UserRole)
                for n in range(listing.count())
                if listing.item(n).checkState() == Qt.CheckState.Checked]

    def refresh(*_args) -> None:
        profile = gathered()
        folder = Path(where.text().strip() or
                      profile_folder(profile, discs, current["name"]))
        counts = ledger_summary(discs, profile, folder)
        state.setText(t("cdg_videos_profile_state").format(
            name=current["name"], **counts))
        mode = mode_now()
        listing.setEnabled(mode == "chosen")
        search.setEnabled(mode == "chosen")
        todo = plan(discs, profile, mode, chosen_names(), folder=folder,
                    best=best)
        seconds, workers = estimate_s(queue, len(todo),
                                      str(quality.currentData()))
        estimate.setText(t("cdg_videos_estimate").format(
            count=len(todo), own=sum(1 for _p, s, _w in todo if s != "cdg"),
            time=test_panel.duration_text(seconds), workers=workers,
            at=test_panel.finish_text(seconds)))

    def pick_colour(key: str) -> None:
        button = colour_buttons[key]
        start = QColor(str(button.property("value") or "#ffffff"))
        found = QColorDialog.getColor(start, dialog)
        if found.isValid():
            button.setProperty("value", found.name())
            show_colour(key)
            refresh()

    def reset_all_colours() -> None:
        for key, button in colour_buttons.items():
            button.setProperty("value", "")
            show_colour(key)
        refresh()

    def pick_folder() -> None:
        found = QFileDialog.getExistingDirectory(dialog, t("cdg_videos_out"),
                                                 where.text())
        if found:
            where.setText(found)
            refresh()

    def ask_name(title: str, start: str = "") -> str:
        text, ok = QInputDialog.getText(dialog, title,
                                        t("cdg_videos_profile_name"),
                                        text=start)
        text = str(text or "").strip()
        if not ok or not text:
            return ""
        if text in data["profiles"] and text != start:
            QMessageBox.warning(dialog, title,
                                t("cdg_videos_profile_exists"))
            return ""
        return text

    def add_person() -> None:
        name = ask_name(t("cdg_videos_profile_new"))
        if not name:
            return
        keep_current()
        profile = dict(gathered())
        # v1.0.89: a new customer gets his own folder on the storage
        profile["out"] = ""
        data["profiles"][name] = profile
        current["name"] = name
        fill_people()

    def rename_person() -> None:
        old = current["name"]
        name = ask_name(t("cdg_videos_profile_rename"), old)
        if not name or name == old:
            return
        keep_current()
        data["profiles"] = {(name if key == old else key): value
                            for key, value in data["profiles"].items()}
        current["name"] = name
        fill_people()

    def drop_person() -> None:
        if len(data["profiles"]) < 2:
            return
        if QMessageBox.question(dialog, t("cdg_videos_profile_remove"),
                                t("cdg_videos_profile_remove_ask").format(
                                    name=current["name"])) != \
                QMessageBox.StandardButton.Yes:
            return
        data["profiles"].pop(current["name"], None)
        current["name"] = next(iter(data["profiles"]))
        fill_people()

    def filtered(text: str) -> None:
        text = text.strip().lower()
        for number in range(listing.count()):
            item = listing.item(number)
            item.setHidden(bool(text) and text not in item.text().lower())

    for key in colour_buttons:
        colour_buttons[key].clicked.connect(
            lambda _on=False, k=key: pick_colour(k))
    reset_colours.clicked.connect(reset_all_colours)
    browse.clicked.connect(pick_folder)
    add_button.clicked.connect(add_person)
    rename_button.clicked.connect(rename_person)
    drop_button.clicked.connect(drop_person)
    people.currentIndexChanged.connect(switch)
    search.textChanged.connect(filtered)
    for widget in (background, font, smoother, quality):
        widget.currentIndexChanged.connect(refresh)
    where.editingFinished.connect(refresh)
    listing.itemChanged.connect(refresh)
    ways.buttonClicked.connect(refresh)
    fill_people()
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                               | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return False
    keep_current()
    data["last"] = current["name"]
    save_profiles(context, data)
    mode = mode_now()
    names = chosen_names()
    profile = data["profiles"][current["name"]]
    write_order(discs, {"profile": current["name"], "mode": mode,
                        "discs": names,
                        "background": profile.get("background") or "",
                        "quality": profile.get("quality") or "normal",
                        "smoother": profile.get("smoother") or "smooth",
                        "out": profile.get("out") or ""})
    return bool(plan(discs, profile, mode, names,
                     folder=profile_folder(profile, discs,
                                           current["name"]), best=best))
