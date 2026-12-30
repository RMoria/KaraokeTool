"""v1.0.344: E.35 - the program's own text reader, taught on its own words.

The owner, 28 December: "Eigen lezer bijleren is ook zeker belangrijk".

PARSeq, the reader the program uses, learned on photographs and print. Here
it learns on: karaoke letters, from the pictures of words of which the text
is certain (:mod:`modules.word_set`; fonts and videos apart for testing).
A helper teaches it for :data:`MINUTES` at a time (docTR's PARSeq with
PyTorch, installed beside the program), measures it on words of the
learning set it did not learn from, and hands it back; it goes on from the
best so far until :data:`GIVE_UP` turns brought nothing, at most
:data:`TURNS`. What comes out is an ONNX file the program's own PARSeq
reader (onnxtr) can load.

Whether it reads better is for E.34 to say, on fonts and videos it never
saw. Nothing in the program uses it until the owner says so.
"""
from __future__ import annotations

import json
import logging
import shutil
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.35"
JOB_KIND = "own_reader_learn"
FOLDER = "KaraokeToolDocTr"
PACKAGE = "python-doctr==1.1.0"
#: What docTR needs besides the program's own (its own requirements would
#: bring a second PyTorch and OpenCV).
WITH = ("h5py", "validators", "langdetect", "pyclipper", "shapely",
        "anyascii", "onnx", "scipy", "huggingface-hub<1.0")
#: One turn, the turns at most, and so many without a gain end it.
MINUTES, TURNS, GIVE_UP = 50, 10, 2
STATE, BEST = "own_reader.json", "own_reader.pt"
TIMEOUT_S = 2.5 * 3600

