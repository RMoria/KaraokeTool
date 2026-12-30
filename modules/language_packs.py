"""Language data fetched when a language turns up (v1.0.75).

The owner: complete the dictionaries automatically when other languages
are recognised. Two kinds of data are fetched, each once, when a disc in
that language is read:

* the Tesseract language data (``<code>.traineddata``, from the
  ``tessdata_fast`` set of the Tesseract project), into
  ``models/tessdata`` of the program - not into Program Files, which
  needs rights. Tesseract is then pointed at that folder; the English
  data it came with is copied there first;
* a word list of the language (the Hunspell dictionary of the open
  ``dictionary-<lang>`` packages, the stems without their affix rules),
  into ``models/dictionaries``. It decides between shapes two characters
  share ("I" or "l") the way the lyrics do.

A fetch that fails is not tried again for :data:`RETRY_S`. Nothing of a
song goes out: only the name of a language is asked for.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import re
import shutil
import tarfile
import time
import urllib.request
from pathlib import Path
from typing import Iterable

from .translations import t

logger = logging.getLogger(__name__)

#: langdetect's code -> (Tesseract's code, the word-list package).
LANGS = {
    "en": ("eng", "en"), "nl": ("nld", "nl"), "fr": ("fra", "fr"),
    "de": ("deu", "de"), "es": ("spa", "es"), "it": ("ita", "it"),
    "pt": ("por", "pt"), "sv": ("swe", "sv"), "da": ("dan", "da"),
    "no": ("nor", "nb"), "pl": ("pol", "pl"),
}
TESSDATA_URL = ("https://raw.githubusercontent.com/tesseract-ocr/"
                "tessdata_fast/main/{code}.traineddata")
WORDS_URL = "https://registry.npmjs.org/dictionary-{name}/latest"
RETRY_S = 24 * 3600.0
TIMEOUT_S = 60
#: A language is fetched for the text reader once this many discs have it.
LEAST_DISCS = 3

_WORDS: dict[str, frozenset] = {}


def models_folder() -> Path:
    """``models`` of the program (also of a helper's code copy, where it
    is a link to the helper's own)."""
    return Path(__file__).resolve().parents[1] / "models"


def tessdata_folder() -> Path:
    return models_folder() / "tessdata"


def words_folder() -> Path:
    return models_folder() / "dictionaries"


# ---------------------------------------------------------------------------
# Which language
# ---------------------------------------------------------------------------

def detect(text: str) -> str:
    """The language of a text (langdetect's code), or "" when it cannot
    be told (too little text, the package missing)."""
    words = re.findall(r"[^\W\d_]+", str(text))
    if len(words) < 8:
        return ""
    try:
        from langdetect import DetectorFactory, detect_langs

        DetectorFactory.seed = 0
        found = detect_langs(" ".join(words))
    except Exception:  # noqa: BLE001 - no language is an answer too
        return ""
    # among the languages there is data for (Dutch is often taken for
    # Afrikaans as well)
    known = [item for item in found if str(item.lang) in LANGS]
    if not known or known[0].prob < 0.4:
        return ""
    return str(known[0].lang)


def song_text(song: dict) -> str:
    return " ".join(word.get("text", "") for line in song.get("lines", [])
                    for word in line.get("words") or [])


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------

def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={
        "User-Agent": "KaraokeTool"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as answer:
        return answer.read()


def _tried_lately(marker: Path, now: float) -> bool:
    try:
        return now - float(marker.read_text(encoding="utf-8")) < RETRY_S
    except (OSError, ValueError):
        return False


def _fetch_to(target: Path, fetch, now: float | None = None) -> bool:
    """Run ``fetch()`` (bytes) into ``target`` once; a failure is not
    tried again for :data:`RETRY_S`."""
    now = time.time() if now is None else now
    if target.exists():
        return True
    marker = target.with_name(target.name + ".failed")
    if _tried_lately(marker, now):
        return False
    try:
        data = fetch()
        target.parent.mkdir(parents=True, exist_ok=True)
        spare = target.with_name(target.name + ".part")
        spare.write_bytes(data)
        spare.replace(target)
        logger.info(t("log_language_fetched"), target.name)
        return True
    except Exception as exc:  # noqa: BLE001 - the program goes on without
        logger.warning(t("log_language_fetch_failed"), target.name,
                       str(exc)[:200])
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(str(now), encoding="utf-8")
        except OSError:
            pass
        return False


def system_tessdata(program: str) -> Path | None:
    """Where the installed Tesseract keeps its language data (from the
    first line of ``--list-langs``)."""
    from . import proc

    try:
        result = proc.run([program, "--list-langs"], check=False, timeout=30)
    except Exception:  # noqa: BLE001
        return None
    text = (result.stdout or "") + (result.stderr or "")
    found = re.search(r'"([^"]+)"', text)
    return Path(found.group(1)) if found else None


def ensure_tessdata(codes: Iterable[str], program: str,
                    download=_download) -> Path | None:
    """Our ``tessdata`` folder with English and every one of ``codes``
    (Tesseract's) there is; ``None`` while it holds no English."""
    folder = tessdata_folder()
    english = folder / "eng.traineddata"
    if not english.exists():
        source = system_tessdata(program)
        try:
            if source is not None and (source / "eng.traineddata").exists():
                folder.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / "eng.traineddata", english)
        except OSError:
            pass
        if not english.exists():
            _fetch_to(english, lambda: download(
                TESSDATA_URL.format(code="eng")))
    for code in codes:
        if code and code != "eng":
            _fetch_to(folder / f"{code}.traineddata",
                      lambda code=code: download(
                          TESSDATA_URL.format(code=code)))
    return folder if english.exists() else None


def _stems(dic: str) -> frozenset:
    """The words of a Hunspell ``.dic`` without their affix flags."""
    out = set()
    for line in dic.splitlines()[1:]:
        word = line.split("/", 1)[0].strip()
        if word and not word.startswith("#") and " " not in word:
            out.add(word.lower())
    return frozenset(out)


#: v1.0.78: at most this many forms of a language's words are made.
MAX_FORMS = 1_500_000


def _flags(text: str, kind: str) -> list[str]:
    """The flags of a word (``FLAG`` of the .aff: one character, ``long``
    two, ``num`` numbers with commas)."""
    if kind == "long":
        return [text[i:i + 2] for i in range(0, len(text) - 1, 2)]
    if kind == "num":
        return [part for part in text.split(",") if part]
    return list(text)


def _affixes(aff: str) -> tuple[str, dict, dict]:
    """The flag kind and the prefix and suffix rules of a Hunspell .aff:
    ``{flag: (cross, [(strip, add, condition), ...])}``."""
    kind = ""
    prefixes: dict = {}
    suffixes: dict = {}
    for line in aff.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "FLAG":
            kind = parts[1].lower()
            if kind == "utf-8":
                kind = ""
            continue
        if not parts or parts[0] not in ("PFX", "SFX") or len(parts) < 4:
            continue
        table = prefixes if parts[0] == "PFX" else suffixes
        flag = parts[1]
        if len(parts) == 4 and parts[3].isdigit() and flag not in table:
            table[flag] = (parts[2] == "Y", [])
            continue
        if flag not in table or len(parts) < 4:
            continue
        strip = "" if parts[2] == "0" else parts[2]
        add = parts[3].split("/", 1)[0]
        add = "" if add == "0" else add
        condition = parts[4] if len(parts) > 4 else "."
        try:
            pattern = re.compile(("^" + condition) if parts[0] == "PFX"
                                 else (condition + "$"))
        except re.error:
            continue
        table[flag][1].append((strip, add, pattern))
    return kind, prefixes, suffixes


def expand(dic: str, aff: str, cap: int = MAX_FORMS) -> frozenset:
    """v1.0.78: the words of a Hunspell dictionary with their forms - the
    stems only knew "walk", not "walked" or "walking"."""
    kind, prefixes, suffixes = _affixes(aff)
    out: set[str] = set()
    for line in dic.splitlines()[1:]:
        if len(out) >= cap:
            break
        word, _slash, flags = line.strip().partition("/")
        word = word.strip()
        if not word or word.startswith("#") or " " in word:
            continue
        out.add(word.lower())
        flags = _flags(flags.split()[0] if flags.split() else "", kind)
        ends = []
        for flag in flags:
            cross, rules = suffixes.get(flag, (False, ()))
            for strip, add, pattern in rules:
                if pattern.search(word) and word.endswith(strip):
                    form = word[:len(word) - len(strip)] + add
                    out.add(form.lower())
                    if cross:
                        ends.append(form)
        for flag in flags:
            cross, rules = prefixes.get(flag, (False, ()))
            for strip, add, pattern in rules:
                for base in [word] + (ends if cross else []):
                    if pattern.search(base) and base.startswith(strip):
                        out.add((add + base[len(strip):]).lower())
    return frozenset(out)


def words(lang: str, download=_download) -> frozenset:
    """The word list of ``lang`` (langdetect's code) with the forms of
    its words (v1.0.78), fetched once; empty when it is not to be had."""
    if lang in _WORDS:
        return _WORDS[lang]
    name = LANGS.get(lang, (None, None))[1]
    found: frozenset = frozenset()
    if name:
        target = words_folder() / f"{lang}.dic"
        rules = words_folder() / f"{lang}.aff"
        forms = words_folder() / f"{lang}.forms"

        def member(ending: str):
            def fetch() -> bytes:
                info = json.loads(download(WORDS_URL.format(name=name)))
                packed = download(info["dist"]["tarball"])
                # v1.0.351: as the source has it
                kind, _dash, want = str(info["dist"].get("integrity") or
                                        "").partition("-")
                if kind == "sha512" and base64.b64encode(
                        hashlib.sha512(packed).digest()).decode() != want:
                    raise ValueError(t("err_fetch_damaged").format(
                        name=name))
                with tarfile.open(fileobj=io.BytesIO(packed),
                                  mode="r:gz") as tar:
                    for item in tar.getmembers():
                        if item.name.endswith(ending):
                            return tar.extractfile(item).read()
                raise ValueError(t("err_language_no_words").format(
                    name=name))
            return fetch

        try:
            found = frozenset(forms.read_text(
                encoding="utf-8").split("\n")) - {""}
        except OSError:
            found = frozenset()
        if not found and _fetch_to(target, member("index.dic")):
            try:
                dic = target.read_text(encoding="utf-8", errors="replace")
                found = _stems(dic)
                if _fetch_to(rules, member("index.aff")):
                    found = expand(dic, rules.read_text(
                        encoding="utf-8", errors="replace"))
                    try:
                        forms.write_text("\n".join(sorted(found)),
                                         encoding="utf-8")
                    except OSError:
                        pass
            except OSError:
                found = frozenset()
    _WORDS[lang] = found
    return found


# ---------------------------------------------------------------------------
# Which languages the discs have
# ---------------------------------------------------------------------------

def needed(counts: dict[str, int]) -> list[str]:
    """Tesseract's codes of the languages at least :data:`LEAST_DISCS`
    discs have."""
    return sorted(LANGS[lang][0] for lang, n in counts.items()
                  if lang in LANGS and n >= LEAST_DISCS)
