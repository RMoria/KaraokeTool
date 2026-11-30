"""v1.0.103: C.3's learning in a process of its own.

The owner (2 November): the tasks on the computer of the program go in a
process of their own - the window hung for hours while C.3 learned in the
program (pure Python; the window did not get its turn). The program
writes a job (the glyph table, the discs and their lyrics), this process
learns from every disc, keeps the table every :data:`SAVE_EVERY` discs
and says how far it is on its output ("<done> <total>"); the program then
loads the table it left.

    python -m modules.cdg_learn_child job.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SAVE_EVERY = 500


def learn_job(job_path: Path, say=print) -> int:
    from . import cdg_glyphs, cdg_survey, cdg_text
    from .karafun_check import reference_from

    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    table_file = Path(job["table"])
    table = cdg_glyphs.Table.load(table_file)
    folder = Path(job["discs_folder"])
    items = job["items"]
    learned = 0
    for number, item in enumerate(items, 1):
        disc = folder / item["disc"]
        try:
            kept = cdg_text.load(folder, disc)
            if kept and kept.get("song"):
                learned += cdg_survey.learn(table, disc, kept["song"],
                                            reference_from(item.get("lyrics")))
        except Exception as exc:  # noqa: BLE001 - one disc, not the rest
            say(f"WARNING {item.get('disc')}: {exc}"[:300])
        if number % SAVE_EVERY == 0:
            table.save(table_file)
        say(f"{number} {len(items)}", )
    table.save(table_file)
    return learned


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    learn_job(Path(args[0]), say=lambda text: print(text, flush=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