RUNNER = r'''
def main():
    words, start, folder, minutes, turn, out = sys.argv[2:8]
    minutes, turn = float(minutes), int(turn)
    import io, math, random, zipfile
    import numpy as np
    import torch
    from PIL import Image, ImageFilter
    from doctr.models.preprocessor import PreProcessor
    from doctr.models.recognition.parseq.pytorch import parseq
    torch.set_num_threads(max(1, (os.cpu_count() or 2) - 1))
    rng = random.Random(turn)
    model = parseq(pretrained=not os.path.isfile(start))
    if os.path.isfile(start):
        model.load_state_dict({k: v.float() if v.is_floating_point() else v
                               for k, v in torch.load(
                                   start, map_location="cpu",
                                   weights_only=True).items()})
    known = set(model.vocab)
    box = zipfile.ZipFile(words)
    entries = [e for e in json.loads(box.read("index.json"))
               if e["truth"] and len(e["truth"]) < model.max_length
               and set(e["truth"]) <= known]
    entries.sort(key=lambda e: e["file"])
    apart = [e for n, e in enumerate(entries) if n % 20 == 0][:1200]
    learn = [e for n, e in enumerate(entries) if n % 20]
    # the hard words count double
    learn += [e for e in learn if e["hard"] or e.get("missed")]
    ready = PreProcessor((32, 128), 32, mean=model.cfg["mean"],
                         std=model.cfg["std"], preserve_aspect_ratio=True)

    def picture(entry):
        return Image.open(io.BytesIO(box.read(entry["file"]))).convert("RGB")

    def changed(image, disc):
        width, height = image.size
        if disc:
            if rng.random() < 0.3:              # thicker, thinner
                image = image.filter(rng.choice(
                    (ImageFilter.MinFilter(3), ImageFilter.MaxFilter(3))))
            if rng.random() < 0.5:              # other colours
                grey = np.asarray(image.convert("L"), dtype=np.float32) / 255
                back = np.array([rng.randrange(256) for _ in range(3)])
                front = np.array([rng.randrange(256) for _ in range(3)])
                if abs(int(back.sum()) - int(front.sum())) > 180:
                    image = Image.fromarray((
                        grey[..., None] * back + (1 - grey[..., None]) * front
                    ).astype(np.uint8))
        elif rng.random() < 0.5:                # the singers' colours
            order = [0, 1, 2]
            rng.shuffle(order)
            image = Image.fromarray(np.ascontiguousarray(
                np.asarray(image)[..., order]))
        elif rng.random() < 0.4:
            each = np.asarray(image, dtype=np.float32)
            image = Image.fromarray(np.clip(
                (each - 128) * rng.uniform(0.7, 1.3) + 128 +
                rng.uniform(-30, 30), 0, 255).astype(np.uint8))
        if rng.random() < 0.3:
            image = image.filter(ImageFilter.GaussianBlur(
                rng.uniform(0.3, 1.2)))
        if rng.random() < 0.3:                  # smaller, and back
            factor = rng.uniform(0.35, 0.8)
            image = image.resize((max(4, int(width * factor)),
                                  max(4, int(height * factor))))
        if rng.random() < 0.3:                  # wider, narrower
            image = image.resize((max(4, int(
                image.size[0] * rng.uniform(0.85, 1.2))), image.size[1]))
        return image

    def tensors(images):
        return torch.cat(list(ready([np.asarray(i) for i in images])))

    def plain(text):
        return "".join(ch for ch in text.lower() if ch.isalnum())

    def measured():
        model.eval()
        right = 0
        with torch.no_grad():
            for at in range(0, len(apart), 32):
                part = apart[at:at + 32]
                found = model(tensors([picture(e) for e in part]),
                              return_preds=True)["preds"]
                right += sum(plain(f[0]) == plain(e["truth"])
                             for f, e in zip(found, part))
        return right / max(1, len(apart))

    began = time.monotonic()
    before = measured()
    print(f"before {before:.4f} of {len(apart)}, learns from {len(learn)}",
          flush=True)
    rate = 6e-5 * (0.75 ** turn)
    turner = torch.optim.AdamW(model.parameters(), rate, weight_decay=0.01)
    model.train()
    steps, losses = 0, []
    size = 32
    while (time.monotonic() - began) / 60 < minutes:
        part = [learn[rng.randrange(len(learn))] for _ in range(size)]
        images = [changed(picture(e), e["kind"] == "cd") for e in part]
        for group in turner.param_groups:       # a slow begin
            group["lr"] = rate * min(1.0, (steps + 1) / 50)
        loss = model(tensors(images), [e["truth"] for e in part])["loss"]
        turner.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        turner.step()
        steps += 1
        losses.append(float(loss.item()))
        if steps % 25 == 0:
            print(f"step {steps} loss {sum(losses[-25:]) / 25:.4f}",
                  flush=True)
    after = measured()
    torch.save({k: v.half() if v.is_floating_point() else v
                for k, v in model.state_dict().items()},
               os.path.join(folder, "own_reader.pt"))
    model.exportable = True
    torch.onnx.export(model, torch.rand(1, 3, 32, 128),
                      os.path.join(folder, "own_parseq.onnx"),
                      input_names=["input"], output_names=["logits"],
                      dynamic_axes={"input": {0: "batch"},
                                    "logits": {0: "batch"}},
                      opset_version=17, dynamo=False)
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"before": before, "after": after, "steps": steps,
                   "loss": round(sum(losses[-50:]) / max(1, len(
                       losses[-50:])), 4),
                   "words": len(learn), "peak_mb": peak_mb(),
                   "seconds": round(time.monotonic() - began)}, handle)
    return 0

sys.exit(main())
'''


def installed() -> dict:
    from . import side_install

    return side_install.ensure(FOLDER, [PACKAGE], keep=side_install.KEEP |
                               {"onnx", "scipy", "h5py", "pyclipper",
                                "shapely", "langdetect", "anyascii",
                                "validators", "huggingface-hub",
                                "opencv-python", "pypdfium2", "rapidfuzz",
                                "pillow", "tqdm"}, with_deps=WITH)


def run_round(job: dict, queue, stop) -> dict:
    """On a helper: one turn of teaching."""
    from . import disk, side_install, temp_tidy
    from .local_copy import fetched
    from .word_set import OWN_MODEL

    payload = job["payload"]
    wanted = [payload["set"]] + ([payload["start"]]
                                 if payload.get("start") else [])
    out = Path(queue.out_dir(job["id"]))
    out.mkdir(parents=True, exist_ok=True)
    with fetched(queue.root, job["id"], wanted) as paths, \
            temp_tidy.work_dir("kt_e35_") as work:
        try:
            found = side_install.run_runner(
                FOLDER, RUNNER, installed()["deps"],
                [paths[0], paths[1] if len(paths) > 1 else "-", work,
                 payload["minutes"], payload["turn"]],
                Path(work) / "found.json", TIMEOUT_S)
        except disk.NotEnoughRoom as exc:       # another computer does it
            return {"failed": str(exc), "release": True, "no_room": True}
        except Exception as exc:  # noqa: BLE001 - said in the report
            return {"failed": f"{type(exc).__name__}: {exc}"[:300]}
        if "failed" in found:
            return found
        for name in (BEST, OWN_MODEL):
            shutil.copyfile(Path(work) / name, out / name)
    return found


