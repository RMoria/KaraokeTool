"""v1.0.344: E.34 - new text readers on words of which the text is known.

The owner, 28 December: look for other ways to read the pictures, and
build the tests. Pictures of single words, of karaoke discs and of videos,
with the text they hold for certain:

* **easy** - words the program confirmed itself;
* **hard** - words it could not read, settled by the reviewers;
* **half**, **sung** - a word of a video while it is sung and after.

The two readers of now read every picture while it is cut out
(:func:`settled`): a word stays when one of them has the known text, which
is then written as the picture has it. (v1.0.347, 28 December: of 66
pictures looked at beside their text the capitals were lost and some texts
wrong. v1.0.349: PARSeq alone had passed them, so it had 100 %, and the
own reader had nothing to learn: 99.8 % before, 99.8 % after.) A word of a video is cut
out twice more in the very same place, half sung and sung
(:func:`still_there`) - there PARSeq had 80 % of the words, RapidOCR 97 %.

One in five fonts of the discs and one in five videos (:func:`held_out`)
are for testing only; the rest is what the program's own reader learns
from (E.35, :mod:`modules.own_reader`), so no test ever holds a letter
shape it learned.

The helpers cut the words out (:func:`make_round`); then every reader of
:data:`READERS` reads the same test words (:func:`read_round`): those the
program has, OpenOCR v2 (July 2026, 229 languages), two small models that
look at the picture (PaddleOCR-VL-1.6, GLM-OCR; both under a billion
parameters, on the processor with llama.cpp - 4 s a word on EDE-1PY1TM4,
more than two minutes on a small computer: only those that run the
language models), and the program's own reader
once it learned. ``nakijken/ocr/e34.md`` says how many words each has
right, what it takes, and - what counts for 100 % - how often it is right
where the two readers of now do not agree, and how sure three together
are. Nothing in the program changes by it.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import random
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.34"
MAKE, READ = "word_set_make", "word_set_read"
FOLDER = "word_set"
INDEX = "index.json"
#: How many discs and videos for testing and for learning.
TEST_ITEMS = {"cd": 300, "video": 200}
LEARN_ITEMS = {"cd": 400, "video": 500}
#: Words of one disc or video at most (the hard ones first).
WORDS_EACH = {"test": 8, "learn": 40}
#: Discs and videos in one round.
TOGETHER = {"cd": 10, "video": 3}
#: How many looked at for one that has something.
LOOK_MOST = 12
#: One more: every picture anew.
SET_RULES = 3
#: What a run of before answered does not count (v1.0.349: other words).
SINCE = "1.0.349"
#: A word of a video while it is sung (:func:`_sung_at`).
STAGES = ("half", "sung")
#: Confirmed by somebody who looked at what was offered.
HARD = frozenset({"task", "task_read"})
#: Confirmed by the program itself.
EASY = frozenset({"lyrics", "readers", "line", "both", "lexicon"})

#: reader -> (words in one round, words at most, what the helper needs).
READERS = {
    "parseq": (400, 0, ["parseq"]),
    "rapid3": (400, 0, ["ocr3"]),
    "rapid3_latin": (400, 0, ["ocr3"]),
    "rapid3_medium": (400, 0, ["ocr3"]),
    "openocr2": (400, 0, ["ocr3"]),
    "openocr2_ar": (400, 0, ["ocr3"]),
    "paddle_vl": (75, 900, ["llm_cpu"]),
    "glm_ocr": (75, 900, ["llm_cpu"]),
    "own": (400, 0, ["parseq"]),
}
#: The two readers of now.
NOW = ("parseq", "rapid3")
OPEN_FOLDER = "KaraokeToolOpenOcr"
OPEN_PACKAGE = "openocr-python==0.2.0"
#: The models that look: (repository, model, eyes, what is asked).
LOOKERS = {
    "paddle_vl": ("PaddlePaddle/PaddleOCR-VL-1.6-GGUF",
                  "PaddleOCR-VL-1.6-GGUF.gguf",
                  "PaddleOCR-VL-1.6-GGUF-mmproj.gguf", "OCR:"),
    "glm_ocr": ("ggml-org/GLM-OCR-GGUF", "GLM-OCR-Q8_0.gguf",
                "mmproj-GLM-OCR-Q8_0.gguf", "Text Recognition:")}
LOOK_PORT = 8793
#: One word may take this long; so many in a row without an answer: over.
LOOK_WAIT_S, LOOK_SILENT = 120.0, 3
ROUND_TIMEOUT_S = 2.5 * 3600
OWN_MODEL = "own_parseq.onnx"


def plain(text) -> str:
    from . import text_check

    return text_check.plain(str(text or "")).replace("'", "")


def place(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / FOLDER


def held_out(kind: str, name: str, font: str = "") -> bool:
    """For testing only: one in five fonts of the discs, one in five
    videos."""
    key = f"{kind}|{font or name}"
    return int(hashlib.sha1(key.encode("utf-8")).hexdigest(), 16) % 5 == 0


# -- which words ---------------------------------------------------------------

def _capitals(texts) -> bool:
    """Is (nearly) everything written in capitals?"""
    letters = [ch for text in texts for ch in str(text) if ch.isalpha()]
    return len(letters) >= 4 and \
        sum(ch.isupper() for ch in letters) >= 0.9 * len(letters)


def as_seen(text: str, read: str, capitals: bool) -> str:
    """The text as the picture has it: capitals and marks as the reader
    saw them when it read the same letters, else the text itself."""
    if read and plain(read) == plain(text) and \
            ("'" in read or "'" not in text):
        return read.strip()
    if capitals:
        return text.upper()
    if read[:1].lower() == text[:1].lower():
        return read[:1] + text[1:]
    return text


def disc_words(song: dict) -> list[dict]:
    """``[{"start", "x0", "x1", "truth", "hard", "missed"}]`` of a disc's
    reading; what the reviewers chose counts when a reader had it too,
    else its letters and its lyrics have to say the same."""
    out = []
    for line in song.get("lines") or []:
        seen = {int(row["x0"]): str(row.get("text") or "")
                for row in line.get("ocr") or [] if "x0" in row}
        for word in line.get("words") or []:
            by = str(word.get("confirmed") or "")
            text = str(word.get("text") or "").strip()
            if "x0" not in word or not plain(text) or " " in text or \
                    by not in HARD | EASY:
                continue
            read = plain(seen.get(int(word["x0"]), ""))
            hard = by in HARD
            sure = by == "lyrics" and bool(word.get("exact")) and \
                not word.get("filled")
            if plain(text) != read and not sure and not (
                    hard and plain(text) == plain(word.get("read") or text)):
                continue
            out.append({"start": round(float(line["start"]), 3),
                        "x0": int(word["x0"]), "x1": int(word["x1"]),
                        "truth": text, "hard": hard,
                        "missed": sure and bool(read) and
                        read != plain(text)})
    return out


def _sung_at(word: dict, line: dict) -> dict:
    """``half``: the moment half of the word is sung, ``sung``: it all is
    and its line still stands there."""
    try:
        begin, end = float(word["start"]), float(word["end"])
    except (KeyError, TypeError, ValueError):
        return {}
    out = {}
    if end - begin >= 0.1:
        out["half"] = round((begin + end) / 2, 2)
    after = end + 0.15
    if line.get("vanish") is None or after < float(line["vanish"]) - 0.2:
        out["sung"] = round(after, 2)
    return out


def white_at(line: dict) -> float | None:
    """A moment the line stands there and is not sung yet."""
    words = line.get("words") or []
    box, first = line.get("box"), line.get("appear")
    if not words or not box or len(box) != 4 or first is None:
        return None
    sung = min([float(word["start"]) for word in words
                if word.get("start") is not None] or [float(first) + 1.0])
    return round((float(first) + max(float(first) + 0.2, sung)) / 2, 2)


def video_words(lines: list) -> list[dict]:
    """``[{"at", "box", "count", "index", "truth", "hard"}]`` of a video's
    finish: ``count`` words in ``box``, this one the ``index``-th, still
    white at ``at``."""
    out = []
    for line in lines or []:
        words, box, at = line.get("words") or [], line.get("box"), \
            white_at(line)
        if at is None:
            continue
        for index, word in enumerate(words):
            by = str(word.get("confirmed") or "")
            text = str(word.get("text") or "").strip()
            hard = by in HARD
            read = str(word.get("read") or "")
            if by not in HARD | EASY or not plain(text) or " " in text or \
                    (not hard and read and plain(read) != plain(text)):
                continue
            out.append({"at": at, "box": [int(v) for v in box],
                        "count": len(words), "index": index,
                        "truth": text, "hard": hard,
                        **_sung_at(word, line)})
    return out


def some(words: list[dict], most: int, rng) -> list[dict]:
    """The hard ones first, the rest by lot; every text once."""
    words = list(words)
    rng.shuffle(words)
    words.sort(key=lambda word: 0 if word["hard"] else
               1 if word.get("missed") else 2)
    out, seen = [], set()
    for word in words:
        if word["truth"] in seen:
            continue
        seen.add(word["truth"])
        out.append(word)
        if len(out) >= most:
            break
    return out


def choose(context, cancelled) -> list[dict]:
    """``[{"kind", "part", "name", "path", "words"}]`` from the register."""
    from . import library, song_db, song_store, test_board

    db = library.connect(song_db.path_of(context.paths.config_dir))
    out = []
    wanted = {(kind, part): amount for part, amounts in (
        ("test", TEST_ITEMS), ("learn", LEARN_ITEMS))
        for kind, amount in amounts.items()}
    have: Counter = Counter()
    try:
        # (a video at 100 % is gone; the others lie in several folders)
        videos = {str(name).lower(): path for name, path in db.execute(
            "SELECT name, path FROM file WHERE kind IN ('karafun', 'video')"
            " AND status = 'present'")}
        for kind, places in (("cd", ("karaokecd_read", "karaokecd")),
                             ("video", ("karafun",))):
            rng = random.Random(f"{SET_RULES}|{kind}")
            rows = [(at, name) for at in places for (name,) in db.execute(
                "SELECT name FROM reading WHERE place = ? AND data IS NOT "
                "NULL ORDER BY name", (at,))]
            rng.shuffle(rows)
            most = LOOK_MOST * (wanted[kind, "test"] + wanted[kind, "learn"])
            for at, name in rows[:most]:
                if cancelled() or all(have[kind, part] >= wanted[kind, part]
                                      for part in ("test", "learn")):
                    break
                found = db.execute("SELECT data FROM reading WHERE place = ?"
                                   " AND name = ?", (at, name)).fetchone()
                data = song_store.unpack(found[0]) if found else None
                if not isinstance(data, dict):
                    continue
                if kind == "cd":
                    song = data.get("song") or {}
                    words = disc_words(song)
                    apart = held_out(kind, name, str(song.get("font") or ""))
                    path = db.execute(
                        "SELECT path FROM file WHERE name = ? AND kind = "
                        "'cdg' AND status = 'present' LIMIT 1",
                        (name,)).fetchone()
                    path = path[0] if path else ""
                else:
                    words = video_words(data.get("lines") or [])
                    apart = held_out(kind, name)
                    path = videos.get(str(name).lower(), "")
                part = "test" if apart else "learn"
                words = some(words, WORDS_EACH[part], rng)
                if not words or not path or \
                        have[kind, part] >= wanted[kind, part]:
                    continue
                # at least half of what tests holds words that were hard
                if part == "test" and not any(
                        word["hard"] for word in words):
                    if have[kind, "plain"] * 2 >= wanted[kind, part]:
                        continue
                    have[kind, "plain"] += 1
                have[kind, part] += 1
                out.append({"kind": kind, "part": part, "name": name,
                            "path": path, "words": words})
                if not len(out) % 25:
                    test_board.running(CODE, done=len(out),
                                       total=sum(wanted.values()),
                                       phase=t("e34_phase_choose"))
    finally:
        db.close()
    return out


# -- the pictures ----------------------------------------------------------------

def _png(picture) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    if not isinstance(picture, Image.Image):
        picture = Image.fromarray(picture)
    picture.save(out, "PNG", optimize=True)
    return out.getvalue()


def cut_disc(data: bytes, words: list[dict]) -> list[tuple[dict, bytes]]:
    """The words of a disc as the readers get them (:class:`modules.cdg.
    _Parseq`)."""
    import numpy as np

    from . import cdg

    reading = cdg.read(data)
    if not reading.lines:
        reading = cdg.read(data, redraw=True)
    lines = {f"{line.start:.2f}": line for line in reading.lines}
    masks: dict = {}
    out = []
    for word in words:
        key = f"{float(word['start']):.2f}"
        line = lines.get(key)
        if line is None:
            continue
        if key not in masks:
            masks[key] = cdg.fill(line.last_index, line.background)
        piece = masks[key][:, max(0, word["x0"] - 2):word["x1"] + 3]
        rows = np.nonzero(piece.any(axis=1))[0]
        if not len(rows):
            continue
        piece = piece[max(0, rows[0] - 2):rows[-1] + 3]
        out.append((word, _png(cdg._picture(piece))))
    return out


#: A pixel of a letter not sung yet: every colour at least this bright.
WHITE = 150
#: A pixel of the dark rim around the letters: no colour brighter.
RIM = 60
#: The rim of a word lies where it lay: this much of both is shared.
SAME_RIM = 0.6


def _by_gaps(used, x0: int, count: int) -> list[tuple[int, int]] | None:
    """The ``count`` stretches of columns between the widest gaps."""
    import numpy as np

    columns = np.nonzero(used)[0]
    if not len(columns):
        return None
    edges = [(int(a) + 1, int(b)) for a, b in zip(columns, columns[1:])
             if b - a > 1]
    if len(edges) < count - 1:
        return None
    taken = sorted(sorted(edges, key=lambda gap: gap[0] - gap[1])[:count - 1])
    begins = [int(columns[0])] + [end for _begin, end in taken]
    ends = [begin for begin, _end in taken] + [int(columns[-1]) + 1]
    return [(x0 + begin, x0 + end) for begin, end in zip(begins, ends)]


def _rim(image, box):
    x0, y0, x1, y1 = (max(0, int(value)) for value in box)
    return image[y0:y1, x0:x1].max(axis=2) < RIM


def cut_rim(image, box, count: int) -> list[tuple[int, int]] | None:
    """Where the words lie by what stands inside the dark rim around the
    letters, whatever its colour (349 of 355 lines)."""
    import numpy as np

    rim = _rim(image, box)
    if not rim.any():
        return None

    def before(mask, axis):
        return np.maximum.accumulate(mask, axis=axis)
    inside = ~rim & before(rim, 0) & before(rim, 1) & \
        before(rim[::-1], 0)[::-1] & before(rim[:, ::-1], 1)[:, ::-1]
    return _by_gaps(inside.sum(axis=0) >= 2, max(0, int(box[0])), count)


def still_there(first, later, box) -> bool:
    """Is the word of the picture ``first`` in the same place in
    ``later``? The rim around its letters stays when their colour
    changes."""
    one, other = _rim(first, box), _rim(later, box)
    both = int((one | other).sum())
    return one.sum() >= 30 and int((one & other).sum()) >= SAME_RIM * both


def cut_white(image, box, count: int) -> list[tuple[int, int]] | None:
    """v1.0.347: where the ``count`` words of a line still white lie: the
    widest runs of columns without white cut it. (:func:`modules.
    video_lyrics.cut_words` thickens the edges of the letters, and between
    the words of KaraFun nothing is left then: 18 words of 128.) A wrong cut
    does no harm - PARSeq reads every piece after."""
    import numpy as np

    x0, y0, x1, y1 = (max(0, int(value)) for value in box)
    used = (image[y0:y1, x0:x1].min(axis=2) >= WHITE).any(axis=0)
    return _by_gaps(used, x0, count)


def cut_video(path: Path, words: list[dict]) -> list[tuple[dict, bytes]]:
    """The words of a video, from the picture in which their line is
    still white; ``stages``: the same place while the word is sung."""
    import numpy as np

    from . import video_lyrics as reader

    _length, width, height = reader.video_info(path)
    size = (reader.FRAME_WIDTH, reader.frame_height(width, height))
    pictures: dict = {}

    def frame(moment: float):
        if moment not in pictures:
            found = reader.read_frames(path, moment, 0.2, 10, size)
            pictures[moment] = found[0][1] if found else None
        return pictures[moment]

    out = []
    for word in words:
        image = frame(word["at"])
        if image is None:
            continue
        spans = cut_rim(image, word["box"], word["count"]) or \
            cut_white(image, word["box"], word["count"]) or \
            reader.cut_words(image, tuple(word["box"]), word["count"])
        if not spans:
            continue
        x0, x1 = spans[word["index"]]
        # (with the rim around the letters)
        place = (max(0, x0 - 4), max(0, word["box"][1] - 2), x1 + 4,
                 word["box"][3] + 2)

        def piece(picture) -> bytes:
            return _png(np.ascontiguousarray(
                picture[place[1]:place[3], place[0]:place[2]]))

        stages = {}
        for stage in STAGES:
            later = frame(word[stage]) if stage in word else None
            if later is not None and still_there(image, later, place):
                stages[stage] = piece(later)
        out.append((dict(word, stages=stages), piece(image)))
    return out


def settled(cut: list[tuple[dict, bytes]], *readers
            ) -> list[tuple[dict, bytes]]:
    """The words of one song one of the ``readers`` has right, with their
    text as the picture has it; ``missed``: the first of them (PARSeq) has
    it wrong. (The text alone is no proof: the disc's own letters say
    "Babys" where "Baby," stands.)"""
    import numpy as np
    from PIL import Image

    seen = []
    for word, picture in cut:
        with Image.open(io.BytesIO(picture)) as image:
            pixels = np.asarray(image.convert("RGB"))
        truth = plain(word["truth"])
        texts = [str(read(pixels)).strip() for read in readers]
        seen.append((next((text for text in texts if plain(text) == truth),
                          ""), plain(texts[0]) != truth))
    capitals = _capitals(text for text, _missed in seen)
    return [(dict(word, truth=as_seen(word["truth"], text, capitals),
                  missed=missed), picture)
            for (word, picture), (text, missed) in zip(cut, seen) if text]


def make_round(job: dict, queue, stop) -> dict:
    """On a helper: the words of some discs or videos cut out, in
    ``words.zip``."""
    from .local_copy import fetched

    index, failed, gone = [], "", ""
    readers = [_here_reader(name, None) for name in NOW]
    target = Path(queue.out_dir(job["id"])) / "words.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as box:
        for number, item in enumerate(job["payload"]["items"]):
            if stop is not None and stop():
                return {"cancelled": True}
            try:
                with fetched(queue.root, f"{job['id']}_{number}",
                             [item["path"]]) as (path,):
                    cut = cut_disc(Path(path).read_bytes(), item["words"]) \
                        if item["kind"] == "cd" else \
                        cut_video(Path(path), item["words"])
            except FileNotFoundError as exc:    # (not this computer's fault)
                gone = f"{type(exc).__name__}: {exc}"[:200]
                continue
            except Exception as exc:  # noqa: BLE001 - one song, not the rest
                failed = f"{type(exc).__name__}: {exc}"[:200]
                continue
            for word, picture in settled(cut, *readers):
                for stage, one in [("", picture),
                                   *(word.get("stages") or {}).items()]:
                    name = f"{item['kind']}_{number}_{len(index)}.png"
                    box.writestr(name, one)
                    index.append({"file": name, "truth": word["truth"],
                                  "hard": word["hard"], "kind": item["kind"],
                                  "missed": word["missed"] and not stage,
                                  "stage": stage})
        box.writestr(INDEX, json.dumps(index, ensure_ascii=False))
    if not index:
        # (v1.0.347: three songs whose video was gone, and the computer was
        # passed over for all of them)
        return {"failed": failed} if failed else \
            {"words": 0, "why": gone or "nothing"}
    return {"words": len(index), "file": target.name}


def together(parts: list[Path], target: Path) -> int:
    """The words of all rounds in one file; how many."""
    index = []
    spare = target.with_suffix(".tmp")
    with zipfile.ZipFile(spare, "w") as box:
        for path in parts:
            try:
                with zipfile.ZipFile(path) as part:
                    for entry in json.loads(part.read(INDEX)):
                        name = f"{len(index):06d}.png"
                        box.writestr(name, part.read(entry["file"]))
                        index.append(dict(entry, file=name))
            except (OSError, KeyError, ValueError, zipfile.BadZipFile):
                continue
        # (a language model reads the first ones only: the hard and the
        # sung ones first, then by lot)
        index.sort(key=lambda entry: (
            not (entry["hard"] or entry.get("stage")), hashlib.sha1(
            entry["file"].encode()).hexdigest()))
        box.writestr(INDEX, json.dumps(index, ensure_ascii=False))
    spare.replace(target)
    return len(index)


def pictures(path: Path, begin: int = 0, end: int | None = None) -> list:
    """``[(entry, picture as RGB)]`` of a file of words."""
    import numpy as np
    from PIL import Image

    out = []
    with zipfile.ZipFile(path) as box:
        for entry in json.loads(box.read(INDEX))[begin:end]:
            with Image.open(io.BytesIO(box.read(entry["file"]))) as image:
                out.append((entry, np.asarray(image.convert("RGB"))))
    return out


# -- the readers -----------------------------------------------------------------

OPEN_RUNNER = r'''
def main():
    kind, folder, out = sys.argv[2:5]
    import numpy as np
    from PIL import Image
    # (it has a "tools" of its own, and so has the program)
    sys.path.insert(0, os.path.join(sys.argv[1], "openocr"))
    import tools
    sys.path.pop(0)
    from openocr import OpenOCRv2
    reader = OpenOCRv2(task="rec", kind=kind, use_gpu="false",
                       num_threads=max(1, (os.cpu_count() or 2) // 2))
    names = sorted(os.listdir(folder))
    began = time.monotonic()
    texts = []
    for at in range(0, len(names), 16):
        images = []
        for name in names[at:at + 16]:
            with Image.open(os.path.join(folder, name)) as image:
                images.append(np.asarray(image.convert("RGB")))
        texts += [str(row[0]) for row in reader.recognize(images)]
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"texts": texts, "peak_mb": peak_mb(),
                   "seconds": round(time.monotonic() - began, 2)}, handle)
    return 0

sys.exit(main())
'''


def _open_reader(kind: str, images: list, work: Path) -> dict:
    from . import side_install

    installed = side_install.ensure(OPEN_FOLDER, [OPEN_PACKAGE])
    folder = Path(work) / "words"
    folder.mkdir(parents=True, exist_ok=True)
    for number, image in enumerate(images):
        (folder / f"{number:05d}.png").write_bytes(_png(image))
    return side_install.run_runner(
        OPEN_FOLDER, OPEN_RUNNER, installed["deps"], [kind, folder],
        Path(work) / "found.json", ROUND_TIMEOUT_S)


def _here_reader(name: str, model: Path | None):
    """``picture -> text`` for a reader in the program's own environment."""
    if name in ("parseq", "own"):
        from onnxtr.models import parseq, recognition_predictor

        read = recognition_predictor(
            parseq(model_path=str(model)) if name == "own" else "parseq")
        return lambda image: str(read([image])[0][0])
    from . import video_lyrics

    engine = video_lyrics.make_ocr(name)._engine

    def one(image) -> str:
        found = engine(image[..., ::-1].copy(), use_det=False,
                       use_cls=False, use_rec=True)
        return " ".join(getattr(found, "txts", None) or ())
    return one


