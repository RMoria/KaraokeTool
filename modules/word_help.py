"""v1.0.237: E.19 - help for the problem words without a big model.

The owner, 7 December: "Bestaat er iets dat het interpreteren van de
gelezen/gehoorde tekst beter kan maken. Al is het maar word autocorrect
ofzo in de verschillende talen" - "met word bedoelde ik Microsoft Word
(staat op MainPC)" (its proofing in Dutch, English, Spanish, French,
German, Portuguese is there). E.18 showed the language model on Pav (3B)
choosing the right word in 85 of 150 cases, the nearest lyric word in 121.

E.19 measures, on the same kind of words (a word of a disc at 100 % made
as a reader gets it wrong, :func:`modules.llm_trial.problems`), on this
computer:

* **near** - the lyric word nearest to the two readings (what E.18
  compared with);
* **dict** - the nearest word of the language's word list
  (:mod:`modules.language_packs`);
* **word** - Microsoft Word's spelling suggestions in the song's language
  (through PowerShell, no package needed), the one in the lyrics first;
* **mlm** - a model that fills a gap in a sentence (XLM-RoBERTa base,
  many languages, when ``transformers`` is there): which of all the
  candidates fits the line best;
* **combo** - the nearest lyric word when it is a letter away at most,
  else the gap model.

Right of 150 and seconds a word per way, in the log and in
``nakijken\\llm\\e19.json``.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.19"
WORDS = 150
WORD = re.compile(r"[^\W\d_]+")
#: Word's language numbers.
WORD_LANGUAGES = {"nl": 1043, "en": 1033, "es": 3082, "fr": 1036,
                  "de": 1031, "pt": 2070, "it": 1040}
MLM = "xlm-roberta-base"

#: v1.0.240 (E.19 of 7 December: Word right 0 of 150, its suggestions
#: empty in 0.06 s a word - the call failed and was swallowed): the word is
#: put in a document in the song's language and that range asked for its
#: suggestions; failures are counted and the first said back.
_POWERSHELL = r"""
param([string]$In, [string]$Out)
$ErrorActionPreference = 'Stop'
$items = Get-Content -Raw -Encoding UTF8 $In | ConvertFrom-Json
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$doc = $word.Documents.Add()
$have = @{}
$result = @()
$errors = 0
$first = ''
try {
  foreach ($item in $items) {
    $lang = [int]$item.lang
    if (-not $have.ContainsKey("$lang")) {
      $ok = $false
      try { $ok = [bool]$word.Languages.Item($lang).ActiveSpellingDictionary } catch {}
      $have["$lang"] = $ok
    }
    $found = @()
    foreach ($w in $item.words) {
      try {
        $doc.Content.Text = $w
        $doc.Content.LanguageID = $lang
        $doc.Content.NoProofing = $false
        $range = $doc.Content.Words.Item(1)
        $s = $range.GetSpellingSuggestions()
        foreach ($x in $s) { $found += [string]$x.Name }
      } catch {
        $errors += 1
        if (-not $first) { $first = $_.Exception.Message }
      }
    }
    $result += ,@($found)
  }
} finally {
  $doc.Close([ref]$false)
  $word.Quit()
}
@{ suggestions = $result; languages = $have; errors = $errors; error = $first } | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 $Out
"""


def plain(word: str) -> str:
    return "".join(WORD.findall(str(word))).lower()


def distance(a: str, b: str) -> int:
    """Letters apart; ``?`` (a letter not known) fits any."""
    a, b = a.lower(), b.lower()
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(row[j] + 1, new[j - 1] + 1,
                           row[j - 1] + (x != y and "?" not in (x, y))))
        row = new
    return row[-1]


def nearest(readings: list[str], words) -> tuple[str, int]:
    best, score = "", 99
    for word in words:
        d = min(distance(r, word) for r in readings)
        if d < score or (d == score and best and len(word) < len(best)):
            best, score = word, d
    return best, score


def word_suggestions(items: list[dict], run=None) -> tuple[list, dict]:
    """Word's suggestions for the readings of each item, in its language;
    ``([[suggestion...] per item], {language number: has a dictionary})``.
    Without Word (not Windows, not installed): nothing."""
    import tempfile

    asked = [{"lang": WORD_LANGUAGES.get(item.get("language") or "en",
                                         1033),
              "words": [w.replace("?", "") for w in item["readings"]]}
             for item in items]
    with tempfile.TemporaryDirectory(prefix="kt_word_") as folder:
        script = Path(folder) / "word.ps1"
        given, back = Path(folder) / "in.json", Path(folder) / "out.json"
        script.write_text(_POWERSHELL, encoding="utf-8-sig")
        given.write_text(json.dumps(asked), encoding="utf-8")
        if run is None:
            from . import proc

            def run(command):
                return proc.run(command, timeout=1800, check=False)
        try:
            run(["powershell", "-NoProfile", "-NonInteractive",
                 "-ExecutionPolicy", "Bypass", "-File", str(script),
                 "-In", str(given), "-Out", str(back)])
            found = json.loads(back.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError, subprocess.SubprocessError):
            return [[] for _ in items], {}
    lists = found.get("suggestions") or []
    lists = [[str(x) for x in (entry if isinstance(entry, list)
                               else [entry])] for entry in lists]
    lists += [[] for _ in range(len(items) - len(lists))]
    languages = dict(found.get("languages") or {})
    if found.get("errors"):
        languages["errors"] = int(found.get("errors") or 0)
        languages["error"] = str(found.get("error") or "")[:200]
    return lists, languages


class GapModel:
    """XLM-RoBERTa filling a gap: how well each candidate fits the line
    (the mean log chance of its pieces, one masked at a time)."""

    def __init__(self, name: str = MLM) -> None:
        import torch
        from transformers import AutoModelForMaskedLM, AutoTokenizer

        self.torch = torch
        self.tokens = AutoTokenizer.from_pretrained(name)
        self.model = AutoModelForMaskedLM.from_pretrained(name).eval()

    def score(self, before: str, after: str, word: str) -> float:
        torch = self.torch
        head = self.tokens(before.rstrip() + " ", add_special_tokens=False)[
            "input_ids"] if before.strip() else []
        piece = self.tokens(word, add_special_tokens=False)["input_ids"]
        tail = self.tokens(" " + after.lstrip(), add_special_tokens=False)[
            "input_ids"] if after.strip() else []
        if not piece:
            return -99.0
        ids = [self.tokens.cls_token_id] + head + piece + tail + \
            [self.tokens.sep_token_id]
        start = 1 + len(head)
        total = 0.0
        with torch.no_grad():
            for n, real in enumerate(piece):
                masked = list(ids)
                masked[start + n] = self.tokens.mask_token_id
                logits = self.model(torch.tensor([masked])).logits[
                    0, start + n]
                total += float(torch.log_softmax(logits, -1)[real])
        return total / len(piece)

    def choose(self, item: dict, candidates: list[str]) -> str:
        line = item["line"]
        at = line.index("[?]")
        before = " ".join((item.get("before") or [])[-1:] + line[:at])
        after = " ".join(line[at + 1:])
        best, score = "", -1e9
        for word in candidates:
            value = self.score(before, after, word)
            if value > score:
                best, score = word, value
        return best


_LISTS: dict = {}


def _from_list(readings: list[str], language: str, words_of) -> str:
    """The word of the language's list nearest to a reading (rapidfuzz)."""
    from rapidfuzz import process
    from rapidfuzz.distance import Levenshtein

    if language not in _LISTS:
        try:
            _LISTS[language] = sorted(words_of(language) or ())
        except Exception:  # noqa: BLE001 - no list for the language
            _LISTS[language] = []
    words = _LISTS[language]
    if not words:
        return ""
    # the nearest few fast, then weighed with "?" as any letter
    near = set()
    for reading in readings:
        near |= {found[0] for found in process.extract(
            reading.replace("?", ""), words, scorer=Levenshtein.distance,
            limit=8)}
    return nearest(readings, sorted(near))[0] if near else ""