def better(state: dict, found: dict) -> bool:
    """Is what came back the best so far?"""
    return float(found.get("after") or 0) > float(state.get("best") or 0)


def report_text(state: dict) -> str:
    out = [f"# {t('e35_title')}", "", t("e35_intro"), "",
           t("e35_columns"), "|---:|---:|---:|---:|---:|"]
    for number, turn in enumerate(state.get("turns") or [], 1):
        out.append(f"| {number} | {100 * turn['before']:.1f}% | "
                   f"{100 * turn['after']:.1f}% | {turn['steps']} | "
                   f"{turn['loss']} |")
    return "\n".join(out) + "\n"


def run(context, report, cancelled) -> str:
    from . import __version__, test_board, word_set, work_queue

    queue = work_queue.queue_for(context).ensure()
    # (the pictures are E.34's: made here when it did not run yet)
    if not word_set.ready(context, queue, work_queue.run_version(
            queue, word_set.CODE, __version__, False,
            kinds={word_set.MAKE, word_set.READ},
            least=word_set.SINCE), cancelled):
        return t("e34_no_set")
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={JOB_KIND})
    folder = word_set.place(queue)
    state_file = folder / STATE
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if state.get("set") != word_set.SET_RULES:
            state = {}
            # (what it learned came from the words of before)
            for name in (BEST, word_set.OWN_MODEL):
                (folder / name).unlink(missing_ok=True)
    except (OSError, ValueError, AttributeError):
        state = {}
    state.setdefault("set", word_set.SET_RULES)
    turns = state.setdefault("turns", [])
    why = ""
    while not cancelled() and len(turns) < TURNS and \
            int(state.get("without") or 0) < GIVE_UP:
        number = len(turns)
        test_board.running(CODE, done=number, total=TURNS,
                           phase=t("e35_phase"))
        payload = {"turn": number, "minutes": MINUTES,
                   "set": word_set.relative(queue, folder / "learn.zip")}
        if (folder / BEST).is_file():
            payload["start"] = word_set.relative(queue, folder / BEST)
        answers: list[dict] = []
        work_queue.run_jobs(queue, [{
            "id": work_queue.job_id(f"{CODE}|{version}|{number}|"
                                    f"{state.get('best')}"),
            "kind": JOB_KIND, "class": "e35:learn",
            "needs": ["demucs", "ram8"],
            "label": f"{CODE} {number + 1}", "payload": payload}],
            version, {JOB_KIND: run_round}, answers.append, cancelled,
            test=CODE, try_first=False)
        found = (answers[0].get("result") or {}) if answers else {}
        if "after" not in found:
            why = str(found.get("failed") or "")
            break
        turns.append({key: found.get(key) for key in
                      ("before", "after", "steps", "loss", "words",
                       "seconds", "peak_mb")})
        state.setdefault("best", found["before"])
        if better(state, found):
            made = Path(queue.out_dir(answers[0]["job"]["id"]))
            for name in (BEST, word_set.OWN_MODEL):
                spare = folder / (name + ".tmp")
                shutil.copyfile(made / name, spare)
                spare.replace(folder / name)
            state.update(best=found["after"], without=0)
        else:
            state["without"] = int(state.get("without") or 0) + 1
        state["at"] = time.strftime("%Y-%m-%d %H:%M")
        state_file.write_text(json.dumps(state, indent=1),
                              encoding="utf-8")
        logger.info(t("log_e35_turn"), number + 1,
                    100 * found["before"], 100 * found["after"])
    text = report_text(state)
    if why:
        text += "\n" + t("e34_failed").format(reader=CODE, why=why) + "\n"
    target = Path(context.paths.root) / "nakijken" / "ocr" / "e35.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return text
