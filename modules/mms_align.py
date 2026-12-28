"""A second forced aligner: MMS (v1.0.53, B758).

WhisperX lays known text on the voice with a wav2vec2 model per
language. ``torchaudio`` (already installed with WhisperX) carries
another one: MMS_FA, trained on more than a thousand languages. It does
not have to understand the words, only to place their letters - and it
errs elsewhere than WhisperX does. Where both place a word close
together, their middle is likely nearer the truth than either; where
they differ much, neither is trusted more than before.

The model (about 1.2 GB) is downloaded once by torchaudio, on the
computer that first needs it.
"""
from __future__ import annotations

import logging
import unicodedata
from pathlib import Path
from typing import Sequence

from .translations import t

logger = logging.getLogger(__name__)

RATE = 16_000
#: Two aligners further apart than this on a word: keep the first's time.
AGREE_S = 0.30

_bundle = None
#: v1.0.55 (B764): MMS was skipped for want of room on this computer.
skipped_room = False


def is_available() -> bool:
    try:
        import torchaudio

        # v1.0.57: torchaudio 2.9 drops forced_align (it says so in a
        # warning); without it there is no second aligner, quietly
        import torchaudio.functional as functional

        return hasattr(torchaudio, "pipelines") and \
            hasattr(torchaudio.pipelines, "MMS_FA") and \
            hasattr(functional, "forced_align")
    except Exception:  # noqa: BLE001 - not there, or broken
        return False


def romanize(word: str) -> str:
    """The letters MMS knows: a-z and the apostrophe."""
    plain = unicodedata.normalize("NFKD", str(word).lower())
    return "".join(ch for ch in plain if "a" <= ch <= "z" or ch == "'")


#: The MMS model to download (GB, with room for unpacking).
MODEL_GB = 1.3


def _model_there() -> bool:
    try:
        import torch

        folder = Path(torch.hub.get_dir()) / "checkpoints"
        return any(path.stat().st_size > 1e9 for path in folder.glob("*"))
    except Exception:  # noqa: BLE001 - not known: check the room
        return False


def _parts():
    global _bundle
    if _bundle is None:
        import torchaudio

        if not _model_there():
            import torch

            from . import disk

            global skipped_room
            try:
                disk.check(torch.hub.get_dir(), MODEL_GB, "MMS")
            except disk.NotEnoughRoom:
                skipped_room = True
                raise
        bundle = torchaudio.pipelines.MMS_FA
        # v1.0.100 (31 October: "Tensor on device meta" on every song of
        # 1.5.22): built while another thread loaded WhisperX's aligner,
        # whose loading makes new layers empty ("meta") for a moment - the
        # model then stayed empty. One model load at a time, and an empty
        # model is made again.
        from .word_alignment import _LOAD_LOCK

        with _LOAD_LOCK:
            model = bundle.get_model(with_star=False)
            if _empty(model):
                model = bundle.get_model(with_star=False)
            _bundle = (model, bundle.get_tokenizer(), bundle.get_aligner())
    elif _empty(_bundle[0]):
        _bundle = None
        return _parts()
    return _bundle


def release() -> None:
    """v1.0.338: the model out of the memory (another one comes after it)."""
    import gc

    global _bundle
    _bundle = None
    gc.collect()


def _empty(model) -> bool:
    """Does the model hold parameters without data (on "meta")?"""
    try:
        return any(param.device.type == "meta"
                   for param in model.parameters())
    except Exception:  # noqa: BLE001 - not a torch model (a test)
        return False


def align(audio, spans: Sequence[tuple[float, float, Sequence[str]]]
          ) -> list[list]:
    """``[(low, high, words)]`` on a mono 16 kHz array -> per span the
    placed words ``[text, start, end, score]`` (seconds of the audio)."""
    import torch

    model, tokenizer, aligner = _parts()
    out: list[list] = []
    for low, high, words in spans:
        kept = [(w, romanize(w)) for w in words]
        kept = [(w, r) for w, r in kept if r]
        a, b = max(0, int(low * RATE)), min(len(audio), int(high * RATE))
        if not kept or b - a < RATE // 4:
            out.append([])
            continue
        try:
            wave = torch.as_tensor(audio[a:b], dtype=torch.float32)[None]
            with torch.inference_mode():
                emission, _ = model(wave)
            import warnings

            with warnings.catch_warnings():
                # the deprecation of forced_align, said on every span
                warnings.simplefilter("ignore", UserWarning)
                pieces = aligner(emission[0],
                                 tokenizer([r for _w, r in kept]))
        except Exception:  # noqa: BLE001 - one span
            logger.debug(t("log_mms_failed"), exc_info=True)
            out.append([])
            continue
        step = (b - a) / emission.size(1) / RATE
        found = []
        for (word, _r), letters in zip(kept, pieces):
            if not letters:
                continue
            score = sum(float(p.score) * (p.end - p.start) for p in letters) \
                / max(1, sum(p.end - p.start for p in letters))
            found.append([word, low + letters[0].start * step,
                          low + letters[-1].end * step, score])
        out.append(found)
    return out


def together(first: Sequence, second: Sequence) -> list[list]:
    """B758: one list of words from two aligners: where both placed a
    word within :data:`AGREE_S`, their middle; else the first's."""
    import difflib

    def letters(item):
        return romanize(item[0])

    out = [list(item) for item in first]
    matcher = difflib.SequenceMatcher(None, [letters(i) for i in first],
                                      [letters(i) for i in second],
                                      autojunk=False)
    for block in matcher.get_matching_blocks():
        for n in range(block.size):
            mine, theirs = out[block.a + n], second[block.b + n]
            if abs(mine[1] - theirs[1]) <= AGREE_S:
                mine[1] = round((mine[1] + theirs[1]) / 2.0, 3)
                mine[2] = round(max(mine[1] + 0.04,
                                    (mine[2] + theirs[2]) / 2.0), 3)
    return out