def judge(items: list[dict], words_of=None, suggest=None,
          gap=None) -> dict:
    """Right of the items per way, with the seconds a word."""
    from . import language_packs

    words_of = words_of or (lambda lang: language_packs.words(lang))
    counts = {"asked": len(items)}
    spent: dict[str, float] = {}

    def clock(name, began):
        spent[name] = spent.get(name, 0.0) + time.perf_counter() - began

    began = time.perf_counter()
    lists, languages = (suggest or word_suggestions)(items)
    clock("word", began)
    counts["word_errors"] = int(languages.pop("errors", 0) or 0)
    counts["word_error"] = str(languages.pop("error", "") or "")
    counts["word_languages"] = languages
    right = {name: 0 for name in ("near", "dict", "word", "mlm", "combo")}
    # v1.0.240 (the owner asked to try the songs without lyrics too): the
    # same words with the lyrics left out - no nearest lyric word, Word's
    # first suggestion
    blind = {name: 0 for name in ("dict", "word", "mlm")}
    # and how far two ways agreeing can be trusted (near and the gap model)
    agree = {"agree": 0, "agree_right": 0, "differ": 0, "differ_near": 0,
             "differ_mlm": 0}
    each = []
    for item, suggested in zip(items, lists):
        truth = plain(item["truth"])
        lyric = sorted({w for w in WORD.findall(item["lyric"])})
        readings = [r for r in item["readings"] if r]
        bare = [r.replace("?", "") for r in readings]
        began = time.perf_counter()
        near, near_d = nearest(readings, lyric) if lyric else ("", 99)
        clock("near", began)
        began = time.perf_counter()
        dict_word = _from_list(readings, item.get("language") or "en",
                               words_of)
        clock("dict", began)
        in_lyric = [w for w in suggested if plain(w) in
                    {plain(x) for x in lyric}]
        word_word = (in_lyric or suggested or [""])[0]
        began = time.perf_counter()
        candidates = list(dict.fromkeys(
            w for w in [near, dict_word, word_word, *suggested[:5], *bare]
            if w))
        mlm_word = gap.choose(item, candidates) if gap and candidates \
            else ""
        clock("mlm", began)
        combo = near if near and near_d <= 1 else (mlm_word or near)
        got = {"near": near, "dict": dict_word, "word": word_word,
               "mlm": mlm_word, "combo": combo}
        for name, word in got.items():
            right[name] += plain(word) == truth
        # without the lyrics
        alone = list(dict.fromkeys(
            w for w in [dict_word, *suggested[:5], *bare] if w))
        began = time.perf_counter()
        blind_mlm = gap.choose(item, alone) if gap and alone else ""
        clock("mlm_blind", began)
        blind["dict"] += plain(dict_word) == truth
        blind["word"] += plain((suggested or [""])[0]) == truth
        blind["mlm"] += plain(blind_mlm) == truth
        if near and mlm_word:
            if plain(near) == plain(mlm_word):
                agree["agree"] += 1
                agree["agree_right"] += plain(near) == truth
            else:
                agree["differ"] += 1
                agree["differ_near"] += plain(near) == truth
                agree["differ_mlm"] += plain(mlm_word) == truth
        each.append([item.get("key", ""), *(plain(got[n]) == truth
                                            for n in right),
                     plain(blind_mlm) == truth, item["truth"],
                     *[got[n] for n in right], blind_mlm])
    counts.update({f"{name}_right": value for name, value in right.items()})
    counts.update({f"blind_{name}_right": value
                   for name, value in blind.items()})
    counts.update(agree)
    counts["s_per_word"] = {name: round(value / max(1, len(items)), 3)
                            for name, value in spent.items()}
    counts["each"] = each
    return counts