def _looker(name: str, images: list, source: str, stop) -> dict:
    """A small model that looks at the picture, with llama.cpp on the
    processor (``source``: ``tools/llm_host.py``, that knows where the
    models and llama.cpp are kept on this computer)."""
    import base64
    import importlib.util
    import os
    import shutil
    import tempfile
    import threading
    import urllib.request

    from . import proc, round_say

    folder = Path(tempfile.mkdtemp(prefix="kt_e34_"))
    server = None
    said: list = []
    try:
        script = folder / "kt_llm_host_e34.py"
        script.write_text(source, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("kt_llm_host_e34",
                                                      script)
        host = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(host)
        host.CPU["on"], host.PORT = True, LOOK_PORT
        host.WORK.mkdir(parents=True, exist_ok=True)
        host.models_on_storage()
        exe, _kept = host.cached_llama()
        repo, model, eyes, question = LOOKERS[name]
        base = f"https://huggingface.co/{repo}/resolve/main/"
        model, _kept = host.cached_model(base + model)
        eyes, _kept = host.cached_model(base + eyes)
        server = proc.start(
            [str(exe), "-m", str(model), "--mmproj", str(eyes), "--port",
             str(LOOK_PORT), "-ngl", "0", "-c", "4096", "--parallel", "1",
             # (a word is small: 9 s instead of 14)
             "--image-min-tokens", "8", "--image-max-tokens", "128",
             "--temp", "0", "--jinja", "-t",
             str(max(1, (os.cpu_count() or 2) // 2))], cwd=str(exe.parent))
        threading.Thread(target=lambda: [
            said.append(str(line).strip()[:200]) or
            (len(said) > 6 and said.pop(0)) for line in server.stdout],
            daemon=True).start()
        if not host.wait_up(server, said):
            return {"failed": ("the model did not start: " +
                               " / ".join(said[-3:]))[:300]}
        texts, silent = [], 0
        began = time.monotonic()
        for number, image in enumerate(images):
            if stop is not None and stop():
                return {"cancelled": True}
            body = json.dumps({
                "temperature": 0, "max_tokens": 24, "messages": [
                    {"role": "user", "content": [
                        {"type": "image_url", "image_url": {
                            "url": "data:image/png;base64," +
                            base64.b64encode(_png(image)).decode()}},
                        {"type": "text", "text": question}]}]}).encode()
            try:
                with urllib.request.urlopen(urllib.request.Request(
                        f"http://127.0.0.1:{LOOK_PORT}/v1/chat/completions",
                        data=body,
                        headers={"Content-Type": "application/json"}),
                        timeout=LOOK_WAIT_S) as answer:
                    found = json.loads(answer.read().decode("utf-8"))
                texts.append(str(found["choices"][0]["message"]["content"]
                                 or "").replace("```markdown", "")
                             .replace("```", "").strip())
                silent = 0
            except (OSError, ValueError, KeyError, IndexError) as exc:
                texts.append("")
                silent += 1
                # (v1.0.348: too slow a computer for it: another one does it)
                if not any(texts) and silent >= LOOK_SILENT - 1:
                    return {"failed": f"{name}: {type(exc).__name__}",
                            "release": True, "no_room": True}
                if silent >= LOOK_SILENT:
                    return {"failed": f"{type(exc).__name__}: {exc} / " +
                            " / ".join(said[-3:])[:200]}
            if not number % 10:
                round_say.tell("round_e34_look", reader=name, number=number,
                               total=len(images))
        return {"texts": texts,
                "seconds": round(time.monotonic() - began, 2)}
    finally:
        if server is not None:
            proc.kill_tree(server)
            proc.finished(server)
        time.sleep(1)
        shutil.rmtree(folder, ignore_errors=True)


def read_round(job: dict, queue, stop) -> dict:
    """On a helper: some test words read by one reader."""
    from . import disk, temp_tidy
    from .local_copy import fetched

    payload = job["payload"]
    name = payload["reader"]
    wanted = [payload["set"]] + ([payload["model"]]
                                 if payload.get("model") else [])
    with fetched(queue.root, job["id"], wanted) as paths, \
            temp_tidy.work_dir("kt_e34_") as work:
        images = [image for _entry, image in pictures(
            paths[0], payload["from"], payload["to"])]
        try:
            if name in LOOKERS:
                return _looker(name, images, payload["host"], stop)
            if name.startswith("openocr2"):
                return _open_reader("ar" if name.endswith("_ar") else "ctc",
                                    images, Path(work))
            read = _here_reader(name, paths[1] if len(paths) > 1 else None)
            read(images[0])                 # (loading is no reading)
            began = time.monotonic()
            texts = [read(image) for image in images]
            return {"texts": texts,
                    "seconds": round(time.monotonic() - began, 2)}
        except disk.NotEnoughRoom as exc:       # another computer does it
            return {"failed": str(exc), "release": True, "no_room": True}
        except Exception as exc:  # noqa: BLE001 - said in the report
            return {"failed": f"{type(exc).__name__}: {exc}"[:300]}


# -- what came of it ---------------------------------------------------------------

def judge(index: list[dict], read: dict[str, dict[int, str]]) -> dict:
    """Per reader: words right by kind; where the two readers of now differ,
    how often it is right; and the words three have alike (it with the two
    of now, two of the three deciding)."""
    out = {}
    for name, texts in read.items():
        row: dict = defaultdict(lambda: [0, 0])
        for at, text in texts.items():
            entry = index[at]
            truth, said = plain(entry["truth"]), plain(text)
            how = entry.get("stage") or ("hard" if entry["hard"] else "easy")
            kind = f"{entry['kind']}_{how}"
            row[kind][0] += said == truth
            row[kind][1] += 1
            both = [plain(read.get(other, {}).get(at)) for other in NOW]
            if not all(both):
                continue
            if both[0] != both[1]:
                row["differ"][0] += said == truth
                row["differ"][1] += 1
            if name in NOW:
                continue
            votes = Counter(both + [said]).most_common(1)[0]
            if votes[0] and votes[1] >= 2:
                row["voted"][0] += votes[0] == truth
                row["voted"][1] += 1
            if votes[0] and votes[1] == 3:
                row["all_three"][0] += votes[0] == truth
                row["all_three"][1] += 1
        out[name] = {key: list(value) for key, value in row.items()}
    return out


def _share(pair) -> str:
    return f"{100.0 * pair[0] / pair[1]:.1f}% ({pair[0]}/{pair[1]})" \
        if pair and pair[1] else "-"


COLUMNS = ("cd_easy", "cd_hard", "video_easy", "video_hard", "video_half",
           "video_sung", "differ", "voted", "all_three")


def report_text(rows: dict, pace: dict, failed: dict) -> str:
    out = [f"# {t('e34_title')}", "", t("e34_intro"), "", t("e34_columns"),
           "|---|" + "---:|" * (len(COLUMNS) + 1)]
    for name in READERS:
        if name in rows:
            out.append("| " + " | ".join(
                [name] + [_share(rows[name].get(key)) for key in COLUMNS] +
                [f"{pace.get(name, 0.0):.2f}"]) + " |")
    for name, why in failed.items():
        out += ["", t("e34_failed").format(reader=name, why=why)]
    return "\n".join(out) + "\n"


def _rounds(context, queue, version, jobs, handlers, on_answer, cancelled,
            phase: str) -> None:
    from . import test_board, work_queue

    done = [0]

    def noted(answer: dict) -> None:
        done[0] += 1
        test_board.running(CODE, done=done[0], total=len(jobs), phase=phase)
        on_answer(answer)

    if jobs:
        test_board.running(CODE, done=0, total=len(jobs), phase=phase)
        work_queue.run_jobs(queue, jobs, version, handlers, noted,
                            cancelled, test=CODE, try_first=False)


def ready(context, queue, version, cancelled) -> bool:
    """The words cut out, once (:data:`SET_RULES`); whether they are
    there. v1.0.345: E.34 and E.35 may start together - the second waits
    for the words of the first."""
    from . import test_board, work_queue

    place(queue).mkdir(parents=True, exist_ok=True)
    lock = work_queue.OwnRoundLock()
    lock.use(place(queue) / "making.lock")
    while not lock.acquire(blocking=False):
        if cancelled():
            return False
        test_board.running(CODE, phase=t("e34_phase_cut"))
        time.sleep(5)
    try:
        return _ready(context, queue, version, cancelled)
    finally:
        lock.release()


def _ready(context, queue, version, cancelled) -> bool:
    import shutil

    from . import work_queue

    folder = place(queue)
    stamp = folder / "set.json"
    try:
        if json.loads(stamp.read_text(encoding="utf-8"))["rules"] == \
                SET_RULES and all((folder / f"{part}.zip").is_file()
                                  for part in ("test", "learn")):
            return True
    except (OSError, ValueError, KeyError):
        pass
    chosen = choose(context, cancelled)
    if cancelled() or not chosen:
        return False
    jobs = []
    for kind, size in TOGETHER.items():
        for part in ("test", "learn"):
            items = [item for item in chosen
                     if item["kind"] == kind and item["part"] == part]
            for at in range(0, len(items), size):
                group = items[at:at + size]
                jobs.append({
                    "id": work_queue.job_id(
                        f"{CODE}|{version}|{kind}|{part}|{at}"),
                    "kind": MAKE, "class": f"e34:{kind}",
                    "needs": ["ffmpeg", "ocr", "ocr3", "parseq"],
                    "label": f"{CODE} {group[0]['name']}"[:60],
                    "payload": {"part": part, "items": [
                        {key: item[key] for key in ("kind", "name", "path",
                                                    "words")}
                        for item in group]}})
    made: dict = {"test": [], "learn": []}
    kept = folder / "parts"
    shutil.rmtree(kept, ignore_errors=True)
    kept.mkdir(parents=True, exist_ok=True)

    def on_answer(answer: dict) -> None:
        result = answer.get("result") or {}
        job = answer["job"]
        if not result.get("words"):
            why = result.get("failed") or result.get("why")
            if why:
                logger.warning(t("log_e34_part_failed"), job["label"], why)
            return
        target = kept / f"{job['id']}.zip"
        try:
            shutil.copyfile(Path(queue.out_dir(job["id"])) /
                            str(result["file"]), target)
            made[job["payload"]["part"]].append(target)
        except OSError as exc:
            logger.warning(t("log_e34_part_failed"), job["label"], exc)

    _rounds(context, queue, version, jobs, {MAKE: make_round}, on_answer,
            cancelled, t("e34_phase_cut"))
    if cancelled() or not made["test"] or not made["learn"]:
        return False
    counts = {part: together(sorted(paths), folder / f"{part}.zip")
              for part, paths in made.items()}
    stamp.write_text(json.dumps(dict(
        counts, rules=SET_RULES, at=time.strftime("%Y-%m-%d %H:%M"))),
        encoding="utf-8")
    shutil.rmtree(kept, ignore_errors=True)
    logger.info(t("log_e34_set"), counts["test"], counts["learn"])
    return True


def relative(queue, path: Path) -> str:
    return Path("..").joinpath(Path(path).relative_to(
        queue.root.parent)).as_posix()


def test_words(queue) -> list[dict]:
    with zipfile.ZipFile(place(queue) / "test.zip") as box:
        return json.loads(box.read(INDEX))


def run(context, report, cancelled) -> str:
    from . import __version__, work_queue

    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={MAKE, READ}, least=SINCE)
    if not ready(context, queue, version, cancelled):
        return t("e34_no_set")
    folder = place(queue)
    index = test_words(queue)
    kept_file = folder / "read.json"
    own = folder / OWN_MODEL
    own_stamp = str(round(own.stat().st_mtime)) if own.is_file() else ""
    try:
        kept = json.loads(kept_file.read_text(encoding="utf-8"))
        if kept.get("words") != len(index):
            kept = {}
    except (OSError, ValueError, AttributeError):
        kept = {}
    kept.setdefault("words", len(index))
    readers = kept.setdefault("readers", {})
    if kept.get("own") != own_stamp:
        readers.pop("own", None)            # it learned more since
        kept["own"] = own_stamp
    try:
        source = (Path(context.paths.root) / "tools" / "llm_host.py"
                  ).read_text(encoding="utf-8")
    except OSError:
        source = ""
    jobs = []
    for name, (size, most, needs) in READERS.items():
        if name == "own" and not own_stamp or \
                name in LOOKERS and not source:
            continue
        have = readers.setdefault(name, {"texts": {}, "seconds": 0.0})
        for at in range(0, min(most or len(index), len(index)), size):
            end = min(at + size, len(index))
            if str(at) in have["texts"]:
                continue
            payload = {"reader": name, "set": relative(
                queue, folder / "test.zip"), "from": at, "to": end}
            if name == "own":
                payload["model"] = relative(queue, own)
            if name in LOOKERS:
                payload["host"] = source
            jobs.append({
                "id": work_queue.job_id(
                    f"{CODE}|{version}|{name}|{at}|"
                    f"{own_stamp if name == 'own' else ''}"),
                "kind": READ, "class": f"e34:{name}",
                "needs": needs + (["ram8"]
                                  if name in LOOKERS else []),
                "label": f"{CODE} {name} {at}", "payload": payload})
    failed: dict = {}

    def on_answer(answer: dict) -> None:
        payload = answer["job"]["payload"]
        result = answer.get("result") or {}
        if result.get("texts") is None:
            failed[payload["reader"]] = str(result.get("failed") or "-")
            return
        have = readers[payload["reader"]]
        have["texts"][str(payload["from"])] = result["texts"]
        have["seconds"] += float(result.get("seconds") or 0.0)
        kept_file.write_text(json.dumps(kept, ensure_ascii=False),
                             encoding="utf-8")

    # one reader after the other: one that does not work stops itself alone
    for name in READERS:
        mine = [job for job in jobs if job["payload"]["reader"] == name]
        if cancelled():
            break
        try:
            _rounds(context, queue, version, mine, {READ: read_round},
                    on_answer, cancelled,
                    f"{t('e34_phase_read')}: {name}")
        except work_queue.StoppedEarly as exc:
            failed.setdefault(name, str(exc).splitlines()[0])
            logger.warning(t("log_e34_reader_failed"), name, failed[name])
    read = {name: {int(at) + n: text for at, texts in have["texts"].items()
                   for n, text in enumerate(texts)}
            for name, have in readers.items() if have["texts"]}
    rows = judge(index, read)
    pace = {name: readers[name]["seconds"] / max(1, len(texts))
            for name, texts in read.items()}
    text = report_text(rows, pace, failed)
    target = Path(context.paths.root) / "nakijken" / "ocr" / "e34.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    logger.info(t("log_e34_done"), target)
    return text
