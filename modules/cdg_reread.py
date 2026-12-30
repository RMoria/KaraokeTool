"""C.12 - the CDs at 100 % read again with today's reader (v1.0.182).

The owner kept, among the open points: CDs at 100 % with an old reading
(``Chicago - All That Jazz`` stood at 100 % with a tesseract reading of 31
October; C.9 found 34 of its 63 lines otherwise). This test takes every
disc in ``karaokecd_read`` whose kept reading is not of the reader of now
(:data:`modules.cdg.READER_VERSION`) and reads it again as C.3 does, in
portions of 500 one after another (:mod:`modules.portions`); the last pass
says per disc whether it is still complete, and what is not comes in
``nakijken_c12.csv``. Nothing is moved or removed.
"""
from __future__ import annotations

from pathlib import Path

from .translations import t

CODE = "C.12"


def old_readings(read_folder: Path) -> list[Path]:
    """The discs at 100 % not read by the reader of now."""
    from . import cdg, cdg_text

    try:
        discs = sorted(entry for entry in Path(read_folder).iterdir()
                       if entry.suffix.lower() == ".cdg")
    except OSError:
        return []
    return [disc for disc in discs
            if not cdg_text.is_kept(read_folder, disc, cdg.READER_VERSION)]


def spoilt(discs_folder: Path, elsewhere) -> list[Path]:
    """v1.0.353: the discs of :func:`modules.cdg_text.read_again` not read
    since, wherever they are."""
    from . import cdg, cdg_survey, cdg_text

    out = []
    for name in sorted(cdg_text.read_again().values()):
        disc = cdg_survey.disc_of(discs_folder, name + ".cdg", elsewhere)
        if disc is not None and not cdg_text.is_kept(
                discs_folder, disc, cdg.READER_VERSION):
            out.append(disc)
    return out


def run(context, report, cancelled) -> str:
    from . import cdg_done, cdg_survey, cdg_truth, portions, video_trial
    from . import work_queue

    discs_folder = Path(video_trial.videos_folder(context)) / \
        cdg_truth.CD_FOLDER
    read_folder = cdg_done.read_folder(discs_folder)
    from . import cd_collection

    # v1.0.354: the spoilt ones first; and the reading of a disc at 100 % is
    # kept by its own folder (every one of them, 9,008, counted as unread)
    old = spoilt(discs_folder, (cd_collection.folder_of(context),))
    had = {disc.name.lower() for disc in old}
    old += [disc for disc in old_readings(read_folder)
            if disc.name.lower() not in had]
    if not old:
        return t("c12_none").format(folder=read_folder)
    queue_root = work_queue.queue_for(context).ensure().root
    chosen, _name, _left = portions.take(queue_root, CODE, old)
    rest = list(old[len(chosen):])

    def more() -> list:
        if not rest:
            return []
        part, _next, _left = portions.take(queue_root, CODE, rest)
        del rest[:len(part)]
        return part

    text = cdg_survey.run(context, report, cancelled, chosen=chosen,
                          code=CODE, fonts=False, more=more)
    if rest and not cancelled():
        portions.again(queue_root, CODE)
    return t("c12_report").format(old=len(old), left=len(rest)) + \
        "\n\n" + text


def build():
    from .test_panel import TestAction

    return TestAction(CODE, "c12_name", "c12_hint", True, run,
                      on_request=True)