def run(context, report, cancelled) -> str:
    from . import library, llm_trial, song_db, test_board

    root = Path(context.paths.root)
    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        items = llm_trial.problems(db, words=WORDS, splits=0)["words"]
    finally:
        db.close()
    if not items:
        return t("e19_no_words")
    test_board.running(CODE, phase=t("e19_phase"))
    gap = None
    try:
        gap = GapModel()
    except Exception as exc:  # noqa: BLE001 - measured without it
        logger.warning(t("log_e19_no_gap"), str(exc)[:200])
    if cancelled():
        return t("e19_stopped")
    try:
        found = judge(items, gap=gap)
    finally:
        test_board.done(CODE)
    place = root / "nakijken" / "llm"
    place.mkdir(parents=True, exist_ok=True)
    (place / "e19.json").write_text(json.dumps(found, indent=1),
                                    encoding="utf-8")
    seconds = found["s_per_word"]
    text = t("e19_done").format(
        asked=found["asked"], near=found["near_right"],
        dict=found["dict_right"], word=found["word_right"],
        mlm=found["mlm_right"] if gap else "-",
        combo=found["combo_right"],
        languages=", ".join(f"{k}{'+' if v else '-'}" for k, v in
                            sorted(found["word_languages"].items()))
        or "-",
        s_word=seconds.get("word", 0), s_mlm=seconds.get("mlm", 0)) + \
        t("e19_more").format(
            dict=found["blind_dict_right"], word=found["blind_word_right"],
            mlm=found["blind_mlm_right"] if gap else "-",
            agree=found["agree"], agree_right=found["agree_right"],
            differ=found["differ"], differ_near=found["differ_near"],
            differ_mlm=found["differ_mlm"], errors=found["word_errors"])
    logger.info(t("log_e19_done"), text)
    return text
