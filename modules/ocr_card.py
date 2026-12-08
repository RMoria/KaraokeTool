"""v1.0.216: the text readers (RapidOCR, PARSeq) on the graphics card.

The owner, 3 December: tasks on the card where it gains more than 5 %.
E.17 on Pav's GTX 1650 (onnxruntime-gpu 1.22, cuDNN 9.1): the readers of
K.6 2.25x as fast, the same words - with cuDNN looking for its way of
computing by a rule of thumb (``HEURISTIC``) and no extra workspace; its
default (an exhaustive search) made the card slower than the processor
and the newest cuDNN failed on that card.

In a round the mixed lane runs on the card (``KT_OCR_CARD``, see
``tools/helper.py``) every onnxruntime session the readers make gets the
card with those settings (:func:`use_card_if_asked`); anywhere else
nothing changes.
"""
from __future__ import annotations

import os

#: The settings of cuDNN that made the GTX 1650 fast.
CUDA_OPTIONS = {"cudnn_conv_algo_search": "HEURISTIC",
                "cudnn_conv_use_max_workspace": "0"}
_DONE: list = []


def use_card_if_asked() -> bool:
    """In a round on the card: onnxruntime's sessions there from now on;
    whether so."""
    if os.environ.get("KT_OCR_CARD") != "1":
        return False
    if _DONE:
        return True
    try:
        import onnxruntime as ort
    except ImportError:
        return False
    if "CUDAExecutionProvider" not in ort.get_available_providers():
        return False
    from . import cuda

    cuda.add_cuda_libraries()
    plain = ort.InferenceSession

    def session(path, sess_options=None, providers=None,
                provider_options=None, **kwargs):
        return plain(path, sess_options=sess_options, providers=[
            ("CUDAExecutionProvider", dict(CUDA_OPTIONS)),
            "CPUExecutionProvider"], **kwargs)

    ort.InferenceSession = session
    _DONE.append(plain)
    return True
